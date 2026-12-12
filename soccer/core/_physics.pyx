# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True, initializedcheck=False
"""Compiled physics.resolve / physics.prepare_walls (docs/architecture.md "Speed"): the same contacts as physics.py, operation for
operation, so play stays bit-identical (tools/bench.py --check). physics.py imports these when the module is built and falls back
to its own Python otherwise (or with SOCCER_PURE=1).

Every complex operation of physics.py is written out as CPython 3.13 does it (Objects/complexobject.c): a float operand is first
made complex(x, 0.0) (no mixed-mode arithmetic before 3.14), products are _Py_c_prod, quotients _Py_c_quot. The build turns off
FMA contraction (-ffp-contract=off) so a * b + c is two roundings, as in Python."""
from libc.math cimport hypot, sqrt

import numpy as np

DEF MAXB = 64                      # movers / statics per resolve call; more falls back to the Python version


cdef inline void _mulf(double ar, double ai, double b, double* rr, double* ri) noexcept nogil:
    """complex(ar, ai) * complex(b, 0.0), as _Py_c_prod."""
    rr[0] = ar * b - ai * 0.0
    ri[0] = ar * 0.0 + ai * b


cdef inline void _divf(double ar, double ai, double b, double* rr, double* ri) noexcept nogil:
    """complex(ar, ai) / complex(b, 0.0) for b > 0, as _Py_c_quot (|b.real| >= |b.imag| branch)."""
    cdef double ratio = 0.0 / b
    cdef double denom = b + 0.0 * ratio
    rr[0] = (ar + ai * ratio) / denom
    ri[0] = (ai - ar * ratio) / denom


cdef class Walls:
    """Prepared wall segments (prepare_walls): a, b - a, |b - a|^2, bc and the bounding box widened by 1 px, per segment; py: the
    same walls prepared by physics.py, for the Python fallback."""
    cdef double[:, ::1] w
    cdef int n
    cdef public object py

    def __len__(self):
        return self.n


def prepare_walls(segs):
    from .physics import _prepare_walls_py
    cdef Walls out = Walls()
    out.py = _prepare_walls_py(segs)
    rows = []
    for a, b, c in segs:
        ab = b - a
        if ab == 0j:                                    # a zero-length wall (a pitch drawn with a repeated point) is no wall
            continue
        rows.append((a.real, a.imag, ab.real, ab.imag, ab.real * ab.real + ab.imag * ab.imag, float(c),
                     min(a.real, b.real) - 1.0, max(a.real, b.real) + 1.0, min(a.imag, b.imag) - 1.0, max(a.imag, b.imag) + 1.0))
    out.n = len(rows)
    out.w = np.array(rows or [(0.0,) * 10], dtype=np.float64)
    return out


cdef bint _walls(double* px, double* py, double* vx, double* vy, double r, double bco, Walls ws) noexcept:
    """physics.collide_walls; True when it touched a wall."""
    cdef double[:, ::1] w = ws.w
    cdef bint hit = False
    cdef int k
    cdef double ax, ay, abx, aby, l2, c, pax, pay, t, qx, qy, dx, dy, d2, dist, nx, ny, sx, sy, vn, f
    for k in range(ws.n):
        if px[0] < w[k, 6] - r or px[0] > w[k, 7] + r or py[0] < w[k, 8] - r or py[0] > w[k, 9] + r:
            continue
        ax = w[k, 0]; ay = w[k, 1]; abx = w[k, 2]; aby = w[k, 3]; l2 = w[k, 4]; c = w[k, 5]
        pax = px[0] - ax                                # pa = pos - a
        pay = py[0] - ay
        t = (pax * abx + pay * aby) / l2
        t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
        _mulf(abx, aby, t, &qx, &qy)                    # diff = pos - (a + ab * t)
        qx = ax + qx
        qy = ay + qy
        dx = px[0] - qx
        dy = py[0] - qy
        d2 = dx * dx + dy * dy
        if d2 >= r * r or d2 < 0.00000001:
            continue
        hit = True
        dist = sqrt(d2)
        _divf(dx, dy, dist, &nx, &ny)
        _mulf(nx, ny, r - dist, &sx, &sy)               # pos += nrm * (r - dist)
        px[0] = px[0] + sx
        py[0] = py[0] + sy
        vn = vx[0] * nx + vy[0] * ny
        if vn < 0.0:
            f = 1.0 + bco * c                           # vel -= nrm * vn * (1 + b_coef * c)
            _mulf(nx, ny, vn, &sx, &sy)
            _mulf(sx, sy, f, &sx, &sy)
            vx[0] = vx[0] - sx
            vy[0] = vy[0] - sy
    return hit


cdef bint _discs(double* apx, double* apy, double* avx, double* avy, double ar, double aim, double abc,
                 double* bpx, double* bpy, double* bvx, double* bvy, double br, double bim, double bbc) noexcept:
    """physics.collide_discs; True when it moved anything."""
    cdef double dx = apx[0] - bpx[0], dy = apy[0] - bpy[0]
    cdef double rsum = ar + br
    cdef double d2 = dx * dx + dy * dy
    cdef double ms, dist, nx, ny, share, pen, sx, sy, rvx, rvy, rel, bc, j
    if d2 >= rsum * rsum or d2 < 0.00000001:
        return False
    ms = aim + bim
    if ms == 0.0:
        return False
    dist = sqrt(d2)
    _divf(dx, dy, dist, &nx, &ny)
    share = aim / ms
    pen = rsum - dist
    _mulf(nx, ny, pen, &sx, &sy)                        # a.pos += nrm * pen * share
    _mulf(sx, sy, share, &sx, &sy)
    apx[0] = apx[0] + sx
    apy[0] = apy[0] + sy
    _mulf(nx, ny, pen, &sx, &sy)                        # b.pos -= nrm * pen * (1 - share)
    _mulf(sx, sy, 1.0 - share, &sx, &sy)
    bpx[0] = bpx[0] - sx
    bpy[0] = bpy[0] - sy
    rvx = avx[0] - bvx[0]
    rvy = avy[0] - bvy[0]
    rel = rvx * nx + rvy * ny
    if rel < 0.0:
        bc = abc * bbc
        j = rel * (bc + 1.0) / ms
        _mulf(nx, ny, j, &sx, &sy)                      # a.vel -= nrm * j * a.inv_mass
        _mulf(sx, sy, aim, &sx, &sy)
        avx[0] = avx[0] - sx
        avy[0] = avy[0] - sy
        _mulf(nx, ny, j, &sx, &sy)                      # b.vel += nrm * j * b.inv_mass
        _mulf(sx, sy, bim, &sx, &sy)
        bvx[0] = bvx[0] + sx
        bvy[0] = bvy[0] + sy
    return True


def resolve(list movers, list statics, Walls bseg, Walls pseg):
    """physics.resolve: every pair of moving discs, every moving disc against the static ones, then each against its walls."""
    cdef int n = len(movers), ns = len(statics), i, j
    if n > MAXB or ns > MAXB:
        from . import physics
        return physics._resolve_py(movers, statics, bseg.py, pseg.py)
    cdef double px[MAXB]
    cdef double py[MAXB]
    cdef double vx[MAXB]
    cdef double vy[MAXB]
    cdef double rs[MAXB]
    cdef double im[MAXB]
    cdef double bc[MAXB]
    cdef bint ball[MAXB]
    cdef bint moved[MAXB]
    cdef double spx[MAXB]
    cdef double spy[MAXB]
    cdef double svx[MAXB]
    cdef double svy[MAXB]
    cdef double srs[MAXB]
    cdef double sim[MAXB]
    cdef double sbc[MAXB]
    cdef bint smoved[MAXB]
    cdef double complex z
    for i in range(n):
        d = movers[i]
        z = d.pos
        px[i] = z.real; py[i] = z.imag
        z = d.vel
        vx[i] = z.real; vy[i] = z.imag
        rs[i] = d.radius; im[i] = d.inv_mass; bc[i] = d.b_coef
        ball[i] = d.kind == 1
        moved[i] = False
    for i in range(ns):
        d = statics[i]
        z = d.pos
        spx[i] = z.real; spy[i] = z.imag
        z = d.vel
        svx[i] = z.real; svy[i] = z.imag
        srs[i] = d.radius; sim[i] = d.inv_mass; sbc[i] = d.b_coef
        smoved[i] = False
    for i in range(n):
        for j in range(i + 1, n):
            if _discs(&px[i], &py[i], &vx[i], &vy[i], rs[i], im[i], bc[i], &px[j], &py[j], &vx[j], &vy[j], rs[j], im[j], bc[j]):
                moved[i] = True
                moved[j] = True
        for j in range(ns):
            if _discs(&px[i], &py[i], &vx[i], &vy[i], rs[i], im[i], bc[i], &spx[j], &spy[j], &svx[j], &svy[j], srs[j], sim[j], sbc[j]):
                moved[i] = True
                smoved[j] = True
        if _walls(&px[i], &py[i], &vx[i], &vy[i], rs[i], bc[i], bseg if ball[i] else pseg):
            moved[i] = True
    for i in range(n):
        if moved[i]:
            d = movers[i]
            d.pos = complex(px[i], py[i])
            d.vel = complex(vx[i], vy[i])
    for i in range(ns):
        if smoved[i]:
            d = statics[i]
            d.pos = complex(spx[i], spy[i])
            d.vel = complex(svx[i], svy[i])


def integrate(list players, list movers):
    """physics.integrate: inputs accelerate the players, then every moving disc moves by its velocity."""
    cdef double a, dx, dy, l, sx, sy
    cdef double complex z, v
    for p in players:
        a = p.kick_accel if p.input_kick else p.accel
        z = p.input_dir
        dx = z.real; dy = z.imag
        if dx * dx + dy * dy > 1.0:
            l = hypot(dx, dy)                          # abs(complex) is hypot
            if l > 0.0:
                _divf(dx, dy, l, &dx, &dy)
            else:
                dx = 0.0; dy = 0.0
        _mulf(dx, dy, a, &sx, &sy)
        v = p.vel
        p.vel = complex(v.real + sx, v.imag + sy)
    for m in movers:
        z = m.pos
        v = m.vel
        m.pos = complex(z.real + v.real, z.imag + v.imag)


def damp(list movers):
    """physics.damp: every moving disc's velocity times its damping."""
    cdef double complex v
    cdef double k, sx, sy
    for m in movers:
        v = m.vel
        k = m.damping
        _mulf(v.real, v.imag, k, &sx, &sy)
        m.vel = complex(sx, sy)
