# RL training (Python PPO on the match core)

Training and evaluation of the net teams. Everything runs on the Python match core (`soccer/`: `soccer.game` builds the matches), no Godot. The experiment
pipeline that runs these scripts unattended (queue, runner, dashboard) is in [`lab/`](../lab/README.md).

A net is a **player** (`data/players`, kind `net`): in a match every seat it fills runs its own copy of it and decides alone, from
the public view only (`docs/public_view.md`). Training plays one net in all 5 seats of the learner team (shared weights, one
observation per player); there is no keeper role and no formation, so whatever roles appear are learned, not scripted.
The older nets (RL Team 1-5 and every 46 / 54-input net) have 10 outputs and make no calls: they play only 5v5, and their
teammates never hear a call from them. Only `slots` nets (76 inputs, 15 outputs; phase D below) hear and make calls.
The actor has the game-model layout (`[n_in, h, h, 10]`: 9 move logits + 1 kick logit) and is exported as game model JSON; the match core (`soccer/ai/nets/net.py`) plays it as is.
Four observation layouts exist (`team`, `rank`, `legacy` below; `slots` in the next section; `selfplay.py --obs`, `env.py` config `obs`, chosen by the net's input size in `soccer/ai/nets/obs.py` `features_for`):
- **`team` (46 numbers, default for new runs, no player ID):** me (position and speed), my 4 teammates nearest first, the 5 opponents nearest first, the ball (position and speed),
  kickoff on (0/1), goal celebration on (0/1). Positions are scaled by the pitch, speeds by 5, the pitch is mirrored so the team attacks to the right. Sorting by distance instead of by
  slot keeps a player from knowing a "role": it acts on the situation (see `features_team` in `soccer/ai/nets/obs.py`).
- **`rank` (56 numbers):** `team` followed by each player's rank (by distance to the ball and by depth: role-free, `features_rank`); 5v5 only.
- **`legacy` (54 numbers):** me first, ball, the 4 teammates and 5 opponents in slot order, ball and opponent goal relative to me, and a one-hot of the player's slot. The first RL teams (RL Team 1-5) use it.
- **Blocks (user, 2026-12-05):** `--obs` can be any combination of `me`, `ball`, `ball_rel`, `goals`, `mates`, `calls`, `opps`, `flags`, `clock`, `score` (and the relative `vel`, `ball_vec`, `walls`, `pitch`, `mates_rel`, `opps_rel`: `REL_LAYOUT`, no absolute coordinate; `--pitches arena,big` draws a pitch per episode) joined by `+` (`soccer/ai/nets/obs.py` `BLOCKS`;
  a block layout plays every size, its name is in the net file), and `--act` any heads (`soccer/ai/nets/heads.py`): `dirs9` (9 directions) or `stick` (a 2-D Normal: any direction, any speed up to
  full), `kick`, optionally `call`. The environment's `obs` may join several layouts with `|` (a teacher or opponent that reads another layout gets its own columns); its `act` sets what `step()` reads.
  `docs/training_guide.md` section 2 has the tables.

- `env.py`: the environment (episodes, random starts, every reward term) on the match core (`soccer/`); no Godot.
  Started as an exact copy of the earlier Godot environment; `tests/test_env.py` guards it.
- `client.py`: vector env over N worker processes (several envs each). `agent.py`: the net (actor + critic) and its export
  to game JSON. Training is `selfplay.py` (below); its options are in `selfplay_args.py`.
- `evaluate.py league_eval`: plays a model against all 16 teams on both sides (full matches, all cores) and
  writes `teams_info.json` (strengths, tiers, 4 held-out teams that are never trained against).

The first RL teams were trained from scratch with a curriculum (empty goal -> rule-based keeper -> full matches against weak /
average / strong teams, `rl/ppo.py`); every run since continues from a trained net, so that trainer was removed (2026-11-21,
it is in the git history).

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[train]'    # once (README top); then source .venv/bin/activate
python3 rl/evaluate.py league_eval --model res://data/models/rl_5v5_arena_v5.json --games 2
```

## Every team size, with calls: the curriculum (phase D)

The **`slots`** observation (76 numbers, `soccer/ai/nets/obs.py` `features_slots`, built from the public view) fits every size from
1v0 to 5v5: me; 4 teammate slots nearest first (position and speed, *on the pitch*, its **call**: 5 one-hot, `soccer.core.public.INTENTS`);
5 opponent slots nearest first (position and speed, *on the pitch*); the ball; kickoff on, *our* kickoff, goal celebration. A slot
nobody fills is zeros with *on the pitch* 0, so one net plays every size and a stage's weights carry over to the next one.
A net trained on it has **15 outputs** (9 moves, kick, 5 call logits) and calls to its teammates every decision; its file says
`"obs": "slots76"`. Calls are unrewarded by default; `--w_call_pass` pays passer and receiver when a pass answers a truthful
`open` / `run` call, and `--ent_call` sets the call head's own entropy bonus (2026-11-29). `--call_coef` / `--call_decay` add call imitation: the
call head learns the call its seat's rule player would make from the same public view (the env keeps that brain and asks it
every decision; it does not drive the player), fading out by `--call_decay`. `--opp_elo_sigma S` picks the rule-team opponents
by Elo level (every placed team of the size, weighted by closeness to the net's rating; `rl/opponents.py`), `--mix_seats P`
makes that share of matches mixed: the net plays 1..size-1 seats of a random team, that team's own players the rest. The older 46-input nets stay 5v5 only and
call nothing.

`selfplay.py --obs slots --size N [--opp_mode none] [--start scratch]` trains at any size: against the rule teams (the first N
of each line-up) and self-play snapshots, or on an empty pitch (`--opp_mode none`: first-goal episodes from random starts,
the 1v0 stage). `--start scratch` starts from a fresh net.

The runner trains a whole **curriculum** from one spec (`lab.py queue add`, `lab/tracker.py` `expand`):

```json
{"name": "cur1", "updates": 600, "plateau": 3, "min_updates": 200, "args": {"elo_pairs": 12, "fast_every": 50, "fast_rules": 0},
 "stages": [{"size": 1, "opp": "none", "updates": 150, "plateau": 0}, {"size": 1}, {"size": 2}, {"size": 3}, {"size": 4}, {"size": 5}]}
```

becomes `cur1_1v0`, `cur1_1v1`, ..., `cur1_5v5`, each starting from the previous stage's best checkpoint (`"start":
"best:<run>"`; the first from scratch). A stage stops at its update budget or on a **plateau** (`plateau` estimated Elos in a row
without beating the best one by 25, after `min_updates`); its best checkpoint is the one with the highest estimated Elo at its
size, placed in that size's ratings. Only the 5v5 stage gets the full evaluation (behaviour, scouting).

## New observation, warm start by imitation (`rl/distill.py`)

A net with another observation cannot continue from an old checkpoint, so `distill.py` copies the old net into the new layout: the teacher plays (observation `both` from `env.py`
gives both layouts of every state), the student learns its move distribution, kick probability and value estimate, then **DAgger rounds** let the student play and the teacher label the states
the student really reaches (plain imitation alone gave a student that agreed 85% with the teacher but scored 0.9 instead of 2.9 league points per match).
`python3 rl/distill.py --teacher out_5v5/ckpt/jit8_best.pt --out team46_start --rounds 4` writes `out_5v5/team46_start.pt/.json`; start the run with `selfplay.py --obs team --start out_5v5/team46_start.pt`.
Any teacher into any student: `--obs` (a block layout too) and `--act` (e.g. `stick+kick`) choose the student; a stick student learns the teacher's 9 directions as the cross-entropy under its Normal
(its mean goes to the teacher's expected direction, `rl/agent.py` `teacher_loss`), so the same loss also keeps a stick net close to a 9-direction teacher during PPO.
Every net file carries its input size (`sizes[0]`), so nets of both layouts can play side by side (evaluation against RL Team 4 / 5 works unchanged).

## Self-play and cooperation fine-tuning

`selfplay.py` continues from a trained `.pt` (`--start`). Team 0 (the learner) plays full 90 s matches against two groups of
env workers: rule-based teams, and a Python-controlled opponent (slot 0 = frozen start model, other slots = past snapshots of
the learner, resampled every 20 updates). Checkpoints: `out_5v5/ckpt/<tag>_u<N>.json/.pt`.

```bash
# cooperation fine-tune (anti-farming settings used for the coop3 run)
python3 rl/selfplay.py --start out_5v5/ckpt/coop_u600.pt --tag coop3 --updates 1200 \
  --pass_individual 1 --w_recv 0.1 --w_open 0.003 --w_key_pass 0.15 --w_xa 1.5 --coop_cap 3 --w_keeper 0.006 --random_start 0.6 --eval_every 99999
python3 rl/evaluate.py behaviour_stats --model res://out_5v5/ckpt/coop3_u600.json   # jitter, passes, key passes, spacing, keeper distance
python3 rl/evaluate.py league_eval --model res://out_5v5/ckpt/coop3_u600.json --games 2
```

Reward terms (per agent, `env.py`): goals, ball/goal shaping, `--w_space` (spacing, only while our team has the ball), `--w_kick` (kick discipline),
`--pass_individual` with `--w_recv` / `--w_key_pass` / `--w_xa` (pass credit goes to the passer and receiver),
`--w_open` (standing open for the ball carrier), `--coop_cap` (max cooperation reward per match) and `--w_keeper`
(keeper straying from its goal). `--random_start P` starts a fraction P of the episodes from a completely random layout
(all 10 players incl. keepers and the ball anywhere, play on immediately) instead of a kickoff, to generalise over situations.
`--varied_kickoffs 1` makes every kickoff as in the Game: each team draws one of the size's formations (data/formations.json
"variants") and its players swap spots, so a slot no longer always starts on the same spot (off by default). Without the cap and the keeper term the policy learned to farm key passes and
shots (40+ key passes and 50+ shots per match, keeper 770 px from its goal): always check `behaviour_stats`, not just the league.
Results of the first teams: `docs/history/results_league_final.txt`, `docs/history/results_selfplay.txt`.

`--w_jitter W` penalises a move direction that turns by more than ~60 degrees between two decisions (anti-twitch: the earlier teams changed direction ~11 times per second, the rule bots ~2). It is unproven: check `behaviour_stats` (direction changes per second) on a checkpoint before relying on it.

## Running a training by hand

Normally a training is a spec in the lab's queue: the runner trains it, estimates its Elo, stops it when it breaks, evaluates it
and rates its player ([docs/training_guide.md](../docs/training_guide.md)). A bare `selfplay.py` run gets none of that (no
estimates, no player, no rating, nothing on the dashboard); use it for quick tests, with the lab's settings passed by hand
(the training guide's section 9 has a current command; `selfplay.py`'s own defaults are older and larger).

- The `.pt` checkpoints are not in git (`*.pt` is ignored). To start from a shipped model, convert its JSON (`data/models/*.json`: actor weights only, so the critic starts fresh and the first updates are noisy) into a `.pt` through `rl.agent.Agent` and `load_state_dict`.
- The limit is CPU, not memory (about 1.5 GB used): the Python loop steps all envs in turn. Rollouts use one torch thread (tiny batches; more threads only steal CPU from the env workers), the learning step `--learn_threads` (2 in the lab).
- Run training at low priority (`nice -n 15`) and stop the lab's runner first (`pkill -f lab/exp_runner.py`), so the two do not compete for the CPU.

History: the command of the `jit6` run (Nov 2026, the 54-input nets, before the lab's minimal reward set):

```bash
nice -n 15 python3 rl/selfplay.py --start out_5v5/ckpt/jit3_u50.pt --baseline out_5v5/rl_v5_start.pt --tag jit6 \
  --workers_rule 3 --workers_self 1 --envs_per_worker 16 --minibatch 4096 --ckpt_every 25 --log_every 2 \
  --pass_individual 1 --w_recv 0.1 --w_open 0.003 --w_key_pass 0.25 --w_xa 2.5 --coop_cap 8 --w_keeper 0.006 --random_start 0.6 --w_jitter 0.004 \
  > logs/jit6.out 2>&1 &
```

## Evaluation inside the run (`rl/eval_checkpoint.py`)

`selfplay.py --eval_every 100` (default; a multiple of `--ckpt_every`, 0 = never) runs a **complete evaluation of every Nth checkpoint** and **pauses training meanwhile**
(the env workers just wait), so the evaluation gets the whole CPU; the dashboard shows that an evaluation is running. Run in the background at the lowest priority
next to training it was starved: the same evaluation took hours instead of about half an hour. (The shorter **estimated Elo** every
`--fast_every` updates is different: since 2026-12-05 it plays next to the training, one at a time, and the trainer waits for the
last one before it ends; `logs/<tag>_eval_running.json` then says `"parallel": true`.) It writes `logs/sp_eval/<tag>_u<N>.txt` (only once it is complete; last line `DONE <seconds>`):
1. **League**: all 16 rule-based teams, both sides (`evaluate.py league_eval`): pts/match and goals per team, per tier, trained-against vs held-out teams. `--eval_games` (default 1 = 32 matches), `--eval_duration` (default 90 s per match; the shipped league numbers used 180 s).
2. **Behaviour** (`evaluate.py behaviour_stats`): direction changes/s (the anti-twitch metric), kick presses, spacing, keeper distance, passes and pass accuracy, key passes, shots, next to the same numbers for the rule bots.
3. **Head to head** (`evaluate.py h2h_eval`) against RL Team 4 and RL Team 5 (the previous shipped nets), both sides, `--eval_h2h_games` games per side (default 8: the rule-bot league saturates at about 3.0 points, so these two are what tells checkpoints apart; 6 matches gave a standard error of about 0.5).
4. **Sampling vs best move**: the same net playing its best move (`net_temperature` 0, `--greedy` in `evaluate.py`) instead of sampling, on every 2nd team (`--stride 2`, written with a `greedy ` prefix) plus the behaviour numbers. In the first test the net made about 2.4 direction changes/s when playing its best move against about 14 when sampling (rule bots about 2.2): the twitching comes from sampling, not from what the net has learned (short 10 s matches, to be confirmed on real evaluations).
5. **Heatmaps**: where each player slot and the ball spend their time (`HEAT` lines from `behaviour_stats`, team attacking to the right).
6. **Scouting** (`SCOUT` line from `behaviour_stats`, JSON): team shape in and out of possession by depth rank (who is really the deepest / most advanced player: with no
   fixed roles the slot means nothing), how often the goal is guarded or empty, pressing distance and PPDA, possession, field tilt, and located events (shots for and against
   with xG, completed passes between slots, tackles / interceptions / loose balls). The events come from `Match.log_events` (soccer/core/match.py) (off in games and training; on only here).
   `eval_checkpoint.py --mode scout` runs just this part (about 2 minutes) for any net, e.g. RL Team 4/5 as references. The scouting summary stays in the evaluation records (`lab.py evals`, `style`); the run page no longer has a tab for it.
Every league and head-to-head number carries its standard error (`se`, and `gd` / `gdse` for the goal difference per match; points per match are 3 / 1 / 0, so 32 matches give about +-0.2): a difference smaller than about two standard errors is noise,
the dashboard marks changes beyond noise between evaluations. The matches use fixed seeds, so every checkpoint plays the same kickoffs.
After each evaluation `eval_checkpoint.py` keeps the **best checkpoint** by league points (`out_5v5/ckpt/<tag>_best.json/.pt`, `logs/<tag>_best.json`).
`python3 rl/export_team.py --tag jit8 --number 6` turns it (or `--checkpoint jit8_u300`) into a playable "RL Team 6" (`data/models/rl_5v5_arena_v6.json`, `data/teams/rl_team_6.json`).
An evaluation that hangs is killed after 3 hours (`TIMEOUT` line) so it cannot block later evaluations.

All three load the nets in the evaluation's own worker processes (`--model` / `--a` / `--b` take game-model JSON files; numpy on one BLAS thread). Next to the text `--out` file, `eval_checkpoint.py` writes `<out>.json`: the same numbers as one record (what `lab/tracker.py` stores).
Cost with the CPU free: about 25-30 minutes with the defaults (a quick test with 20 s matches took 6 minutes). Run it by hand on any checkpoint:
`python3 rl/eval_checkpoint.py --model out_5v5/ckpt/x.json --out logs/sp_eval/x.txt [--games 1] [--duration 90] [--h2h_games 3]`.
Numbering across restarts: `--start_update N --updates TOTAL` continues a run (checkpoint names, logs and charts keep counting; append to the log with `>>`).
`selfplay.py` also writes `logs/<tag>_train.jsonl` (the progress line of every logged update as JSON: what the runner and the Lab read), `logs/<tag>_ppo.jsonl` (PPO health per update: critic explained variance, approx. KL, clip fraction, value loss, gradient norm, entropy of the move and kick heads;
shown on the dashboard's Training tab) and `logs/<tag>_config.json` (all its settings) at start, which the dashboard's Config tab reads, and `logs/<tag>_terms.jsonl` (one line per update:
what the reward was made of, per reward term, mean per agent-decision). The terms are accumulated in `env.py` (`_acc`) and read from the workers with the `T` command (`VecEnv.terms()`).

## Speed

`python3 tools/bench.py` measures the match core: sim ticks/s of rule-vs-rule matches and training-environment steps/s; `--save` / `--check` fingerprint the matches so a speed-up can prove it plays the same (docs/architecture.md "Speed").
