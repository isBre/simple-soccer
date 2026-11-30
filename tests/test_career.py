"""Become a Legend (soccer/game/career.py): the world (4 divisions of 8 by Elo, you at a weak club of the bottom one), a season
of 14 matchdays (every pair home and away), match ratings inside 3-10, promotion and relegation (2 up, 2 down), offers that are the
same for the same seed, and a whole season played with quick results (no match core: fast).

  python3 tests/test_career.py"""
import copy
import sys

from soccer.game import career as cr

NAMES = ["t%02d" % i for i in range(34)]
ELOS = {t: 1900.0 - 20 * i for i, t in enumerate(NAMES)}     # t00 the strongest; t32, t33 left out of the world


def check(name, ok, detail=""):
    print("%-28s %s  %s" % (name, "OK  " if ok else "FAIL", detail))
    return ok


def play_season(c):
    """Every matchday with quick results (your matches too, with made-up statistics for you)."""
    while not c["season_over"]:
        fx = cr.current_round(c)["fixtures"]
        for i in cr.pending(c):
            res = cr.quick_result(c, fx[i], i)
            if c["club"] in (fx[i]["home"], fx[i]["away"]):
                side = 0 if fx[i]["home"] == c["club"] else 1
                res["players"] = [{"id": cr.YOU, "name": c["you"]["name"], "team": side, "slot": c["slot"], "goals": 1, "assists": 1,
                                   "key_passes": 2, "tackles": 1}]
            cr.record(c, i, res)
        cr.finish_round(c)
    return c


def main():
    ok = True
    c = cr.create({"name": "Ada Pitch", "role": "mid"}, ELOS, 42, duration=60.0)
    world = sum(c["divisions"], [])
    ok &= check("world", [len(d) for d in c["divisions"]] == [8, 8, 8, 8] and set(world) == set(NAMES[:32])
                and c["divisions"][0][0] == "t00" and c["club"] in c["divisions"][3][-3:], c["club"])
    ok &= check("your spot", c["slot"] == cr.role_slot("mid") and cr.role_slot("fwd") != cr.role_slot("def"))
    pairs = [(f["home"], f["away"]) for r in c["rounds"] for f in r["fixtures"]]
    ok &= check("season", len(c["rounds"]) == 14 and len(pairs) == 14 * 16 and len(set(pairs)) == len(pairs)
                and all((b, a) in pairs for a, b in pairs))
    i = cr.my_fixture(c)
    s = cr.setup_for(c, i, you=True)
    side = s["humans"][0]["team"]
    ok &= check("your match", s["guest"]["name"] == "Ada Pitch" and s["guest"]["slot"] == c["slot"] and s["player"] == str(c["slot"])
                and (s["home"], s["away"])[side] == c["club"])
    low = cr.match_rating({"passes_failed": 100}, 0, 9)
    high = cr.match_rating({"goals": 9, "assists": 9, "key_passes": 9}, 9, 0)
    ok &= check("ratings", low == 3.0 and high == 10.0 and 3.0 < cr.match_rating({"goals": 1}, 1, 0) < 10.0, "%s %s" % (low, high))
    again = cr.create({"name": "Ada Pitch", "role": "mid"}, ELOS, 42, duration=60.0)
    a, b = play_season(copy.deepcopy(c)), play_season(again)
    ok &= check("same seed, same season", a["history"] == b["history"] and a["offers"] == b["offers"] and a["ends"] == b["ends"])
    e = a["ends"]
    moved_ok = all(e["tables"][d][k]["id"] in a["next_divisions"][d - 1] for d in range(1, 4) for k in range(2)) and \
        all(e["tables"][d][-1 - k]["id"] in a["next_divisions"][d + 1] for d in range(3) for k in range(2))
    ok &= check("promotion and relegation", moved_ok and [len(d) for d in a["next_divisions"]] == [8, 8, 8, 8])
    h = a["history"][-1]
    ok &= check("your season", h["apps"] == 14 and h["goals"] == 14 and a["legend"] >= 14 * 3, "rep %.1f legend %d awards %s" % (a["rep"], a["legend"], h["awards"]))
    ok &= check("offers", 0 < len(a["offers"]) <= 3 and all(o["club"] != a["club"] for o in a["offers"]), str(a["offers"]))
    cr.accept(a, a["offers"][0]["club"])
    cr.next_season(a)
    ok &= check("next season", a["season"] == 2 and a["round_index"] == 0 and a["me"]["apps"] == 0 and len(a["rounds"]) == 14
                and cr.my_fixture(a) is not None and a["club"] == b["offers"][0]["club"])
    print("TOTAL ->", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
