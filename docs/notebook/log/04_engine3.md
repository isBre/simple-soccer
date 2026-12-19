# Log 4: engine 3 (2026-12-05 – now)

Part of the lab notebook: start at [experiment_log.md](../../experiment_log.md). The current log: player Elo in pickups on engine 3, metric Elo from 2026-12-06. **New entries go at the end of this file** (template below).

Dated entries, oldest first. A **Review** reads finished runs; a **Note** records a change, a measurement or a queue.

Previous: [Log 3: players and teams, engine 2 (2026-11-27 – 12-04)](03_players_engine2.md)

## Entry template
Copy this for a new Log entry: one per review or queue, appended at the end of this file.

```
### Review|Note YYYY-MM-DD HH:MM: <the question in a few words> (user: "<the user's words>")
<one line: what is compared, on which scale; abbreviations of the recipe used in the table>

| run | change | control | Elo [95%] (games) | metric Elo | agf / aga |
|---|---|---|---|---|---|

- What it shows: one claim per bullet, with its numbers; say when it is inside the intervals or the seed spread.
- Findings changed: which lines of notebook/findings.md / notebook/revisit.md (and rows of docs/rewards.md) moved, and how.
- Queued: batch folder (`local/exp/pending_e3/batchN`), the runs in order with one line each, the expected end.
- To read: what to compare when they finish.
```
Then rewrite "Where we stand" in [experiment_log.md](../../experiment_log.md).

## Entries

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
  - This is the fifth way the free net has failed ([findings.md](../findings.md), "The teacher anchor").
- **Small sizes: the nets now lead 1v1, 2v2, 3v3 and 4v4.**
  - 1v1 takes a high learning rate (2e-4 = 6e-5).
  - Continuing the 1v1 leader did not add (`s1_pk3`, still settling), but continuing at 2v2 did (+143).
- **Looking back through the notebook** (the user's question; now [revisit.md](../revisit.md)). Three past results were found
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
  Later the same day (user: "a better .md file structure rather than a huge one, so the agent can use only the file that he needs")
  the notebook was split into files: `docs/experiment_log.md` (the index and where we stand), `notebook/decisions.md`,
  `findings.md`, `revisit.md`, `eras.md`, and one log file per era (`notebook/log/01-04`); the Lab's Docs page lists them under Notebook.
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

### Review 2026-12-09 08:05: batch 12, the free net breaks on entropy, batch 13 (user: "new trainings")
Player Elo at the run's size (95%), metric Elo, agf / aga, read 2026-12-09 08:00 (the batch-12 players have 270-1060 games). Crit =
`critic full`, constant jit8 pull 0.05, 1200 updates; controls `crit_k05` / `_s11` / `_s23` now 2212 / 2168 / 2180.

| run | change | control | Elo [95%] (games) | metric Elo | agf / aga |
|---|---|---|---|---|---|
| `free_min` | crit, no pull | `crit_k05` | diverged u106 | | |
| `free_goals` | no pull, goals and time cost only | `free_min` | diverged u138 | | |
| `crit_b512` / `_s11` | rollout 512, 600 updates | `crit_k05` / `_s11` | 2183 [2063-2302] / 2132 (1062 / 978) | 2127 / 2125 | 0.88 / 0.56, 0.87 / 0.59 |
| `crit_league` / `_s11` | `league` 8 | `crit_k05` / `_s11` | 2048 [1922-2174] / 2219 (946 / 938) | 2083 / 2181 | 0.85 / 0.61, 0.90 / 0.56 |
| `gen3_cm_s11` / `_s23` | crit from `best:crit_marathon` | `crit_k05_s11` / `_s23` | 2216 / 2145 | 2136 / 2175 | |
| `s2_pk3` (2v2) | from `best:s2_pk2` (1983) | `s2_pk2` | **2117** [1996-2237] (268), first | 2096 | 1.96 / 0.42 |
| `s3_pk3` (3v3) | from `best:s3_pk` (1862), 2000 upd | `s3_pk` | 1905 (484); also first at 4v4 (1926) | 1904 | 1.16 / 0.56 |
| `s3_pk4` (3v3) | from `best:s3_pk_s11` (1888) | `s3_pk_s11` | **1967** [1858-2076] (472), first | 1879 | 1.22 / 0.53 |
| `s4_pk` (4v4) | from `best:spc3_s7_4v4` (1884) | `spc3_s7_4v4` | 1821 (830) | 1814 | 0.88 / 0.54 |
| `s1_pk3_s11` (1v1) | from `best:s1_pk2` | `s1_pk2` | regressed u514 | | |

- **The free net breaks without the dense rewards too.**
  - `free_goals` breaks like `free_min` (training points 2.94 -> 1.75 by u140).
  - So the 2026-11-17 reading ("a loss problem, not a reward term") holds, and the reward set is cleared.
  - Both runs' PPO logs show the same thing: from about u40 the move entropy climbs 0.80 -> 1.1-1.2 and the kick entropy drifts,
    while `crit_k05` (the same start and seed, with the pull) holds 0.80-0.90.
  - KL per update (0.001-0.002), clip fraction (~1%) and explained variance (0.95-0.98) look the same in all three runs.
  - With the advantages normalised and mostly noise, the entropy bonus (`ent` 0.003) is the one steady push left once the pull is
    gone; the jit8 pull was also holding the entropy down.
  - Batch 13 tests it (`free_ent0*`, `crit_ent0*`).
- **Rollout 512 and a league of today's nets add nothing** at 5v5 (means 2158 and 2134 against 2190): both closed in `revisit.md`.
  A third generation lands at its start's level or below on all three seeds (`gen3_cm*` 2145-2216).
- **Small sizes keep climbing when the leader is continued**: 2v2 +134 (`s2_pk3`, 2117), 3v3 +79 (`s3_pk4`, 1967).
  - The 3v3 net `s3_pk3` is first at 4v4 too, above the 4v4 runs.
  - `s4_pk`, trained at 4v4 from the old 4v4 leader, went down. 1v1 stopped stacking (`s1_pk3` below its start, `s1_pk3_s11`
    regressed).
- Findings changed: "The teacher anchor" (the dense rewards are cleared; entropy is the likely cause), "PPO step size" (rollout
  512 refuted with the critic), "Opponents" (league refuted), "Generations" (three seeds), "Small sizes" (stacking at 2v2 / 3v3,
  3v3 nets at 4v4). `revisit.md`: rollout 512 and the league closed; free training and `w_box` without the pull moved to batch 13.
- The runner had stopped when the queue ran out (2026-12-08 20:50); it was started again with batch 13.
- **Batch 13** (`local/exp/pending_e3/batch13`, from 08:00, about 8 h):
  1. `free_ent0`: crit with no pull and `ent` 0. Does it hold now? Pair `free_min`.
  2. `s2_pk4`: 2v2 from `best:s2_pk3`.
  3. `crit_ent0`: `crit_k05` with `ent` 0. Does the bonus cost strength under the pull?
  4. `s3_pk5`: 3v3 from `best:s3_pk4`.
  5. `free_ent0_box`: `free_ent0` + `w_box` 0.2, the tap-in term without the pull that drowned it. It breaks early, cheaply, if
     `free_ent0` does.
  6. `s4_pk3`: 4v4 from `best:s3_pk3`.
  7. `free_ent0_s11`.
  8. `s2_pk4_s11`.
  9. `crit_ent0_s11`.
  10. `s3_pk5_s11`.

  The small runs use the slots-pickup recipe at lr 3e-5 for 1500 updates.
- To read:
  - `free_ent0*`: stop reason, move entropy and training points over the run. If they hold to u1200, rate them against
    `crit_k05`; a free net that holds is the first one that can leave jit8's level.
  - `crit_ent0*` against the `crit_k05` seeds.
  - `free_ent0_box` with `tools/box_presence.py`.
  - The small runs against their starts.

### Review 2026-12-09 16:40: batch 13, why the free net breaks, batches 14 / 15 (user: "based on previous run you must find other experiment training")
Player Elo at the run's size (95%), metric Elo, agf / aga, read 2026-12-09 15:05 (the batch-13 players have 100-440 games; new
players lean high, read again). Crit = `critic full`, constant jit8 pull 0.05, 1200 updates; free = crit without the pull, 600
updates (batch 14).

| run | change | control | Elo [95%] (games) | metric Elo | agf / aga |
|---|---|---|---|---|---|
| `free_ent0` / `_s11` / `free_ent0_box` | free, `ent` 0 (`_box`: + `w_box` 0.2) | `free_min` | diverged u108 / u106 / u104 | | |
| `crit_ent0` | crit, `ent` 0 | `crit_k05` (2198, 1270 g) | 2119 [1938-2300] (442) | 2168 | 0.85 / 0.61 |
| `crit_ent0_s11` | crit, `ent` 0 | `crit_k05_s11` (2166) | **2250** [2062-2437] (416), first at 5v5 | 2124 | 0.90 / 0.56 |
| `s2_pk4` / `_s11` (2v2) | from `best:s2_pk3` | `s2_pk3` (2108) | 2037 [1869-2205] / 2125 [1947-2304] (98 / 120) | 1948 / 2113 | |
| `s3_pk5` / `_s11` (3v3) | from `best:s3_pk4` | `s3_pk4` (1954) | 1969 [1782-2157] / 1900 [1702-2099] (156 / 144) | 1912 / 1841 | 1.19 / 0.53 |
| `s4_pk3` (4v4) | from `best:s3_pk3` | `s3_pk3` (1929 at 4v4) | 1847 [1655-2038] (240) | | |
| batch 14 phase A | | | stop update (training points at the stop, start) | | |
| `free_rules` | free, 3 rule workers, no self-play | `free_min` (u106) | diverged u104 (1.67, 2.91) | | |
| `free_self` | free, 1 rule + 2 self-play workers | `free_min` | diverged u128 (1.78, 2.66) | | |
| `free_shuf` | free, advantages shuffled (`adv_shuffle` 1: no signal) | `free_min` | diverged **u246** (1.74, 2.85); estimate u100 -418 | | |
| `free_lr1e5` | free, lr 1e-5 | `free_min` | diverged u170 (1.99, 2.94); holds 2.95 to u100 | | |
| `free_ep1` | free, 1 epoch (15 Adam steps per update) | `free_min` | diverged u136 (1.97, 2.88) | | |
| `free_g99` | free, gamma 0.99 | `free_min` | diverged u114 (2.02, 2.93) | | |
| `free_b512` | free, rollout 512 | `free_min` | diverged u74 (2.00, 2.90) | | |
| `s3_crit` (3v3) | `s3_pk5` recipe + `critic full`, `vf_warmup` 30 | `s3_pk5` | diverged u112 (1.25, 1.92) | | |
| `s2_crit` (2v2) | `s2_pk3` recipe + `critic full` | `s2_pk3` | diverged u116 (0.98, 2.09); estimate u100 -836 | | |

- **The entropy bonus is not why the free net breaks**: with `ent` 0 all three free runs diverged at u104-108 and the move
  entropy still climbed (0.81 -> 1.09). Under the pull `ent` 0 is level with `ent` 0.003 (`crit_ent0*` 2119 / 2250 against
  2198 / 2166, inside the intervals).
- **Nothing in the PPO step holds the free 5v5 net**: the opponents (`free_rules` / `free_self`), a 5x smaller lr, 4x fewer Adam
  steps, a shorter horizon and a 2x batch all break between u74 and u170. The smaller steps only delay the start; once the
  training points begin to fall they fall as fast as in `free_min` (`free_lr1e5` 2.84 -> 0.83 in u120-u220).
- **The real advantages break it about twice as fast as noise**: with the advantages shuffled the net drifts and breaks at u246,
  with the real ones at u106. What the free net learns from its own advantages makes it worse.
- **The centralised critic breaks the small sizes** that climb without it: `s3_crit` and `s2_crit` diverged at u112 / u116 from
  the nets their recipe improves (or holds) with the start's own critic. Under the jit8 pull at 5v5 the same critic gives the best
  nets. Suspect: the full critic reads the clock and the score, but the whistle is bootstrapped (`bootstrap_end` 1, decided
  2026-12-05 because the net sees no clock), so the critic is trained to value play past the end of a match it can see is over.
  The old free runs on the local critic broke later (`minimal` u242, 2026-11-16, engine 2), about where `free_shuf` breaks.
- **Small sizes stopped stacking**: 2v2 and 3v3 one more generation land level with their starts; the 4v4 run from `s3_pk3` is
  below its start's 4v4 rating.
- Findings changed: "The teacher anchor" (entropy refuted; phase A), "The critic" (it breaks the small sizes, suspect the
  whistle), "Generations and length" (stacking stopped at 2v2 / 3v3), "Small sizes" (`s4_pk3`). `revisit.md`: entropy and
  `w_box` without the pull closed; the slots 5v5 stage queued; the whistle with the full critic added.
- Queued, **batch 14** phase B (`local/exp/pending_e3/batch14`, after phase A, ~10 h): `crit_k02` (running), `s5_pk` (slots 3v3
  net `s3_pk3` trained at 5v5, no pull), `s3_crit_s11`, `crit_k01`, `s5_kl` (`s5_pk` + 0.05 jit8 pull), `s2_crit_s11`,
  `crit_k02_s11`, `s5_pk_b` (from `s3_pk5`).
- Queued, **batch 15** (`local/exp/pending_e3/batch15`): four diagnostics right after `crit_k02` (~30 min if they break), then
  six runs at the back:
  1. `s3_term`: `s3_crit` with the whistle terminal (`bootstrap_end` 0).
  2. `free_vloc`: `free_min` on the local critic (no `critic full`).
  3. `free_term`: `free_min` with the whistle terminal.
  4. `s2_term`: `s2_crit` with the whistle terminal.
  5. `crit_k005`: a constant 0.005 pull.
  6. `crit_fade01`: a pull fading from 0.05 to a 0.01 floor (jit8 twice: 0.04 fading + 0.01 constant).
  7. `s3_b512`: 3v3 from `best:s3_pk5`, rollout 512.
  8. `s1_lr3`: 1v1 from `best:s1_lr`, lr 2e-4.
  9. `s4_pk4`: 4v4 from `best:s3_pk5`.
  10. `s2_b512`: 2v2 from `best:s2_pk3`, rollout 512.
- To read:
  - `s3_term` / `s2_term` hold where `s3_crit` / `s2_crit` broke -> the whistle bootstrap is what spoils the full critic: then
    try `bootstrap_end` 0 with the crit recipe at 5v5 (under the pull) and free.
  - `free_vloc` against `free_min` (u106) and `free_shuf` (u246): does the full critic speed the 5v5 collapse?
  - `crit_k02` / `_s11`, `crit_k01`, `crit_k005`, `crit_fade01` against the `crit_k05` seeds: where the pull's floor is.
  - `s5_pk` / `s5_pk_b` / `s5_kl` at 5v5 against the team-46 nets; the small runs against their starts.

### Review 2026-12-09 19:00: the whistle is not it; a fitted critic holds the small nets, not the 5v5 one; batch 16 (user: "based on previous run you must find other experiment training")
Stop update (training points at the stop, start); 600-update diagnostics without the pull.

| run | change | control | result |
|---|---|---|---|
| `crit_k02` | crit, constant pull 0.02 | `crit_k05` | done, best u600 (estimate 2223 ± 195; estimates 1962-2223, level with the start); player to read |
| `s3_term` (3v3) | `s3_crit` + whistle terminal (`bootstrap_end` 0) | `s3_pk5` | diverged u100 (1.32, 1.91) |
| `s2_term` (2v2) | `s2_crit` + whistle terminal | `s2_pk3` | diverged u142 (0.77, 1.86); estimate u100 -650 |
| `free_term` | free + whistle terminal | `free_min` (u106) | diverged u114 (1.72, 2.92) |
| `free_vloc` | free on the start's own local critic (not `critic full`) | `free_min` | diverged u146 (1.79, 2.92) |

- **The whistle bootstrap is not the cause**: with the whistle terminal the full critic still breaks 2v2 / 3v3 and the free 5v5 net.
- **A fitted critic holds the small nets, not the 5v5 one.** The small runs that hold start on the start net's own critic,
  already fitted (`load_padded` keeps a critic whose input fits: explained variance 0.88-0.93 from u10). They hold or climb
  for 1500 updates: `s3_pk5` estimates 1897 -> 2132, `s1_lr` 2094 -> 2526. With a fresh `critic full` and 30 warm-up updates
  the same recipe breaks by u100-140. At 5v5 `free_vloc` also started on a fitted critic (0.93 from u1) and still broke at u146,
  a little later than the fresh full critic (u106).
- What still separates the 5v5 team net from the small slots nets is the training situations: pickups 0.5, `shaping` 0.5,
  `w_space`, `space_ball` 0. `s5_pk` (the slots recipe at 5v5, running) tests it on a slots net.
- Queued, **batch 16** (`local/exp/pending_e3/batch16`), right after `s5_pk`:
  1. `free_pk`: `free_vloc` with the small sizes' training situations (pickup 0.5, `shaping` 0.5, `w_space` 0.012, `space_ball` 0).
  2. `s3_vw200`: `s3_crit` with a 200-update critic warm-up (the fresh full critic fitted before the actor moves).
- To read: `s5_pk` and `free_pk` hold -> the situations hold a free net at 5v5; free 5v5 runs with them, then without the pull at
  1200 updates. `s3_vw200` holds -> the full critic only needs a longer warm-up (then the crit recipe with `vf_warmup` 200).

### Note 2026-12-09 20:05: 3v3 first, the queue cleared to one size (user: "let's take a step back, let's try to fix the 3v3 first, let's make the best 3v3 model, the queue runs you can suppress, the idea is to simplify a bit the task")
- **Finished before the switch**: `s5_pk` (the slots-pickup recipe at 5v5 from `best:s3_pk3`, no pull) did **not** break.
  - Its estimates went 1494 (start) -> 1620 at u1400-1500 (±190).
  - It is the first free net to hold 1500 updates at 5v5.
  - So the size is not what breaks the free team-46 net; its training situations or its net are. To rate, then revisit.
- **Parked** (`local/exp/parked/`, requeue with `queue add`):
  - `free_pk`;
  - `crit_k01`, `crit_k02_s11`, `crit_k005`, `crit_fade01` (the pull's floor);
  - `s5_kl`, `s5_pk_b`;
  - `s2_crit_s11`, `s2_b512`, `s1_lr3`, `s4_pk4`, `s3_crit_s11`.
- **Queued, 3v3 only** (`local/exp/pending_e3/b3v3_a`, about 10 h).
  - Every run starts from `best:s3_pk5`, on the slots-pickup recipe:
    - lr 3e-5;
    - `w_space` 0.012, `shaping` 0.5, `space_ball` 0;
    - `pickup` 0.5;
    - 1500 updates.
  - Each run changes one thing, on seeds 7 and 11. Control `s3_pk5`, the comparison `s3g_base*`.
  - The runs, in order:
    1. `s3_vw200`: the full critic with a 200-update warm-up.
    2. `s3_b512` / `s3g_b512_s11`: rollout 512.
    3. `s3g_base`: the recipe again.
    4. `s3g_pk1`: `pickup` 1.0, only the rating's situation.
    5. `s3g_pk0`: `pickup` 0, team play against rule teams only.
    6. `s3g_sh0`: `shaping` 0.
    7. `s3g_sp0`: `w_space` 0. Note that `selfplay`'s own default is 0.006, so the 0 is explicit.
    8. `s3g_lr15`: lr 1.5e-5 for 3000 updates.
    9. Then the same runs on seed 11.
- To read:
  - A lever wins when its two seeds' mean is above `s3g_base*` by more than the seed spread, and neither seed is below.
  - Before comparing, tighten the 3v3 ratings (`python3 -m elo round --size 3 --kind pickup`).
  - Then combine the winners and select over generations (three seeds each, continuing from the best player).

### Review 2026-12-10 00:20: 3v3 sweep, seed-7 half; the estimates are too noisy to judge 3v3 runs (user: "let's make the best 3v3 model ... simplify a bit the task")
3v3 player Elo (95%), read 2026-12-10 00:10 (new players with 144-166 games, ±190; they lean high). All from `best:s3_pk5`
(Haile Bui, 1971, 184 games), slots-pickup recipe, 1500 updates, seed 7.

| run | change | Elo [95%] (games) | agf / aga | best checkpoint (estimate) |
|---|---|---|---|---|
| `s3g_base` | none | **2076** [1888-2265] (152), first at 3v3 | 1.40 / 0.56 | u200 (2101) |
| `s3_b512` | rollout 512 | 1993 [1810-2175] (166) | 1.26 / 0.64 | u600 (2172) |
| `s3g_lr15` | lr 1.5e-5, 3000 updates | 1894 [1703-2085] (144) | 1.17 / 0.57 | u2600 (2161) |
| `s3g_pk1` | `pickup` 1.0 | regressed u534 | | |
| `s3g_pk0` | `pickup` 0 | regressed u1058 (training points up, 2.24 -> 2.44) | | |
| `s3g_sp0` | `w_space` 0 | regressed u350 | | |
| `s3g_sh0` | `shaping` 0 | diverged u208 (training points 1.35, start 1.94) | | |
| `s3_vw200` | `critic full`, 200-update warm-up | diverged u358 (150 updates after the actor started) | | |

- **No change beats the recipe.**
  - Dropping the ball shaping breaks the run: it diverged on training points, which is not estimate noise.
  - The other parts of the recipe cannot be shown to be removable on one seed.
  - `s3g_base` is first, but its kept checkpoint is u200, close to the start: one more generation adds little.
- **The full critic is closed at 3v3**: a 200-update warm-up only delays the break.
- **The estimated Elo cannot judge a 3v3 run.**
  - At ±190 (144 games per estimate) neighbouring checkpoints swing by up to 500: `s3g_base` went 2101 -> 1572 -> 1840.
  - The same start net was estimated between 1837 and 2078 in six runs.
  - So the regression stop (two estimates more than 2 se below the start's) fires whenever the start's estimate came out
    high: `s3g_pk1`, `s3g_pk0` and `s3g_sp0` were stopped by noise as much as by the change.
  - The "best checkpoint" is mostly the luckiest estimate.
  - The training-point trends are flat for `s3g_base` (1.7-2.05) and up for `s3g_pk0` (team play against rule teams).
- **Changed for the seed-11 half**: `est_ci` 100 (about 525 games per estimate, ±100) every 250 updates (`fast_every` 250), at a
  similar estimate cost per run.
  - `s3g_sh0_s11` is dropped (a real break).
  - `s3g_base_s23` was added as a third control seed.
  - The order is `s3g_base_s11` (running, old ruler), `s3g_lr15_s11`, `s3g_b512_s11`, `s3g_base_s23`, `s3g_pk1_s11`, `s3g_sp0_s11`,
    `s3g_pk0_s11`.
- To read: once the queue empties, the ratings refine (they only play while the machine is idle); then compare the players at
  ±100 or better. If `est_ci` 100 makes the estimates track the ratings, keep it for every 3v3 run.

### Review 2026-12-10 04:30: 3v3 sweep complete, ratings tightened: the 3v3 plateau is ~2015 (user: "let's make the best 3v3 model")
3v3 player Elo (95%) after 500 extra rounds of 3v3 pickups (8000 matches, `python3 -m elo round --size 3 --kind pickup`; the new
players now have 600-700 games, ±90). All runs from `best:s3_pk5`, 1500 updates; seed-11 / 23 runs with `est_ci` 100 every 250.

| run | change | Elo [95%] (games) | agf / aga |
|---|---|---|---|
| `s3_pk5` (start) | | 2015 [1925-2106] (674) | 1.30 / 0.60 |
| `s3g_base` / `_s11` / `_s23` | none | 2011 (628) / diverged u1500 / 1827 (604) | 1.27 / 0.57, 1.16 / 0.66 |
| `s3_b512` / `s3g_b512_s11` | rollout 512 | **2034** [1941-2126] (678) / 1894 (628) | 1.30 / 0.54, 1.16 / 0.65 |
| `s3g_lr15` / `_s11` | lr 1.5e-5, 3000 updates | 2000 (636) / regressed u590 | 1.28 / 0.57 |
| `s3g_sp0` / `_s11` | `w_space` 0 | regressed u350 / 1998 (660) | 1.23 / 0.58 |
| `s3g_pk0` / `_s11` | `pickup` 0 | regressed u1058 / 1897 (612) | 1.14 / 0.63 |
| `s3g_pk1` / `_s11` | `pickup` 1.0 | regressed u534 / regressed u570 (-320 at u500, ±100) | |
| `s3g_sh0` | `shaping` 0 | diverged u208 | |

- **No lever moves 3v3 past its start.**
  - The best new players are level with `s3_pk5` (1998-2034 against 2015).
  - Their seed twins land 100-200 lower.
  - The first ratings leaned high (`s3g_base` 2076 at 152 games -> 2011 at 628).
- **With sharper estimates (±100) the drift is visible.**
  - The start net estimates ~2005 (1928-2076 over seven runs).
  - The continued checkpoints mostly sit at 1850-1930; `s3g_base_s11` even diverged at u1500.
  - More PPO from the leader slowly makes it worse, like the free 5v5 net but slower.
- `pickup` 1.0 is clearly worse on both seeds (training only as one seat among placed players). `shaping` 0 breaks the run.
  `pickup` 0 and `w_space` 0 are level or below. The recipe stays as it is.
- Queued, **`b3v3_b`** (`local/exp/pending_e3/b3v3_b`, from `best:s3_pk5`, `est_ci` 100), about 4 h:
  1. `s3d_shuf`: advantages shuffled (no signal). Does the net drift down as fast as `s3g_base*`?
  2. `s3a_lr6` / `_s11`: a constant 0.05 pull to the start net itself, lr 6e-5.
  3. `s3b_1024` / `_s11`: rollout 1024, 400 updates.
  4. `s3a_lr3`: the self-anchor at lr 3e-5.
- To read:
  - `s3d_shuf` drifts like the base -> the PPO signal at this level is nil, and the gains have to come from somewhere other
    than more of the same updates.
  - The self-anchor holds or climbs at lr 6e-5 -> anchored exploration from the leader.
  - Rollout 1024 ends above its start -> less gradient noise is the lever.

### Note 2026-12-10 08:40: no-call nets from scratch to 3v3 (user: "can we go back to 'not communicating' option? so obs -> no communication and action -> no communication and train these which should take less time; no need to imitate, start from scratch")
- **`b3v3_b` so far**:
  - The runner had exited at 04:01 when its queue ran out, so the batch queued at 04:29 only started at 08:05.
  - `s3d_shuf` (3v3 from `s3_pk5`, advantages shuffled) **diverged at u132**, much faster than the real updates. The base
    drifts only about 100 down over 1500 updates. At 3v3 the PPO signal is real and holds the net against the noise drift,
    the opposite of 5v5, where shuffled advantages broke later than real ones.
  - `s3a_lr6` (a 0.05 pull to the start net, lr 6e-5) trains as expected: `kl_teacher` 0.01-0.02, training points ~2.0.
- **Queued first: two no-call curricula from scratch** (`local/exp/pending_e3/nocall`: `nocall`, seed 7, and `nocall_s11`,
  seed 11):
  - obs `me+ball+ball_rel+goals+mates+opps+flags+clock+score`: every block but `calls`, 68 inputs, plays every size;
  - act `dirs9+kick`: 10 outputs, no call head;
  - no teacher, no imitation.
- The stages follow `cur2` (2026-11-27), with today's small-size recipe from 1v1 (`pickup` 0.5, `w_space` 0.012, `space_ball` 0)
  and sharper estimates (`est_ci` 100 every 200 updates, `plateau` 5 after `min_updates` 600):

  | stage | updates | lr | `shaping` |
  |---|---|---|---|
  | 1v0 | 600 | 3e-4 | 1.0 |
  | 1v1 | 1500 | 3e-4 | 1.0 |
  | 2v2 | 1500 | 1e-4 | 0.5 |
  | 3v3 | 2000 | 5e-5 | 0.5 |

  About 2 h per curriculum. The rest of `b3v3_b` (`s3b_1024` / `_s11`, `s3a_lr6_s11`, `s3a_lr3`) follows.
- To read: each stage's player against its size's leaders.
  - The slots leaders: 1v1 `s1_lr` 2477, 2v2 `s2_pk3` ~2110, 3v3 `s3_pk5` 2015.
  - The old from-scratch curriculum, with calls: `cur2_1v1` 1967, `cur2_2v2b` 1575, `cur2_3v3b` 1511.
  - Did dropping the calls make a from-scratch net learn faster or end higher?

### Review 2026-12-10 13:40: no-call nets from scratch jump far above every small-size leader (user: "can we go back to 'not communicating' option? ... start from scratch")
Player Elo (95%) at each stage's size, read 2026-12-10 13:30. obs = every block but `calls` (68 inputs), act `dirs9+kick`,
from scratch, curriculum 1v0 -> 1v1 -> 2v2 -> 3v3.

| stage | `nocall` (seed 7) | `nocall_s11` | slots leader | old curriculum with calls (`cur2`) |
|---|---|---|---|---|
| 1v0 (rated at 1v1) | 2082 (72) | 1429 (24) | | 1143 |
| 1v1 | **2574** [2376-2773] (408), agf 6.60 / aga 0.04 | 1362 (24) | `s1_lr` 2472 | 1967 |
| 2v2 | **2848** [2669-3027] (510), 3.72 / 0.15 | 1338 (96) | `s2_pk4_s11` 2182 | 1575 |
| 3v3 | **2955** [2760-3149] (504), 2.36 / 0.21 | 1456 (192) | `s3_b512` 2013, `s3_pk5` 2012 | 1511 |

- **Seed 7 is far above every slots net**: +100 at 1v1, about +650 at 2v2 and about +940 at 3v3, with intervals far apart.
  - The whole curriculum took 2 h: 1v0 3 min, 1v1 18 min, 2v2 37 min, 3v3 58 min (stopped on a plateau at u1714, best u600).
  - The 1v1 and 2v2 stages' nets also lead 3v3 and 2v2 (`nocall_2v2` 2699 at 3v3, `nocall_1v1` 2604 at 3v3, 2688 at 2v2).
- **It is real play, not an exploit**: `nocall_3v3`'s profile over 497 traced matches is a finisher who hugs a touchline,
  shoots at every chance (3.7 shots, 1.46 goals per 90 s) and cuts out passes. Its metric Elo 2959 [2893-3037] agrees with the Elo.
- **Seed 11 failed in the first stage.**
  - Its kick head collapsed by u100: kick entropy 0.004 against 0.31 for seed 7, while its moves stayed near random (move
    entropy ~1.6).
  - It never learned to shoot (1v1 estimates ~1350 throughout), and the later stages could not repair it.
  - So the curriculum is high-variance: a good 1v0 stage is the gate.
- Why it is so much stronger is **open**. The no-call observation and head are simpler (68 inputs, 10 outputs against slots'
  76 / 15), the training is from scratch rather than from the 11-30 curriculum lineage, and the recipe is today's (pickups,
  spacing, engine 3). `cur2` with calls ended at 1511 at 3v3 on engine 2.
- `b3v3_b`, the slots 3v3 leader continued:
  - `s3a_lr6` (self-anchor, lr 6e-5) made Liridon Nair, 2059 ±195 at 144 games.
  - The rest was parked or cancelled, now 900 below the no-call nets: `s3b_1024` / `_s11`, `s3a_lr6_s11`, `s3a_lr3` in
    `local/exp/parked/`.
- Queued, **`nocall_b`** (`local/exp/pending_e3/nocall_b`, about 8 h):
  1. `nc3_g2`: one more 3v3 generation from `best:nocall_3v3`, seed 7.
  2. `nocall_e11`: seed 11 again with `ent` 0.01 in the 1v0 and 1v1 stages, against the kick collapse.
  3. `nocall_s23`: the seed-7 recipe on seed 23, to see how often it succeeds.
  4. `nc3_g2_s11`: the 3v3 generation on seed 11.
  5. `nocall_e23`: seed 23 with `ent` 0.01; pair `nocall_s23`.
- To read:
  - How many seeds succeed with and without `ent` 0.01.
  - Whether `nc3_g2*` climbs past 2955.
  - Re-read the no-call players' ratings as they settle: they are far above the pool, so their intervals stay wide (±200).

### Review 2026-12-10 16:25: without an entropy boost the kick collapses on 2 of 3 seeds; `ent` 0.01 prevents it (`nocall_b`)
Kick entropy at u100 of the 1v0 stage (`ppo.ent_kick`), and player Elo at each stage's size (few games, ±150-200):

| run | `ent` in 1v0/1v1 | kick entropy u100 | 1v0 (at 1v1) | 1v1 | 2v2 | 3v3 |
|---|---|---|---|---|---|---|
| `nocall` (seed 7) | 0.003 | 0.31 | 2082 | 2574 | 2848 | 2955 |
| `nocall_s11` | 0.003 | 0.004 | 1429 | 1362 | 1338 | 1456 |
| `nocall_s23` | 0.003 | 0.003 | 1375 | stopped | | |
| `nocall_e11` (seed 11) | 0.01 | 0.35 | 1921 | 2245 | 2214 | regressed, no player |

- **The kick collapse is the usual outcome at the default entropy**: 2 of 3 seeds fixed their kick head on one choice within 100
  updates of the empty-pitch stage and never shot. `ent` 0.01 kept seed 11's kick open (0.35, falling to 0.08 by u600) and its
  1v1 estimates rose to 2505. **Likely** (one seed each way); `nocall_e23`, `nocall_e31` and `nocall_e7` test it.
  - `nocall_s23` was stopped at the start of its 1v1 stage; its 2v2 / 3v3 stages are parked.
- `nocall_e11`'s lineage is below seed 7's (1v1 2245 against 2574, 2v2 2214 against 2848), on few games so far.
- **Its 3v3 stage (lr 5e-5) regressed**: estimates rose to 3282 at u200, then fell about 250 below the start by u600 / u800, and the
  regression stop fired at u920. A regressed run keeps no checkpoint, so it made no player.
  - Seed 7's 3v3 stage also peaked early (best u600, plateau at u1714), so lr 5e-5 may be too high at 3v3.
  - `nc3_e11_lr2` and `nc3_lr2` repeat the 3v3 stage at lr 2e-5 from seed 11's and seed 7's 2v2 nets.
- **`nc3_g2`** (one more 3v3 generation from `nocall_3v3`, lr 5e-5): Emeka Villa 3031 ±197 (360 games), level with its start's
  2955. Its best checkpoint was u200 and the estimates stayed flat. A second 3v3 generation on seed 7 adds nothing at this lr;
  `nc3_g2_s11` is moved to the end of the queue.
- Note on scales: during training the 3v3 estimates of these nets read 3300-3500, several hundred above their placed Elo. Far
  above the pool both are extrapolations; compare only the placed players, and only after they settle.
- Queued, **`nocall_c`** (`local/exp/pending_e3/nocall_c`; after `nocall_e23`; about 9 h in all):
  1. `nc3_e11_lr2`
  2. `nocall_e31` (`ent` 0.01, seed 31)
  3. `nc3_lr2`
  4. `nocall_e7` (`ent` 0.01 on the good seed: does the fix cost it anything?)
  5. `nc3_g2_s11`

### Review 2026-12-10 20:40: a second seed reaches the top of 3v3; the kick can recover in 1v1 (`nocall_e23`, `nc3_e11_lr2`)
3v3 player Elo (95%), read 2026-12-10 20:38:

| player | run | Elo [95%] | games | agf / aga |
|---|---|---|---|---|
| Emeka Villa | `nc3_g2` (seed 7, second 3v3 generation) | 2979 [2799-3160] | 398 | 2.30 / 0.18 |
| Fabricio Balogun | `nocall_3v3` (seed 7) | 2864 [2706-3021] | 566 | 2.18 / 0.23 |
| Ziv Adamski | `nocall_2v2` (seed 7, a 2v2 net) | 2587 [2402-2771] | 300 | 1.41 / 0.26 |
| Nacho Valentini | `nocall_e23_3v3` (seed 23, `ent` 0.01) | 2476 [2294-2658] | 276 | 1.82 / 0.37 |
| Itai Aubert | `nocall_e11_2v2` (seed 11, `ent` 0.01, a 2v2 net) | 2394 [2146-2643] | 128 | 1.41 / 0.42 |
| Paula Ellis | `nc3_e11_lr2` (seed 11's 3v3 stage at lr 2e-5) | 2361 [2166-2557] | 216 | 1.62 / 0.40 |
| Kunle Djokic | `nocall_e23_2v2` (a 2v2 net) | 2343 [2094-2592] | 118 | 1.44 / 0.35 |
| (best slots net, `s3a_lr6`) | | about 2010-2060 | | |

- **Seed 23 with `ent` 0.01 made a 3v3 player at 2476**, about 450 above the slots nets; seed 7 still leads by about 400.
  Every no-call seed that learned to shoot beats every slots net at 3v3.
- **`ent` 0.01 did not stop the collapse on seed 23**: its kick entropy was 0.006 at u100 of the 1v0 stage (its 1v0 net 1418).
  - But the kick recovered by u600 (0.114).
  - In the 1v1 stage (`ent` 0.01, pickups) its estimates climbed steadily from 1414 to 2442.
  - `nocall_s11` (`ent` 0.003) never recovered in its 1v1 stage. So the larger bonus seems to let a collapsed kick reopen
    rather than prevent the collapse. **Likely**, on two seeds.
- **The 3v3 stage at lr 2e-5 did not help seed 11**: `nc3_e11_lr2` (2361) is level with its 2v2 start (2394 at 3v3).
  - At lr 5e-5 that stage had regressed. Seed 23's 3v3 stage (lr 5e-5) peaked at u600, then stopped on a plateau at u1710;
    it is +130 over its 2v2 net, inside the intervals.
  - Only seed 7's 3v3 stage clearly added Elo (+280 over its 2v2 net).
- `nc3_g2` has settled to 2979 at 398 games, level with `nocall_3v3` (2864).
- The placed Elos of these nets are 500-700 below their training estimates (e.g. `nocall_e23_3v3` 3217 estimated against 2476
  placed). The estimates are pickups until ±100 when the run trains, and the pool has since grown with the no-call nets
  themselves. Read only the placed players.
- Still queued: `nocall_e31` (running), `nc3_lr2`, `nocall_e7`, `nc3_g2_s11`.

### Note 2026-12-10 22:30: the user on the 3v3 nets' play; spacing in both phases and a cover reward (`nsp`)
The user, playing 3v3 against the no-call nets:
- "i hate when they group and just try to push the ball in a small area ... is connected to the thing that they do not spread
  out".
- "ideally one should wait for a pass and the other stay a bit back in the attack phase".

**Measured** with `tools/spread.py` (new): 3 copies of a player against the 19 all-rule teams in turn, 16 matches of 90 s, only
while the ball is in play. `back` is the `w_back` condition while the side has the ball; `open` is a teammate open for a pass
while one is on the ball (the `w_open` condition).

| player | kind | nearest teammate | teammate < 100 px | 2+ near the ball | ball in a corner | back | open | gf / ga |
|---|---|---|---|---|---|---|---|---|
| Fabricio Balogun | no-call net | 67 px | 81% | 57% | 17% | 39% | 13% | 4.31 / 0.06 |
| Emeka Villa | no-call net | 66 | 82% | 57% | 13% | 40% | 10% | 4.31 / 0.06 |
| Nacho Valentini | no-call net (seed 23) | 63 | 83% | 58% | 12% | 39% | 14% | 4.19 / 0.06 |
| Kaito Figueiredo | slots net | 73 | 79% | 54% | 19% | 41% | 15% | 2.38 / 0.25 |
| Liridon Nair | slots net | 74 | 78% | 44% | 19% | 47% | 19% | 2.19 / 0.31 |
| Yusuf Demir | best 3v3 rule player | 326 | 5% | 8% | 6% | 29% | 49% | 1.88 / 0.19 |
| Samuel Okoro | rule player | 250 | 24% | 29% | 9% | 30% | 30% | 0.81 / 0.88 |

- **Every net swarms**, with calls or without: copies within about 70 px of each other 80% of the time, two of them at the ball
  more than half the time, and someone open for a pass only 10-20% of the time against 49% for Yusuf Demir.
- The swarm wins: the no-call nets score 4.3 per 90 s against the rule teams, Yusuf Demir 1.9. So Elo alone will not pull the
  nets out of it; the style has to come from the rewards.
- The user's 8 recorded matches agree: a teammate within 100 px 85-99% of the time for the no-call nets. With Fabricio
  Balogun on the pitch, 4+ of the 6 players were near the ball 63% of the time and the ball sat in a corner 35%.

**Why the existing spacing did not prevent it**:
- `w_space` counts only while our team has the ball. In a scrum possession flips every second (one of the user's matches:
  184 passes, 33 completed, 109 recoveries a side).
- `w_open` (0.003) pays a teammate open for a pass only when a learner is the carrier.
- The spacing runs of 2026-11-29 to 12-07 all trained under the pull to a bunching start net.

**New** (code 7aa065c):
- `space_always` 1: `w_space` in both phases; with `space_ball` 0 only our player nearest the ball is left out.
- `w_back`: the user's cover. While we have the ball, our rearmost player other than the one nearest the ball earns it when
  150-500 px behind the ball (3+ a side).
- `"regress": false` in a spec turns off the regression stop, so a run may trade Elo for the shape.

**Queued first**, `nsp` (`local/exp/pending_e3/nsp`, about 6 h; runner restarted at 22:08 to load the `regress` key):
- Each run is the 2v2 and 3v3 stages of `nocall` from `best:nocall_1v1` (seed 7, before any teammates), so `nocall_2v2` /
  `nocall_3v3` are the controls.
  1. `nsp_sa`: `w_space` 0.025, `space_always`.
  2. `nsp_all`: the same plus `w_back` 0.01 and `w_open` 0.01.
  3. `nsp_role`: `w_back` 0.01 and `w_open` 0.01 with the old spacing.
  4. `nsp_sa5`: `w_space` 0.05, `space_always`.
- Judge each by its Elo and by `tools/spread.py` together. The user's aim is the shape; how much Elo it costs is the question.

### Review 2026-12-10 23:55: `space_always` 1 could not see the swarm; replaced by 2 (`nsp_sa`)
| player | run | Elo [95%] | nearest teammate | teammate < 100 px | 2+ at the ball | open | gf / ga (spread) |
|---|---|---|---|---|---|---|---|
| Mate Moran | `nsp_sa_3v3` | 2581 ±198 (240 games) | 64 px | 83% | 59% | 10% | 3.62 / 0.00 |
| Fabricio Balogun | `nocall_3v3` (control) | 2864 | 67 | 81% | 57% | 13% | 4.31 / 0.06 |
| Vlad Porter (3v3 spread) | `nsp_sa_2v2` | 2500 ±193 at 2v2 | 61 | 84% | 60% | 8% | 3.56 / 0.06 |

At 2v2, `tools/spread.py --size 2`: Ziv Adamski (`nocall_2v2`) 116 px, 69%, 42%; Wojciech Nikolic (`nocall_1v1`) 112 px.

- **`nsp_sa` changed nothing in the shape.**
  - The `space` term was about -0.0095 per decision in its 3v3 stage, larger than `goals` (+0.0064), and flat over the whole
    stage: the net never reduced it.
  - Its 2v2 stage logged no `space` term at all.
- **Cause, a design flaw in `space_always` 1**:
  - It counted only pairs of learner seats, and left out the player nearest the ball, also as a partner. So crowding the
    carrier, which is the swarm the user means, cost nothing.
  - In 2v2 no pair is left at all.
  - In pickups (half the matches: the learner alone among rule teammates) the penalty never fires.
  - The old `w_space` has the same gaps: learner pairs only, and with `space_ball` 0 the carrier is left out as a partner.
- **`space_always` 2** (f3e8b30): every teammate on the pitch is a partner (pickup rule players, the player on the ball);
  only our player nearest the ball does not pay.
  - Random play, 4000 decisions, `w_space` 0.025: 2v2 -0.74 (version 1: 0); 3v3 -3.19 (version 1: -1.84).
- `nsp_all` was stopped in its 2v2 stage; it and `nsp_sa5` are parked (both on version 1). Queued first:
  1. `nsp_sb` (`w_space` 0.02, `space_always` 2)
  2. `nsp_sb_all` (the same with `w_back` 0.01 and `w_open` 0.01)
  3. `nsp_role` (the roles alone, old spacing)
  4. `nsp_sb4` (0.04)
  5. then `nc3_lr2`, `nocall_e7`, `nc3_g2_s11`
- `nocall_e31` (`ent` 0.01, seed 31) finished. Its 3v3 player is Fabio Orsini, 2215 ±198 (216 games), so 1 of 3 `ent` seeds
  is below the others. Not read further yet.

### Review 2026-12-11 02:20: a spacing penalty that leaves the player at the ball out pays a race to the ball (`nsp_sb`, `nsp_x*`, `nsp_unit`)
- **`nsp_sb`** (`space_always` 2, `w_space` 0.02):
  - 2v2 Alvaro Flanagan 2547: 100 px to the nearest teammate (`nocall_2v2` 116).
  - 3v3 Radek Yoshida 2503: 62 px, 2+ at the ball 66% (control 57%).
  - The `space` term stayed flat at -0.0055 per decision for 1400 updates.
- **`nsp_sb_all_2v2`** (the same plus `w_back` / `w_open` 0.01): Fermin Virtanen 2460, 116 px. No change.
- **Larger weights, 2v2, 600 updates**:
  - `nsp_x08` (0.08): space -0.023 -> -0.029 over training; Zawadi Magalhaes 2308, 99 px.
  - `nsp_x20` (0.2): space flat at -0.065 (10 times `goals`); Poppy McLeod 1914; at 3v3, 2+ at the ball 94%.
  - **The stronger the penalty, the more they crowded.**
- **Checks**:
  - The penalty goes to the right player: in a hand-placed state the player next to the carrier pays, the carrier does not.
  - Actions reach the right seat (env and trainer), and rewards and advantages are per seat.
  - The observation holds the teammate's x and y.
- **Measured in match mode** (2v2 against `academy`, 8000 decisions, penalty `w_space` 0.2 with `space_always` 2):
  - start net `nocall_1v1`: -0.043 per decision, teammates 128 px apart, gf 10;
  - `nsp_x20`: -0.065, 66 px, gf 5;
  - `nsp_x08`: -0.042, 132 px.
  - So training moved the policy the wrong way.
- **Why**: under `space_always` 2 the player nearest the ball does not pay, so the quickest way out of the penalty is to become
  that player, and both race to the ball.
  - The old `w_space` has the same hole: players within `space_ball` 70 px of the ball are left out, and with `space_ball` 0 the
    carrier is.
  - This likely explains why no spacing term ever spread the nets (2026-11-29 to 12-10), and part of the swarm the user sees.
  - **Likely**; the runs below test it.
- `nsp_unit` (2v2, no opponent, only the penalty) also crowded more (-0.030 -> -0.041 measured), but that test was flawed:
  without an opponent a goal gives +10 and ends the episode, so rushing to score is right whatever the penalty.
- **`space_always` 3** (5ff14c1): no exemption; every player pays for every teammate within 140 px.
- `nsp_sb_all_3v3` was stopped, and `nsp_sb4` parked. Queued first:
  1. `nsp_y04` / `nsp_y10` (2v2 diagnostics, 0.04 / 0.1: does the penalty fall now?)
  2. `nsp_sc` (0.03, 2v2 -> 3v3)
  3. `nsp_sc_all` (with `w_back` / `w_open` 0.01)
  4. then `nsp_role`, `nc3_lr2`, `nocall_e7`, `nc3_g2_s11`

### Review 2026-12-11 03:10: pickups teach the net to chase; without them it learns to spread (`nsp_y*`, `nsp_z_nopk`)
2v2, start `nocall_1v1`, 600 updates, `space_always` 3 (no exemption). Measured in match mode against `academy` (8000
decisions, penalty measured at 0.2 for every net):

| run | `w_space` | pickups | `space` term in training | teammates apart | measured penalty | Elo (2v2) |
|---|---|---|---|---|---|---|
| start (`nocall_1v1`) | | | | 128 px | -0.085 | |
| `nsp_y04` | 0.04 | 0.5 | -0.012 -> -0.026 | 112 px | -0.098 | 2372 |
| `nsp_y10` | 0.1 | 0.5 | -0.030 -> -0.060 | 116 px | -0.094 | 2452 |
| **`nsp_z_nopk`** | 0.1 | **0** | -0.026 -> -0.056 -> -0.050 | **154 px** | **-0.072** | 2322 |

- **No exemption alone is not enough**: with pickups the nets crowd as much as without any penalty (`nocall_2v2` 116 px).
- **Without pickups the same penalty is learned**: teammates 128 -> 154 px apart, and the measured penalty falls.
- The individual terms are learnable in themselves: the kick penalty fell to 0 in the 1v0 stage, and the attribution, the
  seat marking of pickups (`learner_col`, `net_uids`) and the advantages are per seat.
- **Reading**:
  - In a pickup the net plays alone among rule teammates who keep their places; chasing the ball is its best play there,
    and it pays the penalty only when a rule teammate comes near.
  - The policy is shared, so the chaser carries over to a team of copies, and they all chase.
  - The ratings are pickups too, so they reward the chaser. A net that spreads may rate lower in pickups and still make a
    better team of its own; judge by Elo and by `tools/spread.py` (gf / ga of a side of copies against the rule teams).
  - **Likely**; the runs below test it at 3v3.
- `nsp_sc` (pickups 0.5) was stopped; `nsp_sc_all` is parked. Queued first, each the 2v2 and 3v3 stages from `nocall_1v1`
  with no pickups and `space_always` 3:
  1. `nsp_np05` (`w_space` 0.05)
  2. `nsp_np10` (0.1)
  3. `nsp_np05_all` (0.05 with `w_back` / `w_open` 0.01)
  4. `nsp_np0` (0.012: what dropping pickups alone does)

### Correction 2026-12-11 04:35: the pickup reading of 03:10 does not hold (`nsp_np05`, spread of `nsp_z_nopk`)
- On `tools/spread.py` (16 matches against the rule teams) the no-pickup 2v2 net is no wider than the pickup ones:
  - Noemi Zawadzki (`nsp_z_nopk`): 112 px, 2+ at the ball 40%;
  - Duc Albrecht (`nsp_y10`): 107 px, 46%.
- The 154 px of 03:10 was a sample of about 3 matches against one team, of another checkpoint (u600, not the best u400): too
  small to read.
- **`nsp_np05`** (no pickups, `w_space` 0.05, `space_always` 3, 2v2 -> 3v3):
  - 2v2 Ronan Lambert 2445: 119 px, 43%.
  - 3v3 Doyun Arslan **2019** ±199 (192 games): 67 px, 2+ at the ball 57%, the same as `nocall_3v3`.
  - Its `space` term doubled in the first 200 updates and stayed (2v2 -0.013 -> -0.027, 3v3 -0.026 -> -0.05).
- **So**: in teams of 2 or more, no spacing penalty has moved the spread, whatever the version, weight or pickups. The
  single-player kick penalty was learned (1v0: -0.0027 -> 0).
  - In every run the `space` term rises in the first 100-200 updates: the 2v2 / 3v3 game itself pulls teammates together
    (pressing in pairs wins).
  - **Hypothesis**: the goal reward (10 per goal, spread over hundreds of decisions by `gamma` 0.997) swamps the per-step
    difference that one move makes to the penalty.
- **New** `w_goal` (da7f631): the scale of the goal reward in matches.
  - Queued first: `nsp_g0` / `nsp_g0pk`, 2v2 against the rule teams, no goal reward, no shaping, only `w_space` 0.1
    (`space_always` 3), without / with pickups, 400 updates.
  - If the `space` term falls there, the goals swamp it, and the fix is in how the advantage is formed (e.g. the individual
    terms on their own advantage), not in the weight.
- `nsp_np10`, `nsp_np05_all` and `nsp_np0` stay queued behind them.

### Review 2026-12-11 05:45: why no spacing term is learned in teams, and a term that is (`nsp_g0*`, direct trainer runs)
Direct trainer runs. Each is `rl/selfplay.py` on 2v2 from `nocall_1v1`, 4 + 4 workers of 8 matches, rollout 128, no goal
reward (`w_goal` 0, new) and no shaping unless said; tags `dbg_*`, terms in `logs/dbg_*_terms.jsonl`.

| term | weight, lr, updates | per-decision term: early -> end | learned? |
|---|---|---|---|
| `w_space` `space_always` 3 (runner, `nsp_g0` / `nsp_g0pk`) | 0.1, 1e-4, 400 | -0.057 -> -0.056 / -0.063 -> -0.058 | no |
| `w_space` 3, joint / split gradient clip | 0.2, 1e-4, 120 | -0.12 -> -0.13 / -0.13 -> -0.13 | no |
| `w_space` 3, `ent` 0.03 / 0.1 | 0.2, 1e-4, 200 | -0.12 -> -0.12 / -0.12 -> -0.08 (entropy 2.4: random) | no |
| `w_space_d` (the step's change in distance) | 2.0 with `w_space` 0.2 | space -0.11 -> -0.12 | no |
| `w_jitter` (action only), 1v1 / 2v2 | 1.0, 1e-4, 100 | -0.020 -> -0.0065 / -0.037 -> -0.0065 | **yes** |
| `w_space_act` (new) alone | 0.5, 1e-4, 150 | -0.117 -> -0.120 | no |
| `w_space_act` alone | 0.5, **3e-4**, 300 | -0.134 -> **-0.079** | **slowly** |

(The first update of a run starts all matches at kickoff, spread out; read from about update 10.)

- **Not a bug.**
  - The penalty goes to the right seat.
  - Each observation row describes its own player.
  - Actions reach the right seat, in env and trainer.
  - The per-seat GAE and the pickup seat marking are right.
  - The penalty is easy to avoid: if the player farther from the ball stands still, it falls from -0.82 to -0.02 per decision
    at 0.2 (hand-made rule, match mode).
- **Why it is not learned**:
  - A 1v1 ball-chaser, with its teammate at the ball, moves toward that teammate 97.5% of its decisions (9363 of 9600),
    away 2.4%, still 0.02%.
  - Positions follow momentum, so one decision barely changes the distance. The payoff of moving apart comes many steps
    later, mixed with the teammate's moves and the scrum.
  - An action-only term (`w_jitter`) is learned at 2v2 in 100 updates.
  - Moving away also needs the net to read its teammate's place from inputs that were always empty in 1v1.
- **`w_space_act`** (436555c): for a player other than our one nearest the ball, with a teammate within 140 px, + the cosine
  of its move away from that teammate, times 1 - d / 140 (− when moving towards). It is a bonus, so it does not pay a race to
  the ball. It is learned, but slowly, and only at the higher lr.
- Parked, being penalty-only: `nsp_np05_all`, `nsp_np0`, `nsp_role`. `nsp_np10_3v3` finishes.
- **Queued first, `nsa_*`**: from `nocall_1v1`, a 2v2 stage of 1500 updates at lr 3e-4, then 3v3 for 1500 at lr 1e-4, no
  plateau stop, pickups 0.5:
  1. `nsa_3` (`w_space_act` 0.3)
  2. `nsa_6` (0.6)
  3. `nsa_3r` (0.3 with `w_back` / `w_open` 0.01)
  4. `nsa_0` (the control: the same stages without it)
  - Judge by Elo and `tools/spread.py`.

### Review 2026-12-11 08:45: `nsa_*`, the steering bonus was farmed; now a cost on every player
- **`nsa_3_2v2`, `nsa_6_2v2`, `nsa_3r_2v2` all diverged** (stopped at u200-u300; at u200 `nsa_3` was estimated 564 below
  its start, z -8, GF 1.26). Their 3v3 stages were refused (no best checkpoint). The control `nsa_0` (same stages, no term)
  did not: Stig Barker 2401 ± 191 at 2v2, Haruto Andreou 2284 ± 199 at 3v3 (`nsp_np10_3v3`: Lauri Meszaros 2247 ± 189).
- **Why: the bonus could be farmed.** It paid only within 140 px of a teammate, so the best policy is to hover close and
  keep stepping away. `tools/spread.py` at 2v2, 16 matches (crowd = both within 120 px of the ball):

| net | teammate distance px | crowd | GF |
|---|---|---|---|
| `nsa_3_2v2` u100 / u200 (bonus 0.3) | 81 / 86 | 0.73 / 0.77 | 2.4 / 2.6 |
| Stig Barker (`nsa_0_2v2`, control) | 109 | 0.47 | 3.9 |
| Wojciech Nikolic (`nocall_1v1`, the start) | 112 | 0.45 | 4.2 |

- **Direct trainer checks** (2v2 from `nocall_1v1`, lr 3e-4, shaping 0.5, goals on, 300 updates, `w_space_act` 0.1,
  two measurement seeds each):

| variant | teammate px | crowd | term early -> end |
|---|---|---|---|
| control (no term) | 101 / 93 | 0.52 / 0.48 | - |
| cost only, the player nearest the ball exempt | 101 / 104 | 0.69 / 0.66 | -0.024 -> -0.024 |
| cost only, every player (**now the definition**) | 112 / 99 | 0.44 / 0.47 | -0.027 -> -0.025 |

  The exemption paid a race to the ball (becoming the nearest player removes the cost). Charging every player has no
  loophole, but in 300 updates it does not spread them beyond noise.
- `w_space_act` is now a cost only (the negative part of the cosine), on every player. Queued `nsb_1` (0.1) and `nsb_3`
  (0.3): the `nsa_*` stages (2v2 1500 updates at lr 3e-4, then 3v3 1500 at 1e-4), compared with `nsa_0`.

### Review 2026-12-12 01:15: training a strong net makes it worse; the regression stop throws the early gains away (batch `nsc`)
From the leaders at lr 5e-5, pickups 0.5: estimated Elo against the start, every 200 updates.

| run | start (rated) | estimates vs start | stop | player |
|---|---|---|---|---|
| `nsc_00` (control, gen 3) | Emeka Villa 3v3 | -163 -88 -276 -200 | regressed u948 | none |
| `nsc_02` (`w_space_act` 0.02) | Emeka Villa | -103 -325 -133 -232 -196 | regressed u1120 | none |
| `nsc_05` (0.05) | Emeka Villa | -10 -213 -92 -141 -157 -349 -462 | regressed u1500 | none |
| `nc3_g2_s23` (the Emeka recipe, seed 23) | Fabricio Balogun | -123 ... -169, all below | regressed u1500 | none |
| `nsc_role` (`w_back` / `w_open` 0.005) | Emeka Villa | | done | Leonor Stan 2306 at 3v3 (2516 at 5v5) |
| `nc5_a` 4v4 then 5v5 | Emeka Villa | 4v4 done (Kelechi Schreiber 2346); 5v5 -49 -179 -323 -374 | regressed u886 | none at 5v5 |
| `nc5_b` 5v5 | Alvaro Flanagan | -62 **+264** +11 -170 -73 -115 -200 -168 -107 -165 | done | **Unai Kahale 2617 ± 196, the top net at 5v5** |
| `nc5_c` 5v5 | Emeka Villa | +19 -26 -162 -370 -209 -508 -290 | regressed u1480 | none |
| `nc5_d` 5v5 | Ziv Adamski | **+184** -7 -270 -86 +37 -325 -283 | regressed u1478 | none |
| `nc2_g2` / `nc1_g2` | Ziv / Wojciech | | done | Bogdan Szabo 2276 at 2v2 / Giorgos Georgescu 2033 at 1v1 (both below their starts) |
| `nocall_s41` (scratch, seed 41) | - | | done | 1477 / 1530 / 1677 / 1534 (1v0-3v3): far below seed 7 |

- **More training of a leader makes it worse** at every size: estimates fall from u200 and do not come back above the start
  within 1500-2000 updates. The runs that went to their end (`nsc_05`, `nc3_g2_s23`, `nc5_b`) kept falling or stayed
  below. The only gains are at u200-u400. Estimates are ±100-120 at 3v3, ±200 at 5v5, so -100 alone is noise.
- **The regression stop keeps nothing**: a `regressed` or `diverged` run gets no best checkpoint and no player
  (`lab/exp_runner.py`: only `budget` and `plateau` runs pick one). So `nc5_d`'s u200 (+184) was lost as a player. Its
  checkpoints are still on disk.
- Seeds: the curriculum's lead is mostly seed 7 (`nocall_s41` ends 1534 at 3v3; 11, 23, 31 also far lower).
- **Queued, batch `nsd`, regression stop off**, so the best estimated checkpoint is kept:
  - `nc3_long`: Emeka Villa, 4000 updates, no stop of any kind. The user's question: does a falling run come back?
  - lr 1e-5 (`nc3_lr1`, `nc2_lr1`, `nc1_lr1`) and no pickups (`nc3_pk0`, `nc3_lr1_pk0`).
  - Short 5v5 runs of 800 updates: `nc5_b2` (from Unai Kahale, lr 2e-5), `nc5_b_s11`, `nc5_d2`, `nc5_f` (from Leonor Stan).
  - The buffer: `nocall_s53` from scratch.

### Note 2026-12-12 02:00: drills and fewer opponents; the drill curriculum `drl7` queued (user: a curriculum 1v0 .. 5v0, then 5v1 .. 5v5, from scratch; the Nv0 stages mostly drills)
New in the trainer (all off by default, goldens unchanged): `opp_n` (fewer rule opponents, in attacking order FWD, MID, DEF, GK),
`drill` / `drill_mix` / `drill_s` (short episodes with the match accounting, also on an empty pitch: `shot`, `pass`, `free`),
`w_block` (a stopped shot) and `w_team_goal` (a goal after a pass), stage keys `opp_n` (`5v2`) and `tag`; stages short of NvN are
estimated at 5v5 every 200 updates, keep their last checkpoint and have no regression / plateau / divergence stop
(`docs/training_guide.md` template E, "Drills"). Direct trainer runs (`vb_*`, not runs of the lab; lr 3e-4, seed 7, the curriculum's rewards):

| run | start | drills | what moved |
|---|---|---|---|
| `vb_shot1` 1v0, 800 upd | scratch | 0.8 shot / free, shaping 0.5 | stops 1% -> 15% of shot drills; **never scored** (goal rate 0.02) |
| `vb_v1` / `vb_v6` / `vb_v7` 1v0 | scratch | none + shaping 0.5 / 0.5 / 0.8 + shaping 1 | no scoring by u200 / u400 / u600 |
| `vb_v8` 1v0 (the old `nocall_1v0` recipe) | scratch | none, shaping 1 | scores 95% by u200 (as `nocall_1v0`) |
| `vb_v9` 1v0, 400 upd | `vb_v8` u300 | 0.8 shot / free, shaping 0.5 | keeps scoring (0.95-0.98); stops 13% -> 17% |
| `vb_pass3` 3v0, 300 upd | `nocall_1v0` | 0.8 shot / pass / free | pass drills: goal 83% -> 89%, after a pass 20% -> 55% (n 150-163); nearest teammate 107 -> 123 px |
| `vb_ctl3` 3v0, 300 upd | `nocall_1v0` | none | pass drills: goal 82%, after a pass 47%; nearest teammate 126 px |

- The shot drill first launched the ball at a random spot of our half's player: random play stopped 0 of ~180. Now one of our
  players starts 40-140 px off the shot's line and the speed is the engine's shot speed (4.5-7 px/tick, enough to reach the line
  inside the engine's block window): a "step into the line" script stops 35%, random play 1%.
- **Drills from scratch block scoring at 1v0**: with 80% drills no net scored in 600-800 updates; shaping 0.5 alone also slowed it
  past u200. A scorer keeps scoring under drills. So `drl7` starts with a warm-up stage `drl7_1v0_a` (no drills, shaping 1, 300
  updates). One seed: **likely**.
- **The pass drill adds little so far**: 3v0 play from the solo scorer teaches passing and spreading about as much without
  drills (47% vs 55% after a pass, about 1.4 se; 126 vs 123 px). Crowding fell in both.
- Findings changed: findings.md "Small sizes" gets "Teamwork from drills"; rewards.md 1b gets `w_block`, `w_team_goal`;
  decisions.md records the curriculum.
- Queued: `drl7` (`local/exp/pending_e3/drl/drl7.json`), at the front of the queue, before the rest of batch `nsd`: `drl7_1v0_a`
  (300), `drl7_1v0` (600, shot / free), `drl7_2v0` .. `drl7_5v0` (800 each, drills 0.8), `drl7_5v1` .. `drl7_5v4` (1000 each,
  drills 0.3, lr 1e-4), `drl7_5v5` (2000, drills 0.15, pickups 0.5). About 12-16 hours.
- To read: each stage's estimated Elo at 5v5 (`lab.py estimates --run drl7_5v2`), the drill shares in `logs/x_drl7_*_terms.jsonl`
  (`drills`), and at the end the 5v5 player's Elo and agf / aga against Unai Kahale 2617 (`nc5_b`), `tools/spread.py --size 5`
  and `lab.py metrics` (passes, xA). Then the same curriculum with seed 11.

### Review 2026-12-12 02:45: ratings matches between similar players change what the Elo measures (not merged)
- **The user's idea:** draw a pickup's players near one level, since a close match tells more than a lopsided one.
- **What was built** (branch `elo-near-draw`, not merged): `elo/schedule.py` `pickup_batch` weights se² × a Gaussian of 150
  Elo around the level, 20% at random. The level is the run's estimate when placing, the running fit in `lab/ladder.py
  estimate`.
- **Test:** Emeka Villa's checkpoint (`x_nc3_g2_best`, rated 2763 at 3v3) estimated to ±200 at 3v3, nine seeds per draw.

| draw | estimate mean ± sd | matches to ±200 | teammates / opponents (mean Elo) | its side wins |
|---|---|---|---|---|
| random players, random sides (today) | 2675 ± 70 | 245 | 1596 / 1589 | 86% |
| near its level, random sides | 2443 ± 113 | 149 | 2011 / 2015 | 66% |
| random players, sides balanced by Elo sum | 1447 ± 55 | 144 | 1621 / 1560 | 50% |

- **Strength in a pickup is not additive.** With balanced sums its side has better teammates on average, yet wins only half.
  Balancing sends the other strong players to the other side, and the side with the best player wins.
- A strong net carries weak teammates, so its Elo in random pickups measures how well it carries a random side. Among equals it
  is worth about 230 less.
- **Consequence for judging:** random-pickup Elo rewards a net that wins alone with weak teammates (dribbling, shooting),
  which may be part of why solo play rates well. Near-level ratings would reward play among equals, but they are a different
  scale: every rating would need a rebuild. The user decides.
- Fewer matches (149 vs 245) cannot be had without the change of meaning. Today's draw stays until the user decides.

### Note 2026-12-12 11:30: compiling the hot parts, the estimate and stage 1 (user: "Compile the hot parts (physics, inputs, rule kit) ... can we do this? but first we need a proper estimate")
Measured on the loaded machine (load ~9, thermal heavy; shares hold, absolute numbers are about half of idle).

| where the time goes | share |
|---|---|
| rule 5v5 match: rule decisions (Sit, `kit.reach_times` / `quick_path` / `reaches` / `intercept` / `lane_clearance` / `guard` ...) | ~73% |
| rule 5v5 match: physics (`resolve`, walls) / the rest of `Match.step` | ~16% / ~10% |
| net 5v5 match: observations (`features_ego`, `_push`) / sampling (`Net.act`) / numpy forward / physics | 26% / 18% / 12% / 25% |
| training update: simulation / learning (`logs/*_train.jsonl`, 12 runs) | 85-90% / 10-15% |
| trainer's own inference per step (act, value, opponent slots; not shrunk by a faster engine) | ~0.9-1.5 ms of ~5.5 ms |

- **The estimate** (Cython, play bit-identical): physics alone matches ~1.2x; + observations and sampling net matches ~2x;
  + rule kit and `Sit` rule matches ~3x, training ~2x (now bound by the trainer's inference and learning); the whole step and
  the archetypes ~5-8x matches, ~3x training (more with more matches per worker). "5-20x" holds for the hot functions, not
  end to end. Rust (no toolchain here) and numba (no classes / dicts) would need the engine rewritten as arrays first.
- **Stage 1 done** (`soccer/core/_physics.pyx`: `resolve`, `prepare_walls`, `integrate`, `damp`; docs/architecture.md
  "Speed"): interleaved, three rounds each, pure vs compiled: matches 5,930 -> 7,310 ticks/s (+24%), training env 2,660 ->
  3,380 steps/s (+27%). `tools/bench.py --check`: identical play, compiled and pure; goldens unchanged; no engine bump.
- **Found on the way:** CPython's complex product on this machine is built with FMA contraction; a twin of complex × complex
  code (rotations in the rule kit) must use `fma` to stay identical.
- Not done: stages 2 (observations, sampling) and 3 (rule kit, Sit); each is judged by the same `--check` and the A/B.

### Note 2026-12-12 11:45: stage 2, compiled observations and action choice (user: "Yes, stage 2")
Side by side under load (pure and compiled at once), the same machine; play bit-identical in every case.

| what | pure | compiled | x |
|---|---|---|---|
| net-vs-net 5v5, 4 layouts (blocks, slots + calls, team46 / rank56, stick), ticks/s | 3,000-4,400 | 5,900-7,300 | 1.8-2.4 |
| training env, training layout (9 blocks), steps/s | 2,150 | 3,310 | 1.54 |
| training env, team46, steps/s | 2,590 | 4,100 | 1.58 |
| rule 5v5 matches (physics only), ticks/s | 4,430 | 5,620 | 1.27 |

- `soccer/ai/nets/_obs.pyx` (every observation layout from a per-state Frame) and `_netact.pyx` (`NetBot.act`, 9 directions,
  calls); `obs.parse_blocks` now remembers its names (it was ~9% of a net match, asked by every net every tick).
- What it means for the lab: estimates, placements and ratings rounds are net-vs-net pickups, so they run about twice as
  fast; a training update about 1.3x (the trainer's inference and the learning step stay).
- Left: numpy's forward pass is now ~30% of a net match (kept for its float32 sums); stage 3 (rule kit, `Sit`) is what is left
  for rule matches and the rule opponents of training.

### Note 2026-12-12 12:00: stage 3, compiled rule kit and Sit (user: "Yes, stage 3")
Side by side under load (pure and compiled at once, all four compiled modules); play bit-identical in every case.

| what | pure | compiled | x |
|---|---|---|---|
| rule 5v5 matches, ticks/s | 4,350-5,980 | 12,000-20,400 | 2.6-3.4 |
| the bench's 5 matches together, ticks/s | 5,910-6,240 | 14,300-16,400 | 2.5 |
| training env against rule teams, steps/s | 2,620-2,650 | 5,990-6,520 | 2.4 |
| jit8 against a rule team, ticks/s | 4,650-4,740 | 9,250-9,340 | 2.0 |

- `soccer/ai/rules/_kit.pyx`: the rule kit's hot functions and `Sit.__init__`; the archetypes stay Python.
- **Found on the way** (each made a compiled number differ from Python in the last bit, now in `setup.py` and
  docs/architecture.md "Speed"): Cython's C99 complex turned -0.0 real parts into +0.0; clang rewrote `pow(x, 2.0)` as `x * x`
  (Python's `x ** 2` calls libm's `pow`, sometimes 1 ulp off), which could also have reordered nearest-first lists in the stage
  2 observations; `cmath.rect` is not `cos` / `sin`. Whole matches had not shown them (`bench --check` passed before the
  fixes): only the byte-level tests on random states did.
- Against the estimate: stage 3 said rule matches 2.5-4x, training 1.8-2.3x per update; the environment's 2.4x puts a training
  update around 1.6-2x (the trainer's inference and the learning step stay). A real run's `sim` / `learn` in
  `logs/*_train.jsonl` will tell, once this is merged and built in the main checkout.

### Note 2026-12-12 15:00: the swarm, the ball in corners, nobody covering: three terms (user: "when i play is very boring, no agent is cooperating, passing or defending everyone is going for the ball")
The user asked for four rewards; what existed and what is new (docs/rewards.md 1b, `rl/env.py _individual`, tests/test_env.py `coop_terms`):

| idea | before | now |
|---|---|---|
| the longer the ball stays in a corner, the harder the penalty | `w_corner`, flat, only when our team put it there | `corner_any` 1 (whoever did), `corner_ramp` S s (x (1 + s / S), at most `corner_cap`) |
| the more players go to the ball, the more penalty | missing | `w_chase`: a move towards the ball x the teammates closer to it (at most 3); the nearest never pays |
| the closer together, the more penalty | `w_space` + `space_always` 3 sums over every teammate within 140 px; `w_space_act` on the move | nothing new: no positional spacing term was learned in teams; `nsb_1/3` (w_space_act 0.1 / 0.3) diverged at 2v2, so their 3v3 stages never started |
| reward the one who goes to defend when nobody does | `w_goalside` pays every player goal-side (harmful in the full mix); excluded by the 2026-11-16 decision | `w_cover`: one player, the decision narrowed by the user's request (decisions.md) |

- `w_chase` and `w_cover` put the credit on the move (the cosine of the move direction), the only kind of team-positioning credit
  learned so far (`w_space_act`); `w_cover` pays flat once one player is goal-side, so stepping out and back gains nothing.
- Weights sized against the 3v3 recipe (`w_space` 0.012 is ~0.006 per decision near a teammate, ~16 per match a player): a
  swarming 2nd chaser at `w_chase` 0.005 pays ~0.004-0.008 per decision; `w_cover` 0.005 ~5 per match; corner 0.005, up to 4x.
- Queued (one term per run, start `best:nc3_g2`, the `nc3_*` recipe at lr 3e-5, 800 updates, regression stop off, seeds 7 and 11):
  `cw_ctl` (no new term), `cw_chase` (0.005), `cw_chase_hi` (0.015, seed 7 only), `cw_cover` (0.005), `cw_corner` (0.005, any, ramp 3 s).
- To read: squad and player Elo with goals against `cw_ctl`; `tools/spread.py` (nearest teammate, two at the ball, open for a
  pass), the scout's `ball_corner_pct` and `goal_guarded_pct`; the size of each term on the run page (`reward_terms_tail`).

### Note 2026-12-12 15:40: a relative observation, training on several pitches (user: "what if we remove the current position of the player from the obs and we set the observation relative to the player? would allow me to train using different court potentially?")
- Yes, if the walls come in too: with no own position a net no longer knows where the walls and corners are. Today every block
  is mirrored (we attack +x) and the slots are nearest-first, but positions are absolute and divided by the pitch's size, so a
  number means a different distance on another pitch.
- New blocks (`soccer/ai/nets/obs.py`): `vel`, `ball_vec` (the ball from me, / 400 px), `walls` (the four lines from me), `pitch`
  (its size), `mates_rel`, `opps_rel`. `REL_LAYOUT` = `vel+ball_rel+ball_vec+goals+walls+pitch+mates_rel+opps_rel+flags+clock+score`
  (73 numbers) has no absolute coordinate. `--pitches arena,big` draws a pitch per episode (one pitch draws nothing: goldens
  unchanged). tests/test_view.py checks the new blocks against the match; tests/test_env.py `pitches_relative`.
- Not yet: a compiled twin of these blocks (they are computed in Python, so training is slower); estimates and ratings on other
  pitches. Nothing queued: a relative net starts from scratch. The test would be the `nocall` curriculum (1v0 -> 3v3) with
  `REL_LAYOUT` against the same with today's blocks, then with `pitches arena,big`.


### Note 2026-12-13 00:50: queued, the relative observation on the no-call curriculum (user: "launch some trainings")
- The test the note of 2026-12-12 15:40 names, batch `rel` (`local/exp/pending_e3/rel/`): the no-call curriculum (1v0 600 ->
  1v1 1500 -> 2v2 1500 -> 3v3 2000, the `nocall_c` recipe: `ent` 0.01 in 1v0 / 1v1, `pickup` 0.5 from 1v1, `w_space` 0.012,
  `plateau` 5 after 600), five curricula, 20 stages, about 7-8 h:

| curriculum | obs | seed | pitches | compare with |
|---|---|---|---|---|
| `relctl_s7` | today's blocks (`me+ball+ball_rel+goals+mates+opps+flags+clock+score`, 68) | 7 | arena | - |
| `rel_s7` | `REL_LAYOUT` (73, no absolute coordinate) | 7 | arena | `relctl_s7` |
| `relpit_s7` | `REL_LAYOUT` | 7 | `arena,big` (one per episode) | `rel_s7` |
| `relctl_s11` | today's blocks | 11 | arena | - |
| `rel_s11` | `REL_LAYOUT` | 11 | arena | `relctl_s11` |

- The pairs are in the specs' notes, not in `control` (a control must have started when a spec is queued).
- Smoke-tested before the night: `REL_LAYOUT` with `pitches arena,big` trains at 1v0 and 2v2 (rule opponents, pickups) and
  plays a traced rated pickup (`elo/play.py play_pair`). Estimates and ratings are on the arena only.
- To read: per stage, squad and player Elo with goals, `rel_*` against `relctl_*` of the same seed (seed 7 made the leaders, 11
  landed lower: seeds differ more than most changes); `relpit_s7` against `rel_s7`. Not yet reviewed from 2026-12-12: `drl7`,
  `nc*`, `cw_*`.


### Review 2026-12-13 14:20: does `cw_*` play as a team, and a cooperative agent (user: "is it playing more as a team or no?"; "create some training ... that allow the agent to learn cooperate properly ... key passes and assist, go on free space so that you can receive the ball, some can go defend, only one or two can go on the ball, no swarming")
`cw_*` (12-12, 3v3 from `nc3_g2`, lr 3e-5, 800 updates, one term per run, seeds 7 / 11) against `cw_ctl`; team shape from
`tools/spread.py` (3 copies against the rule teams; new today: `cover`, `on_ball`, passes, key passes, `assisted`, `--vs`, a
checkpoint as a player).

| run | change | 3v3 squad Elo | nearest teammate | 2+ at the ball | open |
|---|---|---|---|---|---|
| `cw_ctl` | - | 2171-2298 ±120 (all `cw_*` overlap) | 63-68 px | 54-62% | 9-14% |
| `cw_chase*` | `w_chase` 0.005 / 0.015 | overlaps | as control | as control | as control |
| `cw_cover*` | `w_cover` 0.005 | overlaps | as control | as control | as control |
| `cw_corner*` | `w_corner` + `corner_any` + `corner_ramp` 3 | overlaps | as control | as control | as control |

- **No**: every term stayed flat from u0 to u800 (chase -0.0036, -0.0109 at 3x; cover +0.0007), and every run plays as the control
  (about 0.45 passes per player per 90 s). One positional term alone from a swarm leader is not learned.
- The rule players already spread as the user wants: 3 copies at 3v3, dribblers (Yaw Boateng, Yusuf Demir, Sven Tanaka)
  313-318 px, 2+ at the ball 10-12%, open 45-50%; pressers / box-to-box 247-278 px, 28-31%, 26%. As a side they lose to the swarm
  (Yaw Boateng copies against Emeka Villa copies 0.17 - 5.67): no passes, weak on the ball. Emeka Villa (`nc3_g2`): 72 px, 54%,
  cover 65%, 4.5 passes, 13% of goals after a pass.
- New options (all off by default; goldens unchanged): `move_teacher` + `w_follow` (a rule player's off-ball move as a reward),
  `coop_adv` / `coop_gamma` (the team-play terms on their own advantage), `chase_free`, `cover_min`, `w_assist_goal` (a goal after a
  pass); `move_coef` (the same teacher as a label) is kept but broke every run. `docs/training_guide.md` "Team play".
- Smoke runs (direct trainer, 2v2 from `nocall_1v1`, 3v3 from `nocall_2v2`, 100-500 updates; spread at 2v2 / 3v3, 12-16 matches):
  - The teacher as a **label** (cross-entropy on the move head; weight 1.0 or 0.1, inside or after the PPO clip) collapsed
    within 75-140 updates (points vs rules 2.98 -> 0.5-1.3, move entropy 0.3 -> 1.8). As a reward (`w_follow` 0.01) it holds.
  - `coop_adv` 1.0 over the whole team, 3v3: spread 175 px, 2+ at the ball 45%, open 34%, cover 82% at u300, but no passes (0.4)
    and points vs rules 3.0 -> 1.6. Three leaks: the spacing penalty fires only while we have the ball, so the channel paid
    losing it; a pass ends the open term, so it paid not passing; the nearest player pays no penalty, so it paid racing to the
    ball (at 0.25-0.5: 2+ at the ball 54% -> 77-90%, passes 7.7 -> 0.3-2). And `w_cover` was farmed by standing goal-side right
    behind the ball. Fixed: the channel is learned only off the ball and cut where a player reaches it; `cover_min` 100.
  - `chase_free` 1 at `coop_adv` 1.0 taught avoiding the ball (gf 0, 2+ at the ball 49%). Without `w_chase`, at 0.5, every
    variant holds the match (2.95-3.0) but the shape had not moved by u300 (61-69 px, 54-61%; control 67 px, 58%).
- Findings changed: findings.md "Spacing ..." (`cw_*` refuted as tried; rule copies' shape established; batch `coop` open);
  rewards.md 1b (`w_follow`, `coop_adv`, `chase_free`, `cover_min`, `w_assist_goal`; `w_chase` / `w_cover` / `w_corner` annotated).
- Queued: batch `coop` (`local/exp/pending_e3/coop/`), from `best:nocall_1v1`, 2v2 (1500, lr 1e-4) -> 3v3 (2000, lr 5e-5), shaping
  0.5, `pickup` 0.5, `opp_models` the swarm leaders (2v2: Ziv Adamski `nocall_2v2`, Emeka Villa `nc3_g2`; 3v3: Emeka Villa,
  Fabricio Balogun `nocall_3v3`), plateau 5 after 600, no regression stop; 8 curricula, 16 stages, about 8 h:

| curriculum (seeds 7, 11) | rewards (besides the minimal set and `w_space` 0.012) | advantage |
|---|---|---|
| `coopr` | `space_always` 3, `w_cover` 0.005 (`cover_min` 100), `w_open` 0.01, `w_back` 0.005, `w_assist_goal` 3 | `coop_adv` 0.5 |
| `coopf` | as `coopr` + `move_teacher` Yaw Boateng, `w_follow` 0.01 | `coop_adv` 0.5 |
| `coopa` | as `coopr` | one reward |
| `coopc` | - (the no-call recipe) | one reward |

- To read (user: "make sure they beat rule based first"): squad and player Elo at 3v3 above the best rule players first, with
  goals; then `tools/spread.py` against the rule teams and `--vs emeka_villa` (does a spread side beat the swarm?), each arm
  against `coopc` of its seed. Then the best recipe on to 4v4 -> 5v5. Not reviewed here: batch `rel` (done).

### Note 2026-12-13 17:20: batch `coop` half way, the ball in corners (user: "are you punishing for being in the corner too much as well? cause i can already see that the agent is there too much")
- No corner term was in the batch (only the minimal set's `w_wall` 0.02). Measured, `tools/spread.py` at 3v3, 8 matches each:

| side of 3 copies | nearest teammate | 2+ at the ball | open | cover | ball in a corner | passes / match | gf / ga |
|---|---|---|---|---|---|---|---|
| Yaw Boateng (rule dribbler) | 314 px | 10% | 48% | 91% | 6% | 0.0 | 1.50 / 0.25 |
| Emeka Villa (`nc3_g2`, swarm leader) | 69 | 53% | 13% | 63% | 13% | 4.6 | 4.75 / 0.12 |
| `coopa_s7_3v3` best (u800) | 66 | 55% | 14% | 62% | 13% | 9.5 | 4.50 / 0.00 |
| `coopf_s7_3v3` best (u400) | 56 | 66% | 9% | 49% | 26% | 10.2 | 3.00 / 0.00 |
| `coopf_s7_3v3` last (u1350, collapsed) | 54 | 63% | 14% | 60% | 15% | 1.5 | 2.12 / 0.38 |
| `coopc_s7_3v3` u975 (control, running) | 59 | 60% | 9% | 52% | 16% | 4.1 | 3.00 / 0.00 |

- The user is right: the nets keep the ball in a corner 2-4x as often as the rule dribbler. No arm spread out (54-66 px, crowd
  55-66%); `coopa` passes twice as often as the control (9.5 vs 4.1, key 3.75 vs 2.75), the one sign of the terms so far.
- `coop_adv` 0.5 collapses late, both times: `coopr_s7_2v2` diverged at u1340 (estimated Elo 1828, start 2312; so
  `coopr_s7_3v3` was refused), `coopf_s7_2v2` fell at u1200 (1949) and `coopf_s7_3v3` after u400 (2406 -> 1790 at u1200). The
  smoke runs (300 updates) were too short to see it.
- Changed: `coopr_s11` and `coopf_s11` parked (`local/exp/parked/`); added `coopk_s7` (next) and `coopk_s11` = `coopa` +
  `w_corner` 0.01, `corner_any` 1, `corner_ramp` 3 s (up to 4x, 0.04 per decision), paired with `coopa` of the same seed.

### Review 2026-12-13 23:50: batch `coop` done (the cooperative agent, 3v3)
Ratings at 3v3 (`lab.py ranking --size 3`; player Elo with agf / aga, squad Elo with squad agf / aga), shape from `tools/spread.py`
(3 copies against the rule teams, 8 matches each):

| run (3v3 best) | player | squad | squad agf / aga | nearest mate | 2+ at ball | open | cover | ball in corner | passes / key | assisted |
|---|---|---|---|---|---|---|---|---|---|---|
| `coopk_s7` (Vuk Benedetti) | 2246 [2079, 2414] | 2278 [2154, 2402] | 4.16 / 0.18 | 67 px | 51% | 12% | 66% | 15% | 4.6 / 4.1 | 24% |
| `coopk_s11` (Inge Konstantinou) | 2400 [2210, 2590] | 2057 [1935, 2179] | 2.71 / 0.17 | 69 | 49% | 18% | 66% | 8% | 2.8 / 2.8 | 15% |
| `coopa_s7` (Seoyeon Bishop) | 2347 [2182, 2512] | 2230 [2107, 2353] | 4.09 / 0.15 | 66 | 55% | 14% | 62% | 13% | 9.5 / 3.8 | 24% |
| `coopa_s11` (Serge Etxeberria) | 2360 [2181, 2538] | 2256 [2132, 2379] | 2.94 / 0.11 | 64 | 57% | 9% | 55% | 20% | 4.5 / 4.6 | 17% |
| `coopf_s7` (Imran Tomic, u400) | 2298 [2145, 2451] | 2013 [1891, 2135] | 2.45 / 0.19 | 56 | 66% | 9% | 49% | 26% | 10.2 / 3.6 | 4% |
| `coopc_s7` (Anya Kaiser) | 2301 [2134, 2468] | 2029 [1908, 2150] | 2.61 / 0.23 | 64 | 58% | 11% | 56% | 13% | 4.0 / 1.6 | 23% |
| `coopc_s11` (Josip Do) | 2299 [2118, 2480] | 2119 [1996, 2241] | 2.81 / 0.22 | 60 | 62% | 8% | 52% | 23% | 14.4 / 6.5 | 10% |
| rule: Yaw Boateng / Yusuf Demir | 1535 / 1616 | 1701 / 1691 | 1.18 / 1.49 | 314 | 10% | 48% | 91% | 6% | 0.0 | 0% |

- Floor (user: "make sure they beat rule based first"): met by every arm, the intervals far apart.
- Team play: not learned. No arm is near the targets (nearest teammate >= 150 px, 2+ at the ball <= 25%, open >= 30%,
  assisted >= 30%); only the cover target (50%) is met, by the control too. `coopk` (+ corner) is the least crowded and covers
  most on both seeds, a few points, within 8 matches' noise; corner time fell on one seed (8% vs 23%) and not the other (15% vs 13%).
- Squad Elo: the `coopk_s7` / `coopa` squads (2230-2278) are among the best 3v3 squads (Kaisa Gunes 2296), intervals overlapping the
  control: the plateau.
- `coop_adv` 0.5: 3 of 3 stages collapsed after u400-1340; the seed-11 runs were parked.
- Reading: a positional reward term has now failed in every form tried (spacing 4 ways, cover, open, back, chase, corner, own
  advantage, a rule player's moves as reward). The rule players spread because each has a zone it returns to; the nets have no
  notion of a role. Next lever (to ask the user): give each seat a role / home position in its input (a formation slot assigned
  at kickoff by the side's shape) and reward being near it off the ball, so the spread is something the net is told, not found.

### Note 2026-12-14 00:30: does a spread side beat the swarm? (user: "i feel it is impossible that this doesn't work as it is")
A hand-made hybrid side, no training: our player nearest the ball is a net, the other two move like the rule dribbler Yaw Boateng
(a scratch script: the rule brain decides for every seat of ours but the nearest). 3v3 against 3 copies of the swarm leader Emeka
Villa (`nc3_g2`), 64 matches (4 seeds x 16, sides swapped):

| our side | W-D-L | gf / ga per match | passes / match | nearest teammate | 2+ at the ball |
|---|---|---|---|---|---|
| 3 Emeka Villa copies (the mirror) | 12-37-15 | 0.27 / 0.28 | 32.5 | 43 px | 68% |
| Emeka Villa on the ball + 2 Yaw Boateng off it | 19-29-16 | 0.42 / 0.39 | 4.9 | 293 px | 14% |
| (16 matches) 2 nearest are the net + 1 Yaw Boateng | 4-11-1 | 0.25 / 0.06 | 15.4 | 200 px | 65% |
| (16 matches) Vuk Benedetti (`coopk_s7`) on the ball + 2 Yaw | 5-2-9 | 0.38 / 0.69 | 5.1 | 277 px | 17% |
| (16 matches) 3 Yaw Boateng copies | 0-0-16 | 0.06 / 5.38 | 0.1 | 238 px | 21% |

- The spread side is not beaten by the swarm: as good as the mirror or a little better (1.34 points per match vs 1.14, within
  the noise), with more goals both ways, although its net never learned to pass to spread teammates (4.9 passes vs 32.5).
- So the spread is not a losing shape in this engine; it pays only once the player on the ball uses it, and the player on the
  ball learns to pass only to teammates who are spread: neither half can be learned first. Every positional reward term tried
  meets that loop; the goals never back it up.
- Next lever (to ask the user): a scaffold in training. The off-ball seats are moved by a rule player (not imitated, so no
  loss on the net's moves and no collapse) and the net learns only its on-ball decisions, i.e. to use the spread; then the
  off-ball seats are handed back to the net step by step, when spreading has started to pay.

### Entry 2026-12-14 11:00: the training wheels (`scaffold`), batch `scf` (user: "i would go for 1 first")
- New (off by default, goldens unchanged): `rl/env.py` `scaffold` / `scaffold_free` / `scaffold_col`; `rl/selfplay.py`
  `--scaffold`, `--scaffold_hold`, `--scaffold_end` (the hand-back, sent to the workers between rollouts, `rl/client.py` "K");
  `tools/spread.py --scaffold RULE_PLAYER` (a side as the scaffold trains it, with W-D-L). With `move_teacher`, the learners not
  nearest the ball (1 on either side's ball) are moved by the rule player: its move and kick are played; an extra env column marks
  those rows; the trainer learns no policy from them (PPO term and entropy over the net's rows, advantage normalised there) but the
  value from every row. Test `scaffold` in `tests/test_env.py`.
- Smoke (3v3 from `x_nc3_g2_best`, lr 5e-5, 150 updates, direct trainer runs `dbg_scf*`):

| run | points vs rules u50 / u100 / u150 | move entropy u150 | `scaff_rows` | shape at u150 |
|---|---|---|---|---|
| `scaffold` 1 (`S`) | 2.98 / 2.98 / 2.99 | 0.31 | 0.61 | with the wheels vs Emeka Villa copies: 276 px, crowd 18%, 4.9 passes, 0.56 / 0.56 (the untrained start: 298 px, 4.2, 0.44 / 0.44) |
| `scaffold` 1 -> 0 by u120 + `w_follow` 0.01 (`H`) | 3.00 / 2.99 / 3.00 | 0.26 | 0.6 -> 0 | alone: 42 px vs Emeka Villa copies, 61 px vs the rule teams (the swarm, as the start) |
| `scaffold` 1 + `move_coef` 0.3 -> 0.05 (`B`) | 2.98 / 2.00 / **0.43** | 1.82 | 0.60 | collapsed: cloning even the executed moves breaks the net (`ce_move` started at 47-60 nats: the start net's moves are near-certain) |

- Stable; 150 updates teach nothing yet (as expected). Queued, batch `scf` (`local/exp/pending_e3/scf/`), from `best:nc3_g2`,
  3v3, lr 5e-5, shaping 0.5, `pickup` 0.25, `opp_models` the swarm leaders (`nc3_g2`, `nocall_3v3`), `move_teacher` yaw_boateng,
  `keep` last, no regression stop; seeds 7, 11; ~6 h:

| curriculum | stage a (1000 updates) | stage b (1500, plateau 5 after 1200) |
|---|---|---|
| `scf` | `scaffold` 1 | hand-back 1 -> 0 by u1000, the `coopk` terms + `w_follow` 0.01 |
| `scfp` | `scaffold` 1 | the same hand-back, no team-play term (does the spread survive on what it earns?) |
| `scfc` (control) | the `coopk` terms + `w_follow` 0.01, no scaffold | the same |

- To read: stage a with `tools/spread.py --scaffold yaw_boateng --vs emeka_villa` (passes, assisted goals, W-D-L against the
  untrained hybrid: 19-29-16, 4.9 passes); stage b alone: the floor first (squad / player Elo above the rule players), then
  `tools/spread.py` against the rule teams and `--vs emeka_villa`, each arm against `scfc` of its seed.

### Note 2026-12-14 13:30: batch `scf` half way, seed 7: the wheels help a little, the hand-back brings the swarm back
- Done: `scf_s7` and `scfp_s7` (both stages); `scfc_s7` and seed 11 still running. Stages are ~30 min each, faster than planned.
- Floor met: player Elo at 3v3 2464 (`scf_a`, Ciaran Ross), 2319 (`scfp_a`, Elio Bekele), 2286 (`scf_b`, Thiago Abate), 2446
  (`scfp_b`, Amar Dominguez) against the rule players' best 1754; squad Elo 1973-2230 against ≤1706.
- Shape (`tools/spread.py`, 32 matches against 3 Emeka Villa copies; 8 against the rule teams):

| side | W-D-L vs Emeka | gf / ga | passes | nearest mate | crowd | open | assisted |
|---|---|---|---|---|---|---|---|
| untrained hybrid (Emeka + 2 Yaw, 64 matches) | 19-29-16 | 0.42 / 0.39 | 4.9 | 293 px | 14% | - | - |
| `scf_s7_a` + 2 Yaw (as trained) | 11-13-8 | 0.62 / 0.41 | 5.5 | 291 px | 15% | 43% | 44% |
| `scfp_s7_a` + 2 Yaw (as trained) | 13-11-8 | 0.66 / 0.53 | 5.5 | 296 px | 17% | 40% | 44% |
| `scf_s7_b` alone | 5-11-16 | 0.34 / 0.75 | 14.1 | 51 px | 51% | 9% | 11% |
| `scfp_s7_b` alone | 6-17-9 | 0.44 / 0.56 | 17.6 | 46 px | 66% | 4% | 0% |
| (rule teams) `scf_s7_b` / `scfp_s7_b` | 8-0-0 / 8-0-0 | 3.50 / 0.25, 4.88 / 0.00 | 4.0 / 5.2 | 64 / 66 px | 47% / 62% | 17% / 16% | 7% / 24% |

- Stage a: 1.44 and 1.56 points per match against 1.34 untrained (se ~0.14): more goals, a few more passes, within the noise.
  1000 updates on the ball with spread teammates taught little passing.
- Stage b: the hand-back undid the spread completely (46-51 px, back to the swarm of every earlier run) and the net alone is
  no better against the swarm than the mirror (`scf_b` worse). Why: the net's own off-ball moves were never trained in stage a
  (no loss on the scaffold's rows), so they came back as the start net's swarm, and the PPO gradient on them keeps the swarm,
  which still wins 3.5-4.9 goals a match against the rule teams it trains with.

### Note 2026-12-14 15:00: the soft copy of the off-ball moves (user: "Soft copy off-ball"): a trade-off, not yet both
- New options (off by default): `--move_sgd S` (the move imitation as its own plain gradient step, norm-clipped, after the PPO
  step and outside Adam), `--move_cap C` (a row's weight min(1, C / its cross-entropy)), `--move_last 1` (only the last layer, on
  detached features), `--move_anchor A` (KL(start net || net) on the rows with no move target: the play on the ball).
- Smoke, 3v3 from `x_nc3_g2_best` with `scaffold` 1 and `move_teacher` yaw_boateng, `move_coef` 1, `move_cap` 2, 150 updates;
  points vs rules at u150 (start 2.98); then the net alone, 8 matches against the rule teams:

| arm | settings | pts u150 | `move_agree` | move entropy | alone vs rule teams |
|---|---|---|---|---|---|
| A | `move_sgd` 1e-3 | 1.67 | 0.50 | 0.91 | 138 px, crowd 23%, open 42%, **2-0-6** |
| B | `move_sgd` 3e-3 | 0.63 | 0.56 | 1.29 | - |
| C | `move_last` 1 | 1.34 | 0.49 | 1.13 | - |
| D | `move_sgd` 1e-3, `move_anchor` 1 | 2.98 | 0.14-0.30 | 0.57 | 62 px, crowd 58%, 8-0-0 (4.38 / 0) |
| E | `move_last` 1, `move_anchor` 1 | 2.99 | 0.13-0.17 | 0.52 | 63 px, crowd 59%, 8-0-0 |
| F | `move_sgd` 3e-4, `move_anchor` 1 | 3.00 | 0.15 | 0.17 | (nothing learned) |
| G | `move_sgd` 1e-3, `move_anchor` 0.3 | 2.95 | 0.25 | 0.63 | 57 px, crowd 57%, 8-0-0 |
| H | `move_sgd` 3e-3, `move_anchor` 1 | 0.45 | 0.55 | 1.30 | 138 px, crowd 25%, 0-1-7 |
| I | `move_last` 1, `move_anchor` 0.3 | 2.77 | 0.24 | 0.94 | 62 px, crowd 53%, 5-3-0 |

- Where the copy takes (agree ~0.5, 138 px apart, crowd ~25%), the play on the ball breaks: A with Yaw Boateng off the ball
  goes 1-4-3 against the rule teams, the start net with him 8-0-0 (3.25 / 0, 332 px). So the spread itself does not lose; the
  copied moves blur the net's moves everywhere (entropy 0.14 -> 0.9-1.3). Where the anchor holds the play, the copy does not
  take (agree ~0.2) and the net still swarms. In H the anchor's KL rose to 1.34 at weight 1: the two pull against each other.
- Reading: the net cannot hold both with the inputs it has; "am I our nearest to the ball" is only implicit in its inputs (it
  must compare distances), so the off-ball copy leaks into the play on the ball. Yaw's single moves are only ~55% predictable
  from the net's view at best (he keeps a target), so the copy is a broad distribution, and that breadth is what leaks.
- Next (to ask the user): an explicit input, my rank in our team by distance to the ball (the `rank` preset's numbers as an
  observation block), so on-ball and off-ball play can be told apart exactly; then the anchored copy again.

### Review 2026-12-14 16:40: batch `scf` (training wheels) nearly done: seed 11 repeats seed 7, the control is no worse
- Done: every run but `scfc_s11_3v3_b` (the last control stage, ~30 min). All above the rule players at 3v3 (player Elo
  2282-2445, squad 1973-2251, against the rule players' best 1754 / 1706); the Elo intervals of the arms overlap.
- Seed 11 with the wheels on (32 matches against 3 Emeka Villa copies): `scf` 11-13-8 (0.59 / 0.47, 5.5 passes), `scfp`
  14-7-11 (0.69 / 0.56, 3.9 passes): as seed 7 (11-13-8, 13-11-8) and as the untrained hybrid (19-29-16 over 64, 4.9 passes).
- After the hand-back, alone (32 against Emeka Villa copies; 8 against the rule teams):

| net | vs Emeka W-D-L | gf / ga | passes | nearest mate | crowd | vs rule teams |
|---|---|---|---|---|---|---|
| `scf_s7_b` | 5-11-16 | 0.34 / 0.75 | 14.1 | 51 px | 51% | 8-0-0, 64 px |
| `scfp_s7_b` | 6-17-9 | 0.44 / 0.56 | 17.6 | 46 px | 66% | 8-0-0, 66 px |
| `scfc_s7_b` (control) | 14-12-6 | 0.59 / 0.25 | 12.2 | 45 px | 62% | 8-0-0, 68 px |
| `scf_s11_b` | 4-14-14 | 0.34 / 0.81 | 7.2 | 56 px | 47% | 8-0-0, 63 px |
| `scfp_s11_b` | 10-15-7 | 0.53 / 0.34 | 29.2 | 46 px | 68% | 8-0-0, 60 px |

- Verdict: the training wheels taught no passing into the spread (stage a no better than untrained, two seeds), and every net
  swarms again once it moves its own teammates (45-56 px). Against the swarm the scaffold arms are no better than the control,
  `scf` worse on both seeds. Refuted as run: a scaffold that only executes the rule player's off-ball moves, without the net
  ever learning them. The soft copy (note 15:00) shows why the net cannot simply learn them as well.

### Note 2026-12-15 23:05: a keeper, a defender and a midfielder, each its own net (user: "what if we create like a keeper, then a defender then a midfielder"; "goal drown the rest ... slightly reduce the goal the more we train"; "you have all the night to experiment")
- Why every net swarms: one net plays every seat for the same goal reward, goals pay 9-33 a match against 0.3-1.3 for all
  cooperation terms, and the pass terms counted touches that are no passes (3 Emeka Villa copies: 10.4 key passes a match by the
  engine's counter, 0.5 real ones). Counting them wrong is not the cause on its own: the term is small next to goals.
- New, off by default (`docs/rewards.md` "Real events and roles", `docs/training_guide.md` template F): `--events live`, the goal
  fade, `--lineup` (one learner seat in a fixed side), `--opp_squads`, `--zone`, `rl/clone.py`, `rl/widen.py`.
- Net size, offline: see findings "Net width and inputs". The role nets are 256 wide.
- Keeper smoke (3v3, seat 0, two rule players Yaw Boateng in the other seats, against 3 Emeka Villa copies, 64 matches, 32 for
  the first four rows; gate: 80% of the time within 250 px of our goal and fewer goals conceded than with Emeka in that seat):

| keeper | start | zone cost, lr | updates | in its zone | conceded | W-D-L |
|---|---|---|---|---|---|---|
| Emeka Villa (the bar) | - | - | - | 32% | 1.27 | 1-17-46 |
| k1 | `nocall_1v1` | 0.01, 1e-4 | 300 | 36% | 1.75 | 0-8-24 |
| k3 | `nocall_1v1` | 0.03, 1e-4 | 300 | 49% | 0.84 | 4-14-14 |
| k4 | `nocall_1v1` | 0.01, 4e-4 | 300 | 20% | 0.59 | 1-18-13 |
| k5 | `nocall_1v1` | 0.03, 4e-4 | 300 | 23% | 1.06 | 1-12-19 |
| k6 | clone of Yaw Boateng, 256 wide | 0.01, 3e-4 | 300 | 87% | 1.59 | 5-17-42 |
| k7 | the same, with the goal fade | 0.01, 3e-4 | 400 / 700 | 75% / 87% | 1.12 / 0.58 | 9-15-40 / 7-35-22 |
| **k8** | the same, with the goal fade | 0.02, 3e-4 | 300 | **92%** | **0.97** | 10-25-29 |

- What it shows: the start decides. A net that learned alone keeps running to the ball whatever the zone costs (k3-k5 concede less
  by sweeping far from goal); a clone of a rule player keeps its place and gets better at the job. k8 passes the gate (one seed; the
  eighth setting tried, so the queue's two seeds are the real test).
- A defender trial (zone cost 0.01, 600 updates) still stood 123 px from the ball next to Emeka: 5-40-19, crowd 59%. The queue uses 0.02.
- Changed from the plan: keeper and defender start from clones, not from `nocall_1v1`; role nets 256 wide, so the width arm is the
  midfielder at 128; lr 3e-4 for the role runs (one seat gives a third of the rows; at 1e-4 the KL per update was 0.001).
- Queued (3v3, 1000 updates each): `role_{k,d,m}` seeds 7, 11; `evl`, `evlf` (one net, real events, without / with the fade) seeds
  7, 11; `role2_*` (each again with the trained other two) seeds 7, 11; `rolenf_*` (no fade), `rolenz_*` (no zone) seed 7;
  `role128_m` and `evlf1` (fade to +1) seeds 7, 11.
- To read: the sides with `tools/spread.py --lineup` against 3 Emeka Villa copies (64 matches) and the rule teams (16): nearest
  teammate 150+ px, two at the ball at most 25%, at least twice the swarm's real passes, not losing to 3 Emekas.

### Note 2026-12-16 17:12: rule-based players with a role: keeper, defender, midfielder, forward (user: "let's create some keeper, defender, midfilder and forward ... experiment a bit")
- What: four new algorithms in `soccer/ai/rules/`, tuned together as a side (user's choice), 12 players (three characters each), the
  team Compass United. `base.py`, `kit.py` and the ten archetypes are unchanged: every golden test is the same, `elo.ENGINE` stays 3.
- How measured: 5v5, 90 s, arena, against the all-rule teams (without Compass), the same seeds for every side in a batch; the
  difference is in goals per match, paired. "Today's side" = Varga, Lund, Vasquez, Weber, Orlov (sweeper, shadow, presser,
  box-to-box, poacher, skills 79-91). No ratings yet: the players are unplaced until this is on main.
- **Confirmed on seeds not used for tuning** (seed 7, 768 matches a side):

| side | W-D-L | goals for / against | difference to today's side | two at the ball |
|---|---|---|---|---|
| today's side | 443-248-77 | 1.09 / 0.28 | - | 44% |
| the same five algorithms, all at skill 87 | 473-230-65 | 1.22 / 0.30 | +0.11 ± 0.05 | 43% |
| **Compass** (keeper, defender, midfielder, two forwards) | 561-163-44 | 1.59 / 0.26 | **+0.51 ± 0.06** | 29% |
| Lindholm, Steiner, Hallberg, Farkas, Nolan | 498-194-76 | 1.48 / 0.42 | +0.25 ± 0.06 | 24% |
| Roth, Draganov, Pinto, Farkas, Barbieri | 542-155-71 | 1.53 / 0.36 | +0.37 ± 0.06 | 30% |
| Compass with a second midfielder for a forward | 470-216-82 | 1.29 / 0.35 | +0.13 ± 0.06 | 39% |

- With the Game's shuffled kickoffs (seed 11, 576 matches): Compass +0.51 ± 0.06 again.
- What made it stronger: two forwards that keep apart (about +0.2; before, both ran for the same gap) and a longer shooting range
  (about +0.07); a midfielder that plays forward early instead of back; a keeper that comes out further (about +0.1).
- What did not help: higher defenders, a defender joining the attack, how far the defender steps out, the forward's pressing, late
  runs into the box by the midfielder (-0.36). A keeper, a defender or a forward swapped alone into today's side: level (192 matches).
- The midfielder is the weakest role: two midfielders with two forwards and no defender were level with the bar side, and three forwards and no
  midfielder scored most (+0.47 against +0.30 in that batch). Compass keeps one so that the side has every role.
- **Against the swarm nothing changed**: Compass against 5 Emeka Villa copies 0-4-188, 0.42 / 3.82 a match; the bar algorithms at
  skill 86 0-8-376, 0.12 / 3.58. Shape alone does not beat it.
- In the Mixed League (`tools/league_check.py --league mixed --matches 2`, 36 matches): Compass 9-6-21, 31% of the points, twice the
  other all-rule sides there (Iron Wall 16%, High Flyers 14%), below most teams that field nets.
- Position badge, 12 players in random pickup sides (66-94 matches each, this checkout's players only): all twelve at their own role. In
  the role side itself the midfielder stands high enough to read Forward.
- `tools/spread.py` now has Compass among its rule teams, so its numbers against "the rule teams" are not the same opponents as before.

### Review 2026-12-16 17:20: can a keeper, a defender and a midfielder play as a team? (user: "we're not able to create a proper team that doesnt swarm"; "Yes, build it"; "Yes, try it")
3v3, 90 s, `tools/spread.py --lineup`: each side (keeper, defender, midfielder of one seed) against 3 Emeka Villa copies, 64 matches a seed,
and against the rule teams, 16 a seed. "mate": px to the nearest teammate; "at the ball": share of play with 2+ of ours at it; passes: real
ones completed a match. Every arm beats the rule teams (at most one draw or loss in 16, two in two sides).

| side | seeds | W-D-L | goals for / against | mate | at the ball | passes |
|---|---|---|---|---|---|---|
| 3 Emeka Villa (mirror) | - | 14-35-15 | 0.31 / 0.36 | 43 | 70% | 1.2 |
| `evl` one net, real events | 2 | 32-72-24 | 0.37 / 0.29 | 43 | 71% | 1.2 |
| `evlf` the same, goals fade | 2 | 26-85-17 | 0.28 / 0.19 | 42 | 73% | 1.0 |
| `evlf1` goals fade to +1 | 2 | 14-98-16 | 0.15 / 0.16 | 42 | 75% | 1.1 |
| `role` round 1 | 3 | 17-128-47 | 0.10 / 0.30 | 154 | 55% | 2.4 |
| `role128` midfielder 128 wide | 2 | 5-93-30 | 0.05 / 0.28 | 139 | 62% | 2.3 |
| `role2` round 2, with the trained others | 3 | 14-134-44 | 0.08 / 0.25 | 177 | 48% | 2.9 |
| `rolenf` no goal fade | 2 | 10-90-28 | 0.10 / 0.30 | 179 | 48% | 3.5 |
| `rolenz` no zone cost | 2 | 20-63-45 | 0.20 / 0.47 | 145 | 55% | 3.3 |
| `role3` round 3, full goal reward | 2 | 16-86-26 | 0.14 / 0.24 | 176 | 47% | 2.5 |
| **`role4` round 4, every opponent a swarm** | 2 | **16-98-14** | 0.14 / **0.13** | **250** | **31%** | 1.9 |
| `role5` defender ahead of the ball (0.5 s) | 2 | 6-69-53 | 0.06 / 0.49 | 182 | 51% | 2.5 |
| `role6` the same after 1 s, `hold` input | 2 | 1-74-53 | 0.05 / 0.54 | 153 | 57% | 2.3 |

`role4` trained against Emeka Villa and Enes Arrieta, so the same test against three leading squads nobody here trained against (Kaisa Gunes,
Nikhil Friedman, Vuk Benedetti; 64 matches each, 192 a seed):

| side | W-D-L s7 / s11 | goals for / against s7, s11 | mate | at the ball |
|---|---|---|---|---|
| `role3` | 30-113-49 / 16-143-33 | 0.19 / 0.31, 0.09 / 0.19 | 206 | 39% |
| **`role4`** | 24-148-20 / 20-153-19 | 0.15 / 0.11, 0.11 / 0.11 | 278 | 28% |
| `evl` | 48-108-36 / 56-94-42 | 0.41 / 0.31, 0.45 / 0.35 | 44 | 71% |
| `evlf` | 29-115-48 / 54-104-34 | 0.25 / 0.38, 0.41 / 0.26 | 43 | 73% |
| 3 Emeka Villa | 40-96-56 | 0.32 / 0.44 | 44 | 69% |

- What it shows: **`role4` is the first trained side here that stands apart and does not lose to the swarm** (44-301-39 against squads it never met).
  It concedes a quarter to under a half of what the swarms concede, and scores a third to a half. It is a defensive side: 78% of those matches are
  draws, and against the rule teams it scores 2.5 a match where `role3` scores 4.3.
- It is **not a passing side**: 1.6 / 2.2 real passes a match against Emeka Villa, where 2.4 was the aim. 2+ at the ball 34 / 28%, the aim was 25%.
- What did it: only swarm opponents (`opp_squad_p` 1, was 0.5), **or** simply a fourth round of 1000 updates. The two were not separated.
- The defender ahead of the ball is worse both times. With `hold` the net does tell the situations apart (100+ px ahead 19 / 15% of the time while
  we hold the ball, 7% otherwise), and the side still concedes twice as much as `role3`. Swapping one player at a time puts it on the defender:
  with `role3`'s defender next to `role5`'s midfielder 0.20 / 0.17 conceded, not 0.53 / 0.45. The idea is dropped, as agreed.
- The goal fade does nothing for the role sides (`role2` against `rolenf`); it makes the one-net sides draw more. Without the zone cost the
  keeper leaves its goal (both come out as Defenders by `style.position`) and the side concedes most of the first arms. Midfielder width 128 or 256: no difference in play.
- Every trained midfielder is still a Ball chaser by its position badge, `role4`'s too: the side stands apart because the other two stay.
- The clearance count is suspect: up to 18 a match by one midfielder nobody pays for it. It needs the user's labels (Lab > Moments).
- Team Elo: "Role Team" (`local/my_teams/my_roles.json`: `role2_k_s7` Fedor Khumalo, `role4_d_s7` Lina Kara, `role4_m_s7` Wiremu Calvo) 1931 [1794-2067]
  after 60 games (38-21-1, goals 81-3), 4th of 45 at 3v3: above every rule team (best 1689), below Villa 2414 and News 2410 (copies of one swarm net).
- Findings changed: "Every net swarms at 3v3" (role sides), "Net width and inputs"; `docs/rewards.md` "Real events and roles"; the two open decisions on
  roles and the goal fade. Nothing became a default.
- Open: more rounds like `role4` or its opponents? A control (`role3` continued at `opp_squad_p` 0.5) would tell; then goals, without losing the shape.

### Note 2026-12-16 19:20: the control of round 4, and round 7 (user: "Yes, train it")
- Queued (3v3, 1000 updates each, seeds 7 and 11, midfielder then defender, keeper `role2_k`): `role4c_*` = `role4_*` with only `opp_squad_p`
  0.5 instead of 1 (round 3 continued just as long against the old mix); `role7_*` = `role4_*` continued with the same recipe.
- To read, fixed before the results, with the review's matches (64 a seed against 3 Emeka Villa copies, 192 a seed against the three unseen
  swarms, 16 a seed against the rule teams), both seeds:
  - Control: conceding about 0.11-0.13 a match, 250+ px apart, as `role4`: the extra updates did it. About 0.25, 180-200 px, as `role3`: the
    swarm opponents did it. In between or the seeds apart: not settled.
  - Round 7 is better than `role4` only if it scores more (over 0.13 a match against the unseen swarms) and still concedes at most about 0.15, 230+ px apart.

### Note 2026-12-16 20:00: thirty more role runs for the night (user: "spam some training with the same concept we have time")
3v3, 1000 updates each, seeds 7 and 11 unless said; every opponent a swarm side unless said; each arm changes one thing. Same tests and pass marks
as the note of 19:20; the bar is `role4`, or `role7` if that is better.

| arm | what changes | from | the question |
|---|---|---|---|
| `role8g_m` | the midfielder's goals pay 3 times | `role4` | more than 0.13 goals a match, still at most 0.15 conceded? |
| `role8p_m` | its completed and forward passes pay 3 times | `role4` | 2.4+ real passes a match, and not just safe ones? |
| `role8f_m`, `_d` | a forward in the third seat, a copy of the rule-based forward Renzo Barbieri | `role4` | does it stay up, and score? |
| `role8v_m`, `_d` | six swarm sides as opponents, not two | `role4` | better against swarms it never met? |
| `role3`, `role4`, `role4c`, seed 23 | nothing: the third seed | `role2` | does the control's answer hold? |
| `role8k_k` | the keeper, trained last in round 2 | `role7` | fewer goals conceded? |
| `role9_k`, `_d`, `_m` | swarms only from round 1, full goal reward | the clones | is the long way (four rounds) needed? |
| `role10_m`, `_d` | round 7 once more | `role7` | where does it stop? |

- With this many arms some will look good by luck: an arm counts only if both seeds agree, and the best one is tested again on new match seeds
  before it goes into the Game.
- Kept unseen for the tests: Kaisa Gunes, Nikhil Friedman, Vuk Benedetti. `role8v` trains against Emeka Villa, Enes Arrieta, Folke Faure, Laszlo Lozano,
  Yuri Vukovic and Fabricio Balogun.
- The forward's clone (`rl/clone.py --player renzo_barbieri --seat 2 --mates fedor_khumalo,lina_kara,yaw_boateng`): same move 62% on held-out
  play; untrained it stands 544 px from the ball, the side 303 px apart, 0-12-4 against 3 Emeka Villa copies (16 matches).
- `tools/spread.py` has Compass United among its rule teams since 17:12, so `role4` is played again next to the new sides.

### Review 2026-12-16 22:00: the swarm opponents did it, and round 7 is better again (the note of 19:20)
Same matches as the review of 17:20 (seed 1; `role3` and `role4` repeat to the match), the keeper always `role2_k`:

| side | against | W-D-L s7 / s11 | goals for / against s7, s11 | mate | at the ball |
|---|---|---|---|---|---|
| `role3` | Emeka Villa | 16-86-26 together | 0.14 / 0.24 together | 176 | 47% |
| `role4c` (control) | Emeka Villa | 4-40-20 / 2-45-17 | 0.08 / 0.39, 0.09 / 0.36 | 176 | 48% |
| `role4` | Emeka Villa | 10-46-8 / 6-52-6 | 0.16 / 0.14, 0.11 / 0.11 | 250 | 31% |
| **`role7`** | Emeka Villa | 12-46-6 / 10-49-5 | 0.23 / 0.12, 0.25 / 0.16 | 256 | 32% |
| `role3` | three unseen | 30-113-49 / 16-143-33 | 0.19 / 0.31, 0.09 / 0.19 | 206 | 39% |
| `role4c` (control) | three unseen | 25-138-29 / 20-140-32 | 0.15 / 0.17, 0.13 / 0.19 | 203 | 43% |
| `role4` | three unseen | 24-148-20 / 20-153-19 | 0.15 / 0.11, 0.11 / 0.11 | 278 | 28% |
| **`role7`** | three unseen | **57-125-10** / 22-155-15 | **0.36 / 0.08**, 0.14 / 0.09 | 288 | 26% |

Again on new match seeds (seed 5000), because the seed 7 side was picked after seeing it:

| side | three unseen | goals | Emeka Villa | goals |
|---|---|---|---|---|
| **`role7` s7** | **55-126-11** | **0.38 / 0.10** | 15-46-3 | 0.27 / 0.08 |
| `role7` s11 | 30-148-14 | 0.19 / 0.09 | 10-50-4 | 0.22 / 0.12 |
| `role4` s7 | 19-150-23 | 0.14 / 0.15 | 7-50-7 | 0.11 / 0.11 |
| `evl_s11` (our best swarm against these three) | 52-107-33 | 0.43 / 0.27 | 12-31-21 | 0.33 / 0.52 |

- **Control: the swarm opponents did it.** 1000 more updates against the old mix leave the side where `role3` was: 166-209 px apart, and it
  concedes 0.38 against Emeka Villa (`role4` 0.13), 0.18 against the unseen three (`role4` 0.11). Both seeds.
- **Round 7 passes its mark**: more goals on both seeds in both tests, still 0.08-0.10 conceded, 280-300 px apart. Seed 7 gains a lot (0.15 to
  0.36), seed 11 little (0.11 to 0.14, and 0.19 on the new matches).
- `role7` s7 wins about as often as our best swarm net and loses a third as often: the first side here that stands apart and is the better
  side against the swarm.
- It still does not pass: 1.0 (s7) and 2.0 (s11) real passes a match. The goals come from the third seat alone, 78-88 px from the ball.
- Against the rule teams all stay unbeaten (16 a side, at most one draw; `role4` s7 10-6-0); `role4c` scores 4.3-4.8 a match there, the swarm-trained sides 1.4-2.5.

### Review 2026-12-17 07:00: the night's thirty role runs (the note of 20:00)
All finished, none failed. Same matches as before (seed 1); seeds 7 and 11 together: 384 matches against the three unseen swarms, 128 against Emeka Villa.

| arm | three unseen | goals | mate | at the ball | passes | Emeka Villa | goals |
|---|---|---|---|---|---|---|---|
| `role4c` (control) | 45-278-61 | 0.14 / 0.18 | 203 | 42% | 2.2 | 6-85-37 | 0.08 / 0.38 |
| `role4` | 44-301-39 | 0.13 / 0.11 | 278 | 27% | 1.9 | 16-98-14 | 0.14 / 0.12 |
| `role7` | 79-280-25 | 0.25 / 0.09 | 287 | 26% | 1.7 | 22-95-11 | 0.24 / 0.14 |
| **`role10`** round 7 once more | **118-256-10** | **0.36 / 0.05** | 312 | 24% | 1.8 | 35-86-7 | 0.35 / 0.07 |
| `role8g` goals pay 3 times | 54-283-47 | 0.17 / 0.15 | 286 | 27% | 2.1 | 24-91-13 | 0.22 / 0.15 |
| `role8p` passes pay 3 times | 57-294-33 | 0.16 / 0.09 | 302 | 25% | 2.0 | 12-107-9 | 0.12 / 0.08 |
| `role8f` a forward in the third seat | 19-279-86 | 0.06 / 0.24 | 321 | 8% | 1.4 | 7-112-9 | 0.06 / 0.08 |
| `role8v` six swarm sides | 59-306-19 | 0.19 / 0.07 | 328 | 21% | 1.6 | 13-101-14 | 0.14 / 0.15 |
| `role8k` the keeper again, behind `role7` | 77-268-39 | 0.24 / 0.14 | 286 | 27% | 1.4 | 24-87-17 | 0.27 / 0.20 |
| `role9` swarms only from round 1 (3 runs a side) | 75-254-55 | 0.25 / 0.20 | 277 | 29% | 1.8 | 22-88-18 | 0.23 / 0.20 |

The third seed (23, 192 matches against the unseen three):

| side | W-D-L | goals | mate | Emeka Villa |
|---|---|---|---|---|
| `role3` | 36-128-28 | 0.24 / 0.23 | 200 | 6-45-13 |
| `role4c` (control) | 26-110-56 | 0.22 / 0.41 | 208 | 11-31-22 |
| `role4` | 52-111-29 | 0.42 / 0.26 | 276 | 23-34-7 |

`role10` and others again on new match seeds (9000), 192 matches against the unseen three and 64 against Emeka Villa:

| side | three unseen | goals | Emeka Villa | goals |
|---|---|---|---|---|
| **`role10` s7** | **78-110-4** | **0.51 / 0.04** | 22-40-2 | 0.47 / 0.09 |
| `role10` s11 | 40-147-5 | 0.25 / 0.06 | 7-53-4 | 0.14 / 0.09 |
| `role7` s7 | 43-138-11 | 0.27 / 0.08 | 15-45-4 | 0.27 / 0.09 |
| `role8v` s7 | 34-149-9 | 0.24 / 0.07 | 7-54-3 | 0.19 / 0.09 |
| `role10` s11 with `role8k`'s keeper | 25-156-11 | 0.15 / 0.07 | 6-57-1 | 0.09 / 0.02 |
| `evl_s11` (swarm) | 43-105-44 | 0.34 / 0.35 | 13-33-18 | 0.31 / 0.39 |
| `evlf1_s11` (swarm, Folke Faure, the top 3v3 squad) | 41-128-23 | 0.34 / 0.20 | 15-37-12 | 0.28 / 0.22 |

- **More of the same is what works.** Rounds 4, 7 and 10 are one recipe, 1000 updates a player each: conceded 0.11, 0.09, 0.05, scored 0.13, 0.25, 0.36.
  It has not stopped. `role10` s7 wins more than any swarm net tested here and lost 10 of 384 over two tests.
- **The third seed agrees on the cause**: `role4` beats its control on shape (276 / 208 px) and on results. It concedes more than the other two seeds (0.26), as `role3` did.
- **Paying goals or passes 3 times does nothing**: fewer goals than `role7` with the same updates, and 2.0-2.1 passes a match (mark 2.4). Refuted, 2 seeds each.
- **A forward stays up but does not score**: the first side without a Ball chaser (badge Forward, about 370 px from the ball, 2+ at the ball 8%), 0.06 goals
  a match, worse than the control, and 26 draws in 32 against the rule teams. The defender becomes the one that goes to the ball (68 px). Refuted as run (1000 updates).
- Six swarm opponents: no better against unseen ones than two. The keeper trained again: worse on seed 7, level on seed 11. Neither is kept.
- **The short way gets most of the shape**: `role9` stands 277 px apart after 3 runs (`role4` needed 10), and concedes 0.20, so it needs the later rounds too.
  New sides should start against swarms only. (It also differs from round 1 by having no goal fade, which did nothing before.)
- Still no passing side: 1.8 real passes a match, and every midfielder except the forwards is a Ball chaser.
- In the Game: "Role Team 2" (`local/my_teams/my_roles_2.json`: `role2_k_s7` Fedor Khumalo, `role10_d_s7` Lamine Cattaneo, `role10_m_s7` Bohumil Nwosu), team
  Elo 2159 [2010-2308] after 60 games (36-20-4, goals 84-8), 4th of 47 at 3v3. The interval overlaps Villa 2263 and News 2257; the first Role Team is at 2017 now.
- Nothing became a default. Open: another round; the same at 5v5, where it was never tried (the nets' inputs are for 3v3, so it starts from new clones).

### Note 2026-12-17 09:20: the role side at 5v5 (user: "Build it for 5v5")
- **Correction**: the review of 07:00 says the nets' inputs are for 3v3. They play every size (4 teammate and 5 opponent slots); at 3v3 the last
  slots are empty, so their weights stayed at their random start. Setting them to zero (`rl/widen.py --from_size 3`) makes the same
  five nets (keeper, two `role10_d`, two `role10_m`) 9-110-25 instead of 0-95-49 (144 matches against three swarms).
- Five 3v3 role nets still crowd the ball at 5v5 (2+ at it 89%). With the rule-based Benoit Garnier as last defender and Renzo Barbieri as forward
  (12-17's role players) the side keeps its shape. The bar, untrained, 5v5, 90 s, `tools/spread.py --size 5 --lineup` (64 matches an
  opponent; unseen = Heitor Pena, Unai Kahale, Juma Benes, 192; rule teams 16):

| side | Anjali Zhou | Enes Arrieta | unseen | goals | mate | at the ball | passes | rule teams |
|---|---|---|---|---|---|---|---|---|
| mixed, seed 7's nets | 4-16-44 | 25-36-3 | 66-105-21 | 0.53 / 0.23 | 155 | 52% | 2.5 | 13-3-0 |
| mixed, seed 11's nets | 9-42-13 | 22-30-12 | 51-110-31 | 0.47 / 0.29 | 178 | 68% | 2.8 | 12-4-0 |
| 5 Anjali Zhou (the top 5v5 squad) | 12-38-14 | 8-49-7 | 57-103-32 | 0.41 / 0.29 | 36 | 85% | 0.9 | 16-0-0 |
| 5 Heitor Pena | 10-38-16 | 15-42-7 | 19-146-27 | 0.12 / 0.19 | 34 | 86% | 0.5 | 15-1-0 |
| 5 Emeka Villa | 3-47-14 | 6-51-7 | 15-147-30 | 0.08 / 0.17 | 34 | 83% | 0.5 | 16-0-0 |
| Compass United (rule players) | 2-7-55 | 0-4-60 | 3-9-180 | 0.48 / 3.73 | 159 | 40% | 2.6 | 9-5-2 |

- The side: keeper, last defender (new: zone `keeper` with `zone_r` 400), defender, midfielder, forward. The last defender and the forward start from 5v5
  copies of Garnier and Barbieri (`rl/clone.py --size 5`, same move 78% / 74%; with both copies the side is 24-70-50, with the originals 46-62-36), the
  others from `role2_k`, `role10_d`, `role10_m` without the unseen slots.
- Queued (24 runs, 5v5, 1000 updates, seeds 7 and 11, every opponent Anjali Zhou or Enes Arrieta):
  - `five1_{f,b,d,m}`: round 1, forward first, each next to the ones before it.
  - `fiver_{b,d,m}`: the same with the rule-based Barbieri staying the forward (at 3v3 the trained forward did not score).
  - `five2_{f,b,d,m,k}`: round 2, and the keeper.
- Pass marks, both seeds, the matches of the table: against the unseen three more wins than the mixed side (66 / 51) and at most 0.15 conceded; no more losses
  than wins against Anjali Zhou; nearest teammate 140+ px. The best side is tested again on new match seeds before it goes into the Game.

### Note 2026-12-17 13:40: 5v5 after round 1: the defence learns, the forward unlearns scoring; the rest of the batch is changed
The matches of the note of 09:20, seed 7 / seed 11 (the keeper always `role2_k` without the unseen slots):

| side | Anjali Zhou | unseen | goals s7, s11 | mate | at the ball |
|---|---|---|---|---|---|
| untrained mix (Garnier, 3v3 nets, Barbieri) | 4-16-44 / 9-42-13 | 66-105-21 / 51-110-31 | 0.53 / 0.23, 0.47 / 0.29 | 155 / 178 | 52 / 68% |
| the mix with `five1_f` for Barbieri | 0-16-48 / 1-45-18 | 37-124-31 / 31-128-33 | 0.23 / 0.21, 0.20 / 0.22 | 179 / 181 | 65 / 58% |
| all four of `five1` | 0-58-6 / 0-58-6 | 34-135-23 / 17-154-21 | 0.19 / 0.14, 0.10 / 0.12 | 157 / 143 | 52 / 68% |
| **`five1` with Barbieri back** | 3-58-3 / 3-53-8 | 70-99-23 / 47-131-14 | 0.56 / 0.20, 0.36 / 0.13 | 145 / 152 | 39 / 71% |
| **the same with Garnier for `five1_b`** | 4-55-5 / 5-50-9 | 63-112-17 / 55-120-17 | 0.49 / 0.17, 0.44 / 0.13 | 163 / 173 | 55 / 73% |

- Defender and midfielder learn 5v5 in 1000 updates each: the losses to Anjali Zhou go from 44 / 13 to 5 / 9. The trained last defender is as good as its model Garnier, not better.
- The trained forward stays up but scores 0.03-0.04 a match where Barbieri scores 0.32-0.36, both seeds, as at 3v3 (`role8f`). Its copy before training: 0.06-0.21
  an opponent.
- Changed before it ran: `five2_*` (10 runs, round 2 with that forward) cancelled. Instead, after `fiver_*`: `fiver2_{b,d,m}` (round 2 with Barbieri),
  `fiver2_f` (a forward with half of its matches against rule teams, where goals are not rare) and `fiver2_k`, seeds 7 and 11.

### Review 2026-12-18 08:50: the 5v5 role side (the notes of 12-17 09:20 and 13:40)
All 24 runs finished (10 of them replaced before they ran, note of 13:40), none failed. The matches of the note of 09:20; Barbieri = the rule-based Renzo Barbieri as forward;
the keeper `role2_k` without the unseen slots unless said.

| side | Anjali Zhou | Enes Arrieta | unseen | goals | mate | at the ball | passes |
|---|---|---|---|---|---|---|---|
| untrained mix s11 (Garnier, 3v3 nets, Barbieri) | 9-42-13 | 22-30-12 | 51-110-31 | 0.47 / 0.29 | 178 | 68% | 2.8 |
| `fiver` s7, Barbieri | 1-60-3 | 25-34-5 | 52-121-19 | 0.41 / 0.15 | 137 | 62% | 1.9 |
| `fiver` s11, Barbieri | 17-37-10 | 15-46-3 | 57-129-6 | 0.45 / 0.09 | 166 | 56% | 2.9 |
| `fiver2` s7, Barbieri | 0-56-8 | 21-42-1 | 51-125-16 | 0.44 / 0.16 | 161 | 24% | 2.1 |
| **`fiver2` s11, Barbieri** | **28-32-4** | **28-34-2** | **65-115-12** | **0.54 / 0.11** | 161 | 60% | 3.4 |
| `fiver2` s11 with `fiver2_f` for Barbieri | 3-43-18 | 5-49-10 | 18-156-18 | 0.13 / 0.12 | 190 | 59% | 2.3 |
| `fiver2` s7 with `fiver2_f` | 0-53-11 | 3-47-14 | 10-144-38 | 0.07 / 0.23 | 189 | 60% | 1.8 |
| `fiver2` s7 with the keeper `fiver2_k` | 1-50-13 | 16-46-2 | 41-135-16 | 0.33 / 0.13 | 202 | 27% | 1.6 |
| `fiver2` s11 with the keeper `fiver2_k` | 21-30-13 | 21-36-7 | 73-97-22 | 0.53 / 0.19 | 156 | 64% | 3.7 |

Again on new match seeds (9000):

| side | Anjali Zhou | Enes Arrieta | unseen | goals |
|---|---|---|---|---|
| **`fiver2` s11, Barbieri** | **25-29-10** | 27-33-4 | **80-97-15** | 0.60 / 0.16 |
| `fiver` s11, Barbieri | 20-35-9 | 18-41-5 | 75-102-15 | 0.48 / 0.10 |
| untrained mix s11 | 6-46-12 | 23-34-7 | 54-110-28 | 0.47 / 0.29 |
| 5 Anjali Zhou | 21-32-11 | 6-48-10 | 49-114-29 | 0.35 / 0.25 |

- **The 5v5 role side with Barbieri beats the swarms** on seed 11: more wins than the untrained mix in both tests (65, 80 against 51, 54), 0.11-0.16 conceded,
  ahead of Anjali Zhou's own squad against her (25-29-10 against 21-32-11), 161 px apart, 3.4 real passes a match (the swarms 0.9-1.0).
- **Seed 7 does not**: its defence learned (0.15 conceded, the losses to Anjali Zhou from 44 to 3) but it wins less than its untrained mix, and round 2 adds nothing
  (its defender ends 410-460 px from the ball). The pass marks hold on one seed of two: **likely**, not established.
- **A trained forward never scores**: round 1 (`five1_f`), round 2 against half rule teams (`fiver2_f`), 3v3 (`role8f`): 0.03-0.13 a match where Barbieri scores
  0.3-0.5. It stays up the pitch (550-610 px from the ball), so the place is learned and the finishing is not. Refuted three times as run.
- The trained last defender is as good as Garnier, not better. The keeper trained at 5v5 concedes more on both seeds (0.13 / 0.19 against 0.16 / 0.11). Neither is kept.
- In the Game: "Role Team 5" (`local/my_teams/my_roles_5.json`: Lapo Hamdi, a new local player = `role2_k_s11` without the unseen slots; `fiver2_b_s11`
  Jisung Seo, `fiver2_d_s11` Takumi Paredes, `fiver2_m_s11` Bram Ziani, Renzo Barbieri), team Elo 2261 [2153-2369] after 60 games (22-32-6, goals 43-14),
  7th of 60 at 5v5. Below News 2593 and Villa 2554, although head to head it beats copies of their players (Enes Arrieta 55-67-6 over two tests).
  Its team games are other mixed teams, where it scores 0.7 a match. Read it again once the app has refined it.
- Nothing became a default. Open: why the trained forward cannot finish; why seed 7 stalls; the shape of the second defender at 5v5.


### Note 2026-12-19 21:05: thirty-four runs on the open questions (user: "continue training, spam stuff pls")
The queue had been empty since 12-17 21:58. Every spec is a copy of the last one of its kind with only the named change; seeds 7 and 11 unless said.

| runs | change | control | question |
|---|---|---|---|
| `role13_{m,d}`, `role16_{m,d}` | 3v3 role side, rounds 13 and 16, the recipe of rounds 4, 7, 10 | the round before | where does it stop? |
| `role7_{m,d}_s23`, `role10_{m,d}_s23` | the same, third seed | the round before | does seed 23 climb as the others did? |
| `fiver3_{b,d,m}` | 5v5 role side with Barbieri, round 3 | `fiver2` | does seed 11 go on, does seed 7 get moving? |
| `fiver_{b,d,m}_s23`, `fiver2_{b,d,m}_s23` | 5v5 rounds 1 and 2, training seed 23 from **seed 11's** start nets and keeper | seed 11's runs | were the start nets the cause, or the luck of the training? |
| `fwdk_f` | forward as `fiver2_f`, plus a constant pull (KL 0.2) to its start, the copy of Barbieri | `fiver2_f` | does it keep the finishing? |
| `fwdl_f` | forward as `fiver2_f`, at lr 3e-5 with 100 critic-only updates (3e-4 and 20) | `fiver2_f` | was the copy simply overwritten? |
| `duo_m` | 2v2: keeper `role2_k` + midfielder from `role10_m`, against copies of Renata Conti and Leonor Stan | `role10_m` | does the role idea work with two? |
| `evl2` | 2v2, one net, pass rewards from real events (as `evl`) | `nsp_sb_2v2` | do honest rewards help at 2v2? |
| `oz1` | 1v1, only strong opponents (Edson Gallagher, Alvaro Flanagan), lr 1e-4, no pickups | `relctl_s11_1v1` | does what worked for the role sides work at 1v1? |

- Pass marks, fixed before the results, both seeds, the matches of the earlier reviews (`tools/spread.py`; unseen swarms stay unseen):
  - 3v3: more wins than `role10` (118 of 384 against the unseen three, seeds together) with at most 0.10 conceded.
  - 5v5 round 3: more wins than `fiver2` against the unseen three (51 / 65 of 192), at most 0.15 conceded. `fiver2` s23 repeats seed 11 if it wins 60+ there.
  - Forwards: 0.25+ goals a match for that seat (Barbieri 0.3-0.5, trained so far 0.03-0.13). The copy itself scored 0.06-0.21 untrained, so `fwdk` may be capped by it.
  - `duo`: more wins than losses against two 2v2 squads it never met (Fabricio Balogun, Tvrtko Ozdemir). `evl2`, `oz1`: squad and player Elo of the size next to their start's.
- With nine arms one may look good by luck: both seeds must agree, and the best is tested again on new match seeds.
- `fwdk`, `duo`, `evl2` and `oz1` are new combinations: each ran four updates without an error before the queue started.
- Expected end: about 12-20 12:30 (3v3 about 20 min a run, 5v5 about 35 min, with the rating).
