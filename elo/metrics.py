"""How every rated player plays: the match metrics (soccer/metrics, docs/match_metrics.md) of its pickups, per 90 s of play.

Every pickup the ratings play is traced while it is played (elo/play.py) and what each player did is stored next to the result
(table pmetrics, elo/db.py). `backfill` replays older pickups from their seed to fill players that have few rows. A row counts
while it was computed with the current METRICS_VERSION and the player's brain is unchanged (its sha, elo/roster.py brain_sha), like a result counts for
the ratings; the sides are random, so a profile averages over many teammates and opponents.

  profiles(size)        {player entry id: profile} of every player of a size with traced matches, and the size's reference
  profile(size, eid)    one player's profile with its percentile among the size's players
  backfill(size, per_player)   python3 -m elo metrics: replays until every player has per_player traced matches

A profile: {"id", "name", "matches", "minutes", "m": {key: {"v": per 90 s, "ci": 95% half-width}}, "pct": {key: 0..100},
"style": {"tags", "like", "text", "enough"}}. Rates are sums over the matches divided by the play time (ratio estimator, interval
over matches); ratios (pass completion, where it stands, what it calls ...) are the sums' ratio. The style (soccer/metrics/style.py:
tags with their evidence, the players it plays like, a generated sentence) comes from the same profiles, for every kind of player
alike."""
import math
import os
import threading
import time

from soccer.metrics.style import RATIOS          # derived: key -> (numerator, denominator parts, scale): one source with style.py
from . import ENGINE, SIZES, db, roster

PER90 = 90.0 * 60.0               # ticks in 90 s
MIN_MATCHES = 30                  # a player is in the reference set of its size (and shown) from this many traced matches

# key, label, group, better ("higher" | "lower" | "" = style, no direction), decimals
METRICS = [
    ("goals", "Goals", "Attack", "higher", 2), ("xg", "xG", "Attack", "higher", 2), ("shots", "Shots", "Attack", "higher", 1),
    ("shots_on_target", "On target", "Attack", "higher", 1), ("on_target_pct", "On target %", "Attack", "higher", 0),
    ("goals_minus_xg", "Goals − xG", "Attack", "higher", 2), ("big_chances", "Big chances", "Attack", "higher", 2),
    ("box_touches", "Box touches", "Attack", "", 1),
    ("assists", "Assists", "Creating", "higher", 2), ("xa", "xA", "Creating", "higher", 2), ("key_passes", "Key passes", "Creating", "higher", 2),
    ("progressive_passes", "Progressive passes", "Creating", "higher", 1),
    ("passes_ok", "Passes", "Passing", "higher", 1), ("passes_failed", "Passes lost", "Passing", "lower", 1),
    ("pass_pct", "Pass completion %", "Passing", "higher", 0), ("pass_len", "Pass length (px)", "Passing", "", 0),
    ("combos", "Combinations", "Passing", "", 1),
    ("take_ons_won", "Take-ons won", "Dribbling", "higher", 2), ("take_ons_failed", "Take-ons lost", "Dribbling", "lower", 2),
    ("take_on_pct", "Take-on success %", "Dribbling", "higher", 0), ("progressive_carries", "Progressive carries", "Dribbling", "higher", 1),
    ("knock_ons", "Knock-ons", "Dribbling", "", 1), ("dispossessed", "Dispossessed", "Dribbling", "lower", 1),
    ("interceptions", "Interceptions", "Defending", "higher", 2), ("recoveries", "Recoveries", "Defending", "higher", 1),
    ("blocks", "Blocks", "Defending", "higher", 2), ("clearances", "Clearances", "Defending", "", 1),
    ("saves", "Saves", "Keeping", "higher", 2), ("goals_prevented", "Goals prevented", "Keeping", "higher", 2),
    ("touches", "Touches", "Work", "", 0), ("distance", "Distance (px)", "Work", "", 0), ("loose_kicks", "Loose kicks", "Work", "lower", 1),
    ("own_goals", "Own goals", "Work", "lower", 2),
    ("depth", "Depth (−1 own goal … +1 theirs)", "Position", "", 2), ("width", "Width (0 middle … 1 touchline)", "Position", "", 2),
    ("ball_dist_in", "To the ball, our ball (px)", "Position", "", 0), ("ball_dist_out", "To the ball, their ball (px)", "Position", "", 0),
    ("deepest_pct", "Deepest of its side %", "Position", "", 0), ("highest_pct", "Most advanced of its side %", "Position", "", 0),
    ("mate_dist", "To the nearest teammate (px)", "Position", "", 0),
    ("calls", "Calls", "Talk", "", 1), ("call_ball_pct", "Calling ball %", "Talk", "", 0), ("call_open_pct", "Calling open %", "Talk", "", 0),
    ("call_run_pct", "Calling run %", "Talk", "", 0), ("call_cover_pct", "Calling cover %", "Talk", "", 0),
]
DIFFS = {"goals_minus_xg": ("goals", "xg")}

_lock = threading.Lock()
_cache = {}                       # (db path, size) -> (pmetrics version, roster, result)


def _version():
    from soccer.metrics.defs import METRICS_VERSION
    return METRICS_VERSION


def _sums(conn, size, version):
    """{(player, sha): {"n", "t", "tt", col: (sum, sum of squares, sum of x * t)}} of one size and metrics version."""
    cols = db.metric_columns()
    agg = ", ".join("SUM(%s), SUM(%s * %s), SUM(%s * play_ticks)" % (c, c, c, c) for c in cols)
    out = {}
    for r in conn.execute("SELECT player, sha, COUNT(*), SUM(play_ticks), SUM(play_ticks * play_ticks), " + agg +
                          " FROM pmetrics WHERE size = ? AND version = ? GROUP BY player, sha", (size, version)):
        r = tuple(r)
        d = {"n": r[2], "t": float(r[3] or 0), "tt": float(r[4] or 0)}
        for j, c in enumerate(cols):
            d[c] = tuple(float(x or 0) for x in r[5 + 3 * j:8 + 3 * j])
        out[(r[0], r[1])] = d
    return out


def _rate(d, c):
    """Per 90 s and the 95% half-width (ratio estimator over matches)."""
    sx, sxx, sxt = d[c]
    t = max(d["t"], 1.0)
    r = sx / t
    var = max(0.0, sxx - 2 * r * sxt + r * r * d["tt"])
    return r * PER90, 1.96 * math.sqrt(var) / t * PER90


def _profile(e, d):
    from soccer.metrics.analyze import COUNTS, SUMS
    m = {}
    for c in COUNTS + SUMS:                                   # rates per 90 s (the POS sums only enter as RATIOS)
        v, ci = _rate(d, c)
        m[c] = {"v": round(v, 4), "ci": round(ci, 4)}
    for k, (num, den, scale) in RATIOS.items():
        bottom = sum(d[x][0] for x in den)
        m[k] = {"v": round(d[num][0] / bottom * scale, 3) if bottom else None, "n": int(bottom)}
    for k, (a, b) in DIFFS.items():
        va, ca = _rate(d, a)
        vb, _ = _rate(d, b)
        m[k] = {"v": round(va - vb, 4), "ci": round(ca, 4)}
    return {"id": e.id, "name": e.name, "kind": e.sub, "matches": d["n"], "minutes": round(d["t"] / 3600.0, 1), "m": m}


def profiles(size, conn=None, ros=None):
    """{"size", "version", "players": {entry id: profile with "pct"}, "ref": {key: {"med", "q1", "q3", "n", "values"}}}: every
    player of the size with traced matches of its current file; the reference (percentiles) is the players with at least
    MIN_MATCHES of them. Cached until a row is added or a file changes."""
    own = conn is None
    conn = conn or db.connect()
    try:
        ros = ros or roster.get()
        version = _version()
        key = (conn.execute("PRAGMA database_list").fetchone()[2], size)
        ver = conn.execute("SELECT COALESCE(MAX(rowid), 0), COUNT(*) FROM pmetrics WHERE size = ?", (size,)).fetchone()
        ver = tuple(ver) + (version,)
        with _lock:
            hit = _cache.get(key)
            if hit and hit[0] == ver and hit[1] is ros:
                return hit[2]
        sums = _sums(conn, size, version)
        players = {}
        for eid, e in ros.players_at(size).items():
            d = sums.get((e.pid, e.sha))
            if d and d["n"]:
                players[eid] = _profile(e, d)
        ref = {}
        refs = [p for p in players.values() if p["matches"] >= MIN_MATCHES]
        for k, *_ in METRICS:
            vals = sorted(p["m"][k]["v"] for p in refs if p["m"].get(k, {}).get("v") is not None)
            if not vals:
                continue
            q = lambda f: vals[min(len(vals) - 1, int(f * (len(vals) - 1) + 0.5))]  # noqa: E731
            ref[k] = {"med": q(0.5), "q1": q(0.25), "q3": q(0.75), "n": len(vals), "values": [round(v, 3) for v in vals]}
        for p in players.values():
            p["pct"] = {}
            for k in ref:
                v = p["m"].get(k, {}).get("v")
                if v is not None:
                    vals = ref[k]["values"]
                    below = sum(1 for x in vals if x < v) + 0.5 * sum(1 for x in vals if x == v)
                    p["pct"][k] = round(100.0 * below / len(vals))
        from soccer.metrics import style
        for eid, st in style.annotate(players, MIN_MATCHES).items():
            players[eid]["style"] = st
        out = {"size": size, "version": version, "min_matches": MIN_MATCHES, "players": players, "ref": ref,
               "metrics": [{"key": k, "label": lb, "group": g, "better": b, "dec": dec} for k, lb, g, b, dec in METRICS]}
        with _lock:
            _cache[key] = (ver, ros, out)
        return out
    finally:
        if own:
            conn.close()


def profile(size, eid, conn=None, ros=None):
    """One player's profile (None without traced matches) with the size's reference."""
    p = profiles(size, conn, ros)
    me = p["players"].get(eid)
    if me is None:
        return None
    return {**me, "size": size, "version": p["version"], "min_matches": p["min_matches"], "ref": p["ref"], "metrics": p["metrics"]}


def card(size, eid, conn=None, ros=None, values=False):
    """One player's profile as a list a page or the CLI shows directly: {"id", "name", "size", "version", "matches", "minutes",
    "shown" (enough matches for its percentiles to mean something), "metrics": [{key, label, group, better, dec, v, ci, n, pct,
    med, q1, q3[, values: the size's players, for a density strip]}]} (None without traced matches)."""
    p = profile(size, eid, conn, ros)
    if p is None:
        return None
    rows = []
    for m in p["metrics"]:
        k = m["key"]
        mine, ref = p["m"].get(k, {}), p["ref"].get(k, {})
        row = {**m, "v": mine.get("v"), "ci": mine.get("ci"), "n": mine.get("n"), "pct": p["pct"].get(k),
               "med": ref.get("med"), "q1": ref.get("q1"), "q3": ref.get("q3")}
        if values:
            row["values"] = ref.get("values", [])
        rows.append(row)
    return {"id": p["id"], "name": p["name"], "kind": p["kind"], "size": size, "version": p["version"], "matches": p["matches"],
            "minutes": p["minutes"], "shown": p["matches"] >= p["min_matches"], "min_matches": p["min_matches"], "metrics": rows,
            "style": p.get("style")}


def styles(size, conn=None, ros=None):
    """{player entry id: style} of every profiled player of a size (soccer/metrics/style.py; "enough" False below MIN_MATCHES)."""
    return {eid: p.get("style") for eid, p in profiles(size, conn, ros)["players"].items()}


def main_size(ros, eid):
    """The size a player is profiled at by default: 5 if it plays 5v5, else its largest."""
    e = ros.entries.get(eid)
    sizes = e.sizes() if e else []
    return 5 if 5 in sizes else (max(sizes) if sizes else 5)


# ---------------------------------------------------------------- backfill


def backfill(size=None, per_player=150, workers=3, max_load=None, minutes=None, batch=60, log=print, conn=None):
    """Replays stored pickups (newest first) until every player of the size(s) has `per_player` traced matches of its current
    file and the current METRICS_VERSION. Only rows whose players' files are unchanged are replayed (the replay must give the
    stored score, else nothing is stored). Waits while background rounds are off (local/refine_off) or the machine is busy."""
    import multiprocessing as mp
    from . import api, play
    own = conn is None
    conn = conn or db.connect()
    version = _version()
    cores = os.cpu_count() or 2
    max_load = max_load if max_load is not None else max(2.0, cores * 0.7)
    t0 = time.time()
    done = bad = 0
    pool = mp.get_context("spawn").Pool(workers, initializer=play._nice) if workers > 1 else None
    try:
        for s in ([size] if size else SIZES):
            ros = roster.get()
            cur = {e.pid: e.sha for e in ros.players_at(s).values()}
            have = {}
            for r in conn.execute("SELECT player, sha, COUNT(*) FROM pmetrics WHERE size = ? AND version = ? GROUP BY player, sha",
                                  (s, version)):
                if cur.get(r[0]) == r[1]:
                    have[r[0]] = r[2]
            need = {p: per_player - have.get(p, 0) for p in cur if have.get(p, 0) < per_player}
            if not need:
                log("%dv%d: every player has %d traced matches" % (s, s, per_player))
                continue
            traced = {r[0] for r in conn.execute("SELECT DISTINCT pickup FROM pmetrics WHERE size = ? AND version = ?", (s, version))}
            todo = []
            for r in conn.execute("SELECT * FROM pickups WHERE size = ? AND engine = ? AND stalled = 0 ORDER BY id DESC", (s, ENGINE)):
                if r["id"] in traced:
                    continue
                ids = r["a"].split(",") + r["b"].split(",")
                shas = r["a_sha"].split(",") + r["b_sha"].split(",")
                if any(cur.get(i) != h for i, h in zip(ids, shas)) or not any(need.get(i, 0) > 0 for i in ids):
                    continue
                todo.append(dict(r))
                for i in ids:
                    if i in need:
                        need[i] -= 1
                if all(v <= 0 for v in need.values()):
                    break
            short = sum(1 for v in need.values() if v > 0)
            log("%dv%d: %d pickups to replay (%d players still short after them: not enough stored matches)" % (s, s, len(todo), short))
            for b0 in range(0, len(todo), batch):
                while api.rounds_off() or os.getloadavg()[0] > max_load:
                    if minutes and time.time() - t0 > minutes * 60:
                        break
                    time.sleep(30)
                if minutes and time.time() - t0 > minutes * 60:
                    log("time is up")
                    return {"replayed": done, "mismatch": bad, "seconds": round(time.time() - t0)}
                part = todo[b0:b0 + batch]
                res = pool.map(play.replay_pickup, part) if pool else [play.replay_pickup(r) for r in part]
                with conn:
                    for r, out in zip(part, res):
                        if out["ok"] and out["metrics"]:
                            db.add_metrics(conn, r["id"], r, out["metrics"])
                            done += 1
                        else:
                            bad += 1
                log("%dv%d: %d / %d replayed (%d did not give the stored score), %.0f s" % (s, s, min(b0 + batch, len(todo)), len(todo),
                                                                                           bad, time.time() - t0))
        return {"replayed": done, "mismatch": bad, "seconds": round(time.time() - t0)}
    finally:
        if pool:
            pool.close()
            pool.join()
        if own:
            conn.close()


def status(conn=None):
    """Traced matches per size of the current version: {size: {"rows", "pickups", "players", "placed_players"}}."""
    own = conn is None
    conn = conn or db.connect()
    try:
        version = _version()
        out = {}
        for s in SIZES:
            r = conn.execute("SELECT COUNT(*), COUNT(DISTINCT pickup), COUNT(DISTINCT player) FROM pmetrics WHERE size = ? AND version = ?",
                             (s, version)).fetchone()
            p = profiles(s, conn)
            out[s] = {"rows": r[0], "pickups": r[1], "players": len(p["players"]),
                      "shown": sum(1 for x in p["players"].values() if x["matches"] >= MIN_MATCHES)}
        return {"version": version, "sizes": out}
    finally:
        if own:
            conn.close()

