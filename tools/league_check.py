"""Do some teams make a good league together? A round robin among them, then matches against a few known teams, played in parallel
on this machine (nothing is stored; the ratings are elo/). Prints per team W-D-L, goals and its share of the points, and per table
the goals per match, the share of draws and of 0-0.

  python3 tools/league_check.py night_watch coral_kites red_kettle [--matches 8] [--against ID,ID] [--jobs 4]
  python3 tools/league_check.py --league mixed                                     every team of a league
  python3 tools/league_check.py tall_timber --draft "Trial=stefan_varga,viktor_lund,max_winter,liam_becker,nikolai_orlov"
      a line-up that has no team file yet (repeat --draft for more); players made on this machine need their local/ (SOCCER_LOCAL)

A healthy league (2026-12-16): 1.5+ goals per match, at most 35% draws and 20% 0-0, every team between 30% and 70% of the points.
Ball chasers (soccer/metrics/style.py) break it: one in each of eight mixed teams gave 0.92 goals, 52% draws and 41% 0-0."""
import argparse
import itertools
import multiprocessing as mp
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from soccer.core.public import ENDED  # noqa: E402
from soccer.game import MatchConfig, new_match  # noqa: E402
from soccer.game.data import database  # noqa: E402
from soccer.game.teams import Team  # noqa: E402
from soccer.workers import watch_parent  # noqa: E402

AGAINST = "rl_team_5,net_lab,last_line,neon_hive,arrows,tide"


def start(drafts):
    """Every process: the drafted line-ups join its teams."""
    watch_parent()
    add(drafts)


def add(drafts):
    db = database()
    for tid, ids in drafts.items():
        missing = [i for i in ids if i not in db.players]
        if missing:
            raise SystemExit("%s: unknown players %s" % (tid, ", ".join(missing)))
        t = Team({"id": tid, "name": tid, "lineup": ids})
        t.players = [db.players[i] for i in ids]
        db.teams[tid] = t


def play(job):
    a, b, seed, size, duration = job
    db = database()
    c = MatchConfig()
    c.pitch, c.teams, c.team_size = db.pitches["arena"], [db.teams[a], db.teams[b]], size
    c.duration, c.match_seed = duration, seed
    m = new_match(c)
    while m.state != ENDED and m.tick < duration * 60 * 4:
        m.step()
    return a, b, m.scores[0], m.scores[1]


def report(title, results, ids):
    n = len(results)
    if not n:
        return
    print("%s: %d matches, %.2f goals per match, draws %.0f%%, 0-0 %.0f%%" % (
        title, n, sum(x + y for _, _, x, y in results) / n, 100 * sum(x == y for _, _, x, y in results) / n,
        100 * sum(x + y == 0 for _, _, x, y in results) / n))
    rows = {i: [0, 0, 0, 0, 0] for i in ids}
    for a, b, x, y in results:
        for t, f, g in ((a, x, y), (b, y, x)):
            if t in rows:
                rows[t][0 if f > g else 1 if f == g else 2] += 1
                rows[t][3] += f
                rows[t][4] += g
    share = {i: (3 * r[0] + r[1]) / max(3 * sum(r[:3]), 1) for i, r in rows.items()}
    for i in sorted(rows, key=lambda i: -share[i]):
        w, d, l, f, g = rows[i]
        print("  %-22s %3d-%d-%d  goals %d-%d  points %.0f%%" % (i, w, d, l, f, g, 100 * share[i]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("teams", nargs="*")
    ap.add_argument("--league", default="", help="every team of this league")
    ap.add_argument("--draft", action="append", default=[], metavar="NAME=P1,P2,P3,P4,P5")
    ap.add_argument("--against", default=AGAINST, help="known teams to play as well ('' = none)")
    ap.add_argument("--matches", type=int, default=8, help="per pair, half on each side")
    ap.add_argument("--size", type=int, default=5)
    ap.add_argument("--duration", type=float, default=90.0)
    ap.add_argument("--seed", type=int, default=100)
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    drafts = {k: v.split(",") for k, v in (d.split("=", 1) for d in a.draft)}
    add(drafts)
    teams = database().teams
    ids = list(dict.fromkeys(a.teams + [t.id for t in teams.values() if a.league and t.league == a.league] + list(drafts)))
    known = [i for i in a.against.split(",") if i and i not in ids]
    for i in ids + known:
        if i not in teams:
            sys.exit("unknown team: " + i)
        if not teams[i].can_play(a.size):
            sys.exit("%s cannot play %dv%d" % (i, a.size, a.size))
    if not ids:
        ap.error("name teams, a --league or a --draft")

    def jobs(pairs):
        return [((x, y) if s % 2 else (y, x)) + (a.seed + s, a.size, a.duration) for x, y in pairs for s in range(a.matches)]
    with mp.get_context("spawn").Pool(a.jobs, initializer=start, initargs=(drafts,)) as pool:
        report("Among themselves", pool.map(play, jobs(itertools.combinations(ids, 2)), chunksize=2), ids)
        res = pool.map(play, jobs(itertools.product(ids, known)), chunksize=2)
    report("Against known teams", res, ids)
    for k in known:
        mine = [r for r in res if k in r[:2]]
        w = sum((x > y) == (p == k) for p, _, x, y in mine if x != y)
        d = sum(x == y for _, _, x, y in mine)
        print("    %-20s %d-%d-%d" % (k, w, d, len(mine) - w - d))


if __name__ == "__main__":
    main()
