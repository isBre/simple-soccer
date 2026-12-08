# Eras and scales

Part of the lab notebook: start at [experiment_log.md](../experiment_log.md).

Numbers from different eras are on different scales; compare them only within one era.

| dates | runs judged by | where / what | headline |
|---|---|---|---|
| 2026-11-14 – 11-20 | league points against 16 rule teams (3 = always win; mean ± se), head-to-head against RL Team 4 / 5. Full evaluation: 32 matches of 90 s; fast check: 24 matches of 60 s against every third team, comparable only with other fast checks | the Pi, Godot core, then the Python core (11-18) | minimal set plus the jit8 KL anchor; every 46-input net ends near 2.9 points |
| 11-21 – 11-26 | Elo in the team ladder (five copies of a net), opponent-adjusted goals | the Mac's ladder; it moved by about 30 Elo each evening | rollout 256 (+36) is the only gain; the 46-input line sits about 65 below jit8 |
| 11-27 – 11-28 | Elo per size, a player as five copies, engine 2 | `local/elo.db` | players and teams; phase D curriculum (slots); lr 3e-5 at 5v5 |
| 11-29 – 12-05 | player Elo in random pickup sides, engine 2 | ratings rebuilt 11-29 | every run is a player; spacing curricula, calls, imitation of the user, human starts |
| 12-05 – now | player Elo in pickups, engine 3; metric Elo from 12-06 | ratings rebuilt 12-05 | critic, pickups, small sizes; the 5v5 plateau about 2200; nets lead 1v1-4v4 |
