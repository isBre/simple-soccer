# Standing decisions

Part of the lab notebook: start at [experiment_log.md](../experiment_log.md). The user's decisions, grouped by subject; do not violate them
without asking. Wording that a later decision replaced is listed under "Superseded" at the end.

## Judging runs
- **Three ratings per player; a run is judged by its squad Elo and its player Elo** (user, 2026-12-12; replaces "judged by its
  player's Elo in random teams" of 2026-11-29 and 2026-11-21 below): random pickups rewarded a net that carries weak teammates
  alone (a strong 3v3 net is worth ~230 less among equals, log 2026-12-12), the opposite of the teamwork the nets should learn.
  Every player now has (1) its **player Elo**, from pickups whose players are drawn near its level (`elo/schedule.py
  pickup_batch`, 20% of the pickups still random; the pickups of the old random draw stop counting, `elo.RATING` 3, `DRAW` 2),
  (2) its **squad Elo**, the Elo of a team of N copies of it (`squad:<id>`, `elo/roster.py`), from matches against other
  players' squads only: never curated teams (user, 2026-12-12: curated teams are for playing and have their own ranking), its
  own scale (the average squad of a rule-based player is 1500; ~400 squads at 5v5), and (3) its **grade**
  (descriptive, below; until 2026-12-15 the metric Elo). The Lab calls (1) the **single Elo**. A run is judged by both its squad Elo (do copies of the net play well together: what self-play
  trains) and its player Elo, each with its goals; the two are separate scales and are never compared with each other.
- **Every run is a player; a run is judged by its player's Elo in random teams** (superseded 2026-12-12, above) (user, 2026-11-29; replaces the five-copies rating of
  2026-11-27 below): the best checkpoint of every finished run becomes a net player with a name of its own (`lab/players.py`,
  `origin.run`; `lab.py players sync` did the backfill), so the Runs page and the Players list are one thing. **Player Elo and team
  Elo are separate ratings**: a player's Elo comes only from pickup matches (random players in random sides; a side's expected
  result is the mean of its players' ratings, a win lifts the winners, a loss lowers the losers); a team's Elo comes only from its
  own team-vs-team matches and is never derived from its players. No more five-copy ratings (a team of one player five times is
  just a team). A player is a fifth of a 5v5 side, so ratings need far more matches (docs/ratings.md "How many games"). The
  estimate during training plays pickups too, until ±200 (`est_ci`, about 360 matches at 5v5 instead of 24); estimates before
  2026-11-29 are on another scale.
- **Players get a grade, as in soccer; the metric Elo is gone** (user, 2026-12-15: "ELO measure again how good a player is but it
  is not enough, i want to see some grades to see on average how well plays a player"): 3 to 10, 6.0 to start each match, good actions
  add, mistakes subtract, averaged over its pickups (`soccer/metrics/grade.py`, docs/match_metrics.md "Grade"). It is shown next to
  the single and squad Elo, which still judge a run; no run is ranked, stopped or promoted on its grade.
- **Players get a position: Keeper, Defender, Midfielder, Forward or Ball chaser** (user, 2026-12-16: "this is inferred by the way the
  player plays"; "maybe actually ball chaser make sense"): worked out from where a player stands and what it does, by fixed limits
  (`soccer/metrics/style.py position`, docs/match_metrics.md "Style"). Described, never given: no match, net input or reward reads it,
  and it does not judge a run. All the tags stay next to it, also Deep and Presser, which partly repeat it (user's choice).
- **Runs are judged by Elo, goals scored and goals conceded** (user, 2026-11-21): the Elo rating of the run's player (since
  2026-11-29: in random pickup sides, above) and its opponent-adjusted goals per match. No better / worse verdict: a finished run is
  placed and its rating settles as more matches are played. Points against the rule bots saturate near 3 and are kept only as a
  health check.
- **Ratings per machine and per size** (user, 2026-11-27; `docs/ratings.md`, `elo/`): every player and team has an Elo
  per team size from matches played on this machine, stored in `local/elo.db` (never pushed). (Until 2026-11-29: a player as five
  copies of itself, team = average of its players on the pitch + a small bonus; now two separate ratings, above.) The average
  rule-based player of a size is pinned at 1500. A clone runs `python3 -m elo init`
  once; the web app refines in the background. The old team ladder (`exp/ladder.jsonl`) is archived, not imported. Runs are judged
  by their 5v5 rating on the machine that rated them.

## Data and machine
- **This machine's data stays out of git** (user, 2026-12-05): experiments (`local/exp`), the players made from runs and their nets
  (`local/players`, `local/models`), the recorded play and the Moments labels (`local/recordings`, `local/data.db`), checkpoints and
  logs are never pushed; git holds code, docs (this notebook, `rewards.md`, `lab/schema.json`) and the starter nets the committed teams
  field. Runs are found and compared with the tracking database (`local/lab.db`, `lab.py runs --where ... --group seed`, `lab.py query`);
  `lab.py backup` copies the local data to a folder. History before 2026-12-05 keeps the old files in git. Checkpoints of a
  finished run: only `_best` (`.json` + `.pt`) and the `.json` of the last checkpoint and of the best's are kept; every other
  checkpoint and every `.train_state` is removed when the run is done (`lab/retention.py`, `lab/SETUP.md` "Checkpoints"; the older
  runs pruned the same day, 5.07 GB). Intermediate checkpoints of a finished run cannot be started from or evaluated again.
- **One machine** (user, 2026-11-28): the Raspberry Pi is retired (its services, watchdog and the sync are removed); one machine trains, evaluates, keeps the ratings and the results, serves the dashboard (`lab/SETUP.md`). The Pi's ratings database was not kept. Training stays on 3 workers (2 rule + 1 self-play), learning step on 2 threads, evaluation processes on 1 BLAS thread.

## Game rules and fairness
- **No fixed roles.** One net drives all 5 players; the observation has no player slot or ID, so roles must come from the situation (decided 2026-11-14).
  **Narrowed** (user, 2026-12-15: "what if we create like a keeper, then a defender then a midfielder"): a *player* may be trained for
  one seat with its own rewards (`--lineup`). The game still has no keeper rule and no role input: the role is which net sits in the
  seat, so the public view holds. Nothing of this is a default until it was looked at together.
- **Rule-based players may play a role** (user, 2026-12-16: "create player that have some sort of role as well ... some keeper, defender,
  midfilder and forward"): four algorithms (`keeper`, `defender`, `midfielder`, `forward`), tuned to be strong together as a side,
  12 players and the team Compass United (Mixed League). The role is the player's own algorithm; the match still gives none, no
  player knows another's, and the position badge stays measured.
- **Goals fade while training** (user, 2026-12-15: "we should slightly reduce the goal the more we train somehow"): `--goal_for_end`, an
  option; goals against never fade, and the end value is never 0. Tested (2026-12-16): no gain for role sides (findings, "A side of three role nets").
- **A role side is judged by its team Elo and head to head against 3 Emeka Villa copies**, not by squad Elo: copies of a keeper
  are no team (user, 2026-12-15, with the plan of the role nets). Every other run is judged as before.
- **Players and teams** (user, 2026-11-27; branch `game-players`, phase A): a **player** is a brain with a name (`data/players`: rule-based
  style + skill, Opus, or a net), every player has the same body; a **team** is an identity and a line-up of 5 players (no tactic, no formation: every player plays its own style), mixed
  line-ups allowed (`soccer/teams.py`, `soccer/ai/lineup.py`). **No keeper role** in the match (any player takes the kickoff, no saves,
  the rule AI picks a goal guard by situation from the formation's spots); **no shootouts**: a knockout draw is golden-goal overtime
  without a time limit. The old nets are players that only play 5v5 (46 / 54 inputs); the ladder's old team ratings no longer apply
  to the rule teams (their files changed). Next: phase B (game UI), C (local rating database, player and team Elo per size), D (55-number
  observation with on/off flags and whose kickoff, curriculum 1v0 -> 5v5 from scratch).
- **Fair information: every player sees the public view only** (user, 2026-11-27; `docs/public_view.md`, `soccer/ai/view.py`,
  enforced by `tests/test_view.py`). A player may use what a spectator could know (the ball and anonymous bodies with their last
  32 ticks, clock, score, overtime, state, kickoff, last touch, pitch, the public physics) and anything it computes from it; never
  the match engine or another team's inside (brain, plan, memory, random numbers, buttons). Players are anonymous: only your own
  skill is known (others are judged with the generic skill 70). No team tactics and no team brain (next decision). Every net
  observation is a function of the view. Opus 5.5 High was removed (it planned on a clone of the match).
- **Every player decides alone; teammates talk only through calls** (user, 2026-11-27; `soccer/ai/players/`, `soccer/ai/kit.py`,
  `docs/public_view.md`). No team brain: every agent (rule-based or net) decides from its team's view, and the only thing that
  passes between teammates is a call (`none`, `ball`, `open`, `run`, `cover`), which the opponents never hear (the nets of the
  next generation will make calls too, phase D). Rule-based players are ten archetypes with their own algorithms on a shared
  base and toolkit, not styles; the Rule Based League teams are line-ups of five different archetypes (88 rule players).
  **New baseline**: every evaluation against rule teams before this date (league points, `full/g1/d90`, the tiers of
  `rl/teams_info.json`) was played against the old team-brain bots and is not comparable; `elo.ENGINE` = 2 (ratings start over:
  `python3 -m elo init` on every machine).
- **Ball chasers play in one shipped team only, The Swarm** (user, 2026-12-16, approving the plan for new teams after "some of them are
  ball chaser ... help me brain storm"): no other new team of `data/teams` fields one. Eight draft mixed teams with one chaser each, among
  themselves (112 matches of 90 s, 5v5): 0.92 goals per match, 52% draws, 41% 0-0; the same teams with a positional net in that seat:
  1.69, 31%, 14%. The Swarm (five chasers) takes 98% of the points against old and new teams and is meant as the team to beat. New
  teams are checked with `tools/league_check.py` (limits in its header). **Only teams that play differently are shipped**: of eight drafts
  of five positional nets each, five could not be told from each other or from Net Lab by their play profile (48 matches each, distance
  0.8-1.6 where 1 is noise; the strong 5v5 nets differ mainly in how far forward they stand), so the Reinforcement League got three:
  Deep Roots, Goal Rush and The Weavers. The 16 rule teams stay as they are: they are the fixed
  evaluation league.

## Inputs and outputs
- **Observation `team` (46 numbers):** me, my 4 teammates nearest first, the 5 opponents nearest first, the ball (positions and velocities,
  normalised), a kickoff flag and a goal-celebration flag. No goal positions, no "ball relative to me", no score, no time.
- **Role-free derived observation features are allowed** (user yes, 2026-11-21): observation `rank` (56 numbers) = `team` + for me and my
  4 teammates (nearest first) the rank in our team by distance to the ball and by depth (`soccer/ai/nets.py` `ranks`). No slot, no fixed role.
  `team` stays the default; nets with 56 inputs pick the rank observation automatically everywhere (`features_for`).
- **Phase D: one observation for every size, nets that call, a curriculum from scratch** (user, 2026-11-27; rl/README.md
  "Every team size, with calls"). Observation `slots` (76 numbers: me, 4 teammate slots with an on-the-pitch flag and their call,
  5 opponent slots with the flag, ball, kickoff on / ours, celebration), a function of the public view; the net has 15 outputs
  (moves, kick, 5 calls). New nets train 1v0 -> 1v1 -> ... -> 5v5 from scratch, each stage from the
  previous one's best checkpoint, judged by the estimated Elo at the stage's size; a stage stops on its budget or a plateau.
- **Inputs and outputs are picked per run** (user, 2026-12-05: "we can pick different options for training"): `obs` may be any
  combination of observation blocks (`me`, `ball`, `ball_rel`, `goals`, `mates`, `calls`, `opps`, `flags`, `clock`, `score`; all
  functions of the public view, a block layout plays every size) and `act` any heads (`dirs9` or `stick`, `kick`, optional
  `call`). A **stick** may walk slower than full speed, and so may a person's controller (the server keeps how far the stick is
  pushed; the keyboard is unchanged). Calls no longer come with the slots observation only. **A centralised critic is allowed**
  as an option (`--critic full`, training only, never a net's input; `docs/public_view.md`). Ratings identify a player by what its
  brain uses (kind, algorithm, settings with skill, a net's model), not the file's bytes (user, 2026-12-05, from the
  player-style work: a description or name edit no longer starts the ratings over).

## Rewards
- **Reward terms come back one at a time** on top of the minimal set, each as its own experiment (2026-11-16; judged by the Elo since 2026-11-21).
  Minimal set: goals, passing (progressive / ok / failed, individual credit, receive, key pass, xA), cooperation (capped at 8/match),
  "open for a pass", spacing **only while our team has the ball**, kick discipline. Off: shaping, twitching, keeper-far, too-far-from-ball,
  xG for/against, win/draw bonus, tackles, goal-side, opponent-in-our-half, compactness.
- **w_wall 0.02 is in the default reward set** (user yes, 2026-11-18; earlier runs and the specs of `persist_*` keep 0 so their controls stay valid). Full reward register with evidence: [rewards.md](../rewards.md).
- **Allowed for role nets only** (user, 2026-12-15): a zone cost for the keeper and the defender (`--zone`), free inside the zone.
  Extended (user, 2026-12-16, "Yes, build it"): the defender's zone may move ahead of the ball while we have it (`--zone outlet`). It made the side worse; one more try (user, 2026-12-16, "Yes, try it") sends it forward only
  after we have held the ball for a second. That failed too: **dropped** (2026-12-16), the option stays.
- **No hand-made positioning terms for defence or the keeper** (goal-line cover, keeper position): the user wants the net to find its own
  solution, e.g. high pressing without a keeper (2026-11-16). **Narrowed** (user, 2026-12-12, playing: "nobody is defending ...
  reward if someone is going to defend if no one is defending and it goes in a place that is reachable from the ball"): `w_cover`
  pays one player, never the one nearest the ball, for being goal-side (or moving to a spot 220 px from the ball towards our goal)
  while the opponents have the ball. Still excluded: goal-line cover, a keeper position, terms that pay every player for a position.
  **Off-ball imitation of a rule player, as an experiment arm** (user, 2026-12-13, asked whether the net may imitate a rule
  player's moves off the ball: "i have no idea, you should try what it may feel right"; then "the rule based passes the ball but
  has a lot of bad behaviours that can be fixed by the agent"): `move_teacher` + `w_follow` rewards the players not nearest the
  ball for moving as a rule player would (a reward, not a label: as a label it broke every smoke run); the play on the ball
  stays the net's own. Tried next to a teacher-free arm (`coop_adv`), not a default.
- **The cooperative agent: beat the rule players first** (user, 2026-12-13, asked how much strength team play may cost: "i'm
  100% sure that passing the ball will win against swarm ... but let's make sure that they beat rule based first"). A coop run's
  player must rate clearly above the best rule players of its size (squad and player Elo) before its team play counts; then it
  is read by the team-play scorecard (`tools/spread.py`, against the rule teams and against the swarm leader) next to the Elo.
  3v3 first, then 5v5.
- **Communication is rewarded** (user, 2026-11-29: "we should reward the communication"; replaces Phase D's "calls carry no
  reward"). The curriculum nets bunched (teammates 81 px apart vs about 405 px for the rule players) and their calls stayed
  near random (call entropy 1.55 of 1.61). New options, all off by default: `w_call_pass` (passer and receiver of a completed pass
  whose receiver was calling for it when the pass was kicked, and truthfully: `open` and unmarked, or `run` and going forward; inside `coop_cap`),
  `ent_call` (the call head's own entropy bonus; 0 lets calls settle) and `space_ball` (0: the spacing penalty also counts the
  clump around the ball, leaving out only our ball carrier; still only while we have the ball). Evaluations now store
  `nn_dist_px`, `close_pairs`, `calls_pct`, `pass_to_caller_pct` and `mates_calling_pct` (the receiver's call / every teammate's call at the
  pass kick: rule players 60-80% vs 49-50%, the control net 28% vs 32%, i.e. no preference).
  **Call imitation** (user, 2026-11-29, after the overnight runs: "spacing, then calls"): `--call_coef` / `--call_decay` teach the
  call head the call its seat's rule player would make. The teacher decides from the same public view of its team (the
  fair-information rule holds) and only answers what it would call; it does not drive the player.

## Training defaults and situations
- **Rollout 256 is the training default** (user yes, 2026-11-24, after `anchor_bigbatch*` / `anchor_batch512*`: about +36 Elo and a
  smaller seed spread over 3 seeds). Runs started earlier keep 128 on a resume and in the dashboard (`lab/tracker.py` `ROLLOUT_ON`,
  `defaults_for`). The plain controls `anchor_wall_repro` / `_s11` / `_s23` / `_s31` are rollout 128; the `anchor_bigbatch*` runs are
  the controls of the new default.
- **Learning rate 5e-5** with a 30-update warm-up after every (re)start. 3e-4 and 1e-4 runs drifted away from the warm start.
- **Code review of 2026-12-05** (user yes to each): (1) **engine 3**: one bump for every change of play (whole-tick clock, no bot
  decisions in the goal celebration, history reset after random layouts and puzzles, a person's kick kind, deflected-shot stats,
  team recoveries, knockouts decided by lot after 30 min of golden goal), goldens re-recorded once; results of engine 2 no longer
  count, so the ratings are rebuilt (`python3 -m elo init`, the user runs it). (2) **The end of a match is a cut-off for the net**
  (it sees no clock): `bootstrap_end 1` from 2026-12-05 (`lab/tracker.py` `BOOTSTRAP_ON`; earlier runs keep 0 on a resume);
  `clip_split` (actor / critic clipped separately) is opt-in. (3) **The estimated Elo plays next to the training** instead of
  pausing it (it was about 19% of a run's time); worker counts unchanged. Runs before and after the cutover differ in these
  three ways: compare them only with that in mind.
- **Training situations** (user, 2026-11-29: nets should train in normal matches against random teams by Elo level, from
  random positions, and as single players of a random team). Random positions were already in (`random_start` 0.6). New, off
  by default: `--opp_elo_sigma` (the rule-team opponents are every placed team of the size in this machine's ratings, weighted
  by closeness to the net's own Elo, `rl/opponents.py`; held-out and user-built teams excluded; before: a uniform draw from 16
  teams by stale tiers) and `--mix_seats` (that share of rule-group matches: the net plays 1..size-1 random seats of a random
  team, its own players the others, which train nothing but call and move as in a match). Pickups (`--pickup`, 2026-12-06): the
  pool stays near the net's level (user: "keep it near-level").
- **The drill curriculum** (user, 2026-12-12): 1v0, 2v0, 3v0, 4v0, 5v0, then 5v1 ... 5v5, from scratch. The Nv0 stages are
  mostly drills: defending shots launched at our goal (no opponent body), passing fast (short time limits so a pass beats
  dribbling, and a bigger reward for a goal after a pass; not a hard "goal only after a pass" rule), scoring; crowding penalised
  (`docs/training_guide.md` template E). Added on evidence (2026-12-12): a 300-update 1v0 warm-up without drills first.
- **Small sizes in the queue** (user, 2026-12-06: "we should train some 1v1 2v2 and 3v3 sometimes as well"): every batch mixes
  small-size runs between the 5v5 runs.
- **What the match metrics should mean** (user, 2026-12-19; rules in `docs/match_metrics.md` "Your labels"): an action is judged by
  what the player **meant** to do, as a spectator sees it, not by how it ended. Touches in a **swarm have no meaning**: a scramble
  counts for nothing, neither good nor bad. Going **past an opponent off the wall is a take-on**. A ball put forward far from goal
  with no one to pass to is its own thing (**ball forward**), not a failed pass, a clearance or a loose kick. Labels are given on
  **entire matches** ("you cannot use a 10s clip cause we need some context"), without seeing the metrics' answer first. No metric,
  grade or reward changes before about 10 matches are labelled.
- **Labelling must be easy** (user, 2026-12-19: "labeling is very hard"): the Moments page follows **one player** and asks **one
  question** with six answers; **2v2 and 3v3 first** "so it is not chaotic", **no ball chasers** in the match, and not only the user's
  own matches but also the rated ones between agents. 5v5 and defending away from the ball come once these agree.
- **Metrics in rounds, with their context** (user, 2026-12-19: "let's iterate this, i label something maybe u can take a look"; "the
  metrics strongly changes based on the context"): after each match or two an agent looks at the differences, fixes plain errors at
  once and leaves definitions until about 10 matches. Context is **danger** (`docs/match_metrics.md` "Danger"), first only shown and
  judged on the Moments page; in a player's page, the grade or a reward only by a decision of its own. Defend is a seventh answer.

## Superseded
| was | since | replaced by |
|---|---|---|
| Runs judged by league points against the 16 rule teams, full evaluations, paired verdicts | 2026-11-21 | Elo and goals (above) |
| Reward terms "judged by a full evaluation" | 2026-11-21 | by the run's player Elo |
| A player rated as five copies of itself; team = average of its players | 2026-11-29 | separate player and team Elo |
| The Raspberry Pi trains, the Mac helps | 2026-11-28 | one machine |
| Phase D: calls carry no reward | 2026-11-29 | communication is rewarded |
| The metric Elo (the Elo predicted from the match metrics) next to the Elo (2026-12-06) | 2026-12-15 | the grade (above) |
| Engine 2 ratings and evaluations | 2026-12-05 | engine 3 (everything re-rated) |
