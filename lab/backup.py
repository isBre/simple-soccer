"""A copy of this machine's own data (nothing of it is in git) in a folder you choose: an external disk, an iCloud Drive folder.

  databases    local/elo.db, local/lab.db, local/data.db: copied with SQLite's backup API (consistent while the runner and the
               web app write)
  files        everything else under local/ (exp, recordings, players, models, my_teams, traces, elo_archive), logs/ and the
               checkpoints of out_5v5/ckpt that are kept: copied when new or changed (size or time), never deleted from the backup
  manifest     <DIR>/manifest.json: when, what, how many files and bytes

  python3 lab/lab.py backup --to "/Volumes/Disk/soccer-backup"         what would be copied (the folder is remembered)
  python3 lab/lab.py backup --yes                                      copies to the remembered folder

Restore: copy the folders back (local/ -> local/, logs/ -> logs/, out_5v5/ -> out_5v5/) on a fresh clone."""
import json
import os
import shutil
import sqlite3
import time

from soccer.paths import CKPT, LOGS, ROOT, local_dir

DATABASES = ("elo.db", "lab.db", "data.db")
SKIP = ("-wal", "-shm", ".lock", ".tmp")


def config_path():
    return os.path.join(local_dir(), "backup.json")


def target(to=None):
    """The backup folder: `to` (remembered), else the remembered one."""
    if to:
        return os.path.abspath(os.path.expanduser(to))
    try:
        with open(config_path()) as f:
            return json.load(f)["to"]
    except (OSError, ValueError, KeyError):
        return None


def _trees():
    """(source folder, name in the backup)."""
    return [(local_dir(), "local"), (LOGS, "logs"), (CKPT, os.path.join("out_5v5", "ckpt"))]


def _plan(dest):
    """[(src, dst, bytes)] of the files that are new or changed in the backup (databases excluded)."""
    todo = []
    for src_root, name in _trees():
        if not os.path.isdir(src_root):
            continue
        for d, dirs, files in os.walk(src_root):
            dirs[:] = [x for x in dirs if not x.startswith(".")]
            for b in files:
                if b.endswith(SKIP) or b.startswith(".") or (d == local_dir() and b in DATABASES + ("backup.json",)):
                    continue
                src = os.path.join(d, b)
                dst = os.path.join(dest, name, os.path.relpath(src, src_root))
                try:
                    s = os.stat(src)
                except OSError:
                    continue
                try:
                    t = os.stat(dst)
                    if t.st_size == s.st_size and int(t.st_mtime) >= int(s.st_mtime):
                        continue
                except OSError:
                    pass
                todo.append((src, dst, s.st_size))
    return todo


def _copy_db(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".tmp"
    a = sqlite3.connect("file:%s?mode=ro" % src, uri=True, timeout=60)
    b = sqlite3.connect(tmp)
    try:
        a.backup(b)
    finally:
        b.close()
        a.close()
    os.replace(tmp, dst)


def backup(to=None, dry_run=True):
    """Copies (dry_run: only lists) this machine's data to the backup folder. {to, databases, copied, copied_bytes, ...}."""
    dest = target(to)
    if not dest:
        raise ValueError("no backup folder yet: python3 lab/lab.py backup --to DIR")
    if os.path.normpath(dest).startswith(os.path.normpath(ROOT) + os.sep):
        raise ValueError("the backup folder must be outside the repository")
    dbs = [os.path.join(local_dir(), b) for b in DATABASES if os.path.exists(os.path.join(local_dir(), b))]
    todo = _plan(dest)
    out = {"to": dest, "dry_run": dry_run, "databases": [os.path.basename(p) for p in dbs],
           "database_bytes": sum(os.path.getsize(p) for p in dbs), "copied": len(todo), "copied_bytes": sum(t[2] for t in todo),
           "gb": round((sum(t[2] for t in todo) + sum(os.path.getsize(p) for p in dbs)) / 1e9, 2)}
    if dry_run:
        out["examples"] = [os.path.relpath(t[1], dest) for t in todo[:10]]
        return out
    os.makedirs(dest, exist_ok=True)
    with open(config_path() + ".tmp", "w") as f:
        json.dump({"to": dest}, f)
    os.replace(config_path() + ".tmp", config_path())
    t0 = time.time()
    for p in dbs:
        _copy_db(p, os.path.join(dest, "local", os.path.basename(p)))
    for src, dst, _ in todo:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        try:
            shutil.copy2(src, dst)
        except OSError as e:
            out.setdefault("errors", []).append("%s: %s" % (src, e))
    out["seconds"] = round(time.time() - t0, 1)
    out["time"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    with open(os.path.join(dest, "manifest.json"), "w") as f:
        json.dump(out, f, indent=1)
    return out
