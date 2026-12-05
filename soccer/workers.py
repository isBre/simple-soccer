"""Worker processes that end with their parent. A multiprocessing Pool worker holds both ends of its job pipe, so when its parent is
killed (`kill` of the web app, a test run's server, `python3 -m elo init`) it never sees the end of the pipe and waits forever,
idle but holding its memory (2026-12-05: 80 such orphans, about 1 GB). Every pool here starts its workers with watch_parent (or
nice_worker): a thread that ends the worker once its parent is gone (the worker is then a child of launchd / init)."""
import os
import threading
import time


def watch_parent(interval=2.0):
    """In a worker: exit as soon as the process that started it is gone (checked every `interval` seconds)."""
    parent = os.getppid()

    def watch():
        while True:
            time.sleep(interval)
            if os.getppid() != parent:
                os._exit(0)

    threading.Thread(target=watch, name="watch-parent", daemon=True).start()


def nice_worker():
    """A pool initializer: a background worker (nice 10, never starves a training run or a match someone plays) that ends with
    its parent."""
    try:
        os.nice(10)
    except OSError:
        pass
    watch_parent()
