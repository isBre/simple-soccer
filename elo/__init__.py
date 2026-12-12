"""Ratings: Elo for every player and every team, per team size (1v1 ... 5v5), from matches played on this machine. Two
ratings that never mix: a player's Elo comes only from pickup matches (players drawn near a level, random sides), a team's only from
its own team-vs-team matches.

  db.py        the local SQLite database (local/elo.db, never pushed): team results, pickup results, rating snapshots
  roster.py    who is rated: players and teams, with the files their results depend on
  model.py     the fits: player Elo from pickups, team Elo from team matches, a pinned scale each, a Poisson goals model
  schedule.py  which matches to play next (pickups: near a level, uncertain players first, random sides; teams: placement, then informative)
  play.py      plays a batch of matches on a pool of niced workers
  api.py       cached ratings and the ranking tables the game and the Lab show
  ranked.py    a person's own Elo (the Game's Ranked page): the near-Elo draw, the fit against the players' ratings held fixed
  __main__.py  python3 -m elo init | round | rank | status | roster | refine | archive

docs/ratings.md explains the model, the storage and how to read the numbers. Every machine has its own database and its own
ratings: results are not shared (they are not comparable across machines or after a behaviour change: see ENGINE)."""
import math
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from soccer.paths import local_dir as _local_dir
LOCAL = _local_dir()     # everything that belongs to this machine only (git-ignored; soccer/paths.py)

SIZES = (1, 2, 3, 4, 5)           # team sizes that are rated; the pitch is always the arena (5v5 large)
PITCH = "arena"
DURATION = 90.0                   # seconds of a rated match
MAX_TICKS = int(DURATION * 60 * 4)    # the clock stops until a kickoff is taken: a team that never touches the ball would hang
PLACEMENT = 6                     # games before a team counts as placed
PLAYER_CI = 200.0                 # a player counts as placed once its 95% interval is within this (Elo, ±)
INIT_CI = 150.0                   # `init` plays until every player is within this (--full: FULL_CI)
FULL_CI = 100.0
TEAM_SHARE = 0.15                 # share of the background rounds that are team rounds (curated and built teams; 0.2 before squads)
SQUAD_SHARE = 0.3                 # share that are squad rounds (players' squads against squads); the rest are pickups
SQUAD_GAMES = 30                  # games a run's new squad plays against squads when it is placed (elo.api.place_team; init's team_games): ±~140

# Bump when the behaviour of the game changes on purpose (the same moment the golden tests in tests/golden/ are re-recorded):
# results played with another ENGINE no longer count (they stay in the database).
ENGINE = 3                        # 3 (2026-12-05): integer-tick clock, no bot decisions in the goal celebration, history reset
                                  # after random layouts, person kick kinds, deflected-shot stats, knockouts never level

BASE = 1500.0                     # the average rule-based player of a size is pinned here
PRIOR_SD = 400.0                  # Elo: prior of a strength (keeps a player or a team with few games finite)
K = 400.0 / math.log(10.0)        # Elo points per unit of the logistic scale
GOAL_PRIOR_SD = 1.0               # attack / defence strengths ~ N(0, 1) on the log scale
RATING = 3                        # the rating model: 3 (2026-12-12) = player Elo from near-level pickups, team Elo of its own, every
                                  # player also as a squad of copies (squads against squads: a third scale) (2: random pickups; 1: five copies, team = players + bonus)
DRAW = 2                          # the pickup draw that counts: 2 = players near a level (schedule.pickup_batch); 1 = random (before RATING 3)
PROTOCOL = "arena/d%d/engine%d/rating%d" % (DURATION, ENGINE, RATING)
