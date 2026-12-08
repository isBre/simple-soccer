# Log 2: the team ladder (2026-11-21 – 11-26)

Part of the lab notebook: start at [experiment_log.md](../../experiment_log.md). Runs judged by Elo in the team ladder (five copies of a net) and opponent-adjusted goals; the MacBook Air.

Dated entries, oldest first. A **Review** reads finished runs; a **Note** records a change, a measurement or a queue.

Previous: [Log 1: league points (2026-11-14 – 11-21)](01_league_points.md) · Next: [Log 3: players and teams, engine 2 (2026-11-27 – 12-04)](03_players_engine2.md)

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
