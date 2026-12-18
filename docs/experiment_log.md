# Experiment log (lab notebook)

What was tried, what came out, what we concluded, and what is still open, split into small files so you read only the one
you need. Raw results live on this machine, not in git (`local/exp/`, the tracking database `local/lab.db`: `lab.py runs --where ...
--group seed`, `lab.py query`; dashboard `http://localhost:8080`, Lab > Docs, "What we know").

| file | what is in it | read it when |
|---|---|---|
| this file | where we stand: best players and recipes per size, the plateau, how noisy the numbers are | always, first |
| [notebook/decisions.md](notebook/decisions.md) | the user's standing decisions by subject, and the superseded ones | before changing a default, a reward, a rule or the judging; never violate one without asking |
| [notebook/findings.md](notebook/findings.md) | what we know, by topic, each with a status (established / likely / refuted / open) and its date | before designing runs |
| [notebook/revisit.md](notebook/revisit.md) | past results whose conditions changed, the run that tests each; what stays closed | before queuing a batch |
| [notebook/eras.md](notebook/eras.md) | which scale judged runs when (league points, team ladder, pickups on engine 2 / 3) | when comparing numbers from different dates |
| [notebook/log/04_engine3.md](notebook/log/04_engine3.md) | the current log (2026-12-05 – now) and the entry template | to read the latest reviews; append a new entry at its end |
| [notebook/log/03_players_engine2.md](notebook/log/03_players_engine2.md) | log 2026-11-27 – 12-04: players and teams, phase D, spacing, calls, imitation of the user | history |
| [notebook/log/02_team_ladder.md](notebook/log/02_team_ladder.md) | log 2026-11-21 – 11-26: seeds, batch size, lr, width, generations, reward terms on the team ladder | history |
| [notebook/log/01_league_points.md](notebook/log/01_league_points.md) | log 2026-11-14 – 11-21: the minimal set, the jit8 anchor, wall / corner, the Pi | history |
| [rewards.md](rewards.md) | every reward term: beneficial / unsure / not good, with evidence | before adding or changing a reward term |

**After each review**: append an entry to the current log (template at its top), rewrite "Where we stand" below, update the lines
of `findings.md` and `revisit.md` it changes (with the entry's date), and move rows in `rewards.md` if a term's evidence changed. A
new era (a rating rebuild, an engine bump) starts a new log file and a row in `eras.md`.

## Where we stand
*(2026-12-09 16:40; rewritten at every review)*

**Best players.** Player Elo in random pickup sides at the size, this machine's ratings, engine 3 (the table below is from before
2026-12-12; since then player Elo comes from near-level pickups and every player also has a squad Elo, copies of it against other squads: `eras.md`).

| size | top net (run) | Elo [95%] | best rule player |
|---|---|---|---|
| 5v5 | Dusan Ziegler (`crit_ent0_s11`, 416 games), Priya Gueye (`crit_league_s11`), Johan Engel (`klconst_now`) | 2250 / 2235 / 2223 [±100-190] | Bastian Jensen 1809 |
| 4v4 | Abena Camara (`s3_pk3`, a 3v3 run) | 1929 [1823-2035] | Lars Holm 1774 |
| 3v3 | Emeka Villa (`nc3_g2`), Fabricio Balogun (`nocall_3v3`): no calls, from scratch | 2979 [2799-3160] / 2864 [2706-3021] | Yusuf Demir 1773 |
| 2v2 | Ziv Adamski (`nocall_2v2`, no calls, from scratch) | 2848 [2669-3027] (510 games) | Albin Nordqvist 1719 |
| 1v1 | Wojciech Nikolic (`nocall_1v1`, no calls, from scratch), Zeki Chukwu (`s1_lr`) | 2574 [2376-2773] / 2472 | Samuel Okoro 1856 |

At 5v5 the 15 best nets lie within about 60 Elo of each other, with intervals of ±100-200. At 1v1-3v3 the leaders are now
no-call nets trained from scratch (2026-12-10), 700-1200 above the best rule player and 100-940 above the slots nets; the slots
line had stopped stacking (batch 13, the 3v3 sweep). 4v4 still has a slots net on top: no no-call net has trained there yet.

**Best recipes.**
- **Small sizes, "no-call curriculum"** (2026-12-10, user):
  - obs `me+ball+ball_rel+goals+mates+opps+flags+clock+score` (68 inputs, every size), act `dirs9+kick`, from scratch;
  - stages 1v0 (600 updates, lr 3e-4, `shaping` 1.0) -> 1v1 (1500, lr 3e-4, `shaping` 1.0) -> 2v2 (1500, lr 1e-4, `shaping` 0.5)
    -> 3v3 (2000, lr 5e-5, `shaping` 0.5);
  - from 1v1: `pickup` 0.5, `w_space` 0.012, `space_ball` 0;
  - `est_ci` 100 every 200 updates, `plateau` 5 after 600 updates.

  Seed 7 made the leaders of 1v1-3v3 in 2 h. At this `ent` (0.003) the kick head collapses in the 1v0 stage on 2 of 3 seeds: use `ent` 0.01 in the 1v0 and 1v1 stages (`nocall_c`), and check `ppo.ent_kick` at u100.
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
  - the start's own kind of critic, not `critic full` (it broke 2v2 and 3v3, batch 14);
  - lr 3e-5 (1v1 also takes 6e-5 to 2e-4; 3v3 diverged at 6e-5);
  - 1000-1500 updates, 0.2-0.4 h.

**The plateau.**
- Since 2026-12-06 every strong-line 5v5 run has ended between 2050 and 2280.
- No change has moved the 5v5 line beyond seed noise: reward terms, width, inputs, opponents, learning rate, teacher, length,
  entropy bonus or a second generation.
- The anchored nets sit near the teacher's level. Without the anchor the net breaks at u75-170 whatever else changes: rewards,
  entropy bonus, opponents, lr, epochs, batch, gamma (batches 12-14).
- With the advantages shuffled the free net breaks later (u246), so its own advantages make it worse.
- The centralised critic also breaks the small sizes (not because of the whistle, batch 15); the small nets that hold start on a
  fitted critic of their own.
- The small sizes have stopped stacking too.

**How noisy the numbers are.**
- A new 5v5 player's Elo carries ±150-200 at 400-800 games, and its first rating leans high. The kept checkpoint is the highest
  of 7-20 estimates of ±200 each.
- Seed twins at 5v5 differ by 100-200.
- The grade (how well a player plays on average, 3 to 10) is about ±0.05 at 5v5; it describes, the Elo judges (see [decisions.md](notebook/decisions.md)).
- Read a run again a day later, and test a variant on 2-3 seeds.

**Last (2026-12-18, log 08:50).** At 5v5 a role side (3v3 keeper and defender nets, a trained last defender and midfielder, the rule-based Renzo
Barbieri as forward) beats the swarms on one seed of two: 80-97-15 against three unseen swarm squads, 25-29-10 against the top one, 3.4 real passes a match.
Trained forwards never score (three tries). "Role Team 5" in the Game: team Elo 2261 [2153-2369], 7th at 5v5. Nothing is a default yet.

**Before (2026-12-17, log 07:00).** The role side (keeper, defender, midfielder, 3v3) keeps getting better with more rounds against swarm sides only:
`role10` is 118-256-10 against three leading swarm squads it never met, 0.36 / 0.05 a match, 312 px apart; its seed 7 wins more than any swarm net tested.
The swarm opponents are the cause (control, 3 seeds). Paying goals or passes more, more kinds of swarm, a new keeper and a forward did not help. It still
does not pass. "Role Team 2" in the Game: team Elo 2159 [2010-2308], level with the swarm teams Villa and News (about 2260). Nothing is a default yet.

**Before (2026-12-16, log 17:20).** Role nets at 3v3: a keeper, a defender and a midfielder, each its own net and rewards. After a fourth round
against swarm sides only (`role4`) they are the first trained side that stands apart (278 px, the swarms 44) and does not lose to the swarm:
44-301-39 against three leading squads it never met, 0.11 conceded a match. It scores little and passes no more than before. Sending the
defender ahead of the ball failed twice and is dropped. "Role Team" in the Game: team Elo 1931 [1794-2067], below the swarm teams (2410). Nothing is a default yet.

**Before that (2026-12-14, log 16:40).** Batch `scf`, the training wheels (a rule player moves the off-ball seats, then hands them
back): every net far above the rule players, none passes more into the spread, all swarm again after the hand-back (45-56 px),
no better than the control. The soft copy of the off-ball moves (log 15:00) trades the spread against the play on the ball.

**Earlier (2026-12-13, log 23:50).** Batch `coop` (a cooperative agent, 2v2 -> 3v3 from `nocall_1v1`): every 3v3 net is far
above the rule players (squad 2013-2278 vs at most 1701, player 2246-2400 vs at most 1741), but none spreads out: the swarm stays
(nearest teammate 60-69 px, 2+ at the ball 49-62%; rule dribbler 314 px, 10%). The team-play terms on their own advantage collapse
late; in the one reward with a growing corner penalty (`coopk`) crowding falls a little (49-51% vs 58-62%) and the cover rises
(66% vs 52-56%), within the noise of 8 matches. The `cw_*` terms changed nothing either.

**Earlier.** `nsp` first (user 2026-12-10 22:00: the nets swarm; one should wait for a pass, one stay back): spacing in both phases and a cover reward on the no-call 2v2/3v3 stages. Then 3v3 first, by the user's choice (2026-12-09 20:00: "fix the 3v3 first ... simplify a bit the task").
- The no-call nets from scratch (user, 2026-12-10 08:30) jumped far above every slots net: 3v3 2955 against 2013.
- `nocall_b` / `nocall_c` (to about 2026-12-11 03:00): `ent` 0.01 against the kick collapse on seeds 23, 31 and 7, and the 3v3
  stage at lr 2e-5 (the 5e-5 stage peaks early or regresses). One more 3v3 generation at 5e-5 (`nc3_g2`) stayed level.
- The 5v5 and other-size runs are parked (`local/exp/parked/`). `s5_pk`, the slots recipe at 5v5 without a pull, held for 1500
  updates (estimates 1494 -> 1620).

See the entries of 2026-12-09 16:40, 20:05 and 2026-12-10 00:20 / 04:30 / 08:40 / 13:40 / 16:25 / 20:40 / 22:30 / 12-11 02:20 / 03:10 / 04:35 / 05:45 / 08:45; 12-12 01:15 / 02:45; 12-13 14:20 in [log/04_engine3.md](notebook/log/04_engine3.md).
