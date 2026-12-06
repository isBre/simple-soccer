"""Thermal guard for a fanless laptop, two steps:

- **ease off**: when macOS reports heavy thermal pressure (level --heavy, default 2: the CPU is being slowed hard) for --heavy_s
  seconds, it moves the experiment runner and everything it started (training, env workers, evaluations, estimates, live match)
  to the efficiency cores (background mode, as `taskpolicy -b -p PID`) and keeps them there until the pressure has been at
  --calm or below (1, moderate) for --calm_s seconds; then they go back to the performance cores. The defaults (2026-12-06, the
  user's "middle setting" for running 24/7) keep the chip mostly at moderate: short stretches at heavy, short rests. Only with --qos fg (lab/run.sh's default): a runner
  started in background mode is already on the efficiency cores.
- **pause**: SIGSTOP when the battery temperature passes --max (battery wear) or the pressure reaches --stop_level (3, trapping),
  and SIGCONT once the battery is back at --resume and the pressure below --stop_level. Without a fresh health sample (older than
  60 s) it pauses too: no reading, no heat.

Why both signals: the battery is the only temperature sensor readable without admin rights, and it hardly moves while the chip heats
(2026-12-05: hours of heavy thermal pressure at 30.7 °C of battery). Thermal pressure is macOS's own judgement of the chip's heat.
The recipe does not change (same workers, same batches): heat only makes the run slower. Reads the newest line of logs/health.log
(lab/health_log.py). Writes logs/thermal_guard.json ({"paused", "since", "temp", "thermal", "cool", "cool_since", "max", "resume",
"paused_s", "cool_s"}) for lab.py status / the dashboard, and appends every step to exp/runner.log. Stops on its own when the
runner is gone (and always leaves the processes running, on the cores they started on).

  python3 lab/thermal_guard.py --max 35 --resume 34 --qos fg
"""
import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time

if __name__ == "__main__":      # started in a git worktree: the same command in the main checkout (lab/home.py)
    import runpy
    runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "home.py"))["to_main_checkout"](__file__)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEALTH = os.path.join(ROOT, "logs", "health.log")
STATE = os.path.join(ROOT, "logs", "thermal_guard.json")
RUNNER_LOG = os.path.join(os.environ.get("SOCCER_LOCAL") or os.path.join(ROOT, "local"), "exp", "runner.log")   # = soccer.paths EXP


MATCH = ""                      # tests: the command line of a dummy root process; default: the runner's PID file (lab/procs.py)


def runner_pids():
    if MATCH:
        out = subprocess.run(["pgrep", "-f", MATCH], capture_output=True, text=True).stdout.split()
        return [int(p) for p in out if int(p) != os.getpid()]
    import runpy
    pid = runpy.run_path(os.path.join(ROOT, "lab", "procs.py"), run_name="procs")["read_pid"]("runner")
    return [pid] if pid else []


def tree(roots):
    """The roots and all their descendants (from one ps snapshot)."""
    kids = {}
    for line in subprocess.run(["ps", "-axo", "pid=,ppid="], capture_output=True, text=True).stdout.splitlines():
        pid, ppid = map(int, line.split())
        kids.setdefault(ppid, []).append(pid)
    out, todo = [], list(roots)
    while todo:
        p = todo.pop()
        out.append(p)
        todo += kids.get(p, [])
    return out


def signal_all(pids, sig):
    for p in pids:
        try:
            os.kill(p, sig)
        except (ProcessLookupError, PermissionError):
            pass


def reading():
    """(battery temperature °C, thermal pressure level, age of the sample in s) of the newest health line; None where unknown."""
    try:
        with open(HEALTH, "rb") as f:
            f.seek(max(0, os.path.getsize(HEALTH) - 4096))
            line = f.read().decode(errors="replace").strip().splitlines()[-1]
    except (OSError, IndexError):
        return None, None, None
    m = re.search(r"temp=([\d.]+)", line)
    t = re.search(r"thermal=(\d+)", line)
    age = time.time() - os.path.getmtime(HEALTH)       # the file's time, not the line's local clock time (a DST change shifted that by an hour)
    return (float(m.group(1)) if m else None), (int(t.group(1)) if t else None), age


PRIO_DARWIN_PROCESS, PRIO_DARWIN_BG = 4, 0x1000


def set_background(pids, on):
    """macOS: moves the processes to the efficiency cores (background mode) or back. Same effect as taskpolicy -b / -B -p PID."""
    import ctypes
    libc = ctypes.CDLL(None)
    for p in pids:
        libc.setpriority(PRIO_DARWIN_PROCESS, p, PRIO_DARWIN_BG if on else 0)


def log(msg):
    print(msg, flush=True)
    with open(RUNNER_LOG, "a") as f:
        f.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))


def main():
    global MATCH, STATE, RUNNER_LOG, HEALTH
    ap = argparse.ArgumentParser()
    ap.add_argument("--max", type=float, default=35.0, help="pause above this battery temperature (°C)")
    ap.add_argument("--resume", type=float, default=34.0, help="resume at or below this battery temperature (°C)")
    ap.add_argument("--qos", choices=["fg", "bg"], default="fg", help="how lab/run.sh started the runner: fg (all cores; the guard eases "
                    "off to the efficiency cores under heavy thermal pressure) or bg (efficiency cores already)")
    ap.add_argument("--heavy", type=int, default=2, help="thermal pressure level that makes it ease off (1 moderate, 2 heavy)")
    ap.add_argument("--heavy_s", type=float, default=60.0, help="seconds at --heavy or above before it eases off")
    ap.add_argument("--calm", type=int, default=1, help="thermal pressure level at or below which it counts as cooled down (0 nominal, 1 moderate)")
    ap.add_argument("--calm_s", type=float, default=60.0, help="seconds at --calm or below before the run goes back to all cores")
    ap.add_argument("--stop_level", type=int, default=3, help="thermal pressure level that pauses the run (3 trapping)")
    ap.add_argument("--every", type=float, default=10.0, help="seconds between checks")
    ap.add_argument("--match", default=MATCH, help="command line of the root process to guard (tests: a dummy); default: logs/runner.pid")
    ap.add_argument("--state", default=STATE, help="state file (tests: a scratch path)")
    ap.add_argument("--log", default=RUNNER_LOG, help="log file of pauses / resumes (tests: a scratch path)")
    ap.add_argument("--health", default=HEALTH, help="health log to read (tests: a scratch path)")
    a = ap.parse_args()
    MATCH, STATE, RUNNER_LOG, HEALTH = a.match, a.state, a.log, a.health
    paused, since, paused_s = False, None, 0.0
    cool, cool_since, cool_s = False, None, 0.0        # eased off to the efficiency cores (--qos fg only)
    heavy_from, calm_from = None, None                 # since when the pressure has been at --heavy or above / at --calm or below

    def write(temp, thermal):
        tmp = STATE + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"paused": paused, "since": since, "temp": temp, "thermal": thermal, "cool": cool, "cool_since": cool_since,
                       "max": a.max, "resume": a.resume, "paused_s": round(paused_s), "cool_s": round(cool_s), "qos": a.qos,
                       "updated": time.time()}, f)
        os.replace(tmp, STATE)

    def resume(why):
        nonlocal paused, since, paused_s
        signal_all(tree(runner_pids()), signal.SIGCONT)
        if paused:
            paused_s += time.time() - since
            log("thermal guard: resumed (%s, paused %.0f min)" % (why, (time.time() - since) / 60))
        paused, since = False, None

    def warm_up(why):
        nonlocal cool, cool_since, cool_s
        if cool:
            set_background(tree(runner_pids()), False)
            cool_s += time.time() - cool_since
            log("thermal guard: back on all cores (%s, %.0f min on the efficiency cores)" % (why, (time.time() - cool_since) / 60))
        cool, cool_since = False, None

    signal.signal(signal.SIGTERM, lambda *_: (warm_up("guard stopped"), resume("guard stopped"), write(None, None), os._exit(0)))
    while True:
        roots = runner_pids()
        if not roots:
            warm_up("runner gone")
            resume("runner gone")
            write(None, None)
            return
        temp, thermal, age = reading()
        fresh = age is not None and age <= 60
        now = time.time()
        if fresh and thermal is not None:
            heavy_from = (heavy_from or now) if thermal >= a.heavy else None
            calm_from = (calm_from or now) if thermal <= a.calm else None
        if a.qos == "fg" and sys.platform == "darwin":
            if not cool and heavy_from is not None and now - heavy_from >= a.heavy_s:
                cool, cool_since = True, now
                log("thermal guard: thermal pressure %d for %.0f s, the run moves to the efficiency cores (back after %.0f s at %d or below)"
                    % (thermal, now - heavy_from, a.calm_s, a.calm))
            elif cool and calm_from is not None and now - calm_from >= a.calm_s:
                warm_up("pressure %d or below for %.0f s" % (a.calm, now - calm_from))
            if cool:
                set_background(tree(roots), True)          # every check: processes started meanwhile, and any that left background mode
        hot = not fresh or temp is None or temp > a.max or (thermal is not None and thermal >= a.stop_level)
        if not paused and hot:
            signal_all(tree(roots), signal.SIGSTOP)
            paused, since = True, now
            what = ("%.1f °C" % temp if temp is not None else "no temperature") + (", thermal pressure %d" % thermal if thermal is not None else "")
            log("thermal guard: paused at %s (max %.1f °C, resumes at %.1f)" % (what if fresh else "no fresh reading", a.max, a.resume))
        elif paused and fresh and temp is not None and temp <= a.resume and (thermal is None or thermal < a.stop_level):
            resume("%.1f °C" % temp)
        elif paused:
            signal_all(tree(roots), signal.SIGSTOP)              # processes started meanwhile (none should be, but be safe)
        write(temp, thermal)
        time.sleep(a.every)


if __name__ == "__main__":
    main()
