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

// ---------- a face of your own (web/draw.js face traits): the traits you step through, and a random new face ----------
const TRAITS = [["skin", "Skin", () => Draw.SKINS], ["hair", "Hair", () => Draw.FACE.hair], ["hairCol", "Hair colour", () => Draw.HAIRS],
  ["beard", "Beard", () => ["none", "stubble", "full", "moustache", "goatee"]], ["eyes", "Eyes", () => Draw.FACE.eyes], ["mouth", "Mouth", () => Draw.FACE.mouth],
  ["brows", "Brows", () => Draw.FACE.brows]];
const TRAIT_KEYS = ["skin", "hair", "hairCol", "eyes", "mouth", "beard", "brows", "band", "bg", "freckles"];
export const randomFace = () => { const spec = Draw.faceSpec("face:" + Math.random()); return Object.fromEntries(TRAIT_KEYS.map((k) => [k, spec[k]])); };
// the ‹ › buttons of every trait inside `el`; a click changes s.face and calls onChange
export function facePicker(el, s, onChange) {
  el.innerHTML = TRAITS.map(([k, label]) => `<div class="lg-trait"><span>${label}</span><button type="button" data-k="${k}" data-d="-1" aria-label="${label}: previous">‹</button><button type="button" data-k="${k}" data-d="1" aria-label="${label}: next">›</button></div>`).join("");
  for (const b of el.querySelectorAll("button")) b.onclick = () => {
    const [, , list] = TRAITS.find((t) => t[0] === b.dataset.k), l = list(), k = l.indexOf(s.face[b.dataset.k]);
    s.face[b.dataset.k] = l[((k < 0 ? 0 : k) + Number(b.dataset.d) + l.length) % l.length]; onChange();
  };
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
