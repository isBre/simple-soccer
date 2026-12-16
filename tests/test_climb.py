"""The Climb (soccer/game/climb.py): the ladder (levels rise, a boss every 5th round), the same seed gives the same choices, lives,
points and rewards (a steal only for a teammate of the AI, a life only after a risky or boss win), a boss played again after a loss, the
summit, friend statistics and awards, a world without ratings, and a run that outlives a deleted player or team. Then the runs and the
friends in a temporary local/data.db, and one real match with three friends and a head start. No ratings needed.

  python3 tests/test_climb.py"""
import copy
import json
import os
import random
import sys
import tempfile

from soccer.game import climb as cl
from soccer.game import datadb
from web.backend import api

PLAYERS = {"p%03d" % i: 1000.0 + 4.0 * i for i in range(400)}
TEAMS = {"t%02d" % i: {"name": "Team %d" % i, "elo": 1300.0 + 45.0 * i, "lineup": ["p%03d" % (40 + 9 * i + k) for k in range(5)]} for i in range(22)}
WORLD = {"players": PLAYERS, "teams": TEAMS}                  # teams up to 2245: above that the opponents are made up
CLUB = {"name": "Friends FC", "short": "FRI", "colors": {"primary": "e74c3c", "secondary": "ffffff"}, "kit": "solid", "logo": {}}


def check(name, ok, detail=""):
    print("%-28s %s  %s" % (name, "OK  " if ok else "FAIL", detail))
    return ok


def friends(n):
    return [{"id": "friend_%d" % i, "name": "F%d" % i, "face": {}} for i in range(n)]


def new(n=3, seed=7, world=WORLD):
    return cl.create("r%d" % seed, CLUB, friends(n), world, api.random_identity, seed, when="2026-12-16T20:00:00")


def result(c, won, goals=1):
    """A result: the first friend scores everything, the last one only misplaces passes."""
    ids = [f["id"] for f in c["friends"]]
    return {"winner": 0 if won else 1, "scores": [goals, 0] if won else [0, goals], "overtime": False,
            "players": [{"id": i, "team": 0, "goals": goals if won and k == 0 else 0, "passes_failed": 20 if k == len(ids) - 1 else 0}
                        for k, i in enumerate(ids)] + [{"id": "p001", "team": 1, "goals": 0 if won else goals}]}


def play(c, won, k=0, take=None):
    if c["phase"] == "choose":
        cl.choose(c, k)
    cl.record(c, result(c, won), WORLD, api.random_identity)
    if c["phase"] == "reward" and take:
        cl.reward(c, take, WORLD, api.random_identity)
    return c


def refuses(f, *a, **k):
    try:
        f(*a, **k)
        return False
    except ValueError:
        return True


def main():
    ok = True
    c = new()
    ok &= check("new run", c["phase"] == "choose" and [o["kind"] for o in c["options"]] == ["safe", "risky"] and c["lives"] == 3
                and len(cl.mates(c)) == 2 and all(abs(PLAYERS[p] - cl.MATE_ELO) <= 60 for p in cl.mates(c))
                and c["options"][0]["elo"] < c["options"][1]["elo"], str([(o["name"], o["elo"]) for o in c["options"]]))
    ok &= check("same seed", json.dumps(c) == json.dumps(new()) and json.dumps(c) != json.dumps(new(seed=8)))
    ok &= check("2 to 5 friends", refuses(new, 1) and refuses(new, 6) and len(cl.mates(new(5))) == 0)
    lv = [cl.level(r) for r in range(1, cl.ROUNDS + 1)]
    ok &= check("levels", lv == sorted(lv) and lv[0] == cl.LEVEL_FROM and lv[-1] == cl.LEVEL_TO and [r for r in range(1, 21) if cl.is_boss(r)] == [5, 10, 15, 20])

    # a steal: the player comes, the teammate leaves, the friends' spots never change
    cl.choose(c, 0)
    first = copy.deepcopy(c)
    cl.record(c, result(c, True), WORLD, api.random_identity)
    steal, leaves = cl.stealable(c)[0], cl.mates(c)[1]
    bad = [refuses(cl.reward, copy.deepcopy(c), "steal", WORLD, api.random_identity, p, q) for p, q in (("p399", leaves), (steal, "p399"), (steal, ""))]
    ok &= check("rewards, safe win", c["rewards"] == ["steal", "head_start", "scout"] and c["points"] == 1 and all(bad))
    cl.reward(c, "steal", WORLD, api.random_identity, steal, leaves)
    ok &= check("steal", steal in cl.mates(c) and leaves not in cl.mates(c) and c["round"] == 2 and c["phase"] == "choose")
    ok &= check("recorded once", refuses(cl.record, c, result(c, True), WORLD, api.random_identity))

    # a loss costs a life and the round goes by; a scout shows a third, easier opponent once
    play(c, False, 1)
    ok &= check("loss", c["lives"] == 2 and c["round"] == 3 and c["points"] == 1 and c["phase"] == "choose")
    cl.choose(c, 1)
    cl.record(c, result(c, True), WORLD, api.random_identity)
    ok &= check("life after a risky win", "life" in c["rewards"])
    cl.reward(c, "scout", WORLD, api.random_identity)
    kinds = [o["kind"] for o in c["options"]]
    ok &= check("scout", kinds == ["safe", "risky", "scouted"] and c["options"][2]["elo"] < c["options"][1]["elo"] and not c["scout"])
    play(c, True, 1, "head_start")
    ok &= check("boss", c["round"] == 5 and [o["kind"] for o in c["options"]] == ["boss"])
    cl.choose(c, 0)
    s1 = cl.setup_for(c)
    boss = c["opp"]["team"]
    cl.record(c, result(c, False), WORLD, api.random_identity)
    s2 = cl.setup_for(c)
    ok &= check("boss again after a loss", c["phase"] == "match" and c["round"] == 5 and c["attempt"] == 2 and c["opp"]["team"] == boss and c["lives"] == 1
                and s1["head_start"] == [1, 0] and s2["head_start"] == [0, 0] and s1["seed"] != s2["seed"])
    cl.record(c, None, WORLD, api.random_identity)
    ok &= check("three losses", c["phase"] == "over" and c["lives"] == 0 and c["log"][-1]["quit"] and not c["summit"])
    aw, tot = cl.awards(c), {r["id"]: r for r in cl.friend_totals([c])}
    ok &= check("friends", aw == {"mvp": "friend_0", "spoon": "friend_2", "scorer": "friend_0"} and tot["friend_0"]["goals"] == 3
                and tot["friend_0"]["matches"] == 5 and tot["friend_0"]["mvp"] == 1 and tot["friend_2"]["spoon"] == 1 and tot["friend_0"]["avg"] > tot["friend_2"]["avg"])

    # the whole ladder: nobody is played twice, made-up teams where the world has none, the summit at the end
    w = new(5, 3)
    never = True
    while w["phase"] != "over":
        play(w, True, 0)
        if w["phase"] == "reward":
            never &= "steal" not in w["rewards"] and "life" not in w["rewards"]
            cl.reward(w, "head_start", WORLD, api.random_identity)
    opps = [m["opp"] for m in w["log"]]
    ok &= check("summit", w["summit"] and len(opps) == 20 and len(set(opps)) == 20 and any(m["about"] for m in w["log"]) and any(not m["about"] for m in w["log"])
                and w["points"] == 16 + 4 * 3, "%d made-up opponents" % sum(m["about"] for m in w["log"]))
    ok &= check("five friends", never, "no steal, no life with all three")
    off = [abs(m["elo"] - (cl.level(m["round"]) + cl.KINDS[m["kind"]][0])) for m in w["log"] if m["kind"] != "boss"]
    ok &= check("near the level", max(off) <= 130, "at most %.0f Elo off" % max(off))

    high = {"players": PLAYERS, "teams": {**TEAMS, "king": {"name": "King", "elo": 2766.0, "lineup": ["p390"] * 5}}}
    k = new(5, 4, high)
    while k["phase"] != "over":
        cl.choose(k, 0)
        cl.record(k, result(k, True), high, api.random_identity)
        if k["phase"] == "reward":
            cl.reward(k, "scout", high, api.random_identity)
    ok &= check("strongest at the summit", [m["opp"] for m in k["log"]].index("king") == 19)

    flat = {"players": {p: 1500.0 for p in PLAYERS}, "teams": {}}
    n = cl.create("flat", CLUB, friends(2), flat, api.random_identity, 1)
    ok &= check("no ratings", len(n["options"]) == 2 and all(o["about"] for o in n["options"]) and len(cl.mates(n)) == 3)

    # a player of the club and the opponent are deleted from the game while the run is open
    less = {"players": {p: e for p, e in PLAYERS.items() if p != cl.mates(first)[0]}, "teams": {}}
    lost, opp = cl.mates(first)[0], first["opp"]["team"]
    changed = cl.mend(first, less, api.random_identity, {})
    ok &= check("mended", changed and lost not in cl.mates(first) and len(set(first["club"]["lineup"])) == 5 and isinstance(cl.setup_for(first)["away"], dict)
                and first["teams"][opp]["name"] == TEAMS[opp]["name"] and not cl.mend(first, less, api.random_identity, {}))

    with tempfile.TemporaryDirectory() as tmp:
        conn = datadb.connect(os.path.join(tmp, "data.db"))
        datadb.friend_save("friend_1", "Ada", {"hair": "bun"}, conn)
        datadb.friend_save("friend_2", "Bo", {}, conn)
        datadb.friend_save("friend_1", "Ada P", {"hair": "bun"}, conn)
        hid = datadb.friend_hide("friend_2", conn) and not datadb.friend_hide("nobody", conn)
        datadb.climb_save(w, conn)
        datadb.climb_save(first, conn)
        back = datadb.climb_open(conn)
        datadb.climb_save(cl.abandon(back), conn)
        ok &= check("stored", hid and datadb.friends(conn) == [{"id": "friend_1", "name": "Ada P", "face": {"hair": "bun"}}] and back["id"] == first["id"]
                    and datadb.climb_open(conn) is None and len(datadb.climbs(conn)) == 2)
        conn.close()

    # a real match: three friends on their spots under their names, 1-0 up before the kickoff
    pool = random.Random(5).sample([p.id for p in api.players().values() if p.kind == "rules" and not p.hidden], 30)
    real = {"players": {p: 1400.0 + 5 * k for k, p in enumerate(pool)}, "teams": {}}
    m = cl.create("real", CLUB, friends(3), real, api.random_identity, 11, duration=20.0)
    cl.choose(m, 0)
    m["head_start"] = True
    from soccer.game.play import new_game
    g = new_game(api.config(cl.setup_for(m)))
    ok &= check("head start", g.match.scores == [1, 0] and len(g.people.humans) == 3)
    res = api.play(cl.setup_for(m))
    goals = sum(e["team"] == 0 for e in res["events"]), sum(e["team"] == 1 for e in res["events"])
    names = {p["slot"]: p["id"] for p in res["players"] if p["team"] == 0}
    cl.record(m, res, real, api.random_identity)
    ok &= check("real match", res["scores"] == [goals[0] + 1, goals[1]] and [names[s] for s in m["slots"]] == ["friend_0", "friend_1", "friend_2"]
                and set(m["log"][0]["friends"]) == {"friend_0", "friend_1", "friend_2"}, "%s, spots %s" % (res["scores"], m["slots"]))
    print("TOTAL ->", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
