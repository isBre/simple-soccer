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


def coop_terms():
    """--w_corner with corner_any / corner_ramp, --w_chase and --w_cover, by hand (user, 2026-12-12: the swarm, the ball stuck in
    corners, nobody covering). Corner: the penalty grows with the ball's stay (1 + s / ramp, capped) and resets when it leaves; with
    corner_any 0 a ball the opponents put there costs nothing. Chase: moving towards the ball pays w x the teammates closer to it
    (the nearest pays nothing, moving away nothing). Cover: with the opponents on the ball and nobody goal-side the player nearest
    the cover spot earns w x the cosine of its move to it; once one is goal-side only that one earns w; nothing while we have it."""
    from rl.env import RLEnv, REPEAT
    from soccer.core.public import PLAYING, TICK
    e = RLEnv()
    e.configure({"pitch": "arena", "size": 5, "n_active": 5, "with_keeper": True, "opp": "aurora", "match_mode": True, "duration": 30.0,
                 "obs": "team", "w_corner": 0.1, "corner_any": 1, "corner_ramp": 1.0, "corner_cap": 4.0, "seed": 5})
    e.reset()
    sim, ad, pd = e.sim, e.sim.attack_dir(0), e.sim.pitch
    sim.state = PLAYING
    for k, a in enumerate(e.agents):                               # everybody well away from the corner and the walls
        a.pos = complex(-ad * 200.0 + 60.0 * k, -100.0)
    corner = complex(ad * (pd.half_w - 40.0), pd.half_h - 40.0)
    pen = lambda: -round(e._individual()[0], 6)
    sim.ball.pos, sim.last_touch = corner, sim.team_lists[1][0]
    seq = [pen() for _ in range(31)]
    sim.ball.pos = 0j
    out = pen()
    sim.ball.pos = corner
    back = pen()
    e.corner_any = 0.0
    theirs = pen()
    want30 = round(0.1 * (1.0 + 30 * REPEAT * TICK / 1.0), 6)
    ok_c = seq[0] == 0.1 and seq[-1] == want30 and all(x < y for x, y in zip(seq, seq[1:])) and out == 0.0 and back == 0.1 and theirs == 0.0
    print("%-24s %s  first %s, after 1 s %s (want %s), out %s, back %s, theirs with corner_any 0 %s" % (
        "corner_ramp", "OK  " if ok_c else "FAIL", seq[0], seq[-1], want30, out, back, theirs))

    e.w_corner, e.w_chase, e.chase_radius = 0.0, 0.05, 350.0
    ball = complex(ad * 100.0, 0.0)
    sim.ball.pos, sim.last_touch = ball, sim.team_lists[1][0]
    a0, a1, a2, a3, a4 = e.agents
    a0.pos, a1.pos, a2.pos = ball + complex(0, 50), ball + complex(0, -100), ball + complex(-150, 0)
    a3.pos, a4.pos = ball + complex(0, 500), ball + complex(-ad * 600, -250)   # beyond the radius
    for a in e.agents:
        a.input_dir = (ball - a.pos) / abs(ball - a.pos)              # everybody runs at the ball
    r = e._individual()
    chase = [round(-x, 6) for x in r]
    a1.input_dir = -a1.input_dir                                       # the second one turns away
    away = round(-e._individual()[1], 6)
    ok_ch = chase == [0.0, 0.05, 0.1, 0.0, 0.0] and away == 0.0
    print("%-24s %s  costs by distance rank %s (want [0, .05, .1, 0, 0]), turning away %s" % ("chase", "OK  " if ok_ch else "FAIL", chase, away))

    e.w_chase, e.w_cover, e.cover_dist = 0.0, 0.02, 220.0
    own_goal = complex(-ad * pd.half_w, 0.0)
    ball = 0j
    sim.ball.pos, sim.last_touch = ball, sim.team_lists[1][0]
    spot = ball + (own_goal - ball) * (220.0 / abs(own_goal - ball))
    a0.pos = ball + complex(ad * 30.0, 0.0)                             # nearest the ball
    a1.pos = ball + complex(ad * 60.0, 160.0)                           # nearest the spot, not goal-side
    a2.pos, a3.pos, a4.pos = complex(ad * 300.0, -200.0), complex(ad * 400.0, 100.0), complex(ad * 250.0, 260.0)
    for a in e.agents:
        a.input_dir = 0j
    a1.input_dir = (spot - a1.pos) / abs(spot - a1.pos)
    r = e._individual()
    run_to = [round(x, 6) for x in r]
    a1.input_dir = complex(0.0, 1.0) * (spot - a1.pos) / abs(spot - a1.pos)   # across: no credit
    across = round(e._individual()[1], 6)
    a2.pos = ball + complex(-ad * 400.0, 20.0)                          # now one covers
    a1.input_dir = (spot - a1.pos) / abs(spot - a1.pos)
    r = e._individual()
    covered = [round(x, 6) for x in r]
    sim.last_touch = a0                                                 # our ball: nothing
    ours = [round(x, 6) for x in e._individual()]
    ok_cv = run_to == [0.0, 0.02, 0.0, 0.0, 0.0] and across == 0.0 and covered == [0.0, 0.0, 0.02, 0.0, 0.0] and ours == [0.0] * 5
    print("%-24s %s  running to the spot %s, across %s, one goal-side %s, our ball %s" % (
        "cover", "OK  " if ok_cv else "FAIL", run_to, across, covered, ours))
    return ok_c and ok_ch and ok_cv


def coop_teamplay():
    """The cooperative-agent options (2026-12-13), by hand. chase_free 2: the two nearest the ball may run at it, the third pays
    w x 1. coop_split: coop_last holds exactly the team-play part of each learner's individual reward (here the chase), the kick
    penalty stays out of it; coop_free marks every learner but our player nearest the ball. w_assist_goal: a goal of ours with a new assist pays it once, a goal without one nothing. The move
    teacher: dir_index maps a move in the agent's frame to DIRS; in play the free players nearest the ball (1 on our ball, 2 on
    theirs) get no target (-1), every other learner the teacher's move, and nobody one outside play."""
    from rl.env import RLEnv, dir_index
    from soccer.core.public import GOAL, PLAYING
    e = RLEnv()
    e.configure({"pitch": "arena", "size": 5, "n_active": 5, "with_keeper": True, "opp": "aurora", "match_mode": True, "duration": 30.0,
                 "obs": "team", "w_chase": 0.05, "chase_free": 2, "w_kick": 0.01, "coop_split": True, "seed": 5})
    e.reset()
    sim, ad = e.sim, e.sim.attack_dir(0)
    sim.state = PLAYING
    ball = complex(ad * 100.0, 0.0)
    sim.ball.pos, sim.last_touch = ball, sim.team_lists[1][0]
    a0, a1, a2, a3, a4 = e.agents
    a0.pos, a1.pos, a2.pos = ball + complex(0, 50), ball + complex(0, -100), ball + complex(-150, 0)
    a3.pos, a4.pos = ball + complex(0, 500), ball + complex(-ad * 600, -250)
    for a in e.agents:
        a.input_dir = (ball - a.pos) / abs(ball - a.pos)
        a.input_kick = False
    a4.input_kick = True                                               # out of reach: the kick penalty (not team play)
    r = e._individual()
    chase = [round(-x, 6) for x in r[:4]]
    split = [round(x, 6) for x in e.coop_last]
    e.observe()                                                        # coop_free: all off the ball but our nearest (a0)
    ok_ch = chase == [0.0, 0.0, 0.05, 0.0] and round(r[4], 6) == -0.01 and split == [0.0, 0.0, -0.05, 0.0, 0.0] \
        and e.coop_free == [0.0, 1.0, 1.0, 1.0, 1.0]
    print("%-24s %s  chase_free 2 costs %s (want [0, 0, .05, 0]), kick %s, team-play channel %s, off the ball %s" % (
        "chase_free/coop_split", "OK  " if ok_ch else "FAIL", chase, round(r[4], 6), split, e.coop_free))

    e2 = RLEnv()
    e2.configure({"pitch": "arena", "size": 3, "n_active": 3, "with_keeper": True, "opp": "aurora", "match_mode": True,
                  "duration": 30.0, "obs": "team", "w_assist_goal": 3.0, "seed": 2})
    e2.reset()
    s2 = e2.sim
    acts = [0, 0] * 3
    for _ in range(5):
        e2.step(acts)
    e2.term_sums = {}
    s2.scores[0] += 1
    s2.team_lists[0][1].ps.assists += 1
    e2.step(acts)
    with_ast = round(e2.term_sums.get("assist_goal", 0.0), 6)
    e2.term_sums = {}
    s2.scores[0] += 1
    e2.step(acts)
    without = round(e2.term_sums.get("assist_goal", 0.0), 6)
    ok_ag = with_ast == 3.0 and without == 0.0
    print("%-24s %s  goal after a pass %s (want 3), goal without %s" % ("w_assist_goal", "OK  " if ok_ag else "FAIL", with_ast, without))

    ok_di = (dir_index(1 + 0j) == 3 and dir_index(-1j) == 1 and dir_index(0.1 + 0j) == 0 and dir_index(complex(-0.7, 0.7)) == 6
             and dir_index(complex(0.9, -0.2)) == 3)
    e3 = RLEnv()
    e3.configure({"pitch": "arena", "size": 3, "n_active": 3, "with_keeper": True, "opp": "aurora", "match_mode": True,
                  "duration": 30.0, "obs": "me+ball+ball_rel+goals+mates+opps+flags+clock+score", "move_teacher": "yaw_boateng",
                  "move_free": "1,2", "seed": 4})
    e3.reset()
    s3 = e3.sim
    D = e3.obs_dim()
    col = lambda: [e3.observe()[i * D + D - 1] for i in range(3)]
    s3.state = GOAL                                                    # the goal celebration: outside play
    off = col()
    s3.state = PLAYING
    bp = complex(-s3.attack_dir(0) * 100.0, 0.0)
    s3.ball.pos = bp
    b0, b1, b2 = e3.agents
    b0.pos, b1.pos, b2.pos = bp + 30, bp + complex(0, 150), bp + complex(-s3.attack_dir(0) * 400.0, -200)
    s3.last_touch = s3.team_lists[1][0]                                # their ball: the two nearest are free
    theirs = col()
    s3.last_touch = b0                                                 # our ball: only the nearest
    ours = col()
    e3.w_follow = 0.02                                                 # the teacher's advice as a reward (our ball: b1, b2 have it)
    e3.observe()
    td = e3.teacher_dirs.get(b2.uid, 0j)
    for b in e3.agents:
        b.input_dir, b.input_kick = 0j, False
    b2.input_dir = td / abs(td) if abs(td) >= 0.3 else 0j
    follow = round(e3._individual()[2], 6)
    b2.input_dir = -td / abs(td) if abs(td) >= 0.3 else complex(1, 0)
    against = round(e3._individual()[2], 6)
    ok_fw = sorted(e3.teacher_dirs) == sorted([b1.uid, b2.uid]) and follow == 0.02 and against == (-0.02 if abs(td) >= 0.3 else 0.0)
    print("%-24s %s  following the teacher %s, against it %s" % ("w_follow", "OK  " if ok_fw else "FAIL", follow, against))
    ok_mt = ok_fw and (off == [-1.0] * 3 and theirs[0] == -1.0 and theirs[1] == -1.0 and 0 <= theirs[2] <= 8
             and ours[0] == -1.0 and 0 <= ours[1] <= 8 and 0 <= ours[2] <= 8 and len(e3.move_teachers) == 3 and D == 69)
    print("%-24s %s  dir_index %s, outside play %s, their ball %s, our ball %s" % (
        "move_teacher", "OK  " if ok_mt and ok_di else "FAIL", ok_di, off, theirs, ours))
    return ok_ch and ok_ag and ok_mt and ok_di


def scaffold():
    """scaffold 1 with move_teacher: every learner but our player nearest the ball moves as the teacher (its move and kick, in place
    of the net's), and the last column marks exactly those rows; scaffold 0: the column is all 0 and the net's moves are played."""
    from rl.env import RLEnv
    from soccer.core.public import PLAYING
    out = {}
    for p in (1.0, 0.0):
        e = RLEnv()
        e.configure({"pitch": "arena", "size": 3, "n_active": 3, "with_keeper": True, "opp": "aurora", "match_mode": True,
                     "duration": 30.0, "obs": "me+ball+ball_rel+goals+mates+opps+flags+clock+score", "move_teacher": "yaw_boateng",
                     "scaffold": p, "scaffold_col": True, "seed": 4})
        e.reset()
        s = e.sim
        D = e.obs_dim()
        s.state = PLAYING
        bp = complex(-s.attack_dir(0) * 100.0, 0.0)
        s.ball.pos = bp
        b0, b1, b2 = e.agents
        b0.pos, b1.pos, b2.pos = bp + 30, bp + complex(0, 150), bp + complex(-s.attack_dir(0) * 400.0, -200)
        s.last_touch = b0
        ob = e.observe()
        col = [ob[i * D + D - 1] for i in range(3)]
        want = {b.uid: e.teacher_acts[b.uid].dir for b in (b1, b2) if b.uid in e.teacher_acts}
        e.step([0, 0] * 3)                              # the net asks every learner to stand still
        moved = {b.uid: b.input_dir for b in e.agents}
        out[p] = (col, want, moved, len(e.scaff_seats), b0.uid)
    col1, want1, moved1, n1, u0 = out[1.0]
    col0, want0, moved0, n0, _ = out[0.0]
    ok1 = col1 == [0.0, 1.0, 1.0] and n1 == 3 and len(want1) == 2 and all(abs(moved1[u] - d) < 1e-6 for u, d in want1.items()) \
        and abs(moved1[u0]) < 1e-6
    ok0 = col0 == [0.0, 0.0, 0.0] and n0 == 0 and not want0 and all(abs(v) < 1e-6 for v in moved0.values())
    print("%-24s %s  scaffold 1: column %s, seats %d, teacher's moves played %s; scaffold 0: column %s, seats %d" % (
        "scaffold", "OK  " if ok1 and ok0 else "FAIL", col1, n1, ok1, col0, n0))
    return ok1 and ok0


def pitches_relative():
    """--pitches arena,futsal draws a pitch per episode; the relative layout (obs.REL_LAYOUT) has its width on every pitch, and
    its `pitch` block tells them apart. A single pitch draws nothing (the goldens' random stream is unchanged)."""
    from rl.env import RLEnv
    from soccer.ai.nets import obs
    e = RLEnv()
    e.configure({"pitch": "arena,futsal", "size": 2, "n_active": 2, "opp": "aurora", "match_mode": True, "duration": 30.0,
                 "obs": obs.REL_LAYOUT, "seed": 3})
    seen, widths = {}, set()
    for _ in range(10):
        e.reset()
        seen[e.sim.pitch.id] = obs.features_blocks(e.sim, e.agents[0], obs.parse_blocks(obs.REL_LAYOUT))[-(25 + 20 + 3):-(25 + 20)]
        widths.add(len(e.observe()) // len(e.agents))
    want_w = obs.blocks_width(obs.parse_blocks(obs.REL_LAYOUT))
    ok = set(seen) == {"arena", "futsal"} and widths == {want_w} and seen["arena"] == [1.0, 1.0, 1.0] and seen["futsal"][0] < 0.5
    print("%-24s %s  pitches drawn %s, widths %s (want %d), pitch block %s" % ("pitches_relative", "OK  " if ok else "FAIL",
          sorted(seen), sorted(widths), want_w, {k: [round(x, 3) for x in v] for k, v in seen.items()}))
    return ok


def drills_scripted():
    """The drills and opp_n, played by hand: a shot into an empty goal is conceded (-10); a body in its lane stops it (the
    engine's block, + w_block); a pass then a goal pays +10 + w_team_goal; opp_n 2 leaves the first two in attacking order."""
    from rl.env import LINE_ORDER, OUT_DRILL, RLEnv
    obs = "me+ball+goals+mates+opps+flags"
    e = RLEnv()
    e.configure({"pitch": "arena", "size": 1, "n_active": 1, "opp": "none", "obs": obs, "drill": 1.0, "drill_mix": "shot:1",
                 "w_block": 3.0, "seed": 9})
    shot = []
    for lane in (False, True):
        e.reset()
        b, a = e.sim.ball, e.agents[0]
        into = b.vel.real * e.sim.attack_dir(0) < 0.0             # towards our goal
        if lane:
            a.pos = b.pos + b.vel / abs(b.vel) * 120.0     # 120 px ahead of the ball, on its line
            e.sim.reset_history()
        for _ in range(300):
            _, done, out, _ = e.step([0, 0])
            if done:
                break
        shot.append((into, out == OUT_DRILL, round(e.ep_return, 2), e.sim.scores[1]))
    ok_shot = shot[0][0] and shot[0][1] and abs(shot[0][2] + 10.0) < 0.1 and shot[0][3] == 1 and shot[1][1] and abs(shot[1][2] - 3.0) < 0.1 and shot[1][3] == 0 \
        and e.drill_stats.get("shot_stop") == 1 and e.drill_stats.get("shot_conceded") == 1
    e = RLEnv()
    e.configure({"pitch": "arena", "size": 2, "n_active": 2, "opp": "none", "obs": obs, "drill": 1.0, "drill_mix": "pass:1",
                 "w_team_goal": 5.0, "shaping": 0.0, "seed": 9})
    e.reset()
    sim, ad = e.sim, e.sim.attack_dir(0)
    ball, (p0, p1) = sim.ball, e.agents
    gap = p0.radius + ball.radius + 2.0
    p1.pos = complex(ad * 200.0, 0.0)                     # a pass from p0 to p1
    p0.pos = complex(-ad * 100.0, 0.0)
    ball.pos, ball.vel = p0.pos + complex(ad * gap, 0.0), 0j
    sim.reset_history()
    acts = lambda k0, k1: [0, k0, 0, k1]
    e.step(acts(1, 0))
    for _ in range(60):
        e.step(acts(0, 0))
        if p1.ps.passes_received:
            break
    passed = p1.ps.passes_received == 1 and p0.ps.passes_ok == 1
    hw = sim.pitch.half_w                                # then p1 shoots into the empty goal from close
    p1.pos, p1.vel = complex(ad * (hw - 80.0), 0.0), 0j
    ball.pos, ball.vel = p1.pos + complex(ad * gap, 0.0), 0j
    _, done, out, _ = e.step(acts(0, 1))
    for _ in range(60):
        if done:
            break
        _, done, out, _ = e.step(acts(0, 0))
    ret_pass = e.ep_return
    ok_pass = passed and done and out == OUT_DRILL and sim.scores[0] == 1 and e.drill_stats.get("pass_team") == 1 \
        and abs(ret_pass - 15.0) < 0.2
    e = RLEnv()
    e.configure({"pitch": "arena", "size": 5, "n_active": 5, "opp": "aurora", "match_mode": True, "obs": obs, "opp_n": 2, "seed": 9})
    e.reset()
    on = [p for p in e.sim.team_lists[1] if p in e.sim.players]
    ranks = sorted(LINE_ORDER[p.line] for p in e.sim.team_lists[1])
    ok_n = len(on) == 2 and sorted(LINE_ORDER[p.line] for p in on) == ranks[:2]
    ok = ok_shot and ok_pass and ok_n
    print("%-24s %s  shot (into goal, drill, return, conceded) %s; pass %s, return %.2f; opp_n 2 lines %s" % (
        "drills_scripted", "OK  " if ok else "FAIL", shot, passed, ret_pass, [p.line for p in on]))
    return ok


def clone_outlet():
    """rl/clone.py --outlet: while we have the ball and the cloned player is not our nearest to it, the label is the walk to the open
    spot (it was once overwritten by his own move), and the spot is ahead of the ball and on the pitch."""
    import rl.clone as clone
    from rl.env import dir_index
    told, spots, real = [], [], clone._outlet

    def spy(view, b):
        q = real(view, b)
        if q is not None:
            s, w = view.attack_dir(b.team), q - b.pos
            spots.append((q.real - view.ball_pos.real) * s > 0.0 or abs(q.real) > view.pitch.half_w - 91.0)
            spots.append(abs(q.real) < view.pitch.half_w and abs(q.imag) < view.pitch.half_h)
            told.append(dir_index(complex(w.real * s, w.imag) / abs(w)) if abs(w) > 25.0 else 0)
        return q
    clone._outlet = spy
    try:
        _x, y, _k = clone._match((1, 3, "yaw_boateng", "yaw_boateng", ["gabriel_zielinski"], 1, clone.OBS + "+hold", None, True))
    finally:
        clone._outlet = real
    want, got = told, list(y)
    i = 0                                                  # the told moves appear among the labels, in order (some fall outside play)
    for g in got:
        i += i < len(want) and g == want[i]
    ok = len(want) > 50 and all(spots) and i >= 0.9 * len(want)
    print("%-24s %s  %d of %d told walks in the labels" % ("clone_outlet", "OK  " if ok else "FAIL", i, len(want)))
    return ok


def lineup_roles():
    """lineup: only the LEARN seat is the learner's (the last column), the side sits as named, opp_squads fields copies; zone: free
    inside, dearer with the distance outside; a goal pays w_goal_for / costs w_goal_against, and set_goal_for changes the first; the
    goal fade's value at its start, middle and end; a real pass pays its player once and the match cap holds."""
    from types import SimpleNamespace
    from rl.env import RLEnv
    from rl.selfplay import goal_for_at
    from soccer.ai.nets.obs import features_blocks
    from soccer.core.public import PLAYING
    e = RLEnv()
    e.configure({"pitch": "arena", "size": 3, "n_active": 3, "with_keeper": True, "opp": "aurora", "match_mode": True, "duration": 30.0,
                 "obs": "me+ball+ball_rel+goals+mates+opps+flags+clock+score", "lineup": "LEARN,yaw_boateng,gabriel_zielinski",
                 "learner_col": True, "pass_individual": True, "events": "live", "zone": "keeper", "w_zone": 0.01, "opp_squads": "gabriel_zielinski",
                 "opp_squad_p": 1.0, "w_goal_for": 0.5, "w_goal_against": 0.8, "w_pass_ok": 1.0, "w_save": 2.0, "event_cap": 2.5, "seed": 4})
    e.reset()
    s, D = e.sim, e.obs_dim()
    ob = e.observe()
    col = {a.slot: ob[i * D + D - 1] for i, a in enumerate(e.agents)}
    ok_seat = col == {0: 1.0, 1: 0.0, 2: 0.0} and len(e.net_uids) == 1 and {p.label.id for p in s.team_lists[1]} == {"gabriel_zielinski"}
    k = next(a for a in e.agents if a.uid in e.net_uids)
    home = complex(-s.attack_dir(0) * s.pitch.half_w, 0.0)
    out = []
    for d in (100.0, 450.0, 1200.0):
        k.pos = home + s.attack_dir(0) * d
        out.append(round(e._zone_out(k, s.ball.pos), 3))
    ok_zone = out == [0.0, 200.0, 950.0]
    e.zone = "back"
    s.ball.pos = complex(s.attack_dir(0) * 200.0, 0.0)
    back = []
    for dx in (50.0, -50.0, -300.0, -600.0):               # ahead of the ball, too near it, in the zone, too far back
        k.pos = s.ball.pos + s.attack_dir(0) * dx
        back.append(round(e._zone_out(k, s.ball.pos), 3))
    ok_zone &= back == [100.0, 100.0, 0.0, 150.0]
    e.zone = "outlet"
    at = lambda dx, ball=200.0: (setattr(s.ball, "pos", complex(s.attack_dir(0) * ball, 0.0)),
                                 setattr(k, "pos", s.ball.pos + s.attack_dir(0) * dx), round(e._zone_out(k, s.ball.pos), 3))[2]
    s.last_touch, s.touch_since = s.team_lists[1][0], s.tick - 600
    lost = [at(dx) for dx in (50.0, -50.0, -300.0, -600.0)]
    s.last_touch = s.team_lists[0][1]                      # behind the ball, level, an outlet, too far ahead; by their goal line: level is enough
    won = [at(dx) for dx in (-300.0, 0.0, 300.0, 600.0)] + [at(-160.0, s.pitch.half_w)]
    ok_zone &= lost == back and won == [400.0, 150.0, 0.0, 150.0, 10.0]
    turns = []
    for side, ticks in ((0, 59), (0, 60), (1, 0), (1, 600)):  # ahead of the ball is right only once we have held it for a second
        s.last_touch, s.touch_since = s.team_lists[side][0], s.tick - ticks
        turns.append((at(300.0) == 0.0, features_blocks(s, k, ("hold",))[0]))
    ok_zone &= [x for x, _ in turns] == [False, True, False, False] and [round(float(h), 2) for _, h in turns] == [0.98, 1.0, 0.0, -1.0]
    e.zone, e.w_zone = "", 0.0

    def pay(*ev):
        e.live.out = list(ev)
        return e._event_pay()
    u = k.uid
    ok_pay = pay(("pass_ok", u, 0.0)) == {u: 1.0} and pay(("save", u, 0.0)) == {} and pay(("save", u, 1.0)) == {u: 1.5} \
        and pay(("save", u, 1.0)) == {} and pay(("pass_ok", s.team_lists[1][0].uid, 0.0)) == {}
    goals = []
    for side, w in ((0, None), (1, None), (0, 0.2)):
        if w is not None:
            e.set_goal_for(w)
        before = e.term_sums.get("goals", 0.0)
        s.state = PLAYING
        s.scores[side] += 1
        e.step([0, 0] * 3)
        goals.append(round(e.term_sums.get("goals", 0.0) - before, 3))
    ok_goal = goals == [5.0, -8.0, 2.0]
    f = SimpleNamespace(w_goal_for=1.0, goal_for_end=0.2, goal_fade_from=200, goal_fade_to=700)
    fade = [round(goal_for_at(f, t), 3) for t in (1, 200, 450, 700, 1000)]
    f.goal_for_end = -1.0
    ok_fade = fade == [1.0, 1.0, 0.6, 0.2, 0.2] and goal_for_at(f, 900) == 1.0
    ok = ok_seat and ok_zone and ok_pay and ok_goal and ok_fade
    print("%-24s %s  learner seats %s, zone %s %s, event pay %s, goals %s, fade %s" % (
        "lineup_roles", "OK  " if ok else "FAIL", col, out, back, ok_pay, goals, fade))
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
        ok_all &= coop_terms()
        ok_all &= coop_teamplay()
        ok_all &= scaffold()
        ok_all &= lineup_roles()
        ok_all &= clone_outlet()
        ok_all &= pitches_relative()
        ok_all &= drills_scripted()
    print("TOTAL %d environments -> %s" % (len(todo), "PASS" if ok_all else "FAIL"))
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
