# Starter nets (Git LFS: the `.pt` and the `.json` files)

The nets the committed teams (`data/teams`) field, so a fresh clone plays every team: the reference nets (`jit8_best`, `t48_best`),
the imitation nets (`human_bc`, `il_*`), the distilled start (`team46_long`) and the run players of the newer teams (`x_*_best`); `data/models/`
holds the RL Team nets. Needs `git lfs install` once, then a normal clone pulls them.

The nets of the players made from Lab runs are not here: they stay on the machine that trained them (`local/models/`, players in
`local/players/nets/`; `lab/SETUP.md` "What is not in git"). A committed team may field only nets that are committed here
(`python3 tools/migrate_local.py --check`); `python3 tools/promote_player.py <id>` copies a player and its net from `local/` to here.
