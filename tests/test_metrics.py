"""The match metrics (soccer/metrics, docs/match_metrics.md) on hand-built scenes, one per question the definitions answer, plus
the tracer against the engine.

  deflected_assist   an opponent's deflection between the pass and the goal keeps the assist
  stolen_assist      an opponent who controls the ball in between kills it
  dribbled_assist    the scorer touching the ball many times after the pass keeps the assist
  one_two            a close exchange is a combination, not a pass
  knock_on           a kick the kicker was going to get back, taken by an opponent: a lost dribble, not a failed pass
  intercepted        a kick aimed at a teammate, taken by an opponent on the way: a failed pass and an interception
  won_carry          the ball taken from an opponent who was carrying it, and kept: an interception (he is dispossessed)
  won_lost           an opponent's pass won and lost straight back: no interception, and taking it back is no win either
  take_on            the ball played off the wall past an opponent and taken back: a successful take-on
  save               a defender's first touch on a shot heading into the goal mouth: a save (and goals prevented)
  block              the same touch on a shot going wide: a block, not a save
  back_pass          a pass to a teammate standing in front of his own goal: a completed pass, not a save
  touched_in         a defender's touch on a shot already going in: the shooter's goal
  own_goal           a defender's touch that turns a shot going wide into his own goal: an own goal
  tracer             the traced touches give the engine's own touch count, player by player
  inference          touches inferred from 30 Hz positions find most of the exact kicks
  live_parity        the events paid while training (soccer/metrics/live.py) agree with the analyzer's on played matches
  live_rules         ... a save or clearance pays only when the danger is over: a goal or an opponent straight after pays nothing;
                     tapping the ball back and forth is no pass
  heat_grid          the position grid: both sides in their own attacking frame, every play tick counted once
  grade_timeline     the grade step by step (soccer/metrics/timeline.py): every counted action has its moment, the last step is the
                     match's grade, a win or a loss counts only at full time, a goal and the chance it came from are one step
  half_rate          a recording that keeps every 2nd tick: a kick is judged by the ball after it, also when it falls between two rows
  danger             the chance of a goal (soccer/metrics/danger.py): what one side scores the other concedes, the same for both sides of
                     a mirrored moment, about nothing in midfield, high for a ball going in; a save is worth a lot then, little otherwise
  tags               the user's answers against the metrics (soccer/metrics/tags.py): a dribble is one action and a ball lost and won back
                     two, a bounce off another does not split one; what he wanted and not how it ended is compared; a ball sent away
                     counts by where it was; getting past someone is one claim, and what came after another; so is defending (a save, a
                     block, a ball won), not judged in a record from before it could be answered; not sure is left out
  held_back          the matches held back never enter a sweep (tools/metrics_tune.py split), about 3 in 10, the same ones every time
  moments            a whole match on the Moments page (lab/moments.py): who is followed, no match with a ball chaser, nothing of the metrics'
                     answer before it is finished, half-done answers come back, the first ones are kept, a stale or malformed save is
                     refused, the tags of the page before are not counted; the danger of a goal is judged only once finished

  python3 tests/test_metrics.py"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np                                     # noqa: E402

from soccer.metrics.analyze import analyze            # noqa: E402
from soccer.metrics.reach import CONTACT, ball_path    # noqa: E402
from soccer.metrics.trace import Trace, infer_touches  # noqa: E402

PITCH = {"id": "arena", "half_w": 640, "half_h": 300, "goal_half": 115, "net_depth": 55, "post_r": 10, "box_depth": 165,
         "box_half": 190, "out_x": 700, "out_y": 355}


class Scene:
    """Players that walk between waypoints, a ball that rolls by the physics between touches. A touch puts the ball at the
    player's side (towards `vel`) with velocity `vel`."""

    def __init__(self, players, ticks=400):
        self.players = players                         # [(team, x, y)]
        self.ticks = ticks
        self.way = {k: [(0, x, y)] for k, (_, x, y) in enumerate(players)}
        self.hits = []                                 # (tick, k, kicked, vel)
        self.goals = []

    def move(self, k, tick, x, y):
        self.way[k].append((tick, x, y))
        return self

    def kick(self, tick, k, vx, vy):
        self.hits.append((tick, k, 1, (vx, vy)))
        return self

    def body(self, tick, k, vx=0.0, vy=0.0):
        self.hits.append((tick, k, 0, (vx, vy)))
        return self

    def goal(self, tick, team):
        self.goals.append({"tick": tick, "team": team})
        return self

    def pos(self, k, t):
        w = sorted(self.way[k])
        for (t0, x0, y0), (t1, x1, y1) in zip(w, w[1:]):
            if t0 <= t <= t1:
                f = (t - t0) / max(t1 - t0, 1)
                return np.array([x0 + (x1 - x0) * f, y0 + (y1 - y0) * f])
        return np.array(w[-1][1:], float)

    def trace(self):
        n, T = len(self.players), self.ticks
        bodies = np.zeros((T, n + 1, 4), np.float32)
        for t in range(T):
            for k in range(n):
                bodies[t, k, :2] = self.pos(k, t)
                bodies[t, k, 2:] = self.pos(k, t + 1) - self.pos(k, t)
        hits = sorted(self.hits)
        b, v, t0 = np.array([0.0, 0.0]), np.array([0.0, 0.0]), 0
        if hits:
            b = self.pos(hits[0][1], 0)
        for j, (t, k, kicked, vel) in enumerate(hits + [(T, -1, 0, (0, 0))]):
            path = ball_path(b, v, PITCH, max(t - t0, 1))
            for u in range(t0, min(t, T)):
                bodies[u, n, :2] = path.pos[u - t0]
                bodies[u, n, 2:] = v * 0.99 ** (u - t0)
            if k < 0:
                break
            vel = np.array(vel, float)
            d = vel / np.hypot(*vel) if np.hypot(*vel) > 0 else np.array([1.0, 0.0])
            b, v, t0 = self.pos(k, t) + d * (CONTACT - 1.0), vel, t
        state = np.zeros(T, np.int8)
        for g in self.goals:
            state[g["tick"]:] = 0
        touches = [(t, k, kicked) for t, k, kicked, _ in hits]
        meta = {"players": [{"uid": k, "team": tm, "slot": k, "id": "p%d" % k, "name": "P%d" % k, "kind": "test"}
                            for k, (tm, _, _) in enumerate(self.players)],
                "pitch": PITCH, "goals": self.goals, "scores": [sum(g["team"] == 0 for g in self.goals),
                                                                sum(g["team"] == 1 for g in self.goals)],
                "rate": 1, "exact": True}
        return Trace(bodies, np.arange(T), state, np.zeros(T, np.int8), np.zeros((T, 2)), touches, meta)


def stats(scene):
    r = analyze(scene.trace())
    return r["players"], r["events"]


def check(name, cond, info=""):
    print("%-18s %s %s" % (name, "ok" if cond else "FAIL", info))
    return bool(cond)


def deflected_assist():
    # A (0) passes to B (1); opponent O (2) gets a touch on the way; B takes three touches and scores
    s = Scene([(0, 0, 0), (0, 300, 0), (1, 150, 60)])
    s.kick(10, 0, 5, 0).body(40, 2, 4.5, 0.5).body(80, 1, 1.5, 0).move(1, 80, 300, 0).move(1, 160, 420, 0)
    s.body(110, 1, 1.5, 0).body(140, 1, 1.5, 0).kick(160, 1, 6, 0).goal(200, 0)
    s.move(2, 30, 150, 0).move(2, 45, 150, 60)
    p, _ = stats(s)
    return check("deflected_assist", p[1]["goals"] == 1 and p[0]["assists"] == 1, (p[1]["goals"], p[0]["assists"]))


def stolen_assist():
    # A passes, O controls it for a while (several touches, a kick), B wins it back and scores: no assist for A
    s = Scene([(0, 0, 0), (0, 300, 0), (1, 150, 0)])
    s.kick(10, 0, 5, 0).body(35, 2, 0.5, 0).body(55, 2, 0.5, 0).kick(75, 2, 3, 0).body(100, 1, 1, 0).kick(130, 1, 6, 0)
    s.move(1, 90, 230, 0).goal(170, 0)
    p, _ = stats(s)
    return check("stolen_assist", p[1]["goals"] == 1 and p[0]["assists"] == 0, (p[1]["goals"], p[0]["assists"]))


def dribbled_assist():
    s = Scene([(0, 0, 0), (0, 250, 0)])
    s.kick(10, 0, 5, 0).body(70, 1, 1.8, 0).move(1, 70, 250, 0).move(1, 260, 560, 0)
    for t in (100, 130, 160, 190, 220):
        s.body(t, 1, 1.8, 0)
    s.kick(250, 1, 6, 0).goal(270, 0)
    p, _ = stats(s)
    return check("dribbled_assist", p[1]["goals"] == 1 and p[0]["assists"] == 1, (p[1]["goals"], p[0]["assists"]))


def one_two():
    s = Scene([(0, 0, 0), (0, 45, 0), (1, 400, 200)])
    s.kick(10, 0, 1.5, 0).body(16, 1, 0, 0).kick(40, 1, -1.5, 0).body(46, 0, 0, 0)
    p, _ = stats(s)
    return check("one_two", p[0]["passes_ok"] + p[1]["passes_ok"] == 0 and p[0]["combos"] + p[1]["combos"] == 2,
                 (p[0]["passes_ok"], p[1]["passes_ok"], p[0]["combos"], p[1]["combos"]))


def knock_on():
    # A runs and knocks the ball ahead into space; O comes across and takes it
    s = Scene([(0, -100, 0), (0, -300, 200), (1, 120, 150)])
    s.move(0, 0, -100, 0).move(0, 120, 180, 0).kick(10, 0, 3.2, 0).move(2, 70, 130, 30).body(70, 2, 0, 0)
    p, _ = stats(s)
    return check("knock_on", p[0]["knock_ons"] == 1 and p[0]["passes_failed"] == 0 and p[0]["dispossessed"] == 1,
                 (p[0]["knock_ons"], p[0]["passes_failed"], p[0]["dispossessed"]))


def intercepted():
    s = Scene([(0, 0, 0), (0, 300, 0), (1, 150, 40)])
    s.kick(10, 0, 5, 0).move(2, 30, 150, 0).body(42, 2, 0, 0).body(60, 2, 0, 0)
    p, ev = stats(s)
    return check("intercepted", p[0]["passes_failed"] == 1 and p[2]["interceptions"] == 1,
                 (p[0]["passes_failed"], p[2]["interceptions"]))


def won_carry():
    # O carries the ball for almost a second; A comes in, takes it and keeps it
    s = Scene([(0, 120, 30), (1, 0, 0)])
    s.move(1, 50, 100, 0).move(0, 58, 120, 10)
    for t in (10, 30, 50):
        s.body(t, 1, 1.6, 0)
    s.body(58, 0, 0, 0).body(80, 0, 0, 0).body(100, 0, 0, 0)
    p, ev = stats(s)
    w = [e for e in ev if e["kind"] == "intercept"]
    return check("won_carry", p[0]["interceptions"] == 1 and p[1]["dispossessed"] == 1 and w and w[0]["what"] == "carry",
                 (p[0]["interceptions"], p[1]["dispossessed"], [e.get("what") for e in w]))


def won_lost():
    # A passes to B; O stops it (a spell of a third of a second) and C, A's teammate, takes it straight back
    s = Scene([(0, 0, 0), (0, 300, 0), (1, 150, 40), (0, 200, 40)])
    s.kick(10, 0, 5, 0).move(2, 30, 150, 0).body(42, 2, 0, 0).body(60, 2, 0, 0).move(3, 64, 175, 0).body(66, 3, 0, 0)
    p, _ = stats(s)
    return check("won_lost", p[2]["interceptions"] + p[2]["recoveries"] + p[3]["interceptions"] + p[3]["recoveries"] == 0,
                 (p[2]["interceptions"], p[2]["recoveries"], p[3]["interceptions"], p[3]["recoveries"]))


def take_on():
    # A carries along the top wall, plays the ball off the wall past O and takes it back beyond him
    s = Scene([(0, 300, 250), (1, 345, 255)])
    s.move(0, 0, 300, 250).move(0, 40, 330, 250).move(0, 80, 420, 260).move(0, 140, 480, 260)
    s.body(5, 0, 0.8, 0).body(25, 0, 0.8, 0).kick(40, 0, 3, 3).body(80, 0, 1, 0).body(110, 0, 1, 0).body(140, 0, 1, 0)
    p, _ = stats(s)
    return check("take_on", p[0]["take_ons_won"] == 1, p[0]["take_ons_won"])


def save():
    s = Scene([(1, -380, 0), (0, -560, 0)])
    s.kick(10, 0, -6, 0).body(46, 1, 2, 0)
    p, _ = stats(s)
    return check("save", p[1]["saves"] == 1 and p[1]["blocks"] == 0 and p[1]["goals_prevented"] > 0.9 and p[0]["shots_on_target"] == 1,
                 (p[1]["saves"], p[1]["blocks"], p[1]["goals_prevented"], p[0]["shots_on_target"]))


def block():
    # a shot that would pass just outside the post (inside the shot margin), stopped on the way
    s = Scene([(1, -380, 0), (0, -500, 70)])
    s.kick(10, 0, -6, 3.2).body(33, 1, 1, 0)
    p, _ = stats(s)
    return check("block", p[0]["shots"] == 1 and p[0]["shots_on_target"] == 0 and p[1]["blocks"] == 1 and p[1]["saves"] == 0,
                 (p[0]["shots"], p[0]["shots_on_target"], p[1]["blocks"], p[1]["saves"]))


def back_pass():
    s = Scene([(0, -350, 0), (0, -560, 0), (1, 0, 200)])
    s.kick(10, 0, -5, 0).body(55, 1, 0, 0)
    p, _ = stats(s)
    return check("back_pass", p[0]["passes_ok"] == 1 and p[1]["saves"] == 0, (p[0]["passes_ok"], p[1]["saves"]))


def touched_in():
    # A shoots straight at the goal; D, in the way, gets a touch on it and it goes in anyway
    s = Scene([(0, 400, 0), (1, 520, 20)])
    s.kick(10, 0, 6, 0).body(30, 1, 5, -0.3).goal(55, 0)
    p, _ = stats(s)
    return check("touched_in", p[0]["goals"] == 1 and p[1]["own_goals"] == 0, (p[0]["goals"], p[1]["own_goals"]))


def own_goal():
    # A's shot is going wide; D's touch turns it into his own goal
    s = Scene([(0, 400, 0), (1, 520, 66)])
    s.kick(10, 0, 6, 3).body(30, 1, 5, -1.5).goal(55, 0)
    p, _ = stats(s)
    return check("own_goal", p[0]["goals"] == 0 and p[1]["own_goals"] == 1 and p[0]["shots"] == 1,
                 (p[0]["goals"], p[1]["own_goals"], p[0]["shots"]))


def tracer():
    from soccer.core.public import ENDED
    from soccer.game import make_config, new_match
    from soccer.metrics.trace import Tracer
    m = new_match(make_config("aurora", "tide", "arena", 5, 90.0, seed=4))
    tr = Tracer(m)
    while m.state != ENDED and m.tick < 60 * 120:
        tr.step()
    r = analyze(tr.finish())
    eng = {p.uid: p.ps.touches for t in (0, 1) for p in m.team_lists[t]}
    ok = all(row["touches"] == eng[row["uid"]] for row in r["players"])
    goals = sum(row["goals"] + row["own_goals"] for row in r["players"])
    return check("tracer", ok and goals == sum(m.scores), (sum(eng.values()), goals, m.scores)), tr.finish()


def inference(trace):
    """Fast kicks (passes, shots: the ball leaves at 5 px/tick or more) found from 30 Hz rows, and few false kicks."""
    rows = np.arange(0, len(trace.tick), 2)
    t = infer_touches(trace.bodies[rows], trace.tick[rows], state=trace.state[rows])
    exact = [(int(a), int(k)) for a, k, kk in trace.touches.tolist() if kk]
    fast = [(a, k) for a, k in exact if np.hypot(*trace.bodies[trace.row_of(a + 1), -1, 2:]) >= 5.0]
    got = {(int(a), int(k)) for a, k, kk in t.tolist() if kk}
    rec = sum(1 for a, k in fast if any((a + d, k) in got for d in (0, 1))) / max(len(fast), 1)
    prec = sum(1 for a, k in got if any((a - d, k) in exact for d in (0, 1))) / max(len(got), 1)
    return check("inference", rec >= 0.75 and prec >= 0.85, "fast kicks: recall %.2f precision %.2f (%d)" % (rec, prec, len(fast)))


def live_parity():
    """6 matches: per player and kind, what both count / what either counts."""
    from collections import Counter
    from soccer.core.public import ENDED
    from soccer.game import make_config, new_match
    from soccer.metrics.live import Live
    from soccer.metrics.trace import Tracer
    kinds = {"passes_ok": "pass_ok", "passes_failed": "pass_fail", "key_passes": "key_pass", "assists": "assist",
             "interceptions": "intercept", "saves": "save", "clearances": "clear"}
    both = a_n = b_n = 0
    for seed in range(6):
        m = new_match(make_config("aurora", "tide", "arena", 3 if seed % 2 else 5, 90.0, seed=20 + seed))
        tr, lv, got = Tracer(m), Live(m), Counter()
        while m.state != ENDED and m.tick < 60 * 240:
            st = m.state
            tr.step()
            lv.after(st)
            got.update((k, u) for k, u, _ in lv.take())
        want = Counter({(v, r["uid"]): r[k] for r in analyze(tr.finish())["players"] for k, v in kinds.items()})
        for x in set(want) | {g for g in got if g[0] in kinds.values()}:
            both, a_n, b_n = both + min(want[x], got[x]), a_n + want[x], b_n + got[x]
    return check("live_parity", both >= 0.9 * max(a_n, b_n) and a_n > 100, "analyzer %d, live %d, agree %d" % (a_n, b_n, both))


def live_rules():
    from soccer.core.public import PLAYING
    from soccer.game import make_config, new_match
    from soccer.metrics.live import Live

    def stage(place, script, ticks):
        """2v2 from `place` (the 4 positions and the ball's), the ball given a velocity by a player at some ticks: its events."""
        m = new_match(make_config("aurora", "tide", "arena", 2, 90.0, seed=3))
        m.state = PLAYING
        ps = [p for t in (0, 1) for p in m.team_lists[t]]
        lv = Live(m)
        out = []
        for q in range(ticks):
            m.tick += 1
            hit = script.get(q)
            for k, p in enumerate(ps):
                p.pos, p.vel, p.kick_used, p.in_contact = place[k], 0j, False, False
            m.ball.pos += m.ball.vel
            m.ball.vel *= 0.99
            goal = None
            if hit and hit[0] == "goal":
                goal, m.goal_team, m.state = True, hit[1], GOAL_STATE
            elif hit:
                k, pos, vel = hit
                m.ball.pos, m.ball.vel, ps[k].kick_used = pos, vel, True
            lv.after(PLAYING)
            out += lv.take()
            if goal:
                break
        ids = {p.uid: k for k, p in enumerate(ps)}
        return [(kind, ids[u], v) for kind, u, v in out]
    from soccer.core.public import GOAL as GOAL_STATE
    far = [-600 + 0j, 0 + 250j, -300 + 0j, 300 + 250j]              # 0: our man at our goal (-x), 1: his mate, 2: the shooter, 3
    shot = (2, -300 + 0j, -12 + 0j)
    saves = lambda ev: [v for k, i, v in ev if k == "save" and i == 0]      # noqa: E731
    clears = lambda ev: [v for k, i, v in ev if k == "clear" and i == 0]    # noqa: E731
    stop = (0, -580 + 0j, 0.5 + 0.2j)
    kept = stage(far, {5: shot, 32: stop}, 120)
    conceded = stage(far, {5: shot, 32: stop, 50: ("goal", 1)}, 120)
    rebound = stage(far, {5: shot, 32: stop, 50: (2, -560 + 0j, 3 + 0j)}, 120)
    away, men = (0, -560 + 0j, 10 + 0j), [-600 + 0j, 600 - 280j, 0 + 60j, 100 - 60j]      # two of theirs stand where it goes
    cleared = stage(men, {5: away}, 120)
    to_them = stage(men, {5: away, 40: (2, -260 + 0j, 2 + 0j)}, 120)
    taps = stage([-100 + 0j, -70 + 0j, 500 + 250j, 500 - 250j],
                 {5 + 12 * q: (q % 2, complex(-100 + 30 * (q % 2), 0), complex(2 - 4 * (q % 2), 0)) for q in range(10)}, 160)
    res = (saves(kept), saves(conceded), saves(rebound), clears(cleared), clears(to_them), [e for e in taps if e[0] == "pass_ok"])
    ok = res[0] == [1.0] and not any(res[1]) and not any(res[2]) and res[3] == [1.0] and res[4] == [0.0] and not res[5]
    return check("live_rules", ok, "save kept %s, conceded %s, rebound %s; clear %s, to them %s; taps %s" % res)


def heat_grid():
    # where a player stands (HEAT): a player of each side in its own half, mirrored (team 1 attacks left, so x and y turn): both
    # land in the same cell of their own attacking frame, every play tick counted once
    from soccer.metrics.analyze import HEAT_GX, HEAT_GY
    s = Scene([(0, -500, 200), (1, 500, -200)])
    p, _ = stats(s)
    a, b = p[0].get("heat") or {}, p[1].get("heat") or {}
    cell = lambda g: max(range(len(g)), key=g.__getitem__)  # noqa: E731
    ok = (a and b and len(a["all"]) == HEAT_GX * HEAT_GY and sum(a["all"]) == p[0]["pos_t"] and sum(b["all"]) == p[1]["pos_t"]
          and cell(a["all"]) == cell(b["all"]) and cell(a["all"]) % HEAT_GX < HEAT_GX // 2 and cell(a["all"]) // HEAT_GX > HEAT_GY // 2)
    return check("heat_grid", ok, (cell(a["all"]) if a else None, cell(b["all"]) if b else None, p[0]["pos_t"]))


def grade_timeline():
    """8 matches, 1v1 to 5v5, and a hand-made list of actions."""
    from collections import Counter
    from soccer.core.public import ENDED
    from soccer.game import make_config, new_match
    from soccer.metrics.analyze import detail
    from soccer.metrics.grade import BASE, COLUMNS, PARTS, grade
    from soccer.metrics.timeline import _steps, timeline
    from soccer.metrics.trace import Tracer
    worst, bad, steps, decided = 0.0, [], 0, 0
    for seed in range(8):
        size = (5, 1, 3, 2, 4)[seed % 5]
        m = new_match(make_config("aurora", "tide", "arena", size, 90.0, seed=40 + seed))
        tr = Tracer(m)
        while m.state != ENDED and m.tick < 60 * 240:
            tr.step()
        a = detail(tr.finish())
        got = Counter()
        for _, k, key, v in a.ledger:
            got[k, key] += v
        rows, end = a.result["players"], int(a.tr.tick[-1])
        if any(abs(got[r["k"], c] - r[c]) > 2e-3 for r in rows for c in COLUMNS):        # (the rows are rounded)
            bad.append("seed %d: the ledger misses an action" % seed)
        for r, line in zip(rows, timeline(a, size)):
            gf, ga = m.scores[r["team"]], m.scores[1 - r["team"]]
            worst = max(worst, abs((line[-1]["g"] if line else BASE) - grade(r, size, gf, ga)[0]))
            steps += len(line)
            decided += gf != ga
            ticks = [s["tick"] for s in line]
            result = [s["tick"] for s in line if s["what"] in ("won", "lost")]
            g = BASE
            for s in line:
                g += s["d"]
                if abs(g - s["g"]) > 1e-9 or abs(BASE + sum(s["parts"]) - s["g"]) > 1e-9 or len(s["parts"]) != len(PARTS):
                    bad.append("seed %d: a step does not add up" % seed)
            if ticks != sorted(ticks) or result != ([end] if gf != ga else []):
                bad.append("seed %d: order, or the result before full time" % seed)
    chance = _steps([(10, "shots_on_target", 1), (20, "big_chances", 1), (20, "goals", 1), (30, "big_chances", 1)], 5, 1, 0, 99)
    if [s["what"] for s in chance] != ["shots_on_target", "goals", "big_missed", "won"] or abs(chance[1]["d"] - 1.0) > 0.1:
        bad.append("a scored chance is not one step: %s" % chance)
    return check("grade_timeline", not bad and worst < 2e-3 and steps > 200 and decided, "%d steps, off by at most %.1e%s" % (
        steps, worst, "; " + "; ".join(sorted(set(bad))) if bad else ""))


def half_rate():
    from soccer.metrics.analyze import detail
    from soccer.metrics.trace import Trace
    bad, n = [], 0
    for tick in (40, 41):                              # on a row and between two, for both ways of keeping every 2nd row
        for vel, kind in (((6.0, -0.4), "shot"), ((4.5, 4.5), "knock"), ((-5.5, 0.3), "pass")):
            s = Scene([(0, 250, 40), (0, -60, 60), (1, -500, -200), (1, 560, -250)]).move(0, 0, 200, 40).move(0, 40, 250, 40)
            t = s.body(5, 0, 1.2, 0).kick(tick, 0, *vel).trace()
            full = [(q.tick, q.kind, q.on_target) for q in detail(t).kk]
            for off in (0, 1):
                i = np.arange(off, len(t.tick), 2)
                h = Trace(t.bodies[i], t.tick[i], t.state[i], t.kickoff[i], t.score[i], t.touches, {**t.meta, "rate": 2})
                half = [(q.tick, q.kind, q.on_target) for q in detail(h).kk]
                n += 1
                if half != full or (kind != "knock" and full[0][1] != kind) or np.abs(h.after(tick)[-1] - t.after(tick)[-1]).max() > 0.05:
                    bad.append("kick at %d, rows from %d: %s, every tick %s" % (tick, off, half, full))
    return check("half_rate", not bad, "; ".join(bad) or "%d kicks" % n)


def danger_rules():
    from soccer.metrics import danger
    from soccer.metrics.analyze import detail
    bad, seen = [], []
    for n in danger.sizes():
        mates = [(0, -450, 200), (0, -500, -200)][:n - 1]
        far = [(1, 450, -200), (1, 500, 200)][:n - 1]
        teams = [0] * n + [1] * n

        def at(ball, mine=(-100, 0), theirs=(100, 0)):
            rows = [(*mine, 0, 0)] + [(x, y, 0, 0) for _, x, y in mates] + [(*theirs, 0, 0)] + [(x, y, 0, 0) for _, x, y in far] + [ball]
            return np.array(rows, float)
        mid, shot = at((0, 0, 0, 0)), at((430, 30, 7, 0), (400, 30), (200, 0))
        c = danger.chances(shot, teams, PITCH)
        turned = danger.chances(np.concatenate([shot[n:2 * n], shot[:n], shot[-1:]]) * [-1, -1, -1, -1], teams, PITCH)
        if abs(c[0, 0] - c[1, 1]) > 1e-6 or abs(c[0, 1] - c[1, 0]) > 1e-6 or np.abs(turned - c[::-1]).max() > 1e-5:
            bad.append("%dv%d: the two sides disagree" % (n, n))
        quiet = danger.chances(mid, teams, PITCH)
        if quiet.max() > 0.12 or c[0, 0] < 0.6 or c[0, 1] > 0.05:
            bad.append("%dv%d: midfield %s, going in %s" % (n, n, quiet[0], c[0]))
        # O shoots and A, running across from the post, stops it at the line and sends it away; the same kick by A alone in midfield
        rest = lambda team, x: [(team, x, 200), (team, x + 50, -200)][:n - 1]
        shot = Scene([(0, -580, 130)] + rest(0, 300) + [(1, -330, 0)] + rest(1, 200)).move(0, 0, -580, 130).move(0, 33, -580, 10)
        calm = Scene([(0, 0, 0)] + rest(0, 300) + [(1, 450, 0)] + rest(1, 400)).body(10, 0, 0.2, 0)
        worth = [danger.value(detail(s.kick(33, 0, 4, 4).trace()), 0, 33, 33)["value"] for s in (shot.kick(2, n, -7, 0), calm)]
        if worth[0] < 0.3 or abs(worth[1]) > 0.1:
            bad.append("%dv%d: a save is worth %.2f, a kick with nothing on %.2f" % (n, n, *worth))
        seen.append("%dv%d: midfield %.2f, going in %.2f, a save %+.2f" % (n, n, quiet[0, 0], c[0, 0], worth[0]))
    return check("danger", not bad and danger.sizes() == (2, 3), "; ".join(bad or seen))


def tags_compare():
    from soccer.metrics import tags
    from soccer.metrics.analyze import detail
    bad = []

    def say(scene, *answers, k=0, **rec):
        """The rows and the score when player k's actions get these answers: a want, or (past, then)."""
        m = detail(scene.trace())
        acts = tags.actions(m.tr, k)
        ans = {tags.key_of(a): {"want": x[0], "then": x[1]} if isinstance(x, tuple) else {"want": x} for a, x in zip(acts, answers) if x}
        c = tags.compare(m, {"k": k, "actions": acts, "answers": ans, "defend": True, **rec})
        return [(r["slot"], r["you"], r["metric"]) for r in c["rows"]], tags.score([c])

    def acts(scene, k=0):
        return tags.actions(scene.trace(), k)

    # a dribble with a touch every half second, then the kick: one action; a touch two seconds later is the next
    s = Scene([(0, 0, 0), (1, 400, 200)]).move(0, 0, 0, 0).move(0, 120, 120, 0).move(0, 300, 300, 0)
    s.body(5, 0, 1.2, 0).body(35, 0, 1.2, 0).body(65, 0, 1.2, 0).kick(90, 0, 2.5, 0).body(250, 0, 0, 0)
    got = acts(s)
    if [a[2] for a in got] != [True, False] or got[0][:2] != [5, 90] or got[1][0] != 250:
        bad.append("dribble: %s" % got)
    # the ball goes to O and comes back: two actions; only bounced off him at once: one
    far = Scene([(0, 0, 0), (1, 60, 0)]).kick(5, 0, 3, 0).body(20, 1, -2, 0).body(50, 0, 0, 0)
    near = Scene([(0, 0, 0), (1, 45, 0)]).body(5, 0, 1, 0).body(10, 1, -1, 0).body(16, 0, 0, 0)
    if len(acts(far)) != 2 or len(acts(near)) != 1:
        bad.append("lost and won back: %s, a bounce: %s" % (acts(far), acts(near)))
    # A's pass is cut out by O: still a pass he wanted; another word is a difference on both sides; not sure and no answer are nothing
    s = Scene([(0, 0, 0), (0, 300, 0), (1, 150, 40)])
    s.kick(10, 0, 5, 0).move(2, 30, 150, 0).body(42, 2, 0, 0).body(60, 2, 0, 0)
    rows, sc = say(s, "pass")
    if rows != [("end", "pass", "pass")] or sc["pass"]["found_pct"] != 100 or sc["pass"]["right_pct"] != 100:
        bad.append("a cut out pass: %s" % rows)
    rows, sc = say(s, "shot")
    if rows != [("end", "shot", "pass")] or sc["shot"]["instead"] != [("pass", 1)] or sc["pass"]["really"] != [("shot", 1)]:
        bad.append("another word: %s" % rows)
    if say(s, "unsure")[0] or say(s)[0]:
        bad.append("not sure is counted")
    # ... and O won the ball: defending, for him; answered otherwise it is a difference, but not in a record from before he could say it
    won = [say(s, "defend", k=2)[0], say(s, "keep", k=2)[0], say(s, "keep", k=2, defend=False)[0]]
    if won[0] != [("defend", "defend", "defend")] or won[1][0] != ("defend", "", "defend") or [r[0] for r in won[2]] != ["end"]:
        bad.append("a ball won: %s" % won)
    # a save, then sent away: two claims, and both are found
    save = Scene([(1, -380, 0), (0, 560, 0), (0, -560, 0)]).kick(10, 0, -6, 0).kick(46, 2, 5, 4)
    rows, sc = say(save, ("defend", "send"), k=2)
    if ("defend", "defend", "defend") not in rows or len(rows) != 2 or sc["defend"]["found_pct"] != 100:
        bad.append("a save: %s" % rows)
    m = detail(save.trace())
    if "save" not in tags.counted(m, 2, tags.actions(m.tr, 2))[0]:
        bad.append("the save is not among what was counted")
    # sent away from his own third, and forward from midfield
    for x, kind in ((-400, "clear"), (0, "forward")):
        rows, _ = say(Scene([(0, x, 0), (0, -500, 200), (1, 500, -200)]).kick(10, 0, 6, 3), "send")
        if rows != [("end", kind, kind)]:
            bad.append("sent from x = %d: %s" % (x, rows))
    # off the wall past O (the scene of `take_on`), in several actions or one: one claim, on the action the user named
    s = Scene([(0, 300, 250), (1, 345, 255)])
    s.move(0, 0, 300, 250).move(0, 40, 330, 250).move(0, 80, 420, 260).move(0, 140, 480, 260)
    s.body(5, 0, 0.8, 0).body(25, 0, 0.8, 0).kick(40, 0, 3, 3).body(80, 0, 1, 0).body(110, 0, 1, 0).body(140, 0, 1, 0)
    n = len(acts(s))
    rows, sc = say(s, *[("past", "keep")] + ["keep"] * (n - 1))
    if [r for r in rows if r[0] == "past"] != [("past", "past", "past")] or sc["past"]["found_pct"] != 100 or rows[1][:2] != ("end", "keep"):
        bad.append("take-on: %s" % rows)
    rows, _ = say(s, *["keep"] * n)
    if [r for r in rows if r[0] == "past"] != [("past", "", "past")]:
        bad.append("a take-on he did not mean: %s" % rows)
    rows, _ = say(Scene([(0, 0, 0), (1, 400, 0)]).kick(10, 0, 2, 0), "past")
    if rows != [("past", "past", "")]:
        bad.append("a take-on the metrics miss: %s" % rows)
    return check("tags", not bad, "; ".join(bad))


def held_back():
    from soccer.metrics import tags
    from tools.metrics_tune import split
    files = ["human_%04d.npz" % i for i in range(1000)]
    tune, held = split({f: {"finished": i != 0} for i, f in enumerate(files)})
    ok = not set(tune) & set(held) and len(tune) + len(held) == 999 and 250 < len(held) < 350 and not any(tags.held_back(f) for f in tune)
    return check("held_back", ok and split({f: {"finished": True} for f in held})[0] == [], "%d of 999" % len(held))


def moments_match():
    import json
    import shutil
    import tempfile
    from lab import moments
    from soccer.game import datadb
    from soccer.metrics import tags
    from soccer.metrics.analyze import detail

    def scene(chaser=False):
        """70 s of 2v2: A plays the ball up and down, the others stand far away; or one of them follows him all the time."""
        s = Scene([(0, 0, 0), (0, -450, 250), (1, 500, -250), (1, 500, 250)], ticks=4200)
        for i in range(20):
            x = 100 if i % 2 else -100
            s.move(0, 100 + 200 * i, x, 0).kick(100 + 200 * i, 0, -1.0 if i % 2 else 1.0, 0)
            if chaser:
                s.move(2, 100 + 200 * i, x, 50)
        return s.trace()

    bad, tmp, before = [], tempfile.mkdtemp(prefix="moments_"), {k: os.environ.get(k) for k in ("SOCCER_LOCAL", "SOCCER_TRACES", "SOCCER_HUMAN_DIR")}
    os.environ.update(SOCCER_LOCAL=tmp, SOCCER_TRACES=os.path.join(tmp, "traces"), SOCCER_HUMAN_DIR=os.path.join(tmp, "recordings"))
    try:
        f, tr = "replay_7.npz", scene()
        seats = [moments.seat_of(detail(tr)), moments.seat_of(detail(scene(chaser=True)))]
        mine = scene(chaser=True)                      # the user may chase the ball as he likes; everyone else is far from it
        mine.meta.update(source="recording", complete=True, ctrl=[[2]] * len(mine.tick))
        seats += [moments.seat_of(detail(mine))]       # ... but A is on the ball all the time
        tr.meta.update(source="recording", complete=True, ctrl=[[0]] * len(tr.tick))
        seats += [moments.seat_of(detail(tr))]
        tr.meta["ctrl"] = [[0]] * 2000 + [[1]] * (len(tr.tick) - 2000)
        seats += [moments.seat_of(detail(tr))]         # the user switched players
        if seats != [0, None, None, 0, None]:
            bad.append("followed %s" % seats)
        for name, t in ((f, scene()), ("replay_9.npz", scene(chaser=True))):
            t.save(os.path.join(tmp, "traces", name))
        datadb.save_match_labels("replay_5.npz", {"tags": {"10-3": {"did": "pass"}}, "seen": 900}, True, 0, 3)     # the page before
        d = moments.match(f)
        acts = d["actions"]
        if d["k"] != 0 or d["you"] or len(acts) != 20 or not all(a["i"] <= a["j"] <= a["stop"] for a in acts) or \
                any(a["stop"] >= b["i"] for a, b in zip(acts, acts[1:])) or any(abs(d["tick"][a["i"]] - int(a["key"])) > 2 for a in acts):
            bad.append("questions off their moment: %s" % acts[:3])
        if d["answer"] is not None or any(set(a) != {"key", "i", "j", "kick", "stop"} for a in acts):
            bad.append("the answer is out before the end")
        rec = {"answers": {acts[0]["key"]: {"want": "past", "then": "send"}}, "notes": [{"tick": 50, "text": "good run"}]}
        r = moments.save({"file": f, "rev": 0, "record": rec})
        back, o = moments.match(f), moments.overview(2)
        row = next((x for x in o["matches"] if x["file"] == f), {})
        if r["answer"] is not None or back["answer"] is not None or back["finished"] or back["saved"]["answers"] != rec["answers"] or \
                row.get("state") != "started" or (row["answers"], row["of"]) != (1, 20) or o["next"] != f or o["finished"]:
            bad.append("half done: %s %s" % (back["saved"], row))
        if not moments.save({"file": f, "rev": 0, "record": rec}).get("conflict"):
            bad.append("a stale page saved")
        key = acts[0]["key"]
        for wrong in ({"answers": {"1": {"want": "pass"}}}, {"answers": {key: {"want": "dance"}}}, {"answers": {key: {"want": "pass", "then": "shot"}}},
                      {"answers": {key: {"want": "past", "then": "past"}}}, {"answers": {key: {"want": "defend", "then": "past"}}},
                      {"answers": {}, "judged": {key: {"say": "agree"}}}, None):
            try:
                moments.save({"file": f, "rev": r["rev"], "record": wrong})
                bad.append("stored %s" % wrong)
            except ValueError:
                pass
        try:
            moments.save({"file": f, "rev": r["rev"], "record": rec, "finished": True})
            bad.append("finished with questions open")
        except ValueError:
            pass
        rec["answers"] = {a["key"]: {"want": "keep"} for a in acts}
        r = moments.save({"file": f, "rev": r["rev"], "record": rec, "finished": True})
        rec["answers"][key] = {"want": "unsure"}
        r2 = moments.save({"file": f, "rev": r["rev"], "record": rec})                          # corrected after the reveal: still finished
        s = moments.match(f)["saved"]
        if len(r["answer"]["rows"]) != 20 or len(r2["answer"]["rows"]) != 19 or not r2["finished"] or s["first"][key] != {"want": "keep"} or \
                s["answers"][key] != {"want": "unsure"} or moments.overview(3)["finished"] != 1:
            bad.append("finished: %s" % json.dumps(s))
        top = r2["answer"]["mattered"]
        if s.get("defend") is not True or len(top) > 5 or sorted((-abs(x["value"]) for x in top)) != [-abs(x["value"]) for x in top]:
            bad.append("what mattered: %s" % top)
        tags_top, tags.TOP_MIN = tags.TOP_MIN, 0.0     # in this calm match nothing matters much: ask about it all the same
        try:
            one = moments.match(f)["answer"]["mattered"][0]
            r3 = moments.save({"file": f, "rev": r2["rev"], "record": {**rec, "judged": {one["key"]: {"say": "high"}}}})
            if moments.match(f)["saved"]["judged"] != {one["key"]: {"say": "high", "value": one["value"]}} or moments.overview(2)["danger"]["high"] != 1 or not r3["rev"]:
                bad.append("judged: %s" % moments.match(f)["saved"]["judged"])
        finally:
            tags.TOP_MIN = tags_top
        own = detail(tr)                               # the user's own 2v2 (tr is one): its danger is not shown to be honest yet
        if not moments._unproven(own) or moments._mattered(own, 0, tags.actions(own.tr, 0)) or moments._unproven(detail(scene())):
            bad.append("danger shown on the user's own 2v2")
        for name in ("../data.db", "replay_8.npz", "human_x.npz", "replay_9.npz"):
            try:
                moments.match(name)
                bad.append("opened %s" % name)
            except KeyError:
                pass
    finally:
        for k, v in before.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        shutil.rmtree(tmp, ignore_errors=True)
    return check("moments", not bad and tags.KINDS, "; ".join(bad))


def main():
    res = [f() for f in (deflected_assist, stolen_assist, dribbled_assist, one_two, knock_on, intercepted, won_carry, won_lost,
                         take_on, save, block, back_pass, touched_in, own_goal, heat_grid,
                         live_parity, live_rules, grade_timeline, half_rate, danger_rules, tags_compare, held_back)]
    ok, tr = tracer()
    res += [ok, inference(tr), moments_match()]
    print("ALL PASS" if all(res) else "FAILED")
    return 0 if all(res) else 1


if __name__ == "__main__":
    sys.exit(main())
