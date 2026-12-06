"""The Game's Ranked mode on the server: your own Elo per size (elo/ranked.py; docs/ratings.md "Your Elo (Ranked)").

  status()          per size: your rating, about how many matches until it is placed, your Elo after each match, the pending draw
  draw(size)        the match to play: the pending one of that size (a draw cannot be rerolled) or a new one, drawn near your Elo:
                    {"setup": a whole match setup for /ws/match, "preview": both sides, every player with Elo, kind, new}
  setup_of(rid)     the stored setup of a pending match (web/backend/session.py plays that one, never the page's copy)
  finish(rid, ...)  the match is over (played, or quit after the kickoff = a loss): stores it, returns your Elo before / after

A ranked match is a pickup like the rated ones (elo.PITCH, draws allowed, no varied kickoffs), rk.SECONDS long, with you on one seat
of a random side.
Nothing here writes local/elo.db: the bots' ratings never see your matches."""
import json
import random
import time

import elo
from elo import ranked as rk
from soccer.game import datadb
from web.backend import api

YOU = "you"
YOU_NAME = "You"


def _round(x):
    return {"elo": round(x["elo"]), "pm": round(1.96 * x["se"]), "games": x["games"], "w": x["w"], "d": x["d"], "l": x["l"],
            "placed": x["placed"], "to_go": x["to_go"], "stale": x["stale"],
            "agf": x.get("gf"), "aga": x.get("ga")}


def rating(size, rows=None):
    """Your rating of a size (elo/ranked.py rating) from the stored matches."""
    return rk.rating(rows if rows is not None else datadb.ranked_rows(size), size)


def status():
    rows = datadb.ranked_rows()
    out, last = {}, None
    for n in elo.SIZES:
        mine = [x for x in rows if x["size"] == n]
        done = [x for x in mine if x["status"] in ("played", "quit")]
        r = _round(rating(n, mine)) if done else {"elo": None, "pm": None, "games": 0, "w": 0, "d": 0, "l": 0, "placed": False,
                                                  "to_go": rk.matches_to_go(elo.PRIOR_SD, n), "stale": 0, "agf": None, "aga": None}
        r["history"] = [{"t": x["played_at"], "elo": x["elo_after"], "pm": x["pm_after"], "gf": x["gf"], "ga": x["ga"],
                         "status": x["status"]} for x in done if x["elo_after"] is not None][-60:]
        r["pending"] = any(x["status"] == "pending" for x in mine)
        out[str(n)] = r
        if done and (last is None or (done[-1]["played_at"] or "") > (last[1] or "")):
            last = (n, done[-1]["played_at"])
    return {"sizes": out, "last_size": last[0] if last else None, "rules": {"pitch": elo.PITCH, "seconds": int(rk.SECONDS)}}


def _players_of(row):
    return row["mates"].split(",") if row["mates"] else [], row["opps"].split(",") if row["opps"] else []


def _still_valid(row, r):
    """A pending draw can still be played: every player of it is still in the ratings with the same brain."""
    ents = r.ros.entries
    ids = [i for side in _players_of(row) for i in side]
    shas = [s for s in (row["mates_sha"] + "," + row["opps_sha"]).split(",") if s]
    return len(ids) == len(shas) and all(("player:" + i) in ents and ents["player:" + i].sha == s for i, s in zip(ids, shas))


def _preview(setup, by, side):
    """Both sides for the page: team looks and every player (in line-up order) with Elo, ± and kind; yours marked."""
    sides = []
    for t, key in enumerate(("home", "away")):
        d = setup[key]
        players = []
        for k, pid in enumerate(d["lineup"][:setup["size"]]):
            if t == side and k == setup["guest"]["slot"]:
                players.append({"you": True, "name": YOU_NAME})
                continue
            x = by.get(pid) or {"id": pid, "name": pid, "kind": "", "elo": None, "pm": None, "new": False, "placed": False}
            players.append({k2: x.get(k2) for k2 in ("id", "name", "kind", "elo", "pm", "new", "placed")})
        info = api.temp_team_info(d)                     # the page's team fields (crest, name, colours) for the match and its report
        info["plays"] = "A ranked pickup side."
        sides.append({"info": info, "players": players, "you": t == side})
    return sides


def draw(size, rng=None):
    size = int(size)
    if size not in elo.SIZES:
        raise ValueError("size must be 1 to 5")
    from elo import api as elo_api
    r = elo_api.ratings(size)
    by = {x["id"]: x for x in rk.pool(size, r)}
    row = datadb.ranked_pending(size)
    if row and not _still_valid(row, r):                 # a player of it changed or left since the draw: it cannot be played
        datadb.ranked_finish(row["id"], "void", 0, 0)
        row = None
    if row is None:
        rng = rng or random.Random()
        rows = datadb.ranked_rows(size)
        me = rk.rating(rows, size, r) if rows else None
        level = me["elo"] if me and me["games"] else elo.BASE
        d = rk.draw(size, level, rng, r)
        side, slot = d["side"], d["slot"]
        mates, opps = [x["id"] for x in d["mates"]], [x["id"] for x in d["opps"]]
        stand_in = next((x["id"] for x in by.values() if x["kind"] == "rules" and x["id"] not in mates + opps), (mates or opps)[0])   # your spot's body (a person plays it)
        mine = mates[:slot] + [stand_in] + mates[slot:]
        a = api.random_identity(rng)
        b = api.random_identity(rng, {a["name"]})
        teams = [{"id": "ranked_%d" % side, **a, "lineup": mine, "league": api.RANDOM_LEAGUE},
                 {"id": "ranked_%d" % (1 - side), **b, "lineup": opps, "league": api.RANDOM_LEAGUE}]
        if side == 1:
            teams.reverse()
        setup = {"home": teams[0], "away": teams[1], "pitch": elo.PITCH, "size": size, "duration": rk.SECONDS,
                 "seed": rng.randrange(2 ** 31 - 1), "allow_draw": True, "varied_kickoffs": False,
                 "control": "single", "human_team": side, "player": str(slot),
                 "humans": [{"team": side, "control": "single", "player": str(slot)}],
                 "guest": {"team": side, "slot": slot, "name": YOU_NAME, "id": YOU}}
        rid = datadb.ranked_add({"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "size": size, "status": "pending", "side": side, "slot": slot,
                                 "mates": ",".join(mates), "mates_sha": ",".join(by[i]["sha"] for i in mates),
                                 "opps": ",".join(opps), "opps_sha": ",".join(by[i]["sha"] for i in opps),
                                 "seed": setup["seed"], "engine": elo.ENGINE, "elo_before": me["elo"] if me and me["games"] else None,
                                 "setup": json.dumps(setup)})
        row = datadb.ranked_get(rid)
    setup = {**json.loads(row["setup"]), "duration": rk.SECONDS, "ranked": row["id"]}
    return {"id": row["id"], "size": size, "side": row["side"], "setup": setup, "preview": _preview(setup, by, row["side"]),
            "rules": {"pitch": elo.PITCH, "seconds": int(rk.SECONDS)}}


def setup_of(rid):
    """The stored setup of a pending ranked match (with "ranked": its id), or None (unknown, already played or quit)."""
    try:
        row = datadb.ranked_get(int(rid))
    except (TypeError, ValueError):
        return None
    if not row or row["status"] != "pending":
        return None
    return {**json.loads(row["setup"]), "duration": rk.SECONDS, "ranked": row["id"]}


def finish(rid, scores, quit=False):
    """Stores the end of a ranked match: `scores` [home, away] as they stand; quit = you left after the kickoff (a loss). Returns
    {"status", "gf", "ga", "before", "after", "pm", "delta"} (before / after: your Elo of that size; before None when you had
    none) or None if the match was not pending."""
    row = datadb.ranked_get(int(rid))
    if not row or row["status"] != "pending":
        return None
    size, side = row["size"], row["side"]
    gf, ga = (scores[0], scores[1]) if side == 0 else (scores[1], scores[0])
    prev = [x for x in datadb.ranked_rows(size) if x["status"] in ("played", "quit")]
    before = rating(size, prev) if prev else None
    status_ = "quit" if quit else "played"
    if not datadb.ranked_finish(rid, status_, gf, ga):
        return None
    after = rating(size)
    datadb.ranked_elo_after(rid, round(after["elo"], 1), round(1.96 * after["se"], 1))
    b = round(before["elo"]) if before and before["games"] else None
    return {"status": status_, "size": size, "gf": int(gf), "ga": int(ga), "before": b, "after": round(after["elo"]),
            "pm": round(1.96 * after["se"]), "delta": None if b is None else round(after["elo"]) - b,
            "games": after["games"], "to_go": after["to_go"]}
