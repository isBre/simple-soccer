// The Game (web/game.js has the overview): the players. A player is a brain with a name (a rule-based algorithm and its settings,
// or a trained net); teams are line-ups of players (data/players, data/teams; README "Players and teams"). Every player decides
// alone, and every kind is shown alike: its strength is its Elo, its style the position and tags its match statistics earn (soccer/metrics/style.py).
// The list (#/game/players/size/<n>) is a sticker album: an open book, two pages of eight stickers (one page in a narrow window), a
// small card per player who can play that size (card.js: Elo from random pickup sides there, this machine's ratings, elo/; its metal, its
// number). A section per metal (gold, silver, bronze, base), each starting a new page, with a tab on the book's edge; the filters and
// the search fill the book again. The sortable table of the same ratings is the Lab's Ranking page; teams are on teams.js teamRanking.
// One player (#/game/players/<id>[/<size>[/<section>]]) is the only page with all of a player's numbers; every player name of the Game and
// the Lab opens it, a Lab run opens its player here at the size it trained. The numbers of one size at a time (the strip changes it, web/backend/
// api.py player_stats). Overview: at the left its large card (its back has numbers too), what to do with it (its matches, compare, its
// training run) and About (its brain, teams, how it was made); then its strength (single Elo, squad Elo, grade), how it plays (a sentence,
// position and tags with their evidence, a heatmap, the players it plays like) and its key stats. All stats (stats): every match metric per
// 90 s, a row opens the spread of all the players, and where it plays with and without the ball. Ratings (ratings): the single Elo with its
// record and its line over time, the squad Elo, the grade and what it is made of.
// You (#/game/players/you[/n]) get the same page from your Ranked matches (web/backend/ranked.py you), and a card in the album at your Elo.
import { TIERS, cardBars, cardNo, cardTiles, stickerCard, tierOf, wireCard } from "./card.js";
import { $, G, KIND_SHORT, api, dash, esc, fillArt, go, mount, pager, prefs, savePrefs, table, wireTabs } from "./core.js";
import { dropdown } from "./quick.js";
import { icon } from "./menu.js";
import { STAT_GROUPS, STYLE_GROUPS, eloChart, gradeBars, gradeBlock, heatPitch, spread, statRow } from "./stats.js";

export const KINDS = [["", "All"], ["rules", "Rule-based"], ["net", "Nets"], ["lab", "Lab runs"], ["il", "Imitation"]];   // lab: nets made from the Lab's runs (origin.lab); il: imitation of the user's play
const isIL = (p) => p.league === "il";
const isLab = (p) => p.kind === "net" && !!(p.origin || {}).lab && !isIL(p);
export const inKind = (p, kind) => !kind || (kind === "lab" ? isLab(p) : kind === "il" ? isIL(p) : p.kind === kind && !(kind === "net" && (isLab(p) || isIL(p))));
export const SIZES = [1, 2, 3, 4, 5];
const state = { kind: "", pos: "", q: "", sort: "elo", size: 0, at: "", find: "" };     // the album's filters and where it was open (a section and its page), kept while the app is open; find: the player to open it at
export const ALBUM_SORT = {
  elo: ["Highest Elo", (a, b) => !a.games - !b.games || b.elo - a.elo], number: ["Card number", (a, b) => a.number - b.number],
  newest: ["Newest", (a, b) => b.number - a.number], name: ["Name", (a, b) => a.name.localeCompare(b.name)],
};

// a player's position and style tags (soccer/metrics/style.py) as text and as small chips, the position first and filled (the
// evidence on hover); "" before it has enough rated matches. `p`: a player of the catalog, or the style of a card ("You")
export const POSITIONS = [["keeper", "Keeper"], ["defender", "Defender"], ["midfielder", "Midfielder"], ["forward", "Forward"], ["chaser", "Ball chaser"]];
export const tagText = (p) => [p.position, ...(p.tags || [])].filter(Boolean).map((t) => t.label).join(" · ");
export const posChip = (x) => (x ? `<span class="pl-chip pos" title="${esc(upper(x.why))}">${esc(x.label)}</span>` : "");
const upper = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const evNum = (e) => (Math.abs(e.v) >= 10 ? Math.round(e.v) : e.v.toFixed(2));
// "Shots 1.25 (top 19%)": where it stands among the players of its size, from the end that earns the tag (lowest first for a "lower" one)
export const evidenceText = (t) => t.evidence.map((e) => `${e.label} ${evNum(e)} (top ${Math.max(1, e.lower ? e.pct : 100 - e.pct)}%${e.lower ? ", lowest first" : ""})`).join("; ");
export const tagChips = (p) => posChip(p.position) + (p.tags || []).map((t) => `<span class="pl-chip" title="${esc(evidenceText(t))}">${esc(t.label)}</span>`).join("");
export const chipRow = (p) => (p && tagChips(p) ? `<div class="pl-chips">${tagChips(p)}</div>` : "");
// "How it plays": the position and each tag once, its evidence next to it
const styleRows = (p, whose) => {
  const row = (chip, text) => `<div class="pl-tag">${chip}<span>${esc(text)}</span></div>`;
  return (p.position ? row(posChip(p.position), upper(p.position.why)) : "")
    + ((p.tags || []).map((t) => row(`<span class="pl-chip">${esc(t.label)}</span>`, evidenceText(t))).join("") || `<p class="g-caption">No tag: none of ${whose} numbers is in the top fifth of the players.</p>`);
};
const STYLE_NOTE = "the position comes from where a player stands and what it does, a tag means the top fifth on its numbers (per 90 s of play).";
const algorithmOf = (id) => (G.cat.builder?.algorithms || []).find((a) => a.id === id);
const teamsOf = (p) => p.teams.map((id) => G.byId[id]).filter(Boolean);

// a player's face (web/draw.js: drawn from its id, the shirt in its first team's colours); `badge` is its old name
export const face = (p, px = 40, cls = "pl-face") => (p ? Draw.faceTag(p.id, px, cls) : `<span class="pl-face empty" style="width:${px}px;height:${px}px"></span>`);
export const badge = face;
const cardFace = (p, px) => Draw.faceTag(p.id, px, "pc-facecv", true);
// a player's small card (every page but the careers). `size`: its Elo and tier there (0: where its headline Elo is, named when it is not
// 5v5); `rating`: a row to use instead of the catalog's; `team`: a team to play it in ({id, colors, kit}: its shirt and crest, else the
// player's first team); `px`: how large the face is drawn; anything else goes to stickerCard (cls, href, button, attrs, deal)
export function playerCard(p, { size = 0, rating = null, position, team = null, px = 140, ...more } = {}) {
  const r = rating || (size ? (p.ratings || {})[String(size)] : headline(p)) || { games: 0 };
  const kit = team ? { c1: team.colors[0], c2: team.colors[1], pattern: team.kit } : Draw.playerFace(p, G.byId);
  const pos = size === 1 ? null : position === undefined ? p.position : position;                    // 1v1: nobody has a position without teammates
  const faceHtml = team ? Draw.faceTagSpec({ ...Draw.faceSpec(p.id, kit, p.face || {}), bare: true }, px, "pc-facecv") : cardFace(p, px);
  const at = !size && r.games && r.size !== 5 ? `${r.size}v${r.size}` : "";
  return stickerCard({ name: p.name, faceHtml, elo: r.games ? r.elo : null, eloLabel: !r.games ? "unrated" : r.placed ? at : "provisional", number: p.number, tier: tierOf(r),
    tag: pos ? pos.label : KIND_SHORT[p.kind] || p.kind, team: team || teamsOf(p)[0], c1: kit.c1, c2: kit.c2, cls: "small",
    ...(more.button ? {} : { href: "#/game/players/" + encodeURIComponent(p.id) + (size ? "/" + size : "") }), ...more, attrs: `title="${esc(p.name)}" ${more.attrs || ""}` });
}
// your small card at a size (your ranked rating there), in yellow and black or in a side's shirt; `spec`: another face (a career's)
export function youCard(r, size, { team = null, px = 140, spec = null, ...more } = {}) {
  const kit = team ? { c1: team.colors[0], c2: team.colors[1], pattern: team.kit } : YOU_COLORS;
  return stickerCard({ name: "You", faceHtml: Draw.faceTagSpec(spec ? { ...spec, bare: true } : Draw.faceSpec("you", kit, { bare: true }), px, "pc-facecv"), elo: r?.games ? r.elo : null,
    eloLabel: !r?.games ? "not rated" : r.placed ? "" : "provisional", number: 0, tier: tierOf(r), tag: "You", team, c1: kit.c1, c2: kit.c2, cls: "small", href: "#/game/players/you/" + size, ...more });
}
// a row of cards (a line-up): each player's card with `under(p, i)` below it; a team of five copies is one fanned card
export function cardRow(ids, under, opts = {}, cls = "") {
  const ps = ids.map((id) => G.playerById[id]).filter(Boolean);
  return `<div class="cr ${cls}"><div class="cr-in">${ps.map((p, i) => `<div class="cr-c">${playerCard(p, { px: 170, ...opts })}${under(p, i)}</div>`).join("")}</div></div>`;
}

// ---------- a sortable ranking table (players here, teams in teams.js) ----------
// st.sort = {key, dir}; a click on a column header sorts by it (again: the other way); unrated rows sort as no value (last)
export const SORT = {
  rank: [(r) => (r.games ? r.rank : null), 1], name: [(r) => r.name.toLowerCase(), 1], made: [(r) => r.made || null, -1], elo: [(r) => (r.games ? r.elo : null), -1],
  games: [(r) => r.games, -1], wdl: [(r) => (r.games ? (r.w + r.d / 2) / r.games : null), -1], agf: [(r) => (r.games ? r.agf : null), -1],
  aga: [(r) => (r.games ? r.aga : null), 1], teams: [(r) => r.teams ?? null, -1],
};
export function sortRows(rows, sort) {
  const [val] = SORT[sort.key] || SORT.rank, dir = sort.dir;
  return rows.map((r) => [val(r), r]).sort((a, b) => (a[0] == null) - (b[0] == null) || (a[0] < b[0] ? -dir : a[0] > b[0] ? dir : a[1].name.localeCompare(b[1].name))).map((x) => x[1]);
}
const madeText = (iso) => (iso ? new Date(iso + "T12:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "–");
export const eloCell = (r, provTitle) => (r.games ? `<span class="rk-elo"><b>${r.elo}</b><small>±${r.pm}</small>${r.placed ? "" : `<em title="${esc(provTitle)}">prov.</em>`}</span>` : { text: "unrated", color: "var(--g-muted)" });
// the common columns of both rankings after the name: created, Elo, games, W-D-L, scored, conceded
export const RANK_COLS = [{ t: "Created", w: 110, k: "made" }, { t: "Elo", w: 120, a: "r", k: "elo" }, { t: "Games", w: 66, a: "r", k: "games" },
  { t: "W-D-L", w: 96, a: "r", k: "wdl" }, { t: "Scored", w: 70, a: "r", k: "agf" }, { t: "Conceded", w: 82, a: "r", k: "aga" }];
export const rankCells = (r, provTitle) => [{ text: madeText(r.made), color: "var(--g-muted)" }, eloCell(r, provTitle), r.games || "–",
  r.games ? `${r.w}-${r.d}-${r.l}` : "–", r.games ? r.agf ?? "–" : "–", r.games ? r.aga ?? "–" : "–"];
// draws `rows` into `host` with clickable headers; repaint() is called after a new sort
export function rankTable(host, cols, rows, sort, repaint) {
  const shown = cols.map((c) => ({ ...c, t: c.k && sort.key === c.k ? c.t + (sort.dir > 0 ? " ↑" : " ↓") : c.t }));
  host.innerHTML = table(shown, rows);
  host.querySelectorAll("th").forEach((th, i) => {
    const k = cols[i].k;
    if (!k) return;
    th.classList.add("sortable");
    th.title = k === "wdl" ? "Sort by points per game (a draw is half a win)" : "Sort by this column (again: the other way)";
    th.onclick = () => { sort.dir = sort.key === k ? -sort.dir : SORT[k][1]; sort.key = k; repaint(); };
  });
  fillArt(host);
}
// the ratings of one size, fetched once per page visit
export async function ratingsOf(size) {
  G.rk = G.rk || {};
  if (!G.rk[size]) G.rk[size] = api("/api/game/rankings?size=" + size).catch((e) => { G.rk[size] = null; throw e; });
  return G.rk[size];
}
export const sizeOk = (n) => (SIZES.includes(n) ? n : 5);

// ---------- the album: every player who can play a size as a sticker, with its Elo there ----------
const PER = 8;                                                       // stickers on a page (four by two)
const SECTIONS = [...TIERS.map(([k, l, at]) => [k, l, `Elo ${at} and up`]), ["", "Base", "Under 1700, or not placed yet"]];
// the book's pages: every section starts a new page, its last page is filled up with empty places
function bookOf(rows) {
  const pages = [];
  for (const [tier, label, hint] of SECTIONS) {
    const xs = rows.filter((r) => r.tier === tier), n = Math.ceil(xs.length / PER);
    for (let k = 0; k < n; k++) pages.push({ tier, label, hint, k, n, of: xs.length, rows: xs.slice(k * PER, (k + 1) * PER) });
  }
  return pages;
}
const MENU = ["#/game", "Menu"];
export async function playersList(size) {
  size = sizeOk(size || prefs.rankSize);
  prefs.rankSize = size; savePrefs();
  Nav.set("#/game/players/size/" + size);
  if (state.size !== size) Object.assign(state, { size, at: "" });
  if (state.find) Object.assign(state, { kind: "", pos: "", q: "" });   // opened on one player: no filter may hide it
  G.rk = {};                                                          // fresh ratings on every visit (the server keeps refining them)
  const v = mount(dash("Players", `<div class="al-book" id="al-book"><div class="ds-empty">Opening the album…</div></div><nav class="al-tabs" id="al-tabs" aria-label="Sections"></nav><div class="al-foot" id="al-foot"></div>`, {
    tabs: SIZES.map((n) => `${n}v${n}`), tab: size - 1, cls: "al", parent: MENU, keys: [["← →", "turn the page"], ["1-5", "size"], ["/", "search"], ["Esc", "back"]],
    right: `<input id="pl-q" class="pl-q" type="search" placeholder="Name, style, number" aria-label="Search players" value="${esc(state.q)}"><span id="al-dd" class="al-dd"></span><a class="ks-go" href="#/game/build">Build a team</a>` }));
  wireTabs(v, (i) => go("#/game/players/size/" + (i + 1)));
  const refill = (k) => (x) => { state[k] = x; fill(true); };
  const lists = [...(size > 1 ? [dropdown([["", "Any position"], ...POSITIONS], state.pos, refill("pos"), "Position")] : []),
    dropdown([["", "Any brain"], ...KINDS.slice(1)], state.kind, refill("kind"), "Brain"), dropdown(Object.entries(ALBUM_SORT).map(([k, [l]]) => [k, l]), state.sort, refill("sort"), "Sort by")];
  $("#al-dd", v).append(...lists.map((l) => l.el));
  const book = $("#al-book", v), narrow = matchMedia("(max-width: 1000px), (max-height: 600px)");
  const pg = pager((d) => turn(d));
  $("#al-foot", v).append(pg.el);
  let rk = null;
  try { rk = await ratingsOf(size); }
  catch (e) { rk = { players: [], matches: 0, error: e.message }; }
  if (!v.isConnected || !book.isConnected) return;
  const byPlayer = Object.fromEntries((rk.players || []).map((r) => [r.player, r]));
  const all = G.cat.players.filter((p) => p.sizes.includes(size)).map((p) => {
    const r = byPlayer[p.id] || { games: 0 };
    return { ...r, p, name: p.name, number: p.number ?? 1e9, tier: tierOf(r),
      text: `${p.name} ${tagText({ position: r.position, tags: p.tags })} ${p.brain} ${cardNo(p.number)}`.toLowerCase() };
  });
  let me = null, pages = [], at = 0;                                   // at: the left page (an even number while two are open)
  const step = () => (narrow.matches ? 1 : 2);
  const sticker = (r) => `<div class="al-st">${r.you ? youCard(r, size) : playerCard(r.p, { size, rating: r, position: r.position || null })}<span>${esc(r.name)}</span></div>`;
  // one page as an element; side: "l" or "r" (where it lies)
  function pageEl(i, side) {
    const p = pages[i], el = document.createElement("section");
    el.className = `al-page ${side} ${p ? p.tier || "base" : "blank"}`;
    if (!p) { el.innerHTML = pages.length || i % 2 ? "" : '<div class="ds-empty">No player matches</div>'; return el; }
    el.innerHTML = `<header><b>${p.label}</b><span title="${p.hint}">${p.k * PER + 1}–${p.k * PER + p.rows.length} of ${p.of}</span></header>
      <div class="al-grid">${p.rows.map(sticker).join("")}${'<div class="al-st"><i class="al-empty"></i><span></span></div>'.repeat(PER - p.rows.length)}</div><footer>${i + 1}</footer>`;
    return fillArt(el);
  }
  // turning: the page in between swings over the spine (to its edge, then the next one from its edge), the others lie still. A second
  // turn while one is running ends the first at once
  let running = [];
  const settle = () => { const r = running; running = []; for (const f of r) f(); };
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  function open(to, d) {
    settle();
    const two = step() === 2, old = [...book.querySelectorAll(".al-page")];
    at = Math.max(0, Math.min(to, Math.max(0, pages.length - 1))); if (two) at -= at % 2;
    const now = two ? [pageEl(at, "l"), pageEl(at + 1, "r")] : [pageEl(at, "r")];
    if (pages[at]) state.at = `${pages[at].tier}/${pages[at].k}`;
    if (!d || still || old.length !== now.length) { book.replaceChildren(...now); label(); return; }
    book.append(...now);
    label();
    const rot = (deg) => `perspective(3200px) rotateY(${deg}deg)`;
    // the page that goes up (of the old ones) and the page that comes down (of the new ones)
    const up = d > 0 ? old[old.length - 1] : old[0], down = d > 0 ? now[0] : now[now.length - 1];
    for (const el of old) el.style.zIndex = 2; for (const el of now) el.style.zIndex = 1;
    let moves;
    if (two) { up.style.zIndex = 3; down.style.zIndex = 4; const s = d > 0 ? -90 : 90;
      moves = [up.animate([{ transform: rot(0), opacity: 1, easing: "ease-in", offset: 0 }, { transform: rot(s), opacity: 1, offset: 0.5 }, { transform: rot(s), opacity: 0, offset: 0.5 }, { transform: rot(s), opacity: 0, offset: 1 }], { duration: 440, fill: "both" }),
        down.animate([{ transform: rot(-s), opacity: 0, offset: 0 }, { transform: rot(-s), opacity: 0, offset: 0.5 }, { transform: rot(-s), opacity: 1, easing: "ease-out", offset: 0.5 }, { transform: rot(0), opacity: 1, offset: 1 }], { duration: 440, fill: "both" })]; }
    else { const el = d > 0 ? up : down; el.style.zIndex = 4; moves = [el.animate(d > 0 ? [{ transform: rot(0) }, { transform: rot(-90) }] : [{ transform: rot(-90) }, { transform: rot(0) }], { duration: 300, easing: "ease-in-out", fill: "both" })]; }
    const end = () => { for (const m of moves) m.cancel(); for (const el of old) el.remove(); for (const el of now) el.style.zIndex = ""; };
    running = [end];
    Promise.all(moves.map((m) => m.finished)).then(() => { if (running[0] === end) settle(); }, () => {});
  }
  function label() {
    const n = pages.length, two = step() === 2;
    pg.set(at, n - (two ? 1 : 0), two && n > 1 ? `Pages ${at + 1}–${Math.min(n, at + 2)} of ${n}` : "");
    pg.el.querySelector("button:last-child").disabled = at + step() >= n;
    const cur = pages[at]?.tier, host = $("#al-tabs", v);
    host.innerHTML = SECTIONS.map(([k, l, hint]) => { const i = pages.findIndex((p) => p.tier === k);
      return `<button type="button" class="${k || "base"}${i >= 0 && (k === cur || (two && pages[at + 1]?.tier === k)) ? " on" : ""}" data-i="${i}" title="${hint}" ${i < 0 ? "disabled" : ""}><b>${l}</b><small>${i < 0 ? 0 : pages[i].of}</small></button>`; }).join("");
    for (const b of host.children) { b.onmousedown = (e) => e.preventDefault(); b.onclick = () => { const i = +b.dataset.i; open(i, Math.sign((two ? i - (i % 2) : i) - at)); }; }
  }
  const turn = (d) => { const to = at + d * step(); if (to >= 0 && to < pages.length) open(to, d); };
  // the rows behind the book: the filters and the search, you among them at your Elo (Ranked, web/game/ranked.js; never part of their ratings)
  function fill(first) {
    const pos = size > 1 ? state.pos : "", q = state.q.trim().toLowerCase();                          // 1v1: nobody has a position without teammates
    const rows = all.filter((r) => (!pos || r.position?.id === pos) && inKind(r.p, state.kind) && (!q || r.text.includes(q)));
    if (me && me.games && !state.kind && !pos && (!q || "you ranked #0000".includes(q))) rows.push({ ...me, you: true, name: "You", number: 0, tier: tierOf(me) });
    rows.sort((a, b) => ALBUM_SORT[state.sort][1](a, b) || a.name.localeCompare(b.name));
    pages = bookOf(rows);
    const on = state.find ? pages.findIndex((p) => p.rows.some((r) => r.p?.id === state.find)) : -1;
    state.find = "";
    open(first ? 0 : Math.max(0, on >= 0 ? on : pages.findIndex((p) => `${p.tier}/${p.k}` === state.at)), 0);
  }
  $("#pl-q", v).oninput = (e) => { state.q = e.target.value; fill(true); };
  narrow.onchange = () => { if (book.isConnected) open(at, 0); };
  fill(false);
  api("/api/game/ranked").then((st) => { me = st.sizes[String(size)]; if (book.isConnected && me && me.games && !running.length) fill(false); }).catch(() => {});
  let x0 = null;                                                       // a swipe turns the page
  book.addEventListener("touchstart", (e) => { x0 = e.touches[0].clientX; }, { passive: true });
  book.addEventListener("touchend", (e) => { const d = x0 == null ? 0 : e.changedTouches[0].clientX - x0; x0 = null; if (Math.abs(d) > 60) turn(d < 0 ? 1 : -1); }, { passive: true });
  G.padHints = { lr: "page" };
  G.keyHandler = (e, down) => {
    if (!down) return;
    const inField = document.activeElement?.tagName === "INPUT", d = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
    if (d && !inField) { e.preventDefault(); turn(d); return; }
    if (e.repeat) return;
    if (e.key === "Escape") { if (inField) document.activeElement.blur(); else Nav.back(MENU); }
    else if (e.key === "/" && !inField) { e.preventDefault(); $("#pl-q", v).focus(); }
    else if (!inField && e.key >= "1" && e.key <= "5") go("#/game/players/size/" + e.key);
  };
}

// ---------- one player: its card, what to do with it and about it at the left; its numbers of one size at the right ----------
const ORIGIN_LABEL = { made: "Added", from: "Made from", line: "Line", team: "Was the net of", legacy_elo: "Old 5v5 Elo (team ladder)", checkpoint: "Checkpoint",
  size: "Trained at", updated: "New net" };
const ORIGIN_SKIP = new Set(["start", "run", "lab"]);   // start: not useful; run: its own row; lab: the kind says it
const originVal = (k, val) => (k === "size" ? `${val}v${val}` : k === "made" || k === "updated" ? esc(madeText(String(val))) : esc(String(val)));
// the headline Elo: 5v5, else the largest size it is rated at
export function headline(p) {
  const rs = p.ratings || {};
  const n = [5, 4, 3, 2, 1].find((k) => rs[String(k)]?.games);
  return n ? { size: n, ...rs[String(n)] } : null;
}
// the back of a player's card: where it stands on the pitch and its five best key numbers (c: a card of elo/metrics.py, or null while there
// is none), who it plays like and its record r (a row of /api/game/rankings, or your ranked status)
function cardBack(c, like, r, facts = []) {
  const r2 = (x) => (x == null ? "–" : (Math.round(x * 100) / 100).toString());
  const best = c && c.shown ? (c.key_stats || []).map((k) => c.metrics.find((m) => m.key === k)).filter((m) => m && m.better && m.dir_pct != null)
    .sort((a, b) => b.dir_pct - a.dir_pct).slice(0, 5) : [];
  return `${c?.heat?.all ? heatPitch(c.heat) : ""}${best.length ? cardBars(best.map((m) => [m.label, m.dir_pct])) : '<p class="pc-few">Too few matches yet to compare its numbers with the other players.</p>'}
    ${like?.length ? `<p class="pc-like"><span>Plays like</span> ${esc(like.map((x) => x.name).join(", "))}</p>` : ""}
    ${cardTiles([["Games", r?.games || 0], ["W-D-L", r?.w != null ? `${r.w}-${r.d}-${r.l}` : "–"], ...facts, ["Scored", r?.games ? r2(r.agf) : "–"], ["Conceded", r?.games ? r2(r.aga) : "–"]])}`;
}
const STAT_TABS = [["key", "Key stats"], ...STAT_GROUPS.map((g) => [g]), ["style", "Style"]];
// your stat card into `host` (a .gp-card), a section behind each pill: c = a card (elo/metrics.py card or outside_card), words = {title, from (where the
// numbers come from), few (said while there are too few matches for a comparison)}
export function statsCard(host, c, words) {
  const rows = (tab) => (tab === "key" ? (c.key_stats || []).map((k) => c.metrics.find((m) => m.key === k))
    : c.metrics.filter((m) => (tab === "style" ? STYLE_GROUPS.includes(m.group) : m.group === tab))).filter((m) => m && m.v != null);
  const tabs = STAT_TABS.filter(([k]) => rows(k).length);
  let tab = "key";
  const draw = () => {
    host.innerHTML = `<h2 title="Per 90 s of play (one rated match), ${esc(words.from)}. The bar: where it stands among the ${c.size}v${c.size} players, full is best; the notch is the middle player.">${esc(words.title)}<span class="sp"></span><small>${c.shown ? "per 90 s" : esc(words.few)}</small></h2>${gradeBlock(c.grade, words.of)}
      <div class="pl-seg pl-stattabs" role="tablist">${tabs.map(([k, l]) => `<button type="button" role="tab" data-tab="${k}" class="${k === tab ? "on" : ""}" aria-selected="${k === tab}">${esc(l || k)}</button>`).join("")}</div>
      <div class="pl-prs slim ds-grow ds-scroll"${tab === "style" ? ' title="Style numbers have no better side: the bar is how high it is"' : ""}>${rows(tab).map((m) => statRow(m, c.shown)).join("")}</div>`;
    for (const b of host.querySelectorAll("[data-tab]")) b.onclick = () => { tab = b.dataset.tab; draw(); };
  };
  draw();
}
// "Where it plays" into `host`: the heatmap of a card (c.heat), or nothing
export function heatBlock(host, c, title, who) {
  if (!host || !c.heat || !c.heat.all) return;
  host.innerHTML = `<h3 class="pl-h3" title="${esc(who)} time on the pitch in ${c.heat.matches} ${c.size}v${c.size} match${c.heat.matches === 1 ? "" : "es"}, attacking right">${esc(title)}</h3>${heatPitch(c.heat)}`;
  host.hidden = false;
}
const playerFacts = (p) => [["Made", madeText((p.origin || {}).made)]];
// the sections of a player's page, by their name in the address. The left column is the first one's; the others have the whole width
const SECTIONS_OF = [["overview", "Overview"], ["stats", "All stats"], ["ratings", "Ratings"]];
// the metrics in three panels: [title, its title among the key stats, the groups of elo/metrics.py in it with the name shown]
const PANELS = [["Attack", "Attack", [["Attack", "Shooting"], ["Creating", "Creating"]]], ["On the ball", "On the ball", [["Passing", "Passing"], ["Dribbling", "Dribbling"]]],
  ["Defence and work", "Defence", [["Defending", "Defending"], ["Keeping", "Keeping"], ["Work", "Work"]]]];
const BALL = [["all", "All play"], ["in", "Our ball"], ["out", "Their ball"]];
const shortId = (id) => String(id).replace(/^player:/, "");
const playerUrl = (id, size, section = "") => `#/game/players/${encodeURIComponent(id)}${size ? "/" + size : ""}${section ? "/" + section : ""}`;
const half = (lo, hi) => Math.round((hi - lo) / 2);
const kv = (k, v, tip = "") => `<div class="pl-kv"${tip ? ` title="${esc(tip)}"` : ""}><span>${k}</span><b>${v}</b></div>`;
const SINGLE_TIP = "The player alone: its Elo from mixed teams of players near its level. The average rule-based player is 1500.";
const SQUAD_TIP = "A team made of copies of it, against other players' squads. Its own scale: never compared with the single Elo.";
const GRADE_TIP = "How well it plays on average, 3 to 10, 6.0 to start each match. Measured mostly against players near its level: the Elo says who is stronger.";

// the sizes as one slim selector: the Elo at each, the size shown marked. x(k): the rating there ({games, elo, pm, placed}), url(k): the page
// at that size, can(k): whether it plays it; pm: with the ± (a page without the Strength panel)
const sizeStrip = (n, x, url, { can = () => true, none = "unrated", pm = false } = {}) => `<nav class="pl-sizes" aria-label="Team size">${SIZES.map((k) => {
  const r = x(k), has = r && r.games, inner = `${k}v${k}<b>${has ? r.elo : "–"}</b>${pm && has ? `<small>±${r.pm}</small>` : ""}`;
  if (!can(k)) return `<span class="off" title="Does not play ${k}v${k}">${inner}</span>`;
  return `<a data-size="${k}" href="${url(k)}"${k === n ? ' class="on" aria-current="true"' : ""} title="Everything at ${k}v${k}: ${has ? `Elo ${r.elo} ±${r.pm}${r.placed ? "" : ", provisional"}` : none}">${inner}</a>`;
}).join("")}</nav>`;
// the three ratings of a size in one panel: x = its row of the ranking (api.player_stats rating), g = its grade
function strength(x, g, rated) {
  const col = (label, tip, v, pm, sub) => `<div title="${esc(tip)}"><small>${label}</small><b>${v}${pm != null ? `<i>±${pm}</i>` : ""}</b><span>${sub}</span></div>`;
  const has = x && x.games, sq = x && x.squad_elo != null && x.squad_games;
  return `<h2>Strength</h2><div class="pl-str">${col("Single Elo", SINGLE_TIP, has ? Math.round(x.elo) : "–", has ? half(x.lo, x.hi) : null, !has ? "no match yet" : x.placed ? `#${x.rank} of ${rated}` : "provisional")}
    ${col("Squad Elo", SQUAD_TIP, sq ? Math.round(x.squad_elo) : "–", sq ? half(x.squad_lo, x.squad_hi) : null, !sq ? "no squad match yet" : x.squad_placed ? "a team of its copies" : "provisional")}
    ${col("Grade", GRADE_TIP, g?.grade != null ? g.grade.toFixed(2) : "–", g?.grade != null ? ((g.grade_hi - g.grade_lo) / 2).toFixed(2) : null, g?.grade != null ? `${g.grade_n} matches` : `from ${g?.min_matches || 30} matches`)}</div>`;
}
// the ten key stats in three groups
const keyStats = (c) => {
  const ms = (c.key_stats || []).map((k) => c.metrics.find((m) => m.key === k)).filter((m) => m && m.v != null);
  return PANELS.map(([, title, gs]) => [title, ms.filter((m) => gs.some(([g]) => g === m.group))]).filter(([, xs]) => xs.length)
    .map(([title, xs]) => `<h3 class="pl-g">${title}</h3>${xs.map((m) => statRow(m, c.shown)).join("")}`).join("");
};
// "All stats": every metric in three panels, a row opens the spread of all the players; then where it plays and its style numbers
function allStats(host, d, name) {
  const c = d.card;
  if (!c) { host.innerHTML = `<section class="gp-card"><div class="ds-empty">No rated ${d.size}v${d.size} match measured yet</div></section>`; return; }
  const of = (g) => c.metrics.filter((m) => m.group === g && m.v != null), rows = (ms) => `<div class="pl-prs slim all">${ms.map((m) => statRow(m, c.shown, { full: true, open: false })).join("")}</div>`;
  const group = ([g, label]) => (of(g).length ? `<h3 class="pl-g">${label}${c.groups?.[g] != null && c.shown ? `<small title="The average of its places in this group: 50 is the middle player">${c.groups[g]} of 100</small>` : ""}</h3>${rows(of(g))}` : "");
  const silent = c.metrics.find((m) => m.key === "calls")?.v === 0, style = STYLE_GROUPS.flatMap((g) => (g === "Talk" && silent ? [] : of(g))), depth = c.metrics.find((m) => m.key === "depth") || {};
  host.innerHTML = `${PANELS.map(([title, , gs]) => `<section class="gp-card"><h2>${title}<span class="sp"></span><small>per 90 s</small></h2>${gs.map(group).join("")}</section>`).join("")}
    <section class="gp-card pl-where"><div><h2 class="ds-h">Where it plays</h2><div class="pl-seg pl-ball">${BALL.map(([k, l]) => `<button type="button" data-ball="${k}">${l}</button>`).join("")}</div><div id="pl-ballmap"></div></div>
      <div><h2 class="ds-h">Style</h2><p class="g-caption">Grey bars, here and in the panels, have no better side: they show how high it is.</p>${rows(style)}${silent ? '<p class="g-caption">It makes no calls to its teammates.</p>' : ""}</div></section>`;
  const heat = (part) => {
    $("#pl-ballmap", host).innerHTML = c.heat?.all ? `${heatPitch(c.heat, part, depth.v ?? null, depth.med ?? null)}<p class="pl-legend"><span><i class="me"></i>its average place</span><span><i></i>the middle player's</span></p>` : '<p class="g-caption">No map yet: it comes with its next rated matches.</p>';
    for (const b of host.querySelectorAll("[data-ball]")) { const on = b.dataset.ball === part; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); }
  };
  heat("all");
  host.onclick = (e) => {
    const ball = e.target.closest("[data-ball]"), row = e.target.closest("[data-metric]");
    if (ball) heat(ball.dataset.ball);
    if (!row) return;
    const open = row.getAttribute("aria-expanded") !== "true";
    row.setAttribute("aria-expanded", String(open)); row.classList.toggle("open", open);
    if (open) row.insertAdjacentHTML("afterend", spread(c.metrics.find((m) => m.key === row.dataset.metric), d.top, name)); else row.nextElementSibling?.classList.contains("pl-spread") && row.nextElementSibling.remove();
  };
}
// "Ratings": its single Elo with its record and its line over time, its squad's Elo, its grade and what it is made of
function allRatings(host, d) {
  const x = d.rating || {}, g = d.card?.grade, r2 = (v) => (v == null ? "–" : v.toFixed(2)), goals = "Per match, corrected for how strong the opponents were";
  const big = (v, pm, right = "") => `<div class="pl-big"><b>${v}</b><span>±${pm}</span>${right ? `<em>${right}</em>` : ""}</div>`;
  const wdl = () => `<div class="pl-wdl"><p><span>${x.games} games</span><span>${x.w} won, ${x.d} drawn, ${x.l} lost</span></p><div aria-hidden="true">${[["w", x.w], ["d", x.d], ["l", x.l]].map(([k, v]) => (v ? `<i class="${k}" style="flex:${v}"></i>` : "")).join("")}</div></div>`;
  const single = x.games ? `${big(Math.round(x.elo), half(x.lo, x.hi), x.placed ? `#${x.rank} of ${d.rated}` : "provisional")}<div class="pl-elo" id="pl-elo"></div>${wdl()}${kv("Surely between", `${Math.round(x.lo)} and ${Math.round(x.hi)}`, "The 95% interval")}${kv("Scored / conceded per match", `${r2(x.agf)} / ${r2(x.aga)}`, goals)}` : '<p class="g-caption">Not rated at this size yet.</p>';
  const squad = x.squad_elo != null && x.squad_games ? `${big(Math.round(x.squad_elo), half(x.squad_lo, x.squad_hi), x.squad_placed ? "" : "provisional")}${kv("Surely between", `${Math.round(x.squad_lo)} and ${Math.round(x.squad_hi)}`, "The 95% interval")}${kv("Games", x.squad_games)}${kv("Scored / conceded per match", `${r2(x.squad_agf)} / ${r2(x.squad_aga)}`, goals)}` : '<p class="g-caption">Its squad has not played at this size yet.</p>';
  const grade = g?.grade != null ? `${big(r2(g.grade), ((g.grade_hi - g.grade_lo) / 2).toFixed(2), `middle player ${r2(g.median)}`)}${gradeBars(g)}${kv("7 or more", `${Math.round(100 * g.good)}% of its matches`)}${kv("Below 5.5", `${Math.round(100 * g.poor)}% of its matches`)}${kv("Best match", g.best.toFixed(1))}` : `<p class="g-caption">From ${g?.min_matches || 30} graded matches (${g?.grade_n || 0} so far).</p>`;
  host.innerHTML = `<section class="gp-card"><h2>Single Elo</h2><p class="g-caption">${SINGLE_TIP}</p>${single}</section>
    <div class="ds-col"><section class="gp-card"><h2>Squad Elo</h2><p class="g-caption">${SQUAD_TIP}</p>${squad}</section>
      <section class="gp-card"><h2>Grade${g?.grade != null ? `<span class="sp"></span><small>${d.card.matches} matches, ${Math.round(d.card.minutes)} min</small>` : ""}</h2><p class="g-caption">${GRADE_TIP}</p>${grade}</section></div>`;
}
// "About": its brain (the settings of a rule-based one), its teams, how it was made; the long text folded
function about(p) {
  const al = algorithmOf(p.algorithm), teams = teamsOf(p);
  const bars = al ? Object.entries(p.settings || {}).map(([k, val]) => `<div class="pl-bar"><span>${esc(al.settings[k] || k)}</span><i><b style="width:${Math.round(100 * Math.max(0, Math.min(1, val)))}%"></b></i></div>`).join("") : "";
  const origin = Object.entries(p.origin || {}).filter(([k]) => !ORIGIN_SKIP.has(k)).map(([k, val]) => kv(esc(ORIGIN_LABEL[k] || k), originVal(k, val))).join("");
  const more = (title, text) => (text ? `<details class="pl-more"><summary>${title}</summary><p>${esc(text)}</p></details>` : "");
  const inTeams = teams.map((t) => `<a class="pl-link" href="#/game/teams/${encodeURIComponent(t.id)}" title="${esc(t.league_name)}, ×${t.lineup.filter((x) => x === p.id).length}">${esc(t.name)}</a>`).join(", ");
  return `<section class="gp-card pl-about"><h2>About</h2><div>${kv("Brain", esc(p.brain))}${bars ? `<div class="pl-bars">${bars}</div>` : ""}${teams.length ? kv(teams.length > 1 ? "Teams" : "Team", inTeams) : ""}${origin}
    ${more("How it decides", al?.description)}${more(p.run ? "Training notes" : "Notes", p.description)}</div></section>`;
}
// section: a name of SECTIONS_OF; size: 1 to 5, else its headline size. Both are in the address, so a link can open either
export function playerPage(id, size, section = "") {
  id = shortId(id);
  const p = G.playerById[id];
  if (!p) { Nav.replace("#/game/players"); return; }
  const h = headline(p), n = p.sizes.includes(size) ? size : h?.size || p.sizes[p.sizes.length - 1] || 5, r = (p.ratings || {})[String(n)];
  let tab = Math.max(0, SECTIONS_OF.findIndex(([k]) => k === section));
  const address = () => Nav.set(playerUrl(id, n, tab ? SECTIONS_OF[tab][0] : ""));
  address();
  const up = ["#/game/players/size/" + n, "Players"], album = Nav.from(up).page !== "album";   // not opened from the album: it has its own button
  const teams = teamsOf(p), kit = Draw.playerFace(p, G.byId);
  const pos = n === 1 ? null : p.position || (p.tags || [])[0];
  const cardOf = (top, back) => stickerCard({ name: p.name, faceHtml: cardFace(p, 264), elo: r?.games ? r.elo : null, eloLabel: r?.games ? `Elo ${n}v${n}` : "not rated yet", number: p.number, tier: tierOf(r),
    tag: top ? top.label : KIND_SHORT[p.kind] || p.kind, team: teams[0], c1: kit.c1, c2: kit.c2, back });
  const wait = '<div class="ds-empty">Reading its matches…</div>';
  const act = (ic, label, tip, href) => `<a class="ks-btn2" href="${href}" title="${esc(tip)}">${icon(ic, 17)}${label}</a>`;
  const v = mount(dash(p.name, `<div class="pl-left ds-scroll" data-part="0">${cardOf(pos, cardBack(null, [], r, playerFacts(p)))}
        <div class="pl-acts">${r?.games ? act("resume", "Matches", `Watch its ${n}v${n} matches`, `#/replays?player=${encodeURIComponent(id)}&size=${n}&kind=squad`) : ""}${act("compare", "Compare", "Compare it with another player", `#/compare?a=${encodeURIComponent(id)}&size=${n}`)}</div>
        ${p.run ? `<a class="pl-run" href="#/run/${encodeURIComponent(p.run)}" title="Open the Lab run that trained this player: its settings, training curves and checks">${icon("flask", 19)}<span><b>Training run</b><small>${esc(p.run)}</small></span>${icon("external", 16)}</a>` : ""}
        ${about(p)}</div>
      <div class="ds-col">${sizeStrip(n, (k) => (p.ratings || {})[String(k)], (k) => playerUrl(id, k), { can: (k) => p.sizes.includes(k) })}
        <section class="gp-card" id="pl-str" data-part="0">${strength(null, null, 0)}</section>
        <div class="pl-pair ds-grow" data-part="0"><section class="gp-card"><h2>How it plays</h2><div class="ds-grow ds-scroll pl-how" id="pl-how">${wait}</div></section><section class="gp-card" id="pl-play">${wait}</section></div>
        <div class="pl-all ds-grow ds-scroll" id="pl-all" data-part="1">${wait}</div>
        <div class="pl-rate ds-grow ds-scroll" id="pl-rate" data-part="2">${wait}</div></div>`, {
    tabs: SECTIONS_OF.map(([, l]) => l), tab, cls: "pl", parent: up, keys: [["1-5", "size"], ["← →", "section"], ["Enter", "build a team with this player"], ...(album ? [["A", "its place in the album"]] : []), ["Esc", "back"]],
    right: `${album ? `<a class="ks-btn2 pl-ic" id="pl-album" href="${up[0]}" title="Its place in the album of all the players">${icon("people", 18)}Album</a>` : ""}<button type="button" class="ks-go pl-ic" id="pl-build">${icon("team", 18)}Build a team</button>` }));
  const body = $(".ds-body", v);
  body.classList.add("pl-dash");
  let stats = null, drawn = false;                                    // the answer, and whether the Elo line has been drawn (it needs its size)
  const show = (k) => {
    tab = k; address();
    for (const b of v.querySelectorAll(".ds-tabs [data-tab]")) { const on = +b.dataset.tab === k; b.classList.toggle("on", on); b.setAttribute("aria-selected", String(on)); }
    for (const el of body.querySelectorAll("[data-part]")) el.hidden = el.dataset.part !== String(k);
    body.classList.toggle("wide", k > 0);
    const line = $("#pl-elo", body);
    if (k === 2 && line && !drawn) { drawn = true; eloChart(line, stats.history, true, { time: true, what: "Single Elo over time", none: "No rating yet", one: "The line starts with its next matches" }); }
  };
  show(tab);
  wireTabs(v, show);
  wireCard($(".pc", v));
  const resize = (k) => { if (k !== n && p.sizes.includes(k)) playerPage(id, k, SECTIONS_OF[tab][0]); };
  for (const a of body.querySelectorAll("[data-size]")) a.onclick = (e) => { if (e.metaKey || e.ctrlKey || e.shiftKey) return; e.preventDefault(); resize(+a.dataset.size); };
  const build = () => { G.builderSeed = p.id; go("#/game/build"); };
  $("#pl-build", v).onclick = build;
  const toAlbum = $("#pl-album", v);
  if (toAlbum) toAlbum.onclick = () => { state.find = id; };
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    if (e.key === "Escape") Nav.back(up);
    else if (toAlbum && (e.key === "a" || e.key === "A") && !e.metaKey && !e.ctrlKey) toAlbum.click();
    else if (e.key >= "1" && e.key <= "5") resize(+e.key);
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); show((tab + (e.key === "ArrowLeft" ? SECTIONS_OF.length - 1 : 1)) % SECTIONS_OF.length); }
    else if (e.key === "Enter" && !["A", "BUTTON", "SUMMARY"].includes(document.activeElement?.tagName)) { e.preventDefault(); build(); }
  };
  // every number of the size comes in one answer (web/backend/api.py player_stats)
  api(`/api/game/player_stats?id=${encodeURIComponent(id)}&size=${n}`).then((d) => {
    if (!body.isConnected) return;
    stats = d;
    const c = d.card, st = c && c.style && c.style.enough ? c.style : null, x = d.rating, like = (st?.like || []).map((q) => ({ ...q, id: shortId(q.id) }));
    $("#pl-str", v).innerHTML = strength(x, c?.grade, d.rated);
    $(".pc-body", v).innerHTML = cardBack(c, like, x, playerFacts(p));
    $(".pc-front .pc-name em", v).textContent = (st && (st.position || st.tags[0])?.label) || KIND_SHORT[p.kind] || p.kind;
    $("#pl-how", v).innerHTML = st ? `<p class="gt-plays" title="From its rated ${n}v${n} matches, compared with every player of that size: ${STYLE_NOTE}">${esc(st.text)}</p>${styleRows(st, "its")}<div id="pl-heat" hidden></div>
      ${like.length ? `<p class="g-caption">Plays like ${like.map((q) => `<a class="pl-link" href="${playerUrl(q.id, n)}">${esc(q.name)}</a>`).join(", ")}</p>` : ""}`
      : `<p class="g-caption">Not enough rated ${n}v${n} matches yet${c ? ` (${c.matches} of ${c.min_matches})` : ""}</p><div id="pl-heat" hidden></div>`;
    if (c) heatBlock($("#pl-heat", v), c, "Where it plays", "Its");
    $("#pl-play", v).innerHTML = c ? `<h2 title="Per 90 s of play (one rated match), from ${c.matches} matches with random teammates. The bar: where it stands among the ${n}v${n} players, full is best; the notch is the middle player.">Key stats<span class="sp"></span><small>${c.shown ? "per 90 s" : "too few matches yet for a comparison"}</small></h2>
      <div class="pl-prs slim ds-grow ds-scroll">${keyStats(c)}</div><button type="button" class="pl-see" id="pl-more">All stats${icon("arrow", 16)}</button>` : `<div class="ds-empty">No rated ${n}v${n} match measured yet</div>`;
    if (c) $("#pl-more", v).onclick = () => show(1);
    allStats($("#pl-all", v), d, p.name);
    allRatings($("#pl-rate", v), d);
    show(tab);
  }).catch((e) => { if (body.isConnected) for (const q of ["#pl-how", "#pl-play", "#pl-all", "#pl-rate"]) $(q, v).innerHTML = `<p class="g-error">Its numbers could not be read: ${esc(e.message)}</p>`; });
}

// ---------- you: your own player page (#/game/players/you[/n]), from your Ranked matches (web/backend/ranked.py you) ----------
// the same card as a player's: your Elo per size (fitted against the players' ratings held fixed, never part of them), how you
// play (tags, the players you play like, where you stand on the pitch) and your match metrics with percentiles among the
// players of that size, measured by the same code as theirs (soccer/metrics) from your ranked matches
export const YOU_COLORS = { c1: "ffd54a", c2: "1d1d1f" };
export const youFace = (px, cls = "pl-face", bare = false) => Draw.faceTagSpec(Draw.faceSpec("you", YOU_COLORS, { bare }), px, cls);
export async function youPage(size) {
  const up = ["#/game/players", "Players"];
  const v = mount(dash("You", `<div class="pl-left ds-scroll" id="you-left"></div><div class="ds-col" id="you-main"><div class="ds-empty">Loading your matches…</div></div>`,
    { cls: "pl", parent: up, keys: [["1-5", "size"], ["Enter", "play ranked"], ["Esc", "back"]], right: '<span class="gp-pill" id="you-stand" hidden></span><a class="ks-go" href="#/game/ranked">Play ranked</a>' }));
  $(".ds-body", v).classList.add("pl-dash");
  let d;
  try { d = await api("/api/game/you" + (SIZES.includes(size) ? "?size=" + size : "")); }
  catch (e) { $("#you-main", v).innerHTML = `<p class="g-error">Your matches could not be read: ${esc(e.message)}</p>`; return; }
  if (!v.isConnected || !$("#you-main", v)) return;
  const n = d.size, r = d.sizes[String(n)], c = d.card, st = c && c.shown && c.style && c.style.enough ? c.style : null;
  Nav.set("#/game/players/you/" + n);
  const top = st && (st.position || st.tags[0]);
  $("#you-left", v).innerHTML = stickerCard({ name: "You", faceHtml: youFace(264, "pc-facecv", true), elo: r.games ? r.elo : null, eloLabel: r.games ? `Elo ${n}v${n}` : "not rated yet", number: 0, tier: tierOf(r),
    tag: top ? top.label : "Person", back: cardBack(c, st?.like, r), ...YOU_COLORS });
  const style = st
    ? `<p class="gt-plays" title="From your ranked ${n}v${n} matches, compared with every player of that size: ${STYLE_NOTE}">${esc(st.text)}</p>${styleRows(st, "your")}<div id="pl-heat" hidden></div>
      ${st.like.length ? `<p class="g-caption">You play like ${st.like.map((x) => `<a class="pl-link" href="${playerUrl(shortId(x.id), n)}">${esc(x.name)}</a>`).join(", ")}</p>` : ""}`
    : `<p class="g-caption">${c ? `${c.matches} of ${c.min_matches} ranked ${n}v${n} matches measured: your style shows from ${c.min_matches}` : `No ranked ${n}v${n} match measured yet`}</p><div id="pl-heat" hidden></div>`;
  $("#you-main", v).innerHTML = `${sizeStrip(n, (k) => d.sizes[String(k)], (k) => "#/game/players/you/" + k, { none: "no ranked match", pm: true })}
    <div class="pl-pair ds-grow"><section class="gp-card"><h2>How you play</h2><div class="ds-grow ds-scroll pl-how">${style}</div></section><section class="gp-card" id="pl-play"></section></div>`;
  if (!c) $("#pl-play", v).innerHTML = '<div class="ds-empty">No ranked match measured yet</div>';
  fillArt(v);
  wireCard($(".pc", v));
  if (c) {
    statsCard($("#pl-play", v), c, { title: "Ranked matches", from: `from your ${c.matches} ranked match${c.matches === 1 ? "" : "es"} (${c.minutes} min of play), on a random side`, of: "your",
      few: `Your percentiles show from ${c.min_matches} ranked matches.` });
    heatBlock($("#pl-heat", v), c, "Where you play", "Your");
  }
  if (r.games) ratingsOf(n).then((rk) => {                     // where you would stand among the players of that size
    const el = $("#you-stand", v);
    if (!el || !el.isConnected) return;
    const rated = (rk.players || []).filter((x) => x.games), above = rated.filter((x) => x.elo > r.elo).length;
    el.textContent = `#${above + 1} of ${rated.length + 1} at ${n}v${n}`;
    el.hidden = false;
  }).catch(() => {});
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    if (e.key === "Escape") Nav.back(up);
    else if (e.key >= "1" && e.key <= "5") go("#/game/players/you/" + e.key);
    else if (e.key === "Enter" && !["A", "BUTTON"].includes(document.activeElement?.tagName)) { e.preventDefault(); go("#/game/ranked"); }
  };
}
