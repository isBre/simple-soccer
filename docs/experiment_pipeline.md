# Experiment pipeline (design and plan)

Goal: an autonomous loop on one machine where an experiment is a small file, a runner trains and evaluates it, results are
collected in one place that both people and the agent can read, and a web page on the local network shows everything.

## Constraints that shape the design
- One machine (a fanless MacBook Air M4) trains, evaluates, keeps the ratings and serves the dashboard. One experiment at a time.
- Heat is the limit, not cores: the long simulation runs on the efficiency cores (`lab/run.sh`, background QoS), a thermal guard
  pauses the run while the machine is too warm, few competing threads, and a runner that picks up after a restart (`lab/SETUP.md`).
- The old evaluation is too noisy (+-0.2 points), too slow (hours) and has no resolution at the top (see "Evaluation").

## Pieces
| Piece | File | What it does |
|---|---|---|
| Safety | `rl/selfplay.py`, `lab/thermal_guard.py` | learning step uses 2 threads; the run pauses while the machine is too warm |
| Evaluation | `rl/eval_checkpoint.py` (`--mode fast|full`, `--seed`) | paired seeds, ladder of fixed opponents, goal difference with error |
| Tracker | `lab/tracker.py`, `exp/` | one record per run and per evaluation, readable by humans, the agent and the web page |
| Runner | `lab/exp_runner.py` (started by `lab/run.sh`) | takes the next spec from `exp/queue/`, trains, evaluates, decides, repeats; resumes after reboot |
| Dashboard | `lab/dashboard.py` (the API's data), `web/lab_routes.py` (its routes), `web/` (pages, server) | the Lab area of the web app on port 8080, reachable from the local network (`web/app.py`) |
| Agent loop | scheduled wake-ups | the agent reads `exp/results.md`, writes the next spec, leaves a summary |

## Experiment spec (`exp/queue/<NN>_<name>.json`)
```json
{"name": "win_bonus", "start": "out_5v5/team46_start.pt", "updates": 300, "lr": 5e-5,
 "rewards": {"w_win": 3.0, "w_draw": 1.0}, "notes": "does the win/draw bonus help on top of the minimal set?"}
```
`rewards` overrides the minimal set (goals, passing, cooperation, spacing while attacking, kick). Everything else in a spec has a default.

## Evaluation
- **Fast check** (every 50 updates, minutes): 16 short matches, fixed seeds and starting positions, vs 2 rule bots of different strength
  and the previous best checkpoint. Used only to catch collapse and to stop early.
- **Full evaluation** (end of an experiment, or when the fast check improves a lot): same fixed seeds for every checkpoint
  (the league and head-to-head matches already use fixed seeds, so every checkpoint plays the same kickoffs; the net's own sampling is the remaining noise), all 16 rule teams, the ladder, behaviour numbers, sampled and best-move play.
- **Ladder** of fixed opponents: the 16 rule bots, RL Team 4 and 5, and the net the experiment started from (head to head). No Elo rating:
  with so few matches per opponent the head-to-head points and goal difference, with their standard errors, say the same.
- Every evaluation reports points per match AND goal difference per match, each with its standard error, and the smallest
  difference it could detect. The agent treats smaller differences as "no difference".

## Stopping rules (written to the run record)
- training points per match vs the rule bots falls below 70% of its value at the start of the run -> stop, status `diverged`;
- fast check worse than the start checkpoint by more than 2 standard errors twice in a row -> stop, status `regressed`;
- the update budget is reached -> full evaluation, status `done`.

## Tracker layout
```
exp/queue/    specs waiting
exp/runs/<name>/spec.json, status.json, train.jsonl (per-update metrics), evals.jsonl
exp/results.jsonl   one line per evaluation (run, update, kind, pts, se, gd, h2h, elo, behaviour)
exp/results.md      table for the agent and for humans, regenerated after every evaluation
```
An optional mirror to `mlflow-skinny` (no server, writes the standard `mlruns/` folder) is enabled with `--mlflow`; copy the folder
to another machine and run `mlflow ui` there to browse it. The full MLflow server is not needed.

## Dashboard
`python3 web/app.py` serves a self-refreshing page on `0.0.0.0:8080`: current run and queue, a table of finished runs
with verdicts, charts of strength over updates (inline SVG, no internet needed), the machine's health log (Machine page). It is read-only and has no
login: use it on a trusted network only.

## Agent loop
History, conclusions and the review of every finished experiment: [experiment_log.md](experiment_log.md).
Every ~hour the agent reads `exp/results.md`, compares the finished run with its baseline (using the standard errors), then
adds the next spec. The default plan is one reward term at a time on top of the minimal set: win/draw bonus, xG against,
goal-side positioning, compactness, too-far-from-ball, xG for, tackles. If the runner is stopped, the agent notes it and waits.

## Build order
1. safety changes, 2. evaluation (fast/full, seeds, ladder), 3. tracker + runner, 4. dashboard, 5. first queue, 6. docs and tests.

## Status
Built and running (`lab/run.sh`). The live demo match is played by the runner (`--viewer`) or, when the runner does not, by the web app (`lab/live.py`).
