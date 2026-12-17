"""Which boot of this machine is running: one id for the health log (lab/health_log.py), the runs' status (lab/exp_runner.py) and the
dashboard, and the one comparison of two ids.

The id is `<boot time>-<session>`, e.g. 6b216c58-33ca6c80:
  boot time   kern.boottime in seconds, 8 hex digits. NOT stable: macOS derives it from the clock and moves it by a second or so when
              the clock is adjusted, so two processes started at different times during one boot read different values.
  session     the first 8 digits of kern.bootsessionuuid: made at boot, kept through sleep and hibernation, new at every reboot.
Ids written before 2026-12-17 (and by a sampler started before then) are the boot time alone: never compare ids with ==, ask same_boot().

Standard library only."""
import re
import subprocess

DRIFT = 60                     # seconds: boot times closer than this are one boot (seen: 1 s). Two boots are further apart in practice
_ID = re.compile(r"([0-9a-f]{8})(?:-([0-9a-f]{8}))?")


def _sysctl(key):
    try:
        return subprocess.run(["sysctl", "-n", key], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def boot_time():
    """When this machine booted (unix time, seconds; may move by a second or so during a boot), or None."""
    m = re.search(r"sec = (\d+)", _sysctl("kern.boottime"))
    return int(m.group(1)) if m else None


def boot_id():
    """The id of the running boot (see the top of the file), or None. Compare with same_boot()."""
    t = boot_time()
    if t is None:
        return None
    s = re.match(r"[0-9a-f]{8}", _sysctl("kern.bootsessionuuid").strip().lower())
    return "%08x" % (t & 0xffffffff) + ("-" + s.group(0) if s else "")


def known(i):
    """True for an id that names a boot (not None, "" or the "-" of a sample without one)."""
    return bool(i and _ID.fullmatch(i))


def same_boot(a, b):
    """True unless the two ids are of different boots: by the session when both have one, else by the boot time, give or take DRIFT.
    An unknown id proves no reboot."""
    if not known(a) or not known(b):
        return True
    (ta, sa), (tb, sb) = _ID.fullmatch(a).groups(), _ID.fullmatch(b).groups()
    return sa == sb if sa and sb else abs(int(ta, 16) - int(tb, 16)) <= DRIFT
