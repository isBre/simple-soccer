"""The training environment (rl/env.py) against stored runs (tests/golden/env_<name>.json).

Runs every environment of tests/env_scenarios.json (every reward term, random layouts, curricula, self-play with a net,
external opponents, the slots observation at 1v0 and 2v2 with calls, the call imitation teacher, mixed seats) for its number of steps with seeded random actions
(and random calls where the observation has them) and compares: the reward of every step, every episode's end (step,
outcome, return), every reward term's total, the observation after each reset and how often each call was heard; with the
teacher, how often it picked each call, and that asking it leaves the play exactly as without it (`same_play_as`).

  python3 tests/test_env.py [--update] [names...]"""
import json
import os
import random
import sys

from rl.env import RLEnv
from soccer.game.data import res_path
import golden

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(sc_def):
    e = RLEnv()
    e.configure(dict(sc_def["cfg"], seed=4242))
    if "selfplay_net" in sc_def:
        e.opp_net = {"model": res_path(sc_def["selfplay_net"])}
    rnd = random.Random(7)
    e.reset()
    out = {"rewards": [], "episodes": [], "reset_obs": [e.observe()[:24]]}
    if e.learner_col:                                       # mixed seats: how many seats the net drives, episode by episode
        out["mixed"] = [len(e.net_uids)]
    for i in range(int(sc_def["steps"])):
        w = e.act_width()
        actions = [x for _ in range(e.n_agents()) for x in ((rnd.randrange(9), int(rnd.random() < 0.15)) + ((rnd.randrange(5),) if w == 3 else ()))]
        r, done, outcome, _ = e.step(actions)
        out["rewards"].append(r)
        if e.teacher_calls:                                 # the teacher's call: the last number of each learner's observation
            o, D = e.observe(), e.obs_dim()
            for k in range(len(e.agents)):
                c = int(o[k * D + D - 1])
                out.setdefault("teacher", {})[str(c)] = out.get("teacher", {}).get(str(c), 0) + 1
        if done:
            out["episodes"].append([i, outcome, e.ep_return])
            e.reset()
            out["reset_obs"].append(e.observe()[:24])
            if e.learner_col:
                out["mixed"].append(len(e.net_uids))
    out["terms"] = dict(sorted(e.term_sums.items()))
    out["obs_dim"] = e.obs_dim()
    if e.act_width() == 3:                                  # the calls reach the teammates' observations
        out["last_obs"] = e.observe()[:76]
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    update = "--update" in sys.argv
    spec = json.load(open(os.path.join(ROOT, "tests", "env_scenarios.json")))
    todo = [s for s in spec["scenarios"] if not args or s["name"] in args]
    ok_all = True
    by_name = {s["name"]: s for s in spec["scenarios"]}
    for s in todo:
        res = run(s)
        ok_all &= golden.check("env_" + s["name"], res, update, s["name"], show=4)
        if "same_play_as" in s:                             # an observer (the call teacher) must not change the play
            ref = run(by_name[s["same_play_as"]])
            same = res["rewards"] == ref["rewards"] and res["episodes"] == ref["episodes"]
            print("%-24s %s  same play as %s" % (s["name"], "OK  " if same else "FAIL", s["same_play_as"]))
            ok_all &= same
    print("TOTAL %d environments -> %s" % (len(todo), "PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
