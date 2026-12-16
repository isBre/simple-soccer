"""Puts players made on this machine into git, so that a shipped team (data/teams) can field them: the player file goes from
local/players/nets/ to data/players/nets/, its net from local/models/ to models/ (Git LFS), and its `model` from "local:models/x.json"
to "models/x.json"; the run's notes are cut from its description. The ratings stay: they follow the content of the net's file
(elo/roster.py brain_sha), not its place.

  python3 tools/promote_player.py johan_engel aroha_testa            what it would copy, with the sizes
  python3 tools/promote_player.py johan_engel aroha_testa --yes      copies them
  python3 tools/promote_player.py --from ~/simple-soccer/local ...   the local/ to read (a git worktree has none of its own)
  python3 tools/promote_player.py --retire [--yes]                   once the copies are in the main checkout: the player files of
      local/players/nets that data/players/nets has too go to local/players/promoted/ (kept; else every load notes the id as taken)

It only copies; commit the files yourself, then `python3 tools/migrate_local.py --check`."""
import argparse
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from soccer.paths import LOCAL_PREFIX, local_dir  # noqa: E402

NETS = os.path.join(ROOT, "data", "players", "nets")


def short_description(d):
    """Which run the net comes from and what it started from; the run's notes (after "): ", lab/players.py) stay on this machine."""
    text = str(d.get("description", ""))
    head, sep, _ = text.partition("): ")
    return head + ")." if sep and head.startswith("Neural net from the Lab run") else text


def plan(pid, local):
    """(player dict to write, its file, net to copy, where to) of one player; ValueError when it cannot be promoted."""
    src, dst = os.path.join(local, "players", "nets", pid + ".json"), os.path.join(NETS, pid + ".json")
    if os.path.exists(dst):
        raise ValueError("already in data/players/nets")
    if not os.path.exists(src):
        raise ValueError("no such player in %s" % os.path.dirname(src))
    with open(src) as f:
        d = json.load(f)
    if not str(d.get("model", "")).startswith(LOCAL_PREFIX + "models/"):
        raise ValueError("its net is not in local/models (%r)" % d.get("model"))
    rel = d["model"][len(LOCAL_PREFIX):]
    net, out = os.path.join(local, rel), os.path.join(ROOT, rel)
    if not os.path.exists(net):
        raise ValueError("its net %s is missing" % net)
    if os.path.exists(out):
        with open(net, "rb") as a, open(out, "rb") as b:
            if a.read() != b.read():
                raise ValueError("another net is already at %s" % rel)
    return {**d, "model": rel, "description": short_description(d)}, dst, net, out


def promote(ids, local, yes):
    todo, bad = [], 0
    for pid in ids:
        try:
            todo.append((pid,) + plan(pid, local))
        except ValueError as e:
            bad += 1
            print("%-22s SKIPPED: %s" % (pid, e))
    for pid, d, dst, net, out in todo:
        print("%-22s %s  %.2f MB" % (pid, d["model"], os.path.getsize(net) / 1e6))
        if yes:
            shutil.copyfile(net, out)
            with open(dst, "w") as f:
                json.dump(d, f, indent=1, ensure_ascii=False)
                f.write("\n")
    print("%d players, %.1f MB%s" % (len(todo), sum(os.path.getsize(t[3]) for t in todo) / 1e6, "" if yes else " (nothing copied: add --yes)"))
    return 1 if bad else 0


def retire(local, yes):
    src, dst = os.path.join(local, "players", "nets"), os.path.join(local, "players", "promoted")
    twice = sorted(set(os.listdir(src)) & set(os.listdir(NETS))) if os.path.isdir(src) else []
    for f in twice:
        print(f)
        if yes:
            os.makedirs(dst, exist_ok=True)
            os.replace(os.path.join(src, f), os.path.join(dst, f))
    print("%d player files%s" % (len(twice), " moved to " + dst if yes else " to move (nothing moved: add --yes)"))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("players", nargs="*")
    ap.add_argument("--from", dest="local", default=local_dir(), help="the local/ folder to read (default: this checkout's)")
    ap.add_argument("--retire", action="store_true", help="move the local player files that are in git now out of the way")
    ap.add_argument("--yes", action="store_true", help="really do it (without it: the plan)")
    a = ap.parse_args()
    local = os.path.abspath(os.path.expanduser(a.local))
    if a.retire:
        return retire(local, a.yes)
    if not a.players:
        ap.error("name the players")
    return promote(a.players, local, a.yes)


if __name__ == "__main__":
    sys.exit(main())
