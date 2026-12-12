"""The local database (SQLite, WAL mode: the web server, the training runner and the background rounds can write at once).

  results   one row per team match: size, the two teams (ids and file versions), the side the first one played, goals, seed, engine
  pickups   one row per pickup match (players drawn near a level, random sides): the same columns, a side being the comma-joined
            ids of its players (a, b) and their file versions (a_sha, b_sha) in the same order, and the draw they were played
            with (draw: 1 = random players, before 2026-12-12; 2 = near a level, DRAW); only pickups of the current DRAW count
  history   a snapshot of the ratings of one size after a round (the Ranking page's chart), thinned as it ages
  pmetrics  what each player did in a pickup (soccer/metrics: goals, xG, passes, take-ons, saves ...): one row per player and
            pickup row, with the player's file version (sha) and the METRICS_VERSION it was computed with (elo/metrics.py)
  pheat     where each player stood in a pickup (soccer/metrics/analyze.py HEAT: play ticks per cell, all / in / out of
            possession, as JSON), keyed like pmetrics; kept apart so the per-match numbers stay one narrow table
  meta      small facts (the machine's name, when the database was created)

Matches are never deleted: a result stops counting when a file it depends on changes (its sha no longer matches) or when ENGINE
moves on, and `archive` moves a whole database aside."""
import json
import os
import socket
import sqlite3
import time

from . import DRAW, ENGINE, LOCAL

SCHEMA = """
CREATE TABLE IF NOT EXISTS results (
  id INTEGER PRIMARY KEY AUTOINCREMENT, t TEXT NOT NULL, size INTEGER NOT NULL, a TEXT NOT NULL, b TEXT NOT NULL,
  a_sha TEXT NOT NULL, b_sha TEXT NOT NULL, a_side INTEGER NOT NULL, ga INTEGER NOT NULL, gb INTEGER NOT NULL,
  seed INTEGER NOT NULL, engine INTEGER NOT NULL, machine TEXT, stalled INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS results_pair ON results(size, engine, a, b);
CREATE TABLE IF NOT EXISTS pickups (
  id INTEGER PRIMARY KEY AUTOINCREMENT, t TEXT NOT NULL, size INTEGER NOT NULL, a TEXT NOT NULL, b TEXT NOT NULL,
  a_sha TEXT NOT NULL, b_sha TEXT NOT NULL, a_side INTEGER NOT NULL, ga INTEGER NOT NULL, gb INTEGER NOT NULL,
  seed INTEGER NOT NULL, engine INTEGER NOT NULL, machine TEXT, stalled INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS pickups_size ON pickups(size, engine);
CREATE INDEX IF NOT EXISTS results_size_id ON results(size, id);
CREATE INDEX IF NOT EXISTS pickups_size_id ON pickups(size, id);
CREATE TABLE IF NOT EXISTS history (
  id INTEGER PRIMARY KEY AUTOINCREMENT, t TEXT NOT NULL, size INTEGER NOT NULL, matches INTEGER NOT NULL, elo TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS history_t ON history(size, t);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS pmetrics (
  pickup INTEGER NOT NULL, k INTEGER NOT NULL, player TEXT NOT NULL, sha TEXT NOT NULL, size INTEGER NOT NULL,
  version INTEGER NOT NULL, team INTEGER NOT NULL, play_ticks INTEGER NOT NULL, gf INTEGER NOT NULL, ga INTEGER NOT NULL,
  PRIMARY KEY (pickup, k, version));
CREATE INDEX IF NOT EXISTS pmetrics_player ON pmetrics(size, version, player);
CREATE TABLE IF NOT EXISTS pheat (
  pickup INTEGER NOT NULL, k INTEGER NOT NULL, player TEXT NOT NULL, sha TEXT NOT NULL, size INTEGER NOT NULL,
  version INTEGER NOT NULL, grid TEXT NOT NULL, PRIMARY KEY (pickup, k, version));
CREATE INDEX IF NOT EXISTS pheat_player ON pheat(size, version, player);
"""
_ready = set()                    # databases this process has already brought up to date (reads then take no write lock)
HISTORY_DENSE_H = 6               # hours of history kept after every round; older: the last snapshot of each hour
HISTORY_MAX = 600                 # snapshots per size before thinning


def default_path():
    return os.path.join(LOCAL, "elo.db")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def machine():
    return socket.gethostname().split(".")[0]


def connect(path=None):
    path = path or default_path()
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fresh = not os.path.exists(path) or os.path.getsize(path) == 0
    conn = sqlite3.connect(path, timeout=60)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=60000")
    key = os.path.abspath(path)
    if key in _ready and not fresh:
        return conn
    conn.execute("BEGIN IMMEDIATE")                                  # one process at a time adds columns (no "duplicate column")
    try:
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                conn.execute(stmt)
        if "draw" not in {r[1] for r in conn.execute("PRAGMA table_info(pickups)")}:   # the pickups before it: random players
            conn.execute("ALTER TABLE pickups ADD COLUMN draw INTEGER NOT NULL DEFAULT 1")
        have = {r[1] for r in conn.execute("PRAGMA table_info(pmetrics)")}
        for c in metric_columns():                                   # a metric added to the analyzer: a new column
            if c not in have:
                conn.execute("ALTER TABLE pmetrics ADD COLUMN %s REAL NOT NULL DEFAULT 0" % c)
        conn.execute("INSERT OR IGNORE INTO meta VALUES ('created', ?)", (now(),))
        conn.execute("INSERT OR IGNORE INTO meta VALUES ('machine', ?)", (machine(),))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    _ready.add(key)
    return conn


TABLES = ("results", "pickups")


def add_results(conn, rows, table="results"):
    """rows: dicts with size, a, b, a_sha, b_sha, a_side, ga, gb, seed (and optionally stalled, t; a pickup: draw, default
    DRAW). table: results | pickups. Returns the ids of the new rows, in order."""
    assert table in TABLES
    ids = []
    with conn:
        for r in rows:
            if table == "pickups":
                cur = conn.execute(
                    "INSERT INTO pickups (t, size, a, b, a_sha, b_sha, a_side, ga, gb, seed, engine, machine, stalled, draw) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (r.get("t") or now(), r["size"], r["a"], r["b"], r["a_sha"], r["b_sha"], r["a_side"], r["ga"], r["gb"], r["seed"],
                     r.get("engine", ENGINE), r.get("machine") or machine(), 1 if r.get("stalled") else 0, r.get("draw", DRAW)))
                ids.append(cur.lastrowid)
                continue
            cur = conn.execute(
                "INSERT INTO " + table + " (t, size, a, b, a_sha, b_sha, a_side, ga, gb, seed, engine, machine, stalled) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (r.get("t") or now(), r["size"], r["a"], r["b"], r["a_sha"], r["b_sha"], r["a_side"], r["ga"], r["gb"], r["seed"],
                 r.get("engine", ENGINE), r.get("machine") or machine(), 1 if r.get("stalled") else 0))
            ids.append(cur.lastrowid)
    return ids


def _current(table):
    """The SQL condition of the results that count: this engine (and, for pickups, this draw)."""
    return "engine = ?" + (" AND draw = %d" % DRAW if table == "pickups" else "")


def metric_columns():
    """The per-player numbers of the match metrics (soccer/metrics/analyze.py COUNTS + SUMS + POS): the columns of pmetrics."""
    from soccer.metrics.analyze import COUNTS, POS, SUMS
    return COUNTS + SUMS + POS


def add_metrics(conn, pickup_id, row, metrics):
    """Stores what each player did in one pickup row (metrics: elo.play's {"version", "play_ticks", "players": [...]}, a
    player's id in "id"), and where it stood (a player's "heat", in pheat). Players are matched to the row's ids and file
    versions; the side's goals are kept with each."""
    ids = row["a"].split(",") + row["b"].split(",")
    shas = dict(zip(ids, row["a_sha"].split(",") + row["b_sha"].split(",")))
    side_a = set(row["a"].split(","))
    cols = metric_columns()
    out, heat = [], []
    for p in metrics["players"]:
        if p["id"] not in shas:
            continue
        mine = p["id"] in side_a
        out.append((pickup_id, p["k"], p["id"], shas[p["id"]], row["size"], metrics["version"], p["team"], metrics["play_ticks"],
                    row["ga"] if mine else row["gb"], row["gb"] if mine else row["ga"]) + tuple(float(p.get(c, 0)) for c in cols))
        if p.get("heat"):
            heat.append((pickup_id, p["k"], p["id"], shas[p["id"]], row["size"], metrics["version"],
                         json.dumps(p["heat"], separators=(",", ":"))))
    conn.executemany("INSERT OR REPLACE INTO pmetrics (pickup, k, player, sha, size, version, team, play_ticks, gf, ga, %s) "
                     "VALUES (%s)" % (", ".join(cols), ",".join("?" * (10 + len(cols)))), out)
    conn.executemany("INSERT OR REPLACE INTO pheat (pickup, k, player, sha, size, version, grid) VALUES (?,?,?,?,?,?,?)", heat)
    return len(out)


def version(conn, size=None):
    """A value that changes whenever a result is added (of `size`, if given): the cache key of the ratings, so a round of one
    size does not refit the others."""
    if size is None:
        return tuple(conn.execute("SELECT COALESCE(MAX(id), 0) FROM " + t).fetchone()[0] for t in TABLES)
    return tuple(conn.execute("SELECT COALESCE(MAX(id), 0) FROM " + t + " WHERE size = ?", (size,)).fetchone()[0] for t in TABLES)


def pairings(conn, size, table="results"):
    """The results of one size of the current engine, summed per pairing (and per file version of the two sides): the model
    fits these. [{a, b, a_sha, b_sha, n, score, w, d, ga, gb}]  (w / d: wins and draws of a). table: results | pickups (a pickup
    pairing is one line-up against another: both legs of a pickup, sides swapped, sum into one)."""
    assert table in TABLES
    cur = conn.execute(
        "SELECT a, b, a_sha, b_sha, COUNT(*) AS n, SUM(CASE WHEN ga > gb THEN 1.0 WHEN ga = gb THEN 0.5 ELSE 0.0 END) AS score, "
        "SUM(ga > gb) AS w, SUM(ga = gb) AS d, SUM(ga) AS ga, SUM(gb) AS gb "
        "FROM " + table + " WHERE size = ? AND " + _current(table) + " GROUP BY a, b, a_sha, b_sha", (size, ENGINE))
    return [dict(r) for r in cur]


def counts(conn, table="results"):
    """{size: (matches that count, matches that do not: another engine, or a pickup of an older draw)}"""
    assert table in TABLES
    out = {}
    cur = _current(table)
    for r in conn.execute("SELECT size, SUM(%s) AS cur, SUM(NOT (%s)) AS old FROM %s GROUP BY size" % (cur, cur, table), (ENGINE, ENGINE)):
        out[r["size"]] = (int(r["cur"] or 0), int(r["old"] or 0))
    return out


def recent(conn, size, n=30, table="results"):
    assert table in TABLES
    return [dict(r) for r in conn.execute(
        "SELECT t, a, b, a_sha, b_sha, ga, gb FROM " + table + " WHERE size = ? AND " + _current(table) + " ORDER BY id DESC LIMIT ?",
        (size, ENGINE, n))][::-1]


def last_time(conn, size=None):
    best = None
    for t in TABLES:
        q, args = "SELECT MAX(t) FROM " + t + " WHERE " + _current(t), [ENGINE]
        if size:
            q, args = q + " AND size = ?", args + [size]
        v = conn.execute(q, args).fetchone()[0]
        best = v if best is None or (v and v > best) else best
    return best


def add_history(conn, size, matches, elo):
    conn.execute("INSERT INTO history (t, size, matches, elo) VALUES (?,?,?,?)", (now(), size, matches, json.dumps(elo)))
    n = conn.execute("SELECT COUNT(*) FROM history WHERE size = ?", (size,)).fetchone()[0]
    if n > HISTORY_MAX:
        thin_history(conn, size)
    conn.commit()


def thin_history(conn, size, at=None):
    """Keeps every snapshot of the last HISTORY_DENSE_H hours and, before that, the last one of each hour (nothing is lost:
    the ratings are refitted from all matches every time)."""
    cutoff = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime((at or time.time()) - HISTORY_DENSE_H * 3600))
    rows = conn.execute("SELECT id, t FROM history WHERE size = ? ORDER BY id", (size,)).fetchall()
    keep, last_of_hour = set(), {}
    for r in rows:
        if r["t"] >= cutoff:
            keep.add(r["id"])
        else:
            last_of_hour[r["t"][:13]] = r["id"]
    keep |= set(last_of_hour.values())
    conn.executemany("DELETE FROM history WHERE id = ?", [(r["id"],) for r in rows if r["id"] not in keep])


def history(conn, size, n=400):
    return [{"t": r["t"], "matches": r["matches"], "elo": json.loads(r["elo"])} for r in conn.execute(
        "SELECT t, matches, elo FROM history WHERE size = ? ORDER BY id DESC LIMIT ?", (size, n))][::-1]
