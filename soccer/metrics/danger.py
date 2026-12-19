"""Danger: the chance that a side scores within the next HORIZON ticks (5 s), and that it concedes, from what can be seen at one moment:
the ball and its path, how soon each side gets to it (reach.py), who stands between the ball and the goals, where everyone is. It gives an
action its context: the same save is worth a lot with the ball going in and nothing with nobody near (docs/match_metrics.md "Danger").

  chances(bodies, teams, pitch)   ((scores, concedes) of team 0, (...) of team 1) at one moment; bodies as in a trace's row
  value(m, k, t0, t1)             what player k's action did: {"before": [scores, concedes], "after": [...], "value": change of
                                  (scores - concedes)} for his side, just before its first tick against just after its last one. It is the
                                  moment that is judged, not what came of it later
  SIZES                           the sizes with weights (danger.npz): a small net per size, fitted by tools/danger_fit.py on replayed rated
                                  matches. numpy only

It is not a metric of the profiles, a grade or a reward. Both sides are read from the same two numbers, so one side's chance to score is
the other's to concede, and a mirrored moment gives mirrored chances."""
import os

import numpy as np

from .reach import BALL_R, ball_path, reach_ticks

HORIZON = 300
PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "danger.npz")
_nets = None


def features(now, teams, pitch):
    """(2, F): the moment as each of the two sides sees it, attacking right, the ball in the lower half."""
    hw, hh, gh = float(pitch["half_w"]), float(pitch["half_h"]), float(pitch["goal_half"])
    B = np.asarray(now, np.float64)
    path = ball_path(B[-1, :2], B[-1, 2:], pitch, HORIZON)
    rt, c, out = reach_ticks(path, B[:-1, :2], B[:-1, 2:]) / HORIZON, path.cross, []
    for T in (0, 1):
        s, f = (1.0 if T == 0 else -1.0), (-1.0 if B[-1, 1] < 0 else 1.0)
        X = B * [s, f, s, f]
        b, P = X[-1], X[:-1]
        me, op = [k for k, t in enumerate(teams) if t == T], [k for k, t in enumerate(teams) if t != T]

        def going_in(side):                            # when the ball gets into that goal if nobody touches it
            return c[0] / HORIZON if c is not None and c[2] * s == side and abs(c[1]) < gh - BALL_R else 1.2
        mine, theirs = rt[me].min(), rt[op].min()
        r = [b[0] / hw, b[1] / hh, b[2] / 6, b[3] / 6, going_in(1), going_in(-1), mine, theirs, 3 * float(np.clip(theirs - mine, -0.3, 0.3))]
        for g, ks in ((1.0, op), (-1.0, me)):          # each goal and the side that guards it
            G = np.array([g * hw, 0.0])
            u = G - b[:2]
            L = float(np.hypot(*u))
            q = P[ks, :2] - b[:2]
            along, off = q @ u / (L * L + 1e-6), np.abs(q[:, 0] * u[1] - q[:, 1] * u[0]) / (L + 1e-6)
            between = (along > 0) & (along < 1)
            r += [L / hw, between.sum() / 2.0, min([1.5] + [o / 60 for o in off[between]]), np.hypot(*(P[ks, :2] - G).T).min() / hw]
        for ks in (me, op):
            for k in sorted(ks, key=lambda k: np.hypot(*(P[k, :2] - b[:2]))):
                r += [(P[k, 0] - b[0]) / hw, (P[k, 1] - b[1]) / hh, P[k, 2] / 3, P[k, 3] / 3]
        out.append(r)
    return np.asarray(out, np.float32)


def run(net, X):
    """(N, 2) chances (scores, concedes) of the net [(W, b), ...] on features X."""
    for i, (W, b) in enumerate(net):
        X = X @ W + b
        if i < len(net) - 1:
            X = np.maximum(X, 0.0)
    return 1.0 / (1.0 + np.exp(-X))


def both(p):
    """The two sides' own views of a moment, (..., 2 sides, 2), made one: what one side scores the other concedes."""
    return (p + p[..., ::-1, ::-1]) / 2.0


def nets():
    global _nets
    if _nets is None:
        with np.load(PATH, allow_pickle=False) as z:
            _nets = {int(n): [(z["w%d_%d" % (n, i)].astype(np.float32), z["b%d_%d" % (n, i)].astype(np.float32)) for i in range(int(z["layers"]))]
                     for n in z["sizes"]}
    return _nets


def sizes():
    return tuple(nets()) if os.path.exists(PATH) else ()


def chances(now, teams, pitch, net=None):
    return both(run(net or nets()[len(teams) // 2], features(now, teams, pitch)))


def value(m, k, t0, t1):
    tr, side = m.tr, m.team[k]
    i = tr.row_of(t0 - 1)
    before = tr.bodies[i] if 0 < t0 - tr.tick[i] <= 3 else tr.after(t0)       # no row just before it: the first of a period
    a, b = (chances(x, m.team, m.pitch)[side] for x in (before, tr.after(t1)))
    return {"before": [round(float(x), 3) for x in a], "after": [round(float(x), 3) for x in b],
            "value": round(float((b[0] - b[1]) - (a[0] - a[1])), 3)}
