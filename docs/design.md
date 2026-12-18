# Simple Soccer – Design Guide

Single source of truth for the look of every menu, table and report screen of the game (the Game area of the web app).
The Lab (the experiment dashboard) has its own guide: [docs/lab_design.md](lab_design.md).
**If a screen needs something that is not described here, add it here first, then build it in `web/game.css` / `web/game/`.**
No screen should hard-code a colour, font size or spacing: use the tokens below (CSS variables `--g-bg`, `--g-panel`, `--g-accent`, ...
in `web/game.css`). The guide was written for the Godot version (its `UIKit`); the browser game implements the same tokens and
components: `UIKit.card` = `.g-card`, buttons = `.g-btn` (`primary`, `ghost`), the arrow picker = `.g-pick`, `DataTable` = `.g-table`.

Principles
1. **Readable first.** Data screens are for scanning: aligned numbers, clear rows, one highlighted thing per screen (usually the player's own team).
2. **One accent.** Yellow is the only accent. It means "yours / important / primary action". Never use it for decoration.
3. **Calm dark surfaces, layered.** Depth comes from three surface levels, not from borders or shadows.
4. **Consistency over cleverness.** Same component = same look everywhere (a table in Teams looks like a table in the Tournament).
5. **A game, not a website** (user, 2026-12-16). A page fills the window and does not scroll; nothing on it explains the page.

---

## 1. Tokens

### Colour (already in `UIKit`)
| Token | Hex | Use |
|---|---|---|
| `BG` | `#12161d` | screen background |
| `PANEL` | `#1c222c` | cards, table body (surface 1) |
| `PANEL2` | `#272f3d` | table header, buttons, zebra rows (surface 2) |
| `PANEL3` | `#323c4e` | hover, selected (surface 3) |
| `ACCENT` | `#ffd54a` | primary action, user's team, key numbers |
| `TEXT` | `#e8ecf2` | primary text |
| `MUTED` | `#8d98ab` | secondary text, column headers, hints |
| `GOOD` | `#62d26f` | wins, positive, qualification |
| `BAD` | `#ef6a5b` | losses, negative, eliminated |

Extra tokens (in `UIKit`): `LINE = #2d3646` (dividers), `PANEL_ALT = #20262f` (zebra row), `HILITE = #3a3a30` (highlighted row: accent tint over `PANEL`), `SCRIM = black @ 70 %` (overlays).

Rules: text on `PANEL`/`PANEL2` is `TEXT` or `MUTED` only. Team kit colours appear only as small swatches/logos, never as text colour on a data screen.

### Type scale (Godot default font, sizes in px)
| Role | Size | Colour | Example |
|---|---|---|---|
| Display | 56–64 | `ACCENT` | game title, final score |
| H1 | 32 | `ACCENT` or `TEXT` | screen title |
| H2 | 22 | `TEXT` | section title, round name |
| Body | 18 | `TEXT` | default text, table cells |
| Caption | 14 | `MUTED` | subtitles, hints, notes |
| Column header | 13 | `MUTED`, UPPERCASE | table headers |

Numbers in tables are always Body 18; the most important column (Pts, Grade) is the same size but `ACCENT`/rating colour and bold-weight via a larger size (+2).

### Spacing (4-pt grid)
`4 · 8 · 12 · 16 · 24 · 32`. Every page of the Game uses the whole window with a 20 px margin at each side (Quick match, 16:10 full screen and wide monitors alike); running text stays under ~75 characters a line, and a page with one long column becomes two from 1500 px. Gap between cards = 16. Gap inside a card = 8–12. Card padding = 16.

### Shape
Corner radius: **8** for buttons/rows, **12** for cards. No borders; use surface level and 1 px `LINE` dividers instead.

---

## 2. Components (`web/game.css`, built by `web/game/core.js`)

### Dashboard (`dash` in `web/game/core.js`, `.ds-*`): the shell of every page but the menu, Quick match, Options and the match report
- **One window.** From 1280×720 up the page never scrolls. A long list has pages (`pager`; `pagedGrid` works out how many cards or rows
  fit); only a full table scrolls, inside its own panel. At 1000 px wide or 600 px tall and below, everything becomes one scrolling column.
- **One slim bar**: back (below), the page's name, its sections (a click, or ← → where the page has no other use for them), then filters or a Secondary button, and the keys behind "?".
- **No descriptions.** Short labels only; an explanation that matters is a hover tip (`title`).
- Panels are cards (`.gp-card`) in columns; the one that matters most is the largest. Empty panels say what is missing in three words.

### Back (`web/nav.js`, `dash` options `back` and `parent`)
- **‹, Esc and B on the pad always do the same thing.** One exception: Esc on the team ranking goes to the clubs first.
- **Main pages** (`back`: Quick match, Ranked, Puzzle, Tournament, The Climb, Legend, Coach, Options) go to the menu. The match report goes on with "Continue".
- **Pages opened from many places** (`parent`: a player, your page, the album, the teams, the team builder) go back to the page they were opened
  from, one page at a time, also when that is a Lab page; `parent` is where they go when that is not known (a bookmark, a new tab). Another
  size, section or tab of the same page is not a step.
- **A bare ‹ is the menu; any other place is named** ("‹ Tournament"), so you see where it leads (only ‹ on a phone).
- Going back never loses work: a page with unsaved choices keeps them for the way back (`Nav.keep`: the builder, New tournament). A form that
  was sent is replaced by its result (`Nav.replace`), so back never reopens it.
- A page changes its own address with `Nav.set`, never `history.replaceState` (`tests/test_web.py` checks it).

### Dropdown (`dropdown` in `web/game/quick.js`)
Every choice from a list: our own button and list with keyboard support. Never a native `<select>`: Safari draws it its own way.

### Match poster (`poster` in `web/game/season.js`)
The next match: both sides in their colours with the crest large behind, each side's best player as a card, "VS" in the middle, the actions
under it. The Coach's is one low strip, as the pitch needs the room.

### Buttons – three levels, max one primary per screen
- **Primary**: `ACCENT` fill, dark text (`BG`), height 52. The thing you want the player to do next ("Play my match", "Start Tournament", "Continue").
- **Secondary** (default): `PANEL2` fill, `TEXT`, height 44.
- **Ghost**: no fill, `MUTED` text, hover `PANEL2`. Back / Save & Menu / Quit.
Buttons have a visible focus ring (2 px `ACCENT`) for keyboard use.

### Card
`PANEL` fill, radius 12, padding 16. Optional title row: H2 left, caption right. Never nest a card inside a card; use a divider.

### Player card ("Night edition", `web/game/card.js`, `.pc` in `web/game.css`)
One design at three sizes (300 px on a player page, 216 px in a career and on Ranked, 160 px in the album and the Coach's squad; 5:7), and in a
**row of cards** (`.cr`: a line-up, a drawn side, your place) as wide as a fifth of the row, 96 to 190 px. Near black
(`#0d1118`), two diagonal stripes, the face without its background on a round glow, fading into the name.
- **Front**: Elo top left (a career: average rating, budget or price) with the **card number** under it, crest top right, name, position between two lines.
- **Card number**: `#` + 4 digits, the order the players were created in (`soccer/game/cardnumbers.py`). It never changes and is never reused. Your own cards are `#0000`.
- **Tier**, from the Elo of the size shown and the same at every size: **gold** from 2300, **silver** from 2000, **bronze** from 1700
  (`TIERS`). Only a placed rating counts. A tier colours the frame, Elo, name, stripes and glow in its metal. It is display only: nothing reads it back.
- **No tier**: thin graphite edge, white Elo and name, grey stripes, a dim glow in the club's colour. Never gold, also for a yellow club.
- **Back** (large and career cards): the button in the corner, or a click anywhere on the card, turns it. The hidden side is `inert`;
  with reduced motion it swaps without turning or tilting. The turn goes edge-on, swaps the sides and comes back, so only one side exists at a time
  (with both in 3D, Safari showed half a card).
- Small print never goes under 11 px. Small cards do not turn: in the album the card is a link to the player.
- **One helper** (`playerCard` in `web/game/players.js`) makes every player's card outside a career: Elo and tier of the size shown (a player
  not rated there says so), in a team's page or builder with that team's shirt and crest. Faces are drawn when their page is shown (`fillArt`).
- **Face down** (`cardDown`): a player not known yet (a ranked match before its draw). Five copies of one player are one **fanned** card with "×5".

### DataTable (new – replaces every `GridContainer` table)
Used by: league/group table, player ratings, top-player lists, teams/squads.
- **Header row**: `PANEL2` fill, 13 px UPPERCASE `MUTED`, height 36, radius 8 on the top corners.
- **Body rows**: height **44**, alternating `PANEL` / `PANEL` + 4 % white (zebra), 1 px `LINE` between sections only (not every row).
- **Column spec**: each column declares `title`, `width` (fixed px or expand), `align`. **Text columns left-aligned, numeric columns right-aligned**, with a fixed width so numbers line up vertically across rows and tables.
- **Highlight row** (the player's team / man of the match): `HILITE` background + 4 px `ACCENT` bar on the left edge + `ACCENT` text for the name.
- **Key column** (Pts, Grade): bigger/accent colour; rating cells use `rating_color()`.
- **Zone markers** (league/groups): 4 px bar on the left edge of the row in `GOOD` for qualification places, none otherwise.
- Cell padding: 12 px horizontal. Team cells are `logo 28 px + 12 px gap + name`.
- Horizontal scrolling is never allowed. The base viewport (1280 px wide, stretch `expand`) is the minimum width, so all columns always fit; keep total fixed column widths under ~1000 px.

### Segmented tabs (replaces `TabContainer` look)
Pill row under the header: inactive = `MUTED` text, active = `PANEL3` pill with `ACCENT` text. Height 40, radius 8, gap 8. Content sits 16 px below.

### Fixture card (tournament Match Day / Results)
One row per match inside a card: `[home name ▸ right-aligned] [logo] [score box] [logo] [◂ away name]`.
- Score box: fixed 96 px wide, `PANEL2`, radius 8, H2 size; "vs" in `MUTED` when unplayed; penalties as a caption below ("pens 4–3").
- The player's fixture: `HILITE` background and `ACCENT` names.
- Results tab: the scorers/MoM line sits under the row in Caption, centred, `MUTED`.

### Stat comparison row (match report)
`value | label | value`, label centred in `MUTED`, the larger value in `ACCENT`. Optional thin bar (6 px) under each side, proportional.

### Leaderboard card (Players tab)
Card with H2 title, then rank `1..8` (MUTED), logo 24, name, value right-aligned in `ACCENT`. Rank 1 gets a slightly larger row.

### Form controls
OptionButton/CheckBox: `PANEL2` fill, height 44, radius 8, label (Caption, `MUTED`) **above** the control rather than in a separate grid column on narrow screens.

---

## 3. Screens

| Screen | Layout |
|---|---|
| **Main menu** | Left column (700 px) over the live background match: kicker + Options pill (gear, key O), Display title, then two big buttons side by side: **Quick match** (Primary, the last two teams) and **Ranked** (Secondary with an accent outline, your Elo at your last ranked size). Under them three labelled groups of compact entries (icon, name, one-line caption), lined up in three columns: **Play** (Puzzle, Tournament), **Careers** (Become a Legend, Become a Coach), **Club** (Teams, Players, Build a team). A saved tournament or career turns its entry into a Continue. Keys 1-9 in reading order. The crest reel along the bottom. |
| **Ranked** | Bar: the five sizes with your Elo. **Play**: your card, W-D-L, ± and Elo line at the left; at the right the cards of the players near your Elo until Primary "Find match" deals both sides face down and turns them over (Enter kicks off at any moment), then "Kick off". **Stats**: your Elo after each match with its 95% band, your last matches, how you play (key stats, heatmap) and the standings of the size in pages, opened on yours. |
| **Puzzle** | A pitch with a random situation, the 5, 10 and 15 minute sessions each with your best and its medal (points for bronze / silver / gold: 12 / 17 / 22, 25 / 35 / 45, 37 / 52 / 67, `MEDALS` in `web/game/puzzle.js`), your totals and last sessions, Primary "Start". **History**: every session with its rounds. The final score: medal, points to the next one, the rounds. |
| **Quick match** | Left: one card per group of settings (Teams · Pitch · Rules). Right: live preview card (logo, style, rating, pitch name/size). Bottom bar: Ghost "Back" left, Primary "Start" right. |
| **Tournament** | **Overview**: the poster of your next match with the control, Secondary "Simulate round" and Primary "Play my match"; your part of the bracket or your table; the other matches; top scorers. **Bracket** or **Groups**, **Table**, **Results**, **Players** as sections. Won or lost, it ends on the trophy screen: the champion's crest, name and five cards on rays in its colour. |
| **Become a Legend** | **Overview**: your card and meters, the poster, your form, the other matches, table and scorers. **Table**, **Divisions**, **Career**, **Transfers** as sections. |
| **Become a Coach** | **Overview**: your card (budget) and meters, the poster strip, your five as cards on a pitch over the bench (drag a card, or click two, to swap; kept at once), the table, their five. **Squad** and **Market**: cards in pages; a card opens the player's panel, where you bid, sign or release. **Table**, **Divisions**, **Club** as sections. |
| **Match report** | Score header (Display) with the scorers of each side and Primary "Continue" → both line-ups as cards with each player's goals and assists → stat comparison card → one DataTable per team, side by side when the window is wide enough. |
| **Player page** (`#/game/players/<id>[/<size>[/stats\|ratings]]`) | **The only page with all of a player's numbers** (since 2026-12-17): every player name in the Game and the Lab opens it, at the size that page was showing; a run and its player are one to one, so a Lab run links here and the page links back ("Training run"). One size at a time: one slim strip (each size with its Elo, the ± in its tooltip) and keys 1–5 switch the whole page, so no title repeats the size. Bar: back to the page it was opened from ("Back"), Primary "Build a team" and, when it was not opened from the album, Secondary "Album" (A): the album open on the page with this player. Three sections as tabs (← →). **Overview**: left, the player card (its back: heatmap, the five best numbers, who it plays like, games, W-D-L, goals per match, the day it was made), then what to do with it, each with an icon: "Matches" and "Compare", and the **Training run** as an outlined row of its own (it leaves the Game for the Lab; nets from a run); then **About**: its brain (a rule-based one's settings as bars), its teams when it has some, how it was made, the long texts folded. Right, under the strip, **Strength** in one panel (single Elo with its rank, squad Elo, grade), **How it plays** (the style sentence, the position and each tag once with its evidence, the heatmap, the players it plays like) and the ten **Key stats** in three groups (Attack, On the ball, Defence) with a link to all of them. **All stats**: every metric per 90 s in three panels, Attack (Shooting, Creating), On the ball (Passing, Dribbling), Defence and work (Defending, Keeping, Work), with its ± or its count ("73% · 338 passes"), an accent bar of where it stands among the players of that size (full = best; style numbers in grey, the bar just how high it is) with the middle player as a notch, and "top 17%" / "bottom 8%"; a click on a row opens the spread of all the players with the five strongest as dots; in a fourth panel (under the three up to 1150 px) the heatmap with All play / Our ball / Their ball and its average place next to the middle player's, and the style numbers. Two lines per row up to 1600 px, so no name is cut. **Ratings**: the single Elo with its line over time, its record as a split bar and its goals; at the right the squad Elo (two scales, each explained in one line) and the grade with what it is made of as plus / minus bars from a common zero. Up to 1000 px wide everything is one column that scrolls. Shared pieces: `web/game/stats.js`. |
| **Your page** (`#/game/players/you[/n]`) | The player page for you, from your Ranked matches: the card "You" (#0000: your face in yellow and black, your Elo of that size and its tier, your position; heatmap, best numbers, ranked matches and W-D-L on its back) and Play ranked; bar: your place by Elo; right: the strip of sizes (your Elo, ±; each opens that size) → **How you play** (as a player's, with **Where you play**) → **In your ranked matches · NvN** (the same tabs and rows; percentiles from 15 ranked matches). |
| **Players list** | An **album**: a book of two dark pages of eight stickers, the pages turned with ‹ ›, ← → or a click at its edge (not animated with reduced motion); tabs at its side for Gold, Silver, Bronze and Base; search, size, position, brain and order re-fill it. Your card (#0000) sits at your Elo. A narrow window shows one page. The sortable table of every player is the Lab's Ranking page. |
| **New career** (Legend, Coach) | One window: your card, live · the face picker · name and settings. The face picker: a tab per trait (hair, hair colour, skin, headwear, accessory, beard, eyes, mouth, brows) over every choice drawn on your own face, and "Surprise me". A Legend also has a shirt number (1 to 99) and a signature, both on the card only: in a match the number is the slot. |
| **Teams** | **Clubs**: the list of a league in pages; the club in its colours (Elo, Primary "Quick match", "Copy and edit" or "Edit") over its five cards on a pitch; at the right its numbers at a size, its Elo per size (a click picks the size) and the closest rivals. **Ranking**: every team of a size in a sortable table. |
| **New tournament** | Your team in its colours with its five cards (‹ › another team), a live picture of the draw (league, groups or bracket) with rounds and matches, the settings in one column, Primary "Draw and start". |
| **Build a team** | Header: live crest, name, short name, which sizes it plays, Primary "Save". Two tabs. **Line-up**: five slots in order on a pitch (an order, not positions: teams have no tactics), under each the size it plays from; click a slot then a card, drag a card onto a slot (two slots swap), or use the arrows and × under it; below, the cards to pick from in pages, with search, tier, position, brain and order. **Crest and kit**: the crest large, the shirt on a player and eight ideas in your colours at the left; at the right the three colours (swatches and a free one) and picture tiles for kit, crest shape, pattern and symbol. "Surprise me" changes the whole look. |

In-match HUD: translucent top bar only (score, clock, team names). No on-screen control hints; they appear in the pause screen.

---

## 4. Implementation rules
- All styling goes through `web/game.css` (classes `.g-card`, `.g-btn`, `.g-pick`, `.g-table`, `.g-tabs`, …) and the helpers in `web/game/core.js` (`card`, `btn`, `table`, …; each screen's own pickers live in its module).
- Colours come from the `--g-*` tokens; sizes follow the type scale below.
- A screen is allowed one Primary button.
- Screens must work at 1280×720 up to a 2560 px wide monitor, and without a sideways scroll on a phone; use containers and expand flags, no absolute positions.
- Keyboard: Enter = Primary action, Esc = exactly what ‹ does (see "Back").

## 5. Rollout plan
1. ✅ **Foundation** – add tokens, button variants, card, segmented tabs and `DataTable` to `ui_kit.gd`; update the theme (focus ring, hover). *(no screen changes yet)*
2. ✅ **Tables** – migrate the league/group table, then player tables in the report and Teams screen to `DataTable`. Biggest readability win.
3. ✅ **Tournament** – restyle hub header + tabs, fixture cards, Results grouping, leaderboard cards, champion screen.
4. ✅ **Setup & menu** – card-grouped settings with live preview, primary/secondary/ghost buttons, main menu hierarchy.
5. ✅ **Polish** – keyboard shortcuts (Enter = primary, Esc = back), focus ring, consistent headers; narrow-width column dropping is not needed because the 1280×720 base viewport is the minimum width. Check every screen against this guide.
