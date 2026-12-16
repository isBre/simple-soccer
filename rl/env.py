"""One RL episode source on top of the match core (soccer.core.match, built by soccer.game): the learner controls players of team 0 with ONE shared
policy (one observation per player, soccer/ai/nets/obs.py). With `with_keeper` the goalkeeper slot is a normal learner player
too: no rule-based keeper, no fixed formation. The rule-based players (opponents, a kept keeper) are played by the match AI.
tests/test_env.py guards it against stored runs.

Config (configure()):
  n_active     number of learner-controlled players (1..5); the rest of team 0 is removed ("ghosts")
  with_keeper  true -> the keeper slot (slot 0) is one of the controlled players
  opp          "none"    empty goal: team 1 removed from the physics
               "keeper"  only team 1's rule-based keeper stays (outfield removed)
               "a,b,c"   a full rule-based team 1, drawn per episode from this pool of team ids
  match_mode   false -> first-goal episodes from random starts (curriculum stages)
               true  -> a real match: kickoffs, both teams complete, ends at the final whistle
  duration     match length in seconds (match_mode)
  selfplay     probability that team 1 is driven by `opp_net` (all 5 players incl. keeper) instead of rules
  own_team     id of the learner's team (only matters for a rule-based keeper / lineup)
  varied_kickoffs  true -> every kickoff each team draws one of the size's formations and its players swap spots (soccer/core/
               match.py MatchSetup.variants); a rule-based keeper (own_keeper without with_keeper, opp "keeper") stays on the
               deepest spot; the line-based terms (w_keeper, w_far, w_goalside, compactness) follow whoever is on the GK spot now
  obs          the observation of every agent: one layout ("legacy", "team", "rank", "slots", a block name like "me+ball+goals",
               soccer/ai/nets/obs.py) or several joined by "|" (each agent's numbers are the layouts one after the other: the
               learner's first, then those of a teacher or an opponent that reads another one); "both" = "team|legacy",
               "both_rank" = "rank|legacy"
  act          the learner's action heads (soccer/ai/nets/heads.py): "dirs9+kick" (default; "+call" with the slots
               observation) or "stick+kick(+call)"; it sets what step() reads per agent (ActSpec.wire numbers)
  puzzle       share of match-mode episodes that are a puzzle (every player and the ball at random places,
               Match.puzzle_layout), over at the first goal (either side, +-10 as always) or after puzzle_s seconds (a cut-off)
  replay       share of match-mode episodes restarted from a "danger" state: where the bodies and the ball were about 3 s before a
               goal of an earlier match of this environment (both sides' goals; up to REPLAY_KEEP states), over at the first goal or
               after replay_s seconds. Episodes of both kinds end with outcome OUT_GOAL / OUT_CONCEDED / OUT_TIMEOUT
  pickup       share of rule-group match-mode episodes that are a pickup instead (rl/selfplay.py --pickup): both sides are drawn
               one player at a time from `pickup_pool` (player ids with weights: this machine's placed players near the net's
               level, rl/opponents.py), and the net drives only `pickup_seats` random seats of side 0; every other seat plays
               with its own brain (rule-based or net) and is dropped from the update (learner_col), as in the ratings' pickups
  critic       true: CRITIC_DIM more numbers per agent after the layouts and the extra columns, the full state for a centralised
               critic (rl/selfplay.py --critic full; training only: never a net's input, docs/public_view.md)
  opp_n        -1 (default): team 1 plays with `size` players. 0..size-1: only opp_n of a rule team 1 stay on the pitch, the rest
               are ghosts, kept in attacking order FWD, MID, DEF, GK (5v1: a lone forward; 5v4: no keeper); ties drawn at random
  drill        share of the rule-group episodes (either mode, an empty pitch too) that are a drill: a short episode, over at a goal,
               at the drill's own end or after drill_s seconds (terminal: the cut-off is part of the drill), outcome OUT_DRILL. A
               drill always uses the match-mode goal accounting (w_goal, the pass terms). drill_mix: the kinds and their shares
                 shot  the ball is launched from 250-600 px into our goal mouth, registered as an opponent's shot on target (the
                       engine counts our stop as a block); one of ours within reach of its line, the others in our half. -10 x w_goal, w_block for
                       a stop (our touch and no goal within 2 s, the engine's block counter); no shaping. Over 2 s after our first
                       touch
                 pass  our carrier with the ball far from goal, a free teammate near their goal (from 3 players on, half the
                       layouts: the carrier wide, the others spread); + w_team_goal for a goal after a completed pass (an assist)
                 free  the puzzle layout (Match.puzzle_layout)
               drill_stats counts each kind's episodes and outcomes (rl/client.py "T", the terms log)
  move_teacher a player id of a rule-based player (data/players): every learner seat gets its own brain of it, asked every decision
               from the seat's own team view (the public view only), and one more column after the layouts (and the teacher's
               call) holds its move as an index of DIRS in the agent's own frame, the off-ball move imitation target of
               rl/selfplay.py --move_coef (user, 2026-12-13: a cooperative agent); -1 (no target) for the move_free players of
               our team nearest the ball ("A,D": A while we have the ball, D otherwise: they play their own game) and outside play
  w_follow     with move_teacher: per decision, a learner with a teacher target earns w_follow x the cosine between its move and
               the teacher's (w_follow when both stand still): the teacher's advice as a team-play reward, not a label
  coop_split   true: coop_free marks the learners off the ball at each observation (all but our player nearest it, while
               playing), and coop_last holds each learner's team-play terms of the last step (spacing, chase, cover, open, back, box,
               corner) as their own reward channel (rl/selfplay.py --coop_adv; the individual rewards still include them)
  scaffold     with move_teacher: the share of learner seats (drawn per episode, not in pickups) whose off-ball moves are the
               teacher's, executed in place of the net's (user, 2026-12-14: training wheels; a spread side holds against the
               swarm untrained, but its net never learned to pass to spread teammates). The scaffold_free players of our team
               nearest the ball ("A,D" as move_free) are always the net's. set_scaffold(p) changes the share from the next
               episode (rl/client.py "K", the hand-back)
  scaffold_col true: one more last column, 1.0 where this row's move will be the scaffold's (rl/selfplay.py learns no policy
               from those rows, only the value)
  events       "engine" (default): the pass terms read the engine's counters, where any touch of a teammate after a kick is a pass
               (3 swarming copies: 10.4 "key passes" a match, 0.5 real ones, 2026-12-15). "live": the real events of the match
               metrics (soccer/metrics/live.py), each paid to the player who did it: w_pass_ok / w_pass_prog / w_pass_fail /
               w_recv / w_key_pass / w_xa as before, and w_assist, w_intercept (won and kept), w_save, w_clear. What they pay a
               player in a match is capped at event_cap (coop_cap is not used)
  w_goal_for, w_goal_against   scales of a goal scored / conceded (10 x w_goal each); set_goal_for changes the first while training
               (rl/client.py "G", the goal fade of rl/selfplay.py --goal_for_end)
  lineup       one fixed side for team 0, a player id (or a net's game model .json) per seat with LEARN for the learner's:
               "LEARN,yaw_boateng,yaw_boateng" trains a keeper (seat 0 is the spot at the goal). The others play with their own
               brains and are dropped from the update (learner_col). No self-play group, no pickups
  opp_squads   with opp_squad_p: that share of the matches is against a side of copies of one of these players (the swarm nets)
  zone         where the learner belongs, w_zone per decision per 200 px outside it (at most 4 x, so far away still has a slope): "keeper" =
               within zone_r px of our goal; "back" = not ahead of the ball, at most 450 px from it, and at least 150 px behind it
               while it is in their half (no minimum in our half, and no exemption for being nearest the ball: that paid a race
               to it before); "outlet" = "back" while they have the ball, and while we have it 100+ px ahead of it, 150-450 px
               from it (less far ahead near their goal line): somebody to pass to. Who has the ball: the side of the last touch,
               once it has held for POSS_HOLD decisions (a scrum flips the last touch several times a second)"""
import math

from soccer.ai.nets.heads import parse_act, to_disk
from soccer.ai.nets.obs import (LEGACY_OBS, RANK_OBS, SLOTS_OBS, TEAM_OBS, _Frame, features_blocks, features_many, features_slots,
                                layout_dim, parse_blocks)
from soccer.core import rating
from soccer.core.act import Act
from soccer.core.public import DIRS, ENDED, INTENTS, PLAYING, TICK
from soccer.core.rng import RandomNumberGenerator
from soccer.core.vec import normalized
from soccer.core.view import View
from soccer.game.data import database
from soccer.game import MatchConfig, new_match

TRUNC_NONE, TRUNC_WHISTLE, TRUNC_CAP = 0, 1, 2   # how an episode ended (RLEnv.truncated): a goal (or still running), the final whistle,
                                                # the max_steps cap. The net sees no clock, so for it the last two are a cut-off,
                                                # not an end (rl/selfplay.py --bootstrap_end)
REPEAT = 2                 # sim ticks per decision (same as the match's AI_PERIOD)
DECISIONS_PER_S = 30       # 60 ticks per second / REPEAT
REPLAY_KEEP = 200          # danger states kept per environment (a new one replaces a random one when full)
RING_EVERY = 15            # decisions between two recorded frames (0.5 s); the ring holds the last RING_LEN (4 s)
RING_LEN = 8
CRITIC_DIM = 64            # the centralised critic's numbers per agent (critic_features)
OUT_NONE, OUT_GOAL, OUT_OWN, OUT_TIMEOUT, OUT_CONCEDED, OUT_WIN, OUT_DRAW, OUT_LOSS, OUT_DRILL = range(9)
LINE_ORDER = {"FWD": 0, "MID": 1, "DEF": 2, "GK": 3}   # opp_n: who of team 1 stays on the pitch first
DRILL_STOP_S = 2.0         # a shot drill ends this long after our first touch (a stop if no goal by then)
OBS_LEGACY = LEGACY_OBS    # ego observation with the slot one-hot (the first RL teams)
OBS_TEAM = TEAM_OBS        # role-free team observation (features_team)
OBS_RANK = RANK_OBS        # team observation + 10 role-free ranks (features_rank)
OBS_SLOTS = SLOTS_OBS      # every team size, with the teammates' calls (features_slots); its nets also call (3 numbers per action)

DEFAULTS = dict(pitch="arena", size=5, n_active=5, with_keeper=True, opp="none", own_team="owls", max_steps=750, spread=1.0,
                ball_speed=0.0, match_mode=False, duration=90.0, selfplay=0.0, shaping=1.0, opp_external=False,
                w_pass_prog=0.0, w_pass_ok=0.0, w_pass_fail=0.0, w_key_pass=0.0, w_xa=0.0, pass_individual=False, w_recv=0.0,
                w_open=0.0, random_start=0.0, coop_cap=0.0, w_keeper=0.0, keeper_free=350.0, open_min=120.0, open_max=450.0,
                w_space=0.0, space_radius=140.0, space_ball=70.0, space_always=0.0, w_space_off=0.0, space_off_ball=300.0, w_call_pass=0.0, teacher_calls=False, mix_seats=0.0, learner_col=False, mix_pool="", w_kick=0.0, w_jitter=0.0, w_far=0.0, w_wall=0.0, w_corner=0.0, corner_zone=150.0, corner_any=0.0, corner_ramp=0.0, corner_cap=4.0,
                w_chase=0.0, chase_radius=350.0, w_cover=0.0, cover_dist=220.0, cover_min=0.0,
                w_box=0.0, box_wide=160.0, box_reach=300.0, w_back=0.0, back_min=150.0, back_max=500.0, w_goal=1.0, w_space_d=0.0, w_space_act=0.0,
                obs="legacy", w_xg=0.0, xg_cap=6.0, w_xga=0.0, w_win=0.0, w_draw=0.0, w_tackle=0.0, def_cap=2.0, w_goalside=0.0,
                goalside_lane=120.0, w_opp_half=0.0, w_compact=0.0, compact_len=700.0, compact_wid=450.0, far_radius=600.0,
                varied_kickoffs=False, act="", pickup=0.0, pickup_seats=1, puzzle=0.0, puzzle_s=60.0, replay=0.0, replay_s=20.0, critic=False,
                opp_n=-1, drill=0.0, drill_mix="shot:0.35,pass:0.45,free:0.2", drill_s=7.0, w_block=0.0, w_team_goal=0.0,
                move_teacher="", move_free="1,2", w_follow=0.0, chase_free=1.0, w_assist_goal=0.0, coop_split=False,
                scaffold=0.0, scaffold_free="1,1", scaffold_col=False,
                events="engine", w_assist=0.0, w_intercept=0.0, w_save=0.0, w_clear=0.0, event_cap=8.0, w_goal_for=1.0, w_goal_against=1.0,
                lineup="", opp_squads="", opp_squad_p=0.0, zone="", w_zone=0.0, zone_r=250.0)
LANE_CLEAR = 45.0
KICK_REACH = 40.0
POSS_HOLD = 15                   # decisions (0.5 s) the other side must have the last touch before the ball counts as theirs (zone "outlet")


def _seg_dist(p, a, b):
    ab = b - a
    l2 = ab.real * ab.real + ab.imag * ab.imag
    if l2 < 0.0001:
        return abs(p - a)
    t = ((p - a).real * ab.real + (p - a).imag * ab.imag) / l2
    t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
    return abs(p - (a + ab * t))


def dir_index(d, still=0.3):
    """The DIRS index (0 = stand) of a move d in the agent's own frame: nearest direction by angle, 0 if |d| < still."""
    l = abs(d)
    if l < still:
        return 0
    best, bi = -2.0, 0
    for i in range(1, 9):
        u = DIRS[i] / abs(DIRS[i])
        c = (u.real * d.real + u.imag * d.imag) / l
        if c > best:
            best, bi = c, i
    return bi


class RLEnv:
    def __init__(self):
        for k, v in DEFAULTS.items():
            setattr(self, k, v)
        self.opp_pool = []
        self.own_keeper = True
        self.opp_net = None              # net spec of the self-play opponent ({"model": path} or {"dict": game model}), None = none
        self.external_actions = False
        self.rng = RandomNumberGenerator()
        self.sim = None
        self.net_uids = set()        # the agents the net drives this episode (all of them unless mixed seats)
        self.teachers = {}           # learner uid -> its seat's rule brain (teacher_calls: the call imitation target)
        self.move_teachers = {}      # learner uid -> a brain of move_teacher (the off-ball move imitation target)
        self.teacher_dirs = {}       # learner uid -> the teacher's move now (world frame), for the learners with a target (w_follow)
        self.teacher_acts = {}       # learner uid -> the teacher's whole Act now (scaffold)
        self.scaff_seats = set()     # scaffold: the learner seats whose off-ball moves are the teacher's this episode
        self.scaff_now = set()       # scaffold: the learners whose move at the last observation is the teacher's
        self.coop_last = []          # coop_split: each learner's team-play terms of the last step
        self.coop_free = []          # coop_split: 1 for each learner off the ball at the last observation (not our player nearest it)
        self.prev_assists = 0        # w_assist_goal: our team's assists so far this episode
        self.agents = []
        self.opp_agents = []
        self.steps = 0
        self.truncated = TRUNC_NONE
        self.ep_return = 0.0
        self.prev_pot = 0.0
        self.prev_scores = [0, 0]
        self.prev_playing = True
        self.episode_id = 0
        self.used_selfplay = False
        self.coop_used = self.xg_used = self.def_used = 0.0
        self.kick_key, self.kick_calls = None, {}   # the last pass kick (passer uid, tick) and its teammates' calls then (w_call_pass)
        self.prev_ps, self.prev_def, self.prev_dir, self.wall_streak = {}, {}, {}, {}
        self.poss, self.poss_n = None, 0     # the zone "outlet": who has the ball (True us), decisions the last touch has said otherwise
        self.corner_dwell = 0        # decisions in a row the ball has been in a corner zone (w_corner with corner_ramp)
        self.prev_pass = [0, 0, 0, 0, 0.0]
        self.prev_opp_xg = 0.0
        self.term_sums = {}
        self.term_steps = 0
        self.short = None            # "puzzle" / "replay": a short episode, over at the first goal (puzzle, replay)
        self.short_steps = 0
        self.ring = []               # the last few frames of this match (replay): (step, frame)
        self.replay_buf = []         # danger states of earlier matches (replay)
        self.pickup_ids, self.pickup_cum = [], []   # pickup pool: player ids and their cumulative weights (set_pickup)
        self.pickup_ep = False       # this episode is a pickup
        self.pickup_n = self.pickup_pts = 0   # finished pickup matches and the learner side's points in them (rl/client.py "T")
        self.drill_kind = None       # this episode's drill ("shot" / "pass" / "free"), None: not a drill
        self.drill_touch = None      # shot drill: the decision of our first touch
        self.live = None             # events "live": the match's real events (soccer/metrics/live.py)
        self.ev_used = {}            # ... what they have paid each player this match (event_cap)
        self.drill_stats = {}        # per kind: started (<kind>_n), ended (_end), goals for / against, stops, scored after a pass, decisions

    # names in the config dict are the attribute names, except "pitch" / "size" / "obs" (kept as is)
    def configure(self, c):
        for k, v in DEFAULTS.items():
            if k in c:
                cur = getattr(self, k)
                setattr(self, k, type(v)(c[k]) if not isinstance(v, bool) else bool(c[k]))
        self.opp = str(c.get("opp", self.opp))
        self.opp_pool = [x for x in self.opp.split(",") if x] if self.opp not in ("none", "keeper") else []
        self.own_keeper = bool(c.get("own_keeper", self.opp != "none"))
        if "pickup_pool" in c:
            self.set_pickup(c["pickup_pool"])
        if "seed" in c:
            self.rng.seed = int(c["seed"])

    def set_scaffold(self, p):
        """The share of learner seats the scaffold drives off the ball, from the next episode (rl/client.py "K")."""
        self.scaffold = float(p)

    def set_goal_for(self, w):
        """The scale of a goal scored, from now on (rl/client.py "G": the goal fade)."""
        self.w_goal_for = float(w)

    def _named(self, pid, db):
        """A player by id, or by the path of a net's game model (.json), e.g. an earlier run's best checkpoint."""
        if pid.endswith(".json") and pid not in db.players:
            from soccer.game.players import PlayerDef
            db.players[pid] = PlayerDef({"id": pid, "name": pid.rsplit("/", 1)[-1][:-5], "kind": "net", "model": pid}, "/")
        return db.players[pid]

    def _side_of(self, tid, ids, db):
        from soccer.game.teams import Team
        for i in ids:
            self._named(i, db)
        t = Team({"id": tid, "name": tid, "lineup": ids})
        t.players = [db.players[i] for i in ids]
        return t

    def set_pickup(self, pool):
        """The pickup pool: [(player id, weight)] (rl/opponents.py pickup_weights); the trainer sends a new one when the net's
        level moves (rl/client.py "P")."""
        db = database()
        pool = [(str(i), float(w)) for i, w in pool if str(i) in db.players and w > 0.0]
        self.pickup_ids, self.pickup_cum, acc = [], [], 0.0
        for i, w in pool:
            acc += w
            self.pickup_ids.append(i)
            self.pickup_cum.append(acc)

    def _draw_players(self, n):
        """n distinct player ids from the pickup pool, each drawn by its weight (the env's own random numbers)."""
        out, tot = [], self.pickup_cum[-1]
        for _ in range(50 * n):
            if len(out) == n:
                break
            x = self.rng.randf() * tot
            lo, hi = 0, len(self.pickup_cum) - 1
            while lo < hi:
                mid = (lo + hi) // 2
                if self.pickup_cum[mid] < x:
                    lo = mid + 1
                else:
                    hi = mid
            pid = self.pickup_ids[lo]
            if pid not in out:
                out.append(pid)
        return out if len(out) == n else None

    def _pickup_team(self, tid, ids, db):
        """An ad-hoc side of drawn players (as elo/play.py builds a pickup side)."""
        from soccer.game.teams import Team
        t = Team({"id": tid, "name": "Pickup", "lineup": ids})
        t.players = [db.players[i] for i in ids]
        return t

    def layouts(self):
        """The layouts of config "obs", in order ("both" = team then legacy, "both_rank" = rank then legacy)."""
        return {"both": ["team", "legacy"], "both_rank": ["rank", "legacy"]}.get(self.obs) or self.obs.split("|")

    def obs_dim(self):
        """Numbers per agent: the layouts' ("legacy" 54 with the slot, "team" 46 role-free, "rank" 56 = team + 10 ranks,
        "slots" 76 every size with the teammates' calls, a block name its blocks' width), then the extra columns."""
        d = sum(layout_dim(x) for x in self.layouts())
        if self.teacher_calls:
            d += 1                                      # + the teacher's call (not an input of the net)
        if self.move_teacher:
            d += 1                                      # + the move teacher's move (not an input of the net)
        if self.learner_col:
            d += 1                                      # + 1 / 0: is this slot driven by the net (mixed seats)
        if self.scaffold_col:
            d += 1                                      # + 1 / 0: this row's move is the scaffold's (scaffold)
        return d + CRITIC_DIM if self.critic else d     # + the full state for a centralised critic

    def act_spec(self):
        """The learner's heads: config "act", else 9 directions and the kick (and the call with the slots observation)."""
        if self.act:
            return parse_act(self.act)
        return parse_act("dirs9+kick+call" if self.layouts()[0] == "slots" else "dirs9+kick")

    def act_width(self):
        """Numbers per agent in an action: the move (an index, or x and y for a stick), kick (and the call)."""
        return self.act_spec().wire

    def n_agents(self):
        """Learner agents first, then (self-play) the opponent team's players."""
        return self.n_active + (self.size if self.opp_external else 0)

    def reset(self):
        self.coop_used = self.xg_used = self.def_used = 0.0
        db = database()
        cfg = MatchConfig()
        pitches = [x for x in self.pitch.split(",") if x]        # "arena,big": a pitch drawn per episode (user, 2026-12-12: a net
        pid = pitches[0] if len(pitches) == 1 else pitches[self.rng.randi() % len(pitches)]   # of relative blocks may play any court)
        self.pitch_now = pid
        cfg.pitch = db.pitches[pid]
        cfg.team_size = self.size
        cfg.duration = self.duration if self.match_mode else 600.0
        cfg.match_seed = self.rng.randi()
        cfg.varied_kickoffs = self.varied_kickoffs
        opp_id = self.own_team
        if self.opp_pool:
            opp_id = self.opp_pool[self.rng.randi() % len(self.opp_pool)]
        own_id, mixed = self.own_team, False
        picked = None                                   # a pickup: both sides drawn player by player (drawn only when it is on)
        if self.pickup > 0.0 and self.pickup_ids and not self.opp_external and self.match_mode and self.rng.randf() < self.pickup:
            picked = self._draw_players(2 * self.size)
        self.pickup_ep = picked is not None
        if self.pickup_ep:
            cfg.teams = [self._pickup_team("pick_a", picked[:self.size], db), self._pickup_team("pick_b", picked[self.size:], db)]
        else:
            if self.mix_seats > 0.0 and not self.opp_external and self.rng.randf() < self.mix_seats:   # mixed seats: the net is
                pool = [x for x in self.mix_pool.split(",") if x] or self.opp_pool or [self.own_team]  # part of a random team
                own_id, mixed = pool[self.rng.randi() % len(pool)], True
            cfg.teams = [db.teams[own_id], db.teams[opp_id]]
            if self.opp_squad_p > 0.0 and self.opp_squads and not self.opp_external and self.rng.randf() < self.opp_squad_p:
                ids = [x for x in self.opp_squads.split(",") if x]
                cfg.teams[1] = self._side_of("opp_squad", [ids[self.rng.randi() % len(ids)]], db)
        seat = -1
        if self.lineup:                                 # one learner seat in a fixed side (any player sits there: its brain is replaced)
            ids = [x.strip() for x in self.lineup.split(",")]
            assert len(ids) == self.size and ids.count("LEARN") == 1, "lineup: one entry per seat, one of them LEARN"
            seat = ids.index("LEARN")
            other = next((x for x in ids if x != "LEARN"), "yaw_boateng")
            cfg.teams[0] = self._side_of("lineup", [other if x == "LEARN" else x for x in ids], db)
        self.used_selfplay = self.opp_net is not None and self.rng.randf() < self.selfplay
        if self.used_selfplay:
            cfg.nets[1] = self.opp_net
        sim = self.sim = new_match(cfg)
        self.episode_id += 1
        self.steps = 0
        self.ep_return = 0.0
        # learner team: controlled players, the rest are ghosts (or the rule-based keeper). "Keeper" here is the player on the
        # formation's goal spot (line "GK", soccer/game/teams.py): a spot of the line-up, there is no keeper role in the match
        self.teachers = {}
        self.move_teachers = {}
        mt_def = db.players[self.move_teacher] if self.move_teacher else None
        self.agents = []
        ghosts = []
        ordered = []
        for p in sim.team_lists[0]:
            if p.line == "GK":
                ordered.insert(0, p)
            else:
                ordered.append(p)
        n_seats = min(self.n_active, len(ordered))
        net_idx = set(range(n_seats))
        k = None
        if self.pickup_ep:                              # a pickup: the net plays pickup_seats random seats, drawn players the others
            k = max(1, min(int(self.pickup_seats), n_seats))
        elif mixed and n_seats > 1:                     # the net plays 1..n-1 random seats, the team's own players the others
            k = 1 + self.rng.randi() % (n_seats - 1)
        if k is not None and k < n_seats:
            idx = list(range(n_seats))
            for j in range(n_seats - 1, 0, -1):         # seeded shuffle (the env's own random numbers)
                q = self.rng.randi() % (j + 1)
                idx[j], idx[q] = idx[q], idx[j]
            net_idx = set(idx[:k])
        if seat >= 0:
            net_idx = {i for i, p in enumerate(ordered) if p.slot == seat}
        self.net_uids = set()
        for p in ordered:
            is_gk = p.line == "GK"
            if len(self.agents) < self.n_active and (self.with_keeper or not is_gk):
                if len(self.agents) in net_idx:
                    if self.teacher_calls and p.brain is not None:
                        self.teachers[p.uid] = p.brain  # call imitation: the seat's rule player, asked what it would call
                    if mt_def is not None:              # the off-ball move teacher: its own brain for this seat
                        from soccer.ai import rules
                        self.move_teachers[p.uid] = rules.make(mt_def, self.rng.randi())
                    sim.seat(p.uid, None)               # a learner: driven by the trainer (act())
                    self.net_uids.add(p.uid)
                self.agents.append(p)                   # (a mixed seat keeps its own brain: an agent slot the trainer drops)
            elif is_gk and self.own_keeper and not self.with_keeper:
                sim.keep_back.add(p.uid)                # stays a rule-based keeper (and at the back with varied kickoffs)
            else:
                ghosts.append(p)
        self.scaff_seats, self.scaff_now = set(), set()
        if self.scaffold > 0.0 and not self.pickup_ep:  # training wheels: these seats move as the teacher off the ball
            assert self.move_teachers, "scaffold needs move_teacher"
            self.scaff_seats = {u for u in sorted(self.move_teachers) if self.rng.randf() < self.scaffold}
        self.opp_agents = []
        if self.opp_external:
            ordered1 = []
            for p in sim.team_lists[1]:
                if p.line == "GK":
                    ordered1.insert(0, p)
                else:
                    ordered1.append(p)
            for p in ordered1:
                self.opp_agents.append(p)
                sim.seat(p.uid, None)
        if self.opp == "none":
            ghosts += list(sim.team_lists[1])
        elif self.opp == "keeper":
            ghosts += [p for p in sim.team_lists[1] if p.line != "GK"]
            sim.keep_back.update(p.uid for p in sim.team_lists[1] if p.line == "GK")
        elif 0 <= self.opp_n < len(sim.team_lists[1]) and not self.opp_external and not self.pickup_ep:
            # fewer opponents (the 5v1 .. 5v4 stages): the first opp_n in attacking order stay (drawn only when it is on)
            order = sorted(sim.team_lists[1], key=lambda p: (LINE_ORDER.get(p.line, 1), self.rng.randf()))
            ghosts += order[self.opp_n:]
        for g in ghosts:
            self._ghost(g)
        self.views = [View(sim, 0), View(sim, 1)]   # what the agents observe: each team's public view, like every player in a match
        self.short, self.ring = None, []
        self.drill_kind, self.drill_touch = None, None
        can_drill = self.drill > 0.0 and not self.opp_external and not self.pickup_ep   # (drawn only when it is on)
        if self.match_mode:
            sim.kickoff_team = self.rng.randi() % 2
            sim._reset_positions()
            # (a share drawn only when it is on: the random numbers of every other config stay as they were)
            if can_drill and self.rng.randf() < self.drill:
                self._start_drill()
            elif self.puzzle > 0.0 and self.rng.randf() < self.puzzle:
                sim.puzzle_layout(self.rng.randi())    # a puzzle (Match.puzzle_layout)
                self.short, self.short_steps = "puzzle", int(self.puzzle_s * DECISIONS_PER_S)
            elif self.replay > 0.0 and self.replay_buf and self.rng.randf() < self.replay:
                self._restore(self.replay_buf[self.rng.randi() % len(self.replay_buf)])
                self.short, self.short_steps = "replay", int(self.replay_s * DECISIONS_PER_S)
            elif self.random_start > 0.0 and self.rng.randf() < self.random_start:
                self._random_layout()
        elif can_drill and self.rng.randf() < self.drill:
            self._start_drill()
        else:
            self._random_start()
        self.prev_pot = self._potential()
        self.prev_scores = [0, 0]
        self.prev_playing = True
        self.prev_pass = self._pass_totals()
        self.prev_ps = {}
        self.kick_key, self.kick_calls = None, {}
        self.prev_dir = {}
        self.prev_mate_d = {}
        self.wall_streak = {}
        self.corner_dwell = 0
        self.prev_def = {}
        self.prev_opp_xg = self._team_xg(1)
        self.prev_assists = sum(p.ps.assists for p in sim.team_lists[0])
        self.coop_last = [0.0] * len(self.agents)
        self.live, self.ev_used = None, {}
        if self.events == "live":
            from soccer.metrics.live import Live
            self.live = Live(sim)
        for a in self.agents:
            self.prev_ps[a.uid] = self._ps_vec(a)
            self.prev_def[a.uid] = self._def_vec(a)

    def _ghost(self, g):
        """Removes a player from the physics and the rule logic but keeps it in team_lists (observations)."""
        self.sim.seat(g.uid, None)
        if g in self.sim.movers:
            self.sim.movers.remove(g)
        if g in self.sim.players:
            self.sim.players.remove(g)
        g.pos = complex(0.0, self.sim.pitch.out_y * 2.5)
        g.vel = 0j

    def _drill_kinds(self):
        """[(kind, share)] of drill_mix this episode can play (a pass drill needs 2 of our players on the pitch)."""
        out = []
        for part in self.drill_mix.split(","):
            if ":" in part:
                k, w = part.split(":", 1)
                k, w = k.strip(), float(w)
                if w > 0.0 and k in ("shot", "pass", "free") and (k != "pass" or len(self.agents) >= 2):
                    out.append((k, w))
        return out or [("free", 1.0)]

    def _start_drill(self):
        """Sets up a drill (drill_mix: shot / pass / free) in place of this episode's start."""
        kinds = self._drill_kinds()
        x, acc = self.rng.randf() * sum(w for _, w in kinds), 0.0
        kind = kinds[-1][0]
        for k, w in kinds:
            acc += w
            if x < acc:
                kind = k
                break
        self.drill_kind, self.drill_touch = kind, None
        self.short, self.short_steps = "drill", int(self.drill_s * DECISIONS_PER_S)
        self.drill_stats[kind + "_n"] = self.drill_stats.get(kind + "_n", 0) + 1
        sim = self.sim
        if kind == "free":
            sim.puzzle_layout(self.rng.randi())        # a puzzle
            return
        sim.kickoff_active = False
        sim.kickoff_taker = None
        sim.state = PLAYING
        sim.last_touch = None
        sim.assist_cand = None
        sim.carry_p = None
        sim.pending_shot_team = -1
        sim.pending_block = None
        for p in sim.players:
            p.vel = 0j
            p.input_dir = 0j
            p.input_kick = False
            p.in_contact = False
        if kind == "shot":
            self._shot_layout()
        else:
            self._pass_layout()
        sim.reset_history()

    def _place(self, p, xa, ya, placed, ad, away=(), gap=45.0):
        """Puts p at a random spot (xa: a range along the attack direction as shares of the half-length, ya: across as shares of
        the half-width) at least `gap` px from every placed spot and `away` [(segment a, b, distance)]; 40 tries."""
        hw, hh, rng = self.sim.pitch.half_w, self.sim.pitch.half_h, self.rng
        pos = 0j
        for _ in range(40):
            pos = complex(ad * hw * rng.randf_range(*xa), hh * rng.randf_range(*ya))
            if all(abs(q - pos) >= gap for q in placed) and all(_seg_dist(pos, a, b) >= d for a, b, d in away):
                break
        p.pos = pos
        placed.append(pos)

    def _shot_layout(self):
        """Shot drill: the ball flies from 250-600 px at our goal mouth, an opponent's shot on target; one of our players starts
        within reach (40-140 px off the shot's line, between the ball and the goal), everybody else in our half off the line."""
        sim, rng = self.sim, self.rng
        pd, ad, ball = sim.pitch, sim.attack_dir(0), sim.ball
        goal = complex(-ad * pd.half_w, 0.0)
        pos = goal
        for _ in range(40):
            d, a = rng.randf_range(250.0, 600.0), rng.randf_range(-1.2, 1.2)
            pos = goal + complex(ad * d * math.cos(a), d * math.sin(a))
            if abs(pos.imag) < pd.half_h * 0.9 and abs(pos.real) < pd.half_w * 0.95:
                break
        tgt = complex(goal.real, rng.randf_range(-1.0, 1.0) * (pd.goal_half - ball.radius - 6.0))
        dist = abs(tgt - pos)
        # the speed of the engine's shots (most leave the foot at 4.5-6.7 px/tick), but at least enough to cross the line at 2.5
        # (the ball loses 0.01 px/tick per px it travels, BALL_DAMPING 0.99): there within ~2 s, inside the engine's block window
        ball.pos, ball.vel = pos, (tgt - pos) / dist * max(rng.randf_range(4.5, 7.0), 0.01 * dist + 2.5)
        placed, lane = [pos], [(pos, tgt, 50.0)]
        ours = [p for p in self.agents if p in sim.players]
        if self.lineup:
            ours = [p for p in ours if p.uid in self.net_uids] or ours      # a line-up: the learner's own drill
        keeper = ours[rng.randi() % len(ours)] if ours else None
        if keeper is not None:                         # one of ours within reach: 40-140 px off the line, between the ball and the goal
            u = (tgt - pos) / dist
            off = rng.randf_range(40.0, 140.0) * (1.0 if rng.randf() < 0.5 else -1.0)
            q = pos + u * dist * rng.randf_range(0.35, 0.85) + u * 1j * off
            keeper.pos = complex(min(max(q.real, -pd.half_w + 20.0), pd.half_w - 20.0), min(max(q.imag, -pd.half_h + 20.0), pd.half_h - 20.0))
            placed.append(keeper.pos)
        for p in sim.players:                          # the others and any opponents on the pitch: in our half, off the shot's line
            if p is not keeper:
                self._place(p, (-0.95, -0.05), (-0.9, 0.9), placed, ad, lane)
        on = [p for p in sim.team_lists[1] if p in sim.players]
        shooter = min(on, key=lambda p: abs(p.pos - pos)) if on else sim.team_lists[1][0]
        xg = rating.shot_xg(pos, goal.real, pd.goal_half)
        tick = sim.tick                                # registered as _classify_kick registers a shot on target
        sim.last_touch, sim.last_touch_tick, sim.last_touch_kicked, sim.last_touch_kind = shooter, tick, True, "shot"
        sim.team_touch_player[1], sim.team_touch_tick[1] = shooter, tick
        sim.kick_pos, sim.kick_dir = pos, normalized(ball.vel)
        sim.last_shot_player, sim.last_shot_xg = shooter, xg
        sim.pending_shot_team, sim.pending_shot_tick, sim.pending_shot_player, sim.pending_shot_xg = 1, tick, shooter, xg
        sim.pending_block = None
        shooter.ps.shots += 1
        shooter.ps.shots_on_target += 1
        shooter.ps.xg += xg

    def _pass_layout(self):
        """Pass drill: our carrier with the ball far from their goal, a free teammate near it; from 3 players on, half the time
        the carrier is wide and the others spread out. Opponents on the pitch stand in their half, away from the free teammate."""
        sim, rng = self.sim, self.rng
        ad, ball = sim.attack_dir(0), sim.ball
        ours = [p for p in self.agents if p in sim.players]
        ci = rng.randi() % len(ours)
        carrier = ours[ci]
        rest = ours[:ci] + ours[ci + 1:]
        mate = rest[rng.randi() % len(rest)]
        others = [p for p in rest if p is not mate]
        wide = len(ours) >= 3 and rng.randf() < 0.5
        placed = []
        if wide:
            side = 1 if rng.randf() < 0.5 else -1
            self._place(carrier, (-0.2, 0.4), (0.6, 0.85) if side > 0 else (-0.85, -0.6), placed, ad)
            self._place(mate, (0.55, 0.8), (-0.3, 0.3), placed, ad, gap=200.0)
        else:
            self._place(carrier, (-0.6, 0.1), (-0.7, 0.7), placed, ad)
            self._place(mate, (0.5, 0.8), (-0.5, 0.5), placed, ad, gap=200.0)
        ball.pos = carrier.pos + complex(ad * (carrier.radius + ball.radius + 2.0), 0.0)
        ball.vel = 0j
        placed.append(ball.pos)
        for p in others:
            self._place(p, (-0.8, 0.8), (-0.9, 0.9), placed, ad, gap=200.0 if wide else 45.0)
        for p in sim.players:
            if p.team == 1:
                if p.line == "GK":
                    p.pos = p.spawn                    # a rule keeper on its line
                    placed.append(p.pos)
                else:
                    self._place(p, (0.0, 0.9), (-0.9, 0.9), placed, ad, [(mate.pos, mate.pos, 150.0)])

    def _random_layout(self):
        """Match-mode variant: every player (both teams, keepers too) and the ball anywhere on the pitch, play starts at once."""
        sim, rng = self.sim, self.rng
        sim.kickoff_active = False
        sim.kickoff_taker = None
        sim.state = PLAYING
        hw, hh = sim.pitch.half_w * 0.92, sim.pitch.half_h * 0.92
        sim.ball.pos = complex(rng.randf_range(-hw, hw), rng.randf_range(-hh, hh))
        a = rng.randf() * math.tau
        sim.ball.vel = complex(math.cos(a), math.sin(a)) * rng.randf_range(0.0, 3.0)
        placed = [sim.ball.pos]
        for p in sim.players:
            pos = 0j
            for _ in range(40):
                pos = complex(rng.randf_range(-hw, hw), rng.randf_range(-hh, hh))
                if all(abs(q - pos) >= 45.0 for q in placed):
                    break
            p.pos = pos
            p.vel = 0j
            placed.append(pos)
        sim.reset_history()                            # the bots must not see the ball still at the centre (and a huge speed)

    def _frame(self):
        """Where every player on the pitch and the ball are and how they move (for a danger replay)."""
        sim = self.sim
        return {"ball": (sim.ball.pos, sim.ball.vel),
                "players": {(p.team, i): (p.pos, p.vel) for t in (0, 1) for i, p in enumerate(sim.team_lists[t]) if p in sim.players}}

    def _restore(self, fr):
        """Puts the bodies and the ball where a recorded frame had them (players by team and line-up index; one the frame does
        not have stays on its kickoff spot); play starts at once."""
        sim = self.sim
        sim.kickoff_active = False
        sim.kickoff_taker = None
        sim.state = PLAYING
        sim.ball.pos, sim.ball.vel = fr["ball"]
        for t in (0, 1):
            for i, p in enumerate(sim.team_lists[t]):
                got = fr["players"].get((t, i))
                if got is not None and p in sim.players:
                    p.pos, p.vel = got
        sim.last_touch = None
        sim.assist_cand = None
        sim.pending_shot_team = -1
        sim.pending_block = None
        sim.reset_history()

    def critic_features(self, a):
        """CRITIC_DIM numbers for agent a, from the match itself (training only, the centralised critic's input; a net never
        sees them): me; both line-ups in line-up order (position, speed, on the pitch; mine first, 5 each, missing ones zeros);
        the ball; time left, overtime; goal difference; kickoff on, ours, celebration. Mirrored so a's team attacks +x."""
        sim = self.sim
        s, pd = sim.attack_dir(a.team), sim.pitch
        on = set(id(p) for p in sim.players)
        out = []
        push = lambda pos, vel: out.extend((pos.real * s / pd.out_x, pos.imag / pd.out_y, vel.real * s / 5.0, vel.imag / 5.0))
        push(a.pos, a.vel)
        for t in (a.team, 1 - a.team):
            lst = sim.team_lists[t][:5]
            for p in lst:
                push(p.pos, p.vel)
                out.append(1.0 if id(p) in on else 0.0)
            out.extend([0.0] * (5 * (5 - len(lst))))
        push(sim.ball.pos, sim.ball.vel)
        out += [min(max(sim.time_left / max(sim.duration, 1.0), 0.0), 1.0), 1.0 if sim.overtime else 0.0,
                min(max(sim.scores[a.team] - sim.scores[1 - a.team], -3), 3) / 3.0,
                1.0 if sim.kickoff_active else 0.0, 1.0 if sim.kickoff_active and sim.kickoff_team == a.team else 0.0,
                1.0 if sim.state == 1 else 0.0]
        return out

    def _random_start(self):
        sim, rng = self.sim, self.rng
        sim.kickoff_active = False
        sim.kickoff_taker = None
        sim.state = PLAYING
        hw, hh = sim.pitch.half_w, sim.pitch.half_h
        bx = rng.randf_range(-hw * 0.6, hw * (0.15 + 0.45 * self.spread))
        if self.spread < 0.2:
            bx = rng.randf_range(0.0, hw * 0.35)
        sim.ball.pos = complex(bx, rng.randf_range(-hh * 0.8, hh * 0.8))
        sp = rng.randf_range(0.0, self.ball_speed)
        a = rng.randf() * math.tau
        sim.ball.vel = complex(math.cos(a), math.sin(a)) * sp
        placed = [sim.ball.pos]
        for p in list(sim.players):
            if p.team == 1 and p.line == "GK":
                p.pos = p.spawn                       # an opposing keeper starts on its line
                p.vel = 0j
                placed.append(p.pos)
                continue
            pos = 0j
            for _ in range(40):
                pos = complex(rng.randf_range(-hw * 0.9, hw * 0.5), rng.randf_range(-hh * 0.9, hh * 0.9))
                if p.team == 1:
                    pos = complex(-pos.real, pos.imag)
                if all(abs(q - pos) >= 45.0 for q in placed):
                    break
            p.pos = pos
            p.vel = 0j
            p.input_dir = 0j
            p.input_kick = False
            p.in_contact = False
            placed.append(pos)
        sim.last_touch = None
        sim.assist_cand = None
        sim.pending_shot_team = -1
        sim.pending_block = None
        sim.reset_history()                            # the public history starts here too

    def _potential(self):
        """Shaping potential: ball close to the opponent goal, nearest agent close to the ball."""
        hw = self.sim.pitch.half_w
        d_goal = abs(self.sim.ball.pos - complex(hw, 0.0))
        near = 1.0e9
        for a in self.agents:
            near = min(near, abs(a.pos - self.sim.ball.pos))
        return self.shaping * (-4.0 * d_goal / hw - 4.0 * min(near, hw) / hw)

    def _pass_totals(self):
        prog = ok = fail = kp = 0
        xa = 0.0
        for p in self.sim.team_lists[0]:
            prog += p.ps.progressive_passes
            ok += p.ps.passes_ok
            fail += p.ps.passes_failed
            kp += p.ps.key_passes
            xa += p.ps.xa
        return [prog, ok, fail, kp, xa]

    @staticmethod
    def _ps_vec(p):
        return [p.ps.passes_ok, p.ps.passes_failed, p.ps.progressive_passes, p.ps.key_passes, p.ps.xa, p.ps.passes_received]

    @staticmethod
    def _def_vec(a):
        return [a.ps.tackles + a.ps.interceptions, a.ps.xg]

    def _team_xg(self, team):
        return sum(p.ps.xg for p in self.sim.team_lists[team])

    def _opp_has_ball(self):
        return self.sim.last_touch is not None and self.sim.last_touch.team == 1

    def _we_have_ball(self):
        return self.sim.last_touch is not None and self.sim.last_touch.team == 0

    def _stretch(self):
        """0..1: how far the 4 outfield players are stretched beyond compact_len (along the pitch) and compact_wid (across)."""
        lo_x = lo_y = 1.0e9
        hi_x = hi_y = -1.0e9
        n = 0
        for a in self.agents:
            if a.line == "GK":
                continue
            qx, qy = a.pos.real * self.sim.attack_dir(0), a.pos.imag
            lo_x, lo_y, hi_x, hi_y = min(lo_x, qx), min(lo_y, qy), max(hi_x, qx), max(hi_y, qy)
            n += 1
        if n < 2:
            return 0.0
        c = lambda x: 0.0 if x < 0.0 else (1.0 if x > 1.0 else x)
        return 0.5 * (c((hi_x - lo_x - self.compact_len) / self.compact_len) + c((hi_y - lo_y - self.compact_wid) / self.compact_wid))

    CALL_UNMARKED = 90.0     # `open`: no opponent this close to the receiver when the pass arrives

    def _called_passes(self):
        """uids of the learners credited for a pass answering a truthful call this decision: each receiver whose call when the pass
        was kicked (what the passer heard) was `open` or `run` and is true now (`open`: no opponent within CALL_UNMARKED px; `run`:
        moving towards the opponent goal), and the passers of this decision."""
        sim = self.sim
        recv, passers = [], []
        for a in self.agents:
            prev = self.prev_ps.get(a.uid)
            if prev is None:
                continue
            if a.ps.passes_received > prev[5]:
                recv.append(a)
            if a.ps.passes_ok > prev[0]:
                passers.append(a)
        out = set()
        for a in recv:
            call = self.kick_calls.get(a.uid, "none")
            if call == "open":
                ok = all(abs(o.pos - a.pos) >= self.CALL_UNMARKED for o in sim.team_lists[1])
            elif call == "run":
                ok = a.vel.real * sim.attack_dir(0) > 0.5
            else:
                ok = False
            if ok:
                out.add(a.uid)
                out.update(p.uid for p in passers if p is not a)
        return out

    def _acc(self, term, value):
        """Adds `value` (already a per-agent mean) to a reward term's running total (what the reward is made of)."""
        if value != 0.0:
            self.term_sums[term] = self.term_sums.get(term, 0.0) + value

    def _individual(self):
        """Individual reward terms, one per learner agent: kick discipline, spacing, pass credit (passer / receiver) and
        "standing open" for the ball carrier."""
        sim = self.sim
        out = [0.0] * (len(self.agents) + len(self.opp_agents))
        self.coop_last = [0.0] * len(self.agents)
        credit = (self.match_mode or self.short == "drill") and self.pass_individual   # a drill counts like a match
        if self.w_kick == 0.0 and self.w_space == 0.0 and self.w_space_off == 0.0 and not credit and self.w_open == 0.0 and self.w_keeper == 0.0 \
                and self.w_jitter == 0.0 and self.w_far == 0.0 and self.w_xg == 0.0 and self.w_tackle == 0.0 \
                and self.w_goalside == 0.0 and self.w_wall == 0.0 and self.w_corner == 0.0 and self.w_box == 0.0 and self.w_back == 0.0 and self.w_space_d == 0.0 and self.w_space_act == 0.0 \
                and self.w_chase == 0.0 and self.w_cover == 0.0 and self.w_follow == 0.0 and self.live is None and self.w_zone == 0.0:
            return out
        ev_pay = self._event_pay() if self.live is not None else None
        credit = credit and self.live is None
        coop_out = self.coop_last            # coop_split: the team-play terms of each learner, also kept on their own
        bp = sim.ball.pos
        pd = sim.pitch
        ball_in_corner = abs(bp.real) > pd.half_w - self.corner_zone and abs(bp.imag) > pd.half_h - self.corner_zone
        n_learn = float(len(self.agents))
        playing = sim.state == PLAYING
        # the carrier: the learner agent that last touched the ball and is next to it
        carrier = None
        lt = sim.last_touch
        # the ball in a corner (user, 2026-11-18; the ramp 2026-12-12: "the more the ball stays in the corner the harder the
        # penalty, it helps no one"): flat while our team put it there; corner_any 1 whoever did; corner_ramp S seconds makes it
        # grow with the time the ball has stayed in the corner zone in a row, 1x -> corner_cap x
        corner_pen = 0.0
        if self.w_corner > 0.0:
            self.corner_dwell = self.corner_dwell + 1 if ball_in_corner else 0
            if ball_in_corner and (self.corner_any or (lt is not None and lt.team == 0)):
                mult = 1.0
                if self.corner_ramp > 0.0:
                    mult = min(1.0 + (self.corner_dwell - 1) * REPEAT * TICK / self.corner_ramp, self.corner_cap)
                corner_pen = self.w_corner * mult
        # our players on the pitch (pickup rule teammates too): who is closer to the ball (w_chase), who covers (w_cover)
        team0 = [p for p in sim.team_lists[0] if p in sim.players] if (self.w_chase > 0.0 or self.w_cover > 0.0) and playing else []
        # one cover while the opponents have the ball (user, 2026-12-12: "reward someone going to defend if no one is defending,
        # to a place reachable from the ball"; narrows the 2026-11-16 decision): of our players other than the one nearest the
        # ball, if one is goal-side (the w_goalside test) the goal-side one nearest the cover spot earns w_cover; if none is, the
        # one nearest the spot earns w_cover x the cosine of its move towards it. The spot: cover_dist px from the ball on the
        # line to our goal (never past it). Only one player is paid, only in this phase
        cover_agent, cover_spot, cover_on = None, 0j, False
        if self.w_cover > 0.0 and len(team0) >= 2 and self._opp_has_ball():
            own_goal = complex(-pd.half_w * sim.attack_dir(0), 0.0)
            near = min(team0, key=lambda b: abs(b.pos - bp))
            others = [b for b in team0 if b is not near]
            dball = abs(bp - own_goal)
            cover_spot = bp + (own_goal - bp) * min(self.cover_dist / dball, 1.0) if dball > 1e-6 else own_goal
            gs = [b for b in others if abs(b.pos - own_goal) < dball and _seg_dist(b.pos, bp, own_goal) < self.goalside_lane
                  and abs(b.pos - bp) >= self.cover_min]   # cover_min: standing at the ball is pressing, not covering
            cover_on = bool(gs)
            cover_agent = min(gs or others, key=lambda b: abs(b.pos - cover_spot))
        if self.w_open > 0.0 and lt is not None and lt.team == 0 and lt in self.agents and abs(lt.pos - bp) < 45.0:
            carrier = lt
        # with --space_ball 0 the spacing penalty leaves out only our player on the ball (the clump around it counts)
        on_ball = lt if self.space_ball <= 0.0 and lt is not None and lt.team == 0 and lt in self.agents and abs(lt.pos - bp) < 45.0 else None
        # space_always 2: every teammate on the pitch is a partner (rule players of a pickup, and our player nearest the ball: crowding
        # the carrier counts); only that nearest player does not pay. 3: nobody is left out. Any exemption tied to the ball pays a
        # player to race to it (being nearest, or within space_ball, frees it of the penalty): under w_space 0.2 with 2 the nets
        # crowded more (2026-12-11, nsp_x20: teammates 128 -> 66 px apart)
        space_mates, space_near = None, None
        space_team = [p for p in sim.team_lists[0] if p in sim.players] if self.w_space_act > 0.0 else []
        space_team_near = min(space_team, key=lambda b: abs(b.pos - bp)) if space_team else None
        if self.space_always >= 2 and self.w_space > 0.0:
            space_mates = [p for p in sim.team_lists[0] if p in sim.players]
            space_near = min(space_mates, key=lambda b: abs(b.pos - bp)) if space_mates and self.space_always < 3 else None
        if self.space_always and self.space_ball <= 0.0 and self.w_space > 0.0 and self.agents:
            on_ball = min(self.agents, key=lambda b: abs(b.pos - bp))   # in both phases: our player nearest the ball may go to it
        # a target in front of goal while our team has the ball wide in the final third: of the learners other than the one nearest
        # the ball (and the keeper), the one nearest the penalty spot earns w_box, falling to 0 at box_reach px from the spot
        box_agent, box_d = None, 0.0
        if self.w_box > 0.0 and self._we_have_ball():
            ad = sim.attack_dir(0)
            if bp.real * ad > pd.half_w / 3.0 and abs(bp.imag) > self.box_wide:
                spot = complex(ad * (pd.half_w - 120.0), 0.0)
                near_ball = min(self.agents, key=lambda b: abs(b.pos - bp))
                cands = [b for b in self.agents if b is not near_ball and b.line != "GK"]
                if cands:
                    box_agent = min(cands, key=lambda b: abs(b.pos - spot))
                    box_d = abs(box_agent.pos - spot)
        # cover behind the attack (user, 2026-12-10: "one should wait for a pass and the other stay a bit back"): while our team has
        # the ball, of our players other than the one nearest the ball, the rearmost earns w_back if it is back_min-back_max px behind it
        back_agent = None
        if self.w_back > 0.0 and self._we_have_ball():
            ad = sim.attack_dir(0)
            mates = [p for p in sim.team_lists[0] if p in sim.players]
            if len(mates) >= 3:
                near = min(mates, key=lambda b: abs(b.pos - bp))
                rear = min((b for b in mates if b is not near), key=lambda b: b.pos.real * ad)
                if self.back_min <= (bp.real - rear.pos.real) * ad <= self.back_max:
                    back_agent = rear
        # truthful calls answered with a pass this decision: receivers that called `open` (unmarked) or `run` (going forward)
        called = set()
        if credit and self.w_call_pass > 0.0:
            if lt is not None and lt in self.agents and sim.last_touch_kicked and sim.last_touch_kind == "pass" \
                    and (lt.uid, sim.last_touch_tick) != self.kick_key:            # a new pass: the calls its passer heard
                self.kick_key = (lt.uid, sim.last_touch_tick)
                self.kick_calls = {b.uid: b.intent for b in self.agents if b is not lt}
            called = self._called_passes()
        if self.zone == "outlet":
            self._possession()
        n_net = float(max(len(self.net_uids), 1))
        for i, a in enumerate(self.agents):
            da = abs(a.pos - bp)
            r = 0.0
            if ev_pay and a.uid in ev_pay:
                r += ev_pay[a.uid]
            if self.w_zone > 0.0 and playing and a.uid in self.net_uids and not sim.kickoff_active:
                g = self.w_zone * min(self._zone_out(a, bp) / 200.0, 4.0)
                if g > 0.0:
                    r -= g
                    self._acc("zone", -g / n_net)
            tp = 0.0                         # the team-play terms (spacing, corner, chase, cover, open, back, box): coop_split
            if self.w_kick > 0.0 and a.input_kick and da > KICK_REACH:
                r -= self.w_kick
                self._acc("kick", -self.w_kick / n_learn)
            if self.w_jitter > 0.0:
                dnow = a.input_dir
                if abs(dnow) > 0.1:
                    dprev = self.prev_dir.get(a.uid, dnow)
                    u, w = dprev / abs(dprev) if abs(dprev) > 0 else 0j, dnow / abs(dnow)
                    if u.real * w.real + u.imag * w.imag < 0.5:
                        r -= self.w_jitter
                        self._acc("jitter", -self.w_jitter / n_learn)
                    self.prev_dir[a.uid] = dnow
            if space_mates is not None:
                if a is not space_near:
                    for b in space_mates:
                        if b is not a:
                            d = abs(a.pos - b.pos)
                            if d < self.space_radius:
                                tp -= self.w_space * (1.0 - d / self.space_radius)
                                self._acc("space", -self.w_space * (1.0 - d / self.space_radius) / n_learn)
            elif self.w_space > 0.0 and (self.space_always or self._we_have_ball()) and a is not on_ball and da > self.space_ball:   # attacking (or always)
                for j, b in enumerate(self.agents):
                    if j != i and b is not on_ball:
                        d = abs(a.pos - b.pos)
                        if d < self.space_radius and abs(b.pos - bp) > self.space_ball:
                            tp -= self.w_space * (1.0 - d / self.space_radius)
                            self._acc("space", -self.w_space * (1.0 - d / self.space_radius) / n_learn)
            if self.w_space_off > 0.0 and da > self.space_off_ball and not self._we_have_ball():   # off the ball and next to a
                for j, b in enumerate(self.agents):                   # teammate while we do not have it: two players covering one spot
                    if j != i:
                        d = abs(a.pos - b.pos)
                        if d < self.space_radius:
                            tp -= self.w_space_off * (1.0 - d / self.space_radius)
                            self._acc("space_off", -self.w_space_off * (1.0 - d / self.space_radius) / n_learn)
            if self.w_far > 0.0 and a.line != "GK" and da > self.far_radius:   # an outfield player far away from the play
                pen = self.w_far * min((da - self.far_radius) / self.far_radius, 1.0)
                r -= pen
                self._acc("far", -pen / n_learn)
            if self.w_wall > 0.0:                                     # pressed against the outer wall (the edge of the arena)
                at_wall = abs(a.pos.real) >= pd.out_x - a.radius - 3.0 or abs(a.pos.imag) >= pd.out_y - a.radius - 3.0
                streak = self.wall_streak.get(a.uid, 0) + 1 if at_wall else 0
                self.wall_streak[a.uid] = streak
                if streak >= 2:
                    r -= self.w_wall
                    self._acc("wall", -self.w_wall / n_learn)
            if corner_pen > 0.0:                                      # the ball in a corner (growing with its stay: corner_ramp)
                tp -= corner_pen
                self._acc("corner", -corner_pen / n_learn)
            if team0 and self.w_chase > 0.0 and da < self.chase_radius and da > 1e-6:   # the swarm (user, 2026-12-12: "the more
                k = sum(1 for p in team0 if p is not a and abs(p.pos - bp) < da)       # players go towards the ball the more
                mv = a.input_dir                                                       # penalise them"): a move towards the
                if k >= self.chase_free and abs(mv) > 0.1:                             # ball while k teammates are closer to it
                    to = (bp - a.pos) / da                                             # costs x min(k, 3); the nearest never
                    u = mv / abs(mv)                                                   # pays, and racing to become it is a costly
                    c = u.real * to.real + u.imag * to.imag                            # move itself (credit on the action, as
                    if c > 0.0:                                                        # w_space_act)
                        g = self.w_chase * c * min(k - int(self.chase_free) + 1, 3)       # chase_free K: K may go (default 1)
                        tp -= g
                        self._acc("chase", -g / n_learn)
            if a is cover_agent:                                      # the one cover while the opponents have the ball
                if cover_on:
                    g = self.w_cover
                else:
                    dv, mv = cover_spot - a.pos, a.input_dir
                    g = 0.0
                    if abs(dv) > 1e-6 and abs(mv) > 0.1:
                        c = (mv.real * dv.real + mv.imag * dv.imag) / (abs(mv) * abs(dv))
                        g = self.w_cover * max(c, 0.0)
                if g > 0.0:
                    tp += g
                    self._acc("cover", g / n_learn)
            if self.w_space_act > 0.0 and space_team:   # every player, the one nearest the ball too (exempting it paid a race to the ball)   # steering away from a crowding teammate:
                near_m = min((p for p in space_team if p is not a), key=lambda p: abs(a.pos - p.pos), default=None)   # credit on the
                if near_m is not None:                                # action itself (positions follow momentum, so the spacing penalty
                    d = abs(a.pos - near_m.pos)                       # alone was never learned in teams of 2+, 2026-12-11)
                    mv = a.input_dir
                    if d < self.space_radius and abs(mv) > 0.1 and d > 1e-6:
                        away = (a.pos - near_m.pos) / d
                        u = mv / abs(mv)
                        g = self.w_space_act * min(0.0, u.real * away.real + u.imag * away.imag) * (1.0 - d / self.space_radius)   # a cost only: as a bonus it was farmed by hovering close and stepping away (nsa_*, 2026-12-11)
                        tp += g
                        self._acc("space_act", g / n_learn)
            if self.w_space_d > 0.0:                                  # the step's change in distance to the nearest teammate (any kind),
                mates_d = [abs(a.pos - p.pos) for p in sim.team_lists[0] if p is not a and p in sim.players]   # capped at the radius:
                if mates_d:                                           # immediate credit for moving apart (2026-12-11: the penalty alone
                    dn = min(min(mates_d), self.space_radius) / self.space_radius                     # was never learned)
                    dp = self.prev_mate_d.get(a.uid)
                    if dp is not None:
                        g = self.w_space_d * (dn - dp)
                        tp += g
                        self._acc("space_d", g / n_learn)
                    self.prev_mate_d[a.uid] = dn
            if a is back_agent:                                       # staying back as cover while we attack
                tp += self.w_back
                self._acc("back", self.w_back / n_learn)
            if a is box_agent and box_d < self.box_reach:            # waiting in front of goal for the cross
                g = self.w_box * (1.0 - box_d / self.box_reach)
                tp += g
                self._acc("box", g / n_learn)
            if self.w_xg > 0.0 or self.w_tackle > 0.0:
                cd = self._def_vec(a)
                pdv = self.prev_def.get(a.uid, cd)
                if self.w_xg > 0.0:                                   # shot quality: a clear chance pays, a hopeful long shot hardly
                    gain_xg = min(self.w_xg * (cd[1] - pdv[1]), max(self.xg_cap - self.xg_used, 0.0))
                    self.xg_used += gain_xg
                    r += gain_xg
                    self._acc("xg", gain_xg / n_learn)
                if self.w_tackle > 0.0:
                    gain_t = min(self.w_tackle * float(cd[0] - pdv[0]), max(self.def_cap - self.def_used, 0.0))
                    self.def_used += gain_t
                    r += gain_t
                    self._acc("tackle", gain_t / n_learn)
                self.prev_def[a.uid] = cd
            if self.w_goalside > 0.0 and a.line != "GK" and self._opp_has_ball():
                own_goal = complex(-pd.half_w * sim.attack_dir(0), 0.0)
                if abs(a.pos - own_goal) < abs(bp - own_goal) and _seg_dist(a.pos, bp, own_goal) < self.goalside_lane:
                    r += self.w_goalside
                    self._acc("goalside", self.w_goalside / n_learn)
            if credit:
                cur = self._ps_vec(a)
                prev = self.prev_ps.get(a.uid, cur)
                d_ok, d_fail, d_prog, d_kp = cur[0] - prev[0], cur[1] - prev[1], cur[2] - prev[2], cur[3] - prev[3]
                d_xa, d_recv = cur[4] - prev[4], cur[5] - prev[5]
                r += self.w_pass_prog * d_prog - self.w_pass_fail * d_fail
                self._acc("pass_prog", self.w_pass_prog * d_prog / n_learn)
                self._acc("pass_fail", -self.w_pass_fail * d_fail / n_learn)
                coop = self.w_pass_ok * max(d_ok - d_prog, 0) + self.w_key_pass * d_kp + self.w_xa * d_xa + self.w_recv * d_recv
                if called and a.uid in called:
                    coop += self.w_call_pass
                    self._acc("call_pass", self.w_call_pass / n_learn)
                if self.coop_cap > 0.0 and coop > 0.0:
                    coop = min(coop, max(self.coop_cap - self.coop_used, 0.0))
                    self.coop_used += coop
                r += coop
                self._acc("coop", coop / n_learn)
                self.prev_ps[a.uid] = cur
            if self.w_keeper > 0.0 and a.line == "GK":
                dg = abs(a.pos - complex(-pd.half_w, 0.0))
                if dg > self.keeper_free:
                    r -= self.w_keeper * min((dg - self.keeper_free) / self.keeper_free, 1.0)
                    self._acc("keeper", -self.w_keeper * min((dg - self.keeper_free) / self.keeper_free, 1.0) / n_learn)
            if self.w_follow > 0.0 and a.uid in self.teacher_dirs:   # the off-ball teacher's advice, as a reward on the move
                td, mv = self.teacher_dirs[a.uid], a.input_dir
                g = 0.0
                if abs(td) >= 0.3:
                    if abs(mv) > 0.1:
                        g = self.w_follow * (mv.real * td.real + mv.imag * td.imag) / (abs(mv) * abs(td))
                elif abs(mv) <= 0.1:
                    g = self.w_follow
                if g != 0.0:
                    tp += g
                    self._acc("follow", g / n_learn)
            if carrier is not None and a is not carrier:
                dc = abs(a.pos - carrier.pos)
                if self.open_min <= dc <= self.open_max:
                    if all(_seg_dist(o.pos, carrier.pos, a.pos) >= LANE_CLEAR for o in sim.team_lists[1]):
                        tp += self.w_open
                        self._acc("open", self.w_open / n_learn)
            out[i] = r + tp
            coop_out[i] = tp
        return out

    def _possession(self):
        """True while we have the ball, by the side of the last touch held for POSS_HOLD decisions; None before the first touch."""
        lt = self.sim.last_touch
        now = None if lt is None else lt.team == 0
        if now is None or self.poss is None or now == self.poss:
            self.poss, self.poss_n = now, 0
        else:
            self.poss_n += 1
            if self.poss_n >= POSS_HOLD:
                self.poss, self.poss_n = now, 0
        return self.poss

    def _zone_out(self, a, bp):
        """How far (px) a is outside its zone (config zone), 0 inside."""
        s, hw = self.sim.attack_dir(a.team), self.sim.pitch.half_w
        if self.zone == "keeper":
            return max(abs(a.pos - complex(-s * hw, 0.0)) - self.zone_r, 0.0)
        if self.zone == "outlet" and self.poss:
            d = abs(a.pos - bp)
            need = min(100.0, hw - 150.0 - bp.real * s)         # how far ahead of the ball; less where the pitch ends
            return max(need - (a.pos.real - bp.real) * s, d - 450.0, 150.0 - d, 0.0)
        if self.zone in ("back", "outlet"):
            d = abs(a.pos - bp)
            behind = (bp.real - a.pos.real) * s                 # how far goal-side of the ball
            return max(-behind, d - 450.0, 150.0 - d if bp.real * s > 0.0 else 0.0, 0.0)
        return 0.0

    def _event_pay(self):
        """{uid: what its real events of this decision pay} (events "live"), each player's match total capped at event_cap."""
        pay = {}
        mine = {a.uid for a in self.agents}
        n_net = float(max(len(self.net_uids), 1))
        for kind, uid, v in self.live.take():
            if uid not in mine:
                continue
            g = {"pass_ok": self.w_pass_prog if v else self.w_pass_ok, "pass_fail": -self.w_pass_fail, "recv": self.w_recv,
                 "key_pass": self.w_key_pass + self.w_xa * v, "assist": self.w_assist, "intercept": self.w_intercept,
                 "save": self.w_save * v, "clear": self.w_clear * v}[kind]
            if g > 0.0 and self.event_cap > 0.0:
                g = min(g, max(self.event_cap - self.ev_used.get(uid, 0.0), 0.0))
                self.ev_used[uid] = self.ev_used.get(uid, 0.0) + g
            if g != 0.0:
                pay[uid] = pay.get(uid, 0.0) + g
                if uid in self.net_uids:
                    self._acc("ev_" + kind, g / n_net)
        return pay

    def _drill_end(self):
        """A drill's end (called every decision of one): (the bonus it pays, is it over). Counts the outcome in drill_stats."""
        sim, kind, st = self.sim, self.drill_kind, self.drill_stats
        lt = sim.last_touch
        if kind == "shot" and self.drill_touch is None and lt is not None and lt.team == 0:
            self.drill_touch = self.steps
        bonus, over = 0.0, None
        if sim.scores[0] + sim.scores[1] > 0:
            over = "goal" if sim.scores[0] > 0 else "conceded"
            if over == "goal" and kind == "pass" and sum(p.ps.assists for p in sim.team_lists[0]) > 0:
                bonus = self.w_team_goal               # scored after a completed pass
                st["pass_team"] = st.get("pass_team", 0) + 1
                self._acc("team_goal", bonus)
        elif kind == "shot" and self.drill_touch is not None and self.steps - self.drill_touch >= DRILL_STOP_S * DECISIONS_PER_S:
            over = "end"
            if sum(p.ps.blocks for p in sim.team_lists[0]) > 0:
                bonus = self.w_block                   # the engine counted our touch as a stop of the shot
                st["shot_stop"] = st.get("shot_stop", 0) + 1
                self._acc("block", bonus)
        elif self.steps >= self.short_steps or sim.state == ENDED:
            over = "timeout"
        if over is not None:
            if over in ("goal", "conceded"):
                st["%s_%s" % (kind, over)] = st.get("%s_%s" % (kind, over), 0) + 1
            st[kind + "_end"] = st.get(kind + "_end", 0) + 1
            st[kind + "_steps"] = st.get(kind + "_steps", 0) + self.steps
        return bonus, over is not None

    def _teacher_moves(self, v):
        """{learner uid: the move_teacher's move as a DIRS index in the agent's own frame}, for the learners the net drives that are
        not one of the move_free players of our team nearest the ball; every teacher is asked every decision of play (its own
        timers and memory stay as in a match), from the learners' team view."""
        sim = self.sim
        self.teacher_dirs, self.teacher_acts, self.scaff_now = {}, {}, set()
        if sim.state != PLAYING or not self.move_teachers:
            return {}
        bp = sim.ball.pos
        team0 = sorted((p for p in sim.team_lists[0] if p in sim.players), key=lambda p: abs(p.pos - bp))
        have = self._we_have_ball()

        def nearest(spec):
            parts = [x for x in spec.split(",") if x] or ["1"]
            k = int(float(parts[0] if have or len(parts) == 1 else parts[1]))
            return {p.uid for p in team0[:k]}
        free = nearest(self.move_free)
        free_s = nearest(self.scaffold_free) if self.scaff_seats else set()
        s_ = sim.attack_dir(0)
        out = {}
        for a in self.agents:
            t = self.move_teachers.get(a.uid)
            if t is None:
                continue
            act = t.decide(v, v.bodies[a.uid])
            d = act.dir
            if a.uid in self.scaff_seats and a.uid not in free_s:
                self.teacher_acts[a.uid] = act
                self.scaff_now.add(a.uid)
            if a.uid in free:
                continue
            out[a.uid] = dir_index(complex(d.real * s_, d.imag))
            self.teacher_dirs[a.uid] = d
        return out

    def observe(self):
        """The observations of all agents (learners, then the self-play opponents), concatenated, each built from its team's
        public view (soccer/core/view.py), exactly as a net player sees the match when it plays."""
        o = self.obs
        sim = self.sim
        groups = [(v.refresh(sim), ps) for v, ps in zip(self.views, (self.agents, self.opp_agents)) if ps]
        if self.coop_split:                                # who decides off the ball now: the team-play advantage is theirs only
            mates = [p for p in sim.team_lists[0] if p in sim.players]
            near = min(mates, key=lambda p: abs(p.pos - sim.ball.pos)) if mates and sim.state == PLAYING else None
            self.coop_free = [0.0 if a is near else 1.0 for a in self.agents]
        out = []
        if o in ("legacy", "team", "rank", "both", "both_rank") and not self.teacher_calls and not self.move_teacher and not self.learner_col and not self.scaffold_col \
                and not self.critic:
            for v, ps in groups:                           # the fast path (one frame per tick, the numbers of features_team...)
                out += features_many(v, [v.bodies[a.uid] for a in ps], team=o != "legacy", rank=o in ("rank", "both_rank"),
                                     legacy=o not in ("team", "rank"))
            return out
        lays = [(x, parse_blocks(x)) for x in self.layouts()]
        on = {p.uid for p in sim.players}                  # players removed from the physics ("ghosts") are empty slots
        moves = self._teacher_moves(groups[0][0]) if self.move_teacher else {}
        for v, ps in groups:
            frame = _Frame(v) if any(x in ("legacy", "team", "rank") for x, _ in lays) else None
            for a in ps:
                b = v.bodies[a.uid]
                for x, blocks in lays:
                    if blocks:
                        out += features_blocks(v, b, blocks, on)
                    elif x == "slots":
                        out += features_slots(v, b, on)
                    else:
                        out += features_many(v, [b], team=x != "legacy", rank=x == "rank", legacy=x == "legacy", frame=frame)
                if self.teacher_calls:                     # the call the seat's rule player would make now (-1: none)
                    t = self.teachers.get(a.uid) if ps is self.agents else None
                    out.append(float(INTENTS.index(t.decide(v, b).intent)) if t is not None else -1.0)
                if self.move_teacher:                      # the move the off-ball teacher would make now (-1: none)
                    out.append(float(moves.get(a.uid, -1)) if ps is self.agents else -1.0)
                if self.learner_col:
                    out.append(1.0 if ps is self.agents and a.uid in self.net_uids else 0.0)
                if self.scaffold_col:                      # this row's move is the scaffold's (no policy learned from it)
                    out.append(1.0 if ps is self.agents and a.uid in self.scaff_now else 0.0)
                if self.critic:
                    out += self.critic_features(a)
        return out

    def step(self, actions):
        """actions per agent (act_spec): the move (index 0..8 of DIRS, or a stick's x and y in the agent's own frame, projected
        onto the unit disk), kick (0/1) and, with the call head, the call (index of INTENTS), flat [m0, k0, (c0,) m1, ...].
        Returns (reward, done, outcome, individual rewards). Does NOT auto-reset."""
        sim = self.sim
        all_agents = self.agents + self.opp_agents
        if not self.external_actions:
            spec = self.act_spec()
            w = spec.wire
            for i, a in enumerate(all_agents):
                if i < len(self.agents) and a.uid not in self.net_uids:
                    continue                                            # a mixed seat: its own brain plays it
                if i < len(self.agents) and a.uid in self.scaff_now:   # the scaffold: the teacher's move and kick, not the net's
                    ta = self.teacher_acts[a.uid]
                    sim.act(a.uid, Act(ta.dir, ta.kick, a.intent, ta.kind))
                    continue
                j = i * w
                s_ = sim.attack_dir(a.team)
                if spec.stick:                                          # a stick: any direction, any speed up to full
                    x, y = to_disk(float(actions[j]), float(actions[j + 1]))
                    d, j = complex(x * s_, y), j + 2
                else:
                    d = DIRS[min(max(int(actions[j]), 0), 8)]           # a move in the agent's own frame (+x: towards the goal)
                    d, j = normalized(complex(d.real * s_, d.imag)), j + 1
                intent = INTENTS[min(max(int(actions[j + 1]), 0), len(INTENTS) - 1)] if spec.call else a.intent
                sim.act(a.uid, Act(d, int(actions[j]) != 0, intent, ""))
        for _ in range(REPEAT):
            before = sim.state
            sim.step()
            if self.live is not None:
                self.live.after(before)
            if not self.match_mode and sim.state != PLAYING:
                break
            if sim.state == ENDED:
                break
        self.steps += 1
        r = -0.0005
        self.term_steps += 1
        self._acc("time", -0.0005)
        done = False
        self.truncated = TRUNC_NONE
        outcome = OUT_NONE
        playing = sim.state == PLAYING
        pot = self._potential()
        if playing and self.prev_playing and self.drill_kind != "shot":
            r += pot - self.prev_pot                       # no shaping across goals / kickoffs (the ball teleports)
            self._acc("shaping", pot - self.prev_pot)
        self.prev_pot = pot
        self.prev_playing = playing
        if self.match_mode or self.short == "drill":    # a drill uses the match accounting on an empty pitch too
            goal_r = self.w_goal * (10.0 * self.w_goal_for * (sim.scores[0] - self.prev_scores[0])
                                    - 10.0 * self.w_goal_against * (sim.scores[1] - self.prev_scores[1]))
            r += goal_r
            self._acc("goals", goal_r)
            if self.w_assist_goal > 0.0:                   # a goal of ours after a completed pass (the engine's assist), in a
                ast = sum(p.ps.assists for p in sim.team_lists[0])   # match or a puzzle (a drill pays w_team_goal instead)
                if ast > self.prev_assists and sim.scores[0] > self.prev_scores[0] and self.short != "drill":
                    r += self.w_assist_goal
                    self._acc("assist_goal", self.w_assist_goal)
                self.prev_assists = ast
            if self.w_xga > 0.0:                           # chances the opponent created, scored or not
                oxg = self._team_xg(1)
                r -= self.w_xga * (oxg - self.prev_opp_xg)
                self._acc("xga", -self.w_xga * (oxg - self.prev_opp_xg))
                self.prev_opp_xg = oxg
            if playing:
                if self.w_opp_half > 0.0 and self._opp_has_ball() and sim.ball.pos.real * sim.attack_dir(0) < 0.0:
                    r -= self.w_opp_half
                    self._acc("opp_half", -self.w_opp_half)
                if self.w_compact > 0.0:
                    stretch = self._stretch()
                    r -= self.w_compact * stretch
                    self._acc("compact", -self.w_compact * stretch)
            self.prev_scores = [sim.scores[0], sim.scores[1]]
            if self.replay > 0.0 and self.short is None:    # record danger states: the frame ~3 s before each goal
                if goal_r != 0.0:
                    if len(self.ring) >= RING_LEN - 2:
                        fr = self.ring[0][1]
                        if len(self.replay_buf) < REPLAY_KEEP:
                            self.replay_buf.append(fr)
                        else:
                            self.replay_buf[self.rng.randi() % REPLAY_KEEP] = fr
                    self.ring = []                         # the kickoff teleports everybody
                elif playing and self.steps % RING_EVERY == 0:
                    self.ring = (self.ring + [(self.steps, self._frame())])[-RING_LEN:]
            if self.short == "drill":                      # a drill: over at a goal, at its own end, or at its cut-off (terminal)
                bonus, over = self._drill_end()
                r += bonus
                if over:
                    done, outcome = True, OUT_DRILL
            elif self.short is not None:                   # puzzle / replay: over at the first goal, or a cut-off
                if sim.scores[0] + sim.scores[1] > 0:
                    done, outcome = True, OUT_GOAL if sim.scores[0] > 0 else OUT_CONCEDED
                elif self.steps >= self.short_steps or sim.state == ENDED:
                    done, outcome = True, OUT_TIMEOUT
                    self.truncated = TRUNC_CAP
            elif sim.state == ENDED or self.steps >= self.max_steps:
                done = True
                self.truncated = TRUNC_WHISTLE if sim.state == ENDED else TRUNC_CAP
                outcome = OUT_WIN if sim.scores[0] > sim.scores[1] else (OUT_LOSS if sim.scores[0] < sim.scores[1] else OUT_DRAW)
                bonus = self.w_win if outcome == OUT_WIN else (self.w_draw if outcome == OUT_DRAW else 0.0)
                r += bonus
                if self.pickup_ep:
                    self.pickup_n += 1
                    self.pickup_pts += 3 if outcome == OUT_WIN else (1 if outcome == OUT_DRAW else 0)
                self._acc("result", bonus)
        else:
            if sim.scores[0] > 0:
                r += 10.0
                done = True
                outcome = OUT_GOAL
            elif sim.scores[1] > 0:
                r -= 10.0
                done = True
                outcome = OUT_OWN if self.opp == "none" else OUT_CONCEDED
            elif self.steps >= self.max_steps:
                done = True
                self.truncated = TRUNC_CAP
                outcome = OUT_TIMEOUT
        if (self.match_mode or self.short == "drill") and not self.pass_individual and self.live is None and (self.w_pass_prog != 0.0 or self.w_pass_ok != 0.0
                                                             or self.w_pass_fail != 0.0 or self.w_key_pass != 0.0 or self.w_xa != 0.0):
            pt = self._pass_totals()
            d_prog, d_ok, d_fail = pt[0] - self.prev_pass[0], pt[1] - self.prev_pass[1], pt[2] - self.prev_pass[2]
            # progressive passes are a subset of the completed ones: pay the bonus rate for those, the base rate for the rest
            pr = self.w_pass_prog * d_prog + self.w_pass_ok * max(d_ok - d_prog, 0) - self.w_pass_fail * d_fail
            pr2 = self.w_key_pass * (pt[3] - self.prev_pass[3]) + self.w_xa * (pt[4] - self.prev_pass[4])
            r += pr
            r += pr2
            self._acc("pass_team", pr + pr2)
            self.prev_pass = pt
        self.ep_return += r
        return r, done, outcome, self._individual()
