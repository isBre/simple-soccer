"""Copies a net into a net with a different observation or different action heads (imitation, "distillation"), so a new run does
not start from nothing.

The teacher (any checkpoint: the 54-number jit8, a 46-number team net, a slots net...) plays full matches against the rule-based
teams; the environment returns BOTH observations of every state (the student's layout, then the teacher's when it is another one).
The student (--obs: team, rank, slots or any block layout like "me+ball+goals+mates+opps+flags"; --act: its heads, e.g.
"stick+kick" for a net that moves like a controller's stick) is trained to reproduce the teacher's moves (KL, or for a stick
student the cross-entropy of the teacher's 9 directions under its Normal: rl/agent.py teacher_loss), kick probability, call (when
both call) and value estimate on those states. It is a warm start, not a perfect copy: the agreement it reaches is printed.

After a first fit on the teacher's own states, DAgger rounds (--rounds): the STUDENT plays, the teacher labels the states the student
really reaches, they are added to the data and the student is trained further. This fixes the usual problem of plain imitation (a student
that drifts into states the teacher never visited and plays much worse than its agreement suggests).

  python3 rl/distill.py --teacher out_5v5/ckpt/jit8_best.pt --out team46_start --steps 700 --rounds 3
  python3 rl/distill.py --teacher out_5v5/ckpt/x_e3_anchor_best.pt --obs me+ball+goals+mates+opps+flags+clock+score --act stick+kick --out stick_start
"""
import argparse
import os
import time

import numpy as np
import torch
import torch.nn.functional as F

from rl.client import VecEnv
from rl.agent import DIR_VECS, Agent, Policy, save_model, team_pools, teacher_loss, to_wire, OUT
from rl.selfplay import load_net
from rl.selfplay_args import act_name, obs_dim_of, obs_name
from soccer.ai.nets.heads import ActSpec, parse_act
from soccer.ai.nets.obs import SLOTS_NAME


def new_env(args, env_obs, spec):
    P = team_pools()
    cfg = {"pitch": "arena", "size": 5, "own_team": "owls", "n_active": 5, "with_keeper": True, "match_mode": True, "duration": 90.0,
           "max_steps": 3200, "opp": ",".join(P["weak"] + P["average"] + P["strong"] + P["elite"]), "random_start": 0.6,
           "obs": env_obs, "act": spec.name}
    env = VecEnv(workers=args.workers, envs_per_worker=args.envs_per_worker, log_path="logs/rl_workers_distill.log")
    env.configure(cfg, seed=args.seed)
    return env


def collect(env, teacher, t_cols, student, s_cols, student_share, steps):
    """Plays `steps` environment steps; a fraction `student_share` of the matches is played by the student, the rest by the teacher.
    Returns the student's observation, the teacher's outputs and the teacher's value for every state reached."""
    E, A = env.E, env.A
    acts_student = torch.rand(E) < student_share
    spec = student.spec
    obs = torch.from_numpy(env.step(np.zeros((E, A, spec.wire), np.float32))[0].copy())
    s_obs, t_out, t_val = [], [], []
    t0 = time.time()
    for step in range(steps):
        t_in, s_in = obs[..., t_cols], obs[..., s_cols]
        with torch.no_grad():
            z = teacher.actor(t_in)
            v = teacher.value(t_in)
            act = to_wire(Policy(z, teacher.spec, getattr(teacher.actor, "log_std", None)).sample(), teacher.spec, spec)
            if acts_student.any():
                sa, _ = student.act(s_in)
                act = torch.where(acts_student[:, None, None], sa, act)
        s_obs.append(s_in.reshape(-1, s_in.shape[-1]))
        t_out.append(z.reshape(-1, z.shape[-1]))
        t_val.append(v.reshape(-1))
        obs = torch.from_numpy(env.step(act.numpy())[0].copy())
        if step % 200 == 0:
            print("  collected %d / %d steps (%.0fs)" % (step, steps, time.time() - t0), flush=True)
    return torch.cat(s_obs), torch.cat(t_out), torch.cat(t_val)


def fit(student, teacher, opt, X, Z, V, epochs, label):
    n = X.shape[0]
    cut = int(n * 0.9)                      # the rows are in collection order: the last 10% of the steps validate (a random split
    tr, va = torch.randperm(cut), torch.arange(cut, n)   # put near-identical neighbouring states on both sides)
    ss, ts = student.spec, teacher.spec

    def losses(idx):
        z = student.actor(X[idx])
        t = Z[idx]
        move_kick = teacher_loss(z, ss, getattr(student.actor, "log_std", None), t, ts, getattr(teacher.actor, "log_std", None))
        call = F.kl_div(F.log_softmax(z[:, ss.calls], -1), F.softmax(t[:, ts.calls], -1), reduction="batchmean") \
            if ss.call and ts.call else torch.zeros(())
        val = F.mse_loss(student.value(X[idx]), V[idx])
        return move_kick, call, val, z, t

    for ep in range(epochs):
        p = tr[torch.randperm(len(tr))]
        for s in range(0, len(p), 4096):
            idx = p[s:s + 4096]
            mk, call, val, _, _ = losses(idx)
            loss = mk + call + 0.5 * val
            opt.zero_grad()
            loss.backward()
            opt.step()
    with torch.no_grad():
        mk, call, val, z, t = losses(va)
        best_t = t[:, :9].argmax(-1) if not ts.stick else None
        if ss.stick and best_t is not None:     # the stick's mean, snapped to the nearest of the 9 moves (stand still: short)
            mean = z[:, :2]
            snap = torch.where(mean.norm(dim=-1) < 0.35, torch.zeros_like(best_t), (mean @ DIR_VECS.T)[:, 1:].argmax(-1) + 1)
            agree = (snap == best_t).float().mean().item()
        elif best_t is not None:
            agree = (z[:, :9].argmax(-1) == best_t).float().mean().item()
        else:
            agree = float("nan")
        kick_acc = ((z[:, ss.kick] > 0) == (t[:, ts.kick] > 0)).float().mean().item()
        ev = 1.0 - float((student.value(X[va]) - V[va]).var() / (V[va].var() + 1e-8))
    print("%s | %d samples | validation: move agreement %.0f%%  move+kick loss %.3f | kick agreement %.0f%% | call KL %.3f | "
          "value explained variance %.2f" % (label, n, 100 * agree, mk.item(), 100 * kick_acc, call.item(), ev), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teacher", required=True, help="teacher checkpoint (.pt or game-model .json, any layout)")
    ap.add_argument("--out", default="team46_start", help="name of the student in out_5v5/ (.pt and game-model .json)")
    ap.add_argument("--steps", type=int, default=700, help="environment steps to collect per round (x envs x 5 players samples)")
    ap.add_argument("--rounds", type=int, default=3, help="DAgger rounds after the first fit")
    ap.add_argument("--student_share", type=float, default=0.8, help="share of the matches played by the student in a DAgger round")
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--envs_per_worker", type=int, default=16)
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--hidden", type=int, default=128, help="width of the student's two hidden layers")
    ap.add_argument("--obs", type=obs_name, default="team",
                    help="student observation: team (46), rank (56 = team + role-free ranks), slots (76), or blocks joined by + (rl/selfplay_args.py)")
    ap.add_argument("--act", type=act_name, default="", help="student heads (default dirs9+kick, +call for slots): e.g. stick+kick")
    args = ap.parse_args()
    torch.manual_seed(args.seed)
    teacher = load_net(args.teacher)
    spec = parse_act(args.act) if args.act else ActSpec("dirs9", args.obs == "slots")
    assert not teacher.spec.stick or spec.stick, "a 9-direction student cannot copy a stick teacher"
    n_s = obs_dim_of(args.obs)
    student = Agent(n_s, args.hidden, obs_name=SLOTS_NAME if args.obs == "slots" else
                    ("" if args.obs in ("team", "rank", "legacy") else args.obs), act=spec)
    lays = [args.obs] + ([teacher.layout] if teacher.layout != args.obs else [])
    s_cols = slice(0, n_s)
    t_cols = s_cols if len(lays) == 1 else slice(n_s, n_s + obs_dim_of(teacher.layout))
    env_obs = "|".join(lays)
    env_obs = {"team|legacy": "both", "rank|legacy": "both_rank"}.get(env_obs, env_obs)
    print("teacher %s (%s, %s) -> student %s, %s | environment observation %s" % (
        args.teacher, teacher.layout, teacher.spec.name, args.obs, spec.name, env_obs), flush=True)
    opt = torch.optim.Adam(student.parameters(), lr=args.lr)
    env = new_env(args, env_obs, spec)
    try:
        X, Z, V = collect(env, teacher, t_cols, student, s_cols, 0.0, args.steps)
        fit(student, teacher, opt, X, Z, V, args.epochs, "round 0 (teacher plays)")
        for r in range(1, args.rounds + 1):
            x, z, v = collect(env, teacher, t_cols, student, s_cols, args.student_share, args.steps)
            X, Z, V = torch.cat([X, x]), torch.cat([Z, z]), torch.cat([V, v])
            fit(student, teacher, opt, X, Z, V, args.epochs // 2, "round %d (student plays, teacher labels)" % r)
    finally:
        env.close()
    os.makedirs(OUT, exist_ok=True)
    torch.save(student.state_dict(), os.path.join(OUT, args.out + ".pt"))
    print("saved", save_model(student, args.out + ".json"), flush=True)


if __name__ == "__main__":
    main()
