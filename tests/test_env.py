"""The training environment (rl/env.py) against stored runs (tests/golden/env_<name>.json).

Runs every environment of tests/env_scenarios.json (every reward term, random layouts, curricula, self-play with a net,
external opponents, the slots observation at 1v0 and 2v2 with calls) for its number of decisions (steps x AI_PERIOD ticks: one
step is one tick, an agent decides on the match's cadence) with seeded random actions
(and random calls where the observation has them) and compares: the reward of every step, every episode's end (step,
outcome, return), every reward term's total, the observation after each reset and how often each call was heard. Then a
cadence check: in every scenario an agent's input changes only on the ticks env.due() announced for it.

  python3 tests/test_env.py [--update] [names...]"""
import json
import os
import random
import sys

from soccer.core.public import AI_PERIOD, PLAYING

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
    moved_off_turn = 0
    for i in range(int(sc_def["steps"]) * AI_PERIOD):
        due = e.due()
        agents = e.agents + e.opp_agents
        before = [a.input_dir for a in agents]
        open_play, resets = e.sim.state == PLAYING, e.sim.reset_count
        w = e.act_width()
        actions = [x for _ in range(e.n_agents()) for x in ((rnd.randrange(9), int(rnd.random() < 0.15)) + ((rnd.randrange(5),) if w == 3 else ()))]
        r, done, outcome, _ = e.step(actions)
        if open_play and not done and e.sim.state == PLAYING and e.sim.reset_count == resets:   # celebrations and kickoffs move
            moved_off_turn += sum(1 for d, b, a in zip(due, before, agents) if not d and a.input_dir != b)   # inputs on their own
        out["rewards"].append(r)
        if done:
            out["episodes"].append([i, outcome, e.ep_return])
            e.reset()
            out["reset_obs"].append(e.observe()[:24])
    out["terms"] = dict(sorted(e.term_sums.items()))
    out["obs_dim"] = e.obs_dim()
    if e.act_width() == 3:                                  # the calls reach the teammates' observations
        out["last_obs"] = e.observe()[:76]
    return out, moved_off_turn


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    update = "--update" in sys.argv
    spec = json.load(open(os.path.join(ROOT, "tests", "env_scenarios.json")))
    todo = [s for s in spec["scenarios"] if not args or s["name"] in args]
    ok_all = True
    off = 0
    for s in todo:
        res, moved = run(s)
        off += moved
        ok_all &= golden.check("env_" + s["name"], res, update, s["name"], show=4)
    print("%-24s %s    %s" % ("cadence", "OK" if not off else "FAIL",
                              "inputs change only on an agent's own ticks" if not off else "%d off-turn changes" % off))
    ok_all &= not off
    print("TOTAL %d environments -> %s" % (len(todo), "PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
