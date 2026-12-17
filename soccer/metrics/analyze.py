"""What every player did in one match, from its trace (trace.py): analyze(trace) -> {"version", "defs", "players", "events"}.

The layers (docs/match_metrics.md has the definitions and why):
  spells     consecutive touches by one player with nobody else touching in between; a short spell without a kick is a
             deflection (the ball bounced off someone: nobody controlled it)
  kicks      each kick is judged by its path and the reach model (reach.py): a shot (heading for the goal mouth), a pass (a
             teammate was going to get it first, or did), a knock-on (the kicker was going to get it back: part of his dribble),
             a clearance (no teammate as target, from the own third) or a loose kick
  outcomes   the next spell that is not a deflection: a teammate's (pass completed), an opponent's (pass failed / ball won)
  goals      the scorer (a defender's touch on a ball already going in belongs to the attacker; one that sent it in is an own goal), the assist (the last completed pass to the scorer;
             his own touches and the opponents' deflections in between do not cancel it), key passes and xA
  ball wins  interception (the ball won from an opponent who had it: his pass, knock-on or carry), recovery (a loose ball), both
             only if the winner keeps it; block (a shot that was not heading in), save (the first touch on a ball that was
             heading into our goal mouth)
  take-ons   a carry (one player's spells, with only deflections in between) that gets past an opponent who was goal-side and
             close, keeping the ball
  positions  where a player is while the ball is in play (own-attack frame): depth and width, distance to the ball with and
             without the ball (possession: the side of the last controlling spell), how often it is its side's deepest or most
             advanced player, distance to its nearest teammate, and what it calls (its intent, when the trace has the calls).
             Stored as sums over the play ticks with their own tick counts (POS), so any number of matches averages exactly

Players are indexed in the trace's meta order. Positions in events are world coordinates (team 0 attacks right)."""
import math

import numpy as np

from ..core.public import INTENTS, PLAYING
from ..core.rating import shot_xg
from .defs import DEFAULT, METRICS_VERSION
from .reach import BALL_R, ball_path, reach_ticks

COUNTS = ("touches", "passes_ok", "passes_failed", "progressive_passes", "combos", "key_passes", "assists", "shots",
          "shots_on_target", "goals", "own_goals", "big_chances", "take_ons_won", "take_ons_failed", "dispossessed", "knock_ons",
          "clearances", "loose_kicks", "interceptions", "recoveries", "blocks", "saves", "box_touches",
          "progressive_carries", "calls")
SUMS = ("xg", "xa", "pass_px", "goals_prevented", "carry_px", "distance")
# positions: sums over the play ticks (a tick weighs the trace's rate) and the ticks they were taken over; averages are the ratio of
# two of them (elo/metrics.py RATIOS), never a rate per 90 s
#   pos_t        play ticks                          depth_s / width_s   depth (-1 own goal line .. +1 the other) / |y| / half height
#   ball_in_*    distance to the ball (px) while its side has the ball    ball_out_*  ... while the other side has it
#   mate_*       distance to the nearest teammate (px), ticks with a teammate (sides of 2 or more)
#   deepest_t / highest_t   ticks as its side's deepest / most advanced player (taken over mate_t)
#   call_t       ticks with known calls       call_<c>_t   ticks calling c (ball, open, run, cover)
POS = ("pos_t", "depth_s", "width_s", "ball_in_s", "ball_in_t", "ball_out_s", "ball_out_t", "mate_s", "mate_t", "deepest_t",
       "highest_t", "call_t") + tuple("call_%s_t" % c for c in INTENTS[1:])
# where a player stands while the ball is in play, as play ticks per cell of a HEAT_GX x HEAT_GY grid over the pitch in its own
# attacking frame (its side attacks right, the pitch turned half a turn for the other side, so its left stays its left): "all", and
# split by possession "in" (its side has the ball) / "out" (the other side has it). Row-major from the top (negative y), the
# cells sum to pos_t; kept apart from the POS sums (elo/db.py pheat), a player page draws it as one heatmap
HEAT_GX, HEAT_GY = 12, 7


class Spell:
    __slots__ = ("k", "team", "t0", "t1", "touch_ticks", "kicks", "n", "period", "defl", "idx")

    def __init__(self, k, team, period, idx):
        self.k, self.team, self.period, self.idx = k, team, period, idx
        self.touch_ticks, self.kicks = [], []
        self.n = 0
        self.defl = False


class Kick:
    __slots__ = ("tick", "k", "team", "spell", "kind", "target", "pos", "xg", "on_target", "outcome", "receiver", "recv_tick",
                 "length", "expected")

    def __init__(self, tick, k, team, spell, pos):
        self.tick, self.k, self.team, self.spell, self.pos = tick, k, team, spell, pos
        self.kind, self.target, self.xg, self.on_target = "", -1, 0.0, False
        self.outcome, self.receiver, self.recv_tick, self.length, self.expected = "", -1, -1, 0.0, -1


KICK_TAIL = 2                   # a body contact this soon after a kick is the same action (the ball leaving the foot)


def _ends_with_kick(s, tk):
    """The kick at tk is the last thing the spell s did (nothing but its own contact after it)."""
    return tk == s.kicks[-1] and s.t1 - tk <= KICK_TAIL


class _Match:
    def __init__(self, trace, d, xg_fn):
        self.tr, self.d, self.xg_fn = trace, d, xg_fn
        self.pitch = trace.meta["pitch"]
        self.hw = float(self.pitch["half_w"])
        self.gh = float(self.pitch["goal_half"])
        self.team = [int(p["team"]) for p in trace.meta["players"]]
        self.n = len(self.team)
        self.goals = sorted(trace.meta.get("goals", []), key=lambda g: g["tick"])
        self.goal_ticks = [int(g["tick"]) for g in self.goals]
        self.st = {k: [0] * self.n for k in COUNTS}
        self.st.update({k: [0.0] * self.n for k in SUMS + POS})
        self.heat = [None] * self.n          # HEAT grids per player (positions())
        self.events = []
        self.ledger = []                     # (tick, k, key, v): when each counted action that the grade reads happened (timeline.py)

    # ------------------------------------------------------------ helpers

    @staticmethod
    def ax(team):
        return 1.0 if team == 0 else -1.0

    def period_of(self, tick):
        return int(np.searchsorted(self.goal_ticks, tick, side="left"))

    def ball_at(self, tick):
        return self.tr.bodies[self.tr.row_of(tick), -1]

    def pos_at(self, tick, k):
        return self.tr.bodies[self.tr.row_of(tick), k, :2]

    def ev(self, kind, tick, k, a=None, b=None, v=0.0, **extra):
        e = {"kind": kind, "tick": int(tick), "k": int(k), "team": self.team[k] if k >= 0 else -1}
        if a is not None:
            e["a"] = [round(float(a[0]), 1), round(float(a[1]), 1)]
        if b is not None:
            e["b"] = [round(float(b[0]), 1), round(float(b[1]), 1)]
        if v:
            e["v"] = round(float(v), 3)
        e.update(extra)
        self.events.append(e)
        return e

    def add(self, key, k, v=1, tick=None):
        """Counts v for player k; with a tick, the moment it happened goes into the ledger (every key grade.py reads has one)."""
        self.st[key][k] += v
        if tick is not None:
            self.ledger.append((int(tick), k, key, v))

    # ------------------------------------------------------------ layers

    def spells(self):
        d = self.d
        T = sorted(self.tr.touches.tolist(), key=lambda r: (r[0], -r[2], r[1]))      # the engine's order: kicks, then contacts
        out = []
        cur = None
        last_tick = -999
        for tick, k, kicked in T:
            per = self.period_of(tick)
            if cur is None or cur.k != k or cur.period != per:
                cur = Spell(k, self.team[k], per, len(out))
                out.append(cur)
                cur.n = 1
                cur.t0 = tick
            elif tick - last_tick >= d.merge_ticks:
                cur.n += 1
            cur.t1 = tick
            cur.touch_ticks.append(tick)
            if kicked:
                cur.kicks.append(tick)
            last_tick = tick
        tr = self.tr
        for j, s in enumerate(out):
            s.defl = False
            if not s.kicks and s.t1 - s.t0 <= d.deflect_ticks:
                end = s.t1 + d.deflect_ticks
                if j + 1 < len(out):
                    end = min(end, out[j + 1].t0 - 1)
                i0, i1 = tr.row_of(s.t1), tr.row_of(end)
                gap = np.hypot(*(tr.bodies[i0:i1 + 1, s.k, :2] - tr.bodies[i0:i1 + 1, -1, :2]).T)
                held = end - s.t1 >= d.deflect_ticks // 2 and bool((gap <= d.hold_px).all())
                s.defl = not held
            self.add("touches", s.k, s.n)
        self.sp = out
        return out

    def next_control(self, s):
        """The next spell after s in its period that is not a deflection (None: a goal or the end came first)."""
        for s2 in self.sp[s.idx + 1:]:
            if s2.period != s.period:
                return None
            if not s2.defl:
                return s2
        return None

    def prev_control(self, s):
        for s2 in reversed(self.sp[:s.idx]):
            if s2.period != s.period:
                return None
            if not s2.defl:
                return s2
        return None

    def kicks(self):
        d, hw, gh = self.d, self.hw, self.gh
        self.kk = []
        for s in self.sp:
            for j, tk in enumerate(s.kicks):
                i = self.tr.row_of(tk)
                b = self.tr.bodies[i, -1]
                kc = Kick(tk, s.k, s.team, s, b[:2].copy())
                ax = self.ax(s.team)
                path = ball_path(b[:2], b[2:], self.pitch, d.horizon)
                c = path.cross
                if c is not None and c[2] == ax and abs(c[1]) < gh + d.shot_margin and c[3] >= d.shot_min_speed:
                    kc.kind = "shot"
                    kc.on_target = abs(c[1]) < gh - BALL_R
                    kc.xg = float(self.xg_fn(complex(b[0], b[1]), ax * hw, gh))
                else:
                    P, U = self.tr.bodies[i, :-1, :2], self.tr.bodies[i, :-1, 2:]
                    kc.kind, kc.target, kc.expected, tt = self._target(s, b, path, P, U)
                    if kc.target >= 0:
                        kc.length = float(np.hypot(*(path.pos[tt] - b[:2])))
                if not _ends_with_kick(s, tk):
                    kc.outcome = "self"                     # he touched it again before anyone else
                else:
                    s2 = self.next_control(s)
                    if s2 is None:
                        kc.outcome = "none"
                    elif s2.k == s.k:
                        kc.outcome = "self"
                    elif s2.team == s.team:
                        kc.outcome, kc.receiver, kc.recv_tick = "ok", s2.k, s2.t0
                    else:
                        kc.outcome, kc.receiver, kc.recv_tick = "lost", s2.k, s2.t0
                if kc.outcome == "ok" and kc.kind in ("knock", "clear", "loose"):
                    kc.kind = "pass"                        # it reached a teammate: a pass after all
                if kc.kind == "pass" and kc.outcome == "ok":
                    kc.length = float(np.hypot(*(self.ball_at(kc.recv_tick)[:2] - kc.pos)))
                if kc.kind == "pass" and kc.length < d.min_pass_px:
                    kc.kind = "combo"
                self.kk.append(kc)
                self._count_kick(kc)
        self.kick_at = {(kc.tick, kc.k): kc for kc in self.kk}

    def _target(self, s, b, path, P, U):
        """What a kick (not a shot) was for, judged as if the opponents were not there: (kind, target, first to the ball, the
        tick the target gets it).
          pass   the path is aimed at a teammate (passes within aim_px of where he is heading) before the kicker could get it back,
                 or a teammate reaches it first among us and no later than pass_slack after the first opponent
          knock  the kicker himself gets there first among us, and not far behind the first opponent: a knock-on (his dribble)
          clear  none of us is the target, kicked from our own third; loose otherwise"""
        d, n = self.d, self.n
        start = [d.self_grace if q == s.k else 1 for q in range(n)]
        rt = reach_ticks(path, P, U, start)
        first = int(np.argmin(rt))
        expected = first if rt[first] <= d.horizon else -1
        mates = [q for q in range(n) if self.team[q] == s.team and q != s.k]
        opps = [q for q in range(n) if self.team[q] != s.team]
        opp = min([rt[q] for q in opps] + [d.horizon + 1])
        me = rt[s.k]
        if mates:
            aim = reach_ticks(path, P, U, start, run=False, extra=d.aim_px)
            m = min(mates, key=lambda q: aim[q])
            if aim[m] <= d.horizon and aim[m] < me:
                return "pass", m, expected, int(min(rt[m], aim[m]))
            m = min(mates, key=lambda q: rt[q])
            if rt[m] <= d.horizon and rt[m] < me and rt[m] <= opp + d.pass_slack:
                return "pass", m, expected, int(rt[m])
        if me <= d.horizon and me <= opp + d.pass_slack:
            return "knock", s.k, expected, int(me)
        if b[0] * self.ax(s.team) / self.hw < d.clear_zone:
            return "clear", -1, expected, 0
        return "loose", -1, expected, 0

    def resolved(self, kc):
        """The tick a shot's outcome is known: the goal, or the next control of the ball."""
        s2 = self.next_control(kc.spell)
        if s2 is not None:
            return s2.t0
        gi = kc.spell.period
        return self.goal_ticks[gi] if gi < len(self.goal_ticks) else kc.tick

    def _count_kick(self, kc):
        k, d = kc.k, self.d
        if kc.kind == "shot":
            self.add("shots", k)
            self.add("xg", k, kc.xg)
            if kc.on_target:
                self.add("shots_on_target", k, tick=kc.tick)
            if kc.xg >= d.big_chance_xg:
                self.add("big_chances", k, tick=self.resolved(kc))
            self.ev("shot_on" if kc.on_target else "shot", kc.tick, k, kc.pos, v=kc.xg)
        elif kc.kind == "pass":
            if kc.outcome == "ok":
                self.add("passes_ok", k, tick=kc.recv_tick)
                self.add("pass_px", k, kc.length)
                rb = self.ball_at(kc.recv_tick)[:2]
                if (rb[0] - kc.pos[0]) * self.ax(kc.team) >= d.progressive * self.hw:
                    self.add("progressive_passes", k, tick=kc.recv_tick)
                self.ev("pass_ok", kc.tick, k, kc.pos, rb, to=kc.receiver, length=round(kc.length, 1))
            elif kc.outcome == "lost":
                self.add("passes_failed", k, tick=kc.recv_tick)
                self.ev("pass_fail", kc.tick, k, kc.pos, self.ball_at(kc.recv_tick)[:2], target=kc.target, to=kc.receiver,
                        length=round(kc.length, 1))
        elif kc.kind == "combo":
            self.add("combos", k)
        elif kc.kind == "knock":
            self.add("knock_ons", k)
        elif kc.kind == "clear":
            self.add("clearances", k)
            self.ev("clear", kc.tick, k, kc.pos)
        elif kc.kind == "loose":
            self.add("loose_kicks", k, tick=kc.tick)

    def kept(self, s2):
        """Did the player of spell s2 keep the ball: the next control (deflections skipped) within win_keep_ticks of his first
        touch is not an opponent's (his own or a teammate's, or nobody's before a goal or the end)."""
        nxt = self.next_control(s2)
        return nxt is None or nxt.t0 - s2.t0 > self.d.win_keep_ticks or nxt.team == s2.team

    def wins(self):
        """How each team got the ball from the other (one per change of control). Winning it from an opponent who had it (his
        pass, his knock-on, his carry) is an interception, any other ball (a clearance, a loose kick, a touch long ago) a recovery;
        both only if the winner keeps it. A ball won and lost straight back is nobody's: no win, and taking it back is no win."""
        d = self.d
        lost = set()                                        # spells that won the ball and lost it at once
        for s2 in self.sp:
            if s2.defl:
                continue
            s1 = self.prev_control(s2)
            if s1 is None or s1.team == s2.team or s1.idx in lost:
                continue
            kc = self.kick_at.get((s1.kicks[-1], s1.k)) if s1.kicks else None
            last_kick = kc is not None and _ends_with_kick(s1, kc.tick)
            if last_kick and kc.kind == "shot":
                continue                                    # a shot stopped: a save or a block (touch level, below)
            if last_kick and kc.kind in ("pass", "knock") and s2.t0 - kc.tick <= d.intercept_ticks:
                what = kc.kind
            elif not last_kick and s2.t0 - s1.t1 <= d.carry_ticks:
                what = "carry"
            else:
                what = ""
            if not self.kept(s2):
                lost.add(s2.idx)
                continue
            b = self.ball_at(s2.t0)[:2]
            if what:
                self.add("interceptions", s2.k, tick=s2.t0)
                if what != "pass":
                    self.add("dispossessed", s1.k, tick=s2.t0)
                self.ev("intercept", s2.t0, s2.k, b, frm=s1.k, what=what)
            else:
                if last_kick and kc.kind == "knock":
                    self.add("dispossessed", s1.k, tick=s2.t0)
                self.add("recoveries", s2.k, tick=s2.t0)
                self.ev("recovery", s2.t0, s2.k, b, frm=s1.k)

    def stops(self):
        """Saves and blocks: the first touch of a player on a ball that was not his own."""
        d, gh = self.d, self.gh
        shots = [kc for kc in self.kk if kc.kind == "shot"]
        for s in self.sp:
            prev = self.sp[s.idx - 1] if s.idx > 0 and self.sp[s.idx - 1].period == s.period else None
            if prev is None:
                continue
            t = s.t0
            i = self.tr.row_of(t) - 1
            if i < 0 or self.tr.tick[i] < prev.t1:
                continue
            b = self.tr.bodies[i, -1]
            own = -self.ax(s.team)
            src = self.kick_at.get((prev.kicks[-1], prev.k)) if prev.kicks else None
            if prev.team == s.team and src is not None and src.target == s.k:
                continue                                    # a teammate's pass to him: a reception, not a save
            path = ball_path(b[:2], b[2:], self.pitch, d.save_horizon)
            c = path.cross
            if c is not None and c[2] == own and abs(c[1]) < gh - BALL_R and c[3] >= d.save_min_speed:
                # was it in vain? a goal against us right after
                g = self.period_of(t)
                if g < len(self.goals) and self.goals[g]["team"] != s.team and self.goals[g]["tick"] - t <= 45:
                    continue
                P, U = self.tr.bodies[i, :-1, :2], self.tr.bodies[i, :-1, 2:]
                rt = reach_ticks(path, P, U)
                others = [q for q in range(self.n) if self.team[q] == s.team and q != s.k]
                alone = all(rt[q] >= c[0] for q in others)
                val = 1.0 if alone else d.save_shared
                self.add("saves", s.k)
                self.add("goals_prevented", s.k, val, tick=t)
                self.ev("save", t, s.k, b[:2], v=val, frm=prev.k, shot=bool(src is not None and src.kind == "shot"))
                continue
            # a block: an opponent's shot, not heading in, stopped before anyone controlled it
            sh = [kc for kc in shots if kc.team != s.team and kc.tick <= t and self.period_of(kc.tick) == s.period]
            if sh:
                kc = sh[-1]
                between = [x for x in self.sp[kc.spell.idx + 1:s.idx] if not x.defl]
                if not between and t - kc.tick <= d.intercept_ticks:
                    self.add("blocks", s.k, tick=t)
                    self.ev("block", t, s.k, b[:2], frm=kc.k)

    def received_from(self, k, end_tick):
        """The completed pass that gave player k the ball he still had at end_tick (his own touches and deflections in between
        allowed, nobody else's control), within assist_ticks; None if there is none."""
        best = None
        for kc in self.kk:
            if kc.kind == "pass" and kc.outcome == "ok" and kc.receiver == k and kc.recv_tick <= end_tick \
                    and end_tick - kc.recv_tick <= self.d.assist_ticks and self.period_of(kc.recv_tick) == self.period_of(end_tick):
                if best is None or kc.recv_tick > best.recv_tick:
                    best = kc
        if best is None:
            return None
        for s in self.sp:
            if best.recv_tick < s.t0 < end_tick and not s.defl and s.k != k:
                return None
        return best

    def going_in(self, s, T, gt):
        """Was the ball going into the goal team T attacks just before spell s (a defender's) began, and was s only a touch (not
        a ball he had: longer than deflect_ticks)?"""
        if s.t1 - s.t0 > self.d.deflect_ticks:
            return False
        i = self.tr.row_of(s.t0) - 1
        if i < 0:
            return False
        b = self.tr.bodies[i, -1]
        c = ball_path(b[:2], b[2:], self.pitch, max(60, gt - s.t0 + 60)).cross
        return c is not None and c[2] == self.ax(T) and abs(c[1]) < self.gh - BALL_R

    def scoring(self):
        hw = self.hw
        for kc in self.kk:
            if kc.kind == "shot":
                p = self.received_from(kc.k, kc.tick)
                if p is not None and p.k != kc.k:
                    self.add("key_passes", p.k, tick=kc.tick)
                    self.add("xa", p.k, kc.xg)
        for gi, g in enumerate(self.goals):
            T, gt = int(g["team"]), int(g["tick"])
            before = [s for s in self.sp if s.period == gi and s.t0 <= gt]
            if not before:
                continue
            # the defenders' spells after the attackers' last touch, latest first: a defender who had the ball, or whose touch
            # met a ball that was not going in, put it in himself (an own goal); touches on a ball already going in do not count
            scorer, own, j = -1, False, len(before) - 1
            while j >= 0 and before[j].team != T:
                if not self.going_in(before[j], T, gt):
                    scorer, own = before[j].k, True
                    break
                j -= 1
            if not own:
                if j < 0:
                    scorer, own = before[0].k, True
                else:
                    scorer = before[j].k
            if own:
                self.add("own_goals", scorer, tick=gt)
                self.ev("own_goal", gt, scorer, self.ball_at(gt)[:2])
                continue
            self.add("goals", scorer, tick=gt)
            a = self.received_from(scorer, gt)
            assist = a.k if a is not None and a.k != scorer else -1
            if assist >= 0:
                self.add("assists", assist, tick=gt)
            self.ev("goal", gt, scorer, self.ball_at(gt)[:2], assist=assist)

    def carries(self):
        """Take-ons, progressive carries and the ball in the box, per carry (a player's spells with only deflections between)."""
        d, hw = self.d, self.hw
        bd, bh = float(self.pitch.get("box_depth", 165)), float(self.pitch.get("box_half", 190))
        groups = []
        for s in self.sp:
            if s.defl and groups and groups[-1][-1].k != s.k:
                continue
            if groups and groups[-1][-1].k == s.k and groups[-1][-1].period == s.period:
                groups[-1].append(s)
            elif not s.defl:
                groups.append([s])
        for g in groups:
            k, team = g[0].k, g[0].team
            ax = self.ax(team)
            t0, t1 = g[0].t0, g[-1].t1
            for s in g:
                for t in s.touch_ticks:
                    b = self.ball_at(t)
                    if b[0] * ax >= hw - bd and abs(b[1]) <= bh:
                        self.add("box_touches", k)
                        break
            gain = (self.ball_at(t1)[0] - self.ball_at(t0)[0]) * ax
            if gain > 0:
                self.add("carry_px", k, gain)
                if gain >= d.progressive * hw:
                    self.add("progressive_carries", k, tick=t1)
            nxt = self.next_control(g[-1])
            lost_to = nxt.k if nxt is not None and nxt.team != team and nxt.t0 - t1 <= d.intercept_ticks else -1
            i0, i1 = self.tr.row_of(t0), self.tr.row_of(t1)
            me = self.tr.bodies[i0:i1 + 1, k, :2]
            beaten, engaged, past_at = [], [], []
            for o in range(self.n):
                if self.team[o] == team:
                    continue
                op = self.tr.bodies[i0:i1 + 1, o, :2]
                ahead = (op[:, 0] - me[:, 0]) * ax
                close = np.hypot(op[:, 0] - me[:, 0], op[:, 1] - me[:, 1]) <= d.engage_px
                eng = np.flatnonzero(close & (ahead > 0))
                if not len(eng):
                    continue
                engaged.append(o)
                past = np.flatnonzero(ahead[eng[0]:] < -d.beat_margin)
                if len(past):
                    tp = int(self.tr.tick[i0 + eng[0] + past[0]])
                    if t1 - tp >= d.keep_ticks or lost_to < 0:
                        beaten.append(o)
                        past_at.append(tp)
            if beaten:
                self.add("take_ons_won", k, tick=min(past_at))
                self.ev("take_on", t0, k, self.ball_at(t0)[:2], self.ball_at(t1)[:2], beaten=beaten, end=int(t1))
            elif lost_to >= 0 and lost_to in engaged and t1 - t0 >= d.attempt_ticks:
                self.add("take_ons_failed", k, tick=t1)
                self.ev("take_on_fail", t0, k, self.ball_at(t0)[:2], self.ball_at(t1)[:2], by=lost_to, end=int(t1))

    def distance(self):
        P = self.tr.bodies[:, :-1, :2]
        play = (self.tr.state[1:] == PLAYING) & (np.diff(self.tr.tick) <= 4)
        step = np.hypot(*(P[1:] - P[:-1]).transpose(2, 0, 1))
        for k in range(self.n):
            self.st["distance"][k] = float(step[play, k].sum())

    def possession(self):
        """(T,) the side that has the ball at each row: the team of the last controlling spell (deflections skipped) of the
        period, -1 before the period's first one."""
        tick = self.tr.tick
        poss = np.full(len(tick), -1, np.int8)
        ctrl = [s for s in self.sp if not s.defl]
        for j, s in enumerate(ctrl):
            nxt = ctrl[j + 1] if j + 1 < len(ctrl) and ctrl[j + 1].period == s.period else None
            end = nxt.t0 if nxt is not None else (self.goal_ticks[s.period] + 1 if s.period < len(self.goal_ticks) else int(tick[-1]) + 1)
            i0, i1 = np.searchsorted(tick, s.t0, side="left"), np.searchsorted(tick, end, side="left")
            poss[i0:i1] = s.team
        return poss

    def positions(self):
        """The POS sums of every player over the play rows (the ball in play, no kickoff pending: the rows of play_ticks)."""
        tr = self.tr
        mask = (tr.state == PLAYING) & (tr.kickoff == 0)
        if not mask.any():
            return
        w = float(tr.meta.get("rate", 1))
        hh = float(self.pitch.get("half_h", 300.0))
        P = tr.bodies[mask, :-1, :2].astype(np.float64)
        B = tr.bodies[mask, -1, :2].astype(np.float64)
        poss = self.possession()[mask]
        calls = tr.calls[mask] if tr.calls is not None else None
        ball = np.hypot(P[:, :, 0] - B[:, None, 0], P[:, :, 1] - B[:, None, 1])
        cells = HEAT_GX * HEAT_GY
        for t in (0, 1):
            idx = [k for k in range(self.n) if self.team[k] == t]
            if not idx:
                continue
            depth = P[:, idx, 0] * self.ax(t) / self.hw
            deepest, highest = np.argmin(depth, axis=1), np.argmax(depth, axis=1)
            for j, k in enumerate(idx):
                st = self.st
                st["pos_t"][k] = w * len(depth)
                st["depth_s"][k] = w * float(depth[:, j].sum())
                st["width_s"][k] = w * float((np.abs(P[:, k, 1]) / hh).sum())
                mine, theirs = poss == t, poss == 1 - t
                st["ball_in_s"][k], st["ball_in_t"][k] = w * float(ball[mine, k].sum()), w * float(mine.sum())
                st["ball_out_s"][k], st["ball_out_t"][k] = w * float(ball[theirs, k].sum()), w * float(theirs.sum())
                gx = np.clip(((depth[:, j] + 1.0) * 0.5 * HEAT_GX).astype(int), 0, HEAT_GX - 1)
                gy = np.clip(((P[:, k, 1] * self.ax(t) / hh + 1.0) * 0.5 * HEAT_GY).astype(int), 0, HEAT_GY - 1)
                c = gy * HEAT_GX + gx
                self.heat[k] = {part: [round(w * float(x)) for x in np.bincount(c[sel], minlength=cells)]
                                for part, sel in (("all", slice(None)), ("in", mine), ("out", theirs))}
                if len(idx) > 1:
                    mates = [q for q in idx if q != k]
                    near = np.min(np.hypot(P[:, mates, 0] - P[:, k, None, 0], P[:, mates, 1] - P[:, k, None, 1]), axis=1)
                    st["mate_s"][k], st["mate_t"][k] = w * float(near.sum()), w * len(near)
                    st["deepest_t"][k] = w * float((deepest == j).sum())
                    st["highest_t"][k] = w * float((highest == j).sum())
                if calls is not None:
                    c = calls[:, k]
                    st["call_t"][k] = w * len(c)
                    for i, name in enumerate(INTENTS[1:], 1):
                        st["call_%s_t" % name][k] = w * float((c == i).sum())
        if tr.calls is not None:                                      # a new call (none -> a call, or one call -> another) in play
            new = (tr.calls[1:] != tr.calls[:-1]) & (tr.calls[1:] != 0) & mask[1:, None]
            for k in range(self.n):
                self.st["calls"][k] = int(new[:, k].sum())

    def run(self):
        self.spells()
        self.kicks()
        self.wins()
        self.stops()
        self.scoring()
        self.carries()
        self.distance()
        self.positions()
        players = []
        for k, p in enumerate(self.tr.meta["players"]):
            row = {"k": k, "uid": p["uid"], "team": p["team"], "id": p.get("id", ""), "name": p.get("name", ""),
                   "kind": p.get("kind", "")}
            for key in COUNTS:
                row[key] = int(self.st[key][k])
            for key in SUMS + POS:
                row[key] = round(float(self.st[key][k]), 3)
            if self.heat[k] is not None:
                row["heat"] = self.heat[k]
            players.append(row)
        self.events.sort(key=lambda e: e["tick"])
        play = int(((self.tr.state == PLAYING) & (self.tr.kickoff == 0)).sum()) * int(self.tr.meta.get("rate", 1))
        return {"version": METRICS_VERSION, "defs": self.d.dict(), "players": players, "events": self.events,
                "play_ticks": play, "scores": self.tr.meta.get("scores"), "exact": self.tr.meta.get("exact", True)}


def detail(trace, defs=DEFAULT, xg=shot_xg):
    """The analysis with its parts kept (spells .sp, kicks .kk, goals, .ledger, .result): for exploration, the clips and the grade
    step by step (timeline.py)."""
    m = _Match(trace, defs, xg)
    m.result = m.run()
    return m


def analyze(trace, defs=DEFAULT, xg=shot_xg):
    """The metrics of one match: {"version", "defs", "players": [one row per player], "events": [located events], ...}."""
    return _Match(trace, defs, xg).run()


def per90(rows, play_ticks):
    """Counts per 90 s of play (the rated match length)."""
    f = 90.0 * 60.0 / max(play_ticks, 1)
    return [{k: (v * f if isinstance(v, (int, float)) and k in COUNTS + SUMS else v) for k, v in r.items()} for r in rows]
