// The Game (web/game.js has the overview): phones as controllers. A phone on the same network opens /controller?room=<code>
// (web/controller.html, the QR on the quick match shows it); the server relays its touches to this page (web/phones.py, /ws/pad and
// /ws/pad-host) and this page treats the phone like a gamepad (web/game/pad.js):
//   kick-off screen: ‹ › / ↑ ↓ = Shift + arrows with the phone as device (its own chip, web/game/seats.js), Kick off = Enter;
//   a page of choices (The Climb, the match report): it sets G.padPage = { seat(dev) -> {label, color, what, go} }; the phone shows the
//   four arrows and one button with the text `go` (mode "pick"), which arrive as the same Shift + arrows and Enter;
//   match: the stick and kick set M.pads["phone:<id>"] (match.js sendInput), the call buttons send calls, switch = Q, pause = Esc.
// Up to 10 phones per room. Every half second each phone is told who it is (P-label, colour, side, what it controls) and whether a
// match is on, so it can show the right buttons. A phone of the match that disconnects pauses it, as a controller does.
import { G, esc } from "./core.js";
import { qrSvg } from "./qr.js";
import { act, devName, humanColor, humanOf, overlayKind, sendAll, sendCall, sendInput } from "./match.js";

const PH = { ws: null, room: "", ids: [], no: {}, lan: null, listeners: new Set(), told: {}, timer: 0, retry: 0 };
export const phoneDevs = () => PH.ids.map((id) => "phone:" + id);
export const isPhone = (dev) => typeof dev === "string" && dev.startsWith("phone:");
export function onPhones(fn) { PH.listeners.add(fn); return () => PH.listeners.delete(fn); }
const notify = () => { for (const fn of [...PH.listeners]) { try { fn(); } catch (e) { console.error(e); } } };

function roomCode() {                                // one room per browser tab, kept across reloads of that tab
  let r = "";
  try { r = sessionStorage.getItem("phoneRoom") || ""; } catch (e) {}
  if (!/^[a-z0-9]{6}$/.test(r)) {
    const a = "abcdefghjkmnpqrstuvwxyz23456789";
    r = Array.from(crypto.getRandomValues(new Uint8Array(6)), (b) => a[b % a.length]).join("");
    try { sessionStorage.setItem("phoneRoom", r); } catch (e) {}
  }
  return r;
}
// the address a phone opens: this machine's address on the network (the page itself may be on localhost)
export async function phoneUrl() {
  PH.room = PH.room || roomCode();
  if (!PH.lan) {
    try { PH.lan = await fetch("/api/game/lan").then((r) => (r.ok ? r.json() : null)); } catch (e) { PH.lan = null; }
  }
  const local = /^(localhost|127\.|\[::1\])/.test(location.hostname);
  const host = PH.lan && PH.lan.ip && local ? PH.lan.ip + ":" + (location.port || PH.lan.port || 80) : location.host;
  return `${location.protocol}//${host}/controller?room=${PH.room}`;
}

// the QR code of this tab's room as a card for a page (its buttons carry .ks-phone): html() is empty until the address is known,
// toggle() makes it bigger / smaller; repaint is called when it changes
export function qrCard(repaint) {
  let qr = null, big = false;
  connectPhones();
  phoneUrl().then((url) => { qr = { url, svg: qrSvg(url, 220) }; repaint(); }).catch(() => {});
  return { toggle: () => { big = !big; repaint(); },
    html: () => (qr ? `<button type="button" class="ks-phone${big ? " big" : ""}" title="Scan with a phone on the same Wi-Fi to play with it (click: ${big ? "smaller" : "bigger"})">
      ${qr.svg}<span><b>Play from your phone</b><small>${esc(qr.url.replace(/^https?:\/\//, ""))}</small></span></button>` : "") };
}

export function connectPhones() {
  if (PH.ws && PH.ws.readyState <= 1) return;
  PH.room = PH.room || roomCode();
  G.phoneNo = PH.no;                                 // phone id -> its number (Phone 1, Phone 2 ...), for devName (match.js)
  const ws = PH.ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws/pad-host?room=" + PH.room);
  ws.onopen = () => { PH.retry = 0; };
  ws.onmessage = (e) => { let d; try { d = JSON.parse(e.data); } catch (err) { return; } if (d && d.from != null) handle(String(d.from), d); };
  ws.onclose = () => {
    if (PH.ws !== ws) return;
    PH.ws = null;
    if (PH.ids.length) { for (const id of [...PH.ids]) leave(id); notify(); }
    PH.retry = Math.min(10000, (PH.retry || 1000) * 2);
    setTimeout(connectPhones, PH.retry);
  };
  if (!PH.timer) PH.timer = setInterval(tellAll, 500);
}
const send = (obj) => { try { if (PH.ws && PH.ws.readyState === 1) PH.ws.send(JSON.stringify(obj)); } catch (e) {} };

function fire(dev, key, code, extra = {}) {          // a key of this phone, as pad.js fires a controller's (e.dev says whose)
  if (document.body.dataset.area !== "game" || !G.keyHandler) return;
  const e = { key, code, repeat: false, shiftKey: false, metaKey: false, ctrlKey: false, altKey: false, pad: true, dev, defaultPrevented: false,
    preventDefault() { this.defaultPrevented = true; }, ...extra };
  G.keyHandler(e, true); G.keyHandler(e, false);
}
const live = () => (G.match && !G.match.stopped ? G.match : null);

function handle(id, d) {
  const dev = "phone:" + id, M = live();
  if (d.k === "join") {
    if (!PH.ids.includes(id)) {
      PH.ids.push(id);
      let n = 1; const used = new Set(Object.values(PH.no)); while (used.has(n)) n++;
      PH.no[id] = n;
    }
    delete PH.told[id];
    if (M) M.toast = { text: devName(dev) + " connected", at: performance.now() };
    notify(); tell(id);
  } else if (d.k === "leave") { leave(id); notify(); }
  else if (d.k === "in") {
    if (!M) return;
    const card = overlayKind(M, M.frames[M.frames.length - 1]);
    const s = !card && Array.isArray(d.s) && d.s.length === 2 && d.s.every(Number.isFinite) ? [d.s[0], d.s[1]] : null;
    const was = M.pads[dev] || {}, kick = !card && !!d.kick;
    if (String(s) !== String(was.stick) || kick !== !!was.kick) { M.pads[dev] = { stick: s, kick }; sendInput(M, humanOf(M, dev)); }
  } else if (d.k === "btn") button(dev, String(d.b || ""), M);
}
function button(dev, b, M) {
  if (M) {
    const card = overlayKind(M, M.frames[M.frames.length - 1]);
    if (b === "pause") { if (card === "pause") act(M, "pause"); else fire(dev, "Escape", "Escape"); }
    else if (b === "start") fire(dev, "Enter", "Enter");
    else if (card) return;
    else if (["ball", "open", "run", "cover"].includes(b)) sendCall(M, humanOf(M, dev), b);
    else if (b === "switch") fire(dev, "q", "KeyQ");
    return;
  }
  const arrows = { left: "ArrowLeft", right: "ArrowRight", up: "ArrowUp", down: "ArrowDown" };
  if (arrows[b]) fire(dev, arrows[b], arrows[b], { shiftKey: true });
  else if (b === "start") { document.activeElement?.blur?.(); fire(dev, "Enter", "Enter"); }
}
function leave(id) {
  const dev = "phone:" + id, M = live();
  PH.ids = PH.ids.filter((x) => x !== id);
  delete PH.no[id]; delete PH.told[id];
  if (!M) return;
  delete M.pads[dev];
  sendAll(M);
  if (M.p.devices && M.p.devices.includes(dev)) {    // a person of this match lost their phone: pause until it is back
    if (!M.paused && !overlayKind(M, M.frames[M.frames.length - 1])) act(M, "pause");
    M.toast = { text: devName(dev) + " disconnected: reconnect it and resume", at: performance.now() };
  }
}

// what each phone should show: in a match its person, else what the page of choices says (G.padPage) or its chip on the quick match
// (G.quickSeats, web/game/quick.js); web/game.js clears both when the page changes
function stateOf(id) {
  const dev = "phone:" + id, M = live(), name = devName(dev);
  if (M) {
    const h = humanOf(M, dev), n = M.p.devices ? M.p.devices.length : (M.meta?.humans || []).length;
    const playing = h >= 0 && n > 0;
    if (M.result && overlayKind(M, M.frames[M.frames.length - 1]) === "end")          // after the final whistle: one button, as on a page of choices
      return { k: "seat", name, label: playing ? "P" + (h + 1) : "–", color: playing ? humanColor(h) : "#8a94a6", side: "", what: "Full time", go: "Match report", mode: "pick" };
    return { k: "seat", name, label: playing ? "P" + (h + 1) : "–", color: playing ? humanColor(h) : "#8a94a6",
      side: playing ? (M.meta?.humans?.[h]?.team ? "away" : "home") : "watching", what: playing ? "" : "Watching", mode: M.paused ? "paused" : "match" };
  }
  if (G.padPage) return { k: "seat", name, label: "–", color: "#8a94a6", side: "", what: "", go: "Choose", mode: "pick", ...G.padPage.seat(dev) };
  const Q = G.quickSeats;
  if (Q && Q.alive() && Q.seats.st[dev]) {
    const s = Q.seats, side = s.side(dev);
    return { k: "seat", name, label: s.label(dev), color: side >= 0 ? s.color(dev) : "#8a94a6", side: side < 0 ? "watching" : side ? "away" : "home",
      what: side < 0 ? "" : s.pickText(dev), mode: "lobby" };
  }
  return { k: "seat", name, label: "–", color: "#8a94a6", side: "watching", what: "Open Quick match or The Climb on the big screen", mode: "idle" };
}
function tell(id) {
  const st = stateOf(id), key = JSON.stringify(st);
  if (PH.told[id] === key) return;
  PH.told[id] = key;
  send({ to: id, ...st });
}
export function tellAll() { for (const id of PH.ids) tell(id); }
export function buzz(ms = 60, dev = null) {             // a short vibration on the phones (all, or one device)
  if (dev && !isPhone(dev)) return;
  send({ to: dev ? dev.slice(6) : "*", k: "buzz", ms });
}
