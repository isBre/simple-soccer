# Experiment pipeline (design)

Goal: an autonomous loop on one machine where an experiment is a small file, a runner trains and evaluates it, results are
collected in one place that both people and the agent can read, and a web page on the local network shows everything.
How to use it: [training_guide.md](training_guide.md) (people), [AGENTS.md](../AGENTS.md) (agents). The details of every piece:
[lab/README.md](../lab/README.md).

## Constraints that shape the design
- One machine (a fanless MacBook Air M4) trains, evaluates, keeps the ratings and serves the dashboard. One experiment at a time.
- Heat is the limit, not cores: the run uses all cores (`lab/run.sh`; efficiency cores only before 2026-12-06), a thermal guard
  moves it to the efficiency cores under heavy thermal pressure and pauses it while the battery is too warm, few competing threads, and a runner that picks up after a restart (`lab/SETUP.md`).
- Points against the rule bots saturate near 3 and cannot rank good nets, so strength is measured as an Elo rating
  (`elo/`, [ratings.md](ratings.md)).

## Pieces
| Piece | File | What it does |
|---|---|---|
| Safety | `rl/selfplay.py`, `lab/thermal_guard.py` | learning step uses 2 threads; the run pauses while the machine is too warm |
| Estimated Elo | `lab/ladder.py estimate` | during training: pickup matches with rated players until ±`est_ci` (200) |
| Evaluation | `rl/eval_checkpoint.py` (`--mode full|scout|fast`) | behaviour and scouting at the end of a run (paired seeds, matches against the rule teams) |
| Ratings | `elo/`, `local/elo.db` | every run's best checkpoint becomes a player (`lab/players.py`) and is rated in pickups at its size |
| Tracker | `lab/tracker.py`, `exp/` | one record per run and per evaluation, readable by people, the agent and the web page |
| Runner | `lab/exp_runner.py` (started by `lab/run.sh`) | takes the next spec from `local/exp/queue/`, trains, estimates, evaluates, places; resumes after a reboot |
| Dashboard | `lab/dashboard.py` (data), `web/lab_routes.py` (routes), `web/lab/*.js` (pages) | the Lab area of the web app on port 8080 (`web/app.py`) |

## Experiment spec (`local/exp/queue/<NN>_<name>.json`)
```json
{"name": "xga", "start": "best:b256_lr1e4_s23", "updates": 300, "lr": 5e-5, "rewards": {"w_xga": 1.0},
 "args": {"seed": 11}, "control": "b256_lr1e4_s23", "notes": "why"}
```
`rewards` overrides the minimal set, `args` the training defaults (`lab/tracker.py` `MINIMAL`, `DEFAULTS`); a spec with
`stages` is a curriculum (one run per stage). Every field: [training_guide.md](training_guide.md) "Write a spec".

## Measuring a run
- **Estimated Elo** (every `fast_every` updates, default 100 since 2026-12-04 (was 50), and once for the start net; on the performance cores, `est_fg`): the checkpoint plays pickups with
  rated players until its rating is within ±200; only its own rating is fitted. Stored in `local/exp/elo_estimates.jsonl`, not in the
  ratings. A trend inside one run, not a ranking.
- **Full evaluation** (end of a run, on the last checkpoint and the one with the highest estimated Elo): 32 matches against the
  rule teams with fixed seeds, behaviour numbers, heatmaps, scouting. Kept for behaviour and style; its league points do not
  judge runs.
- **The run's player**: the better of the two checkpoints by estimated Elo (or the last with `"keep": "last"`) becomes
  `x_<run>_best`, a named net player, and is placed in this machine's ratings at the run's size. A run is judged by that
  player's Elo (95% interval) and its opponent-adjusted goals scored / conceded (`agf` / `aga`). There is no better / worse verdict.

## Stopping rules (written to the run record)
- `regressed`: two estimated Elos in a row below the start net's by more than 2 standard errors of the difference;
- `diverged`: training points per match vs the rule bots below 70% of their start value (after 60 updates, only when the start is at least 1.0);
- `plateau` (only with `plateau` K in the spec): K estimates in a row without beating the best one by 25, after `min_updates`;
- `cancelled`: `lab.py queue cancel`;
- the update budget is reached (or a plateau): full evaluation, placing, status `done`.

## Tracker layout
```
local/exp/queue/            specs waiting (run in file-name order); local/exp/done/, local/exp/failed/, local/exp/parked/ after
local/exp/runs/<name>/status.json   state, spec, effective settings, progress, stop reason
local/exp/results.jsonl     one line per evaluation; local/exp/results.md the same as a table
local/exp/elo_estimates.jsonl   the estimated Elos during training
local/exp/runner.log, local/exp/audit.jsonl   what the runner did; every queue edit
logs/x_<run>_train.jsonl, _ppo.jsonl, _terms.jsonl, _config.json   training progress, PPO health, reward terms, settings
```
`local/lab.db` (`lab/labdb.py`) indexes all of it (runs, settings, curves, evaluations, estimates, checkpoints) for `lab.py runs
--where / --sort / --group seed` and read-only SQL (`lab.py query`); it is rebuilt from the files with `lab.py db rebuild`.

## Dashboard
`python3 web/app.py` serves the Lab next to the Game on `0.0.0.0:8080`: the running run, runs ranked by Elo, run pages,
ratings, compare, the machine's health (lab/README.md lists every page). It is read-only and has no login: use it on a trusted
network only.

## Agent loop
History, conclusions and the review of every finished experiment: the notebook, [experiment_log.md](experiment_log.md) (index and where we stand) and [notebook/](notebook/findings.md) (decisions, findings, what to revisit, the dated logs). An agent session
reads the finished runs (`lab.py runs`, `lab.py players`), writes a review in the current log, updates [rewards.md](rewards.md) and
queues the next specs. It follows the standing decisions ([notebook/decisions.md](notebook/decisions.md): one reward term at a time, judge by Elo and
goals, ...). Without an agent, a person does the same by hand ([training_guide.md](training_guide.md)).

## Status
Built and running (`lab/run.sh`). The live demo match is played by the runner (`--viewer`) or, when the runner does not, by the web app (`lab/live.py`).
