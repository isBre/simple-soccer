"""The Game's Ranked mode on the server: your own Elo per size (elo/ranked.py; docs/ratings.md "Your Elo (Ranked)").

  status()          per size: your rating, about how many matches until it is placed, your Elo after each match, the pending draw
  draw(size)        the match to play: the pending one of that size (a draw cannot be rerolled) or a new one, drawn near your Elo:
                    {"setup": a whole match setup for /ws/match, "preview": both sides, every player with Elo, kind, new}
  setup_of(rid)     the stored setup of a pending match (web/backend/session.py plays that one, never the page's copy)
  finish(rid, ...)  the match is over (played, or quit after the kickoff = a loss): stores it, returns your Elo before / after
  tracer(m), store_trace(rid, tracer)   what you did in the match (soccer/metrics): traced while it is played, analysed after
                    the whistle in the background, your seat's row stored in local/data.db rmetrics
  backfill()        the same from the recordings of ranked matches that have no row yet (python3 -m web.backend.ranked backfill)
  you(size)         your player page (the Game's #/game/players/you): your rating per size and how you play, the card of a
                    rated player (elo/metrics.py outside_card) with percentiles against that size's players

A ranked match is a pickup like the rated ones (elo.PITCH, draws allowed, no varied kickoffs), rk.SECONDS long, with you on one seat
of a random side.
Nothing here writes local/elo.db: the bots' ratings never see your matches."""
import json
import os
import random
import threading
import time

import elo
from elo import ranked as rk
from soccer.game import datadb
from web.backend import api

YOU = "you"
YOU_NAME = "You"
# your percentiles and style are shown from this many traced ranked matches: a ranked match lasts twice a rated pickup, so about
# the play time of the MIN_MATCHES pickups a rated player needs (elo/metrics.py)
YOU_MIN_MATCHES = 15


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


# ---------------------------------------------------------------- what you did (soccer/metrics)
def tracer(m):
    """A Tracer on a ranked match (soccer/metrics/trace.py): call its after(state_before) after every step. None if it cannot be
    made (the match is played the same without it)."""
    try:
        from soccer.metrics.trace import Tracer
        return Tracer(m)
    except Exception as e:                                  # noqa: BLE001
        print("ranked: no metrics for this match (%s: %s)" % (type(e).__name__, e), flush=True)
        return None


def _keep(rid, r, source):
    """Stores your seat's row of an analysed match (soccer/metrics/analyze.py analyze) for ranked match rid; False without it."""
    from elo import db
    row = datadb.ranked_get(rid)
    me = next((p for p in r.get("players", ()) if p.get("id") == YOU), None)
    if row is None or me is None:
        return False
    nums = {c: me.get(c, 0) for c in db.metric_columns()}
    datadb.rmetrics_add(rid, r["version"], row["size"], r["play_ticks"], nums, me.get("heat"), source)
    return True


def _analyse_trace(rid, tr):
    try:
        from soccer.metrics.analyze import analyze
        _keep(rid, analyze(tr.finish()), "live")
    except Exception as e:                                  # noqa: BLE001  a metrics bug never costs a result
        print("ranked: match metrics failed (%s: %s)" % (type(e).__name__, e), flush=True)


def store_trace(rid, tr):
    """After the whistle (or a quit): analyses the traced match in the background and stores what you did."""
    if rid is not None and tr is not None:
        threading.Thread(target=_analyse_trace, args=(rid, tr), daemon=True, name="ranked-metrics").start()


_fill_lock = threading.Lock()
_filled = set()                   # metrics versions this process already filled from the recordings


def backfill(log=None, redo=False):
    """Analyses the recordings of played (or quit) ranked matches that have no metrics of the current version yet (the matches
    before live tracing, or one whose analysis failed); returns how many it stored. redo: also those analysed from a recording before,
    after a fix in how recordings are read."""
    from soccer.metrics.analyze import analyze
    from soccer.metrics.defs import METRICS_VERSION
    from soccer.metrics.trace import from_recording
    from soccer.paths import recordings_dir
    done = 0
    for rid, f in datadb.rmetrics_missing(METRICS_VERSION, redo=redo):
        path = f if os.path.isabs(f) else os.path.join(recordings_dir(), f)
        try:
            done += bool(_keep(rid, analyze(from_recording(path)), "recording"))
        except Exception as e:                              # noqa: BLE001  a missing or broken recording: that match stays out
            if log:
                log("ranked %d: %s (%s: %s)" % (rid, f, type(e).__name__, e))
    return done


def _fill_once():
    from soccer.metrics.defs import METRICS_VERSION
    with _fill_lock:
        if METRICS_VERSION in _filled:
            return
        _filled.add(METRICS_VERSION)
        try:
            backfill()
        except Exception as e:                              # noqa: BLE001
            print("ranked: could not analyse the recordings (%s: %s)" % (type(e).__name__, e), flush=True)


def you(size=None):
    """Your player page: {"size", "sizes": {n: your rating (status) + "traced": matches with metrics}, "card": the card of a rated
    player (elo/metrics.py card) for that size with "heat", or None without traced matches}. Size: the one asked, else the size
    with the most traced matches, else the last one played."""
    from elo import metrics
    from soccer.metrics.defs import METRICS_VERSION
    _fill_once()
    st = status()
    rows = {n: datadb.rmetrics_rows(n, METRICS_VERSION) for n in elo.SIZES}
    sizes = {str(n): {**st["sizes"][str(n)], "traced": len(rows[n])} for n in elo.SIZES}
    if size not in elo.SIZES:
        most = max(elo.SIZES, key=lambda n: (len(rows[n]), sizes[str(n)]["games"]))
        size = most if rows[most] or sizes[str(most)]["games"] else (st["last_size"] or 5)
    mine = rows[size]
    card = metrics.outside_card(size, [(x["play_ticks"], x["row"]) for x in mine], eid=YOU, name=YOU_NAME,
                                min_matches=YOU_MIN_MATCHES) if mine else None
    if card is not None:
        card["heat"] = metrics.heat_of(x["heat"] for x in mine)
        card["grade"] = metrics.outside_grade(size, [(x["row"], x["gf"], x["ga"]) for x in mine if x["gf"] is not None and x["ga"] is not None])
    return {"size": size, "sizes": sizes, "card": card, "min_matches": YOU_MIN_MATCHES}


if __name__ == "__main__":
    import sys
    if sys.argv[1:] in (["backfill"], ["backfill", "--redo"]):
        n = backfill(log=print, redo="--redo" in sys.argv)
        print("ranked: stored the metrics of %d match%s from their recordings" % (n, "" if n == 1 else "es"))
    else:
        print("usage: python3 -m web.backend.ranked backfill [--redo]")
