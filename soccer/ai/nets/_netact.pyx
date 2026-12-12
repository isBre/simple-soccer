# cython: language_level=3, boundscheck=False, wraparound=False, cdivision=True, initializedcheck=False
"""Compiled twin of net.NetBot.act for the 9-direction heads (docs/architecture.md "Speed"): the same Act from the same outputs
and the same random draws (the bot's own random.Random, called in the same order). A stick net runs net.py's Python.

sum() of floats is CPython's (3.12+): Neumaier's compensated sum, started from the int 0 (so from 0.0 + w[0]), the compensation
added at the end when it is non-zero and finite (Python/bltinmodule.c builtin_sum_impl). tests/test_compiled.py checks it
against sum() and the whole act against NetBot.act."""
from libc.math cimport exp, fabs, hypot, isfinite

from ...core.act import Act
from ...core.public import DIRS, INTENTS

cdef double _dx[9]
cdef double _dy[9]
for _k in range(9):
    _dx[_k] = DIRS[_k].real
    _dy[_k] = DIRS[_k].imag
cdef tuple _INTENTS = tuple(INTENTS)


cdef double _pysum(double* w, int n) noexcept:
    """sum(w) of a list of n >= 1 floats, as CPython 3.12+ adds them."""
    cdef double f = 0.0 + w[0], c = 0.0, x, t
    cdef int i
    for i in range(1, n):
        x = w[i]
        t = f + x
        if fabs(f) >= fabs(x):
            c += (f - t) + x
        else:
            c += (x - t) + f
        f = t
    if c != 0.0 and isfinite(c):
        f += c
    return f


def pysum(list xs):
    """_pysum for the tests (xs: 1 to 16 floats)."""
    cdef double w[16]
    cdef int i, n = len(xs)
    for i in range(n):
        w[i] = xs[i]
    return _pysum(w, n)


cdef int _sample(object rnd, double* lg, int n, int best, double t) except -2:
    """The index drawn from softmax(lg / t): w = exp((lg - lg[best]) / t), r = random() * sum(w), the first k where the running
    r - w[0] - ... - w[k] <= 0 (best if rounding never gets there)."""
    cdef double w[9]
    cdef double r
    cdef int k
    for k in range(n):
        w[k] = exp((lg[k] - lg[best]) / t)
    r = <double>rnd() * _pysum(w, n)
    for k in range(n):
        r -= w[k]
        if r <= 0.0:
            return k
    return best


def act(self, m, p, out):
    """net.NetBot.act (bound as the method when this module is built)."""
    net = self.net
    spec = net.act
    if spec.stick:
        return self._act_stick(m, p, out)
    cdef double lg[9]
    cdef double cl[5]
    cdef int k, best = 0, c = 0, ki = spec.kick
    cdef double t = self.temperature
    cdef double zk, dx, dy, l, s
    cdef bint kick
    for k in range(9):
        lg[k] = out[k]
    for k in range(1, 9):
        if lg[k] > lg[best]:
            best = k
    rnd = self.rng.random
    if t > 0.0:
        best = _sample(rnd, lg, 9, best, t)
    zk = <double>out[ki] + <double>net.kick_bias
    zk = -60.0 if -60.0 > zk else zk
    zk = 60.0 if 60.0 < zk else zk
    if t > 0.0:
        kick = <double>rnd() < 1.0 / (1.0 + exp(-zk))
    else:
        kick = zk > 0.0
    sp = spec.calls
    if sp is None:
        call = "none"
    else:
        o = sp.start
        for k in range(5):
            cl[k] = out[o + k]
        for k in range(1, 5):
            if cl[k] > cl[c]:
                c = k
        if t > 0.0:
            c = _sample(rnd, cl, 5, c, t)
        call = _INTENTS[c]
    s = m.attack_dir(p.team)
    dx = _dx[best] * s
    dy = _dy[best]
    l = hypot(dx, dy)
    if l > 0.0:
        # complex / float as CPython: complex(l, 0.0), _Py_c_quot (ratio 0, denominator l)
        d = complex((dx + dy * (0.0 / l)) / (l + 0.0 * (0.0 / l)), (dy - dx * (0.0 / l)) / (l + 0.0 * (0.0 / l)))
    else:
        d = 0j
    return Act(d, kick, call, "")
