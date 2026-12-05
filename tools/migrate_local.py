"""One-off (2026-12): moves this machine's data out of the repository into local/ (soccer/paths.py), so that git holds only code,
docs, the game's data and the starter nets. Run it in the main checkout with the runner stopped, after the code that reads local/
is merged there. Without --yes it only shows what it would do.

  1. exp/* (the experiments)                        -> local/exp/
  2. data/human/*.npz (the recorded play)           -> local/recordings/            (then indexed in local/data.db)
  3. data/metrics/labels.jsonl (Moments labels)     -> imported into local/data.db, the file kept as local/labels_before_2026-12.jsonl
  4. the net players no committed team fields (data/players/nets/<id>.json) -> local/players/nets/, their model "models/x.json"
     -> "local:models/x.json", and every models/ net that is no starter -> local/models/
  5. local/exp/elo_estimates.jsonl split: the match lists into local/exp/estimate_matches.jsonl, the summaries stay
  6. local/lab.db rebuilt from the files, local/data.db indexed
  7. git rm --cached of everything that moved (the files are now in local/): commit that, then push

Starters (stay in git): every net a committed team (data/teams) fields, its player file, its model (and the .pt of the same name).

  python3 tools/migrate_local.py            the plan: counts, sizes, the starter nets, anything in the way
  python3 tools/migrate_local.py --yes      does it
  python3 tools/migrate_local.py --check    after: every committed net player's model is tracked by git (a fresh clone plays it)"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from soccer.paths import LOCAL_PREFIX, exp_dir, local_dir, local_models_dir, local_players_dir, recordings_dir  # noqa: E402


def git(*args):
    return subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, text=True)


def tracked(path):
    return git("ls-files", "--error-unmatch", os.path.relpath(path, ROOT)).returncode == 0


def load_json(path):
    with open(path) as f:
        return json.load(f)


def starters():
    """(player ids, model paths from the root) that committed teams field."""
    ids = set()
    for f in glob.glob(os.path.join(ROOT, "data", "teams", "*.json")):
        ids |= set(load_json(f).get("lineup") or [])
    models = set()
    for f in glob.glob(os.path.join(ROOT, "data", "players", "nets", "*.json")):
        d = load_json(f)
        if d.get("id") in ids and d.get("model"):
            models.add(os.path.normpath(d["model"].replace("res://", "")))
    return ids, models


def runner_running():
    return subprocess.run(["pgrep", "-f", "lab/exp_runner.py"], capture_output=True).returncode == 0


def plan():
    ids, starter_models = starters()
    moves, rewrites, problems = [], [], []

    def move(src, dst, what):
        if os.path.exists(dst):
            problems.append("%s already exists (%s)" % (os.path.relpath(dst, ROOT), what))
        else:
            moves.append((src, dst, what))

    exp_src = os.path.join(ROOT, "exp")
    for f in sorted(glob.glob(os.path.join(exp_src, "*"))):
        if os.path.basename(f) not in ("schema.json",):
            move(f, os.path.join(exp_dir(), os.path.basename(f)), "experiments")
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "human", "*.npz"))):
        move(f, os.path.join(recordings_dir(), os.path.basename(f)), "recordings")
    moved_models = set()
    for f in sorted(glob.glob(os.path.join(ROOT, "data", "players", "nets", "*.json"))):
        d = load_json(f)
        if d.get("id") in ids:
            continue
        model = os.path.normpath(str(d.get("model", "")).replace("res://", ""))
        new = dict(d)
        if model.startswith("models" + os.sep) and model not in starter_models:
            new["model"] = LOCAL_PREFIX + model
            moved_models.add(model)
        rewrites.append((f, os.path.join(local_players_dir(), os.path.basename(f)), new))
    for f in sorted(glob.glob(os.path.join(ROOT, "models", "*"))):
        rel = os.path.relpath(f, ROOT)
        stem = os.path.splitext(rel)[0]
        if rel.endswith("README.md") or rel in starter_models or stem + ".json" in starter_models:
            continue
        move(f, os.path.join(local_models_dir(), os.path.basename(f)), "nets")
    labels = os.path.join(ROOT, "data", "metrics", "labels.jsonl")
    return {"starter_players": sorted(ids & {os.path.basename(f)[:-5] for f in glob.glob(os.path.join(ROOT, "data", "players", "nets", "*.json"))}),
            "starter_models": sorted(starter_models), "moves": moves, "players": rewrites, "labels": labels if os.path.exists(labels) else None,
            "problems": problems}


def size(paths):
    total = 0
    for p in paths:
        if os.path.isdir(p):
            for d, _, fs in os.walk(p):
                total += sum(os.path.getsize(os.path.join(d, x)) for x in fs)
        elif os.path.exists(p):
            total += os.path.getsize(p)
    return total


def split_estimates(path):
    """Moves the match lists of elo_estimates.jsonl into estimate_matches.jsonl next to it (same order). Returns lines moved."""
    mpath = os.path.join(os.path.dirname(path), "estimate_matches.jsonl")
    if not os.path.exists(path):
        return 0
    n = 0
    with open(path) as src, open(path + ".tmp", "w") as summ, open(mpath + ".tmp", "w") as mat:
        for line in src:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if "matches" in e:
                mat.write(json.dumps({k: e.get(k) for k in ("t", "run", "tag", "update", "size")} | {"matches": e.pop("matches")}) + "\n")
                n += 1
            summ.write(json.dumps(e) + "\n")
    if os.path.exists(mpath):                         # matches written after the split stay after the moved ones
        with open(mpath) as old, open(mpath + ".tmp", "a") as mat:
            shutil.copyfileobj(old, mat)
    os.replace(mpath + ".tmp", mpath)
    os.replace(path + ".tmp", path)
    return n


def check():
    """Every committed net player's model is tracked (a fresh clone plays every committed team)."""
    bad = []
    for f in glob.glob(os.path.join(ROOT, "data", "players", "nets", "*.json")):
        if not tracked(f):
            continue
        m = load_json(f).get("model", "")
        if m.startswith(LOCAL_PREFIX) or not tracked(os.path.join(ROOT, m.replace("res://", ""))):
            bad.append("%s -> %s" % (os.path.basename(f), m))
    return {"ok": not bad, "untracked_models": sorted(bad)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", action="store_true", help="really move (without it: the plan)")
    ap.add_argument("--check", action="store_true", help="after the move: every committed net player's model is in git")
    a = ap.parse_args()
    if a.check:
        print(json.dumps(check(), indent=1))
        return
    p = plan()
    cats = {}
    for src, dst, what in p["moves"]:
        c = cats.setdefault(what, [0, 0])
        c[0] += 1
        c[1] += size([src])
    summary = {"local": local_dir(), "move": {k: {"items": v[0], "mb": round(v[1] / 1e6, 1)} for k, v in cats.items()},
               "players_to_local": len(p["players"]), "labels": p["labels"], "starter_players": p["starter_players"],
               "starter_models": p["starter_models"], "problems": p["problems"], "runner_running": runner_running()}
    print(json.dumps(summary, indent=1))
    if not a.yes:
        print("\nnothing moved (add --yes)")
        return
    if p["problems"] or summary["runner_running"]:
        sys.exit("stopped: %s" % ("the runner is running (stop it first)" if summary["runner_running"] else "; ".join(p["problems"])))
    moved = []
    for src, dst, _ in p["moves"]:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.rename(src, dst)
        moved.append(src)
    for src, dst, d in p["players"]:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst + ".tmp", "w") as f:
            json.dump(d, f, indent=1, ensure_ascii=False)
            f.write("\n")
        os.replace(dst + ".tmp", dst)
        os.remove(src)
        moved.append(src)
    from soccer.game import datadb
    if p["labels"]:
        added = datadb.import_labels(p["labels"])
        os.rename(p["labels"], os.path.join(local_dir(), "labels_before_2026-12.jsonl"))
        moved.append(p["labels"])
        print("labels imported: %d" % added)
    print("estimates split: %d match lists" % split_estimates(os.path.join(exp_dir(), "elo_estimates.jsonl")))
    print("recordings: %s" % datadb.sync())
    from lab import labdb
    print("tracking database: %s" % labdb.rebuild())
    rels = [os.path.relpath(m, ROOT) for m in moved]
    for i in range(0, len(rels), 200):
        git("rm", "-r", "--cached", "-q", "--ignore-unmatch", "--", *rels[i:i + 200])
    print("git: %d paths untracked (the files are in local/). Check, then commit and push:" % len(rels))
    print("  python3 tools/migrate_local.py --check && git status --short | head && git commit -m 'Local data store: experiments, run players, recordings out of git'")


if __name__ == "__main__":
    main()
