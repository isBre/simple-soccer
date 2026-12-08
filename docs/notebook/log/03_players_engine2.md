# Log 3: players and teams, engine 2 (2026-11-27 – 12-04)

Part of the lab notebook: start at [experiment_log.md](../../experiment_log.md). Players and teams, phase D (slots, calls, curricula), imitation of the user; Elo per size, from 2026-11-29 player Elo in pickups, engine 2.

Dated entries, oldest first. A **Review** reads finished runs; a **Note** records a change, a measurement or a queue.

Previous: [Log 2: the team ladder (2026-11-21 – 11-26)](02_team_ladder.md) · Next: [Log 4: engine 3 (2026-12-05 – now)](04_engine3.md)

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
