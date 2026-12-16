"""Clone a rule player into a net, one seat of a side: the start of a role net (rl/selfplay.py --lineup). A net that learned to play
alone always runs to the ball, and a cost for leaving its place hardly unlearns that (keeper smoke runs, 2026-12-15); a rule player
already stands where his seat belongs.

The player sits in --seat of a side of copies of --mates, against the rule teams and (--swarm) copies of the swarming nets; every
decision of his is a label: the move (9 directions) and the kick. First he plays himself, then in --rounds further rounds the net
plays and he only says what he would have done there (so the net also sees its own mistakes). The critic starts fresh: give the run
a few critic-only updates (--vf_warmup).

  python3 rl/clone.py --player yaw_boateng --seat 0 --out out_5v5/ckpt/yaw_keeper_w256.pt

--outlet: while our side has the ball (last touch) and he is not our nearest to it, the label is a walk to the most open spot ahead of
the ball (_outlet) instead of his own move: no rule player does that, and a net trained behind the ball did not learn it from the
zone cost (2026-12-16). It needs the input block `touch`, added by itself.
--player may be a net player too (the same inputs, perhaps without `touch`): the clone starts from its weights and its own play is
the label everywhere else, so a trained defender keeps what it knows and only its place while we have the ball changes."""
import argparse
import json
import os
import sys
from multiprocessing import get_context

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np                                                   # noqa: E402

OBS = "me+ball+ball_rel+goals+mates+opps+flags+clock+score"


def _seg(p, a, b):
    """Distance of p from the segment a-b (complex)."""
    ab = b - a
    t = min(max(((p - a) * ab.conjugate()).real / max(abs(ab) ** 2, 1e-9), 0.0), 1.0)
    return abs(p - (a + ab * t))


def _outlet(view, b):
    """Where to wait for a pass, from the public view: of 15 spots 200-400 px ahead of the ball, the one with the freest lane and
    the most room, not too far from him. None when he is our nearest to it."""
    bp = view.ball_pos
    if min(view.team_lists[b.team], key=lambda o: abs(o.pos - bp)) is b:
        return None
    s, pd, opps = view.attack_dir(b.team), view.pitch, view.team_lists[1 - b.team]
    best, at = -1e9, None
    for dx in (200.0, 300.0, 400.0):
        for dy in (-260.0, -130.0, 0.0, 130.0, 260.0):
            x, y = bp.real * s + dx, bp.imag + dy
            q = complex(min(x, pd.half_w - 90.0) * s, min(max(y, -pd.half_h + 60.0), pd.half_h - 60.0))
            if not 150.0 <= abs(q - bp) <= 450.0:
                continue
            lane = min([_seg(o.pos, bp, q) for o in opps if abs(o.pos - bp) > 60.0] + [100.0])     # those on the ball are everywhere
            room = min([abs(o.pos - q) for o in opps] + [250.0])
            v = 2.0 * lane + room - 0.4 * abs(q - b.pos)
            if v > best:
                best, at = v, q
    return at


def _layers(path):
    """[(weights, bias)] of a game model (.json)."""
    from soccer.ai.nets.net import load
    n = load({"model": path})
    return list(zip(n.W, n.B))


def _match(job):
    """One match: (features, moves, kicks) of the seat's decisions. job: seed, size, player, mates (one id, or one per seat), swarm,
    seat, obs, net's layers or None, outlet."""
    seed, size, pid, mates, swarm, seat, obs, net, outlet = job
    from rl.env import DIRS, POSS_HOLD, dir_index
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
    ids = mates.split(",") if "," in mates else [mates] * size
    ids[seat] = pid
    c = MatchConfig()
    c.pitch, c.team_size, c.duration, c.match_seed = db.pitches["arena"], size, 60.0, seed
    c.teams = [side("clone", ids), side("swarm", [swarm[seed % len(swarm)]]) if swarm and seed % 2 else teams[int(rng.integers(len(teams)))]]
    m = new_match(c)
    me = m.team_lists[0][seat]
    d = db.players[pid]
    guide = rules.make(d, me.brain_seed) if d.kind != "net" else None
    layers = None if guide else _layers(d.model_path)
    blocks, X, Y, K = parse_blocks(obs), [], [], []

    def out_of(x, ls):
        h = np.asarray(x[:ls[0][0].shape[1]], np.float32)          # a net without the last block reads the start of the row
        for q, (w, bias) in enumerate(ls):
            h = w @ h + bias
            if q < len(ls) - 1:
                h = np.maximum(h, 0.0)
        return h, 1.0 / (1.0 + np.exp(-np.clip(h[9], -30.0, 30.0)))

    def walk(i, kick, s):
        d = DIRS[i]
        d = d / max(abs(d), 1e-9)
        return Act(complex(d.real * s, d.imag), kick)

    class Seat:
        batch, ours, n = None, False, 0

        def possession(self, view, b):
            """As the zone "outlet" counts it (rl/env.py): the side of the last touch, once it has held for POSS_HOLD decisions."""
            now = view.last_touch is not None and view.last_touch.team == b.team
            self.n = self.n + 1 if now != self.ours else 0
            if self.n >= POSS_HOLD:
                self.ours, self.n = now, 0
            return self.ours

        def decide(self, view, b):
            s = view.attack_dir(b.team)
            x = features_blocks(view, b, blocks)
            if guide:
                r = guide.decide(view, b)
                k = float(r.kick)
            else:                                                 # sampled moves: the copy keeps how sure the net is
                h, k = out_of(x, layers)
                r = walk(int(np.argmax(h[:9] + rng.gumbel(size=9))), rng.random() < k, s)
            spot = _outlet(view, b) if outlet and self.possession(view, b) else None
            if spot is not None:
                to = spot - b.pos
                r, k = Act(to / abs(to) if abs(to) > 25.0 else 0j, False), 0.0
            if m.state == PLAYING:
                X.append(x)
                Y.append(dir_index(complex(r.dir.real * s, r.dir.imag)))
                K.append(k)
            if net is None:
                return r
            h, k = out_of(x, net)
            return walk(int(np.argmax(h[:9] + rng.gumbel(size=9))), rng.random() < k, s)
    me.brain, me.batch = Seat(), None
    while m.state != ENDED and m.tick < 60 * 60 * 3:
        m.step()
    return np.asarray(X, np.float32), np.asarray(Y, np.int64), np.asarray(K, np.float32)


def fit(agent, X, Y, K, epochs, lr, torch, kick_weight=4.0):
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
            loss = F.cross_entropy(z[:, :9], Y[j]) + F.binary_cross_entropy_with_logits(z[:, 9], K[j], pos_weight=torch.tensor(kick_weight))
            opt.zero_grad()
            loss.backward()
            opt.step()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--player", default="yaw_boateng", help="the rule player to clone")
    ap.add_argument("--mates", default="yaw_boateng", help="who sits in the other seats: one id, or one per seat joined by commas (the cloned seat's is ignored)")
    ap.add_argument("--outlet", action="store_true", help="while our side has the ball, walk to an open spot ahead of it (above)")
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
    obs = OBS + ("+touch" if args.outlet else "")
    from soccer.game.data import database
    d = database().players[args.player]
    own = _layers(d.model_path) if d.kind == "net" else None
    swarm, net, data, agent = [x for x in args.swarm.split(",") if x], None, [], None
    with get_context("spawn").Pool(args.jobs) as pool:
        for r in range(args.rounds + 1):
            jobs = [(args.seed * 100000 + r * 1000 + q, args.size, args.player, args.mates, swarm, args.seat, obs, net, args.outlet) for q in range(args.matches)]
            res = pool.map(_match, jobs, chunksize=4)
            cut = len(res) * 9 // 10
            data.append([np.concatenate([x[k] for x in res[:cut]]) for k in range(3)])
            X, Y, K = (torch.tensor(np.concatenate([d[k] for d in data])) for k in range(3))
            Xv, Yv, Kv = (torch.tensor(np.concatenate([x[k] for x in res[cut:]])) for k in range(3))
            if agent is None:
                agent = Agent(X.shape[1], args.hidden, obs_name=obs, act="dirs9+kick")
                if own:
                    with torch.no_grad():
                        for l, (w, b) in zip([l for l in agent.actor if hasattr(l, "weight")], own):
                            l.weight.zero_()
                            l.weight[:, :w.shape[1]] = torch.tensor(w)
                            l.bias.copy_(torch.tensor(b))
            fit(agent, X, Y, K, args.epochs, 1e-3 if own else 2e-3, torch, 1.0 if own else 4.0)
            with torch.no_grad():
                z = agent.actor(Xv)
            print("round %d: %d decisions, held out: same move %.3f, kick recall %.2f precision %.2f" % (
                r, len(X), float((z[:, :9].argmax(1) == Yv).float().mean()), float(((z[:, 9] > 0) & (Kv > 0.5)).sum() / (Kv > 0.5).sum().clamp(min=1)),
                float(((z[:, 9] > 0) & (Kv > 0.5)).sum() / (z[:, 9] > 0).sum().clamp(min=1))), flush=True)
            net = [(l.weight.detach().numpy().copy(), l.bias.detach().numpy().copy()) for l in agent.actor if hasattr(l, "weight")]
    torch.save(agent.state_dict(), args.out)
    with open(args.out[:-3] + ".json", "w") as f:
        json.dump(agent.to_game_dict(), f)
    print("saved", args.out)


if __name__ == "__main__":
    main()
