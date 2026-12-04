# Experiment results

Updated 2026-12-04 08:04. pts = league points per match (16 rule teams, both sides), gd = goal difference per match, mean ± standard error. Verdicts compare within one protocol (fast and full are never mixed), paired over identical matches when possible. `python3 lab/lab.py` gives the same data as JSON.

| run | net | state | update | protocol | pts ± se | gd | GA | vs RL4 | vs RL5 | dir chg/s | idle % | verdict |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| anchor_batch512 | 46-128-128-10 | done | 300 | full/g1/d90 | 3.0 ± 0.0 | 2.56 | 0.19 | 1.19 | 0.81 | 11.18 | 2.0 |  |
| anchor_batch512_s11 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.81 ± 0.1 | 2.0 | 0.44 | 1.12 | 0.56 | 11.72 | 3.0 |  |
| anchor_batch512_s23 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.88 ± 0.09 | 2.5 | 0.53 | 0.75 | 1.31 | 11.34 | 2.0 |  |
| anchor_bb_klconst | 46-128-128-10 | done | 600 | full/g1/d90 | 2.75 ± 0.12 | 2.34 | 0.06 | 1.38 | 1.44 | 10.72 | 2.0 |  |
| anchor_bb_klconst_s11 | 46-128-128-10 | done | 600 | full/g1/d90 | 2.88 ± 0.09 | 2.19 | 0.09 | 1.06 | 0.62 | 11.76 | 2.0 |  |
| anchor_bb_klconst_s23 | 46-128-128-10 | done | 600 | full/g1/d90 | 2.94 ± 0.06 | 2.59 | 0.06 | 1.0 | 1.31 | 10.88 | 2.0 |  |
| anchor_bigbatch | 46-128-128-10 | done | 300 | full/g1/d90 | 2.94 ± 0.06 | 2.62 | 0.16 | 1.62 | 1.25 | 12.37 | 4.0 |  |
| anchor_bigbatch_s11 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.88 ± 0.09 | 2.06 | 0.47 | 1.31 | 0.81 | 11.56 | 3.0 |  |
| anchor_bigbatch_s23 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.94 ± 0.06 | 3.0 | 0.41 | 0.62 | 0.81 | 10.96 | 2.0 |  |
| anchor_corner | - | cancelled | 200 | fast/g2/d60 | 2.75 ± 0.14 | 1.71 | 0.0 | - | - | - | - |  |
| anchor_corner2 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.81 ± 0.1 | 2.16 | 0.28 | 1.12 | 1.25 | 11.78 | 3.0 | no difference (vs anchor_wall_strong) |
| anchor_corner2 | 46-128-128-10 | done | 300 | fast/g2/d60 | 2.75 ± 0.14 | 1.54 | 0.29 | - | - | - | - |  |
| anchor_corner_strong | 46-128-128-10 | done | 300 | full/g1/d90 | 2.69 ± 0.15 | 2.03 | 0.34 | 1.06 | 0.94 | 11.19 | 2.0 | no difference (vs anchor_wall_strong) |
| anchor_corner_strong | 46-128-128-10 | done | 300 | fast/g2/d60 | 2.67 ± 0.15 | 1.79 | 0.17 | - | - | - | - |  |
| anchor_ctrl | - | done | 300 | full/g1/d90 | 2.91 ± 0.09 | 2.28 | 0.16 | 0.94 | 0.69 | 11.75 | 3.0 | no difference (vs start:x_kickstart_u600) |
| anchor_ctrl | - | done | 300 | fast/g2/d60 | 2.58 ± 0.19 | 1.46 | 0.12 | - | - | - | - |  |
| anchor_klconst | 46-128-128-10 | done | 600 | full/g1/d90 | 2.78 ± 0.12 | 2.25 | 0.09 | 0.31 | 1.0 | 10.65 | 2.0 |  |
| anchor_klconst_s11 | 46-128-128-10 | done | 600 | full/g1/d90 | 2.94 ± 0.06 | 2.41 | 0.06 | 0.88 | 1.31 | 11.17 | 2.0 |  |
| anchor_klconst_s23 | 46-128-128-10 | done | 600 | full/g1/d90 | 2.84 ± 0.11 | 2.5 | 0.09 | 1.38 | 0.94 | 12.31 | 3.0 |  |
| anchor_klslow | 46-128-128-10 | done | 300 | full/g1/d90 | 2.94 ± 0.06 | 2.5 | 0.0 | 0.81 | 1.06 | 11.17 | 2.0 |  |
| anchor_long | 46-128-128-10 | done | 900 | full/g1/d90 | 2.09 ± 0.21 | 0.84 | 1.12 | 0.62 | 0.31 | 12.65 | 4.0 |  |
| anchor_marathon | 46-128-128-10 | done | 3000 | full/g1/d90 | 3.0 ± 0.0 | 2.62 | 0.09 | 0.88 | 0.38 | 12.87 | 4.0 |  |
| anchor_pfsp | 46-128-128-10 | done | 300 | full/g1/d90 | 2.78 ± 0.12 | 2.47 | 0.53 | 0.88 | 1.44 | 11.01 | 3.0 |  |
| anchor_wall | - | done | 300 | full/g1/d90 | 2.88 ± 0.09 | 2.34 | 0.28 | 1.38 | 0.06 | 11.61 | 2.0 | no difference (vs start:x_kickstart_u600) |
| anchor_wall | - | done | 300 | fast/g2/d60 | 2.62 ± 0.17 | 1.38 | 0.38 | - | - | - | - |  |
| anchor_wall_repro | 46-128-128-10 | done | 300 | full/g1/d90 | 2.72 ± 0.13 | 2.03 | 0.5 | 0.94 | 1.06 | 11.94 | 4.0 |  |
| anchor_wall_s11 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.72 ± 0.13 | 2.12 | 0.41 | 0.56 | 1.19 | 11.02 | 3.0 |  |
| anchor_wall_s23 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.81 ± 0.1 | 2.84 | 0.16 | 0.81 | 1.25 | 11.49 | 2.0 |  |
| anchor_wall_s31 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.62 ± 0.16 | 2.0 | 0.44 | 0.44 | 0.38 | 11.4 | 2.0 |  |
| anchor_wall_strong | - | done | 300 | full/g1/d90 | 2.81 ± 0.1 | 2.06 | 0.41 | 1.25 | 0.69 | 10.83 | 2.0 | no difference (vs start:x_kickstart_u600) |
| anchor_wall_strong | - | done | 300 | fast/g2/d60 | 2.33 ± 0.22 | 1.04 | 0.25 | - | - | - | - |  |
| anchor_xga | 46-128-128-10 | done | 300 | full/g1/d90 | 2.78 ± 0.12 | 2.19 | 0.47 | 0.5 | 0.38 | 11.76 | 2.0 |  |
| b256_corner | 46-128-128-10 | done | 300 | full/g1/d90 | 2.94 ± 0.06 | 2.56 | 0.09 | 0.81 | 0.88 | 11.98 | 3.0 |  |
| b256_corner_s11 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.84 ± 0.11 | 2.34 | 0.34 | 1.25 | 0.56 | 11.39 | 2.0 |  |
| b256_corner_s23 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.53 ± 0.16 | 1.72 | 0.66 | 0.62 | 0.69 | 12.85 | 4.0 |  |
| b256_long | 46-128-128-10 | done | 600 | full/g1/d90 | 2.84 ± 0.11 | 2.38 | 0.66 | 0.31 | 0.62 | 11.58 | 4.0 |  |
| b256_long_s11 | 46-128-128-10 | done | 600 | full/g1/d90 | 2.72 ± 0.13 | 2.06 | 0.41 | 1.25 | 0.75 | 10.98 | 3.0 |  |
| b256_long_s23 | 46-128-128-10 | done | 600 | full/g1/d90 | 2.94 ± 0.06 | 2.84 | 0.31 | 1.0 | 0.25 | 10.53 | 2.0 |  |
| b256_lr1e4 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.88 ± 0.09 | 2.47 | 0.16 | 1.19 | 0.56 | 11.25 | 3.0 |  |
| b256_lr1e4_s11 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.81 ± 0.1 | 2.28 | 0.56 | 0.75 | 0.62 | 11.66 | 3.0 |  |
| b256_lr1e4_s23 | 46-128-128-10 | done | 300 | full/g1/d90 | 3.0 ± 0.0 | 2.84 | 0.25 | 1.06 | 1.31 | 10.49 | 3.0 |  |
| b256_tackle | 46-128-128-10 | done | 300 | full/g1/d90 | 2.56 ± 0.16 | 1.72 | 0.94 | 0.25 | 0.44 | 11.19 | 3.0 |  |
| b256_tackle_s11 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.81 ± 0.1 | 2.31 | 0.66 | 0.88 | 0.44 | 11.57 | 3.0 |  |
| b256_tackle_s23 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.94 ± 0.06 | 2.56 | 0.34 | 1.0 | 0.69 | 10.16 | 2.0 |  |
| b256_win | 46-128-128-10 | done | 300 | full/g1/d90 | 2.75 ± 0.12 | 2.41 | 0.44 | 0.56 | 0.88 | 11.06 | 3.0 |  |
| b256_win_s11 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.94 ± 0.06 | 2.75 | 0.12 | 1.38 | 0.88 | 10.57 | 2.0 |  |
| b256_win_s23 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.84 ± 0.11 | 1.78 | 0.47 | 1.19 | 0.75 | 10.64 | 4.0 |  |
| b256_xg | 46-128-128-10 | done | 300 | full/g1/d90 | 2.88 ± 0.09 | 2.75 | 0.41 | 1.31 | 0.62 | 10.98 | 2.0 |  |
| b256_xg_s11 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.38 ± 0.18 | 1.47 | 0.91 | 0.31 | 0.62 | 11.02 | 3.0 |  |
| b256_xg_s23 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.75 ± 0.12 | 2.53 | 0.44 | 0.69 | 1.0 | 10.92 | 3.0 |  |
| call_pass25 | 76-128-128-15 | done | 600 | full/g1/d90 | 2.12 ± 0.21 | 1.03 | 0.53 | 0.12 | 0.12 | 11.16 | 1.0 |  |
| callent_only | 76-128-128-15 | done | 600 | full/g1/d90 | 1.59 ± 0.23 | 0.44 | 0.78 | 0.0 | 0.06 | 12.48 | 2.0 |  |
| cur2_5v5e | 76-128-128-15 | done | 600 | full/g1/d90 | 1.09 ± 0.24 | -0.12 | 1.34 | 0.19 | 0.38 | 13.74 | 5.0 |  |
| cur2_5v5f | 76-128-128-15 | done | 600 | full/g1/d90 | 1.62 ± 0.22 | 0.66 | 0.56 | 0.12 | 0.06 | 14.76 | 4.0 |  |
| cur2_5v5h | 76-128-128-15 | done | 600 | full/g1/d90 | 1.62 ± 0.22 | 0.66 | 0.56 | 0.12 | 0.06 | 14.76 | 4.0 |  |
| dist_klconst | 46-128-128-10 | done | 300 | full/g1/d90 | 3.0 ± 0.0 | 2.72 | 0.0 | 1.88 | 1.19 | 11.32 | 2.0 |  |
| dist_klconst_s11 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.88 ± 0.09 | 2.91 | 0.03 | 1.06 | 1.5 | 10.26 | 2.0 |  |
| dist_klconst_s23 | 46-128-128-10 | done | 300 | full/g1/d90 | 3.0 ± 0.0 | 2.81 | 0.0 | 1.0 | 1.25 | 10.87 | 2.0 |  |
| dist_rank56 | 56-128-128-10 | done | 300 | full/g1/d90 | 2.78 ± 0.12 | 2.97 | 0.16 | 0.94 | 0.56 | 11.19 | 3.0 |  |
| dist_rank56_s11 | 56-128-128-10 | done | 300 | full/g1/d90 | 2.84 ± 0.11 | 2.28 | 0.31 | 1.25 | 0.25 | 11.48 | 3.0 |  |
| dist_rank56_s23 | 56-128-128-10 | done | 300 | full/g1/d90 | 2.88 ± 0.09 | 2.91 | 0.16 | 1.38 | 1.19 | 10.47 | 3.0 |  |
| dist_team46 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.88 ± 0.09 | 3.22 | 0.19 | 1.5 | 0.69 | 10.35 | 2.0 |  |
| dist_team46_s11 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.94 ± 0.06 | 2.47 | 0.09 | 0.56 | 1.0 | 10.43 | 3.0 |  |
| dist_team46_s23 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.84 ± 0.11 | 2.91 | 0.25 | 0.88 | 0.62 | 10.11 | 3.0 |  |
| dual_anchor | 46-128-128-10 | done | 300 | full/g1/d90 | 3.0 ± 0.0 | 2.91 | 0.06 | 0.69 | 0.94 | 14.19 | 5.0 |  |
| gen2 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.5 ± 0.19 | 1.81 | 0.5 | 1.19 | 0.88 | 11.14 | 2.0 |  |
| gen2_s11 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.94 ± 0.06 | 2.72 | 0.41 | 0.56 | 0.75 | 10.38 | 1.0 |  |
| gen2_s23 | 46-128-128-10 | done | 300 | full/g1/d90 | 2.94 ± 0.06 | 2.5 | 0.16 | 1.31 | 1.56 | 11.78 | 3.0 |  |
| hkj_klconst | 46-128-128-10 | done | 300 | full/g1/d90 | 2.66 ± 0.16 | 1.69 | 0.16 | 0.25 | 0.31 | 14.19 | 3.0 |  |
| human_dual | 46-128-128-10 | done | 600 | full/g1/d90 | 2.56 ± 0.16 | 1.66 | 0.38 | 0.75 | 0.19 | 16.4 | 11.0 |  |
| human_kick_jit8 | 46-128-128-10 | done | 600 | full/g1/d90 | 2.34 ± 0.17 | 1.28 | 1.03 | 0.25 | 0.06 | 16.53 | 4.0 |  |
| human_kick_t05 | 46-128-128-10 | done | 600 | full/g1/d90 | 2.81 ± 0.1 | 2.03 | 0.72 | 0.5 | 0.5 | 14.54 | 3.0 |  |
| human_ppo | 46-128-128-10 | done | 600 | full/g1/d90 | 1.47 ± 0.23 | 0.09 | 1.0 | 0.25 | 0.31 | 15.56 | 33.0 |  |
| human_ppo_kl1_nd | 46-128-128-10 | done | 600 | full/g1/d90 | 1.25 ± 0.21 | -0.06 | 1.06 | 0.06 | 0.06 | 15.66 | 32.0 |  |
| human_ppo_s11 | 46-128-128-10 | done | 600 | full/g1/d90 | 1.03 ± 0.2 | -0.31 | 1.16 | 0.69 | 0.12 | 15.75 | 32.0 |  |
| human_ppo_s23 | 46-128-128-10 | done | 600 | full/g1/d90 | 1.38 ± 0.22 | 0.12 | 0.97 | 0.06 | 0.31 | 14.34 | 36.0 |  |
| human_ppo_t05 | 46-128-128-10 | done | 600 | full/g1/d90 | 1.28 ± 0.19 | 0.12 | 0.84 | 0.5 | 0.44 | 5.34 | 52.0 |  |
| imf_s7 | 76-128-128-15 | done | 600 | full/g1/d90 | 0.44 ± 0.16 | -1.16 | 1.47 | 0.0 | 0.0 | 13.18 | 2.0 |  |
| imfc_s11 | 76-128-128-15 | done | 600 | full/g1/d90 | 0.81 ± 0.18 | -0.53 | 0.91 | 0.06 | 0.0 | 12.26 | 1.0 |  |
| imfcp_s11 | 76-128-128-15 | done | 600 | full/g1/d90 | 1.38 ± 0.21 | 0.16 | 0.62 | 0.06 | 0.12 | 12.57 | 1.0 |  |
| imt_s7 | 76-128-128-15 | done | 600 | full/g1/d90 | 0.56 ± 0.12 | -0.75 | 1.03 | 0.19 | 0.19 | 10.45 | 3.0 |  |
| kickstart | 46-128-128-10 | done | 600 | full/g1/d90 | 2.81 ± 0.1 | 2.12 | 0.16 | 0.56 | 0.31 | 12.87 | 3.0 | better (vs start:t48_u100) |
| kickstart | 46-128-128-10 | done | 600 | fast/g2/d60 | 2.58 ± 0.17 | 1.58 | 0.08 | - | - | - | - |  |
| kickstart_persist | - | done | 400 | full/g1/d90 | 2.94 ± 0.06 | 2.66 | 0.06 | 0.75 | 0.94 | 11.08 | 2.0 | no difference (vs start:x_kickstart_u600) |
| kickstart_persist | - | done | 400 | fast/g2/d60 | 2.83 ± 0.11 | 1.79 | 0.0 | - | - | - | - |  |
| kickstart_strong | - | done | 400 | full/g1/d90 | 2.88 ± 0.09 | 2.25 | 0.06 | 0.81 | 0.44 | 11.6 | 2.0 | no difference (vs start:x_kickstart_u600) |
| kickstart_strong | - | done | 400 | fast/g2/d60 | 2.5 ± 0.18 | 1.58 | 0.04 | - | - | - | - |  |
| klconst_now | 46-128-128-10 | done | 300 | full/g1/d90 | 3.0 ± 0.0 | 2.75 | 0.03 | 1.12 | 1.31 | 12.33 | 3.0 |  |
| minimal | 46-128-128-10 | diverged | 200 | fast/g2/d60 | 0.67 ± 0.17 | -0.54 | 0.88 | - | - | - | - |  |
| mixc_s11 | 76-128-128-15 | done | 600 | full/g1/d90 | 0.78 ± 0.19 | -0.53 | 1.03 | 0.31 | 0.0 | 11.5 | 2.0 |  |
| old_jit8 | - | imported | 200 | full/g1/d90 | 2.94 ± 0.06 | 2.94 | 0.03 | 1.67 | 2.17 | 8.16 | 2.0 |  |
| old_t46 | - | imported | 200 | full/g1/d90 | 1.16 ± 0.22 | -0.1 | 1.22 | 0.56 | 0.25 | 9.87 | 3.0 |  |
| old_t47 | - | imported | 400 | full/g1/d90 | 0.66 ± 0.17 | -0.87 | 2.09 | 0.25 | 0.12 | 13.26 | 26.0 |  |
| persist_long2 | 46-128-128-10 | done | 600 | full/g1/d90 | 2.94 ± 0.06 | 2.22 | 0.09 | 1.44 | 1.12 | 11.27 | 2.0 | no difference (vs kickstart_persist) |
| persist_long2 | 46-128-128-10 | done | 600 | fast/g2/d60 | 2.83 ± 0.11 | 1.62 | 0.04 | - | - | - | - |  |
| persist_lr | 46-128-128-10 | done | 400 | full/g1/d90 | 2.94 ± 0.06 | 2.25 | 0.09 | 0.81 | 1.25 | 11.08 | 2.0 | no difference (vs kickstart_persist) |
| persist_lr | 46-128-128-10 | done | 400 | fast/g2/d60 | 2.5 ± 0.18 | 1.21 | 0.08 | - | - | - | - |  |
| persist_mix | - | done | 400 | full/g1/d90 | 2.88 ± 0.09 | 2.19 | 0.19 | 0.88 | 0.62 | 11.43 | 2.0 | no difference (vs kickstart_persist) |
| persist_mix | - | done | 400 | fast/g2/d60 | 2.58 ± 0.17 | 1.54 | 0.04 | - | - | - | - |  |
| persist_wallcorner | 46-128-128-10 | done | 400 | full/g1/d90 | 2.88 ± 0.09 | 2.84 | 0.03 | 1.0 | 0.69 | 11.3 | 2.0 | no difference (vs kickstart_persist) |
| persist_wallcorner | 46-128-128-10 | done | 400 | fast/g2/d60 | 2.67 ± 0.15 | 1.62 | 0.08 | - | - | - | - |  |
| rank_anchor | 56-128-128-10 | done | 300 | full/g1/d90 | 2.78 ± 0.12 | 1.84 | 0.34 | 1.19 | 0.75 | 10.75 | 2.0 |  |
| rank_persist | 56-128-128-10 | done | 600 | full/g1/d90 | 2.84 ± 0.11 | 2.28 | 0.09 | 1.44 | 1.19 | 11.74 | 2.0 | no difference (vs persist_long2) |
| rank_persist | 56-128-128-10 | done | 600 | fast/g2/d60 | 3.0 ± 0.0 | 2.33 | 0.0 | - | - | - | - |  |
| slh_free_vw | 76-128-128-15 | done | 600 | full/g1/d90 | 0.59 ± 0.18 | -0.81 | 1.41 | 0.56 | 0.12 | 12.67 | 6.0 |  |
| slh_ppo | 76-128-128-15 | done | 600 | full/g1/d90 | 1.69 ± 0.24 | 0.31 | 0.78 | 0.19 | 0.25 | 5.96 | 45.0 |  |
| sp_ball | 76-128-128-15 | done | 600 | full/g1/d90 | 1.78 ± 0.21 | 0.41 | 0.75 | 0.75 | 0.12 | 12.15 | 1.0 |  |
| space12_call25 | 76-128-128-15 | done | 600 | full/g1/d90 | 2.31 ± 0.18 | 1.22 | 0.41 | 0.19 | 0.44 | 11.13 | 2.0 |  |
| space12_call25_s23 | 76-128-128-15 | done | 600 | full/g1/d90 | 1.66 ± 0.23 | 0.41 | 0.88 | 0.06 | 0.12 | 13.73 | 3.0 |  |
| spc3_s11_5v5 | 76-128-128-15 | done | 600 | full/g1/d90 | 2.22 ± 0.21 | 1.19 | 0.72 | 0.12 | 0.12 | 12.06 | 3.0 |  |
| spc3_s23_5v5 | 76-128-128-15 | done | 600 | full/g1/d90 | 0.81 ± 0.15 | -0.38 | 0.84 | 0.19 | 0.0 | 11.0 | 2.0 |  |
| spc3_s7_5v5 | 76-128-128-15 | done | 600 | full/g1/d90 | 1.34 ± 0.25 | 0.22 | 0.88 | 0.06 | 0.06 | 11.5 | 4.0 |  |
| spc3_s7l_5v5 | 76-128-128-15 | done | 600 | full/g1/d90 | 2.0 ± 0.19 | 0.66 | 0.72 | 0.38 | 0.25 | 12.7 | 3.0 |  |
| spl16_s31_5v5 | 76-128-128-15 | done | 600 | full/g1/d90 | 1.19 ± 0.21 | -0.09 | 0.75 | 0.0 | 0.0 | 13.11 | 1.0 |  |
| spl_s31_5v5 | 76-128-128-15 | done | 600 | full/g1/d90 | 1.47 ± 0.25 | 0.0 | 1.0 | 0.19 | 0.0 | 11.05 | 2.0 |  |
| spl_s43_5v5 | 76-128-128-15 | done | 600 | full/g1/d90 | 1.5 ± 0.24 | 0.12 | 1.28 | 0.12 | 0.06 | 12.89 | 2.0 |  |
| start:t48_u100 | - | imported | 0 | full/g1/d90 | 2.25 ± 0.2 | 0.87 | 0.75 | 0.38 | 0.0 | 11.24 | 5.0 |  |
| start:t48_u100 | - | imported | 0 | fast/g2/d60 | 1.42 ± 0.24 | 0.25 | 0.58 | 0.62 | - | - | - |  |
| start:team46_w256 | - | imported | 0 | full/g1/d90 | 2.94 ± 0.06 | 2.31 | 0.16 | 0.19 | 0.69 | 9.93 | 2.0 |  |
| start:team46_w256 | - | imported | 0 | fast/g2/d60 | 2.83 ± 0.11 | 1.67 | 0.0 | 0.75 | - | - | - |  |
| start:x_kickstart_persist_u400 | - | imported | 0 | full/g1/d90 | 2.88 ± 0.09 | 2.66 | 0.0 | 1.31 | 0.75 | 11.34 | 2.0 |  |
| start:x_kickstart_persist_u400 | - | imported | 0 | fast/g2/d60 | 2.62 ± 0.17 | 1.75 | 0.04 | 1.5 | - | - | - |  |
| start:x_kickstart_u600 | - | imported | 0 | full/g1/d90 | 2.81 ± 0.1 | 2.12 | 0.16 | 0.56 | 0.31 | 12.87 | 3.0 |  |
| start:x_kickstart_u600 | - | imported | 0 | fast/g2/d60 | 2.58 ± 0.17 | 1.58 | 0.08 | 1.12 | - | - | - |  |
| start:x_rank_start | - | imported | 0 | full/g1/d90 | 2.81 ± 0.1 | 2.69 | 0.03 | 1.31 | 0.69 | 11.81 | 2.0 |  |
| start:x_rank_start | - | imported | 0 | fast/g2/d60 | 2.83 ± 0.11 | 1.71 | 0.04 | 1.5 | - | - | - |  |
| start:x_wide_kickstart_u600 | - | imported | 0 | full/g1/d90 | 2.69 ± 0.13 | 2.06 | 0.06 | 1.06 | 1.12 | 11.44 | 3.0 |  |
| start:x_wide_kickstart_u600 | - | imported | 0 | fast/g2/d60 | 2.38 ± 0.2 | 1.21 | 0.17 | 1.25 | - | - | - |  |
| strong_opponents | 46-128-128-10 | diverged | 150 | fast/g2/d60 | 1.29 ± 0.26 | 0.08 | 0.96 | - | - | - | - |  |
| wall | 46-128-128-10 | diverged | 150 | fast/g2/d60 | 0.96 ± 0.21 | -0.25 | 1.42 | - | - | - | - |  |
| wide_b256 | 46-256-256-10 | done | 300 | full/g1/d90 | 2.81 ± 0.1 | 2.16 | 0.69 | 1.5 | 1.0 | 11.07 | 3.0 |  |
| wide_b256_s11 | 46-256-256-10 | done | 300 | full/g1/d90 | 2.75 ± 0.12 | 2.44 | 0.22 | 0.94 | 1.31 | 12.21 | 3.0 |  |
| wide_b256_s23 | 46-256-256-10 | done | 300 | full/g1/d90 | 2.59 ± 0.15 | 2.0 | 0.66 | 0.94 | 0.62 | 11.09 | 2.0 |  |
| wide_kickstart | 46-256-256-10 | done | 600 | full/g1/d90 | 2.69 ± 0.13 | 2.06 | 0.06 | 1.06 | 1.12 | 11.44 | 3.0 | no difference (vs kickstart) |
| wide_kickstart | 46-256-256-10 | done | 600 | fast/g2/d60 | 2.38 ± 0.2 | 1.21 | 0.17 | - | - | - | - |  |
| wide_persist | 46-256-256-10 | done | 400 | full/g1/d90 | 2.94 ± 0.06 | 2.47 | 0.16 | 0.88 | 1.0 | 11.14 | 2.0 | no difference (vs kickstart_persist) |
| wide_persist | 46-256-256-10 | done | 400 | fast/g2/d60 | 2.83 ± 0.11 | 1.58 | 0.04 | - | - | - | - |  |
| wide_wallcorner | 46-256-256-10 | done | 400 | full/g1/d90 | 2.88 ± 0.09 | 2.75 | 0.22 | 1.12 | 0.69 | 10.86 | 2.0 | no difference (vs wide_persist) |
| wide_wallcorner | 46-256-256-10 | done | 400 | fast/g2/d60 | 2.79 ± 0.14 | 1.79 | 0.08 | - | - | - | - |  |

Runs: anchor_batch512 (done), anchor_batch512_s11 (done), anchor_batch512_s23 (done), anchor_bb_klconst (done), anchor_bb_klconst_s11 (done), anchor_bb_klconst_s23 (done), anchor_bigbatch (done), anchor_bigbatch_s11 (done), anchor_bigbatch_s23 (done), anchor_corner (cancelled), anchor_corner2 (done), anchor_corner_strong (done), anchor_ctrl (done), anchor_klconst (done), anchor_klconst_s11 (done), anchor_klconst_s23 (done), anchor_klslow (done), anchor_long (done), anchor_marathon (done), anchor_pfsp (done), anchor_wall (done), anchor_wall_repro (done), anchor_wall_s11 (done), anchor_wall_s23 (done), anchor_wall_s31 (done), anchor_wall_strong (done), anchor_xga (done), b256_corner (done), b256_corner_s11 (done), b256_corner_s23 (done), b256_long (done), b256_long_s11 (done), b256_long_s23 (done), b256_lr1e4 (done), b256_lr1e4_s11 (done), b256_lr1e4_s23 (done), b256_tackle (done), b256_tackle_s11 (done), b256_tackle_s23 (done), b256_win (done), b256_win_s11 (done), b256_win_s23 (done), b256_xg (done), b256_xg_s11 (done), b256_xg_s23 (done), call_pass25 (done), callent_only (done), control_long (cancelled), control_seed11 (cancelled), cur1_1v0 (done), cur1_1v1 (cancelled), cur1_2v2 (cancelled), cur1_3v3 (cancelled), cur1_4v4 (cancelled), cur1_5v5 (cancelled), cur2_1v0 (done), cur2_1v1 (done), cur2_2v2 (done), cur2_2v2b (done), cur2_3v3 (diverged), cur2_3v3b (done), cur2_4v4 (done), cur2_4v4b (done), cur2_5v5 (diverged), cur2_5v5b (diverged), cur2_5v5c (regressed), cur2_5v5d (regressed), cur2_5v5e (done), cur2_5v5f (done), cur2_5v5g (diverged), cur2_5v5h (done), dist_klconst (done), dist_klconst_s11 (done), dist_klconst_s23 (done), dist_rank56 (done), dist_rank56_s11 (done), dist_rank56_s23 (done), dist_team46 (done), dist_team46_s11 (done), dist_team46_s23 (done), dual_anchor (done), dual_anchor_h05 (regressed), gen2 (done), gen2_s11 (done), gen2_s23 (done), hkj_klconst (done), human_anchor (diverged), human_anchor_k01 (diverged), human_anchor_t05 (diverged), human_dual (done), human_free_vw (diverged), human_kick_jit8 (done), human_kick_t05 (done), human_ppo (done), human_ppo_free (regressed), human_ppo_kl1 (diverged), human_ppo_kl1_nd (done), human_ppo_s11 (done), human_ppo_s23 (done), human_ppo_t05 (done), imf_s11 (cancelled), imf_s7 (done), imfc_s11 (done), imfcp_s11 (done), imt_s11 (cancelled), imt_s7 (done), kickstart (done), kickstart_persist (done), kickstart_persist_long (cancelled), kickstart_strong (done), klconst_now (done), minimal (diverged), mix_ctrl_s11 (cancelled), mixc_s11 (done), old_jit8 (imported), old_t46 (imported), old_t47 (imported), persist_long2 (done), persist_lr (done), persist_mix (done), persist_wallcorner (done), rank_anchor (done), rank_persist (done), slh_anchor (regressed), slh_anchor_k03 (regressed), slh_free (regressed), slh_free_vw (done), slh_ppo (done), sp_ball (done), space12_call25 (done), space12_call25_s23 (done), space20 (diverged), spc3_s11_4v4 (done), spc3_s11_5v5 (done), spc3_s23_4v4 (done), spc3_s23_5v5 (done), spc3_s7_4v4 (done), spc3_s7_5v5 (done), spc3_s7l_5v5 (done), spc_s11_4v4 (diverged), spc_s11_5v5 (failed), spc_s7_4v4 (regressed), spl16_s31_4v4 (done), spl16_s31_5v5 (done), spl_s31_4v4 (done), spl_s31_5v5 (done), spl_s43_4v4 (done), spl_s43_5v5 (done), start:t48_u100 (imported), start:team46_w256 (imported), start:x_kickstart_persist_u400 (imported), start:x_kickstart_u600 (imported), start:x_rank_start (imported), start:x_wide_kickstart_u600 (imported), strong_opponents (diverged), team:RL Team 4 (imported), team:RL Team 5 (imported), wall (diverged), wide_b256 (done), wide_b256_s11 (done), wide_b256_s23 (done), wide_kickstart (done), wide_persist (done), wide_wallcorner (done)
