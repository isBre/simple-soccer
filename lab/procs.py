"""The lab's own processes, by PID file instead of by command line: `pgrep -f lab/exp_runner.py` also matched an editor open
on that file, and `pgrep -f rl/eval_checkpoint.py` killed a check someone ran by hand or one of another checkout.

  logs/runner.pid      the runner (lab/exp_runner.py): written when it starts, removed when it ends
  logs/jobs/<pgid>     each process group the runner starts (the trainer with its env workers and its Elo estimates, a full
                       evaluation, the live match): started with its own session, so one killpg ends it and all its children

A recorded PID counts only while a process with that PID still runs the recorded command (a PID is reused after a reboot).
Standard library only (lab/thermal_guard.py and lab/run.sh use it before anything else is imported)."""
import json
import os
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS = os.path.join(ROOT, "logs")
RUNNER = "runner"


def _command(pid):
    try:
        return subprocess.run(["ps", "-o", "command=", "-p", str(int(pid))], capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""


def _path(name, logs=None):
    return os.path.join(logs or LOGS, name + ".pid")


def write_pid(name, needle, logs=None):
    """Records this process as `name`; `needle` is a part of its command line that identifies it (checked on read)."""
    os.makedirs(logs or LOGS, exist_ok=True)
    with open(_path(name, logs), "w") as f:
        json.dump({"pid": os.getpid(), "needle": needle, "started": int(time.time())}, f)


def read_pid(name, logs=None):
    """The PID of the live process recorded as `name`, or None (no file, the process is gone or the PID now runs something else)."""
    try:
        with open(_path(name, logs)) as f:
            d = json.load(f)
    except (OSError, ValueError):
        return None
    pid = int(d.get("pid") or 0)
    if pid <= 0:
        return None
    return pid if d.get("needle", "") in _command(pid) else None


def clear_pid(name, logs=None):
    """Removes the PID file of `name` if it is this process's."""
    try:
        with open(_path(name, logs)) as f:
            if int(json.load(f).get("pid", 0)) != os.getpid():
                return
        os.remove(_path(name, logs))
    except (OSError, ValueError):
        pass


# ---------------------------------------------------------------- process groups the runner starts

def _jobs(logs=None):
    return os.path.join(logs or LOGS, "jobs")


def start(cmd, logs=None, **kw):
    """subprocess.Popen in a new session (its own process group), recorded in logs/jobs/ until forget()."""
    p = subprocess.Popen(cmd, start_new_session=True, **kw)
    os.makedirs(_jobs(logs), exist_ok=True)
    with open(os.path.join(_jobs(logs), str(p.pid)), "w") as f:
        json.dump({"pgid": p.pid, "cmd": " ".join(cmd[:3]), "needle": os.path.basename(cmd[1]) if len(cmd) > 1 else cmd[0],
                   "started": int(time.time())}, f)
    return p


def run(cmd, timeout=None, logs=None, **kw):
    """subprocess.run for a job of the runner: its own process group (killed whole on timeout), recorded while it runs.
    Returns a CompletedProcess (stdout as text when captured); returncode -9 after a timeout."""
    kw.setdefault("text", True)
    p = start(cmd, logs, **kw)
    try:
        out, err = p.communicate(timeout=timeout)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        kill_group(p.pid)
        out, err = p.communicate()
        rc = -9
    finally:
        forget(p.pid, logs)
    return subprocess.CompletedProcess(cmd, rc, out, err)


def forget(pgid, logs=None):
    try:
        os.remove(os.path.join(_jobs(logs), str(pgid)))
    except OSError:
        pass


def kill_group(pgid, grace=10.0):
    """SIGTERM to the whole group, SIGKILL to what is left after `grace` seconds."""
    try:
        os.killpg(pgid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        return
    t_end = time.time() + grace
    while time.time() < t_end:
        try:
            os.killpg(pgid, 0)
        except (ProcessLookupError, PermissionError):
            return
        time.sleep(0.2)
    try:
        os.killpg(pgid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


def stop_recorded(logs=None, log=None):
    """Ends every recorded group whose leader still runs its command (leftovers of a runner that was killed) and drops the
    records. Processes the runner did not start are never touched."""
    d = _jobs(logs)
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        try:
            with open(os.path.join(d, f)) as fh:
                rec = json.load(fh)
            pgid = int(rec["pgid"])
        except (OSError, ValueError, KeyError):
            forget(f, logs)
            continue
        if rec.get("needle", "\0") in _command(pgid):
            if log:
                log("stopping a leftover job (pid %d): %s" % (pgid, rec.get("cmd", "")))
            kill_group(pgid)
        forget(pgid, logs)


if __name__ == "__main__":                              # lab/run.sh: exit 0 when the runner is alive
    if sys.argv[1:2] == ["runner-alive"]:
        sys.exit(0 if read_pid(RUNNER) else 1)
    print(__doc__)
