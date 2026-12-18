// The Game (web/game.js has the overview): the state, helpers, API calls and small components shared by every screen.
import { match, play } from "./match.js";
import { menu, showcase } from "./menu.js";
import { text } from "./render.js";
import { report } from "./report.js";

export const G = { cat: null, byId: {}, playerById: {}, keyHandler: null, match: null, pending: null, report: null, tab: 0, busy: false, pz: null, showcase: null };
export const SAVE = "soccer.tournament";
export const CONTROLS = ["single", "team", "none"];
// "Record my play": the match is saved as a dataset file for imitation learning (soccer/game/recorder.py), remembered in this browser
export const PREFS = "soccer.prefs";
export const prefs = (() => { try { return { record: true, ...JSON.parse(localStorage.getItem(PREFS) || "{}") }; } catch (e) { return { record: true }; } })();
export const savePrefs = () => { try { localStorage.setItem(PREFS, JSON.stringify(prefs)); } catch (e) {} };
// the graphics options (web/game/options.js): read every frame by web/game/render.js, so a change shows at once
export const GFX = { field: "varied", ball: "varied", ballSpin: true, shadows: true, camera: "normal", effects: true, marker: "label", markerColor: "white" };
export const gfx = () => ({ ...GFX, ...(prefs.gfx || {}) });
export const setGfx = (k, v) => { prefs.gfx = { ...(prefs.gfx || {}), [k]: v }; savePrefs(); };
export const $ = (s, el = document) => el.querySelector(s);
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export const view = () => document.getElementById("view");
export const go = (h) => { location.hash = h; };
export const RAT = (r) => (r >= 7.5 ? "var(--g-good)" : r >= 6.5 ? "#b9e36a" : r >= 5.8 ? "var(--g-accent)" : "var(--g-bad)");

export async function api(path, body) {
  const r = await fetch(path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : { cache: "no-store" });
  let d = {};
  try { d = await r.json(); } catch (e) { d = { error: "HTTP " + r.status }; }
  if (!r.ok) throw new Error(d.error || "HTTP " + r.status);
  return d;
}
export async function catalog(fresh = false) {
  if (!G.cat || fresh) {
    const cat = await api("/api/game/catalog"), known = new Set((G.cat?.teams || []).map((t) => t.id));
    G.byId = Object.fromEntries(Object.entries(G.byId).filter(([id]) => !known.has(id)));   // made-up sides on the page (ranked, tournament, career) stay
    G.cat = cat; G.playerById = {};
    for (const t of G.cat.teams) G.byId[t.id] = t;
    for (const p of G.cat.players) G.playerById[p.id] = p;
  }
  return G.cat;
}
// a team just saved (`t`) or deleted (`goneId`) in the builder: into the loaded catalog at once, so its page opens without waiting;
// the whole catalog (order, ratings) is read again behind it
export function putTeam(t, goneId = "") {
  const id = t ? t.id : goneId, C = G.cat;
  C.teams = C.teams.filter((x) => x.id !== id);
  delete G.byId[id];
  if (t) { C.teams.push(t); G.byId[id] = t; }
  for (const l of C.leagues) l.count = leagueTeams(l.id).length;
  for (const p of C.players) { p.teams = p.teams.filter((x) => x !== id); if (t && t.lineup.includes(p.id)) { p.teams.push(id); p.teams.sort(); } }
  catalog(true).catch(() => {});
}
// a player's name as a link to its page (players removed since the page loaded: plain text)
export const playerLink = (id, name) => (G.playerById[id] ? `<a class="pl-link" href="#/game/players/${encodeURIComponent(id)}">${esc(name ?? G.playerById[id].name)}</a>` : esc(name ?? id));
export const KIND_SHORT = { rules: "Rule-based", net: "Net" };
export const sizesText = (sizes) => (sizes.length === 5 ? "all sizes" : sizes.map((n) => n + "v" + n).join(" "));
export const loadT = () => { try { return JSON.parse(localStorage.getItem(SAVE) || "null"); } catch (e) { return null; } };
export const saveT = (t) => { try { localStorage.setItem(SAVE, JSON.stringify(t)); } catch (e) {} };
export const leagueTeams = (id) => G.cat.teams.filter((t) => t.league === id);
export const pitchOf = (id) => G.cat.pitches.find((p) => p.id === id) || G.cat.pitches[0];

// ---------- small components ----------
// crests and faces are drawn on canvases: the placeholders (Draw.logoTag, Draw.faceTag) inside `el` become drawings
export function fillArt(el) { Draw.fillLogos(el, G.byId); Draw.fillFaces(el, G.playerById, G.byId); return el; }
export function mount(html) { const v = view(); v.innerHTML = html; return fillArt(v); }
export const btn = (label, attrs = "", cls = "") => `<button class="g-btn ${cls}" ${attrs}>${label}</button>`;
export const card = (body, title = "", cls = "", style = "") => `<div class="g-card ${cls}" style="${style}">${title ? `<h2>${esc(title)}</h2>` : ""}${body}</div>`;
export const header = (title, sub) => `<div><h1 class="g-h1">${esc(title)}</h1>${sub ? `<p class="g-sub">${esc(sub)}</p>` : ""}</div>`;
export const CHEV = (d) => `<svg width="14" height="24" viewBox="0 0 14 24" style="--nudge:${d * 2}px"><polyline points="${d > 0 ? "3,1 11,12 3,23" : "11,1 3,12 11,23"}" fill="none" stroke="currentColor" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
// a table in the game's look (in a box that scrolls sideways when the window is narrower than the table, never the page): cols [{t, w, a: l|r|c}], rows [{cells: [html | {text, color, size}], hl, zone (green mark), down (red mark)}]
export function table(cols, rows) {
  const cell = (c) => (c && typeof c === "object" ? `<span style="${c.color ? "color:" + c.color + ";" : ""}${c.size ? "font-size:" + c.size + "px;" : ""}${c.bold ? "font-weight:700;" : ""}">${esc(c.text)}</span>` : c);
  return `<div class="g-tscroll"><table class="g-table"><thead><tr>${cols.map((c) => `<th class="${c.a || ""}" style="${c.w ? "width:" + c.w + "px" : ""}">${esc(c.t)}</th>`).join("")}</tr></thead><tbody>${rows.map((r) =>
    `<tr class="${r.hl ? "hl" : ""}${r.zone ? " zone" : ""}${r.down ? " down" : ""}">${r.cells.map((c, i) => `<td class="${cols[i].a || ""}">${cell(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
export function overlay(html) { const o = document.createElement("div"); o.className = "g-overlay"; o.innerHTML = html; document.body.append(o); return o; }

// ---------- page shell of the other game pages: a slim top row (back to the menu, keys), then the page ----------
export const KEYS_HTML = (keys) => keys.map(([k, d]) => `<span><kbd>${k}</kbd> ${d}</span>`).join("");
export const shell = (body, keys = [], cls = "") => `<div class="gp ${cls}"><div class="ks-top"><nav class="ks-links"><a href="#/game">‹ Menu</a></nav><div class="ks-keys">${KEYS_HTML(keys)}</div></div>${body}</div>`;
// ---------- a dashboard page: one slim bar (back, the page's name, its sections, filters, the keys behind "?"), then the page, which
// fills the window and never scrolls from 1280x720 up (docs/design.md "Dashboard"); only a long list scrolls, inside its own panel,
// or has pages (pager, pagedGrid). tabs: labels (HTML) of the sections, `tab` the one shown; right: HTML for the filters' place.
// back: where ‹ leads from a main page; parent: a page opened from many places goes back to where it was opened from, or to `parent` when
// that is not known (Esc there: Nav.back(parent)). A bare ‹ is the menu, any other place is named
export function dash(title, body, { tabs = [], tab = 0, right = "", keys = [], cls = "", back = ["#/game", "Menu"], parent = null } = {}) {
  Nav.name(title);
  const b = parent ? Nav.from(parent) : back && { href: back[0], label: back[1] };
  return `<div class="gp dash ${cls}"><header class="ds-top">${b ? `<a class="ds-back" href="${esc(b.href)}"${parent ? " data-nav" : ""} aria-label="Back: ${esc(b.label)}" title="Back: ${esc(b.label)}">‹${b.label === "Menu" ? "" : `<span>${esc(b.label)}</span>`}</a>` : ""}<h1>${esc(title)}</h1>
      ${tabs.length ? `<nav class="pl-seg ds-tabs" role="tablist">${tabs.map((x, i) => `<button type="button" role="tab" data-tab="${i}" class="${i === tab ? "on" : ""}" aria-selected="${i === tab}">${x}</button>`).join("")}</nav>` : ""}
      <div class="ds-right">${right}</div>
      ${keys.length ? `<details class="ds-help"><summary aria-label="Keys" title="Keys">?</summary><div>${KEYS_HTML(keys)}</div></details>` : ""}</header>
    <div class="ds-body">${body}</div></div>`;
}
// a click on a section of a dashboard: pick(index); the focus stays where it was, so the arrow keys keep working
export function wireTabs(v, pick) {
  for (const b of v.querySelectorAll(".ds-tabs [data-tab]")) { b.addEventListener("mousedown", (e) => e.preventDefault()); b.onclick = () => pick(Number(b.dataset.tab)); }
}
// ‹ Page 2 of 14 ›: an element with set(page, pages); hidden while there is only one page. onTurn(d) gets -1 or 1
export function pager(onTurn, what = "Page") {
  const el = document.createElement("div");
  el.className = "ds-pager";
  el.innerHTML = `<button type="button" aria-label="Previous page">${CHEV(-1)}</button><span aria-live="polite"></span><button type="button" aria-label="Next page">${CHEV(1)}</button>`;
  const [prev, next] = el.querySelectorAll("button");
  for (const [b, d] of [[prev, -1], [next, 1]]) { b.addEventListener("mousedown", (e) => e.preventDefault()); b.onclick = () => onTurn(d); }
  const set = (page, pages, text = "") => {
    el.hidden = pages < 2; prev.disabled = page <= 0; next.disabled = page >= pages - 1;
    el.querySelector("span").textContent = text || `${what} ${page + 1} of ${pages}`;
  };
  return { el, set };
}
// as many items as fit into `host` at once, the rest on further pages (the pager goes under it, into `foot`). Cards: `want` = the width
// a card should have (it shrinks or grows to fill the rows), `extra` = the height of what stands under each; rows: `row` = a row's height, `rowW` = the width it needs (several columns of rows when there is room).
// draw(items, host) fills the host with one page; the returned set(items, page) shows other items, turn(d) another page
export function pagedGrid(host, foot, draw, { want = 150, gap = 14, extra = 0, row = 0, rowW = 0, ratio = 1.4, what } = {}) {
  let items = [], first = 0, per = 1, was = "";
  const pg = pager((d) => turn(d), what);
  foot.append(pg.el); host.classList.add("ds-paged");
  function fit() {
    const W = host.clientWidth, free = getComputedStyle(host).overflowY !== "visible";      // a page that scrolls (a phone): no height to fill
    const H = free ? host.clientHeight : 0;
    if (row) return { cols: rowW ? Math.max(1, Math.floor(W / rowW)) : 1, rows: H ? Math.max(1, Math.floor((H + 1) / row)) : 10, w: W };
    let best = null;
    const most = Math.max(2, Math.floor((W + gap) / (want * 0.62 + gap)));                  // the number of columns that fills the place best with cards near `want`
    for (let cols = 2; cols <= most; cols++) {
      const wide = (W - gap * (cols - 1)) / cols;
      const rows = H ? Math.max(1, Math.floor((H + gap) / (Math.min(wide, want) * ratio + extra + gap))) : 4;
      const w = Math.min(wide, want * 1.4, H ? ((H - gap * (rows - 1)) / rows - extra) / ratio : wide);
      const score = (Math.abs(w - want) * (w < want ? 2 : 1)) / want - (2.2 * cols * rows * w * w * ratio) / Math.max(1, W * (H || W));
      if (!best || score < best.score) best = { cols, rows, w, score };
    }
    return best;
  }
  function paint(force) {
    if (!host.isConnected) return;
    const f = fit(), n = f.cols * f.rows, key = `${f.cols}x${f.rows}`;
    host.style.setProperty("--gap", gap + "px"); host.style.setProperty("--cols", f.cols); host.style.setProperty("--w", Math.floor(f.w) + "px");
    if (!force && key === was) return;
    was = key; per = n;
    first = Math.max(0, Math.min(first, items.length - 1)); first -= first % per;
    draw(items.slice(first, first + per), host);
    pg.set(first / per, Math.max(1, Math.ceil(items.length / per)));
  }
  function turn(d) { const to = first + d * per; if (to >= 0 && to < items.length) { first = to; paint(true); } }
  const seen = new ResizeObserver(() => (host.isConnected ? paint(false) : seen.disconnect()));
  seen.observe(host);
  return { set: (xs, at = 0) => { items = xs; first = at; paint(true); }, turn, first: () => first };
}

// a team's or player's Elo at a size (5v5 when no size is given): "Elo 1612 ± 40", "provisional" under 6 games
export const eloText = (t, size) => {
  const r = t.ratings && t.ratings[String(size || 5)];
  if (r && r.games) return `Elo ${r.elo} ± ${r.pm}${size ? ` (${size}v${size})` : ""}${r.placed ? "" : ", provisional"}`;
  if (!size && t.elo != null) return `Elo ${t.elo}`;
  return size ? `Not rated at ${size}v${size} yet` : "Elo not rated yet";
};
// the Elo of every size in one line: "1v1 1490 · 2v2 – · … · 5v5 1612"
export const eloSizes = (t) => [1, 2, 3, 4, 5].filter((n) => !t.sizes || t.sizes.includes(n)).map((n) => {
  const r = t.ratings && t.ratings[String(n)];
  return `<span class="elo-sz"><small>${n}v${n}</small> ${r && r.games ? `<b>${r.elo}</b><small>±${r.pm}</small>` : "–"}</span>`;
}).join("");
export const playsText = (t) => t.plays || "Play style not measured yet (python3 tools/team_profiles.py).";
export const whoDrives = (t) => (t.net ? `Every player is the same trained net (${t.league === "il" ? "imitation of your recorded play" : "reinforcement learning"}); it plays 5v5 only.`
  : t.kinds.length > 1 ? "A mixed line-up: " + t.kinds.map((k) => ({ rules: "rule-based", net: "net" })[k]).join(", ") + " players."
  : t.kinds[0] === "net" ? "Every player is a trained net." : "Driven by the handmade AI.");
