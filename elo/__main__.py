"""python3 -m elo <command>

  init [--full | --ci E] [--minutes M]                the setup: pickups until every player is within ±150 Elo (95%) at every size
                                                       it plays, team matches until every team has 30 games (--full: ±100 and 100;
                                                       hours: a player is a fifth of a 5v5 side, docs/ratings.md)
  round [--pairs 8] [--workers 3] [--size N] [--kind pickup|team] [--rounds R]   rounds (pickups or team matches)
  rank [--size 5] [--kind player|team]                 the ranking of one size (players and teams are separate scales)
  status                                               matches and entries per size, what is still unplaced
  roster                                               who is rated, their sizes and file versions
  refine                                               background refining (forever; local/refine_off pauses it)
  metrics [--size N] [--per-player 150] [--workers 3] [--minutes M]   replays stored pickups until every player has that many
                                                       traced matches (what each player did: elo/metrics.py; new pickups are
                                                       traced as they are played); --status: traced matches per size;
                                                       --heat: the same for the position grids (player heatmaps)
  archive [--label L] [--yes]                          ONLY when the user asks: starts the ratings over (the database is moved aside)
"""
import argparse
import os
import sys
import time

if __name__ == "__main__":      # started in a git worktree: the same command in the main checkout (lab/home.py)
    import runpy
    runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lab", "home.py"))["to_main_checkout"](__file__, module="elo")

from . import FULL_CI, INIT_CI, SIZES, api, db, roster


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m elo", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("init")
    p.add_argument("--full", action="store_true", help="every player within ±%.0f, every team 100 games" % FULL_CI)
    p.add_argument("--ci", type=float, default=0, help="the players' target 95%% interval (default ±%.0f)" % INIT_CI)
    p.add_argument("--team-games", type=int, default=0, help="games per team and size (default 30)")
    p.add_argument("--minutes", type=float, default=None)
    p.add_argument("--pairs", type=int, default=12)
    p.add_argument("--workers", type=int, default=3)
    p = sub.add_parser("round")
    p.add_argument("--pairs", type=int, default=8)
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--size", type=int, default=None)
    p.add_argument("--kind", choices=["pickup", "team", "squad"], default=None)
    p.add_argument("--rounds", type=int, default=1)
    p.add_argument("--seed", type=int, default=None)
    p = sub.add_parser("rank")
    p.add_argument("--size", type=int, default=5)
    p.add_argument("--kind", default="")
    p.add_argument("--top", type=int, default=0)
    sub.add_parser("status")
    sub.add_parser("roster")
    sub.add_parser("refine")
    p = sub.add_parser("metrics")
    p.add_argument("--size", type=int, default=None)
    p.add_argument("--per-player", type=int, default=150)
    p.add_argument("--workers", type=int, default=3)
    p.add_argument("--minutes", type=float, default=None)
    p.add_argument("--max-load", type=float, default=None)
    p.add_argument("--status", action="store_true")
    p.add_argument("--heat", action="store_true", help="replay pickups traced before the position grid was kept (player heatmaps)")
    p = sub.add_parser("archive")
    p.add_argument("--label", default="")
    p.add_argument("--yes", action="store_true")
    a = ap.parse_args(argv)

    if a.cmd == "init":
        ci = a.ci or (FULL_CI if a.full else INIT_CI)
        tg = a.team_games or (100 if a.full else 30)
        r = api.init(ci, tg, a.pairs, a.workers, a.minutes, log=lambda s: print(s, flush=True))
        print("%s after %d s: %s" % ("done" if r["done"] else "stopped", r["seconds"],
                                     "every player within ±%.0f, every team %d games" % (ci, tg) if r["done"] else "run it again to go on"))
    elif a.cmd == "round":
        for k in range(a.rounds):
            r = api.play_round(a.pairs, a.workers, a.size, None if a.seed is None else a.seed + k, kind=a.kind)
            print("round %d: %s %s, %d matches in %.0f s" % (k + 1, "%dv%d" % (r["size"], r["size"]) if r["size"] else "nothing to play",
                                                          r["kind"] + "s", r["matches"], r["seconds"]), flush=True)
    elif a.cmd == "rank":
        rows = api.table(a.size)
        for kind, title in (("player", "Players (Elo in pickup sides near their level)"), ("team", "Teams (their own Elo, team matches)")):
            sel = [x for x in rows if x["entry"] == kind and (not a.kind or a.kind in (kind, x["kind"]))]
            if not sel:
                continue
            print("%s, %dv%d" % (title, a.size, a.size))
            for x in sel[:a.top or None]:
                print("%3d %-34s %-6s %6.0f ± %3.0f  %5d games   agf %s aga %s%s" % (
                    x["rank"], x["name"], x["kind"], x["elo"], 1.96 * x["se"], x["games"],
                    "%.2f" % x["agf"] if x["agf"] is not None else "-", "%.2f" % x["aga"] if x["aga"] is not None else "-", "" if x["placed"] else "  (provisional)"))
    elif a.cmd == "status":
        conn = db.connect()
        ros = roster.get()
        cnt = {t: db.counts(conn, t) for t in db.TABLES}
        print("database %s (machine %s)" % (db.default_path(), conn.execute("SELECT value FROM meta WHERE key='machine'").fetchone()[0]))
        for s in SIZES:
            r = api.ratings(s, conn, ros)
            for what, ids, n, total in (("players", list(ros.players_at(s)), r.pickup_matches, sum(cnt["pickups"].get(s, (0, 0)))),
                                        ("teams", list(ros.teams_at(s)), r.team_matches, sum(cnt["results"].get(s, (0, 0))))):
                unplaced = sum(1 for i in ids if not r.rat[i]["placed"])
                half = sorted(1.96 * r.rat[i]["se"] for i in ids)
                print("%dv%d %-7s %6d matches counted (%d stale), %3d entries, %3d unplaced, median ±%.0f" % (
                    s, s, what, n, total - n, len(ids), unplaced, half[len(half) // 2] if half else 0))
        from . import progress
        p = progress.progress(conn, ros)
        names = {"pickup": "players", "squad": "squads", "team": "teams"}
        print("still to place (players to ±%.0f, squads %d games, teams %d), at the pace of the latest matches here:" % (
            p["player_ci"], p["squad_games"], p["placement"]))
        for c in p["cells"]:
            if c["left"]:
                print("  %dv%d %-7s %4d of %4d left, %6d matches%s, ~%.0f min (%.3f s a match%s)" % (
                    c["size"], c["size"], names[c["kind"]], c["left"], c["entries"], c["matches"], "+" if c["capped"] else "",
                    c["seconds"] / 60, c["pace"], "" if c["paced"] else ", its size's pickup pace"))
        run = progress.setups()
        print("about %.1f h of matches left; playing: %s; background rounds: %s" % (
            p["seconds"] / 3600, ", ".join("elo init (pid %d, %s workers, %.0f min)" % (x["pid"], "%.0f" % x["workers"] if x["workers"] else "default", x["seconds"] / 60) for x in run) or "no setup",
            api.busy() or "on"))
    elif a.cmd == "roster":
        ros = roster.get()
        for i, e in sorted(ros.entries.items()):
            print("%-40s %-7s %-6s sizes %s sha %s" % (i, e.kind, e.sub, "".join(str(n) for n in e.sizes()), e.sha))
    elif a.cmd == "refine":
        api.refine(log=lambda s: print(time.strftime("%H:%M:%S"), s, flush=True))
    elif a.cmd == "metrics":
        from . import metrics
        if a.status:
            st = metrics.status()
            print("match metrics version %d" % st["version"])
            for s, v in st["sizes"].items():
                print("%dv%d %7d player rows from %6d pickups, %3d players traced, %3d with at least %d matches (shown)" % (
                    s, s, v["rows"], v["pickups"], v["players"], v["shown"], metrics.MIN_MATCHES))
        else:
            r = metrics.backfill(a.size, a.per_player, a.workers, a.max_load, a.minutes,
                                 log=lambda s: print(time.strftime("%H:%M:%S"), s, flush=True), heat=a.heat)
            print("replayed %(replayed)d pickups (%(mismatch)d did not give the stored score) in %(seconds)d s" % r)
    elif a.cmd == "archive":
        info = api.archive(a.label, dry_run=not a.yes)
        if not info["files"]:
            print("nothing to archive: no database here")
            return 1
        print(("moved" if a.yes else "would move") + ": %(from)s -> %(to)s (%(matches)d matches)" % info)
        if not a.yes:
            print("this starts the ratings over (every entry back to the prior, placement games first); add --yes to do it")
    return 0


if __name__ == "__main__":
    sys.exit(main())
