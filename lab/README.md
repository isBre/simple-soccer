# Lab: experiment pipeline and dashboard

Runs the training experiments unattended and shows them on a web page, all on one machine ([SETUP.md](SETUP.md)). It drives the training scripts in
[`rl/`](../rl/README.md), which run on the match core (`soccer/`: `soccer.game.new_match`). No Godot is involved. Agents: start with [AGENTS.md](../AGENTS.md).

| File | What |
|---|---|
| `exp_runner.py` | the runner: queue -> train (estimated Elo every 100 updates, played next to the training) -> full evaluation -> best checkpoint into the Elo ladder |
| `tracker.py` | the shared file formats in `exp/` (results, statuses, specs, defaults `MINIMAL` / `DEFAULTS`) |
| `lab.py` | the agent CLI (read-only views, queue edits); `/api/v1` of the dashboard serves the same |
| `dashboard.py` | the Lab's JSON API (the data; `web/lab_routes.py` serves it in the web app, `web/app.py`, port 8080); the pages are `web/lab/*.js` |
| `live.py` | the dashboard's live demo match (newest checkpoint vs a random or picked opponent, real time) |
| `run.sh`, [`SETUP.md`](SETUP.md) | starts the runner (all cores, no idle sleep), the health sampler and the thermal guard; the setup |
| `health_log.py` | one health line every 10 s (`logs/health.log`: battery temperature, thermal pressure, load, memory) |
| `thermal_guard.py` | pauses the run while the machine is too warm, resumes it when it has cooled down |

## Pipeline

Design and reasoning: [docs/experiment_pipeline.md](../docs/experiment_pipeline.md); for people, step by step: [docs/training_guide.md](../docs/training_guide.md). An experiment is a small JSON file in `local/exp/queue/` (run in file-name order):
`{"name": "xga", "start": "out_5v5/ckpt/t48_u100.pt", "updates": 300, "lr": 5e-5, "rewards": {"w_xga": 2.0}, "notes": "..."}`. `rewards` overrides the minimal reward set
(goals, passing, cooperation, spacing while attacking, kick discipline; every other term 0); `args` may set any other `selfplay.py` option.
`lab/exp_runner.py` (started by `lab/run.sh`; `--loop` keeps waiting for specs) takes the next spec and:
1. estimates the start net's Elo (update 0 of the run; with `fast_rules: 1` also its fixed rule-bot checks, cached per start file);
2. trains with `selfplay.py` (`--fast_every 100`, 50 before 2026-12-04: every 100 updates the checkpoint gets an **estimated Elo** (below), played next to the training since 2026-12-05 (before, training paused for it; at most one at a time, and the trainer waits for the last one before it ends); with `fast_rules: 1` also the older fast check against the rule bots, `eval_checkpoint.py --mode fast`);
3. stops the run early as `diverged` (training points vs the rule bots under 70% of their starting value, after 60 updates) or `regressed` (two estimated Elos in a row below the start net's by more than 2 standard errors of the difference);
4. otherwise runs a **full evaluation** (behaviour, scouting) of the last checkpoint and of the one with the highest estimated Elo, keeps the better of the two by estimated Elo as the run's best checkpoint (`x_<run>_best`) and plays ladder rounds until it is placed. There is no verdict: a run is judged by its Elo and its goals scored / conceded (`lab/ladder.py`).
Every `fast_every` updates (and once for the start net, update 0) the checkpoint gets an **estimated Elo** (this is the whole check; the older fixed matches against the rule bots only with `fast_rules: 1`, and `regressed` = two estimates in a row more than 2 standard errors below the start net's) (`lab/ladder.py estimate`, on while `elo_pairs` > 0): pickups with placed players until its 95% interval is within ±`est_ci` (200; about 360 matches at 5v5), only its own rating and goal strengths fitted. Stored in `local/exp/elo_estimates.jsonl`, not in the ladder.
After a reboot (start `lab/run.sh` again) the runner resumes the running experiment from its last checkpoint. `--viewer` (`lab/run.sh` runs with it) plays the live demo match (`lab/live.py`, below), started again if it closes, so `kill`-ing the match reloads its code.
Every evaluation writes `logs/sp_eval/<name>.txt` (readable text) and `<name>.json` (the same numbers as one record, built by `rl/eval_checkpoint.py` from the `RESULT` lines of `rl/evaluate.py`; `tracker.add_result` stores it as is, and parses the text only for files from before the JSON). Training progress: `logs/<tag>_train.jsonl` (one line per logged update, `tracker.train_rows`; older runs: the progress lines of `logs/<tag>.out`).
Everything is plain files: `local/exp/results.jsonl` (one record per evaluation, kind fast|full, league points / goal difference / head to head / behaviour, each with standard errors), `local/exp/results.md` (table, rewritten after every evaluation),
`local/exp/runs/<name>/status.json`, `local/exp/runner.log`; finished specs move to `local/exp/done/`, broken ones to `local/exp/failed/`. The tracking database `local/lab.db` (`lab/labdb.py`) indexes all of it for filters
and SQL: `lab.py runs --where ... --group seed`, `lab.py query`; `lab.py db rebuild` remakes it from the files.
The web app (`web/app.py`, port 8080, **no login: local network only**) shows the Lab next to the Game (switch in the bar); the Lab (`web/lab/*.js` on the API of `lab/dashboard.py`, read-only, dark by default; its look: [docs/lab_design.md](../docs/lab_design.md)) polls every 10 s:
**Now** (one screen, no scrolling: the running experiment, or when idle the last finished one, with its checkpoint Elo, goals scored and conceded, progress with a tick per Elo check, the curriculum's stages and the queue; its estimated Elo chart; a small Live card; the machine; the top 5 of the ratings with players, teams and checkpoints kept apart; a 24 h timeline and the latest events, all of them on **Events**), **Live** (the match this machine plays: `lab/live.py` streams the Game's own match data, JSON over local UDP 7310, the dashboard relays it as server-sent events and the Game's renderer draws it, so it looks like a match in the Game; the side panel shows both sides' Elo), **Runs** (experiments, imitation trainings, imported runs and the queue in one paginated table ranked by Elo (estimated while a run trains), with goals scored / conceded against the average rated team, what each run changes against its control, cost; filters by state, type, net, changed setting and experiment; runs listed in `local/exp/hidden_runs.json` (failed, empty, leftover) are hidden unless "Show hidden" is ticked; tick two runs to compare how their players play), **Run** pages with tabs (Summary: Elo, estimated Elo, change against the start net, goals scored / conceded, the estimates over updates; Training: PPO health small multiples, reward composition; Evaluation: estimated Elo and goals of every checkpoint, the rated row, the matches of each estimate; Player: how the run's player plays in its pickups, the same rows as the Game's player page: its tags and style, the key stats and every metric as percentile rows against every player of its size, one heatmap of where it plays; Setup: how it was trained, the observation, the actions, every reward term with its meaning and the training settings),
**Ranking** (this machine's ratings of one team size, `elo/` and [docs/ratings.md](../docs/ratings.md): every player, team and training checkpoint, size pills 1v1 to 5v5; the runner plays a round whenever the queue is empty and the web app refines while the machine is idle, `touch local/refine_off` stops both (a finished run is still placed); table with 95% intervals, rating history, latest matches; `python3 lab/lab.py ladder archive --yes` starts the ratings over when you decide, keeping the old database in `local/elo_archive/`), **Dataset** (the user's recorded play from the Game, `local/recordings/`: moves, heatmaps, which situations are covered, a replay of every match; `il/analysis.py`), **Compare** (two players head to head: how they play, per 90 s of their traced pickups, as mirrored bars with team play first: passes, distance to the teammates and to the ball, scrambles; runs are compared with `lab.py compare A B`) and **Machine** (battery temperature, load, memory, thermal pressure on a time axis with reboot markers; an offline banner
appears on every page when the machine stops answering). Run colours are hashed from the run name.
Open `http://localhost:8080`, or `http://<this machine>:8080` from another computer on the network.
Threads: the learning step uses 2 torch threads (`--learn_threads`), and `rl/evaluate.py` pins numpy/OpenBLAS to one thread in every evaluation process (with the venv's OpenBLAS the old net servers spun 28 threads and starved the simulation: evaluations took 3x longer).

## Live demo match (`lab/live.py`)

The web app keeps `lab/live.py --tag <run tag> --start <start net>` running for this machine's current run (the running experiment, else the most
recently updated one); while the runner plays it itself (`--viewer`) the web app steps back: the newest checkpoint of the run
(RL Team 5's squad) plays one 90 s match after another in real time on the match core and streams every frame (30/s, JSON over UDP
127.0.0.1:7310) to the dashboard, which relays it to the browser. The opponent is drawn for every match from all handmade teams,
RL Team 4/5, t48_u100, jit8 and the best checkpoint of every `x_*` run, unless the Live page pins one (`logs/live_opponent.json`).
Puzzle mode (`logs/live_mode.json`): 60 s from a random layout of all players and the ball, over at the first goal. A new pick on the
page ends the shown match at once.
