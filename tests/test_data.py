"""The game data (soccer/game/data.py Database) on a temporary copy of data/:
  loads      the real data loads: every team's line-up names known players, every rule player's style exists
  broken     a file of data/ that is not valid JSON stops the loading with its name (a curated team never vanishes silently)
  placement  every player sits in the folder of its kind (rules/<archetype>/, nets/); one in the wrong folder, at the top of
             data/players or with a file name that is not its id stops the loading with the file's name
  my teams   a broken team built in the game (local/my_teams) is skipped, the others still load
  local      the players made on this machine (local/players/nets) load next to data/'s; one whose net is missing here plays no
             size (listed, never fielded), a broken file or a taken id is skipped, never fatal
  kits       resolve_kits: every pair of teams wears shirts at least KIT_CONTRAST apart; a team keeps its own when it already is,
             a team against itself changes, mirrored halves (red / black against black / red) are not taken as different (white)

  python3 tests/test_data.py"""
import os
import shutil
import sys
import tempfile

from soccer.game import data
from soccer.game.data import Database

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def check(name, ok, detail=""):
    print("%-10s %s    %s" % (name, "OK" if ok else "FAIL", detail))
    return ok


def check_kits(db):
    class T:
        def __init__(self, primary, secondary, kit):
            self.raw = {"colors": {"primary": primary, "secondary": secondary}, "kit": kit}

    def shown(team, kit):                    # the pattern a resolved kit is drawn with (a one-colour shirt is plain)
        return "solid" if kit[0] == kit[1] else team.raw.get("kit", "solid")

    ts = sorted(db.teams.values(), key=lambda t: t.id)
    low, own = [], 0
    for a in ts:
        for b in ts:
            if a is not b:
                ka, kb = data.resolve_kits(a, b)
                own += kb == data.team_colors(b)
                if data.kit_contrast(ka, kb, shown(a, ka), shown(b, kb)) < data.KIT_CONTRAST:
                    low.append("%s-%s" % (a.id, b.id))
    red, blue = T("d6402f", "1a1a1a", "halves"), T("2f5fd0", "f2f2f2", "solid")
    mirror = data.resolve_kits(red, T("1a1a1a", "d6402f", "halves"))[1]
    same = data.resolve_kits(blue, blue)[1]
    ok = (not low and own > len(ts) * (len(ts) - 1) // 2 and data.resolve_kits(red, blue)[1] == ["2f5fd0", "f2f2f2"]
          and mirror == [data.WHITE, data.WHITE] and same == ["f2f2f2", "2f5fd0"] and abs(data.color_diff("000000", "ffffff") - 100.0) < 0.01)
    return check("kits", ok, "%d team pairs, %d keep their own shirt, too close: %s; mirrored halves -> %s, same team -> %s"
                 % (len(ts) * (len(ts) - 1), own, ", ".join(low) or "none", mirror, same))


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

        results.append(check_kits(db))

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

        net = next(p for p in sorted(db.players.values(), key=lambda p: p.id) if p.kind == "net" and not p.local)
        lp, lm = os.path.join(tmp, "local", "players", "nets"), os.path.join(tmp, "local", "models")
        os.makedirs(lp)
        os.makedirs(lm)
        shutil.copy(os.path.join(ROOT, "data", "models", "rl_5v5_arena_v5.json"), os.path.join(lm, "zz_here.json"))   # a 5v5 net
        for pid, model in (("zz_here", "local:models/zz_here.json"), ("zz_gone", "local:models/zz_gone.json")):
            with open(os.path.join(lp, pid + ".json"), "w") as f:
                f.write('{"id": "%s", "name": "%s", "kind": "net", "model": "%s"}' % (pid, pid, model))
        with open(os.path.join(lp, "zz_broken.json"), "w") as f:
            f.write("{not json")
        with open(os.path.join(lp, net.id + ".json"), "w") as f:
            f.write('{"id": "%s", "name": "Twin", "kind": "net", "model": "local:models/zz_here.json"}' % net.id)
        db = Database(tmp)
        here, gone = db.players.get("zz_here"), db.players.get("zz_gone")
        results.append(check("local", here is not None and gone is not None and here.local and here.sizes() == [5]
                             and gone.sizes() == [] and not gone.available and "zz_broken" not in db.players
                             and not db.players[net.id].local,
                             "local players: %s here (%s), zz_gone plays no size, broken and taken ids skipped"
                             % ("zz_here" if here else "none", here and here.sizes())))
        ok = all(results)
        print("TOTAL -> %s" % ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
