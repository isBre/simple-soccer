"""The Lab's view of the ratings (elo/, docs/ratings.md). The ratings themselves (who is rated, the model, the database in
local/elo.db, the rounds) live in elo/; this module keeps what the Lab, the runner and lab.py ask for:

  rows()           the ratings of a size by entry id (also under "net:<stem>" for a player's net: x_<run>_best is the run's player)
  ranking()        the Ranking page's table (lab/dashboard.py /api/ranking, lab.py ranking)
  estimate()       the estimated Elo of a checkpoint during training, on the player-Elo scale: it plays pickups of the size it
                   trains (it is in every match, the others are placed players drawn near its level) until its 95% interval is within ±EST_CI, and
                   only its own rating and goal strengths are fitted, everyone else's held fixed (not stored in the ratings):
                   one line in exp/elo_estimates.jsonl (with its size)
  estimates()      the stored estimates
  round            python3 lab/ladder.py round [--size 5] [--kind pickup|team] [--pairs 8] [--workers 3]: rounds of the ratings

Entries: player:<id> (every player, rule-based or a net; every finished run is a net player, lab/players.py), rated from pickups
(drawn near a level, random sides); team:<id> (every team), rated from its own team matches. Estimates before 2026-11-27 were made against the old team
ladder, those before 2026-11-29 as five copies against the ratings of that time: other scales.

  python3 lab/ladder.py roster | round | ratings | estimate --model M --tag T --update U [--ci 200] [--size 5]"""
import argparse
import json
import math
import os
import random
import sys
import time
import zlib

if os.path.realpath(sys.path[0]) == os.path.dirname(os.path.realpath(__file__)):
    del sys.path[0]                 # run as lab/<script>.py: lab/ would come first and lab/lab.py would hide the lab package
from elo import BASE, DURATION, K, MAX_TICKS, PLACEMENT, PROTOCOL as ELO_PROTOCOL, api as elo_api, model, play, ranked, roster as elo_roster, stale

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

from soccer.paths import EXP
SIZE = 5                          # the experiments are 5v5 (the curriculum will add sizes)
PROTOCOL = "ladder/5v5/" + ELO_PROTOCOL
ESTIMATES = os.path.join(EXP, "elo_estimates.jsonl")             # one summary line per estimate (small: read often)
ESTIMATE_MATCHES = os.path.join(EXP, "estimate_matches.jsonl")   # the matches of each estimate {t, run, tag, update, size, matches}
EST_CI = 200.0                    # an estimate plays until its 95% interval is within ± this (Elo) ...
EST_MAX = 800                     # ... or this many matches are played (5v5: ~360 matches for ±200, est_matches)
EST_BATCH = 24                    # pickups per batch (2 matches each) between two looks at the interval
PLACE_CI = 200.0                  # a run's new player is placed until its 95% interval is within ± this ...
PLACE_MAX = 800                   # ... or this many matches
__all__ = ["DURATION", "MAX_TICKS", "PLACEMENT", "rows", "ranking", "estimate", "estimates"]


def with_grades(rows_, size):
    """Adds each player's grade (elo/metrics.py grades: how well it plays on average, 3 to 10 as in soccer, ± the 95% interval over
    its pickups) to table rows: grade, grade_lo, grade_hi, grade_n (None without one). Returns {"median", "min_matches",
    "players"} or None. It is shown next to the Elo, never instead of it."""
    from elo import metrics
    try:
        gr = metrics.grades(size)
    except Exception as e:                              # no numpy, no traced matches, an older database
        print("grades: %s: %s" % (type(e).__name__, e), file=sys.stderr)
        gr = None
    for x in rows_:
        if x.get("entry", "player") == "player":
            x.update(metrics.grade_row(gr, x["id"]))
    return metrics.grade_header(gr)


def with_positions(rows_, size):
    """Adds the position each player plays at this size to table rows (soccer/metrics/style.py position: {id, label, why}, measured
    from its traced pickups, never given; the Lab calls it the role): None at 1v1, before enough matches, and for a player that
    hardly touches the ball."""
    from elo import metrics
    try:
        styles = metrics.styles(size)
    except Exception as e:                              # like the grades: the table works without it
        print("positions: %s: %s" % (type(e).__name__, e), file=sys.stderr)
        styles = {}
    for x in rows_:
        if x.get("entry", "player") == "player":
            x["position"] = (styles.get(x["id"]) or {}).get("position")


def rows(size=SIZE):
    """{entry id: table row} of the ratings (elo.api.table, with the players' grades and positions), with "net:<stem>" aliases for the
    players' nets (x_<run>_best: the run's player)."""
    t = elo_api.table(size)
    with_grades(t, size)
    with_positions(t, size)
    out = {x["id"]: x for x in t}
    ros = elo_roster.get()
    for stem, eid in ros.by_model.items():
        if eid in out and "net:" + stem not in out:
            out["net:" + stem] = {**out[eid], "id": "net:" + stem, "via": eid}
    return out


_rows_cache = {}                 # size -> (time, rows)


def rows_cached(size=SIZE, ttl=60.0):
    """rows(size), computed again at most every `ttl` seconds (the dashboard and the /api/v1 endpoints ask on every request; in
    the web server, elo/stale.py: the last rows at once while the current ones are computed in the background)."""
    t, r = _rows_cache.get(size, (0.0, None))
    if r is None or time.time() - t > ttl:
        if r is not None and stale.ok():
            stale.refresh(("rows", size), _store_rows, size)
            return r
        r = _store_rows(size)
    return r


def _store_rows(size):
    def compute():                                     # one thread computes it, the others asking for it wait (stale.once)
        r = rows(size)
        _rows_cache[size] = (time.time(), r)
        return r
    return stale.once(("rows", size), compute)


def _restore_rows(data):
    for size, r in data.items():                       # time 0: served once as an outdated result, then refreshed
        _rows_cache.setdefault(size, (0.0, r))


stale.register("ladder.rows", lambda: {s: r for s, (_, r) in _rows_cache.items()}, _restore_rows)


def run_entry(name, rows_, st=None):
    """The rating row of a run (the one rule for "the Elo of a run"): its player (found by origin.run, else by its net
    net:<tag>_best), a start:<stem> net, or a team:<name> reference; None when it is not rated here."""
    if name.startswith("team:"):
        ids = [k for k, r in rows_.items() if r.get("kind") == "team" and r.get("name") == name[5:]]
    else:
        ids = [elo_roster.get().by_run.get(name)] + ["net:" + stem for stem in _net_stems(name, st)]
    return next((rows_[i] for i in ids if i and i in rows_), None)


def _net_stems(name, st=None):
    """The model files a run's player may have, by name: x_<run>_best and so on; an imported start:<stem> is that net."""
    if name.startswith("start:"):
        return [name[6:]]
    from lab import tracker
    return [tracker.tag_of(name, st) + "_best", name]


def runs_by_player():
    """{player entry id: the run it came from}, the way back of run_entry (a run and its player are one to one): by the player's
    origin.run when the Lab has that run, and for the runs imported from before the Lab (old_*, start:*) by their net."""
    from lab import lab
    ros, names = elo_roster.get(), lab.all_runs()[1]
    out = {ros.by_run[n]: n for n in names if n in ros.by_run}
    for n in names:
        if n.startswith(("old_", "start:")) and n not in ros.by_run:
            eid = next((ros.by_model[s] for s in _net_stems(n) if s in ros.by_model), None)
            if eid:
                out.setdefault(eid, n)
    return out


def ranking(size=SIZE):
    """The Ranking page's table: elo.api.ranking with the Lab's protocol name ("off": local/refine_off, elo.api.rounds_off)."""
    r = elo_api.ranking(size)
    r["protocol"] = "ladder/%dv%d/%s" % (size, size, ELO_PROTOCOL)
    r["grades"] = with_grades(r["rows"], size)
    with_positions(r["rows"], size)
    runs = runs_by_player()
    for x in r["rows"]:                                    # a run the Lab can open, not just a name in the player's file
        if x["entry"] == "player":
            x["run"] = runs.get(x["id"])
    return r


_progress = {"t": 0.0, "v": None}
PROGRESS_TTL = 20.0                # seconds a progress answer is served before it is computed again


def _progress_now():
    def compute():                                     # one thread computes it, the others asking for it wait (stale.once)
        from elo import progress as elo_progress
        v = elo_progress.progress()
        v["setups"] = elo_progress.setups()
        v["background"] = elo_api.busy() or "on"       # why the background rounds wait ("off", "runner", "thermal pause"), or on
        v["computed"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        _progress.update(t=time.time(), v=v)
        return v
    return stale.once(("progress",), compute)


def _restore_progress(v):
    if v is not None and _progress["v"] is None:       # time 0: served once as an outdated result, then refreshed
        _progress.update(t=0.0, v=v)


stale.register("ladder.progress", lambda: _progress["v"], _restore_progress)


def progress():
    """The Ranking page's progress card: elo/progress.py progress() (per size and scale: placed, matches left, time at the latest
    pace), the ratings setups running (elo init) and the background rounds' state. In the server the last answer is served at
    once and refreshed in the background (elo/stale.py); at most every PROGRESS_TTL seconds."""
    if _progress["v"] is not None and time.time() - _progress["t"] < PROGRESS_TTL:
        return _progress["v"]
    if _progress["v"] is not None and stale.ok():
        stale.refresh(("progress",), _progress_now)
        return _progress["v"]
    return _progress_now()


def _summarise(games, r, size):
    """The estimate from pickups the checkpoint played with everyone else's ratings held fixed (elo/ranked.py summarise)."""
    return ranked.summarise(games, r, size)


def checkpoint_desc(model_path):
    """A net checkpoint that is no player, as a player descriptor for elo.play."""
    full = model_path if os.path.isabs(model_path) else os.path.join(ROOT, model_path)
    rel = os.path.relpath(full, ROOT)
    return {"id": "ckpt:" + os.path.basename(rel)[:-5], "model": rel}


est_matches = ranked.est_matches             # about how many pickups pin one player of a side to ±ci (elo/ranked.py)


def estimate(model_path, tag, update, ci=EST_CI, max_matches=EST_MAX, workers=3, seed=None, path=ESTIMATES, size=SIZE):
    """Estimated Elo of a checkpoint during training, on the scale of player Elo: it plays pickups of `size` (random sides; it is
    in every match, the 2N-1 others drawn from the placed players near its level: the run's last estimate for the first batch,
    then its fit so far; elo/schedule.py pickup_batch, a share of them at random) until its 95% interval is within ±ci or max_matches
    are played, and only its own rating is fitted, everyone else's held at their current ratings (nothing is stored in the
    ratings). A player is a fifth of a 5v5 side, so this takes hundreds of matches at 5v5 (est_matches) and few at 1v1 or 2v2."""
    t0 = time.time()
    r = elo_api.ratings(size)
    ros = r.ros
    placed = sorted(i for i in ros.players_at(size) if r.rat[i]["placed"])
    if len(placed) < 2 * size - 1:
        raise SystemExit("the %dv%d ratings have too few placed players for pickups: python3 -m elo init" % (size, size))
    me = checkpoint_desc(model_path)
    rng = random.Random(seed if seed is not None else zlib.crc32(("%s@%s" % (tag, update)).encode()))   # hash() differs per process
    even = {i: {"se": 1.0, "elo": r.rat[i]["elo"]} for i in placed}     # equal uncertainty: drawn by nearness only
    from rl.opponents import run_estimates
    prev = run_estimates(tag, size)
    level = prev[-1] if prev else None                    # none yet: the first batch is drawn evenly
    games, log_matches, out = [], [], None
    with play.shared_pool(workers):                  # one pool of workers for every batch
        while len(games) < max_matches:
            k = max(1, min(EST_BATCH, (max_matches - len(games) + 1) // 2))
            jobs = elo_api.pickup_jobs(ros, even, size, k, rng, focus=me, pool=placed, level=level)
            recs = play.play([j[:4] for j in jobs], workers)
            for q, j in enumerate(jobs):
                A, B = j[4], j[5]
                mine, other = (A, B) if me["id"] in A else (B, A)
                mates = [m for m in mine if m != me["id"]]
                for x in recs[2 * q:2 * q + 2]:
                    gf, ga = (x["ga"], x["gb"]) if mine is A else (x["gb"], x["ga"])
                    games.append((mates, other, gf, ga))
                    side = x["a_side"] if mine is A else 1 - x["a_side"]
                    log_matches.append({"mates": mates, "opps": other, "opp": " + ".join(ros.entries[o].name for o in other),
                                        "opp_elo": round(sum(r.rat[o]["elo"] for o in other) / len(other)),
                                        "mates_elo": round(sum(r.rat[m]["elo"] for m in mates) / len(mates)) if mates else None,
                                        "gf": gf, "ga": ga, "side": side, "seed": x["seed"]})
            out = _summarise(games, r, size)
            level = out["elo"]
            if 1.96 * out["se"] <= ci:
                break
    out = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "protocol": "estimate/pickup/%dv%d/%s" % (size, size, ELO_PROTOCOL), "tag": tag,
           "run": tag[2:] if tag.startswith("x_") else tag, "update": update, "size": size, "model": me["model"],
           "sha": elo_roster.file_sha(os.path.join(ROOT, me["model"])), **out, "ci_target": ci,
           "seconds": round(time.time() - t0, 1), "ladder_matches": r.matches}
    from soccer import fileio                       # locked appends: a run's estimate and a hand-run one may end together
    fileio.append_jsonl(matches_path(path), {k: out[k] for k in ("t", "run", "tag", "update", "size")} | {"matches": log_matches})   # first: a summary never points at nothing
    fileio.append_jsonl(path, out)
    return {**out, "matches": log_matches}


def matches_path(path=ESTIMATES):
    """The match lists that go with an estimates file (estimate_matches.jsonl next to it)."""
    return os.path.join(os.path.dirname(path), os.path.basename(ESTIMATE_MATCHES)) if path != ESTIMATES else ESTIMATE_MATCHES


def estimate_matches(run, path=ESTIMATES):
    """{update: match list} of a run's estimates (the last list per update wins, as in estimates()): from the tracking database
    (lab/labdb.py, indexed) when it is there, else by reading estimate_matches.jsonl."""
    if path == ESTIMATES:
        try:
            from lab import labdb
            got = labdb.estimate_matches(run)
            if got is not None:
                return got
        except Exception:
            pass
    out = {}
    try:
        with open(matches_path(path)) as f:
            for line in f:
                if ('"run": "%s"' % run) not in line:
                    continue
                try:
                    x = json.loads(line)
                except ValueError:
                    continue
                if x.get("run") == run:
                    out[x.get("update")] = x.get("matches") or []
    except OSError:
        pass
    return out


def place(run, size=SIZE, ci=PLACE_CI, max_matches=PLACE_MAX, workers=3):
    """A finished run: promote() its best checkpoint to its player, then pickups of `size` with it in every match until its 95%
    interval is within ±ci (elo.api.place), then its squad (N copies of it, against other squads) at every size it can play:
    until SQUAD_GAMES games (elo.api.place_team). {"player": promote's answer, elo, se, games, squad: {size: {elo, se,
    games}}} (no elo if it cannot play the size)."""
    from lab import players
    pr = players.promote(run)
    ros = elo_roster.get(force=True)
    v = elo_api.place("player:" + pr["id"], size, ci, max_matches, workers=workers) or {}
    squad = {}
    sid = ros.squad_of(pr["id"])
    if sid:
        sizes = ros.entries[sid].sizes()
        for s in sorted(sizes, key=lambda n: (n != size, n)):           # the run's own size first
            t = elo_api.place_team(sid, s, workers=workers) or {}
            if t.get("elo") is not None:
                squad[s] = {"elo": t["elo"], "se": t["se"], "games": t["games"]}
    return {"player": pr, "elo": v.get("elo"), "se": v.get("se"), "games": v.get("games"), "squad": squad}


def foreground():
    """macOS: this process leaves background mode (taskpolicy -b: efficiency cores only, low clock), and the worker processes it
    starts afterwards inherit that. A no-op elsewhere or when it is not in background mode. Changes speed only."""
    if sys.platform != "darwin":
        return
    import ctypes
    libc = ctypes.CDLL(None)
    if libc.getpriority(4, 0) == 1:                 # PRIO_DARWIN_PROCESS: 1 = in background mode
        libc.setpriority(4, 0, 0)


_EST_CACHE = {}                                   # path -> ((mtime_ns, size), every estimate in order): the dashboard asks ~200 times per request


def estimates(path=ESTIMATES, run=None, matches=False):
    """The stored estimates (one per checkpoint; a repeated one replaces the older line), optionally of one run, in update order.
    The file is parsed again only when it changes; the caller gets copies. matches (with run): each with its match list
    (estimate_matches); lines written before the split carry theirs inline."""
    try:
        st = os.stat(path)
        key = (st.st_mtime_ns, st.st_size)
    except OSError:
        return []
    hit = _EST_CACHE.get(path)
    if not hit or hit[0] != key:
        by = {}
        try:
            with open(path) as f:
                for line in f:
                    try:
                        x = json.loads(line)
                    except ValueError:
                        continue
                    by[(x.get("run"), x.get("update"))] = x
        except OSError:
            pass
        hit = _EST_CACHE[path] = (key, sorted(by.values(), key=lambda x: (x.get("run") or "", x.get("update") or 0)))
    out = [dict(x) for x in hit[1] if run is None or x.get("run") == run]
    if matches and run is not None:
        ms = estimate_matches(run, path)
        for x in out:
            if "matches" not in x and x.get("update") in ms:
                x["matches"] = ms[x["update"]]
    return out


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("roster")
    p = sub.add_parser("round")
    p.add_argument("--pairs", type=int, default=8)
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--size", type=int, default=None, help="default: the size that needs it most")
    p.add_argument("--kind", choices=["pickup", "team", "squad"], default=None)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--rounds", type=int, default=1)
    sub.add_parser("ratings")
    p = sub.add_parser("place", help="a finished run: its best checkpoint becomes its player (lab/players.py), placed by pickups")
    p.add_argument("--run", required=True)
    p.add_argument("--size", type=int, default=SIZE)
    p.add_argument("--ci", type=float, default=PLACE_CI)
    p.add_argument("--max-matches", type=int, default=PLACE_MAX)
    p.add_argument("--workers", type=int, default=3)
    p = sub.add_parser("estimate", help="estimated Elo of one checkpoint (not added to the ratings)")
    p.add_argument("--model", required=True)
    p.add_argument("--tag", required=True)
    p.add_argument("--update", type=int, required=True)
    p.add_argument("--ci", type=float, default=EST_CI, help="stop once the 95%% interval is within ± this (Elo)")
    p.add_argument("--max-matches", type=int, default=EST_MAX)
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--seed", type=int, default=None)
    p.add_argument("--out", default=ESTIMATES)
    p.add_argument("--size", type=int, default=SIZE, help="the team size it plays (the size the run trains)")
    p.add_argument("--fg", type=int, default=0, help="macOS: 1 = leave background mode first (lab/run.sh starts the runner with taskpolicy -b),"
                   " so the estimate and its worker processes play on the performance cores: about 5x faster, warmer. Speed only")
    a = ap.parse_args()
    if a.cmd == "roster":
        for i, e in sorted(elo_roster.get().entries.items()):
            print("%-40s %-7s sizes %s %s" % (i, e.kind, "".join(map(str, e.sizes())), e.model or ""))
    elif a.cmd == "round":
        for k in range(a.rounds):
            r = elo_api.play_round(a.pairs, a.workers, a.size, None if a.seed is None else a.seed + k, kind=a.kind)
            print("round %d: %s %d matches in %.0f s" % (k + 1, "%dv%d" % (r["size"], r["size"]) if r["size"] else "-", r["matches"], r["seconds"]), flush=True)
    elif a.cmd == "place":
        r = place(a.run, a.size, a.ci, a.max_matches, a.workers)
        sq = r["squad"].get(a.size)
        print(("%(action)s %(name)s (%(id)s): " % r["player"]) + ("%.0f ± %.0f at %dv%d after %d games" % (r["elo"], 1.96 * r["se"], a.size, a.size, r["games"])
                                                               if r.get("elo") is not None else "not rated at %dv%d" % (a.size, a.size))
              + ("; squad %.0f ± %.0f (%d squad games)" % (sq["elo"], 1.96 * sq["se"], sq["games"]) if sq else "; no squad"))
    elif a.cmd == "estimate":
        if a.fg:
            foreground()
        r = estimate(a.model, a.tag, a.update, a.ci, a.max_matches, a.workers, a.seed, os.path.abspath(a.out), a.size)
        print(json.dumps({k: v for k, v in r.items() if k != "matches"}))
    else:
        print(json.dumps(ranking(), indent=1, default=float))


if __name__ == "__main__":
    main()
