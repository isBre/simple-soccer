// The Game (web/game.js has the overview): Become a Legend, a career of one player (soccer/game/career.py; POST /api/game/career).
// #/game/legend/new: your name, face (web/draw.js face traits), role, and the world: the league teams or 32 random teams made up
// for the career (five random players each, like a random-teams tournament; registered in G.byId while the career is shown). #/game/legend: the hub, your sticker card and club on top,
// tabs: Match day (play your match or let the AI play it; the rest of the matchday is simulated), Table (your division: the top 2 go
// up, the bottom 2 down), Divisions, Career (seasons, trophies, the legend ladder), Transfers (the offers of an open window).
// The career is kept in this browser (localStorage "soccer.career"), like a tournament.
import { $, G, RAT, api, esc, fillArt, go, mount, overlay, prefs, savePrefs, shell, table, teamCell } from "./core.js";
import { play } from "./match.js";
import { seg } from "./quick.js";
import { showReport } from "./report.js";
import { withTemp } from "./tournament.js";
import { stickerCard, tilt } from "./players.js";

const SAVE = "soccer.career";
export const loadC = () => { try { return JSON.parse(localStorage.getItem(SAVE) || "null"); } catch (e) { return null; } };
const saveC = (c) => { try { localStorage.setItem(SAVE, JSON.stringify(c)); } catch (e) {} };
const ROLES = [["fwd", "Forward"], ["mid", "Midfielder"], ["def", "Defender"]];
const MINUTES = [1, 2, 3, 5];
const TABS = ["Match day", "Table", "Divisions", "Career", "Transfers"];
const st = { tab: 0 };
const team = (id) => G.byId[id] || { id, name: id, colors: ["888888", "ffffff"], logo: {}, kit: "solid" };
const nameOf = (id) => esc(team(id).name);
const ratingPill = (r) => `<span class="lg-rt" style="--rc:${RAT(r)}">${r.toFixed(1)}</span>`;

// your face: the traits you picked, the shirt of your club
export const youSpec = (you, club) => Draw.faceSpec("you:" + you.name, club ? { c1: club.colors[0], c2: club.colors[1], pattern: club.kit } : { c1: "ffd54a", c2: "1d1d1f" }, you.face || {});
function youCard(c, vw, cls = "") {
  const club = team(c.club), me = c.me;
  const spec = youSpec(c.you, club);
  const foot = `<span><small>Goals</small><b>${me.goals}</b></span><span><small>Apps</small><b>${me.apps}</b></span>${cls ? "" : `<span><small>Title</small><b>${esc(vw.title)}</b></span>`}`;
  return stickerCard({ name: c.you.name, faceHtml: Draw.faceTagSpec(spec, cls ? 150 : 236, "pc-facecv"), elo: vw.avg != null ? vw.avg.toFixed(1) : null,
    eloLabel: vw.avg != null ? "AVG RATING" : "no matches yet", tag: `<span>${esc(vw.role)}</span>`, team: club, foot, c1: spec.c1, c2: spec.c2, cls });
}

// ---------- a new career: name, face, role, match length ----------
const TRAITS = [["skin", "Skin", () => Draw.SKINS], ["hair", "Hair", () => Draw.FACE.hair], ["hairCol", "Hair colour", () => Draw.HAIRS],
  ["beard", "Beard", () => ["none", "stubble", "full", "moustache", "goatee"]], ["eyes", "Eyes", () => Draw.FACE.eyes], ["mouth", "Mouth", () => Draw.FACE.mouth],
  ["brows", "Brows", () => Draw.FACE.brows]];
const TRAIT_KEYS = ["skin", "hair", "hairCol", "eyes", "mouth", "beard", "brows", "band", "bg", "freckles"];
const pickTraits = (spec) => Object.fromEntries(TRAIT_KEYS.map((k) => [k, spec[k]]));
export function legendNew() {
  const s = { name: prefs.legendName || "", role: prefs.legendRole || "fwd", minutes: MINUTES.includes(prefs.legendMinutes) ? prefs.legendMinutes : 2,
    face: pickTraits(Draw.faceSpec("face:" + Math.random())), random: !!prefs.legendRandom };
  const v = mount(shell(`<div class="lg-new">
      <div class="lg-new-card" id="ln-card"></div>
      <section class="gp-card lg-new-form"><div class="gp-pill">Become a Legend</div><h1 class="gt-name">Your player</h1>
        <p class="g-caption">You play one player, in your club's line-up, for season after season: four divisions, promotion and relegation,
        transfer offers when you play well. You start at a small club of the Fourth Division.</p>
        <label class="lg-field"><span>Name</span><input id="ln-name" class="pl-q" maxlength="32" placeholder="Your player's name" value="${esc(s.name)}"></label>
        <div class="lg-field"><span>Face</span><div class="lg-traits" id="ln-traits"></div><button type="button" class="ks-btn2" id="ln-roll">↻ Another face</button></div>
        <div id="ln-segs" class="lg-segs"></div>
        <div class="gn-foot"><span class="g-caption" id="ln-err"></span><button type="button" class="ks-go" id="ln-go">Start my career</button></div>
      </section></div>`, [["Enter", "start"], ["Esc", "menu"]]));
  const card = () => {
    const spec = Draw.faceSpec("you", { c1: "ffd54a", c2: "1d1d1f" }, s.face);
    $("#ln-card", v).innerHTML = stickerCard({ name: s.name || "Your Name", faceHtml: Draw.faceTagSpec(spec, 236, "pc-facecv"), elo: null, eloLabel: "a new career",
      tag: `<span>${esc(ROLES.find((r) => r[0] === s.role)[1])}</span>`, team: null, foot: '<span><small>Title</small><b>Rookie</b></span><span><small>Division</small><b>Fourth</b></span>', c1: spec.c1, c2: spec.c2 });
    fillArt($("#ln-card", v)); tilt($("#ln-card .pc", v));
  };
  const traits = () => {
    $("#ln-traits", v).innerHTML = TRAITS.map(([k, label]) => `<div class="lg-trait"><span>${label}</span><button type="button" data-k="${k}" data-d="-1" aria-label="${label}: previous">‹</button><button type="button" data-k="${k}" data-d="1" aria-label="${label}: next">›</button></div>`).join("");
    for (const b of v.querySelectorAll("#ln-traits button")) b.onclick = () => {
      const [, , list] = TRAITS.find((t) => t[0] === b.dataset.k), l = list(), k = l.indexOf(s.face[b.dataset.k]);
      s.face[b.dataset.k] = l[((k < 0 ? 0 : k) + Number(b.dataset.d) + l.length) % l.length]; card();
    };
  };
  $("#ln-name", v).oninput = (e) => { s.name = e.target.value; prefs.legendName = s.name; savePrefs(); card(); };
  $("#ln-roll", v).onclick = () => { s.face = pickTraits(Draw.faceSpec("face:" + Math.random())); card(); };
  const segs = $("#ln-segs", v);
  segs.append(seg("Role", ROLES.map((r) => r[1]), Math.max(0, ROLES.findIndex((r) => r[0] === s.role)), (i) => { s.role = ROLES[i][0]; prefs.legendRole = s.role; savePrefs(); card(); }).el,
    seg("Match length (minutes)", MINUTES.map(String), MINUTES.indexOf(s.minutes), (i) => { s.minutes = MINUTES[i]; prefs.legendMinutes = s.minutes; savePrefs(); }).el,
    seg("Teams", ["League teams", "Random teams"], s.random ? 1 : 0, (i) => { s.random = i === 1; prefs.legendRandom = s.random; savePrefs(); world(); }).el);
  const note = document.createElement("p"); note.className = "g-caption"; segs.append(note);
  const world = () => { note.textContent = s.random ? "32 teams made up for this career, with random names, crests and five random players each, ranked into the four divisions by their players' Elo."
    : "The 32 strongest teams of the game, ranked into the four divisions by their 5v5 Elo."; };
  world();
  async function start() {
    if (G.busy) return;
    if (!s.name.trim()) { $("#ln-err", v).textContent = "Give your player a name."; $("#ln-name", v).focus(); return; }
    const old = loadC();
    if (old && !old.retired && !confirm(`This ends ${old.you.name}'s career (season ${old.season}). Start a new one?`)) return;
    G.busy = true;
    try {
      const d = await api("/api/game/career", { action: "new", you: { name: s.name.trim(), face: s.face, role: s.role }, minutes: s.minutes, random: s.random });
      saveC(d.c); st.tab = 0; go("#/game/legend");
    } catch (e) { $("#ln-err", v).textContent = "The career could not start: " + e.message; }
    finally { G.busy = false; }
  }
  $("#ln-go", v).onclick = start;
  $("#ln-name", v).addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); start(); } });   // inputs keep their keys (web/game.js)
  traits(); card();
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    const inField = document.activeElement?.tagName === "INPUT";
    if (e.key === "Escape") { if (inField) document.activeElement.blur(); else go("#/game"); }
    else if (e.key === "Enter" && !inField && !["BUTTON", "A"].includes(document.activeElement?.tagName)) { e.preventDefault(); start(); }
  };
}

// ---------- the hub ----------
export async function legendHub() {
  const c0 = loadC();
  if (!c0) { history.replaceState(null, "", "#/game/legend/new"); return legendNew(); }
  let d;
  try { d = await api("/api/game/career", { action: "view", c: c0 }); }
  catch (e) { mount(shell(`<p class="g-error">${esc(e.message)}</p>`)); return; }
  render(d.c, d.view);
  if (!d.c.season_over && !d.c.retired && d.view.my_fixture === null && d.view.pending > 0) act(d.c, "simulate", "Playing the rest of the matchday…");
}
async function act(c, action, wait = "", extra = {}) {
  if (G.busy) return;
  G.busy = true;
  const o = wait ? overlay(`<div>${esc(wait)}</div><div class="bar2"><i></i></div>`) : null;
  try {
    const d = await api("/api/game/career", { action, c, ...extra });
    saveC(d.c); o?.remove();
    if (location.hash.startsWith("#/game/legend")) render(d.c, d.view);
  } catch (e) {
    if (o) { o.innerHTML = `<div>That did not work:<br><span style="font-size:18px">${esc(e.message)}</span></div><button class="g-btn primary">Close</button>`; $(".g-btn", o).onclick = () => o.remove(); }
    else alert(e.message);
  } finally { G.busy = false; }
}
async function playMine(c) {
  if (G.busy) return;
  let fx;
  try { fx = await api("/api/game/career", { action: "fixture", c }); } catch (e) { alert(e.message); return; }
  play({ setup: { ...fx.setup, record: !!prefs.record }, quit: () => go("#/game/legend"), done: async (res) => {
    try { const d = await api("/api/game/career", { action: "record", c, index: fx.index, result: res }); saveC(d.c); }
    catch (e) { alert("The result could not be recorded: " + e.message); }
    showReport(res, "#/game/legend");
  } });
}
function render(c, vw) {
  withTemp(vw);
  const club = team(c.club), div = vw.division, rep = Math.round(c.rep);
  const [ladderNow, ladderNext] = [c.legend, vw.next_title];
  const tabs = TABS.map((x, i) => `<button type="button" role="tab" data-tab="${i}" class="${i === st.tab ? "on" : ""}" aria-selected="${i === st.tab}">${x}${i === 4 && c.offers.length ? ` <b class="lg-dot">${c.offers.length}</b>` : ""}</button>`).join("");
  const v = mount(shell(`<section class="gp-hero row lg-head" style="--kc:#${club.colors[0]}"><div class="ks-mark" aria-hidden="true"></div>
      ${youCard(c, vw, "small")}
      <div class="gt-info"><div class="gp-pill">Season ${c.season} · ${esc(vw.division_name)}${c.season_over ? " · season over" : ` · ${esc(vw.round_name)} of ${vw.rounds}`}</div>
        <h1 class="gt-name">${esc(c.you.name)}</h1>
        <div class="lg-club">${Draw.logoTag(club.id, 30)}<span>${esc(vw.role)} at <b>${esc(club.name)}</b>${c.retired ? " · retired" : ` · contract ${Math.max(0, c.contract)} season${c.contract === 1 ? "" : "s"}`}</span></div>
        <div class="lg-meters"><div class="lg-meter"><span>Reputation</span><i><b style="width:${rep}%"></b></i><em>${rep}</em></div>
          <div class="lg-meter gold"><span>${esc(vw.title)}</span><i><b style="width:${ladderNext ? Math.min(100, (100 * ladderNow) / ladderNext) : 100}%"></b></i><em>${ladderNow}${ladderNext ? " / " + ladderNext : ""} pts</em></div></div></div>
      <div class="gt-actions"><a class="ks-btn2" href="#/game/legend/new">New career</a></div></section>
    <nav class="gp-tabs" role="tablist">${tabs}</nav><div id="lg-body" class="gh-body"></div>`, [["← →", "tab"], ["Esc", "menu (saved)"]]));
  const body = $("#lg-body", v);
  body.innerHTML = [matchDay, tableTab, divisionsTab, careerTab, transfersTab][st.tab](c, vw);
  fillArt(v);
  tilt($(".lg-head .pc", v));
  const tab = (i) => { st.tab = (i + TABS.length) % TABS.length; render(c, vw); };
  for (const b of v.querySelectorAll("[data-tab]")) { b.addEventListener("mousedown", (e) => e.preventDefault()); b.onclick = () => tab(Number(b.dataset.tab)); }
  $("#lg-play", v)?.addEventListener("click", () => playMine(c));
  $("#lg-sim", v)?.addEventListener("click", () => act(c, "simulate", "Playing the matchday…"));
  $("#lg-next", v)?.addEventListener("click", () => act(c, "next_season", "Drawing the new season…"));
  $("#lg-stay", v)?.addEventListener("click", () => act(c, "decline"));
  $("#lg-retire", v)?.addEventListener("click", () => { if (confirm("Retire? The career ends here (it stays in your history until you start a new one).")) act(c, "retire"); });
  for (const b of v.querySelectorAll("[data-accept]")) b.onclick = () => act(c, "accept", "", { club: b.dataset.accept });
  $("#lg-offers", v)?.addEventListener("click", () => tab(4));
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    if (e.key === "Escape") go("#/game");
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); tab(st.tab + (e.key === "ArrowLeft" ? -1 : 1)); }
  };
}

function fixtureLine(c, f) {
  const mine = f.home === c.club || f.away === c.club;
  const sc = f.played ? `${f.hg} – ${f.ag}` : '<span class="vs">vs</span>';
  return `<div class="gf${mine ? " mine" : ""}"><span class="h">${mine && f.home === c.club ? '<span class="you-pill">You</span>' : ""}${nameOf(f.home)}</span>${Draw.logoTag(f.home, 28)}
    <span class="sc">${sc}</span>${Draw.logoTag(f.away, 28)}<span class="a">${nameOf(f.away)}${mine && f.away === c.club ? '<span class="you-pill">You</span>' : ""}</span></div>`;
}
const offersBanner = (c) => (c.offers.length ? `<button type="button" class="lg-banner" id="lg-offers"><b>Transfer window open</b><span>${c.offers.length} club${c.offers.length > 1 ? "s want" : " wants"} you: see the offers ›</span></button>` : "");
function matchDay(c, vw) {
  if (c.retired) {
    const tot = c.history.reduce((a, h) => ({ apps: a.apps + h.apps, goals: a.goals + h.goals, assists: a.assists + h.assists }), { apps: 0, goals: 0, assists: 0 });
    return `<section class="gp-hero gh-champ"><div class="ks-role"><span>Retired</span></div><div class="ks-name">${esc(c.you.name)}, ${esc(vw.title)}</div>
      <p class="ks-plays">${c.history.length} season${c.history.length === 1 ? "" : "s"}, ${tot.apps} matches, ${tot.goals} goals, ${tot.assists} assists, ${c.trophies.length} trophies.</p>
      <div class="gh-acts"><a class="ks-go" href="#/game/legend/new">Start a new career</a></div></section>`;
  }
  if (c.season_over) {
    const e = c.ends || {}, h = c.history[c.history.length - 1] || {};
    const moved = h.note === "promoted" ? `<b class="g-good">Promoted to the ${esc(vw.divisions[Math.max(0, e.div - 1)])}!</b>` : h.note === "relegated" ? `<b class="g-bad">Relegated to the ${esc(vw.divisions[Math.min(3, e.div + 1)])}.</b>` : "";
    return `${offersBanner(c)}<section class="gp-card lg-end"><h2>Season ${c.season} is over</h2>
      <p class="lg-big">${esc(team(h.club).name)} finished <b>${ordinal(e.pos)}</b> in the ${esc(vw.divisions[e.div])}. ${moved}</p>
      <div class="lg-stats">${stat("Apps", h.apps)}${stat("Goals", h.goals)}${stat("Assists", h.assists)}${stat("Avg rating", h.avg ? h.avg.toFixed(2) : "–")}</div>
      ${h.awards?.length ? `<div class="lg-awards">${h.awards.map((a) => `<span>🏆 ${esc(a)}</span>`).join("")}</div>` : ""}
      <h2>Champions</h2><div class="lg-champs">${(e.champions || []).map((id, d) => `<div>${Draw.logoTag(id, 30)}<span><small>${esc(vw.divisions[d])}</small>${nameOf(id)}</span></div>`).join("")}</div>
      <div class="gh-acts"><button type="button" class="ks-btn2" id="lg-retire">Retire</button><button type="button" class="ks-go" id="lg-next">Start season ${c.season + 1}</button></div></section>`;
  }
  const r = c.rounds[c.round_index], i = vw.my_fixture;
  const mine = i != null ? r.fixtures[i] : r.fixtures.find((f) => f.home === c.club || f.away === c.club);
  const form = c.log.slice(-6).map((l) => `<div class="lg-form-m" title="${esc(team(l.opp).name)} ${l.gf}-${l.ga}">${ratingPill(l.rating)}<small>${l.gf > l.ga ? "W" : l.gf === l.ga ? "D" : "L"} ${l.gf}-${l.ga}</small></div>`).join("");
  const big = mine ? `<section class="gp-card lg-fix"><h2>${esc(r.name)} · your match</h2>
      <div class="lg-vs"><div>${Draw.logoTag(mine.home, 84)}<b>${nameOf(mine.home)}</b><small>Home</small></div><span>${mine.played ? `${mine.hg} – ${mine.ag}` : "VS"}</span>
        <div>${Draw.logoTag(mine.away, 84)}<b>${nameOf(mine.away)}</b><small>Away</small></div></div>
      ${i != null ? `<div class="gh-acts lg-acts"><button type="button" class="ks-btn2" id="lg-sim" title="The AI plays your spot">Sim my match</button><button type="button" class="ks-go" id="lg-play">Play as ${esc(c.you.name.split(" ")[0])}</button></div>`
        : vw.pending ? '<button type="button" class="ks-go" id="lg-sim">Play the rest of the matchday</button>' : ""}</section>` : "";
  return `${offersBanner(c)}${big}
    ${form ? `<section class="gp-card"><h2>Your form</h2><div class="lg-form">${form}</div></section>` : ""}
    <section class="gp-card"><h2>${esc(vw.division_name)} · ${esc(r.name)}</h2><div class="gf-list">${r.fixtures.filter((f) => f.div === vw.division).map((f) => fixtureLine(c, f)).join("")}</div></section>`;
}
const stat = (label, val) => `<div><b>${val}</b><small>${esc(label)}</small></div>`;
const ordinal = (n) => n + (n % 10 === 1 && n !== 11 ? "st" : n % 10 === 2 && n !== 12 ? "nd" : n % 10 === 3 && n !== 13 ? "rd" : "th");
function standings(c, vw, d, compact = false) {
  const rows = vw.tables[d], last = vw.tables.length - 1;
  const cols = compact ? [{ t: "#", w: 34 }, { t: "Team" }, { t: "P", w: 40, a: "r" }, { t: "GD", w: 48, a: "r" }, { t: "Pts", w: 52, a: "r" }]
    : [{ t: "#", w: 40 }, { t: "Team" }, { t: "P", w: 48, a: "r" }, { t: "W", w: 48, a: "r" }, { t: "D", w: 48, a: "r" }, { t: "L", w: 48, a: "r" },
      { t: "GF", w: 52, a: "r" }, { t: "GA", w: 52, a: "r" }, { t: "GD", w: 56, a: "r" }, { t: "Pts", w: 60, a: "r" }];
  return table(cols, rows.map((r, k) => {
    const mine = r.id === c.club, gd = { text: r.gd > 0 ? "+" + r.gd : r.gd, color: r.gd > 0 ? "var(--g-good)" : r.gd < 0 ? "var(--g-bad)" : "var(--g-muted)" };
    const cells = compact ? [{ text: k + 1, color: "var(--g-muted)" }, teamCell(team(r.id), team(r.id).name, "", 22, mine), r.p, gd, { text: r.pts, bold: true }]
      : [{ text: k + 1, color: "var(--g-muted)" }, teamCell(team(r.id), team(r.id).name, "", 24, mine), r.p, r.w, r.d, r.l, r.gf, r.ga, gd, { text: r.pts, bold: true }];
    return { hl: mine, zone: d > 0 ? k < vw.up : k === 0, down: d < last && k >= rows.length - vw.up, cells };
  }));
}
function tableTab(c, vw) {
  const sc = vw.scorers.length ? table([{ t: "#", w: 36 }, { t: "Player" }, { t: "Team" }, { t: "Goals", w: 70, a: "r" }],
    vw.scorers.map((s, k) => ({ hl: s.name === c.you.name && s.team === c.club, cells: [{ text: k + 1, color: "var(--g-muted)" }, esc(s.name), `<span class="teamcell">${Draw.logoTag(s.team, 20)}${nameOf(s.team)}</span>`, { text: s.goals, bold: true }] })))
    : '<p class="gh-empty">No goals in the division yet.</p>';
  return `<section class="gp-card"><h2>${esc(vw.division_name)}</h2>${standings(c, vw, vw.division)}
      <div class="g-caption">${vw.division > 0 ? "Green: promoted. " : "Green: champions. "}${vw.division < vw.tables.length - 1 ? "Red: relegated." : ""}</div></section>
    <section class="gp-card"><h2>Top scorers</h2>${sc}</section>`;
}
function divisionsTab(c, vw) {
  return `<div class="gh-grid">${vw.tables.map((_, d) => `<section class="gp-card"><h2>${esc(vw.divisions[d])}${d === vw.division ? ' <span class="you-pill">You</span>' : ""}</h2>${standings(c, vw, d, true)}</section>`).join("")}</div>`;
}
function careerTab(c, vw) {
  const all = c.history.concat(c.season_over ? [] : [{ season: c.season, club: c.club, div: vw.division, pos: null, apps: c.me.apps, goals: c.me.goals, assists: c.me.assists,
    avg: vw.avg, note: "now", awards: [] }]);
  const tot = all.reduce((a, h) => ({ apps: a.apps + h.apps, goals: a.goals + h.goals, assists: a.assists + h.assists }), { apps: 0, goals: 0, assists: 0 });
  const rows = all.slice().reverse().map((h) => ({ hl: h.note === "now", cells: [h.season, `<span class="teamcell">${Draw.logoTag(h.club, 22)}${nameOf(h.club)}</span>`,
    { text: vw.divisions[h.div], color: "var(--g-muted)" }, h.pos ? ordinal(h.pos) : "–", h.apps, h.goals, h.assists, h.avg ? ratingPill(h.avg) : "–",
    { text: h.note === "now" ? "playing" : [h.note, ...(h.awards || [])].filter(Boolean).join(", ") || "–", color: "var(--g-muted)" }] }));
  const ladder = [["Rookie", 0], ["Pro", 40], ["Star", 120], ["Icon", 250], ["Legend", 450]].map(([n, p]) => `<div class="${c.legend >= p ? "on" : ""}"><b>${n}</b><small>${p} pts</small></div>`).join("");
  const log = c.log.length ? table([{ t: "MD", w: 50 }, { t: "Opponent" }, { t: "Score", w: 80, a: "c" }, { t: "G", w: 40, a: "r" }, { t: "A", w: 40, a: "r" }, { t: "Rating", w: 80, a: "r" }],
    c.log.slice().reverse().map((l) => ({ cells: [l.round, `<span class="teamcell">${Draw.logoTag(l.opp, 20)}${nameOf(l.opp)}${l.home ? "" : ' <small class="g-caption">(away)</small>'}</span>`,
      `${l.gf} – ${l.ga}`, l.goals, l.assists, ratingPill(l.rating)] }))) : '<p class="gh-empty">No matches this season yet.</p>';
  return `<section class="gp-card"><h2>The legend ladder</h2><div class="lg-ladder">${ladder}</div>
      <div class="lg-stats">${stat("Seasons", c.history.length + (c.season_over ? 0 : 1))}${stat("Matches", tot.apps)}${stat("Goals", tot.goals)}${stat("Assists", tot.assists)}${stat("Trophies", c.trophies.length)}</div></section>
    ${c.trophies.length ? `<section class="gp-card"><h2>Trophies</h2><div class="lg-awards">${c.trophies.map((t) => `<span>🏆 ${esc(t.what)} <small>season ${t.season}, ${nameOf(t.club)}</small></span>`).join("")}</div></section>` : ""}
    <section class="gp-card"><h2>Seasons</h2>${table([{ t: "Season", w: 70 }, { t: "Club" }, { t: "Division", w: 150 }, { t: "Pos", w: 60, a: "r" }, { t: "Apps", w: 60, a: "r" },
      { t: "Goals", w: 60, a: "r" }, { t: "Assists", w: 70, a: "r" }, { t: "Rating", w: 80, a: "r" }, { t: "", w: 200 }], rows)}</section>
    <section class="gp-card"><h2>This season, match by match</h2>${log}</section>`;
}
function transfersTab(c, vw) {
  if (c.retired) return '<p class="gh-empty">Retired players get no offers.</p>';
  if (!c.offers.length) return `<section class="gp-card"><h2>Transfers</h2><p class="g-caption">The transfer window opens after matchday 7 and at the end of every
    season. Clubs make offers when you play well (your average rating) and come from the divisions your reputation (${Math.round(c.rep)}) reaches:
    25 for the Third Division, 50 for the Second, 75 for the Top Division.</p></section>`;
  const divs = c.season_over ? (c.next_divisions || c.divisions) : c.divisions;
  return `<section class="gp-card"><h2>${c.window === "end" ? "Offers for next season" : "Mid-season offers"}</h2><div class="lg-offers">${c.offers.map((o) => {
    const t = team(o.club), d = divs.findIndex((ids) => ids.includes(o.club));
    return `<div class="lg-offer" style="--kc:#${t.colors[0]}">${Draw.logoTag(o.club, 64)}<div><b>${esc(t.name)}</b><small>${esc(vw.divisions[Math.max(0, d)])}${t.elo ? " · Elo " + t.elo : ""}</small>
      <small>${o.seasons}-season contract</small></div><button type="button" class="ks-go" data-accept="${esc(o.club)}">Sign</button></div>`;
  }).join("")}</div><div class="gh-acts"><button type="button" class="ks-btn2" id="lg-stay">Stay at ${nameOf(c.club)}</button></div></section>`;
}
