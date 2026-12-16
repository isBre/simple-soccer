// The Game (web/game.js has the overview): the players. A player is a brain with a name (a rule-based algorithm and its settings,
// or a trained net); teams are line-ups of players (data/players, data/teams; README "Players and teams"). Every player decides
// alone, and every kind is shown alike: its strength is its Elo, its style the position and tags its match statistics earn (soccer/metrics/style.py).
// The list (#/game/players/size/<n>) is an album: one small card per player who can play that size (card.js: Elo from random pickup
// sides there, this machine's ratings, elo/; its metal, its number), filtered and sorted from the bar on top; the faces are drawn as
// they scroll into view. The sortable table of the same ratings is the Lab's Ranking page; teams are on teams.js teamRanking.
// One player (#/game/players/<id>) is its large card, whose back has its numbers, then how it plays (position, tags with their evidence, a
// generated sentence, the players it plays like), its brain and how it was made, where it plays (one heatmap from its rated matches) and
// what it does in them (its match metrics per 90 s, with a bar for where it stands among the players of that size: the same rows as the
// Lab's Player tab).
// You (#/game/players/you[/n]) get the same page from your Ranked matches (web/backend/ranked.py you), and a card in the album at your Elo.
import { TIERS, cardBars, cardNo, cardTiles, stickerCard, tierOf, wireCard } from "./card.js";
import { $, G, KIND_SHORT, api, esc, fillArt, go, mount, prefs, savePrefs, shell, table } from "./core.js";

export const KINDS = [["", "All"], ["rules", "Rule-based"], ["net", "Nets"], ["lab", "Lab runs"], ["il", "Imitation"]];   // lab: nets made from the Lab's runs (origin.lab); il: imitation of the user's play
const isIL = (p) => p.league === "il";
const isLab = (p) => p.kind === "net" && !!(p.origin || {}).lab && !isIL(p);
export const inKind = (p, kind) => !kind || (kind === "lab" ? isLab(p) : kind === "il" ? isIL(p) : p.kind === kind && !(kind === "net" && (isLab(p) || isIL(p))));
export const SIZES = [1, 2, 3, 4, 5];
const state = { kind: "", pos: "", tier: "", q: "", sort: "elo" };             // the album's filters, kept while the page is open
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
// "How it plays": a row for the position and one per tag, each with its evidence
const styleRows = (p, whose) => {
  const row = (chip, text) => `<div class="pl-kv pl-tagrow"><span>${chip}</span><b>${esc(text)}</b></div>`;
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
    ...(more.button ? {} : { href: "#/game/players/" + encodeURIComponent(p.id) }), ...more, attrs: `title="${esc(p.name)}" ${more.attrs || ""}` });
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
// draws the faces and crests of the cards in `host` as they scroll into view; called again after a repaint (the old cards are let go)
export function lazyArt(host, sel = ".pc") {
  host.lazySeen?.disconnect();
  const seen = host.lazySeen = new IntersectionObserver((es) => { for (const e of es) if (e.isIntersecting) { seen.unobserve(e.target); fillArt(e.target); } }, { rootMargin: "500px" });
  for (const c of host.querySelectorAll(sel)) seen.observe(c);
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

// ---------- the album: every player who can play a size as a small card, with its Elo there ----------
export async function playersList(size) {
  size = sizeOk(size || prefs.rankSize);
  prefs.rankSize = size; savePrefs();
  history.replaceState(null, "", "#/game/players/size/" + size);
  G.rk = {};                                                          // fresh ratings on every visit (the server keeps refining them)
  const select = (id, label, items) => `<select class="pl-sel" id="${id}" aria-label="${label}">${items.map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join("")}</select>`;
  const v = mount(shell(`<section class="gp-hero row pl-head"><div class="gt-info"><div class="gp-pill">Players · ${size}v${size}</div><h1 class="gt-name">Every player</h1>
      <p class="gt-plays">A rule-based brain or a trained net, with the same body and the same view of the match. Elo comes from pickup
      matches on random sides, played on this computer (${size} per side); the average rule-based player is 1500.
      ${TIERS.map(([, l, at]) => `${l} from ${at}`).join(", ")}. The number on a card is the order the players were made in.</p></div>
      <a class="ks-go gt-play pl-build" href="#/game/build">Build a team</a></section>
    <div class="pl-filters"><div class="pl-seg" id="pl-size" role="radiogroup" aria-label="Team size">${SIZES.map((n) => `<button type="button" role="radio" aria-checked="${n === size}" data-n="${n}" class="${n === size ? "on" : ""}">${n}v${n}</button>`).join("")}</div>
      <input id="pl-q" class="pl-q" type="search" placeholder="Name, style or number" aria-label="Search players" value="${esc(state.q)}">
      ${select("pl-tier", "Tier", [["", "Any tier"], ...TIERS.map(([k, l]) => [k, l]), ["none", "No tier"]])}
      ${size > 1 ? select("pl-pos", "Position", [["", "Any position"], ...POSITIONS]) : ""}
      ${select("pl-kind", "Brain", [["", "Any brain"], ...KINDS.slice(1)])}
      ${select("pl-sort", "Sort by", Object.entries(ALBUM_SORT).map(([k, [l]]) => [k, l]))}</div>
    <p class="g-caption pl-count"><b id="pl-count" aria-live="polite"></b> <span id="pl-meta"></span></p>
    <p class="pl-you" id="pl-you" hidden></p>
    <div class="pl-album" id="pl-album"><p class="gh-empty">Loading the ratings…</p></div>`, [["1-5", "size"], ["/", "search"], ["Esc", "menu"]]));
  v.querySelectorAll("#pl-size button").forEach((b) => (b.onclick = () => go("#/game/players/size/" + b.dataset.n)));
  let rk = null;
  try { rk = await ratingsOf(size); }
  catch (e) { rk = { players: [], matches: 0, error: e.message }; }
  if (!v.isConnected) return;
  const byPlayer = Object.fromEntries((rk.players || []).map((r) => [r.player, r]));
  const all = G.cat.players.filter((p) => p.sizes.includes(size)).map((p) => {
    const r = byPlayer[p.id] || { games: 0 };
    return { ...r, p, name: p.name, number: p.number ?? 1e9, tier: tierOf(r),
      text: `${p.name} ${tagText({ position: r.position, tags: p.tags })} ${p.brain} ${cardNo(p.number)}`.toLowerCase() };
  });
  $("#pl-meta", v).textContent = rk.error ? "· The ratings could not be read: " + rk.error
    : rk.matches ? `· ${(rk.pickups ?? rk.matches).toLocaleString()} pickup matches, last ${rk.last ? rk.last.replace("T", " ") : "–"}` : "· No ratings yet: run python3 -m elo init";
  // you (Ranked, web/game/ranked.js): your card among theirs, at your Elo of this size (never part of their ratings)
  let me = null;
  const cardOf = (r) => (r.you ? youCard(r, size) : playerCard(r.p, { size, rating: r, position: r.position || null }));
  const paint = () => {
    const pos = size > 1 ? state.pos : "", q = state.q.trim().toLowerCase(), tierOk = (t) => !state.tier || (t || "none") === state.tier;   // 1v1: nobody has a position without teammates
    const rows = all.filter((r) => (!pos || r.position?.id === pos) && inKind(r.p, state.kind) && tierOk(r.tier) && (!q || r.text.includes(q)));
    const yr = me && me.games ? { ...me, you: true, name: "You", number: 0, tier: tierOf(me) } : null;
    if (yr && !state.kind && !pos && tierOk(yr.tier) && (!q || "you ranked #0000".includes(q))) rows.push(yr);
    rows.sort((a, b) => ALBUM_SORT[state.sort][1](a, b) || a.name.localeCompare(b.name));
    $("#pl-count", v).textContent = `${rows.length} card${rows.length === 1 ? "" : "s"}`;
    const host = $("#pl-album", v);
    host.innerHTML = rows.map(cardOf).join("") || '<p class="gh-empty">No player matches. Change a filter or the search.</p>';
    lazyArt(host);
  };
  api("/api/game/ranked").then((st) => {
    me = st.sizes[String(size)];
    const el = $("#pl-you", v);
    if (!v.isConnected || !el) return;
    if (me && me.games) paint();
    else { el.innerHTML = `<span class="you-pill">You</span> No ranked ${size}v${size} match yet: <a href="#/game/ranked">play Ranked</a> to get your card in this album.`; el.hidden = false; }
  }).catch(() => {});
  for (const k of ["tier", "pos", "kind", "sort"]) {
    const el = $("#pl-" + k, v);
    if (el) { el.value = state[k]; el.onchange = () => { state[k] = el.value; paint(); }; }
  }
  $("#pl-q", v).oninput = (e) => { state.q = e.target.value; paint(); };
  paint();
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    const inField = ["INPUT", "SELECT"].includes(document.activeElement?.tagName);
    if (e.key === "Escape") { if (inField) document.activeElement.blur(); else go("#/game"); }
    else if (e.key === "/" && !inField) { e.preventDefault(); $("#pl-q", v).focus(); }
    else if (!inField && e.key >= "1" && e.key <= "5") go("#/game/players/size/" + e.key);
  };
}

// ---------- one player: its card (face, Elo, position; its numbers on the back), then how it plays, its brain, where, how it was made ----------
const ORIGIN_LABEL = { made: "Added", from: "Made from", line: "Line", team: "Was the net of", legacy_elo: "Old 5v5 Elo (team ladder)", checkpoint: "Checkpoint",
  size: "Trained at", updated: "New net" };
const ORIGIN_SKIP = new Set(["start", "run", "lab"]);   // start: not useful; run: the big button; lab: the kind says it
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
    ${cardTiles([["Games", r?.games || 0], ["W-D-L", r?.games ? `${r.w}-${r.d}-${r.l}` : "–"], ...facts, ["Scored", r?.games ? r2(r.agf) : "–"], ["Conceded", r?.games ? r2(r.aga) : "–"]])}`;
}
// what a player does in rated matches (elo/metrics.py card through /api/game/player_metrics), the same rows as the Lab's Player
// tab in the Game's look: the ten key stats first, every group behind a pill. A row: the label, the number per 90 s (a ratio with
// what it counts), a bar of where it stands among the players of that size (turned so that full is best; style numbers have no
// best side and the bar is just how high it is), the median as a notch, and "top 17%" / "bottom 8%"
const STAT_TABS = [["key", "Key stats"], ["Attack"], ["Creating"], ["Passing"], ["Dribbling"], ["Defending"], ["Keeping"], ["Work"], ["style", "Style"]];
const STYLE_GROUPS = ["Position", "Talk"];
function statValue(m) {
  const pct = m.key.endsWith("_pct");
  const v = pct ? Math.round(m.v) + "%" : Math.abs(m.v) >= 1000 ? Math.round(m.v).toLocaleString("en") : m.v.toFixed(m.dec);
  return m.of && m.n != null ? `${v}<small>${Number(m.n).toLocaleString("en")} ${esc(m.of)}</small>` : v;
}
export function statRow(m, shown) {
  const p = m.better ? m.dir_pct : m.pct;
  const where = !shown || p == null ? "" : p >= 50 ? `top ${Math.max(1, 100 - p)}%` : `bottom ${Math.max(1, p)}%`;
  const tip = (m.hint ? m.hint + ". " : "") + (p == null ? "" : m.better ? `Better than ${p}% of the players` : `Higher than ${p}% of the players (a style: no better side)`);
  return `<div class="pl-pr${m.better ? "" : " style"}" title="${tip}"><span>${esc(m.label)}</span><b>${statValue(m)}</b>
    <i>${shown && p != null ? `<b style="width:${Math.max(2, p)}%"></b>` : ""}<u></u></i><em>${where}</em></div>`;
}
// one heatmap on a pitch, in the Game's colours: shares of its play time per cell, its side attacking right
export function heatPitch(h) {
  const W = 480, H = 226, cw = W / h.gx, ch = H / h.gy, mx = Math.max(...h.all, 1e-9);
  let g = `<rect width="${W}" height="${H}" rx="8" fill="var(--g-panel2)"/>`;
  h.all.forEach((v, i) => { if (v > 0) g += `<rect x="${((i % h.gx) * cw).toFixed(1)}" y="${(Math.floor(i / h.gx) * ch).toFixed(1)}" width="${cw.toFixed(1)}" height="${ch.toFixed(1)}" fill="var(--g-accent)" opacity="${(0.04 + 0.92 * (v / mx)).toFixed(3)}"/>`; });
  const box = H * 0.63, bw = W * 0.13;
  g += `<g fill="none" stroke="color-mix(in srgb, var(--g-text) 22%, transparent)" stroke-width="1.5"><rect x="1" y="1" width="${W - 2}" height="${H - 2}" rx="8"/><line x1="${W / 2}" x2="${W / 2}" y1="0" y2="${H}"/><circle cx="${W / 2}" cy="${H / 2}" r="${H * 0.18}"/>
    <rect x="0" y="${(H - box) / 2}" width="${bw}" height="${box}"/><rect x="${W - bw}" y="${(H - box) / 2}" width="${bw}" height="${box}"/></g>`;
  return `<svg class="pl-heat" viewBox="0 0 ${W} ${H}" role="img" aria-label="Where it plays: a heatmap of its time on the pitch, attacking right">${g}</svg>`;
}
// the grade of a card (elo/metrics.py grades or outside_grade): its average match, 3 to 10 with 6.0 to start, and the points each kind
// of action gives it per match; nothing without one
function gradeBlock(g, of = "its") {
  if (!g || g.grade == null) return "";
  const pts = (v) => (v < -0.005 ? "−" : v > 0.005 ? "+" : "") + Math.abs(v).toFixed(2);
  const pm = g.grade_n > 1 ? ` ± ${((g.grade_hi - g.grade_lo) / 2).toFixed(2)}` : "";
  return `<div class="pl-grade"><b>${g.grade.toFixed(2)}</b><span>Average grade${pm}<small>${g.grade_n} graded match${g.grade_n === 1 ? "" : "es"} · ${Math.round(100 * g.good)}% at 7 or more · best ${g.best.toFixed(1)}</small></span></div>
    <div class="pl-chips pl-gparts">${g.parts.map((x) => `<span class="pl-chip" title="points per match">${esc(x.label)} ${pts(x.v)}</span>`).join("")}</div>
    <p class="g-caption">Graded as in soccer: 6 to start each match, good actions add, mistakes subtract. It compares ${of} play with the others on the pitch, not strength: that is the Elo.</p>`;
}
// the stat card into `host` (a .gp-card): c = a card (elo/metrics.py card or outside_card), words = {title, from (where the
// numbers come from), few (said while there are too few matches for a comparison)}
export function statsCard(host, c, words) {
  const rows = (tab) => (tab === "key" ? (c.key_stats || []).map((k) => c.metrics.find((m) => m.key === k))
    : c.metrics.filter((m) => (tab === "style" ? STYLE_GROUPS.includes(m.group) : m.group === tab))).filter((m) => m && m.v != null);
  const tabs = STAT_TABS.filter(([k]) => rows(k).length);
  let tab = "key";
  const draw = () => {
    host.innerHTML = `<h2>${esc(words.title)}</h2>${gradeBlock(c.grade, words.of)}
      <p class="g-caption">Per 90 s of play (one rated match), ${esc(words.from)}.${c.shown ? ` The bar: where it stands among the ${c.size}v${c.size} players, full is best; the notch is the middle player.` : " " + esc(words.few)}</p>
      <div class="pl-seg pl-stattabs" role="tablist">${tabs.map(([k, l]) => `<button type="button" role="tab" data-tab="${k}" class="${k === tab ? "on" : ""}" aria-selected="${k === tab}">${esc(l || k)}</button>`).join("")}</div>
      <div class="pl-prs">${rows(tab).map((m) => statRow(m, c.shown)).join("")}</div>
      ${tab === "style" ? '<p class="g-caption">Style numbers have no better side: the bar is how high it is. The tags come from these and the others.</p>' : ""}`;
    for (const b of host.querySelectorAll("[data-tab]")) b.onclick = () => { tab = b.dataset.tab; draw(); };
  };
  draw();
  host.hidden = false;
}
// "Where it plays" into `host`: the heatmap of a card (c.heat), or nothing
export function heatBlock(host, c, title, who) {
  if (!host || !c.heat || !c.heat.all) return;
  host.innerHTML = `<h3 class="pl-h3">${esc(title)}</h3>${heatPitch(c.heat)}<p class="g-caption">${esc(who)} time on the pitch in ${c.heat.matches} ${c.size}v${c.size} match${c.heat.matches === 1 ? "" : "es"}, attacking right.</p>`;
  host.hidden = false;
}
async function playStats(v, id, size) {
  const p = G.playerById[id];
  let c = null;
  try { c = (await api("/api/game/player_metrics?id=" + encodeURIComponent(id) + (size ? "&size=" + size : ""))).card; } catch (e) {}
  let r = null;                                                        // its record at that size
  if (size) try { r = (await ratingsOf(size)).players.find((x) => x.player === id); } catch (e) {}
  const bk = $(".pc-body", v);
  if (bk && bk.isConnected) bk.innerHTML = cardBack(c, p.like, r, playerFacts(p));
  const host = $("#pl-play", v);
  if (!c || !host || !host.isConnected) return;
  statsCard(host, c, { title: `In rated matches · ${c.size}v${c.size}`, from: `from ${c.matches} pickup match${c.matches === 1 ? "" : "es"} with random teammates`,
    few: "Too few matches yet for a comparison." });
  heatBlock($("#pl-heat", v), c, "Where it plays", "Its");
}
const playerFacts = (p) => [["Made", madeText((p.origin || {}).made)]];
export function playerPage(id) {
  const p = G.playerById[id];
  if (!p) { go("#/game/players"); return; }
  const al = algorithmOf(p.algorithm);
  const teams = teamsOf(p), main = teams[0];
  const kit = Draw.playerFace(p, G.byId);
  const h = headline(p);
  const o = p.origin || {};
  const origin = Object.entries(o).filter(([k]) => !ORIGIN_SKIP.has(k)).map(([k, val]) => `<div class="pl-kv"><span>${esc(ORIGIN_LABEL[k] || k)}</span><b>${originVal(k, val)}</b></div>`).join("");
  const bars = al ? Object.entries(p.settings || {}).map(([k, val]) => `<div class="pl-bar"><span>${esc(al.settings[k] || k)}</span><i><b style="width:${Math.round(100 * Math.max(0, Math.min(1, val)))}%"></b></i></div>`).join("") : "";
  const tiles = SIZES.map((n) => {
    const r = (p.ratings || {})[String(n)], can = p.sizes.includes(n);
    return `<a class="pl-tile${can ? "" : " off"}${h && h.size === n ? " on" : ""}" href="#/game/players/size/${n}" title="${can ? `The ${n}v${n} player ranking` : `Does not play ${n}v${n}`}">
      <small>${n}v${n}</small>${r && r.games ? `<b>${r.elo}</b><span>±${r.pm}${r.placed ? "" : " · prov."}</span>` : `<b class="none">–</b><span>${can ? "unrated" : "does not play"}</span>`}</a>`;
  }).join("");
  const style = p.style_ready
    ? `<p class="gt-plays">${esc(p.style)}</p>${styleRows(p, "its")}
      ${p.like.length ? `<p class="g-caption">Plays like ${p.like.map((x) => `<a class="pl-link" href="#/game/players/${encodeURIComponent(x.id)}">${esc(x.name)}</a>`).join(", ")}.</p>` : ""}
      <p class="g-caption">From its rated ${p.style_size}v${p.style_size} matches, compared with every player of that size: ${STYLE_NOTE}</p>`
    : '<p class="g-caption">Not enough rated matches yet: its style is measured from the pickups it plays (a position, tags, a description and the players it plays like).</p>';
  const top = p.position || (p.tags || [])[0];
  const card = stickerCard({ name: p.name, faceHtml: cardFace(p, 264), elo: h?.elo, eloLabel: h ? `Elo ${h.size}v${h.size}` : "not rated yet", number: p.number, tier: tierOf(h),
    tag: top ? top.label : KIND_SHORT[p.kind] || p.kind, team: main, c1: kit.c1, c2: kit.c2, back: cardBack(null, p.like, h, playerFacts(p)) });
  const v = mount(shell(`<div class="pl-page">
      <div class="pl-left">${card}<button type="button" class="ks-btn2 pl-buildbtn" id="pl-build">Build a team with ${esc(p.name.split(" ")[0])}</button></div>
      <div class="pl-right">
        <div class="gt-info"><div class="gp-pill">${esc(p.kind_label)}</div><h1 class="gt-name">${esc(p.name)}</h1>${chipRow(p)}</div>
        <div class="pl-tiles">${tiles}</div>
        ${o.run ? `<a class="pl-run" href="#/run/${encodeURIComponent(o.run)}"><span><small>Trained in the Lab</small><b>${esc(o.run)}</b></span><span class="go">Open the training run ›</span></a>` : ""}
        <div class="pl-cols"><div class="pl-col"><section class="gp-card"><h2>How it plays</h2>${style}<div id="pl-heat" hidden></div></section>
        <section class="gp-card"><h2>Brain: ${esc(p.brain.charAt(0).toLowerCase() + p.brain.slice(1))}</h2>${al ? `<p class="g-caption">The recipe of its decisions: ${esc(al.description.charAt(0).toLowerCase() + al.description.slice(1))} Its settings:</p>${bars}` : '<p class="g-caption">A net has no hand-written algorithm: it plays as it was trained.' + (p.sizes.length < 5 ? " Its observation only fits 5 per side." : "") + "</p>"}</section></div>
        <div class="pl-col"><section class="gp-card" id="pl-play" hidden></section>
        <section class="gp-card"><h2>Plays for</h2>${teams.length ? `<div class="pl-teams">${teams.map((t) => `<a class="pl-team" href="#/game/teams/${encodeURIComponent(t.id)}">${Draw.logoTag(t.id, 34)}<span>${esc(t.name)}<small>${esc(t.league_name)} · ×${t.lineup.filter((x) => x === p.id).length}</small></span></a>`).join("")}</div>`
          : '<p class="gh-empty">No team fields this player yet: build one.</p>'}</section>
        ${origin ? `<section class="gp-card"><h2>How it was made</h2>${origin}</section>` : ""}
        ${p.description ? `<p class="pl-notes">${esc(p.description)}</p>` : ""}</div></div>
      </div></div>`, [["Enter", "build a team with this player"], ["Esc", "back"]]));
  wireCard($(".pc", v));
  playStats(v, p.id, h?.size);
  const build = () => { G.builderSeed = p.id; go("#/game/build"); };
  $("#pl-build", v).onclick = build;
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    if (e.key === "Escape") history.length > 1 ? history.back() : go("#/game/players");
    else if (e.key === "Enter" && !["A", "BUTTON"].includes(document.activeElement?.tagName)) { e.preventDefault(); build(); }
  };
}

// ---------- you: your own player page (#/game/players/you[/n]), from your Ranked matches (web/backend/ranked.py you) ----------
// the same card as a player's: your Elo per size (fitted against the players' ratings held fixed, never part of them), how you
// play (tags, the players you play like, where you stand on the pitch) and your match metrics with percentiles among the
// players of that size, measured by the same code as theirs (soccer/metrics) from your ranked matches
export const YOU_COLORS = { c1: "ffd54a", c2: "1d1d1f" };
export const youFace = (px, cls = "pl-face", bare = false) => Draw.faceTagSpec(Draw.faceSpec("you", YOU_COLORS, { bare }), px, cls);
export async function youPage(size) {
  const v = mount(shell(`<div class="pl-page"><div class="pl-left" id="you-left"></div><div class="pl-right" id="you-right"><p class="g-caption">Loading your matches…</p></div></div>`,
    [["1-5", "size"], ["Enter", "play ranked"], ["Esc", "back"]]));
  let d;
  try { d = await api("/api/game/you" + (SIZES.includes(size) ? "?size=" + size : "")); }
  catch (e) { $("#you-right", v).innerHTML = `<p class="g-error">Your matches could not be read: ${esc(e.message)}</p>`; return; }
  if (!v.isConnected) return;
  const n = d.size, r = d.sizes[String(n)], c = d.card, st = c && c.shown && c.style && c.style.enough ? c.style : null;
  history.replaceState(null, "", "#/game/players/you/" + n);
  const tiles = SIZES.map((k) => {
    const x = d.sizes[String(k)];
    return `<a class="pl-tile${k === n ? " on" : ""}" href="#/game/players/you/${k}" title="Your ${k}v${k} Elo and how you play there">
      <small>${k}v${k}</small>${x.games ? `<b>${x.elo}</b><span>±${x.pm}${x.placed ? "" : " · prov."}</span>` : `<b class="none">–</b><span>no ranked match</span>`}</a>`;
  }).join("");
  const top = st && (st.position || st.tags[0]);
  $("#you-left", v).innerHTML = stickerCard({ name: "You", faceHtml: youFace(264, "pc-facecv", true), elo: r.games ? r.elo : null, eloLabel: r.games ? `Elo ${n}v${n}` : "not rated yet", number: 0, tier: tierOf(r),
    tag: top ? top.label : "Person", back: cardBack(c, st?.like, r), ...YOU_COLORS })
    + `<a class="ks-btn2 pl-buildbtn" href="#/game/ranked">Play ranked</a>`;
  const style = st
    ? `<p class="gt-plays">${esc(st.text)}</p>${styleRows(st, "your")}
      ${st.like.length ? `<p class="g-caption">You play like ${st.like.map((x) => `<a class="pl-link" href="#/game/players/${encodeURIComponent(x.id)}">${esc(x.name)}</a>`).join(", ")}.</p>` : ""}
      <p class="g-caption">From your ranked ${n}v${n} matches, compared with every player of that size: ${STYLE_NOTE}</p>`
    : `<p class="g-caption">${c ? `${c.matches} of ${c.min_matches} ranked ${n}v${n} matches measured: your style (a position, tags, a description, the players you play like) shows from ${c.min_matches}.` : `No ranked ${n}v${n} match measured yet.`} Your matches are measured by the same code as the players' pickups.</p>`;
  $("#you-right", v).innerHTML = `<div class="gt-info"><div class="gp-pill">You · from your ranked matches</div><h1 class="gt-name">You</h1>${chipRow(st)}</div>
    <div class="pl-tiles">${tiles}</div>
    <p class="pl-you" id="you-stand" hidden></p>
    <div class="pl-cols"><div class="pl-col"><section class="gp-card"><h2>How you play</h2>${style}<div id="pl-heat" hidden></div></section></div>
    <div class="pl-col"><section class="gp-card" id="pl-play" hidden></section></div></div>`;
  fillArt(v);
  wireCard($(".pc", v));
  if (c) {
    statsCard($("#pl-play", v), c, { title: `In your ranked matches · ${n}v${n}`, from: `from your ${c.matches} ranked match${c.matches === 1 ? "" : "es"} (${c.minutes} min of play), on a random side`, of: "your",
      few: `Your percentiles show from ${c.min_matches} ranked matches.` });
    heatBlock($("#pl-heat", v), c, "Where you play", "Your");
  }
  if (r.games) ratingsOf(n).then((rk) => {                     // where you would stand among the players of that size
    const el = $("#you-stand", v);
    if (!el || !el.isConnected) return;
    const rated = (rk.players || []).filter((x) => x.games), above = rated.filter((x) => x.elo > r.elo).length;
    el.innerHTML = `<span class="you-pill">You</span> #${above + 1} of ${rated.length + 1} at ${n}v${n} by Elo. <a href="#/game/players/size/${n}">The ${n}v${n} ranking</a>`;
    el.hidden = false;
  }).catch(() => {});
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    if (e.key === "Escape") history.length > 1 ? history.back() : go("#/game/players");
    else if (e.key >= "1" && e.key <= "5") go("#/game/players/you/" + e.key);
    else if (e.key === "Enter" && !["A", "BUTTON"].includes(document.activeElement?.tagName)) { e.preventDefault(); go("#/game/ranked"); }
  };
}
