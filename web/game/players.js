// The Game (web/game.js has the overview): the players. A player is a brain with a name (a rule-based archetype with its own
// algorithm, settings and skill, or a trained net); teams are line-ups of players (data/players, data/teams; README "Players
// and teams"). Every player decides alone. The list is also the player ranking (#/game/players/size/<n>: Elo from random pickup
// sides at that size, this machine's ratings, elo/); the team ranking is on the Teams page (web/game/teams.js teamRanking).
// One player (#/game/players/<id>) is a card in the style of a sticker album: face, Elo, archetype, then how it plays and was made,
// and what it does in rated matches (its match metrics per 90 s, with a bar for where it stands among the players of that size).
import { $, G, KIND_SHORT, api, esc, fillArt, go, mount, prefs, savePrefs, shell, sizesText, table } from "./core.js";

const KINDS = [["", "All"], ["rules", "Rule-based"], ["net", "Nets"], ["lab", "Lab runs"], ["il", "Imitation"]];   // lab: nets made from the Lab's runs (origin.lab); il: imitation of the user's play
const isIL = (p) => p.league === "il";
const isLab = (p) => p.kind === "net" && !!(p.origin || {}).lab && !isIL(p);
export const SIZES = [1, 2, 3, 4, 5];
const state = { kind: "", q: "", sort: { key: "rank", dir: 1 } };

const algorithmOf = (id) => (G.cat.builder?.algorithms || []).find((a) => a.id === id);
const teamsOf = (p) => p.teams.map((id) => G.byId[id]).filter(Boolean);

// a player's face (web/draw.js: drawn from its id, the shirt in its first team's colours); `badge` is its old name
export const face = (p, px = 40, cls = "pl-face") => (p ? Draw.faceTag(p.id, px, cls) : `<span class="pl-face empty" style="width:${px}px;height:${px}px"></span>`);
export const badge = face;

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

// ---------- the list: every player who can play a size, with its Elo there; filtered by kind and name ----------
export async function playersList(size) {
  size = sizeOk(size || prefs.rankSize);
  prefs.rankSize = size; savePrefs();
  history.replaceState(null, "", "#/game/players/size/" + size);
  G.rk = {};                                                          // fresh ratings on every visit (the server keeps refining them)
  const v = mount(shell(`<section class="gp-hero row pl-head"><div class="gt-info"><div class="gp-pill">Players · ${size}v${size}</div><h1 class="gt-name">Every player</h1>
      <p class="gt-plays">A rule-based archetype or a trained net, with the same body and the same view of the match. Elo comes from pickup
      matches with random players on random sides, played on this computer (${size} per side). The average rule-based player is 1500, and ± is the 95% range.</p></div>
      <a class="ks-go gt-play pl-build" href="#/game/build">Build a team</a></section>
    <div class="pl-filters"><div class="pl-seg" id="pl-size" role="radiogroup" aria-label="Team size">${SIZES.map((n) => `<button type="button" data-n="${n}" class="${n === size ? "on" : ""}">${n}v${n}</button>`).join("")}</div>
      <div class="pl-seg" id="pl-kind">${KINDS.map(([k, l]) => `<button type="button" data-k="${k}">${l}</button>`).join("")}</div>
      <input id="pl-q" class="pl-q" type="search" placeholder="Search by name or archetype" aria-label="Search players" value="${esc(state.q)}">
      <span class="g-caption" id="pl-meta"></span></div>
    <section class="gp-card" id="pl-table"><p class="gh-empty">Loading the ratings…</p></section>`, [["1-5", "size"], ["/", "search"], ["Esc", "menu"]]));
  v.querySelectorAll("#pl-size button").forEach((b) => (b.onclick = () => go("#/game/players/size/" + b.dataset.n)));
  let rk = null;
  try { rk = await ratingsOf(size); }
  catch (e) { rk = { players: [], matches: 0, error: e.message }; }
  if (!v.isConnected) return;
  const byPlayer = Object.fromEntries((rk.players || []).map((r) => [r.player, r]));
  const all = G.cat.players.filter((p) => p.sizes.includes(size)).map((p) => {
    const r = byPlayer[p.id] || { games: 0, w: 0, d: 0, l: 0, made: (p.origin || {}).made };
    return { ...r, p, name: p.name, teams: p.teams.length, made: r.made || (p.origin || {}).made };
  });
  $("#pl-meta", v).textContent = rk.error ? "The ratings could not be read: " + rk.error
    : rk.matches ? `${(rk.pickups ?? rk.matches).toLocaleString()} pickup matches · last ${rk.last ? rk.last.replace("T", " ") : "–"}` : "No ratings yet: run python3 -m elo init";
  const paint = () => {
    for (const b of v.querySelectorAll("#pl-kind button")) b.classList.toggle("on", b.dataset.k === state.kind);
    const q = state.q.trim().toLowerCase();
    const rows = sortRows(all.filter(({ p }) => (!state.kind || (state.kind === "lab" ? isLab(p) : state.kind === "il" ? isIL(p) : p.kind === state.kind && !(state.kind === "net" && (isLab(p) || isIL(p)))))
      && (!q || (p.name + " " + p.plays + " " + p.kind_label).toLowerCase().includes(q))), state.sort);
    const host = $("#pl-table", v);
    if (!rows.length) { host.innerHTML = '<p class="gh-empty">No player matches.</p>'; return; }
    const cols = [{ t: "#", w: 44, k: "rank" }, { t: "", w: 48 }, { t: "Player", k: "name" }, ...RANK_COLS, { t: "Teams", w: 64, a: "r", k: "teams" }];
    rankTable(host, cols, rows.map((r) => ({ cells: [{ text: r.games ? r.rank : "–", color: "var(--g-muted)" }, face(r.p, 34),
      `<a class="pl-link" href="#/game/players/${encodeURIComponent(r.p.id)}">${esc(r.p.name)}</a><small class="pl-sub">${esc(KIND_SHORT[r.p.kind] || r.p.kind)}${r.p.plays ? " · " + esc(r.p.plays) : ""}${r.p.skill != null ? " · skill " + r.p.skill : ""}</small>`,
      ...rankCells(r, "the 95% range is still wider than ±200"), r.teams || "–"] })), state.sort, paint);
    host.insertAdjacentHTML("afterbegin", `<h2>${rows.length} player${rows.length === 1 ? "" : "s"} at ${size}v${size}</h2>`);
  };
  v.querySelectorAll("#pl-kind button").forEach((b) => (b.onclick = () => { state.kind = b.dataset.k; paint(); }));
  $("#pl-q", v).oninput = (e) => { state.q = e.target.value; paint(); };
  paint();
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    const inField = document.activeElement?.tagName === "INPUT";
    if (e.key === "Escape") { if (inField) document.activeElement.blur(); else go("#/game"); }
    else if (e.key === "/" && !inField) { e.preventDefault(); $("#pl-q", v).focus(); }
    else if (!inField && e.key >= "1" && e.key <= "5") go("#/game/players/size/" + e.key);
  };
}

// ---------- one player: a sticker-album card (face, Elo, archetype), then how it plays, where, how it was made ----------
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
const CHIP = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/></svg>';
// the card itself (also used small elsewhere): `spec` draws a face that is not a player's (Become a Legend)
export function stickerCard({ name, faceHtml, elo, eloLabel, pm, tag, team, foot, c1, c2, cls = "" }) {
  const parts = String(name).trim().split(/\s+/), last = parts.length > 1 ? parts.pop() : parts[0], first = parts.length && parts[0] !== last ? parts.join(" ") : "";
  return `<div class="pc ${cls}" style="--c1:#${c1};--c2:#${c2}"><div class="pc-in">
    <div class="pc-top"><div class="pc-elo">${elo != null ? `<b>${elo}</b><small>${esc(eloLabel)}</small>${pm != null ? `<i>±${pm}</i>` : ""}` : `<b class="new">NEW</b><small>${esc(eloLabel || "not rated yet")}</small>`}</div>
      <div class="pc-tag">${tag}</div></div>
    <div class="pc-face">${faceHtml}</div>
    <div class="pc-name">${first ? `<span>${esc(first)}</span>` : ""}<b>${esc(last)}</b></div>
    <div class="pc-foot">${team ? `<span class="pc-crest">${Draw.logoTag(team.id, 30)}</span>` : ""}${foot}</div>
  </div><div class="pc-foil" aria-hidden="true"></div></div>`;
}
// a light tilt that follows the pointer (not with reduced motion)
export function tilt(card) {
  if (!card || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  card.addEventListener("pointermove", (e) => {
    const r = card.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
    card.style.transform = `perspective(900px) rotateY(${x * 10}deg) rotateX(${-y * 10}deg)`;
    card.style.setProperty("--fx", `${(x + 0.5) * 100}%`); card.style.setProperty("--fy", `${(y + 0.5) * 100}%`);
  });
  card.addEventListener("pointerleave", () => { card.style.transform = ""; });
}
// what a player does in rated matches (elo/metrics.py through /api/game/player_metrics): a few numbers per 90 s of play, each
// with a bar for its percentile among the players of that size (full: more than all of them)
const PLAY_KEYS = ["goals", "xg", "shots", "assists", "passes_ok", "pass_pct", "take_ons_won", "interceptions", "recoveries", "saves"];
async function playStats(v, id, size) {
  let c = null;
  try { c = (await api("/api/game/player_metrics?id=" + encodeURIComponent(id) + (size ? "&size=" + size : ""))).card; } catch (e) { return; }
  const host = $("#pl-play", v);
  if (!c || !host || !host.isConnected) return;
  const rows = PLAY_KEYS.map((k) => c.metrics.find((m) => m.key === k)).filter((m) => m && m.v != null);
  const num = (m) => (m.key.endsWith("_pct") ? Math.round(m.v) + "%" : m.v.toFixed(m.dec));
  host.innerHTML = `<h2>In rated matches · ${c.size}v${c.size}</h2>
    <p class="g-caption">Per 90 s of play, from ${c.matches} pickup match${c.matches === 1 ? "" : "es"} with random teammates.${c.shown ? ` The bar: where it stands among the ${c.size}v${c.size} players (full: more than all of them).` : " Too few matches yet for a comparison."}</p>
    ${rows.map((m) => `<div class="pl-bar pl-stat"><span>${esc(m.label)}<em>${num(m)}</em></span><i><b style="width:${c.shown && m.pct != null ? Math.max(2, m.pct) : 0}%"></b></i></div>`).join("")}`;
  host.hidden = false;
}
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
  const tag = p.kind === "net" ? `${CHIP}<span>Net</span>` : `<span>${esc((p.plays || p.kind_label).toUpperCase())}</span>`;
  const foot = `${p.skill != null ? `<span><small>Skill</small><b>${p.skill}</b></span>` : `<span><small>Brain</small><b>Net</b></span>`}<span><small>Plays</small><b>${esc(p.sizes.length === 5 ? "All sizes" : sizesText(p.sizes))}</b></span>`;
  const card = stickerCard({ name: p.name, faceHtml: face(p, 236, "pc-facecv"), elo: h?.elo, eloLabel: h ? `ELO ${h.size}v${h.size}` : "not rated yet", pm: h?.pm, tag, team: main, foot, c1: kit.c1, c2: kit.c2 });
  const v = mount(shell(`<div class="pl-page">
      <div class="pl-left">${card}<button type="button" class="ks-btn2 pl-buildbtn" id="pl-build">Build a team with ${esc(p.name.split(" ")[0])}</button></div>
      <div class="pl-right">
        <div class="gt-info"><div class="gp-pill">${esc(p.kind_label)}${p.plays ? " · " + esc(p.plays) : ""}</div><h1 class="gt-name">${esc(p.name)}</h1></div>
        <div class="pl-tiles">${tiles}</div>
        ${o.run ? `<a class="pl-run" href="#/run/${encodeURIComponent(o.run)}"><span><small>Trained in the Lab</small><b>${esc(o.run)}</b></span><span class="go">Open the training run ›</span></a>` : ""}
        <section class="gp-card"><h2>${al ? "Plays as: " + esc(al.name) : "How it plays"}</h2>${al ? `<p class="g-caption">${esc(al.description)}</p>${bars}` : '<p class="g-caption">A net has no hand-written algorithm: it plays as it was trained.' + (p.sizes.length < 5 ? " Its observation only fits 5 per side." : "") + "</p>"}</section>
        <section class="gp-card" id="pl-play" hidden></section>
        <section class="gp-card"><h2>Plays for</h2>${teams.length ? `<div class="pl-teams">${teams.map((t) => `<a class="pl-team" href="#/game/teams/${encodeURIComponent(t.id)}">${Draw.logoTag(t.id, 34)}<span>${esc(t.name)}<small>${esc(t.league_name)} · ×${t.lineup.filter((x) => x === p.id).length}</small></span></a>`).join("")}</div>`
          : '<p class="gh-empty">No team fields this player yet: build one.</p>'}</section>
        ${origin ? `<section class="gp-card"><h2>How it was made</h2>${origin}</section>` : ""}
        ${p.description ? `<p class="pl-notes">${esc(p.description)}</p>` : ""}
      </div></div>`, [["Enter", "build a team with this player"], ["Esc", "back"]]));
  tilt($(".pc", v));
  playStats(v, p.id, h?.size);
  const build = () => { G.builderSeed = p.id; go("#/game/build"); };
  $("#pl-build", v).onclick = build;
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    if (e.key === "Escape") history.length > 1 ? history.back() : go("#/game/players");
    else if (e.key === "Enter" && !["A", "BUTTON"].includes(document.activeElement?.tagName)) { e.preventDefault(); build(); }
  };
}
