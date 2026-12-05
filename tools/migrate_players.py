"""Rule-based player files to the agent form of 2026-12-05 (README "Players and teams"): a player's strength comes only from its Elo
and its style from its match statistics (soccer/metrics/style.py), so a player file holds only its brain.

  skill         moves from the top level into `settings.skill`: still the brain's precision and reaction (soccer/ai/rules/skill.py),
                a hidden setting, never shown or used as strength (the brain is built from the same number: no behaviour change)
  description   dropped: the generated one (soccer/metrics/style.py) replaces it

The loader (soccer/game/players.py) reads both forms. Without --yes it only lists what would change.

  python3 tools/migrate_players.py [--yes]"""
import argparse
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def migrate(d):
    """The new form of one player dict (a copy; unchanged when it already is in it)."""
    d = dict(d)
    if d.get("kind", "rules") != "rules":
        return d
    settings = dict(d.get("settings") or {})
    if "skill" in d:
        settings.setdefault("skill", d.pop("skill"))
    d.pop("description", None)
    out = {}
    for k in ("id", "name", "kind", "algorithm"):                # the old files' key order, settings after the algorithm
        if k in d:
            out[k] = d.pop(k)
    out["settings"] = settings
    d.pop("settings", None)
    out.update(d)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--yes", action="store_true", help="write the files (without it: only list them)")
    ap.add_argument("--root", default=ROOT)
    a = ap.parse_args()
    changed = 0
    for path in sorted(glob.glob(os.path.join(a.root, "data", "players", "rules", "*", "*.json"))):
        with open(path) as f:
            d = json.load(f)
        new = migrate(d)
        if new == d:
            continue
        changed += 1
        print(("migrated " if a.yes else "would migrate ") + os.path.relpath(path, a.root))
        if a.yes:
            with open(path, "w") as f:
                f.write(json.dumps(new, indent=1, ensure_ascii=False) + "\n")
    print("%d file(s) %s" % (changed, "migrated" if a.yes else "to migrate (add --yes)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
