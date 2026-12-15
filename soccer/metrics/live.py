"""The match metrics' events while the match is played (analyze.py works on a finished trace): what the training rewards with
`events live` (rl/env.py). The same definitions and thresholds (defs.py, reach.py); an event comes out as soon as its outcome is
known, so a pass pays when the receiver controls it, an interception when the ball was kept.

    live = Live(m)
    while ...:
        st = m.state; m.step(); live.after(st)
        for kind, uid, v in live.take(): ...

Events (kind, uid, v):
  pass_ok      a completed pass of at least min_pass_px (v = 1 when progressive, else 0); recv: its receiver
  pass_fail    a pass an opponent got
  key_pass     the pass that led to a shot (v = its xG); assist: ... to a goal
  intercept    the ball won from an opponent who had it, and kept
  save         the first touch on a ball heading into our mouth, no goal after it within 0.75 s (v = 1 when it also counts for a
               reward: no opponent controls the ball in that time, and only once per opponents' spell on the ball)
  clear        a clearance (v = 1 when it also counts for a reward: no opponent controls the ball within CLEAR_TICKS)
The v of save / clear is stricter than the metric on purpose: a parry back to the shooter or a clearance to an opponent could
otherwise be farmed. tests/test_metrics.py compares the events with analyze() on played matches."""
from ..core.public import GOAL, PLAYING
from ..core.rating import shot_xg
from .analyze import KICK_TAIL
from .defs import DEFAULT
from .reach import BALL_R, ball_path, reach_ticks

SAVE_TICKS = 45                   # a goal against this soon after the touch: no save (analyze.py stops)
CLEAR_TICKS = 60                  # an opponent on the ball this soon after a clearance: it cleared nothing


class _Spell:
    __slots__ = ("k", "team", "t0", "t1", "kick", "n_kicks", "ball0", "before", "held", "ctrl")

    def __init__(self, k, team, t, ball, before):
        self.k, self.team, self.t0, self.t1 = k, team, t, t
        self.kick = None                # its last kick: {"tick", "kind", "target", "pos", "length"}
        self.n_kicks = 0
        self.ball0, self.before = ball, before       # the ball at the first touch; (pos, vel) one tick before it
        self.held = True                # the player stayed within hold_px of the ball since his last touch
        self.ctrl = None                # None: not decided yet, True: controlled, False: a deflection


class Live:
    def __init__(self, m, d=DEFAULT):
        from .trace import pitch_meta
        self.m, self.d = m, d
        self.pitch = pitch_meta(m.pitch)
        self.hw, self.gh = float(m.pitch.half_w), float(m.pitch.goal_half)
        self.players = [p for t in (0, 1) for p in m.team_lists[t]]
        self.team = [p.team for p in self.players]
        self.on = [p in m.players for p in self.players]          # players training removed never count
        self.contact = [p.in_contact for p in self.players]
        self.kicked = [p.kick_used for p in self.players]
        self.out = []
        self._period()

    def _period(self):
        self.cur = None                 # the running spell
        self.undecided = []             # spells whose control is still open (in order)
        self.last = None                # the last controlled spell
        self.lost = False               # ... which won the ball and lost it straight back
        self.win, self._win_pays = None, False   # the spell that won the ball and waits for win_keep_ticks; is it an interception
        self.saves, self.clears = [], []
        self.recv = None                # (receiver, passer, tick) the pass that gave the ball to who has it now
        self.spells = []                # this period's last spells (the scorer)
        self.saved_from = None          # the opponents' spell the last paid save came from
        self.prev_ball = (self.m.ball.pos, self.m.ball.vel)

    def take(self):
        out, self.out = self.out, []
        return out

    def _ev(self, kind, k, v=0.0):
        self.out.append((kind, self.players[k].uid, v))

    # ------------------------------------------------------------ one tick

    def after(self, state_before):
        """Call after every m.step() with the state before it."""
        m = self.m
        t = m.tick
        touched = None
        for k, p in enumerate(self.players):
            ku, ic = p.kick_used, p.in_contact
            if state_before == PLAYING and ((ku and not self.kicked[k]) or (ic and not self.contact[k])):
                touched = (touched or []) + [(not (ku and not self.kicked[k]), k)]
                if ku and not self.kicked[k] and ic and not self.contact[k]:
                    touched.append((True, k))
            self.kicked[k], self.contact[k] = ku, ic
        if state_before != PLAYING:
            if m.state == PLAYING:
                self._period()
            return
        if touched:
            for body, k in sorted(touched):                       # the engine's order: kicks, then contacts
                self._touch(t, k, not body)
        if self.undecided:
            self._decide(t)
        self._pending(t)
        self.prev_ball = (m.ball.pos, m.ball.vel)
        if m.state == GOAL:
            self._goal(m.goal_team, t)
            self._period()

    # ------------------------------------------------------------ touches and spells

    def _touch(self, t, k, kicked):
        s = self.cur
        if s is None or s.k != k:
            if self.undecided:
                self._decide(t, closing=True)                     # the spell before is over: was it a deflection?
            s0, s = s, _Spell(k, self.team[k], t, self.m.ball.pos, self.prev_ball)
            self.cur = s
            self.spells = self.spells[-11:] + [s]
            self.undecided.append(s)
            if s0 is not None:
                self._stop(s0, s, t)
        s.t1 = t
        s.held = True
        if kicked:
            s.n_kicks += 1
            self._control(s, t)                                   # a kick is control
            self._kick(s, t)
        elif s.ctrl is None and s.t1 - s.t0 > self.d.deflect_ticks:
            self._control(s, t)

    def _decide(self, t, closing=False):
        d = self.d
        for s in list(self.undecided):
            if s.ctrl is not None:
                self.undecided.remove(s)
                continue
            end = t - 1 if closing else t
            if not closing and t > s.t1 and abs(self.players[s.k].pos - self.m.ball.pos) > d.hold_px:
                s.held = False
            if closing or t >= s.t1 + d.deflect_ticks:
                self.undecided.remove(s)
                if s.held and end - s.t1 >= d.deflect_ticks // 2:
                    self._control(s, t)
                else:
                    s.ctrl = False

    def _ends_with_kick(self, s):
        return s.kick is not None and s.t1 - s.kick["tick"] <= KICK_TAIL

    def _control(self, s, t):
        """Spell s is now known to be controlled: the outcome of the previous controlled spell."""
        if s.ctrl:
            return
        s.ctrl = True
        if s in self.undecided:
            self.undecided.remove(s)
        d, s1 = self.d, self.last
        was_lost, self.lost = self.lost, False
        if self.win is not None:                                  # the interception before this one: kept?
            w, self.win = self.win, None
            if s.team != w.team and s.t0 - w.t0 <= d.win_keep_ticks:
                was_lost = True
            elif self._win_pays:
                self._ev("intercept", w.k)
        for x in self.saves:
            if s.team != x["team"]:
                x["kept"] = False
        for c in self.clears:
            if s.team != c["team"] and s.t0 - c["t"] <= CLEAR_TICKS:
                c["kept"] = False
            elif s.team == c["team"] and s.k != c["k"]:
                c["drop"] = True                                  # it reached a teammate: a pass after all
        self.last = s
        if s1 is None:
            self.recv = None
            return
        if s.k != s1.k:
            self.recv = None
        kick = s1.kick if self._ends_with_kick(s1) else None
        if s1.k == s.k:
            return
        if s1.team == s.team:
            if kick is not None and kick["kind"] != "shot":
                length = abs(s.ball0 - kick["pos"])
                if length >= d.min_pass_px:
                    gain = (s.ball0.real - kick["pos"].real) * self._ax(s.team)
                    self._ev("pass_ok", s1.k, 1.0 if gain >= d.progressive * self.hw else 0.0)
                    self._ev("recv", s.k)
                    self.recv = (s.k, s1.k, s.t0)
            return
        if kick is not None and kick["kind"] == "pass" and kick["length"] >= d.min_pass_px:
            self._ev("pass_fail", s1.k)
        if was_lost or (kick is not None and kick["kind"] == "shot"):
            self.lost = False
            return
        real = kick is not None and (kick["kind"] == "knock" or kick["kind"] == "pass" and kick["length"] >= d.min_pass_px)
        if real and s.t0 - kick["tick"] <= d.intercept_ticks:     # (a short exchange lost is a scramble: a recovery)
            pays = True
        else:
            pays = kick is None and s.t0 - s1.t1 <= d.carry_ticks
        self.win, self._win_pays = s, pays

    # ------------------------------------------------------------ kicks

    @staticmethod
    def _ax(team):
        return 1.0 if team == 0 else -1.0

    def _kick(self, s, t):
        m, d = self.m, self.d
        b, v = m.ball.pos, m.ball.vel
        ax = self._ax(s.team)
        path = ball_path((b.real, b.imag), (v.real, v.imag), self.pitch, d.horizon)
        c = path.cross
        s.kick = kc = {"tick": t, "kind": "", "target": -1, "pos": b, "length": 0.0}
        if c is not None and c[2] == ax and abs(c[1]) < self.gh + d.shot_margin and c[3] >= d.shot_min_speed:
            kc["kind"] = "shot"
            if self.recv is not None and self.recv[0] == s.k and t - self.recv[2] <= d.assist_ticks:
                self._ev("key_pass", self.recv[1], float(shot_xg(b, ax * self.hw, self.gh)))
            return
        kc["kind"], kc["target"], tt = self._target(s, b, path)
        if kc["target"] >= 0:
            kc["length"] = float(((path.pos[tt][0] - b.real) ** 2 + (path.pos[tt][1] - b.imag) ** 2) ** 0.5)
        if kc["kind"] == "clear":
            self.clears.append({"k": s.k, "team": s.team, "t": t, "kept": True, "spell": s})

    def _target(self, s, b, path):
        """analyze.py _target: (kind, target, the tick the target gets it)."""
        d = self.d
        idx = [q for q in range(len(self.players)) if self.on[q]]
        P = [(self.players[q].pos.real, self.players[q].pos.imag) for q in idx]
        U = [(self.players[q].vel.real, self.players[q].vel.imag) for q in idx]
        start = [d.self_grace if q == s.k else 1 for q in idx]
        rt = dict(zip(idx, reach_ticks(path, P, U, start)))
        mates = [q for q in idx if self.team[q] == s.team and q != s.k]
        opp = min([rt[q] for q in idx if self.team[q] != s.team] + [d.horizon + 1])
        me = rt[s.k]
        if mates:
            aim = dict(zip(idx, reach_ticks(path, P, U, start, run=False, extra=d.aim_px)))
            q = min(mates, key=lambda x: aim[x])
            if aim[q] <= d.horizon and aim[q] < me:
                return "pass", q, int(min(rt[q], aim[q]))
            q = min(mates, key=lambda x: rt[x])
            if rt[q] <= d.horizon and rt[q] < me and rt[q] <= opp + d.pass_slack:
                return "pass", q, int(rt[q])
        if me <= d.horizon and me <= opp + d.pass_slack:
            return "knock", s.k, int(me)
        if b.real * self._ax(s.team) / self.hw < d.clear_zone:
            return "clear", -1, 0
        return "loose", -1, 0

    # ------------------------------------------------------------ saves, and what waits for its outcome

    def _stop(self, prev, s, t):
        """The first touch of spell s on a ball that was heading into his own goal mouth: a save, if no goal follows."""
        d = self.d
        pos, vel = s.before
        own = -self._ax(s.team)
        if t - 1 < prev.t1 or vel.real * own <= 0.0 or abs(vel) * 100.0 < (self.hw - pos.real * own) - BALL_R - abs(vel):
            return                                                # (damping 0.99: a ball rolls at most 100 x its speed)
        if prev.team == s.team and prev.kick is not None and prev.kick["target"] == s.k:
            return                                                # a teammate's pass to him
        c = ball_path((pos.real, pos.imag), (vel.real, vel.imag), self.pitch, d.save_horizon).cross
        if c is not None and c[2] == own and abs(c[1]) < self.gh - BALL_R and c[3] >= d.save_min_speed:
            src = self.last if self.last is not None and self.last.team != s.team else None
            self.saves.append({"k": s.k, "team": s.team, "t": t, "kept": True, "src": src})

    def _pending(self, t):
        d = self.d
        if self.win is not None and t - self.win.t0 > d.win_keep_ticks + d.deflect_ticks:   # (who has it by then is decided)
            w, self.win = self.win, None
            if self._win_pays:
                self._ev("intercept", w.k)
        if self.saves and t - self.saves[0]["t"] > SAVE_TICKS:
            x = self.saves.pop(0)
            self._save(x)
        if self.clears:
            for c in list(self.clears):
                over = t - c["t"] > CLEAR_TICKS
                if c.get("drop") or c["spell"].kick["tick"] != c["t"]:         # reached a teammate, or he kicked it again
                    self.clears.remove(c)
                elif over or not c["kept"]:
                    self.clears.remove(c)
                    self._ev("clear", c["k"], 1.0 if c["kept"] else 0.0)

    def _save(self, x):
        pays = x["kept"] and (x["src"] is None or x["src"] is not self.saved_from)
        if pays:
            self.saved_from = x["src"]
        self._ev("save", x["k"], 1.0 if pays else 0.0)

    # ------------------------------------------------------------ goals

    def _going_in(self, s, T, gt):
        if s.t1 - s.t0 > self.d.deflect_ticks:
            return False
        pos, vel = s.before
        c = ball_path((pos.real, pos.imag), (vel.real, vel.imag), self.pitch, max(60, gt - s.t0 + 60)).cross
        return c is not None and c[2] == self._ax(T) and abs(c[1]) < self.gh - BALL_R

    def _goal(self, T, gt):
        for s in list(self.undecided):                            # the scorer's last touch may be undecided still
            self.undecided.remove(s)
            if s.held and gt - s.t1 >= self.d.deflect_ticks // 2:
                self._control(s, gt)
        if self.win is not None and self._win_pays:
            self._ev("intercept", self.win.k)
        for x in self.saves:                                      # a save is in vain only when its own side concedes
            if x["team"] == T:
                self._save(x)
        for c in self.clears:
            if not c.get("drop"):
                self._ev("clear", c["k"], 0.0)
        j = len(self.spells) - 1
        while j >= 0 and self.spells[j].team != T:
            if not self._going_in(self.spells[j], T, gt):
                return                                            # an own goal: nobody's assist
            j -= 1
        if j < 0:
            return
        k = self.spells[j].k
        if self.recv is not None and self.recv[0] == k and gt - self.recv[2] <= self.d.assist_ticks:
            self._ev("assist", self.recv[1])
