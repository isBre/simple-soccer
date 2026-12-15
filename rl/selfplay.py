"""Self-play + league training of the RL net at any team size (--size 1..5), with human-likeness rewards.

Two groups of env workers run side by side and feed ONE learner (shared policy over the N players of team 0):
  * rule group : team 1 = the rule-based teams (training pool only, 4 teams are held out); with --opp_mode none an empty
                 pitch instead (first-goal episodes from random starts: the 1v0 stage), and no self group
  * self group : team 1 = the net itself, driven from Python (all its players). Opponent slots:
                 slot 0 = the frozen shipped model (benchmark: the log shows how the learner scores against it),
                 other slots = past snapshots of the learner (resampled every few updates).
Extra reward terms (per player) push towards human-like play: completed progressive passes are paid, key passes
(a pass whose receiver shoots) and the xA of those shots are paid, failed passes cost, teammates should not bunch up ("storm"), and kick must only be pressed when the ball is in reach.
With --obs slots (76 numbers, every size) the net also makes a call to its teammates every decision (soccer.core.public.INTENTS, 5
logits after the kick). --obs can also be any combination of observation blocks ("me+ball+goals", soccer/ai/nets/obs.py) and
--act any action heads ("stick+kick+call", soccer/ai/nets/heads.py): a stick net moves in any direction at any speed up to full. Calls are unrewarded unless --w_call_pass pays passes that answer a truthful call (user, 2026-11-29);
--ent_call sets the call head's own entropy bonus. --start scratch = a fresh net.

  python3 rl/selfplay.py --updates 1500
"""
import copy
import glob
import json
import os
import re
import subprocess
import sys
import time
from collections import deque

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

from rl.client import VecEnv
from rl.env import CRITIC_DIM, DECISIONS_PER_S, OBS_LEGACY, OBS_TEAM, OUT_CONCEDED, OUT_DRAW, OUT_DRILL, OUT_GOAL, OUT_TIMEOUT, OUT_WIN, TRUNC_CAP, TRUNC_WHISTLE
from rl.agent import Agent, OUT, Policy, load_padded, mlp, read_io, teacher_loss, team_pools, to_wire
from soccer.ai.nets.heads import ActSpec, parse_act
from soccer.ai.nets.obs import SLOTS_NAME, layout_of
from rl.selfplay_args import obs_dim_of, parser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

torch.distributions.Distribution.set_default_validate_args(False)    # argument checks only (no effect on any value): ~20% of the rollout inference


class TrainerQos:
    """macOS: lab/run.sh starts the runner with `taskpolicy -b` (background mode: efficiency cores only, low clock), the
    coolest way to run the long simulation. The trainer process itself only works in short bursts (the nets between two env
    steps, the learning step) and otherwise waits for the env workers, so with --trainer_fg 1 it leaves background mode once its
    workers are started (they inherit background mode and keep it): the bursts run about 4.5 times faster on the performance cores
    and the workers stop waiting for them. Evaluations go back to background mode (child processes inherit it). No-op elsewhere
    (Linux, or a trainer not started in background mode). Changes speed only, nothing that is computed."""
    PRIO_DARWIN_PROCESS, PRIO_DARWIN_BG = 4, 0x1000

    def __init__(self, enabled):
        self.libc = None
        if enabled and sys.platform == "darwin":
            import ctypes
            libc = ctypes.CDLL(None)
            if libc.getpriority(self.PRIO_DARWIN_PROCESS, 0) == 1:     # started in background mode
                self.libc = libc

    def fg(self):
        if self.libc is not None:
            self.libc.setpriority(self.PRIO_DARWIN_PROCESS, 0, 0)

    def bg(self):
        if self.libc is not None:
            self.libc.setpriority(self.PRIO_DARWIN_PROCESS, 0, self.PRIO_DARWIN_BG)


CKPT = os.path.join(OUT, "ckpt")


N_TEAM, N_LEGACY = OBS_TEAM, OBS_LEGACY             # env obs "both" = the team observation followed by the legacy one


def load_net(path):
    """An Agent from a torch checkpoint (.pt) or a game-model JSON (sizes, W, B), whatever its input size, width, layout and
    heads. `.layout` is the observation it reads (rl/env.py's names or a block name)."""
    n_in, obs, spec, hidden = read_io(path)
    if path.endswith(".json"):
        d = json.load(open(path))
        sz = d["sizes"]
        if len(sz) != 4 or sz[1] != sz[2]:
            raise SystemExit("%s: a net of sizes %s does not fit the trainer's [in, h, h, out] layout" % (path, sz))
        if float(d.get("kick_bias", 0.0) or 0.0) != 0.0:
            raise SystemExit("%s has kick_bias %s, which the trainer's net does not have" % (path, d["kick_bias"]))
        a = Agent(n_in, hidden, obs_name=obs, act=spec)
        with torch.no_grad():
            for lin, w, b in zip([l for l in a.actor if isinstance(l, nn.Linear)], d["W"], d["B"]):
                lin.weight.copy_(torch.tensor(w, dtype=torch.float32).view(lin.weight.shape))
                lin.bias.copy_(torch.tensor(b, dtype=torch.float32))
            if spec.stick and "log_std" in d:
                a.actor.log_std.copy_(torch.tensor(d["log_std"], dtype=torch.float32))
    else:
        sd = torch.load(path, weights_only=False)
        ci = sd.get("critic.0.weight")                              # a net trained with --critic full: its critic reads the full state
        a = Agent(n_in, hidden, obs_name=obs, act=spec, critic_in=ci.shape[1] if ci is not None and ci.shape[1] != n_in else None)
        sd.setdefault("_extra_state", a.get_extra_state())
        a.load_state_dict(sd)
    a.layout = layout_of(n_in, obs)
    return a


def obs_cols(in_dim, first=N_TEAM):
    """Columns of the 'both' / 'both_rank' observation (first = 46 or 56 numbers, then the 54 legacy ones) a net with this
    input size reads: the team observation is the first 46 of the rank one."""
    return slice(first, first + N_LEGACY) if in_dim == N_LEGACY else slice(0, in_dim)


def pts(o):
    return 3.0 if o == OUT_WIN else (1.0 if o == OUT_DRAW else 0.0)


def drill_shares(d):
    """The drills that ended in one update (rl/client.py take_drills) as the terms log shows them: per kind their number (n)
    and the shares of them that ended in a goal for (goal), against (conceded), a stop (shot: stop), a goal after a completed
    pass (pass: team); the mean length (s, seconds)."""
    out = {}
    for kind in ("shot", "pass", "free"):
        n = d.get(kind + "_end", 0)
        if not n:
            continue
        row = {"n": n, "goal": round(d.get(kind + "_goal", 0) / n, 3), "conceded": round(d.get(kind + "_conceded", 0) / n, 3),
               "s": round(d.get(kind + "_steps", 0) / n / DECISIONS_PER_S, 2)}
        if kind == "shot":
            row["stop"] = round(d.get("shot_stop", 0) / n, 3)
        if kind == "pass":
            row["team"] = round(d.get("pass_team", 0) / n, 3)
        out[kind] = row
    return out


def make_cfgs(args, log=None):
    P = team_pools()
    pool = ",".join(P["weak"] + P["average"] + P["strong"] + P["elite"])
    if args.opp_elo_sigma > 0 and args.opp_mode != "none":         # opponents by Elo level (rl/opponents.py)
        from rl import opponents
        level = opponents.net_level(args.start, args.size, args.tag)
        lst, info = opponents.elo_pool(args.size, level, args.opp_elo_sigma)
        if lst:
            pool = ",".join(lst)
        if log:
            log("opponents by Elo: %s" % json.dumps(info) if lst else "opponents by Elo: no rated teams, the tier pools instead")
    base = {"pitch": args.pitches, "size": args.size, "own_team": "owls", "n_active": args.size, "with_keeper": True,
            "match_mode": True, "duration": 90.0, "max_steps": 3200,
            "w_pass_prog": args.w_pass_prog, "w_pass_ok": args.w_pass_ok, "w_pass_fail": args.w_pass_fail,
            "pass_individual": bool(args.pass_individual), "w_recv": args.w_recv, "w_open": args.w_open, "w_key_pass": args.w_key_pass, "w_xa": args.w_xa, "w_space": args.w_space, "space_radius": args.space_radius, "w_space_off": args.w_space_off, "space_off_ball": args.space_off_ball, "space_ball": args.space_ball, "space_always": args.space_always, "w_back": args.w_back, "w_goal": args.w_goal, "w_space_d": args.w_space_d, "w_space_act": args.w_space_act, "back_min": args.back_min, "back_max": args.back_max, "w_call_pass": args.w_call_pass, "teacher_calls": args.call_coef > 0, "learner_col": args.mix_seats > 0 or args.pickup > 0, "w_kick": args.w_kick, "coop_cap": args.coop_cap, "random_start": args.random_start, "w_keeper": args.w_keeper, "w_jitter": args.w_jitter, "keeper_free": args.keeper_free,
            "obs": args.obs, "shaping": args.shaping, "w_far": args.w_far, "far_radius": args.far_radius, "w_wall": args.w_wall, "w_corner": args.w_corner, "corner_zone": args.corner_zone, "corner_any": args.corner_any, "corner_ramp": args.corner_ramp, "corner_cap": args.corner_cap, "w_chase": args.w_chase, "chase_radius": args.chase_radius, "w_cover": args.w_cover, "cover_dist": args.cover_dist, "cover_min": args.cover_min, "w_box": args.w_box, "box_wide": args.box_wide, "box_reach": args.box_reach,
            "w_xg": args.w_xg, "xg_cap": args.xg_cap, "w_xga": args.w_xga, "w_win": args.w_win, "w_draw": args.w_draw, "w_tackle": args.w_tackle, "def_cap": args.def_cap,
            "w_goalside": args.w_goalside, "goalside_lane": args.goalside_lane, "w_opp_half": args.w_opp_half, "w_compact": args.w_compact,
            "compact_len": args.compact_len, "compact_wid": args.compact_wid, "varied_kickoffs": bool(args.varied_kickoffs),
            "puzzle": args.puzzle, "replay": args.replay, "critic": args.critic == "full",
            "drill": args.drill, "drill_mix": args.drill_mix, "drill_s": args.drill_s, "w_block": args.w_block, "w_team_goal": args.w_team_goal,
            "move_teacher": args.move_teacher if args.move_coef > 0 or args.move_floor > 0 or args.w_follow > 0 or args.scaffold > 0 else "",
            "scaffold": scaffold_p(args, args.start_update + 1), "scaffold_free": args.scaffold_free, "scaffold_col": args.scaffold > 0,
            "move_free": args.move_free, "w_follow": args.w_follow,
            "events": args.events, "w_assist": args.w_assist, "w_intercept": args.w_intercept, "w_save": args.w_save, "w_clear": args.w_clear,
            "event_cap": args.event_cap, "w_goal_for": goal_for_at(args, args.start_update + 1), "w_goal_against": args.w_goal_against,
            "zone": args.zone, "w_zone": args.w_zone, "zone_r": args.zone_r,
            "opp_squads": ",".join(named_net(x) for x in args.opp_squads.split(",") if x), "opp_squad_p": args.opp_squad_p,
            "chase_free": args.chase_free, "w_assist_goal": args.w_assist_goal, "coop_split": args.coop_adv > 0}
    if args.opp_mode == "none":                                    # the Nv0 stages: an empty pitch, first-goal episodes (and drills)
        return {**base, "opp": "none", "match_mode": False, "max_steps": 750}, None
    rule = {**base, "opp": pool, "mix_seats": args.mix_seats}
    if args.lineup:                                                # one learner seat in a fixed side: no self-play group, no pickups
        side = ",".join(x if x == "LEARN" else named_net(x) for x in (y.strip() for y in args.lineup.split(",")))
        if log:
            log("line-up %s: one learner seat, no self-play, no pickups" % side)
        return {**rule, "lineup": side, "learner_col": True}, None
    if 0 <= args.opp_n < args.size:                                # 5v1 .. 5v4: fewer opponents, no self-play group, no pickups
        if log:
            log("%dv%d: %d of the rule team on the pitch (FWD, MID, DEF, GK first), no self-play, no pickups" % (args.size, args.opp_n, args.opp_n))
        return {**rule, "opp_n": args.opp_n}, None
    if args.pickup > 0:                                            # pickups: players near the net's level (rl/opponents.py)
        from rl import opponents
        try:
            PICKUP["pool"] = opponents.player_pool(args.size)
        except Exception as e:                                      # no ratings here: no pickups
            PICKUP["pool"] = []
            if log:
                log("pickups: no rated players (%s)" % e)
        PICKUP["level"] = opponents.player_level(args.start, args.size, args.tag)
        weights, info = opponents.pickup_weights(PICKUP["pool"], PICKUP["level"], args.pickup_sigma)
        rule.update(pickup=args.pickup, pickup_seats=args.pickup_seats, pickup_pool=weights)
        if log:
            log("pickups (--pickup %g, %d seat(s)): %s" % (args.pickup, args.pickup_seats, json.dumps(info)))
    return rule, {**base, "opp": "owls", "opp_external": True}


PICKUP = {"pool": [], "level": None}                               # the pickup pool and the level it is weighted around


def named_net(x):
    """A player id as it is; "best:<run>" (an earlier run's best checkpoint) or a path as the absolute path of its game model."""
    if x.startswith("best:"):
        x = os.path.join(CKPT, "x_%s_best.json" % x[5:])
    if x.endswith(".json"):
        x = x if os.path.isabs(x) else os.path.join(ROOT, x)
        if not os.path.exists(x):
            raise SystemExit("no such net: %s" % x)
    return x


def goal_for_at(args, upd):
    """The scale of a goal scored at update upd: --w_goal_for until --goal_fade_from, then linear to --goal_for_end at
    --goal_fade_to (the goal fade; --goal_for_end < 0: off)."""
    a, b, t0, t1 = args.w_goal_for, args.goal_for_end, args.goal_fade_from, args.goal_fade_to
    if b < 0 or upd <= t0:
        return a
    return b if upd >= t1 else a + (b - a) * (upd - t0) / max(t1 - t0, 1)


def scaffold_p(args, upd):
    """The scaffold's share of learner seats at update upd: --scaffold until --scaffold_hold, then linear to 0 at --scaffold_end."""
    if args.scaffold <= 0 or args.scaffold_end <= 0 or upd <= args.scaffold_hold:
        return max(args.scaffold, 0.0)
    if upd >= args.scaffold_end:
        return 0.0
    return args.scaffold * (args.scaffold_end - upd) / max(args.scaffold_end - args.scaffold_hold, 1)


def pickup_level_moved(args, er, log):
    """After a new estimated Elo of this run: the level = the mean of the last two (each is about ±190), the pool reweighted
    around it and sent to the rule workers (between rollouts)."""
    est = ESTIMATE.results
    if not est or not PICKUP["pool"]:
        return
    level = sum(est[-2:]) / len(est[-2:])
    from rl import opponents
    weights, info = opponents.pickup_weights(PICKUP["pool"], level, args.pickup_sigma)
    if weights:
        er.set_pickup(weights)
        PICKUP["level"] = level
        log("pickups: level %s" % json.dumps(info))


def eval_blocking(model_path, tag, args, log, mode="full", qos=None):
    """A check of a snapshot.
      full: rl/eval_checkpoint.py (league, behaviour, scouting, head to head: logs/sp_eval/<tag>.txt) while training is PAUSED
      fast: the check every --fast_every updates. The estimated Elo (on when --elo_pairs > 0; pickups until ±--est_ci, lab/ladder.py
            estimate) runs NEXT TO the training (Estimate below: the performance cores play it, the env workers keep the
            efficiency cores); with --fast_rules 1 also the older fixed check against the rule bots (logs/sp_eval/<tag>_fast.txt),
            with training paused."""
    rules = mode == "full" or args.fast_rules
    elo = mode == "fast" and args.elo_pairs > 0
    if elo:
        ESTIMATE.start(model_path, args, log, qos)
    if not rules:
        return
    suffix = "_fast" if mode == "fast" else ""
    out = os.path.join(ROOT, "logs", "sp_eval", tag + suffix + ".txt")
    cmd = [sys.executable, os.path.join(ROOT, "rl", "eval_checkpoint.py"), "--model", model_path, "--out", out, "--paused", "--mode", mode,
           "--games", str(args.eval_games), "--duration", str(args.eval_duration), "--h2h_games", str(args.eval_h2h_games)]
    if args.fast_ref:
        cmd += ["--ref", "start=" + args.fast_ref]                  # head to head against the net this run started from
    log("training paused: %s check of %s" % (mode, tag))
    t0 = time.time()
    if qos is not None:
        qos.bg()                                                    # the evaluation processes inherit background mode
    try:
        subprocess.run(cmd, cwd=os.path.join(ROOT, "rl"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        if qos is not None:
            qos.fg()
    log("%s check of %s finished in %.1f min, training continues" % (mode, tag, (time.time() - t0) / 60.0))


class Estimate:
    """The estimated Elo of a snapshot (lab/ladder.py estimate: pickups with placed players until its 95% interval is within
    ±--est_ci, its rating fitted with theirs held fixed; exp/elo_estimates.jsonl), played next to the training: at most one at
    a time (the next one waits for it), and the trainer waits for the last one before it ends, so the runner sees every
    estimate. logs/<tag>_eval_running.json says one is running ("parallel": the runner keeps counting training time). A failure
    only costs the estimate."""

    def __init__(self):
        self.proc = None
        self.results = []          # this run's estimated Elos, in order (rl/selfplay.py pickup_level_moved)
        self.fresh = False         # a new one since the trainer last looked

    def start(self, model_path, args, log, qos=None):
        self.wait(log)
        self.upd = int(re.search(r"_u(\d+)\.json$", model_path).group(1))
        self.tag, self.log = args.tag, log
        self.flag = os.path.join(ROOT, "logs", "%s_eval_running.json" % args.tag)
        self.out = os.path.join(ROOT, "logs", "sp_eval", "%s_u%d_estimate.out" % (args.tag, self.upd))
        os.makedirs(os.path.dirname(self.out), exist_ok=True)
        self.t0 = time.time()
        with open(self.flag, "w") as fh:
            json.dump({"pid": os.getpid(), "checkpoint": os.path.basename(model_path)[:-5], "started": int(self.t0), "paused": False,
                       "parallel": True, "what": "elo estimate"}, fh)
        cmd = [sys.executable, os.path.join(ROOT, "lab", "ladder.py"), "estimate", "--model", model_path, "--tag", args.tag,
               "--update", str(self.upd), "--ci", str(args.est_ci), "--workers", "3", "--size", str(args.est_size or args.size), "--fg", str(args.est_fg)]
        if qos is not None and not args.est_fg:
            qos.bg()                                                # est_fg 0: it stays in background mode (inherited)
        try:
            self.fh = open(self.out, "w")
            self.proc = subprocess.Popen(cmd, cwd=ROOT, stdout=self.fh, stderr=subprocess.STDOUT)
        finally:
            if qos is not None and not args.est_fg:
                qos.fg()
        log("estimated Elo of %s u%d: started next to the training" % (self.tag, self.upd))

    def poll(self):
        """Logs the result once the running estimate is done (called every update)."""
        if self.proc is not None and self.proc.poll() is not None:
            self._finish()

    def wait(self, log=None):
        if self.proc is not None:
            if self.proc.poll() is None and log:
                log("waiting for the estimated Elo of %s u%d" % (self.tag, self.upd))
            self.proc.wait()
            self._finish()

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(30)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self.proc is not None:
            self._finish(quiet=True)

    def _finish(self, quiet=False):
        self.fh.close()
        self.proc = None
        if os.path.exists(self.flag):
            os.remove(self.flag)
        if quiet:
            return
        try:
            text = open(self.out).read().strip()
            r = json.loads(text.splitlines()[-1])
            self.results.append(float(r["elo"]))
            self.fresh = True
            self.log("estimated Elo of %s u%d: %.0f ± %.0f (GF %.2f, GA %.2f, %d games, %.0f s)" % (
                self.tag, self.upd, r["elo"], 1.96 * r["se"], r["gf"], r["ga"], r["games"], time.time() - self.t0))
            os.remove(self.out)
        except (OSError, ValueError, IndexError, KeyError, TypeError):
            self.log("estimated Elo of %s u%d failed: see %s" % (self.tag, self.upd, os.path.relpath(self.out, ROOT)))


ESTIMATE = Estimate()


def load_human(args, obs_dim, log):
    """The user's recorded decisions for --human_bc (il/dataset.py, lag --human_bc_lag, within --human_bc_ball of the ball, mirrored
    top / bottom as il/train.py does): (train, held out) as dicts of tensors X, move, kick; every 10th match is held out (its
    accuracy is logged per update: does the net play more like the user on the ball?)."""
    from il import dataset
    assert args.obs in ("team", "rank") and obs_dim in (dataset.N_OBS, dataset.N_OBS + 10), "--human_bc needs the team or rank observation"
    d = dataset.load(lag=args.human_bc_lag, obs=args.obs, near_ball=args.human_bc_ball)
    assert len(d["move"]), "--human_bc: no recorded decisions (local/recordings)"
    held = d["match"] % 10 == 9
    out = []
    for sel in (~held, held):
        X, m, k = d["X"][sel], d["move"][sel], d["kick"][sel]
        Xm, mm, km = dataset.mirror(X, m, k)
        out.append({"X": torch.tensor(np.concatenate([X, Xm])), "move": torch.tensor(np.concatenate([m, mm])),
                    "kick": torch.tensor(np.concatenate([k, km]))})
    log("human_bc: %d of the user's decisions within %.0f px of the ball (%d matches, lag %d), %d held out; weight %g" % (
        len(out[0]["move"]) // 2, args.human_bc_ball, len(d["names"]), args.human_bc_lag, len(out[1]["move"]) // 2, args.human_bc))
    return out


def human_loss(actor, h, idx, spec):
    """Cross-entropy of the learner's move and kick on the user's decisions h[idx] (il/train.py's loss), and the move accuracy."""
    z = actor(h["X"][idx])
    m = h["move"][idx]
    ce = F.cross_entropy(z[:, :9], m) + F.binary_cross_entropy_with_logits(z[:, spec.kick], h["kick"][idx])
    return ce, (z[:, :9].argmax(-1) == m).float().mean()


def drop_old_train_states(tag, upd):
    """Only the newest optimizer state is ever read again (a resume starts from the newest checkpoint): the older ones of this run
    go once the new one is written (they were 60% of out_5v5/ckpt). The weights (.pt, .json) stay."""
    for f in glob.glob(os.path.join(CKPT, glob.escape(tag) + "_u*.train_state")):
        b = os.path.basename(f)
        m = re.search(r"_u(\d+)\.train_state$", b)
        if m and b[:m.start()] == tag and int(m.group(1)) < upd:
            try:
                os.remove(f)
            except OSError:
                pass


def compute_gae(rew, val, done, last_v, gamma, lam):
    """GAE advantages [T, E, A] of a rollout: rewards and values [T, E, A], done [T, E] (1: the episode ended after step t, the
    next row is a new episode), last_v [E, A] the value of the state after the last step. A cut-off episode keeps done = 1; its
    value goes into its last reward (--bootstrap_end)."""
    T = rew.shape[0]
    adv = torch.zeros_like(rew)
    gae = torch.zeros_like(rew[0])
    for t in reversed(range(T)):
        nv = last_v if t == T - 1 else val[t + 1]
        nd = (1.0 - done[t]).unsqueeze(-1)
        delta = rew[t] + gamma * nv * nd - val[t]
        gae = delta + gamma * lam * nd * gae
        adv[t] = gae
    return adv


def coop_gae(rew2, val2, free2, done, booted, last_v2, gamma, lam):
    """--coop_adv: GAE of the team-play channel [T, E, A], learned only off the ball. That channel is mostly penalties our player
    nearest the ball never pays (spacing, chase), so a trajectory that ran on through the moment a player becomes the nearest,
    or through an episode's end, would pay it to race to the ball or to end the play. Both are cut, and valued there as if the
    player played on off the ball: + gamma x V2 (of the next state when it reaches the ball; of the last state at an episode's
    end, unless --bootstrap_end already added V2 of the final state: booted [T, E])."""
    rew2 = rew2.clone()
    T = rew2.shape[0]
    d2 = done.unsqueeze(-1).expand_as(rew2).clone()
    if T > 1:
        reach = (free2[:-1] > 0.5) & (free2[1:] < 0.5) & (d2[:-1] < 0.5)   # becomes our player nearest the ball at the next step
        rew2[:-1] += gamma * val2[1:] * reach.float()
        d2[:-1] = torch.maximum(d2[:-1], reach.float())
    ended = (done > 0.5) & (booted < 0.5)
    rew2 += gamma * val2 * ended.unsqueeze(-1).float()
    adv = torch.zeros_like(rew2)
    gae = torch.zeros_like(rew2[0])
    for t in reversed(range(T)):
        nv = last_v2 if t == T - 1 else val2[t + 1]
        nd = 1.0 - d2[t]
        gae = rew2[t] + gamma * nv * nd - val2[t] + gamma * lam * nd * gae
        adv[t] = gae
    return adv


def main():
    ap = parser()
    args = ap.parse_args()
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
    obs_dim = obs_dim_of(args.obs)
    spec = parse_act(args.act) if args.act else ActSpec("dirs9", args.obs == "slots")   # the slots observation: the net calls too
    calls = spec.call
    any_size = args.obs not in ("team", "rank", "legacy")         # slots and every block layout play every size
    assert 1 <= args.size <= 5 and (args.size == 5 or any_size), "sizes below 5 need --obs slots or a block layout"
    scratch = args.start in ("", "scratch")
    rel = lambda p: p if os.path.isabs(p) else os.path.join(ROOT, p)
    opp_paths = [p for p in args.opp_models.split(",") if p]
    league = []
    if args.league > 0:                                             # this machine's strongest placed net players (rl/opponents.py)
        from rl import opponents
        try:
            league = opponents.league_models(args.size, args.league, exclude=[rel(p) for p in opp_paths])
        except Exception as e:                                      # no ratings here: the run goes on without them
            print("league: no players (%s)" % e, flush=True)
        league = [x for x in league if spec.stick or not read_io(x[2])[2].stick]   # a stick net cannot play a 9-direction run
        opp_paths += [x[2] for x in league]
    strong_nets = [(os.path.splitext(os.path.basename(p))[0], load_net(rel(p))) for p in opp_paths]
    load_teacher = lambda p: load_net(rel(p)) if p else None
    teacher, teacher2 = load_teacher(args.teacher), load_teacher(args.teacher2)
    # the environment observation: the learner's layout first, then every other layout a teacher or an opponent reads (each
    # net reads its own columns: cols_of); "team|legacy" / "rank|legacy" are the older "both" / "both_rank"
    env_lays = [args.obs]

    def cols_of(layout):
        if layout == args.obs:
            return slice(0, obs_dim)
        if layout == "team" and args.obs == "rank":                # rank = team + 10: a team net reads the first 46
            return slice(0, obs_dim_of("team"))
        assert args.size == 5 or layout not in ("team", "rank", "legacy"), "a %s net plays 5v5 only" % layout
        if layout not in env_lays:
            env_lays.append(layout)
        o = sum(obs_dim_of(x) for x in env_lays[:env_lays.index(layout)])
        return slice(o, o + obs_dim_of(layout))

    for name, n in strong_nets:
        assert not n.spec.stick or spec.stick, "opponent %s moves with a stick: it cannot play in a 9-direction run" % name
    strong = [(name, n.actor, cols_of(n.layout), n.spec) for name, n in strong_nets]
    t_cols = {id(t): cols_of(t.layout) for t in (teacher, teacher2) if t is not None}
    env_obs = "|".join(env_lays)
    env_obs = {"team|legacy": "both", "rank|legacy": "both_rank"}.get(env_obs, env_obs)
    D_lay = sum(obs_dim_of(x) for x in env_lays)
    assert args.call_coef <= 0 or calls, "call imitation (--call_coef) needs a net that calls (--act ...+call, or --obs slots)"
    T_COL = D_lay if args.call_coef > 0 else None                  # extra env columns after the layouts: the teacher's call,
    moving = bool(args.move_teacher) and (args.move_coef > 0 or args.move_floor > 0 or args.w_follow > 0 or args.scaffold > 0)   # the env's teacher column
    assert args.scaffold <= 0 or args.move_teacher, "--scaffold needs --move_teacher (the rule player who moves the seats)"
    assert not moving or not spec.stick, "--move_teacher: the teacher's moves are 9 directions (a stick net: not supported)"
    MV_COL = D_lay + (T_COL is not None) if moving else None    # then the move teacher's move,
    if args.lineup:
        assert args.mix_seats <= 0 and args.pickup <= 0 and args.opp_n < 0, "--lineup: no --mix_seats, --pickup or --opp_n"
    M_COL = D_lay + (T_COL is not None) + (MV_COL is not None) if args.mix_seats > 0 or args.pickup > 0 or args.lineup else None   # then "the net drives this slot"
    SC_COL = D_lay + (T_COL is not None) + (MV_COL is not None) + (M_COL is not None) if args.scaffold > 0 else None   # then "the scaffold moved this row"
    C0 = D_lay + (T_COL is not None) + (MV_COL is not None) + (M_COL is not None) + (SC_COL is not None)
    D_env = C0 + (CRITIC_DIM if args.critic == "full" else 0)
    L = slice(0, obs_dim)                                           # the learner's columns of the environment observation
    VC = slice(C0, C0 + CRITIC_DIM) if args.critic == "full" else L    # what the critic reads (the full state, or the same)
    for _, n, *_ in strong:
        for p in n.parameters():
            p.requires_grad_(False)
    # every teacher: (net, its columns of the environment observation, KL weight at update 0, update at which it reaches 0, health key)
    teachers = [(t, t_cols[id(t)], c, d, k)
                for t, c, d, k in ((teacher, args.kl_coef, args.kl_decay, "kl_teacher"), (teacher2, args.kl2_coef, args.kl2_decay, "kl_teacher2"))
                if t is not None]
    for t, *_ in teachers:
        for p in t.parameters():
            p.requires_grad_(False)
    config = {**vars(args), "obs_dim": obs_dim, "started": int(time.time())}
    with open(os.path.join(ROOT, "logs", args.tag + "_config.json"), "w") as f:        # read by the live viewer's SETUP page
        json.dump(config, f, indent=1)
    with open(os.path.join(ROOT, "logs", args.tag + "_config_history.jsonl"), "a") as f:   # every (re)start: what changed shows on the RECAP page
        f.write(json.dumps(config) + "\n")

    torch.manual_seed(args.seed)
    np.random.seed(args.seed)
    os.makedirs(CKPT, exist_ok=True)
    logf = open(os.path.join(ROOT, "logs", "selfplay.log"), "a")

    def log(msg):
        line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()

    qos = TrainerQos(args.trainer_fg)
    agent = Agent(obs_dim, args.hidden, obs_name=SLOTS_NAME if args.obs == "slots" else (args.obs if any_size else ""), act=spec,
                  critic_in=CRITIC_DIM if args.critic == "full" else None)
    if not scratch:
        s_in, _, s_spec, _ = read_io(args.start)
        assert s_spec == spec, "--start %s has heads %s, the run %s: start from a net with the same heads (a new kind: " \
            "rl/distill.py, or --start scratch)" % (args.start, s_spec.name, spec.name)
        if args.start.endswith(".pt"):
            w = torch.load(args.start, weights_only=False)["actor.0.weight"].shape[0]
            assert w == args.hidden, "--hidden %d but the start checkpoint is %d wide" % (args.hidden, w)
        load_padded(agent, args.start, fresh_critic=True)
    # --coop_adv: the team-play channel's own value head (training only: kept in the .train_state, never in the net's file)
    critic2 = mlp([agent.critic[0].in_features, args.hidden, args.hidden, 1]) if args.coop_adv > 0 else None
    opt = torch.optim.Adam(list(agent.parameters()) + (list(critic2.parameters()) if critic2 is not None else []), lr=args.lr)
    value2 = (lambda o: critic2(o).squeeze(-1)) if critic2 is not None else None
    human = None
    if args.human_bc > 0:
        assert not spec.stick, "--human_bc: the user's moves are 9 directions (a stick net: not supported)"
        human = load_human(args, obs_dim, log)
    baseline = load_net(args.baseline) if args.baseline else (copy.deepcopy(agent) if scratch else load_net(args.start))
    if not hasattr(baseline, "layout"):
        baseline.layout = args.obs
    assert baseline.sizes[0] == obs_dim and baseline.spec == spec, "the frozen benchmark must read the learner's observation and have its heads"
    for p in baseline.parameters():
        p.requires_grad_(False)
    pool = [copy.deepcopy(baseline.actor.state_dict())]           # opponent pool: baseline first, then snapshots
    warm = 30                                                      # lr warm-up (updates) for a fresh optimizer
    state_path = args.start[:-3] + ".train_state" if args.start.endswith(".pt") else ""
    if args.start_update > 0 and scratch:
        raise SystemExit("a resume needs --start (the checkpoint to continue from)")
    if args.start_update > 0 and state_path and os.path.exists(state_path):     # faithful resume: same Adam moments and opponent pool
        saved = torch.load(state_path, weights_only=False)
        opt.load_state_dict(saved["opt"])
        if critic2 is not None and "critic2" in saved:
            critic2.load_state_dict(saved["critic2"])
        pool = [pool[0]] + saved.get("pool", [])[1:]
        warm = 0
        if "torch_rng" in saved:                                    # the same random draws as without the restart
            torch.set_rng_state(saved["torch_rng"])
            np.random.set_state(saved["np_rng"])
    NSLOT = 4
    snap_nets = [Agent(obs_dim, args.hidden, act=spec).actor for _ in range(NSLOT)]     # learner snapshots (slots 1-3)
    for n in snap_nets:
        for p in n.parameters():
            p.requires_grad_(False)
    slot_net, slot_cols, slot_name, slot_spec = [baseline.actor] * NSLOT, [L] * NSLOT, ["bench"] * NSLOT, [spec] * NSLOT
    strong_res = {name: deque(maxlen=60) for name, *_ in strong}
    if args.start_update > 0 and state_path and os.path.exists(state_path):
        for name, xs in torch.load(state_path, weights_only=False).get("strong_res", {}).items():
            if name in strong_res:
                strong_res[name].extend(xs)

    def pfsp_pick():
        w = np.array([(1.0 - (np.mean(strong_res[n]) / 3.0 if strong_res[n] else 0.5)) ** 2 + 0.05 for n, *_ in strong])
        return strong[np.random.choice(len(strong), p=w / w.sum())]

    def assign_slots():
        slot_net[0], slot_cols[0], slot_name[0], slot_spec[0] = baseline.actor, L, "bench", spec   # slot 0: the frozen benchmark
        for k in range(1, NSLOT):
            if strong and np.random.rand() < args.pfsp:
                name, net, cols, sp = pfsp_pick()
                slot_net[k], slot_cols[k], slot_name[k], slot_spec[k] = net, cols, "strong:" + name, sp
            else:
                snap_nets[k].load_state_dict(pool[np.random.randint(len(pool))])
                slot_net[k], slot_cols[k], slot_name[k], slot_spec[k] = snap_nets[k], L, "league", spec

    assign_slots()
    if args.league > 0:
        log("league (--league %d): %s" % (args.league, ", ".join("%s %.0f" % (pid, elo) for pid, elo, _ in league)
                                           or "no placed net player of this size yet (python3 -m elo status)"))

    cfg_rule, cfg_self = make_cfgs(args, log)
    cfg_rule["obs"], cfg_rule["act"] = env_obs, spec.name
    if cfg_self is not None:
        cfg_self["obs"], cfg_self["act"] = env_obs, spec.name
    er = VecEnv(workers=args.workers_rule, envs_per_worker=args.envs_per_worker, log_path="logs/rl_workers_rule.log")
    es = VecEnv(workers=args.workers_self, envs_per_worker=args.envs_per_worker,
                log_path="logs/rl_workers_self.log") if cfg_self is not None and args.workers_self > 0 else None
    try:
        seed0 = args.seed + 7919 * args.start_update                # a resume plays new matches, not the first ones again
        er.configure(cfg_rule, seed=seed0)
        if es is not None:
            es.configure(cfg_self, seed=seed0 + 1)
        qos.fg()                                                    # the workers are started (in background mode): see TrainerQos
        Er, Es = er.E, (es.E if es is not None else 0)
        E, A, D, T = Er + Es, args.size, D_env, args.rollout
        W = spec.wire                                               # numbers per action: move (1, a stick 2), kick (, call)
        slot_of = np.arange(Es) * NSLOT // max(Es, 1)              # envs of the self group -> opponent slot
        log("selfplay start | rule envs %d, self envs %d (opp slots %d, slot 0 = frozen benchmark) | lr %g | rewards pass %.2f/%.2f/-%.2f space %.3f kick %.3f" % (
            Er, Es, NSLOT, args.lr, args.w_pass_prog, args.w_pass_ok, args.w_pass_fail, args.w_space, args.w_kick))

        obs_r = torch.from_numpy(er.step(np.zeros((Er, A, W), np.float32))[0].copy())
        obs_s = torch.from_numpy(es.step(np.zeros((Es, 2 * A, W), np.float32))[0].copy()) if es is not None else torch.zeros(0, 2 * A, D)
        stats = {"rule": deque(maxlen=200), "bench": deque(maxlen=120), "league": deque(maxlen=200), "goal": deque(maxlen=400),
                 "puzzle": deque(maxlen=400),                       # puzzles / danger replays: 1 we scored first, 0 they did or nobody
                 "cut": deque(maxlen=400),                         # share of episodes cut by the max_steps cap (not the whistle)
                 "pickup": deque(maxlen=200)}                       # pickup matches: the learner side's points
        # a result bonus (--w_win / --w_draw) makes the whistle a real end: then only the step cap is a cut-off
        boot_kinds = (TRUNC_CAP,) if args.w_win or args.w_draw else (TRUNC_WHISTLE, TRUNC_CAP)
        t_start = time.time()
        ent = torch.tensor(0.0)
        scaff_now = scaffold_p(args, args.start_update + 1)
        goal_now = goal_for_at(args, args.start_update + 1)
        for upd in range(args.start_update + 1, args.updates + 1):
            if goal_for_at(args, upd) != goal_now:                  # the goal fade
                goal_now = goal_for_at(args, upd)
                er.set_goal_for(goal_now)
                if es is not None:
                    es.set_goal_for(goal_now)
            if SC_COL is not None and scaffold_p(args, upd) != scaff_now:      # the hand-back: from the next episodes on
                scaff_now = scaffold_p(args, upd)
                er.set_scaffold(scaff_now)
                if es is not None:
                    es.set_scaffold(scaff_now)
            for g in opt.param_groups:                     # warm-up: a fresh Adam must not shake a converged policy
                g["lr"] = args.lr * (min(1.0, (upd - args.start_update) / warm) if warm else 1.0)
            if upd % args.snapshot_every == 0:
                pool.append(copy.deepcopy(agent.actor.state_dict()))
                pool = [pool[0]] + pool[1:][-8:]
            if upd == args.start_update + 1 or upd % args.resample_every == 0:
                assign_slots()
            b_obs = torch.zeros(T, E, A, D)
            b_a = torch.zeros(T, E, A, W)                  # the learner's actions (Policy.sample: move, kick, (call))
            b_lp = torch.zeros(T, E, A)
            b_rew = torch.zeros(T, E, A)
            b_done = torch.zeros(T, E)
            b_val = torch.zeros(T, E, A)
            b_rew2 = torch.zeros(T, E, A) if critic2 is not None else None     # --coop_adv: the team-play channel
            b_val2 = torch.zeros(T, E, A) if critic2 is not None else None
            b_free2 = torch.zeros(T, E, A) if critic2 is not None else None    # 1 = that action was chosen off the ball
            b_boot2 = torch.zeros(T, E) if critic2 is not None else None       # 1 = a cut-off episode valued on (V2 of its final state)
            t0 = time.time()
            torch.set_num_threads(1)                      # tiny batches: extra threads only steal CPU from the env workers
            for t in range(T):
                obs_L = torch.cat([obs_r, obs_s[:, :A]], 0)                    # [E, A, D] learner observations
                with torch.no_grad():
                    ar_, lpr_ = agent.act(obs_r[..., L])
                    vr_ = agent.value(obs_r[..., VC])
                er.step_async(ar_.numpy())                                       # rule workers simulate while we infer the self group
                with torch.no_grad():
                    as_, lps_ = agent.act(obs_s[:, :A, L])
                    vs_ = agent.value(obs_s[:, :A, VC])
                    oa = torch.zeros(Es, A, W)
                    for sl in range(NSLOT):
                        idx = np.nonzero(slot_of == sl)[0]
                        if len(idx) == 0:
                            continue
                        net_ = slot_net[sl]
                        pol = Policy(net_(obs_s[idx, A:][..., slot_cols[sl]]), slot_spec[sl], getattr(net_, "log_std", None))
                        oa[idx] = to_wire(pol.sample(), slot_spec[sl], spec)     # a 9-direction opponent in a stick run: unit vectors
                a, lp, v = (torch.cat([x, y], 0) for x, y in ((ar_, as_), (lpr_, lps_), (vr_, vs_)))
                if es is not None:
                    es.step_async(torch.cat([as_, oa], 1).numpy())
                nr = er.step_wait()
                ns = es.step_wait() if es is not None else None
                b_obs[t], b_a[t], b_lp[t], b_val[t] = obs_L, a, lp, v
                if critic2 is not None:
                    with torch.no_grad():
                        b_val2[t] = value2(obs_L[..., VC])
                    b_rew2[t] = torch.from_numpy(np.concatenate([er.rew2[:, :A]] + ([es.rew2[:, :A]] if ns else []), 0).copy())
                    b_free2[t] = torch.from_numpy(np.concatenate([er.free2[:, :A]] + ([es.free2[:, :A]] if ns else []), 0).copy())
                b_rew[t] = torch.from_numpy(np.concatenate([nr[1][:, :A]] + ([ns[1][:, :A]] if ns else []), 0).copy())
                cut = [(i, f) for i, f in nr[5].items() if nr[4][i] in boot_kinds]
                cut += [(Er + i, f[:A]) for i, f in ns[5].items() if ns[4][i] in boot_kinds] if ns else []
                stats["cut"].extend(int(x) == TRUNC_CAP for x in list(nr[4][nr[2]]) + (list(ns[4][ns[2]]) if ns else []))
                if args.bootstrap_end and cut:                      # a cut-off episode is valued on: + gamma * V(its last state)
                    with torch.no_grad():
                        vf = agent.value(torch.from_numpy(np.stack([f for _, f in cut]))[..., VC])
                    for (i, _), vi in zip(cut, vf):
                        b_rew[t, i] += args.gamma * vi
                    if critic2 is not None:
                        with torch.no_grad():
                            vf2 = value2(torch.from_numpy(np.stack([f for _, f in cut]))[..., VC])
                        for (i, _), vi in zip(cut, vf2):
                            b_rew2[t, i] += args.coop_gamma * vi
                            b_boot2[t, i] = 1.0
                dn = np.concatenate([nr[2]] + ([ns[2]] if ns else []))
                b_done[t] = torch.from_numpy(dn.astype(np.float32))
                short = (OUT_GOAL, OUT_CONCEDED, OUT_TIMEOUT)            # a puzzle or a danger replay in a match run
                for i in np.nonzero(nr[2])[0]:
                    if int(nr[3][i]) == OUT_DRILL:                  # a drill: counted by the envs (drill_stats, the terms log)
                        continue
                    if args.opp_mode != "none" and int(nr[3][i]) in short:
                        stats["puzzle"].append(1.0 if int(nr[3][i]) == OUT_GOAL else 0.0)
                    elif args.opp_mode == "none":
                        stats["goal"].append(1.0 if int(nr[3][i]) == OUT_GOAL else 0.0)
                    else:
                        stats["rule"].append(pts(int(nr[3][i])))
                for i in (np.nonzero(ns[2])[0] if ns else []):
                    if int(ns[3][i]) in short:
                        stats["puzzle"].append(1.0 if int(ns[3][i]) == OUT_GOAL else 0.0)
                        continue
                    p_ = pts(int(ns[3][i]))
                    who = slot_name[slot_of[i]]
                    if who.startswith("strong:"):
                        strong_res[who[7:]].append(p_)
                    else:
                        (stats["bench"] if who == "bench" else stats["league"]).append(p_)
                obs_r = torch.from_numpy(nr[0].copy())
                if ns:
                    obs_s = torch.from_numpy(ns[0].copy())
            t_sim = time.time() - t0
            ESTIMATE.poll()
            if args.pickup > 0 and ESTIMATE.fresh:
                ESTIMATE.fresh = False
                pickup_level_moved(args, er, log)
            sums, n_steps = {}, 0
            for venv in [er] + ([es] if es is not None else []):                               # what the reward was made of in this update (shown by the viewer's INSIGHT page)
                got, n = venv.terms()
                n_steps += n
                for k, v in got.items():
                    sums[k] = sums.get(k, 0.0) + v
            drills = er.take_drills()
            n_pk, pts_pk = er.take_pickup()
            if n_pk:
                stats["pickup"].extend([pts_pk / n_pk] * n_pk)
            if n_steps:
                with open(os.path.join(ROOT, "logs", args.tag + "_terms.jsonl"), "a") as tf:
                    tf.write(json.dumps({"upd": upd, "terms": {k: v / n_steps for k, v in sums.items()},
                                         **({"drills": drill_shares(drills)} if drills else {})}) + "\n")

            with torch.no_grad():
                last_v = agent.value(torch.cat([obs_r, obs_s[:, :A]], 0)[..., VC])
            adv = compute_gae(b_rew, b_val, b_done, last_v, args.gamma, args.lam)
            ret = adv + b_val
            f_obs = b_obs.reshape(-1, D)
            f_a, f_lp = b_a.reshape(-1, W), b_lp.reshape(-1)
            f_adv, f_ret = adv.reshape(-1), ret.reshape(-1)
            if critic2 is not None:                                 # --coop_adv: the team-play channel, its own short horizon
                with torch.no_grad():
                    last_v2 = value2(torch.cat([obs_r, obs_s[:, :A]], 0)[..., VC])
                adv2 = coop_gae(b_rew2, b_val2, b_free2, b_done, b_boot2, last_v2, args.coop_gamma, args.lam)
                f_adv2, f_ret2, f_free2 = adv2.reshape(-1), (adv2 + b_val2).reshape(-1), b_free2.reshape(-1)
            else:
                f_adv2 = f_ret2 = f_free2 = torch.zeros_like(f_adv)
            if M_COL is not None:                                   # mixed seats: only the slots the net drove are learned from
                keep = f_obs[:, M_COL] > 0.5
                f_obs, f_a, f_lp, f_adv, f_ret, f_adv2, f_ret2, f_free2 = (y[keep] for y in (f_obs, f_a, f_lp, f_adv, f_ret, f_adv2, f_ret2, f_free2))
            own = f_obs[:, SC_COL] < 0.5 if SC_COL is not None else None   # the rows the net moved (not the scaffold)
            if own is not None and int(own.sum()) > 1:
                f_adv = (f_adv - f_adv[own].mean()) / (f_adv[own].std() + 1e-8)
            else:
                f_adv = (f_adv - f_adv.mean()) / (f_adv.std() + 1e-8)
            if critic2 is not None:                                 # each channel normalised on its own, then together. The team-play
                fm = f_free2 > 0.5                                  # one only where the player decided off the ball: our player
                if fm.sum() > 1:                                    # nearest it is judged on the match alone (on every row, a pass,
                    a2 = (f_adv2 - f_adv2[fm].mean()) / (f_adv2[fm].std() + 1e-8)   # which ends the open / spacing terms, was unlearned)
                    f_adv = f_adv + args.coop_adv * a2 * fm.float()
                f_adv = (f_adv - f_adv.mean()) / (f_adv.std() + 1e-8)
            if args.adv_shuffle:                                    # diagnostic: advantages carry no signal (no-signal control)
                f_adv = f_adv[torch.randperm(f_adv.numel())]
            n = f_obs.shape[0]
            t1 = time.time()
            torch.set_num_threads(args.learn_threads)
            f_val = b_val.reshape(-1)
            if M_COL is not None:
                f_val = f_val[keep]
            health = {"kl": [], "clipfrac": [], "vloss": [], "pg": [], "gradnorm": [], "gradnorm_actor": [], "gradnorm_critic": [], "ent_move": [], "ent_kick": [], "ent_call": [], "kl_teacher": [], "kl_teacher2": [], "ce_call": [], "call_agree": [], "bc_ce": [], "bc_acc": [],
                      "ce_move": [], "move_agree": [], "move_rows": [], "vloss2": [], "scaff_rows": []}
            kl_ws = [c * max(0.0, 1.0 - upd / max(d, 1)) for _, _, c, d, _ in teachers]
            kl_w = kl_ws[0] if teachers and teacher is not None else 0.0
            kl2_w = kl_ws[-1] if teacher2 is not None else 0.0
            bc_w = args.human_bc * max(0.0, 1.0 - upd / max(args.human_bc_decay, 1)) if human is not None else 0.0
            critic_only = upd <= args.vf_warmup                 # critic warm-up: the actor stays as it is while the fresh critic learns
            call_w = args.call_coef * (max(0.0, 1.0 - upd / args.call_decay) if args.call_decay > 0 else 1.0) if args.call_coef > 0 else 0.0
            move_w = (args.move_floor + (args.move_coef - args.move_floor) * max(0.0, 1.0 - upd / max(args.move_decay, 1))
                      if args.move_coef > args.move_floor else args.move_floor) if MV_COL is not None else 0.0
            ev = 1.0 - float((f_ret - f_val).var() / (f_ret.var() + 1e-8))      # explained variance of the critic (before this update)
            for _ in range(args.epochs):
                perm = torch.randperm(n)
                for s in range(0, n, args.minibatch):
                    idx = perm[s:s + args.minibatch]
                    x = f_obs[idx]
                    z = agent.actor(x[:, L])
                    pol = Policy(z, spec, getattr(agent.actor, "log_std", None))
                    dk, dc = pol.kick, pol.call
                    lp = pol.log_prob(f_a[idx])
                    ratio = torch.exp(lp - f_lp[idx])
                    pgr = -torch.min(ratio * f_adv[idx], torch.clamp(ratio, 0.8, 1.2) * f_adv[idx])
                    vl = 0.5 * (agent.value(x[:, VC]) - f_ret[idx]).pow(2).mean()   # the value: every row, the scaffold's too
                    if SC_COL is not None:                          # the policy: only the rows the net moved itself
                        pm = (x[:, SC_COL] < 0.5).float()
                        npm = pm.sum().clamp(min=1.0)
                        health["scaff_rows"].append(float(1.0 - pm.mean()))
                        pg = (pgr * pm).sum() / npm
                        ent = (pol.ent_move().reshape(-1) * pm).sum() / npm + (dk.entropy().reshape(-1) * pm).sum() / npm
                    else:
                        pg = pgr.mean()
                        ent = pol.ent_move().mean() + dk.entropy().mean()
                    loss = pg + 0.5 * vl - args.ent * ent
                    if critic2 is not None:                         # the team-play channel's value head
                        vl2 = 0.5 * (value2(x[:, VC]) - f_ret2[idx]).pow(2).mean()
                        loss = loss + 0.5 * vl2
                        health["vloss2"].append(float(vl2.detach()))
                    cem = None
                    if MV_COL is not None:                          # off-ball move imitation: the move the rule teacher would make
                        mt = x[:, MV_COL].long()
                        mk = mt >= 0
                        health["move_rows"].append(float(mk.float().mean()))
                        if bool(mk.any()):
                            zm = z[mk][:, :9]
                            if args.move_last:                      # soft copy: the last layer only, on detached features
                                zl = agent.actor[-1](agent.actor[:-1](x[mk][:, L]).detach())[:, :9]
                            else:
                                zl = zm
                            cer = F.cross_entropy(zl, mt[mk], reduction="none")
                            cem = cer.mean()
                            if args.move_cap > 0:                   # soft copy: a sure-of-another-move row pulls gently
                                cem = (cer * (args.move_cap / cer.detach().clamp(min=args.move_cap))).mean()
                            health["ce_move"].append(float(cer.detach().mean()))
                            health["move_agree"].append(float((zm.argmax(-1) == mt[mk]).float().mean()))
                        if args.move_anchor > 0 and bool((~mk).any()) and not critic_only:   # soft copy: the play on the ball stays the start net's
                            with torch.no_grad():
                                za = baseline.actor(x[~mk][:, L])
                            kla = teacher_loss(z[~mk], spec, None, za, spec, None)
                            health.setdefault("kl_anchor", []).append(float(kla.detach()))
                            loss = loss + args.move_anchor * kla
                    if dc is not None:                              # the call head: its own coefficient (--ent_call), --ent by default
                        loss = loss - (args.ent if args.ent_call is None else args.ent_call) * dc.entropy().mean()
                    for (t, cols, _, _, key), w in zip(teachers, kl_ws):   # kickstarting: stay close to each teacher's moves and kick
                        with torch.no_grad():
                            zt = t.actor(x[:, cols])
                        klt = teacher_loss(z, spec, getattr(agent.actor, "log_std", None), zt, t.spec, getattr(t.actor, "log_std", None))
                        health[key].append(float(klt.detach()))
                        if w > 0:
                            loss = loss + w * klt
                    if human is not None:                           # the user's decisions on the ball (--human_bc)
                        hi = torch.randint(len(human[0]["move"]), (args.human_bc_batch,))
                        bce, bacc = human_loss(agent.actor, human[0], hi, spec)
                        health["bc_ce"].append(float(bce.detach()))
                        health["bc_acc"].append(float(bacc))
                        if bc_w > 0:
                            loss = loss + bc_w * bce
                    if critic_only:
                        loss = 0.5 * vl + (0.5 * vl2 if critic2 is not None else 0.0)
                    ce = None
                    if args.call_coef > 0 and dc is not None:         # call imitation: the call the seat's rule player would make
                        tgt = x[:, T_COL].long()
                        mk = tgt >= 0
                        if bool(mk.any()):
                            # only the call outputs learn it: the last layer's call rows on features detached from the trunk,
                            # so the imitation cannot move the moves or the kick (at weight 1.0 through the whole net it made
                            # imt_s7 stop kicking)
                            zc = agent.actor[-1](agent.actor[:-1](x[mk][:, L]).detach())[:, spec.calls]
                            ce = F.cross_entropy(zc, tgt[mk])
                            health["ce_call"].append(float(ce.detach()))
                            health["call_agree"].append(float((zc.argmax(-1) == tgt[mk]).float().mean()))
                    soft = None
                    if cem is not None and move_w > 0 and not critic_only and args.move_sgd > 0:
                        a_ps = list(agent.actor.parameters())       # its gradient now, before the PPO step changes the weights
                        gs = torch.autograd.grad(cem, a_ps, retain_graph=True, allow_unused=True)
                        gs = [torch.zeros_like(q) if g is None else g for q, g in zip(a_ps, gs)]
                        soft = (a_ps, gs, float(torch.sqrt(sum((g * g).sum() for g in gs))))
                    opt.zero_grad()
                    imitate = cem is not None and move_w > 0 and not critic_only and not args.move_sgd > 0
                    loss.backward(retain_graph=imitate)
                    gn_a = float(nn.utils.clip_grad_norm_(agent.actor.parameters(), 0.5 if args.clip_split else float("inf")))
                    gn_c = float(nn.utils.clip_grad_norm_(agent.critic.parameters(), 0.5 if args.clip_split else float("inf")))
                    gn = (gn_a ** 2 + gn_c ** 2) ** 0.5
                    if not args.clip_split:                         # one clip over both nets (runs before --clip_split)
                        nn.utils.clip_grad_norm_(agent.parameters(), 0.5)
                    if critic2 is not None:
                        nn.utils.clip_grad_norm_(critic2.parameters(), 0.5)
                    if imitate:                                     # the move imitation: its own gradient, clipped to 0.5 x move_w
                        a_ps = list(agent.actor.parameters())       # and added after the PPO clip, so it never shrinks the PPO step
                        g_ppo = [None if q.grad is None else q.grad.clone() for q in a_ps]   # (inside one clip, it starved PPO:
                        for q in a_ps:                              # dbg_coopT 2026-12-13, points vs rules 2.98 -> 1.21 by u65)
                            q.grad = None
                        cem.backward()
                        health.setdefault("gradnorm_move", []).append(float(nn.utils.clip_grad_norm_(a_ps, 0.5 * move_w)))
                        for q, g in zip(a_ps, g_ppo):
                            if g is not None:
                                q.grad = g if q.grad is None else q.grad + g
                    if ce is not None and call_w > 0 and not critic_only:                 # added after the clip: it does not shrink the PPO step
                        (call_w * ce).backward()
                    opt.step()
                    if soft is not None:                            # soft copy: a plain step outside Adam, after the PPO step
                        a_ps, gs, gnm = soft
                        health.setdefault("gradnorm_move", []).append(gnm)
                        sc = args.move_sgd * move_w / max(gnm, 1.0)
                        with torch.no_grad():
                            for q, g in zip(a_ps, gs):
                                q.add_(g, alpha=-sc)
                    health["kl"].append(float((f_lp[idx] - lp).mean().detach()))                  # approx KL(old || new)
                    health["clipfrac"].append(float(((ratio - 1.0).abs() > 0.2).float().mean().detach()))
                    health["vloss"].append(float(vl.detach()))
                    health["pg"].append(float(pg.detach()))
                    health["gradnorm"].append(gn)
                    health["gradnorm_actor"].append(gn_a)
                    health["gradnorm_critic"].append(gn_c)
                    health["ent_move"].append(float(pol.ent_move().mean().detach()))
                    if spec.stick:
                        health.setdefault("stick_std", []).append(float(agent.actor.log_std.exp().mean().detach()))
                    health["ent_kick"].append(float(dk.entropy().mean().detach()))
                    if dc is not None:
                        health["ent_call"].append(float(dc.entropy().mean().detach()))
            t_learn = time.time() - t1
            bc_val = {}
            if human is not None:                                   # held-out matches: how the net plays the user's situations
                with torch.no_grad():
                    vi = torch.arange(0, len(human[1]["move"]), max(1, len(human[1]["move"]) // 20000))
                    vce, vacc = human_loss(agent.actor, human[1], vi, spec)
                bc_val = {"bc_w": bc_w, "bc_ce_val": float(vce), "bc_acc_val": float(vacc)}
            with open(os.path.join(ROOT, "logs", args.tag + "_ppo.jsonl"), "a") as pf:      # PPO health, shown by the viewer's TRAINING page
                pf.write(json.dumps({"upd": upd, "ev": ev, **({"goal_for": goal_now} if args.goal_for_end >= 0 else {}), "kl_w": kl_w, "kl2_w": kl2_w, "critic_only": critic_only, "call_w": call_w, "move_w": move_w, **bc_val, **{k: float(np.mean(v)) for k, v in health.items() if v}}) + "\n")

            if upd % args.log_every == 0 or upd == args.start_update + 1:
                f = lambda d: ("%.2f(%d)" % (np.mean(d), len(d))) if d else "-"
                m2 = lambda d: float("%.2f" % np.mean(d)) if d else None
                dps, elapsed = 2 * T * Er / t_sim, time.time() - t_start
                log("sp upd %d %s | pts/m vs rules %s | pickups %s | goal rate %s | vs frozen benchmark %s | vs league %s | rew/step %.4f | ent %.2f | pool %d | "
                    "%.0f dec/s sim %.1fs learn %.1fs | %.0fs" % (upd, "%dv%d" % (A, 0 if args.opp_mode == "none" else (args.opp_n if 0 <= args.opp_n < A else A)), f(stats["rule"]), f(stats["pickup"]), f(stats["goal"]), f(stats["bench"]), f(stats["league"]),
                                                              b_rew.mean().item(), ent.item(), len(pool), dps,
                                                              t_sim, t_learn, elapsed))
                with open(os.path.join(ROOT, "logs", args.tag + "_train.jsonl"), "a") as tf:     # the same numbers for lab/tracker.py train_rows
                    tf.write(json.dumps({"clock": time.strftime("%H:%M:%S"), "upd": upd, "size": A, "rules": m2(stats["rule"]), "n_rules": len(stats["rule"]),
                                         "goal_rate": m2(stats["goal"]), "cut": m2(stats["cut"]), "puzzle": m2(stats["puzzle"]),
                                         "pickup": m2(stats["pickup"]), "n_pickup": len(stats["pickup"]), "pickup_level": round(PICKUP["level"]) if PICKUP["level"] else None,
                                         "bench": m2(stats["bench"]), "league": m2(stats["league"]), "rew": float("%.4f" % b_rew.mean().item()),
                                         "ent": float("%.2f" % ent.item()), "dps": int("%.0f" % dps), "sim": float("%.1f" % t_sim),
                                         "learn": float("%.1f" % t_learn), "elapsed": int("%.0f" % elapsed)}) + "\n")
            if strong and upd % (args.log_every * 5) == 0:
                log("strong opponents (pts/match, last 60): " + ", ".join("%s %s" % (n, ("%.2f(%d)" % (np.mean(r), len(r))) if r else "-") for n, r in strong_res.items()))
            if upd % args.ckpt_every == 0:
                # each file whole or not at all, and the .pt last: the runner resumes from the newest .pt, whose optimizer state
                # and game JSON are then always there
                stem = os.path.join(CKPT, "%s_u%d" % (args.tag, upd))
                path = stem + ".json"
                torch.save({"opt": opt.state_dict(), "pool": pool, "torch_rng": torch.get_rng_state(), "np_rng": np.random.get_state(),
                            "strong_res": {k: list(v) for k, v in strong_res.items()},
                            **({"critic2": critic2.state_dict()} if critic2 is not None else {})}, stem + ".train_state.tmp")
                os.replace(stem + ".train_state.tmp", stem + ".train_state")
                with open(path + ".tmp", "w") as fh:
                    json.dump(agent.to_game_dict(), fh)
                os.replace(path + ".tmp", path)
                torch.save(agent.state_dict(), stem + ".pt.tmp")
                os.replace(stem + ".pt.tmp", stem + ".pt")
                drop_old_train_states(args.tag, upd)
                if args.eval_every > 0 and upd % args.eval_every == 0:
                    eval_blocking(path, "%s_u%d" % (args.tag, upd), args, log, qos=qos)
                elif args.fast_every > 0 and upd % args.fast_every == 0:
                    eval_blocking(path, "%s_u%d" % (args.tag, upd), args, log, "fast", qos=qos)
        ESTIMATE.wait(log)                                          # the runner picks the best checkpoint from every estimate
        log("selfplay finished")
    finally:
        ESTIMATE.stop()
        er.close()
        if es is not None:
            es.close()


if __name__ == "__main__":
    main()
