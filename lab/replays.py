"""The Lab's Replays page and the match card on Now: rated matches of this machine (local/elo.db) to watch again. The database keeps
the seed, the sides and the file versions of every rated match, not its frames: a match is played again from its seed (elo/play.py
stored_match) and must end with the stored score, else it is refused, so what the page shows is the match that counted.

  players()                               who can be watched: every rated player, with the run it was made from
  matches(player, size, kind, result, page)   its matches that still count, newest first (kind "squad": copies of it against another
                                          squad, its squad Elo; "pickup": mixed sides near its level, its single Elo)
  match(kind, id, player)                 one match as JSON bytes: the Game's stream format (lab/moments.py game_clip, 30 frames/s),
                                          with the grade of every player action by action (soccer/metrics/timeline.py)
  who(ids, size)                          who plays: kind, run, role, Elos and usual grade today (apart from the match: the ratings can
                                          take a while on a server that has just started, the match does not wait for them)

Listed are only the matches that can be played again: the current engine, not stalled, every player's files unchanged. A match is
played in a niced process of its own, never in the web server (a Game match someone is playing there must not stutter); the last
CACHE matches are kept in memory. Nothing is written anywhere."""
import collections
import json
import sqlite3
import threading

KINDS = {"squad": "results", "pickup": "pickups"}
PAGE = 50                        # matches per page of the list
CACHE = 20                       # finished replays kept in memory (~1.5 MB each at 5v5)
_cache = collections.OrderedDict()   # (kind, id) -> the worker's answer
_lock = threading.Lock()         # one replay at a time: the Now card and the page never start two workers together


class ReplayError(Exception):
    """A match that cannot be shown; the message is for the page."""


def _connect():
    """The ratings read-only (this module never writes; a missing database is an error for the page, not a new empty file)."""
    from elo import db
    try:
        conn = sqlite3.connect("file:%s?mode=ro" % db.default_path(), uri=True, timeout=10)
        conn.execute("SELECT 1 FROM results LIMIT 1")
    except sqlite3.Error as e:
        raise ReplayError("no ratings on this machine yet (python3 -m elo init): %s" % e)
    conn.row_factory = sqlite3.Row
    return conn


def _pid(player):
    return player.split(":", 1)[-1]


def _ids(row, kind):
    """The player ids of the two sides of a row: ([a's], [b's])."""
    return tuple([_pid(row[s])] if kind == "squad" else row[s].split(",") for s in "ab")


def _current(row, kind, ros):
    """Whether every player (or squad) of a row still has the files the match was played with."""
    for side in "ab":
        ids, shas = (([row[side]], [row[side + "_sha"]]) if kind == "squad"
                     else (["player:" + i for i in row[side].split(",")], row[side + "_sha"].split(",")))
        if any(i not in ros.entries or ros.entries[i].sha != h for i, h in zip(ids, shas)):
            return False
    return True


def players():
    from elo import roster
    ros = roster.get()
    run_of = {eid: run for run, eid in ros.by_run.items()}
    return {"players": sorted(({"id": e.pid, "name": e.name, "run": run_of.get(i), "sizes": e.sizes()}
                               for i, e in ros.entries.items() if e.unit and e.sizes()), key=lambda p: (p["run"] is None, p["name"]))}


def matches(player, size=5, kind="squad", result="all", page=0):
    """One page of a player's matches, the score from its side: {"rows": [{id, t, opp, mates, gf, ga, res}], "counts", "total"}."""
    from elo import DRAW, ENGINE, roster
    if kind not in KINDS:
        raise ReplayError("unknown kind of match: %s" % kind)
    ros, pid = roster.get(), _pid(player)
    e = ros.entries.get("player:" + pid)
    if e is None:
        raise ReplayError("unknown player: %s" % pid)
    conn = _connect()
    try:
        if kind == "squad":
            sid = "squad:" + pid
            rows = conn.execute("SELECT * FROM results WHERE size = ? AND engine = ? AND stalled = 0 AND (a = ? OR b = ?) ORDER BY id DESC",
                                (size, ENGINE, sid, sid)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM pickups WHERE size = ? AND engine = ? AND draw = ? AND stalled = 0 "
                                "AND instr(',' || a || ',' || b || ',', ?) > 0 ORDER BY id DESC", (size, ENGINE, DRAW, "," + pid + ",")).fetchall()
    finally:
        conn.close()
    out, counts = [], {"all": 0, "w": 0, "d": 0, "l": 0}
    for r in rows:
        if not _current(r, kind, ros):
            continue
        a, b = _ids(r, kind)
        mine, other, gf, ga = (a, b, r["ga"], r["gb"]) if pid in a else (b, a, r["gb"], r["ga"])
        res = "w" if gf > ga else "l" if gf < ga else "d"
        counts["all"] += 1
        counts[res] += 1
        if result in ("all", res):
            out.append((r, mine, other, gf, ga, res))
    name = lambda i: ros.entries["player:" + i].name
    page = max(0, min(page, (len(out) - 1) // PAGE if out else 0))
    return {"player": {"id": pid, "name": e.name, "sizes": e.sizes()}, "size": size, "kind": kind, "result": result, "counts": counts,
            "total": len(out), "page": page, "per_page": PAGE,
            "rows": [{"id": r["id"], "t": r["t"], "opp": [name(i) for i in other], "mates": [name(i) for i in mine if i != pid],
                      "gf": gf, "ga": ga, "res": res} for r, mine, other, gf, ga, res in out[page * PAGE:(page + 1) * PAGE]]}


def _play(job):
    """Worker: one stored row played again with a Tracer -> {"ok", "meta", "frames" (JSON text), "goals": [{i, team, k, own}],
    "steps" (per seat, the grade action by action: [{i (frame), w (what), d (change), g (grade after it), p (points per part)}])}."""
    import bisect
    row, table = job
    from elo import MAX_TICKS
    from elo.play import stored_match
    from soccer.core.public import ENDED, INTENTS
    from soccer.metrics.analyze import detail
    from soccer.metrics.timeline import timeline
    from soccer.metrics.trace import Tracer
    from lab.moments import game_clip
    m, want = stored_match(row, table)
    tr = Tracer(m)
    while m.state != ENDED and m.tick < MAX_TICKS:
        tr.step()
    if m.state != ENDED or list(m.scores) != want:
        return {"ok": False, "score": list(m.scores), "want": want}
    t = tr.finish()
    n = len(t.tick)
    rows = sorted({*range(0, n, 2), n - 1})                       # 30 frames a second, and always the last one (full time)
    clip = game_clip(t, rows)
    clip["meta"]["intents"] = list(INTENTS)                      # what the players call to each other (the page's Calls switch)
    for f, i in zip(clip["frames"], rows):
        f["c"] = t.calls[i].tolist()
    done = detail(t)
    by_tick = {e["tick"]: e for e in done.result["events"] if e["kind"] in ("goal", "own_goal")}
    at = [f["t"] for f in clip["frames"]]
    frame = lambda tick: min(bisect.bisect_left(at, tick), len(at) - 1)                     # the first frame that shows a tick
    goals = []
    for g in t.meta["goals"]:
        e = by_tick.get(g["tick"]) or min(by_tick.values(), key=lambda e: abs(e["tick"] - g["tick"]), default=None)
        if e is not None and abs(e["tick"] - g["tick"]) > 60:
            e = None
        goals.append({"i": frame(g["tick"]), "team": int(g["team"]), "k": int(e["k"]) if e else -1, "own": bool(e and e["kind"] == "own_goal")})
    steps = [[{"i": frame(s["tick"]), "w": s["what"], "d": round(s["d"], 4), "g": round(s["g"], 4), "p": [round(x, 3) for x in s["parts"]]}
              for s in line] for line in timeline(done, row["size"])]
    return {"ok": True, "meta": clip["meta"], "frames": json.dumps(clip["frames"], separators=(",", ":")), "goals": goals, "steps": steps}


def _replay(kind, row):
    """The worker's answer for a row, from memory when it was played lately."""
    import multiprocessing as mp
    from elo.play import _nice
    key = (kind, row["id"])
    with _lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
        with mp.get_context("spawn").Pool(1, initializer=_nice) as pool:      # a fresh process: it always loads the current players
            out = pool.apply(_play, ((row, KINDS[kind]),))
        _cache[key] = out
        while len(_cache) > CACHE:
            _cache.popitem(last=False)
        return out


WHO = ("kind", "algorithm", "run", "position", "elo", "lo", "hi", "squad_elo", "grade", "grade_lo", "grade_hi")


def who(ids, size):
    """{"size", "players": {player id: {"name", ... WHO}}} with today's ratings, grade and role at this size (lab/ladder.py); unknown
    players are left out."""
    from lab import ladder
    _connect().close()                                                        # no ratings here: says so
    rows = ladder.rows_cached(size)
    out = {}
    for i in ids:
        r = rows.get("player:" + _pid(i))
        if r:
            out[_pid(i)] = {"name": r["name"], **{k: r.get(k) for k in WHO}}
    return {"size": size, "players": out}


def match(kind, mid, player=""):
    """One match for the page, as JSON bytes: {"kind", "id", "t", "size", "player", "me" (its team), "mine" (its seats), "score",
    "goals", "grades" ({"base", "good", "poor", "parts", "actions" (labels), "steps" (per seat, _play)}), "meta", "frames"}.
    `player` (default: the first of side a) is the one the page follows: its side is blue."""
    from elo import ENGINE, roster
    from soccer.metrics.grade import ACTIONS, BASE, GOOD, LABELS, PARTS, POOR
    if kind not in KINDS:
        raise ReplayError("unknown kind of match: %s" % kind)
    conn = _connect()
    try:
        r = conn.execute("SELECT * FROM %s WHERE id = ?" % KINDS[kind], (int(mid),)).fetchone()
    finally:
        conn.close()
    if r is None or kind == "squad" and not (r["a"].startswith("squad:") and r["b"].startswith("squad:")):
        raise ReplayError("there is no %s match %s" % (kind, mid))
    ros, row = roster.get(), dict(r)
    if row["engine"] != ENGINE or row["stalled"] or not _current(row, kind, ros):
        raise ReplayError("this match cannot be played again: the game or one of its players changed since")
    out = _replay(kind, row)
    if not out["ok"]:
        raise ReplayError("played again, this match ended %d–%d, not the stored %d–%d: not shown" % (*out["score"], *out["want"]))
    a, b = _ids(row, kind)
    pid = _pid(player) if player and _pid(player) in a + b else a[0]
    side_a = pid in a
    me = row["a_side"] if side_a else 1 - row["a_side"]                       # the team (0 attacks right) of the followed player
    names = {i: ros.entries["player:" + i].name for i in a + b}
    if kind == "squad":
        title = {me: names[pid], 1 - me: names[(b if side_a else a)[0]]}
    else:
        title = {me: "%s + %d" % (names[pid], row["size"] - 1) if row["size"] > 1 else names[pid],
                 1 - me: "Opponents" if row["size"] > 1 else names[(b if side_a else a)[0]]}
    blue, red = out["meta"]["teams"]
    looks = {me: blue, 1 - me: red}                                           # the followed side is always blue
    teams = [{**looks[t], "id": "t%d" % t, "name": title[t], "short": title[t][:3].upper()} for t in (0, 1)]
    seats = out["meta"]["players"]
    goals = [{**g, "scorer": "" if g["k"] < 0 else "No. %d" % seats[g["k"]]["number"] if kind == "squad" else seats[g["k"]]["name"]}
             for g in out["goals"]]
    gf, ga = (row["ga"], row["gb"]) if side_a else (row["gb"], row["ga"])
    head = {"kind": kind, "id": row["id"], "t": row["t"], "size": row["size"], "player": {"id": pid, "name": names[pid]}, "me": me,
            "mine": [p["uid"] for p in seats if p["player"] == pid and p["team"] == me], "score": [gf, ga], "goals": goals,
            "grades": {"base": BASE, "good": GOOD, "poor": POOR, "parts": [LABELS[p] for p in PARTS], "actions": ACTIONS, "steps": out["steps"]},
            "meta": {**out["meta"], "teams": teams}}
    return (json.dumps(head)[:-1] + ', "frames": ' + out["frames"] + "}").encode()
