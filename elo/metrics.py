"""How every rated player plays: the match metrics (soccer/metrics, docs/match_metrics.md) of its pickups, per 90 s of play.

Every pickup the ratings play is traced while it is played (elo/play.py) and what each player did is stored next to the result
(table pmetrics, elo/db.py). `backfill` replays older pickups from their seed to fill players that have few rows. A row counts
while it was computed with the current METRICS_VERSION and the player's brain is unchanged (its sha, elo/roster.py brain_sha), like a result counts for
the ratings; the sides are random, so a profile averages over many teammates and opponents.

  profiles(size)        {player entry id: profile} of every player of a size with traced matches, and the size's reference
  profile(size, eid)    one player's profile with its percentile among the size's players
  backfill(size, per_player)   python3 -m elo metrics: replays until every player has per_player traced matches (heat=True,
                        --heat: until it has that many position grids)
  heat(size, eid)       where a player stands: its position grids (table pheat) summed into one heatmap, its side attacking right
  outside_card(size, rows), heat_of(grids)   the same card and heatmap for someone outside the ratings, from analysed rows (the
                        person of the Game's Ranked page, web/backend/ranked.py you): percentiles against the size's players
  predicted(size)       the metric Elo: every player's Elo predicted from its profile (ridge fit per size, ± a bootstrap over its
                        own matches, the 3 metrics that push it most), with the fit's leave-one-out check; shown next to the Elo,
                        never instead of it (docs/match_metrics.md "Metric Elo")

A profile: {"id", "name", "matches", "minutes", "m": {key: {"v": per 90 s, "ci": 95% half-width}}, "pct": {key: 0..100},
"style": {"tags", "like", "text", "enough"}}. Rates are sums over the matches divided by the play time (ratio estimator, interval
over matches); ratios (pass completion, where it stands, what it calls ...) are the sums' ratio. The style (soccer/metrics/style.py:
tags with their evidence, the players it plays like, a generated sentence) comes from the same profiles, for every kind of player
alike."""
import json
import math
import os
import threading
import time

from soccer.metrics.style import RATIOS          # derived: key -> (numerator, denominator parts, scale): one source with style.py
from . import ENGINE, SIZES, db, roster, stale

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
    ("depth", "Depth", "Position", "", 2), ("width", "Width", "Position", "", 2),
    ("ball_dist_in", "To the ball, our ball (px)", "Position", "", 0), ("ball_dist_out", "To the ball, their ball (px)", "Position", "", 0),
    ("deepest_pct", "Deepest of its side %", "Position", "", 0), ("highest_pct", "Most advanced of its side %", "Position", "", 0),
    ("mate_dist", "To the nearest teammate (px)", "Position", "", 0),
    ("calls", "Calls", "Talk", "", 1), ("call_ball_pct", "Calling ball %", "Talk", "", 0), ("call_open_pct", "Calling open %", "Talk", "", 0),
    ("call_run_pct", "Calling run %", "Talk", "", 0), ("call_cover_pct", "Calling cover %", "Talk", "", 0),
]
DIFFS = {"goals_minus_xg": ("goals", "xg")}
# what a short label means, where it needs saying (a page shows it on hover)
HINTS = {"depth": "its average place along the pitch: −1 its own goal line … +1 the other",
         "width": "its average distance from the middle line: 0 the middle … 1 a touchline"}
# the ten numbers a player page leads with (the Game's player page and the Lab's Player tab), in this order
KEY_STATS = ("goals", "xg", "shots", "assists", "passes_ok", "pass_pct", "take_ons_won", "interceptions", "recoveries", "saves")
# what the denominator of a ratio counts ("62% of 55 shots"); the other ratios divide by time and show no count
RATIO_OF = {"on_target_pct": "shots", "pass_pct": "passes", "take_on_pct": "take-ons", "pass_len": "passes"}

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
        if hit and own and stale.ok():                      # a server: the last profiles now, the current ones in the background
            stale.refresh(("profiles", key), profiles, size)
            return hit[2]
        def compute():                                 # one thread computes it, the others asking for it wait (stale.once)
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
                p["pct"] = _pcts(p, ref)
            from soccer.metrics import style
            for eid, st in style.annotate(players, MIN_MATCHES).items():
                players[eid]["style"] = st
            out = {"size": size, "version": version, "min_matches": MIN_MATCHES, "players": players, "ref": ref,
                   "metrics": [{"key": k, "label": lb, "group": g, "better": b, "dec": dec} for k, lb, g, b, dec in METRICS]}
            with _lock:
                _cache[key] = (ver, ros, out)
            return out
        return stale.once(("profiles", key, ver, id(ros)), compute)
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
    "shown" (enough matches for its percentiles to mean something), "metrics": [{key, label, group, better, dec, v, ci, n (a
    ratio's denominator), of (what n counts), pct, dir_pct (the percentile turned so that higher is better: 100 - pct where
    lower is better), med, q1, q3[, values: the size's players, for a density strip]}], "key_stats" (KEY_STATS), "groups"
    ({group: mean dir_pct of its metrics with a better side})} (None without traced matches)."""
    p = profile(size, eid, conn, ros)
    if p is None:
        return None
    return _card(p, size, p["matches"] >= p["min_matches"], values)


def _pcts(p, ref):
    """{key: percentile 0..100} of a profile among the reference's values."""
    out = {}
    for k in ref:
        v = p["m"].get(k, {}).get("v")
        if v is not None:
            vals = ref[k]["values"]
            below = sum(1 for x in vals if x < v) + 0.5 * sum(1 for x in vals if x == v)
            out[k] = round(100.0 * below / len(vals))
    return out


def sums_of(rows):
    """The per-player sums `_sums` reads from pmetrics, from analysed rows instead: rows = [(play ticks, {column: value})] (one per
    match, soccer/metrics/analyze.py players)."""
    cols = db.metric_columns()
    d = {"n": 0, "t": 0.0, "tt": 0.0}
    acc = {c: [0.0, 0.0, 0.0] for c in cols}
    for t, r in rows:
        t = float(t or 0)
        d["n"] += 1
        d["t"] += t
        d["tt"] += t * t
        for c in cols:
            x = float(r.get(c) or 0)
            a = acc[c]
            a[0] += x
            a[1] += x * x
            a[2] += x * t
    d.update({c: tuple(a) for c, a in acc.items()})
    return d


def outside_card(size, rows, eid="you", name="You", kind="person", min_matches=None, conn=None, ros=None, values=False):
    """A card (the shape of `card`) for someone outside the ratings, from analysed rows ([(play ticks, row)], sums_of): the
    person of the Ranked page. Its percentiles and style are against the size's reference (the players with MIN_MATCHES traced
    pickups), which it never joins; "shown" from min_matches of its matches (default MIN_MATCHES). None without rows."""
    if not rows:
        return None
    from types import SimpleNamespace
    from soccer.metrics import style
    P = profiles(size, conn, ros)
    p = _profile(SimpleNamespace(id=eid, name=name, sub=kind), sums_of(rows))
    p["pct"] = _pcts(p, P["ref"])
    p["style"] = style.annotate({**P["players"], eid: p}, MIN_MATCHES, outside=(eid,), only=(eid,)).get(eid)
    p.update(size=size, version=P["version"], min_matches=MIN_MATCHES if min_matches is None else min_matches, ref=P["ref"],
             metrics=P["metrics"])
    return _card(p, size, p["matches"] >= p["min_matches"], values)


def _card(p, size, shown, values=False):
    rows, groups = [], {}
    for m in p["metrics"]:
        k = m["key"]
        mine, ref = p["m"].get(k, {}), p["ref"].get(k, {})
        pct = p["pct"].get(k)
        row = {**m, "v": mine.get("v"), "ci": mine.get("ci"), "n": mine.get("n") if k in RATIO_OF else None,
               "of": RATIO_OF.get(k), "hint": HINTS.get(k), "pct": pct, "dir_pct": None if pct is None else (100 - pct if m["better"] == "lower" else pct),
               "med": ref.get("med"), "q1": ref.get("q1"), "q3": ref.get("q3")}
        if values:
            row["values"] = ref.get("values", [])
        if m["better"] and row["dir_pct"] is not None:
            groups.setdefault(m["group"], []).append(row["dir_pct"])
        rows.append(row)
    return {"id": p["id"], "name": p["name"], "kind": p["kind"], "size": size, "version": p["version"], "matches": p["matches"],
            "minutes": p["minutes"], "shown": shown, "min_matches": p["min_matches"], "metrics": rows,
            "key_stats": list(KEY_STATS), "groups": {g: round(sum(v) / len(v)) for g, v in groups.items()}, "style": p.get("style")}


def heat_of(grids):
    """Position grids ({"all", "in", "out"}: play ticks per cell, one per match) summed into one heatmap as shares of the play time:
    {"gx", "gy", "matches", "all", "in", "out"}, or None without a grid."""
    from soccer.metrics.analyze import HEAT_GX, HEAT_GY
    tot = {part: [0.0] * (HEAT_GX * HEAT_GY) for part in ("all", "in", "out")}
    n = 0
    for g in grids:
        if not g or len(g.get("all", ())) != HEAT_GX * HEAT_GY:
            continue
        for part, acc in tot.items():
            for i, x in enumerate(g.get(part) or ()):
                acc[i] += x
        n += 1
    if not n:
        return None
    out = {"gx": HEAT_GX, "gy": HEAT_GY, "matches": n}
    for part, acc in tot.items():
        t = sum(acc)
        out[part] = [round(x / t, 4) if t else 0.0 for x in acc]
    return out


def heat(size, eid, conn=None, ros=None):
    """Where a player stands in its traced pickups of a size (its current file, the current METRICS_VERSION): the sum of its
    pheat grids (soccer/metrics/analyze.py HEAT_GX x HEAT_GY, its side attacking right), as shares of its play time per cell:
    {"gx", "gy", "matches", "all", "in", "out"} (None without a grid: pickups traced before the grid was kept have none until
    `python3 -m elo metrics --heat` replays them)."""
    ros = ros or roster.get()
    e = ros.entries.get(eid)
    if e is None:
        return None
    own = conn is None
    conn = conn or db.connect()
    try:
        return heat_of(json.loads(g) for (g,) in conn.execute(
            "SELECT grid FROM pheat WHERE size = ? AND version = ? AND player = ? AND sha = ?", (size, _version(), e.pid, e.sha)))
    finally:
        if own:
            conn.close()


def styles(size, conn=None, ros=None):
    """{player entry id: style} of every profiled player of a size (soccer/metrics/style.py; "enough" False below MIN_MATCHES)."""
    return {eid: p.get("style") for eid, p in profiles(size, conn, ros)["players"].items()}


def main_size(ros, eid):
    """The size a player is profiled at by default: 5 if it plays 5v5, else its largest."""
    e = ros.entries.get(eid)
    sizes = e.sizes() if e else []
    return 5 if 5 in sizes else (max(sizes) if sizes else 5)


# ---------------------------------------------------------------- backfill


def backfill(size=None, per_player=150, workers=3, max_load=None, minutes=None, batch=60, log=print, conn=None, heat=False):
    """Replays stored pickups (newest first) until every player of the size(s) has `per_player` traced matches of its current
    file and the current METRICS_VERSION. Only rows whose players' files are unchanged are replayed (the replay must give the
    stored score, else nothing is stored). Waits while background rounds are off (local/refine_off) or the machine is busy.
    heat: count and fill the position grids (pheat) instead, for pickups traced before the grid was kept (a replay stores
    both; its pmetrics rows come out the same)."""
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
            table = "pheat" if heat else "pmetrics"
            for r in conn.execute("SELECT player, sha, COUNT(*) FROM " + table + " WHERE size = ? AND version = ? GROUP BY player, sha",
                                  (s, version)):
                if cur.get(r[0]) == r[1]:
                    have[r[0]] = r[2]
            need = {p: per_player - have.get(p, 0) for p in cur if have.get(p, 0) < per_player}
            if not need:
                log("%dv%d: every player has %d traced matches%s" % (s, s, per_player, " with a position grid" if heat else ""))
                continue
            traced = {r[0] for r in conn.execute("SELECT DISTINCT pickup FROM " + table + " WHERE size = ? AND version = ?", (s, version))}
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



# ---------------------------------------------------------------- metric Elo
# A player's Elo predicted from how it plays: a ridge regression of the placed players' Elo (pickups, elo/model.py) on their
# per-90 profile, fitted per size on the players with FIT_MATCHES traced matches or more. It supports reading the Elo (inside
# the plateau of strong nets the Elo's own interval is wider than the spread of the players: docs/match_metrics.md "Metric Elo");
# it never replaces it.

FIT_MATCHES = 100                 # a player is in the fit of its size from this many traced matches
FIT_MIN_PLAYERS = 30              # a size gets a fit from this many such players
BOOT = 200                        # bootstrap resamples of a player's own matches (its metric Elo's interval)
LAMBDAS = tuple(10.0 ** (k / 4.0) for k in range(-8, 17))      # ridge penalties tried (standardised features), picked by leave-one-out
REFIT_S = 600.0                   # a cached fit is reused this long while new results arrive (the fit moves slowly)
# the features: every count and sum per 90 s, plus three averages (where it stands, how close it presses, how close to a mate)
PRED_RATIOS = ("depth", "ball_dist_out", "mate_dist")
_pred_cache = {}                  # (db path, size) -> (time, versions, roster, result)


def _feature_names():
    from soccer.metrics.analyze import COUNTS, SUMS
    return list(COUNTS) + list(SUMS) + list(PRED_RATIOS)


def _features(S, ticks):
    """Feature rows from match sums. S: (..., len(metric_columns())) sums over matches, ticks: (...) their play ticks.
    Rates per 90 s; a ratio without a denominator is nan (filled with the fit's mean: no push)."""
    import numpy as np
    from soccer.metrics.analyze import COUNTS, SUMS
    cols = db.metric_columns()
    ix = {c: i for i, c in enumerate(cols)}
    t = np.maximum(ticks, 1.0)[..., None]
    out = [S[..., [ix[c] for c in COUNTS + SUMS]] / t * PER90]
    for k in PRED_RATIOS:
        num, den, scale = RATIOS[k]
        bottom = sum(S[..., ix[x]] for x in den)
        with np.errstate(invalid="ignore", divide="ignore"):
            out.append(np.where(bottom > 0, S[..., ix[num]] / np.where(bottom > 0, bottom, 1.0) * scale, np.nan)[..., None])
    return np.concatenate(out, axis=-1)


def _ridge_loo(Z, y, lams=LAMBDAS):
    """Ridge on standardised Z with an unpenalised intercept: the penalty with the smallest leave-one-out error, its
    coefficients and the leave-one-out predictions (exact, from the hat matrix)."""
    import numpy as np
    n = len(y)
    ym = y.mean()
    U, s, Vt = np.linalg.svd(Z, full_matrices=False)
    uy = U.T @ (y - ym)
    best = None
    for lam in lams:
        f = s * s / (s * s + lam)
        fit = ym + U @ (f * uy)
        h = (U * U) @ f + 1.0 / n
        loo = y - (y - fit) / (1.0 - h)
        mse = float(np.mean((y - loo) ** 2))
        if best is None or mse < best[0]:
            best = (mse, lam, Vt.T @ (s / (s * s + lam) * uy), loo, fit)
    return {"lam": best[1], "beta": best[2], "intercept": ym, "loo": best[3], "fit": best[4]}


def _r2(y, p):
    import numpy as np
    return float(1.0 - np.sum((y - p) ** 2) / np.sum((y - y.mean()) ** 2))


def _corr(a, b):
    import numpy as np
    return float(np.corrcoef(a, b)[0, 1]) if len(a) > 2 and np.std(a) > 0 and np.std(b) > 0 else None


def _match_rows(conn, size, version, cur):
    """{entry id: (sums of every match (n, cols) in pickup order, ticks (n,))} of the players of `cur` {pid: (entry id, sha)}."""
    import numpy as np
    cols = db.metric_columns()
    rows = conn.execute("SELECT player, sha, play_ticks, %s FROM pmetrics WHERE size = ? AND version = ? ORDER BY player, pickup"
                        % ", ".join(cols), (size, version)).fetchall()
    out, start = {}, 0
    for i in range(1, len(rows) + 1):
        if i == len(rows) or rows[i][0] != rows[start][0]:
            pid = rows[start][0]
            if pid in cur:
                eid, sha = cur[pid]
                part = [r for r in rows[start:i] if r[1] == sha]
                if part:
                    a = np.array([tuple(r)[2:] for r in part], dtype=float)
                    out[eid] = (a[:, 1:], a[:, 0])
            start = i
    return out


def fit_metric_elo(elo, mats, size, rng=None):
    """The fit and every player's metric Elo. elo: {entry id: Elo} of the placed players; mats: {entry id: (match sums, ticks)}
    (_match_rows). Returns the result `predicted` gives (without the cache bookkeeping)."""
    import numpy as np
    rng = rng or np.random.default_rng(0)
    names = _feature_names()
    prof = {e: _features(S.sum(0), t.sum()) for e, (S, t) in mats.items()}
    ids = sorted(e for e in mats if e in elo and len(mats[e][1]) >= FIT_MATCHES)
    out = {"size": size, "features": names, "min_matches": FIT_MATCHES, "players": {}, "fit": None}
    if len(ids) < FIT_MIN_PLAYERS:
        out["reason"] = "%d players with %d traced matches or more (a fit needs %d)" % (len(ids), FIT_MATCHES, FIT_MIN_PLAYERS)
        return out
    X = np.array([prof[e] for e in ids])
    y = np.array([elo[e] for e in ids], dtype=float)
    mu = np.nanmean(X, 0)
    X = np.where(np.isnan(X), mu, X)
    sd = X.std(0)
    keep = sd > 1e-9                                         # a feature nobody varies in (no teammates at 1v1) is left out
    feats = [k for k, ok in zip(names, keep) if ok]
    mu, sd = mu[keep], sd[keep]
    Z = (X[:, keep] - mu) / sd
    r = _ridge_loo(Z, y)
    beta = r["beta"]                                         # Elo per standard deviation of each feature
    med = np.median(X[:, keep], 0)
    w = beta / sd                                            # Elo per unit of each feature

    def predict(F):
        F = F[..., keep]
        F = np.where(np.isnan(F), mu, F)
        return r["intercept"] + ((F - mu) / sd) @ beta

    labels = {k: lb for k, lb, *_ in METRICS}
    q = np.quantile(y, 0.75)
    top = y >= q
    split = ([], [])
    for e, (S, t) in mats.items():
        n = len(t)
        if n < MIN_MATCHES:
            continue
        x = prof[e]
        m = float(predict(x))
        W = rng.multinomial(n, np.full(n, 1.0 / n), size=BOOT).astype(float)   # resampled matches, BOOT at once
        bs = predict(_features(W @ S, W @ t))
        lo, hi = np.quantile(bs, [0.025, 0.975])
        xk = np.where(np.isnan(x[keep]), mu, x[keep])
        push = w * (xk - med)                                # Elo it gets from each metric against the size's median player
        top3 = [{"key": feats[j], "label": labels.get(feats[j], feats[j]), "v": round(float(xk[j]), 3), "med": round(float(med[j]), 3),
                 "elo": round(float(push[j]), 1)} for j in np.argsort(-np.abs(push))[:3]]
        out["players"][e] = {"elo_m": round(m, 1), "elo_m_lo": round(float(lo), 1), "elo_m_hi": round(float(hi), 1),
                             "matches": n, "in_fit": e in ids, "push": top3}
        if e in elo and n >= 2 * MIN_MATCHES:                # split-half: odd vs even matches (pickup order)
            a = predict(_features(S[0::2].sum(0), t[0::2].sum()))
            b = predict(_features(S[1::2].sum(0), t[1::2].sum()))
            split[0].append(float(a))
            split[1].append(float(b))
    rh = _corr(np.array(split[0]), np.array(split[1])) if split[0] else None
    loo = r["loo"]
    half_m = [(p["elo_m_hi"] - p["elo_m_lo"]) / 2 for e, p in out["players"].items() if p["in_fit"]]
    out["fit"] = {
        "players": len(ids), "features": feats, "lambda": round(r["lam"], 3), "intercept": round(float(r["intercept"]), 1),
        "coef": {k: round(float(b), 2) for k, b in zip(feats, beta)},           # Elo per standard deviation of the feature
        "mean": {k: round(float(v), 4) for k, v in zip(feats, mu)}, "sd": {k: round(float(v), 4) for k, v in zip(feats, sd)},
        "median": {k: round(float(v), 4) for k, v in zip(feats, med)},
        "r2_loo": round(_r2(y, loo), 3), "rmse_loo": round(float(np.sqrt(np.mean((y - loo) ** 2))), 1),
        "corr_loo": round(_corr(y, loo), 3), "r2_in": round(_r2(y, r["fit"]), 3),
        "top_quarter": {"elo_from": round(float(q), 0), "players": int(top.sum()), "corr_loo": _round(_corr(y[top], loo[top]), 3),
                        "elo_sd": round(float(y[top].std()), 1)},
        "split_half": {"players": len(split[0]), "r": _round(rh, 3), "r_full": _round(2 * rh / (1 + rh) if rh is not None and rh > -1 else None, 3)},
        "half_width": {"metric_elo": _round(float(np.median(half_m)) if half_m else None, 1)},
    }
    return out



def _restore_profiles(data):
    for key, (ver, out) in data.items():               # no roster: only served as an outdated result (elo/stale.py load)
        _cache.setdefault(key, (ver, None, out))


def _restore_predicted(data):
    for key, (t, ver, out) in data.items():
        _pred_cache.setdefault(key, (t, ver, None, out))


stale.register("metrics.profiles", lambda: {k: (v[0], v[2]) for k, v in list(_cache.items())}, _restore_profiles)
stale.register("metrics.predicted", lambda: {k: (v[0], v[1], v[3]) for k, v in list(_pred_cache.items())}, _restore_predicted)

def _round(v, d):
    return None if v is None else round(v, d)


def predicted(size, conn=None, ros=None, force=False):
    """The metric Elo of a size: {"size", "version", "fit": {players, features, lambda, coef (Elo per sd), r2_loo, rmse_loo,
    corr_loo, top_quarter, split_half, half_width} | None, "reason" (no fit), "players": {entry id: {"elo_m", "elo_m_lo",
    "elo_m_hi" (95%, bootstrap over its own traced matches), "matches", "in_fit", "push": the 3 metrics that move it most from
    the size's median player [{key, label, v, med, elo}]}}} for every player with MIN_MATCHES traced matches. Refitted when the
    ratings or the traced matches change, at most every REFIT_S seconds (a fit takes a few seconds)."""
    from . import api
    own = conn is None
    conn = conn or db.connect()
    try:
        ros = ros or roster.get()
        version = _version()
        key = (conn.execute("PRAGMA database_list").fetchone()[2], size)
        ver = (tuple(conn.execute("SELECT COALESCE(MAX(rowid), 0), COUNT(*) FROM pmetrics WHERE size = ?", (size,)).fetchone()),
               db.version(conn, size), version)
        with _lock:
            hit = _pred_cache.get(key)
            if hit and hit[2] is ros and not force and (hit[1] == ver or time.time() - hit[0] < REFIT_S):
                return hit[3]
        if hit and own and not force and stale.ok():        # a server: the last fit now, the current one in the background
            stale.refresh(("predicted", key), predicted, size)
            return hit[3]
        def compute():                                 # one thread computes it, the others asking for it wait (stale.once)
            with _lock:
                hit = _pred_cache.get(key)
                if hit and hit[2] is ros and not force and hit[1] == ver:
                    return hit[3]
            rat = api.ratings(size, conn, ros).rat
            cur = {e.pid: (eid, e.sha) for eid, e in ros.players_at(size).items()}
            elo = {eid: r["elo"] for eid, r in rat.items() if eid in ros.players_at(size) and r.get("placed")}
            out = fit_metric_elo(elo, _match_rows(conn, size, version, cur), size)
            out["version"] = version
            if out["fit"]:
                hw = sorted((rat[e]["hi"] - rat[e]["lo"]) / 2 for e, p in out["players"].items() if p["in_fit"] and e in rat)
                out["fit"]["half_width"]["elo"] = round(hw[len(hw) // 2], 1) if hw else None
            with _lock:
                _pred_cache[key] = (time.time(), ver, ros, out)
            return out
        return stale.once(("predicted", key, ver, id(ros), force), compute)
    finally:
        if own:
            conn.close()


def predicted_row(pred, eid):
    """The three numbers a table shows next to the Elo: {"elo_m", "elo_m_lo", "elo_m_hi"} (None values without a metric Elo)."""
    p = (pred or {}).get("players", {}).get(eid) or {}
    return {k: p.get(k) for k in ("elo_m", "elo_m_lo", "elo_m_hi")}


def fit_header(pred):
    """The fit in one line for a table header: {"size", "players", "r2_loo", "rmse_loo", "split_half"} or None."""
    f = (pred or {}).get("fit")
    if not f:
        return None
    return {"size": pred["size"], "players": f["players"], "r2_loo": f["r2_loo"], "rmse_loo": f["rmse_loo"], "corr_loo": f["corr_loo"],
            "split_half": f["split_half"]["r_full"], "min_matches": FIT_MATCHES}
