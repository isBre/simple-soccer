# Findings by topic

Part of the lab notebook: start at [experiment_log.md](../experiment_log.md).

Each line gives a claim, its **status**, the evidence and the Log date.
- **Established**: shown over seeds or repeatedly.
- **Likely**: consistent but inside the intervals.
- **Refuted**: tried, no gain.
- **Open**: not tested yet.

## Evaluation and noise
- League points against the rule teams saturate near 3 and cannot rank nets. **Established** (2026-11-17 to 11-21).
- One recipe over seeds spreads about 65 Elo at rollout 128 (team ladder) and sd 10 at rollout 256 (2026-11-23, 11-24). In today's
  pickup Elo, seed twins differ by 100-200 (`crit_marathon` 2258 / 2094, `tchr_top` 2226 / 2180 / 2130). Test every variant on 2-3
  seeds. **Established**.
- A finished run keeps the checkpoint with the highest of 7-20 noisy estimates (±200 each), so a new player's first rating leans high.
  Read it again after it settles. **Established** (2026-11-26, 12-07).
- At 5v5 the estimate curves of the strong line are flat within ±150: they show a break, not a small gain. **Established**.
- The match metrics predict the Elo (the metric Elo, until 2026-12-15: leave-one-out R² 0.97 at 5v5, ±~50). The grade replaced it;
  it describes and never judges. **Established**
  (2026-12-06).

## The teacher anchor (KL to jit8)
- Without a pull to jit8 the net declines or diverges. **Established**. Evidence:
  - `minimal`, `wall` and `strong_opponents` (2026-11-17);
  - `anchor_long` after its fade (11-23);
  - `human_ppo_free` and the human anchors (12-02);
  - `crit_box_free`, which diverged at u610 just after its pull reached 0, with `kl_teacher` 0.33 -> 1.6 (12-08).

  The dense rewards are not the cause: `free_goals` (goals and the time cost only) diverged at u138, `free_min` at u106 (2026-12-09).
  In both the move entropy climbs from 0.80 to 1.2 from about u40 while the anchored `crit_k05` stays at 0.80-0.90, and the
  explained variance is 0.95-0.98.
  - The entropy bonus is not the cause: with `ent` 0 the free runs still diverge at u104-108 and the entropy still climbs
    (`free_ent0*`, 2026-12-09). **Refuted**. Under the pull `ent` 0 is level (`crit_ent0` 2119 / `_s11` 2250).
  - Nothing in the PPO step holds it (batch 14, 600 updates, 2026-12-09). These all diverge at u74-170: rule opponents only
    (`free_rules`), mostly self-play (`free_self`), lr 1e-5, 1 epoch, gamma 0.99, rollout 512. A smaller step only delays the start;
    the fall is then as fast. **Established**.
  - With the advantages shuffled (`adv_shuffle` 1, no signal) it breaks later, at u246: the net's own advantages push it down
    about twice as fast as noise. **Established** (one seed, a large gap).
  - The whistle is not the cause (`free_term` u114), and the start's own fitted local critic does not hold it either
    (`free_vloc` u146, explained variance 0.93 from u1) (2026-12-09). **Refuted**.
  - **Open**: the small nets' training situations (pickup 0.5, `shaping` 0.5, `w_space`): `s5_pk`, `free_pk` (batch 16).
- A fade that reaches 0 exactly at the end of the run is safe (`b256_long`, `crit_marathon`). **Established**.
- A constant pull (0.15 or 0.05) gives no Elo over a fading one, concedes fewer goals and has no late decline. **Likely** (11-24, 12-06).
- The anchored nets end near the teacher's level. **Established**.
  - A stronger teacher (`tchr_top*`, pulled to `dist_team46`'s best: 2226 / 2180 / 2130) does not lift them.
  - Neither does pulling to the start net (`e3_selfanchor`).
- At 5v5 the pull outweighs the small reward terms: per decision, 0.05 x KL 0.35 ≈ 0.017 against +0.0014 for `w_box` 0.2. That is
  probably why no reward term changes the play of the strong line. **Likely** (12-08).
- A fading jit8 pull lifts a weak start: the imitation of the user gained +400 (`human_kick_t05`, `human_dual`, 12-03 / 12-04).
  **Established**.

## PPO step size, learning rate and batch
- At 5v5 keep lr 5e-5. **Established**.
  - 1e-4 gave no gain and a larger spread (11-25).
  - 1.5e-4 with the critic gave 1993 / 2143 against 2189 / 2227 (12-08).
- PPO steps are tiny: at 5v5 KL 0.0013 per update with a clip fraction of about 1%; at 1v1 about 0.0001 (12-07).
- Rollout 256 beats 128 (+36, seed sd 32 -> 10), and 512 gives +40 with sd 5 (11-24, rollout-128 line, no critic). **Established
  there.** With the critic, 512 adds nothing: `crit_b512` 2183, `crit_b512_s11` 2132 against `crit_k05` 2212 / 2168 (2026-12-09).
  **Refuted** with the critic.
- At 1v1 a higher lr helps: 6e-5 (`s1_pk2`, 2382) and 2e-4 (`s1_lr`, 2399) against 3e-5 (`s1_pk`, 2031). At 3v3, 6e-5 diverged
  (`s3_pk2`); at 2v2, 1.5e-4 gave no gain. **Likely**.

## The critic
- The centralised critic (`critic full` + `vf_warmup` 30) holds most of the 5v5 top ten: `crit_k05` seeds 2189 / 2227 / 2200,
  `top_critic` 2255, `crit_marathon` 2258, against `e3_anchor` 2077 / 2135. Still inside the intervals. **Likely** worth +50-100
  (12-06, 12-07).
- Without the pull it breaks the small sizes: the slots-pickup recipe with `critic full` diverged at u112 at 3v3 (`s3_crit`) and
  u116 at 2v2 (`s2_crit`, estimate -836), from nets the same recipe holds with the start's critic (2026-12-09). **Likely**
  (one seed each; `_s11` queued).
  - Not the whistle: with it terminal (`bootstrap_end` 0) they break too (`s3_term` u100, `s2_term` u142, 2026-12-09). **Refuted**.
  - The small runs that hold start on the start's own fitted critic (explained variance ~0.9 from u10); the full critic starts
    fresh with 30 warm-up updates. **Open**: `s3_vw200` (a 200-update warm-up, batch 16).

## Net width and inputs
- Width 256 gives no gain, tested twice: -39 (11-26), then 2098 / 2103 against 2040 / 2205 at 128 (12-07). **Refuted**.
- **Reopened at 3v3** (2026-12-15, offline, no RL): nets of width 128 / 256 / 512 fitted to the same recorded decisions (Emeka Villa's
  moves on the ball, rule player Yaw Boateng's off it; 816k decisions, held-out matches, two seeds each) agree with them 92.4 / 94.5 / 95.3% of the time on
  the ball and 78.8 / 80.9 / 82.3% off it. One net holding both jobs is a little short at 128. The role nets are 256 wide; `role128_m_*` tested the
  width in play (2026-12-16): a midfielder of 128 or 256 plays the same (5-93-30 and, same two seeds, 10-82-36 against the swarm). **Closed**: no gain.
- Rank features change nothing (11-21). **Refuted**.
- Distilled block layouts (12-06, 12-07):
  - goals, clock and score (`io_goalsclock`) score 2108, level with the control;
  - the plain block layout (`io_base`) 1899;
  - the stick head (`io_stick`) 1852.

  So the stick costs strength, and the inputs matter more than width. **Likely**.
- Today's role-free 46-input nets rate above the jit8 player (about 2130); the 65-Elo gap to jit8 of 11-26 is closed.
  **Established**.

## Opponents and training situations
- None of these moved the Elo, mostly under a KL of 0.15 (11-18 to 12-07). **Refuted**:
  - strong opponents with PFSP;
  - the worker mix;
  - a league of engine-2 nets (`e3_league`);
  - pickups (`e3_pickup*`, `*_pk`);
  - puzzles;
  - replays.
- Training points against the rule teams are 2.94 of 3, so the rule games teach little.
- A league of today's critic nets (`league` 8) gives no gain either: `crit_league` 2048, `crit_league_s11` 2219 against `crit_k05` 2212 / 2168 (2026-12-09). **Refuted**.

## Generations and length
- Restarting the recipe from the best net does not stack. **Established** at 5v5.
  - `gen2*` ended below its start on every seed (11-26).
  - `gen3_cm` / `_s11` / `_s23` scored 2176 / 2216 / 2145 against their start `crit_marathon` at 2228-2258 (12-08, 12-09).
- At 1v1 `s1_pk3` (2245) is below its start `s1_pk2` (2411), and `s1_pk3_s11` stopped as regressed (12-09): 1v1 has stopped stacking.
- At 2v2 and 3v3 continuing the leader stacked for two or three generations, then stopped (12-08, 12-09). **Established**.
  - 2v2: `s2_pk_s11` 1882 -> `s2_pk2` 1983 -> `s2_pk3` 2108; then `s2_pk4` 2037 / `_s11` 2125.
  - 3v3: `s3_pk` 1862 -> `s3_pk3` 1905; `s3_pk_s11` 1888 -> `s3_pk4` 1954; then `s3_pk5` 1969 / `_s11` 1900.
- Length adds nothing: 3000 updates equal 300 (11-26), and 2000 equal 1200 (`crit_marathon`). **Established**.

## Rewards (details in [rewards.md](../rewards.md))
- Beyond the minimal set and `w_wall`, no reward term has gained Elo. **Refuted**:
  - `w_xga`, `w_corner`, `w_tackle`, `w_xg`, `w_win`;
  - `w_space_off` (two recipes, two seeds);
  - `w_box` (0.03-0.2);
  - imitation of the user on the ball as a constant loss.
- `w_wall` 0.02 halves wall time at no cost. **Established**.

## Imitation of the user
- Imitating all of the user's play reaches about 1650.
- Pulled to jit8 the imitation reaches about 2000 but twitches (14-16 direction changes per second; the user about 3).
- On-ball imitation as a loss costs strength in proportion to its weight (12-06).
- A human pull on a strong net breaks it (12-02).

**Closed** unless a new idea comes up.

## Calls
- Calls lose their randomness but gain no meaning.
- Nets without calls in or out, trained from scratch, are far stronger at 1v1-3v3 than every slots net with calls (2026-12-10,
  `nocall`). Calls cost nothing to drop. **Likely**; the other differences are the start (scratch) and the recipe.
- Imitating the rule players' calls gives them some meaning while it trains, but the passer stops using it (11-29, 11-30).
- **Open, parked**.

## Spacing and positioning
- The slots nets' bunching came with the curriculum. Spacing from the 4v4 stage at lr 3e-5 spreads the team by 20-35% at 5v5
  (11-30). **Established** for slots.
- Nobody waits in front of goal for the tap-in (`tools/box_presence.py`, 12-07 / 12-08). **Established** under the pull; **open**
  without it.
  - The 5v5 nets have the ball wide in the final third for 38-45% of their possession, and someone is in front of goal only 2-5% of
    that time. The rule players manage 64%.
  - `w_box` at 0.03-0.2 does not change it under the jit8 pull.

## Small sizes
- **Every net swarms at 3v3** (2026-12-10, `tools/spread.py`).
  - Copies stay within about 70 px of each other (rule players 250-330), two are at the ball more than half the time (8-29%),
    and one is open for a pass 10-20% of the time (30-49%).
  - The swarm scores more than any rule side. The user dislikes it ("they group and push the ball in a small area").
  - **Established.** A spacing penalty that leaves the player at the ball out (`space_ball`, `space_always` 2) pays a race to
    the ball and made the swarm worse (`nsp_x20`, 2026-12-11). **Likely.** With no exemption (`space_always` 3), with or without pickups,
    no weight up to 0.1 moved the spread either (`nsp_y*`, `nsp_z_nopk`, `nsp_np05`; the 03:10 pickup reading was a 3-match
    sample). In teams of 2+ no spacing penalty has been learned, while the single-player kick penalty was. Not the goal reward
    either: with no goal reward it is not learned (`nsp_g0*`). Not a bug; an action-only term is learned at 2v2. The 1v1
    chaser walks into its teammate 97% of the time, and positions follow momentum, so the credit of one move is tiny.
    **Likely.** `w_space_act` (credit on the move) is learned slowly at lr 3e-4. As a bonus it was farmed (`nsa_*` diverged, crowded more); now a cost on every player. At 0.1 / 0.3 it diverged at 2v2 (`nsb_1/3`), so it was not tried at 3v3.
    **Refuted** as tried (2026-12-13): a cost on chasing a ball a teammate is nearer (`w_chase` 0.005 / 0.015), one paid cover
    (`w_cover`) or a corner penalty that grows with the ball's stay (`corner_ramp`), each alone from the swarm leader `nc3_g2` at
    lr 3e-5 for 800 updates (`cw_*`, seeds 7 / 11): each term flat from u0 to u800, the spread as the control's (nearest teammate
    63-68 px, 2+ at the ball 54-62%, open 9-14%), squad Elo 2171-2298, all overlapping.
  - The rule players already spread as the user wants (2026-12-13, `tools/spread.py`, 3 copies at 3v3): dribblers 313-318 px,
    2+ at the ball 10-12%, open 45-50%; pressers / box-to-box 247-278 px, 28-31%, 26%. As a side they lose to the swarm
    (Yaw Boateng copies against Emeka Villa copies: 0.17 - 5.67): they never pass and are weak on the ball. **Established**.
  - A team-play channel over the whole team is gamed (2026-12-13, 3v3 smoke runs): it paid losing the ball, not passing and racing
    to it; at weight 1.0 it beats the match. Learned only off the ball and cut where a player reaches it, at 0.5, it holds the
    match. A rule player's moves as a label (cross-entropy) break the net within 140 updates; as a reward they hold. **Likely**.
  - The team-play terms do not spread the 3v3 nets over a long run either (batch `coop`, 2026-12-13, log 12-13 23:50): on their
    own advantage (`coop_adv` 0.5) the play collapses after ~u800-1200 (3 of 3 stages); in the one reward, with or without a
    growing corner penalty, the side stays a swarm (nearest teammate 64-69 px, 2+ at the ball 49-57% vs 58-62% for the control)
    while the nets stay far above the rule players. The corner penalty cut corner time on one seed of two. **Established** for
    reward terms on positions; the next lever must change what the net sees or is asked (roles, home positions), not the reward.
  - **Spreading pays only once the passer uses it** (2026-12-14, the hybrid test, log 00:30): Emeka Villa on the ball + 2 Yaw
    Boateng off it, untrained, holds against 3 Emeka Villa copies (19-29-16 vs the mirror's 12-37-15) at 293 px apart, but passes
    4.9 times a match: the net never learned to use spread teammates. **Likely**. Cloning a rule player's moves breaks the net
    even when they are the moves executed (scaffold + `move_coef` 0.3: 2.98 -> 0.43 points vs rules by u150). **Likely**.
  - **Training wheels do not teach team play** (2026-12-14, batch `scf`, seeds 7 and 11, log 16:40): with a rule player moving
    the off-ball seats for 1000 updates the net learns no more passing into the spread (11-13-8 .. 14-7-11 against Emeka Villa
    copies, as untrained), and after the hand-back it swarms again (45-56 px), no better than the control. **Established** (as run).
  - **A copied off-ball move blurs the play on the ball** (2026-12-14, soft-copy smoke, log 15:00): copied enough to spread
    (138 px), the net loses to the rule teams; anchored enough to keep its play, it still swarms. **Likely** (150 updates,
    one seed). Open: an explicit "my rank by distance to the ball" input, to tell the two apart.
- **A side of three role nets stands apart and holds the swarm** (2026-12-16, log 17:20; keeper, defender, midfielder, each its own net and
  rewards, a zone cost for the first two).
  - After four rounds, the last only against swarm sides (`role4`, 2 seeds): nearest teammate 278 px (swarms 44), 2+ at the ball 28% (70%),
    44-301-39 against three leading squads it never trained against, conceding 0.11 a match (swarms 0.26-0.44). **Established**.
  - It scores little (0.13 a match, the swarms 0.25-0.45), mostly draws, and passes no more than before. **Established**.
  - The swarm-only opponents did it, not the extra updates: `role4c`, as long against half rule teams, stays at 203 px and concedes 0.18 (2 seeds, log 22:00). **Established**.
  - The same recipe goes on working (`role4`, `role7`, `role10`, 1000 updates a player each; 2 seeds, log 12-17 07:00): conceded 0.11, 0.09, 0.05, scored
    0.13, 0.25, 0.36 a match against the unseen three; `role10` s7 163-211-10 over two tests. **Established**; where it stops is **open**.
  - Goals or passes paid 3 times, six swarm opponents instead of two, the keeper trained again: no better. **Refuted** (2 seeds each).
  - A forward that starts as a clone of a rule forward stays up (370 px from the ball) and does not score (0.06). **Refuted** as run (2 seeds, 1000 updates).
  - Swarms only from round 1 gives the shape in 3 runs (277 px), conceding 0.20. **Likely** (2 seeds).
- **At 5v5 a role side beats the swarms with a rule-based forward** (2026-12-18, log 08:50; keeper and defenders from the 3v3 nets without the unseen slots, a
  copy of the rule-based Garnier as last defender, Renzo Barbieri as forward).
  - Seed 11 after two rounds: 65-115-12 and 80-97-15 against three unseen swarm squads, 25-29-10 against the top one, 161 px apart, 3.4 real passes a match. **Likely**
    (seed 7 defends as well and wins less, no gain from its second round).
  - A trained forward keeps its place and does not score (0.03-0.13 a match, Barbieri 0.3-0.5), at 3v3 and 5v5, against swarms or half rule teams. **Established** (three versions).
  - The unseen slots of a smaller size's net are noise: set to zero, five 3v3 nets go from 0-95-49 to 9-110-25 at 5v5. **Established**.
  - A defender who goes ahead of the ball to receive makes the side worse, also when it can see when to go (`role5`, `role6`). **Refuted** (2 versions, 2 seeds each).
  - Without the zone cost the keeper leaves its goal; fading the goal reward changes nothing for role sides. **Likely** (2 seeds each).
- **Teamwork from drills** (2026-12-12, the drill curriculum `drl7`: Nv0 stages mostly drills, then 5v1 .. 5v4, Log 12-12 02:00).
  - From scratch, 80% drills (or shaping 0.5 alone) keep a 1v0 net from ever learning to score within 400-800 updates; the old
    1v0 recipe (no drills, shaping 1) scores 95% by u200, and a scorer keeps scoring under 80% drills. **Likely** (one seed).
  - A shot drill is learned slowly: stops 1% -> 15% in 800 updates from scratch, 13% -> 17% in 250 from a scorer (a "step into
    the line" script stops 35%). **Likely.**
  - Pass drills at 3v0 from the solo scorer `nocall_1v0`: goals after a pass 20% -> 55% of pass drills in 300 updates, but 3v0
    training without drills reaches 47% too; crowding (nearest teammate) 107 -> 123 px, the same as without drills (126).
    So far the drills add little that 3v0 play does not. **Open**: does the whole curriculum spread the 5v5 net and change its
    Elo (`drl7`)?
- **No-call nets from scratch lead 1v1-3v3 by a wide margin** (2026-12-10).
  - Setup: obs without `calls`, act `dirs9+kick`, the curriculum 1v0 -> 3v3 with today's small-size recipe.
  - `nocall` reached 2574 / 2848 / 2955 at 1v1 / 2v2 / 3v3, against the slots leaders' 2472 / 2182 / 2013. Its 3v3 profile is
    a real finisher, and its metric Elo agrees.
  - **Established** on one seed.
  - At the default `ent` 0.003 the kick head collapses within 100 updates of the 1v0 stage on 2 of 3 seeds (s11, s23), and
    the net never learns to shoot. `ent` 0.01 in the 1v0 / 1v1 stages kept seed 11's kick open, and let seed 23's collapsed kick reopen by u600; seed 23's
    lineage reached 3v3 2476, seed 11's 2361-2394 (seed 7: 2864-2979, slots nets about 2010). **Likely**; more seeds in `nocall_c`.
  - The 3v3 stage at lr 5e-5 peaks early (seed 7 best u600) or regresses (seed 11, u920). lr 2e-5 did not help seed 11 (`nc3_e11_lr2` level with its 2v2
    net). **Open**: `nc3_lr2` on seed 7.
- With the slots-pickup recipe the nets lead every size from 1v1 to 4v4 (see "Where we stand" in [experiment_log.md](../experiment_log.md)).
- A small run takes 0.2-0.4 h, and pickups work at every size (12-06 to 12-08). **Established**.
- A slots net trained at 3v3 also leads 4v4 (`s3_pk3`, 1926), while training the old 4v4 leader at 4v4 lowered it (`s4_pk` 1821
  from Lotta Wolff 1884, 12-09). Training the 3v3 net at 4v4 lowered it as well (`s4_pk3` 1847 against its start's 4v4 1929,
  2026-12-09). **Likely**: 4v4 training does not help. **Open**: `s4_pk4` (from `s3_pk5`), and a 5v5 stage for the slots nets
  (`s5_pk`, `s5_pk_b`, `s5_kl`), batches 14 / 15.
- **3v3 sweep from `s3_pk5`** (2026-12-10, two seeds, ratings at ±90): no lever moves 3v3 past its start (2015); the best new
  players are level (1998-2034) and their seed twins 100-200 lower. **Established**: the 3v3 recipe has converged at ~2015.
  - `shaping` 0 breaks the run (u208); `pickup` 1.0 regressed on both seeds. **Established**: keep both.
  - `pickup` 0, `w_space` 0, rollout 512, lr 1.5e-5 for 3000 updates: level or below. **Refuted** as gains.
  - With estimates at ±100 the continued checkpoints sit ~100 below the start: more PPO from the leader drifts it down.
    **Likely**. Batch `b3v3_b` tests noise (`s3d_shuf`), a self-anchor (`s3a_*`) and rollout 1024 (`s3b_*`).
  - The full critic with a 200-update warm-up still breaks (`s3_vw200` u358). **Established**: no full critic at 3v3.
- At 3v3 the estimated Elo at ±200 (144 games) swings ±250 between neighbouring checkpoints and fires the regression stop on noise
  (2026-12-10). **Established**. Use `est_ci` 100 every 250 updates for 3v3 runs (about 525 games, ±100).

## Speed and machine
- Estimates on the performance cores (12-04) and training on all cores under the thermal guard (12-06) bring a 5v5 update to about
  2.3-3 s including estimates.

## Ratings (2026-12-12)
- **Player Elo in random pickups is not additive: a strong net carries a weak side.** Drawn near its level, Emeka Villa
  estimates 2443 instead of 2675; with sides balanced by Elo sum, 1447 (it wins 50% with better teammates on average).
  **Established** (nine seeds each, `log/04_engine3.md` 2026-12-12 02:45). So random-pickup Elo rewards carrying, and a
  similar-level draw would change the scale (a rebuild). **Open**: does solo play rate better than it plays among equals?
