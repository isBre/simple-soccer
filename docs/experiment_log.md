# Experiment log (lab notebook)

What was tried, what came out, what we concluded, and what is still open. Raw results live on this machine, not in git
(`local/exp/`, the tracking database `local/lab.db`: `lab.py runs --where ... --group seed`, `lab.py query`; dashboard
`http://localhost:8080`).

**How to use this file.** The sections below the title are kept current. The Log keeps the dated entries, oldest first, and is
never rewritten.
- **Read first**: "Where we stand" (one screen), then "Standing decisions" (the user's; do not violate them without asking).
- **Before queuing runs**: read "Findings" (what is settled) and "Worth another look" (past results whose conditions changed).
- **After each review**:
  - append a Log entry (template at the end);
  - rewrite "Where we stand";
  - update the Findings and "Worth another look" lines it changes, with a link by date;
  - move rows in `docs/rewards.md` if a reward term's evidence changed.
- **Numbers**: compare them only within one era (see "Eras and scales"). Player Elo and team Elo are separate scales.

Contents: [Where we stand](#where-we-stand) · [Standing decisions](#standing-decisions) · [Findings](#findings-by-topic) ·
[Worth another look](#worth-another-look) · [Eras and scales](#eras-and-scales) · [Log](#log) · [Entry template](#entry-template)

## Where we stand
*(2026-12-08 11:00; rewritten at every review)*

**Best players.** Player Elo in random pickup sides at the size, this machine's ratings, engine 3.

| size | top net (run) | Elo [95%] | best rule player |
|---|---|---|---|
| 5v5 | Aroha Testa (`crit_boxx_s11`) | 2275 [2079-2472] | about 1790 |
| 5v5 | Driss Shala (`crit_marathon`) | 2258 [2122-2394] | |
| 5v5 | Szymon Svoboda (`top_critic`) | 2255 [2116-2393] | |
| 4v4 | Lotta Wolff (`spc3_s7_4v4`, before engine 3) | 1919 | Ruben Achterberg 1821 |
| 3v3 | Rocio Kavanagh (`s3_pk_s11`) | 1842 [1646-2039] | Lars Holm 1840 |
| 2v2 | Thanos Neumann (`s2_pk2`) | 1928 [1750-2106] | Albin Nordqvist 1745 |
| 1v1 | Zeki Chukwu (`s1_lr`) | 2399 [2218-2581] | Samuel Okoro 1888 |
| 1v1 | Ainhoa Duarte (`s1_pk2`) | 2382 | |

At 5v5 the 15 best nets lie within about 60 Elo of each other, with intervals of ±110-200.

**Best recipes.**
- **5v5, "crit"**:
  - start `out_5v5/ckpt/x_anchor_bigbatch_best.pt`;
  - obs `team` (46 inputs, net 46-128-128-10);
  - `critic full` with `vf_warmup` 30;
  - a constant KL pull of 0.05 to jit8 (`teacher out_5v5/ckpt/jit8_best.pt`, `kl_decay` 1e9);
  - lr 5e-5, rollout 256, 1200 updates;
  - the minimal rewards (with `w_wall` 0.02);
  - rule teams plus self-play.

  A run takes about 1.1 h with its estimates.
- **Small sizes, "slots pickup"**:
  - obs `slots` (76 inputs, 15 outputs), `opp rules`, started from the size's best net (`best:<run>`);
  - `w_space` 0.012, `space_ball` 0, `shaping` 0.5, `pickup` 0.5;
  - lr 3e-5 (1v1 also takes 6e-5 to 2e-4; 3v3 diverged at 6e-5);
  - 1000-1500 updates, 0.2-0.4 h.

**The plateau.**
- Since 2026-12-06 every strong-line 5v5 run has ended between 2050 and 2280.
- No change has moved the 5v5 line beyond seed noise: reward terms, width, inputs, opponents, learning rate, teacher, length or a
  second generation.
- The anchored nets sit near the teacher's level, and without the anchor the net breaks.
- At 1v1-3v3 the nets passed the rule players in the last two days.

**How noisy the numbers are.**
- A new 5v5 player's Elo carries ±150-200 at 400-800 games, and its first rating leans high. The kept checkpoint is the highest
  of 7-20 estimates of ±200 each.
- Seed twins at 5v5 differ by 100-200.
- The metric Elo is about ±50, but it only supports the Elo (see "Standing decisions").
- Read a run again a day later, and test a variant on 2-3 seeds.

**Running.** Batch 12 runs until about 22:30 (`local/exp/pending_e3/batch12`):
- free training: `free_min`, `free_goals`;
- rollout 512: `crit_b512*`;
- a league of today's nets: `crit_league*`;
- small sizes: `s4_pk`, `s2_pk3`, `s3_pk4`.

See the Log entry of 2026-12-08 11:00.

## Standing decisions
The user's decisions, grouped by subject; the date says when each was taken. Do not violate them without asking. Wording that a
later decision replaced is listed under "Superseded" at the end.

### Judging runs
- **Every run is a player; a run is judged by its player's Elo in random teams** (user, 2026-11-29; replaces the five-copies rating of
  2026-11-27 below): the best checkpoint of every finished run becomes a net player with a name of its own (`lab/players.py`,
  `origin.run`; `lab.py players sync` did the backfill), so the Runs page and the Players list are one thing. **Player Elo and team
  Elo are separate ratings**: a player's Elo comes only from pickup matches (random players in random sides; a side's expected
  result is the mean of its players' ratings, a win lifts the winners, a loss lowers the losers); a team's Elo comes only from its
  own team-vs-team matches and is never derived from its players. No more five-copy ratings (a team of one player five times is
  just a team). A player is a fifth of a 5v5 side, so ratings need far more matches (docs/ratings.md "How many games"). The
  estimate during training plays pickups too, until ±200 (`est_ci`, about 360 matches at 5v5 instead of 24); estimates before
  2026-11-29 are on another scale.
- **The metric Elo supports the Elo, it never judges** (user, 2026-12-06): a player's Elo predicted from its traced match metrics
  (`elo/metrics.py predicted`, docs/match_metrics.md "Metric Elo") is shown next to the Elo (CLI, /api/v1, Ranking page, run page) to
  read runs inside the plateau of strong nets, where the Elo's interval is wider than the players' spread. Runs are still judged by
  their player's Elo, goals scored and conceded; no run is ranked, stopped or promoted on the metric Elo alone.
- **Runs are judged by Elo, goals scored and goals conceded** (user, 2026-11-21): the Elo rating of the run's player (since
  2026-11-29: in random pickup sides, above) and its opponent-adjusted goals per match. No better / worse verdict: a finished run is
  placed and its rating settles as more matches are played. Points against the rule bots saturate near 3 and are kept only as a
  health check.
- **Ratings per machine and per size** (user, 2026-11-27; `docs/ratings.md`, `elo/`): every player and team has an Elo
  per team size from matches played on this machine, stored in `local/elo.db` (never pushed). (Until 2026-11-29: a player as five
  copies of itself, team = average of its players on the pitch + a small bonus; now two separate ratings, above.) The average
  rule-based player of a size is pinned at 1500. A clone runs `python3 -m elo init`
  once; the web app refines in the background. The old team ladder (`exp/ladder.jsonl`) is archived, not imported. Runs are judged
  by their 5v5 rating on the machine that rated them.

### Data and machine
- **This machine's data stays out of git** (user, 2026-12-05): experiments (`local/exp`), the players made from runs and their nets
  (`local/players`, `local/models`), the recorded play and the Moments labels (`local/recordings`, `local/data.db`), checkpoints and
  logs are never pushed; git holds code, docs (this notebook, `rewards.md`, `lab/schema.json`) and the starter nets the committed teams
  field. Runs are found and compared with the tracking database (`local/lab.db`, `lab.py runs --where ... --group seed`, `lab.py query`);
  `lab.py backup` copies the local data to a folder. History before 2026-12-05 keeps the old files in git. Checkpoints of a
  finished run: only `_best` (`.json` + `.pt`) and the `.json` of the last checkpoint and of the best's are kept; every other
  checkpoint and every `.train_state` is removed when the run is done (`lab/retention.py`, `lab/SETUP.md` "Checkpoints"; the older
  runs pruned the same day, 5.07 GB). Intermediate checkpoints of a finished run cannot be started from or evaluated again.
- **One machine** (user, 2026-11-28): the Raspberry Pi is retired (its services, watchdog and the sync are removed); one machine trains, evaluates, keeps the ratings and the results, serves the dashboard (`lab/SETUP.md`). The Pi's ratings database was not kept. Training stays on 3 workers (2 rule + 1 self-play), learning step on 2 threads, evaluation processes on 1 BLAS thread.

### Game rules and fairness
- **No fixed roles.** One net drives all 5 players; the observation has no player slot or ID, so roles must come from the situation (decided 2026-11-14).
- **Players and teams** (user, 2026-11-27; branch `game-players`, phase A): a **player** is a brain with a name (`data/players`: rule-based
  style + skill, Opus, or a net), every player has the same body; a **team** is an identity and a line-up of 5 players (no tactic, no formation: every player plays its own style), mixed
  line-ups allowed (`soccer/teams.py`, `soccer/ai/lineup.py`). **No keeper role** in the match (any player takes the kickoff, no saves,
  the rule AI picks a goal guard by situation from the formation's spots); **no shootouts**: a knockout draw is golden-goal overtime
  without a time limit. The old nets are players that only play 5v5 (46 / 54 inputs); the ladder's old team ratings no longer apply
  to the rule teams (their files changed). Next: phase B (game UI), C (local rating database, player and team Elo per size), D (55-number
  observation with on/off flags and whose kickoff, curriculum 1v0 -> 5v5 from scratch).
- **Fair information: every player sees the public view only** (user, 2026-11-27; `docs/public_view.md`, `soccer/ai/view.py`,
  enforced by `tests/test_view.py`). A player may use what a spectator could know (the ball and anonymous bodies with their last
  32 ticks, clock, score, overtime, state, kickoff, last touch, pitch, the public physics) and anything it computes from it; never
  the match engine or another team's inside (brain, plan, memory, random numbers, buttons). Players are anonymous: only your own
  skill is known (others are judged with the generic skill 70). No team tactics and no team brain (next decision). Every net
  observation is a function of the view. Opus 5.5 High was removed (it planned on a clone of the match).
- **Every player decides alone; teammates talk only through calls** (user, 2026-11-27; `soccer/ai/players/`, `soccer/ai/kit.py`,
  `docs/public_view.md`). No team brain: every agent (rule-based or net) decides from its team's view, and the only thing that
  passes between teammates is a call (`none`, `ball`, `open`, `run`, `cover`), which the opponents never hear (the nets of the
  next generation will make calls too, phase D). Rule-based players are ten archetypes with their own algorithms on a shared
  base and toolkit, not styles; the Rule Based League teams are line-ups of five different archetypes (88 rule players).
  **New baseline**: every evaluation against rule teams before this date (league points, `full/g1/d90`, the tiers of
  `rl/teams_info.json`) was played against the old team-brain bots and is not comparable; `elo.ENGINE` = 2 (ratings start over:
  `python3 -m elo init` on every machine).

### Inputs and outputs
- **Observation `team` (46 numbers):** me, my 4 teammates nearest first, the 5 opponents nearest first, the ball (positions and velocities,
  normalised), a kickoff flag and a goal-celebration flag. No goal positions, no "ball relative to me", no score, no time.
- **Role-free derived observation features are allowed** (user yes, 2026-11-21): observation `rank` (56 numbers) = `team` + for me and my
  4 teammates (nearest first) the rank in our team by distance to the ball and by depth (`soccer/ai/nets.py` `ranks`). No slot, no fixed role.
  `team` stays the default; nets with 56 inputs pick the rank observation automatically everywhere (`features_for`).
- **Phase D: one observation for every size, nets that call, a curriculum from scratch** (user, 2026-11-27; rl/README.md
  "Every team size, with calls"). Observation `slots` (76 numbers: me, 4 teammate slots with an on-the-pitch flag and their call,
  5 opponent slots with the flag, ball, kickoff on / ours, celebration), a function of the public view; the net has 15 outputs
  (moves, kick, 5 calls). New nets train 1v0 -> 1v1 -> ... -> 5v5 from scratch, each stage from the
  previous one's best checkpoint, judged by the estimated Elo at the stage's size; a stage stops on its budget or a plateau.
- **Inputs and outputs are picked per run** (user, 2026-12-05: "we can pick different options for training"): `obs` may be any
  combination of observation blocks (`me`, `ball`, `ball_rel`, `goals`, `mates`, `calls`, `opps`, `flags`, `clock`, `score`; all
  functions of the public view, a block layout plays every size) and `act` any heads (`dirs9` or `stick`, `kick`, optional
  `call`). A **stick** may walk slower than full speed, and so may a person's controller (the server keeps how far the stick is
  pushed; the keyboard is unchanged). Calls no longer come with the slots observation only. **A centralised critic is allowed**
  as an option (`--critic full`, training only, never a net's input; `docs/public_view.md`). Ratings identify a player by what its
  brain uses (kind, algorithm, settings with skill, a net's model), not the file's bytes (user, 2026-12-05, from the
  player-style work: a description or name edit no longer starts the ratings over).

### Rewards
- **Reward terms come back one at a time** on top of the minimal set, each as its own experiment (2026-11-16; judged by the Elo since 2026-11-21).
  Minimal set: goals, passing (progressive / ok / failed, individual credit, receive, key pass, xA), cooperation (capped at 8/match),
  "open for a pass", spacing **only while our team has the ball**, kick discipline. Off: shaping, twitching, keeper-far, too-far-from-ball,
  xG for/against, win/draw bonus, tackles, goal-side, opponent-in-our-half, compactness.
- **w_wall 0.02 is in the default reward set** (user yes, 2026-11-18; earlier runs and the specs of `persist_*` keep 0 so their controls stay valid). Full reward register with evidence: `docs/rewards.md`.
- **No hand-made positioning terms for defence or the keeper** (goal-line cover, keeper position): the user wants the net to find its own
  solution, e.g. high pressing without a keeper (2026-11-16).
- **Communication is rewarded** (user, 2026-11-29: "we should reward the communication"; replaces Phase D's "calls carry no
  reward"). The curriculum nets bunched (teammates 81 px apart vs about 405 px for the rule players) and their calls stayed
  near random (call entropy 1.55 of 1.61). New options, all off by default: `w_call_pass` (passer and receiver of a completed pass
  whose receiver was calling for it when the pass was kicked, and truthfully: `open` and unmarked, or `run` and going forward; inside `coop_cap`),
  `ent_call` (the call head's own entropy bonus; 0 lets calls settle) and `space_ball` (0: the spacing penalty also counts the
  clump around the ball, leaving out only our ball carrier; still only while we have the ball). Evaluations now store
  `nn_dist_px`, `close_pairs`, `calls_pct`, `pass_to_caller_pct` and `mates_calling_pct` (the receiver's call / every teammate's call at the
  pass kick: rule players 60-80% vs 49-50%, the control net 28% vs 32%, i.e. no preference).
  **Call imitation** (user, 2026-11-29, after the overnight runs: "spacing, then calls"): `--call_coef` / `--call_decay` teach the
  call head the call its seat's rule player would make. The teacher decides from the same public view of its team (the
  fair-information rule holds) and only answers what it would call; it does not drive the player.

### Training defaults and situations
- **Rollout 256 is the training default** (user yes, 2026-11-24, after `anchor_bigbatch*` / `anchor_batch512*`: about +36 Elo and a
  smaller seed spread over 3 seeds). Runs started earlier keep 128 on a resume and in the dashboard (`lab/tracker.py` `ROLLOUT_ON`,
  `defaults_for`). The plain controls `anchor_wall_repro` / `_s11` / `_s23` / `_s31` are rollout 128; the `anchor_bigbatch*` runs are
  the controls of the new default.
- **Learning rate 5e-5** with a 30-update warm-up after every (re)start. 3e-4 and 1e-4 runs drifted away from the warm start.
- **Code review of 2026-12-05** (user yes to each): (1) **engine 3**: one bump for every change of play (whole-tick clock, no bot
  decisions in the goal celebration, history reset after random layouts and puzzles, a person's kick kind, deflected-shot stats,
  team recoveries, knockouts decided by lot after 30 min of golden goal), goldens re-recorded once; results of engine 2 no longer
  count, so the ratings are rebuilt (`python3 -m elo init`, the user runs it). (2) **The end of a match is a cut-off for the net**
  (it sees no clock): `bootstrap_end 1` from 2026-12-05 (`lab/tracker.py` `BOOTSTRAP_ON`; earlier runs keep 0 on a resume);
  `clip_split` (actor / critic clipped separately) is opt-in. (3) **The estimated Elo plays next to the training** instead of
  pausing it (it was about 19% of a run's time); worker counts unchanged. Runs before and after the cutover differ in these
  three ways: compare them only with that in mind.
- **Training situations** (user, 2026-11-29: nets should train in normal matches against random teams by Elo level, from
  random positions, and as single players of a random team). Random positions were already in (`random_start` 0.6). New, off
  by default: `--opp_elo_sigma` (the rule-team opponents are every placed team of the size in this machine's ratings, weighted
  by closeness to the net's own Elo, `rl/opponents.py`; held-out and user-built teams excluded; before: a uniform draw from 16
  teams by stale tiers) and `--mix_seats` (that share of rule-group matches: the net plays 1..size-1 random seats of a random
  team, its own players the others, which train nothing but call and move as in a match). Pickups (`--pickup`, 2026-12-06): the
  pool stays near the net's level (user: "keep it near-level").
- **Small sizes in the queue** (user, 2026-12-06: "we should train some 1v1 2v2 and 3v3 sometimes as well"): every batch mixes
  small-size runs between the 5v5 runs.

### Superseded
| was | since | replaced by |
|---|---|---|
| Runs judged by league points against the 16 rule teams, full evaluations, paired verdicts | 2026-11-21 | Elo and goals (above) |
| Reward terms "judged by a full evaluation" | 2026-11-21 | by the run's player Elo |
| A player rated as five copies of itself; team = average of its players | 2026-11-29 | separate player and team Elo |
| The Raspberry Pi trains, the Mac helps | 2026-11-28 | one machine |
| Phase D: calls carry no reward | 2026-11-29 | communication is rewarded |
| Engine 2 ratings and evaluations | 2026-12-05 | engine 3 (everything re-rated) |

## Findings by topic
Each line gives a claim, its **status**, the evidence and the Log date.
- **Established**: shown over seeds or repeatedly.
- **Likely**: consistent but inside the intervals.
- **Refuted**: tried, no gain.
- **Open**: not tested yet.

### Evaluation and noise
- League points against the rule teams saturate near 3 and cannot rank nets. **Established** (2026-11-17 to 11-21).
- One recipe over seeds spreads about 65 Elo at rollout 128 (team ladder) and sd 10 at rollout 256 (2026-11-23, 11-24). In today's
  pickup Elo, seed twins differ by 100-200 (`crit_marathon` 2258 / 2094, `tchr_top` 2226 / 2180 / 2130). Test every variant on 2-3
  seeds. **Established**.
- A finished run keeps the checkpoint with the highest of 7-20 noisy estimates (±200 each), so a new player's first rating leans high.
  Read it again after it settles. **Established** (2026-11-26, 12-07).
- At 5v5 the estimate curves of the strong line are flat within ±150: they show a break, not a small gain. **Established**.
- The metric Elo predicts the Elo (leave-one-out R² 0.97 at 5v5, ±~50). It supports the Elo and never judges. **Established**
  (2026-12-06).

### The teacher anchor (KL to jit8)
- Without a pull to jit8 the net declines or diverges. **Established**. Evidence:
  - `minimal`, `wall` and `strong_opponents` (2026-11-17);
  - `anchor_long` after its fade (11-23);
  - `human_ppo_free` and the human anchors (12-02);
  - `crit_box_free`, which diverged at u610 just after its pull reached 0, with `kl_teacher` 0.33 -> 1.6 (12-08).

  Every one of these runs kept the dense minimal rewards. Whether goals alone hold is **open** (batch 12: `free_min` vs `free_goals`).
- A fade that reaches 0 exactly at the end of the run is safe (`b256_long`, `crit_marathon`). **Established**.
- A constant pull (0.15 or 0.05) gives no Elo over a fading one, concedes fewer goals and has no late decline. **Likely** (11-24, 12-06).
- The anchored nets end near the teacher's level. **Established**.
  - A stronger teacher (`tchr_top*`, pulled to `dist_team46`'s best: 2226 / 2180 / 2130) does not lift them.
  - Neither does pulling to the start net (`e3_selfanchor`).
- At 5v5 the pull outweighs the small reward terms: per decision, 0.05 x KL 0.35 ≈ 0.017 against +0.0014 for `w_box` 0.2. That is
  probably why no reward term changes the play of the strong line. **Likely** (12-08).
- A fading jit8 pull lifts a weak start: the imitation of the user gained +400 (`human_kick_t05`, `human_dual`, 12-03 / 12-04).
  **Established**.

### PPO step size, learning rate and batch
- At 5v5 keep lr 5e-5. **Established**.
  - 1e-4 gave no gain and a larger spread (11-25).
  - 1.5e-4 with the critic gave 1993 / 2143 against 2189 / 2227 (12-08).
- PPO steps are tiny: at 5v5 KL 0.0013 per update with a clip fraction of about 1%; at 1v1 about 0.0001 (12-07).
- Rollout 256 beats 128 (+36, seed sd 32 -> 10), and 512 gives +40 with sd 5 (11-24, rollout-128 line, no critic). **Established
  there; open with the critic** (batch 12: `crit_b512*`).
- At 1v1 a higher lr helps: 6e-5 (`s1_pk2`, 2382) and 2e-4 (`s1_lr`, 2399) against 3e-5 (`s1_pk`, 2031). At 3v3, 6e-5 diverged
  (`s3_pk2`); at 2v2, 1.5e-4 gave no gain. **Likely**.

### The critic
- The centralised critic (`critic full` + `vf_warmup` 30) holds most of the 5v5 top ten: `crit_k05` seeds 2189 / 2227 / 2200,
  `top_critic` 2255, `crit_marathon` 2258, against `e3_anchor` 2077 / 2135. Still inside the intervals. **Likely** worth +50-100
  (12-06, 12-07).

### Net width and inputs
- Width 256 gives no gain, tested twice: -39 (11-26), then 2098 / 2103 against 2040 / 2205 at 128 (12-07). **Refuted**.
- Rank features change nothing (11-21). **Refuted**.
- Distilled block layouts (12-06, 12-07):
  - goals, clock and score (`io_goalsclock`) score 2108, level with the control;
  - the plain block layout (`io_base`) 1899;
  - the stick head (`io_stick`) 1852.

  So the stick costs strength, and the inputs matter more than width. **Likely**.
- Today's role-free 46-input nets rate above the jit8 player (about 2130); the 65-Elo gap to jit8 of 11-26 is closed.
  **Established**.

### Opponents and training situations
- None of these moved the Elo, mostly under a KL of 0.15 (11-18 to 12-07). **Refuted**:
  - strong opponents with PFSP;
  - the worker mix;
  - a league of engine-2 nets (`e3_league`);
  - pickups (`e3_pickup*`, `*_pk`);
  - puzzles;
  - replays.
- Training points against the rule teams are 2.94 of 3, so the rule games teach little.
- A league of today's critic nets is **open** (batch 12: `crit_league*`).

### Generations and length
- Restarting the recipe from the best net does not stack. **Established** at 5v5.
  - `gen2*` ended below its start on every seed (11-26).
  - `gen3_cm` scored 2176 against its start `crit_marathon` at 2258 (12-08).
- At 1v1 `s1_pk3` (2157, settling) is below its start `s1_pk2` (2382).
- At 2v2 it did stack once: `s2_pk2` 1928 from `s2_pk_s11` 1785.
- Length adds nothing: 3000 updates equal 300 (11-26), and 2000 equal 1200 (`crit_marathon`). **Established**.

### Rewards (details in `docs/rewards.md`)
- Beyond the minimal set and `w_wall`, no reward term has gained Elo. **Refuted**:
  - `w_xga`, `w_corner`, `w_tackle`, `w_xg`, `w_win`;
  - `w_space_off` (two recipes, two seeds);
  - `w_box` (0.03-0.2);
  - imitation of the user on the ball as a constant loss.
- `w_wall` 0.02 halves wall time at no cost. **Established**.

### Imitation of the user
- Imitating all of the user's play reaches about 1650.
- Pulled to jit8 the imitation reaches about 2000 but twitches (14-16 direction changes per second; the user about 3).
- On-ball imitation as a loss costs strength in proportion to its weight (12-06).
- A human pull on a strong net breaks it (12-02).

**Closed** unless a new idea comes up.

### Calls
- Calls lose their randomness but gain no meaning.
- Imitating the rule players' calls gives them some meaning while it trains, but the passer stops using it (11-29, 11-30).
- **Open, parked**.

### Spacing and positioning
- The slots nets' bunching came with the curriculum. Spacing from the 4v4 stage at lr 3e-5 spreads the team by 20-35% at 5v5
  (11-30). **Established** for slots.
- Nobody waits in front of goal for the tap-in (`tools/box_presence.py`, 12-07 / 12-08). **Established** under the pull; **open**
  without it.
  - The 5v5 nets have the ball wide in the final third for 38-45% of their possession, and someone is in front of goal only 2-5% of
    that time. The rule players manage 64%.
  - `w_box` at 0.03-0.2 does not change it under the jit8 pull.

### Small sizes
- With the slots-pickup recipe the nets lead every size from 1v1 to 4v4 (see "Where we stand").
- A small run takes 0.2-0.4 h, and pickups work at every size (12-06 to 12-08). **Established**.

### Speed and machine
- Estimates on the performance cores (12-04) and training on all cores under the thermal guard (12-06) bring a 5v5 update to about
  2.3-3 s including estimates.

## Worth another look
Past results whose conditions have changed since, each with the run that tests it. Update this list at every review. **Before
queuing a batch, check it.**

| idea | first result (when, under what) | what changed since | test | status |
|---|---|---|---|---|
| Rollout 512 | +40 Elo, seed sd 5 (2026-11-24; rollout-128 line, no critic, team ladder) | critic, engine 3, pickup Elo; seed twins now 100-200 apart | `crit_b512`, `crit_b512_s11` (600 updates = the samples of 1200 x 256) | queued, batch 12 |
| Training without the anchor | declines every time (11-17, 11-23, 12-02, 12-08) | the critic (explained variance 0.96); never tried without the dense rewards ("a loss problem, not a reward term" was assumed) | `free_min` vs `free_goals` (goals and the time cost only) | queued, batch 12 |
| Strong opponents / league | no gain (11-18 `persist_mix`; 12-06 `e3_league`: engine-2 nets, KL 0.15, 600 updates) | training against the rule teams is saturated (2.94 / 3); the league now holds the critic nets (~2250) | `crit_league`, `crit_league_s11` (`league` 8) | queued, batch 12 |
| `w_box` without the pull | 0.03-0.2 change nothing under the pull (12-07, 12-08) | waits for the free-training test; `crit_box_free` (fading pull) diverged | `w_box` on whichever free recipe holds | blocked |
| A curriculum up to 5v5 from today's small-size leaders | slots 5v5 nets about 1400-1650 (11-30, engine 2, no pickups) | nets now lead 1v1-4v4 with pickups | `s4_pk`, then a 5v5 stage on slots | later |
| `w_jitter` for a calmer style | 11 -> 2 direction changes/s on the 54 net; `e3_klconst` (with it) 2140, level | style, not strength | a jitter run on the crit recipe | low priority |

Closed, because the result repeated under the new conditions:
- width (twice);
- a second generation (twice);
- a higher lr at 5v5 (three times);
- the extra reward terms (seven);
- imitating the user's keys.

## Eras and scales
Numbers from different eras are on different scales; compare them only within one era.

| dates | runs judged by | where / what | headline |
|---|---|---|---|
| 2026-11-14 – 11-20 | league points against 16 rule teams (3 = always win; mean ± se), head-to-head against RL Team 4 / 5. Full evaluation: 32 matches of 90 s; fast check: 24 matches of 60 s against every third team, comparable only with other fast checks | the Pi, Godot core, then the Python core (11-18) | minimal set plus the jit8 KL anchor; every 46-input net ends near 2.9 points |
| 11-21 – 11-26 | Elo in the team ladder (five copies of a net), opponent-adjusted goals | the Mac's ladder; it moved by about 30 Elo each evening | rollout 256 (+36) is the only gain; the 46-input line sits about 65 below jit8 |
| 11-27 – 11-28 | Elo per size, a player as five copies, engine 2 | `local/elo.db` | players and teams; phase D curriculum (slots); lr 3e-5 at 5v5 |
| 11-29 – 12-05 | player Elo in random pickup sides, engine 2 | ratings rebuilt 11-29 | every run is a player; spacing curricula, calls, imitation of the user, human starts |
| 12-05 – now | player Elo in pickups, engine 3; metric Elo from 12-06 | ratings rebuilt 12-05 | critic, pickups, small sizes; the 5v5 plateau about 2200; nets lead 1v1-4v4 |

## Log
Dated entries, oldest first. A **Review** reads finished runs; a **Note** records a change, a measurement or a queue. Each entry
gives the user's words, the runs, what they show and what was queued.

### Note 2026-11-16: history before the pipeline, and the conclusions of that day
| Run | What | Result |
|---|---|---|
| RL Team 1-5 | 54-number observation with player slot (`legacy`). Team 3: self-play u500; Team 4: cooperation fine-tune (key passes, xA, open); Team 5: anti-farming coop + keeper-home + 60% random starts | Team 3 2.97, Team 4 3.00, all near the 3.0 ceiling of the rule league |
| jit7 / jit8 | anti-twitch work on the 54-number net (jitter penalty, then lr 3e-4) | `jit8_u200`: **2.94 ± 0.06**, conceded 0.03, beats RL Team 4 (1.67 pts h2h) and RL Team 5 (2.17) |
| distillation | 54 -> 46 numbers: imitation of jit8 by a fresh 46-input net, then 4 DAgger rounds (`rl/distill.py`, `out_5v5/team46_start`) | move agreement 86%, kick 99%; short 30 s check 2.19 ± 0.17. Plain imitation without DAgger: 0.88 |
| t46 | 46 numbers from team46_start, **full reward mix** (xG, xGA, win/draw, tackles, goal-side, opp-half, compact, far), lr 3e-4 | u100 1.19 ± 0.23, u200 1.16; conceded 1.22. Pi froze at u254 |
| t47 | same mix, lr 1e-4; from u100 heavier goal-side 0.01 / compact 0.008 | u100 1.88 ± 0.23 -> u200 1.19 (heavier terms) -> reverted -> u200 1.53, u400 **0.66**, idle 26%. Steady decline. Pi froze at u492 |
| t48 | 46 numbers from team46_start, **minimal reward set**, lr 5e-5 | u100 **2.25 ± 0.20**, conceded 0.75; best move 2.69, conceded 0.19. h2h RL4 0.38, RL5 0.00 |

**Conclusions so far (2026-11-16)**
1. The full reward mix made the 46-number net steadily worse (t46, t47); the minimal set at a small learning rate kept and improved it (t48).
   Which of the new terms hurts is not known yet: that is what the queue measures.
2. **The 46-number line is still far below the old 54-number jit8** (2.25 vs 2.94, and it loses clearly to RL Team 4/5 head to head).
   Closing this gap is the main open problem. Candidates: more DAgger rounds / longer distillation, a larger net, or features the role-free
   observation lost (the net cannot tell its own role, so it may need more training to learn situational roles).
3. Sampling noise matters a lot: best-move play concedes far less (t48: 0.19 vs 0.75) and twitches like the rule bots (2.2 direction changes/s vs 11).
4. Two identical evaluations can differ by about 2 standard errors only by chance; read verdicts with that in mind. Experiment `minimal`
   (control) measures the pipeline's own noise floor.

### Note 2026-11-16: the Pi freezes (2026-11-14 and 2026-11-16)
The Pi became unreachable with the fan still running (frozen, not a power cut), no kernel message. Before both freezes training slowed
25-60x (a learning step took 622 s instead of 11). Found and fixed: the venv's numpy (OpenBLAS) started 28 busy threads per net server and
starved the simulation; the learning step used 4 torch threads next to the Godot workers. Now: BLAS 1 thread, learn 2 threads, hardware
watchdog (reboot after 15 s frozen), the runner resumes after a reboot, `logs/health.log` records the state every 10 s.
Not proven that this was the cause: if it freezes again, read the last lines of the health log first.

### Note 2026-11-16: experiment queue
All from `t48_u100`, 300 updates, lr 5e-5, minimal set plus one term: 01 minimal (control), 02 win_draw, 03 xga, 04 goalside, 05 compact,
06 far, 07 xg, 08 tackle. Baseline `start:t48_u100`: full 2.25 ± 0.20, fast 1.42 ± 0.24.

### Note 2026-11-16 (evening): changes to the pipeline
Four reviews of the pipeline (RL, scouting, UI, agent interface) led to: per-match evaluation records and paired comparisons within one
protocol, provenance (git commit, checkpoint hash), faithful resumes (optimizer + opponent pool saved, frozen benchmark pinned to the
start net), the agent CLI `rl/lab.py` + `/api/v1` + `AGENTS.md`, a redesigned dashboard with a scouting tab, and a new queue:
- The RL review judged the one-term-at-a-time reward queue underpowered (300 updates at lr 5e-5 barely move the policy; a full evaluation
  only detects differences of about 0.7 points). The reward arms are parked in `exp/parked/` (xga first when they come back).
- New queue: `minimal` (running) -> `control_seed11` (noise floor) -> `kickstart` (KL to the jit8 teacher, decaying, lr 1e-4) ->
  `strong_opponents` (jit8 / RL4 / RL5 in the self-play slots, PFSP) -> `control_long` (1000 updates).
- Still to try: a wider net (256) distilled from jit8 (`distill.py --hidden 256`), then kickstarted.

### Note 2026-11-16: wall term (requested by the user)
Players were seen pressed against the arena's outer wall. Measured with the new scouting number `at_wall_pct`: the start net (t48_u100)
spends **20.8%** of each player's time pressed against the wall. New term `w_wall` (rl_env.gd): a penalty per decision for a player at the
wall for 2+ decisions in a row. Queued first as experiment `wall` (0.005, minimal set, 300 updates, judged against the `minimal` control).

### Review 2026-11-17 02:20: `minimal` and `wall` (both stopped "diverged", no full evaluation)
- `minimal` (control, minimal set, lr 5e-5, seed 7): fast checks 1.79 (u50), 1.42 (u100), 1.12 (u150), 0.67 ± 0.17 (u200, z -2.6 vs start, GD -0.54, conceded 0.88). Training points 1.53 -> 1.07; stopped at u242 as diverged. h2h vs the start net 1.0 ± 0.31 at u200.
- `wall` (minimal + w_wall 0.005): fast 1.58, 1.50, 0.96 (u150, z -1.4); training points 2.05 -> 1.35; stopped at u194. Same decline as the control, so the wall term is neither shown to help nor to hurt; the wall metric was not measured because no full evaluation ran.
- Meaning: pure PPO with the minimal rewards degrades the 46-number start net even at lr 5e-5 (two independent runs, the same slope). The reward terms are not the cause of the decline; the learning signal itself (self-play plus rule bots, no anchor) drifts away from the distilled policy. Plain "more training" is therefore the wrong lever; an anchor is needed.
- Queue decision: cancelled `control_seed11` (a third degrading control adds little; moved to exp/parked). `kickstart` (KL to the jit8 teacher, decaying) now runs next, then `strong_opponents`, then `control_long`. The `wall` term should be re-tested on top of whatever anchor works (standing decision: one term at a time).

### Review 2026-11-17 10:20: `kickstart` (600 updates, lr 1e-4, KL to jit8 teacher 0.5 decaying to 0 at u600)
- Full evaluation u600: **2.81 ± 0.10**, goal difference +2.12, conceded 0.16 (greedy 2.88). Start net `t48_u100`: 2.25 ± 0.20, GD +0.87, conceded 0.75. Difference +0.56 ± 0.22, z 2.5, p 0.012, GD z 3.3: verdict **better** (unpaired vs the baseline). u50 (best fast check) 2.75 ± 0.12, so most of the gain came early and then held while the KL weight faded to zero (no drift once the anchor was gone, unlike `minimal`/`wall`).
- h2h: vs start net 1.81 (GD +0.88); vs RL Team 4 0.56 (GD -0.81), vs RL Team 5 0.31 (GD -1.56). Still clearly behind the old strong nets (jit8: 1.67 / 2.17 vs RL4 / RL5), so the 46-vs-54 gap against strong opponents is not closed; vs rule bots it nearly is (2.81 vs 2.94).
- Behaviour: 12.9 direction changes/s (still twitchy, rule bots ~2), idle 3%, 24.8 passes and 8.6 shots per match, key passes 3.75, xA 1.17 (start net had far fewer shots).
- Meaning: an anchor fixes the decline and lifts league points; rule-bot saturation limits what the league can show, so progress now has to be read from h2h and goal difference.
- Queue: `strong_opponents` (jit8 / RL4 / RL5 in self-play slots with PFSP) is running: it targets exactly the remaining weakness. `control_long` stays after it. Idea for later: `strong_opponents` started from `kickstart_u600`, then the `wall` term on top of the best line.

### Review 2026-11-17 12:20: `strong_opponents` (unanchored, jit8/RL4/RL5 opponents + PFSP, from t48_u100)
- Stopped as diverged at u194: fast 1.29 at u150 (z -0.4 vs start), h2h vs start 0.88; training points 1.88 -> 1.29. No full evaluation.
- Meaning: the third unanchored run (after `minimal`, `wall`) that declines; kickstarting is the only thing that kept the net stable. Strong opponents are not a cure without an anchor.
- Queue: cancelled `control_long` (1000 unanchored updates would be ~8 h on the same decline). Added `kickstart_strong`: from `x_kickstart_u600` (2.81), strong opponents + PFSP + decaying teacher KL (0.3 -> 0 at u400), lr 5e-5, 400 updates, judged against its start net. Still to come: `wall` on top of the anchored line; wider net.

### Note 2026-11-17 16:20: queue after `kickstart_strong`
`kickstart_strong` (u300 fast 2.62, paired +0.04 ± 0.27 vs its start) is flat so far; its full evaluation decides. Queued behind it, so the Pi never idles: `anchor_ctrl` (from kickstart u600, rule bots + self-play, KL 0.3 -> 0 over 300 updates) and `anchor_wall` (same plus w_wall 0.005, judged against `anchor_ctrl`). This re-tests the user-requested wall term on the stable anchored line; the earlier test on the unanchored line was lost to drift.

### Review 2026-11-17 18:20: `kickstart_strong` (from kickstart u600, strong opponents jit8/RL4/RL5 + PFSP 0.75, KL 0.3 -> 0 at u400, lr 5e-5, 400 updates)
- Full evaluation u400: **2.88 ± 0.09**, GD +2.25, conceded 0.06 vs its start net 2.81 (GD +2.12, conceded 0.16): +0.06 ± 0.14, paired z 0.4, p 0.66, MDE 0.40: **no difference**. Fast checks all within ±0.2 of the start (z <= 1.4).
- h2h: RL Team 4 0.81 (start 0.56), RL Team 5 0.44 (0.31), start net 1.88 (GD +0.69); still clearly behind RL4/RL5 (jit8: 1.67 / 2.17). Behaviour: 11.6 direction changes/s (start 12.9), idle 3%.
- Meaning: the anchored line is stable but 400 updates against the strong nets at lr 5e-5 did not move the h2h gap beyond noise; the h2h differences (+0.25, +0.13 on 16 games) are far below what the evaluation can resolve. Rule-bot league points are saturated, so only h2h can show progress.
- Next: `anchor_ctrl` -> `anchor_wall` (running / queued) re-test the wall term. After them the main lever for the RL4/RL5 gap is capacity or a better teacher signal: a wider net (distill.py --hidden 256 from jit8, then kickstart) is the next candidate; to be queued when the Pi frees up.

### Review 2026-11-17 22:20: `anchor_ctrl` (from kickstart u600, rule bots + self-play, KL 0.3 -> 0 at u300, lr 5e-5, 300 updates)
- Full evaluation u300: **2.91 ± 0.09**, GD +2.28, conceded 0.16 vs start (kickstart u600) 2.81 / +2.12 / 0.16: +0.09 ± 0.14, paired z 0.6, p 0.52: **no difference**. h2h: RL Team 4 0.94 (GD -0.44), RL Team 5 0.69 (-0.81), start net 1.38; 11.8 direction changes/s.
- Meaning: second flat anchored run in a row (with `kickstart_strong`): continuing at lr 5e-5 neither drifts nor improves; the rule-bot league is saturated and h2h differences (+0.4 / +0.4 points on 16 games) are inside the noise. It serves as the control for `anchor_wall` (compare with `lab.py compare anchor_wall anchor_ctrl --kind full`).
- Queue: `anchor_wall` running; added `kickstart_persist` (strong opponents with a persistent teacher pull, KL 0.2 decaying only to 0.12) as the cheap next probe of the RL4/RL5 gap. The wider net (distill.py --hidden 256 from jit8, then kickstart) needs a distillation run that would compete with training for the Pi's cores: do it once the queue is empty.

### Review 2026-11-18 04:30: `anchor_wall` (anchor_ctrl setup + w_wall 0.005, from kickstart u600, 300 updates)
- Full evaluation u300: **2.88 ± 0.09**, GD +2.34, conceded 0.28 (greedy 3.00) vs `anchor_ctrl` 2.91 / +2.28 / 0.16: difference -0.03 ± 0.13, paired z -0.2, p 0.81: **no difference** (MDE 0.37). Fast checks all within ±0.12 of the start.
- h2h: RL Team 4 1.38 (GD -0.38; ctrl 0.94), RL Team 5 0.06 (GD -1.81; ctrl 0.69), start net 1.81; the two h2h moves cancel and are noise on 16 games each. Behaviour: 11.6 direction changes/s, idle 2%, 31.9 passes, 15.6 shots (ctrl 7.1), key passes 8.25 (ctrl 2.9), xA 1.95 (ctrl 1.2): more attacking output.
- Wall time (scouting `at_wall_pct`, scout mode, same checkpoint): **17.9%** with the wall term vs **21.9%** for the control (start net t48_u100: 20.8%). Direction is as intended but small (-4 points) and from one scout run each: not shown to be significant.
- Meaning: 0.005 per decision is too weak to change wall behaviour much and costs nothing in league points. Reasonable next step for the user's request: a stronger weight (0.02) judged by `at_wall_pct`; queued after `kickstart_persist`.

### Note 2026-11-18: network used (convention)
Every run states its network: `net` in `lab.py runs` / `run`, in `exp/results.md`, as a chip on the dashboard, and in every review here as
`inputs-hidden-hidden-outputs` (all runs so far: **46-128-128-10**, about 24k parameters; the old 54-number jit8 is 54-128-128-10).
The wider net (**46-256-256-10**) comes after the current queue: distil it from jit8 (`rl/distill.py --hidden 256 --out team46_w256`), then kickstart it
like `kickstart` / `kickstart_persist`; its reviews will name the net and compare against the 128-wide runs.

### Review 2026-11-18 08:40: `kickstart_persist` (from kickstart u600, strong opponents + PFSP, KL 0.2 decaying to 0.12 at u400, lr 5e-5, 400 updates)
- Full evaluation u400: **2.94 ± 0.06**, GD +2.66, conceded 0.06 vs start (kickstart u600) 2.81 / +2.12 / 0.16: +0.13 ± 0.13, paired z 1.0, p 0.32; GD +0.53 (z 1.5): **no difference**.
- h2h: RL Team 4 0.75 (GD -0.44; start 0.56), RL Team 5 0.94 (-0.50; start 0.31), start net 1.94. Best of the 46-number runs against RL4/RL5 but still losing, and inside the noise (16 games each). Behaviour: 11.1 direction changes/s, 9.2 shots per match.
- Meaning: a persistent teacher pull plus strong opponents gives the best numbers so far (matches jit8 on the rule league) without drift, but no significant gain. Queued `kickstart_persist_long` (from its u400, 600 more updates, same setup) to see whether the small edge grows. Wider net (distill.py --hidden 256) after `anchor_wall_strong` finishes.

### Note 2026-11-18 10:50: speeding up convergence (agreed with the user)
Observation: the gains of every anchored run arrive in the first ~50 updates, then plateau; 2 of 3 workers play rule bots that are already beaten (~2.9 / 3). Queued behind `anchor_wall_strong`, each judged against `kickstart_persist` (same start, anchor, opponents, 400 updates):
- `persist_mix`: worker mix 1 rule + 2 strong/self-play (instead of 2 + 1).
- `persist_lr`: lr 1e-4 (instead of 5e-5) with the teacher anchor on.
- `kickstart_persist_long` moved last (a longer run of what we already have).
Not queued yet: supervised route (more DAgger rounds, `distill.py --hidden 256` from jit8, then kickstart). A distillation uses 3 workers and would fight a running training for the Pi's 4 cores: run it between experiments or on a faster machine. Also open: fast checks every 100 updates (about -4 s/update) and a screen-off switch, once the user decides.

### Review 2026-11-18 12:50: `anchor_wall_strong` (anchor_ctrl setup + w_wall 0.02, net 46-128-128-10, from kickstart u600, 300 updates)
- Full evaluation u300: **2.81 ± 0.10**, GD +2.06, conceded 0.41 vs its start (kickstart u600) 2.81: difference 0.00 ± 0.13, paired z 0.0: **no difference**. Against `anchor_ctrl` (2.91 / +2.28 / 0.16): -0.09 ± 0.14, z -0.6, p 0.52: **no difference**. u200 (best fast check) was 2.88 ± 0.09, GD +2.62, conceded 0.06.
- Wall time (scouting `at_wall_pct`): **8.4%** vs 21.9% (anchor_ctrl) and 17.9% (w_wall 0.005); start net t48_u100 20.8%. Weight 0.02 more than halves the time players spend pressed against the wall, at no measurable cost in league points (one scout run per checkpoint; the effect is large enough not to need a test).
- h2h: u200 RL Team 4 1.38 (GD +0.12), RL Team 5 1.00 (-0.19), start net 2.38; u300 RL4 1.25 (-0.38), RL5 0.69 (-1.19), start net 2.50. The best h2h so far against RL4/RL5 at u200, partly lost at u300: inside the noise (16 games each). Behaviour: 10.8 direction changes/s (lowest of the anchored runs), 10.1 shots per match.
- Meaning: the user-requested wall penalty works at 0.02. Recommend keeping w_wall 0.02 in the minimal set from now on (a rule for the user to confirm; it is an addition to the reward set, so no change was made to the defaults). Queue unchanged: `persist_mix`, `persist_lr`, `kickstart_persist_long`.

### Note 2026-11-18 13:10: ball in the corner (user idea)
New scouting numbers `ball_corner_pct` / `ball_corner_ours_pct` (ball within 150 px of both lines; and with our team's last touch). Measured on the anchored nets at u300: 22.9% / 13.4% (`anchor_ctrl`), 23.4% / 14.4% (`anchor_wall_strong`): the ball spends about twice the time in corners that their area would predict. New reward term `w_corner` (rl_env.gd, selfplay `--w_corner`, default off). Queued first as `anchor_corner` (w_corner 0.01 + w_wall 0.02, anchor setup of `anchor_wall_strong`, which is its control), ahead of `persist_lr`. Added at the user's request: standing decision "one term at a time" is respected (a single new term).

### Review 2026-11-18 18:20: `persist_mix` (kickstart_persist setup with worker mix 1 rule + 2 strong/self-play, net 46-128-128-10, from kickstart u600, 400 updates)
- Full evaluation u400: **2.88 ± 0.09**, GD +2.19, conceded 0.19 (greedy 2.88) vs control `kickstart_persist` u400 2.94 / +2.66 / 0.06: difference -0.06 ± 0.11, paired z -0.6, p 0.57; GD -0.47 (z -1.4): **no difference** (MDE 0.31). u200 (best fast check, 3.00 fast) was 3.00 on the full league, GD +2.31, conceded 0.03.
- h2h: u200 RL Team 4 0.81 (GD -0.62), RL Team 5 0.88 (-0.56), start net 2.44; u400 RL4 0.88 (-0.44), RL5 0.62 (-0.94), start net 1.94. Same level as the control (0.75 / 0.94): moving compute from rule bots to strong opponents did not improve the games against RL4/RL5. Fast checks wandered between 2.46 and 3.00 with no trend. Behaviour: 11.4 direction changes/s, 9.5 shots, 29.6 passes per match.
- Meaning: the worker mix is not what limits us. Every anchored 46-number run now ends at about 2.9 on the rule league and about 0.6–1.4 points against RL4/RL5, whatever the opponents, rewards or mix: the plateau looks like a capacity / observation limit rather than a training-schedule one. Queue kept: `anchor_corner` (running), `persist_lr`, `kickstart_persist_long`; the wider net (46-256-256-10 distilled from jit8, then kickstart) is the most promising next step once they finish.

### Note 2026-11-18 21:05: switch to the Python match core (user's restructure, c5d56ac)
- The Pi now runs the user's Python match core (`soccer/`, `rl/env.py`, `rl/evaluate.py`); Godot only draws (the live viewer). `anchor_corner` was cancelled at u234 for the switch (checkpoints kept, no full evaluation); the queue resumed with `persist_lr` at 20:58.
- Check: `persist_mix` u400 evaluated again on the new core (`logs/check/persist_mix_u400_python.txt`) vs its old Godot evaluation. Not match-for-match identical (even the greedy games differ: the old Godot core ran in 32-bit floats, the new one in 64-bit, and a tiny difference grows over a 90 s match), but the same within noise: league 2.81 ± 0.10 vs 2.88 ± 0.09, GD +2.53 vs +2.19, conceded 0.09 vs 0.19; greedy 2.88 vs 2.88; h2h RL Team 4 1.06 vs 0.88, RL Team 5 0.81 vs 0.62, start 2.06 vs 1.94; direction changes 11.48 vs 11.43/s, wall 22.1% vs 22.2%, ball in a corner 22.4% vs 22.5%.
- Consequence for judging: comparisons across the switch (a new run vs an old control) keep the same seeds but lose most of the pairing benefit, so they are less sensitive (larger se); they are still unbiased. For a close call, evaluate the control again on the new core (12 min).
- Speed: evaluation 738 s vs 1190 s (1.6x); training ~30 s per update vs ~40 s for the same worker mix (simulation 21.5 s vs ~30 s, learning step unchanged at ~8 s); rule-vs-rule matches 866 vs 477 ticks/s under load.

### Review 2026-11-19 00:35: `persist_lr` (kickstart_persist setup with lr 1e-4 instead of 5e-5, net 46-128-128-10, from kickstart u600, 400 updates; resumed at u175 after the code update; first run trained and evaluated on the Python core)
- Full evaluation u400: **2.94 ± 0.06**, GD +2.25, conceded 0.09 (greedy 3.00) vs control `kickstart_persist` u400 2.94 / +2.66 / 0.06: difference 0.00 ± 0.09, paired z 0.0; GD -0.41 (z -1.5): **no difference** (MDE 0.25). The control was evaluated on the old Godot core: the comparison is unbiased but less sensitive (see the note of 2026-11-18 21:05). u250 (best fast check, 2.92 fast): 2.78 ± 0.12, GD +2.16.
- h2h: u400 RL Team 4 0.81 (GD -0.62), RL Team 5 1.25 (-0.38), start net 2.44 (+0.94); u250 RL4 0.62, RL5 1.00. RL5 1.25 is the best value of a 46-number net so far, but on 16 games (se about 0.3) it is noise. Behaviour: 11.1 direction changes/s, 11.6 shots, 29.5 passes per match; wall 22.6% (w_wall pinned to 0 here), ball in a corner 24.3%.
- Meaning: doubling the learning rate is safe under the teacher anchor but does not lift the plateau either. Five setups (anchor, strong opponents, worker mix, lr, wall term) now end at the same place. Queue decision: `kickstart_persist_long` (600 more updates of the same setup) is cancelled before training (parked in exp/done as cancelled): a longer run of a setup that has plateaued for 400 updates is the least informative use of the Pi. Instead: distil the wider net now (`rl/distill.py --hidden 256 --out team46_w256 --rounds 4`, run by hand while the runner is idle, since it needs all 4 cores), then queue `wide_kickstart` (kickstart recipe of `kickstart` on the 46-256-256-10 net) and a re-run of the user's corner test `anchor_corner2` (the first one was cancelled at u234 for the code switch).
- 2026-11-19 01:40: distillation of the wide net done (`out_5v5/team46_w256`, 46-256-256-10, 4 DAgger rounds, 1 h on the Python core): move agreement with jit8 **87%** (the 128-wide net: 86%), kick 99%, value explained variance 0.93. Twice the width buys only one point of agreement: a first hint that the 46-vs-54 gap is more about what the observation contains than about net size; `wide_kickstart` will tell. Queued: `anchor_corner2` (running since 01:41), then `wide_kickstart`.

### Review 2026-11-19 04:20: `anchor_corner2` (anchor_wall_strong setup + w_corner 0.01, net 46-128-128-10, from kickstart u600, 300 updates, Python core)
- Full evaluation u300: **2.81 ± 0.10**, GD +2.16, conceded 0.28 (greedy 2.69) vs control `anchor_wall_strong` u300 2.81 / +2.06 / 0.41: difference 0.00 ± 0.16, paired z 0.0, GD +0.09: **no difference** (MDE 0.44; the control was evaluated on the old core). u150: 2.88 ± 0.09, GD +2.38, conceded 0.12.
- Corner (scout summary of the full evaluation): ball in a corner after our touch **12.0%** (u150 11.3%), any corner 20.2%, vs 14.4% / 23.4% for the control (scout run, old core) and 13.1% / 21.1% for the new wide start net. Direction as intended but about 2 points, which is the size of the scouting noise seen when the same checkpoint was evaluated on both cores (14.7% vs 12.7%): **not shown**. Wall time 10.4% (control 8.4%), so the wall term still works.
- h2h: u300 RL Team 4 1.12 (GD -0.25), RL Team 5 1.25 (-0.25), start net 2.25; u150 RL4 0.88, RL5 0.56. Inside the noise, but the first anchored run with both above 1.0. Behaviour: 11.8 direction changes/s, 5.9 shots (control 10.1), 27.4 passes, possession 47.9%.
- Meaning: w_corner 0.01 is too weak to see, at no cost in points: the same story as w_wall 0.005. Queued `anchor_corner_strong` (w_corner 0.04, control `anchor_wall_strong`) after `wide_kickstart`. The term stays "being tested" in docs/rewards.md.
- Also: the wide net straight out of distillation (`team46_w256`, no RL yet) scores 2.94 ± 0.06 on the full league (GD +2.31, conceded 0.16) but only 0.19 / 0.69 against RL Team 4 / 5: as strong as the best 128-wide nets against the rule bots before any RL, weak against the RL teams. `wide_kickstart` (running since 04:11, ~26 s/update, ETA ~08:30) is the test of whether RL on the wider net gets past the plateau.

### Review 2026-11-19 10:20: `wide_kickstart` (net 46-256-256-10 distilled from jit8, kickstart recipe: KL 0.5 to jit8 decaying to 0 by u600, lr 1e-4, 600 updates, Python core)
- Full evaluation u600: **2.69 ± 0.13**, GD +2.06, conceded 0.06 (greedy 3.00). vs control `kickstart` u600 (128-wide, same recipe, old core) 2.81 / +2.12 / 0.16: -0.12 ± 0.18, z -0.7: **no difference**. vs its own start (the distilled wide net, 2.94 / +2.31): -0.25 ± 0.12, paired z -2.1, p 0.035: **worse on the rule league** (fast checks drifted from 2.83 to 2.38 at u600). u100: 2.88 ± 0.09, GD +2.31.
- h2h, where it matters: u600 RL Team 4 **1.06** (GD -0.31), RL Team 5 **1.12** (-0.31), its start net 1.88 (+0.62); u100 RL4 0.69, RL5 1.12. Start (distilled, no RL): RL4 0.19, RL5 0.69. Control `kickstart` u600: RL4 0.56, RL5 0.31. Pooled over both RL teams (32 games each): 1.09 vs 0.44 for the 128-wide kickstart, a difference of about 0.65 ± 0.28 (unpaired, z about 2.3, one comparison, different cores): **suggestive, not yet established**. Behaviour: 40.6 passes per match (most of any run; control 24.8), 8.4 shots, 11.4 direction changes/s, wall 23.9% (w_wall pinned to 0), ours-in-corner 15.8%.
- Meaning: the wider net trades a little of its (saturated) rule-league score for clearly better games against the RL teams, and passes far more. That is the first sign of movement on the RL4/RL5 gap that is not just noise around 0.5–1.0, but it needs confirmation. Queued `wide_persist` (the kickstart_persist recipe, strong opponents + PFSP + persistent teacher pull, on the wide net, control `kickstart_persist`) after `anchor_corner_strong`: the 128-wide version of that recipe gave the best numbers so far, and its strong opponents are exactly RL4/RL5/jit8. A larger head-to-head evaluation (more than 8 games per side) would settle the h2h question; best run between experiments, since it needs the whole CPU.

### Review 2026-11-19 12:20: `anchor_corner_strong` (anchor_wall_strong setup + w_corner 0.04, net 46-128-128-10, from kickstart u600, 300 updates, Python core)
- Full evaluation u300: **2.69 ± 0.15**, GD +2.03, conceded 0.34 (greedy 2.88) vs control `anchor_wall_strong` u300 2.81 / +2.06 / 0.41: -0.12 ± 0.16, paired z -0.8: **no difference** (MDE 0.45). u50: 2.69 ± 0.13.
- Corner: ours-in-corner **10.0%**, any corner **16.9%** (control 14.4% / 23.4%; w_corner 0.01: 12.0% / 20.2%; u50 of this run, before the term had acted: 13.8% / 23.1%). A dose response over three weights and a drop of 4–6 points, twice the scouting noise: **the term works at 0.04**. Wall time 9.5% (w_wall 0.02 still on).
- Possible costs: possession 41.7% (other anchored runs 45–52%), 22.8 passes per match (control 29.5), 9.1 shots (10.1). League points no different. h2h: RL Team 4 1.06 (GD -0.69), RL Team 5 0.94 (-0.62), start net 1.62; inside the noise and similar to the control (1.25 / 0.69).
- Meaning: the user's corner idea is right: a 0.04 penalty cuts the time our team leaves the ball in a corner by about a third at no measurable cost in points, with a hint of less possession and fewer passes. Recommendation for the user: w_corner 0.04 can join the defaults like w_wall (not changed without their OK). Queue: `wide_persist` running (started 12:11); added `wide_wallcorner` (wide_persist + w_wall 0.02 + w_corner 0.04, control `wide_persist`): combining the two terms that each worked, on the net that looks best against RL4/RL5.

### Review 2026-11-19 16:20: `wide_persist` (kickstart_persist recipe on the wide net 46-256-256-10, from wide_kickstart u600, strong opponents + PFSP, KL 0.2 decaying slowly, lr 5e-5, 400 updates, Python core)
- Full evaluation u400: **2.94 ± 0.06**, GD +2.47, conceded 0.16 (greedy 3.00) vs control `kickstart_persist` u400 (128-wide, same recipe, old core) 2.94 / +2.66 / 0.06: 0.00 ± 0.09, z 0.0: **no difference**. vs its start (wide_kickstart u600, 2.69): +0.25 ± 0.15, z 1.7, p 0.09: no difference (it got the rule-league points back). u50: 3.00, GD +2.38.
- h2h: u400 RL Team 4 0.88 (GD -0.44), RL Team 5 1.00 (-0.25), start net 1.69; u50 0.88 / 0.25. Control `kickstart_persist`: 0.75 / 0.94. Its start (wide_kickstart u600): 1.06 / 1.12. Behaviour: 29.1 passes (the start had 40.6), 11.8 shots, possession 52.0%, wall 21.3% (w_wall pinned to 0), ours-in-corner 12.7%.
- Meaning: with the same recipe the wide net ends where the 128-wide net ended. The h2h edge of `wide_kickstart` was against a weak control (plain kickstart, 0.56 / 0.31); against the best 128-wide recipe there is no width effect. **Net size is not the limit.**
- What the evidence now says: the teacher jit8 (54 numbers, with the player slot) scores **1.67 / 2.17** against RL Team 4 / 5. Every 46-number net, whatever its width, recipe, opponents, rate or reward terms, ends at about 0.6–1.3. Distillation reaches 86–87% move agreement at both widths and no further. The missing 13% looks like information the role-free observation does not carry, and the teacher anchor keeps pulling the student towards moves it cannot represent. Changing the observation is a standing decision of the user's (46-number role-free observation): the question for the user is whether role-free derived features (for example each player's rank by distance to the ball or by depth, which do not fix a role) may be added.
- Queue: `wide_wallcorner` running (started 16:02, ETA ~19:00). Nothing added after it: a further plateaued recipe would not be informative. Next when the runner is idle: a larger head-to-head evaluation (more games per side) of the best checkpoints (`wide_persist` u400, `kickstart_persist` u400, `anchor_corner2` u300, `wide_kickstart` u600) to rank them with a smaller error than 16 games give.

### Review 2026-11-19 20:10: `wide_wallcorner` (wide_persist + w_wall 0.02 + w_corner 0.04, net 46-256-256-10, 400 updates, Python core; the code was pulled afterwards, the run itself used commit ee02fb3)
- Full evaluation u400: **2.88 ± 0.09**, GD +2.75, conceded 0.22 (greedy 3.00) vs control `wide_persist` u400 2.94 / +2.47 / 0.16: -0.06 ± 0.09, paired z -0.7; GD +0.28 (z 0.7): **no difference** (MDE 0.25). u100: 2.94 ± 0.06.
- Style (scout of the full evaluation): wall time **18.0%** (wide_persist 21.3%, u100 of this run 21.8%), ours-in-corner **12.5%** (12.7%), any corner 20.4% (u100 24.3%). Both terms move in the right direction but far less than on the 128-wide net (wall 8.4%, corner 10.0%): the wide net, which leans on the teacher pull, reacts weakly to 0.02 / 0.04.
- h2h: u400 RL Team 4 1.12 (GD -0.19), RL Team 5 0.69 (-0.62), start net 2.12 (+0.81); u100 1.31 / 1.06. Control `wide_persist`: 0.88 / 1.00. Inside the noise (16 games, se about 0.3). Behaviour: 28.6 passes, 10.4 shots, possession 49.3%.
- Meaning: combining the two terms costs nothing and helps nothing measurable in points; no new evidence on the RL4/RL5 gap. Nothing queued after it. The plateau of 46-number nets (0.6-1.3 vs RL4/RL5) stays the open problem, with the observation question to the user pending.
- Next, started right after this review: a larger head-to-head evaluation (h2h 40 games per side) of the best checkpoints to rank them with a smaller error.

### Note 2026-11-20 00:20: larger head-to-head evaluation of the four best checkpoints (80 games per reference, `logs/h2h_big/`, run while the runner was busy with the ladder; league part not used)
| checkpoint | vs RL Team 4 pts (se), GD | vs RL Team 5 pts (se), GD |
|---|---|---|
| `kickstart_persist` u400 (128-wide) | **1.09** (0.14), -0.26 | 0.90 (0.12), -0.35 |
| `wide_persist` u400 (256-wide) | 0.76 (0.11), -0.50 | **0.95** (0.13), -0.41 |
| `wide_kickstart` u600 (256-wide) | 0.93 (0.13), -0.56 | 0.85 (0.13), -0.69 |
| `anchor_corner2` u300 (128-wide) | 0.86 (0.13), -0.61 | 0.91 (0.14), -0.76 |
- All four sit at **0.76-1.09 points per game and goal difference -0.3 to -0.8** against RL Team 4 / 5; the spread between them (about 0.3) is about two standard errors at most, i.e. no checkpoint is clearly better. The earlier 16-game values (0.56-1.25) were noise around this band.
- `wide_kickstart`'s apparent edge over plain `kickstart` (1.06 / 1.12 on 16 games) shrinks to 0.93 / 0.85 on 80: that was noise. The best recipe stays `kickstart_persist` (best GD, -0.26 / -0.35), but not significantly.
- Meaning: the plateau is real and flat across width, recipe and reward terms; the teacher jit8 (54 numbers) reaches 1.67 / 2.17. Still waiting for the user's decision on role-free derived observation features, the only untested lever left under the standing decisions. `persist_wallcorner` finishes about 00:30.

### Review 2026-11-20 02:20: `persist_wallcorner` (kickstart_persist recipe + w_wall 0.02 + w_corner 0.04, net 46-128-128-10, from kickstart u600, 400 updates, Python core; ran concurrently with the ladder and the large h2h, so slow, 50 s/update at first)
- Full evaluation u400: **2.88 ± 0.09**, GD +2.84, conceded 0.03 (greedy 2.88) vs control `kickstart_persist` u400 2.94 / +2.66 / 0.06: -0.06 ± 0.11, paired z -0.6; GD +0.19 (z 0.5): **no difference** (MDE 0.31). u200: 2.94 ± 0.06, GD +2.84.
- Style: wall time **18.1%** (u200 17.2%), ours-in-corner **12.1%** (12.0%), any corner 19.0%. So on the 128-wide net with the persistent teacher pull the terms act far less than on the pure anchored `anchor_wall_strong` / `anchor_corner_strong` runs (wall 8-9%, corner 10%): the teacher pull and the strong opponents pull the team back to the corner-prone style. Possession 46.7%, 24.8 passes, 10.2 shots.
- h2h: u400 RL Team 4 1.00 (GD -0.62), RL Team 5 0.69 (-1.00), start net 2.56; u200 0.44 / 0.94. Same band as the four other checkpoints (0.76-1.09, large evaluation of 2026-11-20): no gain.
- Meaning: the two penalties again cost nothing and add nothing in points, and in the persist recipe they do not even change the style much. Reward terms and net width are exhausted as levers against RL4/RL5. Queue: left empty on purpose. Another recipe variation under the 46-number observation would be a sixth run at the same plateau; the only untested lever (role-free derived observation features) needs the user's OK. The runner is idle (only the ladder rounds run).

### Review 2026-11-21: `persist_long2` (kickstart_persist recipe, 600 more updates from kickstart_persist u400, net 46-128-128-10, KL 0.12 decaying slowly, strong opponents + PFSP, w_wall pinned to 0, Python core; finished 2026-11-20 13:55, reviewed late because the review prompts piled up)
- Full evaluation u600: **2.94 ± 0.06**, GD +2.22, conceded 0.09 (greedy 3.00) vs control `kickstart_persist` u400 2.94 / +2.66 / 0.06: 0.00 ± 0.09, paired z 0.0; GD -0.44 (z -1.4): **no difference** (MDE 0.25). u200: 2.69 ± 0.15, GD +2.06.
- h2h (16 games): u600 RL Team 4 **1.44** (GD 0.00), RL Team 5 1.12 (-0.25), vs its start (kickstart_persist u400) 2.38 (+1.00); u200 1.06 / 1.12. 1.44 is the best single value of a 46-number net so far, but on 16 games (se about 0.3) and against the 80-game band of the four best checkpoints (0.76-1.09) it is within noise; worth an 80-game check before believing it. Behaviour: wall 19.4%, ours-in-corner 12.2%, possession 47.7%, 29.4 passes, 9.1 shots.
- Meaning: 600 more updates leave the rule league and the goal difference where they were; the RL4/RL5 head-to-head may have moved up a little (1.44 / 1.12 against 1.09 / 0.90 in the 80-game evaluation) but not provably. Queue decision: run the 80-game head-to-head of `x_persist_long2_u600` (`logs/h2h_big/`) now, since the runner is idle; no new training spec until the observation question is answered.

### Note 2026-11-21 06:20: 80-game head-to-head of `persist_long2` u600 (`logs/h2h_big/x_persist_long2_u600.txt`)
- RL Team 4 **1.07** (se 0.14, GD -0.38), RL Team 5 **1.00** (se 0.13, GD -0.41). The 16-game values of the review (1.44 / 1.12) were noise: with 80 games the checkpoint lands inside the same band as the four others (0.76-1.09 vs RL Team 4, 0.85-0.95 vs RL Team 5), at the top of it but not different from `kickstart_persist` u400 (1.09 / 0.90). 600 more updates of the best recipe gave nothing measurable: the plateau of 46-number nets against RL4/RL5 holds for every run so far.
- Queue stays empty until the user decides on role-free derived observation features.

### Note 2026-11-21 10:20: observation question answered, `rank_persist` queued (on the MacBook Air)
- The user OK'd role-free derived features. New layout `rank` (56): `team` + 10 ranks (ball-distance rank and depth rank of me and my 4 teammates, nearest first, each /4). The ranks are a function of the 46 positions, so they add no information, only remove the need for a 128-wide MLP to sort 5 points; they fix no role (they change with the situation).
- `rank_persist`: start = `kickstart_persist` u400 widened to 56 inputs with zero weights (`rl/pad_inputs.py`; identical outputs at u0), everything else exactly `persist_long2` (recipe, seed 7, 600 updates), control `persist_long2`. A single-variable test of the observation.
- Runs on the user's MacBook Air (M4, fanless) instead of the Pi: same batch and worker settings as the Pi runs (so it stays comparable), started with background QoS (efficiency cores), nice 10, evaluations capped at 3 processes (`SOCCER_PROCS=3`, new in `rl/evaluate.py`), no ladder loop afterwards. The runner skips the Pi's kiosk browser off Linux.
- Read-out: h2h vs RL Team 4 / 5 against the 80-game band of 46-number nets (0.76-1.09 / 0.85-1.00); if the 16-game h2h looks better, confirm with an 80-game run before believing it.

### Note 2026-11-21: evaluation switched to Elo and goals
- The user's call: comparing points against the rule bots no longer tells runs apart (every recent run 2.81-2.94 of 3). From now on a run
  is judged by its Elo in the ladder and its goals scored / conceded; the runner writes no verdict.
- Goals are opponent-adjusted (a Poisson attack / defence model of all ladder matches): raw goals per match depended on who an entry
  played, and the ladder pairs close ratings, so strong nets met strong opponents. Example: RL Team 5 scores 1.43 raw but 2.34 adjusted.
- The ladder's 95% intervals were about ±125 for everyone: that was the uncertainty of the level of the whole scale (the prior), not of
  who is better. They are now relative to the average rating: about ±25-30 after 700-900 games.
- During training every fast check adds an estimated Elo: 24 matches, half spread over the ranking, half near the checkpoint's level,
  only its own rating fitted. Checked on three nets with known ladder ratings (4 estimates each): mean within 40 Elo of the ladder value.

### Review 2026-11-21 (afternoon): `rank_persist`, `anchor_xga`, `rank_anchor` (MacBook Air, judged by Elo and goals)
Ladder after 640 extra matches (40 rounds of 8 pairs, played to place the three new entries; about 170 games each, ±55 Elo; the old
entries ±25-30). Line by line, against the control of each run:

| entry | Elo (95%) | agf | aga | control (Elo, agf, aga) |
|---|---|---|---|---|
| `anchor_xga` (best u300) | **1684** (1629-1740) | 1.90 | **0.82** | `anchor_wall_strong` 1806 (1778-1833), 1.99, 0.41 |
| `rank_anchor` (best u150) | 1784 (1727-1841) | 1.96 | 0.47 | `anchor_wall_strong` 1806, 1.99, 0.41 |
| `rank_persist` (u600) | 1726 (1670-1781) | 1.50 | 0.48 | `kickstart_persist` 1730 (1705-1755), 1.69, 0.51 (`persist_long2` has no ladder entry on the Mac) |

- **Elo reorders the old runs.** `anchor_wall_strong` (anchor recipe: rule bots + self-play, KL 0.3 -> 0 by u300, w_wall 0.02) is the
  strongest of our nets, 1806, about 60-80 above every persist run (strong opponents + PFSP), although in league points they all
  looked the same (2.81-2.94). The persist line is not the better line; the anchor line is.
- **`anchor_xga`** (anchor_wall_strong + `w_xga` 2.0, start kickstart u600, 300 updates): **clearly worse**, -122 Elo, the intervals do
  not overlap. It concedes **twice** as many goals (aga 0.82 vs 0.41) while scoring about the same: the penalty on the opponent's xG
  made the defence worse, not better. Full evaluation u300: 2.78 pts, h2h RL Team 4 / 5 **0.50 / 0.38** (control 1.25 / 0.69, 16 games).
  Style: possession 53.8%, field tilt 63.5%, wall 10.3%. Training estimates were +70 to +190 vs its start (kickstart u600, 1602),
  so it learned, just less than the control.
- **`rank_anchor`** (anchor_wall_strong recipe on the 56-number rank observation, start kickstart u600 widened with zero weights):
  **no difference**, -22 Elo inside the intervals, agf / aga 1.96 / 0.47 vs 1.99 / 0.41 (aga se 0.045). Best checkpoint u150
  (estimate 1810); full evaluation u150 2.88 pts, h2h 1.19 / 0.88. The u300 checkpoint drifted into corners (ours-in-corner 19.1%).
- **`rank_persist`**: no difference to the persist line either (1726 vs 1730).
- Meaning: the rank features (sorting help, no new information) do not move a 128-wide net, on either recipe. `w_xga` 2.0 hurts on
  the anchored line (to "not good" in `docs/rewards.md`). The anchor recipe is the best base we have; the gap to jit8 / RL Team 5
  (1853) is about 45 Elo.
- Setup notes: the Mac runner (`lab/mac_run.sh`) exits when the queue is empty, so new entries are not settled by the ladder
  afterwards; run `python3 lab/ladder.py round --pairs 8 --rounds 40` (about 20 min) before reading their Elo. The thermal guard
  defaults were 30 / 29 °C, below the battery's idle temperature on AC (30.6 °C), so the guard never resumed: now 33 / 32 °C.
  Queue: empty.

### Review 2026-11-23: reproducibility, seed noise and the anchor vs persist differences (MacBook Air, judged by Elo and goals)
Six runs on the anchor recipe (start kickstart u600 = `x_kickstart_best`, rule bots + self-play, KL 0.3 to jit8 decaying to 0 by u300,
w_wall 0.02, lr 5e-5, 46-128-128-10, Python core, commit be1d62d), then 120 ladder rounds (8 pairs) to settle them: about 320 games per
new entry (±40 Elo), the older entries 900-1100 games (±25). Ratings of every entry moved with the extra matches; the Saturday
numbers above are replaced by these.

| entry (best checkpoint) | what it tests | Elo (95%) | agf | aga | h2h RL4 / RL5 (best ckpt, 16 games) |
|---|---|---|---|---|---|
| `anchor_wall_strong` (u200) | Saturday's best, trained on the Pi's old core | 1788 (1763-1813) | 1.86 | 0.43 | 1.38 / 1.00 |
| `anchor_wall_repro` (u250) | exact re-run, seed 7, Python core | **1747** (1706-1788) | 1.88 | 0.57 | 1.31 / 0.88 |
| `anchor_wall_s11` (u250) | seed 11 | 1703 (1663-1744) | 1.64 | 0.68 | 0.94 / 0.62 |
| `anchor_wall_s23` (u100) | seed 23 | 1682 (1642-1723) | 1.48 | 0.61 | 1.06 / 1.06 |
| `anchor_long` (u150) | 900 updates, KL fading to 0 by u900 | 1744 (1703-1784) | 1.65 | 0.49 | 0.69 / 0.94 |
| `anchor_klslow` (u200) | persist KL schedule (kl_decay 1000) | 1732 (1691-1772) | 1.45 | 0.44 | 1.00 / 0.75 |
| `anchor_pfsp` (u250) | persist opponents (jit8, RL4, RL5) + PFSP 0.75 | 1722 (1681-1762) | 1.74 | 0.58 | 1.00 / 1.00 |
| `rank_anchor` (u150) | rank observation (Saturday) | 1743 (1703-1784) | 1.71 | 0.49 | 1.19 / 0.88 |
| `anchor_xga` (u300) | `w_xga` 2.0 (Saturday) | 1658 (1617-1698) | 1.81 | **0.89** | 0.50 / 0.38 |
| jit8_best / RL Team 5 | the teacher / best handmade-RL team | 1838 / 1835 | 2.01 / 2.13 | 0.35 / 0.44 | |

- **Seed noise is about 65 Elo.** One recipe, three seeds: 1747, 1703, 1682 (mean 1711). Adjacent seeds overlap, the extremes barely.
  Any single-run difference smaller than about 65 Elo cannot be read; from now on a variant needs 2-3 seeds (or a large effect).
- **`anchor_wall_strong` does not reproduce.** The same spec and seed on the Python core rates 41 lower (intervals overlap) and 77
  above the seed mean: partly the old core, partly a lucky seed. The anchor line's real level on the Python core is about 1710-1750.
- **Opponents and KL schedule explain nothing.** `anchor_pfsp` (1722) and `anchor_klslow` (1732) sit inside the seed band, so neither
  difference between the anchor and persist lines is shown to matter; the persist runs (1694-1723) are themselves at the band's floor.
- **Longer training does not help, and the end of it hurts.** `anchor_long`'s best checkpoint is u150 (1744, inside the band); after
  the KL had faded its estimates fell (u500-u550 about 1600, u900 1478) and the u900 full evaluation dropped to 2.09 pts, h2h 0.62 / 0.31.
  Same pattern as the unanchored runs: without the teacher the net drifts down. Best checkpoints of all six runs are u100-u250.
- **`rank_anchor`** stays "no difference" (1743, inside the band). **`anchor_xga`** is now at the band's lower edge on Elo (1658, overlaps
  s23), but its goals conceded (0.89) are above every seed (0.57-0.68): still "not good".
- **No net reaches the teacher.** Every run gains about +120-160 over its start (`kickstart` best 1583) and stops 90-150 below jit8
  (1838), the net it is anchored to; the plateau of the 46-number net is unchanged.
- Style (full evaluation of the last checkpoint): `anchor_klslow` u300 is back at the wall (20.3%, the others 7-10%) and keeps the goal
  guarded 68% of the time; `anchor_pfsp` u300 pushes highest (field tilt 77%, PPDA 0.13, 18.5 shots, ours-in-corner 19%).
- Setup notes: the 8 runs and the ladder ran on the MacBook Air (6 runs 08:28-11:32, then `logs/after_queue.sh`: 120 ladder rounds
  until 12:32). The thermal guard (33 / 32 °C) logged no pause. Queue: empty.
- Next, in the user's hands: stop single-term tests at one seed. Either replicate variants over 2-3 seeds, or look for something that
  should move the net by more than about 65 Elo (the 46-number plateau, the teacher gap).

### Review 2026-11-24 07:45: batch size and constant teacher KL, over seeds (MacBook Air, judged by Elo and goals)
Thirteen runs on the anchor recipe (start `x_kickstart_best`, rule bots + self-play, teacher jit8, w_wall 0.02, lr 5e-5, Python core,
commit be1d62d) between 2026-11-23 18:01 and 2026-11-24 05:21, each variant on seeds 7 / 11 / 23 against the plain recipe on the same
seeds plus a fourth plain seed (31); then 120 ladder rounds (8 pairs) on each of the two evenings. New entries have 260-490 games
(±35-45), the old ones 950-1050. The whole scale moved down about 30 Elo with the extra matches (jit8 1838 -> 1788): only differences
inside this table are comparable, the numbers of the review above are superseded.

| recipe | seeds | Elo of each seed (best checkpoint) | mean | sd | agf | aga | train time / run |
|---|---|---|---|---|---|---|---|
| plain: rollout 128, KL 0.3 -> 0 by u300, 300 upd | 7, 11, 23, 31 | 1701, 1663, 1622, 1669 | **1664** | 32 | 1.46 | 0.66 | 0.24 h |
| `anchor_klconst*`: KL 0.15 constant, 600 upd | 7, 11, 23 | 1658, 1696, 1682 | 1679 | 19 | 1.38 | **0.55** | 0.43 h |
| `anchor_bigbatch*`: rollout 256 | 7, 11, 23 | 1708, 1688, 1703 | **1700** | 10 | 1.60 | 0.58 | 0.43 h |
| `anchor_batch512*`: rollout 512 | 7, 11, 23 | 1710, 1702, 1701 | **1704** | 5 | 1.55 | 0.55 | 0.87 h |
| `anchor_bb_klconst*`: rollout 256 + KL 0.15 constant, 600 upd | 7, 11, 23 | 1695, 1668, 1712 | 1692 | 22 | 1.49 | 0.55 | 0.87 h |
| jit8_best / RL Team 5 / `anchor_wall_strong` | | 1788 / 1784 / 1730 | | | 1.79 / 1.90 / 1.62 | 0.40 / 0.49 / 0.49 | |

- **Larger batches help, probably.** Rollout 256: +36 over the plain mean (Welch z 2.1), 512: +40 (z 2.4); same seed, every batch run is
  at or above its plain twin (256: +7, +25, +81; 512: +9, +39, +79). With 3-4 seeds and four comparisons (Holm) and few degrees of
  freedom this is a strong hint, not proof; part of the gap is the weak plain seed 23 (1622).
- **The seed spread shrinks with the batch:** sd 32 (128) -> 10 (256) -> 5 (512). This fits the reading of the 2026-11-23 review that
  the 65-Elo seed noise comes from noisy updates.
- **512 is not better than 256 and costs twice the time** (0.87 h vs 0.43 h per 300 updates, the evaluations unchanged). If anything
  becomes the default it is rollout 256.
- **Constant KL 0.15 does not raise Elo** (+15, inside the noise) but lowers goals conceded (0.55 vs 0.66) and keeps the level to u600:
  no collapse like `anchor_long` after its KL faded. Best checkpoints of the constant-KL runs lie anywhere from u150 to u550.
  Combined with rollout 256 it adds nothing over rollout 256 alone (1692 vs 1700).
- **The teacher gap stays:** the best runs reach about 1700-1710, 80 below jit8 (1788) and RL Team 5; `anchor_wall_strong` (old core)
  is still the best single entry of ours (1730).
- Earlier single runs on this scale: `anchor_long` 1694, `rank_anchor` 1692, `anchor_klslow` 1682, `anchor_pfsp` 1677, `anchor_xga`
  1607 (aga 0.99): the 2026-11-23 readings stand (all inside the plain band except xga, which concedes the most).
- Full evaluations (league points 2.62-3.00) and the 16-game h2h vs RL Team 4 / 5 (0.31-1.62) do not separate the recipes either.
- Setup: the Mac runner chained two queues and two ladder settlings (`logs/after_queue.sh`, `logs/next_batch.sh`); the 8080 dashboard
  ran as its own process (`logs/dashboard_mac.out`) because the app's preview server was stopped twice. Thermal guard never logged a pause.
- Decision (user, 2026-11-24): rollout 256 is the training default from now on (standing decisions). Twice the samples per update
  means about twice the time per update: on the Pi a 300-update run takes about twice as long as before.

### Review 2026-11-25: learning rate, length and `w_corner` on the rollout-256 default, over seeds (MacBook Air, judged by Elo and goals)
Nine runs on the new default (anchor recipe, rollout 256: start `x_kickstart_best`, rule bots + self-play, teacher jit8 KL 0.3 -> 0,
w_wall 0.02, lr 5e-5), each variant on seeds 7 / 11 / 23 against `anchor_bigbatch*` of the same seed; 2026-11-24 08:07 - 23:07, then 120
ladder rounds until 00:06. New entries about 250 games (±40), the controls 320-510. The scale moved down again (jit8 1788 -> 1764):
only differences inside this table are comparable.

| recipe | Elo of seeds 7 / 11 / 23 (best checkpoint) | mean | sd | agf | aga | vs control (Welch z) |
|---|---|---|---|---|---|---|
| control `anchor_bigbatch*` (rollout 256, 300 upd) | 1675 / 1666 / 1685 (u250 / u250 / u250) | **1675** | 10 | 1.50 | 0.61 | |
| `b256_lr1e4*`: lr 1e-4 | 1666 / 1672 / **1738** (u250 / u250 / u300) | 1692 | 40 | **1.67** | 0.63 | +17 (0.7) |
| `b256_long*`: 600 upd, KL 0.3 -> 0 by u600 | 1698 / 1649 / 1706 (u550 / u450 / u300) | 1684 | 31 | 1.47 | 0.57 | +9 (0.5) |
| `b256_corner*`: + `w_corner` 0.04 | 1642 / 1593 / 1652 (u250 / u50 / u150) | **1629** | 32 | 1.26 | 0.66 | **-46 (-2.4)** |
| reference: rollout 128 (4 seeds), rollout 512 | 1641 (sd 31), 1686 (sd 2) | | | | | |
| jit8_best / RL Team 5 / `anchor_wall_strong` | 1764 / 1761 / 1706 | | | 1.69 / 1.80 / 1.53 | 0.42 / 0.52 / 0.52 | |

- **`w_corner` 0.04 costs Elo.** Below the control on every seed (-33, -73, -33), scores fewer goals (1.26 vs 1.50). Its effect on corner
  play only showed on seed 7 (ours-in-corner 8.0% vs 13.6%, any corner 16.1% vs 22.7%); seeds 11 / 23 were at the control's level
  (12.5% / 12.1% vs 11.9% / 11.7%). The single-run result of 2026-11-19 (10.0%, "no cost") does not hold over seeds: to "not good".
- **lr 1e-4: no difference.** Seed 23 is the best of the batch (1738), seeds 7 / 11 equal the control; more goals scored (1.67 vs 1.50) but
  the seed spread is back to sd 40 (control 10). It undoes what the larger batch bought. lr 5e-5 stays.
- **600 updates: no difference.** +9, but no collapse after the KL has faded either (on rollout 128, `anchor_long` fell to about 1480 by
  u900); slightly fewer goals conceded (0.57 vs 0.61). Two of three best checkpoints are late (u450, u550).
- **Overall, three days on the Mac:** the larger batch is the only change that helped (+35, smaller spread); KL schedules, opponents,
  length, learning rate, the rank observation and the reward terms tried (`w_xga`, `w_corner`) are noise or worse. The best runs stay
  70-90 Elo below jit8 / RL Team 5. The plateau of the 46-number net is not moved by tuning the PPO recipe.
- Setup: the Mac slept 13:26-21:33 during `b256_long_s23` (on battery, no health samples); the runner resumed when it woke, nothing was
  lost. The thermal guard logged no pause.
- Next, for the user: a bigger lever than recipe tuning (net size or the distillation of the teacher on the current default, the
  observation within the standing decisions), or stop the recipe search here.

### Review 2026-11-26: wide net, second generation, a 3000-update marathon and three reward terms, over seeds (MacBook Air, judged by Elo and goals)
Sixteen runs on the rollout-256 default (anchor recipe: rule bots + self-play, teacher jit8 KL 0.3 -> 0 by u300, w_wall 0.02, lr 5e-5),
2026-11-25 11:30 - 2026-11-26 06:00, then 120 ladder rounds and more until 07:45 (89 entries). New entries about 480-500 games (±31),
the controls 480-640. The scale moved down again (jit8 1764 -> 1733): only differences inside this table are comparable. Opus 5.5 High
v6 was merged in the evening (origin/main) and given 480 extra ladder games here.

| recipe | Elo of seeds 7 / 11 / 23 (best checkpoint) | mean | sd | agf | aga | vs control (Welch z; z with rating error) |
|---|---|---|---|---|---|---|
| control `anchor_bigbatch*` (start `x_kickstart_best`, 300 upd) | 1651 / 1641 / 1654 | **1649** | 7 | 1.40 | 0.66 | |
| `b256_tackle*`: + `w_tackle` 0.05 (`def_cap` 1.0) | 1628 / 1634 / 1626 (u50 / u100 / u250) | 1629 | 4 | 1.27 | 0.66 | -19 (-4.3; -1.5) |
| `b256_xg*`: + `w_xg` 0.5 (`xg_cap` 1.0) | 1610 / 1651 / 1638 (u100 / u150 / u150) | 1633 | 21 | 1.28 | 0.65 | -16 (-1.2; -1.1) |
| `b256_win*`: + `w_win` 0.5 | 1662 / 1625 / 1620 (u250 / u150 / u300) | 1636 | 23 | 1.43 | **0.78** | -13 (-0.9; -0.8) |
| `wide_b256*`: net 46-256-256-10 from `x_wide_kickstart_best` (1599) | 1638 / 1588 / 1603 (u300 / u150 / u200) | **1610** | 26 | 1.34 | 0.76 | **-39 (-2.5; -2.2)** |
| `gen2*`: same recipe from `x_b256_lr1e4_s23_best` (1711) | 1638 / 1646 / 1605 (u100 / u300 / u250) | 1630 | 22 | 1.43 | 0.76 | -18 (-1.4; -1.2) |
| `anchor_marathon`: 3000 upd, KL 0.3 -> 0 by u3000, seed 7 | 1664 (u2500) | | | 1.40 | 0.61 | +13 vs seed 7 (1651) |
| reference: `b256_long*` (600 upd), `b256_lr1e4*` | 1660, 1669 (means) | | | 1.37 / 1.58 | 0.62 / 0.67 | +11, +20 |
| Opus 5.5 High v6 (rules, 710 games) | 1668 ± 28, 8th of 89 | | | 1.37 | 0.56 | |
| jit8_best / RL Team 5 / RL Team 4 | 1733 / 1734 / 1710 | | | 1.58 / 1.70 / 1.72 | 0.46 / 0.56 / 0.67 | |

- **The three reward terms give nothing.** All three land 13-19 Elo below the control, inside the noise once the rating error of each
  entry (±31) is counted (the Welch z of `w_tackle`, -4.3, comes from three seeds that happen to agree within 4 Elo). None does what it was
  meant to: tackles leave goals conceded unchanged (0.66) and cost goals scored (1.27 vs 1.40); shot quality lowers goals scored (1.28);
  the win bonus raises goals conceded (0.78 vs 0.66). To "not good" (no gain); `w_draw` alone remains untested.
- **The wider net is worse:** -39 (z -2.2 to -2.5), more goals conceded (0.76). From its own start (1599) it gains about 10. Width does not
  break the plateau with this recipe.
- **A second generation loses ground:** all three seeds end below their start (`x_b256_lr1e4_s23_best`, 1711 in this ladder), at the level
  of the first generation (1630 vs 1649). Restarting the recipe from a better net does not stack.
- **3000 updates are worth 300.** The estimated Elo rose 1582 -> 1729 by u300 and then moved between 1600 and 1760 (±150) to the end; the
  kept checkpoint u2500 was chosen on one high estimate (1880) and rates 1664, level with the 300-update control of the same seed. No
  collapse after the KL faded either.
- **Opus 5.5 High v6** is the strongest rule team by far (next ones about 1280) and level with the best nets of this line (1660-1710),
  about 65 below jit8 / RL Team 5. Its defence matches the nets (0.56 conceded), it scores less (1.37).
- **Overall, four days on the Mac:** the larger batch (+35) is still the only change that helped. Rewards (`w_xga`, `w_corner`,
  `w_tackle`, `w_xg`, `w_win`), KL schedules, opponents, lr, length (600 and 3000 updates), width and a second generation are noise or
  worse. The 46-number line sits at 1630-1670, about 65 below jit8 (54 numbers), the net it was distilled from: recipe tuning is exhausted.
- Setup: the Mac stayed on AC all night; no thermal pause, no restart. A short focused ladder script (`logs/opus_ladder.out`) gave Opus its
  extra games alongside the marathon; `logs/morning_ladder.sh` added ladder rounds until 07:45.
- Next, for the user: a different lever than the PPO recipe, e.g. continuing jit8's own 54-number line with today's recipe (rollout 256,
  `w_wall`, KL to itself), or a new distillation of jit8 (longer DAgger) to close the gap at the start; or stop the search here.

### Note 2026-11-27: training observes through the public view; ghost players fixed
- `rl/env.py` builds every observation from its team's `View` (`soccer/ai/view.py`), as every net player does in a match; it used the
  Match itself. Same numbers at every step of the nine `test_env` scenarios; no measurable cost (about 190 us per 5v5 env step
  either way on the Mac, step + observation).
- Bug found on the way: players training takes off the pitch ("ghosts": `n_active < size`, or `opp` `none` / `keeper`) stayed in the
  rule players' views frozen at their kickoff spots, so the rule-based opponents and keepers marked and avoided phantoms. Now a view
  keeps the full line-ups for the nets' fixed-size observations (`team_lists`, ghosts where the match parks them: same numbers as
  before) and gives the rule players only the bodies on the pitch (`in_play`). Only the `curriculum_keeper` and `curriculum_rules` env scenarios changed
  (re-recorded). The runner's runs are not affected: selfplay trains with `n_active = size`, and the phase D `1v0` stages have no
  rule players. Matches, evaluations and ratings are unchanged (no `elo.ENGINE` bump).

### Review 2026-11-28 21:30: the curriculum's 5v5 stage at lr 3e-5, `cur2_5v5e` and `cur2_5v5f` (MacBook Air, judged by Elo and goals)
The 5v5 stage from `x_cur2_4v4b_best` had fallen four times at lr 1e-4 (`cur2_5v5`, `5v5b`, `5v5c` with self-play, `5v5d` rule teams
only: estimated Elo about 1750 at the start, about 1480 by u350-400, stopped as diverged / regressed). Two runs at lr 3e-5, otherwise
the stage's settings (rule teams + self-play, ball shaping 0.5, 600 updates, no plateau rule). 5v5 ratings after extra rounds
(`python3 -m elo round`, 8 pairs):

| entry | Elo (95%) | games | agf | aga |
|---|---|---|---|---|
| `x_cur2_5v5f_best` (u50 of a second stage from `x_cur2_5v5e_best`, seed 11) | **1794** (1712-1875) | 84 | 1.44 | 1.43 |
| `x_cur2_5v5e_best` (u350, from `x_cur2_4v4b_best`, seed 7) | 1736 (1664-1808) | 104 | 1.17 | 1.48 |
| `x_cur2_4v4b_best` (the start, a 4v4 net) | 1638 (1574-1702) | 128 | 0.84 | 1.88 |
| `x_cur2_3v3b_best` | 1615 (1551-1678) | 128 | 0.74 | 1.71 |

- **At lr 3e-5 the 5v5 stage no longer collapses.** `cur2_5v5e` estimates: 1792, 1646, 1577, 1695, 1651, 1733, 1907, 1674, 1851, 1816,
  1825, 1591 (u50-u600); the second half averaged about 1795 against about 1665 in the first. The lr 1e-4 runs were at about 1480 by u400.
- **Two 5v5 stages together are clearly better than the 4v4 start:** `x_cur2_5v5f_best` +156 over `x_cur2_4v4b_best`, intervals apart;
  more goals scored (1.44 vs 0.84) and fewer conceded (1.43 vs 1.88). `x_cur2_5v5e_best` alone is +98 (intervals overlap by about 40),
  and `5v5f` over `5v5e` is +58 (overlap): neither single step is established on its own.
- **The second stage was flat in training:** estimates 1874 (u50), then 1690-1770 to u600; the kept checkpoint is u50, chosen on its one
  high estimate, which the rating then confirmed. So most of `5v5f`'s gain came in its first 50 updates.
- **Training points vs the rule teams keep rising** (`5v5e`: 1.27 -> 1.84) while the estimates against mixed ladder entries move far
  less, and the frozen-benchmark points fell (1.41 -> 1.03 by u200): the stage still pulls toward beating the rule bots in particular;
  the smaller step only slows it.
- Still about 500 below the top nets in this database (RL Team 5 2307, ±75): ratings here are on another scale from the 2026-11-26 table.
- Setup: the lab ran from the `rl-experiment-mac-8618e7` worktree (its runs, checkpoints and ratings live there); the dashboard on 8080
  was moved to the main checkout by another session at 17:09 / 17:29 and does not see these runs. No thermal pause, no restart.
- Next: a third 5v5 stage at lr 3e-5 from `x_cur2_5v5f_best` (does it keep stacking?), or lr 1e-5 for the late drift; first, the lab's
  state belongs in the main checkout (one runner, one dashboard, one ratings database).

### Note 2026-11-29 01:50: `cur2_5v5g` stopped as diverged; the lab moved to the main checkout
- Third 5v5 stage at lr 3e-5 from `x_cur2_5v5f_best` (seed 23): estimated Elo 1956 (u50), 1672 (u100); training points vs the rule teams
  fell steadily 2.12 -> 1.36 by u136, so the divergence check (below 70% of the start's 2.05) stopped it at u126. No checkpoint kept.
- Not a single-variable test against `5v5e` / `5v5f`: it was the first run on `main` after "Players in folders, 20 new rule-based
  players, six mixed teams" (1c40176), so its rule-team opponents changed (the net started at 2.05 points against them, the old rule
  teams gave it about 1.27). Whether the third stage fails because of the stacking or because of the new opponents is open.
- Setup: the lab's state (runs, 3,910 checkpoints, logs) was copied from the `rl-experiment-mac-8618e7` worktree into the main checkout and
  the two rating databases merged (110,064 matches; backups in `local/backup_20261129_before_merge/`); the main checkout had LFS pointer
  files for the nets (now real files). From now on every lab tool started in a worktree runs in the main checkout (`lab/home.py`).

### Review 2026-11-29 09:40: spacing around the ball and rewarded communication, overnight (MacBook Air, judged by Elo and goals)
The user saw the curriculum nets bunch and not cooperate, and decided "we should reward the communication". Seven runs from
`x_cur2_5v5e_best` (lr 3e-5, 600 updates, rule teams + self-play, ball shaping 0.5), control `cur2_5v5h` (the same, nothing else).
5v5 ratings after about 25,000 matches, 150-210 games per entry (`callent_only` 88):

| run | change | Elo (95%) | agf | aga | spacing / nearest mate px | call info | calls |
|---|---|---|---|---|---|---|---|
| `cur2_5v5h` (control) | none | 1886 (1821-1951) | 1.42 | 1.02 | 82-85 / 45-46 | 6.6 | near random (entropy 1.49 -> 1.56) |
| `sp_ball` | `space_ball 0` (w_space 0.006) | 1930 (1869-1991) | 1.30 | 0.70 | 88-90 / 48 | 11.7 | near random |
| `call_pass25` | `w_call_pass 0.25`, `ent_call 0` | 1910 (1847-1973) | 1.36 | 0.86 | 86-99 / 47-52 | 9.9 | `ball` 30-43%, `run` 2-6% |
| `space20` | `space_ball 0`, w_space 0.02 | diverged at u360 | | | crowding -12% in training | | |
| `space12_call25` | `space_ball 0`, w_space 0.012, `w_call_pass 0.25`, `ent_call 0`, seed 11 | **2020** (1962-2078) | 1.13 | **0.53** | 98 / 52 | 11.7 | `cover` 73-76% |
| `space12_call25_s23` | the same, seed 23 | **1748** (1690-1806) | 1.05 | 1.17 | 83-89 / 46-47 | 8.7 | `none` / `cover` 35% each |
| `callent_only` | `ent_call 0` only | 1818 (1740-1897) | 1.27 | 1.03 | 93-96 / 48-51 | 7.1 | `ball` 41-62% |
| rule players (same matches) | | | | | ~405 / 214 | 9.5-20.5 | `open` x1.2-1.5, `run` x1.5-1.7 |

"Call info": how much the receiver's call when the pass was kicked differs from all teammates' calls then (total variation in
percentage points over 40 matches; 0 = the calls say nothing about who gets the ball, about 5-10 is sampling noise at 90-160 receptions).
"x" = lift: how much more often a teammate making that call receives the pass.

- **No change is reliably better or worse than the control.** The one recipe run on two seeds gave the best and one of the worst nets
  of the night: `space12_call25` +134 (intervals apart), its seed 23 -138 (intervals apart), mean 1884 = the control. Seed noise in this
  stage is about ±135, twice the 65 of the 46-number line; one seed per recipe cannot be read here.
- **Spacing: the penalty does not break the clump.** At 0.006 counting the clump around the ball changes nothing (88-90 px vs 82-85);
  at 0.012 seed 11 reaches 98 px, seed 23 stays at 83-89; at 0.02 crowding falls 12% by u300 but training points vs the rule teams
  fall 1.85 -> 1.18 and the run diverges. The rule players keep 405 px, the 46-number nets kept 325-488 px: the bunching came with
  the curriculum (1v0 / 1v1 stages, nearest-player ball shaping), and a penalty strong enough to undo it breaks the team.
- **Communication: calls lose their randomness but gain no meaning.** Without the entropy bonus (`ent_call 0`) the call head
  collapses onto one or two calls (entropy 1.5 -> 0.8-1.3), with the call reward or without it. The receiver's call says nothing
  about who gets the pass in any net (info 7-12, inside the noise; the control 6.6); the rule players' calls do (`open` / `run`
  callers receive 1.2-1.7 times as often). `w_call_pass` pays about one pass per match: too rare to shape the passer and the
  callers, who are the same net and must learn both ends at once. The weight 0.25 cost nothing (`call_pass25` = control).
- Setup: no thermal pause, no stall, no restart; the queue was adapted twice during the night (the call reward and metric moved from
  a 2 s window to the call at the pass kick, `3a409fc`; w_space 0.012 / 0.02 after `sp_ball`). Parked unused specs: `exp/parked/`.
- Next, for the user: (1) the bunching is a curriculum problem more than a reward one: retrain the 4v4 / 5v5 stages with
  `space_ball 0` and w_space 0.012 from the start, or without the nearest-player ball shaping; (2) for calls, a denser signal
  than one rewarded pass per match, e.g. imitating the rule players' calling (they call `open` when unmarked in a support spot,
  a function of the public view) for the call head, then the pass reward on top; (3) any recipe needs three seeds here.

### Note 2026-11-29 19:00: spacing curricula (Phase 1 of the plan to 2026-11-30 18:00)
From `x_cur2_3v3b_best`, a 4v4 stage then a 5v5 stage, the spacing on from 4v4 (`space_ball 0`, `w_space` 0.012):
- **lr 1e-4 at 4v4 fails:** the team spreads (crowding -30% for `spc_s7_4v4`, -15% for `spc_s11_4v4`), but strength falls
  (estimates about 1800 -> 1450). Seed 7 was stopped as regressed at u450 and seed 11 as diverged at u388, and neither 5v5 stage
  could start.
- **lr 3e-5 at 4v4 works** (`spc3_s23`): crowding -18% by u800, training points vs the rule teams 1.27 -> 1.8-2.0, and vs its start
  1.47 -> 1.84. Its 5v5 stage keeps **twice the space**: teammates 172-175 px apart, nearest 76-79 px, 0.8 close pairs, against
  82-98 / 45-52 / 1.4-1.6 for every earlier 5v5 net (rule players 405 / 214 / 0.2). It passes less (7-8 per match vs 9-12) and
  scored fewer training points vs the rule teams at 5v5 (0.65-1.0). Its rating is still to come. That stage and the 4v4 stage
  ran without estimates (see below), so they had no regression check, and the 4v4 ran its full 2000 updates.
- **Setup:** another session rebuilt the ratings at 10:28-10:36 ("every run is a player": player Elo from random pickup sides, a
  team Elo of its own, 85 net players). Every estimate failed until `elo init --full` had placed the players, 5v5 around 17:50.
  The Mac ran on battery and slept 12:30-15:50 (gaps of 7-18 min); on AC from 18:20. As a pickup player, `x_space12_call25_best`
  rates 1261, the lowest of last night's nets (1440-1600, ±140), so the overnight runs start from `x_spc3_s23_5v5_best` instead.
- **Queued for the night:**
  - `mixc_s11`: the new training setup (Elo-weighted opponents, mixed seats 30%) without imitation.
  - `imt_s7/s11/s23`: + call imitation.
  - `imtp_s7/s11/s23`: + call imitation + `w_call_pass` 0.25.
  - Then two more seeds of the working curriculum, `spc3_s7` and `spc3_s11`.

### Review 2026-11-30 16:00: spacing curricula, training situations and call imitation (plan to 2026-11-30 18:00)
The user's requests on 2026-11-29: teammates should keep space, they should cooperate through their calls, and nets should train in
normal matches against random teams by Elo level, from random positions, and as single players of a random team. All runs are 5v5
unless stated, at lr 3e-5, with ball shaping 0.5.

**Spacing, from the 4v4 stage** (`spc3_s*`: from `x_cur2_3v3b_best`, `space_ball 0`, `w_space` 0.012 on from 4v4, 4v4 at lr 3e-5):

| 5v5 net | 4v4 stage | spacing / nearest mate px | close pairs | passes / shots per match | Elo, pickup scale (±240, unplaced) |
|---|---|---|---|---|---|
| `spc3_s23_5v5` | 2000 updates, last checkpoint | **172-175 / 76-79** | **0.8** | 7-8 / 0.6 | 1388 |
| `spc3_s11_5v5` | 2000 updates, last checkpoint | 112-114 / 56 | 1.2 | 11 / 2.1-2.5 | 1477 |
| `spc3_s7_5v5` | stopped at 1200 (plateau), best u700 | 101-119 / 51-59 | 1.2-1.4 | 9.5-10 / 0.8-2.5 | 1635 |
| old path (`cur2_5v5h`, `sp_ball`, ...) | no spacing at 4v4 | 82-98 / 45-52 | 1.4-1.6 | 9-12 | 1494-1604 (placed) |
| rule players | | ~405 / ~214 | 0.2 | | |

- **The spacing helps on every seed, and doubles it on one.** It gives about 20-35% more space at 5v5 on all three seeds, and
  doubles it on one (seed 23). The team spreads slowly over the 4v4 stage (crowding -29% / -18% by u2000). Picking the 4v4 checkpoint
  by estimated Elo takes an early, less spread one (seed 7's u700: crowding -4%).
- **lr 1e-4 at 4v4 fails** (`spc_s7`, `spc_s11`: stopped as regressed / diverged). lr 3e-5 works on all three seeds.
- **No strength difference is established.** All the new entries are on the rebuilt pickup scale with about 250 games (±240),
  against the old path's about 1800 games (±90).
- Seed 23, the most spread, passes and shoots least. Seed 11 keeps more space with normal passing and shooting.

**Training situations** (`--opp_elo_sigma 150`, `--mix_seats 0.3`, from `x_spc3_s23_5v5_best`):
- The control `mixc_s11` held its strength in the new setup (estimates 1270-1490, level with its start) and kept or grew its
  space (161-219 px, nearest mate 72-94, close pairs 0.6-0.8).
- Its calls say nothing about who receives the pass (call info 5.0 over 150 matches, the noise floor).

**Call imitation** (the call head learns what its seat's rule player would call, from the same public view):
- **Through the whole net it broke the kick** (`imt_s7`, weight 1.0): calls followed the teacher 75% by u200, but kick entropy fell
  0.075 -> 0.001 and the net never passed or shot. Fixed in `0422d4a`: only the call outputs learn it (last layer, detached features,
  added after the gradient clip).
- **Fixed, fading by u400** (`imf_s7`): the net kicks normally and keeps its space (177-204 px), and agreement levels off at 0.33-0.35.
  - Call info 9.2 at u300 (`ball` callers receive x1.57).
  - Noise by u600 (5.4).
- **Constant imitation plus `w_call_pass` 0.25** (`imfcp_s11`): estimates steady above its start (1417-1516), spacing 167-199 px.
  - Call info **11.6** at u300 over 150 matches: `ball` x1.45, `open` x1.15, `cover` x0.73, the rule players' direction.
  - Back to noise by u600 (5.3), although the imitation and the reward stayed on.
- **So the calls get a modest meaning while the net learns them, but the passer does not keep using it.** Agreement with the teacher
  is capped near 0.35 because only the last layer learns it. In the pickup ratings the imitation nets are the lowest of the new
  entries (1337-1346, ±230), not yet established.
- `imfc_s11` (constant imitation, no reward) finishes after this review.

**Setup:**
- The Mac slept on battery from 12:30 to 18:20 on 2026-11-29, and with the lid closed from 08:10 to 09:14 on 2026-11-30. Each time,
  training stopped.
- The ratings were rebuilt by another session ("every run is a player"; 85 net players, player Elo from pickup sides). Estimates
  failed until `elo init` placed the players; the new runs got players with `lab.py players sync --yes`.
- An `elo init` and the dashboard shared the CPU at load 6-9 with thermal throttling, so a 600-update run took about 2.5 h.

**Next, for the user:**
1. Spacing: more seeds of the long 4v4 stage, keeping the last checkpoint. The plateau / best-by-Elo choice works against spacing.
   Perhaps a slightly stronger weight at 4v4 only.
2. Calls: a call head with its own hidden layer, so imitation can reach the teacher fully without touching moves and kick. Then a
   reward for the passer when the receiver had truthfully called (the listener side), since the passer is what stops using the calls.
3. More rating rounds for the 10 new players before any strength comparison.

### Note 2026-11-30 17:55: `imfc_s11` (constant imitation, no call reward), the last run of the plan
- Estimates 1485 (u100) -> 1234-1301 (u200-u500) -> 1364 (u600). The kept checkpoint is u100. Kicking was normal (entropy 0.05-0.11)
  and agreement with the teacher 0.37.
- Spacing 177-222 px (nearest mate 76-96, close pairs 0.5-0.8), but 6.4-6.9 passes and only 0.2-0.5 shots per match.
- Call info **6.4** over 150 matches (184 receptions): at the noise floor (control `mixc_s11` 5.0). With `w_call_pass` 0.25 the same
  recipe reached 11.6 at u300 (`imfcp_s11`) and held its strength (1417-1516). The call reward is what gets the passer to use the
  calls at all, even if only for a while.
- The queue is empty. Players for `imfcp_s11` and `imfc_s11` were added (`lab.py players sync`); like the other new entries they need
  more rating games before their pickup Elo can be compared.

### Note 2026-11-30 19:05: spacing seeds, keeping the last 4v4 checkpoint (the review's point 1, the user's choice)
- New spec option `"keep": "last"` (`4497e4b`): a stage below 5v5 keeps its last checkpoint as its best instead of the one with the
  highest estimated Elo. Estimates and the regression stop still run. Only the pick changes, because the pick by Elo took early,
  unspread checkpoints (seed 7's u700).
- Queued, all the `spc3_s*` recipe (from `x_cur2_3v3b_best`, `w_space` 0.012, `space_ball` 0, lr 3e-5, ball shaping 0.5), with the 4v4
  stage at 2000 updates, no plateau, `keep: last`:
  1. `spc3_s7l_5v5`: seed 7's 5v5 stage again, from its last 4v4 checkpoint (u1200) instead of u700 (control `spc3_s7_5v5`).
  2. `spl_s31` (4v4, 5v5): the 4th seed.
  3. `spl_s43`: the 5th seed.
  4. `spl16_s31`: `w_space` 0.016 at 4v4 only, the same seed as `spl_s31` (its pair; the dashboard control is `spc3_s23_*`, since a
     control must exist when a run is queued).
- About 16-18 h in total. To compare: spacing at 5v5 (`nn_dist_px`, `close_pairs`) against `spc3_s*`, and the players' pickup Elo
  once they have enough games.

### Note 2026-11-30 21:55: imitation of the user's play, then PPO from it (user: "train a model" on the dataset, chose imitation then PPO)
- Dataset: 140 recorded matches, 366k decisions, 203 min (`data/human/`, 84 new ones committed). `--check`: one row of 366k
  differs (0.096 on features 12-19, a tie in the teammate order), the rest rebuild exactly.
- `il/train.py`, MLP 46-128-128-10, 5 folds by match. Offline accuracy and match strength disagree again (provisional team Elo of
  five copies vs 10 rule / RL teams, `il/quick_eval.py`, 40-100 games each):

  | lag (decisions, 33 ms each) | move acc | top-2 | kick F1 | team Elo (95%) | W-D-L |
  |---|---|---|---|---|---|
  | 0 | 0.594 | 0.809 | 0.27 | 945 [709-1181] | 0-3-37 |
  | 0, own speed hidden | 0.417 | 0.645 | 0.25 | 1214 [1065-1363] | 3-8-29 |
  | 3 | 0.537 | 0.753 | 0.04 | 1284 [1195-1373] | 11-25-64 |
  | **6** | 0.500 | 0.721 | 0.05 | **1433 [1352-1515]** | 23-29-48 |
  | 9 | 0.477 | 0.695 | 0.03 | 1247 [1156-1339] | 13-15-72 |
  | 12 | 0.460 | 0.680 | 0.03 | 1266 [1176-1356] | 12-20-68 |

  The first imitation nets that win (49 matches: 0 wins in 40). Lag 0 copies "keep holding the key" from the player's own speed and
  plays worst. Kick F1 at 0.5 is the wrong measure (the game samples the kick from its probability): every model kicks in
  matches (21-45 presses a minute), so no kick re-weighting.
- Kept: lag 6 as `out_5v5/ckpt/human_bc.{json,pt}` (the `.pt`: `il/train.py --save_pt`, the actor plus a fresh critic, a PPO start),
  player **Johan Seidel** (`models/human_bc.json`), placed in 5v5 pickups.
- `il/quick_eval.py` fixed: it called a removed `ladder.checkpoint_spec`, and its opponents were single players (player scale) fielded
  as a whole side; now 10 teams from 1236 to 2017 on the team scale.
- Queued after the spacing seeds, team obs, minimal rewards, lr 5e-5, 600 updates, seed 7:
  1. `human_ppo`: from `human_bc.pt`, constant KL 0.3 to `human_bc` (kl_decay 1e9, as `dist_klconst`).
  2. `human_anchor`: from `team46_long.pt`, constant KL 0.1 to `human_bc`: a strong net pulled towards the user's style.
- To compare: the players' pickup Elo and goals against Johan Seidel and team46_long's player; the style (direction changes/s, kick
  rate) against the user's on the Dataset page.

### Note 2026-11-30 23:00: imitation techniques, the Imitation Learning League gets seven players (user: "try different imitation learning techniques and populate a bit players")
- The league itself (22:15): a player's `league` is `rules`, `rl` or `il` (a net is `rl` unless its file says `il`); the game lists the
  Imitation Learning League, the Lab's ranking has an IL chip. Teams: Imitation Team (five Johan Seidels), Imitation All-Stars (the five
  best IL players). Johan Seidel's file changed, so he was placed again: 1641 [1441-1839] (first placement 1474 [1279-1669], same
  net: placement noise). Imitation Team 1353 [1220-1485] on the team scale, 32 games.
- Techniques (`il/train.py`, all at lag 6, 132 5v5 matches); provisional team Elo of five copies vs 10 rule / RL teams, 100 games each:

  | technique | move acc | T 1 | T 0.5 | changes/s (T 1 / 0.5) | player |
  |---|---|---|---|---|---|
  | baseline MLP 128-128 | 0.500 | 1433 [1352-1515] | | 15.1 | Johan Seidel |
  | wider and deeper, 256-256-256 | 0.499 | 1502 [1421-1583] | **1532 [1451-1612]** | 13.5 / 5.7 | Einar Bauer (T 0.5) |
  | + 10 rank inputs (56 inputs) | 0.500 | 1419 [1337-1500] | 1468 [1387-1549] | 15.9 / 6.3 | Johan Olsen (T 0.5) |
  | big, 512-512-512 | 0.490 | 1414 [1332-1495] | 1325 [1239-1410] | 9.8 / 3.3 | Astrid Wolff (T 1) |
  | smoothed labels (the move held most over 8 decisions) | 0.482 | 1408 [1326-1490] | | 15.9 | Karin Wolff |
  | ensemble of the 5 fold nets, folded into one | 0.503 | 1291 [1203-1379] | 1330 [1245-1416] | 17.0 / 6.1 | Bastian Berger (T 1) |
  | only the matches the user won (69) | 0.480 | 1285 [1197-1374] | | 15.7 | Erik Moller |
  | wide + ranks | 0.496 | 1383 [1300-1466] | 1419 [1337-1500] | 12.8 / 5.6 | |
  | logistic regression | 0.430 | 700 [424-976], 0-1-99 | | 22.3 | (not a player) |

  - Offline accuracy is flat (0.48-0.50 for every MLP) and does not rank them; matches do.
  - The jitter (13-17 direction changes per second, the user ~3) comes from sampling at T 1, not from the labels: smoothing did
    not lower it, T 0.5 did (5.6-6.3) and helped the stronger nets. T 0.25 is too passive (1352-1398).
  - The ensemble's averaged logits are flatter, so it samples more randomly; filtering to won matches halves the data and costs more than
    it gains.
  - A lower temperature is baked into a model (the 9 move rows of the output layer divided by T), since the game samples at the match's
    temperature.
- Placed (5v5 pickups, player scale, 2026-11-30 23:30): Johan Olsen 1668 [1485-1849], Johan Seidel 1661 [1487-1835], Astrid Wolff
  1611 [1422-1800], Einar Bauer 1598 [1420-1776], Karin Wolff 1581 [1387-1775], Erik Moller 1418 [1218-1617], Bastian Berger 1409
  [1212-1604]. The top five overlap: not separable yet; the ensemble and the won-only net are the lowest, as in the team check.
  Teams (team scale): Imitation All-Stars 1503 [1376-1629] (32 games), Imitation Team 1473 [1373-1573] (54 games). Both concede a lot
  (aga 2.4): five imitations leave the goal empty.

### Note 2026-12-01 07:45: more seeds of the human-style arm, and a looser pull (user: "add some more trainings")
- Queued after `human_ppo` / `human_anchor` (same specs, team obs, minimal rewards, lr 5e-5, 600 updates):
  1. `human_ppo_s11`, `human_anchor_s11`: seed 11.
  2. `human_ppo_kl1`: `human_ppo` with a constant KL of 0.1 to `human_bc` instead of 0.3 (seed 7): more strength, how much style lost?
  3. `human_ppo_s23`, `human_anchor_s23`: seed 23.
- So the human-style arm is judged over three seeds like every other recipe (seed noise at 5v5 about ±80 Elo, 2026-11-23 review).
  About 1.2 h a run: 6-7 h after the spacing seeds and the two first human runs.

### Note 2026-12-01 23:45: the first human-style runs, a placing fix, four more runs queued (user: "based on the previous run, add some more trainings")
- **Placing was broken from 2026-11-30 20:59**: `lab/ladder.py place`, started by the runner as a script, had `lab/` first on the
  import path, so `from lab import players` loaded `lab/lab.py` (ImportError on `tracker`). Eight runs ended without a player:
  `spc3_s7l_5v5`, `spl_s31_*`, `spl_s43_*`, `spl16_s31_*`, `human_ppo`. Fixed with the same guard as `lab.py` / `exp_runner.py`
  (drop `lab/` from `sys.path[0]`); the eight players were created with `lab.py players sync --yes` and are rated by the background
  rounds (not placed right away: read their Elo later). The next run's placing should work again: check `logs/runner.out`.
- `human_ppo` (from `human_bc`, constant KL 0.3 to `human_bc`, seed 7): flat. Estimated Elo 1598 at u0, 1480-1630 from u50 to u600
  (one 1802 at u150, ±190 each); `human_ppo_s11` the same so far (1401-1738 up to u500). PPO adds nothing visible under this pull.
- `human_anchor` (from `team46_long`, constant KL 0.1 to `human_bc`): **broke at once**, 2291 at u0 -> 1471 at u50, stopped as
  diverged at u71 (`kl_teacher` 0.30-0.34, move entropy 1.42-1.47). The KL is teacher -> student, and `human_bc` is sampled at T 1,
  the jittery one (about 15 direction changes/s, the user about 3): the pull spreads the strong net's moves. Its seeds 11 and 23 are
  were parked (`exp/parked/`, the user's choice): the same recipe would most likely break the same way. Requeue one only if
  `human_anchor_t05` or `human_anchor_k01` shows the recipe can hold.
- New teacher / start `out_5v5/ckpt/human_bc_t05.{json,pt}`: `human_bc` at move temperature 0.5 (the 9 move rows of the output layer,
  weights and biases, x2, as the `il_*_sharp` players; checked: move logits exactly x2, kick unchanged, `.pt` = `.json`).
- Queued after the four already there (team obs, minimal rewards, lr 5e-5, 600 updates, seed 7, about 1.2 h each):
  1. `human_anchor_t05`: `human_anchor` with the T 0.5 teacher (control `human_anchor`): is the jittery teacher what breaks it?
  2. `human_anchor_k01`: `human_anchor` with KL 0.01 instead of 0.1 (control `human_anchor`): does a gentle pull keep the strength?
  3. `human_ppo_t05`: start and teacher `human_bc_t05`, KL 0.3 (control `human_ppo`).
  4. `human_ppo_free`: from `human_bc`, no teacher KL (control `human_ppo`): with `human_ppo` (0.3) and `human_ppo_kl1` (0.1) the
     pull curve 0.3 / 0.1 / 0.
- To compare: each run's player Elo and goals at 5v5, and the style (direction changes/s, kick rate) against the user's on the Dataset page.

### Note 2026-12-02 08:15: the anchors break without jit8, three more runs queued (user: "based on the last training put in queue new trainings")
- `human_anchor_t05` (team46_long, KL 0.1 to the T 0.5 imitation) and `human_anchor_k01` (KL 0.01 to `human_bc`) broke like
  `human_anchor`: estimated Elo 2291-2295 at u0, 1518 / 1831 at u50, stopped as diverged at u86 / u94. With KL 0.01 the pull is
  negligible (`kl_teacher` 0.91-1.01, so a penalty near 0.01) and it still broke: **the human teacher is not the cause**. team46_long
  loses its strength once its jit8 anchor is gone (as `dist_team46` did when its KL reached 0, 2026-11-26), or it no longer trains
  well against the 2026-11-27 rule archetypes. `human_anchor_s11` / `_s23` stay parked.
- `human_ppo_kl1` (human_bc, KL 0.1): stopped as diverged at u110 on training points (0.86 vs 1.26 at the start), while its estimated
  Elo at u100 was 1601 vs 1710 (z -0.8): a weak start near the rule's 1-point floor, possibly a dip. `human_ppo` over three seeds:
  players 1560 / 1457 / 1548 (Johan Seidel about 1650): flat. `human_ppo_t05` running, flat so far (1559-1744 to u250, start 1719).
- Queued after `human_ppo_free` (team obs, minimal rewards, lr 5e-5, seed 7):
  1. `klconst_now`: `dist_klconst` again on today's code (team46_long, constant KL 0.15 to jit8, 300 updates; control
     `dist_klconst`). If it holds, the anchor needs both teachers at once (jit8 for strength, human_bc for style: `rl/selfplay.py`
     takes one teacher today); if it breaks, team46_long is no longer a usable start.
  2. `human_ppo_kl1_nd`: `human_ppo_kl1` with `"diverge": false`, 600 updates: breaking or a dip?
  3. `human_kick_jit8`: from `human_bc`, teacher jit8, KL 0.3 fading to 0 at u600 (kickstart-style; control `human_ppo`): the
     user's imitation pulled towards a strong net instead of itself. Strength, and how much of the style survives.
- About 9 h after `human_ppo_t05` and `human_ppo_free`.

### Note 2026-12-02 09:30: the user's play on the slots observation, four slots runs queued (user: "we should use as base this new net with 70ish input params"; "my data should be easily adaptable")
- The 76-input slots nets (phase D) could not use `human_bc` (46 inputs) as a teacher. The recordings keep the raw state, so they
  were rebuilt into the slots observation (`4e35551`): `il/human_data.py slots()`, every teammate calling "none" (the files keep no
  calls) and the kickoff team from the score (team 0 first, then the team that conceded). `tests/test_view.py` "recorded": the
  rebuild equals the view's numbers within 1e-7. From now on the recorder stores the kickoff team and every player's call (version 2).
- `il/train.py --obs slots` (lag 6, 128-128, 141 matches, 373k rows): held-out move acc **0.505** (`human_bc` 0.500), top-2 0.726.
  The saved net is slots76 with 15 outputs, blind to teammates' calls (the "none" column's weights copied to the other four) and
  calling "none" 93% of the time, like the user. `out_5v5/ckpt/human_bc_slots.{json,pt}` and `_t05` (move temperature 0.5).
- `rl/selfplay.py`: a slots run takes a slots teacher (the learner's own columns). Smoke run: `kl_teacher` logged, slots76 checkpoints.
- Quick check (`il/quick_eval.py`, five copies vs 10 teams, 100 games each, provisional team scale):

  | net | Elo (95%) | W-D-L | changes/s |
  |---|---|---|---|
  | `human_bc_slots` | 1484 [1405-1562] | 29-27-44 | 15.7 |
  | `human_bc_slots_t05` | 1474 [1396-1553] | 25-33-42 | 5.0 |
  | `human_bc` (46) | 1437 [1358-1516] | 23-29-48 | 15.1 |
  | `human_bc_t05` (46) | 1479 [1400-1558] | 27-30-43 | 5.3 |
  | `x_spc3_s7_5v5_best` (best slots RL net) | 1549 [1470-1628] | 39-21-40 | 12.4 |

  The slots imitation plays like the 46 one; T 0.5 is as strong and far less jittery (the user about 3 changes/s), so it is the
  start and the teacher below. All overlap with the best slots RL net.
- Queued after the four 46-input runs (the user: keep them, slots after), all slots, recipe of the spc3 5v5 stages (lr 3e-5, ball
  shaping 0.5, `w_space` 0.012, `space_ball` 0), 600 updates, seed 7:
  1. `slh_ppo`: from `human_bc_slots_t05`, constant KL 0.1 to it, divergence stop off (regression stop on).
  2. `slh_free`: the same without a teacher.
  3. `slh_anchor`: from `best:spc3_s7_5v5` (Bjarne Sandberg), constant KL 0.1 to `human_bc_slots_t05`: does the pull hold on a net
     that trained without a teacher (team46_long broke even at 0.01)?
  4. `slh_anchor_k03`: the same at KL 0.03.
- About 15 h after the 46-input runs (about 14 h). To compare: players' pickup Elo and goals, and the style against the user's on the
  Dataset page.

### Note 2026-12-02 17:05: jit8 is what holds team46_long; two teachers and a critic warm-up, five runs queued (user: "put some more training in queue based on the discoveries")
- **`klconst_now` held** (team46_long, constant KL 0.15 to jit8, 300 updates, today's code): estimates 2139-2330, player Johan Engel
  **2208 [2055-2362]**, level with `dist_klconst` (Aksel Brandt 2295). So team46_long is still a usable start and trains fine
  against the 2026-11-27 archetypes: the human anchors broke because they dropped the jit8 anchor, not because of the human pull.
- **`human_ppo_free` regressed fast** (human_bc, no teacher): 1610 at u0 -> 1233 / 1216 at u50 / u100, stopped as regressed.
- **`human_ppo_kl1_nd`** (KL 0.1, divergence stop off): flat, 1466-1621 to u550, so `human_ppo_kl1`'s stop at u110 was a dip.
  With `human_ppo` (0.3, players 1457-1621 over three seeds) and `human_ppo_t05` (player Carl Ruud 1583, estimates 1559-1808), PPO
  pulled only towards the imitation stays at the imitation's level whatever the weight; without a pull it falls.
- New options (`e34dc9e`, `rl/selfplay.py`): `teacher2` / `kl2_coef` / `kl2_decay`, a second teacher with its own weight
  (`kl_teacher2` in the PPO log), and `vf_warmup` N, only the critic learns up to update N (the actor is frozen). Smoke-tested
  on both observations; the tests pass. At the start KL(human_bc_t05 || team46_long) is about 1-3 against 0.05-0.07 to jit8, so
  the human weights are small.
- Queued at the end (after `human_kick_jit8` and the four slots runs), seed 7:
  1. `dual_anchor`: klconst_now + constant KL 0.02 to `human_bc_t05` (300 updates, control `klconst_now`).
  2. `dual_anchor_h05`: the same at 0.05: the strength / style trade-off.
  3. `human_dual`: from `human_bc_t05`, constant KL 0.15 to jit8 and 0.1 to itself (600 updates, control `human_ppo_t05`); the
     constant counterpart of `human_kick_jit8`.
  4. `human_free_vw`: `human_ppo_free` with `vf_warmup` 50 (control `human_ppo_free`): was the collapse the fresh critic's noise?
  5. `slh_free_vw`: `slh_free` with `vf_warmup` 50 on the slots net (pair `slh_free`; dashboard control `human_ppo_free`).
- About 13 h after the queue already there (about 13 h). To compare: player Elo and goals at 5v5; for the dual runs also
  `kl_teacher2` and the style on the Dataset page (direction changes/s, kick rate) against `klconst_now` and the user.

### Note 2026-12-03 16:10: the human-start net gains 400 Elo from a fading jit8 pull; the slots imitation beats the slots curriculum; four runs queued (user: "add some more training in queue based on previous results")
- **`human_kick_jit8`** (from `human_bc`, KL 0.3 to jit8 fading to 0 at u600): estimates 1509 at u0 -> 1922 at u150, then
  1677-1940 to u600; player Oskar Carlsen **1893 [1762-2025]**, the strongest net that starts from the user's play (`human_ppo`
  1457-1621 over three seeds, `human_ppo_t05` 1610). Still well under the jit8 family (jit8 2267, top net 2377), and it kept the
  T 1 imitation's jitter: 15-16.5 direction changes/s in the full evaluations (the user about 3, `human_ppo_t05` 5.3).
- **`slh_ppo`** (slots, from `human_bc_slots_t05`, constant KL 0.1 to it, spc3 recipe): flat, 1568-1905 (start 1847); player
  Bastian Gerber **1757 [1613-1901]**, calm (5.6-6.0 changes/s), and **above every slots curriculum net** at 5v5 (spc3 / spl
  players 1334-1454). On the slots observation the user's imitation is the better start. Its full evaluation took 8.2 h (the
  others 0.05-0.1 h): look at it if it happens again.
- **The slots runs without the imitation's own pull broke**: `slh_free` (no teacher) 1646 -> 1280 by u300, `slh_anchor` /
  `slh_anchor_k03` (from `spc3_s7_5v5`, pulled to the slots imitation at 0.1 / 0.03) 1448-1456 -> 1065-1079, all stopped as
  regressed. As on the 46 net: PPO from the imitation holds under a pull to itself or to a strong net, never alone.
- `dual_anchor` (klconst_now + KL 0.02 to `human_bc_t05`) running and holding: 2131-2286 to u200 (`klconst_now` 2139-2330),
  `kl_teacher2` about 1.4.
- Queued after the five already there, seed 7:
  1. `human_kick_t05`: `human_kick_jit8` from the calm `human_bc_t05` (600 updates, control `human_kick_jit8`): the same strength
     with a calmer style? The fading counterpart of `human_dual`.
  2. `hkj_klconst`: the klconst recipe (constant KL 0.15 to jit8, 300 updates) from `best:human_kick_jit8` (control
     `klconst_now`): does the human-start net close the gap to the jit8 family, and what style is left?
  3. `slh_ppo_k03`: `slh_ppo` with the self-pull at 0.03 (control `slh_ppo`): between flat (0.1) and broken (0), room for strength?
  4. `slh_ppo_min`: `slh_ppo` on the 46 human recipe (minimal rewards, lr 5e-5, default `space_ball`; control `slh_ppo`): does the
     curriculum's spacing / shaping recipe help the slots imitation or hold it back?
- About 4 h of training after the queue already there (about 4 h). To compare: player Elo and goals at 5v5, and the style
  (direction changes/s) against `human_kick_jit8`, `slh_ppo` and the user on the Dataset page.
- Next if the slots imitation stays the better slots start: a 46-input teacher for slots runs (jit8 into the 76-input net;
  `rl/selfplay.py` refuses it today), the slots counterpart of `human_kick_jit8`.

### Note 2026-12-04 08:20: the jit8 pull lifts the calm imitation to about 2000 but makes it twitch; four runs queued (user: "based on previous training add more training in queue")
- **`human_dual`** (from `human_bc_t05`, constant KL 0.15 to jit8 + 0.1 to itself): a steady climb, estimates 1660 at u0 -> 1832
  (u50) -> 1910-1974 (u250-u550) -> **2022 at u600**, still rising; player Oskar Pfeiffer **1972 [1865-2078]** (`human_ppo_t05`,
  the same start pulled only to itself: Carl Ruud 1639). **`human_kick_t05`** (the same start, KL 0.3 to jit8 fading to 0 at u600):
  1748 -> 1998 by u100, then 1740-2032; player Klara Vik **2001 [1856-2147]**, level with `human_dual` and above `human_kick_jit8`
  (Oskar Carlsen 1913, from the T 1 imitation). The calm start is as good a start as the jittery one, slightly better.
- **But every jit8-pulled net twitches**: 14-16.5 direction changes/s in the full evaluations (`human_dual` 16.4, `human_kick_t05`
  14.5, `hkj_klconst` 14.2, `dual_anchor` 14.2, `klconst_now` 12.3), against 5.3-6.0 for the imitation's own runs (`human_ppo_t05`,
  `slh_ppo`) and about 3 for the user. `human_dual`'s self-pull (0.1 to the calm imitation) did not keep it calm.
- **`hkj_klconst`** (the klconst recipe from `best:human_kick_jit8`): no gain, 1829-1951, player Casper Quist 1903 [1710-2096].
- **`dual_anchor`** (klconst_now + KL 0.02 to `human_bc_t05`): held but slid, 2286 -> 2081 at u300, player Aksel Vik 2134
  [2032-2235] against `klconst_now`'s Johan Engel 2244: the human pull costs about 100 Elo and buys no calm (14.2 vs 12.3 changes/s).
  `dual_anchor_h05` (0.05) stopped as regressed at u150 (2387 -> 1983-2113). The human anchor on team46_long is closed.
- **Critic warm-up**: `human_free_vw` (46, `vf_warmup` 50) broke again (1666 -> 1261 by u100); `slh_free_vw` (slots) held without a
  regression stop but oscillated 1398-1692, player Henrik Lorenz 1657 [1538-1776], under `slh_ppo` (1739). The slots free run
  survives with the warm-up, the 46 one does not; neither beats a pulled run.
- `slh_ppo_k03` running, `slh_ppo_min` next (queued 2026-12-03).
- Queued after them, seed 7 unless said:
  1. `human_dual_jit`: `human_dual` + `w_jitter` 0.004 (the jit7 value: 11 -> 2 changes/s on the old 54 net, never tried on the 46
     net; control `human_dual`). Strength from jit8 and the user's calm at once?
  2. `human_dual_long`: 600 more updates of `human_dual` from its best (u600, still climbing; control `human_dual`): does it reach
     the jit8 family (players 2244-2373) or settle near 2000?
  3. `klconst_jit`: `klconst_now` + `w_jitter` 0.004 (300 updates, control `klconst_now`): what a calm style costs the strongest
     line; one term on a known anchor.
  4. `human_dual_s11`: `human_dual` on seed 11 (control `human_dual`): the recipe or the seed?
- About 13 h after the two slots runs (about 8 h). To compare: player Elo and goals at 5v5, and direction changes/s
  (`behaviour.dir_changes_s` in the full evaluations) against `human_dual`, `klconst_now` and the user on the Dataset page.

### Note 2026-12-04 15:20: estimates on the performance cores, every 100 updates (user: "let's do 3!")
- Why: a run spent about 2/3 of its time in the estimated Elo (one 10-minute check every 50 updates, `slh_ppo_min`: 6.2 s of
  training + 12 s of checks per update), all in background mode (efficiency cores, low clock). More background workers do not help:
  6 processes there played 3,300 ticks/s in all against 4,140 for 3 (the efficiency cores are full).
- Change (speed only, nothing learned changes): new option `est_fg` (default 1), the estimate leaves background mode
  (`lab/ladder.py estimate --fg 1`) and plays on the performance cores (1,660 -> 8,790 ticks/s per match process); default
  `fast_every` 100 (was 50). Runs started before this keep 50 and background mode (`tracker.EST_FG_ON`). Expected about 7 s per
  update instead of 18.5 (600 updates in about 1.2 h instead of 3 h); training and placement stay on the efficiency cores and the
  thermal guard still pauses at 33 °C.
- Cost: half as many estimates per run: `regressed` (two in a row below the start) reacts after 200 updates instead of 100, a
  curriculum's `plateau` K counts twice as many updates, and the best checkpoint is picked from half as many candidates.

### Note 2026-12-05 15:40: engine-3 restart, inputs and outputs to combine, new training situations (user: "we should continue training there is nothing in the queue"; "i want you to have [different combinations], so we can pick different options for training")
- **Ratings**: engine 3 reset every rating this afternoon (0 of 256 players placed). `python3 -m elo init --workers 6` runs in the
  main checkout (user yes: "I run init, then queue"); batch 1 is queued when 5v5 players are placed, so its estimates and
  placements are on a settled ladder. Note: the player-style work (separate session) changes the rule players' files and the
  player sha (user: option B), so the ratings start over once more when it is merged; the runs of batch 1 are then re-placed.
- **19:25, after the merge** (`ff4e19b`, code and docs on main, pushed; the web app restarted on it): the brain sha voided every
  result again (0 matches counted), so `elo init --workers 6` was restarted on the merged code (`logs/elo_init_e3b.out`; the first
  one, 9340 s, finished on the old sha). `e3_anchor` is queued; `local/exp/pending_e3/start_after_init.sh` (log
  `logs/start_after_init.out`) waits for init, starts `lab/run.sh`, then queues `e3_klconst`, `e3_anchor_s11`, `e3_league` (the two
  with control `e3_anchor` validate only once it exists). After a reboot before that: `lab/run.sh` and queue them from that folder.
- **20:00, faster rule players** (user: "can we improve the rule based speed?", Python only): the same play, measured interleaved
  with the old code under the rebuild's load: rule matches -22% time, the training environment -12% (docs/architecture.md
  "Speed"). Nothing to re-rate: `tools/bench.py --check` and every golden say the matches are identical.
- **Batch 1** (existing options only, `bootstrap_end` 1, 600 updates, constant jit8 pull 0.15; the engine-3 controls of what follows):
  1. `e3_anchor`: from `anchor_bigbatch`'s best (the top engine-2 player, about 2330): the strongest line under the klconst lesson.
  2. `e3_anchor_s11`: the same on seed 11 (control `e3_anchor`): the seed spread.
  3. `e3_klconst`: `klconst_jit`'s best continued with its recipe (`w_jitter` 0.004).
  4. `e3_league`: `e3_anchor` + `opp_models` = the 6 strongest engine-2 net players of 46 / 54 inputs, PFSP 0.5 (control `e3_anchor`).
- **New code** (branch `claude/training-strategy-design-1aa59a`): observation blocks and action heads (`soccer/ai/nets/obs.py`
  BLOCKS, `soccer/ai/nets/heads.py`), a stick head (2-D Normal, learned spread, projected onto the unit disk), teachers and
  opponents of any layout or heads (a stick student learns a 9-direction teacher by the cross-entropy of its 9 directions under its
  Normal: the mean goes to the teacher's expected direction), `rl/distill.py` into any layout / heads, and four training options:
  `puzzle` (Live-page puzzles as short first-goal episodes), `replay` (restarts from where everybody was ~3 s before a goal of an
  earlier match), `league` N (the N strongest placed net players as PFSP opponents), `critic full` (centralised critic).
- **Next, after batch 1** (each one change against `e3_anchor`; judged by player Elo, agf / aga, direction changes per second):
  `io_goalsclock` (team blocks + `goals` + `clock` + `score`, 9 directions, distilled from `e3_anchor`) vs the same without;
  `io_stick` (the same blocks, `stick+kick`, distilled, then the jit8 pull) vs `io_goalsclock`; `io_min` (`me+ball`, `stick+kick`,
  from scratch: a lower bound and a curiosity); `critic_full` (+ `vf_warmup` 30); `puzzle` 0.3; `replay` 0.2; `league` 8.
  Expect a stick student of a 9-direction teacher to start slower (an uncertain teacher's expected direction is short); PPO must
  sharpen it.

### Note 2026-12-05 20:45: batch 2 queued behind batch 1 (user: "it's time to train ... the goal is to create the best agent")
- Each run is **one change against `e3_anchor`'s recipe** (start `anchor_bigbatch`'s best, constant KL 0.15 to jit8, 600 updates,
  lr 5e-5, seed 7, `bootstrap_end` 1), ordered by what is most likely to break the ~2300 plateau of the 46-input line:
  1. `e3_critic`: `critic full` + `vf_warmup` 30. A centralised critic for a 5-player team (credit assignment).
  2. `e3_selfanchor`: the pull goes to the start net itself (the strongest engine-2 player) instead of jit8: is jit8 a ceiling?
  3. `io_base`: the start distilled into `me+ball+mates+opps+flags` (56 inputs, 9 directions): what the distillation and the block
     layout cost; the pair of 4.
  4. `io_goalsclock`: distilled into `me+ball+ball_rel+goals+mates+opps+flags+clock+score` (68): do ball / goals relative to me,
     clock and score help? (pair `io_base`)
  5. `e3_puzzle`: `puzzle` 0.3. 6. `e3_replay`: `replay` 0.2.
  7. `io_stick`: 4's blocks with `stick+kick` (pair `io_goalsclock`; a stick student of a 9-direction teacher starts slower).
- The three io starts are distilled from `x_anchor_bigbatch_best` (`rl/distill.py --steps 1400 --rounds 6`, `out_5v5/io_*_start`,
  logs `logs/distill_io_*.out`). The io pairs' dashboard control is `e3_anchor` (a control must exist at queue time).
- Specs and scripts in `local/exp/pending_e3/batch2/`: `queue_batch2.sh` (log `logs/queue_batch2.out`) waits for the distills and
  for `start_after_init.sh`, then queues 1-7 in order. After a reboot before that: run it again. About 11 h after batch 1 (~6 h).
- Left out: `league 8` (waits for `e3_league`, the same question with fixed opponents), `io_min` (not a candidate for the best
  player). Next: seed 11 of every change that beats `e3_anchor`, then the winners combined. Judge by player Elo and agf / aga at
  5v5 (read again once the ratings settle), and direction changes/s.

### Note 2026-12-06 09:40: batch 1-2 flat, pickup training built and queued first, the metrics as a support for the Elo (user: "he learns also ALONE"; "random players not random teams"; "not that far in terms of elo from the current agent")
- **Overnight** (all 600 updates, stopped at budget; 5v5 player Elo ±~170 after 380-530 games, read again once settled):

  | run | the one change | player Elo | agf / aga |
  |---|---|---|---|
  | `e3_anchor_s11` | seed 11 | 2162 | 0.86 / 0.59 |
  | `e3_critic` | centralised critic + `vf_warmup` 30 | 2158 | 0.87 / **0.50** |
  | `e3_klconst` | `klconst_jit` continued | 2140 | 0.84 / 0.51 |
  | `io_goalsclock` | + ball / goals relative, clock, score (distilled, 93% agreement) | 2108 | 0.85 / 0.54 |
  | `e3_selfanchor` | pull to the start net instead of jit8 | 2090 | 0.86 / 0.56 |
  | `e3_anchor` | control | 2078 | 0.84 / 0.54 |
  | `e3_league` | the 6 strongest engine-2 nets as opponents | 2072 | 0.88 / 0.56 |
  | `io_base` | block layout, distilled (93%) | 1899 | 0.74 / 0.60 |

  Every estimate curve flat (start 2025-2274, ends 2076-2216). Nothing beyond the seed spread of the control itself (2078 / 2162).
  `io_stick`'s start: 83% agreement (a stick of a 9-direction teacher).
- **Why it may be flat**: a run is judged in pickups (one net among random players, 156 of the 264 placed 5v5 players are nets),
  but every training match had the net on all 5 seats (5 copies learning together) against a rule team or frozen nets. The
  existing `mix_seats` puts it in a rule **team**; the user wants random **players** near its level.
- **New: `--pickup P`** (`2a15c6c`): that share of the rule-group matches is a pickup, both sides drawn player by player from the
  placed players of the size, weighted exp(-((elo - level)/`pickup_sigma`)^2/2) (150; none beyond 2.5 sigma, at least the 24
  nearest), the net on `pickup_seats` (1) random seats, the others with their own brains and dropped from the update. Level =
  the start net's player Elo, then the mean of the run's last two estimates. Measured: at 2061 the pool is 115 of 264 players
  (1690-2251), **99% nets by weight** (the best rule player is about 1790); a pickup match is about 3x slower (nine nets think
  one by one; a shared per-tick frame halved the observation work).
  **The user kept the pool near-level** (2026-12-06: "keep it near-level"), no rule-player share.
- **Batch 3, first in the queue** (e3_anchor recipe): `e3_pickup` (0.5), `e3_pickup_s11`, `e3_pickup_all` (1.0); then the
  queued `e3_replay`, `io_stick`, `e3_critic_s11` (`e3_puzzle` running).
- **The match metrics predict the Elo** (read-only pilot on `local/elo.db` `pmetrics`, 264 placed 5v5 players, ~1M traced
  player-matches): ridge on the per-90 profile, leave-one-out R² 0.95 (rmse 71 Elo; nets only corr 0.98). Among the 88 players
  above 1950 the Elo spread (sd 72) is smaller than its own noise (half-interval 139): the ratings cannot rank the plateau; the
  metrics still correlate about 0.5 there (knock-ons, combos, completed passes, recoveries, take-ons, assists). Proposed: a
  **metric Elo ± interval** next to the Elo (a separate task); the Elo still judges.

### Note 2026-12-06 10:10: a clean width test queued after the pickup runs (user: "is the net big enough?" -> "Yes, after pickups")
- Today's ratings: the wide players (`wide_b256*`, 46-256-256-10) 2176 / 1984 / 2097 (metric Elo 2155 / 2025 / 2086) against
  `e3_anchor` 2078 (2102): level. The 2026-11-26 test (-39) was confounded: a wide copy of a 128-wide net, pulled to the 128-wide
  jit8 (KL 0.3), 300 updates. Inputs mattered more at the same width (`io_goalsclock` 2108 vs `io_base` 1899).
- Batch 4, after `e3_pickup_all`: `wide_pk` / `narrow_pk` (seed 7) and `wide_pk_s11` / `narrow_pk_s11` (seed 11), each pair the
  same recipe at 256 and 128 wide: `pickup` 0.5, constant KL 0.05 to jit8 (a third of today's pull), 1200 updates; wide from the
  `wide_b256` bests, narrow from `anchor_bigbatch`'s best. About 4 h a run with pickups (~16 h). Judge each pair by player Elo and
  metric Elo. If the pickup runs show no gain, the pickup share can be dropped from these before they start.

### Note 2026-12-06 11:00: crowding off the ball, a new term (user: "it doesn't make sense that one is very far from the ball and at the same time too close to the ally players"; "build and queue")
- Measured (6 matches each, 90 s, against random rule sides): `e3_critic`'s net on all five seats is more than 300 px from the
  ball 40% of the time and then has a teammate within 140 px **60%** of it (rule players 35% / **34%**); median nearest teammate
  while away from the ball **76 px** (rule players 218); near the ball 92% vs 68%. `w_space` only counts while we have the ball,
  `w_far` pulls towards the ball, `w_compact` (too stretched, harmful in t47) is the opposite of what we see.
- New option `w_space_off` (`space_off_ball` 300): while we do not have the ball, a player further than 300 px from the ball is
  penalised for every teammate within `space_radius`, the shape of `w_space` (near the ball two players may still press
  together). A crowding penalty, not a position to take, so the no-hand-made-defence rule holds; the user's decision.
- Queued after the width test: `e3_spoff` = e3_anchor's recipe + `w_space_off` 0.006 (the `w_space` weight), seed 7, control
  `e3_anchor`. To read: player Elo / metric Elo, and the off-ball crowding measured again on its player. The pickup runs may change
  the crowding on their own (strangers as teammates): compare.

### Note 2026-12-06 14:10: the pickup runs and `e3_puzzle`, no gain
| run | change vs e3_anchor | player Elo (95%) | metric Elo | agf / aga |
|---|---|---|---|---|
| `e3_anchor` / `_s11` | control | 2083 / 2162 | 2114 / 2131 | 0.83 / 0.54, 0.86 / 0.58 |
| `e3_critic` | centralised critic | 2207 [2036-2378] | 2140 | 0.89 / **0.49** |
| `e3_pickup_s11` | `pickup` 0.5, seed 11 | 2111 [1918-2305] | 2006 | 0.85 / 0.53 |
| `e3_pickup_all` | `pickup` 1.0 | 2010 [1814-2207] | 2131 | 0.81 / 0.55 |
| `e3_puzzle` | `puzzle` 0.3 | 2107 [1925-2290] | 2037 | 0.84 / 0.56 |
- `e3_pickup` (0.5, seed 7) stopped as **regressed** at u218: its start estimate came out 2266 (the same net's u0 was 2057-2059
  in the other two runs), and 1948 / 1971 at u100 / u200 counted as clearly below it. Likely the noise of one high start
  estimate, not a break; no player.
- Pickups (training next to strangers near its level) did not move the Elo either way; the metric Elo disagrees between the two
  (2006 vs 2131). The runs took 1.1-1.4 h, not the 2-3 h feared. `e3_critic` is the only run above both controls on both
  measures, still inside the intervals: its seed 11 (`e3_critic_s11`) is queued.
- The width test (`wide_pk` running, then `narrow_pk`, `wide_pk_s11`, `narrow_pk_s11`) keeps `pickup` 0.5: both widths of a pair
  share it, so the width comparison stays clean, and `wide_pk` had already started with it.


### Note 2026-12-06 16:10: the user's play on the ball as an extra loss (user: "I'm still convinced we can use my dataset, there are A LOT of games but still the bot is weak"; "build and queue")
- **How strong the user is** (197 recordings, 658k decisions; 127 complete 5v5 matches on one seat, "single" control, the other
  nine the players of random sides): 73-24-30 with teammates about 1700 against opponents about 1650, so a player Elo of about
  **2070-2160 ±320** (one seat of five barely moves a side's result). The metric Elo of the user's own traced play
  (`soccer/metrics/trace.py from_recording`, the 5v5 ridge fit) about **2250-2300** (2332 on 107 recordings with inferred touches,
  2073 on 21 exact ones; the bots in the same recordings come out +48 / −185 off their own metric Elo, so ±~150). The user is at
  the level of the best nets (2100-2200), not far above: imitating all of the user's play cannot pass them, and it reached ~1650.
- **Where the user is better**, per 90 s, all 128 single-seat 5v5 recordings against `e3_critic` (median player in brackets):
  goals **0.59** vs 0.20 (0.14), goals − xG **+0.19** vs −0.09, on target 65% vs 54%, take-ons won **61%** vs 39% (32%), progressive
  carries **0.85** vs 0.37, knock-ons 1.28 vs 2.37, distance to the ball 235-246 px vs 357-369. As many shots and box touches as
  the net; the user keeps the ball close, beats a man and finishes. Off the ball the user's teammates were bots, so the data says
  little about positioning (the imitation teams left the goal empty).
- **New option `human_bc`** W (`rl/selfplay.py`, `il/dataset.py near_ball`): W x the cross-entropy of the learner's move and kick
  on a batch of the user's decisions per minibatch, only the rows with the user's player within 60 px of the ball (127k of them,
  lag 6, mirrored; every 10th match held out). On those held-out rows the strong net presses the user's key **30%** of the time
  (CE 3.18), `human_bc` 47% (1.72): the strong nets play the ball very differently from the user. Smoke run (6 updates, W 0.1):
  held-out 0.300 -> 0.306, `kl_teacher` as without it, actor gradient norm 1.2-1.4 against 0.5-0.9 (one clip at 0.5 over both).
- Queued (e3_anchor recipe: team obs, `x_anchor_bigbatch_best`, jit8 KL 0.15 constant, 600 updates, lr 5e-5):
  `e3_hbc` (W 0.1, seed 7), `e3_hbc_lo` (W 0.03, seed 7), `e3_hbc_s11` (W 0.1, seed 11, control `e3_anchor_s11`).
- To read: player Elo / metric Elo against `e3_anchor` (2083 / 2114) and `_s11` (2162 / 2131); `bc_acc_val` over the run (how far
  towards the user); the play profile: goals, goals − xG, take-on %, knock-ons. If the profile moves towards the user's and the
  Elo does not drop, the dataset adds something PPO did not find; if the Elo drops, the jit8 pull and the user's ball play fight.

### Note 2026-12-06 19:00: training on all cores, the thermal guard watches thermal pressure (user: "the mac is not going over 30 degree while training i believe we can stress it a bit more")
- Why: the guard watched only the battery temperature (max 31.2 °C in two weeks), which barely follows the chip: on 2026-12-05
  15:00-22:00 macOS reported moderate / heavy thermal pressure for hours (load 7-8, not the runner) at 30.7 °C of battery. The
  runner's env workers sat in background mode on the efficiency cores (about 40% CPU each), the 4 performance cores mostly idle.
- Change (speed only, nothing learned changes): `lab/run.sh` starts the runner on all cores (`LAB_QOS=bg` for the old setting).
  `lab/thermal_guard.py` moves the run to the efficiency cores after 2 min of heavy pressure (2), back after 5 min of nominal (0);
  pauses at trapping (3) or above 35 °C of battery (was 33), resumes at 34 °C. `lab.py status` shows `thermal_cool`.
- Baseline (`e3_hbc`, u50-u94, efficiency cores): about 3,740 decisions/s. `e3_hbc` changes speed in the middle of its run.
- 19:20, measured: all cores 16,000 decisions/s training alone (unchanged at heavy pressure), 8,000 beside an estimate; heavy
  pressure after about 3 min; the first ease-off (2 min heavy -> efficiency cores) fell to 2,900 and waited 6 min for nominal.
  15 min: nominal 63%, moderate 11%, heavy 26% of samples, battery 30.2-30.5 °C, u150 -> u456 (2.9 s per update with the
  estimates; e3_anchor took 5.2). User, for running 24/7 without wearing the Mac out: the **middle setting** (ease off after
  1 min at heavy, back after 1 min at moderate or below), and the battery capped at 80% (AlDente).

### Note 2026-12-06 21:15: imitation of the user on the ball costs strength; the overnight queue (user: "I sped up the training a bit, add something more to the queue, I'll check tomorrow morning"; "estimate it due to 8am, you can add more")
| run | `human_bc` | player Elo (95%) | metric Elo | `bc_acc_val` u0 -> u600 | goals / shots per 90 s | take-ons won % |
|---|---|---|---|---|---|---|
| `e3_anchor` | 0 | 2092 [1940-2243] | 2110 | (0.30) | 0.18 / 0.83 | 42 |
| `e3_hbc_lo` | 0.03 | 1956 [1760-2151] | 1961 | 0.30 -> 0.42 | 0.12 / 0.63 | 33 |
| `e3_hbc` | 0.1 | 1885 [1695-2075] | 1828 | 0.30 -> 0.45 | 0.10 / 0.54 | 35 |
| `e3_hbc_s11` | 0.1 | regressed at u315 (2225 -> 1836 / 1840) | | 0.30 -> 0.45 | | |
- The net learned the user's keys on the ball (held-out agreement 45%, the whole-game imitation `human_bc` 47%) and got
  **worse at what the user is good at**: fewer goals and shots, a lower take-on rate, a dose-response in Elo. Copying the key
  presses does not copy what makes them work (timing against the defender, what the user saw over several frames); move
  entropy rose (0.88 -> 1.05) and `kl_teacher` with it (0.27 -> 0.33-0.37): the user's ball play and the jit8 pull fight.
  To "not good" as a constant loss. One test left: `e3_hbc_fade` (0.1 fading to 0 at u300, 900 updates), the pattern
  that let the human starts gain 400 Elo (2026-12-03).
- Training is now about 4 s per update (8 before), a 600-update run about 0.7 h with its evaluation.
- **The plateau**: every strong-line run of engine 3 lands at 2000-2240 (seed noise about ±80, intervals ±130); the top players
  are still the Nov 25-26 runs: Tobias Ulvaeus (`gen2_s11`) 2237, Signe Graf (`anchor_marathon`, 3000 updates, the jit8 pull
  fading 0.3 -> 0) 2236, `dist_team46` 2235 (the jit8 player 2130). Of the recent ones only `e3_critic` (2180, metric Elo 2125,
  aga 0.51) is above both controls. Width so far: `wide_pk` 2065, `narrow_pk` 2022 (seed 7, overlap).
- Queued after `e3_critic_s11` (team obs, lr 5e-5; ends about 08:35 except the last), all with `critic full` + `vf_warmup` 30
  except `e3_hbc_fade`:
  1. `crit_marathon`: from `x_anchor_bigbatch_best`, the jit8 pull 0.15 fading to 0 at u2000, 2000 updates, seed 7 (control
     `e3_critic`): the long fading pull of the top player plus the critic.
  2. `top_critic` / 4. `top_critic_s11`: e3_critic's recipe (constant KL 0.15, 600 updates) from `best:anchor_marathon`, seeds
     7 / 11: can the best recipe lift the best net? A high start makes a regression stop more likely.
  3. `e3_hbc_fade` (above, control `e3_hbc`).
  5. `crit_k05`: e3_critic with constant KL 0.05, 1200 updates: a looser anchor with the critic.
  6. `crit_marathon_s11`: seed 11 of 1 (runs past 08:00).
  The seed-11 runs show `e3_anchor_s11` as their control (`e3_critic_s11` did not exist at queue time); their pair is `e3_critic_s11`.
- To read in the morning: player Elo / metric Elo / aga against `e3_critic` and Signe Graf (2236), each run's estimates.

### Note 2026-12-06 21:35: the small sizes again (user: "we should train some 1v1 2v2 and 3v3 sometimes as well")
- At 1v1-3v3 the rule players lead: the best net is first at 1v1 (Signe Ekberg, `cur2_1v1`, 1905; the best rule player 1877),
  fifth at 2v2 (Mats Winkler, `spc3_s11_4v4`, 1723; rule 1743) and below the top eight at 3v3 (Mats Winkler 1694; Lars Holm
  1840). Only the 43 slots nets (the curricula of Nov 27 - Dec 1, before engine 3) play these sizes; the strong team46 line is 5v5 only.
- Smoke runs (4 updates, today's code): pickups work at 3v3 and 1v1 with the slots net (pool level 1694 / 1905 from the start's
  player, 117 / 74 players near it); small matches simulate 2-3x faster than 5v5.
- Queued between the 5v5 runs, one per size: the best net of the size continued at that size on the spc3 stage recipe (slots,
  lr 3e-5, ball shaping 0.5, `w_space` 0.012, `space_ball` 0) + `pickup` 0.5, 1000 updates, seed 7: `s3_pk` (from
  `best:spc3_s11_4v4`, after `e3_replay`), `s2_pk` (the same start, after `crit_marathon`), `s1_pk` (from `best:cur2_1v1`, after
  `e3_hbc_fade`). Each is estimated and placed at its own size. To read: its player's Elo at the size against its start's player
  and the best rule players there.
- From now on a batch gets a small-size run now and then (the user's wish), not only 5v5.

### Review 2026-12-07 08:15: the overnight queue (batches 4-7), and batch 8
Player Elo at the run's size (± 95%, games), metric Elo, agf / aga; the new players have 380-600 games and are still settling.

| run | change | player Elo | metric Elo | agf / aga |
|---|---|---|---|---|
| `e3_anchor` / `_s11` | control (KL 0.15 to jit8, 600 upd) | 2077 / 2135 | 2109 / 2167 | 0.83 / 0.53, 0.84 / 0.57 |
| `e3_critic` / `_s11` | `critic full` | 2176 / 2096 ±177 | 2168 / 2018 | 0.90 / 0.54, 0.80 / 0.56 |
| `crit_k05` | critic, KL 0.05, 1200 upd | **2279** ±198 (384) | 2162 | 0.89 / 0.52 |
| `top_critic` / `_s11` | critic recipe from `best:anchor_marathon` | 2264 / 2104 | 2171 / 2192 | 0.89 / 0.51, 0.84 / 0.58 |
| `crit_marathon` | critic, KL 0.15 -> 0 at u2000 | 2240 ±174 | 2208 | 0.95 / 0.61 |
| `e3_spoff` | `w_space_off` 0.006 | 2205 ±163 | 2122 | 0.88 / 0.55 |
| `e3_replay` | `replay` 0.2 | 2083 | 2085 | 0.82 / 0.55 |
| `io_stick` | stick head | 1852 | 1846 | 0.74 / 0.65 |
| `wide_pk` / `_s11` | 256 wide, pickup 0.5, KL 0.05 | 2098 / 2103 | 2023 / 2049 | |
| `narrow_pk` / `_s11` | 128 wide, same | 2040 / 2205 | 2100 / 2151 | |
| `e3_hbc_fade` | human_bc 0.1 fading to 0 at u300, 900 upd | 2120 ±188 | 2070 | 0.87 / 0.56 |

- 5v5: the critic runs hold four of the top five places (`crit_k05` first, `top_critic` second, `crit_marathon` fourth;
  the settled `dist_team46` 2242 third), but every interval overlaps and the seed-11 twins land 80-160 lower. The estimates
  stay flat (2050-2300) across all 2000 updates of `crit_marathon`; the fading pull reached 0 without a collapse (with the
  critic), and without a climb. The kept best is the highest of 7-20 noisy estimates, so a new player's first rating leans high.
- Width: no effect (256 wide 2098 / 2103, 128 wide 2040 / 2205). `io_stick` is clearly weaker (1852). `e3_replay` no change.
- `e3_spoff` +128 over `e3_anchor` on seed 7 (overlap): the one reward term worth a second seed.
- The dataset: `e3_hbc_fade` recovers to 2120 from `e3_hbc`'s 1885 once the imitation is gone, but does not beat the control.
  Imitating the user's keys on the ball does not add strength; closed unless a new idea comes up.
- Small sizes: **`s1_pk` (Yaya Shapiro) is first at 1v1 with 2101** (its start Signe Ekberg 1906, the best rule player 1877).
  `s3_pk` (Yuto Meier) 1723, tenth at 3v3 (start 1697, Lars Holm 1841). `s2_pk` (Yassine Zhang) placed at 1561 (72 games) below
  its start (1724) while its estimates rose 1708 -> 2021: to re-read after more games. The small runs take 0.2-0.4 h per 1000
  updates; their PPO steps are tiny (KL ~0.001, clip fraction < 1% at lr 3e-5).
- Batch 8 (queued after `crit_marathon_s11`, ends about 18:00): critic recipe = `critic full`, `vf_warmup` 30, constant KL 0.05,
  1200 updates, lr 5e-5 (`local/exp/pending_e3/batch8`):
  1. `crit_k05_s11`: the top recipe on seed 11.  2. `s1_pk2`: 1v1 from `best:s1_pk`, lr 6e-5, 1500 updates.
  3. `e3_spoff_s11` (control `e3_anchor_s11`).  4. `tchr_top` / 9. `tchr_top_s11`: the critic recipe pulled to the settled top
  player (`x_dist_team46_best`, 2242) instead of jit8 (2130): every anchored run sits near its teacher's level.
  5. `s3_pk2`: 3v3 from `best:s3_pk`, lr 6e-5, 1500 updates.  6. `crit_spoff` / 10. `crit_spoff_s11`: the critic recipe +
  `w_space_off` 0.006.  7. `gen3_crit` / 11. `gen3_crit_s11`: the critic recipe from `best:crit_k05`.
  8. `s2_pk_s11`: `s2_pk` on seed 11 (same recipe).
  The seed-11 5v5 runs show `e3_critic_s11` as their control; their pair is `crit_k05_s11`.
- To read: each pair over both seeds (`runs --group seed`), `tchr_top` against `crit_k05`, the small runs against their starts
  and the best rule players at their size.

### Note 2026-12-07 08:25: batch 9 ("add more, just in case")
- The PPO steps are small: at 5v5 KL 0.0013 per update and clip fraction about 1% (lr 5e-5, `crit_k05`, `e3_critic`); at 1v1
  KL 0.0001 and clip fraction about 0 (`s1_pk`, lr 3e-5). PPO usually works near KL 0.01, so the learning rate is a lever not yet tried
  on the critic recipe (the 46-input line held at lr 1e-4 before: `b256_lr1e4_s23`, 2206).
- Queued after batch 8 (ends about 01:00; `local/exp/pending_e3/batch9`): `crit_lr15` / `crit_lr15_s11` (`crit_k05` at lr 1.5e-4),
  `crit_k05_s23` and `tchr_top_s23` (third seeds of the top recipe and of the stronger teacher), `tchr_top_k15` (pull 0.15 to
  `dist_team46`'s best), and small sizes: `s2_lr` (2v2 from Mats Winkler at lr 1.5e-4), `s1_lr` (1v1 from `best:s1_pk` at lr 2e-4,
  pair `s1_pk2` at 6e-5), `s3_pk_s11` (`s3_pk` on seed 11). The seed-23 runs show `crit_k05` as their control (no engine-3 seed-23 run).

### Note 2026-12-07 09:10: nobody in the centre for the tap-in (user: "the biggest mistake is still positioning")
- The user: with the ball on the side, no one is in the centre waiting for a tap-in. Measured (`tools/box_presence.py`, 8 matches
  per side against a side of average rule players, five copies of a net per side):

  | side | ball wide in the final third (of possession) | someone in front of goal then | nearest teammate to the goal |
  |---|---|---|---|
  | `crit_k05` x5 (Zakaria Buchanan) | 38% | 4.5% | 354 px |
  | `dist_team46` x5 (Ingrid Keller) | 38% | 2.0% | 344 px |
  | average rule players | 12% | 64% | 221 px |

  "In front of goal": within 220 px of the goal line and inside the goal's width, not the player nearest the ball. The nets take
  the ball to the wing far more often and then leave the centre empty.
- New term `w_box` (rl/env.py, off by default; docs/rewards.md): while our team has the ball wide in the final third (beyond a
  third of the half, further than `box_wide` 160 px from the middle line), the player nearest the penalty spot (not the one
  nearest the ball, not the keeper) earns `w_box`, falling to 0 at `box_reach` 300 px. One term at a time, on the top recipe.
  Its size at the start net: about 1e-4 per player-decision at 0.01 (`w_space` -1.5e-3, goals 6e-3).
- Queued first (after the running `crit_k05_s11`): `crit_box` (`crit_k05` + `w_box` 0.03, seed 7), `crit_box_s11`, `crit_box_hi`
  (0.08). To read: the player Elo against `crit_k05` / `crit_k05_s11`, and `tools/box_presence.py` on each run's player (does the
  centre fill, do the goals follow).

### Review 2026-12-08 01:30: batches 8-10, and batch 11 (user: "queue something more till 1pm")
Player Elo at the run's size (± 95%), metric Elo, agf / aga; crit = `critic full`, constant jit8 pull 0.05, 1200 updates.

| run | change | Elo | metric Elo | agf / aga |
|---|---|---|---|---|
| `crit_k05` / `_s11` | crit (top recipe) | 2239 ±153 / 2213 ±157 | 2121 / 2160 | 0.87 / 0.54, 0.95 / 0.59 |
| `crit_marathon` / `_s11` | crit, pull 0.15 -> 0 at u2000 | **2280** / 2074 | 2230 / 2116 | 0.97 / 0.59, 0.84 / 0.58 |
| `tchr_top` / `_s11` | pull to `dist_team46`'s best | 2226 / 2137 | 2130 / 2240 | 0.92 / 0.63, 0.92 / 0.64 |
| `crit_spoff` / `_s11` | + `w_space_off` 0.006 | 2138 / 2172 | 2109 / 2064 | |
| `e3_spoff_s11` | `w_space_off`, seed 11 | 2060 (`e3_anchor_s11` 2128) | 2136 | |
| `crit_lr15` | lr 1.5e-4 | 1993 ±196 | 2071 | 0.89 / 0.64 |
| `crit_box` / `_s11` | + `w_box` 0.03 | 2091 / 2187 | 2145 / 2106 | 0.91 / 0.57, 0.91 / 0.56 |
| `crit_box_hi` | + `w_box` 0.08 | 2154 | 2120 | 0.84 / 0.57 |
| `s1_pk2` (1v1) | from `best:s1_pk`, lr 6e-5, 1500 upd | **2437** ±189 (504) | | 4.79 / 0.14 |
| `s3_pk2` (3v3) | from `best:s3_pk`, lr 6e-5 | diverged u268 | | |
| `s2_pk_s11` / `s2_lr` (2v2) | seed 11 / lr 1.5e-4 | 1781 / 1789 (72 games) | 1881 / 1795 | |

- 5v5: still a plateau at about 2200; seeds move a run by 100-200. Less off-ball crowding (`w_space_off`) adds nothing on two
  recipes and two seeds; a higher learning rate costs strength; a stronger teacher does not lift it.
- **`w_box` barely changed the play** (`tools/box_presence.py`, 8 matches against average rule players):

  | run | someone in front of goal (ball wide in the final third) | nearest teammate to the goal | ball wide (of possession) |
  |---|---|---|---|
  | `crit_k05` / `_s11` | 4.5% / 3.8% | 354 / 371 px | 38% / 39% |
  | `crit_box` / `_s11` (0.03) | 3.9% / 7.2% | 368 / 304 px | 42% / 43% |
  | `crit_box_hi` (0.08) | 3.6% | 300 px | 45% |

  Rule players: 64%, 221 px. At these weights the term is small next to the jit8 pull (jit8 never goes to the centre); the
  nearest teammate comes 50 px closer but nobody stands in front of goal.
- Small sizes: **`s1_pk2` is first at 1v1 with 2437** (+380 over `s1_pk`): lr 6e-5 works there. At 3v3 the same lr diverged.
- `gen3_crit` / `gen3_crit_s11` failed at start: the frozen benchmark (`load_net`) was built without the critic's input width
  of a `critic full` net; fixed (2026-12-08), starts from crit nets now load.
- Batch 11 (after `tchr_top_s23`, ends about 12:30-13:00; `local/exp/pending_e3/batch11`): `crit_boxx` / `crit_boxx_s11`
  (`w_box` 0.2), `crit_box_free` (`w_box` 0.2, the pull fading 0.05 -> 0 at u600: does the anchor hold the positions?),
  `gen3_cm` / `_s11` / `_s23` (crit recipe from `best:crit_marathon`, 2280), `s1_pk3` / `s1_pk3_s11` (1v1 from `best:s1_pk2`,
  lr 6e-5), `s2_pk2` (2v2 from `best:s2_pk_s11`, lr 3e-5), `s3_pk3` (3v3 from `best:s3_pk`, lr 3e-5, 2000 updates).
- To read: Elo against the controls, and `tools/box_presence.py` on `crit_boxx`, `crit_boxx_s11`, `crit_box_free`.

### Review 2026-12-08 11:00: batch 11, a look back through the notebook, batch 12 (user: "some training finish, give it a tought about them and the proceed to enqueue new trainings"; "is there something in the past that changed? maybe something that we experimented in the past that now maybe works?")
Player Elo at the run's size (95%), metric Elo, agf / aga. "Crit" means `critic full`, a constant jit8 pull of 0.05 and 1200 updates.

| run | change | Elo [95%] (games) | metric Elo | agf / aga |
|---|---|---|---|---|
| `crit_k05` / `_s11` / `_s23` | crit (control) | 2189 / 2227 / 2200 | 2113 / 2155 / 2125 | 0.87 / 0.56, 0.95 / 0.58, 0.93 / 0.60 |
| `crit_boxx` / `_s11` | + `w_box` 0.2 | 2134 / **2275** [2079-2472] (436 / 408) | 2145 / 2250 | 0.90 / 0.60, 0.93 / 0.55 |
| `crit_box_free` | `w_box` 0.2, pull fading 0.05 -> 0 at u600 | diverged at u610 | | |
| `gen3_cm` | crit from `best:crit_marathon` (2258) | 2176 (416) | 2131 | 0.92 / 0.55 |
| `tchr_top_k15` / `tchr_top_s23` | pull 0.15 / seed 23 to `dist_team46`'s best | 2087 / 2130 | 2105 / 2162 | |
| `crit_lr15_s11` | lr 1.5e-4, seed 11 | 2143 | 2105 | 0.89 / 0.60 |
| `s1_lr` (1v1) | from `best:s1_pk`, lr 2e-4 | **2399** (410) | | 5.13 / 0.10 |
| `s1_pk3` (1v1) | from `best:s1_pk2`, lr 6e-5 | 2157 (96) | | 4.29 / 0.26 |
| `s2_pk2` (2v2) | from `best:s2_pk_s11` (1785), lr 3e-5 | **1928** (96), first | 2194 | 1.91 / 0.52 |
| `s3_pk_s11` (3v3) | `s3_pk` on seed 11 | **1842** (168), first | 1768 | 1.11 / 0.58 |

- **5v5: the plateau holds.**
  - The `w_box` 0.2 pair averages 2205, the same as the three `crit_k05` seeds (2205).
  - `crit_boxx_s11` is first at 5v5 but inside every interval.
  - `gen3_cm` lands below its start, the second time a generation does not stack (`gen2*`, 2026-11-26).
  - `tchr_top_k15` (a stronger pull to the stronger teacher) is lower, not higher.
- **`w_box` 0.2 does not move the positions** (`tools/box_presence.py`, 8 matches per side against average rule players):
  - Someone is in front of goal while the ball is wide in the final third 3.0% / 5.2% of that time (control `crit_k05_s23` 3.6%,
    `crit_k05` 4.5%); the nearest teammate is 308 / 318 px from goal (314-371).
  - Per decision the term pays +0.0014 on average (`reward_terms`), while the pull costs about 0.05 x 0.35 = 0.017.
- **Without the pull the net breaks.**
  - `crit_box_free` held to u400 (estimates 2049-2235), fell to 1902 at u500, and was stopped as diverged at u610 (training points
    2.92 -> 1.75).
  - `kl_teacher` rose from 0.33 to 1.6.
  - This is the fifth way the free net has failed (Findings, "The teacher anchor").
- **Small sizes: the nets now lead 1v1, 2v2, 3v3 and 4v4.**
  - 1v1 takes a high learning rate (2e-4 = 6e-5).
  - Continuing the 1v1 leader did not add (`s1_pk3`, still settling), but continuing at 2v2 did (+143).
- **Looking back through the notebook** (the user's question; now the section "Worth another look"). Three past results were found
  under conditions that no longer hold:
  1. Rollout 512 was the only recipe change that ever helped (11-24), but only on the rollout-128 line without a critic.
  2. The unanchored decline was put down to the loss (11-17), but no free run ever dropped the dense rewards.
  3. Strong opponents were tried with engine-2 nets under KL 0.15, while today two thirds of the rollouts are rule games the net
     wins 2.94 of 3.
  - Width, generations, a higher lr at 5v5 and the extra reward terms stay closed: each was repeated under the new conditions.
- **The notebook was restructured** (this commit). New sections above the Log: Where we stand, Standing decisions (grouped, with a
  Superseded list), Findings by topic, Worth another look, Eras and scales, and an entry template. The dated entries are unchanged.
  The old top sections (history before the pipeline, the 2026-11-16 queue and changes, the wall term, the net convention) moved into
  the Log.
- **Batch 12** (`local/exp/pending_e3/batch12`, after `s1_pk3_s11`, about 13:15 -> 22:30):
  1. `free_min`: crit with no teacher.
  2. `s4_pk`: 4v4 from `best:spc3_s7_4v4` (1919).
  3. `free_goals`: `free_min` with every dense term at 0 (goals and the fixed time cost).
  4. `crit_b512`: rollout 512, 600 updates.
  5. `s2_pk3`: 2v2 from `best:s2_pk2`.
  6. `crit_league`: `league` 8.
  7. `crit_b512_s11`.
  8. `s3_pk4`: 3v3 from `best:s3_pk_s11`.
  9. `crit_league_s11`.

  The small runs use the slots-pickup recipe at lr 3e-5 for 1500 updates. The free runs keep the divergence and regression stops.
  `free_goals` shows `crit_k05` as its control (a control must exist at queue time); its pair is `free_min`.
- To read:
  - `free_min` against `free_goals`: does either hold, and how fast does `kl_teacher`-free play drift? If `free_goals` holds where
    `free_min` breaks, the dense rewards break the free net, and `w_box` without the pull becomes testable.
  - `crit_b512*` and `crit_league*` against the `crit_k05` seeds.
  - The small runs against their starts.

## Entry template
Copy this for a new Log entry: one per review or queue, appended at the end of the Log, above this template.

```
### Review|Note YYYY-MM-DD HH:MM: <the question in a few words> (user: "<the user's words>")
<one line: what is compared, on which scale; abbreviations of the recipe used in the table>

| run | change | control | Elo [95%] (games) | metric Elo | agf / aga |
|---|---|---|---|---|---|

- What it shows: one claim per bullet, with its numbers; say when it is inside the intervals or the seed spread.
- Findings changed: which lines of "Findings by topic" / "Worth another look" (and rows of docs/rewards.md) moved, and how.
- Queued: batch folder (`local/exp/pending_e3/batchN`), the runs in order with one line each, the expected end.
- To read: what to compare when they finish.
```
Then rewrite "Where we stand".
