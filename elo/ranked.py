"""Ranked: a person's own Elo, per size, on the scale of player Elo (docs/ratings.md "Your Elo (Ranked)").

A ranked match is a pickup like the rated ones (the arena, draws allowed, no varied kickoffs) but SECONDS long (the user's choice,
2026-12-06: a rated pickup is DURATION = 90 s), with the person on one seat:
the 2N-1 others are players drawn near the person's current Elo (near_weights, the pickup draw of RL training), every available
player of the size, a net promoted a minute ago included (the roster follows local/players/nets). The person's Elo is fitted
alone against everyone else's *current* ratings held fixed (summarise: the same fit as a training checkpoint's estimate), so it
never moves a bot's rating (runs are judged by those) and follows them as they settle. The matches are kept in local/data.db
(soccer/game/datadb.py `ranked`); a match whose players' brains changed (brain_sha) or that was played under another ENGINE no
longer counts, as everywhere in the ratings. A quit counts as a loss.

  near_weights(pool, level, sigma)   [(player id, weight)]: exp(-((elo - level) / sigma)^2 / 2), the far ones left out
  summarise(games, r, size)          one strength fitted against fixed ratings: {elo, se, lo, hi, gf, ga, games, w, d, l, ...}
  est_matches(ci, size)              about how many pickups pin one player of a side of `size` to ±ci
  pool(size) / draw(size, level)     who may be drawn (with the Elo they are matched by) / one match's sides
  rating(rows, size)                 the person's rating of a size from their stored matches"""
import json
import math
import os
import random
import time

from . import BASE, ENGINE, K, PLAYER_CI, model

PICKUP_CUT = 2.5      # players further than this many sigmas from the level are left out
PICKUP_MIN = 24       # ... unless fewer than this many are left: then the nearest PICKUP_MIN (a match needs 9 strangers)
SIGMA = 150.0         # how near the others are drawn (Elo; rl/selfplay_args.py --pickup_sigma)
SECONDS = 180.0       # a ranked match lasts 3 minutes (the user, 2026-12-06)
NEW_DAYS = 7          # a player promoted this recently (or not placed yet) is shown as new


def near_weights(pool, level, sigma):
    """([(player id, weight)], info): every player of `pool` [(id, elo)] weighted exp(-((elo - level) / sigma)^2 / 2), those
    beyond PICKUP_CUT sigmas left out (but never fewer than the PICKUP_MIN nearest). level None: the pool's median."""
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


def summarise(games, r, size, scores=None):
    """One strength fitted from pickups it played with everyone else's ratings held fixed. games: [(mates, opps, gf, ga)]
    (player entry ids; gf / ga: goals of its side); r: elo.api.Ratings of the size; scores: the result of each game (default:
    from the goals). Its Elo (logit of a match = (x + mates - opps) / N on the pinned scale) and its attack / defence (a side's
    are the mean of its players')."""
    rat, gm, w = r.rat, r.gm, 1.0 / size
    th = {i: (v["elo"] - BASE) / K for i, v in rat.items()}
    offs = [(sum(th[m] for m in mates) - sum(th[o] for o in opps)) * w for mates, opps, _, _ in games]
    if scores is None:
        scores = [1.0 if gf > ga else 0.5 if gf == ga else 0.0 for _, _, gf, ga in games]
    elo, se = model.rating_with_offsets(offs, scores, w)
    n = len(games)
    nw = sum(1 for s in scores if s == 1.0)
    nd = sum(1 for s in scores if s == 0.5)
    adj = {"gf": None, "ga": None, "gf_se": None, "ga_se": None}
    if n:
        att = model.strength_vs_fixed([gm["mu"] + w * (sum(gm["att"][m][0] for m in mates) - sum(gm["def"][o][0] for o in opps)) for mates, opps, _, _ in games],
                                      [gf for _, _, gf, _ in games], +1, w)
        dfn = model.strength_vs_fixed([gm["mu"] + w * (sum(gm["att"][o][0] for o in opps) - sum(gm["def"][m][0] for m in mates)) for mates, opps, _, _ in games],
                                      [ga for _, _, _, ga in games], -1, w)
        adj = model.adjusted_goals(gm, att, dfn, w=w)
    return {"elo": round(elo, 1), "se": round(se, 1), "lo": round(elo - 1.96 * se, 1), "hi": round(elo + 1.96 * se, 1),
            **{k: (round(v, 3) if v is not None else None) for k, v in adj.items()},
            "games": n, "w": nw, "d": nd, "l": n - nw - nd,
            "raw_gf": round(sum(g[2] for g in games) / n, 3) if n else None, "raw_ga": round(sum(g[3] for g in games) / n, 3) if n else None}


def est_matches(ci, size, draws=0.37):
    """About how many pickups it takes to estimate one player of a side of `size` to ±ci (95%): a match tells (1/N)^2 p(1-p) about
    it (p ~ 1/2, a draw a little less)."""
    info = (1.96 * K / ci) ** 2
    return int(math.ceil(info / ((1.0 / size) ** 2 * 0.25 * (1 - draws / 2))))


def matches_to_go(se, size, ci=PLAYER_CI):
    """About how many more matches until the 95% interval is within ±ci (0: already there). Information adds up: the prior's
    plus each match's."""
    if 1.96 * se <= ci:
        return 0
    have = (K / se) ** 2 if se > 0 else 0.0
    need = (1.96 * K / ci) ** 2
    per = (1.0 / size) ** 2 * 0.25 * (1 - 0.37 / 2)
    return int(math.ceil(max(0.0, need - have) / per))


# ---------------------------------------------------------------- who may be drawn
_est_cache = {}


def _run_estimates(size):
    """{run: its latest estimated Elo of `size`} from the Lab's estimates (exp/elo_estimates.jsonl), re-read when it changes."""
    try:
        from soccer.paths import EXP
        path = os.path.join(EXP, "elo_estimates.jsonl")
        mt = os.path.getmtime(path)
    except (OSError, ImportError):
        return {}
    hit = _est_cache.get(path)
    if not hit or hit[0] != mt:
        rows = []
        try:
            with open(path) as f:
                for line in f:
                    try:
                        rows.append(json.loads(line))
                    except ValueError:
                        pass
        except OSError:
            pass
        hit = (mt, rows)
        _est_cache[path] = hit
    out = {}
    for e in hit[1]:
        if e.get("size", 5) == size and str(e.get("protocol", "")).startswith("estimate/pickup") and e.get("run") and e.get("elo") is not None:
            out[e["run"]] = float(e["elo"])      # in file order: the latest one wins
    return out


def pool(size, r=None):
    """[{id, name, kind, elo, pm, placed, level, new, sha}] of every player who can play `size` on this machine (rule-based and
    nets, hidden ones and nets whose model is missing are not in the roster). `level` is the Elo it is matched by: its rating
    once placed; before that its run's latest estimate during training if there is one, else its rating so far."""
    from . import api
    r = r or api.ratings(size)
    est = None
    today = time.time()
    out = []
    for eid in r.ros.players_at(size):
        e, x = r.ros.entries[eid], r.rat[eid]
        p = e.players[0]
        origin = p.origin or {}
        level = x["elo"]
        if not x["placed"]:
            if est is None:
                est = _run_estimates(size)
            if origin.get("run") in est:
                level = est[origin["run"]]
        made = origin.get("updated") or origin.get("made")
        fresh = False
        if made:
            try:
                fresh = today - time.mktime(time.strptime(str(made)[:10], "%Y-%m-%d")) < NEW_DAYS * 86400
            except ValueError:
                pass
        out.append({"id": e.pid, "eid": eid, "name": e.name, "kind": e.sub, "elo": round(x["elo"]), "pm": round(1.96 * x["se"]),
                    "placed": bool(x["placed"]), "level": float(level), "new": fresh or not x["placed"], "sha": e.sha})
    return out


def draw(size, level, rng=None, r=None, sigma=SIGMA):
    """One ranked match: {"mates": [...], "opps": [...]} (pool() rows: N-1 teammates and N opponents, 2N-1 distinct players
    drawn near `level` by near_weights), "side" (0 home / 1 away: the person's), "slot" (their spot in their side's line-up)."""
    rng = rng or random.Random()
    rows = pool(size, r)
    if len(rows) < 2 * size - 1:
        raise ValueError("too few players of %dv%d for a ranked match" % (size, size))
    by = {x["id"]: x for x in rows}
    weights, _ = near_weights([(x["id"], x["level"]) for x in rows], level, sigma)
    ids, wts, chosen = [i for i, _ in weights], [w for _, w in weights], []
    while len(chosen) < 2 * size - 1:                      # distinct, by weight (rl/env.py _draw_players)
        k = rng.choices(range(len(ids)), weights=wts)[0]
        chosen.append(ids.pop(k))
        wts.pop(k)
    rng.shuffle(chosen)
    return {"mates": [by[i] for i in chosen[:size - 1]], "opps": [by[i] for i in chosen[size - 1:]],
            "side": rng.randrange(2), "slot": rng.randrange(size)}


# ---------------------------------------------------------------- the person's rating
def games_of(rows, r):
    """(games, scores) of the stored matches that still count: played under this ENGINE, every player still in the ratings
    of the size with the same brain. games as summarise() takes them."""
    rat, ents = r.rat, r.ros.entries
    games, scores = [], []
    for x in rows:
        if x["status"] not in ("played", "quit") or x["engine"] != ENGINE:
            continue
        mates, opps = _ids(x["mates"]), _ids(x["opps"])
        shas = _ids(x["mates_sha"]) + _ids(x["opps_sha"])
        eids = ["player:" + i for i in mates + opps]
        if len(shas) != len(eids) or any(e not in rat or e not in ents or ents[e].sha != s for e, s in zip(eids, shas)):
            continue
        gf, ga = int(x["gf"] or 0), int(x["ga"] or 0)
        games.append((eids[:len(mates)], eids[len(mates):], gf, ga))
        scores.append(0.0 if x["status"] == "quit" else 1.0 if gf > ga else 0.5 if gf == ga else 0.0)
    return games, scores


def _ids(s):
    return [i for i in (s or "").split(",") if i]


def rating(rows, size, r=None):
    """The person's rating of a size from their stored matches (datadb.ranked_rows): summarise() over the ones that still count,
    plus `placed` (95% interval within ±PLAYER_CI), `to_go` (about how many more matches until it is) and `stale` (stored
    matches that no longer count). With no match: the prior (BASE ± PRIOR_SD)."""
    from . import api
    r = r or api.ratings(size)
    games, scores = games_of(rows, r)
    out = summarise(games, r, size, scores)
    out["placed"] = 1.96 * out["se"] <= PLAYER_CI
    out["to_go"] = matches_to_go(out["se"], size)
    out["stale"] = sum(1 for x in rows if x["status"] in ("played", "quit")) - len(games)
    return out
