"""The Lab's experiment specs (lab/tracker.py), without training anything:
  curriculum   a curriculum spec becomes one spec per stage, in order: <name>_1v0, <name>_1v1, ..., the first from scratch, each
               next from the previous stage's best checkpoint, all on the slots observation, sizes and opponents as given
  validation   the stages of a curriculum are valid together (a stage may start from an earlier stage of the same batch); a
               size below 5 without the slots observation, an unknown opponent mode or a missing start are refused
  setup        the run page's Setup tab (lab/dashboard.py training_setup) tells the truth: each observation layout's blocks
               (rl/selfplay_args.py OBS_LAYOUT) add up to the numbers the real features give, block by block; every reward option
               has its group, who gets it and when; every tuning setting is a real option
  players      every run is a player (lab/players.py): a finished run's best checkpoint becomes a named net player (model copied
               to models/), promoting it again keeps the name and swaps the net, a running run gets none, names never collide,
               and a dry run writes nothing
  reboots      only real reboots count (lab/boot.py, lab.py reboots): not the boot time moving by a second when the clock is
               adjusted, not two samplers whose ids differ taking turns, not an old id next to a new one of the same boot

  python3 tests/test_lab.py"""
import argparse
import json
import os
import shutil
import sys
import tempfile

from lab import tracker


def check(name, ok, detail=""):
    print("%-11s %s    %s" % (name, "OK" if ok else "FAIL", detail))
    return ok


def main():
    spec = {"name": "zz_test_cur", "updates": 300, "args": {"seed": 3, "elo_pairs": 8}, "plateau": 3, "notes": "test",
            "stages": [{"size": 1, "opp": "none", "updates": 150}, {"size": 1}, {"size": 2, "updates": 400, "args": {"lr": 5e-5}},
                       {"size": 5, "min_updates": 200}]}
    st = tracker.expand(spec)
    names = [s["name"] for s in st]
    ok = check("curriculum", names == ["zz_test_cur_1v0", "zz_test_cur_1v1", "zz_test_cur_2v2", "zz_test_cur_5v5"]
               and st[0]["start"] == "scratch" and st[1]["start"] == "best:zz_test_cur_1v0" and st[3]["start"] == "best:zz_test_cur_2v2"
               and all(s["obs"] == "slots" and s["curriculum"] == "zz_test_cur" for s in st)
               and [s["size"] for s in st] == [1, 1, 2, 5] and st[0]["opp"] == "none" and st[1]["opp"] == "rules"
               and st[2]["args"] == {"seed": 3, "elo_pairs": 8, "lr": 5e-5} and st[0]["updates"] == 150 and st[1]["updates"] == 300
               and tracker.start_model(st[0]) is None and tracker.start_model(st[2]) == "out_5v5/ckpt/x_zz_test_cur_1v1_best.pt"
               and tracker.expand({"name": "plain", "start": "x.pt"}) == [{"name": "plain", "start": "x.pt"}],
               " -> ".join(names))
    drill = tracker.expand({"name": "zz_test_drl", "obs": "me+ball+goals+mates+opps+flags", "args": {"drill": 0.8},
                            "stages": [{"size": 1, "opp": "none"}, {"size": 5, "opp_n": 2, "args": {"drill": 0.3}},
                                       {"size": 5, "opp_n": 2, "tag": "b"}, {"size": 5, "opp_n": 5}, {"size": 5}]})
    dn = [s["name"] for s in drill]
    ok &= check("opp_n", dn == ["zz_test_drl_1v0", "zz_test_drl_5v2", "zz_test_drl_5v2_b", "zz_test_drl_5v5", "zz_test_drl_5v5"]
                and drill[1]["opp_n"] == 2 and "tag" not in drill[2] and drill[2]["start"] == "best:zz_test_drl_5v2"
                and drill[1]["args"] == {"drill": 0.3} and drill[0]["args"] == {"drill": 0.8} and drill[1]["stage"] == "5v2"
                and [tracker.short_stage(s) for s in drill] == [True, True, True, False, False]
                and not tracker.validate_spec(drill[1], ["zz_test_drl_1v0"]),
                " -> ".join(dn))
    errs, earlier = [], []
    for s in st:
        errs += tracker.validate_spec(s, earlier)
        earlier.append(s["name"])
    bad = [tracker.validate_spec({"name": "zz_bad_a", "start": "scratch", "size": 3}),
           tracker.validate_spec({"name": "zz_bad_b", "start": "scratch", "obs": "slots", "size": 2, "opp": "keeper"}),
           tracker.validate_spec({"name": "zz_bad_c", "start": "best:zz_never_ran", "obs": "slots", "size": 2}),
           tracker.validate_spec({"name": "zz_bad_d", "start": "scratch", "obs": "slots", "size": 3, "opp_n": 4}),
           tracker.validate_spec({"name": "zz_bad_e", "start": "scratch", "obs": "slots", "size": 3, "opp": "none", "opp_n": 2})]
    side = {"name": "zz_role", "start": "best:zz_k", "obs": "me+ball+goals+mates+opps+flags", "act": "dirs9+kick", "size": 3, "control": "zz_k",
            "args": {"lineup": "best:zz_k,LEARN,yaw_boateng"}}                # a role net: its side names a run that waits before it
    errs += tracker.validate_spec(side, ["zz_k"])
    bad += [tracker.validate_spec(dict(side, start="scratch", control="")),
            tracker.validate_spec(dict(side, args={"lineup": "LEARN,LEARN,yaw_boateng"}), ["zz_k"]),
            tracker.validate_spec(dict(side, args={"lineup": "LEARN,zz_nobody,yaw_boateng"}), ["zz_k"])]
    ok &= check("validation", not errs and all(bad), "stages valid together%s; refused: %s" % (
        " (" + "; ".join(errs) + ")" if errs else "", " | ".join(b[0] for b in bad if b)))
    ok &= setup_check()
    ok = test_players() and ok
    ok = test_reboots() and ok
    print("TOTAL -> %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


def setup_check():
    from lab import dashboard
    from rl import selfplay_args as sa
    from soccer.ai import nets
    from soccer.ai.nets import obs
    from soccer.game import make_config, new_match
    m = new_match(make_config("rl_team_5", "ember", "arena", 5, 90.0, 1))
    m.kickoff_active, p = True, m.team_lists[0][0]       # a kickoff: the flags are 1, so a misplaced flag shows below
    feats = {"slots": obs.features_slots(m, p), "team": obs.features_team(m, p), "rank": obs.features_rank(m, p), "legacy": obs.features_ego(m, p)}
    bad = []
    for name, layout in sa.OBS_LAYOUT.items():
        blocks = dashboard.obs_blocks(sa, name, 5, "rules")
        if blocks[-1]["to"] + 1 != sa.OBS_DIMS[name] or len(feats[name]) != sa.OBS_DIMS[name]:
            bad.append("%s: %d blocks, %d features, %d declared" % (name, blocks[-1]["to"] + 1, len(feats[name]), sa.OBS_DIMS[name]))
        flags = next((b for b in blocks if b["block"] == "flags"), None)
        if flags and feats[name][flags["from"]] != 1.0:                    # "kickoff on" is the first flag of every layout that has flags
            bad.append("%s: kickoff flag not at %d" % (name, flags["from"]))
    small = {b["block"]: b.get("filled") for b in dashboard.obs_blocks(sa, "slots", 3, "rules")}
    empty = {b["block"]: b.get("filled") for b in dashboard.obs_blocks(sa, "slots", 1, "none")}
    fewer = {b["block"]: b.get("filled") for b in dashboard.obs_blocks(sa, "slots", 5, "rules", 2)}
    if (small["teammates"], small["opponents"], empty["teammates"], empty["opponents"], fewer["opponents"]) != (2, 3, 0, 0, 2):
        bad.append("filled slots %s / %s / %s" % (small, empty, fewer))
    opts = {a.dest for a in sa.parser()._actions}
    missing = [k for k in opts if (k.startswith("w_") or k == "shaping") and k not in dashboard.REWARD_INFO]
    params = [k for d in list(dashboard.TERM_PARAMS.values()) + list(dashboard.GROUP_PARAMS.values()) for k in d if k not in opts]
    groups = [g for g, *_ in dashboard.REWARD_INFO.values() if g not in dashboard.REWARD_GROUPS]
    keys = [k for _, ks in dashboard.TRAINING_GROUPS for k in ks if k not in opts]
    heads = [h["outputs"] for h in dashboard.action_heads(nets.CALL_OUT)], [h["outputs"] for h in dashboard.action_heads(10)]
    if heads != (["0–8", "9", "10–14"], ["0–8", "9", "–"]):
        bad.append("heads %s" % (heads,))
    bad += ["no REWARD_INFO for " + ", ".join(missing)] if missing else []
    bad += ["unknown options " + ", ".join(params + keys)] if params or keys else []
    bad += ["unknown groups " + ", ".join(groups)] if groups else []
    return check("setup", not bad, "; ".join(bad) or "%d layouts match their features, %d reward terms described" % (len(sa.OBS_LAYOUT), len(dashboard.REWARD_INFO)))


def test_players():
    from lab import players
    root = tempfile.mkdtemp(prefix="lab_players_")
    bad = []
    try:
        def put(rel, d):
            os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
            with open(os.path.join(root, rel), "w") as f:
                json.dump(d, f)
        put("data/players/nets/anton_richter.json", {"id": "anton_richter", "name": "Anton Richter", "kind": "net",
                                                     "model": "models/x_old_best.json", "origin": {"run": "old"}})
        put("models/x_old_best.json", {"sizes": [46, 10], "v": 1})
        put("models/t48_u100.json", {"sizes": [46, 10]})
        for run, state, v in (("alpha", "done", 1), ("beta", "regressed", 2), ("gamma", "running", 3), ("old", "done", 1)):
            put("local/exp/runs/%s/status.json" % run, {"state": state, "spec": {"size": 3 if run == "alpha" else 5, "notes": "why " + run, "start": "x.pt"}})
            put("out_5v5/ckpt/x_%s_best.json" % run, {"sizes": [46, 10], "v": v})
        dry = players.sync(root, dry_run=True)
        made = {x["run"] or x["model"]: x for x in dry}
        if os.path.exists(os.path.join(root, "local", "models", "x_alpha_best.json")) or len(players.players(root)) != 1:
            bad.append("the dry run wrote files")
        if set(made) != {"alpha", "beta", "old", "models/t48_u100.json"} or made["old"]["action"] != "same":
            bad.append("candidates %s" % {k: v["action"] for k, v in made.items()})
        real = players.sync(root, dry_run=False)
        if [(x["run"], x["name"]) for x in real] != [(x["run"], x["name"]) for x in dry]:
            bad.append("the dry run promised other names")
        ps = {p["id"]: p for p in players.players(root)}
        alpha = ps.get(made["alpha"]["id"], {})
        if alpha.get("model") != "local:models/x_alpha_best.json" or not os.path.exists(os.path.join(root, "local", "models", "x_alpha_best.json")) \
                or not os.path.exists(os.path.join(root, "local", "players", "nets", alpha.get("id", "-") + ".json")) \
                or alpha.get("origin", {}).get("run") != "alpha" or alpha.get("origin", {}).get("size") != 3 or "why alpha" not in alpha.get("description", ""):
            bad.append("alpha's player %s" % alpha)
        if len({p["name"] for p in ps.values()}) != len(ps) or players.player_of("alpha", root) != alpha.get("id") or players.player_of("gamma", root):
            bad.append("names or player_of")
        put("out_5v5/ckpt/x_alpha_best.json", {"sizes": [46, 10], "v": 9})
        again = players.promote("alpha", root=root)
        with open(os.path.join(root, "local", "models", "x_alpha_best.json")) as f:
            swapped = json.load(f).get("v") == 9
        if again["action"] != "updated" or again["id"] != alpha.get("id") or not swapped or len(players.players(root)) != len(ps):
            bad.append("promoting again %s" % again)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return check("players", not bad, "; ".join(bad) or "%d players made, names unique, promoting again swaps the net" % sum(1 for x in real if x["action"] == "created"))


def test_reboots():
    import datetime

    from lab import boot, dashboard, lab
    bad = []
    old, new = "1e2843f7", "33ca6c80"                      # sessions
    for a, b, same in (("6af34260", "6af34261", True), ("6af34260", "6b216c58", False),                             # boot times alone
                       ("6b216c58", "6b216c57-" + new, True), ("6af34261", "6b216c58-" + new, False),               # old id, new id
                       ("6b216c58-" + new, "6b216fff-" + new, True), ("6b216c58-" + old, "6b216c59-" + new, False),  # the session decides
                       (None, "6b216c58", True), ("-", "6b216c58-" + new, True)):
        if boot.same_boot(a, b) != same or boot.same_boot(b, a) != same:
            bad.append("same_boot(%s, %s) is not %s" % (a, b, same))
    if sys.platform == "darwin" and (not boot.known(boot.boot_id()) or "-" not in boot.boot_id() or not boot.same_boot(boot.boot_id(), boot.boot_id())):
        bad.append("this machine's id %s" % boot.boot_id())
    now = datetime.datetime.now().replace(microsecond=0)
    at = lambda h: (now - datetime.timedelta(hours=h)).isoformat()
    # (hours ago, id): two samplers take turns around sleeps, a sample without an id, the reboot, then a new sampler next to an old one
    samples = [(100, "6af34260"), (99.9, "6af34261"), (99.8, "6af34260"), (60, "6af34261"), (59.9, "-"), (59.8, "6af34260"),
               (59, "6b216c58"), (30, "6b216c57"), (29.9, "6b216c58"), (3, "6b216c58-" + new), (2.9, "6b216c57"), (2.8, "6b216c59-" + new)]
    root, logs, exp = tempfile.mkdtemp(prefix="lab_reboots_"), lab.LOGS, lab.EXP
    try:
        lab.LOGS = lab.EXP = root
        with open(os.path.join(root, "health.log"), "w") as f:
            f.write("".join("%s machine=MacBook_Air boot=%s load=1.50 memfree=9000MB\n" % (at(h), b) for h, b in samples))
        rb = lab.reboots()
        if [(r["last_seen"], r["back"], r["from_boot"], r["to_boot"], r["last_sample"]["load"]) for r in rb] != [(at(59.8), at(59), "6af34260", "6b216c58", 1.5)]:
            bad.append("reboots %s" % [(r["last_seen"], r["back"]) for r in rb])
        ev = lambda since: [e["t"] for e in lab.cmd_events(argparse.Namespace(since=since)) if e["kind"] == "reboot"]
        pages = {"now": (lab.cmd_status(None)["last_reboot"] or {}).get("back"), "machine": [r["back"] for r in dashboard.health_view(12)["reboots"]],
                 "events": ev(at(24 * 7)), "events, a partial date": ev("2020-01"), "events since": ev(at(24))}
        if pages != {"now": at(59), "machine": [at(59)], "events": [at(59)], "events, a partial date": [at(59)], "events since": []}:
            bad.append("pages %s" % pages)
    finally:
        lab.LOGS, lab.EXP = logs, exp
        shutil.rmtree(root, ignore_errors=True)
    return check("reboots", not bad, "; ".join(bad) or "12 samples, 10 id changes, 1 reboot on every page")


if __name__ == "__main__":
    sys.exit(main())
