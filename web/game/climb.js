// The Game (web/game.js has the overview): The Climb, a run of 2 to 5 friends who are one club against stronger and stronger teams until
// they have lost three times (the rules: soccer/game/climb.py; the server keeps the run, the friends and the past runs in
// local/data.db: GET / POST /api/game/climb). #/game/climb: the open run, or a new one; /friends: everybody's totals; /runs: the past
// runs; /run/<id>: one of them; /friend[/<id>]: a friend's name and face.
// A run goes round by round through its phases: choose (the opponent), match (who plays with what, then the kickoff), reward, over.
// Everybody chooses together: on these pages every keyboard, controller and phone moves the same highlight ([data-pick]) and confirms; on the
// match page each device picks its own friend instead. Phones show what the page says in G.padPage (web/game/phone.js).
import { PALETTE, randomCrest, randomLook } from "./builder.js";
import { stickerCard } from "./card.js";
import { $, G, api, dash, esc, fillArt, go, mount, overlay, prefs, savePrefs, wireTabs } from "./core.js";
import { devName, devOfEvent, humanColor, play } from "./match.js";
import { connectPhones, onPhones, phoneDevs, qrCard, tellAll } from "./phone.js";
import { playerCard } from "./players.js";
import { seg } from "./quick.js";
import { showReport } from "./report.js";
import { newCareer, poster, randomFace, ratingPill, stat } from "./season.js";
import { devIcon, padDevs } from "./seats.js";
import { withTemp } from "./tournament.js";

const CLUB = "climb_club", MIN = 2, MAX = 5, MINUTES = [1, 2, 3, 5], URL = "/api/game/climb";
const TABS = ["The run", "Friends", "Past runs"], ROUTES = ["", "/friends", "/runs"];
const KIND = { safe: "Safe", risky: "Risky", boss: "Boss", scouted: "Scouted" };
const PERKS = { head_start: ["Head start", "The next match starts 1–0 for you", '<path d="M5 21V4M5 5h13l-3 4 3 4H5"/>'],
  scout: ["Scout", "One more, easier opponent at the next choice", '<circle cx="10.5" cy="10.5" r="6.5"/><path d="M15.5 15.5 21 21"/>'],
  life: ["Extra life", "One life back", '<path d="M12 20.5S3.5 15.4 3.5 9.3A4.6 4.6 0 0 1 12 6.8a4.6 4.6 0 0 1 8.5 2.5c0 6.1-8.5 11.2-8.5 11.2z"/>'] };
const svg = (d, px = 26, cls = "") => `<svg class="${cls}" width="${px}" height="${px}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const hearts = (n, all) => `<span class="cl-lives" role="img" aria-label="${n} of ${all} lives left" title="Lives: every loss costs one">${Array.from({ length: all }, (_, i) => svg(PERKS.life[2], 20, i < n ? "on" : "")).join("")}</span>`;
const n1 = (n, what) => `${n} ${what}${n === 1 ? "" : what === "loss" ? "es" : "s"}`;
const eloOf = (o) => (o.about ? `about ${Math.round(o.elo / 10) * 10}` : o.elo);
const club = () => G.byId[CLUB] || { colors: ["ffd54a", "1d1d1f"], kit: "solid" };
const faceSpec = (f, t = club()) => Draw.faceSpec("friend:" + f.id, { c1: t.colors[0], c2: t.colors[1], pattern: t.kit }, f.face || {});
const face = (f, px, t) => Draw.faceTagSpec(faceSpec(f, t), px, "pl-face");
const mateElo = (p) => p?.ratings?.["5"]?.elo ?? p?.elo ?? null;

// ---------- the server ----------
async function send(body) {
  if (G.busy) return null;
  G.busy = true;
  try { return await api(URL, body); }
  catch (e) {
    const o = overlay(`<div>That did not work:<br><span style="font-size:18px">${esc(e.message)}</span></div><button class="g-btn primary">Close</button>`);
    $(".g-btn", o).onclick = () => { o.remove(); climbPage(); }; $(".g-btn", o).focus();
    return null;
  } finally { G.busy = false; }
}
// a match that is over has to reach the server: asked again until it does, or they give up (""). The page that comes next: a run that is
// over shows how it ended
async function store(body) {
  for (;;) {
    try { const { run: c } = await api(URL, body); return c.phase === "over" ? "#/game/climb/run/" + encodeURIComponent(c.id) : "#/game/climb"; }
    catch (e) { if (!confirm(`The result could not be saved (${e.message}). Try again?`)) return ""; }
  }
}

// ---------- the page ----------
export async function climbPage(section = "", id = "") {
  const at = location.hash;
  let d;
  try { d = await api(URL + (section === "run" ? "?run=" + encodeURIComponent(id) : "")); }
  catch (e) { if (location.hash === at) mount(dash("The Climb", `<div class="ds-empty">${esc(e.message)}</div>`)); return; }
  if (location.hash === at) render(d, section);
}
function render(d, section) {
  withTemp(d.view);
  const c = d.run, tab = section === "friends" ? 1 : section === "runs" || section === "run" ? 2 : 0, running = tab === 0 && c;
  Music.play(running && (c.phase === "choose" || c.phase === "match") ? "hype" : "menu");
  const right = tab === 2 && section === "run" ? "" : running ? `${c.head_start ? '<span class="gp-pill cl-on">Head start ready</span>' : ""}${c.scout ? '<span class="gp-pill cl-on">Scout ready</span>' : ""}
      <span class="gp-pill">${n1(c.points, "point")}</span>${hearts(c.lives, d.view.lives)}${c.phase === "over" ? "" : '<button type="button" class="ks-btn2" id="cl-end">End the run</button>'}` : "";
  const v = mount(dash("The Climb", "", { cls: "cl", tabs: TABS, tab, right,
    keys: running && c.phase !== "over" ? [["← →", c.phase === "match" ? "your friend" : "choose"], ["Enter", c.phase === "match" ? "kick off" : "confirm"], ["Esc", "menu (saved)"]] : [["Esc", "menu"]] }));
  wireTabs(v, (i) => go("#/game/climb" + ROUTES[i]));
  const body = $(".ds-body", v);
  G.keyHandler = (e, down) => { if (down && !e.repeat && e.key === "Escape") go("#/game"); };
  if (tab === 1) friendsTab(v, body, d);
  else if (section === "run") overStage(v, body, d);
  else if (tab === 2) runsTab(v, body, d);
  else if (!c) newRun(v, body, d);
  else {
    $("#cl-end", v)?.addEventListener("click", async () => { if (confirm("End this run now? It stays in your past runs.")) next(await send({ action: "abandon", id: c.id })); });
    ({ choose: chooseStage, match: matchStage, reward: rewardStage, over: overStage })[c.phase](v, body, d);
  }
  fillArt(body);
}
const next = (d) => { if (d && location.hash.startsWith("#/game/climb")) render(d, ""); };

// ---------- what every phase of a run shows: the 20 rounds, the club ----------
function ladder(c, vw) {
  const last = new Map(c.log.map((m) => [m.round, m]));
  return `<ol class="cl-ladder" aria-label="The rounds">${vw.levels.map((lv, i) => {
    const r = i + 1, m = last.get(r), boss = r % vw.boss_every === 0, now = r === c.round && c.phase !== "over";
    const tip = m ? `Round ${r}: ${m.name} (${eloOf(m)}), ${m.quit ? "left" : `${m.gf}–${m.ga}`}` : `Round ${r}${boss ? ", a boss" : ""}: about ${Math.round(lv / 10) * 10} Elo`;
    return `<li class="${[boss && "boss", now && "cur", m && !now && (m.won ? "won" : "lost")].filter(Boolean).join(" ")}" title="${esc(tip)}"${now ? ' aria-current="step"' : ""}><span>${r}</span>${m && G.byId[m.opp] ? Draw.logoTag(m.opp, 26) : `<i>${boss ? svg('<path d="M4 8l4 4 4-7 4 7 4-4-2 11H6z"/>', 18) : ""}</i>`}</li>`;
  }).join("")}</ol>`;
}
function clubPanel(c, vw) {
  const rows = new Map(vw.table.map((r) => [r.id, r]));
  return `<section class="gp-card cl-club"><h2>${Draw.logoTag(CLUB, 26)} ${esc(c.club.name)}</h2><div class="ds-grow ds-scroll">
    ${c.friends.map((f, i) => { const r = rows.get(f.id) || {}; return `<div class="ds-row">${face(f, 34)}<span class="t"><b style="color:${humanColor(i)}">${esc(f.name)}</b><br><small>${n1(r.goals || 0, "goal")}, ${n1(r.assists || 0, "assist")}</small></span>${r.avg ? ratingPill(r.avg) : ""}</div>`; }).join("")}
    ${vw.mates.map((id) => { const p = G.playerById[id]; return `<div class="ds-row">${p ? Draw.faceTag(id, 34, "pl-face") : ""}<span class="t">${esc(p?.name || id)}<br><small>AI teammate</small></span><small>${mateElo(p) ?? "–"} Elo</small></div>`; }).join("")}</div></section>`;
}
const frame = (c, vw, title, stage) => `${ladder(c, vw)}<div class="cl-main"><section class="cl-stage"><h2 class="cl-title">${title}</h2>${stage}</section>${clubPanel(c, vw)}</div>`;

// one highlight for everybody: the arrows of any device (a phone's and a controller's chip keys carry Shift) move it to the nearest
// [data-pick] in that direction, Enter / A / a phone's button takes it; a mouse simply clicks
function shared(c, body, take, { back = null, what = "Choose together", go: goText = "Choose" } = {}) {
  connectPhones();                                                  // after a reload the phones find this page again
  if (c.phase !== "over") seatsOf(c);
  const items = [...body.querySelectorAll("[data-pick]")];
  let at = 0;
  const mark = (i) => { at = i; items.forEach((el, k) => el.classList.toggle("at", k === at)); items[at]?.focus({ preventScroll: true }); };
  items.forEach((el, i) => { el.addEventListener("focus", () => { if (at !== i) mark(i); }); el.addEventListener("click", (e) => { e.preventDefault(); mark(i); take(el.dataset.pick); }); });
  mark(0);
  const mid = (el) => { const r = el.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
  function move(dx, dy) {
    const [x, y] = mid(items[at]);
    let best = -1, score = Infinity;
    items.forEach((el, i) => { const [a, b] = mid(el), along = (a - x) * dx + (b - y) * dy, across = Math.abs((a - x) * dy) + Math.abs((b - y) * dx);
      if (i !== at && along > 8 && along + 2.5 * across < score) { best = i; score = along + 2.5 * across; } });
    if (best >= 0) { mark(best); Sound.ui("move"); }
  }
  G.padOwn = true;                                                  // a controller's arrows and A come here as keys (web/game/pad.js)
  G.padPage = { seat: (x) => ({ ...badge(c, x), what, go: goText }) }; tellAll();
  const DIR = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
  G.keyHandler = (e, down) => {
    if (!down) return;
    if (DIR[e.key]) { e.preventDefault(); move(...DIR[e.key]); return; }
    if (e.repeat) return;
    if (e.key === "Escape") { if (back) back(); else go("#/game"); }
    else if (e.key === "Enter") {
      const el = document.activeElement;
      if (!e.dev && e.padIndex == null && el && el !== document.body && !el.matches("[data-pick]") && el.matches("a, button, summary")) return;   // a tab or a link: its own click
      e.preventDefault(); if (items[at]) take(items[at].dataset.pick);
    }
  };
}

// ---------- choose the opponent ----------
function chooseStage(v, body, d) {
  const c = d.run, boss = c.options[0]?.kind === "boss";
  const opp = (o, k) => {
    const t = G.byId[o.team] || { name: o.name, colors: ["888888", "ffffff"] }, star = o.lineup.map((id) => G.playerById[id]).filter(Boolean).sort((a, b) => (mateElo(b) || 0) - (mateElo(a) || 0))[0];
    return `<button type="button" class="cl-opp ${o.kind}" data-pick="${k}" style="--kc:#${t.colors[0]}"><span class="cl-tag">${KIND[o.kind]}</span>${Draw.logoTag(o.team, 118)}<b>${esc(o.name)}</b>
      <span class="cl-elo"${o.about ? ' title="A team made up for this run: estimated from its players"' : ""}><strong>${eloOf(o)}</strong> Elo</span>${star ? `<span class="cl-star">${Draw.faceTag(star.id, 40, "pl-face")}<span><small>Best player</small>${esc(star.name)}, ${mateElo(star) ?? "–"}</span></span>` : ""}
      <span class="cl-pts">${n1(o.points, "point")}</span></button>`;
  };
  body.innerHTML = frame(c, d.view, `Round ${c.round}: ${boss ? (c.round === d.view.rounds ? "the summit" : "a boss") : "choose your opponent"}`,
    `<div class="cl-opps">${c.options.map(opp).join("")}</div><p class="cl-hint">${boss ? "You have to beat a boss to go on" : `${n1(d.view.next_boss - c.round, "round")} to the next boss`}</p>`);
  shared(c, body, async (k) => next(await send({ action: "choose", id: c.id, k: Number(k) })), { what: `Round ${c.round}: choose the opponent` });
}

// ---------- who plays with what, then the match ----------
// S.of: device -> friend id ("" = nobody), kept for this tab and this run; S.mine: the devices whose friend a person picked
const S = { run: "", of: {}, mine: {} };
const badge = (c, x) => { const i = S.run === c.id ? c.friends.findIndex((f) => f.id === S.of[x]) : -1; return i < 0 ? {} : { label: "P" + (i + 1), color: humanColor(i) }; };   // whose phone it is
const keep = () => { try { sessionStorage.setItem("climbSeats", JSON.stringify(S)); } catch (e) {} };
function seatsOf(c) {
  if (S.run !== c.id) {
    let old = null;
    try { old = JSON.parse(sessionStorage.getItem("climbSeats") || "null"); } catch (e) {}
    Object.assign(S, old?.run === c.id ? old : { run: c.id, of: {}, mine: {} });
  }
  const devs = ["kb", ...padDevs(), ...phoneDevs()], ids = c.friends.map((f) => f.id), taken = new Set();
  for (const x of devs) { if (!ids.includes(S.of[x]) || taken.has(S.of[x])) S.of[x] = S.of[x] === "" ? "" : null; else taken.add(S.of[x]); }
  // a device nobody has touched takes the next friend without one; the keyboard last, and it makes room for a controller or a phone
  for (const x of [...devs.slice(1), "kb"]) {
    if (S.of[x] != null) continue;
    let free = ids.find((i) => !taken.has(i));
    if (!free && x !== "kb" && S.of.kb && !S.mine.kb) { free = S.of.kb; S.of.kb = null; }
    if (free) { S.of[x] = free; taken.add(free); }
  }
  keep();
  return devs;
}
function matchStage(v, body, d) {
  const c = d.run, o = c.opp, elo = (id) => (id === CLUB ? n1(c.friends.length, "friend") : `${eloOf(o)} Elo`);
  const before = c.attempt > 1 ? c.log.filter((m) => m.round === c.round).map((m) => (m.quit ? "you left" : `lost ${m.gf}–${m.ga}`)).join(", ") : "";
  body.innerHTML = frame(c, d.view, `Round ${c.round}: ${KIND[o.kind].toLowerCase()}, ${n1(o.points, "point")}${before ? ` <small>(${before}; try again)</small>` : ""}`,
    `${poster({ f: { home: CLUB, away: o.team }, mine: "", kicker: c.head_start ? "You start 1–0 up" : `${c.duration / 60} min`, notes: { [CLUB]: elo(CLUB), [o.team]: elo(o.team) }, cards: false })}
     <div class="cl-seats" id="cl-seats"></div><div class="cl-go"><span class="g-bad" id="cl-miss" role="status"></span><button type="button" class="ks-go pz-go" id="cl-kick">Kick off</button></div>`);
  const host = $("#cl-seats", v), miss = $("#cl-miss", v);
  let devs = seatsOf(c);
  const devOf = (f) => devs.find((x) => S.of[x] === f.id), nameOf = (id) => c.friends.find((f) => f.id === id)?.name;
  function paint() {
    if (!host.isConnected) return;
    devs = seatsOf(c);
    host.innerHTML = `<div class="cl-seat-l"><div class="cl-people">${c.friends.map((f, i) => { const x = devOf(f); return `<div class="cl-person${x ? "" : " no"}" style="--hc:${humanColor(i)}">${Draw.faceTagSpec(faceSpec(f), 76, "pl-face")}<b>P${i + 1} ${esc(f.name)}</b><span>${x ? `${devIcon(x, 18)} ${esc(devName(x))}` : "No device yet"}</span></div>`; }).join("")}</div>
      <div class="cl-devs">${devs.map((x) => { const i = c.friends.findIndex((f) => f.id === S.of[x]); return `<div class="ks-chip${i < 0 ? " idle" : ""}" style="--hc:${i < 0 ? "var(--g-muted)" : humanColor(i)}"><span class="ks-chip-ic">${devIcon(x)}</span><b>${esc(devName(x))}</b>
        <button type="button" class="ks-chip-a" data-d="${x}" data-m="-1" aria-label="${esc(devName(x))}: previous friend">‹</button><span class="cl-who">${esc(nameOf(S.of[x]) || "Not playing")}</span><button type="button" class="ks-chip-a" data-d="${x}" data-m="1" aria-label="${esc(devName(x))}: next friend">›</button></div>`; }).join("")}</div></div>${qr.html()}`;
    fillArt(host); miss.textContent = ""; tellAll();
  }
  // the next friend for a device: one who has none, or nobody
  function turn(x, dir) {
    if (!devs.includes(x)) return;
    const free = ["", ...c.friends.map((f) => f.id).filter((i) => i === S.of[x] || !devs.some((y) => S.of[y] === i))];
    S.of[x] = free[(Math.max(0, free.indexOf(S.of[x] || "")) + dir + free.length) % free.length]; S.mine[x] = true;
    Sound.ui("move"); keep(); paint();
  }
  const qr = qrCard(paint);
  const refresh = () => { if (host.isConnected) { paint(); return; } off(); window.removeEventListener("gamepadconnected", refresh); window.removeEventListener("gamepaddisconnected", refresh); };
  const off = onPhones(refresh);
  window.addEventListener("gamepadconnected", refresh); window.addEventListener("gamepaddisconnected", refresh);
  host.addEventListener("mousedown", (e) => { if (e.target.closest("button")) e.preventDefault(); });
  host.onclick = (e) => { const b = e.target.closest("button"); if (!b) return; if (b.classList.contains("ks-phone")) qr.toggle(); else turn(b.dataset.d, Number(b.dataset.m)); };
  async function kickoff() {
    const without = c.friends.filter((f) => !devOf(f));
    if (without.length) { miss.textContent = `${without.map((f) => f.name).join(", ")}: no device yet`; return; }
    const devices = c.friends.map(devOf), fx = await send({ action: "fixture", id: c.id });
    if (!fx || !host.isConnected) return;
    const at = { action: "record", id: c.id, round: c.round, attempt: c.attempt };
    play({ setup: fx.setup, devices, counts: true,
      quit: async (M) => go(M.error ? "#/game/climb" : await store({ ...at, result: null }) || "#/game"),   // a broken connection is nobody's loss: play it again
      done: async (res) => {
        const after = await store({ ...at, result: res });
        if (!after) { go("#/game/climb"); return; }
        res.faces = Object.fromEntries(c.friends.map((f) => [f.id, faceSpec(f)]));
        if (c.head_start) res.note = "Started 1–0 up";
        showReport(res, after);
      } });
  }
  $("#cl-kick", v).addEventListener("mousedown", (e) => e.preventDefault());
  $("#cl-kick", v).onclick = kickoff;
  G.padOwn = true; G.padHints = { a: "kick off", more: [["←→", "your friend"]] };
  G.padPage = { seat: (x) => { const i = c.friends.findIndex((f) => f.id === S.of[x]); return { ...badge(c, x), what: i < 0 ? "Not playing: pick a friend with the arrows" : c.friends[i].name, go: "Kick off" }; } };
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    if (e.key.startsWith("Arrow")) { e.preventDefault(); turn(devOfEvent(e), e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 1); }
    else if (e.key === "Escape") go("#/game");
    else if (e.key === "Enter" && (e.dev || e.padIndex != null || !["A", "BUTTON", "SUMMARY"].includes(document.activeElement?.tagName))) { e.preventDefault(); kickoff(); }
  };
  paint();
}

// ---------- the reward of a win ----------
function rewardStage(v, body, d, stolen = "") {
  const c = d.run, o = c.opp, T = G.byId[o.team], last = c.log[c.log.length - 1];
  const card = (id, cls = "") => { const p = G.playerById[id], t = cls ? club() : T; return `<div class="cr-c">${p ? playerCard(p, { team: t, px: 170, button: true, attrs: `data-pick="${esc(id)}"` }) : `<button type="button" class="ks-btn2" data-pick="${esc(id)}">${esc(id)}</button>`}</div>`; };
  const take = async (extra) => next(await send({ action: "reward", id: c.id, ...extra }));
  if (stolen) {
    body.innerHTML = frame(c, d.view, `Who makes room for ${esc(G.playerById[stolen]?.name || stolen)}?`, `<div class="cr cl-cards"><div class="cr-in">${d.view.mates.map((id) => card(id, "mine")).join("")}</div></div><div class="cl-perks"><button type="button" class="cl-perk" data-pick="">${svg('<path d="M19 12H5M11 6l-6 6 6 6"/>')}<b>Back</b><small>Choose something else</small></button></div>`);
    fillArt(body);
    const again = () => rewardStage(v, body, d);
    shared(c, body, (id) => (id ? take({ kind: "steal", player: stolen, leaves: id }) : again()), { back: again, what: "Who leaves?" });
    return;
  }
  const steal = c.rewards.includes("steal") ? d.view.steal : [], perks = c.rewards.filter((k) => PERKS[k]);
  body.innerHTML = frame(c, d.view, `You won ${last.gf}–${last.ga}: choose one reward`, `${steal.length ? `<h3 class="ds-h">Steal a player of ${esc(o.name)}</h3><div class="cr cl-cards"><div class="cr-in">${steal.map((id) => card(id)).join("")}</div></div><h3 class="ds-h">Or take a perk</h3>` : ""}
    <div class="cl-perks${steal.length ? "" : " only"}">${perks.map((k) => `<button type="button" class="cl-perk" data-pick="!${k}">${svg(PERKS[k][2])}<b>${PERKS[k][0]}</b><small>${PERKS[k][1]}</small></button>`).join("")}</div>`);
  fillArt(body);
  shared(c, body, (id) => { if (id[0] === "!") take({ kind: id.slice(1) }); else if (d.view.mates.length === 1) take({ kind: "steal", player: id, leaves: d.view.mates[0] }); else rewardStage(v, body, d, id); }, { what: "Choose the reward" });
}

// ---------- the end of a run ----------
function overStage(v, body, d) {
  const c = d.run, vw = d.view, rows = new Map(vw.table.map((r) => [r.id, r])), won = c.log.filter((m) => m.won).length;
  const best = d.runs.findIndex((r) => r.id === c.id) === 0 && d.runs.length > 1;
  const AW = [["mvp", "Player of the run", (r) => `average rating ${r.avg.toFixed(1)}`], ["scorer", "Top scorer", (r) => n1(r.goals, "goal")], ["spoon", "Wooden spoon", (r) => `average rating ${r.avg.toFixed(1)}`]];
  const cards = AW.filter(([k]) => vw.awards[k]).map(([k, what, text]) => { const f = c.friends.find((x) => x.id === vw.awards[k]), r = rows.get(f.id), s = faceSpec(f);
    return `<div class="cr-c">${stickerCard({ name: f.name, faceHtml: Draw.faceTagSpec({ ...s, bare: true }, 190, "pc-facecv"), elo: r.avg.toFixed(1), eloLabel: "avg rating", number: null, tag: what, team: club(), c1: s.c1, c2: s.c2, cls: "small" })}<span><b>${what}</b><br>${text(r)}</span></div>`; }).join("");
  const how = c.summit ? "You reached the summit" : c.abandoned ? `You stopped in round ${c.round}` : `The climb ended in round ${c.round}`;
  body.innerHTML = frame(c, vw, how, `<div class="ds-kpis cl-kpis">${stat("Points", c.points)}${stat("Won", won)}${stat("Lost", c.log.length - won)}${stat("Goals", c.log.reduce((a, m) => a + m.gf, 0))}${stat("Goals against", c.log.reduce((a, m) => a + m.ga, 0))}</div>
    ${cards ? `<div class="cr cl-cards"><div class="cr-in">${cards}</div></div>` : '<div class="ds-empty">No match was played to the end</div>'}
    <div class="cl-go">${best ? '<span class="g-good">Your best run so far</span>' : ""}<button type="button" class="ks-go" data-pick="">${d.open ? "Back to your run" : "New run"}</button><button type="button" class="ks-btn2" data-pick="/runs">All runs</button></div>`);
  fillArt(body);
  shared(c, body, (to) => (location.hash === "#/game/climb" + to ? climbPage() : go("#/game/climb" + to)), { what: how });
}

// ---------- a new run: who, the club's name and colours, the length of a match ----------
function newRun(v, body, d) {
  const opts = G.cat.builder, saved = prefs.climb || {};
  const s = { who: (saved.who || []).filter((id) => d.friends.some((f) => f.id === id)).slice(0, MAX), name: saved.name || "", minutes: MINUTES.includes(saved.minutes) ? saved.minutes : 3, ...(saved.look || randomLook(opts)) };
  if (G.climbNew && d.friends.some((f) => f.id === G.climbNew) && !s.who.includes(G.climbNew) && s.who.length < MAX) s.who.push(G.climbNew);
  G.climbNew = null;
  const remember = () => { prefs.climb = { who: s.who, name: s.name, minutes: s.minutes, look: { colors: s.colors, kit: s.kit, logo: s.logo } }; savePrefs(); };
  body.classList.add("cl-new");
  body.innerHTML = `<section class="gp-card"><h2>Who is playing?<span class="sp"></span><small id="cl-count"></small></h2><div class="cl-pick ds-grow ds-scroll" id="cl-pick"></div></section>
    <section class="gp-card"><h2>Your club</h2><div class="ds-grow ds-scroll cn-fields"><div class="cl-crest"><span id="cl-crest"></span><div><button type="button" class="ks-btn2" id="cl-other">Another crest</button><button type="button" class="ks-btn2" id="cl-all">Surprise me</button></div></div>
      <label class="lg-field"><span>Name</span><input id="cl-name" class="pl-q" maxlength="30" placeholder="Your club's name" value="${esc(s.name)}"></label>
      ${[["primary", "Main colour"], ["secondary", "Second colour"]].map(([k, l]) => `<div><div class="bd-h">${l}</div><div class="bd-sws" role="group" aria-label="${l}" data-col="${k}">${PALETTE.map((x) => `<button type="button" class="bd-sw" data-c="${x}" style="--c:#${x}" aria-label="#${x}"></button>`).join("")}</div></div>`).join("")}<div id="cl-min" class="lg-segs"></div></div>
      <span class="g-bad" id="cl-err" role="alert"></span><button type="button" class="ks-go pz-go" id="cl-start">Start the climb</button></section>
    <section class="gp-card cl-rules"><h2>How it works</h2><ul><li>${hearts(3, 3)} Three losses and the run is over</li><li>Every round you choose a safe or a risky opponent</li><li>Every fifth round is a boss you have to beat</li><li>After a win you steal a player or take a perk</li><li>Five friends have no AI teammates, so they only take perks</li></ul>
      ${d.runs[0] ? `<h2>The run to beat</h2><div class="ds-row"><span class="cl-mini" data-logo="${esc(d.runs[0].id)}"></span><span class="t">${esc(d.runs[0].name)}<br><small>${d.runs[0].summit ? "the summit" : "round " + d.runs[0].round}</small></span><b>${n1(d.runs[0].points, "point")}</b></div>` : ""}</section>`;
  const look = () => ({ ...s.logo, c1: s.colors.primary, c2: s.colors.secondary, text: (s.name.trim().slice(0, 3) || "FC").toUpperCase() });
  const err = $("#cl-err", v);
  function paint() {
    const t = { colors: [s.colors.primary, s.colors.secondary], kit: s.kit }, host = $("#cl-pick", v);
    $("#cl-crest", v).replaceChildren(Draw.logoCanvas(look(), 76));
    for (const g of body.querySelectorAll("[data-col]")) for (const b of g.children) { const on = b.dataset.c === s.colors[g.dataset.col]; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); }
    host.innerHTML = d.friends.map((f) => { const i = s.who.indexOf(f.id); return `<div class="cl-friend${i >= 0 ? " on" : ""}"><button type="button" data-f="${esc(f.id)}" aria-pressed="${i >= 0}">${face(f, 92, t)}<b>${esc(f.name)}</b></button><a href="#/game/climb/friend/${encodeURIComponent(f.id)}">Edit</a></div>`; }).join("")
      + `<div class="cl-friend add"><a href="#/game/climb/friend">${svg('<path d="M12 5v14M5 12h14"/>', 40)}<b>Add a friend</b></a></div>`;
    $("#cl-count", v).textContent = `${s.who.length} of ${MAX}`;
    fillArt(host); remember();
  }
  $("#cl-pick", v).onclick = (e) => {
    const b = e.target.closest("[data-f]"); if (!b) return;
    const id = b.dataset.f, i = s.who.indexOf(id);
    if (i >= 0) s.who.splice(i, 1); else if (s.who.length < MAX) s.who.push(id); else { err.textContent = `At most ${MAX} friends`; return; }
    err.textContent = ""; paint(); body.querySelector(`[data-f="${CSS.escape(id)}"]`)?.focus();
  };
  body.onclick = (e) => { const b = e.target.closest(".bd-sw"); if (b) { s.colors[b.parentElement.dataset.col] = b.dataset.c; paint(); } };
  $("#cl-other", v).onclick = () => { s.logo = randomCrest(opts, s.colors.primary, s.colors.secondary); paint(); };
  $("#cl-all", v).onclick = () => { Object.assign(s, randomLook(opts)); paint(); };
  $("#cl-name", v).oninput = (e) => { s.name = e.target.value; err.textContent = ""; $("#cl-crest", v).replaceChildren(Draw.logoCanvas(look(), 76)); remember(); };
  $("#cl-min", v).append(seg("Match length (minutes)", MINUTES.map(String), MINUTES.indexOf(s.minutes), (i) => { s.minutes = MINUTES[i]; remember(); }).el);
  const mini = $(".cl-mini", v); if (mini) mini.append(Draw.logoCanvas(d.runs[0].logo, 30));
  async function start() {
    if (s.who.length < MIN) { err.textContent = `Pick at least ${MIN} friends`; return; }
    if (!s.name.trim()) { err.textContent = "Give your club a name"; $("#cl-name", v).focus(); return; }
    if (s.colors.primary === s.colors.secondary) { err.textContent = "Pick two different colours"; return; }
    next(await send({ action: "new", friends: s.who, minutes: s.minutes, club: { name: s.name, colors: s.colors, kit: s.kit, logo: look() } }));
  }
  $("#cl-start", v).onclick = start;
  $("#cl-name", v).addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); start(); } });
  G.padPage = { seat: () => ({ what: "Setting up the run on the big screen", go: "Start" }) }; tellAll();
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    if (e.key === "Escape") { if (document.activeElement?.tagName === "INPUT") document.activeElement.blur(); else go("#/game"); }
    else if (e.key === "Enter" && !["BUTTON", "A", "INPUT"].includes(document.activeElement?.tagName)) { e.preventDefault(); start(); }
  };
  paint();
}

// ---------- friends: one's name and face; everybody's totals; the past runs ----------
export async function climbFriend(id = "") {
  const at = location.hash;
  let d;
  try { d = await api(URL); } catch (e) { go("#/game/climb"); return; }
  if (location.hash !== at) return;
  const f = id && d.friends.find((x) => x.id === decodeURIComponent(id)), s = { name: f ? f.name : "", face: f ? { ...f.face } : randomFace() };
  newCareer({ title: f ? f.name : "A new friend", what: "friend", hint: "Name", max: 24, s, save: () => {}, go: "Save", busy: "Saving…", back: ["#/game/climb", "The Climb"],
    specOf: (x) => Draw.faceSpec("friend:" + (f?.id || "new"), { c1: "ffd54a", c2: "1d1d1f" }, x), card: () => ({ tag: "Friend", eloLabel: "" }),
    begin: async () => { const r = await api(URL, { action: "friend", friend: { id: f?.id, name: s.name, face: s.face } }); if (!f) G.climbNew = r.saved; go("#/game/climb"); } });
}
function friendsTab(v, body, d) {
  const left = new Set(d.friends.map((f) => f.id)), rows = d.totals.concat(d.friends.filter((f) => !d.totals.some((r) => r.id === f.id)).map((f) => ({ ...f, matches: 0, runs: 0 })));
  const now = new Map(d.friends.map((f) => [f.id, f])), t = { colors: ["ffd54a", "1d1d1f"], kit: "solid" };
  const num = (x) => `<td class="r">${x || "–"}</td>`;
  body.innerHTML = `<section class="gp-card"><h2>Friends<span class="sp"></span><a class="ks-btn2 cl-add" href="#/game/climb/friend">Add a friend</a></h2><div class="ds-grow ds-scroll">${rows.length ? `<table class="g-table cl-table"><thead><tr><th>Friend</th>${["Runs", "Matches", "Won", "Goals", "Assists", "Rating", "Best round", "Player of the run", "Top scorer", "Wooden spoon"].map((x) => `<th class="r">${x}</th>`).join("")}<th></th></tr></thead><tbody>
    ${rows.map((r) => { const f = now.get(r.id) || r; return `<tr><td><span class="teamcell">${face(f, 32, t)}${esc(f.name)}</span></td>${[r.runs, r.matches, r.w, r.goals, r.assists].map(num).join("")}<td class="r">${r.avg ? ratingPill(r.avg) : "–"}</td>${[r.top_round, r.mvp, r.scorer, r.spoon].map(num).join("")}
      <td class="r">${left.has(r.id) ? `<a class="pl-link" href="#/game/climb/friend/${encodeURIComponent(r.id)}">Edit</a> <button type="button" class="cl-del" data-del="${esc(r.id)}" aria-label="Remove ${esc(f.name)}">Remove</button>` : '<small class="g-muted">removed</small>'}</td></tr>`; }).join("")}</tbody></table>` : '<div class="ds-empty">No friends yet</div>'}</div></section>`;
  body.onclick = async (e) => {
    const b = e.target.closest("[data-del]"); if (!b) return;
    if (!confirm(`Remove ${now.get(b.dataset.del).name} from your friends? The runs they played stay.`)) return;
    const r = await send({ action: "friend_remove", friend: b.dataset.del });
    if (r && body.isConnected) render(r, "friends");
  };
}
function runsTab(v, body, d) {
  body.innerHTML = `<section class="gp-card"><h2>Past runs<span class="sp"></span><small>the best first</small></h2><div class="ds-grow ds-scroll">${d.runs.map((r, i) => `<a class="ds-row cl-run" href="#/game/climb/run/${encodeURIComponent(r.id)}"><span class="n">${i + 1}</span><span class="cl-mini"></span><span class="t"><b>${esc(r.name)}</b><br><small>${esc(r.friends.join(", "))}</small></span>
    <small>${new Date(r.t).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}</small><span class="cl-where">${r.summit ? "Summit" : "Round " + r.round}</span><small>${r.won} of ${r.played} won</small><b>${n1(r.points, "point")}</b></a>`).join("") || '<div class="ds-empty">No runs yet</div>'}</div></section>`;
  body.querySelectorAll(".cl-mini").forEach((el, i) => el.append(Draw.logoCanvas(d.runs[i].logo, 34)));
}

// the menu's line: the open run, or an invitation
export async function climbLine() {
  try { const { run: c } = await api(URL); return c ? `Continue · ${c.club.name} · round ${c.round}` : "2 to 5 friends"; }
  catch (e) { return "2 to 5 friends"; }
}
