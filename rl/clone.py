"""Clone a rule player into a net, one seat of a side: the start of a role net (rl/selfplay.py --lineup). A net that learned to play
alone always runs to the ball, and a cost for leaving its place hardly unlearns that (keeper smoke runs, 2026-12-15); a rule player
already stands where his seat belongs.

The player sits in --seat of a side of copies of --mates, against the rule teams and (--swarm) copies of the swarming nets; every
decision of his is a label: the move (9 directions) and the kick. First he plays himself, then in --rounds further rounds the net
plays and he only says what he would have done there (so the net also sees its own mistakes). The critic starts fresh: give the run
a few critic-only updates (--vf_warmup).

  python3 rl/clone.py --player yaw_boateng --seat 0 --out out_5v5/ckpt/yaw_keeper_w256.pt"""
import argparse
import json
import os
import sys
from multiprocessing import get_context

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np                                                   # noqa: E402

OBS = "me+ball+ball_rel+goals+mates+opps+flags+clock+score"


def _match(job):
    """One match: (features, moves, kicks) of the seat's decisions. job: seed, size, player, mates, swarm, seat, obs, net's layers or None."""
    seed, size, pid, mates, swarm, seat, obs, net = job
    from rl.env import DIRS, dir_index
    from soccer.ai import rules
    from soccer.ai.nets.obs import features_blocks, parse_blocks
    from soccer.core.act import Act
    from soccer.core.public import ENDED, PLAYING
    from soccer.game import MatchConfig, new_match
    from soccer.game.data import database
    from soccer.game.teams import Team
    db = database()

    def side(tid, ids):
        t = Team({"id": tid, "name": tid, "lineup": ids})
        t.players = [db.players[i] for i in ids]
        return t
    rng = np.random.default_rng(seed)
    teams = sorted((t for t in db.teams.values() if t.can_play(size) and t.kinds() == ["rules"] and not t.custom), key=lambda t: t.id)
    ids = [mates] * size
    ids[seat] = pid
    c = MatchConfig()
    c.pitch, c.team_size, c.duration, c.match_seed = db.pitches["arena"], size, 60.0, seed
    c.teams = [side("clone", ids), side("swarm", [swarm[seed % len(swarm)]]) if swarm and seed % 2 else teams[int(rng.integers(len(teams)))]]
    m = new_match(c)
    me = m.team_lists[0][seat]
    guide = rules.make(db.players[pid], me.brain_seed)
    blocks, X, Y, K = parse_blocks(obs), [], [], []

    class Seat:
        batch = None

        def decide(self, view, b):
            r = guide.decide(view, b)
            s = view.attack_dir(b.team)
            x = features_blocks(view, b, blocks)
            if m.state == PLAYING:
                X.append(x)
                Y.append(dir_index(complex(r.dir.real * s, r.dir.imag)))
                K.append(bool(r.kick))
            if net is None:
                return r
            h = np.asarray(x, np.float32)
            for q, (w, bias) in enumerate(net):
                h = w @ h + bias
                if q < len(net) - 1:
                    h = np.maximum(h, 0.0)
            d = DIRS[int(np.argmax(h[:9] + rng.gumbel(size=9)))]
            d = d / max(abs(d), 1e-9)
            return Act(complex(d.real * s, d.imag), rng.random() < 1.0 / (1.0 + np.exp(-h[9])))
    me.brain, me.batch = Seat(), None
    while m.state != ENDED and m.tick < 60 * 60 * 3:
        m.step()
    return np.asarray(X, np.float32), np.asarray(Y, np.int64), np.asarray(K, np.float32)


def fit(agent, X, Y, K, epochs, lr, torch):
    F = torch.nn.functional
    opt = torch.optim.Adam(agent.actor.parameters(), lr=lr)
    n, bs = len(X), 4096
    for e in range(epochs):
        for g in opt.param_groups:
            g["lr"] = lr * (1.0 - e / epochs)
        p = torch.randperm(n)
        for i in range(0, n - bs + 1, bs):
            j = p[i:i + bs]
            z = agent.actor(X[j])
            loss = F.cross_entropy(z[:, :9], Y[j]) + F.binary_cross_entropy_with_logits(z[:, 9], K[j], pos_weight=torch.tensor(4.0))
            opt.zero_grad()
            loss.backward()
            opt.step()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--player", default="yaw_boateng", help="the rule player to clone")
    ap.add_argument("--mates", default="yaw_boateng", help="who sits in the other seats")
    ap.add_argument("--swarm", default="emeka_villa,enes_arrieta", help="players whose copies are the opponents in half of the matches")
    ap.add_argument("--seat", type=int, default=0)
    ap.add_argument("--size", type=int, default=3)
    ap.add_argument("--hidden", type=int, default=256)
    ap.add_argument("--matches", type=int, default=240, help="per round")
    ap.add_argument("--rounds", type=int, default=2, help="rounds in which the net plays and the player only labels")
    ap.add_argument("--epochs", type=int, default=12, help="per round")
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    import torch
    from rl.agent import Agent
    torch.manual_seed(args.seed)
    from soccer.ai.nets.obs import parse_blocks                      # noqa: F401  (a bad layout fails here)
    swarm, net, data, agent = [x for x in args.swarm.split(",") if x], None, [], None
    with get_context("spawn").Pool(args.jobs) as pool:
        for r in range(args.rounds + 1):
            jobs = [(args.seed * 100000 + r * 1000 + q, args.size, args.player, args.mates, swarm, args.seat, OBS, net) for q in range(args.matches)]
            res = pool.map(_match, jobs, chunksize=4)
            cut = len(res) * 9 // 10
            data.append([np.concatenate([x[k] for x in res[:cut]]) for k in range(3)])
            X, Y, K = (torch.tensor(np.concatenate([d[k] for d in data])) for k in range(3))
            Xv, Yv, Kv = (torch.tensor(np.concatenate([x[k] for x in res[cut:]])) for k in range(3))
            if agent is None:
                agent = Agent(X.shape[1], args.hidden, obs_name=OBS, act="dirs9+kick")
            fit(agent, X, Y, K, args.epochs, 2e-3, torch)
            with torch.no_grad():
                z = agent.actor(Xv)
            print("round %d: %d decisions, held out: same move %.3f, kick recall %.2f precision %.2f" % (
                r, len(X), float((z[:, :9].argmax(1) == Yv).float().mean()), float(((z[:, 9] > 0) & (Kv > 0)).sum() / Kv.sum().clamp(min=1)),
                float(((z[:, 9] > 0) & (Kv > 0)).sum() / (z[:, 9] > 0).sum().clamp(min=1))), flush=True)
            net = [(l.weight.detach().numpy().copy(), l.bias.detach().numpy().copy()) for l in agent.actor if hasattr(l, "weight")]
    torch.save(agent.state_dict(), args.out)
    with open(args.out[:-3] + ".json", "w") as f:
        json.dump(agent.to_game_dict(), f)
    print("saved", args.out)


if __name__ == "__main__":
    main()
