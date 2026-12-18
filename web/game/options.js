// The Game (web/game.js has the overview): the Options page (#/game/options[/graphics | /match | /controls]) and the two pieces
// the pause card reuses (web/game/match.js): the option rows and the controls table. Everything is kept in this browser (prefs,
// web/game/core.js); web/game/render.js reads the graphics options every frame, so a change shows at once.
import { $, G, gfx, mount, pitchOf, prefs, savePrefs, setGfx, shell } from "./core.js";
import { BALLS, MOWS, TONES, dressPitch, pickLook } from "./looks.js";
import { seg, toggleBtn } from "./quick.js";
import { MARKERS, drawBall, drawMarker, drawNets, drawPitch, markerColor, markerHidesNumber, shadow, text } from "./render.js";

// every option: a segmented choice (seg: [[value, label]]) or an on / off switch; get / set read and store it
const G_ = (k) => () => gfx()[k], S_ = (k) => (v) => setGfx(k, v);
export const OPTIONS = {
  field: { label: "Field", desc: "Varied: a new grass tone and mowing pattern every match. Classic: each pitch's own colours.",
    seg: [["varied", "Varied"], ["classic", "Classic"]], get: G_("field"), set: S_("field") },
  ball: { label: "Ball", desc: "Varied: a different ball every match; or always the same one.",
    seg: [["varied", "Varied"], ...Object.entries(BALLS).map(([k, b]) => [k, b.label])], get: G_("ball"), set: S_("ball") },
  ballSpin: { label: "Ball rotation", desc: "The ball's patches turn as it rolls.", get: G_("ballSpin"), set: S_("ballSpin") },
  shadows: { label: "Shadows", desc: "A soft shadow under the ball, every player and the posts.", get: G_("shadows"), set: S_("shadows") },
  camera: { label: "Camera", desc: "How close the camera follows the ball.", seg: [["close", "Close"], ["normal", "Normal"], ["far", "Whole pitch"]],
    get: G_("camera"), set: S_("camera") },
  effects: { label: "Goal effects", desc: "Confetti, sparks and rings around the scorer when a goal goes in.", get: G_("effects"), set: S_("effects") },
  marker: { label: "Marker", desc: "How the player you control stands out: P1 on its shirt, a ring, an arrow above it or a spotlight under it.",
    seg: Object.entries(MARKERS), get: G_("marker"), set: S_("marker") },
  markerColor: { label: "Marker colour", desc: "White, or each person's own colour (P1 red, P2 blue ...), also on the off-screen arrow.",
    seg: [["white", "White"], ["person", "Each person's"]], get: G_("markerColor"), set: S_("markerColor") },
  calls: { label: "Show calls", key: "C", desc: "When a player calls (on ball, free, running, cover), a mark on the pitch for a moment.",
    get: () => prefs.calls !== false, set: (v) => { prefs.calls = v; savePrefs(); if (G.match) G.match.hideCalls = !v; } },
  names: { label: "Show names", key: "L", desc: "Each player's surname under its number.",
    get: () => prefs.names !== false, set: (v) => { prefs.names = v; savePrefs(); if (G.match) G.match.hideNames = !v; } },
};
export const GRAPHICS = ["field", "ball", "marker", "markerColor", "ballSpin", "shadows", "camera", "effects"];
export const IN_MATCH = ["calls", "names", "marker", "markerColor", "ballSpin", "shadows", "camera", "effects"];   // the pause card's Options (a match's field and ball are set)

// the rows of `keys`: label, what it does, the control; onChange() after every change
export function optionRows(keys, onChange = () => {}) {
  const box = document.createElement("div");
  box.className = "op-rows";
  for (const k of keys) {
    const o = OPTIONS[k], row = document.createElement("div");
    row.className = "op-row";
    row.innerHTML = `<div class="op-t"><b>${o.label}${o.key ? ` <kbd>${o.key}</kbd>` : ""}</b><small>${o.desc}</small></div><div class="op-c"></div>`;
    const ctl = o.seg
      ? seg("", o.seg.map((x) => x[1]), Math.max(0, o.seg.findIndex((x) => x[0] === o.get())), (i) => { o.set(o.seg[i][0]); onChange(k); }).el
      : toggleBtn("", o.label, o.get, (v) => { o.set(v); onChange(k); });
    $(".op-c", row).append(ctl);
    box.append(row);
  }
  return box;
}

// every key, keyboard and controller, as one table (the Options page's Controls tab and the pause card's Controls)
// ctx: pad = show the controller column, sw = the match lets you switch player, session = a puzzle (no restart)
export function controlsHtml({ pad = true, sw = true, session = false } = {}) {
  const k = (s) => s.split(" ").map((x) => `<kbd>${x}</kbd>`).join(" ");
  const rows = [
    ["Move", k("W A S D") + " or " + k("↑ ↓ ← →"), "Left stick"],
    ["Kick", k("Space") + " or " + k("X"), k("A") + " " + k("X") + " " + k("RT")],
    ["Call to your teammates: on ball / free / running / cover (again: drop it)", k("1 2 3 4"), "Right stick ↓ ↑ → ←"],
    sw && ["Switch player (tap again: the next one)", k("Q"), k("LB") + " " + k("RB")],
    ["Speed ×1 ×2 ×4 ×8", k("T"), k("⧉")],
    ["Pause / resume", k("Esc") + " or " + k("P"), k("☰") + " / " + k("A")],
    ["Show calls", k("C"), ""], ["Show names", k("L"), ""], ["Sound on / off", k("N"), ""],
    !session && ["Paused: restart", k("R"), k("Y")],
    ["Paused: quit the match", k("M"), k("⧉")],
    ["Paused: options / controls", k("O") + " / " + k("K"), ""],
    pad && ["Menus: move / use / back", k("↑ ↓ ← →") + " / " + k("Enter") + " / " + k("Esc"), "D-pad or left stick / " + k("A") + " / " + k("B")],
    pad && ["Menus: tab, page, size", k("← →"), k("LB") + " " + k("RB")],
    pad && ["Menus: kick off, play", k("Enter"), k("☰")],
  ].filter(Boolean);
  return `<div class="g-tscroll"><table class="op-keys"><thead><tr><th>Action</th><th>Keyboard</th>${pad ? "<th>Controller</th>" : ""}</tr></thead><tbody>${rows.map(([a, kb, pd]) =>
    `<tr><td>${a}</td><td>${kb}</td>${pad ? `<td>${pd || "–"}</td>` : ""}</tr>`).join("")}</tbody></table></div>`;
}

// ---------- the page ----------
const TABS = [["graphics", "Graphics"], ["match", "Match"], ["controls", "Controls"]];
export function optionsPage(name) {
  let tab = Math.max(0, TABS.findIndex((t) => t[0] === name));
  const v = mount(shell(`<section class="gp-hero row op-head" style="--kc:#4f9a5a"><div class="gt-info"><div class="gp-pill">Options</div>
      <h1 class="gt-name">Options</h1><p class="gt-plays">How a match looks, what the pitch shows, and every key. Kept in this browser.</p></div></section>
    <nav class="gp-tabs" role="tablist">${TABS.map(([id, label], i) => `<button type="button" role="tab" data-tab="${i}">${label}</button>`).join("")}</nav>
    <div id="op-body" class="gh-body"></div>`, [["← →", "tab"], ["Esc", "menu"]]));
  const body = $("#op-body", v);
  function show(i) {
    tab = (i + TABS.length) % TABS.length;
    history.replaceState(null, "", "#/game/options/" + TABS[tab][0]);
    for (const b of v.querySelectorAll("[data-tab]")) { const on = Number(b.dataset.tab) === tab; b.classList.toggle("on", on); b.setAttribute("aria-selected", on); }
    const id = TABS[tab][0];
    if (id === "graphics") {
      body.innerHTML = `<div class="op-grid"><section class="gp-card"><h2>Graphics</h2><div id="op-rows"></div></section>
        <section class="gp-card op-prev"><h2>Preview</h2><canvas class="op-cv"></canvas><div class="op-cap" id="op-cap"></div></section></div>`;
      const pv = preview($(".op-cv", body), $("#op-cap", body));
      $("#op-rows", body).append(optionRows(GRAPHICS, (k) => (k === "field" || k === "ball") && pv.relook()));
    } else if (id === "match") {
      body.innerHTML = `<section class="gp-card"><h2>In a match</h2><div id="op-rows"></div>
        <div class="g-caption">During a match: the keys next to each, or Esc and then Options.</div></section>`;
      $("#op-rows", body).append(optionRows(["calls", "names"]));
    } else body.innerHTML = `<section class="gp-card"><h2>Controls</h2>${controlsHtml()}
      <div class="g-caption">The same table is in a match: Esc, then Controls (or K).</div></section>`;
  }
  for (const b of v.querySelectorAll("[data-tab]")) { b.addEventListener("mousedown", (e) => e.preventDefault()); b.onclick = () => show(Number(b.dataset.tab)); }
  show(tab);
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    if (e.key === "Escape") location.hash = "#/game";
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); show(tab + (e.key === "ArrowLeft" ? -1 : 1)); }
  };
}

// a small demo pitch with this look and a ball rolling across it; "Varied" shows a new look every few seconds
function preview(cv, cap) {
  const c = pitchOf("big").colors || {};
  const m = { pitch: { half_w: 300, half_h: 160, goal_half: 60, net_depth: 28, out_x: 326, out_y: 184, center_r: 58, box_depth: 85, box_half: 105,
    stripes: 10, pitch: c.pitch || "5f8f4e", outer: c.outer || "466b3a", line: c.line || "dcefd2", statics: [[-300, -60, 8], [-300, 60, 8], [300, -60, 8], [300, 60, 8]] } };
  const kits = [["e5413b", "ffffff"], ["2f6fe0", "ffffff"]];
  const S = {}, players = [[-120, -40, 0, 7], [-40, 70, 0, 10], [90, -60, 1, 4], [170, 50, 1, 9]];
  let at = 0, shown = null;
  const caption = () => {
    const L = m.look, g = gfx();
    shown = g.marker;
    cap.textContent = (g.field === "classic" ? "Classic field" : `${TONES[L.tone].label} · ${MOWS[L.mow].toLowerCase()}`) + ` · ${BALLS[L.ball].label} ball`
      + ` · marker: ${MARKERS[g.marker] || MARKERS.label}`;
  };
  const relook = () => {
    m.look = pickLook(gfx()); dressPitch(m); at = performance.now();
    m.goalCols = kits.map((k) => Draw.goalColour([Draw.rgb(k[0]), Draw.rgb(k[1])], m.pitch.cPitch));
    caption();
  };
  relook();
  const loop = (ts) => {
    if (!cv.isConnected) return;
    requestAnimationFrame(loop);
    const g = gfx(), style = MARKERS[g.marker] ? g.marker : "label", col = markerColor(0);
    if (g.marker !== shown) caption();
    if ((g.field === "varied" || g.ball === "varied") && ts - at > 3500) relook();
    const dpr = window.devicePixelRatio || 1, cw = cv.clientWidth, ch = cv.clientHeight;
    if (!cw || !ch) return;
    if (cv.width !== Math.round(cw * dpr) || cv.height !== Math.round(ch * dpr)) { cv.width = Math.round(cw * dpr); cv.height = Math.round(ch * dpr); }
    const P = m.pitch, u = Math.min(cw / (2 * P.out_x), ch / (2 * P.out_y)), ctx = cv.getContext("2d");
    ctx.setTransform(dpr * u, 0, 0, dpr * u, (dpr * cw) / 2, (dpr * ch) / 2);
    drawPitch(ctx, m);
    const t = ts / 1000, bx = 230 * Math.sin(t * 0.55), by = 110 * Math.sin(t * 1.1);
    if (g.shadows) for (const [x, y] of players) shadow(ctx, x, y, 15);
    for (const [x, y, team, n] of players) {                 // the number 7 is you: drawn with the Marker option, so a click shows at once
      const me = n === 7;
      if (me) drawMarker(ctx, x, y, 15, "P1", col, style, ts, "under");
      Draw.kit(ctx, x, y, 15, "#" + kits[team][0], "#" + kits[team][1], team ? "solid" : "stripes");
      ctx.beginPath(); ctx.arc(x, y, 14, 0, 2 * Math.PI); ctx.lineWidth = 2.5; ctx.strokeStyle = "#000"; ctx.stroke();
      if (!me || !markerHidesNumber(style)) text(ctx, String(n), x - 15, y + 5.5, "c", 30, 14, "#fff", 5);
      if (me) drawMarker(ctx, x, y, 15, "P1", col, style, ts, "over");
    }
    drawBall(ctx, S, bx, by, 10, m.look.ball);
    drawNets(ctx, m);
  };
  requestAnimationFrame(loop);
  return { relook };
}
