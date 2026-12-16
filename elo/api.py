"""What the game, the Lab and the command line ask of the ratings: the ratings of a size (cached until a result is added or a
file changes), ranking tables, the playing of a round, the setup (`init`) and the background refining (`refine`)."""
import os
import random
import threading
import time

from . import INIT_CI, LOCAL, PLACEMENT, PLAYER_CI, PROTOCOL, ROOT, SIZES, SQUAD_GAMES, SQUAD_SHARE, TEAM_SHARE, db, model, play, roster, schedule, stale

_lock = threading.Lock()
_cache = {}                                         # (db path, size) -> (db version, roster, Ratings)


class Ratings:
    """The fits of one size: `rat` {entry id: rating dict} (players from pickups, teams from team matches: two scales that are
    never compared), `goals` {id: adjusted goals}, `gm` / `gm_teams` (the goals models), `groups` (the valid team pairings),
    `pickups` (the valid pickup pairings) and `ros` (the roster it was fitted against)."""

    def __init__(self, ros, size, groups, pickups):
        self.ros, self.size, self.groups, self.pickups = ros, size, groups, pickups
        sq = [g for g in groups if ros.entries[g["a"]].squad]
        tm = [g for g in groups if not ros.entries[g["a"]].squad]
        self.rat = {**model.fit_players(ros, size, pickups), **model.fit_teams(ros, size, tm), **model.fit_squads(ros, size, sq)}
        self.gm = model.goal_model(ros.players_at(size), size, pickups, teams=False)
        self.gm_teams = model.goal_model(ros.teams_at(size), size, tm, teams=True)
        self.gm_squads = model.goal_model(ros.squads_at(size), size, sq, teams=True)
        self.goals = {**model.goal_table(self.gm), **model.goal_table(self.gm_teams), **model.goal_table(self.gm_squads)}
        self.team_matches = sum(g["n"] for g in tm)
        self.squad_matches = sum(g["n"] for g in sq)
        self.pickup_matches = sum(g["n"] for g in pickups)
        self.matches = self.team_matches + self.squad_matches + self.pickup_matches


def ratings(size, conn=None, ros=None):
    """The Ratings of a size, recomputed only when a result was added or a file changed (in a server, elo/stale.py: the last
    Ratings at once while the current ones are computed in the background)."""
    own = conn is None
    conn = conn or db.connect()
    try:
        ros = ros or roster.get()
        key = (conn.execute("PRAGMA database_list").fetchone()[2], size)
        ver = db.version(conn, size)
        with _lock:
            hit = _cache.get(key)
            if hit and hit[0] == ver and hit[1] is ros:
                return hit[2]
        if hit and own and stale.ok():
            stale.refresh(("ratings", key), ratings, size)
            return hit[2]
        def compute():                                     # one thread computes it, the others asking for it wait (stale.once)
            with _lock:
                hit = _cache.get(key)
                if hit and hit[0] == ver and hit[1] is ros:
                    return hit[2]
            r = Ratings(ros, size, model.valid_groups(ros, size, db.pairings(conn, size)),
                        model.valid_pickups(ros, size, db.pairings(conn, size, "pickups")))
            with _lock:
                _cache[key] = (ver, ros, r)
            return r
        return stale.once(("ratings", key, ver, id(ros)), compute)
    finally:
        if own:
            conn.close()


def row(e, r, g):
    """One table row of an entry: identity, the day it was created (`made`), rating with its interval, record, opponent-adjusted goals. A player's games, record
    and goals are those of the pickup sides it played in."""
    gl = g or {}
    origin = (e.players[0].origin or {}) if e.unit and e.players else {}
    return {"id": e.id, "name": e.name, "entry": e.kind, "kind": e.sub if e.unit else "team", "sub": e.sub, "league": e.league,
            "model": e.model, "run": origin.get("run") if e.sub == "net" else None,
            "algorithm": e.players[0].algorithm if e.unit and e.players and e.sub == "rules" else None,
            "made": (origin.get("made") if e.unit else getattr(e.team, "made", "")) or None, "sizes": e.sizes(), "placed": r["placed"],
            "games": r["games"], "w": r["w"], "d": r["d"], "l": r["l"],
            "elo": r["elo"], "se": r["se"], "lo": r["lo"], "hi": r["hi"], "bonus": None,
            "gf": r["gf"] / r["games"] if r["games"] else None, "ga": r["ga"] / r["games"] if r["games"] else None,
            "agf": gl.get("gf"), "aga": gl.get("ga"), "agf_se": gl.get("gf_se"), "aga_se": gl.get("ga_se")}


def squad_of(r, pid):
    """A player's squad at this size (r: Ratings): {id, name, elo, se, lo, hi, games, placed, agf, aga} on the squad scale (squads
    against squads only), or None (no squad, or it cannot play the size)."""
    sid = r.ros.squad_of(pid)
    x = r.rat.get(sid) if sid else None
    if x is None:
        return None
    g = r.goals.get(sid) or {}
    return {"id": sid, "name": r.ros.entries[sid].name, "elo": x["elo"], "se": x["se"], "lo": x["lo"], "hi": x["hi"],
            "games": x["games"], "placed": x["games"] >= SQUAD_GAMES, "agf": g.get("gf"), "aga": g.get("ga")}


SQUAD_KEYS = ("squad_id", "squad_elo", "squad_se", "squad_lo", "squad_hi", "squad_games", "squad_placed", "squad_agf", "squad_aga")


def squad_keys(sq):
    """squad_of's answer as the flat SQUAD_KEYS of a table row (all None without a squad)."""
    sq = sq or {}
    return {k: sq.get(k[6:]) for k in SQUAD_KEYS}


def table(size, conn=None):
    """Every rated entry of a size as rows sorted by Elo, ranked within its kind (players among players, teams among teams:
    the two ratings are separate scales). A player's row carries its squad (SQUAD_KEYS, squad_of: squads against squads, a third
    scale, never compared with its Elo); squads have rows of their own (entry "squad")."""
    r = ratings(size, conn)
    rows = [row(e, r.rat[i], r.goals.get(i)) for i, e in r.ros.at(size).items()]
    for x in rows:
        if x["entry"] == "player":
            x.update(squad_keys(squad_of(r, x["id"])))
    rows.sort(key=lambda x: (-x["elo"], x["id"]))
    seen = {}
    for x in rows:
        seen[x["entry"]] = seen.get(x["entry"], 0) + 1
        x["rank"] = seen[x["entry"]]
    return rows


def _side_names(ros, side):
    return " + ".join(ros.entries["player:" + p].name if "player:" + p in ros.entries else p for p in model.split_side(side))


_small = {}                                         # key -> (db version, value): the Ranking page's scans, again only after a result


def _keyed(key, ver, fn):
    """fn(), computed again only when `ver` changed (db.version, the history's last id): the match counts scan the whole
    results and pickups tables on every Ranking request otherwise."""
    with _lock:
        hit = _small.get(key)
    if hit and hit[0] == ver:
        return hit[1]
    v = fn()
    with _lock:
        _small[key] = (ver, v)
    return v


def ranking(size=5, conn=None):
    """The table of the Ranking pages and of `lab.py ranking`: rows plus the history, the matches counted and the latest ones
    (team matches and pickups; a pickup side's name is its players' names)."""
    own = conn is None
    conn = conn or db.connect()
    try:
        r = ratings(size, conn)
        rows = table(size, conn)
        dbp = conn.execute("PRAGMA database_list").fetchone()[2]
        total = _keyed(("counts", dbp), db.version(conn), lambda: {t: db.counts(conn, t) for t in db.TABLES})
        total = sum(sum(total[t].get(size, (0, 0))) for t in db.TABLES)
        names = {x["id"]: x["name"] for x in rows}
        recent = [{"t": m["t"], "a": m["a"], "b": m["b"], "ga": m["ga"], "gb": m["gb"], "kind": "team"} for m in db.recent(conn, size)]
        recent += [{"t": m["t"], "a": _side_names(r.ros, m["a"]), "b": _side_names(r.ros, m["b"]), "ga": m["ga"], "gb": m["gb"], "kind": "pickup"}
                   for m in db.recent(conn, size, table="pickups")]
        recent = sorted(recent, key=lambda m: m["t"])[-30:]
        hver = tuple(conn.execute("SELECT MAX(id), COUNT(*) FROM history WHERE size = ?", (size,)).fetchone())
        history = _keyed(("history", dbp, size), hver, lambda: db.history(conn, size))
        return {"protocol": PROTOCOL, "size": size, "matches": r.matches, "team_matches": r.team_matches, "squad_matches": r.squad_matches,
                "pickups": r.pickup_matches,
                "stale": total - r.matches, "entries": len(rows), "rows": rows, "history": history, "off": rounds_off(),
                "last": db.last_time(conn, size), "recent": recent, "names": names}
    finally:
        if own:
            conn.close()


def elo_by_team(conn=None):
    """{entry id: {size: {elo, se, games, placed, rank}}} for the game: every team as "team:<id>", every player as "player:<id>"."""
    out = {}
    for size in SIZES:
        for x in table(size, conn):
            out.setdefault(x["id"], {})[size] = {"elo": x["elo"], "se": x["se"], "games": x["games"], "placed": x["placed"], "rank": x["rank"]}
    return out


def refine_off_path():
    return os.path.join(LOCAL, "refine_off")


_legacy_told = []


def rounds_off():
    """True while background rounds are switched off on this machine: `touch local/refine_off` stops both the web app's refining
    and the training runner's rounds (a finished run is still placed). The older exp/ladder_off still counts (with a note once)."""
    if os.path.exists(refine_off_path()):
        return True
    if os.path.exists(os.path.join(ROOT, "exp", "ladder_off")) or os.path.exists(os.path.join(LOCAL, "exp", "ladder_off")):
        if not _legacy_told:
            _legacy_told.append(1)
            print("elo: exp/ladder_off is the old switch, use local/refine_off", flush=True)
        return True
    return False


def _runner_alive():
    """The experiment runner is up (logs/runner.pid, lab/procs.py): it trains, evaluates and plays its own rounds."""
    import json
    try:
        with open(os.path.join(ROOT, "logs", "runner.pid")) as f:
            pid = int(json.load(f)["pid"])
        os.kill(pid, 0)
        return True
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _thermal_pause():
    """lab/thermal_guard.py has paused the runner to cool the machine down (a fresh state file says so)."""
    import json
    try:
        with open(os.path.join(ROOT, "logs", "thermal_guard.json")) as f:
            g = json.load(f)
        return bool(g.get("paused")) and time.time() - float(g.get("updated", 0)) < 120
    except (OSError, ValueError, TypeError):
        return False


def busy():
    """Why the background refining waits now (None: it may play): switched off, the runner is up (training, or playing its own
    rounds), the thermal guard is cooling the machine, or the load is high."""
    if rounds_off():
        return "off"
    if _runner_alive():
        return "runner"
    if _thermal_pause():
        return "thermal pause"
    return None


# ---------------------------------------------------------------- playing


def _summary(conn, ros, kind):
    """{size: (entries, unplaced, unsettledness)} of players (unsettledness: the median 95% interval) or teams (-games per team)."""
    out = {}
    for s in SIZES:
        r = ratings(s, conn, ros)
        ids = list(ros.group_at(s, kind))
        rat = [r.rat[i] for i in ids]
        unplaced = sum(1 for v in rat if not v["placed"])
        if kind == "pickup":
            ci = sorted(1.96 * v["se"] for v in rat)
            out[s] = (len(ids), unplaced, ci[len(ci) // 2] if ci else 0.0)
        else:
            out[s] = (len(ids), unplaced, -sum(v["games"] for v in rat) / max(1, len(ids)))
    return out


def _need(kind):
    return (lambda s: 2 * s) if kind == "pickup" else 2


def pickup_jobs(ros, rat, size, k, rng, focus=None, pool=None, level=None):
    """k pickup jobs for elo.play: sides of player entries (focus: a player entry id, or a descriptor dict of a checkpoint that
    is no player, in every match; level: the Elo the others are drawn near, schedule.pickup_batch)."""
    ids = list(ros.players_at(size))
    fid = focus["id"] if isinstance(focus, dict) else focus
    jobs = []
    for A, B in schedule.pickup_batch(ids, rat, size, k, rng, focus=fid, pool=pool, level=level):
        def side(sid, members):
            ps = [focus if isinstance(focus, dict) and m == fid else roster.desc(ros.entries[m].players[0]) for m in members]
            return roster.side_spec(sid, ps)
        jobs.append((side("pick:A", A), side("pick:B", B), size, rng.randrange(1, 1 << 31), A, B))
    return jobs


def play_pickups(conn, ros, jobs, workers):
    """Plays pickup jobs and stores them (both legs): a side is stored as its players' ids and file versions, and what each
    player did (the match metrics, table pmetrics) next to it."""
    recs = play.play([j[:4] + (True,) for j in jobs], workers)
    rows = []
    for k, j in enumerate(jobs):
        A, B = j[4], j[5]
        for rec in recs[2 * k:2 * k + 2]:
            rows.append({**rec, "a": ",".join(ros.entries[i].pid for i in A), "b": ",".join(ros.entries[i].pid for i in B),
                         "a_sha": ",".join(ros.entries[i].sha for i in A), "b_sha": ",".join(ros.entries[i].sha for i in B)})
    ids = db.add_results(conn, rows, "pickups")
    try:
        with conn:
            for rid, r in zip(ids, rows):
                if r.get("metrics") and not r.get("stalled"):
                    db.add_metrics(conn, rid, r, r["metrics"])
                r.pop("metrics", None)
    except Exception as e:                                   # noqa: BLE001  the ratings are stored: never lose them for this
        print("elo: could not store match metrics (%s: %s)" % (type(e).__name__, e), flush=True)
    return rows


def play_round(pairs=8, workers=3, size=None, seed=None, conn=None, kind=None, focus=None, level=None):
    """One round of one size: `pairs` jobs of two matches each. kind: "pickup" (sides of players drawn near a level, random
    split: player Elo; level: the Elo they are drawn near, default the focus's rating, schedule.pickup_batch) or "team"
    (placement and the most informative team pairs: team Elo); chosen if not given (a team still being placed first, else
    "squad" (players' squads against squads: squad Elo); chosen if not given (TEAM_SHARE of the rounds are team rounds and
    SQUAD_SHARE squad rounds; while a team or a squad is still being placed, at least half of the rounds place them). focus: a player entry id in every pickup. Returns {size, kind, matches, seconds, pairs}."""
    own = conn is None
    conn = conn or db.connect()
    try:
        t0 = time.time()
        rng = random.Random(seed)
        ros = roster.get()
        if kind is None:
            todo = []
            for k in ("team", "squad"):
                sm = _summary(conn, ros, k)
                if any(sm[s][0] >= 2 and sm[s][1] > 0 and (size is None or s == size) for s in SIZES):
                    todo.append(k)
            u = rng.random()
            if todo and rng.random() < 0.5:     # one still being placed takes every other round (always would stop the pickups)
                kind = rng.choice(todo)
            else:
                kind = "team" if u < TEAM_SHARE else "squad" if u < TEAM_SHARE + SQUAD_SHARE else "pickup"
        if size is None:
            size = schedule.pick_size(SIZES, _summary(conn, ros, kind), _need(kind))
            if size is None:
                return {"size": None, "kind": kind, "matches": 0, "seconds": 0.0, "pairs": []}
        r = ratings(size, conn, ros)
        if kind == "pickup":
            jobs = pickup_jobs(ros, r.rat, size, pairs, rng, focus=focus, level=level)
            recs = play_pickups(conn, ros, jobs, workers) if jobs else []
            ps = [(j[4], j[5]) for j in jobs]
        else:
            ids = list(ros.group_at(size, kind))
            ps = schedule.choose_pairs(ids, r.rat, schedule.pair_games(r.groups), pairs, rng) if len(ids) >= 2 else []
            jobs = [(ros.entries[a].spec(), ros.entries[b].spec(), size, rng.randrange(1, 1 << 31)) for a, b in ps]
            recs = play.play(jobs, workers) if jobs else []
            db.add_results(conn, recs)
        snap = ratings(size, conn, ros)
        if recs:
            db.add_history(conn, size, snap.matches, {i: round(v["elo"], 1) for i, v in snap.rat.items() if v["games"]})
        return {"size": size, "kind": kind, "matches": len(recs), "seconds": round(time.time() - t0, 1), "pairs": ps}
    finally:
        if own:
            conn.close()


def init(ci=INIT_CI, team_games=30, pairs=12, workers=3, minutes=None, log=print, conn=None):
    """The setup: rounds until every player is within ±ci (95%) at every size it can play and every team has `team_games` games
    at every size it can play (or the time is up). The default is INIT_CI (150) and 30 team games; --full FULL_CI (100) and 100."""
    own = conn is None
    conn = conn or db.connect()
    t0 = time.time()
    todo = {}
    try:
        while True:
            ros = roster.get()
            todo = {}
            for s in SIZES:
                r = ratings(s, conn, ros)
                if len(ros.players_at(s)) >= 2 * s:
                    todo[("pickup", s)] = sum(1 for i in ros.players_at(s) if 1.96 * r.rat[i]["se"] > ci)
                for k in ("team", "squad"):
                    if len(ros.group_at(s, k)) >= 2:
                        todo[(k, s)] = sum(1 for i in ros.group_at(s, k) if r.rat[i]["games"] < team_games)
            todo = {k: v for k, v in todo.items() if v}
            if not todo or (minutes and time.time() - t0 > minutes * 60):
                break
            teams = [k for k in todo if k[0] != "pickup"]
            kind, size = max(teams, key=lambda k: todo[k]) if teams else max(todo, key=lambda k: todo[k])
            r = play_round(pairs, workers, size=size, kind=kind, conn=conn)
            log("%dv%d %s: %d matches in %.0f s   (still to settle: %s)" % (size, size, {"pickup": "pickups", "team": "teams", "squad": "squads"}[kind], r["matches"], r["seconds"],
                ", ".join("%dv%d %s %d" % (s, s, {"pickup": "players", "team": "teams", "squad": "squads"}[k], v) for (k, s), v in sorted(todo.items(), key=lambda x: (x[0][1], x[0][0])))))
        return {"seconds": round(time.time() - t0), "done": not todo}
    finally:
        if own:
            conn.close()


def place(pid, size, ci=PLAYER_CI, max_matches=800, pairs=12, workers=3, log=None, conn=None):
    """Placement of one player (a run's new player): pickups of `size` with it in every match until its 95% interval is within
    ±ci or max_matches are played. Returns its rating row."""
    own = conn is None
    conn = conn or db.connect()
    try:
        with play.shared_pool(workers):                     # one pool of workers for every round of the placement
            _place_rounds(pid, size, ci, max_matches, pairs, workers, log, conn)
        return ratings(size, conn).rat.get(pid)
    finally:
        if own:
            conn.close()


def _place_level(r, pid, size, games=48):
    """The Elo a player being placed is matched near: its run's latest estimate during training (elo/ranked.py) for its first
    `games` games (a new player's own rating starts at the prior), then its rating so far."""
    x = r.rat[pid]
    if x["games"] < games:
        try:
            from .ranked import _run_estimates
            run = (r.ros.entries[pid].players[0].origin or {}).get("run")
            est = _run_estimates(size).get(run) if run else None
            if est is not None:
                return est
        except Exception:                                    # noqa: BLE001  a level is only a preference
            pass
    return x["elo"]


def _place_rounds(pid, size, ci, max_matches, pairs, workers, log, conn):
    played = 0
    while played < max_matches:
        r = ratings(size, conn)
        if pid not in r.rat:
            return played
        if 1.96 * r.rat[pid]["se"] <= ci:
            break
        out = play_round(pairs, workers, size=size, kind="pickup", focus=pid, conn=conn, level=_place_level(r, pid, size))
        if not out["matches"]:
            break
        played += out["matches"]
        if log:
            v = ratings(size, conn).rat[pid]
            log("placing %s at %dv%d: %d matches, %.0f ± %.0f" % (pid, size, size, played, v["elo"], 1.96 * v["se"]))
    return played


def place_team(tid, size, games=None, pairs=12, workers=3, log=None, conn=None):
    """Placement of one team or squad (a run's new squad: against squads only): matches of `size` against placed entries of
    its own kind until it has `games` games
    (default SQUAD_GAMES; each pair is two matches, sides swapped). Its first PLACEMENT games are against opponents spread over
    the ranking (a random quantile each), then near its rating (elo/ranked.py near_weights). Returns its rating row."""
    from .ranked import near_weights
    games = games or SQUAD_GAMES
    own = conn is None
    conn = conn or db.connect()
    try:
        rng = random.Random()
        with play.shared_pool(workers):
            while True:
                r = ratings(size, conn)
                if tid not in r.rat or r.rat[tid]["games"] >= games:
                    break
                me = r.rat[tid]
                kind = "squad" if r.ros.entries[tid].squad else "team"
                others = sorted((i for i in r.ros.group_at(size, kind) if i != tid and r.rat[i]["games"] >= PLACEMENT),
                                key=lambda i: r.rat[i]["elo"])
                if not others:
                    break
                k = max(1, min(pairs, (games - me["games"] + 1) // 2))
                if me["games"] < PLACEMENT:
                    opp = [others[min(len(others) - 1, int(rng.random() * len(others)))] for _ in range(k)]
                else:
                    keep, _ = near_weights([(i, r.rat[i]["elo"]) for i in others], me["elo"], schedule.NEAR_SIGMA)
                    w = {i: nw for i, nw in keep}
                    opp = schedule.weighted_sample(list(w), w, min(k, len(w)), rng) if w else others[:k]
                jobs = [(r.ros.entries[tid].spec(), r.ros.entries[o].spec(), size, rng.randrange(1, 1 << 31)) for o in opp]
                recs = play.play(jobs, workers)
                if not recs:
                    break
                db.add_results(conn, recs)
                if log:
                    v = ratings(size, conn).rat[tid]
                    log("placing %s at %dv%d: %d games, %.0f ± %.0f" % (tid, size, size, v["games"], v["elo"], 1.96 * v["se"]))
        return ratings(size, conn).rat.get(tid)
    finally:
        if own:
            conn.close()


def refine(pairs=4, workers=2, max_load=None, log=None):
    """Background refining, forever: a small round whenever the machine is idle (the load average is low: no training run, no
    other heavy work), nothing while `local/refine_off` exists. A match someone is playing in the game is one process: it does
    not stop this, the workers are niced."""
    import fcntl
    os.makedirs(LOCAL, exist_ok=True)
    lock = open(os.path.join(LOCAL, "refine.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)        # one refiner per machine (two web servers, a terminal)
    except OSError:
        if log:
            log("refine: another process is already refining the ratings here")
        return
    cores = os.cpu_count() or 2
    max_load = max_load if max_load is not None else max(1.0, cores * 0.4)
    conn = db.connect()
    while True:
        try:
            if busy() or os.getloadavg()[0] > max_load:
                time.sleep(60)
                continue
            r = play_round(pairs, workers, conn=conn)
            if log:
                log("refine %dv%d: %d matches in %.0f s" % (r["size"] or 0, r["size"] or 0, r["matches"], r["seconds"]))
            time.sleep(5 if r["size"] else 600)
        except Exception as e:                       # a bad round must not end the refining
            if log:
                log("refine: %r" % (e,))
            time.sleep(120)


def archive(label="", dry_run=False):
    """Starts the ratings over (only when the user decides): moves local/elo.db to local/elo_archive/<date>[_label].db.
    Refused while a refiner (the web app, python3 -m elo) or the experiment runner is up: they would keep writing into the old
    file."""
    src = db.default_path()
    if not os.path.exists(src):
        return {"files": 0}
    name = time.strftime("%Y-%m-%d") + ("_" + "".join(c if c.isalnum() or c in "-_" else "_" for c in label) if label else "")
    conn = db.connect(src)
    counts = db.counts(conn)
    conn.close()
    dest = os.path.join(LOCAL, "elo_archive", name + ".db")
    k = 2
    while os.path.exists(dest):
        dest = os.path.join(LOCAL, "elo_archive", "%s_%d.db" % (name, k))
        k += 1
    info = {"files": 1, "from": src, "to": dest, "matches": sum(c[0] + c[1] for c in counts.values()), "label": label}
    if dry_run:
        return info
    import fcntl
    import sqlite3
    with open(os.path.join(LOCAL, "refine.lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)        # held while archiving: no refiner starts meanwhile
        except OSError:
            raise RuntimeError("the ratings are being refined (the web app or python3 -m elo): stop it before archiving")
        if _runner_alive():
            raise RuntimeError("the experiment runner is up (it plays and places ratings): stop it before archiving")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        c = db.connect(src)
        out = sqlite3.connect(dest)
        c.backup(out)                                           # a consistent copy, the WAL included
        out.close()
        c.close()
        for ext in ("", "-wal", "-shm"):
            if os.path.exists(src + ext):
                os.remove(src + ext)
        with _lock:
            _cache.clear()
    return info
