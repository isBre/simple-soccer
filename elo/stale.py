"""Serve the last result while the next one is computed: for a long-running server only (web/app.py turns it on).

The ratings of a size (elo/api.py ratings), its metric Elo fit (elo/metrics.py predicted), its play profiles (elo/metrics.py
profiles) and the Lab's rating tables (lab/ladder.py rows_cached) take seconds to compute, and the ratings database changes every
few seconds while the ratings refine. A page must not wait for that. With enable(), a call that finds an outdated result gets it at
once and the current one is computed in a background thread (one at a time, never twice for the same result); the next call gets
it. Off (the default: the command line, the tests, the runner) every call computes what is current, as before."""
import sys
import threading

_on = False
_local = threading.local()
_lock = threading.Lock()
_work = threading.Lock()          # one refresh at a time: they share the CPU with training
_queued = set()


def enable(on=True):
    global _on
    _on = bool(on)


def ok():
    """True when an outdated result may be served: enabled, and not inside a refresh (which computes what is current)."""
    return _on and not getattr(_local, "fresh", False)


def fresh(fn, *a, **kw):
    """fn(*a, **kw) computing what is current, in this thread, with everything it calls."""
    prev = getattr(_local, "fresh", False)
    _local.fresh = True
    try:
        return fn(*a, **kw)
    finally:
        _local.fresh = prev


def refresh(key, fn, *a, **kw):
    """fresh(fn, *a, **kw) in a background thread, unless one for `key` is already waiting or running."""
    with _lock:
        if key in _queued:
            return
        _queued.add(key)

    def run():
        try:
            with _work:
                fresh(fn, *a, **kw)
        except Exception as e:                  # the old result stays; the next call tries again
            print("stale: refresh %r: %s: %s" % (key, type(e).__name__, e), file=sys.stderr, flush=True)
        finally:
            with _lock:
                _queued.discard(key)

    threading.Thread(target=run, daemon=True, name="refresh %r" % (key,)).start()
