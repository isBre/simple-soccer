"""The options of rl/selfplay.py, without torch: lab/tracker.py checks experiment specs against them (an `args` key of a spec must
be one of these)."""
import argparse
import os

from soccer.ai.nets.heads import parse_act
from soccer.ai.nets.obs import BLOCKS, LEGACY_OBS, RANK_OBS, SLOTS_OBS, TEAM_OBS, blocks_name, blocks_width, parse_blocks

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "out_5v5")   # = rl/agent.py OUT

OBS_DIMS = {"legacy": LEGACY_OBS, "team": TEAM_OBS, "rank": RANK_OBS, "slots": SLOTS_OBS}   # observation layouts (soccer/ai/nets/obs.py): ego with player slot / role-free team / every size with calls
OBS_DESC = {                       # what each layout holds (soccer/ai/nets/obs.py features_*); the Lab's Setup tab shows it
    "team": "Me (position, speed), my 4 teammates nearest first, the 5 opponents nearest first (position and speed each), the ball "
            "(position, speed), kickoff on, goal celebration on. No player ID: sorting by distance keeps a player from knowing a role. 5v5 only.",
    "rank": "The team layout plus, for me and my 4 teammates, the rank in our team by distance to the ball and by depth (no fixed role: "
            "ranks change with the situation). 5v5 only.",
    "slots": "Me; 4 teammate slots nearest first (position, speed, on the pitch, and the teammate's call: none / ball / open / run / cover); "
             "5 opponent slots nearest first (position, speed, on the pitch); the ball; kickoff on, our kickoff, goal celebration. "
             "An empty slot is zeros, so one net plays every size from 1v0 to 5v5.",
    "legacy": "Me, the ball, the 4 teammates and 5 opponents in slot order, the ball and the opponent goal relative to me, and a one-hot "
              "of my slot (the first RL teams). 5v5 only.",
}
# the blocks of each layout, in order (soccer/ai/nets/obs.py features_*; tests/test_lab.py checks them against the real features):
# (block, count, numbers each, contents). "pos, speed" = 4 numbers: x, y, vx, vy
OBS_LAYOUT = {
    "slots": [("me", 1, 4, "position, speed"),
              ("teammates", 4, 10, "nearest first: position, speed, on the pitch (1), its call as 5 one-hot (none / ball / open / run / cover)"),
              ("opponents", 5, 5, "nearest first: position, speed, on the pitch (1)"),
              ("ball", 1, 4, "position, speed"),
              ("flags", 1, 3, "kickoff on, our kickoff, goal celebration (0 / 1 each)")],
    "team": [("me", 1, 4, "position, speed"),
             ("teammates", 4, 4, "nearest first: position, speed"),
             ("opponents", 5, 4, "nearest first: position, speed"),
             ("ball", 1, 4, "position, speed"),
             ("flags", 1, 2, "kickoff on, goal celebration (0 / 1 each)")],
    "rank": [("me", 1, 4, "position, speed"),
             ("teammates", 4, 4, "nearest first: position, speed"),
             ("opponents", 5, 4, "nearest first: position, speed"),
             ("ball", 1, 4, "position, speed"),
             ("flags", 1, 2, "kickoff on, goal celebration (0 / 1 each)"),
             ("ranks", 5, 2, "me, then the teammates nearest first: rank in our team by distance to the ball and by depth (÷ size − 1)")],
    "legacy": [("me", 1, 4, "position, speed"),
               ("ball", 1, 4, "position, speed"),
               ("teammates", 4, 4, "in slot order: position, speed"),
               ("opponents", 5, 4, "in slot order: position, speed"),
               ("ball from me", 1, 3, "dx, dy, distance (÷ 40, clipped at ±6: the kick range is learnable)"),
               ("goal from me", 1, 2, "dx, dy to the opponent goal (÷ 400)"),
               ("my slot", 1, 5, "one-hot of the player's slot 1–5")],
}
OBS_SCALE = "Mirrored so the team always attacks to the right (+x); positions ÷ the pitch half-size, speeds ÷ 5."


def obs_name(name):
    """A valid --obs: a named layout (OBS_DIMS) or a block layout ("me+ball+goals", soccer/ai/nets/obs.py BLOCKS) in its
    canonical order. Raises argparse.ArgumentTypeError otherwise."""
    if name in OBS_DIMS:
        return name
    b = parse_blocks(name)
    if not b:
        raise argparse.ArgumentTypeError("observation %r: one of %s, or blocks joined by + (%s)" % (
            name, ", ".join(OBS_DIMS), ", ".join(BLOCKS)))
    return blocks_name(b)


def obs_dim_of(name):
    return OBS_DIMS[name] if name in OBS_DIMS else blocks_width(parse_blocks(name))


def obs_desc(name):
    """What a layout holds (OBS_DESC; a block layout: its blocks)."""
    if name in OBS_DESC:
        return OBS_DESC[name]
    b = parse_blocks(name)
    return "Blocks: " + "; ".join("%s (%d): %s" % (x, BLOCKS[x][0], BLOCKS[x][2]) for x in b) + \
        (". Plays every team size." if b else "") if b else ""


def obs_layout(name):
    """The blocks of a layout for the Lab's Setup tab (OBS_LAYOUT; a block layout: one row per block)."""
    if name in OBS_LAYOUT:
        return OBS_LAYOUT[name]
    b = parse_blocks(name) or ()
    return [(x, 1, BLOCKS[x][0], BLOCKS[x][2]) for x in b]


def act_name(name):
    if not name:
        return ""
    try:
        return parse_act(name).name
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e))


def parser():
    ap = argparse.ArgumentParser(description="Self-play PPO training of the net teams (rl/selfplay.py), at any team size.")
    ap.add_argument("--updates", type=int, default=1500, help="final update number (absolute: with --start_update 200 and --updates 3000 it trains updates 201..3000)")
    ap.add_argument("--obs", type=obs_name, default="team", help="observation layout: team = 46 numbers, no player ID (default, 5v5); slots = 76 numbers, every size, with the teammates' calls; legacy = 54 numbers with the slot (the first RL teams); or blocks joined by + (%s: soccer/ai/nets/obs.py BLOCKS), every size" % ", ".join(BLOCKS))
    ap.add_argument("--act", type=act_name, default="", help="action heads (soccer/ai/nets/heads.py): dirs9+kick, dirs9+kick+call, stick+kick, stick+kick+call (default: dirs9+kick, with +call for --obs slots)")
    ap.add_argument("--size", type=int, default=5, help="players per side (1..5; below 5 needs --obs slots)")
    ap.add_argument("--opp_mode", choices=["rules", "none"], default="rules", help="rules: matches against the rule teams + self-play; none: an empty pitch (first-goal episodes from random starts: the 1v0 stage)")
    ap.add_argument("--start_update", type=int, default=0, help="continue numbering from a restart: the checkpoint --start was saved at this update")
    ap.add_argument("--workers_rule", type=int, default=8, help="worker processes playing against the rule teams")
    ap.add_argument("--workers_self", type=int, default=8, help="worker processes playing self-play (snapshots of itself and --opp_models)")
    ap.add_argument("--envs_per_worker", type=int, default=10, help="matches each worker plays at once")
    ap.add_argument("--rollout", type=int, default=128, help="decisions collected per match before each update (batch = matches x rollout x players)")
    ap.add_argument("--epochs", type=int, default=4, help="passes of PPO over each batch")
    ap.add_argument("--minibatch", type=int, default=8192, help="samples per gradient step")
    ap.add_argument("--lr", type=float, default=1e-4, help="learning rate of Adam (after a short warm-up)")
    ap.add_argument("--gamma", type=float, default=0.997, help="discount per decision (0.997: a reward 10 s ahead still counts about 40%%)")
    ap.add_argument("--lam", type=float, default=0.95, help="GAE lambda: bias / variance trade-off of the advantages")
    ap.add_argument("--bootstrap_end", type=int, default=1, help="1 (default since 2026-12-05): an episode cut off by the final whistle or the step cap is valued on (reward + gamma * V of its last state): the net sees no clock, so for it the match does not end there; 0: a terminal state (runs before 2026-12-05). Off for the final whistle when --w_win / --w_draw pay a result")
    ap.add_argument("--clip_split", type=int, default=0, help="1: clip the actor's and the critic's gradients separately (each to 0.5), so large value errors do not shrink the policy step; 0: one clip over both (as before)")
    ap.add_argument("--adv_shuffle", type=int, default=0, help="diagnostic only (2026-12-09): 1 = randomly permute the normalised advantages across the samples of each update, so the policy step carries no signal (a no-signal control for the free 5v5 net); 0 = off")
    ap.add_argument("--ent", type=float, default=0.003, help="entropy bonus: keeps the moves random enough to explore")
    ap.add_argument("--ent_call", type=float, default=None, help="entropy bonus of the call head alone (default: --ent); 0 lets the calls settle on what helps instead of staying random")
    ap.add_argument("--seed", type=int, default=7, help="random seed of the training (matches, sampling, net init)")
    ap.add_argument("--start", default=os.path.join(OUT, "rl_agent_after_s9_all.pt"), help="checkpoint (.pt) to continue from; \"scratch\" = a fresh net")
    ap.add_argument("--baseline", default="", help="frozen benchmark opponent (.pt); default = --start")
    ap.add_argument("--w_pass_prog", type=float, default=0.3, help="reward per progressive pass (a completed pass that gains at least a fifth of the half-length towards the opponent goal)")
    ap.add_argument("--w_pass_ok", type=float, default=0.05, help="reward per completed pass that is not progressive (cooperation: capped by --coop_cap)")
    ap.add_argument("--w_pass_fail", type=float, default=0.08, help="penalty per failed pass")
    ap.add_argument("--pass_individual", type=int, default=0, help="1: pass rewards go to the passer / receiver, not the whole team")
    ap.add_argument("--w_recv", type=float, default=0.0, help="reward for receiving a pass (cooperation: capped by --coop_cap)")
    ap.add_argument("--w_open", type=float, default=0.0, help="reward per decision for a teammate of the ball carrier who is open for a pass (120-450 px away, no opponent in the lane)")
    ap.add_argument("--w_call_pass", type=float, default=0.0, help="reward to passer and receiver of a completed pass whose receiver was calling for it when the pass was kicked, and truthfully: `open` and unmarked (no opponent within 90 px), or `run` and moving towards the opponent goal (cooperation: capped by --coop_cap; slots observation)")
    ap.add_argument("--w_key_pass", type=float, default=0.0, help="reward per key pass: a pass the receiver shoots from (cooperation: capped by --coop_cap)")
    ap.add_argument("--w_xa", type=float, default=0.0, help="reward per expected assist: the xG of the shot a pass led to (cooperation: capped by --coop_cap)")
    ap.add_argument("--w_space", type=float, default=0.006, help="penalty per decision for crowding a teammate (closer than --space_radius px) while our team has the ball")
    ap.add_argument("--space_radius", type=float, default=140.0)
    ap.add_argument("--w_space_off", type=float, default=0.0, help="penalty per decision for a player further than --space_off_ball px from the ball with a teammate closer than --space_radius px, while our team does not have the ball (user, 2026-12-06: far from the ball and next to a teammate covers nothing; the nets did it 60%% of their off-ball time, rule players 34%%); same shape as --w_space")
    ap.add_argument("--space_off_ball", type=float, default=300.0, help="--w_space_off counts only players further than this from the ball (px): near the ball, two players may press together")
    ap.add_argument("--space_always", type=float, default=0.0, help="1 = --w_space counts in both phases, not only while our team has the ball; with --space_ball 0 only our player nearest the ball is left out (user, 2026-12-10: the no-call nets swarm the ball and push it into corners); but 1 counts only pairs of learners and leaves the nearest one out as a partner too (no pair at all in 2v2). 2 = both phases, every teammate on the pitch is a partner (pickup rule players, the player on the ball), only our player nearest the ball does not pay (which pays a player to race to the ball). 3 = the same with no exemption: every player pays for every teammate within --space_radius")
    ap.add_argument("--space_ball", type=float, default=70.0, help="--w_space leaves out players this close to the ball (px); 0 = only our ball carrier is left out, so a clump around the ball counts too")
    ap.add_argument("--w_kick", type=float, default=0.01, help="penalty per decision for pressing kick out of reach of the ball (kick discipline)")
    ap.add_argument("--random_start", type=float, default=0.0, help="fraction of episodes that start from a fully random layout instead of a kickoff")
    ap.add_argument("--varied_kickoffs", type=int, default=0, help="1: at every kickoff each team draws one of the size's formations (data/formations.json \"variants\") and its players swap spots, as in the Game")
    ap.add_argument("--coop_cap", type=float, default=0.0, help="max cooperation reward per episode (anti reward-farming)")
    ap.add_argument("--w_jitter", type=float, default=0.0, help="penalty per sharp change of direction (twitching)")
    ap.add_argument("--w_keeper", type=float, default=0.0, help="penalty for the keeper-line player when further than --keeper_free px from its own goal")
    ap.add_argument("--shaping", type=float, default=1.0, help="weight of the ball shaping (ball towards the goal, teammate towards the ball); 0 = off")
    ap.add_argument("--w_space_d", type=float, default=0.0, help="reward per decision for the change in distance to the nearest teammate (any kind on the pitch), capped at --space_radius, as a share of it: immediate credit for moving apart (2026-12-11: the spacing penalty alone was never learned in teams of 2+)")
    ap.add_argument("--w_space_act", type=float, default=0.0, help="per decision, for a player other than our one nearest the ball with a teammate within --space_radius: - for moving towards that teammate (the negative part of the cosine, times 1 - d / radius): credit on the action itself")
    ap.add_argument("--w_goal_for", type=float, default=1.0, help="scale of a goal scored (10 x w_goal x this)")
    ap.add_argument("--w_goal_against", type=float, default=1.0, help="scale of a goal conceded (10 x w_goal x this)")
    ap.add_argument("--goal_for_end", type=float, default=-1.0, help="the goal fade (user, 2026-12-15: goals drown the rest): --w_goal_for goes linearly to this between --goal_fade_from and --goal_fade_to; < 0: no fade")
    ap.add_argument("--goal_fade_from", type=int, default=200, help="the goal fade starts after this update")
    ap.add_argument("--goal_fade_to", type=int, default=700, help="... and ends at this one")
    ap.add_argument("--events", choices=["engine", "live"], default="engine", help="what the pass terms read: the engine's counters (any touch of a teammate after a kick is a pass) or the real events of the match metrics (soccer/metrics/live.py), which also pay --w_assist, --w_intercept, --w_save, --w_clear")
    ap.add_argument("--w_assist", type=float, default=0.0, help="--events live: the passer, for a goal after his pass")
    ap.add_argument("--w_intercept", type=float, default=0.0, help="--events live: the ball won from an opponent who had it, and kept")
    ap.add_argument("--w_save", type=float, default=0.0, help="--events live: a save the opponents do not get back, once per spell of theirs on the ball")
    ap.add_argument("--w_clear", type=float, default=0.0, help="--events live: a clearance the opponents do not get back within 1 s")
    ap.add_argument("--event_cap", type=float, default=8.0, help="--events live: the most these events pay one player in a match (0: no cap)")
    ap.add_argument("--lineup", default="", help="train one seat of a fixed side: a player id, best:<run> or a game model .json per seat, LEARN for the learner's, e.g. LEARN,yaw_boateng,yaw_boateng (seat 0: the spot at the goal)")
    ap.add_argument("--opp_squads", default="", help="players (ids, best:<run>, .json) whose copies are the opponents in --opp_squad_p of the rule-group matches")
    ap.add_argument("--opp_squad_p", type=float, default=0.0, help="share of the rule-group matches against a side of copies of one of --opp_squads")
    ap.add_argument("--zone", choices=["", "keeper", "back", "outlet"], default="", help="where the learner belongs (rl/env.py zone): keeper = near our goal, back = behind the ball as the last defender, outlet = the same, but ahead of the ball once we have held it for a second")
    ap.add_argument("--w_zone", type=float, default=0.0, help="per decision: cost of every 200 px outside --zone (at most 4 x)")
    ap.add_argument("--zone_r", type=float, default=250.0, help="--zone keeper: px from the middle of our goal")
    ap.add_argument("--w_goal", type=float, default=1.0, help="scale of the goal reward in matches (10 per goal for, -10 against); 0 for a diagnostic run that learns only from the other terms")
    ap.add_argument("--w_back", type=float, default=0.0, help="reward per decision for staying back as cover while our team has the ball: of our players other than the one nearest the ball, the rearmost, if it is --back_min to --back_max px behind the ball (needs 3+ players a side; user, 2026-12-10)")
    ap.add_argument("--back_min", type=float, default=150.0)
    ap.add_argument("--back_max", type=float, default=500.0)
    ap.add_argument("--pitches", default="arena", help="the training matches' pitch (data/pitches); several joined by commas are drawn one per episode, e.g. arena,big (user, 2026-12-12). Estimates and ratings stay on the arena. Pair it with the relative blocks (soccer/ai/nets/obs.py REL_LAYOUT): positions scaled by the pitch differ from pitch to pitch")
    ap.add_argument("--w_corner", type=float, default=0.0, help="penalty per decision while our team put the ball in a corner (last touch ours; --corner_any 1: whoever did), growing with its stay with --corner_ramp")
    ap.add_argument("--corner_zone", type=float, default=150.0, help="--w_corner: the corner zone, this close to both the goal line and the touch line (px)")
    ap.add_argument("--corner_any", type=float, default=0.0, help="1 = --w_corner counts the ball in a corner whoever touched it last (user, 2026-12-12: \"it helps no one\"); 0 = only when our team did")
    ap.add_argument("--corner_ramp", type=float, default=0.0, help="--w_corner grows with the time the ball has stayed in the corner zone in a row: x (1 + seconds / this), at most --corner_cap; 0 = flat")
    ap.add_argument("--corner_cap", type=float, default=4.0, help="the most --corner_ramp multiplies --w_corner by")
    ap.add_argument("--w_chase", type=float, default=0.0, help="the swarm (user, 2026-12-12): per decision, a player within --chase_radius px of the ball moving towards it while k of our players (any kind) are closer to it pays this x the cosine of its move towards the ball x min(k, 3); the nearest never pays (credit on the move, as --w_space_act)")
    ap.add_argument("--chase_radius", type=float, default=350.0, help="--w_chase counts players this close to the ball (px)")
    ap.add_argument("--w_cover", type=float, default=0.0, help="one cover while the opponents have the ball (user, 2026-12-12): of our players other than the one nearest the ball, the goal-side one (--goalside_lane) nearest the cover spot earns this per decision; if none is goal-side, the one nearest the spot earns this x the cosine of its move towards it. The spot: --cover_dist px from the ball on the line to our goal")
    ap.add_argument("--cover_dist", type=float, default=220.0, help="--w_cover: the cover spot's distance from the ball towards our goal (px; never past the goal)")
    ap.add_argument("--w_box", type=float, default=0.0, help="reward per decision for a target in front of goal while our team has the ball wide in the final third (ball beyond a third of the half towards their goal and further than --box_wide px from the middle line): of the players other than the one nearest the ball, the one nearest the penalty spot (120 px from the goal line) earns it, falling to 0 at --box_reach px (user, 2026-12-07: with the ball on the wing nobody waits in the centre for the tap-in; the nets have someone there 2-5%% of that time, average rule players 64%%)")
    ap.add_argument("--box_wide", type=float, default=160.0, help="--w_box counts only while the ball is further than this from the pitch's middle line (px; the arena is 600 high)")
    ap.add_argument("--box_reach", type=float, default=300.0, help="--w_box falls linearly from its full value at the penalty spot to 0 at this distance (px)")
    ap.add_argument("--w_wall", type=float, default=0.0, help="penalty per decision for a player pressed against the outer wall for 2+ decisions in a row")
    ap.add_argument("--w_far", type=float, default=0.0, help="penalty for an outfield player further than --far_radius px from the ball (the arena is 1280 x 600; full penalty at twice the radius)")
    ap.add_argument("--far_radius", type=float, default=600.0)
    ap.add_argument("--w_xg", type=float, default=0.0, help="reward per expected goal (xG) of the player's own shots (shot quality), at most --xg_cap per match")
    ap.add_argument("--xg_cap", type=float, default=6.0)
    ap.add_argument("--w_xga", type=float, default=0.0, help="team penalty per xG of the opponent's shots")
    ap.add_argument("--w_win", type=float, default=0.0, help="team bonus at the end of a won match")
    ap.add_argument("--w_draw", type=float, default=0.0, help="team bonus at the end of a drawn match")
    ap.add_argument("--w_tackle", type=float, default=0.0, help="reward per tackle or interception, at most --def_cap per match")
    ap.add_argument("--def_cap", type=float, default=2.0)
    ap.add_argument("--w_goalside", type=float, default=0.0, help="per decision: outfield player between the ball and its own goal while the opponent has the ball")
    ap.add_argument("--goalside_lane", type=float, default=120.0)
    ap.add_argument("--w_opp_half", type=float, default=0.0, help="team penalty per decision while the opponent has the ball in our half")
    ap.add_argument("--w_compact", type=float, default=0.0, help="team penalty per decision when the outfield players are stretched beyond --compact_len / --compact_wid px")
    ap.add_argument("--compact_len", type=float, default=700.0)
    ap.add_argument("--compact_wid", type=float, default=450.0)
    ap.add_argument("--keeper_free", type=float, default=350.0)
    ap.add_argument("--snapshot_every", type=int, default=40, help="a snapshot of the learner joins the self-play opponent pool every N updates")
    ap.add_argument("--resample_every", type=int, default=20, help="the self-play opponents are drawn again every N updates")
    ap.add_argument("--ckpt_every", type=int, default=100, help="a checkpoint is saved every N updates")
    ap.add_argument("--eval_every", type=int, default=100, help="complete evaluation of the checkpoint every N updates (multiple of --ckpt_every; 0 = never); training is paused meanwhile")
    ap.add_argument("--fast_every", type=int, default=0, help="FAST check (16 short matches + head to head vs --fast_ref) every N updates, training paused; 0 = never")
    ap.add_argument("--fast_rules", type=int, default=1, help="1: the FAST check also plays the fixed matches against the rule bots (logs/sp_eval/<tag>_fast.txt); 0: only the estimated Elo")
    ap.add_argument("--elo_pairs", type=int, default=0, help="with each FAST check (> 0): an estimated Elo in pickups (lab/ladder.py estimate, training paused); 0 = none")
    ap.add_argument("--est_ci", type=float, default=200.0, help="an estimated Elo plays pickups until its 95%% interval is within ± this (Elo; at most 800 matches)")
    ap.add_argument("--fast_ref", default="", help="game-model JSON of the net the run started from (the fast check plays it head to head)")
    ap.add_argument("--learn_threads", type=int, default=2, help="torch threads of the learning step (more would fight the env workers for the CPU)")
    ap.add_argument("--trainer_fg", type=int, default=1, help="macOS, runner in background mode (TrainerQos): 1 = the trainer process leaves it (about 1.5x faster, about 0.7 W more), 0 = it stays (coolest). Env workers and evaluations always keep it. Speed only")
    ap.add_argument("--est_fg", type=int, default=1, help="macOS, runner in background mode: 1 = the estimated Elo (lab/ladder.py estimate --fg 1) leaves it and plays on the performance cores (about 5x faster, warmer for a few minutes), 0 = it stays (coolest). Speed only")
    ap.add_argument("--hidden", type=int, default=128, help="width of the two hidden layers (must match --start)")
    ap.add_argument("--teacher", default="", help="kickstarting: a checkpoint (.pt/.json, e.g. the 54-input jit8) whose moves the learner is pulled towards")
    ap.add_argument("--kl_coef", type=float, default=0.0, help="weight of KL(teacher || learner) in the loss at update 0, decaying linearly")
    ap.add_argument("--kl_decay", type=int, default=300, help="update at which the teacher term reaches 0")
    ap.add_argument("--teacher2", default="", help="a second teacher (e.g. the user's imitation for style next to jit8 for strength), its own weight below")
    ap.add_argument("--kl2_coef", type=float, default=0.0, help="weight of KL(teacher2 || learner) at update 0, decaying linearly")
    ap.add_argument("--kl2_decay", type=int, default=300, help="update at which the teacher2 term reaches 0 (1e9 = constant)")
    ap.add_argument("--human_bc", type=float, default=0.0, help="imitation of the user's recorded play (local/recordings, il/dataset.py) as an extra loss (user, 2026-12-06): this weight times the cross-entropy of the learner's move and kick on a batch of the user's decisions per minibatch, only the rows within --human_bc_ball of the ball (where the user outplays the nets: finishing, take-ons, carries); team / rank observation, 9 directions")
    ap.add_argument("--human_bc_ball", type=float, default=60.0, help="px: only the user's decisions with the controlled player this close to the ball (0: every decision)")
    ap.add_argument("--human_bc_lag", type=int, default=6, help="decisions between the picture and the user's key (il/train.py --lag: 6, about 200 ms, plays best)")
    ap.add_argument("--human_bc_decay", type=int, default=1000000000, help="update at which the --human_bc weight reaches 0, linearly (default: constant)")
    ap.add_argument("--human_bc_batch", type=int, default=256, help="user decisions per minibatch")
    ap.add_argument("--vf_warmup", type=int, default=0, help="critic warm-up: up to this update only the critic learns (the actor is frozen), so a fresh critic (an imitation start) cannot shake the policy with noisy advantages")
    ap.add_argument("--call_coef", type=float, default=0.0, help="call imitation (slots): weight of the cross-entropy between the call outputs and the call the seat's rule player would make (its own public view); it trains only the last layer's call rows on detached features and is added after the gradient clip, so it cannot move the moves or the kick; >0 turns the teacher on")
    ap.add_argument("--critic", choices=["", "full"], default="", help="full: a centralised critic (user, 2026-12-05): the value net reads the full state (every body in line-up order, the ball, clock, score; rl/env.py critic_features, training only) instead of the player's observation; the policy still sees only the public view. A start net's critic is then replaced by a fresh one (use --vf_warmup)")
    ap.add_argument("--puzzle", type=float, default=0.0, help="share of the matches that are a puzzle instead (a random layout of every player and the ball, over at the first goal or after 60 s: short, goal-dense episodes)")
    ap.add_argument("--opp_n", type=int, default=-1, help="opponents on the pitch (the 5v1 .. 5v4 stages): -1 = --size; 0..size-1 = only that many of the rule team play, the first in attacking order (FWD, MID, DEF, GK: 5v1 is a lone forward, 5v4 has no keeper), the rest are removed. No self-play group and no pickups then")
    ap.add_argument("--drill", type=float, default=0.0, help="share of the rule-group episodes (an empty pitch too) that are a drill (user, 2026-12-12): a short episode over at a goal, at the drill's end or after --drill_s, with the match accounting of goals and passes; the kinds in --drill_mix")
    ap.add_argument("--drill_mix", default="shot:0.35,pass:0.45,free:0.2", help="drill kinds and their shares: shot = the ball launched from 250-600 px into our goal mouth, an opponent's shot on target (a stop pays --w_block, a goal -10 x --w_goal; no shaping); pass = our carrier far from goal with the ball, a free teammate near their goal (from 3 players on, half the time the carrier wide and the others spread; a goal after a completed pass pays --w_team_goal more); free = the puzzle layout. A pass drill needs 2 of our players")
    ap.add_argument("--drill_s", type=float, default=7.0, help="a drill's time limit (s; terminal: short enough that a pass beats dribbling the length of the pitch, top speed 144 px/s)")
    ap.add_argument("--w_block", type=float, default=3.0, help="shot drill: reward for a stop (our touch, the engine counts a block, and no goal within 2 s); only in drills")
    ap.add_argument("--w_team_goal", type=float, default=5.0, help="pass drill: team bonus for a goal after a completed pass (an assist), on top of the +10; only in drills")
    ap.add_argument("--est_size", type=int, default=0, help="team size of the estimated Elo (0 = --size); the stages short of NvN (Nv0, 5v1 .. 5v4) are estimated at 5v5, the real game")
    ap.add_argument("--replay", type=float, default=0.0, help="share of the matches restarted from a danger state instead: where everybody was about 3 s before a goal of an earlier match of the same environment (both sides' goals), over at the first goal or after 20 s")
    ap.add_argument("--league", type=int, default=0, help="N > 0: --opp_models also gets this machine's N strongest placed net players of the size (player Elo, rl/opponents.py league_models), picked by PFSP (--pfsp)")
    ap.add_argument("--opp_elo_sigma", type=float, default=0.0, help="rule-team opponents by Elo level: every team of the size from this machine's ratings, weighted exp(-((elo - net's elo) / sigma)^2 / 2) (rl/opponents.py; held-out and user-built teams excluded); 0 = the tier pools of rl/teams_info.json, uniform")
    ap.add_argument("--mix_seats", type=float, default=0.0, help="share of rule-group episodes in which the net plays 1..size-1 random seats of a random team (from the opponent pool) and that team's own players the others; their slots are dropped from the update")
    ap.add_argument("--pickup", type=float, default=0.0, help="share of the rule-group matches that are a pickup, as in the ratings (user, 2026-12-06): both sides drawn one player at a time from this machine's placed players of the size (rule-based and nets) near the net's level (--pickup_sigma), the net playing only --pickup_seats random seats; the other seats play with their own brains and are not learned from")
    ap.add_argument("--pickup_seats", type=int, default=1, help="seats the net plays in a pickup (1: alone among strangers)")
    ap.add_argument("--pickup_sigma", type=float, default=150.0, help="pickup players are weighted exp(-((elo - level) / sigma)^2 / 2) (none beyond 2.5 sigma, at least the 24 nearest); the level is the start net's player Elo, then the mean of the run's last two estimated Elos (rl/opponents.py)")
    ap.add_argument("--move_teacher", default="", help="off-ball move imitation (user, 2026-12-13: a cooperative agent): a rule-based player id (data/players, e.g. yaw_boateng); every learner seat gets its own brain of it, asked every decision from the seat's own team view, and the net's move head is pulled towards its move (cross-entropy, --move_coef) whenever the seat is not one of the --move_free players of our team nearest the ball. The kick and the play on the ball stay the net's own. 9-direction heads only")
    ap.add_argument("--move_coef", type=float, default=0.0, help="weight of the off-ball move imitation at update 0, fading linearly to --move_floor by --move_decay")
    ap.add_argument("--move_decay", type=int, default=1000, help="update at which the --move_coef weight reaches --move_floor")
    ap.add_argument("--move_floor", type=float, default=0.0, help="the off-ball move imitation weight after --move_decay (0: none)")
    ap.add_argument("--move_sgd", type=float, default=0.0, help="soft copy (user, 2026-12-14): the move imitation as its own plain gradient step of this size (its gradient clipped to norm 1, times the --move_coef weight), after the PPO step and outside Adam: Adam's per-weight normalisation turns any small steady pull into a full step, which is how every move label so far broke the net. 0: the old way, inside Adam")
    ap.add_argument("--move_cap", type=float, default=0.0, help="soft copy: a row's imitation weight is min(1, cap / its cross-entropy), so the rows where the net is sure of another move (47-60 nats at the start) are pulled gently; 0: off")
    ap.add_argument("--move_anchor", type=float, default=0.0, help="soft copy: weight of KL(start net || net) on the rows with no move target (the net's play on the ball), in the PPO loss: the off-ball copy may not blur the on-ball moves and kick (the soft copy alone did: 2026-12-14 smoke, move entropy 0.14 -> 1.3, points vs rules 3.0 -> 0.6-1.7 by u150); the start net is the frozen benchmark (--baseline if given)")
    ap.add_argument("--move_last", type=int, default=0, help="soft copy: 1 = only the actor's last layer learns the move imitation, on features detached from the trunk (as the call imitation), so it cannot reshape what the net sees on the ball")
    ap.add_argument("--cover_min", type=float, default=0.0, help="w_cover: a goal-side player counts as the cover only this many px or more from the ball (0 = anywhere in the lane; at 0 the nets farmed it by standing behind the ball, 2026-12-13)")
    ap.add_argument("--w_follow", type=float, default=0.0, help="with --move_teacher: per decision, a learner with a teacher target earns this x the cosine between its move and the teacher's (this when both stand): the teacher's advice as a team-play reward (on the --coop_adv channel when it is on), not a label")
    ap.add_argument("--move_free", default="1,2", help="A,D: the players of our team nearest the ball that have no move target (they play their own game): A while we have the ball, D otherwise (two may press)")
    ap.add_argument("--scaffold", type=float, default=0.0, help="training wheels (user, 2026-12-14): the share of learner seats whose off-ball moves are --move_teacher's, executed in place of the net's; the net learns only from the rows it moved (the value from all), so it learns to use spread teammates without being pulled by a label. Our --scaffold_free players nearest the ball are always the net's")
    ap.add_argument("--scaffold_hold", type=int, default=0, help="--scaffold until this update, then linear to 0 at --scaffold_end (the hand-back)")
    ap.add_argument("--scaffold_end", type=int, default=0, help="the update at which the scaffold's share reaches 0 (0 = it never falls)")
    ap.add_argument("--scaffold_free", default="1,1", help="A,D: our players nearest the ball the scaffold never moves (A while we have the ball, D otherwise)")
    ap.add_argument("--coop_adv", type=float, default=0.0, help="> 0: the team-play terms (spacing, chase, cover, open, back, box, corner) get their own value head and advantage (short horizon --coop_gamma), each advantage normalised on its own, then main + this x team-play, normalised again: the goals no longer drown a move's team-play credit (the notebook, 2026-12-11). 0: one reward as before")
    ap.add_argument("--coop_gamma", type=float, default=0.9, help="--coop_adv: the discount of the team-play channel (0.9: about 10 decisions, a third of a second)")
    ap.add_argument("--chase_free", type=float, default=1.0, help="--w_chase charges a move towards the ball only when this many of our players or more are closer (1: only the nearest is free; 2: one or two may go)")
    ap.add_argument("--w_assist_goal", type=float, default=0.0, help="team bonus for a goal of ours after a completed pass (the engine's assist), in matches (the pass drill has --w_team_goal)")
    ap.add_argument("--call_decay", type=int, default=0, help="update at which the call imitation weight reaches 0 (0 = constant)")
    ap.add_argument("--opp_models", default="", help="comma-separated strong opponents for the self-play group (.pt or game-model .json, 46 or 54 inputs)")
    ap.add_argument("--pfsp", type=float, default=0.5, help="share of the self-play slots 1-3 given to --opp_models, each picked more often the more it wins (PFSP)")
    ap.add_argument("--eval_games", type=int, default=1, help="league games per team and side (1 = 32 matches)")
    ap.add_argument("--eval_duration", type=float, default=90.0, help="seconds per evaluation match")
    ap.add_argument("--eval_h2h_games", type=int, default=8, help="head-to-head games per side against each reference net")
    ap.add_argument("--log_every", type=int, default=5)
    ap.add_argument("--tag", default="sp")
    return ap
