"""Become a Coach (soccer/game/coach.py): the world (unique players, 6 or 8 clubs per division from the pool, free agents), prices
from performances only (form and level, never Elo), the transfer market (bids, the hidden threshold, part-exchange, a seller
replacing a player from the free agents, squad limits, the budget), wages and match money, the board's target and the sacking,
promotion and relegation, and the same season for the same seed. Results are made up here (no match core: fast).

  python3 tests/test_coach.py"""
import copy
import json
import random
import sys

from soccer.game import coach as co


def check(name, ok, detail=""):
    print("%-30s %s  %s" % (name, "OK  " if ok else "FAIL", detail))
    return ok


def world(n_players=140, seed=7):
    """Clubs of 5 different players each (as many as per_division asks) and the rest free agents; priors from 5.6 to 7.2,
    every seventh player unproven."""
    ids = ["p%03d" % i for i in range(n_players)]
    per = co.per_division(n_players)
    n_clubs = per * len(co.DIVISIONS)
    clubs = [{"id": "c%02d" % k, "name": "Club %d" % k, "short": "C%d" % k, "colors": {"primary": "ff0000", "secondary": "ffffff"},
              "kit": "solid", "logo": {}, "lineup": ids[5 * k:5 * k + 5], "league": "random"} for k in range(n_clubs)]
    free = ids[5 * n_clubs:]
    info = {p: {"name": "Player %s" % p, "kind": "rules"} for p in ids}
    rng = random.Random(seed)
    priors = {p: None if i % 7 == 0 else round(5.6 + 1.6 * rng.random(), 2) for i, p in enumerate(ids)}
    return clubs, free, info, priors


def fake_result(c, f, k, stars=(), duds=(), lose=""):
    """A made-up match result of fixture f: a score from a seeded coin, a stat line for every starter (players in `stars` score
    twice, players in `duds` lose the ball all match)."""
    rng = random.Random("%d/%d/%d/%d" % (c["seed"], c["season"], c["round_index"], k))
    hg, ag = rng.randrange(4), rng.randrange(4)
    if lose in (f["home"], f["away"]):
        hg, ag = (0, 3) if f["home"] == lose else (3, 0)
    rows = []
    for side, team in enumerate((f["home"], f["away"])):
        for slot, pid in enumerate(c["teams"][team]["lineup"]):
            row = {"id": pid, "name": c["players"][pid]["name"], "team": side, "slot": slot, "goals": 0, "assists": 0,
                   "key_passes": rng.randrange(2), "passes_ok": rng.randrange(10), "passes_failed": rng.randrange(4)}
            if pid in stars:
                row.update(goals=2, assists=1, key_passes=3)
            if pid in duds:
                row.update(passes_failed=60, passes_ok=0)
            rows.append(row)
    return {"teams": [f["home"], f["away"]], "scores": [hg, ag], "events": [], "players": rows}


def play_round(c, **kw):
    fx = co.current_round(c)["fixtures"]
    for i in co.pending(c):
        co.record(c, i, fake_result(c, fx[i], i, **kw))
    co.finish_round(c)


def play_season(c, **kw):
    while not c["season_over"]:
        play_round(c, **kw)
    return c


def main():
    ok = True
    clubs, free, info, priors = world()
    c = co.create({"name": "Ada Bench"}, clubs, free, info, priors, 42, duration=60.0)
    squads = [p for s in c["squads"].values() for p in s]
    ok &= check("world: unique players", len(squads) == len(set(squads)) == 120 and not set(squads) & set(c["free"])
                and len(c["free"]) == 20 and all(c["players"][p]["club"] == t for t, s in c["squads"].items() for p in s))
    ok &= check("divisions by pool size", [len(d) for d in c["divisions"]] == [6] * 4 and co.per_division(256) == 8
                and co.per_division(127) == 6 and co.per_division(161) == 6, str([len(d) for d in c["divisions"]]))
    worth = [sum(co.squad_worth(c, t) for t in ids) / len(ids) for ids in c["divisions"]]
    ok &= check("divisions by squad worth", worth == sorted(worth, reverse=True) and c["club"] in c["divisions"][3][-3:])
    ok &= check("season", len(c["rounds"]) == 10 and all(len(r["fixtures"]) == 12 for r in c["rounds"]))
    ok &= check("no Elo anywhere", '"elo"' not in json.dumps(c))

    a = {"name": "A", "kind": "rules"}
    pa, pb = co._new_player(a, 6.5), co._new_player({"name": "B", "kind": "net"}, 6.5)
    pa["r"] = pb["r"] = [[7.5, 2]] * 6
    ok &= check("same play, same price", co.value_of(pa) == co.value_of(pb))
    pc = copy.deepcopy(pa)
    pc["r"] = [[7.5, 0]] * 6
    ok &= check("level counts", co.value_of(pc) > co.value_of(pa))

    s = co.setup_for(c, co.my_fixture(c))
    side = 0 if s["home"]["id"] == c["club"] else 1
    ok &= check("your match", (s["home"], s["away"])[side]["lineup"] == c["teams"][c["club"]]["lineup"] and s["control"] == "none")

    star, dud = c["teams"][c["club"]]["lineup"][0], c["teams"][c["club"]]["lineup"][1]
    v_star, v_dud, money0 = c["players"][star]["value"], c["players"][dud]["value"], c["money"][c["club"]]
    for _ in range(3):
        play_round(c, stars={star}, duds={dud})
    ok &= check("values follow form", c["players"][star]["value"] > v_star and c["players"][dud]["value"] < v_dud,
                "%d -> %d, %d -> %d" % (v_star, c["players"][star]["value"], v_dud, c["players"][dud]["value"]))
    ok &= check("money moves", c["money"][c["club"]] != money0 and any(x["what"] == "Wages" for x in c["ledger"])
                and any(x["what"] == "TV money" for x in c["ledger"]))

    while c["round_index"] < len(c["rounds"]) // 2:
        play_round(c)
    ok &= check("mid-season window", c["window"] == "mid" and bool(c["target"]["text"]))
    b = copy.deepcopy(c)
    me = b["club"]
    target = next(p for t in b["divisions"][3] if t != me for p in b["squads"][t])
    seller = b["players"][target]["club"]
    b["money"][me] = 10 ** 8
    try:
        co.bid(b, target, 10 ** 9)
        ok &= check("budget", False)
    except ValueError:
        ok &= check("budget", True)
    co.bid(b, target, 0)
    ok &= check("low bid refused", not b["last"]["ok"] and b["players"][target]["club"] == seller)
    co.bid(b, target, 0)
    try:
        co.bid(b, target, 10 ** 7)
        ok &= check("one raise only", False)
    except ValueError:
        ok &= check("one raise only", True)
    target2 = next(p for t in b["divisions"][3] if t not in (me, seller) for p in b["squads"][t])
    seller2 = b["players"][target2]["club"]
    free_before = len(b["free"])
    co.bid(b, target2, co.ask(b, target2) * 2)
    ok &= check("buy", b["last"]["ok"] and b["players"][target2]["club"] == me and target2 in b["squads"][me]
                and len(b["squads"][seller2]) == 5 and len(b["free"]) == free_before - 1 and b["players"][target2]["paid"] > 0)
    co.sign_free(b, b["free"][0])
    try:
        co.sign_free(b, b["free"][0])
        ok &= check("squad limit", False)
    except ValueError:
        ok &= check("squad limit", len(b["squads"][me]) == co.SQUAD_MAX)
    swap = b["teams"][me]["lineup"][-1]
    target3 = next(p for t in b["divisions"][2] for p in b["squads"][t])
    seller3 = b["players"][target3]["club"]
    co.bid(b, target3, co.ask(b, target3), swap=swap)
    ok &= check("part-exchange", b["players"][target3]["club"] == me and b["players"][swap]["club"] == seller3
                and len(b["squads"][seller3]) == 5)
    while len(b["squads"][me]) > co.SQUAD_MIN:
        co.release(b, b["squads"][me][-1])
    try:
        co.release(b, b["squads"][me][0])
        ok &= check("squad minimum", False)
    except ValueError:
        ok &= check("squad minimum", True)
    co.set_lineup(b, list(reversed(b["squads"][me])))
    ok &= check("line-up", b["teams"][me]["lineup"] == list(reversed(b["squads"][me])))

    again = co.create({"name": "Ada Bench"}, clubs, free, info, priors, 42, duration=60.0)
    x, y = play_season(copy.deepcopy(again)), play_season(again)
    ok &= check("same seed, same season", x["history"] == y["history"] and x["transfers"] == y["transfers"] and x["money"] == y["money"])
    e = x["ends"]
    moved_ok = all(e["tables"][d][k]["id"] in x["next_divisions"][d - 1] for d in range(1, 4) for k in range(2)) and \
        all(e["tables"][d][-1 - k]["id"] in x["next_divisions"][d + 1] for d in range(3) for k in range(2))
    ok &= check("promotion and relegation", moved_ok and [len(d) for d in x["next_divisions"]] == [6] * 4)
    ok &= check("prize money", any(l["what"].startswith("Prize money") for l in x["ledger"]) and x["window"] == "end")
    ok &= check("every club fields 5", all(len(s) >= 5 and len(x["teams"][t]["lineup"]) == 5 for t, s in x["squads"].items()))
    h = x["history"][-1]
    ok &= check("your season", h["w"] + h["d"] + h["l"] == 10 and bool(h["target"]), "%s: %s, pos %d, %s" % (h["target"], "hit" if h["hit"] else "missed", h["pos"], h["awards"]))
    if not x["sacked"]:
        co.next_season(x)
        ok &= check("next season", x["season"] == 2 and x["round_index"] == 0 and bool(x["target"]) and co.my_fixture(x) is not None
                    and all(p["season"]["apps"] == 0 for p in x["players"].values()))

    z = copy.deepcopy(c)
    z["confidence"] = 1.0
    z["rep"] = 60.0
    while not z["sacked"] and not z["season_over"]:
        play_round(z, lose=z["club"])
    old = z["club"]
    ok &= check("sacked", z["sacked"] and 0 < len(z["jobs"]) <= 3 and all(j["club"] != old for j in z["jobs"]) and co.my_fixture(z) is None)
    co.accept_job(z, z["jobs"][0]["club"])
    ok &= check("a new job", not z["sacked"] and z["club"] != old and z["confidence"] > 0)
    print("TOTAL ->", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
