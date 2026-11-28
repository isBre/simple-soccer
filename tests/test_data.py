"""The game data (soccer/game/data.py Database) on a temporary copy of data/:
  loads      the real data loads: every team's line-up names known players, every rule player's style exists
  broken     a file of data/ that is not valid JSON stops the loading with its name (a curated team never vanishes silently)
  placement  every player sits in the folder of its kind (rules/<archetype>/, nets/); one in the wrong folder, at the top of
             data/players or with a file name that is not its id stops the loading with the file's name
  my teams   a broken team built in the game (local/my_teams) is skipped, the others still load

  python3 tests/test_data.py"""
import os
import shutil
import sys
import tempfile

from soccer.game.data import Database

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def check(name, ok, detail=""):
    print("%-10s %s    %s" % (name, "OK" if ok else "FAIL", detail))
    return ok


def main():
    tmp = tempfile.mkdtemp(prefix="soccer_data_")
    mine = os.path.join(tmp, "my_teams")
    os.environ["SOCCER_MY_TEAMS"] = mine
    try:
        for d in ("pitches", "players", "teams"):
            shutil.copytree(os.path.join(ROOT, "data", d), os.path.join(tmp, "data", d))
        os.makedirs(mine)
        results = []
        db = Database(tmp)
        results.append(check("loads", len(db.teams) > 10 and len(db.players) > 10, "%d players, %d teams" % (len(db.players), len(db.teams))))

        bad = os.path.join(tmp, "data", "teams", "zz_broken.json")
        with open(bad, "w") as f:
            f.write('{"id": "zz_broken", "lineup": [')
        try:
            Database(tmp)
            msg = None
        except ValueError as e:
            msg = str(e)
        results.append(check("broken", msg is not None and "zz_broken.json" in msg, msg or "loaded anyway"))
        os.remove(bad)

        placed = all(os.path.normpath(p.path).startswith(os.path.join(tmp, "data", "players", "nets" if p.kind == "net" else os.path.join("rules", p.algorithm)) + os.sep)
                     for p in db.players.values())
        rule = next(p for p in sorted(db.players.values(), key=lambda p: p.id) if p.kind == "rules")
        other = next(a for a in sorted({p.algorithm for p in db.players.values() if p.kind == "rules"}) if a != rule.algorithm)
        refused = []
        for wrong in (os.path.join("rules", other, rule.id + ".json"), rule.id + ".json", os.path.join("nets", rule.id + ".json"),
                      os.path.join("rules", rule.algorithm, "zz_renamed.json")):
            dst = os.path.join(tmp, "data", "players", wrong)
            shutil.move(rule.path, dst)
            try:
                Database(tmp)
                refused.append(None)
            except ValueError as e:
                refused.append(str(e) if dst in str(e) else None)
            shutil.move(dst, rule.path)
        results.append(check("placement", placed and all(refused), "%d players in their folders; misplaced %s refused %d/4"
                             % (len(db.players), rule.id, sum(1 for r in refused if r))))

        good = sorted(db.players)[0]
        with open(os.path.join(mine, "my_ok.json"), "w") as f:
            f.write('{"id": "my_ok", "name": "OK", "lineup": ["%s"]}' % good)
        with open(os.path.join(mine, "my_bad.json"), "w") as f:
            f.write("{not json")
        with open(os.path.join(mine, "my_gone.json"), "w") as f:
            f.write('{"id": "my_gone", "name": "Gone", "lineup": ["nobody_by_this_name"]}')
        db = Database(tmp)
        results.append(check("my teams", "my_ok" in db.teams and db.teams["my_ok"].custom and "my_gone" not in db.teams,
                             "built teams loaded: %s" % sorted(t for t in db.teams if t.startswith("my_"))))
        ok = all(results)
        print("TOTAL -> %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
