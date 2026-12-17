# Agents: how to run and judge RL experiments here

This repository trains 5v5 soccer nets with PPO and runs experiments unattended, all on one machine (setup: `lab/SETUP.md`). If you
are an AI agent working on the experiments, start here. People: the same applies; the dashboard (the Lab area of the web app) is at
`http://localhost:8080`. The project is an installed package in `.venv/` (`python3 -m venv .venv && .venv/bin/pip install -e '.[train]'`):
run every command below with it active (`source .venv/bin/activate`) or with `.venv/bin/python` in place of `python3`.

## Read first
- `docs/training_guide.md`: the same pipeline step by step for a person (spec fields, templates, troubleshooting); keep it
  current when the runner, the spec format or the defaults change.
- `docs/rewards.md`: every reward term sorted into beneficial / unsure / not good, with the evidence (update it after each review).
- **The notebook**, small files so you read only the one you need (`docs/experiment_log.md` is the index; Lab > Docs, "What we know", the old logs under "Archive"):
  - `docs/experiment_log.md`: **where we stand** (best players and recipes per size, the plateau, how noisy the numbers are); read first.
  - `docs/notebook/decisions.md`: the user's **standing decisions** (do not violate them without asking the user).
  - `docs/notebook/findings.md`: what we know, by topic, each with a status (established / likely / refuted / open).
  - `docs/notebook/revisit.md`: past results whose conditions changed, with the run that tests each; check it before queuing.
  - `docs/notebook/eras.md`: which scale judged runs when; numbers from different eras are not comparable.
  - `docs/notebook/log/04_engine3.md`: the current dated log (entry template at its top; append new entries at its end);
    `log/01`-`03` hold the earlier eras.
- `lab/schema.json`: what every metric means, its unit and direction, the evaluation protocols and the comparison rules.
- **Where the data lives** (`soccer/paths.py`, `lab/SETUP.md` "What is not in git"): git holds code, docs, the game's data and the
  starter nets (`models/README.md`); everything made or recorded on this machine is in `local/` and never pushed: the experiments
  (`local/exp`), the tracking database (`local/lab.db`, `lab/labdb.py`), the ratings (`local/elo.db`), the players made from runs and
  their nets (`local/players/nets`, `local/models`), the recorded play and the Moments labels (`local/recordings`, `local/data.db`,
  `soccer/game/datadb.py`); `logs/` and `out_5v5/` stay where they are. `python3 lab/lab.py backup` copies all of it to a folder.
- Players and teams: a player (`data/players/rules/<archetype>/`, `data/players/nets/`, this machine's `local/players/nets/`) is a brain with a name (a rule-based algorithm + its settings, or a net), the same kind of agent whatever its brain: strength only from its Elo,
  style only from its match statistics (position and tags, `soccer/metrics/style.py`; the position is described, never given), never a hand-written label or the hidden `settings.skill`; it decides alone, talking to teammates only through calls (`ball`, `open`, `run`, `cover`); a team (`data/teams`)
  is a line-up of 5 players (mixed allowed), with no tactic. No keeper role, golden-goal overtime, no shootouts (README "Players and
  teams"). Opus 5.5 High was removed (it planned on a clone of the match; docs/opus_5_5_high.md). The user's own Elo (the Game's
  Ranked page, `elo/ranked.py`, docs/ratings.md "Your Elo") is fitted against the players' ratings held fixed and stored in
  `local/data.db`; it never feeds the players' ratings that judge runs.
- `docs/ratings.md`: **the ratings**: per player its single Elo (from pickup sides drawn near its level) and its squad Elo (a team
  of copies of it against other squads), per team its team Elo (from its own matches): separate
  scales, per size (1v1 to 5v5), in a local database (`local/elo.db`) (`python3 -m elo init` once after cloning, a few hours; the
  web app refines in the background).
- `docs/match_metrics.md`: **how a player plays**: goals, assists, xG / xA, passes, take-ons, saves, interceptions per player,
  computed from a match trace (`soccer/metrics/`, intent-free, separate from the engine's counters that feed the rewards); traces
  from replayed rated matches (`tools/metrics_corpus.py`, `local/traces/`), evidence `docs/match_metrics_data.md`
  (`tools/metrics_explore.py`), validated by the user's labels on the Lab's Moments page (`tools/metrics_tune.py`).
- `docs/lab_design.md`: the Lab's look (tokens, components, page layouts); read it before changing a Lab page.
- `docs/video.md`: the learning video, made by `tools/video/make_video.py` from a storyboard (replayed matches, the user's
  recordings, Elo charts, the user's voiceover per scene in English and Italian); output in `local/video/`.
- `docs/public_view.md`: **what a player may know**. Every agent (rule-based, net, anything new) decides from the same public view
  (`soccer/core/view.py`): anonymous bodies, their recent history, clock, score, kickoff, last touch, the pitch and the physics, plus
  anything it computes from that; never the match engine or another team's inside. A new observation or agent is a function of the
  view; `tests/test_view.py` enforces the rule.
- The game is `soccer/` in three layers (`docs/architecture.md`): `soccer/core/` (rules, physics, the public view; every player is a
  seat and any brain plugs in), `soccer/ai/` (rule-based and net brains) and `soccer/game/` (a match between teams:
  `soccer.game.new_match(make_config(...))`); training (`rl/env.py`), evaluations (`rl/evaluate.py`) and the Lab's replays of
  rated matches (`lab/replays.py`) run on it. The web app (`web/app.py`, port 8080) has two areas: Game (the playable game, back end
  `web/backend/`) and Lab (this pipeline's dashboard). There is no Godot any more; `python3 tests/run_all.py` runs
  the regression tests (`docs/architecture.md` "Tests"; re-record `tests/golden/` with `--update` only for an intended change of behaviour).

## Look (read-only, compact JSON)
```
python3 lab/lab.py status                  # machine + runner + running experiment (progress, ETA, stalled?) + last reboot
python3 lab/lab.py runs                    # every run: what it changed, state, stop reason, latest estimated Elo, cost
python3 lab/lab.py runs --where "w_wall > 0 and lr < 1e-4" --sort elo --group seed   # filter on any setting, mean ± sd over seeds
python3 lab/lab.py query "SELECT run, step, value FROM metrics WHERE key = 'ppo.kl' AND run = 'x'"   # read-only SQL (lab/labdb.py)
python3 lab/lab.py db status | sync | rebuild   # the tracking database local/lab.db (an index of the files, rebuildable)
python3 lab/lab.py data status | sync      # the recordings index and the Moments labels (local/data.db)
python3 lab/lab.py run NAME --tail 20      # one run in detail (evaluations, training / PPO / reward-term tail, config)
python3 lab/lab.py evals --kind full       # evaluation records (filters: --run, --kind, --protocol)
python3 lab/lab.py best                    # checkpoints ranked by the lower 95% bound of league points (one protocol)
python3 lab/lab.py compare A B             # paired difference A - B with se, z, p, MDE and a verdict (same protocol only)
python3 lab/lab.py ablation                # each finished run vs its reference, Holm-corrected over the batch
python3 lab/lab.py events --since 2026-11-16T20:00   # what happened (starts, resumes, stops, evaluations, reboots)
python3 lab/lab.py ranking [--size 5]      # this machine's ratings of one size (elo/, docs/ratings.md): players and teams, Elo ± 95%, agf / aga
python3 lab/lab.py players                 # every run is a player: who is whose, with its 5v5 Elo (players sync [--yes]: the backfill)
python3 -m elo status                      # matches and entries per size, what is still unplaced and the time it needs (python3 -m elo init after cloning)
python3 lab/lab.py estimates --run NAME    # estimated Elo, GF, GA of a run's checkpoints during training (u0 = the start net)
python3 lab/lab.py metrics --run NAME      # how its player plays: goals, xG, passes, take-ons, saves ... per 90 s, percentiles, grade (--size 5: every player)
```
Style / tactics: every full evaluation (and `python3 rl/eval_checkpoint.py --model M --out F --mode scout`, ~2 min) stores a `scout`
summary: possession, field tilt, PPDA, pressing distances, how often the goal is guarded or empty, shape by depth rank in and out of
possession, who plays where (role shares per slot), shots for / against with xG, passes, recoveries. `evals` rows carry the scalar part as
`style`; RL Team 4 and 5 are recorded as reference runs `team:RL Team 4` / `team:RL Team 5`.
The dashboard serves the same data at `GET /api/v1/<command>` (e.g. `/api/v1/compare?a=minimal&b=start:t48_u100&kind=full`).
Every response is `{"schema_version", "generated_at", "data"}`; errors are `{"error", "hint"}` with exit code 1 / HTTP 404 (400 for bad parameters).

## Act (local files only; every write is logged in local/exp/audit.jsonl)
```
python3 lab/lab.py queue list
python3 lab/lab.py queue validate spec.json       # checks name, start checkpoint, option names
python3 lab/lab.py queue add spec.json [--position 1]
python3 lab/lab.py queue move NAME --position 1
python3 lab/lab.py queue cancel NAME              # running: stops within 30 s ('cancelled'); queued: moved to local/exp/parked/
python3 lab/lab.py ladder archive [--label L] [--yes]   # ONLY when the user asks: starts the Elo ranking over
python3 lab/lab.py ckpt prune [--run NAME] [--yes]       # checkpoints finished runs no longer need (lab/retention.py); the runner does it per run
python3 lab/lab.py backup [--to DIR] [--yes]             # copies local/, logs/ and the kept checkpoints to DIR (lab/backup.py)
```
`ladder archive` moves this machine's ratings database (`local/elo.db`) to `local/elo_archive/<date>[_<label>].db` (kept, no longer
counted); without `--yes` it only shows what would move. The user decides when the ratings are reset; never do it on your own.
A spec: `{"name": "xga", "start": "out_5v5/ckpt/t48_u100.pt", "updates": 300, "lr": 5e-5, "rewards": {"w_xga": 2.0},
"args": {"seed": 11}, "control": "minimal", "notes": "why"}`. `rewards` override the minimal set and `args` the training defaults
(`lab/tracker.py`: MINIMAL, DEFAULTS); any `rl/selfplay.py` option is allowed. Names are unique forever (a used name is refused).
`control` = the run this one is compared with (the dashboard's Experiment filter); without it, the start net.
**Inputs and outputs per run** (`docs/training_guide.md` "Observation blocks and action heads"): `"obs"` = a preset (team,
rank, slots) or blocks joined by `+` (`me+ball+goals+mates+opps+flags+clock+score`; without `mates` / `opps` it plays every size),
`"act"` = `dirs9+kick`, `stick+kick` (2-D stick, may walk slower), `+call` optional; training situations are `args`: `puzzle`,
`replay`, `league` N, `critic` full, `pickup` P (the net alone on one seat among random placed players near its own Elo, as in
the ratings' pickups; level from its estimates). A start net must have the run's heads; `rl/distill.py` copies a net into other inputs / heads.
**Curricula** (phase D, rl/README.md "Every team size, with calls"): a spec with `"stages": [{"size": 1, "opp": "none"}, {"size": 1},
..., {"size": 5}]` is queued as one run per stage (`<name>_1v0`, `<name>_1v1`, ...), each from the previous stage's best checkpoint
(`"start": "best:<run>"`; the first `"scratch"`), on the `slots` observation; `"plateau": K` stops a stage after K estimated Elos
without progress (after `min_updates`); `"keep": "last"` makes a stage below 5v5 keep its last checkpoint as its best (default: the
highest estimated Elo). A stage is rated and estimated at its own size.
The runner (`lab/exp_runner.py`, started by `lab/run.sh`) trains the queue one spec at a time; every 100 updates (50 before 2026-12-04) the checkpoint gets an **estimated Elo**, played on the performance cores (`est_fg`) next to the training (since 2026-12-05; before, training paused for it)
(pickups with placed players until ±`est_ci` 200, on while `elo_pairs` > 0; the older rule-bot fast check only with `fast_rules: 1`); it stops early on
divergence / regression (two estimates in a row clearly below the start net's) / cancel, then
runs full evaluations (last checkpoint and the one with the highest estimated Elo: behaviour, scouting), keeps the better of the two by
estimated Elo as `x_<run>_best`, makes it the run's player (`lab/players.py`: a net player with a name in `local/players/nets`, model copied to `local/models/`), prunes the checkpoints
it no longer needs (`lab/retention.py`: keeps `_best`, the last and the best's `u<N>.json`, every pinned start / teacher; every
other checkpoint and every `.train_state` goes, so an intermediate checkpoint of a finished run cannot be started from) and
places it at the run's size (`elo/`). There is no better / worse verdict.

## Judge correctly
1. **A run is judged by its player's squad Elo and player Elo, with their goals** (decided 2026-12-12, `docs/notebook/decisions.md`;
   before, the player Elo in random pickups alone): every finished run's best checkpoint is a net player (`lab/players.py`,
   `lab.py players`) with three ratings at the run's size (`elo/`, `docs/ratings.md`): its **player Elo** (pickups with players
   drawn near its level, random sides), its **squad Elo** (`squad_elo`: a team of N copies of it, `squad:<id>`, from matches
   against other players' squads only, never curated teams) and its grade (point 6, describes only). The Lab calls the
   player Elo the **single Elo**.
   Read the squad Elo first (it is what self-play trains: copies playing together) and the player Elo next to it (it still plays
   well with others of its level), each with its opponent-adjusted goals (`agf` / `aga`, `squad_agf` / `squad_aga`). Points
   against the rule bots saturate near 3 and cannot rank good nets; there is no better / worse verdict. A new player is placed
   after the run (pickups with it in every match until ±200, then its squad: 30 team games at every size it plays) and keeps
   settling as more rounds are played: read it again later before concluding.
2. **Single (player) Elo, squad Elo and team Elo are separate scales**: a player's from pickups only, a squad's from squad
   matches only, a team's from its own team matches only (never the average of its players); never compare one with another.
   Each is pinned (the average rule-based player, the average squad of a rule-based player, the average all-rule team, of a
   size is 1500) and the intervals are relative to it. Two ratings differ when their 95% intervals do not overlap. Raw goals per match are not comparable between entries:
   strong entries meet strong opponents. Player Elo before 2026-12-12 came from random pickups: another scale (`eras.md`).
3. Ratings are **per machine**: the database is local (`local/elo.db`, never pushed; a fresh clone starts empty). Compare runs
   rated in this database; a number from another database is close but not the same. Results stop counting when a player's brain they depend on changes (`elo/roster.py brain_sha`: kind, algorithm, settings with skill, a net's model; not its name or description) or `elo.ENGINE`
   moves on (bumped with every intended behaviour change, together with the golden tests).
4. The estimated Elo during training (`estimates`: pickups with placed players until ±200, `est_ci`; ~360 matches at 5v5) shows
   the trend of one run (is it improving, did it break?), not a ranking. Estimates before 2026-11-29 were five copies against the
   ratings of that time, before 2026-11-27 against the old team ladder: other scales.
5. The full evaluation (`full/g1/d90`, matches against the rule teams) is kept for behaviour and scouting. Its league points (and
   the older `fast/g2/d60` checks) are not used to judge runs; if you compare them, only within one protocol and paired (`compare`, `ablation`).
6. The **play profile** (`lab.py metrics`, the player's page in the Game, All stats, which its run page links to: match metrics per 90 s of the player's traced pickups,
   `docs/match_metrics.md` "Per player") describes how a player plays; it does not rank runs. Read it to explain an Elo change
   ("it stopped shooting", "it passes twice as often"), not instead of it. The **grade** (`grade`, `grade_lo`, `grade_hi`,
   `grade_n` in `runs` / `players` / `ranking` / `metrics`, a column on the Ranking page, a KPI on the run page;
   `docs/match_metrics.md` "Grade") is how well it plays on average, as in soccer: 3 to 10, 6.0 to start each match, good actions
   add, mistakes subtract. It is measured mostly among players near its own level and not corrected for it, so it does not say who
   is stronger; **the Elo still judges** (a standing decision): never rank or stop a run on its grade.
7. Training points (`train_pts_vs_rules`) are a trend signal from sampled play with random starts, not an evaluation.

## Health
- `lab.py status` shows `stalled` (no training output for 15 min outside an evaluation) and `last_reboot` (last health sample before it; the last 72 h).
- `logs/health.log`: one line every 10 s (ISO time, boot id, battery temperature, thermal pressure, load, memory; `lab/health_log.py`).
  The boot id may move by a second during one boot: compare two with `lab/boot.py same_boot`, never `==`.
- Processes, not services: `lab/run.sh` starts the runner (`logs/runner.out`), the health sampler and the thermal guard
  (`lab/thermal_guard.py`: moves the run to the efficiency cores under heavy thermal pressure, pauses it while the battery is above 35 °C); `python3 web/app.py` serves the dashboard on port 8080 and keeps itself current: a new commit in the main checkout that
  changes Python code restarts it (once no Game match is connected, the one behind the main menu aside; its ratings caches are kept across the restart in
  `local/cache/web_warm.pkl`, `elo/stale.py`); pages, scripts and docs are read from disk and need nothing.
  After a reboot or sleep nothing restarts by itself: run `lab/run.sh` again and the runner resumes the running experiment.
- **The lab lives in the main checkout** (lab/SETUP.md "One home"): its runs, checkpoints, logs and ratings are files there (`local/`, `logs/`, `out_5v5/`). Started in a
  git worktree, every lab command above runs in the main checkout instead (`lab/home.py`, a note on stderr), so the commands here give
  the same answers from any session; `SOCCER_LAB_HERE=1` only for a preview of changed code on the worktree's own data.

## Commit
Code and docs are versioned (the notebook `docs/experiment_log.md` and `docs/notebook/`, `docs/rewards.md`, `lab/schema.json`); results, specs, run
players, weights and recordings are not (decided 2026-12-05: they stay in `local/`, see "Where the data lives"). Commit with the
repository owner's identity (the one of the existing commits) and a `Co-Authored-By` line, then `git push`. The test hook
(`.githooks/`, `docs/architecture.md` "Tests") runs the tests before a push that changes code; pushes of docs only are not held up.
A committed team (`data/teams`) may field only committed players whose nets are committed (`python3 tools/migrate_local.py --check`).

## Replays of rated matches
The Lab's Replays page (`#/replays`) and the match card on Now show rated matches of this machine, played again from their seed (`lab/replays.py`, `GET /api/replays`, `GET /api/replays/match`): a player's
squad matches and pickups, only those whose players' files are unchanged and that end with the stored score again, with every player's grade action by action (`soccer/metrics/timeline.py`) and who the players are. Read-only; nothing runs in the background. It replaced the Live demo match
(an unrated match of the newest checkpoint against a random opponent, and its puzzle mode; `lab/live.py`) on 2026-12-15. Agents do not need it.
