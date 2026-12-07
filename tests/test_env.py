"""The training environment (rl/env.py) against stored runs (tests/golden/env_<name>.json).

Runs every environment of tests/env_scenarios.json (every reward term, random layouts, curricula, self-play with a net,
external opponents, the slots observation at 1v0 and 2v2 with calls, the call imitation teacher, mixed seats) for its number of steps with seeded random actions
(and random calls where the observation has them) and compares: the reward of every step, every episode's end (step,
outcome, return), every reward term's total, the observation after each reset and how often each call was heard; with the
teacher, how often it picked each call, and that asking it leaves the play exactly as without it (`same_play_as`); with varied
kickoffs (`spots`), that the line-ups change from kickoff to kickoff while the rule keeper stays at the back.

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
    spots = {"kickoffs": 0, "layouts": set(), "keeper_back": True} if sc_def.get("spots") else None
    seen = (e.episode_id, -1)
    out = {"rewards": [], "episodes": [], "reset_obs": [e.observe()[:24]]}
    if e.learner_col:                                       # mixed seats: how many seats the net drives, episode by episode
        out["mixed"] = [len(e.net_uids)]
    for i in range(int(sc_def["steps"])):
        w = e.act_width()
        actions = [x for _ in range(e.n_agents()) for x in ((rnd.randrange(9), int(rnd.random() < 0.15)) + ((rnd.randrange(5),) if w == 3 else ()))]
        r, done, outcome, _ = e.step(actions)
        out["rewards"].append(r)
        if spots is not None and (e.episode_id, e.sim.reset_count) != seen:
            seen = (e.episode_id, e.sim.reset_count)
            lst = e.sim.team_lists[0]
            spots["kickoffs"] += 1
            spots["layouts"].add(tuple((p.line, p.home) for p in lst))
            spots["keeper_back"] &= all(p.home.real == min(q.home.real for q in lst) for p in lst if p.uid in e.sim.keep_back)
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
    if spots is not None:
        out["spots"] = dict(spots, layouts=len(spots["layouts"]))
    out["terms"] = dict(sorted(e.term_sums.items()))
    out["obs_dim"] = e.obs_dim()
    if e.act_width() == 3:                                  # the calls reach the teammates' observations
        out["last_obs"] = e.observe()[:76]
    return out


def gae_and_truncation():
    """rl/selfplay.py compute_gae stops at an episode end and bootstraps the last step; a match that reaches its final whistle
    says so (RLEnv.truncated, the trainer then values its last state: --bootstrap_end)."""
    import torch
    from rl.env import TRUNC_WHISTLE, RLEnv
    from rl.selfplay import compute_gae
    rew, val = torch.ones(3, 1, 1), torch.zeros(3, 1, 1)
    adv = compute_gae(rew, val, torch.tensor([[0.0], [1.0], [0.0]]), torch.full((1, 1), 2.0), 0.5, 1.0)
    gae_ok = torch.allclose(adv.flatten(), torch.tensor([1.5, 1.0, 2.0]))
    e = RLEnv()
    e.configure({"pitch": "arena", "size": 5, "n_active": 5, "with_keeper": True, "opp": "aurora", "match_mode": True,
                 "duration": 2.0, "obs": "team", "seed": 5})
    e.reset()
    flags = []
    for _ in range(400):
        _, done, _, _ = e.step([0, 0] * e.n_agents())
        if done:
            flags.append(e.truncated)
            break
    ok = gae_ok and flags == [TRUNC_WHISTLE]
    print("%-24s %s  GAE %s, a 2 s match ends with %s" % ("gae_truncation", "OK  " if ok else "FAIL", gae_ok, flags))
    return ok


def box_target():
    """--w_box: with our ball wide in the final third, of the learners other than the one nearest the ball (and the keeper) the
    one nearest the penalty spot earns w_box * (1 - d / box_reach); nothing when the ball is central or theirs."""
    from rl.env import RLEnv
    e = RLEnv()
    e.configure({"pitch": "arena", "size": 5, "n_active": 5, "with_keeper": True, "opp": "aurora", "match_mode": True,
                 "duration": 30.0, "obs": "team", "w_box": 0.05, "box_wide": 160.0, "box_reach": 300.0, "seed": 5})
    e.reset()
    sim, ad, hw = e.sim, e.sim.attack_dir(0), e.sim.pitch.half_w
    out = [a for a in e.agents if a.line != "GK"]
    ball = complex(ad * 420.0, 220.0)
    spot = complex(ad * (hw - 120.0), 0.0)
    sim.ball.pos = ball
    out[0].pos = ball + complex(-ad * 20.0, 0.0)               # on the ball
    out[1].pos = spot + complex(-ad * 100.0, 0.0)             # 100 px short of the spot: the target
    out[2].pos = spot + complex(-ad * 250.0, -120.0)
    out[3].pos = complex(-ad * 100.0, 0.0)
    for k, a in enumerate(e.agents):
        if a.line == "GK":
            a.pos = complex(-ad * (hw - 30.0), 0.0)
    want = 0.05 * (1.0 - 100.0 / 300.0)
    rows = []
    for owner, bpos in ((out[0], ball), (None, ball), (out[0], complex(ad * 420.0, 40.0))):
        sim.ball.pos = bpos
        sim.last_touch = owner if owner is not None else sim.team_lists[1][0]
        e.term_sums = {}
        r = e._individual()
        rows.append((round(e.term_sums.get("box", 0.0) * len(e.agents), 6), round(r[e.agents.index(out[1])], 6)))
    ok = rows[0] == (round(want, 6), round(want, 6)) and rows[1][0] == 0.0 and rows[2][0] == 0.0
    print("%-24s %s  wide and ours %s (want %.4f), theirs %s, central %s" % ("box_target", "OK  " if ok else "FAIL", rows[0], want, rows[1][0], rows[2][0]))
    return ok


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
        if s.get("pickup"):                                 # pickups: the net on exactly pickup_seats seats in every episode
            good = len(res["mixed"]) >= 3 and all(k == s["cfg"]["pickup_seats"] for k in res["mixed"])
            print("%-24s %s  %d pickups, learner seats %s" % (s["name"], "OK  " if good else "FAIL", len(res["mixed"]), sorted(set(res["mixed"]))))
            ok_all &= good
        if s.get("spots"):
            sp = res["spots"]
            good = sp["kickoffs"] >= 4 and sp["layouts"] >= 3 and sp["keeper_back"]
            print("%-24s %s  %d kickoffs, %d line-ups, rule keeper at the back %s" % (
                s["name"], "OK  " if good else "FAIL", sp["kickoffs"], sp["layouts"], sp["keeper_back"]))
            ok_all &= good
    if not args:
        ok_all &= gae_and_truncation()
        ok_all &= box_target()
    print("TOTAL %d environments -> %s" % (len(todo), "PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
