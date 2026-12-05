"""Become a Legend: one person plays one player through seasons. A career is plain JSON (the browser keeps it, like a tournament);
the functions here take it, change it and return it. The web back end (web/backend/routes.py career) plays the matches.

  World      the teams that can play 5v5, ranked by their 5v5 team Elo, in 4 divisions of 8 (division 0 is the top one); or 32
             random teams made up for the career (web/backend/routes.py: "teams", their dicts, ranked by their players' Elo). Every
             season is home and away (14 matchdays); the top 2 of a division go up and the bottom 2 go down.
  You        a name, a face (web/draw.js) and a role (forward, midfield, defence: a kickoff spot of the 5v5 line-up). You take that
             spot in your club's line-up under your name (the setup's "guest") and play it yourself (or let the AI play it: "sim").
  Matchday   your match is played live (or simulated); the other matches of your division are simulated by the match core, the
             other divisions get quick results from the teams' Elo (quick_result), so a matchday takes seconds.
  Rating     every match of yours gets a rating 3.0-10.0 (match_rating: goals, assists, key passes, defending, the result).
  Reputation 0-100, moved by your ratings (more in higher divisions) and by trophies; clubs make offers in the transfer windows
             (after matchday 7 and at the end of a season) from the divisions your reputation reaches.
  Legend     points for goals, assists, trophies and seasons in the top division climb a ladder of titles (TITLES).

  create(...)        a new career               view(c)                what the pages show
  my_fixture(c)      your unplayed match index  setup_for(c, i, you)   the match setup of fixture i (you: you play it)
  record(c, i, res)  stores a result             finish_round(c)        after every match of the matchday: windows, season end
  accept(c, club)    takes an offer              decline(c)             stays           next_season(c)   the new season
"""
import math
import random

from .data import default_formation, formation_slots

DIVISIONS = ["Top Division", "Second Division", "Third Division", "Fourth Division"]
PER_DIV, UP, SIZE = 8, 2, 5
ROLES = {"fwd": ("Forward", "FWD"), "mid": ("Midfielder", "MID"), "def": ("Defender", "DEF")}
TITLES = [(0, "Rookie"), (40, "Pro"), (120, "Star"), (250, "Icon"), (450, "Legend")]
MID_WINDOW = 7                       # the transfer window after this matchday (and at the end of every season)
TITLE_POINTS = [30, 15, 8, 5]        # winning division 0..3
YOU = "you"


def _rng(c, *parts):
    return random.Random("%d/%s" % (c["seed"], "/".join(str(p) for p in parts)))


def role_slot(role):
    """The kickoff spot of the 5v5 line-up a role takes (data/formations.json)."""
    line = ROLES.get(role, ROLES["fwd"])[1]
    spots = formation_slots(default_formation(SIZE))
    return next((i for i, s in enumerate(spots) if s[0] == line), len(spots) - 1)


def _round_robin(ids):
    teams = list(ids)
    if len(teams) % 2:
        teams.append("")
    n, out = len(teams), []
    for r in range(n - 1):
        pairs = []
        for i in range(n // 2):
            a, b = teams[i], teams[n - 1 - i]
            if a and b:
                pairs.append([a, b] if (r + i) % 2 == 0 else [b, a])
        out.append(pairs)
        teams.insert(1, teams.pop())
    return out


def season_rounds(c):
    """Every division's double round robin (8 per division: 14 matchdays), the second half mirrored. Also Become a Coach's."""
    per_div = []
    for d, ids in enumerate(c["divisions"]):
        order = list(ids)
        _rng(c, "order", c["season"], d).shuffle(order)
        rr = _round_robin(order)
        per_div.append(rr + [[[b, a] for a, b in pairs] for pairs in rr])
    n = max(len(x) for x in per_div)
    return [{"name": "Matchday %d" % (k + 1), "fixtures": [
        {"div": d, "home": a, "away": b, "played": False, "hg": 0, "ag": 0, "goals": []}
        for d, rounds in enumerate(per_div) if k < len(rounds) for a, b in rounds[k]]} for k in range(n)]


def create(you, team_elos, seed, pitch="arena", duration=120.0):
    """A new career. you: {"name", "face": {traits}, "role"}; team_elos: {team id: 5v5 Elo} of every team that can play 5v5 (the
    strongest 32 make the world); you start at one of the 3 weakest clubs of the bottom division."""
    ranked = sorted(team_elos, key=lambda i: (-team_elos[i], i))
    per = min(PER_DIV, len(ranked) // len(DIVISIONS))
    if per < 4:
        raise ValueError("a career needs at least %d teams that can play 5v5" % (4 * len(DIVISIONS)))
    ranked = ranked[:per * len(DIVISIONS)]
    role = you.get("role") if you.get("role") in ROLES else "fwd"
    c = {"version": 1, "seed": int(seed), "you": {"name": str(you.get("name") or "You")[:32], "face": dict(you.get("face") or {}), "role": role},
         "slot": role_slot(role), "pitch": pitch, "duration": float(duration), "size": SIZE,
         "elo": {i: float(team_elos[i]) for i in ranked}, "divisions": [ranked[d * per:(d + 1) * per] for d in range(len(DIVISIONS))],
         "season": 1, "round_index": 0, "rounds": [], "season_over": False, "retired": False,
         "rep": 10.0, "legend": 0, "window": "", "offers": [], "contract": 2,
         "me": _blank_stats(), "log": [], "history": [], "trophies": [], "scorers": {}, "ends": None}
    bottom = c["divisions"][-1][-3:]
    c["club"] = bottom[_rng(c, "club").randrange(len(bottom))]
    c["rounds"] = season_rounds(c)
    return c


def _blank_stats():
    return {"apps": 0, "goals": 0, "assists": 0, "shots": 0, "key_passes": 0, "tackles": 0, "interceptions": 0, "rating_sum": 0.0,
            "best": 0.0, "w": 0, "d": 0, "l": 0}


# ------------------------------------------------------------------ queries

def division_of(c, team):
    return next((d for d, ids in enumerate(c["divisions"]) if team in ids), len(c["divisions"]) - 1)


def current_round(c):
    return c["rounds"][min(c["round_index"], len(c["rounds"]) - 1)]


def my_fixture(c):
    """Index of your club's unplayed match in the current matchday, or None."""
    if c["season_over"] or c["retired"]:
        return None
    for i, f in enumerate(current_round(c)["fixtures"]):
        if not f["played"] and c["club"] in (f["home"], f["away"]):
            return i
    return None


def pending(c):
    return [] if c["season_over"] else [i for i, f in enumerate(current_round(c)["fixtures"]) if not f["played"]]


def setup_for(c, i, you=True):
    """The match setup of fixture i (web/backend/api.py config). Your club's match always carries you as the guest of your spot;
    with you=True you play it (one player, that spot)."""
    f = current_round(c)["fixtures"][i]
    s = {"home": f["home"], "away": f["away"], "pitch": c["pitch"], "size": c["size"], "duration": c["duration"],
         "seed": (c["seed"] * 7919 + c["season"] * 1009 + c["round_index"] * 37 + i) % 2147483647, "allow_draw": True, "control": "none"}
    if c["club"] in (f["home"], f["away"]):
        side = 0 if f["home"] == c["club"] else 1
        s["guest"] = {"team": side, "slot": c["slot"], "name": c["you"]["name"], "id": YOU}
        if you:
            s.update(control="single", human_team=side, player=str(c["slot"]),
                     humans=[{"team": side, "control": "single", "player": str(c["slot"])}])
    return s


def standings(c, div):
    rows = {i: {"id": i, "p": 0, "w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0, "gd": 0, "pts": 0} for i in c["divisions"][div]}
    for r in c["rounds"]:
        for f in r["fixtures"]:
            if f["played"] and f["div"] == div:
                _add(rows[f["home"]], f["hg"], f["ag"])
                _add(rows[f["away"]], f["ag"], f["hg"])
    return sorted(rows.values(), key=lambda a: (-a["pts"], -a["gd"], -a["gf"], a["id"]))


def _add(row, gf, ga):
    row["p"] += 1
    row["gf"] += gf
    row["ga"] += ga
    row["gd"] = row["gf"] - row["ga"]
    if gf > ga:
        row["w"] += 1
        row["pts"] += 3
    elif gf == ga:
        row["d"] += 1
        row["pts"] += 1
    else:
        row["l"] += 1


def title(points, titles=TITLES):
    """(title, points of the next title or None) on a ladder of (points, title) (Become a Coach has its own)"""
    cur, nxt = titles[0][1], None
    for k, (p, name) in enumerate(titles):
        if points >= p:
            cur = name
            nxt = titles[k + 1][0] if k + 1 < len(titles) else None
    return cur, nxt


def top_scorers(c, div, n=8):
    rows = [r for r in c["scorers"].get(str(div), {}).values() if r["goals"] > 0]
    return sorted(rows, key=lambda r: (-r["goals"], -r["assists"], r["name"]))[:n]


def view(c):
    """Everything the career pages show, derived from the career."""
    div = division_of(c, c["club"])
    me = c["me"]
    t, nxt = title(c["legend"])
    return {"round_name": current_round(c)["name"], "round_index": c["round_index"], "rounds": len(c["rounds"]), "my_fixture": my_fixture(c),
            "pending": len(pending(c)), "division": div, "division_name": DIVISIONS[div], "divisions": DIVISIONS,
            "tables": [standings(c, d) for d in range(len(c["divisions"]))], "up": UP,
            "avg": round(me["rating_sum"] / me["apps"], 2) if me["apps"] else None, "title": t, "next_title": nxt,
            "role": ROLES[c["you"]["role"]][0], "scorers": top_scorers(c, div)}


# ------------------------------------------------------------------ updates

def match_rating(p, gf, ga):
    """A match rating 3.0-10.0 from a player's statistics (a row of the match result's "players") and the score."""
    r = (6.0 + 1.0 * p.get("goals", 0) + 0.7 * p.get("assists", 0) + 0.25 * p.get("key_passes", 0)
         + 0.15 * (p.get("tackles", 0) + p.get("interceptions", 0) + p.get("blocks", 0)) + 0.1 * p.get("dribbles", 0)
         + 0.08 * p.get("shots_on_target", 0) + 0.02 * p.get("passes_ok", 0) - 0.05 * p.get("passes_failed", 0)
         + (0.4 if gf > ga else -0.4 if gf < ga else 0.0) + 0.05 * max(-4, min(4, gf - ga)))
    return round(max(3.0, min(10.0, r)), 1)


def quick_result(c, f, k):
    """A scoreline from the two teams' Elo (the other divisions' matches): Poisson goals around a total that scales with the
    match length, shared by the expected score."""
    rng = _rng(c, "quick", c["season"], c["round_index"], k)
    eh, ea = c["elo"].get(f["home"], 1500.0) + 25.0, c["elo"].get(f["away"], 1500.0)
    share = 1.0 / (1.0 + 10 ** ((ea - eh) / 400.0))
    total = 2.6 * max(0.5, c["duration"] / 120.0)

    def poisson(lam):
        L, k2, p = math.exp(-lam), 0, 1.0
        while True:
            p *= rng.random()
            if p <= L:
                return k2
            k2 += 1
    hg, ag = poisson(total * share), poisson(total * (1 - share))
    return {"teams": [f["home"], f["away"]], "scores": [hg, ag], "winner": 0 if hg > ag else 1 if ag > hg else -1, "events": [],
            "players": [], "quick": True}


def store_result(c, i, res):
    """Fixture i of the current matchday gets its score and goals, the division's scorers its players' goals and assists
    (Become a Legend and Become a Coach). Returns the fixture."""
    f = current_round(c)["fixtures"][i]
    if f["played"]:
        raise ValueError("this match is already played")
    f["played"] = True
    f["hg"], f["ag"] = int(res["scores"][0]), int(res["scores"][1])
    f["goals"] = [{"clock": e["clock"], "team": e["team"], "scorer": e.get("scorer_name", ""), "own": e.get("own", False)}
                  for e in res.get("events", [])]
    for p in res.get("players", []):                         # the scorers of the divisions whose matches were played
        team = res["teams"][int(p["team"])]
        key = YOU if p["id"] == YOU else team + "/" + p["id"]
        row = c["scorers"].setdefault(str(f["div"]), {}).setdefault(key, {"name": p["name"], "team": team, "goals": 0, "assists": 0})
        row["team"] = team
        row["goals"] += int(p.get("goals", 0))
        row["assists"] += int(p.get("assists", 0))
    return f


def record(c, i, res):
    """Stores the result of fixture i of the current matchday (a match result of the core, or quick_result)."""
    f = store_result(c, i, res)
    if c["club"] in (f["home"], f["away"]):
        side = 0 if f["home"] == c["club"] else 1
        gf, ga = (f["hg"], f["ag"]) if side == 0 else (f["ag"], f["hg"])
        mine = next((p for p in res.get("players", []) if p["id"] == YOU), None) \
            or next((p for p in res.get("players", []) if int(p["team"]) == side and int(p.get("slot", -1)) == c["slot"]), None) or {}
        rating = match_rating(mine, gf, ga)
        me = c["me"]
        me["apps"] += 1
        for k in ("goals", "assists", "shots", "key_passes", "tackles", "interceptions"):
            me[k] += int(mine.get(k, 0))
        me["rating_sum"] += rating
        me["best"] = max(me["best"], rating)
        me["w" if gf > ga else "d" if gf == ga else "l"] += 1
        div = division_of(c, c["club"])
        c["rep"] = max(0.0, min(100.0, c["rep"] + (rating - 6.3) * (1.6 - 0.3 * div)))
        c["legend"] += 2 * int(mine.get("goals", 0)) + int(mine.get("assists", 0))
        c["log"].append({"round": c["round_index"] + 1, "club": c["club"], "opp": f["away"] if side == 0 else f["home"], "home": side == 0,
                         "gf": gf, "ga": ga, "rating": rating, "goals": int(mine.get("goals", 0)), "assists": int(mine.get("assists", 0)),
                         "played": bool(res.get("live"))})
    return c


def finish_round(c):
    """After every match of the matchday: the next matchday, the mid-season window, or the end of the season."""
    if pending(c):
        return c
    if c["window"] == "mid":                                  # the window closes when the next matchday is played
        c["window"], c["offers"] = "", []
    if c["round_index"] + 1 < len(c["rounds"]):
        c["round_index"] += 1
        if c["round_index"] == MID_WINDOW:
            c["window"], c["offers"] = "mid", make_offers(c, "mid")
        return c
    return end_season(c)


def promote_relegate(c):
    """(the final tables, next season's divisions, {team: "promoted" | "relegated"}): the top UP of a division go up, the bottom UP
    down (Become a Legend and Become a Coach)."""
    tables = [standings(c, d) for d in range(len(c["divisions"]))]
    new = [list(ids) for ids in c["divisions"]]
    moved = {}
    for d in range(1, len(tables)):
        ups, downs = [r["id"] for r in tables[d][:UP]], [r["id"] for r in tables[d - 1][-UP:]]
        for x in ups:
            new[d].remove(x)
            new[d - 1].append(x)
            moved[x] = "promoted"
        for x in downs:
            new[d - 1].remove(x)
            new[d].append(x)
            moved[x] = "relegated"
    return tables, new, moved


def end_season(c):
    """Champions, promotion and relegation (for next season), your awards and the season's line in your history."""
    div = division_of(c, c["club"])
    tables, new, moved = promote_relegate(c)
    pos = next(k for k, r in enumerate(tables[div]) if r["id"] == c["club"]) + 1
    me = c["me"]
    avg = round(me["rating_sum"] / me["apps"], 2) if me["apps"] else 0.0
    awards = []
    if pos == 1:
        awards.append("%s champions" % DIVISIONS[div])
        c["legend"] += TITLE_POINTS[div]
        c["rep"] += 6 - div
    if moved.get(c["club"]) == "promoted":
        awards.append("Promoted")
        c["legend"] += 5
        c["rep"] += 3
    tops = top_scorers(c, div, 1)
    if tops and me["goals"] and me["goals"] >= tops[0]["goals"]:
        awards.append("Top scorer (%d)" % me["goals"])
        c["legend"] += 10
        c["rep"] += 4
    if me["apps"] >= len(c["rounds"]) // 2 and avg >= 7.3:
        awards.append("Player of the season")
        c["legend"] += 10
        c["rep"] += 4
    if div == 0:
        c["legend"] += 5
    c["rep"] = max(0.0, min(100.0, c["rep"]))
    for a in awards:
        c["trophies"].append({"season": c["season"], "what": a, "club": c["club"]})
    c["history"].append({"season": c["season"], "club": c["club"], "div": div, "pos": pos, "apps": me["apps"], "goals": me["goals"],
                         "assists": me["assists"], "avg": avg, "note": moved.get(c["club"], ""), "awards": awards})
    c["ends"] = {"tables": tables, "champions": [t[0]["id"] for t in tables], "moved": moved, "pos": pos, "div": div}
    c["next_divisions"] = new
    c["season_over"] = True
    c["contract"] -= 1
    c["window"], c["offers"] = "end", make_offers(c, "end")
    return c


def make_offers(c, window):
    """0-3 offers from clubs of the divisions your reputation reaches (better form, more offers); none from your own club."""
    rng = _rng(c, "offers", c["season"], window)
    divs = c.get("next_divisions") if window == "end" else c["divisions"]
    me = c["me"]
    avg = me["rating_sum"] / me["apps"] if me["apps"] else 6.0
    n = 3 if avg >= 7.2 else 2 if avg >= 6.8 else 1 if avg >= 6.4 or (window == "end" and c["contract"] <= 0) else 0
    return [{"club": t, "div": d, "seasons": rng.choice([1, 2, 2, 3])} for d, t in reach_pool(divs, c["rep"], c["club"], rng)[:n]]


def reach_pool(divs, rep, exclude, rng):
    """[(division, club)] that a reputation of 0-100 reaches (0-24: the bottom division ... 75+: the top one), mostly clubs of that
    division, now and then one a level above or below, in a random order; never `exclude` (Become a Legend's offers, Become a
    Coach's jobs)."""
    reach = len(divs) - 1 - min(len(divs) - 1, int(rep // 25))
    pool = [(d, t) for d in range(len(divs)) if reach - 1 <= d <= reach + 1 for t in divs[d] if t != exclude]
    pool.sort(key=lambda x: abs(x[0] - reach) + 1.2 * rng.random())
    return pool


def accept(c, club):
    """Takes the offer of `club`: you play for it from the next match (in the season-end window: from next season)."""
    offer = next((o for o in c["offers"] if o["club"] == club), None)
    if offer is None:
        raise ValueError("no offer from %s" % club)
    c["club"], c["contract"] = club, offer["seasons"]
    c["offers"] = []
    c["transfers"] = c.get("transfers", []) + [{"season": c["season"], "round": c["round_index"] + 1, "club": club}]
    return c


def decline(c):
    c["offers"] = []
    return c


def next_season(c):
    """The new season: the divisions after promotion and relegation, new fixtures, your season stats from zero (a contract that ran
    out is renewed by your club)."""
    if not c["season_over"]:
        raise ValueError("the season is not over")
    c["divisions"] = c.pop("next_divisions")
    c["season"] += 1
    c["round_index"] = 0
    c["season_over"] = False
    c["window"], c["offers"] = "", []
    if c["contract"] <= 0:
        c["contract"] = 2
    c["me"], c["log"], c["scorers"], c["ends"] = _blank_stats(), [], {}, None
    c["rounds"] = season_rounds(c)
    return c


def retire(c):
    c["retired"] = True
    c["offers"], c["window"] = [], ""
    return c
