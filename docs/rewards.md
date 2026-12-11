# Reward register: what helps, what is unsure, what hurt

One place for every reward term (and the loss terms around them), with the evidence we have. Updated by the agent after each review;
the notebook (`docs/experiment_log.md`, the dated logs in `docs/notebook/log/`) has the full story, `local/exp/results.md` the numbers. Standing rules: reward terms come back one at a time,
no hand-made positioning for defence or keeper (decided by the user, 2026-11-14 / 2026-11-16). Weights are per decision unless said otherwise.

## 1. Beneficial or in use (the minimal set, plus w_wall)
| Term | Weight | What it does | Evidence |
|---|---|---|---|
| goals | (match result) | scoring / conceding | basis of everything |
| passing: `w_pass_prog` 0.3, `w_pass_ok` 0.05, `w_pass_fail` 0.08, `pass_individual` 1, `w_recv` 0.1 | see left | progressive and completed passes rewarded, lost passes penalised, credit to the passer, small reward to the receiver | in every run since t48 (2.25 ± 0.20); kept within the minimal set, not isolated one by one |
| cooperation: `w_key_pass` 0.25, `w_xa` 2.5, `coop_cap` 8 per match | see left | key passes and expected assists, capped so it cannot be farmed | same as above; the cap stopped farming in RL Team 5 |
| `w_open` 0.003 | | stand open for a pass (distance and clear lane) while a teammate has the ball | in the minimal set, not isolated |
| `w_space` 0.006 (radius 140) | | penalty for crowding a teammate, **only while our team has the ball** | in the minimal set; the version that also applied while defending was removed |
| `w_kick` 0.01 | | penalty for kicking when the ball is out of reach | in the minimal set |
| `random_start` 0.6 | | 60% of episodes start from a random layout | in the minimal set |
| **`w_wall` 0.02** | **default since 2026-11-18** | penalty for a player pressed against the outer wall 2+ decisions in a row | `anchor_wall_strong`: wall time **8.4%** vs 21.9% (control), 17.9% at 0.005; league 2.81 vs 2.91 (z -0.6, no cost). Added to the defaults by the user's yes |

Seed noise (2026-11-23): one recipe over three seeds spans **65 Elo** (1682-1747). A single run that differs by less cannot be read; test a term over 2-3 seeds.

Training situations (2026-11-29, not rewards): `random_start` 0.6 (random layouts, in the minimal set), `opp_elo_sigma` (opponents by
Elo level instead of the tier pools) and `mix_seats` (the net as some seats of a random team), both new. Since 2026-11-30
`varied_kickoffs` 1 (spec `args`): every kickoff a new formation and new spots per team, as in the Game; untested in a run.
Engine 3 (2026-12-06, one run each against `e3_anchor` 2078, seed spread 2078 / 2162): `critic full` 2158 (aga 0.50, the lowest),
`league` (6 strong nets) 2072, a pull to the start net instead of jit8 2090: none beyond the seed spread. `pickup` (the net alone
among random players near its Elo, as the ratings play) queued 2026-12-06.

Not rewards but loss terms and settings that proved essential:
- **Teacher KL (kickstarting)**, `kl_coef` 0.2-0.5 towards jit8: the only thing that stopped the 46-number net drifting down. Unanchored runs (`minimal`, `wall`, `strong_opponents`) all declined; anchored ones stayed at 2.8-2.9.
- **Batch size** (2026-11-24, 3 seeds each): rollout 256 / 512 rate about +36 / +40 Elo over rollout 128 (z 2.1 / 2.4) and shrink the seed spread from sd 32 to 10 / 5. 512 costs twice the time of 256 for no extra gain. **Rollout 256 is the default since 2026-11-24** (user yes).
- **Constant teacher KL 0.15** (2026-11-24, 3 seeds): no Elo gain (+15), fewer goals conceded (0.55 vs 0.66), no decline up to u600.
- **Length** (2026-11-25, 3 seeds on rollout 256): 600 updates with the KL fading over 600: +9, inside the noise; no late collapse.
- **Learning rate 5e-5** with a 30-update warm-up (3e-4 and 1e-4 drifted without an anchor). 1e-4 with the anchor and rollout 256 (2026-11-25, 3 seeds): +17 Elo, inside the noise, seed spread sd 40 vs 10: no reason to change.
- **Width, a second generation, 3000 updates** (2026-11-26): the wide net 46-256-256-10 rates -39 vs the control (z -2.2); restarting the recipe from the best net (`gen2*`) ends below that start on every seed (1630 vs 1711); 3000 updates rate 1664, level with 300 (1651, same seed). None breaks the plateau of the 46-number line (1630-1670, about 65 below jit8).

## 1b. Being tested now
| Term | Weight | What it does | Evidence |
|---|---|---|---|
| **`w_space_act`** (new, 2026-12-11) | 0.1 / 0.3 | a player with a teammate within 140 px: − the cosine of its move towards that teammate, times 1 - d / 140 (a cost only, every player; as a bonus it was farmed by hovering close and stepping away, `nsa_*` diverged; with the player nearest the ball exempt it paid a race to the ball) | no spacing penalty is learned in teams (below). This puts the credit on the move: alone at 2v2, lr 3e-4, -0.13 -> -0.079 in 300 updates (at 1e-4: none in 150). `nsa_*` |
| `w_space` + **`space_always` 3** (1 and 2 were flawed) | 0.05 / 0.1 | **3 (2026-12-11): no exemption, every player pays for every teammate within 140 px. Not learned either** (with or without pickups, up to 0.1: 2v2 107-119 px, 3v3 67 px, as without it; a 154 px reading was a 3-match sample). Not the goal reward either (`nsp_g0*`, `w_goal` 0: not learned); see `w_space_act`. 2 left our player nearest the ball out, which pays a race to the ball: under 0.2 the 2v2 net crowded more (`nsp_x20`: 128 -> 66 px apart, penalty -0.043 -> -0.065 per decision); the old `w_space` has the same hole (`space_ball`). Earlier rows: | the spacing penalty in both phases against every teammate on the pitch (pickup rule players and the player on the ball included); only our player nearest the ball does not pay. Version 1 counted only learner pairs and left the nearest player out as a partner: no pair in 2v2, none in pickups, the carrier free to crowd; `nsp_sa` (0.025) changed nothing (64 px vs 67) | the user, 2026-12-10, playing 3v3: the no-call nets swarm the ball and push it into corners. In the user's 8 recorded 3v3 matches the no-call nets had a teammate within 100 px 85-99% of the time (nearest teammate 36-63 px), the slots nets 60-73% (82-105 px), rule players 0-37% (156-527 px). Earlier spacing runs were under the pull to a bunching start net; these start from `nocall_1v1` (no teammates yet). `nsp_*` |
| **`w_back`** (new) | 0.01 | while we have the ball, our rearmost player other than the one nearest the ball earns it 150-500 px behind the ball (3+ a side) | the user, 2026-12-10: "one should wait for a pass and the other stay a bit back in the attack phase". With `w_open` 0.01 (the one waiting for a pass, from 0.003). `nsp_role`, `nsp_all` |

## 2. Unsure (never tested alone on a stable line, or tested only inside a mix)
Parked in `local/exp/parked/`; `xga` was retested first (2026-11-21, `anchor_xga`: worse, see section 3). The test belongs on the anchored line (start `kickstart` u600, KL on), one term per run against `anchor_ctrl`-style controls.
| Term | Idea | What we know |
|---|---|---|
| `w_call_pass` (2026-11-29) | passer and receiver of a completed pass whose receiver was calling `open` (unmarked) / `run` (going forward) when the pass was kicked; 0.25, inside `coop_cap` | about one rewarded pass per match; no Elo cost (`call_pass25` 1910 vs control 1886, overlapping); no call gained meaning (the receiver's call says nothing about who gets the ball). Too sparse alone |
| `space_ball` 0 with `w_space` (2026-11-29) | the spacing penalty also counts the clump around the ball | 0.006: no change (88-90 px vs 82-85); 0.012: 98 px on seed 11, 83-89 on seed 23; 0.02: crowding -12% but diverged at u360. Does not undo the curriculum's bunching (rule players 405 px) | **From the 4v4 stage at lr 3e-5** (`spc3_s*`, 2026-11-30): 20-35% more space at 5v5 on every seed, doubled on one (172 px); lr 1e-4 at 4v4 fails.
| call imitation `call_coef` / `call_decay` (2026-11-29, loss term) | cross-entropy between the call head and the call the seat's rule player would make from the same public view (`teacher_calls`: its brain is kept and asked every decision, the play is unchanged); fades to 0 by `call_decay`; since 2026-11-29 22:40 only the call outputs learn it (last layer, detached features, after the gradient clip) | `imt_s7` (through the whole net, weight 1.0): calls followed the teacher 75% by u200, but the net **stopped kicking** (kick entropy 0.075 -> 0.001, 0 passes and 0 shots per match, training points 0.45 -> 0.29); fixed; dry run: agreement 25% -> 31% in 15 updates at lr 3e-5 (chance 20%). Planned: `imit*`, `imit_pass*` |
| `ent_call` 0 (2026-11-29, loss term) | no entropy bonus on the call head | calls collapse onto one or two (entropy 1.5 -> 0.8-1.3) without becoming informative; with or without `w_call_pass` |
| `w_box` 0.03 (2026-12-07, the user's idea) | a target in front of goal: while our team has the ball wide in the final third (ball beyond a third of the half towards their goal and further than `box_wide` 160 px from the middle line), of the players other than the one nearest the ball (and the keeper) the one nearest the penalty spot (120 px from the goal line) earns `w_box`, falling to 0 at `box_reach` 300 px | measured before (8 matches per side against average rule players): the top nets have the ball wide in the final third 38% of their possession and someone in front of goal (within 220 px of the line, inside the goal's width) only 2-5% of that time, nearest teammate to the goal 344-354 px; average rule players 64% and 221 px. Size in training: about 1e-4 per player-decision at the start net (`w_space` -1.5e-3, goals 6e-3). First runs (2026-12-07): 0.03 -> Elo 2091 / 2187, 0.08 -> 2154 (`crit_k05` 2239 / 2213); someone in front of goal 3.9% / 7.2% / 3.6% (control 4.5%), nearest teammate 368 / 304 / 300 px (354): too weak next to the jit8 pull. 0.2 (2026-12-08): Elo 2134 / 2275 (`crit_boxx` / `_s11`, mean 2205 = the three `crit_k05` seeds), someone in front of goal 3.0% / 5.2% (controls 3.6-4.5%), nearest teammate 308 / 318 px (314-371): **no effect on the positions under the pull** (the term pays +0.0014 per decision on average, the pull costs about 0.017). With the pull fading to 0 at u600 (`crit_box_free`) the run diverged at u610. Blocked until a net trains without the anchor (`free_min` / `free_goals`, batch 12) |
| `w_draw` | bonus for a draw at the end of the match | only inside the full mix (`w_win` alone tested 2026-11-26, section 3) |
| `w_opp_half` | opponent has the ball in our half | only inside the full mix |
| `w_far`, `w_keeper`, `shaping`, `w_jitter` | too far from the ball / keeper strays / dense ball shaping / direction-change penalty | `w_jitter` helped the old 54-number line (jit7/jit8: 11 -> 2 direction changes/s) but was not tested on the 46-number net |
| pass `w_open`, `w_recv` weights | exact values | tuned by hand, never swept |

## 3. Not good (evidence against) or excluded
| Term / setup | Evidence |
|---|---|
| the **full mix** (xG, xGA, win/draw, tackles, goal-side, opp-half, compact, far) on the 46-number net | t46: 1.19 / 1.16, t47: 1.88 -> 0.66 steady decline, conceded 1.2-2.1, idle 26%. The minimal set at the same net did far better (2.25) |
| **heavier goal-side 0.01 and compact 0.008** (t47 from u100) | u100 1.88 -> u200 1.19 right after the change; reverting did not recover it. Treat as harmful until retested alone |
| **hand-made defence / keeper positioning** (goal-line cover, keeper position) | excluded by the user's decision: the net should find its own solution (e.g. high pressing without a keeper) |
| **unanchored training** (any reward set) | `minimal` 1.79 -> 0.67, `wall` 1.58 -> 0.96, `strong_opponents` 1.88 -> 1.29 within 200 updates. A loss problem, not a reward term |
| **`w_xga` 2.0** on the anchored line (`anchor_xga`, 2026-11-21) | Elo **1658** (ladder of 2026-11-23) vs 1682-1747 for three seeds of the same recipe without it (`anchor_wall_repro`, `_s11`, `_s23`): at the lower edge on Elo, but it concedes **0.89** per match (adjusted) vs 0.57-0.68 for every seed, scoring about the same (1.81 vs 1.48-1.88); h2h RL4 / RL5 0.50 / 0.38. The penalty on the opponent's xG made the defence worse. A smaller weight was not tried |
| **`w_corner` 0.04** (corner penalty, the user's idea 2026-11-18) | Single runs (2026-11-19) cut corner play (ours-in-corner 14.4% -> 12.0% at 0.01 -> 10.0% at 0.04) with no visible cost in league points. Over three seeds on rollout 256 (`b256_corner*`, 2026-11-25): Elo **1629** vs 1675 for the same seeds without it (-46, z -2.4, below on every seed), scored 1.26 vs 1.50; the corner effect showed on one seed only (8.0% vs 13.6%; the others 12.5% / 12.1% vs 11.9% / 11.7%) |
| **`w_tackle` 0.05, `w_xg` 0.5, `w_win` 0.5** (one at a time on rollout 256, 3 seeds each, 2026-11-26) | Elo -19 / -16 / -13 vs `anchor_bigbatch*` (1649), inside the noise but below on 7 of 9 runs; none did its job: tackles left goals conceded at 0.66 and cut goals scored (1.27 vs 1.40), shot quality cut goals scored (1.28), the win bonus raised goals conceded (0.78 vs 0.66). No gain |
| **`w_space_off` 0.006** (crowding off the ball, the user's idea 2026-12-06) | measured before: away from the ball the 46-input nets had a teammate within 140 px 60% of the time (rule players 34%). Elo: `e3_spoff` 2205 / `e3_spoff_s11` 2060 against `e3_anchor` 2077 / 2135; on the crit recipe `crit_spoff` 2138 / `_s11` 2168 against `crit_k05` 2189 / 2227 (2026-12-07, 12-08). No gain on two recipes and two seeds |
| **`w_wall` 0.005** | too weak: 17.9% vs 21.9% wall time, within noise |
| more training of what we have (`kickstart_strong`, `anchor_ctrl`) | flat: +0.06 and +0.09 pts, no difference; the rule league is saturated near 3 |
