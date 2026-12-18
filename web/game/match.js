// The Game (web/game.js has the overview): the live match over the WebSocket and the cards over it.
import { $, G, card, esc, go, gfx, mount, prefs, savePrefs } from "./core.js";
import { dressPitch, pickLook } from "./looks.js";
import { IN_MATCH, controlsHtml, optionRows } from "./options.js";
import { clockText, drawMatch, onGoal, sfx, text } from "./render.js";
import { report } from "./report.js";
import { padConnected } from "./pad.js";
import { teams } from "./teams.js";

// ---------- the live match ----------
export function play(p) { G.pending = p; go("#/game/match"); }
export function stopMatch() {
  const M = G.match; if (!M) return;
  M.stopped = true; cancelAnimationFrame(M.raf);
  Sound.crowdOff(); if (M.paused) Sound.pause(false);
  window.removeEventListener("blur", M.onBlur);
  try { M.ws.send(JSON.stringify({ quit: 1 })); } catch (e) {}
  try { M.ws.close(); } catch (e) {}
  G.match = null;
}
// Who plays with what. p.devices (local multiplayer, web/game/seats.js): one device per person of setup.humans, in order, "kb",
// "pad:<index>" (the Gamepad API index) or "phone:<id>" (web/game/phone.js); each device moves only its own person. Without it
// every device moves the one human.
export const humanOf = (M, dev) => (M.p.devices ? M.p.devices.indexOf(dev) : 0);
// a match that counts (Ranked, The Climb): no restart, and leaving it is a loss
export const counts = (M) => !!(M.p.ranked || M.p.counts);
export const devOfEvent = (e) => (e && e.dev ? e.dev : e && e.padIndex != null ? "pad:" + e.padIndex : "kb");
export const devName = (dev) => (dev === "kb" ? "Keyboard" : dev.startsWith("phone:") ? "Phone " + (G.phoneNo?.[dev.slice(6)] || "")
  : "Controller " + (Number(dev.slice(4)) + 1));
// P1 red, P2 blue, P3 lime, P4 orange, then purple, cyan, yellow, pink, brown, white: up to 10 people (5v5, every seat a person);
// rings, tags, the side picker
export const HUMAN_COLORS = ["#ef5350", "#42a5f5", "#aed581", "#ffb74d", "#ba68c8", "#4dd0e1", "#fff176", "#f48fb1", "#a1887f", "#eceff1"];
export const humanColor = (k) => HUMAN_COLORS[k % HUMAN_COLORS.length];
// the calls a person picks for the teammates (soccer/ai/person.py): keys 1-4, the controller's right stick (web/game/pad.js)
export const CALL_KEYS = { Digit1: "ball", Digit2: "open", Digit3: "run", Digit4: "cover", Numpad1: "ball", Numpad2: "open", Numpad3: "run", Numpad4: "cover" };
export function sendCall(M, h, call) { if (h >= 0) wsSend(M, M.p.devices ? { call, h } : { call }); }
export const KEYS = { ArrowLeft: [-1, 0], KeyA: [-1, 0], ArrowRight: [1, 0], KeyD: [1, 0], ArrowUp: [0, -1], KeyW: [0, -1], ArrowDown: [0, 1], KeyS: [0, 1] };
export function match(p) {
  document.body.classList.add("g-playing");
  Music.stop(1.2); Sound.unlock();
  const v = mount('<div class="g-match"><canvas></canvas></div>');
  const cv = $("canvas", v);
  const M = G.match = { p, cv, ws: null, meta: null, frames: [], held: new Set(), pads: {}, sentIn: [], paused: false, speed: 1, result: null, error: "", stopped: false,
    cam: null, parts: [], mes: [], goal: null, lastStep: 0, partAcc: 0, raf: 0, ended: false, hideCalls: prefs.calls === false, hideNames: prefs.names === false };
  M.ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws/match");
  M.ws.onopen = () => M.ws.send(JSON.stringify({ setup: p.setup, puzzle: p.puzzle ?? null }));
  M.ws.onmessage = (e) => {
    const d = JSON.parse(e.data);
    if (d.k === "m") prepareMeta(M, d);
    else if (d.k === "f") {
      d.at = performance.now();
      sfx(M, d);
      M.frames.push(d); if (M.frames.length > 8) M.frames.shift();
      for (const ev of d.ev || []) onGoal(M, ev);
    } else if (d.k === "r") {
      M.result = d.result;
      if (p.session) setTimeout(() => { if (G.match === M && !M.stopped && !M.doneCalled) { M.doneCalled = true; p.done(d.result); } }, 1700);   // puzzle: the next round starts by itself
    }
    else if (d.k === "e") M.error = d.error;
  };
  M.ws.onclose = () => { if (!M.result && !M.stopped && !M.error) M.error = "the connection to the game server closed"; };
  M.onBlur = () => {                                   // this window lost the keyboard and the controllers; the phones still play
    M.held.clear();
    for (const d of Object.keys(M.pads)) if (!d.startsWith("phone:")) delete M.pads[d];
    sendAll(M);
  };
  window.addEventListener("blur", M.onBlur);
  G.keyHandler = (e, down) => onKey(M, e, down);
  const loop = (ts) => { if (M.stopped) return; M.raf = requestAnimationFrame(loop); drawMatch(M, ts); };
  M.raf = requestAnimationFrame(loop);
}
export function wsSend(M, obj) { try { if (M.ws.readyState === 1) M.ws.send(JSON.stringify(obj)); } catch (e) {} }
// the keys of person h (default the one human): the keyboard's arrows / WASD first, else a controller's or a phone's stick
// (web/game/pad.js and phone.js set M.pads[device] = {stick, kick}); sent only when they change
export function sendInput(M, h = 0) {
  if (h < 0) return;
  const mine = (dev) => !M.p.devices || M.p.devices[h] === dev;
  let dx = 0, dy = 0, kick = 0;
  if (mine("kb")) {
    for (const k of M.held) if (KEYS[k]) { dx += KEYS[k][0]; dy += KEYS[k][1]; }
    dx = Math.sign(dx); dy = Math.sign(dy);
    if (M.held.has("KeyX") || M.held.has("Space")) kick = 1;
  }
  for (const [dev, q] of Object.entries(M.pads)) {
    if (!mine(dev)) continue;
    if (!dx && !dy && q.stick) [dx, dy] = q.stick;
    if (q.kick) kick = 1;
  }
  const s = `${dx},${dy},${kick}`;
  if (s !== M.sentIn[h]) { M.sentIn[h] = s; wsSend(M, M.p.devices ? { in: [dx, dy, kick], h } : { in: [dx, dy, kick] }); }
}
export function sendAll(M) { for (let h = 0; h < (M.p.devices ? M.p.devices.length : 1); h++) sendInput(M, h); }
export function onKey(M, e, down) {
  const c = e.code;
  if (KEYS[c] || c === "KeyX" || c === "Space") {
    e.preventDefault();
    if (down) M.held.add(c); else M.held.delete(c);
    sendInput(M, humanOf(M, "kb")); return;
  }
  if (!down || e.repeat) return;
  const f = M.frames[M.frames.length - 1], ended = f && f.st === 2 && !M.p.session, ok = c === "Enter" || c === "NumpadEnter";
  if (M.error) { if (ok || c === "Escape") act(M, "quit"); }
  else if (ended) { if ((ok || c === "Escape") && M.result) act(M, "report"); else if (c === "KeyR" && M.p.rematch) act(M, "restart"); }
  else if (c === "Escape" || c === "KeyP") act(M, "pause");
  else if (M.paused && c === "KeyM") act(M, "quit");
  else if (M.paused && c === "KeyR" && !M.p.session && !counts(M)) act(M, "restart");   // a match that counts cannot be replayed
  else if (M.paused && (c === "KeyO" || c === "KeyK")) act(M, c === "KeyO" ? "options" : "controls");
  else if (c === "KeyT") { M.speed = M.speed === 1 ? 2 : M.speed === 2 ? 4 : M.speed === 4 ? 8 : 1; wsSend(M, { speed: M.speed }); }
  else if (CALL_KEYS[c] && !M.paused) sendCall(M, humanOf(M, devOfEvent(e)), CALL_KEYS[c]);
  else if (c === "KeyQ") { const h = humanOf(M, devOfEvent(e)); if (h >= 0) wsSend(M, M.p.devices ? { switch: 1, h } : { switch: 1 }); }
  else if (c === "KeyN") { Sound.unlock(); M.toast = { text: Sound.toggle() ? "Sound on" : "Sound off", at: performance.now() }; }
  else if (c === "KeyC" && !e.metaKey && !e.ctrlKey) act(M, "calls");
  else if (c === "KeyL" && !e.metaKey && !e.ctrlKey) act(M, "names");
}
// what a key or a card button does: pause / resume, restart (same teams, new seed), quit, the report after the final whistle
export function act(M, a) {
  if (a === "pause") { M.paused = !M.paused; M.panel = ""; wsSend(M, { pause: M.paused }); Sound.pause(M.paused); }
  else if (a === "options" || a === "controls") M.panel = M.panel === a ? "" : a;     // the pause card's two views (again: back)
  else if (a === "back") M.panel = "";
  else if (a === "calls") { M.hideCalls = !M.hideCalls; prefs.calls = !M.hideCalls; savePrefs(); M.ovKind = null; M.toast = { text: M.hideCalls ? "Calls hidden" : "Calls shown", at: performance.now() }; }
  else if (a === "names") { M.hideNames = !M.hideNames; prefs.names = !M.hideNames; savePrefs(); M.ovKind = null; M.toast = { text: M.hideNames ? "Names hidden" : "Names shown", at: performance.now() }; }
  else if (a === "restart") { const p = { ...M.p, setup: { ...M.p.setup, seed: Math.floor(Math.random() * 2147483647) } }; G.pending = null; stopMatch(); G.pending = p; match(p); }
  else if (a === "quit") { const q = M.p.quit; G.pending = null; stopMatch(); q(M); }
  else if (a === "report" && M.result) { const res = M.result, done = M.p.done; G.pending = null; stopMatch(); done(res); }
}
// ---------- the cards over the match: pause, full time, error (HTML, so they have real buttons) ----------
export function overlayKind(M, f) {
  if (M.error) return "error";
  if (f && f.st === 2 && !M.p.session) return M.result ? "end" : "wait";
  return M.paused ? (M.panel ? "pause:" + M.panel : "pause") : "";
}
export function syncOverlay(M, f) {
  const kind = overlayKind(M, f);
  if (kind === M.ovKind) return;
  M.ovKind = kind;
  if (!kind) { if (M.ov) M.ov.hidden = true; return; }
  if (!M.ov) { M.ov = document.createElement("div"); M.ov.className = "mo"; M.cv.parentElement.append(M.ov); }
  const ov = M.ov, m = M.meta;
  ov.hidden = false;
  const k = (x) => `<kbd>${x}</kbd>`;
  const sw = m.control === 2 || (m.humans || []).some((h) => h.mode === 2);
  const who = M.p.devices ? `<div class="mo-keys mo-who">${M.p.devices.map((d, i) => `<span><b style="color:${humanColor(i)}">P${i + 1}</b> ${devName(d)} · ${esc(m.teams[m.humans[i].team].name)} · ${m.humans[i].mode === 2 ? "whole team" : "one player"}</span>`).join("")}</div>` : "";
  if (kind === "error") ov.innerHTML = `<div class="mo-card"><div class="mo-k">The match stopped</div><p class="mo-msg">${esc(M.error)}</p>
    <div class="mo-btns"><button type="button" class="ks-go" data-act="quit">Back ${k("Enter")}</button></div></div>`;
  else if (kind === "pause:options" || kind === "pause:controls") {
    const opts = kind === "pause:options";
    ov.innerHTML = `<div class="mo-card mo-panel"><div class="mo-k">Paused · ${opts ? "Options" : "Controls"}</div><div class="mo-pbody"></div>
      <div class="mo-btns"><button type="button" class="ks-btn2" data-act="back" data-pad-first>Back ${k(opts ? "O" : "K")}</button><button type="button" class="ks-go" data-act="pause">Resume ${k("Esc")}</button></div></div>`;
    const pb = $(".mo-pbody", ov);
    if (opts) pb.append(optionRows(IN_MATCH));
    else pb.innerHTML = controlsHtml({ pad: padConnected(), sw, session: !!M.p.session || counts(M) });
  }
  else if (kind === "pause") ov.innerHTML = `<div class="mo-card"><div class="mo-k">Paused · ${f.ot ? "overtime " + clockText(f.ots) : clockText(f.tl) + " left"}</div>
    <div class="mo-sc small"><span class="r">${esc(m.teams[0].name)}</span><b>${f.sc[0]} – ${f.sc[1]}</b><span>${esc(m.teams[1].name)}</span></div>
    <div class="mo-btns col"><button type="button" class="ks-go" data-act="pause">Resume ${k("Esc")}</button>
      ${M.p.session || counts(M) ? "" : `<button type="button" class="ks-btn2" data-act="restart">Restart ${k("R")}</button>`}<button type="button" class="ks-btn2" data-act="quit">${counts(M) ? "Quit (counts as a loss)" : "Quit the match"} ${k("M")}</button></div>
    <div class="mo-roster">${[0, 1].map((t) => `<div><b><em style="background:#${m.teams[t].kit[0]}"></em>${esc(m.teams[t].name)}</b>${m.players.filter((p) => p.team === t).sort((x, y) => x.number - y.number)
      .map((p) => `<span><i>${p.number}</i>${esc(p.name)}</span>`).join("")}</div>`).join("")}</div>
    <div class="mo-tabs"><button type="button" class="ks-btn2" data-act="options">Options ${k("O")}</button><button type="button" class="ks-btn2" data-act="controls">Controls ${k("K")}</button></div>${who}</div>`;
  else {
    const res = M.result, w = f.w, ev = res ? res.events : [];
    const verdict = w === -1 ? "Draw" : `${esc(m.teams[w].name)} win${res?.overtime ? " with a golden goal" : ""}`;
    const goals = (t) => ev.filter((e) => e.team === t).map((e) => `<div>${Math.floor(e.clock / 60) + 1}' ${esc(e.scorer_name)}${e.own ? " (OG)" : ""}</div>`).join("");
    ov.innerHTML = `<div class="mo-card end" style="--c0:#${m.teams[0].kit[0]};--c1:#${m.teams[1].kit[0]}"><div class="mo-k">Full time</div>
      <div class="mo-final"><span class="mo-crest"></span><span class="mo-name r">${esc(m.teams[0].name)}</span><span class="mo-big">${f.sc[0]} – ${f.sc[1]}</span><span class="mo-name">${esc(m.teams[1].name)}</span><span class="mo-crest"></span></div>
      <div class="mo-verdict">${verdict}</div>
      <div class="mo-goals"><div class="r">${goals(0)}</div><div>${goals(1)}</div></div>
      <div class="mo-btns">${res ? `<button type="button" class="ks-go" data-act="report">Match report ${k("Enter")}</button>${M.p.rematch ? `<button type="button" class="ks-btn2" data-act="restart">Rematch ${k("R")}</button>` : ""}` : '<span class="mo-msg">Final whistle…</span>'}</div></div>`;
    ov.querySelectorAll(".mo-crest").forEach((el, t) => el.append(Draw.logoCanvas(m.teams[t].logo, 56)));
  }
  for (const b of ov.querySelectorAll("[data-act]")) { b.addEventListener("mousedown", (e) => e.preventDefault()); b.onclick = () => act(M, b.dataset.act); }
}
export function prepareMeta(M, m, sound = true) {
  M.meta = m;
  m.kits = m.teams.map((t) => [Draw.rgb(t.kit[0]), Draw.rgb(t.kit[1])]);
  const P = m.pitch;
  m.look = pickLook(gfx()); dressPitch(m);                 // this match's field tone, mowing and ball (web/game/looks.js)
  m.goalCols = m.kits.map((k) => Draw.goalColour(k, P.cPitch));
  m.byUid = {}; m.players.forEach((pl, i) => { pl.i = i; pl.last = pl.name.split(" ")[1] || ""; m.byUid[pl.uid] = pl; });
  if (sound) Sound.crowdOn();
}
