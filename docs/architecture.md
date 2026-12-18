# Architecture

How the code is laid out and how its parts work together. The [README](../README.md) is the overview; this page is for working
on the code. Agents running experiments: start with [AGENTS.md](../AGENTS.md).

## Layers

Each layer uses only the ones below it (`tests/test_core.py` and `tests/test_view.py` check the boundaries):

```
web/      the web app: one server (app.py) for the Game and the Lab
lab/      experiments: queue, runner, the Lab's data, replays, agent CLI (lab.py)
rl/       training and evaluation of the nets (PPO, environment, league / head-to-head / scouting)
il/       imitation learning from your recorded play (local/recordings/)
elo/      the ratings: per-size Elo for players and teams, local database (python3 -m elo)
soccer/   the game in three layers:
  game/   a match between two teams: config, who sits in each seat, the people at the controls, data, tournaments, recorder
  ai/     the brains: rule-based archetypes (rules/), net players and their observations (nets/), a person (person.py)
  core/   the game itself and nothing that plays it: rules, physics, the public view, the Act a brain answers
data/     pitches, players, teams, kickoff spots per size, shipped nets (JSON)
tools/    benchmarks, team profiles, data generation, README captures
tests/    regression tests against tests/golden/
local/    this machine only, git-ignored: the ratings database, the teams you built
```

## Files

- `soccer/core/` (no UI, no numpy, imports nothing outside itself): `match.py` (the simulation, 60 ticks/s; every player is a
  seat and any brain plugs in: `decide(view, me) -> Act`), `physics.py`, `view.py` (the public view every player decides from),
  `public.py` (the constants a player may know), `act.py`, `stats.py`, `rating.py` (shot xG, pass value), `rng.py` (a PCG32
  generator, bit for bit the one the game was first written with, so seeds stay valid), `vec.py`, `pitch.py`.
- `soccer/ai/` (the brains, importing from the core only `public`, `act`, `vec`): `rules/` (the ten archetypes and the four roles on `base.py`,
  `kit.py` and `skill.py`), `nets/` (`net.py` net players, `obs.py` their observations), `person.py`, `registry.py` (which brain
  plays each kind of player).
- `soccer/game/`: `setup.py` (`MatchConfig`, `make_config`), `seating.py`, `humans.py` (the people at the controls, TEAM-mode
  switching), `play.py` (`new_match` / `new_game`), `data.py` + `players.py` + `teams.py` (the JSON under `data/`),
  `tournament.py` (fixtures, standings, statistics; one leg or two), `career.py` (Become a Legend: divisions, seasons, ratings,
  transfers; its league core is shared), `coach.py` (Become a Coach: unique squads, performance prices, the transfer market, money,
  the board), `climb.py` (The Climb: a run of two to five friends, its opponents, lives and rewards), `recorder.py` (your play as a dataset), `cardnumbers.py` (the permanent number on each player's card).
- `soccer/metrics/` (numpy; imports the core's `public` and `rating` only): the match metrics, what each player did in a match
  from a trace of it (positions and touches): `trace.py`, `reach.py`, `analyze.py`, `defs.py` ([match_metrics.md](match_metrics.md)).
- `web/`: `app.py` (the server, standard library only: static files, `/api/game/...`, `/ws/match` and the Lab's API),
  `lab_routes.py` (the Lab's routes and the helpers beside the server), `backend/` (the Game: `api.py` catalog and match setup ->
  `MatchConfig`, whole matches simulated on all cores; `session.py` a live match over a WebSocket; `routes.py` the HTTP API),
  `ws.py` (a minimal WebSocket), `index.html` (the shell with the Game / Lab switch), `game.js` + `game/*.js` + `game.css` +
  `draw.js` (the Game, ES modules: `game/core.js` state and helpers, one module per screen, `game/render.js` the match on the
  canvas, `game/looks.js` each match's field tone, mowing and ball, `game/options.js` the Options page and the pause card's
  options and controls, kept in `prefs.gfx`; logos and kits in `draw.js`), `lab/*.js` + `style.css` (the Lab: plain scripts loaded in order, one per page,
  `lab/core.js` helpers and charts, `lab/app.js` routing and start-up), `sound.js` / `music.js` (synthesised, no audio files), `nav.js` (the trail of visited pages: where back leads).
- `lab/` ([lab/README.md](../lab/README.md)): `exp_runner.py`, `tracker.py`, `lab.py`, `dashboard.py` (the data of the Lab's
  API), `ladder.py` (the Lab's view of the ratings), `replays.py` (rated matches played again), `run.sh`, `health_log.py`, `thermal_guard.py`. Results and specs
  live in `exp/`, checkpoints in `out_5v5/`, logs in `logs/`.
- `rl/` ([rl/README.md](../rl/README.md)): `env.py`, `client.py`, `agent.py`, `selfplay.py`, `distill.py`, `evaluate.py`,
  `eval_checkpoint.py`, `export_team.py`, `selfplay_args.py` (the training options, without torch).
- `tools/`: `bench.py` (core speed), `team_profiles.py` (how every team plays, for the team-select screen), `team_bench.py` (one
  team against the leagues and nets), `generate_data.py` (regenerates the pitches), `capture/` (the README's screenshots and GIFs).

## How the browser plays a match (`web/backend/session.py`)

The page opens a WebSocket (`/ws/match`) and sends the match setup (teams, pitch, size, length, seed, control, or the people of a
local multiplayer match). The server builds the match on the core and plays it in real time: 60 ticks a second, each one sent to
the page (positions, score, clock, goal and kickoff state, goal events, the calls); the page sends the keys back when they change.
At every kickoff the match is held for 130 ticks while the camera zooms in. After the final whistle the server sends the result,
which the report shows. Tournament rounds are simulated in one request (`/api/game/tournament`, all cores). A finished puzzle round is
stored by the server, also with Record off (`local/data.db` table `puzzles`, `soccer/game/datadb.py`); `/api/game/puzzle` is the history.

- **Local multiplayer**: `soccer/game/humans.py` `Human` (one per person: side, mode, slot, controlled player, keys) and
  `check_humans` (the rules: two or more people on a side play one player each, never the same one); the setup's `"humans"` list
  (`web/backend/api.py`), `"h"` on the inputs (`web/backend/session.py`), `web/game/seats.js` (the device chips on the quick match), `web/game/pad.js` /
  `match.js` (one input per device); in the menus a controller moves one highlight by what is where on the screen (`web/game/focus.js`;
  `data-pad` marks a picker that keeps its arrows, `G.padOwn` a page that takes them all, `G.padHints` what the top bar says). Tournaments, Become a Legend and the Puzzle are one person;
  The Climb is two to five on one side (`"guests"` in the setup: each is in the line-up under their own name; `"head_start"`: the score it starts
  with, `MatchConfig.head_start`), its run kept by the server (`/api/game/climb`, `local/data.db` tables `climbs` and `friends`);
  its pages set `G.padPage` (`web/game/phone.js`), so phones can choose on them too.
  Become a Coach only watches (`web/game/coach.js`; what it shares with `legend.js` is in `web/game/season.js`).
- **Team control** (`MatchConfig.control` = `soccer/game/humans.py` `TEAM`): Q switches to the teammate nearest the ball, again within 1 s to the next
  nearest; `auto_switch` does it automatically (`soccer/game/humans.py` `People.set_controlled` / `switch_controlled`; every change
  of player goes through `Match.switch`: a kick held through it needs a fresh press, the kickoff taker is handed over).
- **Recording your play** (`soccer/game/recorder.py`): with `"record": true` in the setup, every 2 ticks while you control a player
  in play, one row: the 46-number observation of your player (the nets' input), the raw positions and speeds of everyone and the
  ball, your direction as one of the nets' 9 moves (in your player's own frame) and your kick; from version 3 also every touch of
  every player at every tick (for the match metrics). One compressed `.npz` per match in
  `local/recordings/` (Git LFS, about 1 MB per 90 s), written at the final whistle, or when you quit after at least 10 s.
  `python3 il/human_data.py [--check]` lists the files (and rebuilds every observation from the raw state). Plan:
  [imitation_plan.md](imitation_plan.md).
- **Nets in a match**: `MatchConfig.nets[team]` (`{"model": path}` or `{"dict": model}`, loaded in the match's own process); a
  team whose every slot is the same net player (`Team.net_model`) plays as that net.

## Match rules worth knowing

- A goal counts once the whole ball is over the goal line (centre beyond `half_w + ball.radius`).
- After a goal the scorer's AI teammates run to the scorer and huddle (a person's player is never steered); the pause lasts
  2.5-4.3 s depending on how far they have to run (`soccer/core/match.py` `goal_pause`). The page adds rings and confetti.
- At kickoff the kicking team may use the whole centre circle, including the part in the opponents' half, so the ball can be
  played backwards. The other team stays out of the circle and in its own half. The taker, direction and short delay are random
  (seeded by the match seed).
- A knockout draw goes to golden-goal overtime (no penalties). A simulated match (`Match.run_to_end`, tournament rounds) still
  level after 30 minutes of overtime is decided by lot (result `"by_lot": true`), never left a draw.
- Goal frames are drawn in the kit colour that contrasts most with the pitch (brightened if still too close, with a dark
  outline), so a green team on a green pitch stays readable.
- Not modelled, by design: fatigue, fouls, offside, substitutions.

## Rule-based players: what they share

- **Skill** (`soccer/ai/rules/skill.py`, 0-100, the player file's `settings.skill`): perception delay, aim errors for shots and
  passes, positioning noise, decision speed, how clean a pass lane must look and how well it picks a shot. A hidden setting of the
  brain: never shown, never used as strength (a player's strength is its Elo, its style what its statistics say,
  `soccer/metrics/style.py`). The algorithm's other settings (`data/players`, its `SETTINGS`) tune its own algorithm (a poacher's
  greed, a winger's width, a presser's intensity, ...).
- **The base** (`soccer/ai/rules/base.py`): reads the situation from the view (`Sit`: possession, its own time to the ball and its
  teammates' estimated times, their calls), takes the kickoff, decides whose ball it is (the quickest plays it, unless a teammate
  about as quick already calls `ball`; a person's player is left alone and given room, `kit.avoid`), steps in to guard the goal
  when it is the deepest and nobody calls `cover`, and strikes the ball (pick a kind and an aim, then line up and kick).
- **The toolkit** (`soccer/ai/rules/kit.py`): the ball physics is public and fixed (a kick adds exactly 5 px/tick to the ball's
  velocity, damping 0.99/tick), so players predict the ball (`intercept`: the earliest point of its path they can reach), correct
  a kick for the ball's motion (`kick_dir`), read shot and pass lanes (`shot_target`, `lane_clearance`, `pass_margin`), pick an
  open heading to carry the ball (`open_heading`) and guard a goal (`guard`: run onto a shot's path, come out to narrow the angle).

## Player statistics

There are no player grades: a player's strength is its Elo ([ratings.md](ratings.md)). The match counts goals, assists, shots
(and xG, `soccer/core/rating.py` `shot_xg`), passes (and their value, `pass_value`, which also feeds the RL rewards), tackles,
interceptions, recoveries, dribbles and blocked shots per player (`soccer/core/stats.py`). These counters use the bots' kick intent
and feed the RL rewards; the **match metrics** (`soccer/metrics/`, [match_metrics.md](match_metrics.md)) are the tunable,
intent-free definitions computed from a trace of the match, validated against the user's labels (the Lab's Moments page).

## The RL teams

| Team | Model | What it is |
|---|---|---|
| RL Team | `data/models/rl_5v5_arena.json` | the first net trained with PPO; five copies of the net player Elias Berg. 61 W, 3 D, 0 L against the 16 rule teams (`docs/history/results_league_final.txt`) |
| RL Team 2 | `rl_5v5_arena_v2.json` | extra self-play / league training with human-likeness rewards (pass quality, spacing, kick discipline) |
| RL Team 3 | `rl_5v5_arena_v3.json` | the self-play snapshot at update 500: kick discipline and spacing close to the rule bots (`docs/history/results_selfplay.txt`) |
| RL Team 4 | `rl_5v5_arena_v4.json` | a cooperation fine-tune of RL Team 3 (pass credit, key-pass / expected-assist and "stand open" rewards): about 3x its key passes |
| RL Team 5 | `rl_5v5_arena_v5.json` | cooperation with anti-farming rewards and 60% random starting layouts; its goal guard stays closer to home |

These nets (46 / 54 inputs, no calls) play only 5v5 and were trained on the arena pitch. The next generation trains from scratch
through every team size with calls ([rl/README.md](../rl/README.md), "Every team size, with calls").

## Tests

```bash
python3 tests/run_all.py            # everything, a few minutes, with the venv active; it tests this checkout's code (also in a worktree)
sh .githooks/install.sh             # once per computer: runs the tests before every push that changes code
```

With the hook installed, a push whose commits change code runs the tests first and is stopped if one fails (`git push
--no-verify` skips it once); pushes of results, notes or docs only (`exp/`, `docs/`, `*.md`) are not held up.

Each test plays fixed, seeded cases with the current code and compares them with the reference results in `tests/golden/`. A
FAIL means the code now behaves differently. If that is intended (a physics, AI, reward or report change), re-record with
`--update` (one test or `run_all.py --update`), bump `elo.ENGINE`, and commit the new files together with the change. Matches are
chaotic, so on another machine (other CPU / maths library) a float difference in the last bit can grow into a FAIL; the files say
where they were recorded.

- `test_rng.py`: the random generator's outputs for 6 seeds (every seed, kickoff and random start comes from it).
- `test_vec.py`, `test_core.py`, `test_data.py`: the vector helpers, the core's import boundaries, the data files.
- `test_match.py`: the matches of `tests/scenarios.json` (all sizes, every pitch plus one with extra walls, net teams, mixed
  line-ups, a net that does not fit the size, a scripted person in single and team control, golden-goal overtime, score limit):
  score, ball position and speed every second (a FAIL names the first second that differs) and the complete result.
- `test_view.py`: fair information ([public_view.md](public_view.md)): the decision modules import only the engine's public
  constants, nothing a team's agents hold leads to the match or the other team, opponents are anonymous and empty inside.
- `test_players.py`: each archetype plays as it says (the sweeper is the deepest, the winger the widest, ...), each role (keeper,
  defender, midfielder, forward) comes out at its own position.
- `test_env.py`: the training environments of `tests/env_scenarios.json` (every reward term, random layouts, curricula,
  self-play with a net, external opponents) with seeded random actions.
- `test_lab.py`: the Lab's Setup tab tells the truth about observations, reward terms and options; every run is a player
  (`lab/players.py`: names, the model copy, promoting again, the dry run).
- `test_evaluate.py`: the league, head-to-head and behaviour / scouting reports of `rl/evaluate.py`, line for line (the Lab parses
  these lines), and `rl/teams_info.json` against `data/teams`.
- `test_elo.py`: the ratings on made-up results from known strengths: player Elo recovered from random pickup sides, team Elo
  from team matches (untouched by pickups), intervals, the pinned scale, stale results, the goals model (players and teams), the
  pickup estimate, two writers at once, the pickup draw and team placement.
- `test_tournament.py`: tournaments of every format with made-up results: teams, fixtures, match seeds, standings, statistics;
  home and away (aggregate, away goals, replay) and random teams.
- `test_career.py`: Become a Legend: the divisions, a season's fixtures, match ratings, promotion and relegation, offers.
- `test_climb.py`: The Climb: the same seed gives the same choices, the levels, bosses, lives, points, every reward, awards and
  totals, and a run without any ratings.
- `test_coach.py`: Become a Coach: unique squads and free agents, divisions by pool size, prices from performances only (never
  Elo), bids, part-exchange, a seller replacing a player, squad limits, money, promotion and relegation, the board's sacking.
- `test_builder.py`: teams built in the game: saved with every crest and kit choice (each has a drawing in `web/draw.js`), edited, refused,
  deleted; a net's input size is read once while its file is unchanged (what makes a save fast).
- `test_cardnumbers.py`: the number on a player's card (`soccer/game/cardnumbers.py`): creation order, unchanged on later reads, a
  new player gets the next one, a deleted player's is not reused, two first reads at once agree.
- `test_local_store.py`: this machine's data outside git (`soccer/paths.py`): the tracking database (`lab/labdb.py`: incremental
  sync, `--where`, seed groups, a rewritten file, rebuild), the estimates split from their matches, which checkpoints a finished
  run keeps (`lab/retention.py`), the recordings index and the Moments labels (`soccer/game/datadb.py`). `test_data.py` also loads
  players from `local/players/nets` and leaves a net whose model is missing out of every size.
- `test_web.py`: the web app serves its pages and APIs (the Lab on a temporary `local/` with one fixture run), a match played live over the WebSocket ends exactly like the same setup
  simulated in one go, the keys move the player, a recorded match saves the right file, a stored rated match is replayed to its score (the Lab's Replays page), a tournament (also of random teams) and a career can be created and played.

## Speed

`python3 tools/bench.py` (MacBook Air M4): rule-vs-rule 5v5 about 10,600 ticks/s (177x real time), the training environment
about 5,700 steps/s per process (an idle machine, before engine 3; under load the numbers drop by half or more, so compare two
versions interleaved on the same machine, not against these).

**Compiled twins** (2026-12-12): Cython versions of the hot Python, the same numbers bit for bit, built by `pip install -e .`
or `python3 setup.py build_ext --inplace` (needs Cython and a C compiler; without them the Python runs, identical play,
slower); `SOCCER_PURE=1` forces the Python, `COMPILED` in each module says which runs:
- `soccer/core/_physics.pyx`: `physics.py`'s `resolve`, `prepare_walls`, `integrate`, `damp` (the contacts and the movement).
- `soccer/ai/nets/_obs.pyx`: every observation of `obs.py` (team46, rank56, ego, slots76, blocks, `features_many`, `ranks`)
  from a `Frame`: the view's bodies copied once per state into C arrays (kept in `view._frame` until the next refresh).
- `soccer/ai/nets/_netact.pyx`: `NetBot.act` for the 9-direction heads (with the call head); a stick net runs the Python.
- `soccer/ai/rules/_kit.pyx`: the rule kit's hot functions (`quick_path`, `reach_times` / `reach_ticks` / `reaches`,
  `intercept`, `guard`, `strike`, `kick_dir`, `arrive` / `chase` / `rush`, `avoid`, `on_pitch`, `nearest`, `lane_clearance`,
  `pass_margin`, `shot_target`, `open_heading`, `ball_time`) and `Sit.__init__` (base.py; the Python stays as `Sit._init_py`).
  The archetypes, `RuleAgent.decide` and the rest of base.py stay Python.

Measured side by side under load (pure and compiled at once, all four modules): rule 5v5 matches 2.6-3.4x ticks/s (the
bench's matches together 2.5x), net-vs-net 5v5 matches (blocks, slots + calls, team46 / rank56, stick) 1.8-2.4x, the
training environment against rule teams 2.4x steps/s. Play is bit-identical
(`tools/bench.py --check`, the goldens, the fingerprints of net-vs-net matches in every layout, and `tests/test_compiled.py`:
20,000 random physics states, 8,800 observations x 10 layouts with random calls, ghosts and `present` sets, 72,000 actions
with their random draws, 11,000 bodies x 20 kit functions and Sit on random balls and humans, all compared as bytes). Every complex operation is written out as CPython 3.13 does it (a float
operand becomes complex(x, 0.0); `_Py_c_prod`, `_Py_c_quot`, `abs` is `hypot`, `x ** 2` is `pow(x, 2.0)`), `sum()` of floats
is CPython's Neumaier sum, and FMA contraction is off (`-ffp-contract=off`) so each Python-level `a * b + c` rounds twice.
Three traps the tests caught, handled in `setup.py`: Cython's default C99 `double complex` builds `x + y * I`, which turns
a real part of -0.0 into +0.0 when reading or making a Python complex (`CYTHON_CCOMPLEX=0` keeps the parts as they are);
clang rewrites `pow(x, 2.0)` as `x * x`, while Python's `x ** 2` calls libm's `pow`, now and then one unit in the last
place off (`-fno-builtin-pow` and the other libm functions); and `cmath.rect` (`vec.from_angle`) is not `cos` / `sin`, so
the compiled kit calls `cmath.rect` and `cmath.phase` themselves.
Left as it is: numpy's forward pass of the nets (float32 sums in BLAS order), now ~30% of a net match. Careful for the next module: CPython's own complex product is built with contraction on
(on this machine `(a * b).real` is `fma(a.real, b.real, -(a.imag * b.imag))`), which makes no difference when one operand is a
float but does for complex × complex (rotations): a compiled twin must call `fma` there. After a pull that changes a `.pyx`,
rebuild (`python3 setup.py build_ext --inplace`), else the old compiled module runs.

What is left (profile of a compiled rule match): `Match.step`'s own bookkeeping ~16%, `RuleAgent.decide` and the archetypes'
Python, the view's refresh ~5%; in a net match numpy's forward pass ~30%. Compiling the whole step, the view and the
archetypes would give rule matches perhaps another 1.5-2x; training is by then bound by the trainer's own inference
(~1-1.5 ms per step) and the learning step.

It plays fixed matches (rule teams at 5v5, 3v3, 1v1 and a net against a rule team) and also fingerprints them (final score and a
hash of every body's position every tick): `--save FILE` before a speed-up, `--check FILE` after it must say "identical play".
A speed-up never changes play (no engine bump, the ratings stay valid); anything that does is a behaviour change (`elo.ENGINE`,
the goldens).

Where the time goes (one 5v5 rule match): the rule players' decisions about 80%, the physics about 15%. Their decisions are mostly
reading the situation (`soccer/ai/rules/base.py` Sit): who gets to the ball first (`kit.reach_times`, 12 points of the ball's
path). Since 2026-12-05 the teammates' and opponents' times are worked out only when a decision asks for them (half the
decisions never do: the player cannot reach the ball), and "does a teammate get there first?" only looks at the path before the
limit (`kit.reaches`, `Sit.mate_first` / `mates_within`; tests/test_vec.py checks them against the original loop): rule matches
about 22% faster, the training environment about 12%, play identical.

## Worker processes

Every pool of worker processes (ratings rounds `elo/play.py`, tournament rounds `web/backend/api.py`, evaluations
`rl/evaluate.py`, the tools) starts its workers with `soccer/workers.py` (`nice_worker` / `watch_parent`): a worker ends within
2 s of its parent. Before 2026-12-05 a killed parent (the web app stopped by `kill`, or by `tests/test_web.py`) left its idle
workers behind for good; they ignore SIGTERM (`kill -9` them).

## History

- The game was first written in Godot. The Python core started as an exact port (the last commit with
  `scripts/core/match_sim.gd` is `f25e81b`); until Godot was removed the tests replayed that implementation tick by tick (61,000
  match ticks, 17,000 environment steps and 58,000 AI decisions identical). Some names and formats still come from then: the
  random generator, `res://` model paths, the float format of `rl/evaluate.py`'s reports.
- The earlier GDScript experiments (imitation learning, DAgger and evolution strategies against the rule bots) are in the git
  history before the AI moved to Python.
- **Opus 5.5 High** (removed 2026-11-27): a team planner that searched by cloning the whole match (engine state and the other
  agents' memory), which the public view does not allow. Write-up: [opus_5_5_high.md](opus_5_5_high.md); code in git history
  (commit `22d007c` and earlier).
