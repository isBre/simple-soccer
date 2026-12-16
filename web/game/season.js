// The Game (web/game.js has the overview): what Tournament (tournament.js), Become a Legend (legend.js) and Become a Coach (coach.js)
// share. The pieces of their Overview: the poster of the next match (both clubs in their colours, each with its best player's card), a
// table, the other matches and the scorers as rows with pages, the form. For the two careers, seasons of four divisions
// (soccer/game/career.py): the face picker of a new one, the division tables, a match-rating pill, and the call that sends an action to a
// career's endpoint and keeps the answer.
import { cardFan, stickerCard, wireCard } from "./card.js";
import { $, G, RAT, api, dash, esc, fillArt, go, mount, overlay, pagedGrid } from "./core.js";
import { headline, playerCard } from "./players.js";

export const team = (id) => G.byId[id] || { id, name: id, colors: ["888888", "ffffff"], logo: {}, kit: "solid" };
export const nameOf = (id) => esc(team(id).name);
export const ratingPill = (r) => `<span class="lg-rt" style="--rc:${RAT(r)}">${r.toFixed(1)}</span>`;
export const stat = (label, val) => `<div><b>${val}</b><small>${esc(label)}</small></div>`;
export const ordinal = (n) => n + (n % 10 === 1 && n !== 11 ? "st" : n % 10 === 2 && n !== 12 ? "nd" : n % 10 === 3 && n !== 13 ? "rd" : "th");
export const store = (key) => ({
  load: () => { try { return JSON.parse(localStorage.getItem(key) || "null"); } catch (e) { return null; } },
  save: (c) => { try { localStorage.setItem(key, JSON.stringify(c)); } catch (e) {} },
});

// ---------- a face of your own (web/draw.js face traits): every choice of a trait drawn on your own face, and a random new face ----------
const NAMES = { spacebuns: "Space buns", paint: "Face paint", strip: "Nose strip", o: "Surprised", side: "Side parting", wide: "Wide open", full: "Full beard" };
const label = (v) => NAMES[v] || v.charAt(0).toUpperCase() + v.slice(1);
const nth = (what) => (v, i) => `${what} ${i + 1}`;
const TRAITS = [["hair", "Hair", () => Draw.FACE.hair], ["hairCol", "Hair colour", () => [...Draw.HAIRS, ...Draw.FUN_HAIRS], nth("Hair colour")], ["skin", "Skin", () => Draw.SKINS, nth("Skin")],
  ["hat", "Headwear", () => Draw.FACE.hat], ["acc", "Accessory", () => Draw.FACE.acc], ["beard", "Beard", () => Draw.FACE.beard],
  ["eyes", "Eyes", () => Draw.FACE.eyes], ["mouth", "Mouth", () => Draw.FACE.mouth], ["brows", "Brows", () => Draw.FACE.brows]];
const TRAIT_KEYS = ["skin", "hair", "hairCol", "eyes", "mouth", "beard", "brows", "bg", "freckles"];
const any = (l) => l[Math.floor(Math.random() * l.length)];
// any hair there is, and now and then something on the head or the face (band: only the game's own players have that headband)
export function randomFace() {
  const spec = Draw.faceSpec("face:" + Math.random());
  return { ...Object.fromEntries(TRAIT_KEYS.map((k) => [k, spec[k]])), band: false, hair: any(Draw.FACE.hair),
    hat: Math.random() < 0.2 ? any(Draw.FACE.hat) : "none", acc: Math.random() < 0.25 ? any(Draw.FACE.acc) : "none" };
}
// the picker inside `el`: a tab per trait over its choices, each drawn on your face (specOf: your traits -> the face in its shirt); a
// click changes s.face and calls onChange. Picking a hairstyle takes off a hat that would hide it. Returns its redraw (after a new face)
export function facePicker(el, s, specOf, onChange) {
  let tab = 0;
  const hides = (f) => f.hat && !["none", "headband"].includes(f.hat);
  const withTrait = (k, val, show = false) => ({ ...s.face, [k]: val, ...((k === "hair" || (show && k === "hairCol")) && hides(s.face) ? { hat: "none" } : {}) });
  const draw = (focus = "") => {
    const [key, name, list, nameOfChoice = label] = TRAITS[tab], now = s.face[key] || "none";
    el.innerHTML = `<div class="pl-seg" role="tablist" aria-label="Your face">${TRAITS.map(([, l], i) => `<button type="button" role="tab" aria-selected="${i === tab}" class="${i === tab ? "on" : ""}" data-tab="${i}">${l}</button>`).join("")}</div>
      <div class="lg-looks" role="group" aria-label="${name}">${list().map((c, i) => `<button type="button" data-c="${i}" class="${c === now ? "on" : ""}" aria-pressed="${c === now}" aria-label="${nameOfChoice(c, i)}" title="${nameOfChoice(c, i)}"></button>`).join("")}</div>`;
    el.querySelectorAll("[data-tab]").forEach((b) => (b.onclick = () => { tab = Number(b.dataset.tab); draw(`[data-tab="${tab}"]`); }));
    el.querySelectorAll("[data-c]").forEach((b) => {
      const c = list()[Number(b.dataset.c)];
      b.append(Draw.faceCanvas({ ...specOf(withTrait(key, c, true)), num: 0 }, 92));
      b.onclick = () => { s.face = withTrait(key, c); onChange(); draw(`[data-c="${b.dataset.c}"]`); };
    });
    if (focus) $(focus, el)?.focus();
  };
  draw();
  return draw;
}

// ---------- the league ----------
// what the coloured edge of a table's rows means
export const zoneCaption = (vw) => `${vw.division > 0 ? "Green: promoted. " : "Green: champions. "}${vw.division < vw.tables.length - 1 ? "Red: relegated." : ""}`;

// ---------- the pieces of an overview ----------
const YOU = '<span class="you-pill">You</span>';
// a club's best player (its highest Elo) as a card in the club's shirt, or nothing for a club without known players
export function starCard(id) {
  const t = team(id), best = (t.lineup || []).map((x) => G.playerById[x]).filter(Boolean).sort((a, b) => (headline(b)?.elo ?? 0) - (headline(a)?.elo ?? 0))[0];
  return best ? playerCard(best, { team: t, px: 190 }) : "";
}
// the poster of a match: { f: the fixture, mine: your club's id, kicker: the round, notes: {club id: "2nd · 9 pts"}, acts: HTML of the
// buttons, under: HTML under the middle, cards: false for crests only (low: a strip), extra: {club id: HTML under its name} }
export function poster({ f, mine, kicker, notes = {}, acts = "", under = "", cards = true, extra = {} }) {
  const side = (id, where) => { const t = team(id), star = cards ? starCard(id) : "";
    return `<div class="po-side ${where}" style="--kc:#${t.colors[0]}"><span class="po-mark">${Draw.logoTag(id, 300)}</span>${star}
      <div class="po-name">${Draw.logoTag(id, cards ? 46 : 52)}<b>${nameOf(id)}</b><small>${id === mine ? YOU : ""}${[where === "h" ? "Home" : "Away", notes[id]].filter(Boolean).join(" · ")}</small>${extra[id] || ""}</div></div>`; };
  return `<section class="po${cards ? " ds-grow" : " po-low"}">${side(f.home, "h")}${side(f.away, "a")}
    <div class="po-mid"><small>${esc(kicker)}</small><b>${f.played ? `${f.hg}–${f.ag}` : "VS"}</b>${under}</div>${acts ? `<div class="po-acts">${acts}</div>` : ""}</section>`;
}
// a panel whose rows have pages: the section's HTML (id = where the rows go); fill it with rowsInto after the page is mounted
export const panel = (id, title, right = "", cls = "ds-grow") => `<section class="gp-card ${cls}"><h2>${title}<span class="sp"></span>${right ? `<small>${right}</small>` : ""}</h2><div class="ds-grow ds-rows" id="${id}"></div><div id="${id}-foot"></div></section>`;
// (a row is higher on a big window)
export function rowsInto(v, id, rows, { at = 0, row = Math.round(Math.max(34, Math.min(46, innerHeight / 22))), rowW = 0, empty = "Nothing yet" } = {}) {
  const host = $("#" + id, v);
  if (!host) return null;
  if (!rows.length) { host.innerHTML = `<div class="ds-empty">${empty}</div>`; return null; }
  host.style.gridAutoRows = row + "px";
  const list = pagedGrid(host, $(`#${id}-foot`, v), (xs) => { host.innerHTML = xs.join(""); fillArt(host); }, { row, rowW });
  list.set(rows, Math.max(0, at));
  return list;
}
const gdText = (gd) => `<span class="num" style="color:${gd > 0 ? "var(--g-good)" : gd < 0 ? "var(--g-bad)" : "var(--g-muted)"}">${gd > 0 ? "+" : ""}${gd}</span>`;
// a table as rows: place, club, played, goal difference, points; zone(k) / down(k): the places that go up / down
export const tableRows = (rows, mine, { zone = () => false, down = () => false } = {}) => rows.map((r, k) => `<div class="ds-row tb${r.id === mine ? " me" : ""}${zone(k) ? " zone" : down(k) ? " down" : ""}">
  <span class="n">${k + 1}</span>${Draw.logoTag(r.id, 22)}<span class="t">${nameOf(r.id)}</span><small class="num">${r.p}</small>${gdText(r.gd)}<b class="num">${r.pts}</b></div>`);
// a division's places: the first `up` go up (the champion in the top one), the last `up` go down
export const divisionZones = (vw, d) => ({ zone: (k) => (d > 0 ? k < vw.up : k === 0), down: (k) => d < vw.tables.length - 1 && k >= vw.tables[d].length - vw.up });
// a match as one row; the legs of a tie and the scorers on hover
export function matchRow(f, mine) {
  const sc = f.played ? `${f.hg}–${f.ag}` : "vs", leg = f.leg == null ? "" : f.leg === 0 ? "Replay" : f.leg === 1 ? "1st leg" : "2nd leg" + (f.agg ? `, aggregate ${f.agg[0]}–${f.agg[1]}${f.agg_note ? ` (${f.agg_note})` : ""}` : "");
  const goals = (f.goals || []).map((g) => `${Math.floor(g.clock / 60) + 1}' ${g.scorer}${g.own ? " (OG)" : ""}`).join(", ");
  return `<div class="ds-row mt${f.home === mine || f.away === mine ? " me" : ""}" title="${esc([f.ot ? "Golden goal" : "", leg, goals].filter(Boolean).join(" · "))}"><span class="t h">${nameOf(f.home)}</span>${Draw.logoTag(f.home, 22)}
    <b class="sc${f.played ? "" : " vs"}">${sc}</b>${Draw.logoTag(f.away, 22)}<span class="t">${nameOf(f.away)}</span></div>`;
}
// the scorers of a competition as rows ({ id?, name, team, goals }); isMe(row): yours
export const scorerRows = (rows, key = "goals", isMe = () => false) => rows.filter((x) => x[key]).map((x, k) => `<div class="ds-row${isMe(x) ? " me" : ""}"><span class="n">${k + 1}</span>${x.id && G.playerById[x.id] ? Draw.faceTag(x.id, 26, "pl-face") : Draw.logoTag(x.team, 24)}
  <span class="t">${x.id && G.playerById[x.id] ? `<a href="#/game/players/${encodeURIComponent(x.id)}">${esc(x.name)}</a>` : esc(x.name)}</span>${x.id && G.playerById[x.id] ? Draw.logoTag(x.team, 20) : ""}<b>${x[key]}</b></div>`);
// your last matches as small tiles, the newest last: { gf, ga, opp, rating? }
export const formTiles = (log, title = (l) => "") => `<div class="po-form">${log.map((l) => { const o = l.gf > l.ga ? "w" : l.gf === l.ga ? "d" : "l";
  return `<div title="${esc(`${team(l.opp).name} ${l.gf}–${l.ga}${title(l)}`)}">${Draw.logoTag(l.opp, 24)}<span class="wdl ${o}">${o.toUpperCase()}</span><small>${l.gf}–${l.ga}</small>${l.rating != null ? ratingPill(l.rating) : ""}</div>`; }).join("")}</div>`;
// the whole table, with won, drawn, lost and the goals
export const fullTable = (rows, mine, { zone = () => false, down = () => false } = {}) => `<div class="ft"><div class="ft-h"><span>#</span><span></span><span>Team</span><span>P</span><span>W</span><span>D</span><span>L</span><span>GF</span><span>GA</span><span>GD</span><b>Pts</b></div>${rows.map((r, i) =>
  `<div class="${r.id === mine ? "me" : ""}${zone(i) ? " zone" : down(i) ? " down" : ""}"><span>${i + 1}</span>${Draw.logoTag(r.id, 24)}<span class="t">${nameOf(r.id)}</span><span>${r.p}</span><span>${r.w}</span><span>${r.d}</span><span>${r.l}</span><span>${r.gf}</span><span>${r.ga}</span><span>${r.gd > 0 ? "+" : ""}${r.gd}</span><b>${r.pts}</b></div>`).join("")}</div>`;

// ---------- the sections the two careers have in common (body: the dashboard's body, mounted) ----------
// your division's table with its scorers; isMe(row): yours
export function tableSection(v, body, mine, vw, isMe) {
  body.classList.add("tb-groups", "one");
  body.innerHTML = `<section class="gp-card"><h2>${esc(vw.division_name)}<span class="sp"></span><small>${zoneCaption(vw)}</small></h2><div class="ds-grow ds-scroll">${fullTable(vw.tables[vw.division], mine, divisionZones(vw, vw.division))}</div></section>${panel("sc-rows", "Top scorers", "", "")}`;
  rowsInto(v, "sc-rows", scorerRows(vw.scorers, "goals", isMe), { row: 44, empty: "No goals yet" });
}
// the four divisions side by side
export function divisionsSection(v, body, mine, vw) {
  body.classList.add("tb-four");
  body.innerHTML = vw.tables.map((_, d) => panel("dv-" + d, esc(vw.divisions[d]), "", d === vw.division ? "mine" : "")).join("");
  vw.tables.forEach((rows, d) => rowsInto(v, "dv-" + d, tableRows(rows, mine, divisionZones(vw, d)), { row: 44 }));
}
// "2nd · 9 pts" in your division
export function placeNote(vw, id) { const rows = vw.tables[vw.division], k = rows.findIndex((r) => r.id === id); return k < 0 ? "" : `${ordinal(k + 1)} · ${rows[k].pts} pts`; }
// the column with your card and what you have reached: meters [{ label, value, max, cls }], under: more HTML
export const meColumn = (card, club, where, meters, under = "") => `<section class="gp-card me-col" style="--kc:#${club.colors[0]}">${card}<div class="lg-club">${where}</div>
  <div class="lg-meters">${meters.map((m) => `<div class="lg-meter ${m.cls || ""}"><span>${esc(m.label)}</span><em>${m.text}</em><i><b style="width:${Math.max(0, Math.min(100, (100 * m.value) / (m.max || 100)))}%"></b></i></div>`).join("")}</div>${under}</section>`;
// the steps of a ladder: [name, points] and the points you have
export const ladder = (steps, have) => `<div class="lg-ladder">${steps.map(([n, p]) => `<div class="${have >= p ? "on" : ""}"><b>${esc(n)}</b><small>${p} pts</small></div>`).join("")}</div>`;
// the end of a career: your card on the stage, what you won
export const farewell = ({ club, card, kicker, title, line, acts }) => `<section class="tro" style="--kc:#${club.colors[0]}"><i class="tro-rays"></i><div class="tro-top"><small>${esc(kicker)}</small><b>${esc(title)}</b><span>${line}</span></div><div class="tro-me">${card}</div><div class="po-acts">${acts}</div></section>`;
// a click on your own card turns it
export const wireMe = (v) => wireCard($(".me-col > .pc, .tro-me > .pc", v));

// ---------- a new career: your card, the face picker and the settings side by side ----------
// { title, what: "player", name, save(name), s: {face, ...}, specOf(face), card(s): the card's line and its signature, fields: HTML and
// els: elements of the settings, wire(v, card), begin(s): starts it (throws what went wrong), busy: the text meanwhile; go: the button's text, back: the page Esc and ‹ open, hint: the
// placeholder of the name (The Climb's friends use the same page) }
export function newCareer({ title, what, s, save, specOf, card: more, fields = "", els = [], wire = () => {}, begin, busy = "", go: goText = "Start my career", back = ["#/game", "Menu"], hint = `Your ${what}'s name`, max = 32 }) {
  const v = mount(dash(title, `<section class="cn-card" id="cn-card"></section>
      <section class="gp-card cn-face"><h2>${what === "friend" ? "Face" : "Your face"}<span class="sp"></span><button type="button" class="ks-btn2" id="cn-roll">Surprise me</button></h2><div class="lg-traits ds-grow" id="cn-traits"></div></section>
      <section class="gp-card cn-set"><h2>${what === "friend" ? "A friend" : `Your ${esc(what)}`}</h2><div class="ds-grow ds-scroll cn-fields"><label class="lg-field"><span>Name</span><input id="cn-name" class="pl-q" maxlength="${max}" placeholder="${esc(hint)}" value="${esc(s.name)}"></label>${fields}<div id="cn-els" class="lg-segs"></div></div>
        <span class="g-bad" id="cn-err" role="alert"></span><button type="button" class="ks-go pz-go" id="cn-go">${esc(goText)}</button></section>`, { cls: "cn", keys: [["Enter", goText.toLowerCase()], ["Esc", back[1].toLowerCase()]], back }));
  $(".ds-body", v).classList.add("cn-grid");
  $("#cn-els", v).append(...els);
  const host = $("#cn-card", v), err = $("#cn-err", v);
  const card = () => {
    const spec = { ...specOf(s.face), bare: true };
    host.innerHTML = stickerCard({ name: s.name || "Your Name", faceHtml: Draw.faceTagSpec(spec, 300, "pc-facecv"), elo: null, eloLabel: "a new career", number: 0, c1: spec.c1, c2: spec.c2, ...more(s) });
    fillArt(host); wireCard($(".pc", host));
  };
  $("#cn-name", v).oninput = (e) => { s.name = e.target.value; save(s.name); err.textContent = ""; card(); };
  const picks = facePicker($("#cn-traits", v), s, specOf, card);
  $("#cn-roll", v).onclick = () => { const { num, sign } = s.face; s.face = { ...randomFace(), num, sign }; card(); picks(); };
  wire(v, card); card();
  async function start() {
    if (G.busy) return;
    if (!s.name.trim()) { err.textContent = `Give your ${what} a name.`; $("#cn-name", v).focus(); return; }
    G.busy = true; err.textContent = "";
    $("#cn-go", v).textContent = busy || goText;
    try { await begin(s); } catch (e) { err.textContent = `That did not work: ${e.message}`; }
    finally { G.busy = false; const go2 = $("#cn-go", v); if (go2) go2.textContent = goText; }
  }
  $("#cn-go", v).onclick = start;
  $("#cn-name", v).addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); start(); } });   // inputs keep their keys (web/game.js)
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    const at = document.activeElement, inField = at?.tagName === "INPUT";
    if (e.key === "Escape") { if (inField) at.blur(); else go(back[0]); }
    else if (e.key === "Enter" && !inField && !["BUTTON", "A"].includes(at?.tagName)) { e.preventDefault(); start(); }
  };
}
// a champion's screen: the club in its colours, its crest, its five as cards, the buttons
export function trophy({ id, kicker, title, line = "", acts = "" }) {
  const t = team(id), five = (t.lineup || []).map((x) => G.playerById[x]).filter(Boolean);
  return `<section class="tro" style="--kc:#${t.colors[0]};--k2:#${t.colors[1]}"><i class="tro-rays"></i><div class="tro-top"><small>${esc(kicker)}</small>${Draw.logoTag(id, 130)}<b>${esc(title)}</b>${line ? `<span>${line}</span>` : ""}</div>
    ${five.length > 1 && five.every((p) => p === five[0]) ? `<div class="tro-fan">${cardFan(playerCard(five[0], { team: t, px: 200 }), five.length)}</div>` : five.length ? `<div class="cr"><div class="cr-in">${five.map((p, i) => `<div class="cr-c" style="--i:${i}">${playerCard(p, { team: t, px: 170 })}</div>`).join("")}</div></div>` : ""}<div class="po-acts">${acts}</div></section>`;
}
export const champions = (ids, vw) => `<div class="lg-champs">${(ids || []).map((id, d) => `<div>${Draw.logoTag(id, 30)}<span><small>${esc(vw.divisions[d])}</small>${nameOf(id)}</span></div>`).join("")}</div>`;

// ---------- sending an action: POST {action, c, ...extra} to `endpoint`, keep the career it answers, draw it again ----------
// (a wait text shows an overlay while the server works; an error is shown in one)
export function actor(endpoint, keep, route, render) {
  return async function act(c, action, wait = "", extra = {}) {
    if (G.busy) return null;
    G.busy = true;
    let o = wait ? overlay(`<div>${esc(wait)}</div><div class="bar2"><i></i></div>`) : null;
    try {
      const d = await api(endpoint, { action, c, ...extra });
      keep(d.c); o?.remove();
      if (location.hash.startsWith(route)) render(d.c, d.view);
      return d;
    } catch (e) {
      o = o || overlay("");
      o.innerHTML = `<div>That did not work:<br><span style="font-size:18px">${esc(e.message)}</span></div><button class="g-btn primary">Close</button>`;
      $(".g-btn", o).onclick = () => o.remove(); $(".g-btn", o).focus();
      return null;
    } finally { G.busy = false; }
  };
}
