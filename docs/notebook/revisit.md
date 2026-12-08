# Worth another look

Part of the lab notebook: start at [experiment_log.md](../experiment_log.md).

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
