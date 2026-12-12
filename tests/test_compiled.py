"""The compiled twins of the hot modules (setup.py, docs/architecture.md "Speed") against the Python they replace: the same
numbers bit for bit, on random states built to hit every branch. Skipped (passes) when the module is not built.

  physics   _physics.resolve / integrate / damp against physics.py's Python on 20,000 random tick states (ball, ten players,
            the posts, the pitch's walls; bodies overlapping, outside the pitch, on the walls, inputs longer than 1, zero
            inputs), positions and velocities compared as raw bytes (a sign of zero counts)
  obs       _obs (every layout: team46, rank56, ego, slots76, blocks, features_many / ranks / features_group) against obs.py's
            Python, from both teams' views and from the match, at 1v1 to 5v5, on random calls, with players taken off the pitch
            and random `present` sets, at 400 ticks of rule matches each
  act       _netact.pysum against sum() on random float lists, and NetBot.act (9 directions, with and without the call head, at
            temperatures 0 to 1.7, kick biases) against the Python method from the same random state: the same Act and the
            same random numbers drawn
  kit       _kit (quick_path, reach_times / reach_ticks / reaches, intercept, guard, strike, kick_dir, arrive / chase / rush, avoid,
            on_pitch, nearest, lane_clearance, pass_margin, shot_target, open_heading, ball_time) against a pure copy of kit.py
            (loaded with SOCCER_PURE=1), and Sit's compiled reading against Sit._init_py, on the views of rule matches at every
            size (every body as `me`, both teams, random ball positions and speeds, humans among the mates) plus random points

  python3 tests/test_compiled.py"""
import math
import os
import random
import struct
import sys

from soccer.core import physics
from soccer.core.match import Player
from soccer.core.physics import KIND_BALL, Disc
from soccer.game import make_config, new_match


def state_bytes(ds):
    return b"".join(struct.pack("<dddd", d.pos.real, d.pos.imag, d.vel.real, d.vel.imag) for d in ds)


def test_physics(n=20000):
    from soccer.core import _physics as C
    m = new_match(make_config("aurora", "cobalt", "arena", 5, 90.0, 1))
    hw = m.pitch.half_w
    hh = max(abs(s.pos.imag) for s in m.statics) * 3.0
    walls_py = (physics._prepare_walls_py(m.bseg), physics._prepare_walls_py(m.pseg))
    walls_c = (C.prepare_walls(m.bseg), C.prepare_walls(m.pseg))
    rng = random.Random(7)
    touched = 0

    def make(r):
        ms = []
        for k in range(11):
            near = r.random() < 0.5                    # half crowd the centre, half anywhere (walls, outside the pitch)
            x = r.uniform(-60, 60) if near else r.uniform(-hw - 40, hw + 40)
            y = r.uniform(-60, 60) if near else r.uniform(-hh - 40, hh + 40)
            d = Disc(complex(x, y), 10.0, 1.0, 0.99, 0.5, KIND_BALL) if k == 0 else Player()
            d.pos = complex(x, y)
            d.vel = complex(r.uniform(-6, 6), r.uniform(-6, 6))
            if k:
                d.accel, d.kick_accel, d.input_kick = 0.1, 0.07, r.random() < 0.3
                d.input_dir = r.choice([0j, complex(r.uniform(-1.5, 1.5), r.uniform(-1.5, 1.5)), complex(-0.0, 1.0)])
            ms.append(d)
        st = [Disc(s.pos, s.radius, s.inv_mass, s.damping, s.b_coef, s.kind) for s in m.statics]
        return ms, st

    for _ in range(n):
        s = rng.getstate()
        a, sa = make(rng)
        rng.setstate(s)
        b, sb = make(rng)
        before = state_bytes(a)
        physics._resolve_py(a, sa, *walls_py)
        C.resolve(b, sb, *walls_c)
        touched += state_bytes(a) != before
        assert state_bytes(a) == state_bytes(b) and state_bytes(sa) == state_bytes(sb), "resolve differs"
        physics._integrate_py(a[1:], a)
        C.integrate(b[1:], b)
        assert state_bytes(a) == state_bytes(b), "integrate differs"
        physics._damp_py(a)
        C.damp(b)
        assert state_bytes(a) == state_bytes(b), "damp differs"
    assert touched > n // 3, "too few states with a contact (%d of %d)" % (touched, n)
    print("physics: %d states (%d with a contact) identical" % (n, touched))


def floats(xs):
    return struct.pack("<%dd" % len(xs), *xs)


def test_obs():
    from soccer.ai.nets import _obs as C
    from soccer.ai.nets import obs
    from soccer.core.public import INTENTS
    from soccer.core.view import View
    py = C._py if C._py else None
    assert py, "obs.py did not hand its Python functions to _obs (SOCCER_PURE set?)"
    rng = random.Random(3)
    every = tuple(obs.BLOCKS)
    some = [every, ("me", "ball", "mates", "opps", "flags"), ("calls", "clock", "score", "goals", "ball_rel"), ("opps",)]
    n = 0
    for size, home, away, seed in ((5, "aurora", "cobalt", 11), (3, "granite", "tide", 12), (1, "cobalt", "tide", 13), (2, "tide", "aurora", 14)):
        m = new_match(make_config(home, away, "arena", size, 90.0, seed))
        views = [View(m, 0), View(m, 1)]
        for tick in range(400):
            m.step()
            if tick % 3:
                continue
            if tick == 200 and size > 1:                 # a player off the pitch (training's ghosts): still in team_lists
                m.players.remove(m.team_lists[1][0])
            for v in views:
                v.refresh(m)
                for b in v.bodies.values():                  # random calls on both teams
                    b.intent = rng.choice(INTENTS + ("other",))
                v._frame = None
            for src in views + [m]:
                bodies = [p for t in src.team_lists for p in t]
                present = None if rng.random() < 0.5 else {p.uid for p in bodies if rng.random() < 0.7}
                for p in bodies:
                    for name in ("features_slots", "features_ego", "ranks") + (("features_team", "features_rank") if size == 5 else ()):
                        args = (src, p, present) if name == "features_slots" else (src, p)
                        a, b = py[name](*args), getattr(C, name)(*args)
                        assert floats(a) == floats(b), "%s differs at %dv%d tick %d" % (name, size, size, tick)
                    for bl in some:
                        a, b = py["features_blocks"](src, p, bl, present), C.features_blocks(src, p, bl, present)
                        assert floats(a) == floats(b), "blocks %s differ at %dv%d tick %d" % (bl, size, size, tick)
                    n += 1
                if size == 5:
                    for flags in ((True, False, False), (True, True, False), (False, False, True), (True, True, True)):
                        a, b = py["features_many"](src, bodies, *flags), C.features_many(src, bodies, *flags)
                        assert floats(a) == floats(b), "features_many %s differs" % (flags,)
            v = views[rng.randrange(2)]
            mine = [b for b in v.team_lists[v.team]]
            for n_in, name in ((obs.SLOTS_OBS, ""), (0, "+".join(every)), (obs.TEAM_OBS, ""), (8 * size + 14, "")):
                if n_in == obs.TEAM_OBS and size != 5:
                    continue
                got = obs.features_group(v, mine, n_in, name)
                want = [py["features_blocks"](v, p, obs.parse_blocks(name), {o.uid for o in m.players}) if name else
                        py["features_slots"](v, p, {o.uid for o in m.players}) if n_in == obs.SLOTS_OBS else
                        py["features_team"](v, p) if n_in == obs.TEAM_OBS else py["features_ego"](v, p) for p in mine]
                assert [floats(x) for x in got] == [floats(x) for x in want], "features_group %s differs" % (name or n_in)
    print("obs: %d player observations x 10 layouts identical" % n)


def test_act():
    from soccer.ai.nets import _netact as C
    from soccer.ai.nets.net import Net, NetBot
    from soccer.core.view import View
    rng = random.Random(5)
    for _ in range(200000):
        xs = [rng.choice([rng.random(), rng.uniform(0, 1e-12), 1.0, rng.uniform(0, 1e3), math.exp(-rng.uniform(0, 700))])
              for _ in range(rng.choice((1, 2, 5, 9)))]
        assert C.pysum(xs) == sum(xs), "sum differs on %r" % xs
    m = new_match(make_config("aurora", "cobalt", "arena", 5, 90.0, 1))
    v = View(m, 1)
    n = 0
    for n_out, act in ((10, ""), (15, "dirs9+kick+call")):
        d = {"sizes": [4, 3, n_out], "W": [[0.0] * 12, [0.0] * (3 * n_out)], "B": [[0.0] * 3, [0.0] * n_out], "act": act}
        for kb in (0.0, -1.3, 2.5):
            d["kick_bias"] = kb
            net = Net(d)
            for temp in (0.0, 0.3, 1.0, 1.7):
                for _ in range(3000):
                    out = [rng.gauss(0, rng.choice((0.5, 3.0, 40.0))) for _ in range(n_out)]
                    if rng.random() < 0.2:
                        out[rng.randrange(9)] = out[rng.randrange(9)]           # ties
                    seed = rng.random()
                    a, b = NetBot(net, temp, seed), NetBot(net, temp, seed)
                    p = v.team_lists[rng.randrange(2)][0]
                    x, y = NetBot._act_py(a, v, p, out), C.act(b, v, p, out)
                    assert (floats([x.dir.real, x.dir.imag]), x.kick, x.intent, x.kind) == (floats([y.dir.real, y.dir.imag]), y.kick, y.intent, y.kind), "act differs"
                    assert a.rng.getstate() == b.rng.getstate(), "act drew other random numbers"
                    n += 1
    print("act: 200000 sums, %d actions identical" % n)


def pure_kit():
    """A second copy of kit.py with no compiled twins: the reference."""
    import importlib.util
    import soccer.ai.rules as pkg
    old = os.environ.get("SOCCER_PURE")
    os.environ["SOCCER_PURE"] = "1"
    try:
        spec = importlib.util.spec_from_file_location("soccer.ai.rules._kit_pure", os.path.join(pkg.__path__[0], "kit.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        if old is None:
            del os.environ["SOCCER_PURE"]
        else:
            os.environ["SOCCER_PURE"] = old
    assert not mod.COMPILED
    return mod


def same(a, b):
    """Equal down to the bytes of every float (a sign of zero counts), through tuples, lists and dicts."""
    if isinstance(a, complex) and isinstance(b, complex):
        return floats([a.real, a.imag]) == floats([b.real, b.imag])
    if isinstance(a, float) and isinstance(b, float):
        return floats([a]) == floats([b])
    if isinstance(a, (tuple, list)) and isinstance(b, (tuple, list)):
        return type(a) is type(b) and len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        return list(a) == list(b) and all(same(a[k], b[k]) for k in a)
    return type(a) is type(b) and a == b


def test_kit():
    from soccer.ai.rules import _kit as C, kit
    from soccer.ai.rules.base import Sit
    from soccer.core.view import View
    P = pure_kit()
    rng = random.Random(9)
    n = 0
    pt = lambda hw, hh: complex(rng.uniform(-hw - 30, hw + 30), rng.uniform(-hh - 30, hh + 30))
    sp = lambda k: complex(rng.uniform(-k, k), rng.uniform(-k, k)) if rng.random() < 0.9 else complex(rng.choice((0.0, -0.0)), 0.0)

    def check(name, *args):
        a, b = getattr(P, name)(*args), getattr(C, name)(*args)
        assert same(a, b), "%s differs: %r vs %r (args %r)" % (name, a, b, args)

    class Agent:
        pass
    for size, home, away, seed in ((5, "aurora", "cobalt", 31), (3, "granite", "tide", 32), (1, "cobalt", "tide", 33), (4, "tide", "granite", 34)):
        m = new_match(make_config(home, away, "arena", size, 90.0, seed))
        views = [View(m, 0), View(m, 1)]
        for tick in range(1500):
            m.step()
            if tick % 7:
                continue
            for v in views:
                v.refresh(m)
                hw, hh = v.pitch.half_w, v.pitch.half_h
                v.human_mates = [b for b in v.team_lists[v.team] if rng.random() < 0.15]
                for me in [b for t in v.team_lists for b in t]:
                    mates = [b for b in v.in_play[me.team] if b is not me]
                    opps = v.in_play[1 - me.team]
                    bp, bv = (v.ball.pos, v.ball.vel) if rng.random() < 0.5 else (pt(hw, hh), sp(9.0))
                    path_p, path_c = P.quick_path(v, bp, bv), C.quick_path(v, bp, bv)
                    assert same(path_p, path_c), "quick_path differs"
                    delay = rng.choice((None, 0, 3, 7, 14))
                    check("reach_times", v, [me] + mates + list(opps), path_p, delay)
                    check("reach_ticks", v, mates, path_p)
                    check("reaches", v, mates, path_p, rng.randrange(-1, 14))
                    check("intercept", v, me, bp, bv, rng.choice((0, 2, 5, 9, 14)))
                    check("guard", v, me, bp, bv if rng.random() < 0.5 else complex(-(1 if me.team == 0 else -1) * rng.uniform(0.5, 9), rng.uniform(-3, 3)),
                          rng.choice((0, 4, 9)), rng.random())
                    d = sp(1.3)
                    for kind in ("dribble", "shoot", "pass", "clear", "long"):
                        check("strike", v, me, bp, d, kind, bv)
                    tgt = pt(hw, hh) if rng.random() < 0.8 else me.pos + sp(1.0)
                    check("kick_dir", d, bv)
                    check("arrive", me, tgt)
                    check("chase", me, tgt)
                    check("rush", me, tgt)
                    check("rush", me, tgt, rng.uniform(1, 40))
                    check("avoid", v, me, sp(1.5))
                    check("on_pitch", v, tgt)
                    check("on_pitch", v, tgt, rng.uniform(0, 40))
                    check("nearest", opps, tgt)
                    check("nearest", [], tgt)
                    check("lane_clearance", opps, bp, tgt)
                    check("lane_clearance", opps, bp, bp)
                    check("pass_margin", opps, bp, tgt)
                    ax = 1.0 if me.team == 0 else -1.0
                    check("shot_target", v, opps, bp, complex(ax * hw, 0.0), ax, rng.uniform(0, 0.3))
                    check("open_heading", v, opps, bp, complex(ax * hw, 0.0), rng.uniform(60, 160), rng.uniform(0.2, 0.6), rng.random())
                    check("ball_time", rng.uniform(0, 700))
                    ag = Agent()
                    ag.reaction_delay = rng.choice((0, 3, 7, 14))
                    a, b = Sit.__new__(Sit), Sit.__new__(Sit)
                    Sit._init_py(a, ag, v, me)
                    Sit.__init__(b, ag, v, me)
                    assert same(dict(vars(a)), dict(vars(b))), "Sit differs"
                    n += 1
                v.human_mates = []
    print("kit: %d bodies x 20 functions and Sit identical" % n)


if __name__ == "__main__":
    try:
        from soccer.core import _physics  # noqa: F401
        from soccer.ai.nets import _netact, _obs  # noqa: F401
        from soccer.ai.rules import _kit  # noqa: F401
    except ImportError:
        print("compiled modules not built (python3 setup.py build_ext --inplace): skipped")
        sys.exit(0)
    if os.environ.get("SOCCER_PURE"):
        print("SOCCER_PURE=1: the engine runs the Python; the compiled modules are not hooked in, nothing to compare")
        sys.exit(0)
    test_physics()
    test_obs()
    test_act()
    test_kit()
    print("ok")
