"""Serve the last result while the next one is computed: for a long-running server only (web/app.py turns it on).

The ratings of a size (elo/api.py ratings), its metric Elo fit (elo/metrics.py predicted), its play profiles (elo/metrics.py
profiles) and the Lab's rating tables (lab/ladder.py rows_cached) take seconds to compute, and the ratings database changes every
few seconds while the ratings refine. A page must not wait for that. With enable(), a call that finds an outdated result gets it at
once and the current one is computed in a background thread (one at a time, never twice for the same result); the next call gets
it. Off (the default: the command line, the tests, the runner) every call computes what is current, as before.

Two more rules keep a server answering when it has nothing to serve yet (just started, every cache empty):
- once(): a result is computed by one thread at a time; the others asking for the same one wait for it instead of computing it
  again. Without it every request computed the ratings itself, all of them on one GIL, each at 1/N speed: after a restart the
  web app could stay stuck for hours (2026-12-12).
- save() / load(): the caches registered here (register) are kept in local/cache/web_warm.pkl when the server restarts on new
  code, and read back when it starts; what is read back is only served as an outdated result (a refresh follows)."""
import os
import pickle
import sys
import threading
import time

_on = False
_local = threading.local()
_lock = threading.Lock()
_work = threading.Lock()          # one refresh at a time: they share the CPU with training
_queued = set()
_flights = {}                     # key -> _Flight: the computations running now
_caches = {}                      # name -> (dump, restore): the caches save() keeps
FORMAT = 1                        # of the saved file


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


class _Flight:
    def __init__(self):
        self.done = threading.Event()
        self.owner = threading.get_ident()
        self.result = self.error = None


def once(key, fn, *a, **kw):
    """fn(*a, **kw), computed by one thread at a time for `key`: a caller that finds the same key being computed waits for that
    computation and gets its result (or its exception). Nothing is kept afterwards: the caller caches what it wants. The key
    must name what the result depends on (the database, the size, its version): callers with the same key share one result."""
    with _lock:
        f = _flights.get(key)
        lead = f is None
        if lead:
            f = _flights[key] = _Flight()
        elif f.owner == threading.get_ident():          # the same key again inside its own computation: compute it here
            lead, f = None, None
    if lead is None:
        return fn(*a, **kw)
    if not lead:
        f.done.wait()
        if f.error is not None:
            raise f.error
        return f.result
    try:
        f.result = fn(*a, **kw)
        return f.result
    except BaseException as e:
        f.error = e
        raise
    finally:
        with _lock:
            _flights.pop(key, None)
        f.done.set()


def register(name, dump, restore):
    """A cache save() keeps: dump() returns it as plain data (no roster: it cannot be checked against a new process's), and
    restore(data) puts it back so that it is only served as an outdated result."""
    _caches[name] = (dump, restore)


def warm_path():
    from . import LOCAL
    return os.path.join(LOCAL, "cache", "web_warm.pkl")


def _header():
    from . import ENGINE
    return {"format": FORMAT, "engine": ENGINE}


def save(path=None):
    """Writes the registered caches to `path` (default local/cache/web_warm.pkl). Returns the number of caches written."""
    path = path or warm_path()
    data = {}
    for name, (dump, _) in list(_caches.items()):
        try:
            data[name] = dump()
        except Exception as e:                          # one cache that cannot be written must not lose the others
            print("stale: save %s: %s: %s" % (name, type(e).__name__, e), file=sys.stderr, flush=True)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "wb") as fh:
        pickle.dump({"header": _header(), "saved": time.time(), "caches": data}, fh, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, path)
    return len(data)


def load(path=None):
    """Puts back the caches save() wrote (this machine's own file), unless the file is missing, unreadable or from another
    engine or format. Returns the number of caches restored."""
    path = path or warm_path()
    try:
        with open(path, "rb") as fh:
            d = pickle.load(fh)
    except FileNotFoundError:
        return 0
    except Exception as e:                              # a half-written or older file: start cold
        print("stale: load %s: %s: %s" % (path, type(e).__name__, e), file=sys.stderr, flush=True)
        return 0
    if not isinstance(d, dict) or d.get("header") != _header():
        return 0
    n = 0
    for name, data in (d.get("caches") or {}).items():
        if name in _caches:
            try:
                _caches[name][1](data)
                n += 1
            except Exception as e:
                print("stale: load %s: %s: %s" % (name, type(e).__name__, e), file=sys.stderr, flush=True)
    return n
