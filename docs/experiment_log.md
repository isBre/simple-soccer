# Experiment log (lab notebook)

What was tried, what came out, what we concluded, and what is still open, split into small files so you read only the one
you need. Raw results live on this machine, not in git (`local/exp/`, the tracking database `local/lab.db`: `lab.py runs --where ...
--group seed`, `lab.py query`; dashboard `http://localhost:8080`, Lab > Docs > Notebook).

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
*(2026-12-09 08:05; rewritten at every review)*

**Best players.** Player Elo in random pickup sides at the size, this machine's ratings, engine 3.

| size | top net (run) | Elo [95%] | best rule player |
|---|---|---|---|
| 5v5 | Szymon Svoboda (`top_critic`), Aroha Testa (`crit_boxx_s11`), Driss Shala (`crit_marathon`) | 2230 / 2230 / 2228 [±110-125] | Bastian Jensen 1811 |
| 4v4 | Abena Camara (`s3_pk3`, a 3v3 run) | 1926 [1819-2032] | Lars Holm 1778 |
| 3v3 | Olga Aydin (`s3_pk4`) | 1967 [1858-2076] | Lars Holm 1791 |
| 2v2 | Joaquina Molina (`s2_pk3`) | 2117 [1996-2237] | Lars Holm 1723 |
| 1v1 | Zeki Chukwu (`s1_lr`) | 2479 [2302-2655] | Samuel Okoro 1859 |

At 5v5 the 15 best nets lie within about 60 Elo of each other, with intervals of ±110-200. Below 5v5 every size's leader is a
slots net 100-600 above the best rule player, and continuing the leader at its size keeps adding (2v2 +134, 3v3 +80).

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
- The anchored nets sit near the teacher's level, and without the anchor the net breaks, whatever the rewards (`free_goals`,
  2026-12-08). The likely cause, being tested: the entropy bonus pushes the free net towards random moves (move entropy 0.80 -> 1.2).
- Below 5v5 the nets lead every size and still climb.

**How noisy the numbers are.**
- A new 5v5 player's Elo carries ±150-200 at 400-800 games, and its first rating leans high. The kept checkpoint is the highest
  of 7-20 estimates of ±200 each.
- Seed twins at 5v5 differ by 100-200.
- The metric Elo is about ±50, but it only supports the Elo (see [decisions.md](notebook/decisions.md)).
- Read a run again a day later, and test a variant on 2-3 seeds.

**Running.** Batch 13 (`local/exp/pending_e3/batch13`, from 2026-12-09 08:00, about 8 h):
- the entropy test: `free_ent0`, `free_ent0_s11` (no pull, `ent` 0), `crit_ent0`, `crit_ent0_s11` (the crit recipe with `ent` 0),
  `free_ent0_box` (no pull, `ent` 0, `w_box` 0.2);
- small sizes: `s2_pk4` / `_s11`, `s3_pk5` / `_s11`, `s4_pk3` (4v4 from the 3v3 net that leads 4v4).

See the entry of 2026-12-09 08:05 in [log/04_engine3.md](notebook/log/04_engine3.md).
