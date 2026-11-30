"""The tournaments (soccer/game/tournament.py) against stored ones (tests/golden/tournament.json): 8 tournaments of every format
(league with an odd number of teams, knockout of 4 / 8 / 16, groups + knockout) played with made-up results; the shuffled
teams, every fixture, every match seed, the results, standings and player statistics must be identical. Also checks the
knockout round names, home and away (two legs: mirrored league rounds, a knockout tie on aggregate, away goals, a replay) and the
made-up teams of a random-teams tournament (web/backend/api.py random_teams: a match can be set up from them).

  python3 tests/test_tournament.py [--update]"""
import sys

from soccer.game import tournament as tn
from soccer.game.data import database
import golden

CASES = [[0, 5, 1], [0, 6, 12345], [0, 16, 777], [1, 4, 2], [1, 8, 99999], [1, 16, 31337], [2, 8, 4242], [2, 16, 5]]


def fake(t_seed, ri, idx, fix):
    """The made-up result of a match."""
    h = (t_seed * 31 + ri * 7 + idx * 13) % 11
    hg, ag = h % 3, (h * 5 + idx) % 3
    winner = 0 if hg > ag else 1 if ag > hg else -1
    shoot = []
    if fix["stage"] == "ko" and winner == -1:
        shoot, winner = ([3, 2], 0) if h % 2 == 0 else ([2, 3], 1)
    ev = [{"clock": 30.0 * (k + 1), "team": 0, "scorer_name": "H%d" % k, "own": False} for k in range(hg)]
    ev += [{"clock": 31.0 * (k + 1), "team": 1, "scorer_name": "A%d" % k, "own": k == 1} for k in range(ag)]
    rh, ra = 6.0 + 0.5 * hg, 6.25 + 0.5 * ag
    pl = [{"uid": 0, "id": fix["home"] + "_1", "name": "Home " + fix["home"], "team": 0, "role": "MID", "goals": hg, "assists": 0,
           "saves": 1, "shots": hg + 2, "rating": rh},
          {"uid": 1, "id": fix["away"] + "_1", "name": "Away " + fix["away"], "team": 1, "role": "FWD", "goals": ag,
           "assists": 1 if ag > 0 else 0, "saves": 0, "shots": ag + 1, "rating": ra}]
    return {"teams": [fix["home"], fix["away"]], "scores": [hg, ag], "shootout": shoot, "winner": winner, "events": ev, "players": pl,
            "mom": 0 if rh >= ra else 1}


def play_python():
    ids = sorted(t.id for t in database().teams.values() if t.rl_eval)
    out = []
    for fmt, n, seed in CASES:
        t = tn.create(fmt, ids[:n], ids[0], "arena", 3, 60.0, seed)
        seeds, guard = [], 0
        while not t["finished"] and guard < 200:
            guard += 1
            ri = t["round_index"]
            fixtures = list(tn.current_round(t)["fixtures"])
            for idx, f in enumerate(fixtures):
                if f["played"]:
                    continue
                s = tn.setup_for(t, idx)
                seeds.append([s["seed"], s["allow_draw"]])
                tn.record(t, idx, fake(t["t_seed"], ri, idx, f))
        st = [tn.standings(t)] if fmt == tn.LEAGUE else [tn.standings(t, 0), tn.standings(t, 1)] if fmt == tn.GROUPS else []
        out.append({"t": t, "seeds": seeds, "standings": st})
    return out


def play_python_names():
    """The rounds of a 16-team knockout (Python), for the names."""
    ids = sorted(t.id for t in database().teams.values() if t.rl_eval)
    t = tn.create(tn.KNOCKOUT, ids[:16], ids[0], "arena", 3, 60.0, 3)
    while not t["finished"]:
        ri = t["round_index"]
        for idx, f in enumerate(list(tn.current_round(t)["fixtures"])):
            tn.record(t, idx, fake(3, ri, idx, f))
    return t["rounds"]


def result(fix, hg, ag):
    """A result with these goals (no players): the winner is decided by the goals, a level replay never happens."""
    return {"teams": [fix["home"], fix["away"]], "scores": [hg, ag], "winner": 0 if hg > ag else 1 if ag > hg else -1, "events": [],
            "players": []}


def check_legs():
    """Two legs: a league plays every pair twice (home and away swapped); a 4-team knockout: tie 0 won on aggregate, tie 1 level on
    aggregate and on away goals (a replay is added), the final won on away goals."""
    ids = sorted(t.id for t in database().teams.values() if t.rl_eval)
    lg = tn.create(tn.LEAGUE, ids[:4], ids[0], "arena", 3, 60.0, 5, legs=2)
    pairs = [(f["home"], f["away"]) for r in lg["rounds"] for f in r["fixtures"]]
    ok = len(lg["rounds"]) == 6 and len(set(pairs)) == 12 and all((b, a) in pairs for a, b in pairs) and lg["legs"] == 2
    one = tn.create(tn.LEAGUE, ids[:4], ids[0], "arena", 3, 60.0, 5)
    ok = ok and "legs" not in one and len(one["rounds"]) == 3
    t = tn.create(tn.KNOCKOUT, ids[:4], ids[0], "arena", 3, 60.0, 9, legs=2)
    r = t["rounds"][0]
    ok = ok and [f["leg"] for f in r["fixtures"]] == [1, 1, 2, 2] and tn.setup_for(t, 0)["allow_draw"]
    goals = {(0, 1): (2, 0), (1, 1): (1, 1), (0, 2): (1, 1), (1, 2): (1, 1)}   # (tie, leg): tie 0 3-1 on aggregate, tie 1 2-2 and away 1-1
    for i, f in enumerate(list(r["fixtures"])):
        tn.record(t, i, result(f, *goals[(f["tie"], f["leg"])]))
    replay = [i for i, f in enumerate(r["fixtures"]) if f["leg"] == 0]
    ok = ok and t["round_index"] == 0 and len(replay) == 1 and not tn.setup_for(t, replay[0])["allow_draw"]
    tie0 = [f for f in r["fixtures"] if f["tie"] == 0]
    ok = ok and tie0[1]["agg"] == [1, 3]
    rf = r["fixtures"][replay[0]]
    tn.record(t, replay[0], result(rf, 0, 1))
    final = tn.current_round(t)
    ok = ok and t["round_index"] == 1 and final["name"] == "Final" and {final["fixtures"][0]["home"], final["fixtures"][0]["away"]} == {
        tie0[0]["home"], rf["away"]}
    tn.record(t, 0, result(final["fixtures"][0], 0, 1))            # 1st leg: H 0-1 A
    tn.record(t, 1, result(final["fixtures"][1], 1, 2))            # 2nd leg: A 1-2 H: 2-2 on aggregate, H scored 2 away, A 1
    ok = ok and t["finished"] and t["champion"] == final["fixtures"][0]["home"] and final["fixtures"][1]["agg_note"] == "away goals"
    print("%-24s %s" % ("home and away", "OK  " if ok else "FAIL"))
    return ok


def check_random_teams():
    """Made-up teams: five different players who can play the size, names not repeated; a match is set up from the dicts."""
    import random as rnd
    from web.backend import api
    teams = api.random_teams(6, 3, rnd.Random(4))
    ok = len({d["name"] for d in teams}) == 6 and all(len(set(d["lineup"])) == 5 for d in teams)
    ok = ok and all(api.team_from(d).can_play(3) for d in teams)
    c = api.config({"home": teams[0], "away": teams[1], "size": 3, "duration": 30, "seed": 3})
    ok = ok and [x.id for x in c.teams] == [teams[0]["id"], teams[1]["id"]]
    g = api.config({"home": teams[0], "away": "aurora", "size": 3, "guest": {"team": 0, "slot": 1, "name": "Ada Pitch", "id": "you"}})
    ok = ok and [p.name for p, _, _, _ in g.teams[0].lineup(3)][1] == "Ada Pitch"
    print("%-24s %s" % ("random teams", "OK  " if ok else "FAIL"))
    return ok


def main():
    python = play_python()
    labels = ["%s %d teams seed %d" % (tn.FORMAT_NAMES[fmt], n, seed) for fmt, n, seed in CASES]
    ok = golden.check("tournament", {"cases": labels, "tournaments": python}, "--update" in sys.argv,
                      "tournaments (%d)" % len(CASES))
    names = [r["name"] for r in play_python_names()]
    good = names == ["Round of 16", "Quarter-finals", "Semi-finals", "Final"]
    print("%-24s %s  %s" % ("knockout round names", "OK  " if good else "FAIL", names))
    ok = ok and good
    ok = check_legs() and ok
    ok = check_random_teams() and ok
    print("TOTAL ->", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
