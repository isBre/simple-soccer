# Worth another look

Part of the lab notebook: start at [experiment_log.md](../experiment_log.md).

Past results whose conditions have changed since, each with the run that tests it. Update this list at every review. **Before
queuing a batch, check it.**

| idea | first result (when, under what) | what changed since | test | status |
|---|---|---|---|---|
| Rollout 512 | +40 Elo, seed sd 5 (2026-11-24; rollout-128 line, no critic, team ladder) | critic, engine 3, pickup Elo | `crit_b512` 2183, `crit_b512_s11` 2132 vs `crit_k05` 2212 / 2168 (2026-12-09) | **closed**: no gain with the critic |
| Training without the anchor | declines every time (11-17, 11-23, 12-02, 12-08) | batch 12: it breaks without the dense rewards too (`free_goals` u138, `free_min` u106); in both the move entropy climbs 0.80 -> 1.2 while anchored runs hold 0.85: the entropy bonus (`ent` 0.003) is the steady push left once the pull is gone | `free_ent0`, `free_ent0_s11` (no pull, `ent` 0); `crit_ent0`, `crit_ent0_s11` (pull, `ent` 0) | queued, batch 13 |
| Strong opponents / league | no gain (11-18 `persist_mix`; 12-06 `e3_league`) | the league now holds the critic nets | `crit_league` 2048, `crit_league_s11` 2219 vs 2212 / 2168 (2026-12-09) | **closed**: no gain |
| `w_box` without the pull | 0.03-0.2 change nothing under the pull (12-07, 12-08) | the pull outweighs the term ten to one; a free net may train with `ent` 0 | `free_ent0_box` (breaks early, cheaply, if `free_ent0` does) | queued, batch 13 |
| A curriculum up to 5v5 from today's small-size leaders | slots 5v5 nets about 1400-1650 (11-30, engine 2, no pickups) | nets now lead 1v1-4v4 with pickups and still climb; the 3v3 net `s3_pk3` is also first at 4v4 (1926) while `s4_pk` from the old 4v4 leader fell to 1821 | `s4_pk3` (4v4 from `best:s3_pk3`), then a 5v5 stage on slots | 4v4 queued, batch 13 |
| `w_jitter` for a calmer style | 11 -> 2 direction changes/s on the 54 net; `e3_klconst` (with it) 2140, level | style, not strength | a jitter run on the crit recipe | low priority |

Closed, because the result repeated under the new conditions:
- rollout 512 and a league of today's nets (2026-12-09);
- width (twice);
- a second generation (three times: `gen2*`, `gen3_cm*` over three seeds);
- a higher lr at 5v5 (three times);
- the extra reward terms (seven);
- imitating the user's keys.
