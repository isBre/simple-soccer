# Ratings: Elo for every player and every team, per team size

Every player and every team has an Elo rating **per team size** (1v1 to 5v5), measured from matches played **on this machine**.
They are **two separate ratings** that never mix:

- **Player Elo** comes only from **pickup matches**: players drawn near one level, split into random sides. A player's rating says how much it helps
  whatever side it plays in.
- **Team Elo** comes only from a team's **own matches against other teams**. It is not the average of its players: a team is a
  line-up that plays together, and its rating moves only when it plays.
- **Squad Elo** (since 2026-12-12) is the Elo of a player's **squad**: a team of N copies of it at NvN. Every player has one,
  and squads play only other players' squads, never a curated team (curated teams are for playing and have their own ranking); the average squad of a rule-based player is 1500, a scale of its own (~400 squads at 5v5). It says how well copies of the player play together, which is what self-play
  trains; never compared with the player Elo. The Lab calls the player Elo the **single Elo**. A run is judged
  by its squad Elo and its player Elo (docs/notebook/decisions.md).

The results live in a local database (`local/elo.db`, git-ignored, never pushed); a fresh clone builds its ratings once and
keeps refining them in the background. The code is `elo/`; `tests/test_elo.py` checks the model.

## After cloning

```bash
python3 -m elo init
```

`init` plays pickups until every player is within ±150 Elo (95%) at every size it can play, and team matches until every team
has 30 games at every size (`--full`: ±100 and 100 games; `--ci E` sets the players' target). This takes **hours**, not minutes
(see "How many games"); `--minutes M` stops earlier and can be run again later. After that the web app refines the ratings by
itself whenever the machine is idle (see Background).

## What is rated

| Entry | Id | Rated from |
|---|---|---|
| Player | `player:<id>` | every player of `data/players` (rule-based or a net), at every size it can play: pickups only |
| Team | `team:<id>` | every team (curated, mixed, one player five times, built in the game), at every size it can play: team matches only |
| Squad | `squad:<player id>` | every player as a team of copies of itself (N at NvN), at every size the player can play: matches against other squads only; pinned to the squads of the rule-based players. A curated or built team of copies (RL Team 5, a team made in the game) stays a team |

**The Elo is the only strength.** Since 2026-12-05 nothing else in the game says how good a player or a team is: a rule-based
player's `skill` is a hidden setting of its brain (its precision, `soccer/ai/rules/skill.py`), never shown and never used to rank,
and how a player plays comes from its statistics (`soccer/metrics/style.py`, [match_metrics.md](match_metrics.md) "Style").
Where something needs a number for an entry that has none yet (the career's divisions, the random teams of a tournament), an
unrated entry counts as average, 1500; the pages say "unrated". The RL evaluation league's tiers (`rl/teams_info.json`: weak to
elite, the held-out teams) were set once from the skill of that time and are kept as a fixed protocol, group labels only.

**Every Lab run is a player.** When a run finishes, its best checkpoint becomes a net player with a name of its own
(`lab/players.py`: `data/players/nets/<id>.json` with `origin.run`, the net copied to `models/`) and is placed right away (pickups
with it in every match until ±200), then its squad (`elo.api.place_team`: 30 games against squads, `SQUAD_GAMES`, at every size it plays;
the first 6 against opponents spread over the ranking, then near its rating). `python3 lab/lab.py players` lists who is whose; `players sync --yes` gives every earlier run
(and every net in `models/` without a player) its player. Nets that only understand 5v5 appear only in the 5v5 ratings.

## The model (`elo/model.py`)

- **Player Elo.** Every player has a strength θ per size. In a pickup, a side is an ad-hoc group, not a rated team, so its
  expected result uses the **mean of its players' strengths**: P(A beats B) = logistic(mean θ_A − mean θ_B) (400 Elo points =
  10:1 odds), a draw counts half. A win lifts everyone on the winning side, a loss lowers everyone on the losing side, and a
  surprising result moves them more, like ordinary Elo in team games.
- **Team Elo.** Every team has one strength of its own per size: P(A beats B) = logistic(θ_A − θ_B). Its players' ratings do not
  enter it.
- **Fit.** Each rating is one fit per size over all its results at once (maximum a posteriori, Gaussian prior N(0, 400 Elo),
  Newton's method), refitted after every round. That is the order-free form of match-by-match Elo updates: no K-factor to tune,
  and every rating has an honest interval.
- **Pinned scales.** At every size the **average rule-based player is 1500** (player Elo) and the **average team made only of
  rule-based players is 1500** (team Elo). Adding entries does not move a scale. A player's 1500 and a team's 1500 are different
  things: never compare a player with a team.
- **Intervals.** "± N" is the 95% interval of a rating relative to its pinned average (from the covariance of the fit). A player
  is **provisional** until its interval is within ±200; a team until it has 6 games.
- **Goals.** A Poisson model of the goals with an attack and a defence strength per player (a pickup side's are the mean of its
  players') and per team. `agf` / `aga` are the goals scored and conceded per 90 s match against the average opponent, adjusted
  for who was met: for a team, against the average team; for a player, a side of it and average players against a side of
  average players.
- **Cost.** A fit takes the results summed per pairing and its design is sparse (a pickup row touches only the 2N players of that
  match), so it stays fast with hundreds of players and many thousands of pickups.

Matches: arena, 90 s, draws allowed, every pickup and every team pair twice with the same seed, once from each side.

## How many games

A player is one N-th of its side, so one match tells about (1/N)² as much about one player as a one-against-one match does.
With about 37% draws (measured at 5v5), a player needs roughly this many pickups (in which it plays) for a 95% interval of:

| Size | ±200 | ±150 | ±100 | ±50 |
|---|---|---|---|---|
| 1v1 | 15 | 26 | 57 | 228 |
| 2v2 | 57 | 102 | 228 | 911 |
| 3v3 | 129 | 228 | 513 | 2049 |
| 4v4 | 228 | 405 | 911 | 3642 |
| 5v5 | 356 | 633 | 1423 | 5690 |

A 5v5 pickup rates 10 players at once and a 1v1 pickup 2, so at ±150 the setup is about 13k matches at 5v5 (~200 players) and
14k over the smaller sizes together; this machine plays about 65k matches a day in the background, so the ratings settle within a
day of idle time and keep sharpening. Teams are few (about 30 per size) and need only a few hundred matches each round of `init`.

### How long until they settle (`elo/progress.py`)

The Lab's Ranking page opens with a **Ratings progress** card, and `python3 -m elo status` ends with the same numbers: per size
and scale, how many entries are placed (a player within ±200, `PLAYER_CI`; a squad after 30 games, `SQUAD_GAMES`; a team after
6, `PLACEMENT`), the matches the rest still need and the time they take. The matches: a player's interval shrinks like games^-b, b fitted over the
size's players (0.5 for independent games; 0.38 at 1v1 to 0.48 at 5v5 measured 2026-12-12, slower than the table above), and a pickup seats players in proportion to se² (`schedule.pickup_batch`), so the
pickups still needed are simulated in steps until every player is within ±200. The last players cost more than their share,
because seats keep going to players already placed. Squads and teams need (games short) / 2 matches. The time: those matches
times the seconds per match of the latest matches here (their active time over their number, the pauses between rounds included,
idle gaps over 2 min left out). With
none of a kind lately, that size's pickup pace stands in (shown grey). So the time is only as good as the pace: an `init` with 6
workers plays about three times as fast as the background rounds with 2. The card also says who is playing (a running `elo init`,
with its workers, or the background rounds and why they wait) and marks the cell being played now. When nothing plays the squads
and teams (an `init` with `team_games=0`, and the background rounds off), it says so in amber.

## Which matches are played (`elo/schedule.py`)

- **Pickups** (most rounds): every match draws 2N distinct players of the size and splits them into two random sides.
  - The weight is how uncertain their rating still is (se²: a new player is in most matches until it settles, a settled one
    now and then) times how near their Elo is to the match's level (a Gaussian of 150 Elo, at most 2.5σ away, at least the 24
    nearest). Since 2026-12-12 (the user): a close match tells more than a lopsided one, so a rating settles in fewer matches.
  - The level: a **focus** player (a run's new player being placed, a checkpoint being estimated) is in every match, and the
    others are drawn near its level. A player being placed is matched by its run's last estimate for its first 48 games, then
    by its rating so far. Without a focus, each match first draws an anchor by se², and the others near the anchor's Elo.
  - 20% of the pickups ignore the level (`RANDOM_SHARE`), so the strong and the weak stay linked to the pin (the average rule
    player) and the scale does not drift apart.
- **Team rounds** (at least half the rounds while a team is still being placed, else 15% of the rounds are team rounds, `TEAM_SHARE`, and 30% squad rounds, `SQUAD_SHARE`; 20% team rounds before the squads): placement first (a team with fewer than 6 games
  meets opponents spread over the ranking), then the most informative pairs (close ratings, uncertain ratings, pairs that rarely
  met).
- **The size** that needs it most: the one with the most provisional entries, else the least settled one.
- A team you build in the game gets its placement games from the next team rounds; its players' ratings say nothing about it.

## Estimated Elo during training (`lab/ladder.py estimate`)

Every check of a training run plays the checkpoint in pickups of the run's size until its 95% interval is within ±200. The
checkpoint is in every match; the other 2N−1 players are drawn from the placed players near its level (since 2026-12-12; before,
evenly): the run's last estimate for the first batch (none yet: evenly), then its fit so far, 20% at random (`est_ci`, at most 800 matches): about 360 matches at
5v5, 60 at 2v2. Only its own rating and goal strengths are fitted, everyone else's held fixed; nothing is stored in the ratings.
It is on the scale of player Elo: the run's final number is its player's Elo after placement.

## Your Elo (Ranked, `elo/ranked.py`)

The Game's **Ranked** page measures *you* on the scale of player Elo, one rating per size. A ranked match is a pickup like the
rated ones (the arena, draws allowed, no varied kickoffs) but 3 minutes long instead of 90 s (`SECONDS`), with you on one spot
of a random side. A longer match is a little more decisive than a rated one, so read your number as close to the scale, not
exactly on it. The other 2N−1 players are drawn near your
current Elo (weights exp(−½((elo − yours)/150)²), nobody beyond 2.5σ unless fewer than 24 are left: the same draw as RL pickup
training). Every available player of the size can be drawn, rule-based or a net. A run's new player joins as soon as it is promoted
(the roster follows `local/players/nets`); until it is placed it is matched by its run's latest estimated Elo.

Your Elo is fitted alone, with everyone else held at their **current** ratings (`summarise`, the same fit as a checkpoint's
estimate). So your matches never move a player's rating, and your number follows theirs as they settle, unplaced nets included.
Before your first match you are at the prior, 1500.

- **Storage.** Your matches live in `local/data.db` (`ranked`, next to your recordings), not in `local/elo.db`. A ratings reset
  (`ladder archive`) does not erase them.
- **When a match stops counting.** A match no longer counts when one of its players changed brain or left, or when it was played
  under another `ENGINE`. The page says how many no longer count.
- **No reroll.** A drawn match waits until it is played, so you cannot reroll bad teammates.
- **Quitting.** Leaving once the clock has run is a loss. Leaving before that keeps the same draw for next time.
- **How long it takes.** You are 1/N of a side, so ±200 takes about 14 matches at 1v1, 57 at 2v2, 120 at 3v3 and 330 at 5v5.
- **How you play** (since 2026-12-09). Every ranked match is traced while it is played (`soccer/metrics`, the same analysis as
  the ratings' pickups) and your seat's numbers are stored in `local/data.db` `rmetrics`; matches played before that are
  analysed from their recordings (`python3 -m web.backend.ranked backfill`; the Game does it by itself the first time your page
  is opened). Your page (`#/game/players/you`) shows them like a player's: per 90 s of play, with percentiles against the
  players of that size (you never enter their reference), tags and the players you play like from 15 ranked matches (a ranked
  match lasts twice a pickup), and one heatmap.
- **In the standings.** The Players table of a size has a row for you at your Elo (the places below yours move down by one
  while you are in it); the Ranked page shows your place with the players nearest it.

## When results stop counting

- **A brain changes:** every entry carries a hash of what its play depends on: a player's **brain** (`elo/roster.py brain_sha`: its
  kind, a rule-based player's algorithm and settings with its skill, a net's model file), a team's line-up of player brains. A
  player's name, description, origin or the form of its file are not in it: renaming a player or editing its notes keeps its
  ratings. A changed brain makes the old results it took part in stop counting: that player's pickups (every side it was in) and
  the matches of every team it plays in. They stay in the database, marked stale on the Ranking page. The hash moved from the
  raw bytes of the player's file to its brain on 2026-12-05 (the user's choice, together with the migration of the rule-based
  player files, `tools/migrate_players.py`): every result from before stops counting once, and `python3 -m elo init` refills
  them, when the user decides.
- **The game changes:** `elo.ENGINE` is bumped together with a re-recording of the golden tests (`tests/golden/`) for an
  intended change of behaviour; results of another engine stop counting. Engine 3 (2026-12-05, docs/notebook/log/04_engine3.md): after
  the bump every rating starts again from the matches of the new engine, so `python3 -m elo init` (a few hours) refills them.
- **The rating model changed on 2026-12-12** (`elo.RATING` 3): pickups are drawn near a level (`DRAW` 2, a `draw` column of
  the pickups table); the pickups of the random draw (draw 1) no longer count for player Elo (they stay in the database: the
  match metrics still read them), team matches keep counting, and every player has a squad. No archive: `python3 -m elo init`
  refilled the player ratings.
- **The rating model changed on 2026-11-29** (`elo.RATING` 2): matches of a player as five copies of itself no longer count (they
  stay in the database); the older team-vs-team matches still count for the teams.
- **Starting over** is a decision of the user: `python3 -m elo archive --yes` (or `python3 lab/lab.py ladder archive --yes`)
  moves the database to `local/elo_archive/<date>.db`.

## Background

The web app (`web/app.py`, unless `--no-helpers`) runs `elo.api.refine`: a round of 4 pickups or team pairs on 2 niced workers
whenever the load average is low (no training run, no other heavy work), nothing while `local/refine_off` exists (it also stops
the runner's rounds), one refiner per machine. The training runner plays rounds when its queue is empty and places a finished
run's player right away (`lab/ladder.py place`).

## Storage (`elo/db.py`)

SQLite in WAL mode (the web app, the runner and a terminal can write at once): `results` (one row per team match: time, size,
both teams and their file hashes, the side, goals, seed, engine, machine), `pickups` (one row per pickup match, the same columns:
a side is its players' ids, comma-joined, and their file hashes in the same order), `history` (a snapshot of a size's ratings after every
round, thinned to one per hour after 6 hours), `pmetrics` (what each player did in a pickup: the match metrics, written as
the pickup is played or by `python3 -m elo metrics`; `elo/metrics.py`, docs/match_metrics.md "Per player"), `meta`.

## Commands

```bash
python3 -m elo status
```

```bash
python3 -m elo rank --size 3
```

```bash
python3 -m elo round --pairs 8 --rounds 5 --kind pickup
```

```bash
python3 -m elo metrics --size 5
```

`status` lists the matches and entries per size, then what is still to place and the time it takes at the latest pace (the
Ranking page's progress card). `roster` lists who is rated (sizes, file hashes, aliases), `refine` runs the background loop in a terminal, `metrics` replays
stored pickups until every player has 150 traced matches (`--status`: how many there are; new pickups are traced anyway). The game shows the
players as an album of cards, highest Elo first, on its Players page (`#/game/players/size/<size>`; a card is gold from 2300, silver from 2000, bronze from 1700 once the rating is placed, for display only), the team ranking on Teams (`#/game/teams/ranking/<size>`) and every team's and player's Elo per size; the Lab's
**Ranking** page shows the players (the name opens the player's page in the Game at that size, with both Elo and their records on its Ratings tab; the Method column says what its brain is: the run a Lab net came from, or a rule-based player's algorithm) and the teams of a size (`python3 lab/lab.py ranking --size 5`).

## Reading the numbers

- Two ratings of the same kind differ when their 95% intervals do not overlap; a player's and a team's are not comparable.
- Ratings are **this machine's**: another machine has its own database and its own numbers, close but not identical.
- The old team ladder (`exp/ladder.jsonl`, before players existed) is archived and not on this scale; so are the estimated Elo
  values of training runs before 2026-11-27 (`local/exp/elo_estimates.jsonl`).
