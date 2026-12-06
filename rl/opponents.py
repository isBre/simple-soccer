"""Training opponents by Elo level (rl/selfplay.py --opp_elo_sigma): every team of the size from this machine's ratings (elo/,
local/elo.db), weighted by how close its rating is to the net's own, as the comma list RLEnv draws from uniformly (a team is
repeated in it as often as its weight says). Held-out teams (rl/teams_info.json) stay out, so evaluations remain fair, and so
do the teams people built in the game (league "mine").
Standard library and the ratings only (no torch)."""
import json
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPEATS = 20          # the closest team appears this often in the list, the farthest at least once


def held_out():
    try:
        return {t["id"] for t in json.load(open(os.path.join(ROOT, "rl", "teams_info.json"))) if t.get("held_out")}
    except (OSError, ValueError):
        return set()


def team_ratings(size):
    """{team id: Elo} of every placed team that can play `size` (players per side)."""
    from elo import api
    from soccer.game.data import database
    teams = database().teams
    out = {}
    for r in api.table(size):
        if r.get("entry") != "team" or not r["id"].startswith("team:") or not r.get("placed"):
            continue
        tid = r["id"][5:]
        if tid in teams and teams[tid].can_play(size) and teams[tid].league != "mine":
            out[tid] = float(r["elo"])
    return out


def net_level(start, size, tag=""):
    """The net's level at `size` on the team scale (the pool is teams, and player Elo is another scale, docs/ratings.md): the
    team Elo of a placed team that is five copies of the start net's player (e.g. RL Team 5), else the runner's estimate of the
    start net when it was made as five copies against teams (before 2026-11-29; a pickup estimate is player Elo), else None
    (the median team)."""
    if start and start not in ("scratch",):
        stem = os.path.splitext(os.path.basename(start))[0]
        try:
            from elo import api
            from soccer.game.data import database
            teams = database().teams
            for r in api.table(size):
                t = teams.get(r["id"][5:]) if r.get("entry") == "team" and r.get("placed") else None
                if t and t.net_model and os.path.splitext(os.path.basename(t.net_model))[0] == stem:
                    return float(r["elo"])
        except Exception:
            pass
    try:
        from soccer.paths import EXP
        with open(os.path.join(EXP, "elo_estimates.jsonl")) as f:
            est = [json.loads(l) for l in f if l.strip()]
        e0 = [e for e in est if e.get("tag") == tag and e.get("update") == 0 and e.get("size", 5) == size
              and not str(e.get("protocol", "")).startswith("estimate/pickup")]
        if e0:
            return float(e0[-1]["elo"])
    except (OSError, ValueError):
        pass
    return None


def elo_pool(size, level, sigma):
    """(pool list, info): team ids repeated by the weight exp(-((elo - level) / sigma)^2 / 2), every team at least once.
    level None: the median team rating (so the pool still covers every level)."""
    rat = {t: e for t, e in team_ratings(size).items() if t not in held_out()}
    if not rat:
        return [], {"teams": 0}
    if level is None:
        vals = sorted(rat.values())
        level = vals[len(vals) // 2]
    w = {t: math.exp(-0.5 * ((e - level) / sigma) ** 2) for t, e in rat.items()}
    top = max(w.values())
    reps = {t: max(1, int(round(REPEATS * x / top))) for t, x in w.items()}
    pool = [t for t in sorted(reps) for _ in range(reps[t])]
    near = sorted(rat, key=lambda t: abs(rat[t] - level))[:5]
    return pool, {"teams": len(rat), "level": round(level), "sigma": sigma, "entries": len(pool),
                  "nearest": [(t, round(rat[t])) for t in near]}


def league_models(size, n, exclude=()):
    """The models of this machine's n strongest placed net players of `size` (player Elo, docs/ratings.md), strongest first, as
    [(player id, Elo, model path)] (rl/selfplay.py --league: they fill --opp_models). Players whose model is not on this machine
    or is in `exclude` (paths) are skipped."""
    from elo import api
    from soccer.game.data import database
    players = database().players
    ex = {os.path.abspath(p) for p in exclude}
    out = []
    for r in api.table(size):
        if r.get("entry") != "player" or not r.get("placed") or not r["id"].startswith("player:"):
            continue
        pd = players.get(r["id"][7:])
        if pd is None or pd.kind != "net" or not pd.available:
            continue
        path = pd.model_path
        if os.path.abspath(path) in ex or any(os.path.abspath(path) == os.path.abspath(o) for _, _, o in out):
            continue
        out.append((pd.id, float(r["elo"]), path))
        if len(out) >= n:
            break
    return out


# ---- pickup training (rl/selfplay.py --pickup): the net as one player among random players near its own level ----------------

PICKUP_CUT = 2.5      # players further than this many sigmas from the level are left out
PICKUP_MIN = 24       # ... unless fewer than this many are left: then the nearest PICKUP_MIN (a match needs 9 strangers)


def player_pool(size):
    """[(player id, player Elo)] of every placed player of `size` that can play it on this machine (rule-based players and nets
    whose model is here), from this machine's ratings (elo/, docs/ratings.md): the players the ratings' pickups draw from."""
    from elo import api
    from soccer.game.data import database
    players = database().players
    out = []
    for r in api.table(size):
        if r.get("entry") != "player" or not r.get("placed") or not r["id"].startswith("player:"):
            continue
        pd = players.get(r["id"][7:])
        if pd is None or not pd.available or not pd.can_play(size):
            continue
        out.append((pd.id, float(r["elo"])))
    return out


def player_level(start, size, tag=""):
    """The net's level on the player scale: the mean of this run's last two pickup estimates (a resume), else the player Elo of
    the placed net player whose model is the start checkpoint (same file stem: a run's player copies its best checkpoint), else
    None (the pool's median)."""
    est = run_estimates(tag, size)
    if est:
        return sum(est[-2:]) / len(est[-2:])
    if not start or start == "scratch":
        return None
    stem = os.path.splitext(os.path.basename(start))[0]
    try:
        from elo import api
        from soccer.game.data import database
        players = database().players
        for r in api.table(size):
            if r.get("entry") != "player" or not r.get("placed") or not r["id"].startswith("player:"):
                continue
            pd = players.get(r["id"][7:])
            if pd is not None and pd.kind == "net" and os.path.splitext(os.path.basename(pd.model))[0] == stem:
                return float(r["elo"])
    except Exception:
        pass
    return None


def run_estimates(tag, size):
    """This run's pickup estimates (player Elo) in update order (exp/elo_estimates.jsonl), [] if none."""
    if not tag:
        return []
    try:
        from soccer.paths import EXP
        with open(os.path.join(EXP, "elo_estimates.jsonl")) as f:
            est = [json.loads(l) for l in f if l.strip()]
    except (OSError, ValueError):
        return []
    est = [e for e in est if e.get("tag") == tag and e.get("size", 5) == size and str(e.get("protocol", "")).startswith("estimate/pickup")]
    return [float(e["elo"]) for e in sorted(est, key=lambda e: e.get("update", 0))]


def pickup_weights(pool, level, sigma):
    """([(player id, weight)], info): every player of `pool` weighted exp(-((elo - level) / sigma)^2 / 2), those beyond
    PICKUP_CUT sigmas left out (but never fewer than the PICKUP_MIN nearest). level None: the pool's median."""
    if not pool:
        return [], {"players": 0}
    if level is None:
        vals = sorted(e for _, e in pool)
        level = vals[len(vals) // 2]
    near = sorted(pool, key=lambda x: abs(x[1] - level))
    keep = [x for x in near if abs(x[1] - level) <= PICKUP_CUT * sigma]
    if len(keep) < PICKUP_MIN:
        keep = near[:PICKUP_MIN]
    out = [(pid, max(1e-3, math.exp(-0.5 * ((e - level) / sigma) ** 2))) for pid, e in keep]
    elos = [e for _, e in keep]
    return out, {"level": round(level), "sigma": sigma, "players": len(out), "of": len(pool),
                 "elo_range": [round(min(elos)), round(max(elos))]}
