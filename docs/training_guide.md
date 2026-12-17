# Running trainings yourself

A step-by-step guide for a person (no agent needed) to train a new net on this machine, follow it and read the result.
You almost never run the trainer by hand: you write a small JSON file (a **spec**), put it in the queue, and the runner
does the rest. It trains, checks the Elo along the way, stops a run that breaks, evaluates the result, turns it into a
player and rates it.

The rules for agents are in [AGENTS.md](../AGENTS.md). This page is the short version for people, with every command.

Every command below runs from `~/simple-soccer` with the venv active:

```bash
cd ~/simple-soccer && source .venv/bin/activate
```

The lab commands also work from a git worktree: they run in the main checkout and print a note saying so
([lab/SETUP.md](../lab/SETUP.md) "One home"). The `lab/lab.py` commands print compact JSON. Add `| python3 -m json.tool` to read it more easily,
or use the dashboard at <http://localhost:8080>, which shows the same data.

## 1. Is the lab running?

```bash
python3 lab/lab.py status
```

- `runner.active: true`: a runner is working. `running` shows the run, its update / target, `eta_hours`, `stalled` and
  `thermal_pause` / `thermal_cool`. `queue` lists what comes next.
- `runner.active: false`: nothing is training. Start it:

```bash
lab/run.sh
```

`lab/run.sh` starts the runner (all cores, nice 10; `LAB_QOS=bg lab/run.sh` for the efficiency cores only), the health sampler
and the thermal guard. It
**works through the queue once and then exits**. If you add a spec after the queue has run dry, run `lab/run.sh` again. (`lab/run.sh`
refuses to start a second runner, so running it again is always safe.)

The dashboard, if it isn't already open:

```bash
python3 web/app.py
```

Stop the runner (the running run is kept and resumes from its last checkpoint the next time you start `lab/run.sh`):

```bash
pkill -f lab/exp_runner.py
```

After a reboot or a long sleep nothing restarts by itself: run `lab/run.sh` (and `python3 web/app.py`) again.

## 2. Pick the net to start from

Nets come in a few families (observation layouts). A spec's `obs` has to match the family of its start net:

| Family | `obs` | Inputs / outputs | Sizes | Calls | Where it stands (2026-12-01) |
|---|---|---|---|---|---|
| team46 | `team` (the default) | 46 / 10 | 5v5 only | no | the strongest nets: about 2300-2400 player Elo at 5v5 |
| rank56 | `rank` | 56 / 10 | 5v5 only | no | team46 plus each player's rank (by distance to the ball, by depth): as strong (`dist_rank56_s11`, #2) |
| slots | `slots` | 76 / 15 | 1v0 to 5v5 | yes | the new generation (curricula from scratch): about 1450-1600 at 5v5 |

(`legacy`, 54 inputs, is the first RL teams' layout; nothing new starts from it.)

**Build your own (user, 2026-12-05).** `obs` can also be any combination of observation blocks joined by `+`, and `act` any
combination of action heads (`soccer/ai/nets/obs.py` BLOCKS, `soccer/ai/nets/heads.py`). A block layout plays every team size.

| Block | Numbers | What it is |
|---|---|---|
| `me` | 4 | my position and speed |
| `ball` | 4 | the ball's position and speed |
| `ball_rel` | 3 | the ball relative to me (x, y, distance; fine scale, so the kick range is learnable) |
| `goals` | 6 | both goals relative to me. Absolute goal positions would be constants (the observation is mirrored so the team always attacks to the right): only "where is the goal from me" says something |
| `mates` | 20 | 4 teammate slots, nearest first: position, speed, on the pitch |
| `calls` | 20 | each teammate slot's call (5 one-hot) |
| `opps` | 25 | 5 opponent slots, nearest first: position, speed, on the pitch |
| `flags` | 3 | kickoff on, our kickoff, goal celebration |
| `clock` | 2 | share of the match left, golden-goal overtime |
| `score` | 1 | goal difference (clipped to ±3) |
| `vel` | 2 | my speed only (no position) |
| `ball_vec` | 4 | the ball relative to me at a coarse scale (/ 400 px, clipped to ±4) and its speed |
| `walls` | 4 | how far the goal line we attack, ours and both touch lines are from me (/ 400 px) |
| `pitch` | 3 | the pitch's half length, half width and goal half-width (1 each on the arena) |
| `mates_rel` | 20 | as `mates`, positions relative to me (/ 400 px) |
| `opps_rel` | 25 | as `opps`, positions relative to me (/ 400 px) |
| `touch` | 1 | who touched the ball last: 1 us, -1 them, 0 nobody yet (2026-12-16, used by `role5_*`) |
| `hold` | 1 | how long one side has had the ball: 0 at its first touch, growing to 1 (us) or -1 (them) after a second without a touch of the other side (2026-12-16, for the zone `outlet`) |

**Relative layout and other pitches (user, 2026-12-12).** The usual blocks give absolute positions divided by the pitch's size,
so the same number means a different distance on another pitch. `soccer/ai/nets/obs.py` `REL_LAYOUT`
(`vel+ball_rel+ball_vec+goals+walls+pitch+mates_rel+opps_rel+flags+clock+score`, 73 numbers) has no absolute coordinate: everything
is measured from the player in pixels, and the walls and goals come in as distances. With `"args": {"pitches": "arena,big"}`
training draws a pitch per episode (`data/pitches`: arena, big, classic, futsal); estimates and ratings stay on the arena. A
relative net starts from scratch (or `rl/distill.py`): today's nets read other blocks. The compiled observation has no twin of
these blocks yet, so they are computed in Python, which is slower.

| Heads (`act`) | Outputs | Moves |
|---|---|---|
| `dirs9+kick` (default) | 10 | stand still or one of 8 directions, always full speed (the keyboard) |
| `dirs9+kick+call` (default for `slots`) | 15 | the same, and a call to the teammates |
| `stick+kick` | 3 | any direction at any speed up to full (a controller's stick): a 2-D Normal, learned spread |
| `stick+kick+call` | 8 | the same, and a call |

The smallest net: `"obs": "me+ball", "act": "stick+kick"` (8 inputs, it sees nobody else). A start net must have the run's heads
(the validator checks it): a new kind of net starts from `scratch` or from a copy of a strong net made with `rl/distill.py`
(template E).

To find a start net, look at the ranking. On the dashboard that's the **Ranking** page with the 5v5 pill, or:

```bash
python3 lab/lab.py ranking --size 5
python3 lab/lab.py players
```

A row's `run` is the run that made the player. Its best checkpoint is `out_5v5/ckpt/x_<run>_best.pt` (with the `.json`
next to it), and a spec can start from it with `"start": "best:<run>"`. Good starts today:

- `best:b256_lr1e4_s23` (team46, the top player)
- `best:spc3_s23_5v5` (slots, spread out well, 5v5)
- `best:cur2_3v3b` (slots, 3v3: the start of the spacing curricula)

`"start"` can also be a checkpoint path (`out_5v5/ckpt/<tag>_u<N>.pt`, with its `.json` next to it) or `"scratch"` (a
fresh net, with `"obs": "slots"`). A path into a run that is still training works; once a run is done only its `_best` is left to
train from (`best:<run>`): its other checkpoints are removed (`lab/SETUP.md` "Checkpoints").

To check a net's family, look at the first number of its sizes (46 = team, 56 = rank, 76 = slots):

```bash
python3 -c "import json; print(json.load(open('out_5v5/ckpt/x_b256_lr1e4_s23_best.json'))['sizes'])"
```

## 3. Write a spec

A spec is one JSON file. Keep your drafts anywhere (for example `~/specs/`). `queue add` copies the spec into the queue.

### Fields

| Field | Default | What it is |
|---|---|---|
| `name` | required | 2-41 characters of `a-z 0-9 _`. **Unique forever**: a name that was used once is refused. |
| `start` | required | `best:<run>`, a `.pt` path with its `.json` next to it, or `scratch` |
| `obs` | `team` | `team` (46 inputs), `rank` (56), `slots` (76) or blocks joined by `+` (section 2). **Must match the start net**; the validator doesn't check it |
| `act` | `dirs9+kick` | the action heads (section 2): `dirs9+kick`, `stick+kick`, either with `+call`. `slots` runs call by default. The validator checks the start net has them |
| `size` | 5 | players per side, 1-5; below 5 needs `"obs": "slots"` or a block layout |
| `opp` | `rules` | `rules` (rule teams + self-play) or `none` (empty pitch, the Nv0 stages) |
| `opp_n` | `size` | opponents on the pitch, 0..size (2026-12-12): fewer than `size` keeps the first in attacking order (FWD, MID, DEF, GK: 5v1 is a lone forward, 5v4 has no keeper); no self-play group, no pickups. A stage is named `5v2` |
| `updates` | 300 | training length in PPO updates (1-20000) |
| `lr` | 5e-5 | learning rate |
| `rewards` | the minimal set | reward weights that override the minimal set (below) |
| `args` | the defaults | any other `rl/selfplay.py` option (below) |
| `control` | the start net | the run this one is compared with on the dashboard (an existing run's name) |
| `notes` | | why you are running it: the question it answers. Future you will want it |
| `plateau` | 0 (off) | stop after this many Elo checks in a row without beating the best one by 25 |
| `min_updates` | 0 | ... but never before this update |
| `keep` | `best` | which checkpoint becomes the run's player: `best` (highest estimated Elo) or `last` |
| `diverge` | `true` | `false` turns off the `diverged` stop (section 5) |
| `regress` | `true` | `false` turns off the `regressed` stop (section 5): for a run that may trade Elo for a style |
| `stages` | | a curriculum: one run per stage (templates C, E); a stage may have `opp_n` and a `tag` (`<name>_5v5_<tag>`: unique names when a size repeats) |

**The minimal reward set** (`lab/tracker.py` `MINIMAL`; what every term means and what is known to help:
[rewards.md](rewards.md)): `pass_individual 1, w_recv 0.1, w_open 0.003, w_key_pass 0.25, w_xa 2.5, coop_cap 8,
random_start 0.6, w_wall 0.02, shaping 0`, every other optional term 0. The trainer's always-on passing and discipline
terms keep their own defaults (`w_pass_prog 0.3, w_pass_ok 0.05, w_pass_fail 0.08, w_space 0.006, w_kick 0.01`).
`queue validate` (section 4) prints the settings a spec will really train with (`effective`), and `python3 lab/lab.py run NAME`
shows them for a run (`status.effective_rewards` / `effective_args`).

**The training defaults** (`lab/tracker.py` `DEFAULTS`): `updates 300, lr 5e-5, rollout 256, minibatch 4096, seed 7,
workers_rule 2, workers_self 1, envs_per_worker 16, learn_threads 2, ckpt_every 25, fast_every 100` (an Elo check every 100
updates; 50 for runs started before 2026-12-04), `elo_pairs 12, est_ci 200, est_fg 1` (the check plays on the performance cores
of the Mac: about 5x faster, warmer for a few minutes; 0 = background mode like the training; since 2026-12-05 it plays next to
the training instead of pausing it), `fast_rules 0`, `bootstrap_end 1` (since 2026-12-05; 0 for runs started before: the end of
a match is a cut-off, not an end, see below).

**The end of a match** (`--bootstrap_end`): the net sees no clock, so for it the final whistle and the step cap (`max_steps`) do
not end the game: the episode's last reward gets `gamma * V(last state)` added (the value it would have gone on to earn). With
`w_win` / `w_draw` the whistle pays a result and stays a real end (only the cap is a cut-off). `_train.jsonl` logs `cut`, the share
of episodes the step cap cut. `--clip_split 1` (off by default) clips the actor's and the critic's gradients separately, each to
0.5 (one clip over both otherwise); `_ppo.jsonl` always logs both norms (`gradnorm_actor`, `gradnorm_critic`).
`--adv_shuffle 1` (diagnostic only, off by default) randomly permutes the normalised advantages of each update, so the policy
step carries no signal: a no-signal control for runs that drift (e.g. the free 5v5 net, 2026-12-09).

Every option, with its help text:

```bash
python3 rl/selfplay.py --help
```

### Two rules from experience
- **Change one thing at a time** against a control run, so you know what made the difference.
- **One seed is not enough.** The same recipe on three seeds spans about 65 Elo. Run a change on 2-3 seeds (`"args": {"seed": 11}`,
  23, 31...) before you believe it.

### Templates

**A. Continue a strong net with one change** (team46, 5v5):

```json
{"name": "my_xga", "start": "best:b256_lr1e4_s23", "updates": 300, "lr": 5e-5,
 "rewards": {"w_xga": 1.0},
 "args": {"seed": 7},
 "control": "b256_lr1e4_s23",
 "notes": "Does a penalty for the expected goals we concede cut goals against without losing Elo?"}
```

**B. The same recipe on another seed** (slots, 5v5; copy a finished run's spec from `local/exp/done/`, give it a new name and seed):

```json
{"name": "my_spc3_s53_5v5", "start": "best:spc3_s23_4v4", "obs": "slots", "size": 5, "updates": 600, "lr": 3e-5,
 "rewards": {"w_space": 0.012, "shaping": 0.5},
 "args": {"seed": 53, "fast_every": 100, "space_ball": 0},
 "control": "spc3_s23_5v5",
 "notes": "Seed 53 of the spacing recipe at 5v5."}
```

**C. A curriculum** (slots, from scratch, 1v0 up to 5v5). One spec becomes one run per stage (`my_cur_1v0`, `my_cur_1v1`, ...),
each starting from the previous stage's best checkpoint:

```json
{"name": "my_cur", "start": "scratch", "updates": 600, "plateau": 3, "min_updates": 200,
 "args": {"fast_every": 50},
 "stages": [{"size": 1, "opp": "none", "updates": 150, "plateau": 0}, {"size": 1}, {"size": 2}, {"size": 3}, {"size": 4}, {"size": 5}],
 "notes": "A fresh curriculum on today's defaults."}
```

A stage may override anything (`updates`, `plateau`, `keep`, its own `rewards` / `args`). A whole curriculum is many hours;
the early stages are fast.

**E. The drill curriculum** (user, 2026-12-12; block layout, no calls, from scratch): 1v0, 2v0 ... 5v0 on an empty pitch, mostly
**drills** (below), then 5v1 ... 5v4 against fewer rule opponents (`opp_n`), then 5v5. The stages short of NvN (Nv0, 5v1 ... 5v4)
are estimated at **5v5** every 200 updates (`est_size`, the trend in the real game), keep their **last** checkpoint, and have no
regression, plateau or divergence stop; each is placed in the ratings of its own size (Nv0 at NvN). The first stage is a
**warm-up without drills** (`"tag": "a"`, shaping 1, 300 updates, the old 1v0 recipe): from scratch with 80% drills (or shaping
0.5) no 1v0 net learned to score within 400-800 updates, while a scorer keeps scoring under drills (2026-12-12). The spec as
queued: `local/exp/pending_e3/drl/drl7.json`.

```json
{"name": "my_drl", "start": "scratch", "obs": "me+ball+ball_rel+goals+mates+opps+flags+clock+score", "act": "dirs9+kick",
 "lr": 3e-4, "regress": false,
 "rewards": {"shaping": 0.5, "w_space": 0.05, "space_always": 3, "w_space_act": 0.02, "w_pass_ok": 0.3, "w_block": 3, "w_team_goal": 5},
 "args": {"seed": 7, "drill": 0.8, "drill_s": 7},
 "stages": [{"size": 1, "opp": "none", "tag": "a", "updates": 300, "rewards": {"shaping": 1.0}, "args": {"drill": 0}},
            {"size": 1, "opp": "none", "updates": 600, "args": {"drill_mix": "shot:0.5,free:0.5"}},
            {"size": 2, "opp": "none", "updates": 800}, {"size": 3, "opp": "none", "updates": 800},
            {"size": 4, "opp": "none", "updates": 800}, {"size": 5, "opp": "none", "updates": 800},
            {"size": 5, "opp_n": 1, "updates": 1000, "lr": 1e-4, "args": {"drill": 0.3}}, {"size": 5, "opp_n": 2, "updates": 1000, "lr": 1e-4, "args": {"drill": 0.3}},
            {"size": 5, "opp_n": 3, "updates": 1000, "lr": 1e-4, "args": {"drill": 0.3}}, {"size": 5, "opp_n": 4, "updates": 1000, "lr": 1e-4, "args": {"drill": 0.3}},
            {"size": 5, "updates": 2000, "lr": 1e-4, "args": {"drill": 0.15, "pickup": 0.5}}],
 "notes": "Teamwork from drills before any opponent."}
```

**Drills** (`args`, 2026-12-12; all off by default): `drill` is the share of the rule-group episodes (on an empty pitch too) that
are a drill: a short episode, over at a goal, at the drill's own end or after `drill_s` seconds (default 7: a pass beats dribbling
the length of the pitch at the top speed of 144 px/s). The cut-off is a real end (not valued on), so slow play earns nothing. A
drill counts goals and passes as a match does (`w_goal`, the pass terms), also on an empty pitch. `drill_mix` (default
`shot:0.35,pass:0.45,free:0.2`) gives the kinds and their shares:

| kind | layout | reward |
|---|---|---|
| `shot` (defend) | the ball flies from 250-600 px into our goal mouth at the speed of the engine's shots, registered as an opponent's shot on target; one of our players starts 40-140 px off its line between the ball and the goal, the others (and any opponents) in our half | -10 x `w_goal` for a goal; `w_block` (default 3) for a stop: our touch, counted as a block by the engine, and no goal within 2 s (then the drill ends); no shaping |
| `pass` (attack) | our carrier with the ball far from goal (our half or midfield), one teammate free near their goal, the others anywhere; with 3 or more of ours, half the time the carrier is wide and the others spread out | +10 for a goal and `w_team_goal` (default 5) more when it came after a completed pass (an assist); `w_pass_ok` / the other pass terms per pass; the timeout pays nothing |
| `free` | the puzzle layout (everybody and the ball at random) | +-10 per goal |

A pass drill needs two of our players (at 1v0 its share goes to the others). The terms log (`logs/<tag>_terms.jsonl`) gets a
`drills` entry per update: per kind the drills that ended (`n`) and the shares that ended in a goal for (`goal`), against
(`conceded`), a stop (`shot` `stop`) or a goal after a pass (`pass` `team`), and their mean length (`s`, seconds). Crowding is
penalised in drills as in matches (`w_space` with `space_always 3`, `w_space_act`).

**D. Imitation, then PPO** (start from an imitation net, keep a pull towards it with a constant KL):

```json
{"name": "my_human_ppo", "start": "out_5v5/ckpt/human_bc.pt", "obs": "team", "updates": 600, "lr": 5e-5,
 "args": {"teacher": "out_5v5/ckpt/human_bc.json", "kl_coef": 0.3, "kl_decay": 1000000000, "seed": 31},
 "notes": "human_ppo on seed 31 (seeds 7, 11 and 23 are already queued)."}
```

`teacher` = the net to stay close to, `kl_coef` = how strongly, `kl_decay` = the update at which the pull has faded to 0
(a huge number keeps it constant). The teacher must read the same observation as the run, or the old 46 / 54-input layout on
a `team` / `rank` run: a `slots` run takes a slots teacher. The imitation on the slots observation is
`out_5v5/ckpt/human_bc_slots.{json,pt}` (`il/train.py --obs slots --lag 6 --save_pt`; it ignores teammates' calls, which the
older recordings do not keep, and calls "none" like you), with `human_bc_slots_t05` the same net at move temperature 0.5:

```json
{"name": "my_slots_human", "start": "out_5v5/ckpt/human_bc_slots_t05.pt", "obs": "slots", "updates": 600, "lr": 3e-5,
 "rewards": {"w_space": 0.012, "shaping": 0.5},
 "args": {"teacher": "out_5v5/ckpt/human_bc_slots_t05.json", "kl_coef": 0.1, "kl_decay": 1000000000, "space_ball": 0, "seed": 31}}
```

Two teachers at once: `teacher2` with its own `kl2_coef` / `kl2_decay`, e.g. jit8 for strength and your imitation for style
(a strong net pulled only towards your imitation broke within 100 updates, 2026-12-02):

```json
{"name": "my_dual", "start": "out_5v5/ckpt/team46_long.pt", "updates": 300, "lr": 5e-5,
 "args": {"teacher": "out_5v5/ckpt/jit8_best.pt", "kl_coef": 0.15, "kl_decay": 1000000000,
          "teacher2": "out_5v5/ckpt/human_bc_t05.json", "kl2_coef": 0.05, "kl2_decay": 1000000000, "seed": 31}}
```

Your recorded decisions themselves, not a net copied from them: `human_bc` W adds W times the cross-entropy of the learner's move
and kick on a batch of your decisions to every minibatch (`il/dataset.py`, lag `human_bc_lag` 6), only those with your player
within `human_bc_ball` px of the ball (60; 0 = all), where you outplay the nets (2026-12-06: finishing, take-ons, carries). Team or
rank observation, 9 directions; `human_bc_decay` fades it (default constant). The PPO log shows `bc_ce` and, on every 10th match
held out, `bc_ce_val` / `bc_acc_val` (how often the net presses your key; the strong nets start near 0.30, your imitation 0.47):

```json
{"name": "my_onball", "start": "out_5v5/ckpt/x_anchor_bigbatch_best.pt", "updates": 600, "lr": 5e-5,
 "args": {"teacher": "out_5v5/ckpt/jit8_best.pt", "kl_coef": 0.15, "kl_decay": 1000000000, "human_bc": 0.1, "seed": 31}}
```

**E. A new kind of net from a strong one** (a stick net with goals, clock and score). First copy the teacher into the new layout
and heads (DAgger: about 20 minutes with the defaults; the student's move is pulled towards the teacher's expected direction):

```bash
python3 rl/distill.py --teacher out_5v5/ckpt/x_e3_anchor_best.pt --obs me+ball+ball_rel+goals+mates+opps+flags+clock+score \
  --act stick+kick --out stick_start --rounds 3
```

then train it with a constant pull towards the teacher (a 9-direction teacher of a stick student: the loss is the
cross-entropy of the teacher's 9 directions under the student's Normal, `rl/agent.py` `teacher_loss`):

```json
{"name": "my_stick", "start": "out_5v5/stick_start.pt", "obs": "me+ball+ball_rel+goals+mates+opps+flags+clock+score",
 "act": "stick+kick", "updates": 600, "lr": 5e-5,
 "args": {"teacher": "out_5v5/ckpt/x_e3_anchor_best.pt", "kl_coef": 0.15, "kl_decay": 1000000000, "seed": 7}}
```

Teachers and opponents (`opp_models`) may read any layout: the environment then gives every agent each layout one after the other
(the learner's first). A stick run may meet 9-direction opponents (their moves become unit vectors); a 9-direction run cannot
meet a stick net.

**Training situations and opponents (2026-12-05, all off by default; change one at a time):**

| `args` key | What it does |
|---|---|
| `puzzle` | share of the matches that are a puzzle instead (a random layout of everybody and the ball), over at the first goal or after 60 s: short episodes where a goal is near, so the net learns more per sample about scoring and stopping goals. The training log's `puzzle` column: share of them we scored first |
| `replay` | share of the matches restarted from a **danger state**: where everybody was about 3 s before a goal of an earlier match of the same environment (ours or theirs), over at the first goal or after 20 s. The situations that decided matches, again and again |
| `league` | N: the self-play opponents also include this machine's N strongest placed net players (player Elo), each picked more often the more it beats the learner (PFSP, `pfsp` share of the slots). A wider pool than the run's own snapshots: harder to forget how to beat old styles |
| `pickup` | share of the rule-group matches that are a **pickup**, as in the ratings (user, 2026-12-06): both sides are drawn one player at a time from this machine's placed players of the size (rule-based and nets), weighted by closeness to the net's level (`pickup_sigma`, default 150 Elo; none beyond 2.5 sigma, at least the 24 nearest), and the net plays only `pickup_seats` of them (default 1: alone among strangers); the others play with their own brains and are not learned from. The level is the start net's player Elo, then the mean of the run's last two estimated Elos (`rl/opponents.py`). The training log's `pickup` column: the net's side's points per pickup. Costs: a pickup match is about 3x slower (nine nets thinking one by one) and gives a fifth of the samples. Near a 2000+ level the pool is almost only nets (the best rule players are about 1800) |
| `critic` | `full`: a centralised critic (the value net reads the full state; the player still the public view, `docs/public_view.md`). A start net's critic is replaced by a fresh one: add `vf_warmup` (e.g. 30) |

`vf_warmup`: up to that update only the critic learns and the policy stays as it is. An imitation start comes with a fresh
critic, whose first advantages are noise (plain PPO from `human_bc` lost about 400 Elo in 100 updates).

**Team play (2026-12-13, the cooperative agent; all off by default):**

| `args` key | What it does |
|---|---|
| `move_teacher`, `move_coef`, `move_decay`, `move_floor`, `move_free` | **off-ball imitation of a rule player**: every learner seat gets its own brain of the rule player `move_teacher` (e.g. `yaw_boateng`, a dribbler: as copies 315 px apart, open for a pass half the time), asked every decision from the seat's own team view; the net's move head is pulled towards its move (cross-entropy, weight `move_coef` fading to `move_floor` by `move_decay`) whenever the seat is not one of the `move_free` players of our team nearest the ball (`"1,2"`: 1 while we have the ball, 2 while defending). Shooting, dribbling, passing and the kick are never imitated. 9-direction heads only. The PPO log shows `ce_move`, `move_agree` (share of the rows where the net's likeliest move is the teacher's), `move_rows` (share of rows with a target) and `move_w`. **As a label it breaks the net** (2026-12-13, 2v2 from `nocall_1v1`): `move_coef` 1.0 inside the PPO clip, 1.0 and 0.1 with its own clip after it, all collapsed within 75-140 updates (points vs rules 2.98 -> 0.5-1.3, move entropy 0.3 -> 1.8): Adam takes a small steady pull at full step size. Use `w_follow` instead, or the soft copy (below) |
| `move_sgd`, `move_cap`, `move_last` | **soft copy** of the same off-ball moves (2026-12-14): `move_sgd` S applies the imitation as its own plain gradient step (gradient clipped to norm 1, times the `move_coef` weight, step size S) after the PPO step, outside Adam, so a small weight is a small step; `move_cap` C weights each row by min(1, C / its cross-entropy), so the rows where the net is sure of another move pull gently; `move_last` 1 trains only the actor's last layer on it, on detached features (as the call imitation). `move_anchor` A adds A x KL(start net || net) on the rows with no move target (the play on the ball). The PPO log adds `gradnorm_move`, `kl_anchor`. **So far a trade-off** (2026-12-14 smoke, 3v3 from Emeka Villa, 150 updates): copied strongly enough to spread (138 px), the net's play on the ball breaks (0.45-1.67 points vs rules); anchored enough to keep it, it still swarms (57-63 px) |
| `w_follow` | with `move_teacher`: the teacher's advice as a **reward** instead of a label: per decision, a learner with a teacher target earns `w_follow` x the cosine between its move and the teacher's (`w_follow` when both stand); a team-play term (on the `coop_adv` channel when it is on), so PPO takes the advice only where it pays. Holds (2.97 points vs rules, entropy 0.3-0.4) |
| `coop_adv`, `coop_gamma` | **team-play terms on their own advantage**: the spacing, chase, cover, open, back, box, corner and follow terms also go into a second reward channel with its own value head (kept in the `.train_state`, never in the net's file) and a short horizon (`coop_gamma` 0.9). That advantage is learned **only off the ball** (every learner but our player nearest it: the carrier is judged on the match alone), and its trajectory is **cut when a player reaches the ball or the episode ends**, valued there as if it played on off the ball. Each advantage is normalised on its own, main + `coop_adv` x team-play normalised again. The PPO log shows `vloss2`. Why each piece (3v3 smoke runs, 2026-12-13): over the whole team the channel paid *losing the ball* (the spacing penalty fires while we have it) and *not passing* (a pass ends the open term); uncut, it paid racing to the ball (the nearest pays no penalty); at weight 1.0 it beat the match in every variant (points vs rules 3.0 -> 0.8-2.0). With all three fixes, at 0.5, it holds the match (2.95-3.0); whether it moves the shape over a long run is batch `coop` |
| `scaffold`, `scaffold_hold`, `scaffold_end`, `scaffold_free` | **training wheels** (2026-12-14): with `move_teacher`, a share `scaffold` of the learner seats (drawn per episode, never in pickups) is *moved* by the rule player off the ball: its move and kick are played in place of the net's, while our `scaffold_free` players nearest the ball (`"1,1"`) stay the net's. The net learns no policy from those rows (an extra env column marks them; the PPO term and entropy are averaged over the net's own rows), only the value (a pass hands the passer to an off-ball state, which must be valued right). So the net learns to play on the ball with spread teammates, with no label on its moves. `scaffold_hold` / `scaffold_end`: the share stays until `scaffold_hold`, then falls linearly to 0 at `scaffold_end` (the hand-back; sent to the workers between rollouts). The PPO log shows `scaff_rows`; `tools/spread.py --scaffold yaw_boateng` measures a side as the scaffold trains it. Why: a side of the swarm leader on the ball and 2 Yaw Boateng off it holds against the swarm untrained (19-29-16 in 64 matches), but its net never passes to them: spreading pays only once the passer uses it, and no positional reward broke that loop |
| `chase_free` | `w_chase` charges a move towards the ball only when this many of our players or more are closer (default 1: only the nearest is free; 2: "one or two may go"). With `coop_adv` 1.0 and `chase_free` 1 the nets learned to avoid the ball (whoever comes second in a race pays): batch `coop` runs without `w_chase` |
| `cover_min` | `w_cover`: a goal-side player counts as the cover only this many px or more from the ball (default 0: anywhere in the lane). At 0 the nets on `coop_adv` farmed it by standing right behind the ball (3v3 smoke, 2026-12-13: 2+ at the ball 54% -> 87% in 100 updates); 100 matches `tools/spread.py`'s cover |
| `w_assist_goal` | a team bonus for a goal of ours after a completed pass (the engine's assist), in matches (the pass drill pays `w_team_goal`) |

Read the team play with `tools/spread.py` (a player id or a checkpoint's `.json`; `--vs PLAYER` plays copies against copies of
another player, e.g. the swarm leader): spacing, 2+ at the ball, players at the ball, open for a pass, a cover, passes, key passes,
assisted goals.

#### F. A role net: one seat of a fixed side (2026-12-15)
`"lineup"` names who sits where; `LEARN` is the net being trained, the others are player ids, `best:<run>` or a game model `.json`,
and play with their own brains. Seat 0 is the spot at our goal. There is no self-play and no pickup; only the learner's rows train.
```json
{"name": "my_keeper", "size": 3, "obs": "me+ball+ball_rel+goals+mates+opps+flags+clock+score", "act": "dirs9+kick",
 "start": "out_5v5/ckpt/yaw_keeper_w256.pt", "updates": 1000, "lr": 3e-4, "keep": "last", "regress": false, "diverge": false,
 "rewards": {"w_recv": 0, "w_open": 0, "w_key_pass": 0, "w_xa": 0, "w_goal_against": 1, "w_save": 2, "w_clear": 0.3, "w_zone": 0.02},
 "args": {"lineup": "LEARN,yaw_boateng,yaw_boateng", "events": "live", "zone": "keeper", "goal_for_end": 0.2, "hidden": 256,
          "opp_squads": "emeka_villa,enes_arrieta", "opp_squad_p": 0.5, "vf_warmup": 20, "workers_rule": 3, "workers_self": 0, "elo_pairs": 0}}
```
- The start: `python3 rl/clone.py --player yaw_boateng --seat 0 --out out_5v5/ckpt/yaw_keeper_w256.pt` clones a rule player's play in
  that seat into a net (a minute). A net trained alone hardly unlearns running to the ball. `--player` may be a trained net: the copy starts from its
  weights. `--outlet` teaches it one more thing, to walk to an open spot ahead of the ball once we have held it for a second (input `hold` added);
  `--mates a,b,c` names who sits in each seat.
- `python3 rl/widen.py --model X.pt --hidden 256 --out Y.pt` makes a net wider without changing its play.
- A side at a bigger size can start from the nets of a smaller one: `python3 rl/widen.py --model X.pt --from_size 3 --out Y.pt` sets the inputs
  of the players a 3v3 match does not have to zero (untrained, they are noise at 5v5). It plays the same at 3v3.
- `"zone"`: `keeper` (near our goal), `back` (behind the ball), `outlet` (behind it, but once we have held the ball for a
  second, with no touch of theirs, 100+ px ahead of it and 150-450 px from it). `outlet` needs the input block `hold` (how long one
  side has had the ball): without it the net cannot tell which of the two zones counts.
- `opp_squads`: copies of swarming nets as opponents; the rule teams alone hardly ever shoot at a good side.
- `"goal_for_end"` with `"goal_fade_from"` / `"goal_fade_to"`: the reward for scoring fades (works in any run).
- Judge the side, not the player: `python3 tools/spread.py --lineup A,B,C --vs emeka_villa --matches 64 --jobs 8`.

## 4. Queue it

```bash
python3 lab/lab.py queue validate ~/specs/my_xga.json      # "valid", the problems, and the settings it will train with
python3 lab/lab.py queue add ~/specs/my_xga.json            # at the end of the queue
python3 lab/lab.py queue add ~/specs/my_xga.json --position 1   # or next in line
```

Then make sure a runner is working (`lab.py status`; if not, `lab/run.sh`).

```bash
python3 lab/lab.py queue list                       # what is running and what waits
python3 lab/lab.py queue move my_xga --position 1   # move a queued run
python3 lab/lab.py queue cancel my_xga              # running: stops within 30 s; queued: parked in local/exp/parked/
```

The queue is the files in `local/exp/queue/`, run in file-name order. Finished specs move to `local/exp/done/`, broken ones to
`local/exp/failed/`. Every queue edit is logged in `local/exp/audit.jsonl`.

## 5. Watch it

The dashboard: **Now** shows the running run, its progress and its estimated Elo chart. A run's page (click it on **Runs**) has
the training health, the evaluations and the setup.

From the terminal:

```bash
python3 lab/lab.py status                   # update, ETA, stalled, thermal pause
python3 lab/lab.py estimates --run my_xga   # estimated Elo of each checked checkpoint (u0 = the start net)
python3 lab/lab.py run my_xga --tail 20     # everything about one run
tail -f local/exp/runner.log                      # what the runner is doing, line by line
```

What happens to a run:
1. The start net's Elo is estimated (update 0).
2. Training. Every `fast_every` updates it pauses for an **estimated Elo**: pickup matches with rated players until the
   estimate is within ±200.
3. It stops early if:
   - `regressed`: two Elo checks in a row clearly below the start net's (more than 2 standard errors);
   - `diverged`: training points against the rule bots under 70% of their start value (after 60 updates; only for a start
     net strong enough for the number to mean something);
   - `plateau`: only when the spec sets `plateau`;
   - `cancelled`: you cancelled it.
4. At the end: a full evaluation (behaviour, scouting; about 30 min), the best checkpoint is saved as `x_<run>_best`, becomes
   a **player** with a name, and is placed in the 5v5 ratings (pickups until its Elo is within ±200). Then its checkpoints are
   pruned: `_best` stays, plus the `.json` of the last checkpoint and of the one `_best` came from; every other checkpoint and
   every optimizer state (`.train_state`) goes (`lab/SETUP.md` "Checkpoints").
5. A short summary goes to **Telegram** (state, updates and hours, the player's Elo ± and agf / aga, the estimates from start to
   best to last, what runs next), and a message when the runner hits an error on a spec. Off until `local/telegram.json` holds a
   bot token and a chat id (`lab/SETUP.md` "Telegram"); `python3 lab/notify.py --test` checks it, `--run NAME --dry` prints a summary.

Cost today (MacBook Air M4): about 6 s per update at 5v5 while training, about 12 s per update counting the Elo checks. A 600-update
5v5 run takes about 2 hours, plus about an hour for the evaluation and placing.

## 6. Read the result

```bash
python3 lab/lab.py runs           # every run: state, stop reason, its player and Elo
python3 lab/lab.py players        # every run's player with its 5v5 Elo (lo / hi = the 95% interval)
python3 lab/lab.py metrics --run NAME   # how that player plays: goals, xG, passes, take-ons, saves ... per 90 s
```

Or the **Runs** and **Ranking** pages. How to read it (the full rules: AGENTS.md "Judge correctly"):

- A run is judged by **its player's squad Elo and player Elo** at its size (since 2026-12-12), each with `agf` / `aga` (goals scored / conceded per 90 s match, adjusted for the opponents): the **single Elo** (`elo`) comes from pickups with players near its level, the **squad Elo** (`squad_elo` in `lab.py runs`) from a team of copies of the player against other players' squads only. Separate scales: never compare one with the other.
  There is no "better / worse" verdict.
- Two runs differ only when their **95% intervals don't overlap**. With one seed, a difference under about 65 Elo is noise.
- A new player keeps settling as more matches are played (the web app refines in the background). Look again a day later.
- **Player Elo and team Elo are separate scales**: never compare a player's rating with a team's.
- The estimated Elo during training shows a trend (improving? breaking?), not a ranking.
- The run page's **Player** tab (or `lab.py metrics`) shows how the player plays against every player of its size: it explains a
  change of Elo, it does not rank runs.
- Points against the rule bots (training points, the full evaluation's league) saturate near 3: they're a health check, not a score.

## 7. Write it down (optional)

The notebook starts at [experiment_log.md](experiment_log.md) (where we stand, and a table of its files): read
[findings.md](notebook/findings.md) and [revisit.md](notebook/revisit.md) before planning runs; then append a short entry to the
current log, [log/04_engine3.md](notebook/log/04_engine3.md) (the question, the runs, the Elo and what you take from it; the
template is at its top), and update the lines of the other files it changes. If a reward term proved itself (or hurt), update [rewards.md](rewards.md). Then save the notes in git, from the
main checkout (the runs themselves, their specs and results stay in `local/` and are not pushed: `lab/SETUP.md` "What is not in git"):

```bash
cd ~/simple-soccer && git add docs && git commit -m "Notes: my_xga" && git push
```

Pushes of notes only don't run the tests. To find runs again later: `python3 lab/lab.py runs --where "w_xga > 0" --group seed`.

## 8. When something goes wrong

| What you see | What to do |
|---|---|
| `runner.active: false` with specs in the queue | the runner exited (queue done, reboot, crash): `lab/run.sh` |
| `stalled: true` | no training output for 15 min outside an evaluation: `tail -50 logs/runner.out` and `tail local/exp/runner.log`; stop and restart (`pkill -f lab/exp_runner.py`, then `lab/run.sh`), the run resumes |
| `thermal_cool` set | macOS reported heavy thermal pressure for 1 min: the run is on the efficiency cores (slower) until the pressure is moderate or below for 1 min. Not an error |
| `thermal_pause` set | the battery is above 35 °C (or the pressure reached trapping); it resumes on its own at 34 °C. Not an error |
| a spec landed in `local/exp/failed/` | `python3 lab/lab.py run NAME` shows `status.error` (and `local/exp/runner.log` the details); fix the spec, **give it a new name**, queue it again |
| `queue validate`: "unknown selfplay option" | a typo in `rewards` / `args`: check `python3 rl/selfplay.py --help` |
| `queue validate`: "name ... is already used" | names are unique forever: pick another |
| the run is slow | other work on the machine slows it (`ps -Ao pcpu,nice,command -r \| head`), and so does heat: `thermal` in `lab.py status` (from 1 macOS slows the CPU, at 2 the guard moves the run to the efficiency cores) |
| you want the machine quiet when idle | `touch local/refine_off` stops the background rating rounds (remove the file to resume) |

Never run `lab.py ladder archive` or `python3 -m elo archive` unless you really want to start every rating over.

## 9. Without the runner (advanced)

`rl/selfplay.py` can train directly. A run started that way is **not tracked**: no estimated Elo, no early stop, no full
evaluation, no player, no rating, nothing on the dashboard. Use it only for a quick test. The trainer's own defaults
differ from the lab's (`lr 1e-4`, `rollout 128`, `workers_rule 8`, `workers_self 8`, `ckpt_every 100`, ball shaping on, no
`random_start`...), so pass the lab's values yourself. Every setting of a lab run is in `logs/x_<run>_config.json`. For example,
50 updates from the top team46 net with the lab's defaults and minimal rewards:

```bash
nice -n 15 python3 rl/selfplay.py --obs team --start out_5v5/ckpt/x_b256_lr1e4_s23_best.pt --tag test_by_hand \
  --updates 50 --lr 5e-5 --rollout 256 --minibatch 4096 --workers_rule 2 --workers_self 1 --envs_per_worker 16 \
  --learn_threads 2 --ckpt_every 25 --eval_every 0 --log_every 2 \
  --pass_individual 1 --w_recv 0.1 --w_open 0.003 --w_key_pass 0.25 --w_xa 2.5 --coop_cap 8 --random_start 0.6 \
  --w_wall 0.02 --shaping 0 \
  > logs/test_by_hand.out 2>&1 &
```

Checkpoints go to `out_5v5/ckpt/test_by_hand_u<N>.pt/.json`. To look at one:

```bash
python3 rl/eval_checkpoint.py --model out_5v5/ckpt/test_by_hand_u50.json --out logs/sp_eval/test_by_hand_u50.txt --mode scout   # style, ~2 min
python3 rl/eval_checkpoint.py --model out_5v5/ckpt/test_by_hand_u50.json --out logs/sp_eval/test_by_hand_u50.txt                # full, ~30 min
```

Stop the runner first (`pkill -f lab/exp_runner.py`), so the two don't fight over the CPU. To get a rating, queue the same
thing as a spec instead.
