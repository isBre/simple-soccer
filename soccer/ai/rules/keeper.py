"""Keeper: a goalkeeper by its own choice (the match knows no keeper). It stays near our goal and calls "cover", reads shots and
runs onto their path, comes out for a ball it reaches clearly first, and starts our attacks: a pass to a free teammate when it has
time, a clearance when it has not."""
from ...core.act import Act
from ...core.vec import clamp
from . import kit
from .base import RuleAgent


class Keeper(RuleAgent):
    NAME = "Keeper"
    DESCRIPTION = "Stays near our goal, narrows the angle, comes out for balls it reaches first and passes out to a free teammate."
    SETTINGS = {"sweep": (0.8, "Comes out of goal"), "build": (0.6, "Passes out instead of clearing")}

    def wants_ball(self, s):
        if not s.mates:                                      # alone (1v1): nobody else plays the ball
            return self.ball_is_mine(s)
        # a ball near our goal, reached clearly before any opponent: nobody is behind it
        if s.x(s.my_pt) > -0.55 + 0.4 * self.set["sweep"] or not self.ball_is_mine(s, margin=6.0):
            return False
        return s.my_t < s.opp_t - 8.0 + 6.0 * self.set["sweep"]

    def should_guard(self, s):
        if not s.mates:
            return False
        for b in s.calls.get("cover", ()):                   # another keeper is already deeper
            if s.x(b.pos) < s.x(s.me.pos) - 0.1:
                return False
        return not (s.have and s.x(s.ball) > 0.1)

    def choose(self, s, bp):
        pressure = self.pressure(s, bp)
        if pressure > 110.0 - 70.0 * self.set["build"]:
            ps = [p for p in self.passes(s, bp, max_d=480.0, through=0.3) if (p[2].real - bp.real) * s.ax > -20.0]
            if ps and ps[0][0] > 60.0 - 60.0 * self.set["build"]:
                self._target_mate = ps[0][1]
                return "pass", ps[0][2]
        return "clear", self.clear_aim(s, bp)

    def off_ball(self, s):
        # we have the ball up the pitch: off the line behind the play, still the last one
        fx = clamp(s.x(s.ball) - 0.9 + 0.3 * self.set["sweep"], -0.88, -0.45)
        return Act(kit.arrive(s.me, self.spot(s, complex(s.ax * fx * s.hw, s.ball.imag * 0.2))), intent="cover")
