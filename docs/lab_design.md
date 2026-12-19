# Soccer Lab – Design Guide

The look of the **Lab** area of the web app (the experiment dashboard: `web/lab/*.js`, `web/style.css`). The Game area has its own
guide, [docs/design.md](design.md), and its own stylesheet (`web/game.css`); the two never share colours or components.
**If a Lab page needs something that is not described here, add it here first, then build it.** No page hard-codes a colour, a
font size or a spacing: use the tokens below (CSS variables on `:root` in `web/style.css`).

Principles
1. **Readable first.** The Lab is for scanning numbers: aligned tabular figures, one highlighted thing per card, labels on every axis.
2. **One accent.** Green (`--accent`) means "running / selected / this run". Status colours (`--good`, `--bad`, `--warn`) only for
   meaning (better, worse, evaluating), never for decoration.
3. **Calm, flat surfaces.** Depth from two surface levels and a 1 px line; no gradients, no shadows in dark mode.
4. **Fits the screen.** Pages are designed for a MacBook (1280×800 to 1440×900 viewports). Now and Replays fit without scrolling;
   long lists are paginated, never endless; nothing scrolls sideways. Every page uses the full width of the window, whatever its size,
   and is built like a dashboard: a head, KPI tiles where there is something to count, then cards on the grid.
5. **One source per thing.** A component exists once (in `web/lab/core.js` or as a CSS class) and every page uses it.

---

## 1. Tokens (`web/style.css` `:root`; light theme under `:root[data-theme="light"]`)

### Colour
| Token | Dark | Light | Use |
|---|---|---|---|
| `--bg` | `#0d1117` | `#f4f5f7` | page background |
| `--panel` | `#151b23` | `#ffffff` | cards (surface 1) |
| `--panel-2` | `#1b222c` | `#f6f7f9` | table header, inputs, hover (surface 2) |
| `--line` | `#273140` | `#e1e5ea` | card border, dividers |
| `--grid` | `#1f2833` | `#edf0f3` | chart grid lines, empty bars |
| `--ink` / `--ink-2` / `--muted` | `#e8edf3` / `#c3ccd7` / `#8b97a6` | `#141a22` / `#3d4856` / `#6b7686` | text: primary / secondary / captions |
| `--accent` (+ `--accent-soft`) | `#3cc488` | `#1f8f5f` | running, selected, the focus run |
| `--good` `--bad` `--warn` (+ `-soft`) | green / red / amber | darker variants | better / worse / evaluating, paused |
| `--c1` … `--c10` | | | run colours (hashed from the run name, so a run keeps its colour everywhere) and chart series |

### Type (system UI font; numbers always `tabular-nums`)
| Role | Size / weight | Token |
|---|---|---|
| Page title | 20 / 650 | `--fs-title` |
| Card title | 14 / 600 | `--fs-h` |
| Body, table cells | 13 | `--fs-body` |
| Caption, axis labels, table headers | 11.5 | `--fs-cap` |
| KPI value | 20 / 650 | `--fs-kpi` |
| Eyebrow (small uppercase label) | 11 / 650, letter-spacing .06em | – |

### Spacing (4-pt grid)
`--sp-1 4 · --sp-2 8 · --sp-3 12 · --sp-4 16 · --sp-6 24`. Page gutter 24. Gap between cards 12. Card padding 12 × 14. Radius 10
(cards), 8 (controls), 99 (pills).

### Charts
Fixed heights: `--chart-s` 150, `--chart-m` 210, `--chart-l` 270 px. The width always follows the card (the chart is redrawn at the
card's real width), so a wide card never makes a tall chart.

---

## 2. Layout
- **Full width**: `main` has no maximum width, and no page sets one. Only running text is limited (a document's paragraphs: 1100 px),
  and a 16:9 pitch (`.pitch-cv`) is never taller than the window leaves.
- **12-column grid**: `.grid` with spans `.s3 .s4 .s5 .s6 .s7 .s8 .s9 .s12` (below 1000 px every span is full width). Cards in one row
  stretch to the same height.
- **Page head**: `.head` = title (+ one-line caption) on the left, the page's main controls on the right, on one line.
- **Full-height pages** (Replays): `.fit` makes the page exactly the window below the bar; its content shares that height.

## 3. Components (classes in `web/style.css`, builders in `web/lab/core.js`)

| Component | Use | Builder / class |
|---|---|---|
| **Card** | every block of content | `.card`; title row `cardHead(title, side)` (h2 left, caption or controls right); `.card.flush` for edge-to-edge tables |
| **KPI tile** | one number with a label and a sub-line | `kpi(label, value, sub, cls)` → `.kpi` |
| **State** | a run's state in tables | `.st.running`, `.st.done`, … (dot + text) |
| **Badge** | a state in a title | `badge(state)` → `.badge` |
| **Chips** | what a run changes (rewards, args) | `chips(row)` → `.chip`, `.chip.rw` (reward), `.chip.net` |
| **Changes cell** | what a run changes, in one line of a table | `changesCell(r)` (`runs.js`) → `.chg`: the first two settings as chips (short values with the value before; a list as what differs: *lineup 2 seats*; the start net last) and *+N*; a click (`state.open`) opens the **detail row** under it, `changesRow(r, cols)` → `tr.chg-row`: every setting before / this run (a list place by place, what differs in the accent) beside the control, start net, net, seed and notes |
| **Role** | the position a player plays, in a table | `roleTag(position)` → `.role`: a neutral chip, the reason on hover, – without one. Measured (`soccer/metrics/style.py` position), never given; Compare shows the same one as a filled chip (`posTag`) |
| **Segmented control** | one choice of a few (size, entry, mode) | `seg(name, options, value)` → `.rseg`; a click calls `onSeg[name](value)` |
| **Filter bar** | filters above a table | `.fbar` (every control 32 px high); several rows of filters go into one card, `.fpanel`: each row reaches both edges, its text field takes the room left |
| **Table** | lists | plain `<table>`; header on `--panel-2`; text left, numbers right (`.r`); row link = `tr.link` |
| **Pager** | every list longer than one page | `pager(key, rows, size)` → `{rows, html}`; 25 rows by default, 5–10 inside small cards |
| **Chart** | lines over updates or time | `lineChart(series, {size, xTitle, yTitle, …})`: grid, ticks, both axis titles, one legend row (click hides a series), hover tooltip |
| **Elo** | any rating | `eloText(elo, pm, est)` (`~` and grey for an estimate, `±` the 95 % interval); label with `eloKind(entry)`: *single Elo* (the player Elo) (a player in pickup sides drawn near its level; every finished run is a net player), *team Elo* (a team in its own matches) — two separate scales, never mix them in one list. Since 2026-12-12 a player list shows two Elo columns side by side, **Single Elo** and **Squad Elo** (a team of copies of it against other squads, `squad:<id>`; its own scale), each with its number and interval bar: a filled dot for the single Elo, a hollow one for the squad Elo; the run page has a KPI for each. The **grade** (how well a player plays on average, 3 to 10, `elo/metrics.py grades`) is written `gradeText(r)`: two decimals and `±` its 95 % interval, next to the Elo and never alone |
| **Timeline** | what happened in the last 24 h | `timeline(overview)`: the runs one after another on one track in their colours, marks for checks, finishes, stops and reboots |
| **Notes** | a run's description | `notes(key, text, lines)`: clamped to 1–2 lines with a *more* toggle |
| **Mirrored row** | one metric of two players (the Compare page) | `cmpRows` (`compare.js`), `.cmp-r`: number · bar growing towards the middle · label · bar · number. Bar = the raw percentile among the size's players (long = more, not better, so never green / red); left player `--c4`, right `--c7`, with a square of that colour next to the name. The higher number is bold (`.hi`) only when both have a 95 % interval and the two do not overlap. Groups under `h3.cmp-g` |
| **Progress grid** | how far something is from done, per size and kind (the Ranking page's ratings progress) | `progressCard()` (`ranking.js`): a narrow column of two KPI tiles (what is left, the time left with its split) beside a table: one row per kind (its target in muted text, an amber *not being played* when nothing works on it), one column per size, each cell placed / total, the time left on the right (`~`, muted when it is a stand-in or not being played, *✓ placed* when done) and a 4 px `.progress` bar; the page's own size column tinted with the accent at 7%, the cell being played now with a pulsing accent dot; the card's head says who is playing; a caption line explains the estimate. Everything done: one line instead of the grid |
| **Page outline** | the sections of a long text (the Docs page) | `docOutline(id)` (`docs.js`), `.doc-out`: a sticky column of 12 px links, level 3 indented (with more than 24 headings only under the section being read), the section being read in the accent with a 2 px bar (`mountDocs`); a dated log lists its entries newest first, date and kind above a two-line title. Below 1100 px it folds above the text |
| **Live grade** | a player's grade at one moment of a replayed match (the Replays page) | `rvGrade(d, seat, frame)` (`replays.js`): two decimals in a small tile `.rv-g`, green from 7 (`.hi`), red below 5.5 (`.lo`), neutral between; on the pitch one decimal on a dark label above the player, the same in both themes. It is one match's grade (everyone starts at 6.00), so it has no `±`; the average is called *usual grade* |
| **Graded actions** | why a match's grade is what it is (the Replays page) | `rvOne` (`replays.js`), `.rv-one`: who the player is, its grade through the match as a small step line from a dashed 6.0 (`.rv-line-g`, drawn up to the moment on screen; the one chart without axes, the seek bar under the pitch is its time axis), the points per part as chips, then one row per action, the newest first: time left · action · points · grade after. A click on a row plays it from 2 s before |
| **Empty state** | no data | `.empty`: one sentence that says why and when data comes |

### Chart rules
- Every chart has an x title and a y title (`update`, `time`, `Elo`, `goals / match`, …) and at most ~6 ticks per axis.
- Size S for small multiples (3 per row), M for the main chart of a card, L only for a full-width chart.
- Uncertainty: vertical 95 % bars (estimates) or a band; reference values as dashed horizontal lines with a label at the right.
- Colours: a run's own colour for its series; `--good` / `--bad` for scored / conceded; the palette `--c1…` in order for anything else.

### Tables
- 25 rows per page (`pager`), the header stays visible (`th` is sticky inside `.card.flush`).
- At most one emphasised column (Elo); the focus row (this run) is `tr.focus` (accent tint).
- Long text never widens a column: `.clip` (ellipsis) or wrap in a sub-line (`.muted.small`).
- Group rows: `grpRow(title, cols, side)` → `tr.grp` (eyebrow label on `--panel-2`, optional settings on the right) splits a long
  table into sections. A value that differs from its reference (minimal set, default) is `.hl` (accent, bold), with the reference in its own column.

## 4. Pages
| Page | Layout |
|---|---|
| **Now** | Fills the window like a dashboard, no scrolling. Run strip (full width: name, stage, chips, one-line notes, KPIs, progress bar with a tick per Elo check, curriculum stages, queue) → row: estimated Elo chart (s5) · replay card (s4: the latest finished run's squad matches) · machine (s3) → row: ratings top 5 with Players / Teams / Checkpoints (s5) · timeline + the latest events (s7); the two rows share the height left. |
| **Replays** | Full height: the match (the Game's renderer, `web/game/render.js`) over its control bar (play, next, seek bar with a dot per goal, clock, speed, camera, a switch each for names, calls and grades, full screen) and a 360 px side panel: player or run, size, Squad / Pickup, then two tabs. **Players** (the default): both line-ups, the followed side first, its goals so far in front of its name (number, name, role, single Elo, live grade; of a squad the player once in the head, then No. 1 to 5), then the open player (graded actions, above), opened by a click on its row or on the pitch (a white ring; yellow: the followed player of a pickup). **Matches**: the match on screen, All / Won / Drawn / Lost, the list (newest first, server-paged). The followed side is blue. |
| **Runs** | Title row (no description; the count and *Compare* at the right) → KPI row (running · queued · finished in 24 h · best Elo and best squad Elo at 5v5) → filter panel (search, state / type, net, changes, experiment, switches, SQL) → paginated table, the latest run first: Run (its size when not 5v5) · State · Changes (changes cell) · Role · Elo · Squad Elo · Grade · GD (goals for and against on hover) · Update · Cost · When. Who the player is, its rank and games: on hover. |
| **Run** | Header (name, state, chips, notes clamped, a fact grid on the right) → tabs (Summary's KPIs: single Elo, squad Elo, grade, estimated Elo, vs start, goals; Evaluation: a *squad* row under the *rated* row): Summary · Training · Evaluation · Setup, and at the right end the run's player by name, *Sem Ivanov ›*, a link to its page in the Game at the run's size (`playerHref`, `core.js`). A run and its player are one to one, and the player's numbers are on that page only (`docs/design.md` "Player page"; decided 2026-12-17): the old `player`, `play`, `behaviour` and `scouting` links open it. The first fact of the header is the player too, or why there is none (*when it finishes*, *none: it diverged*). The Elo and grade KPIs name their size (*Single Elo · 3v3*): the player has others at the other sizes. Setup: four tables — Observation (s7: indices, block, numbers, contents, slots filled at this size) · Actions (s5: outputs, head, choices, sampling) · Rewards (s12: grouped terms with weight, minimal, who gets it, when, tuning settings, meaning; off terms behind a toggle) · Training (s12: grouped settings with value, Lab default, meaning). |
| **Compare** | Two players head to head (`#/compare?a=&b=&size=`; `?runs=` from the Runs page opens those runs' players; default: the newest net against the strongest). Size at the right of the title → one filter bar (left player, Swap, right player, quick picks for the right side) → a card over the full width: the two players (name, run, single Elo, squad Elo, grade, traced matches, tags and style sentence), the right one right-aligned → the mirrored rows, one card per group packed into two columns: Team play (at 1v1: On the pitch, the metrics that need a teammate left out) · Attack · Dribbling · Defending, the other metrics behind *Show every metric* → one caption. It describes, it does not judge. |
| **Ranking** | Title row (a link to the ratings doc, the match count at the right) → one filter bar with every control (size, entry, Ratings / Play for players, the metric group in Play, league, search) → ratings progress (s12, a progress grid: players / squads / teams × 1v1–5v5, placed and time left; `/api/ranking/progress`, `elo/progress.py`) → paginated table (players: Player, the name linked to its page in the Game at that size; Role, not at 1v1; Method, the run of a net linked to the run page, its model file without a run, or the algorithm of a rule-based player; Single Elo with its bar, Squad Elo with its bar (hollow dot; the bars go below 1420 px), then a sortable Grade column, one caption line under the table) → rating history · latest matches. Play: the same players with their traced matches and the group's metrics per 90 s (a median row first; green / red outside the middle half of the players; dim below the reference's minimum of traced matches). |
| **Events** | KPI row for the chosen period (runs finished, stopped early, checks, errors) → the last 24 h (`timeline`) → filter bar → paginated feed with day separators. |
| **Docs** | `#/docs`: search box → one card per group (s6), one line per document (short name in the accent, what it answers); the Archive folded (s12). `#/docs/<id>[/<section>]`: search and the groups (220 px, the open document's group unfolded) · the document (path, date, text at most 1100 px wide, tables the full width) · its page outline (220 px). Searching (`/`) replaces the list or the document with the places found, grouped by document, the archive last. Groups, names and descriptions: `lab/dashboard.py DOC_FILES`; **a new document is added there** (`tests/test_web.py` checks it). |
| **Moments** | List: 2v2 / 3v3 at the top right, the next match (s12, one button) → the matches with how far each is (s5, paged) · metrics against your answers (s7: per answer yours out of 30 with a bar, right when said, found, what it is called instead; green / red only from 10 on). One match (`?match=`): the Replays layout, full height. Left the match (the followed player ringed in yellow, touches flash white, kicks orange), under it the question with its answers as buttons in one row (dim until he has done something; the match stops by itself 0.7 s later), a thin bar with one dot per question (hollow: open, green: answered, amber once finished where the metrics differ; goals amber lines), then play, back, watch again, speed, camera, full screen (the question stays). Right who is followed, the answers so far (a click goes back to one), the rule of each answer, notes; once finished *What mattered most* (up to 5 moments, worth in green / red with the chance before → after; *Check them* under the pitch plays each and asks about right / too high / too low) and the differences instead, and *Next match*. Nothing on the page hints at the metrics' answer before that. |

## 5. Implementation rules
- Colours, sizes and spacing only through the tokens; inline `style` only for computed widths and run colours.
- One function per card; a page function only arranges cards.
- New shared pieces go into `web/lab/core.js` and this guide.
- Check every page in both themes (the bar's ☀ / ☾ button) at 1280×800, 1440×900 and one wide window (2200×1200).
