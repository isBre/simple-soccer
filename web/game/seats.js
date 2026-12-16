// The Game (web/game.js has the overview): who plays which side, on the quick-match screen itself (web/game/quick.js). Every device
// (the keyboard, each connected controller, each phone joined with the QR code: web/game/phone.js) is a chip that sits on the home side, in the middle (watching) or on the away side, and
// says what it controls there:
//   Whole team   switch with Q / LB / RB (only for someone alone on a side)
//   Any player   one player for the whole match, the most advanced spot still free
//   #N name      that player of the line-up, for the whole match
// A side with two or more people plays one player each, never the same one (soccer/core/match.py check_humans). Each device moves its
// own chip: the keyboard with Shift + ← → (side) and Shift + ↑ ↓ (what it controls), a controller with LT / RT and the right stick
// flicked ↑ ↓ (web/game/pad.js fires them as Shift + arrows with its index), a phone with its ‹ › and ↑ ↓; the mouse with the
// chip's buttons. Up to 10 people (5v5, every seat a person). The places of the keyboard and the controllers are remembered in this
// browser (prefs.devices); a phone starts on the home side when there is room, else the away side, else watching. Nobody on a side: the AI plays it; nobody at all: watch the match.
import { esc, prefs, savePrefs } from "./core.js";
import { devName, humanColor } from "./match.js";
import { isPhone, phoneDevs } from "./phone.js";

export const HOME = 0, MID = 1, AWAY = 2;
export const padDevs = () => [...(navigator.getGamepads?.() || [])].filter((g) => g && g.connected).map((g) => "pad:" + g.index);
export const DEV_ICON = {
  kb: '<rect x="2" y="6" width="20" height="12" rx="2.5"/><path d="M6 10h.01M10 10h.01M14 10h.01M18 10h.01M6.5 14h11"/>',
  phone: '<rect x="6.5" y="2.5" width="11" height="19" rx="2.5"/><path d="M11 18h2"/>',
  pad: '<path d="M7 5h10a4.5 4.5 0 0 1 4.4 3.6l.9 5.2A2.6 2.6 0 0 1 18 16l-2-2H8l-2 2a2.6 2.6 0 0 1-4.3-2.2l.9-5.2A4.5 4.5 0 0 1 7 5z"/><path d="M7 9v3M5.5 10.5h3M16 9.5h.01M18 11.5h.01"/>',
};
export const devIcon = (d, px = 20) => `<svg width="${px}" height="${px}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${DEV_ICON[d === "kb" ? "kb" : isPhone(d) ? "phone" : "pad"]}</svg>`;

// names(t): the line-up names of side t at the current size; size(): players per side; control: the default of a device seen for
// the first time ("single" | "team" | "none")
export function seatsModel({ names, size, control = "single" }) {
  const st = {};                                       // device -> {col: HOME | MID | AWAY, pick: "team" | "auto" | slot}
  let devs = [];
  const side = (d) => (!st[d] ? -1 : st[d].col === HOME ? 0 : st[d].col === AWAY ? 1 : -1);
  const on = (t) => devs.filter((d) => side(d) === t);
  const playing = () => devs.filter((d) => side(d) >= 0);
  function refresh() {                                 // the devices now connected; a new one starts where it was last time
    devs = ["kb", ...padDevs(), ...phoneDevs()];
    for (const d of devs) if (!st[d] && !isPhone(d)) {
      const saved = prefs.devices?.[d];
      st[d] = saved && [HOME, MID, AWAY].includes(saved.col) ? { col: saved.col, pick: saved.pick }
        : { col: d === "kb" && control !== "none" ? HOME : MID, pick: control === "team" ? "team" : "auto" };
    }
    for (const d of devs) if (!st[d] && isPhone(d)) {   // after the others, so a phone takes a free seat
      const col = control === "none" ? MID : on(0).length < size() ? HOME : on(1).length < size() ? AWAY : MID;
      st[d] = { col, pick: "auto" };
    }
    fix();
  }
  function options(d) {                                // what device d can control on its side
    const t = side(d); if (t < 0) return [];
    const others = on(t).filter((x) => x !== d);
    const taken = new Set(others.map((x) => st[x].pick).filter((p) => typeof p === "number"));
    return [...(others.length ? [] : ["team"]), "auto", ...names(t).map((_, k) => k).filter((k) => !taken.has(k))];
  }
  function fix() {                                     // keep the rules: nobody controls a whole shared side, no slot twice, room for size
    const n = size();
    for (const t of [0, 1]) {
      const seen = new Set(), mine = on(t);
      mine.slice(n).forEach((d) => { st[d].col = MID; });
      for (const d of mine.slice(0, n)) {
        const p = st[d].pick;
        if (p === "team" && mine.length > 1) st[d].pick = "auto";
        else if (typeof p === "number" && (seen.has(p) || p >= n)) st[d].pick = "auto";
        if (typeof st[d].pick === "number") seen.add(st[d].pick);
      }
    }
  }
  function save() { prefs.devices = { ...(prefs.devices || {}), ...Object.fromEntries(devs.filter((d) => !isPhone(d)).map((d) => [d, st[d]])) }; savePrefs(); }
  // moves d one column; false when the side is full (a side has room for `size` people)
  function move(d, dir) {
    if (!st[d]) return false;
    const c = Math.max(HOME, Math.min(AWAY, st[d].col + dir));
    if (c === st[d].col) return false;
    if (c !== MID && on(c === HOME ? 0 : 1).length >= size()) return false;
    st[d].col = c;
    if (c !== MID && on(c === HOME ? 0 : 1).length > 1 && st[d].pick === "team") st[d].pick = "auto";
    fix(); save();
    return true;
  }
  function cycle(d, dir) {
    if (!st[d]) return false;
    const opts = options(d); if (!opts.length) return false;
    const k = opts.indexOf(st[d].pick);
    st[d].pick = opts[((k < 0 ? 0 : k + dir) + opts.length) % opts.length];
    save();
    return true;
  }
  const pickText = (d) => {
    const p = st[d].pick, t = side(d);
    if (t < 0) return "Watching";
    if (p === "team") return "Whole team";
    if (p === "auto") return "Any player";
    return `#${p + 1} ${names(t)[p] || ""}`;
  };
  // the setup's "humans" and the device of each, in the same order
  function humans() {
    fix();
    const pl = playing();
    return { devices: pl, humans: pl.map((d) => {
      const p = st[d].pick;
      return { team: side(d), control: p === "team" ? "team" : "single", player: typeof p === "number" ? String(p) : "" };
    }) };
  }
  const color = (d) => { const k = playing().indexOf(d); return k >= 0 ? humanColor(k) : "var(--g-muted)"; };
  const label = (d) => { const k = playing().indexOf(d); return k >= 0 ? "P" + (k + 1) : "–"; };
  // a device's chip: its icon, P-number, ‹ › to change side and what it controls
  const chip = (d, flash) => {
    const c = st[d].col;
    return `<div class="ks-chip${d === flash ? " no" : ""}${c === MID ? " idle" : ""}" data-dev="${d}" style="--hc:${color(d)}" title="${esc(devName(d))}">
      <span class="ks-chip-ic">${devIcon(d)}</span><b>${label(d)}</b>
      <button type="button" class="ks-chip-a" data-d="${d}" data-m="-1" aria-label="${esc(devName(d))}: move left"${c === HOME ? " disabled" : ""}>‹</button>
      <button type="button" class="ks-chip-what" data-d="${d}"${c === MID ? " disabled" : ""} title="What ${esc(devName(d))} controls (${d === "kb" ? "Shift + ↑ ↓" : isPhone(d) ? "the phone's ↑ ↓" : "right stick ↑ ↓"})">${esc(pickText(d))}</button>
      <button type="button" class="ks-chip-a" data-d="${d}" data-m="1" aria-label="${esc(devName(d))}: move right"${c === AWAY ? " disabled" : ""}>›</button></div>`;
  };
  return { st, devs: () => devs, refresh, fix, move, cycle, humans, playing, on, side, pickText, chip, color, label };
}
