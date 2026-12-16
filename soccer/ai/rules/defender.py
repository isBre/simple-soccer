"""Defender: between the ball and our goal. Without the ball it goes at the carrier in our part of the pitch when no teammate does,
else marks the most advanced opponent nobody marks yet, goal-side. When we have the ball it stays behind it as the way back. On the
ball it plays the safe pass forward, else clears."""
from ...core.act import Act
from ...core.vec import clamp
from . import kit
from .base import RuleAgent


class Defender(RuleAgent):
    NAME = "Defender"
    DESCRIPTION = "Stays goal-side, meets the carrier in its own part of the pitch, marks who is free and plays the safe pass out."
    SETTINGS = {"step": (0.5, "Steps out to the carrier"), "tight": (0.6, "How tight it marks"), "build": (0.5, "Plays out instead of clearing")}

    def wants_ball(self, s):
        if not s.mates:                                      # alone (1v1): nobody else plays the ball
            return self.ball_is_mine(s)
        x = s.x(s.my_pt)
        if x > 0.45:
            return False
        if self.ball_is_mine(s, margin=3.0 if x < 0.0 else -8.0):
            return True
        # their ball in our part of the pitch and nobody on it: meet the carrier
        return s.lost and x < -0.3 + 0.5 * self.set["step"] and not s.calls.get("ball") and s.my_t < 50.0 + 60.0 * self.set["step"]

    def choose(self, s, bp):
        ps = [p for p in self.passes(s, bp, max_d=420.0, through=0.3) if p[1].intent != "cover" and (p[2].real - bp.real) * s.ax > -60.0]
        pressure = self.pressure(s, bp)
        if ps and (pressure > 45.0 or ps[0][0] > 60.0):
            self._target_mate = ps[0][1]
            return "pass", ps[0][2]
        if s.x(bp) < -0.1 and pressure < 60.0 + 60.0 * (1.0 - self.set["build"]):
            return "clear", self.clear_aim(s, bp)
        return "dribble", self.dribble_aim(s, bp, look=100.0)

    def mark(self, s):
        """The most advanced opponent on our side of the pitch that no teammate stands goal-side of, or None."""
        best, best_s = None, 0.0
        _, carrier = kit.nearest(s.opps, s.ball)
        for o in s.opps:
            x = s.x(o.pos)
            if o is carrier or x > 0.25:
                continue
            if any(abs(b.pos - o.pos) < 90.0 and s.x(b.pos) < x and b.intent != "cover" for b in s.mates):
                continue
            sc = 1.0 - x - abs(o.pos - s.me.pos) / s.hw
            if sc > best_s:
                best, best_s = o, sc
        return best

    def off_ball(self, s):
        if s.have:                                           # the way back: behind the ball, on its own side of it
            side = 1.0 if s.me.pos.imag >= s.ball.imag else -1.0
            fx = clamp(s.x(s.ball) - 0.35, -0.75, 0.1)
            target = complex(s.ax * fx * s.hw, clamp(s.ball.imag * 0.4 + side * 90.0, -0.6 * s.hh, 0.6 * s.hh))
            return Act(kit.arrive(s.me, self.spot(s, target)), intent="open")
        o = self.mark(s)
        if o is not None:
            target = kit.goal_side(s.v, s.me.team, o.pos + o.vel * 8.0, s.ball, self.set["tight"])
        else:
            target = self.cover_spot(s, 170.0)
            fx = clamp(s.x(target), -0.8, -0.1)
            target = complex(s.ax * fx * s.hw, target.imag)
        return Act(kit.rush(s.me, self.spot(s, target), 14.0), intent="none")
