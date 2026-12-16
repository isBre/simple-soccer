"""Midfielder: the link. When we have the ball it offers a free passing angle away from its other teammates ("open"); when they
have it, it goes at the carrier if no teammate does, else cuts the lane to the next receiver or screens the way to our goal. On the
ball it shoots from range when the lane is free, else plays the first pass forward, else carries the ball; back only when closed down."""
import math

from ...core.act import Act
from ...core.vec import INF, clamp, from_angle, lerp
from . import kit
from .base import RuleAgent

ANGLES = (0.0, 0.7, -0.7, 1.3, -1.3, 2.1, -2.1)          # radians off the direction of attack


def passing_angle(s, attack):
    """Where to offer the carrier a pass: the point around the ball with the most room, a free lane and no teammate near
    (`attack` 0..1: rather ahead of the ball than behind it)."""
    base = 0.0 if s.ax > 0.0 else math.pi
    dist = (150.0 + 40.0 * attack) * min(s.hw / 370.0, 1.3)
    best, best_s = s.ball, -INF
    for a in ANGLES:
        p = kit.on_pitch(s.v, s.ball + from_angle(base + a) * dist, 35.0)
        sc = min(kit.nearest(s.opps, p)[0], 130.0) + 0.6 * min(kit.lane_clearance(s.opps, s.ball, p), 70.0)
        sc += lerp(-20.0, 60.0, attack) * (p.real - s.ball.real) * s.ax / dist
        sc += 0.6 * min(kit.nearest(s.mates, p)[0], 150.0) - 0.15 * abs(p - s.me.pos)
        if sc > best_s:
            best_s, best = sc, p
    return best


class Midfielder(RuleAgent):
    NAME = "Midfielder"
    DESCRIPTION = "Links the side: offers a free passing angle, finds runners, closes the carrier or screens the defence."
    SETTINGS = {"attack": (0.5, "Goes forward"), "press": (0.6, "Closes the carrier"), "shoot": (0.5, "Willing to shoot"),
                "cut": (0.8, "Cuts the lane to the next receiver")}

    def wants_ball(self, s):
        if self.ball_is_mine(s, margin=4.0):
            return True
        return s.lost and not s.calls.get("ball") and s.my_t < 50.0 + 90.0 * self.set["press"]

    def choose(self, s, bp):
        tgt, lane, dist = self.shot(s, bp)
        reach = (240.0 + 140.0 * self.set["shoot"]) * min(s.hw / 370.0, 1.2)
        if dist < reach and (lane > 24.0 or dist < reach * 0.45):
            return "shoot", tgt
        ps = [p for p in self.passes(s, bp, max_d=420.0, through=0.5) if p[1].intent != "cover"]
        fwd = [p for p in ps if (p[2].real - bp.real) * s.ax > 20.0]
        if fwd:
            self._target_mate = fwd[0][1]
            return "pass", fwd[0][2]
        pressure = self.pressure(s, bp)
        if ps and pressure < 45.0 and s.x(bp) < 0.3:            # closed down with nothing ahead: back to a teammate
            self._target_mate = ps[0][1]
            return "pass", ps[0][2]
        if s.danger and pressure < 50.0:
            return "clear", self.clear_aim(s, bp)
        return "dribble", self.dribble_aim(s, bp)

    def off_ball(self, s):
        if s.have:
            return Act(kit.arrive(s.me, self.spot(s, passing_angle(s, self.set["attack"]))), intent="open")
        _, carrier = kit.nearest(s.opps, s.ball)
        rest = [o for o in s.opps if o is not carrier]
        if rest:                                             # the lane to the next receiver, if it is near enough to cut it
            recv = min(rest, key=lambda o: abs(o.pos - carrier.pos) + 0.5 * abs(o.pos - s.me.pos))
            lane = lerp(carrier.pos, recv.pos, 0.6)
            if abs(lane - s.me.pos) < 400.0 * self.set["cut"]:
                return Act(kit.rush(s.me, lane, 14.0), intent="none")
        target = self.cover_spot(s, 130.0 - 40.0 * self.set["press"])
        fx = clamp(s.x(target), -0.6, 0.35)
        return Act(kit.rush(s.me, self.spot(s, complex(s.ax * fx * s.hw, target.imag * 0.85)), 18.0), intent="none")
