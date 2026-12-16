"""Forward: the end of our attacks. When we have the ball it runs for the gap behind or between the last defenders ("run"); when they
have it, it stays up the pitch as the way out and goes only at their first pass. On the ball it shoots early and lays it off when it
is closed down. Two of them keep apart: neither runs for the gap the other is near."""
from ...core.act import Act
from ...core.vec import INF, clamp
from . import kit
from .base import RuleAgent


class Forward(RuleAgent):
    NAME = "Forward"
    DESCRIPTION = "Runs for the gap behind the last defenders, stays up as the way out, shoots early and lays off when closed down."
    SETTINGS = {"run": (0.6, "Runs in behind instead of showing for the ball"), "greed": (0.8, "Shoots instead of passing"),
                "press": (0.5, "Goes at their first pass")}
    GUARDS = False

    def wants_ball(self, s):
        x = s.x(s.my_pt)
        if self.ball_is_mine(s, margin=6.0 if x > -0.15 else -15.0):
            return True
        return s.lost and x > 0.6 - 0.6 * self.set["press"] and not s.calls.get("ball") and s.my_t < 110.0

    def choose(self, s, bp):
        tgt, lane, dist = self.shot(s, bp)
        reach = (440.0 + 90.0 * self.set["greed"]) * min(s.hw / 370.0, 1.2)
        if dist < reach * 0.55 or (dist < reach and lane > 24.0 - 14.0 * self.set["greed"]):
            return "shoot", tgt
        ps = [p for p in self.passes(s, bp, max_d=300.0, through=0.4) if p[1].intent != "cover"]
        if ps and self.pressure(s, bp) < 70.0:
            self._target_mate = ps[0][1]
            return "pass", ps[0][2]
        return "dribble", self.dribble_aim(s, bp, look=100.0, spread=0.3)

    def off_ball(self, s):
        xs = sorted(s.x(o.pos) for o in s.opps)
        line = xs[-2] if len(xs) >= 2 else (xs[-1] if xs else 0.5)       # the last defender in front of their deepest player
        bx = s.x(s.ball)
        if s.have:
            fx = clamp(max(line + 0.1 * self.set["run"] - 0.06, bx + 0.12), 0.0, 0.86)
            best, best_s = 0.0, -INF
            for fy in (-0.5, -0.25, 0.0, 0.25, 0.5):                      # the gap: room, a lane from the ball, near the goal
                p = complex(s.ax * fx * s.hw, fy * s.hh)
                sc = min(kit.nearest(s.opps, p)[0], 120.0) + 0.8 * min(kit.lane_clearance(s.opps, s.ball, p), 70.0)
                sc -= 60.0 * abs(fy) + 0.2 * abs(p - s.me.pos)
                sc -= 0.6 * max(220.0 - kit.nearest(s.mates, p)[0], 0.0)      # not the gap a teammate runs for
                if sc > best_s:
                    best_s, best = sc, fy
            target = complex(s.ax * fx * s.hw, best * s.hh)
            run = fx > bx + 0.15
            go = kit.chase if run and abs(target - s.me.pos) > 40.0 else kit.arrive
            return Act(go(s.me, self.spot(s, target)), intent="run" if run else "open")
        fx = clamp(min(line - 0.05, bx + 0.45), 0.05, 0.6)
        y = s.ball.imag * 0.35
        for b in s.mates:                                             # another one up here: each keeps its own side
            if s.x(b.pos) > 0.0 and abs(b.pos.imag - y) < 200.0 and abs(b.pos - s.ball) > 60.0:
                y += 90.0 if s.me.pos.imag >= b.pos.imag else -90.0
                break
        return Act(kit.arrive(s.me, self.spot(s, complex(s.ax * fx * s.hw, y))), intent="none")
