# Setup: one machine runs everything

One machine trains, runs the experiment queue, serves the dashboard (port 8080) with replays of rated matches, keeps the ratings
(`local/elo.db`) and the experiments (`local/exp`), and commits the code and the notebook (`docs/`). Agents and people add, move and cancel specs on it with
`python3 lab/lab.py queue ...` (AGENTS.md). Running a training yourself, step by step: [docs/training_guide.md](../docs/training_guide.md).

## Once
```
git clone https://github.com/isBre/simple-soccer.git && cd simple-soccer     # needs git-lfs: brew install git-lfs && git lfs install
python3 -m venv .venv && .venv/bin/pip install -e '.[train]'                 # the project as an installed package
python3 setup.py build_ext --inplace                                          # the compiled physics, observations and rule kit (Cython, a C compiler: xcode-select --install); again after a .pyx changes
source .venv/bin/activate                                                    # every new terminal; the commands below assume it
sh .githooks/install.sh                                                      # the tests before a push that changes code
python3 -m elo init                                                          # the ratings database of this machine (docs/ratings.md)
```
## What is not in git
A fresh clone holds the code, the docs, the game's data and the **starter nets** (the nets the committed teams field: `models/`,
`data/models/`, `models/README.md`): the game, its teams and the tests work with nothing else. Everything this machine makes or
records stays here, never pushed (`soccer/paths.py`; decided 2026-12-05):

| Where | What |
|---|---|
| `local/exp/` | the experiments: queue, running, done, parked, failed, `runs/<name>/status.json`, `results.jsonl`, `elo_estimates.jsonl` + `estimate_matches.jsonl`, `audit.jsonl`, `runner.log` |
| `local/lab.db` | the tracking database: runs, settings, curves, evaluations, estimates, checkpoints (`lab/labdb.py`; an index, `lab.py db rebuild` remakes it) |
| `local/elo.db` | the ratings (`docs/ratings.md`) |
| `local/players/nets/`, `local/models/` | the players made from runs and their nets (`lab/players.py`; a model path `local:models/...`) |
| `local/players/numbers.json` | the number on each player's card in the Game (`soccer/game/cardnumbers.py`): given once, never reused, so keep it |
| `local/recordings/`, `local/data.db` | the recorded play (`.npz`) with its index, and the Moments labels (`soccer/game/datadb.py`) |
| `local/my_teams/`, `local/traces/` | the teams built in the game, match traces |
| `logs/`, `out_5v5/` | training logs and checkpoints (pruned when a run is done, see below) |

**Checkpoints** (`out_5v5/ckpt`, `lab/retention.py`; decided 2026-12-05). While a run trains it writes, every 25 updates,
`<tag>_u<N>.json` (the weights the game plays, 0.6 MB), `.pt` (the weights with the critic, to train from, 0.2 MB) and
`.train_state` (the optimizer, 1.5 MB, only to resume), and keeps all of them. When the run is `done` the runner keeps only
`<tag>_best.json` / `_best.pt` (its player, and what `"start": "best:<run>"` trains from), the `u<N>.json` of its last
checkpoint and the `u<N>.json` of the one `_best` was copied from; every other `u<N>` file goes, so an intermediate checkpoint
of a finished run can no longer be played, evaluated or started from (its estimated Elo stays in `lab.py estimates`). A
checkpoint you want to keep: name it in a queued spec before the run ends (every `start`, `teacher`, `opp_models`, ... a spec
under `local/exp` names is never removed), or copy it under another name. A run that diverged, regressed or was cancelled keeps
every checkpoint and only loses its older `.train_state` files. `python3 lab/lab.py ckpt prune` lists what the rule would remove
from the older runs, `--yes` removes it (done once on 2026-12-05: 5.07 GB).

A net player whose model is not here plays no size (listed, never fielded): nothing crashes on a clone without `local/`.
**Back it up**, this machine holds the only copy: `python3 lab/lab.py backup --to "/Volumes/Disk/soccer-backup" --yes` once (the
folder is remembered), then `python3 lab/lab.py backup --yes`. To move to another computer, copy `local/`, `logs/` and `out_5v5/`
over a fresh clone.

## Every time
```
lab/run.sh                     # the runner (all cores, no idle sleep), the health sampler and the thermal guard (.venv/bin/python)
python3 web/app.py             # the dashboard and the game: http://localhost:8080 (#/ = Lab, #/game = Game); restarts itself on new Python code
```
**One home: the main checkout.** The lab's state is plain files next to the code (`local/`, `logs/`, `out_5v5/`), so
a git worktree has copies of its own. Every lab entry point (`lab/run.sh`, `lab/exp_runner.py`, `lab/lab.py`, `lab/health_log.py`,
`lab/thermal_guard.py`, `lab/notify.py`, `web/app.py`, `python3 -m elo`) started in a worktree runs the same command in the main checkout instead, with
its `.venv` (`lab/home.py`; it says so on stderr): whatever folder, session or port, one runner, one ratings database, and every
dashboard shows the latest training. `SOCCER_LAB_HERE=1` runs in the worktree after all (a preview of changed code, on that worktree's
own data). Code changes still go through a worktree branch; the lab runs them once they are merged and the main checkout is pulled.
The main checkout needs the real LFS files (`git lfs checkout`): pointer files hash differently and the nets' ratings would go stale.

Stop the runner with `pkill -f lab/exp_runner.py`. Nothing restarts after a reboot or a sleep: start `lab/run.sh` again and the runner
resumes the running experiment from its last checkpoint. `lab/run.sh` runs the queue once and exits; `lab/exp_runner.py --loop` keeps
waiting for specs and plays Elo ladder rounds while the queue is empty (`touch local/refine_off` stops them and the web app's refining).
The training defaults (`workers_rule 2`, `envs_per_worker 16`, `learn_threads 2`) are small; a spec may set larger values in `args`
(they change speed, not what is learned).

## Telegram
At the end of every run the runner sends a short summary to a Telegram chat (`lab/notify.py`, its own process, never holding up
the runner; a line `Telegram summary sent` / `failed: ...` in `local/exp/runner.log`), and a message when it hits an error on a spec.
Set up once per machine: send `/newbot` to @BotFather in Telegram (it gives the token), send any message to the new bot, open
`https://api.telegram.org/bot<token>/getUpdates` and copy `"chat": {"id": ...}`; then write both into `local/telegram.json`
(git-ignored, keep it `chmod 600`):
`{"token": "123:ABC...", "chat_id": "123456789", "enabled": true}`. Without the file, or with `"enabled": false`, nothing is
sent. `python3 lab/notify.py --test` sends a test message; the runner picks the change up at the next run end (no restart).

## Speed and heat (fanless MacBook Air M4, measured 2026-11-21)
Since 2026-12-06 `lab/run.sh` runs everything on all cores: the battery never went above 31 °C in two weeks of runs on the
efficiency cores, and the thermal guard now watches macOS's thermal pressure as well (below). `LAB_QOS=bg lab/run.sh` is the
earlier setting, everything in macOS background mode (`taskpolicy -b`): efficiency cores only, where the same Python work costs
about 3.6 times less energy than on a performance core (1.0 J vs 3.6 J for one test loop), and the options below lift only the
trainer and the estimates out of it.
- The match core, the rule AI and the observations do less work per step (same numbers bit for bit: a fingerprint of every
  observation, reward and position over 28,000 env steps and 24 full matches is unchanged): env workers about 25% faster, evaluations
  and ladder matches about 15%.
- `selfplay.py --trainer_fg 1` (default): the trainer process leaves background mode once its env workers are started. It only works
  in short bursts (the nets between two env steps, the learning step: 0.1 s instead of 0.6-1.0 s) and the workers no longer wait for
  it. Env workers and evaluations stay in background mode. `--trainer_fg 0` keeps the trainer there too (the coolest setting).
- `est_fg 1` (default since 2026-12-04): the estimated Elo leaves background mode (`lab/ladder.py estimate --fg 1`) and plays on
  the performance cores with its 3 worker processes: one match runs about 5x faster there (8,800 vs 1,660 ticks/s measured,
  2026-12-04), so an estimate takes about 2 minutes instead of 10, warmer for those minutes. Since 2026-12-05 training goes on
  meanwhile (the estimate used to pause it: about 19% of a run's time); the trainer waits only for the last one, before it ends.
  `est_fg 0` keeps it in background mode.
- Engine 3 (2026-12-05): bots skip their decisions during the goal celebration, a net reads its outputs as Python floats and
  multiplies by pre-transposed weights: rule matches, net matches and the training env about 14-18% faster (`tools/bench.py`).
- `lab/thermal_guard.py` (started by `lab/run.sh`, `lab/run.sh MAX RESUME`, defaults 35 and 34 °C of battery temperature) watches
  two signals of the health log. Thermal pressure (macOS's own judgement of the chip's heat): at heavy (2) for 1 minute it moves
  the runner and every process it started to the efficiency cores (background mode, like `taskpolicy -b -p`), back to all cores
  after 1 minute at moderate (1) or below; at trapping (3) it pauses. This "middle setting" (user, 2026-12-06, for running 24/7)
  keeps the chip mostly at moderate; staying on all cores through heavy was about 2x faster again (`--heavy 3`). Measured the
  same evening: training alone 16,000 decisions/s on all cores (also at heavy pressure), 3,700 on the efficiency cores, 2,900
  there with an estimate beside it. For 24/7 running the battery is also capped at 80% (AlDente, set up by the user). The battery temperature (the only sensor readable without admin
  rights; it hardly follows the chip: 2026-12-05 had hours of heavy pressure at 30.7 °C): above MAX it pauses the runner and its
  workers (SIGSTOP), resumes them at RESUME (battery wear). It finds the runner by its PID file (`logs/runner.pid`,
  `lab/procs.py`), never by its command line; every process group the runner starts is recorded in `logs/jobs/` and ended with it.

16 updates of the rank_persist recipe, energy of the trainer and its workers (`proc_pid_rusage`; the whole machine draws about 15 W):

| | time | energy | power |
|---|---|---|---|
| before | 78 s | 44 J | 0.6 W |
| now, `--trainer_fg 0` | 51-60 s | 35-38 J | 0.6-0.7 W |
| now, `--trainer_fg 1` | 34-41 s | 47-50 J | 1.2-1.4 W |

The training is the same (same rewards and entropy at every update; the options change speed, not what is learned). Other jobs on the
efficiency cores (6 of them) slow the run down the most: check `ps -Ao pcpu,nice,command -r | head` before a long run.
