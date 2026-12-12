# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True, initializedcheck=False
"""Compiled twins of the rule kit (kit.py) and of Sit's reading of the situation (base.py), docs/architecture.md "Speed": the
same numbers bit for bit (tests/test_compiled.py compares them on random states; tools/bench.py --check on whole matches).
kit.py / base.py swap these in when the module is built and keep their own Python otherwise (or with SOCCER_PURE=1).

Every complex operation is written out as CPython 3.13 does it: a float operand is made complex(x, 0.0) first (no mixed-mode
arithmetic before 3.14), so z * f is (z.real * f - z.imag * 0.0, z.real * 0.0 + z.imag * f) and z / f is _Py_c_quot with a
zero imaginary part; abs(z) is hypot, x ** 2 is pow(x, 2.0), min / max pick as Python's do (the first of equals). Nothing here
multiplies two complex numbers (CPython contracts that product into an FMA: kit.aim_with_error and goal_side stay Python)."""
from libc.math cimport cos, exp, hypot, log, pow, sqrt

from cmath import phase as _phase, rect as _rect

from ...core.public import BALL_DAMPING as _BD, KICK_RANGE as _KR, KICK_STRENGTH as _KS

cdef double BALL_DAMPING = _BD
cdef double KICK_RANGE = _KR
cdef double KICK_STRENGTH = _KS
cdef double TOP = 2.4
cdef double TAU = 24.0
cdef double BALL_LOSS = 0.01
cdef double INF = float("inf")
cdef double KEEP_F = 0.3, KEEP_FS = 0.3, KEEP_CAP = 60.0, KEEP_CAPS = 160.0, KEEP_FAR = 600.0

DEF NQ = 12                          # the quick path's points
DEF NT = 80                          # intercept's points
DEF MAXB = 32                        # bodies per call (more: the Python version)

_py = {}                             # kit.py's Python functions (set by kit.py): the tables and the fallbacks


# ---------------------------------------------------------------- complex arithmetic as CPython does it

cdef inline void mulf(double ar, double ai, double b, double* rr, double* ri) noexcept nogil:
    """complex(ar, ai) * complex(b, 0.0)."""
    rr[0] = ar * b - ai * 0.0
    ri[0] = ar * 0.0 + ai * b


cdef inline void divf(double ar, double ai, double b, double* rr, double* ri) noexcept nogil:
    """complex(ar, ai) / complex(b, 0.0) for b != 0 (_Py_c_quot, |b.real| >= |b.imag|)."""
    cdef double ratio = 0.0 / b
    cdef double denom = b + 0.0 * ratio
    rr[0] = (ar + ai * ratio) / denom
    ri[0] = (ai - ar * ratio) / denom


cdef inline double clamp(double x, double lo, double hi) noexcept nogil:
    """vec.clamp: lo if x < lo else (hi if x > hi else x)."""
    return lo if x < lo else (hi if x > hi else x)


cdef inline double pmax(double a, double b) noexcept nogil:
    """max(a, b): b only when b > a."""
    return b if b > a else a


cdef inline double pmin(double a, double b) noexcept nogil:
    """min(a, b): b only when b < a."""
    return b if b < a else a


cdef inline void normalized(double x, double y, double* rx, double* ry) noexcept nogil:
    """vec.normalized: z / abs(z) if abs(z) > 0 else 0j."""
    cdef double l = hypot(x, y)
    if l > 0.0:
        divf(x, y, l, rx, ry)
    else:
        rx[0] = 0.0
        ry[0] = 0.0


cdef inline void chase_c(double mx, double my, double tx, double ty, double* rx, double* ry) noexcept nogil:
    """kit.chase: normalized(target - me.pos) if abs(...) > 1.0 else 0j."""
    cdef double dx = tx - mx, dy = ty - my
    if hypot(dx, dy) > 1.0:
        normalized(dx, dy, rx, ry)
    else:
        rx[0] = 0.0
        ry[0] = 0.0


cdef inline void arrive_c(double mx, double my, double vx, double vy, double tx, double ty, double* rx, double* ry) noexcept nogil:
    """kit.arrive: cmd = ((target - me.pos) - me.vel * 20.0) / 30.0, cut to length 1."""
    cdef double sx, sy, cx, cy, l
    mulf(vx, vy, 20.0, &sx, &sy)
    cx = (tx - mx) - sx
    cy = (ty - my) - sy
    divf(cx, cy, 30.0, &cx, &cy)
    l = hypot(cx, cy)
    if l > 1.0:
        divf(cx, cy, l, rx, ry)
    else:
        rx[0] = cx
        ry[0] = cy


# ---------------------------------------------------------------- tables (copied from kit.py's, so the same numbers)

cdef class QTab:
    """kit._qtab(rd): (run, grow) at the 12 quick times."""
    cdef double run[NQ]
    cdef double grow[NQ]


cdef class ITab:
    """kit._table(rd): (t, q, run, grow) at intercept's 80 times."""
    cdef double t[NT]
    cdef double q[NT]
    cdef double run[NT]
    cdef double grow[NT]
    cdef int n


cdef dict _qtabs = {}
cdef dict _itabs = {}
cdef double QT[NQ]
cdef double QQ[NQ]
cdef double Q160 = 0.0
cdef bint _ready = False


cdef void _init_tables():
    global Q160, _ready
    cdef int i = 0
    for t, q in _py["_QUICK_F"]:
        QT[i] = t
        QQ[i] = q
        i += 1
    Q160 = _py["_Q160"]
    _ready = True


cdef QTab qtab(double rd):
    cdef QTab tab = _qtabs.get(rd)
    cdef int i
    if tab is None:
        tab = QTab()
        for i, (run, grow) in enumerate(_py["_qtab"](rd)):
            tab.run[i] = run
            tab.grow[i] = grow
        _qtabs[rd] = tab
    return tab


cdef ITab itab(double rd):
    cdef ITab tab = _itabs.get(rd)
    cdef int i
    if tab is None:
        tab = ITab()
        i = 0
        for t, q, run, grow in _py["_table"](rd):
            tab.t[i] = t
            tab.q[i] = q
            tab.run[i] = run
            tab.grow[i] = grow
            i += 1
        tab.n = i
        _itabs[rd] = tab
    return tab


# ---------------------------------------------------------------- the ball

def ball_time(double d):
    return ball_time_c(d)


cdef inline double ball_time_c(double d) noexcept nogil:
    cdef double r = 1.0 - d * BALL_LOSS / 5.0
    if r <= 0.05:
        return 300.0
    return log(r) / log(BALL_DAMPING)


def intercept(v, b, bpos, bvel, delay):
    if not _ready:
        _init_tables()
    cdef double touch = (<double>b.radius + <double>v.ball_r) * 0.6
    pd = v.pitch
    cdef double hw = <double>pd.half_w - 12.0, hh = <double>pd.half_h - 12.0
    cdef double complex z = bpos
    cdef double bx = z.real, by = z.imag
    z = bvel
    cdef double vx = z.real, vy = z.imag
    z = b.pos
    cdef double px = z.real, py = z.imag
    z = b.vel
    cdef double pvx = z.real, pvy = z.imag
    cdef double ex = pmax(sqrt(pvx * pvx + pvy * pvy) - TOP, 0.0) * TAU
    cdef ITab tab = itab(<double>float(delay) + 2.0)
    cdef int i
    cdef double x, y, dx, dy, d2, lim, dl, along, run, grow
    for i in range(tab.n):
        run = tab.run[i]
        grow = tab.grow[i]
        x = bx + vx * tab.q[i]
        x = -hw if x < -hw else (hw if x > hw else x)
        y = by + vy * tab.q[i]
        y = -hh if y < -hh else (hh if y > hh else y)
        dx = x - px
        dy = y - py
        d2 = dx * dx + dy * dy
        lim = run + ex * grow + touch
        if lim < 0.0 or d2 > lim * lim:
            continue
        dl = sqrt(d2)
        along = (pvx * dx + pvy * dy) / (dl if dl > 1.0 else 1.0)
        if run + (along - TOP) * TAU * grow >= dl - touch:
            return complex(x, y), tab.t[i]
    # ball_at_t(v, bpos, bvel, _Q160)
    return complex(clamp(bx + vx * Q160, -<double>pd.half_w + 12.0, <double>pd.half_w - 12.0),
                   clamp(by + vy * Q160, -<double>pd.half_h + 12.0, <double>pd.half_h - 12.0)), INF


cdef class Path:
    """quick_path's 12 points, also as a list of (t, x, y) (what kit.py's callers index)."""
    cdef double x[NQ]
    cdef double y[NQ]
    cdef public list pts


cdef Path _path(v, bpos, bvel):
    cdef double hw, hh, nhw, nhh, bx, by, vx, vy, x, y
    cdef double complex z
    cdef int i
    cdef Path P = Path()
    pd = v.pitch
    hw = <double>pd.half_w - 12.0
    hh = <double>pd.half_h - 12.0
    nhw = -hw
    nhh = -hh
    z = bpos
    bx = z.real; by = z.imag
    z = bvel
    vx = z.real; vy = z.imag
    out = []
    for i in range(NQ):
        x = bx + vx * QQ[i]
        y = by + vy * QQ[i]
        x = nhw if x < nhw else (hw if x > hw else x)
        y = nhh if y < nhh else (hh if y > hh else y)
        P.x[i] = x
        P.y[i] = y
        out.append((QT[i], x, y))
    P.pts = out
    return P


def quick_path(v, bpos, bvel):
    if not _ready:
        _init_tables()
    return _path(v, bpos, bvel).pts


cdef bint _load_path(path, double* px, double* py, int* n) except -1:
    """A path list (quick_path's) into arrays; n points."""
    cdef int i = 0
    for t, x, y in path:
        if i >= NQ:
            break
        px[i] = x
        py[i] = y
        i += 1
    n[0] = i
    return True


cdef inline int reach_c(double px, double py, double pvx, double pvy, double touch, QTab tab, double* xs, double* ys, int n) noexcept nogil:
    """kit._reach: the first of the n path points the body gets to, -1 if none."""
    cdef double ex = sqrt(pvx * pvx + pvy * pvy) - TOP, dx, dy, d2, lim, dl, run, grow
    cdef int i
    if ex < 0.0:
        ex = 0.0
    for i in range(n):
        run = tab.run[i]
        grow = tab.grow[i]
        dx = xs[i] - px
        dy = ys[i] - py
        d2 = dx * dx + dy * dy
        lim = run + ex * grow + touch
        if d2 <= lim * lim:
            dl = sqrt(d2)
            if run + ((pvx * dx + pvy * dy) / (dl if dl > 1.0 else 1.0) - TOP) * grow >= dl - touch:
                return i
    return -1


cdef inline int body_reach(b, double ball_r, double rd, double* xs, double* ys, int n) except -2:
    cdef double complex p = b.pos, w = b.vel
    return reach_c(p.real, p.imag, w.real, w.imag, (<double>b.radius + ball_r) * 0.6, qtab(rd), xs, ys, n)


def reach_times(v, bodies, path, delay=None):
    if not _ready:
        _init_tables()
    cdef double xs[NQ]
    cdef double ys[NQ]
    cdef int n, i
    _load_path(path, xs, ys, &n)
    if n != NQ:
        return _py["reach_times"](v, bodies, path, delay)
    cdef double ball_r = v.ball_r
    out = {}
    for b in bodies:
        i = body_reach(b, ball_r, <double>float(b.reaction_delay if delay is None else delay) + 2.0, xs, ys, n)
        t, x, y = path[i if i >= 0 else n - 1]           # -1: the last point (no negative indexing here: wraparound is off)
        out[b] = (t, complex(x, y)) if i >= 0 else (INF, complex(x, y))
    return out


def reach_ticks(v, bodies, path):
    if not _ready:
        _init_tables()
    cdef double xs[NQ]
    cdef double ys[NQ]
    cdef int n, i
    _load_path(path, xs, ys, &n)
    if n != NQ:
        return _py["reach_ticks"](v, bodies, path)
    cdef double ball_r = v.ball_r
    out = {}
    for b in bodies:
        i = body_reach(b, ball_r, <double>float(b.reaction_delay) + 2.0, xs, ys, n)
        out[b] = path[i][0] if i >= 0 else INF
    return out


def reaches(v, bodies, path, n):
    if not _ready:
        _init_tables()
    cdef double xs[NQ]
    cdef double ys[NQ]
    cdef int m, k = n
    if k <= 0 or not bodies:
        return False
    _load_path(path, xs, ys, &m)
    if k > m:
        k = m
    cdef double ball_r = v.ball_r
    for b in bodies:
        if body_reach(b, ball_r, <double>float(b.reaction_delay) + 2.0, xs, ys, k) >= 0:
            return True
    return False


# ---------------------------------------------------------------- running

def arrive(me, target):
    cdef double complex p = me.pos, w = me.vel, t = target
    cdef double rx, ry
    arrive_c(p.real, p.imag, w.real, w.imag, t.real, t.imag, &rx, &ry)
    return complex(rx, ry)


def chase(me, target):
    cdef double complex p = me.pos, t = target
    cdef double rx, ry
    chase_c(p.real, p.imag, t.real, t.imag, &rx, &ry)
    return complex(rx, ry)


cdef inline void rush_c(double mx, double my, double vx, double vy, double tx, double ty, double slow, double* rx, double* ry) noexcept nogil:
    if hypot(tx - mx, ty - my) > slow * 2.5:
        chase_c(mx, my, tx, ty, rx, ry)
    else:
        arrive_c(mx, my, vx, vy, tx, ty, rx, ry)


def rush(me, target, slow_radius=18.0):
    cdef double complex p = me.pos, w = me.vel, t = target
    cdef double rx, ry
    rush_c(p.real, p.imag, w.real, w.imag, t.real, t.imag, slow_radius, &rx, &ry)
    return complex(rx, ry)


def avoid(v, me, d):
    cdef double complex z = d, mp, hp
    cdef double dx = z.real, dy = z.imag, ox, oy, dl, sx, sy, l
    hm = v.human_mates
    if hm:
        mp = me.pos
        for h in hm:
            if h is me:
                continue
            hp = h.pos
            ox = mp.real - hp.real
            oy = mp.imag - hp.imag
            dl = hypot(ox, oy)
            if dl < 66.0:
                divf(ox, oy, pmax(dl, 1.0), &sx, &sy)           # d + off / max(dl, 1) * (1 - dl / 66) * 1.8
                mulf(sx, sy, 1.0 - dl / 66.0, &sx, &sy)
                mulf(sx, sy, 1.8, &sx, &sy)
                dx = dx + sx
                dy = dy + sy
    l = hypot(dx, dy)
    if l > 1.0:
        divf(dx, dy, l, &dx, &dy)
    return complex(dx, dy)


def on_pitch(v, p, margin=20.0):
    cdef double complex z = p
    cdef double m = margin
    pd = v.pitch
    cdef double hw = pd.half_w, hh = pd.half_h
    return complex(clamp(z.real, -hw + m, hw - m), clamp(z.imag, -hh + m, hh - m))


# ---------------------------------------------------------------- striking the ball

cdef inline void kick_dir_c(double ddx, double ddy, double bvx, double bvy, double* rx, double* ry) noexcept nogil:
    """kit.kick_dir."""
    cdef double k = KICK_STRENGTH
    cdef double vd = bvx * ddx + bvy * ddy
    cdef double disc = vd * vd - pow(hypot(bvx, bvy), 2.0) + k * k
    cdef double s, sx, sy
    if disc <= 0.0:
        rx[0] = ddx
        ry[0] = ddy
        return
    s = vd + sqrt(disc)
    if s <= 0.5:
        rx[0] = ddx
        ry[0] = ddy
        return
    mulf(ddx, ddy, s, &sx, &sy)
    divf(sx - bvx, sy - bvy, k, &sx, &sy)
    normalized(sx, sy, rx, ry)


def kick_dir(dd, ball_vel):
    cdef double complex a = dd, b = ball_vel
    cdef double rx, ry
    kick_dir_c(a.real, a.imag, b.real, b.imag, &rx, &ry)
    return complex(rx, ry)


def strike(v, me, bp, d, str kind, ball_vel):
    cdef double complex z
    z = bp
    cdef double bx = z.real, by = z.imag
    z = d
    cdef double dx = z.real, dy = z.imag
    z = ball_vel
    cdef double bvx = z.real, bvy = z.imag
    z = me.pos
    cdef double mx = z.real, my = z.imag
    cdef double rx, ry, along, lateral, reach, tol, tx, ty, sx, sy, qx, qy, px_, py_, dist, nx, ny
    pd = v.pitch
    cdef bint precise = kind == "shoot" or kind == "pass"
    if kind != "dribble":
        kick_dir_c(dx, dy, bvx, bvy, &dx, &dy)
    rx = mx - bx
    ry = my - by
    along = rx * dx + ry * dy
    lateral = rx * dy - ry * dx
    reach = <double>me.radius + <double>v.ball_r
    tol = 7.0 if precise else (13.0 if kind == "clear" or kind == "long" else reach * 0.9)
    if along < 0.0 and (lateral if lateral >= 0.0 else -lateral) < tol:
        mulf(dx, dy, 22.0, &sx, &sy)
        tx = bx + sx
        ty = by + sy
    elif along < 0.0:
        mulf(dx, dy, reach + 16.0, &sx, &sy)
        tx = bx - sx
        ty = by - sy
    else:
        mulf(dy, -dx, 1.0 if lateral >= 0.0 else -1.0, &px_, &py_)        # perp
        mulf(px_, py_, reach + 30.0, &sx, &sy)
        mulf(dx, dy, reach + 6.0, &qx, &qy)
        tx = (bx + sx) - qx
        ty = (by + sy) - qy
    tx = clamp(tx, -<double>pd.out_x + 12.0, <double>pd.out_x - 12.0)
    ty = clamp(ty, -<double>pd.out_y + 12.0, <double>pd.out_y - 12.0)
    chase_c(mx, my, tx, ty, &sx, &sy)
    kick = False
    if kind != "dribble":
        z = v.ball.pos
        qx = z.real - mx
        qy = z.imag - my
        dist = hypot(qx, qy)
        if dist - reach < KICK_RANGE:
            normalized(qx, qy, &nx, &ny)
            if nx * dx + ny * dy > (0.95 if precise else 0.8):
                kick = True
    return complex(sx, sy), kick


# ---------------------------------------------------------------- reading the play

def nearest(bodies, pos):
    cdef double complex p = pos, q
    cdef double best = INF, d
    bb = None
    for b in bodies:
        q = b.pos
        d = hypot(q.real - p.real, q.imag - p.imag)
        if d < best:
            best = d
            bb = b
    return best, bb


cdef double lane_c(opps, double ax, double ay, double bx, double by) except? -1.0:
    """kit.lane_clearance."""
    cdef double best = INF, abx = bx - ax, aby = by - ay, l2, t, sx, sy, d
    cdef double complex q
    l2 = pmax(pow(hypot(abx, aby), 2.0), 0.001)
    for o in opps:
        q = o.pos
        t = clamp(((q.real - ax) * abx + (q.imag - ay) * aby) / l2, 0.0, 1.0)
        mulf(abx, aby, t, &sx, &sy)
        d = hypot(q.real - (ax + sx), q.imag - (ay + sy))
        best = pmin(best, d)
    return best


def lane_clearance(opps, a, b):
    cdef double complex p = a, q = b
    return lane_c(opps, p.real, p.imag, q.real, q.imag)


def pass_margin(opps, a, b):
    cdef double complex p = a, q = b, o_
    cdef double d = hypot(q.real - p.real, q.imag - p.imag), best = INF, f, sx, sy, ptx, pty, rd, x
    cdef int k
    cdef double fs[3]
    fs[0] = 0.35; fs[1] = 0.65; fs[2] = 1.0
    for o in opps:
        o_ = o.pos
        rd = float(o.reaction_delay)
        for k in range(3):
            f = fs[k]
            mulf(q.real - p.real, q.imag - p.imag, f, &sx, &sy)        # lerp(a, b, f) = a + (b - a) * f
            ptx = p.real + sx
            pty = p.imag + sy
            x = pmax(hypot(o_.real - ptx, o_.imag - pty) - 25.0, 0.0) / 2.0 + rd - ball_time_c(d * f)
            best = pmin(best, x)
    return best


def shot_target(v, opps, bp, opp_goal, ax, err):
    cdef double complex p = bp, g = opp_goal
    cdef double a = ax, e = err
    cdef double gh = <double>v.pitch.goal_half - 14.0, gx, y, lane, c, best_c = -INF, best_lane = 0.0, best_y
    cdef int k
    gh = pmax(gh - pmin(gh * 0.85, 1.5 * e * hypot(p.real - g.real, p.imag - g.imag)), 12.0)
    gx = g.real + a * 10.0
    best_y = 0.0
    for k in range(7):
        y = (k - 3.0) / 3.0 * gh
        lane = lane_c(opps, p.real, p.imag, gx, y)
        c = lane + (y if y >= 0.0 else -y) / gh * 12.0
        if c > best_c:
            best_c = c
            best_y = y
            best_lane = lane
    return complex(gx, best_y), best_lane


def open_heading(v, opps, bp, toward, double look, double spread=0.38, double sight=1.0):
    cdef double complex p = bp, t = toward, q, w
    cdef double base = _phase(toward - bp), off, drx, dry, clear, opx, opy, tt, sx, sy, s, best_s = -INF
    cdef double complex dr
    cdef double hh = v.pitch.half_h
    cdef int k, i, n
    cdef double ox[MAXB]
    cdef double oy[MAXB]
    n = 0
    for o in opps:
        if n >= MAXB:
            return _py["open_heading"](v, opps, bp, toward, look, spread, sight)
        q = o.pos
        w = o.vel
        mulf(w.real, w.imag, 10.0, &sx, &sy)
        ox[n] = q.real + sx
        oy[n] = q.imag + sy
        n += 1
    best = toward
    for k in range(7):
        off = (k - 3.0) * spread
        dr = _rect(1.0, base + off)                      # from_angle is cmath.rect, not cos / sin (tests/test_vec.py)
        drx = dr.real
        dry = dr.imag
        clear = INF
        for i in range(n):
            opx = ox[i]
            opy = oy[i]
            tt = clamp(((opx - p.real) * drx + (opy - p.imag) * dry) / look, 0.0, 1.0)
            mulf(drx, dry, look, &sx, &sy)
            mulf(sx, sy, tt, &sx, &sy)
            clear = pmin(clear, hypot(opx - (p.real + sx), opy - (p.imag + sy)))
        s = cos(off) * 55.0 + pmin(clear, 90.0) * (0.3 + 0.9 * sight)
        mulf(drx, dry, look, &sx, &sy)
        sy = p.imag + sy
        if (sy if sy >= 0.0 else -sy) > hh - 25.0:
            s -= 40.0
        if s > best_s:
            best_s = s
            mulf(drx, dry, 400.0, &sx, &sy)
            best = complex(p.real + sx, p.imag + sy)
    return best


# ---------------------------------------------------------------- guarding a goal

def guard(v, me, bpos, bvel, delay, sweep):
    cdef double ax = 1.0 if me.team == 0 else -1.0
    pd = v.pitch
    cdef double hw = pd.half_w, gl = pd.goal_half
    cdef double gx = -ax * hw, gy = 0.0
    cdef double lim = gl - 10.0
    cdef double complex z = bpos
    cdef double bpx = z.real, bpy = z.imag
    z = bvel
    cdef double bvx = z.real, bvy = z.imag
    z = me.pos
    cdef double mx = z.real, my = z.imag
    z = me.vel
    cdef double mvx = z.real, mvy = z.imag
    cdef double dl_ = delay, sw = sweep
    cdef double pxs[100]
    cdef double pys[100]
    cdef int n = 0, i, j
    cdef bint on_target = False
    cdef double x, y, vx, vy, tx, ty, touch, dvx, dvy, dl, te, nx, ny, reach, rx, ry, dist, depth, sx, sy
    if bvx * (-ax) > 0.8:
        x = bpx; y = bpy; vx = bvx; vy = bvy
        for i in range(100):
            x = x + vx
            y = y + vy
            mulf(vx, vy, BALL_DAMPING, &vx, &vy)
            pxs[n] = x
            pys[n] = y
            n += 1
            if (x - (gx + ax * 10.0)) * (-ax) >= 0.0:
                on_target = (y if y >= 0.0 else -y) < gl + 25.0
                break
            if hypot(vx, vy) < 0.3:
                break
        if on_target:
            tx = pxs[n - 1]
            ty = pys[n - 1]
            touch = <double>me.radius + <double>v.ball_r + 3.0
            for i in range(n):
                dvx = pxs[i] - mx
                dvy = pys[i] - my
                dl = hypot(dvx, dvy)
                te = pmax(i + 1.0 - dl_ - 2.0, 0.0)
                divf(dvx, dvy, pmax(dl, 1.0), &nx, &ny)
                reach = TOP * te + (mvx * nx + mvy * ny - TOP) * TAU * (1.0 - exp(-te / TAU))
                if reach * 0.92 >= dl - touch:
                    j = i + 8 if i + 8 < n - 1 else n - 1
                    tx = pxs[j]
                    ty = pys[j]
                    break
            ty = clamp(ty, -(lim + 25.0), lim + 25.0)
            if (tx - gx) * ax < 12.0:
                tx = gx + ax * 12.0
            if hypot(tx - mx, ty - my) > 14.0:
                chase_c(mx, my, tx, ty, &rx, &ry)
            else:
                arrive_c(mx, my, mvx, mvy, tx, ty, &rx, &ry)
            return complex(rx, ry), _guard_kick(v, me, ax)
    x = bpx - gx
    y = bpy - gy
    dist = pmax(hypot(x, y), 1.0)
    depth = pmin(dist * (KEEP_F + sw * KEEP_FS), KEEP_CAP + sw * KEEP_CAPS)
    depth *= clamp((KEEP_FAR - dist) / 220.0, 0.25, 1.0)
    depth = pmax(depth, 24.0)
    divf(x, y, dist, &sx, &sy)
    mulf(sx, sy, depth, &sx, &sy)
    tx = gx + sx
    ty = gy + sy
    ty = clamp(ty, -lim, lim)
    if (tx - gx) * ax < 20.0:
        tx = gx + ax * 20.0
    rush_c(mx, my, mvx, mvy, tx, ty, 18.0, &rx, &ry)
    return complex(rx, ry), _guard_kick(v, me, ax)


cdef bint _guard_kick(v, me, double ax) except -1:
    cdef double complex b = v.ball.pos, p = me.pos
    cdef double tx = b.real - p.real, ty = b.imag - p.imag
    cdef double dl = hypot(tx, ty)
    return dl - <double>me.radius - <double>v.ball_r < KICK_RANGE + 3.0 and tx * ax / pmax(dl, 1.0) > 0.3


# ---------------------------------------------------------------- Sit (base.py): the situation one player reads

def sit_init(self, agent, v, me):
    """base.Sit.__init__."""
    if not _ready:
        _init_tables()
    cdef double ax, hw, sx, sy
    cdef double complex b0, b4
    cdef int i
    cdef Path P
    cdef double xs[NQ]
    cdef double ys[NQ]
    self.v = v
    self.me = me
    team = me.team
    ax = 1.0 if team == 0 else -1.0
    self.ax = ax
    pd = v.pitch
    hw = pd.half_w
    self.hw = pd.half_w
    self.hh = pd.half_h
    self.own_goal = complex(-ax * hw, 0.0)
    self.opp_goal = complex(ax * hw, 0.0)
    d = agent.reaction_delay
    ball = v.ball_at(d)
    b0 = ball
    b4 = v.ball_at(d + 4)
    divf(b0.real - b4.real, b0.imag - b4.imag, 4.0, &sx, &sy)
    bvel = complex(sx, sy)
    self.ball = ball
    self.bvel = bvel
    mates = [b for b in v.in_play[team] if b is not me]
    self.mates = mates
    self.opps = v.in_play[1 - team]
    lt = v.last_touch
    self.have = lt is not None and lt.team == team
    self.lost = lt is not None and lt.team != team
    P = _path(v, ball, bvel)
    path = P.pts
    i = body_reach(me, v.ball_r, <double>float(d) + 2.0, P.x, P.y, NQ)
    if i >= 0:
        self.my_t = QT[i]
        self.my_pt = complex(P.x[i], P.y[i])
    else:
        self.my_t = INF
        self.my_pt = complex(P.x[NQ - 1], P.y[NQ - 1])
    self._path = path
    self._mate_t = None
    self._opp_t = None
    calls = {}
    for b in mates:
        intent = b.intent
        if b.is_human:
            calls.setdefault("human", []).append(b)
        if intent != "none":
            calls.setdefault(intent, []).append(b)
    self.calls = calls
    self.danger = b0.real * -ax > hw * 0.4
