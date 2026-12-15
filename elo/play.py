"""Plays rated matches: both legs of a pair (sides swapped, same seed) per job, on a pool of niced worker processes, so a round
never starves a training run or a live match. A job is plain data (specs of the two entries, the size, a seed): the worker
rebuilds the teams from the game's files. A pickup job also traces its matches and returns what each player did (soccer/metrics):
the Tracer only reads the match, the results are the same with or without it."""
import multiprocessing as mp
import os
import time

from . import DURATION, MAX_TICKS, PITCH, ROOT


def _nice():
    """The workers' initializer: niced, and gone with their parent (soccer/workers.py)."""
    from soccer.workers import nice_worker
    nice_worker()


def _team(spec, db, PlayerDef, Team):
    players = []
    for d in spec["lineup"]:
        if "model" in d:                              # a training checkpoint: a net player that is not in data/players
            players.append(PlayerDef({"id": d["id"], "name": spec["name"], "kind": "net", "model": d["model"]}, ROOT))
        else:
            players.append(db.players[d["id"]])
    t = Team({"id": spec["id"], "name": spec["name"], "lineup": [p.id for p in players]})
    t.players = players
    return t


def _match(home, away, teams, size, seed, db):
    from soccer.game import MatchConfig, new_match
    c = MatchConfig()
    c.pitch = db.pitches[PITCH]
    c.teams = [teams[home["id"]], teams[away["id"]]]
    c.team_size = size
    c.duration = DURATION
    c.match_seed = seed
    return new_match(c)


def _run(m, trace):
    """Plays the match to its end (or MAX_TICKS); with trace, also what each player did (None if the analysis fails: a metrics
    bug must never cost a rating)."""
    from soccer.core.public import ENDED
    tr = None
    if trace:
        from soccer.metrics.trace import Tracer
        tr = Tracer(m)
    while m.state != ENDED and m.tick < MAX_TICKS:
        if tr is not None:
            tr.step()
        else:
            m.step()
    if tr is None or m.state != ENDED:
        return None
    try:
        from soccer.metrics.analyze import analyze
        r = analyze(tr.finish())
        return {"version": r["version"], "play_ticks": r["play_ticks"], "players": r["players"]}
    except Exception as e:                                  # noqa: BLE001
        print("elo: match metrics failed (%s: %s)" % (type(e).__name__, e), flush=True)
        return None


def play_pair(job):
    """job = (spec_a, spec_b, size, seed[, trace]): both legs, two result dicts (a is always the first entry). With trace, each
    result also carries "metrics" (what each player did, elo/db.py add_metrics) when the analysis worked."""
    from soccer.game.data import database
    from soccer.game.players import PlayerDef
    from soccer.game.teams import Team
    from soccer.core.public import ENDED
    sa, sb, size, seed = job[:4]
    trace = len(job) > 4 and bool(job[4])
    db = database()
    teams = {sa["id"]: _team(sa, db, PlayerDef, Team), sb["id"]: _team(sb, db, PlayerDef, Team)}
    out = []
    for home, away in ((sa, sb), (sb, sa)):
        m = _match(home, away, teams, size, seed, db)
        met = _run(m, trace)
        g = {home["id"]: m.scores[0], away["id"]: m.scores[1]}
        rec = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "size": size, "a": sa["id"], "b": sb["id"], "a_sha": sa["sha"], "b_sha": sb["sha"],
               "a_side": 0 if home is sa else 1, "ga": g[sa["id"]], "gb": g[sb["id"]], "seed": seed, "stalled": m.state != ENDED}
        if met is not None:
            rec["metrics"] = met
        out.append(rec)
    return out


def _stored_side(entry, table):
    """The spec of one side of a stored row: a pickup's players, or a squad ("squad:<player id>": five copies of it)."""
    from .roster import side_spec
    if table == "pickups":
        return side_spec("pickup", [{"id": i} for i in entry.split(",")])
    kind, _, pid = entry.partition(":")
    if kind != "squad":
        raise ValueError("only pickups and squad matches are set up again from their row, not %s" % entry)
    return side_spec(entry, [{"id": pid}] * 5)


def stored_match(row, table="pickups"):
    """The match of one stored row (a dict of the pickups table, or of results when both sides are squads), at its kickoff: played
    to the end it gives the stored score as long as its players' files are unchanged (the caller checks the shas). Returns (match,
    the score to expect as [team 0, team 1])."""
    from soccer.game.data import database
    from soccer.game.players import PlayerDef
    from soccer.game.teams import Team
    db = database()
    sa, sb = _stored_side(row["a"], table), _stored_side(row["b"], table)
    if table == "pickups":
        sa["id"], sb["id"] = "pickup_a", "pickup_b"
    teams = {sa["id"]: _team(sa, db, PlayerDef, Team), sb["id"]: _team(sb, db, PlayerDef, Team)}
    home, away = (sa, sb) if row["a_side"] == 0 else (sb, sa)
    want = [row["ga"], row["gb"]] if row["a_side"] == 0 else [row["gb"], row["ga"]]
    return _match(home, away, teams, row["size"], row["seed"], db), want


def replay_pickup(row):
    """One stored pickup row (a dict of the pickups table) played again from its seed with a Tracer: {"id", "ok" (the stored
    score came out again), "metrics"}. Only rows whose players' files are unchanged can come out the same (elo/metrics.py
    checks the shas before)."""
    m, want = stored_match(row)
    met = _run(m, True)
    return {"id": row["id"], "ok": list(m.scores) == want, "metrics": met}


_shared = {}                     # workers -> Pool, while a shared_pool() block runs


class shared_pool:
    """`with shared_pool(workers):` every play() inside reuses one pool of worker processes instead of starting one per batch (an
    estimate or a placement plays ~10-15 batches; each new pool pays the spawn, the imports and the game data again). Only for
    one command: the workers keep the game data they loaded, so a long-lived process must not hold one across roster changes."""

    def __init__(self, workers):
        self.workers = workers

    def __enter__(self):
        if self.workers > 1 and self.workers not in _shared:
            _shared[self.workers] = mp.get_context("spawn").Pool(self.workers, initializer=_nice)
            self.own = True
        else:
            self.own = False
        return self

    def __exit__(self, *exc):
        if self.own:
            pool = _shared.pop(self.workers)
            pool.close()
            pool.join()
        return False


def play(jobs, workers=3):
    """The results of all jobs (two per job). With workers > 1 on niced worker processes (the shared_pool() if one is open);
    else in this process, which is never niced (it may be the web server or the training runner)."""
    if workers > 1 and len(jobs) > 1:
        if workers in _shared:
            return [r for pair in _shared[workers].map(play_pair, jobs) for r in pair]
        with mp.get_context("spawn").Pool(min(workers, len(jobs)), initializer=_nice) as pool:
            return [r for pair in pool.map(play_pair, jobs) for r in pair]
    return [r for j in jobs for r in play_pair(j)]
