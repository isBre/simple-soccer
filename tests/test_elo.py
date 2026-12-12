"""The ratings (elo/) on made-up results drawn from known strengths (no match is simulated; a few seconds):

  players     player Elo from pickups (random sides of 3): strengths recovered on the pinned scale (rule-based average 1500)
  teams       team Elo from team matches: recovered, and nothing a player does in pickups changes it (separate ratings)
  intervals   intervals shrink with more games and do not carry the uncertainty of where the whole scale sits
  pinned      adding a strong new player with its pickups does not move the scale
  stale       pickups and team results whose files changed (another sha) stop counting
  goals       the goals model recovers attack / defence strengths of players (from pickups) and of teams
  estimate    rating_with_offsets / strength_vs_fixed (the estimated Elo during training: one player in pickups) recover it
  database    two processes writing at once lose nothing; the rating history is thinned as it ages
  metrics     pmetrics rows give per-90 rates and intervals over the current file and metrics version only (elo/metrics.py)
  metric elo  the ridge fit of Elo on the per-90 profile recovers a made-up linear rule (leave-one-out R², the push, a
              bootstrap interval around the truth, split-half agreement); a size with too few players gets no fit
  squads      every player's squad (a team of copies): squads play squads only (against a team it never counts), pinned to
              the rule-based players' squads, a player row carries its squad's rating
  draw        pickups of the old random draw (draw 1) stop counting, team results keep counting
  schedule    pickups draw distinct players, a focus player is in every match, uncertain players are drawn more; a team
              without games is paired first
  cache       the server's caches (elo/stale.py): one thread computes a result while the others asking for it wait (an
              error reaches them all, a later call computes again); the caches saved at a restart come back without
              their roster (only served as outdated results), and a file of another engine is not read
  ranked      a person's Elo (elo/ranked.py): the near-Elo draw (the far ones left out, never fewer than PICKUP_MIN; the same
              as RL pickup training's), 2N-1 distinct players per draw with a new unplaced player among them, the fit against
              fixed ratings recovers a strength, a match whose player changed brain or that was played under another engine
              no longer counts, a quit is a loss

  python3 tests/test_elo.py"""
import math
import multiprocessing as mp
import os
import random
import sys
import tempfile

from elo import BASE, db, model, schedule

FAILS = []
N = 3                              # the team size of the made-up pickups


def check(name, ok, detail=""):
    print("%s %s %s" % ("ok  " if ok else "FAIL", name, detail))
    if not ok:
        FAILS.append(name)


class FakeEntry:
    def __init__(self, eid, sub, kind="player", sha="x"):
        self.id, self.sub, self.sha, self.kind = eid, sub, sha, kind
        self.unit = kind == "player"
        self.squad = kind == "squad"
        self.pid = eid.split(":", 1)[1]

    def sizes(self):
        return [N]


class FakeRoster:
    def __init__(self, entries):
        self.entries = {e.id: e for e in entries}

    def at(self, size):
        return dict(self.entries)

    def players_at(self, size):
        return {i: e for i, e in self.entries.items() if e.unit}

    def teams_at(self, size):
        return {i: e for i, e in self.entries.items() if not e.unit}


def outcome(rng, d_elo, draws):
    p = 1.0 / (1.0 + 10 ** (-d_elo / 400.0))
    if rng.random() < draws:
        return 0.5
    return 1.0 if rng.random() < (p - draws / 2) / (1 - draws) else 0.0


def made_up_pickups(strength, matches, seed=1, draws=0.3, focus=None):
    """Summed pickup pairings ({a, b: comma-joined player ids, a_sha, b_sha, n, score, w, d, ga, gb}) from true player strengths:
    random sides of N, P(A wins) from the mean strengths of the sides."""
    rng = random.Random(seed)
    ids = sorted(strength)
    agg = {}
    for _ in range(matches):
        pick = rng.sample([i for i in ids if i != focus], 2 * N - (1 if focus else 0)) + ([focus] if focus else [])
        rng.shuffle(pick)
        A, B = sorted(pick[:N]), sorted(pick[N:])
        s = outcome(rng, sum(strength[i] for i in A) / N - sum(strength[i] for i in B) / N, draws)
        key = (",".join(A), ",".join(B))
        g = agg.setdefault(key, {"a": key[0], "b": key[1], "a_sha": ",".join("x" * N), "b_sha": ",".join("x" * N),
                                 "n": 0, "score": 0.0, "w": 0, "d": 0, "ga": 0, "gb": 0})
        g["n"] += 1
        g["score"] += s
        g["w"] += s == 1.0
        g["d"] += s == 0.5
        g["ga"] += 1 if s == 1.0 else 0
        g["gb"] += 1 if s == 0.0 else 0
    return list(agg.values())


def made_up_teams(strength, matches, seed=1, draws=0.15):
    rng = random.Random(seed)
    ids = sorted(strength)
    agg = {}
    for _ in range(matches):
        a, b = rng.sample(ids, 2)
        s = outcome(rng, strength[a] - strength[b], draws)
        g = agg.setdefault((a, b), {"a": a, "b": b, "a_sha": "x", "b_sha": "x", "n": 0, "score": 0.0, "w": 0, "d": 0, "ga": 0, "gb": 0})
        g["n"] += 1
        g["score"] += s
        g["w"] += s == 1.0
        g["d"] += s == 0.5
        g["ga"] += 1 if s == 1.0 else 0
        g["gb"] += 1 if s == 0.0 else 0
    return list(agg.values())


def players_world(n=24):
    strength = {"p%d" % i: 1200.0 + 600.0 * i / (n - 1) for i in range(n)}      # rule-based players
    return strength, [FakeEntry("player:" + i, "rules") for i in strength]


def teams_world():
    strength = {"team:t%d" % i: 1300.0 + 60.0 * i for i in range(8)}
    return strength, [FakeEntry(i, "rules", kind="team") for i in strength]


def test_players():
    strength, ents = players_world()
    ros = FakeRoster(ents)
    pk = model.valid_pickups(ros, N, made_up_pickups(strength, 30000))
    rat = model.fit_players(ros, N, pk)
    centre = sum(strength.values()) / len(strength)
    err = max(abs(rat["player:" + u]["elo"] - (strength[u] - centre + BASE)) for u in strength)
    check("players: strengths recovered from random sides", err < 60, "max error %.0f Elo" % err)
    mean = sum(rat["player:" + u]["elo"] for u in strength) / len(strength)
    check("players: the rule-based average is pinned at 1500", abs(mean - BASE) < 1e-6, "%.3f" % mean)
    games = rat["player:p5"]["games"]
    check("players: a player's games are the pickups it played in", 0.8 * 30000 * 2 * N / 24 < games < 1.2 * 30000 * 2 * N / 24, "%d" % games)


def test_teams():
    ts, tents = teams_world()
    ps, pents = players_world()
    ros = FakeRoster(tents + pents)
    groups = model.valid_groups(ros, N, made_up_teams(ts, 6000))
    rat = model.fit_teams(ros, N, groups)
    centre = sum(ts.values()) / len(ts)
    err = max(abs(rat[t]["elo"] - (ts[t] - centre + BASE)) for t in ts)
    check("teams: their own ratings recovered", err < 40, "max error %.0f Elo" % err)
    pk = model.valid_pickups(ros, N, made_up_pickups(ps, 3000))
    again = model.fit_teams(ros, N, groups)
    moved = max(abs(again[t]["elo"] - rat[t]["elo"]) for t in ts)
    check("teams: pickups do not enter the team ratings", moved == 0 and not set(model.fit_players(ros, N, pk)) & set(ts), "moved %.1f" % moved)


def test_intervals():
    strength, ents = players_world()
    ros = FakeRoster(ents)
    few = model.fit_players(ros, N, model.valid_pickups(ros, N, made_up_pickups(strength, 1500)))
    many = model.fit_players(ros, N, model.valid_pickups(ros, N, made_up_pickups(strength, 15000)))
    a, b = 1.96 * few["player:p5"]["se"], 1.96 * many["player:p5"]["se"]
    check("intervals: shrink with more games", b < 0.5 * a, "±%.0f (1500 pickups) -> ±%.0f (15000 pickups)" % (a, b))
    check("intervals: no level-of-the-scale uncertainty in them", b < 120, "±%.0f" % b)
    tiny = model.fit_players(ros, N, model.valid_pickups(ros, N, made_up_pickups(strength, 100)))
    check("intervals: placed once within PLAYER_CI", many["player:p5"]["placed"] and not tiny["player:p5"]["placed"],
          "±%.0f after 100 pickups" % (1.96 * tiny["player:p5"]["se"]))


def test_pinned():
    strength, ents = players_world()
    ros = FakeRoster(ents)
    pk = made_up_pickups(strength, 12000, seed=2)
    before = model.fit_players(ros, N, model.valid_pickups(ros, N, pk))
    strength2 = dict(strength, newnet=2100.0)
    ros2 = FakeRoster(ents + [FakeEntry("player:newnet", "net")])
    extra = made_up_pickups(strength2, 3000, seed=3, focus="newnet")
    after = model.fit_players(ros2, N, model.valid_pickups(ros2, N, pk + extra))
    moved = max(abs(after["player:" + u]["elo"] - before["player:" + u]["elo"]) for u in strength)
    mean = sum(after["player:" + u]["elo"] for u in strength) / len(strength)
    centre = sum(strength.values()) / len(strength)
    check("pinned: a strong new player does not move the scale", abs(mean - BASE) < 1e-6 and moved < 25,
          "rule-based average %.1f, the others moved at most %.1f Elo" % (mean, moved))
    est = after["player:newnet"]["elo"]
    check("pinned: the new player lands near its strength", abs(est - (2100 - centre + BASE)) < 120, "%.0f (true %.0f)" % (est, 2100 - centre + BASE))


def test_stale():
    strength, ents = players_world()
    ts, tents = teams_world()
    ros = FakeRoster(ents + tents)
    pk = made_up_pickups(strength, 300)
    pk[0] = dict(pk[0], a_sha="x,old,x")
    ok = model.valid_pickups(ros, N, pk)
    check("stale: a pickup with a changed player file stops counting", len(ok) == len(pk) - 1, "%d of %d count" % (len(ok), len(pk)))
    gone = list(pk)
    gone[1] = dict(gone[1], a=",".join(["nobody"] + model.split_side(gone[1]["a"])[1:]))
    check("stale: a pickup with a player who is gone stops counting", len(model.valid_pickups(ros, N, gone)) == len(pk) - 2, "")
    tg = made_up_teams(ts, 300)
    tg[0] = dict(tg[0], b_sha="old")
    check("stale: team results of a changed file stop counting", len(model.valid_groups(ros, N, tg)) == len(tg) - 1, "")


def test_brain_sha():
    """A player's sha is its brain (elo/roster.py brain_sha): a name or description edit, or the file's older form, keeps it; a
    change of algorithm, settings, skill or a net's model resets it."""
    import json
    from elo.roster import brain_sha
    from soccer.game.players import PlayerDef
    root = tempfile.mkdtemp(prefix="elo_brain_")
    base = {"id": "p", "name": "Pat Doe", "kind": "rules", "algorithm": "poacher", "settings": {"greed": 0.7, "skill": 66},
            "origin": {"made": "2026-12-05"}}
    sha = lambda d: brain_sha(PlayerDef(d, root))                                    # noqa: E731
    s0 = sha(base)
    keeps = {"description": dict(base, description="Lives on the shoulder."), "name": dict(base, name="Pat Roe"),
             "origin": dict(base, origin={"made": "2027-01-01"}),
             "old form": {**{k: v for k, v in base.items() if k != "settings"}, "settings": {"greed": 0.7}, "skill": 66,
                          "description": "Poacher: shoots first."},
             "int vs float": dict(base, settings={"greed": 0.70, "skill": 66.0})}
    resets = {"skill": dict(base, settings={"greed": 0.7, "skill": 67}), "setting": dict(base, settings={"greed": 0.71, "skill": 66}),
              "algorithm": dict(base, algorithm="winger")}
    kept = [k for k, d in keeps.items() if sha(d) == s0]
    reset = [k for k, d in resets.items() if sha(d) != s0]
    check("brain sha: a description, name or origin edit (and the old file form) keeps it", kept == list(keeps),
          "kept for %s" % ", ".join(kept))
    check("brain sha: a settings, skill or algorithm change resets it", reset == list(resets), "reset by %s" % ", ".join(reset))
    os.makedirs(os.path.join(root, "models"))
    model = os.path.join(root, "models", "n.json")
    net = {"id": "n", "name": "Net", "kind": "net", "model": "models/n.json", "description": "from run x"}
    with open(model, "w") as f:
        json.dump({"sizes": [10, 4]}, f)
    n0 = sha(net)
    same = sha(dict(net, description="renamed run", name="Other")) == n0
    with open(model, "w") as f:
        json.dump({"sizes": [10, 5]}, f)
    check("brain sha: a net keeps it through a description edit, a new model resets it", same and sha(net) != n0, "")


def poisson(rng, lam):
    k, p, L = 0, 1.0, math.exp(-lam)
    while True:
        p *= rng.random()
        if p <= L:
            return k
        k += 1


def test_goals():
    rng = random.Random(1)
    n = 12
    ids = ["team:t%d" % i for i in range(n)]
    att = {k: -0.8 + 1.6 * i / (n - 1) for i, k in enumerate(ids)}
    dfn = {k: -0.6 + 1.2 * i / (n - 1) for i, k in enumerate(ids)}
    agg = {}
    for _ in range(4000):
        a, b = rng.sample(range(n), 2)
        if abs(a - b) > 2 and rng.random() < 0.9:                    # strong teams mostly meet strong teams
            continue
        ia, ib = ids[a], ids[b]
        ga, gb = poisson(rng, math.exp(att[ia] - dfn[ib])), poisson(rng, math.exp(att[ib] - dfn[ia]))
        g = agg.setdefault((ia, ib), {"a": ia, "b": ib, "a_sha": "x", "b_sha": "x", "n": 0, "score": 0.0, "w": 0, "d": 0, "ga": 0, "gb": 0})
        g["n"] += 1
        g["ga"] += ga
        g["gb"] += gb
        g["score"] += 1.0 if ga > gb else 0.5 if ga == gb else 0.0
    gm = model.goal_model(ids, 3, list(agg.values()), teams=True)
    ca, cd = sum(att.values()) / n, sum(dfn.values()) / n
    ma = sum(gm["att"][i][0] for i in ids) / n
    md = sum(gm["def"][i][0] for i in ids) / n
    err = max(max(abs(gm["att"][i][0] - ma - (att[i] - ca)), abs(gm["def"][i][0] - md - (dfn[i] - cd))) for i in ids)
    check("goals: team attack and defence strengths recovered", err < 0.2, "max error %.3f" % err)
    tab = model.goal_table(gm)
    check("goals: adjusted team goals follow the true attack", tab[ids[11]]["gf"] > tab[ids[8]]["gf"], "%.2f > %.2f" % (tab[ids[11]]["gf"], tab[ids[8]]["gf"]))
    # players: a side's attack is the mean of its players'
    pids = ["player:p%d" % i for i in range(18)]
    patt = {k: -0.9 + 1.8 * i / 17 for i, k in enumerate(pids)}
    groups = []
    for _ in range(12000):
        pick = rng.sample(pids, 2 * N)
        A, B = pick[:N], pick[N:]
        la = math.exp(0.2 + sum(patt[i] for i in A) / N)
        lb = math.exp(0.2 + sum(patt[i] for i in B) / N)
        ga, gb = poisson(rng, la), poisson(rng, lb)
        groups.append({"A": A, "B": B, "n": 1, "ga": ga, "gb": gb})
    gm = model.goal_model(pids, N, groups, teams=False)
    m = sum(gm["att"][i][0] for i in pids) / len(pids)
    cm = sum(patt.values()) / len(pids)
    err = max(abs(gm["att"][i][0] - m - (patt[i] - cm)) for i in pids)
    check("goals: player attack strengths recovered from pickups", err < 0.35, "max error %.3f" % err)
    tab = model.goal_table(gm)
    check("goals: adjusted player goals follow the true attack", tab[pids[17]]["gf"] > tab[pids[3]]["gf"], "%.2f > %.2f" % (tab[pids[17]]["gf"], tab[pids[3]]["gf"]))


def test_estimate():
    rng = random.Random(3)
    true_elo = 1700.0
    opp = [1300 + 50 * k for k in range(12)]
    scores = []
    for _ in range(400):
        for o in opp:
            p = 1.0 / (1.0 + 10 ** ((o - true_elo) / 400.0))
            scores.append((o, 1.0 if rng.random() < p else 0.0))
    elo, se = model.rating_vs_fixed([o for o, _ in scores], [s for _, s in scores])
    check("estimate: rating against fixed opponents", abs(elo - true_elo) < 30 and se < 15, "%.0f ± %.0f (true %.0f)" % (elo, 1.96 * se, true_elo))
    # one player in pickups: logit = (x + sum of mates - sum of opponents) / N, everyone else fixed
    K_ = 400.0 / math.log(10.0)
    offs, sc = [], []
    for _ in range(4000):
        others = [rng.uniform(1200, 1800) for _ in range(2 * N - 1)]
        d = (true_elo + sum(others[:N - 1]) - sum(others[N - 1:])) / N
        sc.append(outcome(rng, d, 0.3))
        offs.append((sum(o - BASE for o in others[:N - 1]) - sum(o - BASE for o in others[N - 1:])) / N / K_)
    elo, se = model.rating_with_offsets(offs, sc, 1.0 / N)
    check("estimate: one player in pickups with the others fixed", abs(elo - true_elo) < 3 * se + 10, "%.0f ± %.0f (true %.0f)" % (elo, 1.96 * se, true_elo))
    base = [0.1 * k - 0.5 for k in range(12)] * 200
    y = [poisson(rng, math.exp(b + 0.4)) for b in base]
    x, xse = model.strength_vs_fixed(base, y, +1)
    check("estimate: attack against fixed defences", abs(x - 0.4) < 0.05, "%.3f (true 0.4)" % x)
    y = [poisson(rng, math.exp(b + 0.4 / N)) for b in base]
    x, xse = model.strength_vs_fixed(base, y, +1, w=1.0 / N)
    check("estimate: a player's attack in a side of N", abs(x - 0.4) < 3 * xse, "%.3f ± %.3f (true 0.4)" % (x, xse))


def _writer(args):
    path, k = args
    conn = db.connect(path)
    for i in range(50):
        db.add_results(conn, [{"size": 3, "a": "w%d" % k, "b": "x", "a_sha": "s", "b_sha": "s", "a_side": 0, "ga": 1, "gb": 0, "seed": i}])
    conn.close()


def test_database():
    path = os.path.join(tempfile.mkdtemp(prefix="elo_test_"), "elo.db")
    db.connect(path).close()
    with mp.get_context("spawn").Pool(2) as pool:
        pool.map(_writer, [(path, 0), (path, 1)])
    conn = db.connect(path)
    n = conn.execute("SELECT COUNT(*) FROM results").fetchone()[0]
    check("database: two writers at once lose nothing", n == 100, "%d of 100 rows" % n)
    for h in range(20):                                              # 20 snapshots, 10 hours old, one hour apart in pairs
        t = "2020-01-01T%02d:%02d:00" % (h // 2, 0 if h % 2 == 0 else 30)
        conn.execute("INSERT INTO history (t, size, matches, elo) VALUES (?, 3, 0, '{}')", (t,))
    db.thin_history(conn, 3)
    left = conn.execute("SELECT COUNT(*) FROM history WHERE size = 3").fetchone()[0]
    check("database: old history thinned to one snapshot per hour", left == 10, "%d snapshots left of 20" % left)


def metrics_cells():
    from soccer.metrics.analyze import HEAT_GX, HEAT_GY
    return HEAT_GX * HEAT_GY


def test_play_metrics():
    """pmetrics (elo/metrics.py): per 90 s of play over the matches of a player's current file and metrics version only."""
    from elo import metrics
    from soccer.metrics.defs import METRICS_VERSION as V
    conn = db.connect(os.path.join(tempfile.mkdtemp(prefix="elo_test_"), "elo.db"))
    row = {"size": 1, "a": "p1", "b": "p2", "a_sha": "s1", "b_sha": "s2", "a_side": 0, "ga": 1, "gb": 0, "seed": 1}
    ids = db.add_results(conn, [row, dict(row, ga=1), dict(row, ga=0), dict(row, ga=0)], table="pickups")

    def store(pid, r, goals, ticks, version=V):
        cells = metrics_cells()
        heat = {"all": [ticks if i == 0 else 0 for i in range(cells)], "in": [0] * cells, "out": [ticks if i == 0 else 0 for i in range(cells)]}
        pl = [{"id": "p1", "k": 0, "team": 0, "goals": goals, "passes_ok": ticks / 1800, "pos_t": ticks, "depth_s": 0.5 * ticks, "heat": heat},
              {"id": "p2", "k": 1, "team": 1, "goals": 0, "saves": 1, "pos_t": ticks, "depth_s": -0.25 * ticks}]
        db.add_metrics(conn, pid, r, {"version": version, "play_ticks": ticks, "players": pl})
    store(ids[0], row, 1, 5400)
    store(ids[1], dict(row, ga=1), 1, 2700)
    store(ids[2], dict(row, ga=0, a_sha="old"), 5, 5400)            # an older file of p1: not counted
    store(ids[3], dict(row, ga=0), 5, 5400, version=V - 1)          # another metrics version: not counted
    ents = [FakeEntry("player:p1", "rules", sha="s1"), FakeEntry("player:p2", "net", sha="s2")]
    for e in ents:
        e.name = e.pid
    p = metrics.profiles(1, conn, FakeRoster(ents))
    p1 = p["players"]["player:p1"]
    check("metrics: per 90 s over the current file and version", p1["matches"] == 2 and abs(p1["m"]["goals"]["v"] - 2 * 5400 / 8100) < 1e-3
          and abs(p1["m"]["passes_ok"]["v"] - 3) < 1e-3, "%d matches, %.3f goals per 90 s" % (p1["matches"], p1["m"]["goals"]["v"]))
    ci = p1["m"]["goals"]["ci"]
    check("metrics: the interval of an exactly steady rate is 0, of a varying one positive", p1["m"]["passes_ok"]["ci"] < 1e-6 < ci,
          "passes ± %.4f, goals ± %.4f" % (p1["m"]["passes_ok"]["ci"], ci))
    gf = conn.execute("SELECT SUM(gf), SUM(ga) FROM pmetrics WHERE player = 'p2' AND version = ?", (V,)).fetchone()
    check("metrics: a player's side's goals stored with it", tuple(gf) == (0, 2), str(tuple(gf)))
    check("metrics: positions average over the play ticks (depth), not per 90 s", abs(p1["m"]["depth"]["v"] - 0.5) < 1e-6
          and abs(p["players"]["player:p2"]["m"]["depth"]["v"] + 0.25) < 1e-6, "depth %.3f" % p1["m"]["depth"]["v"])
    st = p["players"]["player:p1"].get("style") or {}
    check("metrics: every profile has a style, none below the minimum of matches", not st.get("enough") and st.get("tags") == [], str(st))
    c = metrics.card(1, "player:p2", conn, FakeRoster(ents))
    check("metrics: a card lists every metric, unshown below the minimum of matches",
          c and not c["shown"] and len(c["metrics"]) == len(metrics.METRICS) and metrics.card(1, "player:nobody", conn, FakeRoster(ents)) is None, "")
    rows = {m["key"]: m for m in (c or {}).get("metrics", [])}
    turned = all(m["dir_pct"] == (None if m["pct"] is None else 100 - m["pct"] if m["better"] == "lower" else m["pct"]) for m in rows.values())
    check("metrics: a card turns lower-is-better percentiles, names the key stats and a ratio's count",
          c and turned and c["key_stats"] == list(metrics.KEY_STATS) and all(k in rows for k in c["key_stats"])
          and rows["pass_pct"]["of"] == "passes" and rows["goals"]["of"] is None and rows["goals"]["n"] is None, "")
    h1, h2 = metrics.heat(1, "player:p1", conn, FakeRoster(ents)), metrics.heat(1, "player:p2", conn, FakeRoster(ents))
    check("metrics: a player's heatmap sums its current file's grids into shares of its time", h1 and h1["matches"] == 2
          and abs(h1["all"][0] - 1) < 1e-9 and abs(sum(h1["all"]) - 1) < 1e-9 and sum(h1["in"]) == 0 and h2 is None,
          "%s matches" % (h1 or {}).get("matches"))
    # someone outside the ratings (the Ranked page's person, web/backend/ranked.py you): the same numbers from analysed rows, with
    # percentiles against the players, never joining their reference
    same = metrics.outside_card(1, [(5400, {"goals": 1, "passes_ok": 3, "pos_t": 5400, "depth_s": 2700}),
                                    (2700, {"goals": 1, "passes_ok": 1.5, "pos_t": 2700, "depth_s": 1350})], conn=conn, ros=FakeRoster(ents))
    srows = {m["key"]: m for m in (same or {}).get("metrics", [])}
    check("metrics: an outside card from p1's own rows has p1's numbers", same and same["matches"] == 2 and same["id"] == "you"
          and abs(srows["goals"]["v"] - p1["m"]["goals"]["v"]) < 1e-6 and abs(srows["goals"]["ci"] - p1["m"]["goals"]["ci"]) < 1e-6
          and abs(srows["depth"]["v"] - 0.5) < 1e-6, "goals %s" % srows.get("goals", {}).get("v"))
    old_min = metrics.MIN_MATCHES
    metrics.MIN_MATCHES = 1                                         # p1 and p2 become the reference
    metrics._cache.clear()
    try:
        you = metrics.outside_card(1, [(5400, {"goals": 3, "saves": 0, "pos_t": 5400, "depth_s": 0})], min_matches=1, conn=conn, ros=FakeRoster(ents))
        ref = metrics.profiles(1, conn, FakeRoster(ents))["ref"]
    finally:
        metrics.MIN_MATCHES = old_min
        metrics._cache.clear()
    yrows = {m["key"]: m for m in (you or {}).get("metrics", [])}
    check("metrics: an outside card is scored against the players and never joins them", you and you["shown"]
          and yrows["goals"]["pct"] == 100 and ref["goals"]["n"] == 2 and "you" not in metrics.profiles(1, conn, FakeRoster(ents))["players"]
          and (you.get("style") or {}).get("enough"), "goals top %s%%, reference of %d" % (yrows.get("goals", {}).get("pct"), ref["goals"]["n"]))
    hh = metrics.heat_of([{"all": [2] + [0] * (metrics_cells() - 1), "in": [0] * metrics_cells(), "out": [2] + [0] * (metrics_cells() - 1)}, None])
    check("metrics: heat_of sums grids into shares and skips a missing one", hh and hh["matches"] == 1 and hh["all"][0] == 1.0, "")


def test_metric_elo():
    """elo/metrics.py fit_metric_elo on made-up players whose Elo is a known linear rule of two metrics (recoveries up, depth
    down) plus noise; every other column is noise. The matches are drawn per match, so the bootstrap and split-half see real
    match-to-match spread."""
    import numpy as np
    from elo import metrics
    rng = np.random.default_rng(7)
    cols = db.metric_columns()
    ix = {c: i for i, c in enumerate(cols)}
    T = 5400.0                                                   # 90 s matches
    elo, mats, truth = {}, {}, {}
    for k in range(60):
        rec = rng.uniform(1.0, 4.0)                              # recoveries per 90 s
        dep = rng.uniform(-0.5, 0.3)                             # depth
        n = 120 if k < 50 else 40                                # the last 10: profiled, not in the fit
        S = rng.poisson(rng.uniform(0.5, 3.0), size=(n, len(cols))).astype(float)       # noise columns
        S[:, ix["recoveries"]] = rng.poisson(rec, size=n)
        S[:, ix["pos_t"]] = T
        S[:, ix["depth_s"]] = (dep + rng.normal(0, 0.15, size=n)) * T
        for a, b in (("ball_out_s", "ball_out_t"), ("mate_s", "mate_t")):
            S[:, ix[b]] = T / 2
            S[:, ix[a]] = rng.uniform(80, 120, size=n) * T / 2
        eid = "player:p%d" % k
        truth[eid] = 1500 + 100 * (rec - 2.5) - 300 * (dep + 0.1)
        elo[eid] = truth[eid] + rng.normal(0, 15)
        mats[eid] = (S, np.full(n, T))
    out = metrics.fit_metric_elo(elo, mats, 3, rng=np.random.default_rng(1))
    f = out["fit"] or {}
    check("metric elo: a fit on the players with enough traced matches", f.get("players") == 50 and len(out["players"]) == 60,
          "%s fitted, %d predicted" % (f.get("players"), len(out["players"])))
    check("metric elo: it recovers a linear rule (leave-one-out R² > 0.8)", (f.get("r2_loo") or 0) > 0.8, "R² %s, rmse %s" % (f.get("r2_loo"), f.get("rmse_loo")))
    c = f.get("coef", {})
    check("metric elo: the signs of the rule (recoveries up, depth down) and the noise smaller",
          c.get("recoveries", 0) > 30 and c.get("depth", 0) < -30 and max(abs(v) for k, v in c.items() if k not in ("recoveries", "depth")) < min(c["recoveries"], -c["depth"]),
          "recoveries %+.0f, depth %+.0f per sd" % (c.get("recoveries", 0), c.get("depth", 0)))
    inside = sum(1 for e, p in out["players"].items() if p["elo_m_lo"] - 40 <= truth[e] <= p["elo_m_hi"] + 40)
    check("metric elo: the bootstrap interval (plus the fit's error) holds the truth", inside >= 54, "%d of 60" % inside)
    hw = [(p["elo_m_hi"] - p["elo_m_lo"]) / 2 for p in out["players"].values()]
    few = [(p["elo_m_hi"] - p["elo_m_lo"]) / 2 for p in out["players"].values() if not p["in_fit"]]
    check("metric elo: fewer traced matches, a wider interval", np.median(few) > np.median(hw), "%.0f vs %.0f" % (np.median(few), np.median(hw)))
    tops = [p["push"][0]["key"] for p in out["players"].values()]
    check("metric elo: the push names the rule's metrics", sum(1 for k in tops if k in ("recoveries", "depth")) >= 50,
          "%d of 60" % sum(1 for k in tops if k in ("recoveries", "depth")))
    check("metric elo: split-half (odd vs even matches) agrees", (f.get("split_half", {}).get("r_full") or 0) > 0.8, str(f.get("split_half")))
    few_out = metrics.fit_metric_elo({e: elo[e] for e in list(elo)[:10]}, {e: mats[e] for e in list(elo)[:10]}, 3)
    check("metric elo: too few players, no fit and a reason", few_out["fit"] is None and few_out.get("reason") and not few_out["players"], few_out.get("reason", ""))
    row = metrics.predicted_row(out, "player:p0")
    check("metric elo: a table row's three numbers", set(row) == {"elo_m", "elo_m_lo", "elo_m_hi"} and row["elo_m_lo"] <= row["elo_m"] <= row["elo_m_hi"]
          and metrics.predicted_row(None, "x") == {"elo_m": None, "elo_m_lo": None, "elo_m_hi": None} and metrics.fit_header(few_out) is None, str(row))
    conn = db.connect(os.path.join(tempfile.mkdtemp(prefix="elo_test_"), "elo.db"))
    r0 = {"size": 1, "a": "p1", "b": "p2", "a_sha": "s1", "b_sha": "s2", "a_side": 0, "ga": 1, "gb": 0, "seed": 1}
    ids = db.add_results(conn, [r0, r0, dict(r0, a_sha="old")], table="pickups")
    for pid, r, rec in ((ids[0], r0, 2), (ids[1], r0, 4), (ids[2], dict(r0, a_sha="old"), 9)):
        db.add_metrics(conn, pid, r, {"version": metrics._version(), "play_ticks": 5400,
                                      "players": [{"id": "p1", "k": 0, "team": 0, "recoveries": rec}, {"id": "p2", "k": 1, "team": 1}]})
    m = metrics._match_rows(conn, 1, metrics._version(), {"p1": ("player:p1", "s1"), "p2": ("player:p2", "s2")})
    check("metric elo: per-match rows of the current file only", m["player:p1"][0].shape[0] == 2 and m["player:p1"][0][:, ix["recoveries"]].tolist() == [2.0, 4.0]
          and m["player:p1"][1].tolist() == [5400.0, 5400.0], str(m["player:p1"][0][:, ix["recoveries"]].tolist()))


def test_squads():
    """Squads (elo/roster.py): every player's own squad, squads against squads only (a squad result against a team never
    counts), their own pin (the average squad of a rule-based player), the squad in a player's row."""
    from types import SimpleNamespace as NS
    from elo import api, roster
    pa, pb = NS(id="a", origin={}), NS(id="b", origin={})

    def ent(eid, kind, sub, players):
        e = roster.Entry(eid, kind, eid, "x", None, "x", sub)
        e.players = players
        e._sizes = [N]
        return e
    ents = [ent("player:a", "player", "rules", [pa]), ent("player:b", "player", "net", [pb]),
            ent("squad:a", "squad", "rules", [pa] * 5), ent("squad:b", "squad", "net", [pb] * 5),
            ent("team:rl_b", "team", "net", [pb] * 5), ent("team:mix", "team", "mixed", [pa, pb, pa, pb, pa])]
    ros = roster.Roster({e.id: e for e in ents})
    check("squads: a player's squad is its own squad entry", ros.squad_of("player:a") == "squad:a" and ros.squad_of("b") == "squad:b",
          "%s %s" % (ros.squad_of("a"), ros.squad_of("b")))
    check("squads: a curated team of copies stays a team", set(ros.teams_at(N)) == {"team:rl_b", "team:mix"} and set(ros.squads_at(N)) == {"squad:a", "squad:b"})
    g = {"a_sha": "x", "b_sha": "x", "n": 2, "score": 1.0, "w": 1, "d": 0, "ga": 1, "gb": 1}
    kept = model.valid_groups(ros, N, [dict(g, a="squad:a", b="team:rl_b"), dict(g, a="squad:a", b="squad:b"), dict(g, a="team:rl_b", b="team:mix")])
    check("squads: a squad against a team never counts", [(x["a"], x["b"]) for x in kept] == [("squad:a", "squad:b"), ("team:rl_b", "team:mix")])

    class SR(FakeRoster):                                   # a roster with squads: rule-based players' squads and nets' squads
        def squads_at(self, size):
            return {i: e for i, e in self.entries.items() if e.kind == "squad"}

    strength = {"squad:r%d" % i: 1300.0 + 60.0 * i for i in range(8)}         # squads of rule-based players
    nets = {"squad:n%d" % i: 1900.0 + 50.0 * i for i in range(6)}             # strong nets' squads: they must not move the pin
    sros = SR([FakeEntry(i, "rules", kind="squad") for i in strength] + [FakeEntry(i, "net", kind="squad") for i in nets])
    rat = model.fit_squads(sros, N, model.valid_groups(sros, N, made_up_teams({**strength, **nets}, 6000)))
    mean = sum(rat[i]["elo"] for i in strength) / len(strength)
    check("squads: the rule-based players' squads are pinned at 1500", abs(mean - BASE) < 1e-6, "%.3f" % mean)
    err = max(abs((rat[i]["elo"] - mean) - (v - sum(strength.values()) / len(strength))) for i, v in nets.items())
    check("squads: a net's squad strength is recovered", err < 120, "max error %.0f Elo" % err)
    r = NS(ros=ros, rat={"squad:a": {"elo": 1700.0, "se": 50.0, "lo": 1602.0, "hi": 1798.0, "games": 40}}, goals={})
    x = api.squad_of(r, "player:a")
    check("squads: a player row's squad carries its rating", x and x["elo"] == 1700.0 and x["placed"] and x["id"] == "squad:a", x)
    check("squads: no rating, no squad", api.squad_of(r, "player:b") is None)


def test_draw():
    """Pickups carry the draw they were played with: only the current DRAW counts (elo.RATING 3), team results always."""
    from elo import DRAW
    conn = db.connect(os.path.join(tempfile.mkdtemp(prefix="elo_test_"), "elo.db"))
    row = {"size": 1, "a": "p1", "b": "p2", "a_sha": "s1", "b_sha": "s2", "a_side": 0, "ga": 1, "gb": 0, "seed": 1}
    db.add_results(conn, [dict(row, draw=1), dict(row, draw=1), dict(row, draw=1)], table="pickups")
    db.add_results(conn, [row, dict(row, ga=0)], table="pickups")
    db.add_results(conn, [dict(row, a="t1", b="t2", a_sha="x", b_sha="y")])
    pk = db.pairings(conn, 1, "pickups")
    check("draw: only pickups of the current draw count", sum(g["n"] for g in pk) == 2, "%d counted (DRAW %d)" % (sum(g["n"] for g in pk), DRAW))
    check("draw: the older draw's pickups are counted as not counting", db.counts(conn, "pickups")[1] == (2, 3), db.counts(conn, "pickups"))
    check("draw: team results still count", sum(g["n"] for g in db.pairings(conn, 1)) == 1)
    check("draw: the recent pickups are the counted ones", len(db.recent(conn, 1, table="pickups")) == 2)


def test_schedule():
    strength, ents = players_world()
    rat = {e.id: {"se": 60.0} for e in ents}
    rat["player:p3"] = {"se": 400.0}
    ids = list(rat)
    batch = schedule.pickup_batch(ids, rat, N, 300, random.Random(1))
    check("schedule: a pickup has 2N distinct players", all(len(set(A + B)) == 2 * N and len(A) == N for A, B in batch), "")
    seen = sum(1 for A, B in batch if "player:p3" in A + B)
    check("schedule: an uncertain player is drawn more", seen > 0.6 * len(batch), "in %d of %d pickups" % (seen, len(batch)))
    foc = schedule.pickup_batch(ids, rat, N, 50, random.Random(2), focus="ckpt:new")
    check("schedule: a focus player is in every pickup", all("ckpt:new" in A + B and len(set(A + B)) == 2 * N for A, B in foc), "")
    wide = {"p%03d" % i: {"se": 60.0, "elo": 1000.0 + 20.0 * i} for i in range(100)}    # 1000 .. 2980
    far = lambda batch, lv: sum(1 for A, B in batch for m in A + B if m in wide and abs(wide[m]["elo"] - lv) > 2.5 * schedule.NEAR_SIGMA)
    near = schedule.pickup_batch(list(wide), wide, N, 400, random.Random(3), focus="ckpt:x", level=2500.0)
    share = far(near, 2500.0) / (400 * (2 * N - 1))
    check("schedule: with a level most players are drawn near it, a share at random", 0.05 < share < 0.2,
          "%.2f of the players beyond 2.5 sigma (random draws: ~0.6; RANDOM_SHARE %.1f)" % (share, schedule.RANDOM_SHARE))
    check("schedule: the focus is in every near pickup", all("ckpt:x" in A + B and len(set(A + B)) == 2 * N for A, B in near), "")
    bg = schedule.pickup_batch(list(wide), wide, N, 400, random.Random(4))
    spread = sorted(max(wide[m]["elo"] for m in A + B) - min(wide[m]["elo"] for m in A + B) for A, B in bg)
    check("schedule: background pickups are drawn near an anchor", spread[len(spread) // 2] < 900,
          "median Elo range of a pickup %.0f (random draws: ~1600)" % spread[len(spread) // 2])
    ts, tents = teams_world()
    groups = made_up_teams(ts, 3000)
    ros = FakeRoster(tents)
    trat = model.fit_teams(ros, N, groups)
    trat["team:newcomer"] = {"elo": BASE, "se": 300.0, "games": 0}
    pairs = schedule.choose_pairs(list(trat), trat, schedule.pair_games(groups), 6, random.Random(1))
    check("schedule: a new team is paired first", pairs and "team:newcomer" in pairs[0], "first pair %s" % (pairs[0],))
    check("schedule: no team plays more than two pairs a round",
          all(sum(1 for p in pairs if i in p) <= 2 for i in trat), "%d pairs" % len(pairs))


class FakeRatings:
    """What elo/ranked.py reads of elo.api.Ratings: rat, gm, ros."""

    def __init__(self, elos, shas=None):
        ids = list(elos)
        self.rat = {i: {"elo": e, "se": 30.0, "placed": True} for i, e in elos.items()}
        self.gm = {"mu": 0.0, "att": {i: (0.0, 0.3) for i in ids}, "def": {i: (0.0, 0.3) for i in ids}, "ref": ids, "w": 1.0 / N}
        self.ros = FakeRoster([FakeEntry(i, "rules", sha=(shas or {}).get(i, "x")) for i in ids])


def test_ranked():
    from elo import ENGINE, ranked
    import rl.opponents as opp
    pool = [("p%d" % i, 1000.0 + 10 * i) for i in range(100)]
    w, info = ranked.near_weights(pool, 1500.0, 50.0)
    check("ranked: the draw keeps only the near ones (within 2.5 sigma)", all(abs(dict(pool)[i] - 1500) <= 125 for i, _ in w) and len(w) == 25,
          "%d kept of %d" % (len(w), len(pool)))
    w2, _ = ranked.near_weights(pool, 3000.0, 50.0)
    check("ranked: ... but never fewer than PICKUP_MIN", len(w2) == ranked.PICKUP_MIN, "%d" % len(w2))
    check("ranked: RL pickup training draws the same way", opp.pickup_weights(pool, 1500.0, 50.0) == (w, info))

    elos = {"player:p%d" % i: 1300.0 + 20 * i for i in range(20)}
    r = FakeRatings(elos)
    rows = [{"id": e[7:], "eid": e, "name": e, "kind": "rules", "elo": round(v), "pm": 50, "placed": i != 3, "level": v, "new": i == 3, "sha": "x"}
            for i, (e, v) in enumerate(elos.items())]
    real_pool, ranked.pool = ranked.pool, lambda size, r=None: rows
    try:
        rng = random.Random(4)
        draws = [ranked.draw(N, 1370.0, rng, r) for _ in range(300)]
    finally:
        ranked.pool = real_pool
    ok = all(len(d["mates"]) == N - 1 and len(d["opps"]) == N and len({x["id"] for x in d["mates"] + d["opps"]}) == 2 * N - 1
             and d["side"] in (0, 1) and 0 <= d["slot"] < N for d in draws)
    check("ranked: a draw has N-1 mates and N opponents, all different", ok)
    check("ranked: a new, unplaced player is drawn too", any(x["id"] == "p3" for d in draws for x in d["mates"] + d["opps"]))

    # a person of true strength 1600 among them: matches drawn from the model, then fitted against the fixed ratings
    rng = random.Random(9)
    ids = list(elos)
    true, stored = 1600.0, []
    for k in range(1500):
        pick = rng.sample(ids, 2 * N - 1)
        mates, opps = pick[:N - 1], pick[N - 1:]
        x = ((true - BASE) + sum(elos[m] - BASE for m in mates) - sum(elos[o] - BASE for o in opps)) / N / (400.0 / math.log(10.0))
        win = rng.random() < 1.0 / (1.0 + math.exp(-x))
        stored.append({"status": "played", "engine": ENGINE, "mates": ",".join(m[7:] for m in mates), "opps": ",".join(o[7:] for o in opps),
                       "mates_sha": ",".join("x" for _ in mates), "opps_sha": ",".join("x" for _ in opps), "gf": 1 if win else 0, "ga": 0 if win else 1})
    got = ranked.rating(stored, N, r)
    check("ranked: the fit against fixed ratings recovers a person's strength", abs(got["elo"] - true) < 2.5 * got["se"] + 5,
          "%.0f ± %.0f (true %.0f), %d games" % (got["elo"], 1.96 * got["se"], true, got["games"]))
    stale = FakeRatings(elos, {"player:p0": "changed"})
    n_p0 = sum(1 for x in stored if "p0," in x["mates"] + "," or "p0," in x["opps"] + ",")
    old = dict(stored[0], engine=ENGINE - 1)
    g2 = ranked.rating(stored + [old], N, stale)
    check("ranked: matches with a changed player or another engine no longer count", g2["games"] == len(stored) - n_p0 and g2["stale"] == n_p0 + 1,
          "%d counted, %d stale" % (g2["games"], g2["stale"]))
    won = [dict(x, gf=3, ga=0) for x in stored[:40]]
    quit = [dict(x, status="quit") for x in won]
    check("ranked: a quit is a loss", ranked.rating(quit, N, r)["elo"] < ranked.rating(won, N, r)["elo"] and ranked.rating(quit, N, r)["l"] == 40)
    check("ranked: no match, the prior (and how many matches to go)", ranked.rating([], N, r)["games"] == 0 and ranked.rating([], N, r)["to_go"] > 0)


def test_progress():
    """elo/progress.py: the pickups a set of players still needs (interval ~ 1 / sqrt(games), seats by se squared) and the pace
    from stored matches (idle gaps left out)."""
    from elo import progress
    z = 1.96
    rat = {"p%d" % i: {"games": 10, "se": 400 / z} for i in range(30)}          # every player at ±400 after 10 games
    n, capped = progress.pickups_needed(rat, list(rat), 3, ci=200)
    want = 30 * (10 * (400 / 200) ** 2 - 10) / 6                                # 30 more games each, 6 seats a pickup
    check("progress: pickups to bring equal players to ±200", not capped and abs(n - want) / want < 0.1, "%d pickups, about %d" % (n, want))
    done = {"p%d" % i: {"games": 40, "se": 150 / z} for i in range(30)}
    check("progress: nothing left when every player is within", progress.pickups_needed(done, list(done), 3, ci=200) == (0, False))
    mixed = {**{k: v for k, v in list(done.items())[:25]}, **{k: v for k, v in list(rat.items())[25:]}}
    n2, _ = progress.pickups_needed(mixed, list(mixed), 3, ci=200)
    check("progress: the last few players cost more than their share (seats go to placed ones too)", n2 > 5 * 30 / 6, "%d pickups for 5 players" % n2)
    conn = db.connect(os.path.join(tempfile.mkdtemp(prefix="elo_test_"), "elo.db"))
    import datetime as dt
    t0 = dt.datetime.now() - dt.timedelta(minutes=30)
    rows = []
    for k in range(12):                                                         # 4 matches every 2 s, then a 10 min pause
        t = t0 + dt.timedelta(seconds=2 * k + (600 if k >= 6 else 0))
        rows += [{"size": 2, "a": "x", "b": "y", "a_sha": "s", "b_sha": "s", "a_side": 0, "ga": 1, "gb": 0, "seed": k * 4 + j,
                  "t": t.strftime("%Y-%m-%dT%H:%M:%S")} for j in range(4)]
    with conn:
        for r in rows:
            conn.execute("INSERT INTO pickups (t, size, a, b, a_sha, b_sha, a_side, ga, gb, seed, engine) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)",
                         (r["t"], r["size"], r["a"], r["b"], r["a_sha"], r["b_sha"], r["a_side"], r["ga"], r["gb"], r["seed"]))
    pc = progress.pace(conn)
    got = pc.get(("pickup", 2))
    check("progress: pace from stored pickups, idle gaps left out", got and abs(got[0] - 0.5) < 1e-9 and got[1] == 40, repr(got))
    check("progress: the latest match", progress.last_match(conn)[1:] == ("pickup", 2))


def test_server_cache():
    import threading
    import time
    from elo import stale
    calls, out, errs = [0], [], []

    def slow(v):
        calls[0] += 1
        time.sleep(0.3)
        return v

    def ask(fn, v):
        try:
            out.append(stale.once("k", fn, v))
        except ValueError as e:
            errs.append(e)
    ts = [threading.Thread(target=ask, args=(slow, 7)) for _ in range(8)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    check("cache: one thread computes, the others wait for its result", calls[0] == 1 and out == [7] * 8, "%d computations, %r" % (calls[0], out))
    check("cache: a later call computes again", stale.once("k", slow, 8) == 8 and calls[0] == 2)

    def bad(v):
        time.sleep(0.2)
        raise ValueError(v)
    out.clear()
    ts = [threading.Thread(target=ask, args=(bad, 1)) for _ in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    check("cache: an error reaches every waiter", len(errs) == 4 and not out, "%d errors" % len(errs))
    check("cache: the same key inside its own computation is computed there", stale.once("r", lambda: stale.once("r", lambda: 5)) == 5)

    held = {"a": (1.0, "old", "ROSTER", {"x": 1})}
    back = {}
    stale.register("test.cache", lambda: {k: (v[0], v[1], v[3]) for k, v in held.items()},
                   lambda d: back.update({k: (t, ver, None, o) for k, (t, ver, o) in d.items()}))
    path = os.path.join(tempfile.mkdtemp(prefix="elo_warm_"), "cache", "web_warm.pkl")
    stale.save(path)
    n = stale.load(path)
    check("cache: saved caches come back without their roster", n >= 1 and back == {"a": (1.0, "old", None, {"x": 1})}, repr(back))
    import pickle
    with open(path, "rb") as fh:
        d = pickle.load(fh)
    d["header"]["engine"] = -1
    with open(path, "wb") as fh:
        pickle.dump(d, fh)
    back.clear()
    check("cache: a file of another engine is not read", stale.load(path) == 0 and not back)
    with open(path, "wb") as fh:
        fh.write(b"half a fil")
    check("cache: a broken file is not read", stale.load(path) == 0 and not back)
    del stale._caches["test.cache"]


if __name__ == "__main__":
    test_ranked()
    test_players()
    test_teams()
    test_intervals()
    test_pinned()
    test_stale()
    test_brain_sha()
    test_goals()
    test_estimate()
    test_database()
    test_play_metrics()
    test_metric_elo()
    test_schedule()
    test_squads()
    test_draw()
    test_progress()
    test_server_cache()
    print("ALL PASS" if not FAILS else "FAILED: " + ", ".join(FAILS))
    sys.exit(1 if FAILS else 0)
