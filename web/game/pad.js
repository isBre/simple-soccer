// The Game (web/game.js has the overview): Xbox (or any "standard" mapping) controller through the Gamepad API.
// Polled every animation frame while a controller is connected. In the menus it moves one highlight, the focus, by what is where on the
// screen (web/game/focus.js), the same way on every page; what a page does with a key (G.keyHandler) is reached with the other buttons.
// In a match the left stick is analog (the server normalises the direction, web/backend/session.py).
//   menus:  D-pad / left stick = the highlight (held: repeat; on a picker, [data-pad], ← → or ↑ ↓ change it), A = use it, B = close the open
//           list or card, else Esc, LB / RB = what ← → do on the keyboard (the page's tabs, size, page), Start = the page's Enter (kick
//           off, play), Y = R (random), X = S (swap), LT / RT and the right stick flicked ↑ ↓ = Shift + arrows (the controller's own chip
//           on the quick match, web/game/seats.js). Pages with G.padOwn (The Climb's shared choices) get the arrows and Enter themselves.
//   match:  left stick / D-pad = move, A / X / RT = kick (held), right stick flicked = a call for the teammates (↓ on ball, ↑ free,
//           → running, ← cover; the same again: drop it), LB / RB = switch player, Start = pause, View = speed (paused: quit),
//           right stick click = sound;
//           on the pause / full-time / error card: D-pad / stick and A as in the menus, B = back or resume, Y = restart / rematch.
// While a controller is in use (body.pad-on, until the mouse or a key is) the highlight is always drawn (web/game.css) and the top bar
// says what the buttons do (hints(); a page adds its own with G.padHints).
// Every connected controller is read. The keys it fires carry its index (e.padIndex), so a page can tell the devices apart
// (web/game/seats.js, local multiplayer); in a multiplayer match each controller moves only its own person (match.js p.devices,
// M.pads["pad:<index>"]), and a controller of the match that disconnects pauses it. A phone works the same way (web/game/phone.js).
import { G } from "./core.js";
import { activate, closeTop, ensureFocus, focused, layer, moveFocus } from "./focus.js";
import { act, devName, humanOf, overlayKind, sendAll, sendCall, sendInput } from "./match.js";

const B = { A: 0, B: 1, X: 2, Y: 3, LB: 4, RB: 5, LT: 6, RT: 7, VIEW: 8, START: 9, LS: 10, RS: 11, UP: 12, DOWN: 13, LEFT: 14, RIGHT: 15 };
const DEAD = 0.3, MENU_DEAD = 0.5, REPEAT_FIRST = 380, REPEAT_EVERY = 110, STEPS = 32, SPEEDS = 8, FULL = 0.9;   // FULL: the stick counts as fully pushed from here
const FLICK = 0.7, FLICK_BACK = 0.35;     // the right stick makes a call past FLICK, and the next one after coming back under FLICK_BACK
const P = { raf: 0, prev: {}, dir: {}, dirNext: {}, kickLock: {}, flick: {}, cur: null, focusAt: 0, hintAt: 0 };   // per controller index; cur: the one being read
export const padConnected = () => [...(navigator.getGamepads?.() || [])].some((g) => g && g.connected);

const pressed = (g, i) => { const b = g.buttons[i]; return !!b && (b.pressed || b.value > 0.5); };
function fire(key, code, down, extra = {}) {
  const e = { key, code, repeat: false, shiftKey: false, metaKey: false, ctrlKey: false, altKey: false, pad: true, padIndex: P.cur, defaultPrevented: false,
    preventDefault() { this.defaultPrevented = true; }, ...extra };
  if (document.body.dataset.area !== "game" || !G.keyHandler) return e;
  const tag = document.activeElement?.tagName;
  if ((tag === "INPUT" || tag === "TEXTAREA") && key !== "Escape") return e;
  G.keyHandler(e, down);
  return e;
}
const tap = (key, code, extra) => { const e = fire(key, code, true, extra); fire(key, code, false, extra); return e; };

// ---------- what the buttons do in the menus ----------
const own = () => G.padOwn && layer() === "page";
const picker = (axis) => { const a = focused(); return layer() === "page" && !!a?.dataset.pad && (!axis || a.dataset.pad.includes(axis)); };
function pressA() {
  if (own() || picker()) { if (tap("Enter", "Enter").defaultPrevented) return; }
  if (!activate()) ensureFocus(performance.now());
}
function startPage() {   // Start: what Enter does on the page with nothing focused (kick off, play, start); else as A
  const a = focused();
  if (layer() !== "page") { activate(); return; }
  a?.blur();
  if (tap("Enter", "Enter").defaultPrevented) return;
  if (a?.isConnected) a.focus({ preventScroll: true });
  if (document.body.dataset.area === "game") activate();
}
function pressB() {
  if (closeTop()) return;
  if (["INPUT", "TEXTAREA"].includes(focused()?.tagName)) focused().blur();      // the highlight on a field is not typing: B still goes back
  tap("Escape", "Escape");
}
function shoulder(d) {   // LB / RB: the page's own (Tab: the quick match's sides), else its ← →, else the next section
  if (layer() !== "page") return;
  if (["INPUT", "TEXTAREA"].includes(focused()?.tagName)) focused().blur();
  if (!G.padOwn) {
    if (tap("Tab", "Tab", { shiftKey: d < 0 }).defaultPrevented) return;
    const k = d < 0 ? "ArrowLeft" : "ArrowRight";
    if (tap(k, k).defaultPrevented) return;
  }
  const tabs = [...document.querySelectorAll("#view .ds-tabs [role=tab]")], at = tabs.findIndex((b) => b.classList.contains("on"));
  if (at >= 0) tabs[(at + d + tabs.length) % tabs.length].click();
}

// ---------- the controller in use: the highlight is drawn, the top bar says what the buttons do ----------
const padOn = () => document.body.classList.contains("pad-on");
function inUse(on) {
  if (padOn() === on) return;
  document.body.classList.toggle("pad-on", on);
  if (on) hints();
}
for (const ev of ["mousedown", "keydown", "touchstart"]) document.addEventListener(ev, (e) => { if (e.isTrusted) inUse(false); }, { capture: true, passive: true });
document.addEventListener("mousemove", (e) => { if (e.isTrusted && (e.movementX || e.movementY)) inUse(false); }, { passive: true });
let said = "";
function hints() {
  const box = document.getElementById("pad-hints");
  if (!box) return;
  const top = layer(), h = top === "page" ? G.padHints || {} : {}, go = top === "page" && [...document.querySelectorAll("#view .ks-go:not([disabled])")].find((b) => b.offsetParent);
  const lr = h.lr || (document.querySelector("#view .ds-tabs [role=tab], #view .gp-tabs [role=tab]") ? "section" : "");
  const rows = [["A", h.a || "select"], ["B", top === "page" ? "back" : "close"], lr && top === "page" && ["LB RB", lr], ...(h.more || []), go && ["☰", go.textContent.trim()]].filter(Boolean);
  const key = JSON.stringify(rows);
  if (key === said) return;
  said = key;
  box.replaceChildren(...rows.map(([k, t]) => { const s = document.createElement("span"); s.append(...k.split(" ").map((x) => { const b = document.createElement("kbd"); b.className = "b-" + x; b.textContent = x; return b; }), " " + t); return s; }));
}

// ---------- per frame ----------
const ARROW = { L: ["ArrowLeft", -1, 0], R: ["ArrowRight", 1, 0], U: ["ArrowUp", 0, -1], D: ["ArrowDown", 0, 1] };
function menuDir(g) {
  if (pressed(g, B.LEFT)) return "L"; if (pressed(g, B.RIGHT)) return "R"; if (pressed(g, B.UP)) return "U"; if (pressed(g, B.DOWN)) return "D";
  const x = g.axes[0] || 0, y = g.axes[1] || 0;
  if (Math.hypot(x, y) < MENU_DEAD) return "";
  return Math.abs(x) > Math.abs(y) ? (x < 0 ? "L" : "R") : (y < 0 ? "U" : "D");
}
function arrow(d, repeat) {
  const [key, dx, dy] = ARROW[d];
  if (own() || picker(dx ? "x" : "y")) {
    const e = fire(key, key, true, { repeat });
    fire(key, key, false);
    if (e.defaultPrevented) return;
  }
  if (!own()) moveFocus(dx, dy);
}
// the D-pad or the left stick, held: again and again. Returns the direction pressed or repeated now
function steer(g, now) {
  const d = menuDir(g), i = g.index, was = P.dir[i] || "";
  if (d !== was) { P.dir[i] = d; P.dirNext[i] = now + REPEAT_FIRST; return d; }
  if (!d || now < P.dirNext[i]) return "";
  P.dirNext[i] = now + REPEAT_EVERY;
  return d;
}
function keepFocus(now) {   // a few times a second: the highlight is somewhere, also after the page was drawn again
  if (!padOn() || own() || now < P.focusAt) return;
  P.focusAt = now + 80;
  ensureFocus(now);
}
function menus(g, now, edge) {
  const i = g.index, was = P.dir[i] || "", d = steer(g, now);
  const shown = padOn() && !!focused();                // nothing highlighted yet: the first press only shows where it is
  if (d || g.buttons.some((_, k) => edge(k))) inUse(true);
  keepFocus(now);
  if (padOn() && now >= P.hintAt) { P.hintAt = now + 250; hints(); }
  if (d && (shown || own())) arrow(d, d === was);
  if (edge(B.A)) pressA();
  if (edge(B.START)) startPage();
  if (edge(B.B)) pressB();
  if (edge(B.RB)) shoulder(1);
  if (edge(B.LB)) shoulder(-1);
  if (layer() !== "page") return;                      // a list or a card is open: the page under it stays as it is
  if (edge(B.Y)) tap("r", "KeyR");
  if (edge(B.X)) tap("s", "KeyS");
  // this controller's own seat (the quick match's chips, web/game/seats.js): LT / RT = Shift + ← →, the right stick flicked ↑ ↓ = Shift + ↑ ↓
  if (edge(B.LT)) tap("ArrowLeft", "ArrowLeft", { shiftKey: true });
  if (edge(B.RT)) tap("ArrowRight", "ArrowRight", { shiftKey: true });
  const ry = g.axes[3] || 0;
  if (Math.abs(ry) < FLICK_BACK) P.flick[i] = false;
  else if (Math.abs(ry) > FLICK && !P.flick[i]) { P.flick[i] = true; tap(ry < 0 ? "ArrowUp" : "ArrowDown", ry < 0 ? "ArrowUp" : "ArrowDown", { shiftKey: true }); }
}
function inMatch(M, g, now, edge) {
  const f = M.frames[M.frames.length - 1], card = overlayKind(M, f);
  // movement: D-pad (8 ways, full speed) or the left stick (analog: STEPS directions and SPEEDS speeds, so the page sends only
  // real changes; pushed half way past the dead zone = half speed, as a net with a stick can, soccer/ai/nets/heads.py)
  let x = (pressed(g, B.RIGHT) ? 1 : 0) - (pressed(g, B.LEFT) ? 1 : 0), y = (pressed(g, B.DOWN) ? 1 : 0) - (pressed(g, B.UP) ? 1 : 0);
  if (!x && !y) {
    const ax = g.axes[0] || 0, ay = g.axes[1] || 0, r = Math.hypot(ax, ay);
    if (r >= DEAD) {
      const a = Math.round(Math.atan2(ay, ax) / (2 * Math.PI / STEPS)) * (2 * Math.PI / STEPS);
      const sp = Math.max(1, Math.round(Math.min(1, (r - DEAD) / (FULL - DEAD)) * SPEEDS)) / SPEEDS;
      x = Math.round(Math.cos(a) * sp * 1000) / 1000; y = Math.round(Math.sin(a) * sp * 1000) / 1000;
    }
  }
  const kickHeld = pressed(g, B.A) || pressed(g, B.X) || pressed(g, B.RT), i = g.index;
  if (card) P.kickLock[i] = true; else if (!kickHeld) P.kickLock[i] = false;   // the A that closed a card does not kick
  const kick = !card && !P.kickLock[i] && kickHeld;
  const stick = card ? null : (x || y ? [x, y] : null), was = M.pads["pad:" + i] || {};
  if (String(stick) !== String(was.stick) || kick !== !!was.kick) { M.pads["pad:" + i] = { stick, kick }; sendInput(M, humanOf(M, "pad:" + i)); }
  if (card) {
    const d = steer(g, now);
    if (d || g.buttons.some((_, k) => edge(k))) inUse(true);
    keepFocus(now);
    if (layer() !== "card") return;                    // its buttons are drawn with the next frame
    if (d) moveFocus(ARROW[d][1], ARROW[d][2]);
    if (edge(B.A)) pressA();
    else if (edge(B.B)) { if (card.startsWith("pause:")) act(M, "back"); else tap("Escape", "Escape"); }
    else if (edge(B.START)) tap("Escape", "Escape");
    else if (edge(B.Y)) tap("r", "KeyR");
    else if (edge(B.VIEW) && card === "pause") tap("m", "KeyM");
    return;
  }
  P.dir[i] = menuDir(g); P.dirNext[i] = Infinity;      // a stick held while a card opens does not move its highlight
  if (focused()?.closest(".mo")) focused().blur();
  if (edge(B.START)) tap("Escape", "Escape");
  const rx = g.axes[2] || 0, ry = g.axes[3] || 0, rm = Math.hypot(rx, ry);   // the right stick flicked: a call (one per flick)
  if (rm < FLICK_BACK) P.flick[i] = false;
  else if (rm > FLICK && !P.flick[i]) {
    P.flick[i] = true;
    sendCall(M, humanOf(M, "pad:" + i), Math.abs(rx) > Math.abs(ry) ? (rx > 0 ? "run" : "cover") : (ry > 0 ? "ball" : "open"));
  }
  if (edge(B.LB) || edge(B.RB)) tap("q", "KeyQ");
  if (edge(B.VIEW)) tap("t", "KeyT");
  if (edge(B.RS)) tap("n", "KeyN");
}
function poll(now) {
  P.raf = 0;
  if (padStep(now)) P.raf = requestAnimationFrame(poll);
}
// one frame of the controller (exported as Game.padStep for tests); false when no controller is connected
export function padStep(now = performance.now()) {
  const pads = [...(navigator.getGamepads?.() || [])].filter((g) => g && g.connected);
  if (!pads.length) return false;
  for (const g of pads) {
    const was = P.prev[g.index] || [], cur = g.buttons.map((_, i) => pressed(g, i));
    P.prev[g.index] = cur;
    if (document.body.dataset.area !== "game") continue;
    const edge = (i) => cur[i] && !was[i];
    P.cur = g.index;
    if (G.match && !G.match.stopped && G.keyHandler) inMatch(G.match, g, now, edge);
    else menus(g, now, edge);
    P.cur = null;
  }
  return true;
}
function start() { if (!P.raf) P.raf = requestAnimationFrame(poll); }
window.addEventListener("gamepadconnected", (e) => {
  start();
  if (G.match) G.match.toast = { text: devName("pad:" + e.gamepad.index) + " connected", at: performance.now() };
});
window.addEventListener("gamepaddisconnected", (e) => {
  const M = G.match, i = e.gamepad.index;
  delete P.prev[i];
  if (!M) return;
  delete M.pads["pad:" + i];
  sendAll(M);
  const mine = M.p.devices && M.p.devices.includes("pad:" + i);
  if (mine) {                                         // a person of this match lost their controller: pause until it is back
    const f = M.frames[M.frames.length - 1];
    if (!M.paused && !overlayKind(M, f)) act(M, "pause");
    M.toast = { text: devName("pad:" + i) + " disconnected: reconnect it and resume", at: performance.now() };
  } else if (!padConnected()) M.toast = { text: "Controller disconnected", at: performance.now() };
});
if (padConnected()) start();
