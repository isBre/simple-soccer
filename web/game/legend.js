// The Game (web/game.js has the overview): Become a Legend, a career of one player (soccer/game/career.py; POST /api/game/career).
// #/game/legend/new: your name, face (the picker of season.js), shirt number and signature (on your card only), role, and the world:
// the league teams or 32 random teams made up for the career (five random players each, like a random-teams tournament; registered
// in G.byId while the career is shown). #/game/legend: the hub, a dashboard with the sections Overview (your card with the career's
// numbers on its back, your next match: play it or let the AI play it, the rest of the matchday is simulated; form, table, scorers),
// Table (your division: the top 2 go up, the bottom 2 down), Divisions, Career (seasons, trophies, the legend ladder) and Transfers (the
// offers of an open window). The career is kept in this browser (localStorage "soccer.career"), like a tournament.
import { $, api, dash, esc, fillArt, go, mount, prefs, savePrefs, table, G, wireTabs } from "./core.js";
import { play } from "./match.js";
import { seg } from "./quick.js";
import { showReport } from "./report.js";
import { withTemp } from "./tournament.js";
import { cardRows, stickerCard } from "./card.js";
import { actor, champions, divisionsSection, farewell, formTiles, ladder, matchRow, meColumn, nameOf, newCareer, ordinal, panel, placeNote, poster, randomFace, ratingPill, rowsInto, scorerRows, stat, store, tableRows,
  tableSection, team, divisionZones, wireMe } from "./season.js";

const { load: loadC, save: saveC } = store("soccer.career");
export { loadC };
const ROLES = [["fwd", "Forward"], ["mid", "Midfielder"], ["def", "Defender"]];
export const MINUTES = [1, 2, 3, 5];
const TABS = ["Overview", "Table", "Divisions", "Career", "Transfers"];
const LADDER = [["Rookie", 0], ["Pro", 40], ["Star", 120], ["Icon", 250], ["Legend", 450]];
const REACH = [["Fourth Division", 0], ["Third Division", 25], ["Second Division", 50], ["Top Division", 75]];   // the reputation a division's clubs ask for
const st = { tab: 0 };

// your face: the traits you picked, the shirt of your club
export const youSpec = (you, club) => Draw.faceSpec("you:" + you.name, club ? { c1: club.colors[0], c2: club.colors[1], pattern: club.kit } : { c1: "ffd54a", c2: "1d1d1f" }, you.face || {});
// matches, goals and assists of the whole career, this season too
const totals = (c) => c.history.concat(c.season_over ? [] : [c.me]).reduce((a, h) => ({ apps: a.apps + h.apps, goals: a.goals + h.goals, assists: a.assists + h.assists }), { apps: 0, goals: 0, assists: 0 });
function youCard(c, vw) {
  const club = team(c.club), spec = { ...youSpec(c.you, club), bare: true }, tot = totals(c);
  const back = cardRows([["Matches", tot.apps], ["Goals", tot.goals], ["Assists", tot.assists], ["This season", `${c.me.goals} goal${c.me.goals === 1 ? "" : "s"} in ${c.me.apps}`],
    ["Title", vw.title], ["Seasons", c.history.length + (c.season_over ? 0 : 1)], ["Trophies", c.trophies.length]]);
  return stickerCard({ name: c.you.name, faceHtml: Draw.faceTagSpec(spec, 220, "pc-facecv"), elo: vw.avg != null ? vw.avg.toFixed(1) : null, eloLabel: vw.avg != null ? "avg rating" : "no matches yet",
    number: 0, tag: vw.role, team: club, c1: spec.c1, c2: spec.c2, sign: spec.sign ? c.you.name : "", cls: "mid", back });
}

// ---------- a new career: name, face, role, match length ----------
export function legendNew() {
  const s = { name: prefs.legendName || "", role: prefs.legendRole || "fwd", minutes: MINUTES.includes(prefs.legendMinutes) ? prefs.legendMinutes : 2,
    face: { ...randomFace(), num: prefs.legendNum ?? 10, sign: prefs.legendSign ?? true }, random: !!prefs.legendRandom };
  let redraw = () => {};
  newCareer({ title: "Become a Legend", what: "player", s, save: (n) => { prefs.legendName = n; savePrefs(); }, specOf: (f) => Draw.faceSpec("you", { c1: "ffd54a", c2: "1d1d1f" }, f),
    card: () => ({ tag: ROLES.find((r) => r[0] === s.role)[1], sign: s.face.sign ? s.name.trim() : "" }),
    fields: `<div class="lg-card-opts"><label class="lg-field"><span>Shirt number</span><input id="ln-num" class="pl-q" type="number" inputmode="numeric" min="1" max="99" value="${s.face.num || ""}"></label>
      <label class="lg-check"><input id="ln-sign" type="checkbox" ${s.face.sign ? "checked" : ""}> Sign my card</label></div>`,
    els: [seg("Role", ROLES.map((r) => r[1]), Math.max(0, ROLES.findIndex((r) => r[0] === s.role)), (i) => { s.role = ROLES[i][0]; prefs.legendRole = s.role; savePrefs(); redraw(); }).el,
      seg("Match length (minutes)", MINUTES.map(String), MINUTES.indexOf(s.minutes), (i) => { s.minutes = MINUTES[i]; prefs.legendMinutes = s.minutes; savePrefs(); }).el,
      seg("Teams", ["League teams", "Random teams"], s.random ? 1 : 0, (i) => { s.random = i === 1; prefs.legendRandom = s.random; savePrefs(); },
        "League teams: the 32 strongest of the game, in four divisions by their Elo. Random teams: 32 made up for this career").el],
    wire: (v, card) => {
      redraw = card;
      $("#ln-num", v).oninput = (e) => { const n = Number(e.target.value); s.face.num = Number.isInteger(n) && n >= 1 && n <= 99 ? n : 0; prefs.legendNum = s.face.num; savePrefs(); card(); };
      $("#ln-num", v).onchange = (e) => { e.target.value = s.face.num || ""; };
      $("#ln-sign", v).onchange = (e) => { s.face.sign = e.target.checked; prefs.legendSign = s.face.sign; savePrefs(); card(); };
    },
    begin: async () => {
      const old = loadC();
      if (old && !old.retired && !confirm(`This ends ${old.you.name}'s career (season ${old.season}). Start a new one?`)) return;
      const d = await api("/api/game/career", { action: "new", you: { name: s.name.trim(), face: s.face, role: s.role }, minutes: s.minutes, random: s.random });
      saveC(d.c); st.tab = 0; go("#/game/legend");
    } });
}

// ---------- the hub ----------
export async function legendHub() {
  const c0 = loadC();
  if (!c0) { Nav.set("#/game/legend/new"); return legendNew(); }
  const at = location.hash;
  let d;
  try { d = await api("/api/game/career", { action: "view", c: c0 }); }
  catch (e) { if (location.hash !== at) return; mount(dash("Become a Legend", `<p class="g-error">${esc(e.message)}</p>`)); return; }
  if (location.hash !== at) return;                         // left while it loaded: the page there now stays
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
  Music.play(vw.my_fixture != null && !c.season_over && !c.retired ? "hype" : "menu");
  const isMe = (r) => r.name === c.you.name && r.team === c.club;
  const v = mount(dash("Legend", "", { cls: "th", tab: st.tab, keys: [["← →", "section"], ["Enter", "play"], ["Esc", "menu (saved)"]],
    tabs: TABS.map((x, i) => x + (i === 4 && c.offers.length ? ` <b class="lg-dot">${c.offers.length}</b>` : "")),
    right: `<span class="gp-pill">Season ${c.season} · ${esc(vw.division_name)}</span><a class="ks-btn2" href="#/game/legend/new">New career</a>` }));
  const body = $(".ds-body", v), tab = (i) => { st.tab = (i + TABS.length) % TABS.length; render(c, vw); };
  wireTabs(v, tab);
  [overview, () => tableSection(v, body, c.club, vw, isMe), () => divisionsSection(v, body, c.club, vw), careerTab, transfersTab][st.tab](v, body, c, vw, isMe);
  fillArt(body); wireMe(v);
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
    else if (e.key === "Enter" && !["BUTTON", "A"].includes(document.activeElement?.tagName)) { e.preventDefault(); ($("#lg-play", v) || $("#lg-sim", v))?.click(); }
  };
}

const offersBanner = (c) => (c.offers.length ? `<button type="button" class="lg-banner" id="lg-offers"><b>Transfer window open</b><span>${c.offers.length} offer${c.offers.length > 1 ? "s" : ""} ›</span></button>` : "");
function column(c, vw) {
  const club = team(c.club), rep = Math.round(c.rep);
  return meColumn(youCard(c, vw), club, `${Draw.logoTag(club.id, 28)}<span><b>${esc(club.name)}</b><small>${c.retired ? "retired" : `contract: ${Math.max(0, c.contract)} season${c.contract === 1 ? "" : "s"}`}</small></span>`,
    [{ label: "Reputation", value: rep, text: rep }, { label: vw.title, value: c.legend, max: vw.next_title || c.legend || 1, cls: "gold", text: `${c.legend}${vw.next_title ? " / " + vw.next_title : ""}` }], offersBanner(c));
}
function overview(v, body, c, vw, isMe) {
  if (c.retired) {
    const tot = totals({ ...c, season_over: true });
    body.classList.add("tro-wrap");
    body.innerHTML = farewell({ club: team(c.club), card: youCard(c, vw), kicker: `Retired · ${vw.title}`, title: c.you.name,
      line: `${c.history.length} season${c.history.length === 1 ? "" : "s"} · ${tot.apps} matches · ${tot.goals} goal${tot.goals === 1 ? "" : "s"} · ${tot.assists} assist${tot.assists === 1 ? "" : "s"} · ${c.trophies.length} troph${c.trophies.length === 1 ? "y" : "ies"}`, acts: '<a class="ks-go" href="#/game/legend/new">New career</a>' });
    return;
  }
  body.classList.add("me-grid");
  const rail = `<div class="ds-col">${panel("lg-table", esc(vw.division_name), "P &nbsp; GD &nbsp; Pts", "ov-tall")}${panel("lg-top", "Top scorers")}</div>`;
  if (c.season_over) {
    const e = c.ends || {}, h = c.history[c.history.length - 1] || {};
    const moved = h.note === "promoted" ? `<b class="g-good">Promoted to the ${esc(vw.divisions[Math.max(0, e.div - 1)])}!</b>` : h.note === "relegated" ? `<b class="g-bad">Relegated to the ${esc(vw.divisions[Math.min(3, e.div + 1)])}</b>` : "";
    body.innerHTML = `${column(c, vw)}<section class="gp-card lg-end"><h2>Season ${c.season} is over</h2><div class="ds-grow ds-scroll">
      <p class="lg-big">${Draw.logoTag(h.club, 54)}<span><b>${ordinal(e.pos)}</b> in the ${esc(vw.divisions[e.div])}${moved ? "<br>" + moved : ""}</span></p>
      <div class="ds-kpis">${stat("Matches", h.apps)}${stat("Goals", h.goals)}${stat("Assists", h.assists)}${stat("Avg rating", h.avg ? h.avg.toFixed(2) : "–")}</div>
      ${h.awards?.length ? `<div class="lg-awards">${h.awards.map((a) => `<span>🏆 ${esc(a)}</span>`).join("")}</div>` : ""}<h2 class="ds-h">Champions</h2>${champions(e.champions, vw)}</div>
      <div class="gh-acts"><button type="button" class="ks-btn2" id="lg-retire">Retire</button><button type="button" class="ks-go" id="lg-next">Start season ${c.season + 1}</button></div></section>${rail}`;
  } else {
    const r = c.rounds[c.round_index], i = vw.my_fixture, mine = i != null ? r.fixtures[i] : r.fixtures.find((f) => f.home === c.club || f.away === c.club);
    const others = r.fixtures.filter((f) => f.div === vw.division && f !== mine), log = c.log.slice(-6);
    const acts = i != null ? `<button type="button" class="ks-btn2" id="lg-sim" title="The AI plays your spot">Simulate</button><button type="button" class="ks-go" id="lg-play">Play as ${esc(c.you.name.split(" ")[0])}</button>`
      : vw.pending ? '<button type="button" class="ks-go" id="lg-sim">Play the rest of the matchday</button>' : "";
    body.innerHTML = `${column(c, vw)}<div class="ds-col">${mine ? poster({ f: mine, mine: c.club, kicker: `${vw.round_name} of ${vw.rounds}`, notes: { [mine.home]: placeNote(vw, mine.home), [mine.away]: placeNote(vw, mine.away) }, acts }) : ""}
      <div class="ov-pair${log.length ? "" : " one"}">${log.length ? `<section class="gp-card"><h2>Your form</h2>${formTiles(log)}</section>` : ""}${panel("lg-others", "Other matches", "", "")}</div></div>${rail}`;
    rowsInto(v, "lg-others", others.map((f) => matchRow(f, c.club)), { rowW: 330 });
  }
  const rows = vw.tables[vw.division];
  rowsInto(v, "lg-table", tableRows(rows, c.club, divisionZones(vw, vw.division)), { at: rows.findIndex((x) => x.id === c.club) });
  rowsInto(v, "lg-top", scorerRows(vw.scorers, "goals", isMe), { empty: "No goals yet" });
}
function careerTab(v, body, c, vw) {
  const all = c.history.concat(c.season_over ? [] : [{ season: c.season, club: c.club, div: vw.division, pos: null, apps: c.me.apps, goals: c.me.goals, assists: c.me.assists, avg: vw.avg, note: "now", awards: [] }]);
  const tot = totals(c);
  const rows = all.slice().reverse().map((h) => ({ hl: h.note === "now", cells: [h.season, `<span class="teamcell">${Draw.logoTag(h.club, 22)}${nameOf(h.club)}</span>`,
    { text: vw.divisions[h.div], color: "var(--g-muted)" }, h.pos ? ordinal(h.pos) : "–", h.apps, h.goals, h.assists, h.avg ? ratingPill(h.avg) : "–",
    { text: h.note === "now" ? "playing" : [h.note, ...(h.awards || [])].filter(Boolean).join(", ") || "–", color: "var(--g-muted)" }] }));
  const log = c.log.slice().reverse().map((l) => { const o = l.gf > l.ga ? "w" : l.gf === l.ga ? "d" : "l";
    return `<div class="ds-row"><span class="n">${l.round}</span><span class="wdl ${o}">${o.toUpperCase()}</span>${Draw.logoTag(l.opp, 22)}<span class="t">${nameOf(l.opp)}</span><small>${l.home ? "home" : "away"}</small><b>${l.gf}–${l.ga}</b><small title="Goals and assists">${l.goals} G ${l.assists} A</small>${ratingPill(l.rating)}</div>`; });
  body.classList.add("ca-grid");
  body.innerHTML = `<div class="ds-col"><section class="gp-card"><h2>${esc(vw.title)}<span class="sp"></span><small>${c.legend} points</small></h2>${ladder(LADDER, c.legend)}
      <div class="ds-kpis">${stat("Seasons", c.history.length + (c.season_over ? 0 : 1))}${stat("Matches", tot.apps)}${stat("Goals", tot.goals)}${stat("Assists", tot.assists)}${stat("Trophies", c.trophies.length)}</div></section>
      <section class="gp-card ds-grow"><h2>Seasons</h2><div class="ds-grow ds-scroll">${table([{ t: "#", w: 40 }, { t: "Club" }, { t: "Division", w: 136 }, { t: "Pos", w: 48, a: "r" }, { t: "Apps", w: 50, a: "r" },
        { t: "Goals", w: 54, a: "r" }, { t: "Assists", w: 62, a: "r" }, { t: "Rating", w: 64, a: "r" }, { t: "", w: 150 }], rows)}</div></section>
      ${c.trophies.length ? `<section class="gp-card"><h2>Trophies</h2><div class="lg-awards">${c.trophies.map((t) => `<span>🏆 ${esc(t.what)} <small>season ${t.season}, ${nameOf(t.club)}</small></span>`).join("")}</div></section>` : ""}</div>
    ${panel("lg-log", "This season, match by match", "", "")}`;
  rowsInto(v, "lg-log", log, { row: 38, empty: "No matches this season yet" });
}
function transfersTab(v, body, c, vw) {
  const rep = Math.round(c.rep);
  const reach = `<section class="gp-card"><h2>Your reputation: ${rep}<span class="sp"></span><small>It decides which clubs call you</small></h2><div class="lg-ladder four">${REACH.map(([n, p]) => `<div class="${rep >= p ? "on" : ""}"><b>${n}</b><small>from ${p}</small></div>`).join("")}</div></section>`;
  body.classList.add("tr-grid");
  if (c.retired || !c.offers.length) {
    body.innerHTML = `${reach}<section class="gp-card"><h2>Offers</h2><div class="ds-empty">${c.retired ? "Your career is over" : "<b>The transfer window is closed</b>It opens after matchday 7 and at the end of the season"}</div></section>`;
    return;
  }
  const divs = c.season_over ? (c.next_divisions || c.divisions) : c.divisions;
  body.innerHTML = `${reach}<section class="gp-card"><h2>${c.window === "end" ? "Offers for next season" : "Mid-season offers"}</h2><div class="lg-offers ds-grow ds-scroll">${c.offers.map((o) => {
    const t = team(o.club), d = divs.findIndex((ids) => ids.includes(o.club));
    return `<div class="lg-offer" style="--kc:#${t.colors[0]}">${Draw.logoTag(o.club, 96)}<b>${esc(t.name)}</b><small>${esc(vw.divisions[Math.max(0, d)])}${t.elo ? " · Elo " + t.elo : ""}</small>
      <small>${o.seasons}-season contract</small><button type="button" class="ks-go" data-accept="${esc(o.club)}">Sign</button></div>`;
  }).join("")}</div><div class="gh-acts"><button type="button" class="ks-btn2" id="lg-stay">Stay at ${nameOf(c.club)}</button></div></section>`;
}
