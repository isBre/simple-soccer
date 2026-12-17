"""What the browser game needs from the match core: the catalog (leagues, players, teams, pitches), match setup
from the page's choices, and whole matches simulated in parallel (tournament rounds).

A "setup" is the page's description of one match: {"home", "away", "pitch", "size", "duration", "seed", "control"
("none" | "single" | "team"), "human_team", "player" (single control: the line-up slot 0..size-1 to play, "" = auto),
"allow_draw" (False: golden-goal overtime), "record" (save the human's play, soccer/game/recorder.py), "humans" (local multiplayer: a list
of {"team": 0 | 1, "control": "single" | "team", "player": slot or ""}, one per person, in the order of their inputs; it replaces
control / human_team / player; a side with two or more people plays "single" only, each on a player of their own), "guest" (Become a
Legend: {"team", "slot", "name", "id"}: that player of the line-up shows your name), "guests" (The Climb: a list of them, one per
friend), "head_start" ([home, away]: goals on the score before the kickoff), "varied_kickoffs" (default true: at every kickoff
each team draws one of the size's formations and its players, people too, swap spots; any of them may take the kickoff)}. "home" and
"away" are team ids, or whole team dicts like data/teams files (the temporary teams of a random-teams tournament: random_teams()).
Teams have no tactic: every player decides alone with its own algorithm."""
import datetime
import json
import math
import os
import random
from concurrent.futures import ProcessPoolExecutor
import multiprocessing as mp

from soccer.game import data as sd
from soccer import game as sg
from soccer.game import humans as sc
from soccer.game.data import database, resolve_kits, team_colors   # resolve_kits: also api.resolve_kits for session.py
from elo.roster import brain_sha, file_sha

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # the repository

LEAGUES = [{"id": "rules", "name": "Rule Based League"}, {"id": "rl", "name": "Reinforcement Learning League"},
           {"id": "il", "name": "Imitation Learning League"},
           {"id": "mixed", "name": "Mixed League"}, {"id": sd.MY_LEAGUE, "name": "My Teams"}]
# what a team built in the game can be made of (web/draw.js draws every one of them)
KITS = ("solid", "stripes", "halves", "hoops", "band", "chevron")
CREST = {"shape": ("shield", "circle", "hex", "diamond", "classic", "swiss", "oval", "octagon", "pennant", "seal"),
         "pattern": ("solid", "stripes", "halves", "band", "quarters", "chevron", "pinstripes", "hoops", "sash", "split", "checks", "rays"),
         "symbol": ("star", "bolt", "crown", "ring", "cross", "none", "initials", "ball", "flame", "moon", "sun", "mountain", "wave", "tree",
                    "leaf", "heart", "gem", "wings", "sword", "skull", "paw", "fox", "anchor")}   # initials: the short name, in logo["text"]
LINEUP = 5
CONTROL = {"none": sc.NONE, "single": sc.SINGLE, "team": sc.TEAM}
KIND_LABEL = {"rules": "Rule-based", "net": "Neural net (RL)"}


def league_index(league_id):
    return next((i for i, lg in enumerate(LEAGUES) if lg["id"] == league_id), len(LEAGUES))


ALL_LEAGUES = "all"           # a tournament with the teams of every league


def league_name(league_id):
    if league_id == ALL_LEAGUES:
        return "All leagues"
    i = league_index(league_id)
    return LEAGUES[i]["name"] if i < len(LEAGUES) else league_id.capitalize()


# ---------- the teams of the game: every team of data/teams (line-ups of data/players) ----------
def teams():
    """{id: Team}: the teams of data/teams."""
    return database().teams


def players():
    """{id: PlayerDef}: the players of data/players."""
    return database().players


def team_sha(t):
    """What a team's play depends on, as a short hash: its line-up (the team file) and the brain of every player in it
    (elo/roster.py brain_sha). A team has no brain of its own: changing one of its players' brains changes how it plays."""
    import hashlib
    f = os.path.join(sd.my_teams_dir() if t.custom else os.path.join(ROOT, "data", "teams"), t.id + ".json")
    parts = ([file_sha(f)] if os.path.exists(f) else []) + [brain_sha(p) for p in {p.id: p for p in t.players}.values()]
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:10] if parts else ""


_cache = {}


def _cached_json(path, parse):
    """parse(file) for a file, re-read only when it changes; None when it is missing."""
    try:
        mt = os.path.getmtime(path)
    except OSError:
        return None
    hit = _cache.get(path)
    if hit and hit[0] == mt:
        return hit[1]
    try:
        with open(path) as f:
            val = parse(f)
    except (OSError, ValueError):
        val = None
    _cache[path] = (mt, val)
    return val


def elo_table():
    """{entry id ("team:<id>", "player:<id>"): {size: {elo, se, games, placed, rank}}} from this machine's ratings (elo/, local/elo.db),
    cached until a result is added. Empty when the ratings cannot be read (the game still works, just unrated)."""
    try:
        from elo import api as elo_api
        return elo_api.elo_by_team()
    except Exception as e:                                   # no database yet, a broken file: never stop the game for the ratings
        print("game: ratings unavailable (%s: %s)" % (type(e).__name__, e), flush=True)
        return {}


def _ratings(entry):
    """{"1": {elo, pm, games, placed, rank}, ...}: an entry's ratings per size, rounded for the page (pm = the 95% half-width)."""
    return {str(n): {"elo": round(r["elo"]), "pm": round(1.96 * r["se"]), "games": r["games"], "placed": r["placed"], "rank": r["rank"]}
            for n, r in (entry or {}).items()}


def _headline(rs):
    """The Elo a list shows for an entry: 5v5 if it has played it, else the largest size it has played (None: unrated)."""
    for n in ("5", "4", "3", "2", "1"):
        if n in rs and rs[n]["games"]:
            return rs[n]["elo"]
    return None


def profiles():
    return _cached_json(os.path.join(ROOT, "data", "team_profiles.json"), json.load) or {}


# ---------- how a team plays, in one sentence: with the ball; without it; how it scores ----------
# Every phrase comes from a measured scout statistic (tools/team_profiles.py). A beat says what sets the team apart from its own league (rule
# bots from rule bots, nets from nets): a difference from the league median of at least the NOTICE step (about what a player notices in
# a match); the largest difference of the beat wins. A beat with nothing distinctive says what stands out against every team of the game
# (top or bottom fifth), so the best nets, typical of their league, still get a sentence. A phrase is only used when it is also true in
# absolute terms (its guard: hi_min for the "higher" text, lo_max for the "lower" text).
# (statistic, notice step, said when higher, said when lower, hi_min, lo_max)
BEATS = (
    (("possession_pct", 4.0, "keeps the ball for long spells", "lets you have the ball", 51.0, 48.0),
     ("passes_match", "rel:0.25", "plays it around with lots of passes", "hardly passes, it runs the ball forward", None, None),
     ("ball_own_half_pct", 4.0, "spends most of the game in its own half", "camps in your half", 50.0, 40.0)),
    (("ppda", 0.1, "drops off and lets you build", "presses the moment it loses the ball", 0.6, 0.55),
     ("line_out_px", 80.0, "pushes its defence up high", "keeps its last defender deep", None, None),
     ("goal_empty_pct", 10.0, "often leaves its goal empty", "", 10.0, None)),
    (("shots_match", 1.2, "shoots at every chance", "creates little up front", 3.0, 6.0),
     ("xg_shot", 0.04, "waits for the clear chance", "tries its luck from distance", None, None),
     ("ball_corner_ours_pct", 1.5, "works the ball into the corners", "", None, None)),
)
EXTREME = 0.2                    # the fallback: top or bottom fifth of all the teams


def _median(xs):
    xs = sorted(xs)
    n = len(xs)
    return 0.0 if not n else xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2.0


def _text(cand, v, higher):
    _, _, hi, lo, hi_min, lo_max = cand
    if higher:
        return hi if hi and (hi_min is None or v >= hi_min) else ""
    return lo if lo and (lo_max is None or v <= lo_max) else ""


def describe(tid):
    """'Camps in your half; presses the moment it loses the ball; shoots at every chance.' ('' without a profile)."""
    prof = profiles()
    me = prof.get(tid)
    known = teams()
    if not me or tid not in known:
        return ""
    every = [p for k, p in prof.items() if k in known]
    league = [p for k, p in prof.items() if k in known and known[k].league == known[tid].league]
    said = []
    for beat in BEATS:
        best, best_score = "", 0.0
        for cand in beat:                                         # what sets it apart in its league
            key, step = cand[0], cand[1]
            v, med = me.get(key, 0.0), _median([p.get(key, 0.0) for p in league])
            step = abs(med) * float(step[4:]) if isinstance(step, str) else step
            score = (v - med) / max(step, 1e-9)
            text = _text(cand, v, score > 0)
            if text and abs(score) >= 1.0 and abs(score) > best_score:
                best, best_score = text, abs(score)
        if not best:                                              # else what stands out against every team
            for cand in beat:
                v = me.get(cand[0], 0.0)
                vals = [p.get(cand[0], 0.0) for p in every]
                pct = (sum(1 for x in vals if x < v) + 0.5 * sum(1 for x in vals if x == v)) / max(len(vals), 1)
                text = _text(cand, v, pct > 0.5)
                if text and abs(pct - 0.5) >= 0.5 - EXTREME and abs(pct - 0.5) > best_score:
                    best, best_score = text, abs(pct - 0.5)
        if best:
            said.append(best)
    if not said:
        return "A bit of everything: no part of its game stands out."
    s = "; ".join(said) + "."
    return s[0].upper() + s[1:]


def style_table():
    """{player id: style} of every profiled player at its main size (5v5, else the largest it has enough matches at; elo/metrics.py main_styles,
    soccer/metrics/style.py): its position, tags with their evidence, the players it plays like, a generated sentence. Empty when the ratings
    cannot be read (the game still works, just without styles)."""
    try:
        from elo import metrics, roster
        ros = roster.get()
        return {ros.entries[eid].pid: st for eid, st in metrics.main_styles(ros).items() if ros.entries[eid].unit}
    except Exception as e:                                   # no database yet, a broken file: never stop the game for the styles
        print("game: styles unavailable (%s: %s)" % (type(e).__name__, e), flush=True)
        return {}


def brain_label(p):
    """What drives a player, as the page says it: "Rule-based (poacher algorithm)", "Neural net (RL)", "Neural net (imitation)"."""
    if p.kind == "rules":
        from soccer.ai.rules import ALGORITHMS
        alg = ALGORITHMS.get(p.algorithm)
        return "Rule-based (%s algorithm)" % (alg.NAME.lower() if alg else p.algorithm)
    return "Neural net (imitation)" if p.league == "il" else KIND_LABEL.get(p.kind, p.kind)


def card_numbers():
    """{player id: the number on its card} (soccer/game/cardnumbers.py); empty when the file cannot be read (cards without a number)."""
    from soccer.game import cardnumbers
    try:
        return cardnumbers.numbers(players().values())
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        print("game: card numbers unavailable (%s: %s)" % (type(e).__name__, e), flush=True)
        return {}


def player_info(p, elo=None, styles=None, number=None):
    """A player for the page: who it is, its card number, its Elo, how it plays (the style its match statistics give: its position, tags, a sentence, the players
    it plays like), what drives it (the brain and its recipe: an algorithm and its settings, or a net), how it was made, the sizes it
    can play. Every kind of player alike: no strength but the Elo, no style but the measured one."""
    from soccer.ai.rules import ALGORITHMS
    alg = ALGORITHMS.get(p.algorithm) if p.kind == "rules" else None
    st = (styles or {}).get(p.id) or {}
    rs = _ratings((elo or {}).get("player:" + p.id))
    return {"id": p.id, "name": p.name, "number": number, "kind": p.kind, "kind_label": "Neural net (imitation)" if p.league == "il" else KIND_LABEL.get(p.kind, p.kind),
            "league": p.league, "brain": brain_label(p), "algorithm": p.algorithm if alg else "",
            "settings": {k: p.settings.get(k, d) for k, (d, _) in alg.SETTINGS.items()} if alg else {},
            "description": p.description if p.kind != "rules" else "",
            "elo": _headline(rs), "ratings": rs,
            "position": st.get("position"),
            "tags": [{"id": t["id"], "label": t["label"], "score": t["score"], "evidence": t["evidence"]} for t in st.get("tags", [])],
            "style": st.get("text", ""), "style_size": st.get("size"), "style_ready": bool(st.get("enough")),
            "like": [{"id": x["id"].split(":", 1)[-1], "name": x["name"]} for x in st.get("like", [])],
            "origin": p.origin, "sizes": p.sizes(),
            "teams": sorted(t.id for t in teams().values() if p.id in t.lineup_ids)}


def team_info(t, elo=None):
    net = bool(t.net_model)
    elo = elo_table() if elo is None else elo
    rs = _ratings(elo.get("team:" + t.id))
    return {"id": t.id, "name": t.name, "short": t.short, "league": t.league,
            "league_name": league_name(t.league), "colors": team_colors(t), "kit": str(t.raw.get("kit", "solid")),
            "logo": t.raw.get("logo", {}), "net": net, "kinds": t.kinds(),
            "plays": describe(t.id), "elo": _headline(rs), "ratings": rs,
            "sizes": [n for n in range(1, 6) if t.can_play(n)],
            "lineup": [p.id for p in t.players], "custom": t.custom,
            "lineup_for": {str(n): [p.id for p, _, _, _ in t.lineup(n)] for n in range(1, 6) if t.can_play(n)}}


def team_list():
    """Every team, grouped by league (LEAGUES order), strongest first inside a league (Elo; unranked teams last, by name)."""
    elo = elo_table()
    head = {t.id: _headline(_ratings(elo.get("team:" + t.id))) for t in teams().values()}
    return sorted(teams().values(), key=lambda t: (league_index(t.league), -(head[t.id] if head[t.id] is not None else -1e9), t.name))


def rankings(size):
    """The Rankings page of one size: players (their Elo in pickup sides drawn near their level; every finished Lab run is a net player) and teams
    (their own Elo from team matches), rated on this machine: two separate lists. A player's "position" is the one it plays at this
    size (soccer/metrics/style.py position; None at 1v1 and before enough matches)."""
    from elo import api as elo_api
    rk = elo_api.ranking(size)
    try:
        from elo import metrics
        styles = metrics.styles(size)
    except Exception as e:                                       # like style_table: the ranking works without the styles
        print("game: positions unavailable (%s: %s)" % (type(e).__name__, e), flush=True)
        styles = {}
    pl, tm = [], []
    for x in rk["rows"]:
        if x["entry"] == "player":
            pl.append({**_page_row(x), "player": x["id"][7:], "kind": x["sub"],
                       "position": (styles.get(x["id"]) or {}).get("position")})
        elif x["entry"] == "team" and x["id"][5:] in teams():
            tm.append({**_page_row(x), "team": x["id"][5:], "kinds": teams()[x["id"][5:]].kinds()})
    for rows in (pl, tm):
        rows.sort(key=lambda r: (r["games"] == 0, -r["elo"], r["name"]))      # rated first, unrated by name at the end
        for k, r in enumerate(rows):
            r["rank"] = k + 1
    return {"size": size, "matches": rk["matches"], "pickups": rk.get("pickups"), "team_matches": rk.get("team_matches"), "last": rk["last"],
            "players": pl, "teams": tm}


def _page_row(x):
    return {"name": x["name"], "elo": round(x["elo"]), "pm": round(1.96 * x["se"]), "games": x["games"], "placed": x["placed"],
            "w": x["w"], "d": x["d"], "l": x["l"], "agf": None if x["agf"] is None else round(x["agf"], 2),
            "aga": None if x["aga"] is None else round(x["aga"], 2), "run": x.get("run"), "made": x.get("made")}


def player_metrics(pid, size=None):
    """How a player plays: its match metrics per 90 s of play at one size (its largest rated size by default), each with its
    percentile among that size's players (elo/metrics.py card), and where it stands ("heat": elo/metrics.py heat, None before its
    pickups have a position grid) and its grade ("grade": elo/metrics.py grades). None: no traced matches yet."""
    return _metrics_card(pid, size)


def _metrics_card(pid, size, values=False):
    from elo import metrics, roster
    ros = roster.get()
    eid = "player:" + pid
    if eid not in ros.entries:
        return None
    size = size if size in (1, 2, 3, 4, 5) else metrics.main_size(ros, eid)
    c = metrics.card(size, eid, ros=ros, values=values)
    if c is not None:
        gr = metrics.grades(size, ros=ros)
        c["grade"] = {**(gr["players"].get(eid) or {}), "median": gr["median"], "min_matches": gr["min_matches"]}
        try:
            c["heat"] = metrics.heat(size, eid, ros=ros)
        except Exception as e:                               # an older database: the page works without the heatmap
            print("game: heatmap unavailable (%s: %s)" % (type(e).__name__, e), flush=True)
            c["heat"] = None
    return c


TOP_MARKS = 5                 # the strongest players marked on the spread of a metric


def player_stats(pid, size=None):
    """Everything the Game's player page shows of one player at one size, the only page with all of a player's numbers: {"size",
    "card" (player_metrics, each metric with the values of every player of the size for its spread), "rating" (its row of the
    ranking: single Elo, rank, record, goals, and its squad's), "rated" (how many players of the size have a rating), "history"
    ([{t, elo}]: its single Elo after the rounds played here), "top" (the strongest placed players of the size with enough traced
    matches: the marks on a spread)}. None: no such player."""
    from elo import api as elo_api, metrics, roster
    ros = roster.get()
    eid = "player:" + pid
    if eid not in ros.entries:
        return None
    size = size if size in (1, 2, 3, 4, 5) else metrics.main_size(ros, eid)
    rk = elo_api.ranking(size)
    rows = [r for r in rk["rows"] if r["entry"] == "player"]
    me = next((r for r in rows if r["id"] == eid), None)
    card, top = _metrics_card(pid, size, values=True), []
    if card is not None:
        prof = metrics.profiles(size, ros=ros)["players"]
        for r in rows:                                        # sorted by Elo already
            q = prof.get(r["id"])
            if r["id"] != eid and r["placed"] and q and q["matches"] >= metrics.MIN_MATCHES:
                top.append({"id": r["id"][7:], "name": r["name"], "elo": round(r["elo"]), "v": {k: m.get("v") for k, m in q["m"].items()}})
                if len(top) == TOP_MARKS:
                    break
    return {"size": size, "card": card, "rating": me, "rated": sum(1 for r in rows if r["games"]), "top": top,
            "history": [{"t": h["t"], "elo": h["elo"][eid]} for h in rk["history"] if h["elo"].get(eid) is not None]}


def players_algorithms():
    """The rule-based archetypes (soccer/ai/rules): id, name, description and the labels of their settings."""
    from soccer.ai.rules import describe as describe_algorithms
    return describe_algorithms()


def runs_by_player():
    """{player id: the Lab run it came from} (lab/ladder.py runs_by_player), {} without the Lab's files: the page works without it."""
    try:
        from lab import ladder
        return {eid[7:]: run for eid, run in ladder.runs_by_player().items()}
    except Exception as e:
        print("game: training runs unavailable (%s: %s)" % (type(e).__name__, e), flush=True)
        return {}


def catalog():
    db = database()
    runs = runs_by_player()
    pitches = sorted(db.pitches.values(), key=lambda p: p.half_w)
    elo, styles, numbers = elo_table(), style_table(), card_numbers()
    return {"leagues": [{**lg, "count": sum(1 for t in teams().values() if t.league == lg["id"])} for lg in LEAGUES],
            "teams": [team_info(t, elo) for t in team_list() if all(p.available for p in t.players)],   # a net not here: left out
            "players": [{**player_info(p, elo, styles, numbers.get(p.id)), "run": runs.get(p.id)} for p in sorted(players().values(), key=lambda p: (p.kind, p.name)) if not p.hidden and p.available],
            "pitches": [{"id": p.id, "name": p.name, "sizes": p.sizes, "recommended": int(p.sizes[-1]) if p.sizes else 3,
                         "half_w": p.half_w, "half_h": p.half_h, "goal_half": p.goal_half,
                         "colors": {k: str(p.raw.get("colors", {}).get(k, d)).lstrip("#")
                                    for k, d in (("pitch", "718c5a"), ("outer", "5b7347"), ("line", "c7e6bd"))}} for p in pitches],
            "builder": {"kits": list(KITS), "crest": {k: list(v) for k, v in CREST.items()}, "lineup": LINEUP,
                        "algorithms": players_algorithms()}}


# ---------- teams built in the game (local/my_teams, this machine only) ----------
class Invalid(ValueError):
    """A team the builder sent that cannot be saved (the message says why)."""


def _hexcol(v, what):
    v = str(v or "").lstrip("#").lower()
    if len(v) != 6 or any(c not in "0123456789abcdef" for c in v):
        raise Invalid("%s must be a colour like ff8800" % what)
    return v


def _slug(name):
    s = "".join(c if c.isalnum() else "_" for c in name.lower()).strip("_")
    while "__" in s:
        s = s.replace("__", "_")
    return s[:32] or "team"


def team_look(d):
    """The checked looks of a team made on the page: {name, short, colors, kit, logo} (Invalid says what is wrong)."""
    name = " ".join(str(d.get("name", "")).split())
    if not 1 <= len(name) <= 30:
        raise Invalid("the name needs 1 to 30 characters")
    short = "".join(str(d.get("short") or name[:3]).split()).upper()[:4] or name[:3].upper()
    colors = d.get("colors") or {}
    c1, c2 = _hexcol(colors.get("primary"), "the main colour"), _hexcol(colors.get("secondary"), "the second colour")
    kit = str(d.get("kit", "solid"))
    if kit not in KITS:
        raise Invalid("unknown kit %r" % kit)
    lg = d.get("logo") or {}
    logo = {}
    for k, opts in CREST.items():
        v = str(lg.get(k, opts[0]))
        if v not in opts:
            raise Invalid("unknown crest %s %r" % (k, v))
        logo[k] = v
    logo.update({"c1": c1, "c2": c2, "c3": _hexcol(lg.get("c3", "ffffff"), "the crest symbol colour")})
    if logo["symbol"] == "initials":
        logo["text"] = short
    return {"name": name, "short": short, "colors": {"primary": c1, "secondary": c2}, "kit": kit, "logo": logo}


def save_team(d):
    """Checks a team from the builder and writes local/my_teams/<id>.json. A new team gets an id from its name ("my_<name>");
    an existing id must be one of the built teams (the teams of data/teams are copied, never edited). Returns its team_info."""
    db = database()
    look = team_look(d)
    lineup = [str(x) for x in d.get("lineup") or []]
    if len(lineup) != LINEUP:
        raise Invalid("a line-up has %d players" % LINEUP)
    bad = [x for x in lineup if x not in db.players or db.players[x].hidden]
    if bad:
        raise Invalid("unknown players: %s" % ", ".join(bad))
    tid = str(d.get("id") or "")
    rated = False                                                             # its ratings still count: an edit that keeps the line-up
    made = datetime.date.today().isoformat()
    if tid:
        if tid not in db.teams or not db.teams[tid].custom:
            raise Invalid("only teams built in the game can be changed (copy %s to make your own)" % tid)
        made = db.teams[tid].made or made                                     # an edit keeps the day it was created
        rated = db.teams[tid].lineup_ids == lineup
    else:
        base = tid = "my_" + _slug(look["name"])
        k = 2
        while tid in db.teams:
            tid, k = "%s_%d" % (base, k), k + 1
    out = {"id": tid, **look, "lineup": lineup, "league": sd.MY_LEAGUE, "made": made}
    folder = sd.my_teams_dir()
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, tid + ".json.tmp")
    with open(tmp, "w") as f:
        json.dump(out, f, indent=2)
        f.write("\n")
    os.replace(tmp, os.path.join(folder, tid + ".json"))
    sd.reload()
    return team_info(database().teams[tid], None if rated else {})             # a new line-up has no ratings: do not make the save wait for them


def delete_team(tid):
    """Removes a team built in the game (the teams of data/teams cannot be deleted from the game)."""
    t = database().teams.get(str(tid))
    if t is None or not t.custom:
        raise Invalid("only teams built in the game can be deleted")
    os.remove(os.path.join(sd.my_teams_dir(), t.id + ".json"))
    sd.reload()


def config(setup):
    """A MatchConfig from a setup (see the module docstring); unknown teams or pitches raise KeyError, a team that cannot play
    the size (only 5v5 nets in its line-up) raises ValueError."""
    all_teams = teams()
    ids = [setup[k] for k in ("home", "away") if not isinstance(setup[k], dict)]
    if any(i not in all_teams for i in ids):
        all_teams = sd.reload().teams                # a team built since this process loaded the data (tournament workers)
    size = int(setup.get("size", 3))
    side = []
    for k in ("home", "away"):
        if isinstance(setup[k], dict):
            side.append(team_from(setup[k]))
        elif setup[k] not in all_teams:
            raise KeyError("unknown team %r" % setup[k])
        else:
            side.append(all_teams[setup[k]])
        if not side[-1].can_play(size):
            raise ValueError("%s cannot play %dv%d" % (side[-1].name, size, size))
    guests = setup.get("guests") or ([setup["guest"]] if isinstance(setup.get("guest"), dict) else [])
    for guest in guests:                             # Become a Legend, The Climb: a person's player takes a slot of a line-up under their name
        side[int(guest.get("team", 0)) & 1] = with_guest(side[int(guest.get("team", 0)) & 1], size, int(guest.get("slot", 0)),
                                                         str(guest.get("name") or "You")[:32], str(guest.get("id") or "you"))
    c = sg.make_config(side[0], side[1], setup.get("pitch", "arena"), size,
                       float(setup.get("duration", 180.0)), int(setup.get("seed", random.getrandbits(31))))
    c.control = CONTROL.get(str(setup.get("control", "none")), sc.NONE)
    c.human_team = 1 if int(setup.get("human_team", 0)) == 1 else 0
    slot = str(setup.get("player", "")).strip()
    c.human_slot = int(slot) if slot.isdigit() and int(slot) < size else -1
    c.humans = humans(setup.get("humans"), size)
    if c.humans:                                     # the first person also fills the one-human fields (recorder, older pages)
        c.control, c.human_team, c.human_slot = c.humans[0]["mode"], c.humans[0]["team"], c.humans[0]["slot"]
    c.allow_draw = bool(setup.get("allow_draw", True))
    hs = setup.get("head_start") or [0, 0]
    c.head_start = [max(0, min(3, int(hs[0]))), max(0, min(3, int(hs[1])))]
    c.varied_kickoffs = bool(setup.get("varied_kickoffs", True))    # new spots and formations at every kickoff (soccer/core/match.py)
    return c


# ---------- teams that are not in data/teams: random teams of a tournament, your player in a line-up (Become a Legend) ----------
def team_from(d):
    """A Team from a team dict (the fields of a data/teams file); KeyError for an unknown player, ValueError for an empty line-up."""
    from soccer.game.teams import Team
    db = database()
    t = Team(dict(d))
    missing = [i for i in t.lineup_ids if i not in db.players]
    if missing:
        raise KeyError("unknown players %s" % ", ".join(missing))
    if not t.lineup_ids:
        raise ValueError("team %s has an empty line-up" % t.id)
    t.players = [db.players[i] for i in t.lineup_ids]
    return t


def with_guest(team, size, slot, name, pid):
    """A copy of `team` whose line-up at `size` shows `name` in kickoff spot `slot` (a person plays it, so its brain never decides)."""
    import copy
    from soccer.game.teams import Team
    lineup = [p for p, _, _, _ in team.lineup(size)]
    if not 0 <= slot < len(lineup):
        raise ValueError("no spot %d in a %dv%d line-up" % (slot, size, size))
    me = copy.copy(lineup[slot])
    me.name, me.id, me.description = name, pid, ""
    lineup[slot] = me
    t = Team(dict(team.raw, lineup=[p.id for p in lineup]))
    t.players, t.custom = lineup, team.custom
    return t


RANDOM_FIRST = ("Rapid", "Atletico", "Real", "Sporting", "Dynamo", "Union", "Olympic", "Royal", "United", "Inter", "Racing", "Athletic",
                "Deportivo", "Lokomotiv", "Spartak", "Academica", "Celtic", "Rovers", "Wanderers", "City")
RANDOM_NOUN = ("Owls", "Lanterns", "Comets", "Foxes", "Herons", "Pilots", "Wolves", "Otters", "Ravens", "Sparks", "Tides", "Badgers",
               "Falcons", "Monarchs", "Pirates", "Hornets", "Rockets", "Mariners", "Thunder", "Pumas", "Lynx", "Gulls", "Bison", "Cobras")
RANDOM_COLORS = ("e74c3c", "e67e22", "f1c40f", "2ecc71", "1abc9c", "3498db", "9b59b6", "e84393", "00cec9", "d35400", "16a085", "2c3e50",
                 "f5f0e8", "1d1d1f", "c0392b", "8e44ad", "27ae60", "f39c12")
RANDOM_LEAGUE = "random"


def _color_dist(a, b):
    ra, rb = [int(a[i:i + 2], 16) / 255 for i in (0, 2, 4)], [int(b[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(ra, rb)))


def player_pool(size):
    """The ids of every player who can play `size` (not hidden)."""
    return sorted(p.id for p in players().values() if not p.hidden and p.can_play(size))


def random_identity(rng, names=()):
    """A made-up team's looks: {name (not one of `names`), short, colors, kit, logo}."""
    for _ in range(50):
        noun = rng.choice(RANDOM_NOUN)
        name = "%s FC" % noun if rng.random() < 0.2 else "%s %s" % (rng.choice(RANDOM_FIRST), noun)
        if name not in names:
            break
    c1 = rng.choice(RANDOM_COLORS)
    c2 = rng.choice([c for c in RANDOM_COLORS if _color_dist(c, c1) > 0.45])
    c3 = "ffffff" if _color_dist(c1, "ffffff") > 0.6 else "1d1d1f"
    short = noun[:3].upper()
    return {"name": name, "short": short, "colors": {"primary": c1, "secondary": c2}, "kit": rng.choice(KITS),
            "logo": {"shape": rng.choice(CREST["shape"]), "pattern": rng.choice(CREST["pattern"]), "symbol": rng.choice(CREST["symbol"]),
                     "c1": c1, "c2": c2, "c3": c3, "text": short}}


def random_teams(n, size, rng=None, taken=(), deal=False):
    """n temporary teams (the dict of a data/teams file, id tmp_<k>): a made-up name, colours, kit and crest, and five different
    random players who can play `size` (rule-based and nets mixed). `taken`: team dicts already made (names are not repeated).
    deal=True (Become a Coach): no player is in two of the teams (the pool must hold 5 per team)."""
    rng = rng or random.Random()
    pool = player_pool(size)
    if len(pool) < LINEUP * (n if deal else 1):
        raise ValueError("not enough players for %d teams of %dv%d" % (n if deal else 1, size, size))
    deck = rng.sample(pool, len(pool)) if deal else None
    names = {d["name"] for d in taken}
    ids = {d["id"] for d in taken}
    out = []
    k = 0
    while len(out) < n:
        while "tmp_%d" % k in ids:
            k += 1
        d = {"id": "tmp_%d" % k, **random_identity(rng, names),
             "lineup": [deck.pop() for _ in range(LINEUP)] if deal else rng.sample(pool, LINEUP), "league": RANDOM_LEAGUE}
        names.add(d["name"])
        ids.add(d["id"])
        out.append(d)
    return out


# what a player's measured play says before a coach career has seen him (Become a Coach's prior): the percentiles of his match
# metrics among the players of 5v5 (elo/metrics.py), the better of attacking and defending output, as a match rating 5.6-7.2
PRIOR_ATTACK = ("goals", "xg", "assists", "xa", "key_passes", "shots_on_target")
PRIOR_DEFEND = ("interceptions", "recoveries", "blocks", "saves", "goals_prevented")
PRIOR_LOW, PRIOR_SPAN = 5.6, 1.6


def performance_priors(ids, size=5):
    """{player id: prior match rating, or None when the player has no traced matches at that size (unproven)}. Built from how he
    played (match metrics), never from his Elo. All None when the ratings database cannot be read."""
    out = {pid: None for pid in ids}
    try:
        from elo import metrics
        prof = metrics.profiles(size)["players"]
    except Exception as e:                                   # no database yet: every player is unproven
        print("game: match metrics unavailable (%s: %s)" % (type(e).__name__, e), flush=True)
        return out
    for pid in ids:
        p = prof.get("player:" + pid)
        if not p or not p.get("pct"):
            continue
        pct = p["pct"]

        def avg(keys):
            vals = [pct[k] for k in keys if k in pct]
            return sum(vals) / len(vals) / 100.0 if vals else 0.0
        out[pid] = round(PRIOR_LOW + PRIOR_SPAN * max(avg(PRIOR_ATTACK), avg(PRIOR_DEFEND)), 2)
    return out


def temp_team_info(d):
    """A temporary team for the page, in the fields of team_info (no ratings: it lives for one tournament)."""
    t = team_from(d)
    who = ", ".join(p.name for p in t.players)
    return {"id": t.id, "name": t.name, "short": t.short, "league": RANDOM_LEAGUE, "league_name": "Random team",
            "colors": team_colors(t), "kit": str(d.get("kit", "solid")), "logo": d.get("logo", {}), "net": False, "kinds": t.kinds(),
            "plays": "A random line-up: %s." % who, "elo": None, "ratings": {},
            "sizes": [n for n in range(1, 6) if t.can_play(n)], "lineup": [p.id for p in t.players], "custom": False, "temp": True,
            "lineup_for": {str(n): [p.id for p, _, _, _ in t.lineup(n)] for n in range(1, 6) if t.can_play(n)}}


def humans(lst, size):
    """The "humans" of a setup as MatchConfig.humans; ValueError if they break the rules of local multiplayer (soccer/core/match.py
    check_humans: a side with two or more people plays one player each, never the same one)."""
    out = []
    for h in lst or []:
        mode = CONTROL.get(str(h.get("control", "single")), sc.SINGLE)
        if mode == sc.NONE:
            raise ValueError("a person in the match controls one player or the whole team")
        slot = str(h.get("player", "")).strip()
        out.append({"team": 1 if int(h.get("team", 0)) == 1 else 0, "mode": mode,
                    "slot": int(slot) if slot.isdigit() and int(slot) < size else -1, "auto_switch": False})
    sc.check_humans([sc.Human(h["team"], h["mode"], h["slot"]) for h in out], size)
    return out


def play(setup):
    """Plays one whole match (no human) and returns its result. Runs in a worker process."""
    m = sg.new_match(config(setup))
    m.run_to_end()
    return m.make_result()


_pool = None


def _worker_init():
    from soccer.workers import nice_worker
    nice_worker()                       # tournament rounds must not starve a training run; gone with the web app


def simulate(setups):
    """Results of several whole matches, played in parallel on all cores (a tournament round)."""
    global _pool
    if not setups:
        return []
    if _pool is None:
        _pool = ProcessPoolExecutor(max_workers=max(1, os.cpu_count() or 1), mp_context=mp.get_context("spawn"),
                                    initializer=_worker_init)
    return list(_pool.map(play, setups))
