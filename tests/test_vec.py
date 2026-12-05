"""The vector helpers (soccer/core/vec.py) and the physics numbers the AI writes out (soccer/ai/rules/kit.py) against the engine's.

  roundi      halves away from zero, like Godot's roundi (Python's round() rounds halves to even), and returns an int
  vectors     normalized, limit_length, dot, cross, rotated on plain cases
  angles      vec.from_angle (cmath.rect, the AI's) and match.from_angle (cos / sin, the engine's) agree to 1e-15
              (they are not bit-identical: soccer/core/match.py says why both exist)
  physics     kit.TOP, kit.TAU and kit._BALL_LOSS agree with soccer.core.public's BALL_DAMPING / PLAYER_DAMPING / PLAYER_ACCEL
  reach       the rule players' shortcuts (kit.reach_ticks, kit.reaches, Sit.mates_within / mate_first, 2026-12-05: faster, same
              play) give exactly the answers of the original reach_times loop (kept here as the reference) on random states

  python3 tests/test_vec.py"""
import math
import random
import sys

from soccer.core import match, public, vec
from soccer.ai.rules import kit
from soccer.ai.rules.base import Sit
from soccer.core.vec import INF


def reference_reach(v, b, path, delay=None):
    """kit.reach_times for one body as it was written before 2026-12-05 (the zip over (t, x, y) and (run, grow))."""
    rd = float(b.reaction_delay if delay is None else delay) + 2.0
    tab = [(kit.TOP * max(t - rd, 0.0), kit.TAU * (1.0 - math.exp(-max(t - rd, 0.0) / kit.TAU))) for t, _ in kit._QUICK]
    touch = (b.radius + v.ball_r) * 0.6
    px, py, pvx, pvy = b.pos.real, b.pos.imag, b.vel.real, b.vel.imag
    ex = max(math.sqrt(pvx * pvx + pvy * pvy) - kit.TOP, 0.0)
    for (t, x, y), (run, grow) in zip(path, tab):
        dx, dy = x - px, y - py
        d2 = dx * dx + dy * dy
        lim = run + ex * grow + touch
        if lim < 0.0 or d2 > lim * lim:
            continue
        dl = math.sqrt(d2)
        if run + ((pvx * dx + pvy * dy) / (dl if dl > 1.0 else 1.0) - kit.TOP) * grow >= dl - touch:
            return float(t), complex(x, y)
    return INF, complex(path[-1][1], path[-1][2])


class _Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def check(name, ok, detail):
    print("%-9s %s  %s" % (name, "OK  " if ok else "FAIL", detail))
    return ok


def main():
    cases = {0.5: 1, 1.5: 2, 2.5: 3, -0.5: -1, -1.5: -2, -2.5: -3, 0.49: 0, -0.49: 0, 0.0: 0, 7.0: 7}
    bad = ["roundi(%r) = %r" % (x, vec.roundi(x)) for x, want in cases.items()
           if vec.roundi(x) != want or not isinstance(vec.roundi(x), int)]
    ok = check("roundi", not bad, "; ".join(bad) or "%d cases" % len(cases))

    bad = []
    if vec.normalized(0j) != 0j or abs(vec.normalized(3 + 4j) - (0.6 + 0.8j)) > 1e-15:
        bad.append("normalized")
    if vec.limit_length(3 + 4j, 10.0) != 3 + 4j or abs(abs(vec.limit_length(3 + 4j, 1.0)) - 1.0) > 1e-15:
        bad.append("limit_length")
    if vec.dot(1 + 2j, 3 + 4j) != 11.0 or vec.cross(1 + 0j, 1j) != 1.0 or vec.cross(1j, 1 + 0j) != -1.0:
        bad.append("dot / cross")
    if abs(vec.rotated(1 + 0j, math.pi / 2) - 1j) > 1e-15 or vec.clamp(5.0, 0.0, 1.0) != 1.0 or vec.lerp(2.0, 4.0, 0.25) != 2.5:
        bad.append("rotated / clamp / lerp")
    ok &= check("vectors", not bad, "; ".join(bad) or "normalized, limit_length, dot, cross, rotated, clamp, lerp")

    rng = random.Random(1)
    worst = max(abs(vec.from_angle(a) - match.from_angle(a)) for a in (rng.uniform(-7.0, 7.0) for _ in range(20000)))
    ok &= check("angles", worst < 1e-15, "largest difference %.1e over 20000 angles" % worst)

    d, acc = public.PLAYER_DAMPING, public.PLAYER_ACCEL
    errs = {"TOP": kit.TOP - acc * d / (1.0 - d), "TAU": kit.TAU - d / (1.0 - d), "_BALL_LOSS": kit._BALL_LOSS - (1.0 - public.BALL_DAMPING)}
    bad = ["%s off by %.1e" % (k, e) for k, e in errs.items() if abs(e) > 1e-9]
    ok &= check("physics", not bad, "; ".join(bad) or "kit's TOP, TAU and ball loss match the engine")

    v = _Obj(pitch=_Obj(half_w=370.0, half_h=170.0), ball_r=10.0)
    bad, n_states, hits = [], 0, 0
    for _ in range(3000):
        def body():
            return _Obj(pos=complex(rng.uniform(-380, 380), rng.uniform(-180, 180)), vel=complex(rng.gauss(0, 1.5), rng.gauss(0, 1.5)),
                        radius=15.0, reaction_delay=5)
        bodies = [body() for _ in range(rng.randrange(0, 5))]
        me = body()
        path = kit.quick_path(v, complex(rng.uniform(-370, 370), rng.uniform(-170, 170)), complex(rng.gauss(0, 4), rng.gauss(0, 4)))
        d = rng.randrange(0, 15)
        ref = {b: reference_reach(v, b, path)[0] for b in bodies}
        n_states += 1
        hits += sum(t != INF for t in ref.values())
        if kit.reach_times(v, [me], path, d)[me] != reference_reach(v, me, path, d):
            bad.append("reach_times")
        if kit.reach_ticks(v, bodies, path) != ref:
            bad.append("reach_ticks")
        n = rng.randrange(0, 13)
        if kit.reaches(v, bodies, path, n) != any(t in [p[0] for p in path[:n]] for t in ref.values()):
            bad.append("reaches")
        my_t, lead, until = rng.choice([p[0] for p in path] + [rng.uniform(0, 170)]), rng.uniform(-10, 50), rng.uniform(0, 170)   # finite: as called
        sit = _Obj(v=v, mates=bodies, _path=path, _mate_t=None)
        best = min(ref.values(), default=INF)
        if Sit.mate_first(sit, my_t, lead) != (my_t > best + lead) or Sit.mate_first(sit, my_t, lead, True) != (my_t >= best + lead):
            bad.append("mate_first")
        if bodies and Sit.mates_within(sit, bodies[:2], until) != any(ref[b] <= until for b in bodies[:2]):
            bad.append("mates_within")
    ok &= check("reach", not bad, "%s over %d random states (%d bodies reach the ball)" % (
        ", ".join(sorted(set(bad))) or "the same answers as the reference", n_states, hits))
    print("TOTAL ->", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
