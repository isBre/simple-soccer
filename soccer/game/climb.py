"""The Climb: 2 to 5 friends are one club, always on the same side, against stronger and stronger teams until they have lost three
times. A run is plain JSON (kept in local/data.db, soccer/game/datadb.py climbs); the functions here take it, change it and return
it. The web back end (web/backend/routes.py climb) gives them the world (who is how strong) and the page plays the matches.

  Round      at most ROUNDS. The level starts at LEVEL_FROM Elo and rises to LEVEL_TO. A normal round offers a safe opponent (near the
             level) and a risky one (stronger, more points); every BOSS_EVERY-th round is a boss, and the last one, the summit, is the strongest team of the game.
  Opponents  the rated 5v5 teams of the game, none played twice in a run; where no team is near enough, a team is made up from players
             of about that strength (team_elo: estimated from its line-up, `about` = True).
  Losing     costs a life; no lives left ends the run. After a normal loss the next round follows without points; a boss has to be
             beaten, so it is played again. Leaving a match is a loss.
  Winning    gives the points and one reward: steal a player of the beaten team (he replaces a teammate played by the AI), a head
             start (the next match begins 1-0), a scout (one more, easier opponent at the next choice) or a life (after a risky or a
             boss win only, never above LIVES).
  Friends    each plays one spot of the line-up under their own name (the setup's "guests"), the most advanced ones; the AI plays the
             others. Every match gives each of them a rating (career.match_rating); the averages give the awards of the run.

  create(...)            a new run                         choose(c, k)        the k-th opponent of the choice
  setup_for(c)           the match to play                 record(c, res)      its result (None: they left, a loss)
  reward(c, kind, ...)   takes a reward                    view(c)             what the page shows
  mend(c, ...)           after a deleted player or team
  friend_totals(runs)    every friend over all the runs    abandon(c)          ends the run now

Every draw comes from the run's seed, so opening the page again never changes a choice. Nothing here touches the Elo ratings."""
import random

from .career import match_rating
from .data import default_formation, formation_slots

SIZE, LIVES, MIN_FRIENDS, MAX_FRIENDS = 5, 3, 2, 5
ROUNDS, BOSS_EVERY = 20, 5
LEVEL_FROM, LEVEL_TO = 1350.0, 2700.0                # the level (5v5 team Elo) of the first and the last round
# what an opponent is: (Elo above the level, points). "scouted" is the third one a scout finds
KINDS = {"safe": (0.0, 1), "risky": (200.0, 2), "boss": (350.0, 3), "scouted": (-120.0, 1)}
NEAR = 90.0                                          # a team this close to the wanted Elo can be drawn; none: a made-up team
MATE_ELO = 1480.0                                    # the player Elo of the first teammates
# a team's Elo from the average player Elo of its line-up: fitted on the 44 rated 5v5 teams of 2026-12-16 (r 0.94, typical error 120)
TEAM_SLOPE, TEAM_SHIFT = 1.17, -233.0
CLUB = "climb_club"
REWARDS = ("steal", "head_start", "scout", "life")
STATS = ("goals", "assists", "shots", "key_passes", "tackles", "interceptions")


def _rng(c, *parts):
    return random.Random("%d/%s" % (c["seed"], "/".join(str(p) for p in parts)))


def level(rnd):
    """The level (team Elo) of round 1..ROUNDS."""
    return LEVEL_FROM + (LEVEL_TO - LEVEL_FROM) * (rnd - 1) / (ROUNDS - 1)


def is_boss(rnd):
    return rnd % BOSS_EVERY == 0


def team_elo(avg_player_elo):
    return TEAM_SLOPE * avg_player_elo + TEAM_SHIFT


def friend_slots(n):
    """The kickoff spots of the 5v5 line-up that n friends take: the most advanced ones."""
    spots = formation_slots(default_formation(SIZE))
    return sorted(sorted(range(len(spots)), key=lambda i: (-float(spots[i][1]), i))[:n])


def _near(players, want, n, rng, spare=4):
    """n different players whose Elo is about `want`: drawn from the n + spare nearest ones and all within 60 Elo."""
    order = sorted(players, key=lambda p: (abs(players[p] - want), p))
    pool = [p for k, p in enumerate(order) if k < n + spare or abs(players[p] - want) <= 60.0]
    if len(pool) < n:
        raise ValueError("not enough players for a team")
    return rng.sample(pool, n)


def _made_up(c, world, identity, want, key, names):
    """A made-up opponent of about `want` Elo: the team dict of a data/teams file and its estimated Elo."""
    rng = _rng(c, "team", key)
    lineup = _near(world["players"], (want - TEAM_SHIFT) / TEAM_SLOPE, SIZE, rng)
    d = {"id": "climb_%s" % key, **identity(rng, names), "lineup": lineup, "league": "random"}
    return d, team_elo(sum(world["players"][p] for p in lineup) / SIZE)


def _draw_options(c, world, identity):
    """The opponents of the current round, into c["options"]."""
    r = c["round"]
    kinds = ["boss"] if is_boss(r) else ["safe", "risky"] + (["scouted"] if c["scout"] else [])
    if not is_boss(r):
        c["scout"] = False
    best = max(world["teams"], key=lambda i: (world["teams"][i]["elo"], i), default=None)   # the strongest team waits at the summit
    top = world["teams"][best]["elo"] if best else LEVEL_TO
    gone = {x["opp"] for x in c["log"]}
    out = []
    for kind in kinds:
        over, points = KINDS[kind]
        want = level(r) + over
        if kind == "boss":
            want = min(want, max(top, level(r)))
        taken = gone | {o["team"] for o in out} | {best}
        near = sorted(i for i, t in world["teams"].items() if i not in taken and abs(t["elo"] - want) <= NEAR)
        if r == ROUNDS and best and top >= LEVEL_TO - NEAR:
            near = [best]
        if near:
            tid = _rng(c, "opp", r, kind).choice(near)
            o = {"team": tid, "name": world["teams"][tid]["name"], "elo": round(world["teams"][tid]["elo"]), "about": False, "lineup": list(world["teams"][tid]["lineup"])}
        else:
            d, elo = _made_up(c, world, identity, want, "%d_%s" % (r, kind), {t["name"] for t in c["teams"].values()})
            c["teams"][d["id"]] = d
            o = {"team": d["id"], "name": d["name"], "elo": round(elo), "about": True, "lineup": list(d["lineup"])}
        out.append({**o, "kind": kind, "points": points})
    c["options"] = out
    c["phase"] = "choose"


def create(rid, club, friends, world, identity, seed, pitch="arena", duration=180.0, when=""):
    """A new run. club: {"name", "short", "colors", "kit", "logo"}; friends: [{"id", "name", "face"}]; world: {"teams": {id: {"name",
    "elo", "lineup"}}, "players": {id: Elo}} (the rated 5v5 teams and players); identity(rng, names): a made-up team's looks."""
    if not MIN_FRIENDS <= len(friends) <= MAX_FRIENDS:
        raise ValueError("The Climb is for %d to %d friends" % (MIN_FRIENDS, MAX_FRIENDS))
    if len({f["id"] for f in friends}) != len(friends):
        raise ValueError("the same friend twice")
    c = {"version": 1, "id": rid, "seed": int(seed), "t": when, "pitch": pitch, "duration": float(duration), "size": SIZE,
         "friends": [{"id": str(f["id"]), "name": str(f["name"])[:24], "face": dict(f.get("face") or {})} for f in friends],
         "slots": friend_slots(len(friends)), "round": 1, "attempt": 1, "lives": LIVES, "points": 0, "phase": "choose", "options": [],
         "opp": None, "rewards": [], "head_start": False, "scout": False, "teams": {}, "log": [], "summit": False, "abandoned": False}
    lineup = _near(world["players"], MATE_ELO, SIZE, _rng(c, "mates"))    # the friends' spots hold a player too: he never plays
    c["club"] = {**club, "id": CLUB, "league": "climb", "lineup": lineup}
    c["teams"][CLUB] = c["club"]
    _draw_options(c, world, identity)
    return c


# ------------------------------------------------------------------ queries

def mate_slots(c):
    """The spots of the line-up the AI plays."""
    return [i for i in range(SIZE) if i not in c["slots"]]


def mates(c):
    return [c["club"]["lineup"][i] for i in mate_slots(c)]


def stealable(c):
    """The players of the team just beaten who are not in the club yet, each once; empty when every spot is a friend's."""
    have, out = set(mates(c)), []
    for p in (c["opp"] or {}).get("lineup", []) if mate_slots(c) else []:
        if p not in have and p not in out:
            out.append(p)
    return out


def setup_for(c):
    """The match setup of the current round (web/backend/api.py config): the club at home, every friend on their own spot."""
    if c["phase"] != "match":
        raise ValueError("choose an opponent first")
    opp = c["opp"]["team"]
    return {"home": c["club"], "away": c["teams"].get(opp, opp), "pitch": c["pitch"], "size": SIZE, "duration": c["duration"],
            "seed": _rng(c, "match", c["round"], c["attempt"]).randrange(1, 2147483647), "allow_draw": False, "control": "single",
            "record": False, "head_start": [1, 0] if c["head_start"] else [0, 0],
            "guests": [{"team": 0, "slot": s, "name": f["name"], "id": f["id"]} for f, s in zip(c["friends"], c["slots"])],
            "humans": [{"team": 0, "control": "single", "player": str(s)} for s in c["slots"]]}


def friend_rows(runs):
    """{friend id: {"name", "face", "matches", "w", stats..., "avg" (None before the first match), "best"}} over `runs`."""
    out = {}
    for c in runs:
        for f in c["friends"]:
            r = out.setdefault(f["id"], {"id": f["id"], "matches": 0, "w": 0, "rating_sum": 0.0, "best": 0.0, **{k: 0 for k in STATS}})
            r["name"], r["face"] = f["name"], f["face"]
            for m in c["log"]:
                s = m["friends"].get(f["id"])
                if s is None:
                    continue
                r["matches"] += 1
                r["w"] += int(m["won"])
                r["rating_sum"] += s["rating"]
                r["best"] = max(r["best"], s["rating"])
                for k in STATS:
                    r[k] += s[k]
    for r in out.values():
        r["avg"] = round(r.pop("rating_sum") / r["matches"], 2) if r["matches"] else None
    return out


def awards(c):
    """{"mvp", "spoon", "scorer": friend id} of a run: the best and the worst average rating, the most goals. Equal ratings: the
    goals and assists decide, then the order of the friends. Empty before the first match played to the end."""
    rows = [r for r in friend_rows([c]).values() if r["matches"]]
    if not rows:
        return {}
    by = sorted(rows, key=lambda r: (-r["avg"], -(r["goals"] + r["assists"])))
    out = {"mvp": by[0]["id"], "spoon": by[-1]["id"]}
    scorer = max(rows, key=lambda r: r["goals"])
    if scorer["goals"]:
        out["scorer"] = scorer["id"]
    return out


def friend_totals(runs):
    """Every friend over all the runs, the most matches first: friend_rows, "runs", "top_round" and how often each award."""
    rows = friend_rows(runs)
    for r in rows.values():
        r.update(runs=0, top_round=0, mvp=0, spoon=0, scorer=0)
    for c in runs:
        for f in c["friends"]:
            rows[f["id"]]["runs"] += 1
            rows[f["id"]]["top_round"] = max(rows[f["id"]]["top_round"], c["round"])
        if c["phase"] == "over":
            for k, fid in awards(c).items():
                rows[fid][k] += 1
    return sorted(rows.values(), key=lambda r: (-r["matches"], r["name"]))


def summary(c):
    """A run as one row of the list of runs."""
    return {"id": c["id"], "t": c["t"], "name": c["club"]["name"], "logo": c["club"]["logo"], "round": c["round"], "points": c["points"],
            "won": sum(m["won"] for m in c["log"]), "played": len(c["log"]), "summit": c["summit"], "friends": [f["name"] for f in c["friends"]]}


def view(c):
    """What the page shows next to the run itself."""
    boss = next(r for r in range(c["round"], ROUNDS + 1) if is_boss(r))
    return {"rounds": ROUNDS, "boss_every": BOSS_EVERY, "lives": LIVES, "level": round(level(c["round"])), "next_boss": boss,
            "levels": [round(level(r) + (KINDS["boss"][0] if is_boss(r) else 0)) for r in range(1, ROUNDS + 1)], "mates": mates(c),
            "steal": stealable(c) if c["phase"] == "reward" else [], "table": list(friend_rows([c]).values()), "awards": awards(c)}


# ------------------------------------------------------------------ updates

def choose(c, k):
    if c["phase"] != "choose" or not 0 <= int(k) < len(c["options"]):
        raise ValueError("no such opponent")
    c["opp"], c["options"], c["attempt"], c["phase"] = c["options"][int(k)], [], 1, "match"
    return c


def _next_round(c, world, identity):
    c["round"] += 1
    c["opp"], c["rewards"] = None, []
    _draw_options(c, world, identity)


def record(c, res, world, identity):
    """The result of the current match (a match result of the core; None: they left it, a loss)."""
    if c["phase"] != "match":
        raise ValueError("no match to record")
    opp = c["opp"]
    won = bool(res) and int(res["winner"]) == 0
    gf, ga = (int(res["scores"][0]), int(res["scores"][1])) if res else (0, 0)
    ids, friends = {f["id"] for f in c["friends"]}, {}
    for p in (res or {}).get("players", []):
        if int(p["team"]) == 0 and p["id"] in ids:
            friends[p["id"]] = {**{k: int(p.get(k, 0)) for k in STATS}, "rating": match_rating(p, gf, ga)}
    c["log"].append({"round": c["round"], "attempt": c["attempt"], "opp": opp["team"], "name": opp["name"], "kind": opp["kind"], "elo": opp["elo"],
                     "about": opp["about"], "gf": gf, "ga": ga, "won": won, "quit": res is None, "overtime": bool(res and res.get("overtime")),
                     "head_start": c["head_start"], "points": opp["points"] if won else 0, "friends": friends})
    c["head_start"] = False
    if won:
        c["points"] += opp["points"]
        if c["round"] >= ROUNDS:
            c["summit"], c["phase"] = True, "over"
            return c
        c["phase"] = "reward"
        c["rewards"] = [k for k in REWARDS if (k != "steal" or stealable(c))
                        and (k != "life" or (opp["kind"] in ("risky", "boss") and c["lives"] < LIVES))]
        return c
    c["lives"] -= 1
    if c["lives"] <= 0:
        c["phase"] = "over"
    elif opp["kind"] == "boss":
        c["attempt"] += 1                                    # a boss has to be beaten: the same one again
    else:
        _next_round(c, world, identity)
    return c


def reward(c, kind, world, identity, player="", leaves=""):
    """Takes a reward and goes on to the next round. steal: `player` of the beaten team comes, the teammate `leaves` goes."""
    if c["phase"] != "reward" or kind not in c["rewards"]:
        raise ValueError("no such reward")
    if kind == "steal":
        if player not in stealable(c):
            raise ValueError("that player cannot be stolen")
        slot = next((i for i in mate_slots(c) if c["club"]["lineup"][i] == leaves), None)
        if slot is None:
            raise ValueError("pick the teammate who leaves")
        c["club"]["lineup"][slot] = player
        c["teams"][CLUB] = c["club"]
        c["log"][-1]["stolen"] = [player, leaves]
    elif kind == "life":
        c["lives"] = min(LIVES, c["lives"] + 1)
    else:
        c[kind] = True
    c["log"][-1]["reward"] = kind
    _next_round(c, world, identity)
    return c


def mend(c, world, identity, known_teams):
    """Keeps an open run playable when a player or a team it uses was deleted from the game: another player of the first teammates'
    strength takes the place, and a deleted opponent is played as a made-up team with its name and line-up. True if it changed."""
    changed = False

    def fix(lineup, key):
        nonlocal changed
        for i, p in enumerate(lineup):
            if p not in world["players"]:
                lineup[i] = _near({x: e for x, e in world["players"].items() if x not in lineup}, MATE_ELO, 1, _rng(c, "mend", key, i))[0]
                changed = True
    for tid, d in c["teams"].items():
        fix(d["lineup"], tid)
    for o in c["options"] + ([c["opp"]] if c["opp"] else []):
        if o["team"] not in c["teams"] and o["team"] not in known_teams:
            fix(o["lineup"], o["team"])
            c["teams"][o["team"]] = {"id": o["team"], **identity(_rng(c, "mend", o["team"]), ()), "name": o["name"], "league": "random",
                                     "lineup": (o["lineup"] * SIZE)[:SIZE]}
            changed = True
        elif o["team"] in c["teams"]:
            o["lineup"] = list(c["teams"][o["team"]]["lineup"])
    return changed


def abandon(c):
    if c["phase"] != "over":
        c["phase"], c["abandoned"] = "over", True
    return c
