"""This machine's recorded data in one SQLite database (local/data.db, never pushed; soccer/paths.py):

  recordings   one row per recorded match of the user's play (soccer/game/recorder.py; the arrays stay in local/recordings/*.npz,
               read with numpy by il/ and soccer/metrics): when, the two teams, the size, who the person controlled, rows, final
               score, complete or not, recorder version, the whole meta JSON (json_extract(meta, '$.result.winner')), and
               `use` (1: in the training datasets; set it to 0 to leave a match out without deleting it)
  labels       the user's judgements from the Lab's Moments page (lab/moments.py): the clip, the kind, yes / no / unsure,
               whether the default thresholds counted it, the note; `record` is the row as the page stored it

  python3 lab/lab.py data status          what is in it
  python3 lab/lab.py data sync            indexes the recordings folder again (new files in, removed files out)

Standard library and numpy only (numpy only to read a recording's meta)."""
import glob
import json
import os
import sqlite3
import threading
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS recordings (file TEXT PRIMARY KEY, recorded_at TEXT, saved_at TEXT, home TEXT, away TEXT, size INTEGER,
  human_team INTEGER, control TEXT, human_players TEXT, rows INTEGER, score TEXT, complete INTEGER, puzzle INTEGER, version INTEGER,
  bytes INTEGER, mtime REAL, use INTEGER NOT NULL DEFAULT 1, meta TEXT);
CREATE INDEX IF NOT EXISTS recordings_when ON recordings(recorded_at);
CREATE TABLE IF NOT EXISTS labels (id INTEGER PRIMARY KEY AUTOINCREMENT, t TEXT NOT NULL, clip_file TEXT, tick INTEGER, k INTEGER,
  kind TEXT, verdict TEXT, in_default INTEGER, note TEXT, why TEXT, version INTEGER, record TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS labels_kind ON labels(kind);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""
_lock = threading.Lock()


def default_path():
    from ..paths import data_db
    return data_db()


def connect(path=None):
    path = path or default_path()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    conn = sqlite3.connect(path, timeout=60)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=60000")
    conn.executescript(SCHEMA)
    conn.execute("INSERT OR IGNORE INTO meta VALUES ('created', ?)", (time.strftime("%Y-%m-%dT%H:%M:%S"),))
    conn.commit()
    return conn


# ---------------------------------------------------------------- recordings
def recording_row(path):
    """The index row of one recording (reads only its meta)."""
    import numpy as np
    with np.load(path, allow_pickle=False) as z:
        meta = json.loads(str(z["meta"]))
    teams = meta.get("teams") or [{}, {}]
    res = meta.get("result") or {}
    ht = meta.get("human_team")
    people = [p.get("name") for p in meta.get("players") or [] if p.get("rows")]
    size = len([p for p in meta.get("players") or [] if p.get("team") == 0]) or (meta.get("setup") or {}).get("size")
    st = os.stat(path)
    return {"file": os.path.basename(path), "recorded_at": meta.get("started"), "saved_at": meta.get("saved"),
            "home": teams[0].get("id"), "away": teams[1].get("id") if len(teams) > 1 else None, "size": size,
            "human_team": ht, "control": meta.get("control"), "human_players": json.dumps(people), "rows": meta.get("rows"),
            "score": json.dumps(res.get("scores") or meta.get("scores_at_save")), "complete": int(bool(meta.get("complete"))),
            "puzzle": int(bool(res.get("puzzle"))), "version": meta.get("version"), "bytes": st.st_size, "mtime": st.st_mtime,
            "meta": json.dumps(meta)}


def add_recording(path, conn=None):
    """Indexes one recording (the recorder calls it after writing the file); keeps its `use` flag if it was indexed before."""
    row = recording_row(path)
    own = conn is None
    conn = conn or connect()
    try:
        cols = [c for c in row]
        with _lock, conn:
            conn.execute("INSERT INTO recordings (%s) VALUES (%s) ON CONFLICT(file) DO UPDATE SET %s"
                         % (", ".join(cols), ", ".join("?" * len(cols)), ", ".join("%s = excluded.%s" % (c, c) for c in cols if c != "file")),
                         [row[c] for c in cols])
        return row
    finally:
        if own:
            conn.close()


def sync(folder=None, conn=None):
    """Indexes the recordings folder: new or changed files in, rows of removed files out. {indexed, removed, total}."""
    from ..paths import recordings_dir
    folder = folder or recordings_dir()
    own = conn is None
    conn = conn or connect()
    try:
        have = {r["file"]: r["mtime"] for r in conn.execute("SELECT file, mtime FROM recordings")}
        files = {os.path.basename(f): f for f in glob.glob(os.path.join(folder, "*.npz"))}
        n = 0
        for b, f in sorted(files.items()):
            if have.get(b) != os.path.getmtime(f):
                try:
                    add_recording(f, conn)
                    n += 1
                except (OSError, ValueError, KeyError) as e:
                    print("data: %s not indexed (%s)" % (f, e))
        gone = set(have) - set(files)
        with conn:
            conn.executemany("DELETE FROM recordings WHERE file = ?", [(b,) for b in gone])
        labels_n = conn.execute("SELECT COUNT(*) FROM labels").fetchone()[0]
        return {"folder": folder, "indexed": n, "removed": len(gone), "total": len(files), "labels": labels_n}
    finally:
        if own:
            conn.close()


def recordings(conn=None, only_used=False):
    """The index rows, oldest first (dicts; meta parsed)."""
    own = conn is None
    conn = conn or connect()
    try:
        rows = conn.execute("SELECT * FROM recordings%s ORDER BY recorded_at, file" % (" WHERE use = 1" if only_used else ""))
        return [{**dict(r), "meta": json.loads(r["meta"] or "{}")} for r in rows]
    finally:
        if own:
            conn.close()


def left_out():
    """The file names of the recordings marked use = 0 (left out of the datasets); empty without a database."""
    path = default_path()
    if not os.path.exists(path):
        return set()
    conn = connect(path)
    try:
        return {r[0] for r in conn.execute("SELECT file FROM recordings WHERE use = 0")}
    finally:
        conn.close()


# ---------------------------------------------------------------- labels
def add_label(row, conn=None):
    """Stores one judgement (a dict as lab/moments.py label() makes it)."""
    c = row.get("clip") or {}
    own = conn is None
    conn = conn or connect()
    try:
        with _lock, conn:
            conn.execute("INSERT INTO labels (t, clip_file, tick, k, kind, verdict, in_default, note, why, version, record) "
                         "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (row.get("t"), c.get("file"), c.get("tick"), c.get("k"), row.get("kind"), row.get("verdict"),
                          int(bool(row.get("in_default"))), row.get("note"), row.get("why"), row.get("version"), json.dumps(row)))
        return row
    finally:
        if own:
            conn.close()


def labels(conn=None):
    """Every judgement in the order given, as the page stored it."""
    path = default_path()
    if conn is None and not os.path.exists(path):
        return []
    own = conn is None
    conn = conn or connect(path)
    try:
        return [json.loads(r["record"]) for r in conn.execute("SELECT record FROM labels ORDER BY id")]
    finally:
        if own:
            conn.close()


def import_labels(path, conn=None):
    """Adds the rows of an old labels.jsonl (data/metrics/labels.jsonl) that are not in the table yet (same t, clip, kind,
    verdict). Returns how many were added."""
    own = conn is None
    conn = conn or connect()
    try:
        have = {(r["t"], r["clip_file"], r["tick"], r["kind"], r["verdict"]) for r in conn.execute(
            "SELECT t, clip_file, tick, kind, verdict FROM labels")}
        n = 0
        with open(path) as f:
            for line in f:
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                c = row.get("clip") or {}
                if (row.get("t"), c.get("file"), c.get("tick"), row.get("kind"), row.get("verdict")) in have:
                    continue
                add_label(row, conn)
                n += 1
        return n
    finally:
        if own:
            conn.close()


def status():
    path = default_path()
    if not os.path.exists(path):
        return {"db": path, "exists": False, "hint": "python3 lab/lab.py data sync"}
    conn = connect(path)
    try:
        r = conn.execute("SELECT COUNT(*) n, SUM(use) used, SUM(rows) rows, SUM(bytes) bytes, MIN(recorded_at) first, MAX(recorded_at) last "
                         "FROM recordings").fetchone()
        kinds = {k: n for k, n in conn.execute("SELECT kind, COUNT(*) FROM labels GROUP BY kind")}
        return {"db": path, "exists": True, "recordings": dict(r), "labels": kinds}
    finally:
        conn.close()
