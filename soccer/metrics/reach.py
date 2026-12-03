"""The reach model: where a ball goes from now on with nobody touching it, and how soon each player can get to it. Built only from
the public physics (soccer.core.public): ball damping, wall bounces, the players' acceleration and damping.

ball_path(b, v, pitch, n)   the ball's positions for the next n ticks (walls bounce it with the engine's restitution, the goal
                            mouth lets it through) and its first crossing of a goal line: (tick, y, side, speed)
reach_ticks(path, P, U)     for every player (positions P, velocities U), the first tick at which a full sprint brings it to the
                            ball's path: a player that keeps its momentum and accelerates at PLAYER_ACCEL straight for the
                            spot (an optimistic bound: no turning cost, no bodies in the way)"""
import numpy as np

from ..core.public import BALL_DAMPING, PLAYER_ACCEL, PLAYER_DAMPING

BALL_R = 10.0
CONTACT = 25.6
WALL_E = 0.5                    # the ball's restitution on a wall (physics.collide_walls: 1 + b_coef 0.5 * bc 1.0)


class Path:
    __slots__ = ("pos", "speed", "cross")

    def __init__(self, pos, speed, cross):
        self.pos, self.speed, self.cross = pos, speed, cross     # cross: None or (tick, y, side +1 right / -1 left, speed)


def ball_path(b, v, pitch, n=300):
    hw, hh, gh = float(pitch["half_w"]), float(pitch["half_h"]), float(pitch["goal_half"])
    x, y = float(b[0]), float(b[1])
    vx, vy = float(v[0]), float(v[1])
    pos = np.empty((n + 1, 2))
    spd = np.empty(n + 1)
    pos[0] = (x, y)
    spd[0] = (vx * vx + vy * vy) ** 0.5
    cross = None
    stopped = False
    for t in range(1, n + 1):
        if not stopped:
            x += vx
            y += vy
            if abs(y) > hh - BALL_R:
                y = np.sign(y) * (hh - BALL_R)
                vy = -vy * WALL_E
            if abs(x) > hw - BALL_R and cross is None:
                side = 1 if x > 0 else -1
                cross = (t, y, side, (vx * vx + vy * vy) ** 0.5)
            if abs(x) > hw - BALL_R and abs(y) > gh:
                x = np.sign(x) * (hw - BALL_R)
                vx = -vx * WALL_E
            elif abs(x) > hw + BALL_R:
                stopped = True                                   # in the goal
            vx *= BALL_DAMPING
            vy *= BALL_DAMPING
            if vx * vx + vy * vy < 0.0025:
                vx = vy = 0.0
        pos[t] = (x, y)
        spd[t] = (vx * vx + vy * vy) ** 0.5
    return Path(pos, spd, cross)


_T = None


def _run(n):
    """D(t): the distance a player from rest covers in t ticks at full acceleration, and drift(t): how far its current velocity
    alone carries it (in units of that velocity)."""
    global _T
    if _T is None or len(_T[0]) < n + 1:
        t = np.arange(n + 1, dtype=np.float64)
        a, dmp = PLAYER_ACCEL, PLAYER_DAMPING
        # per tick: vel += a; pos += vel; vel *= dmp  ->  the step of tick i is a * (1 - dmp^i) / (1 - dmp)
        k = a / (1.0 - dmp)
        D = k * t - k * dmp * (1.0 - dmp ** t) / (1.0 - dmp)
        drift = dmp * (1.0 - dmp ** t) / (1.0 - dmp)
        _T = (D, drift)
    return _T[0][:n + 1], _T[1][:n + 1]


def reach_ticks(path, P, U, start=None, run=True, extra=0.0):
    """int array (players,): the first tick (0..n) each player can be in contact with the ball's path, n + 1 if never.
    start: per player, the first tick that counts (e.g. the kicker's grace). run=False: without running, only coasting (the
    ball comes within `extra` px of where the player's momentum takes him: the ball is aimed at him)."""
    n = len(path.pos) - 1
    D, drift = _run(n)
    P = np.asarray(P, np.float64)
    U = np.asarray(U, np.float64)
    out = np.full(len(P), n + 1, np.int64)
    for k in range(len(P)):
        coast = P[k][None, :] + U[k][None, :] * drift[:, None]
        gap = np.hypot(path.pos[:, 0] - coast[:, 0], path.pos[:, 1] - coast[:, 1]) - CONTACT
        ok = gap <= (D + extra if run else extra)
        if start is not None:
            ok[:int(start[k])] = False
        idx = np.flatnonzero(ok)
        if len(idx):
            out[k] = idx[0]
    return out
