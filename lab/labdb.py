"""The experiment tracking database (local/lab.db, SQLite, never pushed): every run, its settings, its training curves, its
evaluations, its estimated Elos with their matches and its checkpoints, in tables you can filter, group and join. It is an index:
the files stay the source (local/exp, logs/, out_5v5/ckpt; soccer/paths.py), `sync` reads only what was added since the last
sync, `rebuild` starts it over from the files. Player Elo is not stored here: it keeps settling, so it is joined in when asked
(lab/lab.py player_info, from the ratings in local/elo.db).

  runs              one row per run (local/exp/runs/<name>/status.json): state, start, control, size, seed, updates, dates,
                    cost, notes, recipe (a hash of the spec without name, notes, control and seed: runs of one recipe differ
                    only by seed)
  params            (run, key, num | txt): the spec's settings, the effective training arguments and the effective rewards
  metrics           (run, key, step, value): train.* (logs/<tag>_train.jsonl), ppo.* (_ppo.jsonl), terms.* (_terms.jsonl); a
                    restart that repeats an update replaces it
  evaluations       one row per evaluation (local/exp/results.jsonl): run, update, kind, protocol, league points, goals; `record`
                    is the whole JSON (json_extract(record, '$.scout.possession'))
  estimates         one row per estimated Elo (local/exp/elo_estimates.jsonl), the last one per (run, update)
  estimate_matches  the matches of each estimate (local/exp/estimate_matches.jsonl), one row per match
  checkpoints       every checkpoint file of a run (out_5v5/ckpt/<tag>_*): update, ext, bytes; kept 0 once pruned or gone
  sources           how far each file has been read (path, offset, size, inode)
  run_view          (a view made per connection) runs with one column per params key: what `--where` filters

  python3 lab/lab.py db status | sync | rebuild
  python3 lab/lab.py runs --where "w_wall > 0 and seed = 11" --sort elo --group seed
  python3 lab/lab.py query "SELECT run, step, value FROM metrics WHERE key = 'ppo.kl' AND run = 'anchor_xga'"

Standard library only. Safe with several writers (WAL; each file is read inside one immediate transaction)."""
import glob
import hashlib
import json
import os
import re
import sqlite3
import time

from soccer.paths import CKPT, LOGS, exp_dir, lab_db

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT UNIQUE NOT NULL, offset INTEGER NOT NULL DEFAULT 0,
  size INTEGER NOT NULL DEFAULT 0, ino INTEGER NOT NULL DEFAULT 0, mtime_ns INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS runs (name TEXT PRIMARY KEY, tag TEXT, state TEXT, stop_reason TEXT, start TEXT, control TEXT, size INTEGER,
  stage TEXT, curriculum TEXT, seed INTEGER, "update" INTEGER, target INTEGER, started REAL, finished REAL, train_s REAL,
  cost_train_h REAL, cost_eval_h REAL, git_commit TEXT, notes TEXT, net TEXT, recipe TEXT, recipe_json TEXT, mtime_ns INTEGER);
CREATE TABLE IF NOT EXISTS params (run TEXT NOT NULL, key TEXT NOT NULL, num REAL, txt TEXT, PRIMARY KEY (run, key));
CREATE INDEX IF NOT EXISTS params_key ON params(key, num);
CREATE TABLE IF NOT EXISTS metrics (run TEXT NOT NULL, key TEXT NOT NULL, step INTEGER NOT NULL, value REAL, t REAL, src INTEGER,
  PRIMARY KEY (run, key, step)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS evaluations (id TEXT PRIMARY KEY, run TEXT NOT NULL, "update" INTEGER, kind TEXT, protocol TEXT, time REAL,
  pts REAL, se REAL, gf REAL, ga REAL, gd REAL, n INTEGER, checkpoint TEXT, record TEXT, src INTEGER);
CREATE INDEX IF NOT EXISTS evaluations_run ON evaluations(run, kind, "update");
CREATE TABLE IF NOT EXISTS estimates (run TEXT NOT NULL, "update" INTEGER NOT NULL, tag TEXT, size INTEGER, t TEXT, protocol TEXT,
  elo REAL, se REAL, lo REAL, hi REAL, gf REAL, ga REAL, games INTEGER, w INTEGER, d INTEGER, l INTEGER, seconds REAL, record TEXT,
  src INTEGER, PRIMARY KEY (run, "update"));
CREATE TABLE IF NOT EXISTS estimate_matches (run TEXT NOT NULL, "update" INTEGER NOT NULL, i INTEGER NOT NULL, t TEXT, opp TEXT,
  opp_elo REAL, mates_elo REAL, gf INTEGER, ga INTEGER, side INTEGER, seed INTEGER, mates TEXT, opps TEXT, src INTEGER,
  PRIMARY KEY (run, "update", i)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS checkpoints (path TEXT PRIMARY KEY, run TEXT, tag TEXT, "update" INTEGER, ext TEXT, bytes INTEGER,
  mtime REAL, kept INTEGER NOT NULL DEFAULT 1, pruned_at TEXT);
CREATE INDEX IF NOT EXISTS checkpoints_run ON checkpoints(run, "update");
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE INDEX IF NOT EXISTS metrics_src ON metrics(src);
CREATE INDEX IF NOT EXISTS evaluations_src ON evaluations(src);
CREATE INDEX IF NOT EXISTS estimates_src ON estimates(src);
CREATE INDEX IF NOT EXISTS estimate_matches_src ON estimate_matches(src);
"""
_ready = set()                   # databases whose schema this process has already applied (a read takes no write lock)
RUN_COLUMNS = ("name", "tag", "state", "stop_reason", "start", "control", "size", "stage", "curriculum", "seed", "update", "target",
               "started", "finished", "train_s", "cost_train_h", "cost_eval_h", "git_commit", "notes", "net", "recipe")
NOT_RECIPE = ("name", "notes", "control")          # spec keys that do not change what is trained
CKPT_RE = re.compile(r"_u(\d+)\.(pt|json|train_state)$")


def where(root=None):
    """{db, exp, logs, ckpt}: the files of this machine (or of a test's temporary root)."""
    if root is None:
        return {"db": lab_db(), "exp": exp_dir(), "logs": LOGS, "ckpt": CKPT}
    return {"db": lab_db(root), "exp": exp_dir(root), "logs": os.path.join(root, "logs"), "ckpt": os.path.join(root, "out_5v5", "ckpt")}


def connect(path=None, readonly=False):
    path = path or lab_db()
    if readonly:
        conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=60)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA query_only=1")
        return conn
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fresh = not os.path.exists(path) or os.path.getsize(path) == 0
    conn = sqlite3.connect(path, timeout=60, isolation_level=None)       # transactions are explicit (BEGIN IMMEDIATE per file)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=60000")
    key = os.path.abspath(path)
    if fresh or key not in _ready:
        conn.executescript(SCHEMA)
        conn.execute("INSERT OR IGNORE INTO meta VALUES ('created', ?)", (time.strftime("%Y-%m-%dT%H:%M:%S"),))
        _ready.add(key)
    return conn


# ---------------------------------------------------------------- reading files
def _num(v):
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return float(v)
    return None


def _source(conn, path):
    conn.execute("INSERT OR IGNORE INTO sources (path) VALUES (?)", (path,))
    return conn.execute("SELECT * FROM sources WHERE path = ?", (path,)).fetchone()


def _append(conn, path, handle, tables):
    """Reads the lines of `path` added since the last sync and gives each parsed one to handle(conn, src, obj). A file that shrank
    or was replaced (another inode) is read again from the start, its earlier rows (src) removed from `tables` first. Returns
    the number of lines read."""
    try:
        st = os.stat(path)
    except OSError:
        return 0
    conn.execute("BEGIN IMMEDIATE")
    try:
        s = _source(conn, path)
        offset = s["offset"]
        if s["ino"] != st.st_ino or st.st_size < offset:
            for t in tables:
                conn.execute("DELETE FROM %s WHERE src = ?" % t, (s["id"],))
            offset = 0
        n = 0
        if st.st_size > offset:
            with open(path, "rb") as f:
                f.seek(offset)
                data = f.read(st.st_size - offset)
            end = data.rfind(b"\n") + 1                 # a line still being written waits for the next sync
            for line in data[:end].splitlines():
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                handle(conn, s["id"], obj)
                n += 1
            offset += end
        conn.execute("UPDATE sources SET offset = ?, size = ?, ino = ?, mtime_ns = ? WHERE id = ?",
                     (offset, st.st_size, st.st_ino, st.st_mtime_ns, s["id"]))
        conn.execute("COMMIT")
        return n
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def recipe(spec):
    """(hash, json) of what a spec trains, without its name, notes, control and seed: runs of one recipe differ only by seed."""
    spec = dict(spec or {})
    for k in NOT_RECIPE:
        spec.pop(k, None)
    args = dict(spec.get("args") or {})
    args.pop("seed", None)
    spec["args"] = args
    spec.pop("seed", None)
    j = json.dumps(spec, sort_keys=True)
    return hashlib.sha1(j.encode()).hexdigest()[:10], j


def flat_params(st):
    """{key: value}: the spec's own settings (lr, updates, start, size ...), then the effective training arguments and rewards
    (what the run really used; a spec's "args" / "rewards" when the run never started)."""
    spec = st.get("spec") or {}
    out = {k: v for k, v in spec.items() if k not in ("name", "notes", "rewards", "args", "stages") and not isinstance(v, (dict, list))}
    out.update(st.get("effective_args") or spec.get("args") or {})
    out.update(st.get("effective_rewards") or spec.get("rewards") or {})
    if st.get("seed") is not None:
        out["seed"] = st["seed"]
    return out


def _sync_runs(conn, w):
    """status.json of every run: a changed file replaces its run's row and params; a run whose folder is gone is removed."""
    seen = set()
    conn.execute("BEGIN IMMEDIATE")
    try:
        have = {r["name"]: r["mtime_ns"] for r in conn.execute("SELECT name, mtime_ns FROM runs")}
        n = 0
        for p in sorted(glob.glob(os.path.join(w["exp"], "runs", "*", "status.json"))):
            name = os.path.basename(os.path.dirname(p))
            seen.add(name)
            try:
                mt = os.stat(p).st_mtime_ns
                if have.get(name) == mt:
                    continue
                with open(p) as f:
                    st = json.load(f)
            except (OSError, ValueError):
                continue
            spec = st.get("spec") or {}
            cost = st.get("cost_hours") or {}
            rh, rj = recipe(spec)
            row = {"name": name, "tag": st.get("tag") or "x_" + name, "state": st.get("state"), "stop_reason": st.get("stop_reason"),
                   "start": spec.get("start"), "control": spec.get("control"), "size": spec.get("size", 5), "stage": spec.get("stage"),
                   "curriculum": spec.get("curriculum"), "seed": st.get("seed", (spec.get("args") or {}).get("seed")),
                   "update": st.get("update"), "target": st.get("target_updates"), "started": st.get("started"),
                   "finished": st.get("finished"), "train_s": st.get("train_s"), "cost_train_h": cost.get("train"),
                   "cost_eval_h": cost.get("eval"), "git_commit": st.get("git_commit"), "notes": spec.get("notes"),
                   "net": (st.get("net") or {}).get("label"), "recipe": rh}
            row = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in row.items()}
            conn.execute('INSERT OR REPLACE INTO runs (%s, recipe_json, mtime_ns) VALUES (%s)'
                         % (", ".join('"%s"' % c for c in RUN_COLUMNS), ", ".join("?" * (len(RUN_COLUMNS) + 2))),
                         [row[c] for c in RUN_COLUMNS] + [rj, mt])
            conn.execute("DELETE FROM params WHERE run = ?", (name,))
            conn.executemany("INSERT INTO params VALUES (?, ?, ?, ?)",
                             [(name, k, _num(v), None if _num(v) is not None else (json.dumps(v) if isinstance(v, (dict, list)) else str(v)))
                              for k, v in flat_params(st).items()])
            n += 1
        for name in set(have) - seen:
            conn.execute("DELETE FROM runs WHERE name = ?", (name,))
            conn.execute("DELETE FROM params WHERE run = ?", (name,))
        conn.execute("COMMIT")
        return n
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def _metrics_handler(run, prefix, flatten=None):
    def handle(conn, src, obj):
        step = obj.get("upd")
        if step is None:
            return
        vals = flatten(obj) if flatten else obj
        t = obj.get("t") if isinstance(obj.get("t"), (int, float)) else None
        conn.executemany("INSERT OR REPLACE INTO metrics VALUES (?, ?, ?, ?, ?, ?)",
                         [(run, prefix + k, int(step), _num(v), t, src) for k, v in vals.items()
                          if k not in ("upd", "t", "clock") and _num(v) is not None])
    return handle


def _eval_handler(conn, src, r):
    a = (r.get("league") or {}).get("all") or {}
    rid = r.get("id") or "%s@u%s:%s:%s" % (r.get("run"), r.get("update"), r.get("kind"), r.get("time"))
    conn.execute("INSERT OR REPLACE INTO evaluations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (rid, r.get("run"), r.get("update"), r.get("kind"),
                  r.get("protocol") or ("full/g1/d90" if r.get("kind") == "full" else "fast/g2/d60"), r.get("time"),
                  a.get("pts"), a.get("se"), a.get("gf"), a.get("ga"), a.get("gd"), a.get("n"), r.get("checkpoint"),
                  json.dumps({k: v for k, v in r.items() if k != "matches"}), src))


def _matches_rows(run, update, t, ms, src):
    return [(run, update, i, t, m.get("opp"), m.get("opp_elo"), m.get("mates_elo"), m.get("gf"), m.get("ga"), m.get("side"),
             m.get("seed"), json.dumps(m.get("mates")) if m.get("mates") is not None else None,
             json.dumps(m.get("opps")) if m.get("opps") is not None else None, src) for i, m in enumerate(ms or [])]


def _put_matches(conn, run, update, t, ms, src):
    conn.execute('DELETE FROM estimate_matches WHERE run = ? AND "update" = ?', (run, update))
    conn.executemany("INSERT INTO estimate_matches VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", _matches_rows(run, update, t, ms, src))


def _estimate_handler(conn, src, e):
    run, upd = e.get("run"), e.get("update")
    if run is None or upd is None:
        return
    conn.execute("INSERT OR REPLACE INTO estimates VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                 (run, upd, e.get("tag"), e.get("size", 5), e.get("t"), e.get("protocol"), e.get("elo"), e.get("se"), e.get("lo"),
                  e.get("hi"), e.get("gf"), e.get("ga"), e.get("games"), e.get("w"), e.get("d"), e.get("l"), e.get("seconds"),
                  json.dumps({k: v for k, v in e.items() if k != "matches"}), src))
    if "matches" in e:                                   # a line from before estimate_matches.jsonl: its matches are inline
        _put_matches(conn, run, upd, e.get("t"), e["matches"], src)


def _matches_handler(conn, src, x):
    if x.get("run") is not None and x.get("update") is not None:
        _put_matches(conn, x["run"], x["update"], x.get("t"), x.get("matches"), src)


def _sync_checkpoints(conn, w):
    """Every checkpoint file of every known run (out_5v5/ckpt/<tag>_u<N>.* and <tag>_best.*): present ones kept = 1, ones that
    are gone kept = 0 (pruned_at stays as `prune` wrote it, or empty: removed by hand)."""
    tags = {r["tag"]: r["name"] for r in conn.execute("SELECT name, tag FROM runs")}
    conn.execute("BEGIN IMMEDIATE")
    try:
        present = set()
        try:
            files = os.listdir(w["ckpt"])
        except OSError:
            files = []
        for b in files:
            m = CKPT_RE.search(b)
            if m:
                tag, upd, ext = b[:m.start()], int(m.group(1)), m.group(2)
            elif "_best." in b:
                tag, upd, ext = b[:b.rindex("_best.")], None, b.rsplit(".", 1)[1]
            else:
                continue
            run = tags.get(tag)
            if run is None:
                continue
            f = os.path.join(w["ckpt"], b)
            if True:
                try:
                    st = os.stat(f)
                except OSError:
                    continue
                present.add(f)
                conn.execute('INSERT INTO checkpoints (path, run, tag, "update", ext, bytes, mtime, kept) VALUES (?, ?, ?, ?, ?, ?, ?, 1) '
                             'ON CONFLICT(path) DO UPDATE SET bytes = excluded.bytes, mtime = excluded.mtime, kept = 1, pruned_at = NULL',
                             (f, run, tag, upd, ext, st.st_size, st.st_mtime))
        gone = [r["path"] for r in conn.execute("SELECT path FROM checkpoints WHERE kept = 1") if r["path"] not in present]
        conn.executemany("UPDATE checkpoints SET kept = 0 WHERE path = ?", [(p,) for p in gone])
        conn.execute("COMMIT")
        return len(present)
    except BaseException:
        conn.execute("ROLLBACK")
        raise


def sync(root=None, conn=None, checkpoints=True):
    """Reads what changed since the last sync into the database. {runs, evaluations, estimates, estimate_matches, metrics,
    checkpoints, seconds}."""
    t0 = time.time()
    w = where(root)
    own = conn is None
    conn = conn or connect(w["db"])
    try:
        out = {"runs": _sync_runs(conn, w)}
        out["evaluations"] = _append(conn, os.path.join(w["exp"], "results.jsonl"), _eval_handler, ("evaluations",))
        out["estimates"] = _append(conn, os.path.join(w["exp"], "elo_estimates.jsonl"), _estimate_handler, ("estimates", "estimate_matches"))
        out["estimate_matches"] = _append(conn, os.path.join(w["exp"], "estimate_matches.jsonl"), _matches_handler, ("estimate_matches",))
        m = 0
        for r in list(conn.execute("SELECT name, tag FROM runs")):
            for suffix, prefix, flat in (("_train.jsonl", "train.", None), ("_ppo.jsonl", "ppo.", None),
                                         ("_terms.jsonl", "terms.", lambda o: {**(o.get("terms") or {}), "upd": o.get("upd")})):
                m += _append(conn, os.path.join(w["logs"], r["tag"] + suffix), _metrics_handler(r["name"], prefix, flat), ("metrics",))
        out["metrics"] = m
        if checkpoints:
            out["checkpoints"] = _sync_checkpoints(conn, w)
        out["seconds"] = round(time.time() - t0, 2)
        return out
    finally:
        if own:
            conn.close()


def rebuild(root=None):
    """Starts the database over from the files."""
    w = where(root)
    for suffix in ("", "-wal", "-shm"):
        try:
            os.remove(w["db"] + suffix)
        except OSError:
            pass
    return sync(root)


def status(root=None):
    w = where(root)
    if not os.path.exists(w["db"]):
        return {"db": w["db"], "exists": False, "hint": "python3 lab/lab.py db sync"}
    conn = connect(w["db"], readonly=True)
    try:
        counts = {t: conn.execute("SELECT COUNT(*) FROM %s" % t).fetchone()[0]
                  for t in ("runs", "params", "metrics", "evaluations", "estimates", "estimate_matches", "checkpoints")}
        kept = conn.execute("SELECT COALESCE(SUM(bytes), 0) FROM checkpoints WHERE kept = 1").fetchone()[0]
        return {"db": w["db"], "exists": True, "bytes": os.path.getsize(w["db"]), "rows": counts,
                "checkpoint_bytes_kept": kept, "last_read": max((r[0] for r in conn.execute("SELECT mtime_ns FROM sources")), default=0) / 1e9}
    finally:
        conn.close()


# ---------------------------------------------------------------- reading the database
def param_keys(conn):
    return [r[0] for r in conn.execute("SELECT DISTINCT key FROM params ORDER BY key")]


def make_view(conn):
    """TEMP VIEW run_view: every runs column plus one column per params key (its number, else its text)."""
    cols = ", ".join("MAX(CASE WHEN p.key = %s THEN COALESCE(p.num, p.txt) END) AS \"%s\"" % (_lit(k), k.replace('"', ""))
                     for k in param_keys(conn) if k not in RUN_COLUMNS)
    conn.execute("DROP VIEW IF EXISTS temp.run_view")
    conn.execute("CREATE TEMP VIEW run_view AS SELECT r.*%s FROM runs r LEFT JOIN params p ON p.run = r.name GROUP BY r.name"
                 % (", " + cols if cols else ""))


def _lit(s):
    return "'" + str(s).replace("'", "''") + "'"


def query(sql, args=(), root=None, limit=2000):
    """Rows of a read-only SQL query (SELECT / WITH; run_view is there to use) as dicts, at most `limit`."""
    if not re.match(r"^\s*(select|with)\b", sql, re.I):
        raise ValueError("only SELECT or WITH queries")
    path = where(root)["db"]
    if not os.path.exists(path):
        raise FileNotFoundError("no tracking database yet: python3 lab/lab.py db sync")
    conn = sqlite3.connect("file:%s?mode=ro" % path, uri=True, timeout=60)
    conn.row_factory = sqlite3.Row
    try:
        make_view(conn)                                  # a TEMP view: allowed on a read-only database
        conn.execute("PRAGMA query_only=1")
        cur = conn.execute(sql, args)
        return [dict(r) for r in cur.fetchmany(limit)]
    finally:
        conn.close()


def run_names(where_sql=None, root=None):
    """The names of the runs whose run_view row matches the SQL condition (every run without one), in start order."""
    sql = "SELECT name FROM run_view" + (" WHERE " + where_sql if where_sql else "") + " ORDER BY started, name"
    return [r["name"] for r in query(sql, root=root, limit=100000)]


def run_extra(names, root=None):
    """{name: {recipe, recipe_json, seed, params}} of these runs."""
    if not names:
        return {}
    q = ",".join("?" * len(names))
    rows = query("SELECT name, recipe, recipe_json, seed FROM runs WHERE name IN (%s)" % q, list(names), root=root, limit=100000)
    ps = query("SELECT run, key, COALESCE(num, txt) AS v FROM params WHERE run IN (%s)" % q, list(names), root=root, limit=10 ** 7)
    out = {r["name"]: {**r, "params": {}} for r in rows}
    for p in ps:
        if p["run"] in out:
            out[p["run"]]["params"][p["key"]] = p["v"]
    return out


def estimate_matches(run, root=None):
    """{update: [match]} of a run's estimates from the database (after reading what was added), or None without a database."""
    w = where(root)
    if not os.path.exists(w["db"]):
        return None
    conn = connect(w["db"])
    try:
        _append(conn, os.path.join(w["exp"], "elo_estimates.jsonl"), _estimate_handler, ("estimates", "estimate_matches"))
        _append(conn, os.path.join(w["exp"], "estimate_matches.jsonl"), _matches_handler, ("estimate_matches",))
        out = {}
        for r in conn.execute('SELECT * FROM estimate_matches WHERE run = ? ORDER BY "update", i', (run,)):
            m = {"opp": r["opp"], "opp_elo": r["opp_elo"], "mates_elo": r["mates_elo"], "gf": r["gf"], "ga": r["ga"], "side": r["side"],
                 "seed": r["seed"]}
            if r["mates"] is not None:
                m["mates"] = json.loads(r["mates"])
            if r["opps"] is not None:
                m["opps"] = json.loads(r["opps"])
            out.setdefault(r["update"], []).append(m)
        return out
    finally:
        conn.close()


def mark_pruned(paths, root=None):
    """Records that these checkpoint files were removed on purpose (lab.py ckpt prune)."""
    if not paths:
        return
    conn = connect(where(root)["db"])
    try:
        now = time.strftime("%Y-%m-%dT%H:%M:%S")
        conn.execute("BEGIN IMMEDIATE")
        conn.executemany("UPDATE checkpoints SET kept = 0, pruned_at = ? WHERE path = ?", [(now, p) for p in paths])
        conn.execute("COMMIT")
    finally:
        conn.close()
