// The Game (web/game.js has the overview): the quick match team select.
import { $, CHEV, CONTROLS, G, btn, eloText, esc, go, leagueTeams, loadT, mount, playsText, prefs, savePrefs } from "./core.js";
import { match, play } from "./match.js";
import { devOfEvent } from "./match.js";
import { seatsModel } from "./seats.js";
import { onPhones, qrCard, tellAll } from "./phone.js";
import { menu } from "./menu.js";
import { showReport } from "./report.js";
import { teams } from "./teams.js";

// ---------- team select: the quick match screen (kit split). Each half is one side: its league, its team (crest, Elo, how it plays);
// under it who plays where (web/game/seats.js: a chip per keyboard and controller, on a side or watching, and what it controls);
// the bar underneath holds the match settings. Keys: Tab / click picks the side, Left / Right its team, Up / Down its league,
// Shift + arrows the keyboard's chip (a controller: LT / RT, right stick), R random teams, Enter kick off, Esc back to the menu.
// A controller: ← → its team while a side is highlighted, ↑ its league, A the next step (home, away, Kick off), LB / RB the side, Start kick off.
// Every choice is remembered in this browser (prefs).
export const SIZES = [1, 2, 3, 4, 5], MINUTES = [1, 2, 3, 5];
export function seg(name, items, sel, onPick, hint = "") {
  const el = document.createElement("div");
  el.className = "ks-seg";
  el.innerHTML = `<span class="ks-seg-l">${esc(name)}</span><span class="ks-seg-b" role="radiogroup" aria-label="${esc(name)}">${items.map((x, i) =>
    `<button type="button" role="radio" data-i="${i}"${hint ? ` title="${esc(hint)}"` : ""}>${esc(x)}</button>`).join("")}</span>`;
  const set = (i) => { sel = i; for (const b of el.querySelectorAll("button")) { const on = Number(b.dataset.i) === i; b.classList.toggle("on", on); b.setAttribute("aria-checked", on); } };
  for (const b of el.querySelectorAll("button")) {
    b.addEventListener("mousedown", (e) => e.preventDefault());        // a click does not keep the focus: Enter still kicks off
    b.addEventListener("click", () => { set(Number(b.dataset.i)); onPick(sel); });
  }
  set(sel);
  const disable = (idx) => { for (const b of el.querySelectorAll("button")) b.disabled = idx.has(Number(b.dataset.i)); };
  return { el, set, get: () => sel, disable };
}
export const prefIdx = (k, d, n) => (Number.isInteger(prefs[k]) && prefs[k] >= 0 && prefs[k] < n ? prefs[k] : d);
export const DOWN = '<svg width="10" height="6" viewBox="0 0 10 6" aria-hidden="true"><polyline points="1,1 5,5 9,1" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
export const closeLists = () => { for (const m of document.querySelectorAll(".ks-lg-menu")) m.hidden = true; for (const b of document.querySelectorAll(".ks-lg-btn")) b.setAttribute("aria-expanded", "false"); };
document.addEventListener("click", closeLists);
// a league (or any short list) as a pill with its name; a click opens the whole list. items: [{label, count}]. With the keyboard: Enter or
// ↓ opens it, ↑ ↓ move, Enter picks, Esc closes (the page's own keys stay quiet meanwhile)
export function listPick(items, sel, onPick, title = "League") {
  const el = document.createElement("div");
  el.className = "ks-league";
  el.innerHTML = `<button type="button" class="ks-lg-btn" aria-haspopup="listbox" aria-expanded="false" aria-label="${esc(title)}" title="${esc(title)}"><span></span>${DOWN}</button>
    <div class="ks-lg-menu" role="listbox" aria-label="${esc(title)}" hidden>${items.map((x, k) => `<button type="button" role="option" data-lg="${k}" tabindex="-1"><span>${esc(x.label)}</span><small>${x.count ?? ""}</small></button>`).join("")}</div>`;
  const b = $(".ks-lg-btn", el), m = $(".ks-lg-menu", el), opts = [...m.querySelectorAll("[data-lg]")];
  const set = (k) => {
    sel = k; $("span", b).textContent = items[k].label;
    for (const o of opts) { const on = Number(o.dataset.lg) === k; o.classList.toggle("on", on); o.setAttribute("aria-selected", on); }
  };
  // the focus goes into the open list also after a click (Safari leaves it where it was), so the arrow keys work there
  const open = () => { closeLists(); m.hidden = false; b.setAttribute("aria-expanded", "true"); opts[sel]?.scrollIntoView({ block: "nearest" }); opts[sel]?.focus({ preventScroll: true }); };
  const choose = (k) => { closeLists(); set(k); onPick(sel); };
  b.addEventListener("mousedown", (e) => e.preventDefault());
  b.addEventListener("click", (e) => { e.stopPropagation(); if (m.hidden) open(); else closeLists(); });
  for (const o of opts) {
    o.addEventListener("mousedown", (e) => e.preventDefault());
    o.addEventListener("click", (e) => { e.stopPropagation(); choose(Number(o.dataset.lg)); if (e.detail === 0 && b.isConnected) b.focus(); else document.activeElement?.blur(); });   // after a mouse click Enter is the page's again
  }
  el.addEventListener("keydown", (e) => {
    const at = opts.indexOf(document.activeElement), d = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (m.hidden) { if (d === 1) { e.preventDefault(); e.stopPropagation(); open(); } else if (e.key === "Enter" || e.key === " ") e.stopPropagation(); return; }
    e.stopPropagation();
    if (d) { e.preventDefault(); opts[(at + d + opts.length) % opts.length].focus(); }
    else if (e.key === "Escape" || e.key === "Tab") { closeLists(); b.focus(); }
  });
  el.addEventListener("focusout", (e) => { if (!m.hidden && e.relatedTarget && !el.contains(e.relatedTarget)) closeLists(); });
  set(sel);
  return { el, set, get: () => sel };
}
// the same list as a compact filter: items [[key, label]], `key` the one picked; onPick(key)
export function dropdown(items, key, onPick, title) {
  const at = (k) => Math.max(0, items.findIndex((x) => x[0] === k));
  const l = listPick(items.map((x) => ({ label: x[1] })), at(key), (k) => onPick(items[k][0]), title);
  l.el.classList.add("dd");
  return { el: l.el, set: (k) => l.set(at(k)), get: () => items[l.get()][0] };
}
// the crest carousel: the team in the middle, its neighbours in the list smaller and fainter (click one: onStep(offset))
export function drawReel(box, list, team, d, onStep, big = 200, small = 88) {
  const k = Math.max(0, list.indexOf(team)), n = list.length, reach = Math.floor((n - 1) / 2);
  box.replaceChildren(...[[-1, small, 0.45], [0, big, 1], [1, small, 0.45]].map(([off, px, op]) => {
    const slot = document.createElement("span");
    slot.className = "ks-slot" + (off ? "" : " mid");
    slot.style.width = slot.style.height = px + "px";
    const ok = off === 0 || (n > 1 && (off < 0 ? -off <= reach : off <= n - 1 - reach));
    if (ok) {
      const t = off ? list[(k + off + n) % n] : team;
      slot.append(Draw.logoCanvas(t.logo, px));
      slot.style.opacity = op;
      if (off) { slot.title = t.name; slot.addEventListener("click", (e) => { e.stopPropagation(); onStep(off); }); }
    }
    return slot;
  }));
  if (d) { box.classList.remove("slide-l", "slide-r"); void box.offsetWidth; box.classList.add(d > 0 ? "slide-l" : "slide-r"); }
}
// how you play a match: control and recording (not when watching). Remembered in prefs. (No role picker: you play balanced.)
export function playControls(onSync = () => {}) {
  const ctl = seg("Control", ["One player", "Whole team", "Watch"], prefIdx("control", 0, 3), (i) => { prefs.control = i; savePrefs(); sync(); });
  const rec = recToggle();
  const control = () => CONTROLS[ctl.get()];
  function sync() { rec.hidden = control() === "none"; onSync(control()); }
  return { els: [ctl.el, rec], control, sync, human: () => ({ control: control(), record: control() !== "none" && !!prefs.record }) };
}
// an on / off toggle: get() says whether it is on, set(v) stores it (web/game/options.js uses it for every switch)
export function toggleBtn(label, title, get, set) {
  const b = document.createElement("button");
  b.type = "button"; b.className = "ks-rec"; b.title = title;
  const paint = () => { b.classList.toggle("on", get()); b.setAttribute("aria-pressed", String(get())); b.innerHTML = `<i></i>${label} ${get() ? "on" : "off"}`; };
  b.addEventListener("mousedown", (e) => e.preventDefault());
  b.onclick = () => { set(!get()); paint(); };
  paint();
  return b;
}
// an on / off toggle remembered in prefs[key] (`dflt` while unset)
function prefToggle(key, label, title, dflt) {
  return toggleBtn(label, title, () => (prefs[key] === undefined ? dflt : !!prefs[key]), (v) => { prefs[key] = v; savePrefs(); });
}
// record my play for the dataset (imitation learning)
export const recToggle = () => prefToggle("record", "Record", "Save my play to the dataset (imitation learning)", true);
// the players' calls drawn on the pitch (web/game/render.js drawCalls); C or the pause card switch them in a match too
export const callsToggle = () => prefToggle("calls", "Calls", "Show the players' calls on the pitch for a moment when they make them (C in a match)", true);
export const youPill = '<span class="you-pill">You</span>';
export function teamSelect() {
  const C = G.cat, P = C.pitches, L = C.leagues;
  const byLeague = L.map((l) => leagueTeams(l.id));
  const save = loadT();
  const first = (i) => { const id = prefs.sides?.[i]; const t = id && G.byId[id]; return t ? t : (byLeague[0][i] || C.teams[i]); };
  const st = { side: 0, team: [first(0), first(1)] };
  let pitchIdx = Math.max(0, P.findIndex((p) => p.id === (prefs.pitch || "arena")));
  Nav.name("Quick match");
  const v = mount(`<div class="ks">
    <div class="ks-top"><nav class="ks-links"><a href="#/game">‹ Menu</a><a id="ks-teams" href="#/game/teams">Teams and players</a></nav>
      <div class="ks-keys" id="ks-keys"></div></div>
    <div class="ks-split">${[0, 1].map((i) => `<section class="ks-side" data-side="${i}" data-pad="xy" tabindex="0" aria-label="${i ? "Away" : "Home"} team">
        <div class="ks-mark" aria-hidden="true"></div><div class="ks-role"><span class="ks-who"></span><span>${i ? "Away" : "Home"}</span></div>
        <div class="ks-league"><button type="button" class="ks-lg-btn" aria-haspopup="listbox" aria-expanded="false" title="League (↑ ↓)"><span></span><svg width="10" height="6" viewBox="0 0 10 6" aria-hidden="true"><polyline points="1,1 5,5 9,1" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
          <div class="ks-lg-menu" role="listbox" aria-label="League" hidden>${L.map((l, k) => `<button type="button" role="option" data-lg="${k}"><span>${esc(l.name)}</span><small>${l.count}</small></button>`).join("")}</div></div>
        <div class="ks-pick"><button type="button" class="ks-chev" data-d="-1" aria-label="Previous team" tabindex="-1">${CHEV(-1)}</button><span class="ks-reel"></span><button type="button" class="ks-chev" data-d="1" aria-label="Next team" tabindex="-1">${CHEV(1)}</button></div>
        <div class="ks-name"></div><div class="ks-elo"></div><p class="ks-plays"></p></section>`).join('<div class="ks-vs"><div class="ks-vs-badge" aria-hidden="true"></div><button type="button" class="ks-swap" title="Swap the teams (S)" aria-label="Swap the teams">⇄</button></div>')}</div>
    <div class="ks-seats" id="ks-seats" aria-label="Who plays where"><div class="ks-lane" data-col="0"></div><div class="ks-lane mid" data-col="1"></div><div class="ks-lane" data-col="2"></div></div>
    <div class="ks-bar" id="ks-bar"><div class="ks-opts"></div><button type="button" class="ks-go" id="ks-go">Kick off</button></div></div>`);
  const sides = [...v.querySelectorAll(".ks-side")];
  const leagueOf = (t) => Math.max(0, L.findIndex((l) => l.id === t.league));
  const reel = (i, d) => drawReel($(".ks-reel", sides[i]), byLeague[leagueOf(st.team[i])], st.team[i], d, (off) => step(i, off));
  function paint(i, d = 0) {
    const t = st.team[i], el = sides[i];
    el.style.setProperty("--kc", "#" + t.colors[0]);
    reel(i, d);
    $(".ks-mark", el).replaceChildren(Draw.logoCanvas(t.logo, 620));
    $(".ks-split", v).style.setProperty("--c" + i, "#" + t.colors[0]);
    $(".ks-name", el).textContent = t.name;
    $(".ks-elo", el).textContent = eloText(t, SIZES[size?.get?.() ?? 4]);
    $(".ks-plays", el).textContent = playsText(t);
    $(".ks-lg-btn span", el).textContent = L[leagueOf(t)].name;
    for (const b of el.querySelectorAll("[data-lg]")) { const on = Number(b.dataset.lg) === leagueOf(t); b.classList.toggle("on", on); b.setAttribute("aria-selected", on); }
    if (i === st.side) $("#ks-teams", v).href = "#/game/teams/" + encodeURIComponent(t.id);
    prefs.sides = st.team.map((x) => x.id); savePrefs();
  }
  function focusSide(i) {
    st.side = i;
    sides.forEach((el, k) => el.classList.toggle("on", k === i));
    $("#ks-teams", v).href = "#/game/teams/" + encodeURIComponent(st.team[i].id);
  }
  function step(i, d) {
    const list = byLeague[leagueOf(st.team[i])], k = list.indexOf(st.team[i]);
    st.team[i] = list[(k + d + list.length) % list.length]; paint(i, d); seatsPaint();
  }
  function league(i, k) {
    k = (k + L.length) % L.length;
    if (k === leagueOf(st.team[i]) || !byLeague[k].length) return;
    st.team[i] = byLeague[k][0]; paint(i); seatsPaint();
  }
  function swap() { st.team.reverse(); paint(0); paint(1); seatsPaint(); }
  function randomize() {
    const all = C.teams; if (all.length < 2) return;
    const a = Math.floor(Math.random() * all.length); let b = Math.floor(Math.random() * (all.length - 1)); if (b >= a) b += 1;
    st.team = [all[a], all[b]]; paint(0); paint(1); seatsPaint();
  }
  sides.forEach((el, i) => {
    el.addEventListener("mousedown", () => focusSide(i));
    el.addEventListener("focus", () => focusSide(i));
    for (const b of el.querySelectorAll(".ks-chev")) b.addEventListener("click", () => step(i, Number(b.dataset.d)));
    // the league: its name; a click opens the list of every league (more can be added in data/), Up / Down cycles through them
    const lgBtn = $(".ks-lg-btn", el), menu = $(".ks-lg-menu", el);
    lgBtn.addEventListener("mousedown", (e) => e.preventDefault());
    lgBtn.addEventListener("click", (e) => { e.stopPropagation(); const open = menu.hidden; closeMenus(); if (open) { menu.hidden = false; lgBtn.setAttribute("aria-expanded", "true"); } });
    for (const b of menu.querySelectorAll("[data-lg]")) {
      b.addEventListener("mousedown", (e) => e.preventDefault());
      b.addEventListener("click", (e) => { e.stopPropagation(); closeMenus(); league(i, Number(b.dataset.lg)); });
    }
  });
  function closeMenus() {
    for (const m of v.querySelectorAll(".ks-lg-menu")) m.hidden = true;
    for (const b of v.querySelectorAll(".ks-lg-btn")) b.setAttribute("aria-expanded", "false");
  }
  v.addEventListener("click", closeMenus);
  // the bar: pitch, players, minutes, calls, recording
  const opts = $(".ks-opts", v);
  const size = seg("Players", SIZES.map((n) => `${n}v${n}`), prefIdx("size", Math.max(1, Math.min(5, P[pitchIdx].recommended)) - 1, 5), (i) => {
    prefs.size = i; savePrefs();
    sides.forEach((el, k) => { $(".ks-elo", el).textContent = eloText(st.team[k], SIZES[i]); });   // each team's Elo at this size
    seats.fix(); seatsPaint();
  });
  const mins = seg("Minutes", MINUTES.map(String), prefIdx("minutes", 2, MINUTES.length), (i) => { prefs.minutes = i; savePrefs(); });
  const rec = recToggle();
  // the pitch: a list in the bar (its size and goal in each row); picking one also picks the size it is made for
  const pitchDims = (p) => `${Math.round(p.half_w * 2)} × ${Math.round(p.half_h * 2)} · goal ${Math.round(p.goal_half * 2)}`;
  const pitch = listPick(P.map((p) => ({ label: p.name, count: pitchDims(p) })), pitchIdx, (i) => {
    pitchIdx = i; prefs.pitch = P[i].id; savePrefs();
    const n = Math.max(1, Math.min(5, P[i].recommended)) - 1; size.set(n); prefs.size = n; savePrefs(); pitchInfo();
  }, "Pitch");
  const pitchBox = document.createElement("div"); pitchBox.className = "ks-seg ks-pitch";
  pitchBox.innerHTML = '<span class="ks-seg-l">Pitch</span>'; pitchBox.append(pitch.el);
  const pitchInfo = () => { $(".ks-lg-btn", pitch.el).title = pitchDims(P[pitchIdx]); };
  pitchInfo();
  opts.append(pitchBox, size.el, mins.el, callsToggle(), rec);
  // who plays where: a chip per device in the lane under each side (or in the middle: watching)
  const lineupNames = (t) => (st.team[t].lineup_for?.[String(SIZES[size.get()])] || []).map((id) => G.playerById[id]?.name || id);
  const seats = seatsModel({ names: lineupNames, size: () => SIZES[size.get()], control: ["single", "team", "none"][prefIdx("control", 0, 3)] });
  let flash = null;
  function seatsPaint() {
    if (!seatBox.isConnected) return;
    seats.fix();
    for (const lane of v.querySelectorAll(".ks-lane")) {
      const col = Number(lane.dataset.col), here = seats.devs().filter((d) => seats.st[d].col === col);
      lane.innerHTML = (col === 1 ? '<span class="ks-lane-l">Watching</span>' : "") + here.map((d) => seats.chip(d, flash)).join("")
        + (col !== 1 && !here.length ? `<span class="ks-lane-ai">AI plays ${col ? "away" : "home"}</span>` : "")
        + (col === 1 ? qr.html() : "");
    }
    sync(); tellAll();
  }
  function seatMove(d, dir) {
    if (seats.move(d, dir)) { Sound.ui("move"); seatsPaint(); return; }
    flash = d; seatsPaint(); setTimeout(() => { if (flash === d) { flash = null; seatsPaint(); } }, 350);
  }
  function seatCycle(d, dir) { if (seats.cycle(d, dir)) { Sound.ui("move"); seatsPaint(); } }
  const seatBox = $("#ks-seats", v);
  seatBox.addEventListener("mousedown", (e) => { if (e.target.closest("button")) e.preventDefault(); });
  seatBox.addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.classList.contains("ks-phone")) { qr.toggle(); return; }
    if (b.classList.contains("ks-chip-a")) seatMove(b.dataset.d, Number(b.dataset.m));
    else if (b.classList.contains("ks-chip-what")) seatCycle(b.dataset.d, 1);
  });
  // a phone as a controller: the QR code of this tab's room in the middle lane (web/game/phone.js); click it for a bigger one
  const qr = qrCard(() => seatsPaint());
  const offPhones = onPhones(() => { if (!seatBox.isConnected) { offPhones(); return; } seats.refresh(); seatsPaint(); });
  G.quickSeats = { seats, alive: () => seatBox.isConnected };
  const onPads = () => { if (!seatBox.isConnected) { window.removeEventListener("gamepadconnected", onPads); window.removeEventListener("gamepaddisconnected", onPads); return; } seats.refresh(); seatsPaint(); };
  window.addEventListener("gamepadconnected", onPads); window.addEventListener("gamepaddisconnected", onPads);
  function sync() {
    sides.forEach((el, k) => {                                        // who plays which side: the P-numbers of its chips, else the AI
      const who = $(".ks-who", el), mine = seats.on(k);
      who.innerHTML = mine.length ? mine.map((d) => `<span style="color:${seats.color(d)}">${seats.label(d)}</span>`).join(" ") : "AI";
      who.classList.toggle("you", mine.length > 0);
    });
    const pl = seats.playing(), pads = seats.devs().length > 1;
    rec.hidden = !pl.length;
    $("#ks-go", v).textContent = pl.length ? "Kick off" : "Watch";
    $("#ks-keys", v).innerHTML = [["Tab", "side"], ["← →", "team"], ["↑ ↓", "league"], ["Shift ← →", "your side"], ["Shift ↑ ↓", "whole team / one player"]]
      .concat(pads ? [["LT RT", "a controller's side"]] : [], [["S", "swap"], ["R", "random"], ["Enter", "kick off"], ["Esc", "menu"]])
      .concat(pl.some((d) => seats.st[d].pick === "team") ? [["Q", "switch player in the match"]] : [])
      .map(([k, d]) => `<span><kbd>${k}</kbd> ${d}</span>`).join("");
  }
  function start() {
    // a team of 5v5-only nets cannot play smaller sizes: the match is played at the largest size both teams can play
    const both = SIZES.filter((n) => st.team[0].sizes.includes(n) && st.team[1].sizes.includes(n));
    if (both.length && !both.includes(SIZES[size.get()])) size.set(SIZES.indexOf(both[both.length - 1]));
    // who plays: one person = every device moves them; two or more: each device its own person (local multiplayer)
    const { humans, devices } = seats.humans();
    const setup = { home: st.team[0].id, away: st.team[1].id, pitch: P[pitchIdx].id, size: SIZES[size.get()], duration: MINUTES[mins.get()] * 60,
      seed: Math.floor(Math.random() * 2147483647), allow_draw: true, control: humans.length ? humans[0].control : "none",
      record: humans.length === 1 && !!prefs.record };
    if (humans.length) setup.humans = humans;
    play({ setup, devices: humans.length > 1 ? devices : null, rematch: true, done: (res) => showReport(res, "#/game/quick"), quit: () => go("#/game/quick") });
  }
  $("#ks-go", v).onclick = start;
  $(".ks-swap", v).addEventListener("mousedown", (e) => e.preventDefault());
  $(".ks-swap", v).onclick = swap;
  seats.refresh();
  paint(0); paint(1); seatsPaint(); focusSide(0); sides[0].focus({ preventScroll: true });
  // a controller's arrows come here only from a highlighted side (data-pad, web/game/pad.js); true: done
  function padKey(e) {
    const at = sides.indexOf(document.activeElement);
    if (e.key === "Tab") { e.preventDefault(); const k = e.shiftKey ? 0 : 1; sides[k].focus(); focusSide(k); return true; }
    if (at >= 0 && at !== st.side) focusSide(at);                       // (no focus event while the window itself is not focused)
    if (at < 0) return e.key === "ArrowLeft" || e.key === "ArrowRight";
    if (e.key === "ArrowUp") { e.preventDefault(); $(".ks-lg-btn", sides[at]).focus(); }
    else if (e.key === "Enter") { e.preventDefault(); (at ? $("#ks-go", v) : sides[1]).focus(); }
    else if (e.key !== "ArrowDown") return false;
    return true;
  }
  G.padHints = { lr: "side", more: [["←→", "team"], ["LT RT", "your side"], ["X", "swap"], ["Y", "random"]] };
  G.keyHandler = (e, down) => {
    if (!down) return;
    if (e.padIndex != null && (!e.shiftKey || e.key === "Tab") && padKey(e)) return;
    const tag = document.activeElement?.tagName, inBar = document.activeElement?.closest?.(".ks-bar, .ks-links");   // the bar keeps its own keys
    if (e.shiftKey && e.key.startsWith("Arrow")) {                      // the device's own chip (controllers: LT / RT, right stick)
      e.preventDefault();
      const d = devOfEvent(e);
      if (!seats.st[d]) seats.refresh();
      if (e.repeat || !seats.st[d]) return;
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") seatMove(d, e.key === "ArrowLeft" ? -1 : 1); else seatCycle(d, e.key === "ArrowUp" ? -1 : 1);
    } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") { if (inBar) return; e.preventDefault(); step(st.side, e.key === "ArrowLeft" ? -1 : 1); }
    else if (e.key === "ArrowUp" || e.key === "ArrowDown") { if (inBar) return; e.preventDefault(); closeMenus(); league(st.side, leagueOf(st.team[st.side]) + (e.key === "ArrowUp" ? -1 : 1)); }
    else if (e.repeat) return;
    else if (e.key === "Tab" && !inBar && document.activeElement?.classList.contains("ks-side")) {
      const k = st.side + (e.shiftKey ? -1 : 1);
      if (k === 0 || k === 1) { e.preventDefault(); sides[k].focus(); }
    } else if (e.key === "r" || e.key === "R") randomize();
    else if (e.key === "s" || e.key === "S") swap();
    else if (e.key === "Escape") { if (v.querySelector(".ks-lg-menu:not([hidden])")) closeMenus(); else go("#/game"); }
    else if (e.key === "Enter" && !(tag === "BUTTON" && inBar) && tag !== "A") { e.preventDefault(); start(); }
  };
}
