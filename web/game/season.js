// The Game (web/game.js has the overview): what Become a Legend (legend.js) and Become a Coach (coach.js) share. Both are a
// season of four divisions (soccer/game/career.py): the face picker of a new career, the division tables, a fixture line, the
// four divisions side by side, a match-rating pill, and the call that sends an action to a career's endpoint and keeps the answer.
import { $, G, RAT, api, esc, overlay, table, teamCell } from "./core.js";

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
      b.append(Draw.faceCanvas({ ...specOf(withTrait(key, c, true)), num: 0 }, 60));
      b.onclick = () => { s.face = withTrait(key, c); onChange(); draw(`[data-c="${b.dataset.c}"]`); };
    });
    if (focus) $(focus, el)?.focus();
  };
  draw();
  return draw;
}

// ---------- the league ----------
// a division's table (vw: a career view: tables, up); `mine` is highlighted
export function standings(mine, vw, d, compact = false) {
  const rows = vw.tables[d], last = vw.tables.length - 1;
  const cols = compact ? [{ t: "#", w: 34 }, { t: "Team" }, { t: "P", w: 40, a: "r" }, { t: "GD", w: 48, a: "r" }, { t: "Pts", w: 52, a: "r" }]
    : [{ t: "#", w: 40 }, { t: "Team" }, { t: "P", w: 48, a: "r" }, { t: "W", w: 48, a: "r" }, { t: "D", w: 48, a: "r" }, { t: "L", w: 48, a: "r" },
      { t: "GF", w: 52, a: "r" }, { t: "GA", w: 52, a: "r" }, { t: "GD", w: 56, a: "r" }, { t: "Pts", w: 60, a: "r" }];
  return `<div class="g-scroll">${table(cols, rows.map((r, k) => {
    const me = r.id === mine, gd = { text: r.gd > 0 ? "+" + r.gd : r.gd, color: r.gd > 0 ? "var(--g-good)" : r.gd < 0 ? "var(--g-bad)" : "var(--g-muted)" };
    const cells = compact ? [{ text: k + 1, color: "var(--g-muted)" }, teamCell(team(r.id), team(r.id).name, "", 22, me), r.p, gd, { text: r.pts, bold: true }]
      : [{ text: k + 1, color: "var(--g-muted)" }, teamCell(team(r.id), team(r.id).name, "", 24, me), r.p, r.w, r.d, r.l, r.gf, r.ga, gd, { text: r.pts, bold: true }];
    return { hl: me, zone: d > 0 ? k < vw.up : k === 0, down: d < last && k >= rows.length - vw.up, cells };
  }))}</div>`;                                                    // on a phone the table scrolls, not the page
}
export const zoneCaption = (vw) => `${vw.division > 0 ? "Green: promoted. " : "Green: champions. "}${vw.division < vw.tables.length - 1 ? "Red: relegated." : ""}`;
export function fixtureLine(mine, f) {
  const me = f.home === mine || f.away === mine;
  const sc = f.played ? `${f.hg} – ${f.ag}` : '<span class="vs">vs</span>';
  return `<div class="gf${me ? " mine" : ""}"><span class="h">${me && f.home === mine ? '<span class="you-pill">You</span>' : ""}${nameOf(f.home)}</span>${Draw.logoTag(f.home, 28)}
    <span class="sc">${sc}</span>${Draw.logoTag(f.away, 28)}<span class="a">${nameOf(f.away)}${me && f.away === mine ? '<span class="you-pill">You</span>' : ""}</span></div>`;
}
export const divisionsGrid = (mine, vw) => `<div class="gh-grid">${vw.tables.map((_, d) => `<section class="gp-card"><h2>${esc(vw.divisions[d])}${d === vw.division ? ' <span class="you-pill">You</span>' : ""}</h2>${standings(mine, vw, d, true)}</section>`).join("")}</div>`;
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
