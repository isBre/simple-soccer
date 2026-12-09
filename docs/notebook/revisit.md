# Worth another look

Part of the lab notebook: start at [experiment_log.md](../experiment_log.md).

Past results whose conditions have changed since, each with the run that tests it. Update this list at every review. **Before
queuing a batch, check it.**

| idea | first result (when, under what) | what changed since | test | status |
|---|---|---|---|---|
| Rollout 512 | +40 Elo, seed sd 5 (2026-11-24; rollout-128 line, no critic, team ladder) | critic, engine 3, pickup Elo | `crit_b512` 2183, `crit_b512_s11` 2132 vs `crit_k05` 2212 / 2168 (2026-12-09) | **closed**: no gain with the critic |
| Training without the anchor | declines every time (11-17, 11-23, 12-02, 12-08) | batches 12-15: it breaks whatever the rewards, entropy bonus, opponents, lr, epochs, batch, gamma, whistle or critic (u74-170); shuffled advantages u246; the small slots nets hold without a pull | `s5_pk` (slots recipe at 5v5), `free_pk` (team net with the small sizes' situations) | queued, batch 16 |
| Strong opponents / league | no gain (11-18 `persist_mix`; 12-06 `e3_league`) | the league now holds the critic nets | `crit_league` 2048, `crit_league_s11` 2219 vs 2212 / 2168 (2026-12-09) | **closed**: no gain |
| `w_box` without the pull | 0.03-0.2 change nothing under the pull (12-07, 12-08) | `free_ent0_box` diverged at u104 like every free net | only if a free net holds | **closed** until a free net holds |
| A curriculum up to 5v5 from today's small-size leaders | slots 5v5 nets about 1400-1650 (11-30, engine 2, no pickups) | nets lead 1v1-4v4 with pickups; the 3v3 nets rate 1530-1720 at 5v5 untrained there; 4v4 training lowered them (`s4_pk3` 1847) | `s5_pk`, `s5_pk_b` (no pull), `s5_kl` (jit8 0.05), `s4_pk4` | queued, batches 14 / 15 |
| A weaker pull | 0.15 and 0.05 constant level (11-24, 12-06) | nothing free holds, so the anchor stays; its floor is unknown | `crit_k02` / `_s11`, `crit_k01`, `crit_k005`, `crit_fade01` (0.05 fading to 0.01) | queued, batches 14 / 15 |
| The whistle with the full critic | `bootstrap_end` 1 since 12-05 | the full critic sees the clock | `s3_term` u100, `s2_term` u142, `free_term` u114: they break like the others (2026-12-09) | **closed**: not the cause |
| Parked 5v5 tests (2026-12-09 20:05, user: 3v3 first) | queued in batches 14-16 | the user moved the runner to 3v3 | `crit_k01`, `crit_k02_s11`, `crit_k005`, `crit_fade01` (the pull's floor), `s5_kl`, `s5_pk_b` (slots at 5v5), `free_pk` (team net with the small sizes' situations): `local/exp/parked/` | parked |
| A free slots net at 5v5 | slots 5v5 nets 1400-1650 (11-30) | `s5_pk` held 1500 updates without a pull (estimates 1494 -> 1620, 2026-12-09) | rate `s5_pk`; then the slots recipe at 5v5 for longer / from the best 3v3 net | after the 3v3 programme |
| `w_jitter` for a calmer style | 11 -> 2 direction changes/s on the 54 net; `e3_klconst` (with it) 2140, level | style, not strength | a jitter run on the crit recipe | low priority |

Closed, because the result repeated under the new conditions:
- rollout 512 and a league of today's nets (2026-12-09);
- the entropy bonus as the cause of the free collapse (`free_ent0*`, 2026-12-09);
- width (twice);
- a second generation (three times: `gen2*`, `gen3_cm*` over three seeds);
- a higher lr at 5v5 (three times);
- the extra reward terms (seven);
- imitating the user's keys.
