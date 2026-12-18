// The Game (web/game.js has the overview): new tournament and the tournament hub. A tournament is of league teams or of random
// teams made up for it (web/backend/api.py random_teams: kept in the tournament, registered in G.byId while it is shown), with one
// leg or home and away (two legs: soccer/game/tournament.py). Starting a new one replaces the saved one (after asking).
// New tournament: your team with its five cards, a picture of the draw that follows the settings, the settings. The hub: Overview (the
// next match as a poster, the bracket or your table, the top scorers, the round's other matches), Bracket / Tables, Results, Players; a
// finished tournament opens on the champion's trophy screen. The overview's pieces are season.js's, shared with the two careers.
import { $, CHEV, CONTROLS, G, api, btn, dash, eloText, esc, fillArt, go, leagueTeams, loadT, mount, overlay, pitchOf, prefs, savePrefs, saveT, wireTabs } from "./core.js";
import { play } from "./match.js";
import { menu } from "./menu.js";
import { cardRow } from "./players.js";
import { SIZES, listPick, playControls, prefIdx, seg } from "./quick.js";
import { showReport } from "./report.js";
import { fullTable, matchRow, nameOf, ordinal, panel, poster, rowsInto, scorerRows, tableRows, team as teamOf, trophy } from "./season.js";

export const FORMATS = ["League", "Knockout", "Groups + knockout"];
const pow2 = (n) => n >= 4 && (n & (n - 1)) === 0;
const pitchName = (p) => p.name.replace(/ \(.*\)$/, "");
// the made-up teams of a tournament (view.temp) become teams of the page: crests, names and the match report find them
export function withTemp(vw) { for (const [id, info] of Object.entries(vw?.temp || {})) G.byId[id] = info; }

// ---------- the knockout as a bracket ----------
// a column per round: { name, ties: [{ a, b, sa, sb, w }] } with team ids ("" = not known yet) and the goals of both legs. `count`: the
// teams that enter it; rounds not drawn yet are filled with the winners known so far
function bracketOf(t) {
  const n = t.format === 1 ? t.team_ids.length : t.format === 2 ? 4 : 0, cols = [];
  if (!n) return cols;
  const drawn = t.rounds.filter((r) => r.stage === "ko").map((r) => {
    const by = new Map();
    r.fixtures.forEach((f, i) => { const k = f.tie ?? i; by.set(k, [...(by.get(k) || []), f]); });
    return [...by.values()].map((fs) => {
      const f1 = fs[0], goals = (id) => fs.filter((f) => f.played && f.leg !== 0).reduce((s, f) => s + (f.home === id ? f.hg : f.ag), 0);
      return { a: f1.home, b: f1.away, on: fs.some((f) => f.played), sa: goals(f1.home), sb: goals(f1.away), w: fs.length === 1 && f1.leg == null ? f1.winner : "" };
    });
  });
  for (let k = 0, m = n / 2; m >= 1; k++, m /= 2) {
    const name = { 1: "Final", 2: "Semi-finals", 4: "Quarter-finals" }[m] || `Round of ${m * 2}`;
    const prev = cols[k - 1]?.ties, ties = drawn[k] || Array.from({ length: m }, (_, i) => ({ a: prev?.[2 * i]?.w || "", b: prev?.[2 * i + 1]?.w || "", on: false, w: "" }));
    if (drawn[k] && prev) prev.forEach((x, i) => { const y = ties[Math.floor(i / 2)]; x.w = i % 2 ? y.b : y.a; });    // two legs: who went through
    cols.push({ name, ties });
  }
  const last = cols[cols.length - 1].ties[0];
  if (t.finished) last.w = t.champion;
  return cols;
}
const slotText = (t, k, i, side) => (t.format === 2 && k === 0 ? [["A1", "B2"], ["B1", "A2"]][i][side] : "?");
// from: the first column shown; mine: only the 4 ties of it that your team is in and what follows from them (a wide first round)
function bracketHtml(t, cols, from = 0, mine = false) {
  const at = mine ? Math.max(0, Math.floor(cols[from].ties.findIndex((x) => x.a === t.user_team || x.b === t.user_team) / 4)) : 0;
  const part = mine ? cols.slice(from, from + 3).map((c, j) => ({ name: c.name, ties: c.ties.slice((4 >> j) * at, (4 >> j) * (at + 1)) })) : cols.slice(from);
  const row = (x, side, k, i) => { const id = side ? x.b : x.a, s = side ? x.sb : x.sa;
    return `<div class="bk-t${id && id === t.user_team ? " me" : ""}${x.w && id === x.w ? " won" : x.w ? " out" : ""}">${id ? Draw.logoTag(id, 20) : '<i class="bk-q">?</i>'}<span>${id ? nameOf(id) : slotText(t, k, i, side)}</span><b>${x.on ? s : ""}</b></div>`; };
  return `<div class="bk" style="--n:${part.length}">${part.map((c, j) => `<div class="bk-col"><small>${c.name}</small><div>${c.ties.map((x, i) => `<div class="bk-tie${j ? " in" : ""}">${row(x, 0, from + j, i)}${row(x, 1, from + j, i)}</div>`).join("")}</div></div>`).join("")}</div>`;
}

// ---------- new tournament ----------
// the draw before it is made: your crest, and a "?" for everybody who is still in the hat
function drawPicture(fmt, n, you, legs) {
  const L = legs ? 2 : 1, me = `<span class="dr-s me" title="${esc(you.name)}">${Draw.logoTag(you.id, 34)}</span>`, q = '<span class="dr-s">?</span>';
  const shields = (k, mine) => (mine ? me : "") + q.repeat(k - (mine ? 1 : 0));
  const rounds = Math.round(Math.log2(n)), half = n / 2, fact = (a, b) => `<div class="dr-f"><b>${a}</b><small>${b}</small></div>`;
  if (fmt === 0) { const days = (n % 2 ? n : n - 1) * L;
    return [`<div class="dr-league">${shields(n, true)}</div>`, fact(days, "Matchdays") + fact((n - 1) * L, "Your matches") + fact((n * (n - 1) * L) / 2, "Matches")]; }
  const ko = (first, own) => { let out = "";
    for (let m = first / 2, k = 0; m >= 1; m /= 2, k++) out += `<div class="dr-col"><small>${{ 1: "Final", 2: "Semis", 4: "Quarters" }[m] || "Last " + m * 2}</small><div>${Array.from({ length: m }, (_, i) => `<span class="dr-tie">${own && !k && !i ? me : q}${q}</span>`).join("")}</div></div>`;
    return `${out}<div class="dr-cup" aria-hidden="true">${CUP}</div>`; };
  if (fmt === 1) return [`<div class="dr-ko" style="--k:${n / 2}">${ko(n, true)}</div>`, fact(rounds, "Rounds") + fact(`${L}–${rounds * L}`, "Your matches") + fact((n - 1) * (L === 2 ? 2 : 1), "Matches")];
  const g = (half - 1) * L;
  return [`<div class="dr-ko" style="--k:4"><div class="dr-groups" style="--g:${Math.min(4, half)}">${["A", "B"].map((x, i) => `<div><small>Group ${x}</small><div>${shields(half, i === 0)}</div></div>`).join("")}</div>${ko(4, false)}</div>`,
    fact(g, "Group matches") + fact(`${g}–${g + 2 * L}`, "Your matches") + fact("2", "Go through per group")];
}
const CUP = '<svg width="54" height="60" viewBox="0 0 54 60"><path d="M14 4h26v16c0 10-6 17-13 17S14 30 14 20z" fill="#ffd54a"/><path d="M14 9H5c0 10 4 15 11 16M40 9h9c0 10-4 15-11 16" fill="none" stroke="#d9a528" stroke-width="4"/><path d="M24 36h6v9h-6z" fill="#d9a528"/><path d="M15 45h24v9H15z" fill="#ffd54a"/></svg>';
export function tourNew() {
  const C = G.cat, P = C.pitches, L = C.leagues;
  const pools = L.map((l) => ({ label: l.name, id: l.id, teams: leagueTeams(l.id) })).concat([{ label: "All leagues", id: "all", teams: C.teams }]);
  let li = 0, fmt = 2, counts = [];
  const firstUser = G.byId[(prefs.sides || [])[0]];
  if (firstUser) li = Math.max(0, L.findIndex((l) => l.id === firstUser.league));
  const was = Nav.kept();                                              // back from a player's page: the choices as they were left
  if (was) ({ li, fmt } = was);
  let team = was ? was.team : pools[li].teams.includes(firstUser) ? firstUser : pools[li].teams[0];
  let pi = Math.max(0, P.findIndex((p) => p.id === (prefs.pitch || "arena")));
  let rnd = !!prefs.tourRandom, legs = prefs.tourLegs === 2 ? 1 : 0, draft = was ? was.draft : null, drafting = 0;   // draft: {team (dict), info}
  if (draft) G.byId[draft.info.id] = draft.info;
  const v = mount(dash("New tournament", `<section class="tn-team" id="n-hero" data-pad="x" data-pad-first tabindex="0" aria-label="Your team (← →)"><span class="po-mark"></span><div class="tn-id"><button type="button" class="ks-chev" data-d="-1" aria-label="Previous team" tabindex="-1">${CHEV(-1)}</button>
        <span class="tn-crest"></span><div><b class="tn-name"></b><small class="tn-elo"></small></div><button type="button" class="ks-chev" data-d="1" aria-label="Next team" tabindex="-1">${CHEV(1)}</button></div><div class="tn-cards" id="n-cards"></div></section>
      <section class="gp-card tn-draw"><h2>The draw<span class="sp"></span></h2><div class="ds-grow" id="n-draw"></div><div class="dr-facts" id="n-facts"></div></section>
      <section class="gp-card gn-form tn-form"><div class="gn-fields ds-grow ds-scroll" id="n-form"></div><button type="button" class="ks-go pz-go" id="n-go">Draw and start</button></section>`,
    { cls: "tn", keys: [["← →", "your team"], ["R", "random team"], ["Enter", "start"], ["Esc", "menu"]] }));
  $(".ds-body", v).classList.add("tn-grid");
  const hero = $("#n-hero", v), form = $("#n-form", v);
  const lg = listPick(pools.map((p) => ({ label: p.label, count: p.teams.length })), li, (k) => { li = k; team = pools[li].teams[0]; onPool(); });
  const fmtSeg = seg("Format", FORMATS, fmt, (i) => { fmt = i; picture(); });
  const srcSeg = seg("Teams", ["League teams", "Random teams"], rnd ? 1 : 0, (i) => { rnd = i === 1; prefs.tourRandom = rnd; savePrefs(); onPool(); });
  const legSeg = seg("Legs", ["One leg", "Home and away"], legs, (i) => { legs = i; prefs.tourLegs = i ? 2 : 1; savePrefs(); picture(); });
  let countSeg = null;
  const countWrap = document.createElement("div");
  const pitchSeg = seg("Pitch", P.map((p) => p.name), pi, (i) => { pi = i; prefs.pitch = P[i].id; savePrefs(); sizeSeg.set(Math.max(1, Math.min(5, P[i].recommended)) - 1); if (rnd) redraft(); });
  const sizeSeg = seg("Players", SIZES.map((n) => `${n}v${n}`), was ? was.size : prefIdx("size", Math.max(1, Math.min(5, P[pi].recommended)) - 1, 5), () => { if (rnd) redraft(); });
  const minSeg = seg("Minutes", ["1", "2", "3"], was ? was.min : Math.min(2, prefIdx("minutes", 2, 3)), () => {});
  const row = (label, el) => { const r = document.createElement("div"); r.className = "gn-row"; r.innerHTML = `<span class="gn-l">${esc(label)}</span>`; r.append(el); return r; };
  const lgRow = row("League", lg.el);
  const last = document.createElement("div"); last.className = "tn-pair"; last.append(sizeSeg.el, minSeg.el);
  form.append(srcSeg.el, lgRow, countWrap, fmtSeg.el, legSeg.el, pitchSeg.el, last);
  const count = () => counts[countSeg.get()], mine = () => (rnd ? draft?.info : team);
  function syncFormat() {
    const ok = pow2(count());
    if (!ok) { fmt = 0; fmtSeg.set(0); }
    fmtSeg.disable(ok ? new Set() : new Set([1, 2]));
    picture();
  }
  function picture() {
    if (!mine() || !countSeg) return;
    const [html, facts] = drawPicture(fmt, count(), mine(), legs), el = $("#n-draw", v);
    el.innerHTML = html; $("#n-facts", v).innerHTML = facts; fillArt(el);
  }
  function onPool() {
    lgRow.style.display = rnd ? "none" : "";
    const n = rnd ? 16 : pools[li].teams.length;
    counts = rnd ? [4, 6, 8, 12, 16] : [4, 8, 16].filter((c) => c < n).concat([n]);
    const def = Math.max(0, counts.indexOf(8)) || counts.length - 1;
    countSeg = seg("How many teams", counts.map((c, i) => (i === counts.length - 1 && !rnd ? `All ${c}` : String(c))), counts.includes(8) ? counts.indexOf(8) : def, () => syncFormat());
    countWrap.replaceChildren(countSeg.el);
    if (rnd && !draft) redraft(); else paint();
    syncFormat();
  }
  // random teams: your team is drafted by the server (R, ← → or a size it cannot play: another one)
  async function redraft() {
    const k = ++drafting;
    try {
      const r = await api("/api/game/tournament", { action: "draft", size: SIZES[sizeSeg.get()] });
      if (k !== drafting || !hero.isConnected) return;
      draft = r; G.byId[r.info.id] = r.info; paint(true);
    } catch (e) { $(".tn-elo", hero).textContent = "No random team: " + e.message; }
  }
  function paint(deal = false) {
    const t = mine();
    if (!t) return;
    hero.style.setProperty("--kc", "#" + t.colors[0]);
    $(".po-mark", hero).replaceChildren(Draw.logoCanvas(t.logo, 420));
    $(".tn-crest", hero).replaceChildren(Draw.logoCanvas(t.logo, 84));
    $(".tn-name", hero).textContent = t.name;
    $(".tn-elo", hero).textContent = rnd ? "Made for this tournament" : `${t.league_name} · ${eloText(t)}`;
    const cards = $("#n-cards", hero);
    cards.innerHTML = cardRow(t.lineup, () => "", { team: t, deal }, deal ? "deal" : "");
    [...cards.querySelectorAll(".cr-c")].forEach((c, i) => c.style.setProperty("--i", i));
    fillArt(cards); picture();
  }
  function step(d) { if (rnd) return redraft(); const list = pools[li].teams, k = list.indexOf(team); team = list[(k + d + list.length) % list.length]; paint(); }
  function randomTeam() {                                           // R: a random team of the chosen league (or of every league)
    if (rnd) return redraft();
    const list = pools[li].teams.filter((x) => x !== team);
    if (list.length) { team = list[Math.floor(Math.random() * list.length)]; paint(); }
  }
  for (const b of hero.querySelectorAll(".ks-chev")) { b.onmousedown = (e) => e.preventDefault(); b.addEventListener("click", () => step(Number(b.dataset.d))); }
  async function start() {
    if (G.busy || (rnd && !draft)) return;
    const old = loadT();
    if (old && !old.finished && !confirm(`This ends your saved tournament (${old.title}). Start a new one?`)) return;
    G.busy = true;
    try {
      const d = await api("/api/game/tournament", { action: "new", league: pools[li].id, user: team.id, count: count(), format: fmt, pitch: P[pi].id,
        size: SIZES[sizeSeg.get()], duration: (minSeg.get() + 1) * 60, legs: legs ? 2 : 1, random: rnd, draft: rnd ? draft.team : null });
      withTemp(d.view); saveT(d.t); G.tab = 0; go("#/game/tournament");
    } catch (e) { alert("The tournament could not be created: " + e.message); }
    finally { G.busy = false; }
  }
  onPool();
  if (was) { countSeg.set(was.count); fmt = was.fmt; fmtSeg.set(fmt); syncFormat(); }
  Nav.keep({ get li() { return li; }, get fmt() { return fmt; }, get team() { return team; }, get draft() { return draft; }, get count() { return countSeg.get(); }, get size() { return sizeSeg.get(); }, get min() { return minSeg.get(); } });
  $("#n-go", v).onclick = start;
  G.padHints = { lr: "your team", more: [["Y", "random team"]] };
  G.keyHandler = (e, down) => {
    if (!down) return;
    const inForm = e.padIndex == null && document.activeElement?.closest?.(".gn-form");     // a controller: ← → are LB / RB, Enter is Start
    if (e.padIndex != null && e.key === "Enter" && document.activeElement === hero) { e.preventDefault(); $("#n-go", v).focus(); return; }   // A on your team: on to the button
    if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !inForm) { e.preventDefault(); step(e.key === "ArrowLeft" ? -1 : 1); }
    else if (e.repeat) return;
    else if (e.key === "Escape") go("#/game");
    else if (e.key === "r" || e.key === "R") randomTeam();
    else if (e.key === "Enter" && !(inForm && document.activeElement.tagName === "BUTTON")) { e.preventDefault(); start(); }
  };
}

// ---------- tournament hub ----------
export async function tourHub() {
  const t0 = loadT();
  if (!t0) { Nav.set("#/game"); return menu(); }
  const at = location.hash;
  let d;
  try { d = await api("/api/game/tournament", { action: "view", t: t0 }); }
  catch (e) { if (location.hash !== at) return; mount(dash("Tournament", `<p class="g-error">${esc(e.message)}</p>`)); return; }
  if (location.hash !== at) return;                         // left while it loaded: the page there now stays
  renderHub(d.t, d.view);
  const vw = d.view;
  if (!vw.finished && vw.user_fixture === null && !vw.eliminated && vw.pending > 0) simulateRound(d.t);   // the rest of the round after the player's match
}
// where a team stands: "2nd · 6 pts" in its table, "" in a knockout
function noteOf(t, vw, id) {
  if (t.rounds[Math.min(t.round_index, t.rounds.length - 1)].stage === "ko") return "";
  for (const tb of vw.tables) { const k = tb.rows.findIndex((r) => r.id === id); if (k >= 0) return `${tb.title ? tb.title + ", " : ""}${ordinal(k + 1)} · ${tb.rows[k].pts} pts`; }
  return "";
}
export function renderHub(t, vw) {
  withTemp(vw);
  Music.play(!vw.finished && vw.user_fixture !== null ? "hype" : "menu");
  const cols = bracketOf(t), me = t.user_team, tabs = ["Overview", t.format === 1 ? "Bracket" : t.format === 2 ? "Groups and bracket" : "Table", "Results", "Players"];
  if (!(G.tab >= 0 && G.tab < tabs.length)) G.tab = 0;
  const v = mount(dash("Tournament", "", { tabs, tab: G.tab, cls: "th", keys: [["← →", "section"], ["Esc", "menu (saved)"]],
    right: `<span class="gp-pill">${esc(pitchName(pitchOf(t.pitch_id)))} · ${t.team_size}v${t.team_size} · ${Math.round(t.duration / 60)} min${t.legs === 2 ? " · two legs" : ""}</span><a class="ks-btn2" href="#/game/tournament/new">New tournament</a>` }));
  const tab = (i) => { G.tab = (i + tabs.length) % tabs.length; renderHub(t, vw); }, body = $(".ds-body", v);
  wireTabs(v, tab);
  [overview, tablesTab, resultsTab, playersTab][G.tab](body, t, vw, cols);
  fillArt(body);
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    if (e.key === "Escape") go("#/game");
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); tab(G.tab + (e.key === "ArrowLeft" ? -1 : 1)); }
    else if (e.key === "Enter" && !["BUTTON", "A"].includes(document.activeElement?.tagName)) { e.preventDefault(); ($("#h-play", v) || $("#h-sim", v))?.click(); }
  };

  function overview() {
    if (vw.finished) {
      const won = t.champion === me, path = t.rounds.flatMap((r) => r.fixtures.filter((f) => f.played && (f.home === t.champion || f.away === t.champion)));
      const w = path.filter((f) => (f.home === t.champion ? f.hg > f.ag : f.ag > f.hg) || f.winner === t.champion).length, gf = path.reduce((s, f) => s + (f.home === t.champion ? f.hg : f.ag), 0), ga = path.reduce((s, f) => s + (f.home === t.champion ? f.ag : f.hg), 0);
      body.classList.add("tro-wrap");
      body.innerHTML = trophy({ id: t.champion, kicker: won ? "You won the tournament" : "Champions", title: teamOf(t.champion).name, line: `${path.length} matches, ${w} won · ${gf}–${ga} goals`,
        acts: '<button type="button" class="ks-btn2" id="h-done">Menu</button><a class="ks-go" href="#/game/tournament/new">New tournament</a>' });
      $("#h-done", v).onclick = () => go("#/game");
      return;
    }
    const r = t.rounds[Math.min(t.round_index, t.rounds.length - 1)], at = vw.user_fixture, ko = r.stage === "ko";
    const f = at !== null ? r.fixtures[at] : r.fixtures.find((x) => x.home === me || x.away === me) || r.fixtures.find((x) => !x.played) || r.fixtures[0];
    const others = r.fixtures.filter((x) => x !== f), legText = f.leg === 1 ? "1st leg" : f.leg === 2 ? "2nd leg" : f.leg === 0 ? "Replay, golden goal" : "";
    const first = f.leg === 2 ? r.fixtures.find((x) => x.tie === f.tie && x.leg === 1) : null;
    const acts = at !== null ? '<div class="po-opts" id="h-opts"></div><button type="button" class="ks-btn2" id="h-sim">Simulate round</button><button type="button" class="ks-go" id="h-play">Play my match</button>'
      : `${vw.eliminated ? '<span class="g-bad">You are out</span>' : ""}<button type="button" class="ks-go" id="h-sim">Simulate round</button>`;
    const mineTable = Math.max(0, vw.tables.findIndex((tb) => tb.rows.some((x) => x.id === me))), tb = vw.tables[mineTable];
    const showBracket = ko || !tb, live = ko ? t.rounds.slice(0, t.round_index).filter((x) => x.stage === "ko").length : 0;
    body.classList.add("ov-grid");
    body.innerHTML = `<div class="ds-col">${poster({ f, mine: me, kicker: vw.round_name, notes: { [f.home]: noteOf(t, vw, f.home), [f.away]: noteOf(t, vw, f.away) }, acts,
        under: [legText, first?.played ? `first leg ${first.ag}–${first.hg}` : ""].filter(Boolean).map((x) => `<small>${x}</small>`).join("") })}
        ${others.length ? panel("h-others", t.legs === 2 && ko ? "This round" : "Other matches", esc(vw.round_name), "ov-low") : ""}</div>
      <div class="ds-col">${showBracket ? `<section class="gp-card ov-tall"><h2>${cols.length - live > 3 ? "Your part of the bracket" : "Bracket"}</h2><div class="ds-grow">${cols.length - live > 3 ? bracketHtml(t, cols, live, true) : bracketHtml(t, cols, Math.max(0, cols.length - 3))}</div></section>` : panel("h-table", esc(tb.title || "Table"), "P &nbsp; GD &nbsp; Pts", "ov-tall")}
        ${panel("h-top", "Top scorers", "", "ds-grow")}</div>`;
    if (others.length) rowsInto(v, "h-others", others.map((x) => matchRow(x, me)), { rowW: 330 });
    if (!showBracket) rowsInto(v, "h-table", tableRows(tb.rows, me, { zone: (k) => k < tb.qualify }), { at: tb.rows.findIndex((x) => x.id === me) });
    rowsInto(v, "h-top", scorerRows(vw.top.goals || [], "goals", (x) => x.team === me), { empty: "No goals yet" });
    const opts = $("#h-opts", v);
    if (opts) { const pc = playControls(); opts.append(...pc.els); pc.sync(); }
    $("#h-play", v)?.addEventListener("click", () => playUser(t));
    $("#h-sim", v)?.addEventListener("click", () => simulateRound(t));
  }
  function tablesTab() {
    body.classList.add(t.format === 2 ? "tb-groups" : "tb-one");
    const tbl = vw.tables.map((tb, k) => `<section class="gp-card"><h2>${esc(tb.title || "Table")}<span class="sp"></span>${vw.tables.length > 1 ? "<small>The first two go through</small>" : ""}</h2><div class="ds-grow ds-scroll">${fullTable(tb.rows, me, { zone: (i) => i < (vw.tables.length > 1 ? tb.qualify : 1) })}</div></section>`).join("");
    body.innerHTML = tbl + (cols.length ? `<section class="gp-card tb-ko"><h2>Bracket</h2><div class="ds-grow ds-scroll">${bracketHtml(t, cols)}</div></section>` : "");
  }
  function resultsTab() {
    const rounds = t.rounds.map((r) => [r.name, r.fixtures.filter((f) => f.played)]).filter((x) => x[1].length).reverse();
    body.innerHTML = `<section class="gp-card"><div class="ds-grow ds-scroll rs">${rounds.map(([name, fs]) => `<div><h2 class="ds-h">${esc(name)}</h2><div class="rs-l">${fs.map((f) => matchRow(f, me)).join("")}</div></div>`).join("") || '<div class="ds-empty">No matches played yet</div>'}</div></section>`;
  }
  function playersTab() {
    body.classList.add("tb-three");
    const lists = [["Top scorers", "goals"], ["Top assists", "assists"], ["Most shots", "shots"]];
    body.innerHTML = lists.map(([title, k]) => panel("h-" + k, title, "", "")).join("");
    for (const [, k] of lists) rowsInto(v, "h-" + k, scorerRows(vw.top[k] || [], k, (x) => x.team === me), { row: 44 });
  }
}
export async function simulateRound(t) {
  if (G.busy) return;
  G.busy = true;
  const o = overlay('<div>Simulating matches...</div><div class="bar2"><i></i></div>');
  try {
    const d = await api("/api/game/tournament", { action: "simulate", t });
    saveT(d.t); o.remove();
    if (document.body.dataset.area === "game" && location.hash.startsWith("#/game/tournament")) renderHub(d.t, d.view);
  } catch (e) {
    o.innerHTML = `<div>The matches could not be played:<br><span style="font-size:18px">${esc(e.message)}</span></div>${btn("Close", "", "primary")}`;
    $(".g-btn", o).onclick = () => o.remove();
  } finally { G.busy = false; }
}
export async function playUser(t) {
  if (G.busy) return;
  let fx;
  try { fx = await api("/api/game/tournament", { action: "fixture", t }); } catch (e) { alert(e.message); return; }
  const control = CONTROLS[prefIdx("control", 0, 3)];
  const setup = { ...fx.setup, control, record: control !== "none" && !!prefs.record };
  play({ setup, quit: () => go("#/game/tournament"), done: async (res) => {
    try { const d = await api("/api/game/tournament", { action: "record", t, index: fx.index, result: res }); saveT(d.t); }
    catch (e) { alert("The result could not be recorded: " + e.message); }
    showReport(res, "#/game/tournament");
  } });
}
