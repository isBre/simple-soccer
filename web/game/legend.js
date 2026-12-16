// The Game (web/game.js has the overview): Become a Legend, a career of one player (soccer/game/career.py; POST /api/game/career).
// #/game/legend/new: your name, face (the picker of season.js), shirt number and signature (on your card only), role, and the world:
// the league teams or 32 random teams made up for the career (five random players each, like a random-teams tournament; registered
// in G.byId while the career is shown). #/game/legend: the hub, your card (card.js, the career's numbers on its back) and club on top,
// tabs: Match day (play your match or let the AI play it; the rest of the matchday is simulated), Table (your division: the top 2 go
// up, the bottom 2 down), Divisions, Career (seasons, trophies, the legend ladder), Transfers (the offers of an open window).
// The career is kept in this browser (localStorage "soccer.career"), like a tournament.
import { $, G, api, esc, fillArt, go, mount, prefs, savePrefs, shell, table } from "./core.js";
import { play } from "./match.js";
import { seg } from "./quick.js";
import { showReport } from "./report.js";
import { withTemp } from "./tournament.js";
import { cardRows, stickerCard, wireCard } from "./card.js";
import { actor, champions, divisionsGrid, facePicker, fixtureLine, nameOf, ordinal, randomFace, ratingPill, standings, stat, store, team, zoneCaption } from "./season.js";

const { load: loadC, save: saveC } = store("soccer.career");
export { loadC };
const ROLES = [["fwd", "Forward"], ["mid", "Midfielder"], ["def", "Defender"]];
export const MINUTES = [1, 2, 3, 5];
const TABS = ["Match day", "Table", "Divisions", "Career", "Transfers"];
const st = { tab: 0 };

// your face: the traits you picked, the shirt of your club
export const youSpec = (you, club) => Draw.faceSpec("you:" + you.name, club ? { c1: club.colors[0], c2: club.colors[1], pattern: club.kit } : { c1: "ffd54a", c2: "1d1d1f" }, you.face || {});
// matches, goals and assists of the whole career, this season too
const totals = (c) => c.history.concat(c.season_over ? [] : [c.me]).reduce((a, h) => ({ apps: a.apps + h.apps, goals: a.goals + h.goals, assists: a.assists + h.assists }), { apps: 0, goals: 0, assists: 0 });
function youCard(c, vw) {
  const club = team(c.club), spec = { ...youSpec(c.you, club), bare: true }, tot = totals(c);
  const back = cardRows([["Matches", tot.apps], ["Goals", tot.goals], ["Assists", tot.assists], ["This season", `${c.me.goals} goal${c.me.goals === 1 ? "" : "s"} in ${c.me.apps}`],
    ["Title", vw.title], ["Seasons", c.history.length + (c.season_over ? 0 : 1)], ["Trophies", c.trophies.length]]);
  return stickerCard({ name: c.you.name, faceHtml: Draw.faceTagSpec(spec, 190, "pc-facecv"), elo: vw.avg != null ? vw.avg.toFixed(1) : null, eloLabel: vw.avg != null ? "avg rating" : "no matches yet",
    number: 0, tag: vw.role, team: club, c1: spec.c1, c2: spec.c2, sign: spec.sign ? c.you.name : "", cls: "mid", back });
}

// ---------- a new career: name, face, role, match length ----------
export function legendNew() {
  const s = { name: prefs.legendName || "", role: prefs.legendRole || "fwd", minutes: MINUTES.includes(prefs.legendMinutes) ? prefs.legendMinutes : 2,
    face: { ...randomFace(), num: prefs.legendNum ?? 10, sign: prefs.legendSign ?? true }, random: !!prefs.legendRandom };
  const v = mount(shell(`<div class="lg-new">
      <div class="lg-new-card" id="ln-card"></div>
      <section class="gp-card lg-new-form"><div class="gp-pill">Become a Legend</div><h1 class="gt-name">Your player</h1>
        <p class="g-caption">You play one player, in your club's line-up, for season after season: four divisions, promotion and relegation,
        transfer offers when you play well. You start at a small club of the Fourth Division.</p>
        <label class="lg-field"><span>Name</span><input id="ln-name" class="pl-q" maxlength="32" placeholder="Your player's name" value="${esc(s.name)}"></label>
        <div class="lg-field"><span>Face</span><div class="lg-traits" id="ln-traits"></div><button type="button" class="ks-btn2" id="ln-roll">↻ Another face</button></div>
        <div class="lg-card-opts"><label class="lg-field"><span>Shirt number (1 to 99, on your card)</span><input id="ln-num" class="pl-q" type="number" inputmode="numeric" min="1" max="99" value="${s.face.num || ""}"></label>
          <label class="lg-check"><input id="ln-sign" type="checkbox" ${s.face.sign ? "checked" : ""}> Sign my card</label></div>
        <div id="ln-segs" class="lg-segs"></div>
        <div class="gn-foot"><span class="g-caption" id="ln-err"></span><button type="button" class="ks-go" id="ln-go">Start my career</button></div>
      </section></div>`, [["Enter", "start"], ["Esc", "menu"]]));
  const specOf = (f) => Draw.faceSpec("you", { c1: "ffd54a", c2: "1d1d1f" }, f);
  const card = () => {
    const spec = { ...specOf(s.face), bare: true };
    $("#ln-card", v).innerHTML = stickerCard({ name: s.name || "Your Name", faceHtml: Draw.faceTagSpec(spec, 264, "pc-facecv"), elo: null, eloLabel: "a new career", number: 0,
      tag: ROLES.find((r) => r[0] === s.role)[1], c1: spec.c1, c2: spec.c2, sign: s.face.sign ? s.name.trim() : "" });
    fillArt($("#ln-card", v)); wireCard($("#ln-card .pc", v));
  };
  $("#ln-name", v).oninput = (e) => { s.name = e.target.value; prefs.legendName = s.name; savePrefs(); card(); };
  $("#ln-roll", v).onclick = () => { s.face = { ...randomFace(), num: s.face.num, sign: s.face.sign }; card(); picks(); };
  $("#ln-num", v).oninput = (e) => { const n = Number(e.target.value); s.face.num = Number.isInteger(n) && n >= 1 && n <= 99 ? n : 0; prefs.legendNum = s.face.num; savePrefs(); card(); };
  $("#ln-num", v).onchange = (e) => { e.target.value = s.face.num || ""; };
  $("#ln-sign", v).onchange = (e) => { s.face.sign = e.target.checked; prefs.legendSign = s.face.sign; savePrefs(); card(); };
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
  const picks = facePicker($("#ln-traits", v), s, specOf, card);
  card();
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
const act = actor("/api/game/career", saveC, "#/game/legend", (c, vw) => render(c, vw));
async function playMine(c) {
  if (G.busy) return;
  let fx;
  try { fx = await api("/api/game/career", { action: "fixture", c }); } catch (e) { alert(e.message); return; }
  play({ setup: { ...fx.setup, record: !!prefs.record }, quit: () => go("#/game/legend"), done: async (res) => {
    try { const d = await api("/api/game/career", { action: "record", c, index: fx.index, result: res }); saveC(d.c); }
    catch (e) { alert("The result could not be recorded: " + e.message); }
    res.face = youSpec(c.you, team(c.club));                       // your card in the report
    showReport(res, "#/game/legend");
  } });
}
function render(c, vw) {
  withTemp(vw);
  const club = team(c.club), div = vw.division, rep = Math.round(c.rep);
  const [ladderNow, ladderNext] = [c.legend, vw.next_title];
  const tabs = TABS.map((x, i) => `<button type="button" role="tab" data-tab="${i}" class="${i === st.tab ? "on" : ""}" aria-selected="${i === st.tab}">${x}${i === 4 && c.offers.length ? ` <b class="lg-dot">${c.offers.length}</b>` : ""}</button>`).join("");
  const v = mount(shell(`<section class="gp-hero row lg-head" style="--kc:#${club.colors[0]}"><div class="ks-mark" aria-hidden="true"></div>
      ${youCard(c, vw)}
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
  wireCard($(".lg-head .pc", v));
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
      <h2>Champions</h2>${champions(e.champions, vw)}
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
    <section class="gp-card"><h2>${esc(vw.division_name)} · ${esc(r.name)}</h2><div class="gf-list">${r.fixtures.filter((f) => f.div === vw.division).map((f) => fixtureLine(c.club, f)).join("")}</div></section>`;
}
function tableTab(c, vw) {
  const sc = vw.scorers.length ? table([{ t: "#", w: 36 }, { t: "Player" }, { t: "Team" }, { t: "Goals", w: 70, a: "r" }],
    vw.scorers.map((s, k) => ({ hl: s.name === c.you.name && s.team === c.club, cells: [{ text: k + 1, color: "var(--g-muted)" }, esc(s.name), `<span class="teamcell">${Draw.logoTag(s.team, 20)}${nameOf(s.team)}</span>`, { text: s.goals, bold: true }] })))
    : '<p class="gh-empty">No goals in the division yet.</p>';
  return `<section class="gp-card"><h2>${esc(vw.division_name)}</h2>${standings(c.club, vw, vw.division)}
      <div class="g-caption">${zoneCaption(vw)}</div></section>
    <section class="gp-card"><h2>Top scorers</h2>${sc}</section>`;
}
const divisionsTab = (c, vw) => divisionsGrid(c.club, vw);
function careerTab(c, vw) {
  const all = c.history.concat(c.season_over ? [] : [{ season: c.season, club: c.club, div: vw.division, pos: null, apps: c.me.apps, goals: c.me.goals, assists: c.me.assists,
    avg: vw.avg, note: "now", awards: [] }]);
  const tot = totals(c);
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
