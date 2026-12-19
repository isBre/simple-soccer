"""This machine's data outside git (soccer/paths.py), on a temporary repository root:
  labdb      the tracking database (lab/labdb.py) reads runs, settings, evaluations, estimates with their matches, training
             curves and checkpoints; a second sync reads only what was added; --where over run_view, seed groups (lab/lab.py
             group_seeds); a rewritten file is read again from the start; rebuild gives the same rows
  split      an estimate written by lab/ladder.py keeps its matches in estimate_matches.jsonl and estimates(matches=True) joins them
  retention  lab/retention.py: a done run keeps _best, its last and its best's u<N>.json and every pinned start; a regressed run
             keeps its weights and its newest .train_state; a running run is left alone
  files      soccer/fileio.py: a line a crash left half-written costs only itself (the next append closes it off, readers skip
             it); the ratings' roster (elo/roster.py) sees a new run player in local/players/nets and its net in local/models
  datadb     soccer/game/datadb.py: labels in and out in the page's shape, an old labels.jsonl imported once, a recording indexed,
             left out with use = 0 and dropped from the index when its file is gone; the tags of a whole match (match_labels) saved
             half-way, read again and finished, a save from an older revision refused, the old labels as they were
  puzzles    the Puzzle page's history (datadb.py puzzles): the rounds recorded before the table are copied in once, the score from the
             person's side; a round is stored once; points, finished sessions and the best of each length

  python3 tests/test_local_store.py"""
import json
import os
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def check(name, ok, detail=""):
    print("%-10s %s    %s" % (name, "OK" if ok else "FAIL", detail))
    return ok


def put(root, rel, d, mode="w"):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, mode) as f:
        if isinstance(d, str):
            f.write(d)
        else:
            json.dump(d, f)
    return p


def lines(root, rel, rows):
    put(root, rel, "".join(json.dumps(r) + "\n" for r in rows), "a")


def status(name, state, seed, w_wall, start="out_5v5/ckpt/start_u100.pt", **kw):
    return {"name": name, "state": state, "tag": "x_" + name, "seed": seed, "started": 1795000000 + seed, "update": 300,
            "spec": {"name": name, "start": start, "updates": 300, "lr": 5e-5, "rewards": {"w_wall": w_wall},
                     "args": {"seed": seed}, "notes": "test"}, "effective_rewards": {"w_wall": w_wall, "w_xa": 2.5},
            "effective_args": {"seed": seed, "rollout": 128}, **kw}


def make_root():
    root = tempfile.mkdtemp(prefix="local_store_")
    for name, state, seed, w in (("a7", "done", 7, 0.02), ("a11", "done", 11, 0.02), ("b7", "done", 7, 0.0), ("r7", "regressed", 7, 0.0),
                                 ("go", "running", 7, 0.0)):
        put(root, "local/exp/runs/%s/status.json" % name, status(name, state, seed, w, final_update=300 if state == "done" else None))
        for u in (100, 200, 300):
            for ext in ("pt", "json", "train_state"):
                put(root, "out_5v5/ckpt/x_%s_u%d.%s" % (name, u, ext), "x" * 10)
        if state == "done":
            put(root, "out_5v5/ckpt/x_%s_best.json" % name, "{}")
            put(root, "out_5v5/ckpt/x_%s_best.pt" % name, "x")
            put(root, "logs/x_%s_best.json" % name, {"checkpoint": "x_%s_u200" % name, "update": 200})
        lines(root, "logs/x_%s_ppo.jsonl" % name, [{"upd": u, "kl": 0.01 * u, "ev": 0.5} for u in (1, 2, 3)])
        lines(root, "logs/x_%s_terms.jsonl" % name, [{"upd": u, "terms": {"goals": u}} for u in (1, 2)])
    put(root, "local/exp/done/01_c.json", {"name": "c", "start": "out_5v5/ckpt/x_b7_u100.pt"})      # pins b7 u100
    lines(root, "local/exp/results.jsonl", [{"id": "a7@u300:full:1", "run": "a7", "update": 300, "kind": "full", "time": 1,
                                             "league": {"all": {"pts": 1.5, "se": 0.1, "gf": 1, "ga": 1, "n": 32}}}])
    lines(root, "local/exp/elo_estimates.jsonl", [{"t": "2026-12-01T00:00:00", "run": "a7", "tag": "x_a7", "update": 100, "elo": 1500,
                                                   "se": 50, "matches": [{"opp": "x", "opp_elo": 1500, "gf": 1, "ga": 0, "side": 0, "seed": 1}]}])
    return root


def test_labdb(root):
    from lab import labdb
    from lab.lab import group_seeds
    bad = []
    s1 = labdb.sync(root)
    if s1["runs"] != 5 or s1["evaluations"] != 1 or s1["estimates"] != 1 or s1["metrics"] != 25 or s1["checkpoints"] != 51:
        bad.append("first sync %s" % s1)
    s2 = labdb.sync(root)
    if any(s2[k] for k in ("runs", "evaluations", "estimates", "estimate_matches", "metrics")):
        bad.append("second sync read again %s" % s2)
    lines(root, "local/exp/estimate_matches.jsonl", [{"t": "2026-12-02T00:00:00", "run": "a7", "tag": "x_a7", "update": 200,
                                                      "matches": [{"opp": "y", "opp_elo": 1600, "gf": 0, "ga": 2, "side": 1, "seed": 2}] * 3}])
    lines(root, "logs/x_a7_ppo.jsonl", [{"upd": 3, "kl": 9.0, "ev": 0.6}])          # a restart repeats update 3: it replaces it
    s3 = labdb.sync(root)
    em = labdb.estimate_matches("a7", root)
    kl = labdb.query("SELECT value FROM metrics WHERE run = 'a7' AND key = 'ppo.kl' AND step = 3", root=root)
    if s3["estimate_matches"] != 1 or s3["metrics"] != 1 or sorted(em) != [100, 200] or len(em[200]) != 3 or kl != [{"value": 9.0}]:
        bad.append("append %s %s %s" % (s3, {k: len(v) for k, v in em.items()}, kl))
    names = labdb.run_names("w_wall > 0 and rollout = 128", root)
    if names != ["a7", "a11"]:
        bad.append("where %s" % names)
    try:
        labdb.query("DELETE FROM runs", root=root)
        bad.append("a write went through query()")
    except ValueError:
        pass
    extra = labdb.run_extra(["a7", "a11", "b7"], root)
    rows = [{"name": n, "state": "done", "seed": extra[n]["seed"], "player": {"elo": e, "agf": 1.0, "aga": 1.0}, "elo_estimate": None}
            for n, e in (("a7", 1600), ("a11", 1700), ("b7", 1500))]
    g = {tuple(x["runs"]): x for x in group_seeds(rows, extra)}
    if set(g) != {("a7", "a11"), ("b7",)} or g[("a7", "a11")]["elo"] != 1650 or g[("a7", "a11")]["seeds"] != [7, 11]:
        bad.append("groups %s" % list(g))
    with open(os.path.join(root, "local/exp/results.jsonl"), "w") as f:                       # rewritten: read again from the start
        f.write(json.dumps({"id": "b7@u300:full:2", "run": "b7", "update": 300, "kind": "full", "time": 2, "league": {}}) + "\n")
    labdb.sync(root)
    ev = [r["id"] for r in labdb.query("SELECT id FROM evaluations", root=root)]
    if ev != ["b7@u300:full:2"]:
        bad.append("rewritten file %s" % ev)
    before = labdb.query("SELECT COUNT(*) n FROM metrics", root=root)
    labdb.rebuild(root)
    if labdb.query("SELECT COUNT(*) n FROM metrics", root=root) != before:
        bad.append("rebuild differs")
    return check("labdb", not bad, "; ".join(bad) or "5 runs, incremental sync, --where, seed groups, rewrite and rebuild")


def test_split(root):
    from lab import ladder
    path = os.path.join(root, "local", "exp", "split", "elo_estimates.jsonl")
    lines(root, "local/exp/split/elo_estimates.jsonl", [{"run": "old", "update": 50, "elo": 1400, "matches": [{"opp": "z"}]}])
    lines(root, "local/exp/split/estimate_matches.jsonl", [{"run": "new", "update": 100, "matches": [{"opp": "q"}] * 2}])
    lines(root, "local/exp/split/elo_estimates.jsonl", [{"run": "new", "update": 100, "elo": 1500}])
    new = ladder.estimates(path, run="new", matches=True)
    old = ladder.estimates(path, run="old", matches=True)
    plain = ladder.estimates(path, run="new")
    ok = len(new[0].get("matches", [])) == 2 and len(old[0]["matches"]) == 1 and "matches" not in plain[0] \
        and ladder.matches_path(path).endswith("split/estimate_matches.jsonl")
    return check("split", ok, "summaries small, matches joined on request (inline lines of before the split still read)")


def test_retention(root):
    from lab import retention
    items, pins = retention.plan(root=root)
    by = {i["run"]: {os.path.basename(p) for p in i["remove"]} for i in items}
    bad = []
    a7 = by.get("a7", set())
    keep_a7 = {"x_a7_u300.json", "x_a7_u200.json"}
    if keep_a7 & a7 or "x_a7_u100.json" not in a7 or "x_a7_u300.train_state" not in a7 or "x_a7_u300.pt" not in a7:
        bad.append("a7 %s" % sorted(a7))
    if "x_b7_u100.pt" in by.get("b7", set()) or "x_b7_u100" not in pins:
        bad.append("pinned start removed")
    if by.get("r7") != {"x_r7_u100.train_state", "x_r7_u200.train_state"}:
        bad.append("regressed %s" % sorted(by.get("r7", [])))
    if "go" in by:
        bad.append("running run touched")
    dry = retention.prune(root=root)
    still = os.path.exists(os.path.join(root, "out_5v5/ckpt/x_a7_u100.json"))
    real = retention.prune(root=root, dry_run=False)
    gone = not os.path.exists(os.path.join(root, "out_5v5/ckpt/x_a7_u100.json")) and os.path.exists(os.path.join(root, "out_5v5/ckpt/x_a7_best.json"))
    if not still or not gone or dry["files"] != real["files"]:
        bad.append("dry run %s / real %s" % (dry["files"], real["files"]))
    return check("retention", not bad, "; ".join(bad) or "%d files: done runs keep best / last / best's json, pins kept" % real["files"])


def test_datadb(root):
    from soccer.game import datadb
    import numpy as np
    bad = []
    db = os.path.join(root, "local", "data.db")
    conn = datadb.connect(db)
    row = {"t": "2026-12-03T17:04:09", "clip": {"file": "replay_1.npz", "tick": 37, "k": 5}, "kind": "save", "verdict": "yes",
           "in_default": True, "note": "", "why": "", "version": 1}
    datadb.add_label(row, conn)
    old = put(root, "data/metrics/labels.jsonl", json.dumps(row) + "\n" + json.dumps({**row, "verdict": "no", "t": "2026-12-03T18:00:00"}) + "\n")
    n1, n2 = datadb.import_labels(old, conn), datadb.import_labels(old, conn)
    got = datadb.labels(conn)
    if n1 != 1 or n2 != 0 or got[0] != row or len(got) != 2:
        bad.append("labels %d %d %d" % (n1, n2, len(got)))
    half, full = {"tags": {"10-3": {"did": "pass", "sub": "ok"}}, "seen": 900}, {"tags": {}, "seen": 5400}
    revs = [datadb.save_match_labels("replay_1.npz", half, False, 0, 3, conn)]
    mid = datadb.match_labels(conn)["replay_1.npz"]
    revs += [datadb.save_match_labels("replay_1.npz", full, True, 0, 3, conn), datadb.save_match_labels("replay_1.npz", full, True, 1, 3, conn)]
    end = datadb.match_labels(conn)["replay_1.npz"]
    if revs != [1, None, 2] or mid["record"] != half or mid["finished"] or mid["seen"] != 900 or end["record"] != full or not end["finished"] \
            or datadb.labels(conn) != got:
        bad.append("match labels %s %s %s" % (revs, mid, end))
    folder = os.path.join(root, "local", "recordings")
    os.makedirs(folder)
    meta = {"version": 3, "rows": 400, "started": "2026-12-01T10:00:00", "complete": True, "teams": [{"id": "ember"}, {"id": "tide"}],
            "human_team": 0, "control": "single", "players": [{"team": 0, "name": "Me", "rows": 400}, {"team": 1, "name": "Bot", "rows": 0}],
            "result": {"scores": [2, 1], "puzzle": None}}
    rec = os.path.join(folder, "20261201T100000Z_ember-tide_ab12.npz")
    np.savez_compressed(rec, obs=np.zeros((2, 3), np.float32), meta=np.array(json.dumps(meta)))
    s = datadb.sync(folder, conn)
    r = datadb.recordings(conn)
    if s["indexed"] != 1 or r[0]["home"] != "ember" or r[0]["size"] != 1 or json.loads(r[0]["score"]) != [2, 1]:
        bad.append("index %s %s" % (s, r[:1]))
    conn.execute("UPDATE recordings SET use = 0")
    conn.commit()
    datadb.add_recording(rec, conn)                       # indexed again: keeps use = 0
    if datadb.recordings(conn, only_used=True):
        bad.append("use flag lost")
    os.remove(rec)
    if datadb.sync(folder, conn)["removed"] != 1 or datadb.recordings(conn):
        bad.append("removed file still indexed")
    conn.close()
    return check("datadb", not bad, "; ".join(bad) or "labels, import once, a recording indexed, left out, removed")


def test_puzzles(root):
    from soccer.game import datadb
    bad = []
    conn = datadb.connect(os.path.join(root, "local", "puzzles.db"))

    def rec(name, session, k, human, score, secs, complete=1):
        meta = {"setup": {"session": session, "round": k}, "result": {"puzzle": {"end": "goal", "seconds": secs}}}
        conn.execute("INSERT INTO recordings (file, recorded_at, home, away, human_team, control, score, complete, puzzle, meta) VALUES (?, ?, 'ember', 'tide', ?, 'single', ?, ?, 1, ?)",
                     (name, "2026-11-20T10:%02d:00" % k, human, json.dumps(score), complete, json.dumps(meta)))
    for k in range(1, 7):                                  # six rounds of a minute: a 5 minute session, played to its end
        rec("a%d" % k, "old", k, 1 if k == 1 else 0, [0, 1] if k < 3 else [0, 0], 52.0 if k < 3 else 60.0)
    rec("b1", "cut", 1, 0, [1, 0], 4.0)                    # left after one round
    rec("b2", "cut", 2, 0, [1, 0], 4.0, complete=0)        # a round that was not finished does not count
    conn.commit()
    n1, n2 = datadb.puzzle_import(conn), datadb.puzzle_import(conn)
    if (n1, n2) != (7, 0):
        bad.append("copied %d, then %d" % (n1, n2))
    new = {"session": "new", "round": 1, "t": "2026-12-16T10:00:00", "me": "tide", "opp": "ember", "control": "team", "gf": 1, "ga": 0, "secs": 2.5, "total": 600, "source": "live"}
    if not datadb.puzzle_add(new, conn) or datadb.puzzle_add({**new, "gf": 0}, conn):
        bad.append("a round is not stored exactly once")
    st = datadb.puzzle_stats(conn)
    s = {x["id"]: x for x in st["sessions"]}
    if [x["id"] for x in st["sessions"]][0] != "new" or len(s) != 3:
        bad.append("sessions %s" % list(s))
    old = s["old"]                                         # round 1 seen from the away side: won; round 2 from home: lost; four draws
    if [x["o"] for x in old["rounds"]] != list("WLDDDD") or old["pts"] != 7 or old["rounds"][0]["me"] != "tide" or not old["finished"] or old["total"] != 300:
        bad.append("old session %s" % {k: old[k] for k in ("pts", "total", "finished")})
    if s["cut"]["finished"] or s["new"]["finished"] or st["best"] != {"300": 7}:
        bad.append("best %s" % st["best"])
    t = st["totals"]
    if (t["rounds"], t["w"], t["d"], t["l"], t["pts"], t["fastest"], t["goal_secs"]) != (8, 3, 4, 1, 13, 2.5, 19.5):
        bad.append("totals %s" % t)
    conn.close()
    return check("puzzles", not bad, "; ".join(bad) or "old rounds copied once, a round stored once, points, finished sessions, best")


def test_files(root):
    from soccer import fileio
    bad = []
    path = os.path.join(root, "local/exp/torn.jsonl")
    put(root, "local/exp/torn.jsonl", '{"a": 1}\n{"b": ')            # the writer died in the middle of a line
    fileio.append_jsonl(path, {"c": 3})
    if fileio.read_jsonl(path) != [{"a": 1}, {"c": 3}]:
        bad.append("torn line: %s" % fileio.read_jsonl(path))
    os.environ["SOCCER_LOCAL"] = os.path.join(root, "local")
    try:
        from elo import roster
        before = roster._signature()
        put(root, "local/players/nets/zz_run.json", {"name": "Zz Run"})
        put(root, "local/models/x_zz_best.json", {"sizes": []})
        after = roster._signature()
        if len(after) != len(before) + 2:
            bad.append("roster signature: %d -> %d files" % (len(before), len(after)))
    finally:
        del os.environ["SOCCER_LOCAL"]
    return check("files", not bad, "; ".join(bad) or "a torn line costs only itself; the roster sees new run players and nets")


def main():
    root = make_root()
    try:
        results = [test_labdb(root), test_split(root), test_retention(root), test_files(root), test_datadb(root), test_puzzles(root)]
    finally:
        shutil.rmtree(root, ignore_errors=True)
    ok = all(results)
    print("TOTAL -> %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
