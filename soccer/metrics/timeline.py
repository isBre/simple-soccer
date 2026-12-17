"""The grade of every player while a match goes on: the match's grade (grade.py) taken apart action by action, so it can be followed
and checked in a replay (the Lab's Replays page, lab/replays.py; docs/match_metrics.md "Grade").

  timeline(detail(trace), size)   one list per player, in the trace's order: [{"tick", "what" (a key of grade.ACTIONS), "part",
                                  "d" (what the step changed), "g" (the grade after it), "parts" ([points per part so far, PARTS order])}]

Everyone starts at BASE. Each step gives grade() what the player has done so far, so there is one formula and the last step is the
match's grade. An action counts at the moment it happened, although some are only known to count a little later (a ball won must be
kept). Winning or losing counts once, at full time. The ends are soft (grade.py), so the same action moves a grade near 3 or 10 less."""
from .grade import ACTIONS, BASE, COLUMNS, PARTS, WEIGHTS, grade

PART_OF = {k: p for p, ws in WEIGHTS.items() for k in ws}
ORDER = {k: i for i, k in enumerate(ACTIONS)}             # several at one tick: in this order (a goal first)


def _steps(acts, size, gf, ga, end):
    """acts: [(tick, key, v)] of one player with the goals against its side as ("conceded", 1); gf / ga: the final score."""
    by_tick = {}
    for tick, key, v in acts:
        by_tick.setdefault(tick, {}).setdefault(key, []).append(v)
    row, against, g, out = dict.fromkeys(COLUMNS, 0.0), 0, BASE, []

    def step(tick, what, f, a):
        nonlocal g
        new, parts = grade(row, size, f, a)
        if abs(new - g) > 1e-9:
            out.append({"tick": int(tick), "what": what, "part": PART_OF[what], "d": new - g, "g": new, "parts": [parts[p] for p in PARTS]})
        g = new

    for tick in sorted(by_tick):
        keys = by_tick[tick]
        chances = keys.pop("big_chances", [])
        if chances and "goals" in keys:                   # the chance he scored: one step, the goal
            row["big_chances"] += chances.pop()
        for key in sorted(keys, key=ORDER.get):
            for v in keys[key]:
                if key == "conceded":
                    against += v
                else:
                    row[key] += v
                step(tick, key, against, against)         # level scores: no win or loss before full time
        for v in chances:
            row["big_chances"] += v
            step(tick, "big_missed", against, against)
    if gf != ga:
        step(end, "won" if gf > ga else "lost", gf, ga)
    return out


def timeline(m, size):
    """The steps of every player of an analysed match (analyze.py detail)."""
    score = [sum(1 for g in m.goals if int(g["team"]) == t) for t in (0, 1)]
    out = []
    for k in range(m.n):
        t = m.team[k]
        acts = [(tick, key, v) for tick, q, key, v in m.ledger if q == k]
        acts += [(int(g["tick"]), "conceded", 1) for g in m.goals if int(g["team"]) != t]
        out.append(_steps(acts, size, score[t], score[1 - t], int(m.tr.tick[-1])))
    return out
