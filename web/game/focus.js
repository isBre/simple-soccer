// The Game (web/game.js has the overview): moving the highlight (the focus) without a mouse, by what is where on the screen. Used by the
// controller on every page (web/game/pad.js) and by the main menu's arrow keys (web/game/menu.js).
//   data-pad="x" | "y" | "xy"   a picker: the controller's arrows of that direction go to the page (a team to change), not to the highlight
//   data-pad-first              where the highlight starts on a new page (else the page's main button, .ks-go, else its first control)
import { G } from "./core.js";

const FOCUSABLE = "a[href], button:not([disabled]), select:not([disabled]), summary, input:not([disabled]):not([type=hidden]), [tabindex]";
const F = { mark: null, page: null, card: "", rect: null, under: null, auto: false, until: 0 };   // rect: where the highlight last was (under: below the open card); auto: it was placed, not moved

const openList = () => document.querySelector(".ks-lg-menu:not([hidden])");
const card = () => [...document.querySelectorAll(".mo:not([hidden]), .g-overlay")].pop();
// what the highlight may move in: an open list, else the card over the page (match card, overlay), else the page
export const layer = () => (openList() ? "list" : card() ? "card" : "page");
const scope = () => openList() || card() || document.getElementById("view") || document.body;
const visible = (el) => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(el).visibility !== "hidden"; };
export function targets() {
  const box = scope(), list = box.matches(".ks-lg-menu");        // a list's rows are not in the Tab order; outside a list that means "not a stop"
  return [...box.querySelectorAll(FOCUSABLE)].filter((el) => (list || el.tabIndex >= 0) && !el.closest('[aria-hidden="true"], [inert]') && visible(el));
}
export const focused = () => { const a = document.activeElement; return a && a !== document.body && a.isConnected ? a : null; };
export function focusEl(el) { F.self = true; el.focus({ preventScroll: true }); F.self = false; el.scrollIntoView?.({ block: "nearest", inline: "nearest" }); mark(); }
// the highlighted control carries .pad-at (drawn by web/game.css while a controller is in use): :focus is not drawn while the window
// itself is not focused, and a controller still works then
export function mark() {
  const a = focused();
  if (F.mark === a) return;
  F.mark?.classList.remove("pad-at"); a?.classList.add("pad-at"); F.mark = a;
}
document.addEventListener("focusin", () => { if (!F.self) F.auto = false; mark(); });   // the page or a click moved it: that place stays
// the place of the highlight, so it can come back there when the page is drawn again
// (in page coordinates: a page drawn again may be scrolled elsewhere)
const place = (el) => { const r = el.getBoundingClientRect(); return { left: r.left + scrollX, right: r.right + scrollX, top: r.top + scrollY, bottom: r.bottom + scrollY }; };
export function remember() { const a = focused(); if (a && scope().contains(a)) { F.rect = place(a); F.auto = false; } }

const scroller = (el) => { for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) if (/auto|scroll/.test(getComputedStyle(p).overflowY)) return p; return null; };
// scrolled out of its own box: only its neighbours in the same box lead there
function clipped(q, box, from) {
  if (!box || box.contains(from)) return false;
  const b = box.getBoundingClientRect();
  return q.bottom <= b.top + 2 || q.top >= b.bottom - 2;
}
// to the nearest control in that direction, measured between edges (a wide button over narrow ones lines up with all of them)
export function moveFocus(dx, dy) {
  const all = targets(), cur = focused();
  if (!all.length) return false;
  if (!cur || !all.includes(cur)) { const t = first(all); focusEl(t); remember(); return true; }
  const host = dy > 0 && cur.parentElement.closest("[data-pad]");
  if (host && all.includes(host)) { focusEl(host); remember(); return true; }        // down from a picker's own button: the picker
  const r = cur.getBoundingClientRect();
  const span = (q) => (dx ? [q.left, q.right, q.top, q.bottom] : [q.top, q.bottom, q.left, q.right]);   // along, then across
  const [a0, a1, c0, c1] = span(r), d = dx || dy;
  let best = null, score = Infinity;
  for (const el of all) {
    if (el === cur || cur.contains(el) || el.contains(cur)) continue;
    const q = el.getBoundingClientRect(), [b0, b1, e0, e1] = span(q);
    if (((b0 + b1) / 2 - (a0 + a1) / 2) * d <= 1) continue;
    const gap = d > 0 ? b0 - a1 : a0 - b1, off = Math.max(0, e0 - c1, c0 - e1);
    if (gap < -Math.min(a1 - a0, b1 - b0) / 2) continue;              // beside it, not in that direction
    if (dx && off > Math.max(24, gap)) continue;                       // left / right stay in the row
    const s = Math.max(0, gap) + 3 * off + 0.3 * Math.abs((e0 + e1) / 2 - (c0 + c1) / 2);
    if (s < score && !clipped(q, scroller(el), cur)) { score = s; best = el; }
  }
  if (!best) return false;
  focusEl(best); remember();
  return true;
}
function first(all) {
  const on = all.find((el) => el.matches(".ks-lg-menu .on"));         // an open list: the one chosen now
  return on || all.find((el) => el.matches("[data-pad-first]")) || all.find((el) => el.matches(".ks-go"))
    || all.find((el) => !el.closest(".ks-links, .ds-top, [role=tablist]")) || all[0];
}
function nearest(all) {
  const gap = (a0, a1, b0, b1) => Math.max(0, b0 - a1, a0 - b1), r = F.rect;
  let best = null, score = Infinity;
  for (const el of all) {
    const q = place(el);
    const s = Math.hypot(gap(r.left, r.right, q.left, q.right), gap(r.top, r.bottom, q.top, q.bottom))
      + 0.2 * Math.hypot((q.left + q.right - r.left - r.right) / 2, (q.top + q.bottom - r.top - r.bottom) / 2);
    if (s < score) { score = s; best = el; }
  }
  return best;
}
// the highlight is never lost: a page drawn again gets it back where it was, a new page or card at its first control. Pages load
// in pieces, so for a moment after it was placed a better place still wins, until the person moves it
export function ensureFocus(now) {
  if (G.pageOld?.isConnected) return;                                   // the next page is still loading
  G.pageOld = null;
  const name = layer() + (G.match?.ovKind || ""), fresh = F.page !== G.pageNo || F.card !== name;
  if (fresh) {
    const back = F.page === G.pageNo && name === "page" && F.under;   // a list or a card closed: back to what was under it
    if (F.page === G.pageNo && F.card === "page") F.under = F.rect;
    F.page = G.pageNo; F.card = name; F.rect = back || null; F.auto = false;
    if (name === "page") F.under = null;
  }
  mark();
  const a = focused(), all = targets(), ok = a && all.includes(a);
  if (ok && !F.auto) { F.rect = place(a); return; }
  if (!all.length || (ok && now > F.until)) return;
  if (!ok) F.until = now + 1500;
  const t = F.rect ? nearest(all) : first(all);
  if (t !== a) focusEl(t);
  F.auto = true;
}
// what A does on the highlighted control
export function activate() {
  const a = focused();
  if (!a || !targets().includes(a)) return false;
  remember(); a.click();
  return true;
}
// B: closes what is open over the page; false when nothing is
export function closeTop() {
  const list = openList();
  if (list) {
    const b = list.parentElement.querySelector(".ks-lg-btn");
    b.click(); focusEl(b); remember();                                   // its own button: closed, and the highlight back on it
    return true;
  }
  const o = card();
  if (o?.matches(".g-overlay")) {
    o.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", code: "Escape", cancelable: true }));   // the card's own Esc
    const bs = o.isConnected ? [...o.querySelectorAll("button:not([disabled])")] : [];
    if (bs.length === 1) bs[0].click();                                // a message: its only button
    return true;
  }
  const help = document.querySelector("#view details.ds-help[open]");
  if (help) { help.open = false; return true; }
  return false;
}
