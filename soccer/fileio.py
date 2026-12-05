"""Files several processes read and write at once (the runner, the trainer, the web app, lab.py, python3 -m elo): every write
is whole or not at all, appends are serialised, and a reader skips a line it cannot parse instead of failing.
Standard library only."""
import fcntl
import json
import os
import shutil
import tempfile


def _tmp_beside(path):
    """A unique temporary file in the folder of `path` (same file system, so os.replace is atomic). Returns (fd, tmp path)."""
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    return tempfile.mkstemp(prefix="." + os.path.basename(path) + ".", suffix=".tmp", dir=d)


def write_text(path, text):
    """Writes `text` to `path` atomically: a reader sees the old file or the new one, never half of it."""
    fd, tmp = _tmp_beside(path)
    try:
        with os.fdopen(fd, "w") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def write_json(path, obj, indent=None):
    write_text(path, json.dumps(obj, indent=indent))


def copy(src, dst):
    """Copies a file atomically (a net another process may be loading at that moment)."""
    fd, tmp = _tmp_beside(dst)
    os.close(fd)
    try:
        shutil.copy2(src, tmp)
        os.replace(tmp, dst)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


class locked:
    """`with locked(path):` an exclusive lock on the file `path` (created if missing), held until the block ends."""

    def __init__(self, path):
        self.path = path

    def __enter__(self):
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        self.f = open(self.path, "a")
        fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()
        return False


def read_json(path, default=None):
    """The JSON in `path`, or `default` when it is missing or unreadable."""
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def append_jsonl(path, rec):
    """Appends one JSON line under an exclusive lock. A line left half-written by a crash is closed off first, so it costs
    only itself and not the next record too."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            f.seek(0, os.SEEK_END)
            if f.tell() > 0:
                f.seek(f.tell() - 1)
                if f.read(1) != "\n":
                    f.write("\n")
            f.write(json.dumps(rec) + "\n")
            f.flush()
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def read_jsonl(path):
    """Every record of a JSON-lines file, skipping blank and unparsable lines (a torn last line after a crash)."""
    out = []
    try:
        with open(path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def tail_lines(path, n, block=65536):
    """The last `n` lines of a text file, reading only its end (logs that grow without bound)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            end = f.tell()
            data, pos = b"", end
            while pos > 0 and data.count(b"\n") <= n:
                step = min(block, pos)
                pos -= step
                f.seek(pos)
                data = f.read(step) + data
    except OSError:
        return []
    lines = data.decode("utf-8", "replace").splitlines()
    return lines[-n:] if n > 0 else []
