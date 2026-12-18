<p align="center">
  <img src="icon.svg" alt="Simple Soccer logo" width="128">
</p>

# Simple Soccer

A Haxball-style football game in the browser, built for AI experiments: 60 Hz physics, rule-based and reinforcement-learning
players, Elo ratings for every player and team, tournaments, a career mode, local multiplayer, and a Lab that trains new nets unattended.

<p align="center"><img src="docs/screenshots/rl_derby.gif" alt="RL Team 2 vs RL Team 4" width="70%"></p>

## Quick start

```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[train]'     # once (numpy; torch for training)
source .venv/bin/activate                                         # in every new terminal
python3 -m elo init                                               # once: this machine's ratings, about 10 minutes
python3 web/app.py
```

Open <http://localhost:8080/#/game> (from another computer on your network: `http://<this machine>:8080`). The bar at the top
switches between the **Game** and the **Lab** (the experiment dashboard). The server has no login: use it on a trusted network.
Running experiments on this machine: [lab/SETUP.md](lab/SETUP.md); training a net yourself, step by step: [docs/training_guide.md](docs/training_guide.md).

## Screenshots

| | |
|---|---|
| ![Main menu](docs/screenshots/menu.png)<br>**Main menu** | ![Quick match](docs/screenshots/quick_match.png)<br>**Quick match**: two leagues, two teams, their Elo and how they play |
| ![Kickoff](docs/screenshots/match_kickoff.png)<br>**Kickoff**: the camera zooms in before the whistle | ![Live match](docs/screenshots/match_play.png)<br>**A match**: RL Team vs Aurora FC, 5v5 on the arena pitch |
| ![Teams](docs/screenshots/teams.png)<br>**Teams**: crest, kit, Elo, play style and line-up | ![Players](docs/screenshots/players.png)<br>**Players**: every rule-based and net player |
| ![Rankings](docs/screenshots/rankings.png)<br>**Players**: every player with its Elo per team size (the team ranking is on Teams) | ![Tournament](docs/screenshots/tournament_setup.png)<br>**Tournament**: league, knockout or groups + knockout |
| ![Team builder](docs/screenshots/builder.png)<br>**Build a team**: five players, colours, kit and crest | ![Match report](docs/screenshots/report.png)<br>**Match report**: scorers, team and player statistics |

## Match gallery

Goals from different pitches, sizes and teams (all AI vs AI):

| | |
|---|---|
| ![Classic 3v3](docs/screenshots/classic_3v3.gif)<br>**Classic 3v3**: Mint Owls vs Ember City | ![Futsal 2v2](docs/screenshots/futsal_2v2.gif)<br>**Futsal 2v2**: Harbor Sharks vs Dune Hawks |
| ![Big 4v4](docs/screenshots/big_4v4.gif)<br>**Big pitch 4v4**: Silver Arrows vs Maroon Bulls | ![Pillars 5v5](docs/screenshots/pillars_5v5.gif)<br>**Big with pillars 5v5**: Rose Falcons vs Teal Tide |
| ![RL Team 4 vs Cobalt](docs/screenshots/rl4_vs_cobalt.gif)<br>**RL Team 4 vs Cobalt Rangers** | ![RL Team 3 vs Aurora](docs/screenshots/rl3_vs_aurora.gif)<br>**RL Team 3 vs Aurora FC** |

The screenshots and GIFs are made by `tools/capture/capture.mjs` (headless Chromium; see the top of the file).

## Playing

| In a match | Keys | Controller | Phone |
|---|---|---|---|
| Move | Arrows / WASD | left stick | thumb on the left half (the stick appears where it lands) |
| Kick | X / Space | A, X or RT | KICK |
| Call to your teammates: on ball / free / running / cover (same again: drop it) | 1 / 2 / 3 / 4 | right stick flicked ↓ / ↑ / → / ← | Ball / Open / Run / Cover |
| Switch player (whole-team control) | Q | LB / RB | Switch |
| Pause / quit (while paused) | Esc or P / M | Start | pause button / Resume |
| Simulation speed x1 / x2 / x4 / x8 | T | |
| Show / hide the calls | C | |
| Continue after the final whistle | Enter | |

Menus: Up / Down and Enter, Left / Right change a picker, Esc goes back. On the Quick match screen: Tab or a click picks the side,
Left / Right its team, Up / Down its league, S swaps the teams, R picks random teams, Shift + arrows move the keyboard's chip (a
controller: LT / RT and the right stick), Enter kicks off.

Menus with a controller, the same on every page: the D-pad or left stick moves the highlight to what is in that direction, A uses it,
B closes the open list or card or goes back, LB / RB change the tab (or the page, size or length: what Left / Right do on the
keyboard), Start kicks off or plays. The top bar shows the buttons while a controller is in use. On a team of the Quick match,
Left / Right change the team, Up goes to its league, A moves on (home, away, Kick off) and LB / RB pick the side; on the Teams page
Up / Down on the club list show the next club. The pause and full-time cards work the same way. Typing a name needs a keyboard.

- **Quick match**: pick a league and a team for each side, the size (1v1 to 5v5), length and pitch. Under the teams, a chip per
  device (keyboard, each controller, each phone) sits on the home side, the away side or in the middle (watching), and says what it controls:
  the whole team, any player or one player of the line-up. Nobody on a side: the AI plays it. Each team shows its Elo at that size and one sentence on how it plays, measured from scouting
  matches (`tools/team_profiles.py`).
- **Puzzle**: one-minute rounds from a random layout of every player and the ball, over at the first goal.
- **Tournament**: league, knockout, or groups + knockout, in one league, across all of them, or of **random teams** made up for it
  (five random players each); one leg or **home and away** (a two-leg tie goes on aggregate, then away goals, then a golden-goal
  replay); one-leg knockout draws go to golden-goal overtime. It is kept in the browser and continues where you left it; New
  tournament starts another.
- **Become a Legend**: a career of one player you make (name, face, hair, headwear, accessories, shirt number, signature, role) and play yourself in your club's line-up: four divisions
  of eight (the league teams, or 32 random teams made up for the career), home-and-away seasons, promotion and relegation, match
  ratings, reputation, transfer offers and a legend ladder.
- **Become a Coach**: run a club from the bench: pick the starting five, watch the match or simulate it, and build the squad with a
  budget. Four divisions of made-up clubs where every player plays for one club only (6 or 8 clubs a division, as many as the
  players fill; the rest are free agents). A player's **price comes from his performances**, never his Elo: his recent match
  ratings, how much is known about him (his measured match metrics before the first match) and the level he earned them at. Bid in
  the transfer windows (one raise per player, part-exchange allowed), sign free agents any time, sell to clubs that bid for your
  in-form players; TV money, prizes and wages; a board with a target every season that can sack you; a coaching ladder.
- **The Climb**: a run for two to five friends who are one club, always 5v5 on the same side, against stronger and stronger teams: 20
  rounds from about 1350 to 2700 Elo. AI teammates fill the free places. Every round you choose a safe opponent (1 point) or a risky
  one (2); every fifth round is a boss (3) you have to beat. After a win you choose a reward: steal a player of the team you beat, start the next match
  1–0 up, see one more opponent next time, or get a life back (only after a risky opponent or a boss). Three losses end the run; leaving a match is a loss.
  Each friend has a saved name and face; the end of a run names the player of the run, the top scorer and the wooden
  spoon. Any keyboard, controller or phone makes the choices. It changes no Elo. The rules and their numbers: `soccer/game/climb.py`.
- **Teams, Players**: every player with a face and a card: its Elo, position and permanent number (#0001, #0002, ... in the order they were
  made), gold from 2300 Elo, silver from 2000, bronze from 1700, its numbers on the back; its page says how it plays and was made.
  The Players page is the album of all of them, to filter and sort per team size; every team, and the team ranking of each size.
- **Build a team**: pick five player cards for the five slots of your line-up (click, drag or keys), a name, colours, a kit and a crest
  (10 shapes, 12 patterns, 22 symbols with your initials among them, or an idea made in your colours). Your teams form the **My Teams** league, kept on
  this machine only (`local/my_teams/`).
- **Local multiplayer**: every device (the keyboard, each controller and each phone) picks a side and what it controls on the
  Quick match screen, up to 10 people (5v5 with every seat a person). Opponents may each control a whole team or one player;
  people on the same side each control one player for the whole match. Each person's player shows their label (P1 ... P10) in
  white instead of its shirt number; each person's colour is on their chip, the pause card and their phone. Options → Graphics
  (and the pause card) pick the **Marker** (P-label, Ring, Arrow, Spotlight, Ring + P-label; the styles that keep the shirt
  number write a small P-tag above the player when several people play) and its **colour** (white or each person's).
- **A phone as a controller**: the Quick match screen and The Climb show a QR code; a phone on the same Wi-Fi scans it, opens the controller
  page (`/controller`, `web/controller.html`) and gets a chip like a controller (‹ › its side, ↑ ↓ what it controls, Kick off). In
  the match: a stick for the thumb, KICK, the four calls, switch and pause. The server relays the phone to the Game page
  (`web/phones.py`); it must listen on the network (`web/app.py`'s default `--host 0.0.0.0`, and the macOS firewall must let
  Python accept connections). Turn the phone sideways; on an iPhone, "Add to Home Screen" gives it the whole screen.
- **Record my play** (on by default): every match you play is saved as a training file for imitation learning (`local/recordings/`).

## Players and teams

A **player** is a brain with a name: a **rule-based** brain (an algorithm and its settings) or a trained **net** (reinforcement
learning, or an imitation of the user's play). Every player has the same body (speed, kick, size) and is the same kind of agent to
everything outside its brain: its **strength is only its Elo** (see Ratings) and its **style is only what its match statistics say**.
The style comes from the player's rated pickups (`soccer/metrics/style.py`, [docs/match_metrics.md](docs/match_metrics.md)
"Style"): a **position** (Keeper, Defender, Midfielder, Forward, or Ball chaser for who follows the ball everywhere) worked out from where
it stands and what it does, **tags** earned by standing in the top fifth of the players of its size (Finisher: shots and xG; Creator: xA and key
passes; Dribbler: take-ons; Ball winner: interceptions and recoveries; Presser: close to the ball when the other side has it; Deep;
Wide; Talker: calls), each with its evidence, the three players it **plays like** and a generated sentence. Rule-based players and
nets go through exactly the same path; nothing hand-written says how good a player is or how it plays. Every player **decides
alone**: there is no team brain, no given positions, no keeper role and no tactics. Teammates talk only through **calls** (`ball`, `open`,
`run`, `cover`), and whoever is deepest guards the goal when nobody calls `cover`.

A rule-based brain's recipe is one of fourteen algorithms; its settings include `skill`, a hidden setting for its precision and
reactions (aim errors, perception delay) that is never shown and never used as strength. The game shows it as "Brain: rule-based
(poacher algorithm)". What each algorithm tries to do:

| Algorithm | Its recipe |
|---|---|
| Poacher | lives on the last defender's shoulder, calls `run`, shoots first time, barely defends |
| Playmaker | drops deep to receive (`open`), plays through balls to runners, rarely shoots; screens the defence |
| Dribbler | carries the ball past defenders on curving runs, shoots after beating a man |
| Ball winner | hunts the carrier (two on the ball if need be), lays it off at once to whoever calls `open` |
| Sweeper | the last one back: calls `cover`, guards the goal, sweeps up behind the defence, clears long |
| Winger | owns a touchline, sprints forward (`run`), runs down the line and crosses low |
| Target man | holds the ball up front, lays it off to runners, turns and shoots when free |
| Presser | presses the carrier or stands in the lane to the next receiver |
| Box-to-box | supports and makes late runs into the box, sprints back when the ball is lost |
| Shadow | marks the most dangerous opponent goal-side and cuts out passes meant for that player |
| Keeper | stays near our goal and calls `cover`, comes out for balls it reaches first, passes out to a free teammate |
| Defender | goal-side between ball and goal, meets the carrier in its own part of the pitch, marks who is free, plays the safe pass |
| Midfielder | offers a free passing angle (`open`), cuts the lane to the next receiver, plays forward early, shoots from range |
| Forward | runs for the gap behind the last defenders (`run`), stays up as the way out, shoots early; two of them keep apart |

The last four play a role of a side and were made to work together (2026-12-16). The role is the algorithm's own choice: the match
gives no roles and no player knows another's; the position shown is still measured.

A **team** is an identity (name, colours, kit, crest) and a **line-up** of 5 players in order; a match of N per side fields the
first N who can play that size. Line-ups may mix rule-based and net players. There are five leagues: the **Rule Based League** (16
teams), the **Reinforcement Learning League** (RL Team 1-5, Net Lab, Deep Roots, Goal Rush, The Weavers and The Swarm, five ball chasers: the team to beat), the **Imitation Learning League** (nets trained on the
user's own recorded play, `il/`: Imitation Team), the **Mixed League** (19 teams) and **My Teams**.

**Fair information.** Every player decides from the same **public view** (`soccer/core/view.py`): what a spectator could see (the
ball, every player as an anonymous body, the last 32 ticks, clock, score, kickoff, last touch, the pitch and the physics), plus
its teammates' calls and anything it computes from that. Never the match engine, nor who another player is or how good it is.
`tests/test_view.py` enforces it; the specification is [docs/public_view.md](docs/public_view.md).

## AI

- **Rule-based players** (`soccer/ai/rules/`): one file per archetype on a shared base and toolkit (ball prediction, shot and pass
  lanes, goal guarding); how they get strong or weak is in [docs/architecture.md](docs/architecture.md).
- **RL teams** (`rl/`): nets trained with PPO on the match core. RL Team 1-5 play 5v5 only; the next generation trains from scratch
  through every size (1v0, 1v1, ... 5v5) and makes calls like the rule-based players. See [rl/README.md](rl/README.md).
- **Experiments** run unattended through a queue, a runner and the Lab: [lab/README.md](lab/README.md),
  [docs/experiment_pipeline.md](docs/experiment_pipeline.md); agents start with [AGENTS.md](AGENTS.md).

## Ratings

Every player and team has an Elo **per team size** (1v1 to 5v5) from matches played on **this machine** (`local/elo.db`, never
pushed). `python3 -m elo init` builds them once (a few hours on a MacBook Air: a player is a fifth of a 5v5 side); after that the web app
keeps refining them while the machine is idle. Two separate ratings: a player's Elo comes from pickup matches in random sides
with random players, a team's only from its own matches against other teams (never the average of its players). The average
rule-based player (and the average all-rule team) of a size is pinned at 1500. Every finished Lab run is a net player. Details: [docs/ratings.md](docs/ratings.md).

## Project layout

```
soccer/   the game: core/ (rules, physics, the public view), ai/ (the brains), game/ (matches, teams, tournaments)
web/      the web app: one server for the Game and the Lab
rl/       training and evaluation of the nets
lab/      the experiment pipeline: queue, runner, replays, agent CLI
il/       imitation learning from your recorded play
elo/      the ratings
data/     pitches, players, teams, kickoff spots, shipped nets (JSON)
tools/    benchmarks, team profiles, README captures
tests/    regression tests
docs/     design guides, ratings, experiment notes
```

Every file and how the parts work together: [docs/architecture.md](docs/architecture.md). UI work follows
[docs/design.md](docs/design.md) (Game) and [docs/lab_design.md](docs/lab_design.md) (Lab).

## Development

```bash
python3 tests/run_all.py            # every regression test, about 40 s
sh .githooks/install.sh             # once: runs the tests before every push that changes code
```

The tests replay fixed, seeded matches, training environments and reports and compare them with `tests/golden/`. A FAIL means the
code now behaves differently; if that is intended, re-record with `--update` and commit the new files with the change
([docs/architecture.md](docs/architecture.md#tests)).

**Adding content**

- Pitch: `data/pitches/<id>.json` (copy `classic.json`).
- Player: `data/players/rules/<algorithm>/<id>.json` (rule-based: `algorithm` and `settings`, `skill` among them) or
  `data/players/nets/<id>.json` (a net: `model`, a game-model JSON, `league`: `rl` by default, `il` for an imitation of the user's
  play, and a `description` of how it was made), plus `name` and `origin`. No strength and no style label: those come from its Elo
  and its statistics (files of the older form, a top-level `skill` and a hand-written `description`, are still read;
  `python3 tools/migrate_players.py` converts them). `python3 rl/export_team.py` turns a training
  checkpoint into a net player (and, with `--team`, a team).
- Team: `data/teams/<id>.json`: name, short name, colours, kit, crest, `lineup` (5 player ids) and `league` (`rules`, `rl`, `il` or
  `mixed`). `python3 tools/league_check.py` plays a round robin to see
  whether the league stays balanced and open (it also takes a `--draft` line-up with no file yet); a net made on this machine goes into git first
  (`python3 tools/promote_player.py`). Re-run `python3 tools/team_profiles.py --only <id>` afterwards for its play-style sentence.
- Archetype: a new file in `soccer/ai/rules/` (a `RuleAgent` subclass with `NAME`, `DESCRIPTION`, `SETTINGS` and its own
  `choose` / `off_ball` / `wants_ball`), registered in `soccer/ai/rules/__init__.py` `ALGORITHMS`, with a check in
  `tests/test_players.py`. It may use the base and the toolkit, nothing of another player.
- Kickoff spots: `data/formations.json` (one layout per size, the same for every team).

Loading fails with the file's name when a player sits in the wrong folder or a line-up names an unknown player.
