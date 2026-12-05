"""Observation blocks and action heads (user, 2026-12-05: "different combinations of inputs and outputs to pick for training").

  - every block layout name parses to its blocks in BLOCKS order, and its width is what features_blocks returns
  - the slots layout's numbers are a block layout's (me, mates, calls, opps, ball, flags) in another order
  - rl/env.py: the general observation path (layouts joined by "|") gives the fast path's numbers ("team|legacy" = "both")
  - the heads: names, output counts, wire widths; the trainer's Policy samples what its log_prob scores; a 9-direction action
    becomes a stick's unit vector (to_wire); a stick student learns a confident teacher's direction (teacher_loss)
  - a stick net, exported as game JSON, plays a match at 2v2 and 5v5 (NetBot) and walks slower than full speed when its stick
    says so; the environment projects a stick onto the unit disk

  python3 tests/test_heads.py"""
import sys

ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print("%-28s %s    %s" % (name, "OK" if cond else "FAIL", detail))


def main():
    from soccer.ai.nets import obs, Net
    from soccer.ai.nets.heads import parse_act, act_of, to_disk
    from soccer.game import new_match
    from soccer.game.setup import make_config

    b = obs.parse_blocks("goals+me+ball")
    check("parse_blocks", b == ("me", "ball", "goals") and obs.parse_blocks("me+nothing") is None and obs.parse_blocks("team") is None,
          "goals+me+ball -> %s" % (b,))
    m = new_match(make_config("arrows", "aurora", "arena", 3, 30.0, 8))
    for _ in range(200):
        m.step()
    v = m.views[0].refresh(m)
    me = v.bodies[m.team_lists[0][0].uid]
    every = tuple(obs.BLOCKS)
    widths = all(len(obs.features_blocks(v, me, (x,))) == obs.BLOCKS[x][0] for x in every)
    check("block widths", widths and len(obs.features_blocks(v, me, every)) == obs.blocks_width(every),
          "%d blocks, %d numbers" % (len(every), obs.blocks_width(every)))
    sl = obs.features_slots(v, me)
    parts = {x: obs.features_blocks(v, me, (x,)) for x in ("me", "mates", "calls", "opps", "ball", "flags")}
    re_slots = parts["me"] + [y for k in range(4) for y in parts["mates"][5 * k:5 * k + 5] + parts["calls"][5 * k:5 * k + 5]] \
        + parts["opps"] + parts["ball"] + parts["flags"]
    check("slots = blocks", sl == re_slots, "slots76 rebuilt from me, mates, calls, opps, ball, flags")
    check("fits", obs.fits(20, 1, "me+ball+ball_rel+goals+score+clock") and not obs.fits(46, 3, "") and obs.fits(46, 5, ""),
          "a block layout plays every size")

    from rl.env import RLEnv
    same = True
    for fast, slow in (("both", "team|legacy"), ("both_rank", "rank|legacy")):
        es = []
        for o in (fast, slow):
            e = RLEnv()
            e.configure({"pitch": "arena", "size": 5, "n_active": 5, "with_keeper": True, "opp": "aurora", "match_mode": True,
                         "duration": 20.0, "obs": o, "seed": 3})
            e.reset()
            es.append(e)
        for k in range(60):
            a = [x for _ in range(5) for x in (k % 9, int(k % 7 == 0))]
            for e in es:
                e.step(a)
            same &= es[0].observe() == es[1].observe() and es[0].obs_dim() == es[1].obs_dim()
    check("env layouts", same, "the general path gives the fast path's numbers (team|legacy, rank|legacy)")

    specs = {n: parse_act(n) for n in ("dirs9+kick", "dirs9+kick+call", "stick+kick", "kick+stick+call")}
    check("heads", [(s.n_out, s.wire) for s in specs.values()] == [(10, 2), (15, 3), (3, 3), (8, 4)]
          and act_of(10) == specs["dirs9+kick"] and act_of(15) == specs["dirs9+kick+call"], "outputs and wire widths")
    try:
        parse_act("stick+dirs9+kick")
        check("bad heads refused", False)
    except ValueError:
        check("bad heads refused", True, "two move heads")

    import torch
    from rl.agent import Agent, teacher_loss, to_wire, DIR_VECS
    torch.manual_seed(1)
    good = True
    for n in specs:
        a = Agent(obs.blocks_width(every), 32, obs_name=obs.blocks_name(every), act=n)
        x = torch.randn(11, obs.blocks_width(every))
        with torch.no_grad():
            act, lp = a.act(x)
            good &= act.shape == (11, a.spec.wire) and torch.allclose(a.policy(x).log_prob(act), lp)
    check("policy", good, "samples have the wire width, log_prob scores them")
    t, s = Agent(10, 16), Agent(10, 16, act="stick+kick")
    with torch.no_grad():
        wa, _ = t.act(torch.randn(50, 10))
        w = to_wire(wa, t.spec, s.spec)
    check("to_wire", torch.allclose(w[:, :2], DIR_VECS[wa[:, 0].long()]) and torch.equal(w[:, 2], wa[:, 1]), "a 9-direction move as a unit vector")
    with torch.no_grad():
        t.actor[-1].weight.normal_(0, 4.0)
    X = torch.randn(1500, 10)
    with torch.no_grad():
        Z = t.actor(X)
    opt = torch.optim.Adam(s.parameters(), lr=3e-3)
    for _ in range(600):
        loss = teacher_loss(s.actor(X), s.spec, s.actor.log_std, Z, t.spec, None)
        opt.zero_grad()
        loss.backward()
        opt.step()
    with torch.no_grad():
        P = torch.softmax(Z[:, :9], -1)
        gap = (s.actor(X)[:, :2] - P @ DIR_VECS).norm(dim=-1).mean().item()
    check("stick learns a teacher", gap < 0.2, "the stick's mean is %.2f from the teacher's expected direction" % gap)

    check("to_disk", to_disk(3.0, 4.0) == (0.6, 0.8) and to_disk(0.3, 0.4) == (0.3, 0.4), "longer than 1 is scaled down")
    e = RLEnv()
    e.configure({"pitch": "arena", "size": 2, "n_active": 2, "with_keeper": True, "opp": "aurora", "match_mode": True,
                 "duration": 20.0, "obs": "me+ball+mates+opps", "act": "stick+kick", "seed": 3})
    e.reset()
    e.step([0.0, 0.0, 0, 0.0, 0.0, 0])
    p = e.agents[0]
    e.step([0.3, 0.0, 0, 5.0, 0.0, 0])
    check("env stick", abs(abs(p.input_dir) - 0.3) < 1e-9 and abs(abs(e.agents[1].input_dir) - 1.0) < 1e-9 and e.act_width() == 3,
          "a stick of 0.3 is 0.3, one of 5 is 1")

    a = Agent(obs.blocks_width(("me", "ball", "mates", "opps", "flags")), 32, obs_name="me+ball+mates+opps+flags", act="stick+kick+call")
    with torch.no_grad():
        a.actor[-1].bias[0], a.actor[-1].bias[1] = 0.4, 0.0           # a slow walk forward (mean 0.4, the weights ~0)
    net = Net(a.to_game_dict())
    played = []
    for size in (2, 5):
        cfg = make_config("arrows", "aurora", "arena", size, 5.0, 4)
        cfg.nets[0] = {"dict": a.to_game_dict()}
        cfg.net_temperature = 0.0
        mm = new_match(cfg)
        for _ in range(60):
            mm.step()
        sp = [abs(q.input_dir) for q in mm.team_lists[0]]
        played.append(all(abs(x - 0.4) < 0.1 for x in sp))
    check("stick net plays", all(played) and net.act.stick and net.n_out == 8,
          "a stick net at 2v2 and 5v5, temperature 0: walks at its mean's speed (0.4)")
    # training situations (rl/env.py puzzle / replay / critic): short episodes end at the first goal or time out, danger states
    # are recorded from goals of ordinary matches and replayed, the critic's columns come after the net's
    import random
    from rl.env import CRITIC_DIM, OUT_CONCEDED, OUT_GOAL, OUT_TIMEOUT
    e = RLEnv()
    e.configure({"pitch": "arena", "size": 5, "n_active": 5, "with_keeper": True, "opp": "aurora", "match_mode": True,
                 "duration": 30.0, "obs": "team", "puzzle": 0.3, "replay": 0.4, "replay_s": 10.0, "critic": True, "seed": 9})
    e.reset()
    rnd, kinds, short_out = random.Random(1), {}, set()
    width = e.obs_dim() == 46 + CRITIC_DIM and len(e.observe()) == 5 * (46 + CRITIC_DIM)
    for _ in range(12000):
        kind = e.short or "match"
        _, done, o, _ = e.step([x for _ in range(5) for x in (rnd.randrange(9), int(rnd.random() < 0.15))])
        if done:
            kinds[kind] = kinds.get(kind, 0) + 1
            if kind != "match":
                short_out.add(o)
            e.reset()
    check("situations", width and kinds.get("puzzle") and kinds.get("replay") and e.replay_buf
          and short_out <= {OUT_GOAL, OUT_CONCEDED, OUT_TIMEOUT},
          "episodes %s, %d danger states, critic +%d columns" % (kinds, len(e.replay_buf), CRITIC_DIM))
    print("TOTAL ->", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
