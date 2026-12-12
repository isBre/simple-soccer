# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True, initializedcheck=False
"""Compiled twins of obs.py's observations (docs/architecture.md "Speed"): the same numbers bit for bit, from the same public
view (tests/test_compiled.py compares them on random states). obs.py imports these when the module is built and keeps its own
Python otherwise (or with SOCCER_PURE=1).

A Frame copies the bodies of one view state into C arrays (positions, speeds, uids, calls) and the squared distance of every
pair, abs(a - b) ** 2 as Python computes it (pow(hypot(dx, dy), 2.0)); a View keeps it until its next refresh (view._frame),
so every net of a tick shares it. Each layout is then written into a C buffer with the operations of obs.py, in its order, and
returned as a list of floats. Anything unusual (a body that is not in the view's line-ups, more than MAXP bodies) goes to the
Python version."""
from libc.math cimport hypot, pow

from ...core.public import INTENTS

DEF MAXP = 24                       # bodies per view
DEF MAXOUT = 512                    # numbers per observation (features_many of one player: under 12 per body + 40)

cdef tuple _INTENTS = tuple(INTENTS)
_py = {}                            # obs.py's Python functions (set by obs.py): the fallback


cdef class Frame:
    """What every observation of one view state shares (obs._Frame's role)."""
    cdef public object m
    cdef int nt[2]
    cdef int n
    cdef int idx[2][MAXP]           # body indices of each team's line-up, in order
    cdef int uid[MAXP]
    cdef int team[MAXP]
    cdef int slot[MAXP]
    cdef int intent[MAXP]
    cdef bint on[MAXP]              # on the pitch (m.players)
    cdef double px[MAXP]
    cdef double py[MAXP]
    cdef double vx[MAXP]
    cdef double vy[MAXP]
    cdef double d2[MAXP][MAXP]
    cdef double bpx, bpy, bvx, bvy, ox, oy, hw
    cdef double time_left, dur, kickoff_active, state1
    cdef int score[2]
    cdef int kickoff_team, overtime
    cdef list bodies
    cdef bint ok, has_players

    def __init__(self, m):
        self.m = m
        self.ok = False
        tl = m.team_lists
        bodies = [o for t in (0, 1) for o in tl[t]]
        if len(bodies) > MAXP:
            return
        self.bodies = bodies
        self.n = len(bodies)
        cdef int i = 0, j, t
        cdef double complex z
        for t in (0, 1):
            self.nt[t] = len(tl[t])
            for j in range(self.nt[t]):
                o = bodies[i]
                self.idx[t][j] = i
                self.uid[i] = o.uid
                self.team[i] = o.team
                self.slot[i] = getattr(o, "slot", -1)       # only the ego layout reads it (a snapshot may have none)
                it = getattr(o, "intent", "none")
                self.intent[i] = _INTENTS.index(it) if it in _INTENTS else -1
                z = o.pos
                self.px[i] = z.real; self.py[i] = z.imag
                z = o.vel
                self.vx[i] = z.real; self.vy[i] = z.imag
                i += 1
        pl = getattr(m, "players", None)
        self.has_players = pl is not None
        on = {o.uid for o in pl} if pl is not None else set()
        for i in range(self.n):
            self.on[i] = self.uid[i] in on
        for i in range(self.n):
            self.d2[i][i] = 0.0
            for j in range(i + 1, self.n):
                self.d2[i][j] = self.d2[j][i] = pow(hypot(self.px[j] - self.px[i], self.py[j] - self.py[i]), 2.0)
        z = m.ball_pos
        self.bpx = z.real; self.bpy = z.imag
        z = m.ball_vel
        self.bvx = z.real; self.bvy = z.imag
        pd = m.pitch
        self.ox = pd.out_x; self.oy = pd.out_y; self.hw = getattr(pd, "half_w", 0.0)
        self.kickoff_active = 1.0 if m.kickoff_active else 0.0
        self.kickoff_team = m.kickoff_team if m.kickoff_team is not None else -9
        self.state1 = 1.0 if m.state == 1 else 0.0
        self.ok = True

    cdef void clock(self):
        """Read the clock and score only for the blocks that need them (a Match has them under the same names)."""
        m = self.m
        self.time_left = m.time_left
        d = m.duration
        self.dur = d if not (1.0 > d) else 1.0        # max(duration, 1.0)
        self.overtime = 1 if m.overtime else 0
        sc = m.scores
        self.score[0] = sc[0]; self.score[1] = sc[1]

    cdef int find(self, p):
        cdef int i
        for i in range(self.n):
            if self.bodies[i] is p:
                return i
        return -1


cdef Frame _frame_of(m):
    """The view's shared Frame (built once per state), or a new one for anything that does not keep one (a Match)."""
    cdef Frame f
    d = getattr(m, "__dict__", None)
    if d is not None and "_frame" in d:
        f0 = d["_frame"]
        if isinstance(f0, Frame) and (<Frame>f0).m is m:
            return <Frame>f0
        f = Frame(m)
        m._frame = f
        return f
    return Frame(m)


cdef inline double _clamp6(double x) noexcept:
    """min(max(x, -6.0), 6.0), as Python picks."""
    x = -6.0 if -6.0 > x else x
    return 6.0 if 6.0 < x else x


cdef class _Buf:
    cdef double v[MAXOUT]
    cdef int n

    cdef inline void add(self, double x) noexcept:
        self.v[self.n] = x
        self.n += 1

    cdef inline void push(self, double px, double py, double vx, double vy, double s, double ox, double oy) noexcept:
        """obs._push: pos.real * s / out_x, pos.imag / out_y, vel.real * s / 5, vel.imag / 5."""
        self.v[self.n] = px * s / ox
        self.v[self.n + 1] = py / oy
        self.v[self.n + 2] = vx * s / 5.0
        self.v[self.n + 3] = vy / 5.0
        self.n += 4

    cdef inline void body(self, Frame f, int i, double s) noexcept:
        self.push(f.px[i], f.py[i], f.vx[i], f.vy[i], s, f.ox, f.oy)

    cdef inline void zeros(self, int k) noexcept:
        cdef int i
        for i in range(k):
            self.v[self.n + i] = 0.0
        self.n += k

    cdef list tolist(self):
        cdef list out = [0.0] * self.n
        cdef int i
        for i in range(self.n):
            out[i] = self.v[i]
        return out


cdef int _nearest(Frame f, int me, int team, bint skip_me, bint* use_on, int* out, int limit) noexcept:
    """The bodies of `team`'s line-up (not me when skip_me; only those in use_on when given), nearest to me first, ties by uid:
    sorted(..., key=lambda o: (abs(o.pos - p.pos) ** 2, o.uid))[:limit]. Returns how many."""
    cdef int k = 0, j, i, a, b, n
    cdef int tmp[MAXP]
    for j in range(f.nt[team]):
        i = f.idx[team][j]
        if skip_me and i == me:
            continue
        if use_on != NULL and not use_on[i]:
            continue
        tmp[k] = i
        k += 1
    n = k
    for a in range(1, n):                       # insertion sort on (d2, uid)
        i = tmp[a]
        b = a - 1
        while b >= 0 and (f.d2[me][tmp[b]] > f.d2[me][i] or (f.d2[me][tmp[b]] == f.d2[me][i] and f.uid[tmp[b]] > f.uid[i])):
            tmp[b + 1] = tmp[b]
            b -= 1
        tmp[b + 1] = i
    if n > limit:
        n = limit
    for a in range(n):
        out[a] = tmp[a]
    return n


cdef void _team(_Buf o, Frame f, int me, double s, int* mates, int* nm) noexcept:
    """features_team into o; the teammates in their order into mates (for ranks)."""
    cdef int t = f.team[me]
    cdef int opps[MAXP]
    cdef int k, no
    o.body(f, me, s)
    nm[0] = _nearest(f, me, t, True, NULL, mates, MAXP)
    for k in range(nm[0]):
        o.body(f, mates[k], s)
    no = _nearest(f, me, 1 - t, False, NULL, opps, MAXP)
    for k in range(no):
        o.body(f, opps[k], s)
    o.push(f.bpx, f.bpy, f.bvx, f.bvy, s, f.ox, f.oy)
    o.add(f.kickoff_active)
    o.add(f.state1)


cdef void _ranks(_Buf o, Frame f, int me, int* mates, int nm) noexcept:
    """obs.ranks for me and my teammates (in features_team's order): rank by distance to the ball and by depth, / (n - 1)."""
    cdef int t = f.team[me]
    cdef int n = f.nt[t]
    cdef int a, b, i, j, k
    cdef double s = 1.0 if t == 0 else -1.0
    cdef double kb[MAXP]
    cdef double kd[MAXP]
    cdef int rb[MAXP]
    cdef int rd[MAXP]
    cdef int ord_[MAXP]
    cdef int den = n - 1 if n - 1 > 1 else 1
    for a in range(n):
        i = f.idx[t][a]
        kb[a] = pow(hypot(f.px[i] - f.bpx, f.py[i] - f.bpy), 2.0)
        kd[a] = f.px[i] * s
    for a in range(n):                          # rank = how many come before me in the sorted order (keys unique by uid)
        i = f.idx[t][a]
        rb[a] = 0
        rd[a] = 0
        for b in range(n):
            j = f.idx[t][b]
            if kb[b] < kb[a] or (kb[b] == kb[a] and f.uid[j] < f.uid[i]):
                rb[a] += 1
            if kd[b] < kd[a] or (kd[b] == kd[a] and f.uid[j] < f.uid[i]):
                rd[a] += 1
    ord_[0] = me
    for k in range(nm):
        ord_[k + 1] = mates[k]
    for k in range(nm + 1):
        for a in range(n):
            if f.idx[t][a] == ord_[k]:
                o.add(<double>rb[a] / <double>den)
                o.add(<double>rd[a] / <double>den)
                break


cdef void _ego(_Buf o, Frame f, int me, double s) noexcept:
    """features_ego into o."""
    cdef int t = f.team[me]
    cdef int j, i, k
    cdef double rx, ry
    o.body(f, me, s)
    o.push(f.bpx, f.bpy, f.bvx, f.bvy, s, f.ox, f.oy)
    for j in range(f.nt[t]):
        i = f.idx[t][j]
        if i != me:
            o.body(f, i, s)
    for j in range(f.nt[1 - t]):
        o.body(f, f.idx[1 - t][j], s)
    rx = f.bpx - f.px[me]
    ry = f.bpy - f.py[me]
    o.add(_clamp6(rx * s / 40.0))
    o.add(_clamp6(ry / 40.0))
    rx = hypot(rx, ry) / 40.0
    o.add(6.0 if 6.0 < rx else rx)
    o.add((s * f.hw - f.px[me]) * s / 400.0)
    o.add((0.0 - f.py[me]) / 400.0)
    for k in range(5):
        o.add(1.0 if f.slot[me] == k else 0.0)


cdef bint _mask(Frame f, present, bint* use) except -1:
    """use[i]: body i counts as on the pitch (present: a set of uids, None: m.players)."""
    cdef int i
    if present is None:
        if not f.has_players:
            raise AttributeError("players")
        for i in range(f.n):
            use[i] = f.on[i]
    else:
        for i in range(f.n):
            use[i] = f.uid[i] in present
    return True


cdef void _slots(_Buf o, Frame f, int me, double s, bint* use) noexcept:
    """features_slots into o."""
    cdef int t = f.team[me]
    cdef int mates[MAXP]
    cdef int opps[MAXP]
    cdef int nm, no, k, c
    o.body(f, me, s)
    nm = _nearest(f, me, t, True, use, mates, 4)
    for k in range(nm):
        o.body(f, mates[k], s)
        o.add(1.0)
        for c in range(5):
            o.add(1.0 if f.intent[mates[k]] == c else 0.0)
    o.zeros(10 * (4 - nm))
    no = _nearest(f, me, 1 - t, False, use, opps, 5)
    for k in range(no):
        o.body(f, opps[k], s)
        o.add(1.0)
    o.zeros(5 * (5 - no))
    o.push(f.bpx, f.bpy, f.bvx, f.bvy, s, f.ox, f.oy)
    o.add(f.kickoff_active)
    o.add(1.0 if f.kickoff_active == 1.0 and f.kickoff_team == t else 0.0)
    o.add(f.state1)


# block codes, in obs.BLOCKS order
DEF B_ME = 0
DEF B_BALL = 1
DEF B_BALL_REL = 2
DEF B_GOALS = 3
DEF B_MATES = 4
DEF B_CALLS = 5
DEF B_OPPS = 6
DEF B_FLAGS = 7
DEF B_CLOCK = 8
DEF B_SCORE = 9
_CODES = {"me": B_ME, "ball": B_BALL, "ball_rel": B_BALL_REL, "goals": B_GOALS, "mates": B_MATES, "calls": B_CALLS,
          "opps": B_OPPS, "flags": B_FLAGS, "clock": B_CLOCK, "score": B_SCORE}


cdef bint _blocks(_Buf o, Frame f, int me, double s, tuple blocks, bint* use) except -1:
    """features_blocks into o. False: a block this module does not know (the Python version runs)."""
    cdef int t = f.team[me]
    cdef int mates[MAXP]
    cdef int opps[MAXP]
    cdef int nm = -1, no = -1, k, c, code, d
    cdef double rx, ry, gx, x
    cdef bint clocked = False
    for b in blocks:
        code = _CODES.get(b, -1)
        if code == B_ME:
            o.body(f, me, s)
        elif code == B_BALL:
            o.push(f.bpx, f.bpy, f.bvx, f.bvy, s, f.ox, f.oy)
        elif code == B_BALL_REL:
            rx = f.bpx - f.px[me]
            ry = f.bpy - f.py[me]
            o.add(_clamp6(rx * s / 40.0))
            o.add(_clamp6(ry / 40.0))
            x = hypot(rx, ry) / 40.0
            o.add(6.0 if 6.0 < x else x)
        elif code == B_GOALS:
            for k in range(2):                  # the goal we attack, then ours
                gx = s * f.hw if k == 0 else -s * f.hw
                rx = gx - f.px[me]
                ry = 0.0 - f.py[me]
                o.add(rx * s / 400.0)
                o.add(ry / 400.0)
                o.add(hypot(rx, ry) / 400.0)
        elif code == B_MATES or code == B_CALLS:
            if nm < 0:
                nm = _nearest(f, me, t, True, use, mates, 4)
            for k in range(nm):
                if code == B_MATES:
                    o.body(f, mates[k], s)
                    o.add(1.0)
                else:
                    for c in range(5):
                        o.add(1.0 if f.intent[mates[k]] == c else 0.0)
            o.zeros(5 * (4 - nm))
        elif code == B_OPPS:
            if no < 0:
                no = _nearest(f, me, 1 - t, False, use, opps, 5)
            for k in range(no):
                o.body(f, opps[k], s)
                o.add(1.0)
            o.zeros(5 * (5 - no))
        elif code == B_FLAGS:
            o.add(f.kickoff_active)
            o.add(1.0 if f.kickoff_active == 1.0 and f.kickoff_team == t else 0.0)
            o.add(f.state1)
        elif code == B_CLOCK or code == B_SCORE:
            if not clocked:
                f.clock()
                clocked = True
            if code == B_CLOCK:
                x = f.time_left / f.dur
                x = 0.0 if 0.0 > x else x
                o.add(1.0 if 1.0 < x else x)
                o.add(1.0 if f.overtime else 0.0)
            else:
                d = f.score[t] - f.score[1 - t]
                d = -3 if -3 > d else d
                d = 3 if 3 < d else d
                o.add(<double>d / 3.0)
        else:
            return False
    return True


# ---------------------------------------------------------------- obs.py's functions

def _Frame(m):
    return Frame(m)


def features_team(m, p):
    cdef Frame f = _frame_of(m)
    cdef int me = f.find(p) if f.ok else -1
    cdef int mates[MAXP]
    cdef int nm
    if me < 0:
        return _py["features_team"](m, p)
    cdef _Buf o = _Buf()
    _team(o, f, me, 1.0 if f.team[me] == 0 else -1.0, mates, &nm)
    return o.tolist()


def features_rank(m, p):
    cdef Frame f = _frame_of(m)
    cdef int me = f.find(p) if f.ok else -1
    cdef int mates[MAXP]
    cdef int nm
    if me < 0:
        return _py["features_rank"](m, p)
    cdef _Buf o = _Buf()
    _team(o, f, me, 1.0 if f.team[me] == 0 else -1.0, mates, &nm)
    _ranks(o, f, me, mates, nm)
    return o.tolist()


def ranks(m, p):
    cdef Frame f = _frame_of(m)
    cdef int me = f.find(p) if f.ok else -1
    cdef int mates[MAXP]
    cdef int nm
    if me < 0:
        return _py["ranks"](m, p)
    cdef _Buf o = _Buf()
    nm = _nearest(f, me, f.team[me], True, NULL, mates, MAXP)
    _ranks(o, f, me, mates, nm)
    return o.tolist()


def features_ego(m, p):
    cdef Frame f = _frame_of(m)
    cdef int me = f.find(p) if f.ok else -1
    if me < 0 or 8 * f.n + 14 > MAXOUT:
        return _py["features_ego"](m, p)
    cdef _Buf o = _Buf()
    _ego(o, f, me, 1.0 if f.team[me] == 0 else -1.0)
    return o.tolist()


def features_slots(m, p, present=None):
    cdef Frame f = _frame_of(m)
    cdef int me = f.find(p) if f.ok else -1
    cdef bint use[MAXP]
    if me < 0:
        return _py["features_slots"](m, p, present)
    _mask(f, present, use)
    cdef _Buf o = _Buf()
    _slots(o, f, me, 1.0 if f.team[me] == 0 else -1.0, use)
    return o.tolist()


def features_blocks(m, p, blocks, present=None):
    cdef Frame f = _frame_of(m)
    cdef int me = f.find(p) if f.ok else -1
    cdef bint use[MAXP]
    if me < 0 or len(blocks) > 10:
        return _py["features_blocks"](m, p, blocks, present)
    _mask(f, present, use)
    cdef _Buf o = _Buf()
    if not _blocks(o, f, me, 1.0 if f.team[me] == 0 else -1.0, tuple(blocks), use):
        return _py["features_blocks"](m, p, blocks, present)
    return o.tolist()


def features_many(m, players, team=True, rank=False, legacy=False, frame=None):
    cdef Frame f = frame if isinstance(frame, Frame) else _frame_of(m)
    cdef int mates[MAXP]
    cdef int me, nm
    cdef double s
    cdef _Buf o
    if not f.ok or 12 * f.n + 40 > MAXOUT:
        return _py["features_many"](m, players, team, rank, legacy, None)
    out = []
    for p in players:
        me = f.find(p)
        if me < 0:
            return _py["features_many"](m, players, team, rank, legacy, None)
        s = 1.0 if f.team[me] == 0 else -1.0
        o = _Buf()
        if team:
            _team(o, f, me, s, mates, &nm)
            if rank:
                _ranks(o, f, me, mates, nm)
        if legacy:
            _ego(o, f, me, s)
        out += o.tolist()
    return out
