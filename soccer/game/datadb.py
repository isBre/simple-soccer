"""This machine's recorded data in one SQLite database (local/data.db, never pushed; soccer/paths.py):

  recordings   one row per recorded match of the user's play (soccer/game/recorder.py; the arrays stay in local/recordings/*.npz,
               read with numpy by il/ and soccer/metrics): when, the two teams, the size, who the person controlled, rows, final
               score, complete or not, recorder version, the whole meta JSON (json_extract(meta, '$.result.winner')), and
               `use` (1: in the training datasets; set it to 0 to leave a match out without deleting it)
  labels       the user's judgements from the Lab's Moments page (lab/moments.py): the clip, the kind, yes / no / unsure,
               whether the default thresholds counted it, the note; `record` is the row as the page stored it (the page's yes / no
               clips until 2026-12-19; kept, no longer added to)
  match_labels the user's answers on whole matches (the Moments page since 2026-12-19): one row per match (its trace file), finished or not, `rev` (one more per save: a page that is behind is refused) and the whole record as JSON
               (soccer/metrics/tags.py; "v" 2: one player followed; without: the tags of every touch of the page before, with `seen`)
  ranked       the user's ranked matches (the Game's Ranked page, elo/ranked.py): the size, the drawn sides (player ids and
               their brain shas, comma-joined), the person's side and spot, the score, `status` pending (drawn, not played
               yet: at most one per size) | played | quit (left after the kickoff: a loss), the engine, the Elo before / after
  puzzles      the user's Puzzle rounds (the Game's Puzzle page), one row per finished round, recorded or not: the session and the
               number of the round in it, the teams, the score seen from the person's side, whether a goal ended it, its seconds,
               and `total`, the session's length in seconds. The rounds recorded before this table are copied in once
  rmetrics     what the person did in each ranked match (soccer/metrics, the same numbers the ratings' pickups store for every
               player in local/elo.db pmetrics): the analysed row of the seat "you" as JSON, its position grid, the play ticks,
               the metrics version, and where it came from (live: traced while played; recording: analysed from its recording)
  friends      the people of The Climb (the Game's co-op mode): a name and a face each; `hidden` 1: removed from the list, but the runs
               they played keep them
  climbs       the runs of The Climb (soccer/game/climb.py), saved after every step: `open` 1 while it is being played (at most one),
               `data` the whole run as JSON. A friend's totals are computed from these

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
CREATE TABLE IF NOT EXISTS match_labels (file TEXT PRIMARY KEY, t TEXT NOT NULL, seen INTEGER NOT NULL, finished INTEGER NOT NULL DEFAULT 0,
  rev INTEGER NOT NULL, version INTEGER, record TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ranked (id INTEGER PRIMARY KEY AUTOINCREMENT, t TEXT NOT NULL, size INTEGER NOT NULL, status TEXT NOT NULL,
  side INTEGER, slot INTEGER, mates TEXT, mates_sha TEXT, opps TEXT, opps_sha TEXT, gf INTEGER, ga INTEGER, seed INTEGER,
  engine INTEGER, elo_before REAL, elo_after REAL, pm_after REAL, played_at TEXT, setup TEXT);
CREATE INDEX IF NOT EXISTS ranked_size ON ranked(size, status);
CREATE TABLE IF NOT EXISTS rmetrics (ranked INTEGER NOT NULL, version INTEGER NOT NULL, size INTEGER NOT NULL, play_ticks INTEGER,
  row TEXT NOT NULL, heat TEXT, source TEXT, t TEXT, PRIMARY KEY (ranked, version));
CREATE TABLE IF NOT EXISTS puzzles (session TEXT NOT NULL, round INTEGER NOT NULL, t TEXT, me TEXT, opp TEXT, control TEXT,
  gf INTEGER NOT NULL, ga INTEGER NOT NULL, secs REAL NOT NULL, total INTEGER, source TEXT, PRIMARY KEY (session, round));
CREATE TABLE IF NOT EXISTS friends (id TEXT PRIMARY KEY, t TEXT, name TEXT NOT NULL, face TEXT NOT NULL, hidden INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS climbs (id TEXT PRIMARY KEY, t TEXT, open INTEGER NOT NULL, data TEXT NOT NULL);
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


# ---------------------------------------------------------------- whole matches tagged on the Moments page
def match_labels(conn=None):
    """{file: {"t", "seen", "finished", "rev", "version", "record"}} of every match with tags."""
    path = default_path()
    if conn is None and not os.path.exists(path):
        return {}
    return _with(conn, lambda c: {r["file"]: {**dict(r), "finished": bool(r["finished"]), "record": json.loads(r["record"])}
                                  for r in c.execute("SELECT * FROM match_labels")})


def save_match_labels(file, record, finished, rev, version, conn=None):
    """Stores a match's tags over revision `rev` (0: none yet). The new revision, or None when another page saved in between."""
    def run(c):
        with _lock, c:
            c.execute("BEGIN IMMEDIATE")
            have = c.execute("SELECT rev FROM match_labels WHERE file = ?", (file,)).fetchone()
            if (have["rev"] if have else 0) != rev:
                return None
            c.execute("INSERT OR REPLACE INTO match_labels (file, t, seen, finished, rev, version, record) VALUES (?, ?, ?, ?, ?, ?, ?)",
                      (file, time.strftime("%Y-%m-%dT%H:%M:%S"), int(record.get("seen", 0)), int(bool(finished)), rev + 1, version,
                       json.dumps(record)))
            return rev + 1
    return _with(conn, run)


# ---------------------------------------------------------------- ranked matches
def _with(conn, fn):
    own = conn is None
    conn = conn or connect()
    try:
        return fn(conn)
    finally:
        if own:
            conn.close()


def ranked_rows(size=None, conn=None):
    """The ranked matches (dicts), oldest first; of one size if given."""
    q, a = ("SELECT * FROM ranked WHERE size = ? ORDER BY id", (size,)) if size else ("SELECT * FROM ranked ORDER BY id", ())
    return _with(conn, lambda c: [dict(r) for r in c.execute(q, a)])


def ranked_pending(size, conn=None):
    """The drawn, not yet played ranked match of a size (a dict), or None."""
    def f(c):
        r = c.execute("SELECT * FROM ranked WHERE size = ? AND status = 'pending' ORDER BY id DESC LIMIT 1", (size,)).fetchone()
        return dict(r) if r else None
    return _with(conn, f)


def ranked_get(rid, conn=None):
    def f(c):
        r = c.execute("SELECT * FROM ranked WHERE id = ?", (int(rid),)).fetchone()
        return dict(r) if r else None
    return _with(conn, f)


def ranked_add(row, conn=None):
    """Stores a drawn ranked match (status pending); returns its id."""
    keys = ("t", "size", "status", "side", "slot", "mates", "mates_sha", "opps", "opps_sha", "seed", "engine", "elo_before", "setup")
    def f(c):
        with _lock, c:
            return c.execute("INSERT INTO ranked (%s) VALUES (%s)" % (", ".join(keys), ", ".join("?" * len(keys))),
                             tuple(row.get(k) for k in keys)).lastrowid
    return _with(conn, f)


def ranked_finish(rid, status, gf, ga, conn=None):
    """A pending ranked match is over: played (with its score) or quit. False if it was not pending (already finished)."""
    def f(c):
        with _lock, c:
            return c.execute("UPDATE ranked SET status = ?, gf = ?, ga = ?, played_at = ? WHERE id = ? AND status = 'pending'",
                             (status, int(gf), int(ga), time.strftime("%Y-%m-%dT%H:%M:%S"), int(rid))).rowcount == 1
    return _with(conn, f)


def ranked_elo_after(rid, elo, pm, conn=None):
    def f(c):
        with _lock, c:
            c.execute("UPDATE ranked SET elo_after = ?, pm_after = ? WHERE id = ?", (elo, pm, int(rid)))
    return _with(conn, f)


def rmetrics_add(rid, version, size, play_ticks, row, heat=None, source="live", conn=None):
    """Stores (or replaces) what the person did in ranked match `rid`: `row` its analysed numbers (soccer/metrics/analyze.py, one
    player), `heat` its position grid."""
    def f(c):
        with _lock, c:
            c.execute("INSERT OR REPLACE INTO rmetrics VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                      (int(rid), int(version), int(size), int(play_ticks), json.dumps(row, separators=(",", ":")),
                       None if heat is None else json.dumps(heat, separators=(",", ":")), source, time.strftime("%Y-%m-%dT%H:%M:%S")))
    return _with(conn, f)


def rmetrics_rows(size, version, conn=None):
    """[{"ranked", "play_ticks", "row", "heat", "source", "gf", "ga"}] of the played (or quit) ranked matches of a size, oldest first."""
    def f(c):
        q = ("SELECT m.ranked, m.play_ticks, m.row, m.heat, m.source, r.gf, r.ga FROM rmetrics m JOIN ranked r ON r.id = m.ranked "
             "WHERE m.size = ? AND m.version = ? AND r.status IN ('played', 'quit') ORDER BY m.ranked")
        return [{"ranked": r[0], "play_ticks": r[1], "row": json.loads(r[2]), "heat": json.loads(r[3]) if r[3] else None,
                 "source": r[4], "gf": r[5], "ga": r[6]} for r in c.execute(q, (int(size), int(version)))]
    return _with(conn, f)


def rmetrics_missing(version, conn=None, redo=False):
    """[(ranked id, recording file)]: played (or quit) ranked matches without metrics of this version that have a recording; with redo
    also those whose metrics came from the recording (not the ones measured while they were played)."""
    def f(c):
        q = ("SELECT r.id, rec.file FROM ranked r JOIN recordings rec ON json_extract(rec.meta, '$.setup.ranked') = r.id "
             "WHERE r.status IN ('played', 'quit') AND NOT EXISTS (SELECT 1 FROM rmetrics m WHERE m.ranked = r.id AND m.version = ? "
             "AND (m.source != 'recording' OR NOT ?)) ORDER BY r.id")
        return [(r[0], r[1]) for r in c.execute(q, (int(version), int(redo)))]
    return _with(conn, f)


# ---------------------------------------------------------------- puzzle rounds
PUZZLE_SECONDS = 60                # a round lasts at most this long (web/game/puzzle.js)
PUZZLE_LENGTHS = (300, 600, 900)   # the sessions' lengths
PUZZLE_KEYS = ("session", "round", "t", "me", "opp", "control", "gf", "ga", "secs", "total", "source")


def puzzle_add(row, conn=None):
    """Stores a finished puzzle round (a dict of PUZZLE_KEYS); a round stored before stays as it was. True if it is new."""
    def f(c):
        with _lock, c:
            return c.execute("INSERT OR IGNORE INTO puzzles (%s) VALUES (%s)" % (", ".join(PUZZLE_KEYS), ", ".join("?" * len(PUZZLE_KEYS))),
                             tuple(row.get(k) for k in PUZZLE_KEYS)).rowcount == 1
    return _with(conn, f)


def puzzle_import(conn=None):
    """Copies the puzzle rounds recorded before the table existed into it, once (a key in meta says so); returns how many."""
    def f(c):
        if c.execute("SELECT 1 FROM meta WHERE key = 'puzzles_imported'").fetchone():
            return 0
        q = ("SELECT recorded_at t, home, away, human_team h, control, score, json_extract(meta, '$.setup.session') session, "
             "json_extract(meta, '$.setup.round') round, json_extract(meta, '$.result.puzzle.seconds') secs FROM recordings "
             "WHERE puzzle = 1 AND complete = 1 ORDER BY recorded_at")
        n, sessions = 0, {}
        for r in c.execute(q):
            if r["session"] and r["secs"] is not None and r["h"] in (0, 1) and r["score"]:
                sessions.setdefault(r["session"], []).append(dict(r))
        with _lock, c:
            for sid, rows in sessions.items():
                played = sum(min(PUZZLE_SECONDS, r["secs"]) for r in rows)      # a full session stops within one round of its length
                total = next((x for x in PUZZLE_LENGTHS if x <= played < x + PUZZLE_SECONDS), None)
                for k, r in enumerate(rows, 1):
                    sc, h = json.loads(r["score"]), r["h"]
                    n += c.execute("INSERT OR IGNORE INTO puzzles VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                                   (sid, int(r["round"] or k), r["t"], r["away"] if h else r["home"], r["home"] if h else r["away"], r["control"],
                                    int(sc[h]), int(sc[1 - h]), float(r["secs"]), total, "recording")).rowcount
            c.execute("INSERT OR REPLACE INTO meta VALUES ('puzzles_imported', ?)", (time.strftime("%Y-%m-%dT%H:%M:%S"),))
        return n
    return _with(conn, f)


def puzzle_stats(conn=None):
    """The Puzzle page's history: {"totals", "sessions" (newest first, each with its rounds), "best": {length: points}}. Points: you
    score first 3, nobody scores 1, they score first 0. A session counts as finished (and for the best) when its rounds fill its length."""
    def f(c):
        puzzle_import(c)
        out = {}
        for r in c.execute("SELECT * FROM puzzles ORDER BY session, round"):
            s = out.setdefault(r["session"], {"id": r["session"], "t": r["t"], "control": r["control"], "total": r["total"], "rounds": []})
            s["total"] = s["total"] or r["total"]
            s["t"] = min(s["t"] or r["t"], r["t"] or s["t"])
            o = "W" if r["gf"] > r["ga"] else "L" if r["gf"] < r["ga"] else "D"
            s["rounds"].append({"o": o, "pts": {"W": 3, "D": 1, "L": 0}[o], "secs": min(PUZZLE_SECONDS, r["secs"]), "me": r["me"], "opp": r["opp"]})
        best = {}
        for s in out.values():
            s["pts"] = sum(x["pts"] for x in s["rounds"])
            s["secs"] = round(sum(x["secs"] for x in s["rounds"]))
            s["finished"] = bool(s["total"]) and s["secs"] >= s["total"] - 1
            if s["finished"]:
                best[str(s["total"])] = max(best.get(str(s["total"]), 0), s["pts"])
        sessions = sorted(out.values(), key=lambda s: s["t"] or "", reverse=True)
        rounds = [x for s in sessions for x in s["rounds"]]
        n, won = len(rounds), [x for x in rounds if x["o"] == "W"]
        return {"sessions": sessions, "best": best, "totals": {
            "rounds": n, "w": len(won), "d": sum(x["o"] == "D" for x in rounds), "l": sum(x["o"] == "L" for x in rounds),
            "pts": sum(x["pts"] for x in rounds), "goal_secs": round(sum(x["secs"] for x in won) / len(won), 1) if won else None,
            "fastest": round(min(x["secs"] for x in won), 1) if won else None}}
    return _with(conn, f)


# ---------------------------------------------------------------- The Climb: friends and runs
def friends(conn=None):
    """[{"id", "name", "face"}]: the friends who can be picked for a run, in the order they were added."""
    return _with(conn, lambda c: [{"id": r["id"], "name": r["name"], "face": json.loads(r["face"])}
                                  for r in c.execute("SELECT * FROM friends WHERE hidden = 0 ORDER BY t, rowid")])


def friend_save(fid, name, face, conn=None):
    """Adds a friend, or changes the name and the face of one."""
    def f(c):
        with _lock, c:
            c.execute("INSERT INTO friends (id, t, name, face) VALUES (?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET name = excluded.name, "
                      "face = excluded.face, hidden = 0", (fid, time.strftime("%Y-%m-%dT%H:%M:%S"), name, json.dumps(face)))
    return _with(conn, f)


def friend_hide(fid, conn=None):
    """Takes a friend off the list; the runs they played stay. False if there is no such friend."""
    def f(c):
        with _lock, c:
            return c.execute("UPDATE friends SET hidden = 1 WHERE id = ?", (fid,)).rowcount == 1
    return _with(conn, f)


def climb_save(run, conn=None):
    """Stores a run (new or changed)."""
    def f(c):
        with _lock, c:
            c.execute("INSERT INTO climbs (id, t, open, data) VALUES (?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET open = excluded.open, data = excluded.data",
                      (run["id"], run["t"], int(run["phase"] != "over"), json.dumps(run, separators=(",", ":"))))
    return _with(conn, f)


def climb_open(conn=None):
    """The run being played, or None."""
    def f(c):
        r = c.execute("SELECT data FROM climbs WHERE open = 1 ORDER BY t DESC, rowid DESC LIMIT 1").fetchone()
        return json.loads(r["data"]) if r else None
    return _with(conn, f)


def climbs(conn=None):
    """Every run, oldest first."""
    return _with(conn, lambda c: [json.loads(r["data"]) for r in c.execute("SELECT data FROM climbs ORDER BY t, rowid")])


def status():
    path = default_path()
    if not os.path.exists(path):
        return {"db": path, "exists": False, "hint": "python3 lab/lab.py data sync"}
    conn = connect(path)
    try:
        r = conn.execute("SELECT COUNT(*) n, SUM(use) used, SUM(rows) rows, SUM(bytes) bytes, MIN(recorded_at) first, MAX(recorded_at) last "
                         "FROM recordings").fetchone()
        kinds = {k: n for k, n in conn.execute("SELECT kind, COUNT(*) FROM labels GROUP BY kind")}
        tagged = {"finished" if f else "started": n for f, n in conn.execute("SELECT finished, COUNT(*) FROM match_labels GROUP BY finished")}
        ranked = {"%dv%d %s" % (n, n, st): k for n, st, k in conn.execute("SELECT size, status, COUNT(*) FROM ranked GROUP BY size, status")}
        traced = {"%dv%d" % (n, n): k for n, k in conn.execute("SELECT size, COUNT(*) FROM rmetrics GROUP BY size")}
        return {"db": path, "exists": True, "recordings": dict(r), "tagged_matches": tagged, "labels": kinds, "ranked": ranked, "ranked_metrics": traced}
    finally:
        conn.close()
