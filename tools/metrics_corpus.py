"""The traces the match metrics are designed, checked and tuned on (soccer/metrics, docs/match_metrics.md): rated pickup matches of
this machine replayed tick by tick, and the user's recorded play.

  replays    rows of the ratings database (local/elo.db, table pickups) are played again from their seed, as elo/play.py played
             them, with a Tracer (exact touches). Only rows of the current elo.ENGINE whose players' files are unchanged (the
             stored shas) can be replayed; the replay's score must equal the stored one (meta.replay_ok), else it is not kept.
  recordings local/recordings/*.npz converted (soccer.metrics.trace.from_recording: touches inferred from the positions)

Everything goes to <lab home>/local/traces/ (this machine only, never pushed): replay_<elo row id>.npz, human_<file>.npz.

  python3 tools/metrics_corpus.py --n 300 [--size 5] [--workers 3] [--humans]
  python3 tools/metrics_corpus.py --humans-only"""
import argparse
import glob
import multiprocessing as mp
import os
import sqlite3
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)                 # this checkout's code (also in a git worktree, where the installed package is the main one)


def lab_home():
    import runpy
    home = runpy.run_path(os.path.join(ROOT, "lab", "home.py"), run_name="home")
    return home["main_checkout"](ROOT)


def traces_dir():
    """The lab home's traces (soccer/paths.py traces_dir; $SOCCER_TRACES or $SOCCER_LOCAL move them), also from a worktree."""
    if os.environ.get("SOCCER_TRACES") or os.environ.get("SOCCER_LOCAL"):
        from soccer.paths import traces_dir as d
        return d()
    return os.path.join(lab_home(), "local", "traces")


def game_data():
    """The players and pitches of the lab home (its data/ has every run's player; a worktree's may lag behind)."""
    from soccer.game.data import Database
    return Database(root=lab_home(), my_teams=False)


def _nice():
    try:
        os.nice(10)
    except OSError:
        pass


def _shas(db):
    from elo.roster import file_sha
    out = {}
    for p in db.players.values():
        files = [p.path] + ([p.model_path] if p.kind == "net" else [])
        out[p.id] = file_sha(*files)
    return out


def replayable(conn, size, n, engine, shas):
    """The newest pickup rows of `size` that can be replayed with the files of this checkout."""
    rows = conn.execute("select id, t, size, a, b, a_sha, b_sha, a_side, ga, gb, seed from pickups where size=? and engine=? "
                        "and stalled=0 order by id desc limit ?", (size, engine, n * 20)).fetchall()
    out = []
    for r in rows:
        ids = r[3].split(",") + r[4].split(",")
        sh = r[5].split(",") + r[6].split(",")
        if all(shas.get(i) == s for i, s in zip(ids, sh)):
            out.append(r)
            if len(out) >= n:
                break
    return out, len(rows)


_DB = {}


def replay(job):
    """Worker: one pickup row -> the path of its trace (or None when the replay does not give the stored score)."""
    row, folder = job
    from elo import DURATION, MAX_TICKS, PITCH
    from elo.play import _team
    from elo.roster import side_spec
    from soccer.core.public import ENDED
    from soccer.game import MatchConfig, new_match
    from soccer.game.players import PlayerDef
    from soccer.game.teams import Team
    from soccer.metrics.trace import Tracer
    rid, t, size, a, b, _, _, a_side, ga, gb, seed = row
    db = _DB.get("db") or _DB.setdefault("db", game_data())
    sa = side_spec("pickup_a", [{"id": i} for i in a.split(",")])
    sb = side_spec("pickup_b", [{"id": i} for i in b.split(",")])
    home, away = (sa, sb) if a_side == 0 else (sb, sa)
    c = MatchConfig()
    c.pitch = db.pitches[PITCH]
    c.teams = [_team(home, db, PlayerDef, Team), _team(away, db, PlayerDef, Team)]
    c.team_size = size
    c.duration = DURATION
    c.match_seed = seed
    m = new_match(c)
    tr = Tracer(m, elo_row=rid, played=t, seed=seed, size=size, a_side=a_side)
    while m.state != ENDED and m.tick < MAX_TICKS:
        tr.step()
    trace = tr.finish()
    want = [ga, gb] if a_side == 0 else [gb, ga]
    trace.meta["replay_ok"] = list(m.scores) == want
    if not trace.meta["replay_ok"]:
        return None
    return trace.save(os.path.join(folder, "replay_%d.npz" % rid))


def convert_humans(folder, human_dir=None):
    from soccer.metrics.trace import from_recording
    src = human_dir or os.environ.get("SOCCER_HUMAN_DIR") or os.path.join(os.environ.get("SOCCER_LOCAL") or os.path.join(lab_home(), "local"), "recordings")
    done = 0
    for f in sorted(glob.glob(os.path.join(src, "*.npz"))):
        out = os.path.join(folder, "human_" + os.path.basename(f))
        if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(f):
            continue
        from_recording(f).save(out)
        done += 1
    return done


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=300, help="pickup matches to replay")
    ap.add_argument("--size", type=int, default=5)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--db", default=None, help="ratings database (default: the lab home's local/elo.db)")
    ap.add_argument("--humans", action="store_true", help="also convert the recordings of local/recordings")
    ap.add_argument("--humans-only", action="store_true")
    a = ap.parse_args()
    folder = traces_dir()
    os.makedirs(folder, exist_ok=True)
    if a.humans or a.humans_only:
        print("recordings converted: %d" % convert_humans(folder), flush=True)
    if a.humans_only:
        return 0
    import elo
    conn = sqlite3.connect("file:%s?mode=ro" % (a.db or os.path.join(lab_home(), "local", "elo.db")), uri=True)
    rows, seen = replayable(conn, a.size, a.n, elo.ENGINE, _shas(game_data()))
    rows = [r for r in rows if not os.path.exists(os.path.join(folder, "replay_%d.npz" % r[0]))]
    print("replayable: %d new of %d rows looked at (engine %d, %dv%d)" % (len(rows), seen, elo.ENGINE, a.size, a.size), flush=True)
    t0 = time.time()
    jobs = [(r, folder) for r in rows]
    ok = bad = 0
    if a.workers > 1 and len(jobs) > 1:
        with mp.get_context("spawn").Pool(a.workers, initializer=_nice) as pool:
            for i, p in enumerate(pool.imap_unordered(replay, jobs)):
                ok, bad = (ok + 1, bad) if p else (ok, bad + 1)
                if (i + 1) % 25 == 0:
                    print("  %d / %d (%.0f s)" % (i + 1, len(jobs), time.time() - t0), flush=True)
    else:
        for j in jobs:
            p = replay(j)
            ok, bad = (ok + 1, bad) if p else (ok, bad + 1)
    print("replayed %d, score mismatch %d, %.0f s -> %s" % (ok, bad, time.time() - t0, folder))
    return 0


if __name__ == "__main__":
    sys.exit(main())
