"""Teams built in the game (web/backend/api.py save_team) and the cache that makes saving one fast, in a temporary team folder:
  cache     a net's input size is read once while its file is unchanged (a reload of the game data keeps it) and again when it changes
  crests    a team is saved with every crest and kit choice (api.CREST, api.KITS); the initials are the short name
  drawn     web/draw.js has a drawing for every choice of the server (a new one without a drawing would show a plain crest)
  edit      an edit keeps the id and changes the team; a choice or a colour that does not exist is refused; a deleted team is gone

  python3 tests/test_builder.py"""
import json
import os
import re
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def check(name, ok, detail=""):
    print("%-8s %s    %s" % (name, "OK" if ok else "FAIL", detail))
    return ok


def test_cache(tmp):
    from soccer.game import players
    path = os.path.join(tmp, "net.json")

    def write(n, pad):
        with open(path, "w") as f:
            json.dump({"sizes": [n, 8, 2], "pad": " " * pad}, f)

    write(40, 0)
    a = players.model_inputs(path)
    real, reads = players.json.load, []
    players.json.load = lambda f: reads.append(1) or real(f)
    try:
        b, again = players.model_inputs(path), len(reads)
        write(52, 9)
        c, changed = players.model_inputs(path), len(reads)
    finally:
        players.json.load = real
    return check("cache", (a, b, c, again, changed) == (40, 40, 52, 0, 1), "40 %s, then %s after a change (%d reads)" % (b, c, changed))


def test_teams():
    from web.backend import api
    pid = next(p.id for p in api.players().values() if p.kind == "rules" and not p.hidden)
    base = {"name": "Test Club", "short": "TC", "colors": {"primary": "112233", "secondary": "ffffff"}, "kit": "solid", "lineup": [pid] * 5}
    looks = [(k, v) for k, vs in api.CREST.items() for v in vs] + [("kit", v) for v in api.KITS]
    bad, tid = [], ""
    for k, v in looks:
        logo = {"shape": "shield", "pattern": "solid", "symbol": "star", "c3": "ffd54a"}
        d = {**base, "id": tid, "logo": logo}
        if k == "kit":
            d["kit"] = v
        else:
            logo[k] = v
        t = api.save_team(d)
        tid = tid or t["id"]
        if t["id"] != tid or (t["kit"] if k == "kit" else t["logo"].get(k)) != v or (v == "initials" and t["logo"].get("text") != "TC"):
            bad.append((k, v))
    ok = check("crests", not bad, "%d choices saved%s" % (len(looks), "; wrong: %s" % bad if bad else ""))

    src = open(os.path.join(ROOT, "web", "draw.js"), encoding="utf-8").read()
    plain = {"shield", "solid", "none"}                          # drawn as the default
    words = set(re.findall(r'(?:case|===) "(\w+)"', src)) | set(re.findall(r"\b(\w+): (?:curved|around|\[\[|\")", src))
    missing = [v for _, v in looks if v not in words | plain]
    ok = check("drawn", not missing, "every choice has a drawing" if not missing else "no drawing: %s" % missing) and ok

    refused = 0
    for wrong in ({"logo": {"shape": "blob"}}, {"kit": "tartan"}, {"colors": {"primary": "red", "secondary": "ffffff"}}, {"lineup": [pid] * 4}):
        try:
            api.save_team({**base, "id": tid, **wrong})
        except api.Invalid:
            refused += 1
    t = api.save_team({**base, "id": tid, "name": "Other Club"})
    same = t["id"] == tid and t["name"] == "Other Club" and api.teams()[tid].name == "Other Club"
    api.delete_team(tid)
    return check("edit", refused == 4 and same and tid not in api.teams(), "%d of 4 refused, the id kept, deleted" % refused) and ok


def main():
    tmp = tempfile.mkdtemp(prefix="builder_")
    os.environ["SOCCER_MY_TEAMS"] = os.path.join(tmp, "my_teams")
    os.makedirs(os.environ["SOCCER_MY_TEAMS"])
    try:
        ok = test_cache(tmp)
        ok = test_teams() and ok
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("ALL OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
