"""The grade of a player's match, as in soccer (docs/match_metrics.md "Grade"): everyone starts at 6.0, good actions add, mistakes
subtract, 3 is the worst and 10 the best; a player's grade is the average of its matches' grades (elo/metrics.py grades).

  grade(row, size, gf, ga)     (the grade, {part: points}) of one match, or of many at once when the row's values are arrays

row: what the player did in the match (the analyzer's counts and sums, analyze.py), gf / ga: the goals of its side and of the other.
The parts are the points each kind of action gave; they add up to grade - BASE. A function of the trace's numbers only, like every
metric: no intent, no Elo. It is not corrected for the level of the others: a grade says how well a player did in the matches it
played, like a season average in its own league; strength is the Elo's job."""
import numpy as np

GRADE_VERSION = 1                 # bump when a weight changes (grades are computed on read: nothing stored goes stale)
BASE, LOW, HIGH = 6.0, 3.0, 10.0  # where everyone starts ("sufficient"); the ends, approached but not reached
GOOD, POOR = 7.0, 5.5             # a good match from here, a poor one below there
# points per action, by part. Chosen by hand on the stored pickups (2026-12-15), soccer's order of importance; combinations earn
# nothing (16 per match at 5v5, no link to the goal difference) and recoveries little (at 0.06 the 5v5 grade was a count of loose balls won)
WEIGHTS = {
    "finishing": {"goals": 1.0, "shots_on_target": 0.1, "big_missed": -0.25},
    "creating": {"assists": 0.8, "key_passes": 0.3},
    "passing": {"passes_ok": 0.08, "progressive_passes": 0.2, "passes_failed": -0.1},
    "dribbling": {"take_ons_won": 0.15, "take_ons_failed": -0.1, "dispossessed": -0.1, "progressive_carries": 0.12},
    "defending": {"interceptions": 0.2, "blocks": 0.15, "goals_prevented": 0.5, "recoveries": 0.02},
    "errors": {"own_goals": -1.0, "loose_kicks": -0.04},
    "result": {"won": 0.2, "lost": -0.2, "conceded": -0.15},
}
PARTS = tuple(WEIGHTS)
LABELS = {"finishing": "Finishing", "creating": "Creating", "passing": "Passing", "dribbling": "Dribbling", "defending": "Defending",
          "errors": "Errors", "result": "Result"}
# what one action is called where a match's grade is shown step by step (timeline.py, the Lab's Replays page)
ACTIONS = {"goals": "Goal", "shots_on_target": "Shot on target", "big_missed": "Big chance missed", "assists": "Assist",
           "key_passes": "Key pass", "passes_ok": "Pass", "progressive_passes": "Progressive pass", "passes_failed": "Pass lost",
           "take_ons_won": "Take-on won", "take_ons_failed": "Take-on lost", "dispossessed": "Dispossessed",
           "progressive_carries": "Progressive carry", "interceptions": "Interception", "blocks": "Block",
           "goals_prevented": "Save", "recoveries": "Recovery", "own_goals": "Own goal", "loose_kicks": "Loose kick",
           "won": "Full time: won", "lost": "Full time: lost", "conceded": "Goal conceded"}
# in a small side one player does far more per match: its points count less, so a grade means about the same at every size
SIZE_FACTOR = {1: 0.45, 2: 0.65, 3: 0.8, 4: 0.9, 5: 1.0}
DERIVED = ("big_missed", "won", "lost", "conceded")      # computed here, not columns of the analyzer
COLUMNS = tuple(k for w in WEIGHTS.values() for k in w if k not in DERIVED) + ("big_chances",)


def grade(row, size, gf, ga):
    """(grade, {part: points}); floats for one match, arrays when the row's values (and gf, ga) are arrays."""
    gf, ga = np.asarray(gf, float), np.asarray(ga, float)
    v = {k: np.asarray(row.get(k, 0) if hasattr(row, "get") else row[k], float) for k in COLUMNS}
    v.update(big_missed=np.maximum(0.0, v["big_chances"] - v["goals"]), won=(gf > ga) * 1.0, lost=(gf < ga) * 1.0, conceded=ga)
    parts = {p: SIZE_FACTOR[size] * sum(w * v[k] for k, w in ws.items()) for p, ws in WEIGHTS.items()}
    x = sum(parts.values())
    up, down = HIGH - BASE, BASE - LOW
    bent = np.where(x > 0, up * np.tanh(x / up), down * np.tanh(x / down))     # towards the ends, never over them
    with np.errstate(divide="ignore", invalid="ignore"):
        keep = np.where(np.abs(x) > 1e-12, bent / np.where(np.abs(x) > 1e-12, x, 1.0), 1.0)
    parts = {p: a * keep for p, a in parts.items()}                            # the bend shared out: the parts add up
    g = BASE + bent
    if np.ndim(g) == 0:
        return float(g), {p: float(a) for p, a in parts.items()}
    return g, parts
