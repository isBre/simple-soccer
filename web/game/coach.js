// The Game (web/game.js has the overview): Become a Coach, a career on the bench (soccer/game/coach.py; POST /api/game/coach).
// #/game/coach/new: your name and face (the face picker of web/game/season.js) and the match length; the world is 4 divisions of
// made-up clubs, every player in one squad only (the rest are free agents). #/game/coach: the hub, your card and club on top (the
// budget, the board's confidence and target, the coaching ladder), tabs: Match day (your starting 5, watch your match or simulate
// it; every match of every division is played by the match core), Squad (your players: price, form, value trend, bids for them),
// Market (every other player: price from his performances, never his Elo; bid, part-exchange, sign free agents), Table, Divisions
// and Club (the board, the money, seasons, trophies, transfers). The career is kept in this browser (localStorage "soccer.coach").
import { $, G, RAT, api, esc, fillArt, go, mount, overlay, prefs, savePrefs, shell, table } from "./core.js";
import { play } from "./match.js";
import { seg } from "./quick.js";
import { showReport } from "./report.js";
import { withTemp } from "./tournament.js";
import { cardRows, stickerCard, wireCard } from "./card.js";
import { MINUTES } from "./legend.js";
import { actor, champions, divisionsGrid, facePicker, fixtureLine, nameOf, ordinal, randomFace, ratingPill, standings, stat, store, team, zoneCaption } from "./season.js";

const { load: loadCo, save: saveCo } = store("soccer.coach");
export { loadCo };
const TABS = ["Match day", "Squad", "Market", "Table", "Divisions", "Club"];
const st = { tab: 0, filter: 0, div: -1, sort: 0, more: false, picked: null };
const KIND = { rules: "Rule-based", net: "Neural net" };
// under a name: "unproven", and what drives him (rule-based or a net) only if you ask for it (the header's button; prefs.coachKinds)
const about = (pl) => [prefs.coachKinds ? KIND[pl.kind] || pl.kind : "", pl.unproven ? "unproven" : ""].filter(Boolean).join(" · ");
// the shirt number a starter wears in your next match: his place in the line-up + 1 (web/backend/session.py "number")
const numOf = (c, pid) => c.teams[c.club].lineup.indexOf(pid) + 1;
const plural = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
const wtable = (cols, rows) => `<div class="g-scroll">${table(cols, rows)}</div>`;   // a wide table scrolls by itself on a phone

// money: €1.25M, €450k
export const money = (x) => { const a = Math.abs(x), s = x < 0 ? "−€" : "€"; return a >= 1e6 ? `${s}${(a / 1e6).toFixed(a >= 1e7 ? 1 : 2)}M` : `${s}${Math.round(a / 1e3)}k`; };
const signed = (x) => `<span style="color:${x > 0 ? "var(--g-good)" : x < 0 ? "var(--g-bad)" : "var(--g-muted)"}">${x > 0 ? "+" : ""}${money(x)}</span>`;
const formPill = (f) => `<span class="lg-rt" style="--rc:${RAT(f)}" title="Form: his recent match ratings, recent ones counting more">${f.toFixed(1)}</span>`;
// the change of a player's value over his last matchdays, as a percentage and a tiny line
const change = (pl, n = 6) => { const t = pl.trend, a = t[Math.max(0, t.length - 1 - n)]; return a ? (t[t.length - 1] - a) / a : 0; };
const arrow = (x) => (x > 0.02 ? `<b class="co-up">▲ ${Math.round(100 * x)}%</b>` : x < -0.02 ? `<b class="co-down">▼ ${Math.round(-100 * x)}%</b>` : '<b class="co-flat">–</b>');
function spark(vals, w = 120, h = 30) {
  if (vals.length < 2) return `<svg class="co-spark" width="${w}" height="${h}" aria-hidden="true"></svg>`;
  const lo = Math.min(...vals), hi = Math.max(...vals), span = hi - lo || 1;
  const pts = vals.map((v, i) => `${((i / (vals.length - 1)) * (w - 4) + 2).toFixed(1)},${(h - 3 - ((v - lo) / span) * (h - 6)).toFixed(1)}`).join(" ");
  const up = vals[vals.length - 1] >= vals[0];
  return `<svg class="co-spark" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" aria-hidden="true"><polyline points="${pts}" fill="none" stroke="${up ? "var(--g-good)" : "var(--g-bad)"}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/></svg>`;
}
// a player's face in the shirt of his club in this career (free agents: a plain shirt, not the colours of their kind)
const face = (c, pid, px, cls = "", bare = false) => {
  const pl = c.players[pid], base = G.playerById[pid] || { id: pid };
  return Draw.faceTagSpec({ ...Draw.playerFace({ ...base, kind: prefs.coachKinds ? pl.kind : "", teams: pl.club ? [pl.club] : [] }, G.byId), bare }, px, cls);
};
const coachSpec = (c, club) => Draw.faceSpec("coach:" + c.coach.name, club ? { c1: club.colors[0], c2: club.colors[1], pattern: club.kit } : { c1: "1d1d1f", c2: "ffd54a" }, c.coach.face || {});

// ---------- a new career ----------
export function coachNew() {
  const s = { name: prefs.coachName || "", minutes: MINUTES.includes(prefs.coachMinutes) ? prefs.coachMinutes : 2, face: randomFace() };
  const v = mount(shell(`<div class="lg-new">
      <div class="lg-new-card" id="cn-card"></div>
      <section class="gp-card lg-new-form"><div class="gp-pill">Become a Coach</div><h1 class="gt-name">Your coach</h1>
        <p class="g-caption">You run a small club of the Fourth Division from the bench: pick the starting five, watch the matches,
        and build a squad with the money you have. Every player is worth what he shows on the pitch: his form, not his Elo. Buy low,
        sell high, keep the board happy, climb four divisions.</p>
        <label class="lg-field"><span>Name</span><input id="cn-name" class="pl-q" maxlength="32" placeholder="Your coach's name" value="${esc(s.name)}"></label>
        <div class="lg-field"><span>Face</span><div class="lg-traits" id="cn-traits"></div><button type="button" class="ks-btn2" id="cn-roll">↻ Another face</button></div>
        <div id="cn-segs" class="lg-segs"></div>
        <p class="g-caption">Made-up clubs, five players each, and nobody plays for two of them; the players left over are free agents.
        Every match of every division is played in full, so a matchday takes a few seconds.</p>
        <div class="gn-foot"><span class="g-caption" id="cn-err"></span><button type="button" class="ks-go" id="cn-go">Start my career</button></div>
      </section></div>`, [["Enter", "start"], ["Esc", "menu"]]));
  const specOf = (f) => coachSpec({ coach: { name: "new", face: f } }, null);
  const card = () => {
    const spec = { ...specOf(s.face), bare: true };
    $("#cn-card", v).innerHTML = stickerCard({ name: s.name || "Your Name", faceHtml: Draw.faceTagSpec(spec, 264, "pc-facecv"), elo: null, eloLabel: "a new career", number: 0, tag: "Coach", c1: spec.c1, c2: spec.c2 });
    fillArt($("#cn-card", v)); wireCard($("#cn-card .pc", v));
  };
  $("#cn-name", v).oninput = (e) => { s.name = e.target.value; prefs.coachName = s.name; savePrefs(); card(); };
  $("#cn-roll", v).onclick = () => { s.face = randomFace(); card(); picks(); };
  $("#cn-segs", v).append(seg("Match length (minutes)", MINUTES.map(String), MINUTES.indexOf(s.minutes), (i) => { s.minutes = MINUTES[i]; prefs.coachMinutes = s.minutes; savePrefs(); }).el);
  async function start() {
    if (G.busy) return;
    if (!s.name.trim()) { $("#cn-err", v).textContent = "Give your coach a name."; $("#cn-name", v).focus(); return; }
    const old = loadCo();
    if (old && !old.retired && !confirm(`This ends ${old.coach.name}'s career (season ${old.season}). Start a new one?`)) return;
    G.busy = true;
    $("#cn-err", v).textContent = "Drawing the clubs…";
    try {
      const d = await api("/api/game/coach", { action: "new", coach: { name: s.name.trim(), face: s.face }, minutes: s.minutes });
      saveCo(d.c); st.tab = 0; go("#/game/coach");
    } catch (e) { $("#cn-err", v).textContent = "The career could not start: " + e.message; }
    finally { G.busy = false; }
  }
  $("#cn-go", v).onclick = start;
  $("#cn-name", v).addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); start(); } });
  const picks = facePicker($("#cn-traits", v), s, specOf, card);
  card();
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    const inField = document.activeElement?.tagName === "INPUT";
    if (e.key === "Escape") { if (inField) document.activeElement.blur(); else go("#/game"); }
    else if (e.key === "Enter" && !inField && !["BUTTON", "A"].includes(document.activeElement?.tagName)) { e.preventDefault(); start(); }
  };
}

// ---------- the hub ----------
export async function coachHub() {
  const c0 = loadCo();
  if (!c0) { history.replaceState(null, "", "#/game/coach/new"); return coachNew(); }
  let d;
  try { d = await api("/api/game/coach", { action: "view", c: c0 }); }
  catch (e) { mount(shell(`<p class="g-error">${esc(e.message)}</p>`)); return; }
  render(d.c, d.view);
  if (!d.c.season_over && !d.c.retired && !d.c.sacked && d.view.my_fixture === null && d.view.pending > 0) act(d.c, "simulate", "Playing the rest of the matchday…");
}
const act = actor("/api/game/coach", saveCo, "#/game/coach", (c, vw) => render(c, vw));
async function watchMine(c) {
  if (G.busy) return;
  let fx;
  try { fx = await api("/api/game/coach", { action: "fixture", c }); } catch (e) { alert(e.message); return; }
  play({ setup: { ...fx.setup, record: false }, quit: () => go("#/game/coach"), done: async (res) => {
    try { const d = await api("/api/game/coach", { action: "record", c, index: fx.index, result: res }); saveCo(d.c); }
    catch (e) { alert("The result could not be recorded: " + e.message); }
    showReport(res, "#/game/coach");
  } });
}

function render(c, vw) {
  withTemp(vw);
  const club = team(c.club), conf = Math.round(c.confidence);
  const tabs = TABS.map((x, i) => {
    const dot = i === 1 && c.bids.length ? c.bids.length : i === 2 && vw.can_buy ? "●" : "";
    return `<button type="button" role="tab" data-tab="${i}" class="${i === st.tab ? "on" : ""}" aria-selected="${i === st.tab}">${x}${dot ? ` <b class="lg-dot">${dot}</b>` : ""}</button>`;
  }).join("");
  const spec = { ...coachSpec(c, c.sacked || c.retired ? null : club), bare: true };
  const me = stickerCard({ name: c.coach.name, faceHtml: Draw.faceTagSpec(spec, 190, "pc-facecv"), elo: money(vw.money), eloLabel: "budget", number: 0, tag: "Coach",
    team: c.sacked || c.retired ? null : club, c1: spec.c1, c2: spec.c2, cls: "mid",
    back: cardRows([["Squad worth", money(vw.worth)], ["Wages a season", money(vw.wages)], ["Title", vw.title], ["Points", c.points], ["Seasons", c.history.length + (c.season_over ? 0 : 1)],
      ["Trophies", c.trophies.filter((t) => t.what !== "Sacked").length]]) });
  const where = c.retired ? "retired" : c.sacked ? `sacked by <b>${esc(club.name)}</b>` : `Coach of <b>${esc(club.name)}</b>`;
  const v = mount(shell(`<section class="gp-hero row lg-head" style="--kc:#${club.colors[0]}"><div class="ks-mark" aria-hidden="true"></div>${me}
      <div class="gt-info"><div class="gp-pill">Season ${c.season} · ${esc(vw.division_name)}${c.season_over ? " · season over" : ` · ${esc(vw.round_name)} of ${vw.rounds}`}</div>
        <h1 class="gt-name">${esc(c.coach.name)}</h1>
        <div class="lg-club">${c.sacked || c.retired ? "" : Draw.logoTag(club.id, 30)}<span>${where}${c.target && !c.retired && !c.sacked ? ` · target: <b>${esc(c.target.text)}</b>` : ""}</span></div>
        <div class="lg-meters"><div class="lg-meter ${conf < 30 ? "bad" : ""}"><span>Board confidence</span><i><b style="width:${conf}%"></b></i><em>${conf}</em></div>
          <div class="lg-meter gold"><span>${esc(vw.title)}</span><i><b style="width:${vw.next_title ? Math.min(100, (100 * c.points) / vw.next_title) : 100}%"></b></i><em>${c.points}${vw.next_title ? " / " + vw.next_title : ""} pts</em></div></div>
        <div class="co-chips"><span><small>Budget</small><b>${money(vw.money)}</b></span><span><small>Wages a season</small><b>${money(vw.wages)}</b></span>
          <span><small>Squad</small><b>${vw.squad.length} / ${vw.squad_max}</b></span><span><small>Transfer window</small><b>${c.window ? "open" : "closed"}</b></span></div></div>
      <div class="gt-actions"><button type="button" class="ks-btn2" id="co-kinds" aria-pressed="${!!prefs.coachKinds}">${prefs.coachKinds ? "Hide" : "Show"} player types</button><a class="ks-btn2 gt-edit" href="#/game/coach/new">New career</a></div></section>
    ${c.last ? `<div class="co-note ${c.last.ok ? "ok" : "no"}" role="status">${esc(c.last.text)}</div>` : ""}
    <nav class="gp-tabs" role="tablist">${tabs}</nav><div id="co-body" class="gh-body"></div>`, [["← →", "tab"], ["Esc", "menu (saved)"]]));
  const body = $("#co-body", v);
  body.innerHTML = [matchDay, squadTab, marketTab, tableTab, (cc, w) => divisionsGrid(cc.club, w), clubTab][st.tab](c, vw);
  fillArt(v);
  wireCard($(".lg-head .pc", v));
  const tab = (i) => { st.tab = (i + TABS.length) % TABS.length; st.more = false; render(c, vw); };
  for (const b of v.querySelectorAll("[data-tab]")) { b.addEventListener("mousedown", (e) => e.preventDefault()); b.onclick = () => tab(Number(b.dataset.tab)); }
  for (const b of v.querySelectorAll("[data-go-tab]")) b.onclick = () => tab(Number(b.dataset.goTab));
  $("#co-kinds", v).onclick = () => { prefs.coachKinds = !prefs.coachKinds; savePrefs(); render(c, vw); };
  $("#co-watch", v)?.addEventListener("click", () => watchMine(c));
  $("#co-sim", v)?.addEventListener("click", () => act(c, "simulate", "Playing the matchday…"));
  $("#co-next", v)?.addEventListener("click", () => act(c, "next_season", "Drawing the new season…"));
  $("#co-retire", v)?.addEventListener("click", () => { if (confirm("Retire? The career ends here (it stays in your history until you start a new one).")) act(c, "retire"); });
  for (const b of v.querySelectorAll("[data-job]")) b.onclick = () => act(c, "job", "", { club: b.dataset.job });
  for (const b of v.querySelectorAll("[data-sell]")) b.onclick = () => act(c, "sell", "", { bid: b.dataset.sell });
  for (const b of v.querySelectorAll("[data-decline]")) b.onclick = () => act(c, "decline", "", { player: b.dataset.decline });
  for (const b of v.querySelectorAll("[data-release]")) b.onclick = () => { if (confirm(`Release ${c.players[b.dataset.release].name}? He becomes a free agent and you get nothing for him.`)) act(c, "release", "", { player: b.dataset.release }); };
  for (const b of v.querySelectorAll("[data-sign]")) b.onclick = () => act(c, "sign", "", { player: b.dataset.sign });
  for (const b of v.querySelectorAll("[data-bid]")) b.onclick = () => bidPanel(c, vw, b.dataset.bid);
  for (const b of v.querySelectorAll(".co-squad [data-pl]")) b.onclick = () => playerPanel(c, vw, b.dataset.pl);
  wireLineup(v, c);
  wireMarket(v, c, vw);
  G.keyHandler = (e, down) => {
    if (!down || e.repeat || document.querySelector(".g-overlay")) return;
    const inField = ["INPUT", "SELECT"].includes(document.activeElement?.tagName);
    if (e.key === "Escape") go("#/game");
    else if (!inField && (e.key === "ArrowLeft" || e.key === "ArrowRight")) { e.preventDefault(); tab(st.tab + (e.key === "ArrowLeft" ? -1 : 1)); }
  };
}

// ---------- Match day ----------
const bidsBanner = (c) => (c.bids.length ? `<button type="button" class="lg-banner" data-go-tab="1"><b>Clubs want your players</b><span>${c.bids.length} offer${c.bids.length > 1 ? "s" : ""} on the table: see them ›</span></button>` : "");
const windowBanner = (c) => (c.window && !c.bids.length ? `<button type="button" class="lg-banner" data-go-tab="2"><b>The transfer window is open</b><span>${c.window === "mid" ? "until the next matchday" : "until the new season"}: go to the market ›</span></button>` : "");
function matchDay(c, vw) {
  if (c.sacked && !c.retired) {
    return `<section class="gp-card lg-end"><h2>You've been sacked</h2><p class="lg-big">The board of ${nameOf(c.club)} has lost its patience. These clubs would take you on:</p>
      <div class="lg-offers">${c.jobs.map((j) => { const t = team(j.club); return `<div class="lg-offer" style="--kc:#${t.colors[0]}">${Draw.logoTag(j.club, 64)}<div><b>${esc(t.name)}</b><small>${esc(vw.divisions[j.div])} · budget ${money(c.money[j.club] || 0)}</small></div><button type="button" class="ks-go" data-job="${esc(j.club)}">Take the job</button></div>`; }).join("")}</div>
      <div class="gh-acts"><button type="button" class="ks-btn2" id="co-retire">Retire</button></div></section>`;
  }
  if (c.retired) {
    const tot = c.history.reduce((a, h) => ({ w: a.w + h.w, d: a.d + h.d, l: a.l + h.l }), { w: 0, d: 0, l: 0 });
    return `<section class="gp-hero gh-champ"><div class="ks-role"><span>${c.sacked ? "Sacked, no offers" : "Retired"}</span></div><div class="ks-name">${esc(c.coach.name)}, ${esc(vw.title)}</div>
      <p class="ks-plays">${c.history.length} season${c.history.length === 1 ? "" : "s"}, ${tot.w} wins, ${tot.d} draws, ${tot.l} defeats, ${c.trophies.filter((t) => t.what !== "Sacked").length} trophies.</p>
      <div class="gh-acts"><a class="ks-go" href="#/game/coach/new">Start a new career</a></div></section>`;
  }
  if (c.season_over) {
    const e = c.ends || {}, h = c.history[c.history.length - 1] || {};
    const moved = h.note === "promoted" ? `<b class="g-good">Promoted to the ${esc(vw.divisions[Math.max(0, e.div - 1)])}!</b>` : h.note === "relegated" ? `<b class="g-bad">Relegated to the ${esc(vw.divisions[Math.min(3, e.div + 1)])}.</b>` : "";
    const deal = e.deal && e.deal.gain > 0 ? `<p class="g-caption">Deal of the season: ${esc(e.deal.name)}, signed for ${money(e.deal.paid)}, now worth ${money(e.deal.now)}.</p>` : "";
    return `${bidsBanner(c)}${windowBanner(c)}<section class="gp-card lg-end"><h2>Season ${c.season} is over</h2>
      <p class="lg-big">${nameOf(h.club)} finished <b>${ordinal(e.pos)}</b> in the ${esc(vw.divisions[e.div])}. ${moved}</p>
      <p class="co-verdict ${e.hit ? "ok" : "no"}">The board's target: ${esc(e.target)}. ${e.hit ? "Done." : "Missed."}</p>
      <div class="lg-stats">${stat("Won", h.w)}${stat("Drawn", h.d)}${stat("Lost", h.l)}${stat("Goals", `${h.gf}–${h.ga}`)}${stat("Budget", money(h.money))}</div>
      ${h.awards?.length ? `<div class="lg-awards">${h.awards.map((a) => `<span>🏆 ${esc(a)}</span>`).join("")}</div>` : ""}${deal}
      <h2>Champions</h2>${champions(e.champions, vw)}
      <div class="gh-acts"><button type="button" class="ks-btn2" id="co-retire">Retire</button><button type="button" class="ks-go" id="co-next">Start season ${c.season + 1}</button></div></section>`;
  }
  const r = c.rounds[c.round_index], i = vw.my_fixture;
  const mine = i != null ? r.fixtures[i] : r.fixtures.find((f) => f.home === c.club || f.away === c.club);
  const form = c.log.slice(-6).map((l) => `<div class="lg-form-m" title="${esc(team(l.opp).name)} ${l.gf}-${l.ga}${l.star ? " · best: " + esc(c.players[l.star]?.name || "") : ""}">
      <b class="co-res ${l.gf > l.ga ? "w" : l.gf === l.ga ? "d" : "l"}">${l.gf > l.ga ? "W" : l.gf === l.ga ? "D" : "L"}</b><small>${l.gf}-${l.ga}</small></div>`).join("");
  const big = mine ? `<section class="gp-card lg-fix"><h2>${esc(r.name)} · your match</h2>
      <div class="lg-vs"><div>${Draw.logoTag(mine.home, 84)}<b>${nameOf(mine.home)}</b><small>Home</small></div><span>${mine.played ? `${mine.hg} – ${mine.ag}` : "VS"}</span>
        <div>${Draw.logoTag(mine.away, 84)}<b>${nameOf(mine.away)}</b><small>Away</small></div></div>
      ${i != null ? `<div class="gh-acts lg-acts"><button type="button" class="ks-btn2" id="co-sim" title="Every match of the matchday is played at once">Simulate</button><button type="button" class="ks-go" id="co-watch">Watch the match</button></div>`
        : vw.pending ? '<button type="button" class="ks-go" id="co-sim">Play the rest of the matchday</button>' : ""}</section>` : "";
  return `${bidsBanner(c)}${windowBanner(c)}${big}${mine && i != null ? lineups(c, mine) : ""}${i != null ? lineupCard(c, vw) : ""}
    ${form ? `<section class="gp-card"><h2>Form</h2><div class="lg-form">${form}</div></section>` : ""}
    <section class="gp-card"><h2>${esc(vw.division_name)} · ${esc(r.name)}</h2><div class="gf-list">${r.fixtures.filter((f) => f.div === vw.division).map((f) => fixtureLine(c.club, f)).join("")}</div></section>`;
}
// who wears which number in your match: both starting fives (the numbers on the pitch), yours kept up to date by the picker below
const fiveList = (c, team) => c.teams[team].lineup.map((pid, k) => `<span><i>${k + 1}</i>${face(c, pid, 26)}<b>${esc(c.players[pid].name)}</b></span>`).join("");
function lineups(c, f) {
  const col = (team) => `<div class="co-five"><h3>${Draw.logoTag(team, 22)}${nameOf(team)}</h3><div ${team === c.club ? 'id="co-five-mine"' : ""}>${fiveList(c, team)}</div></div>`;
  return `<section class="gp-card"><h2>Line-ups <small class="g-caption">the numbers on the pitch (press L in the match for the names)</small></h2>
    <div class="co-fives">${col(f.home)}${col(f.away)}</div></section>`;
}
// your starting 5: every player of the squad with a tick; a new starter takes the number the one you dropped wore; five are sent at once
function lineupCard(c, vw) {
  const lu = c.teams[c.club].lineup;
  const rows = vw.squad.map((pid) => {
    const pl = c.players[pid], p = vw.players[pid], n = lu.indexOf(pid) + 1;
    return `<label class="co-lu-row"><input type="checkbox" data-lu="${esc(pid)}" ${n ? "checked" : ""}><b class="co-num" data-num="${esc(pid)}">${n || ""}</b>${face(c, pid, 40)}
      <span class="co-lu-name"><b>${esc(pl.name)}</b><small>${esc(about(pl))}</small></span>
      ${formPill(p.form)}<span class="co-lu-n"><small>G / A</small>${pl.season.goals} / ${pl.season.assists}</span><span class="co-lu-n"><small>Value</small>${money(pl.value)}</span></label>`;
  }).join("");
  return `<section class="gp-card"><h2>Your starting five <small class="g-caption" id="co-lu-msg">${lu.length} picked</small></h2>
    <p class="g-caption">Tick five players. Form is their recent match ratings: in-form players are usually the ones to start.</p><div class="co-lu">${rows}</div></section>`;
}
function wireLineup(v, c) {
  const boxes = [...v.querySelectorAll("[data-lu]")];
  if (!boxes.length) return;
  const cur = c.teams[c.club].lineup.slice();                      // cur[k]: who wears number k + 1 (null: nobody yet)
  const show = () => { for (const el of v.querySelectorAll("[data-num]")) { const k = cur.indexOf(el.dataset.num); el.textContent = k >= 0 ? k + 1 : ""; } };
  for (const b of boxes) b.onchange = () => {
    const pid = b.dataset.lu, msg = $("#co-lu-msg", v), n = cur.filter(Boolean).length;
    if (b.checked) {
      if (n >= 5) { b.checked = false; msg.textContent = "five at most: untick one first"; return; }
      cur[cur.indexOf(null) >= 0 ? cur.indexOf(null) : cur.length] = pid;
    } else cur[cur.indexOf(pid)] = null;
    show();
    const ids = cur.filter(Boolean);
    msg.textContent = ids.length === 5 ? "saved" : `${ids.length} picked: pick ${5 - ids.length} more`;
    if (ids.length === 5 && cur.length === 5) api("/api/game/coach", { action: "lineup", c, ids }).then((d) => {
      Object.assign(c, d.c); saveCo(d.c);
      const mine = $("#co-five-mine", v);
      if (mine) { mine.innerHTML = fiveList(c, c.club); fillArt(mine); }
    }).catch((e) => { msg.textContent = e.message; });
  };
}

// ---------- Squad ----------
function squadTab(c, vw) {
  const cards = vw.squad.map((pid) => {
    const pl = c.players[pid], p = vw.players[pid], starter = numOf(c, pid);
    const bids = c.bids.filter((b) => b.player === pid);
    const paid = pl.paid != null ? `<small>Signed for ${money(pl.paid)} · ${signed(pl.value - pl.paid)}</small>` : "";
    const card = stickerCard({ name: pl.name, faceHtml: face(c, pid, 140, "pc-facecv", true), elo: money(pl.value), number: G.playerById[pid]?.number, tag: starter ? "Starter " + starter : "Bench",
      team: team(c.club), c1: team(c.club).colors[0], c2: team(c.club).colors[1], cls: "small" });
    return `<div class="co-sq">${card}<div class="co-sq-info">${spark(pl.trend)}<div class="co-sq-line">${arrow(change(pl))}<small>wage ${money(pl.wage)} a season</small></div><small>Form ${p.form.toFixed(1)} · ${pl.season.goals} goal${pl.season.goals === 1 ? "" : "s"} in ${pl.season.apps} match${pl.season.apps === 1 ? "" : "es"}</small>${paid}
      ${pl.unproven ? '<small class="co-tag">Unproven: little known about him yet</small>' : ""}${prefs.coachKinds ? `<small>${esc(KIND[pl.kind] || pl.kind)}</small>` : ""}
      ${bids.map((b) => `<div class="co-bid"><span>${Draw.logoTag(b.club, 22)}<b>${nameOf(b.club)}</b> offers <b>${money(b.amount)}</b></span>
        <span><button type="button" class="ks-btn2" data-decline="${esc(pid)}">No</button><button type="button" class="ks-go" data-sell="${esc(b.id)}" ${vw.squad.length > vw.squad_min ? "" : "disabled"}>Sell</button></span>
        ${vw.squad.length > vw.squad_min ? "" : `<small>You need ${vw.squad_min} players: sign a free agent first to sell him.</small>`}</div>`).join("")}
      <span class="co-sq-acts"><button type="button" class="co-link co-stats" data-pl="${esc(pid)}">His stats</button>
      ${vw.squad.length > vw.squad_min && !c.sacked && !c.retired ? `<button type="button" class="co-link" data-release="${esc(pid)}">Release</button>` : ""}</span></div></div>`;
  }).join("");
  return `<section class="gp-card"><h2>Your squad <small class="g-caption">${vw.squad.length} of ${vw.squad_min}–${vw.squad_max} players · worth ${money(vw.worth)} · wages ${money(vw.wages)} a season</small></h2>
    <p class="g-caption">A player's value follows his match ratings: it rises when he plays well, more at a higher level, and falls when he
    does not. Wages are a tenth of his value a season, set when he signs and again every new season.</p><div class="co-squad">${cards}</div></section>`;
}

// ---------- Market ----------
const FILTERS = ["All players", "Free agents", "Rising", "Unproven"];
const SORTS = [["Value", (a, b) => b.pl.value - a.pl.value], ["Form", (a, b) => b.p.form - a.p.form], ["Goals", (a, b) => b.pl.season.goals - a.pl.season.goals || b.p.form - a.p.form],
  ["Price", (a, b) => a.p.ask - b.p.ask]];
function marketTab(c, vw) {
  const mine = new Set(vw.squad);
  let rows = Object.entries(c.players).filter(([pid]) => !mine.has(pid)).map(([pid, pl]) => ({ pid, pl, p: vw.players[pid] }));
  if (st.filter === 1) rows = rows.filter((r) => !r.pl.club);
  if (st.filter === 2) rows = rows.filter((r) => change(r.pl) > 0.05);
  if (st.filter === 3) rows = rows.filter((r) => r.pl.unproven);
  if (st.div >= 0) rows = rows.filter((r) => r.p.div === st.div);
  rows.sort(SORTS[st.sort][1]);
  const n = rows.length, shown = st.more ? rows : rows.slice(0, 40);
  const full = vw.squad.length >= vw.squad_max;
  const btn = (r) => !r.pl.club ? `<button type="button" class="ks-btn2" data-sign="${esc(r.pid)}" ${full || c.sacked || c.retired ? "disabled" : ""}>Sign</button>`
    : `<button type="button" class="ks-btn2" data-bid="${esc(r.pid)}" ${vw.can_buy ? "" : 'disabled title="Bids only while the transfer window is open"'}>Bid</button>`;
  const t = wtable([{ t: "Player" }, { t: "Club" }, { t: "Form", w: 64, a: "c" }, { t: "G / A", w: 70, a: "r" }, { t: "Value", w: 96, a: "r" }, { t: "Trend", w: 80, a: "r" }, { t: "Price", w: 96, a: "r" }, { t: "Wage", w: 96, a: "r" }, { t: "", w: 76, a: "r" }],
    shown.map((r) => ({ cells: [`<button type="button" class="co-who co-open" data-pl="${esc(r.pid)}" title="See his stats">${face(c, r.pid, 32)}<span><b>${esc(r.pl.name)}</b><small>${esc(about(r.pl))}</small></span></button>`,
      r.pl.club ? `<span class="teamcell">${Draw.logoTag(r.pl.club, 20)}<span>${nameOf(r.pl.club)}<small class="co-div">${esc(vw.divisions[r.p.div] || "")}</small></span></span>` : '<span class="g-caption">Free agent</span>',
      formPill(r.p.form), `${r.pl.season.goals} / ${r.pl.season.assists}`, money(r.pl.value), arrow(change(r.pl)), r.pl.club ? money(r.p.ask) : "free",
      `<span title="A season, if he signs for you now">${money(wageWithYou(vw, r.pl))}</span>`, btn(r)] })));
  return `<section class="gp-card"><h2>Transfer market <small class="g-caption">${c.window ? (c.window === "mid" ? "window open until the next matchday" : "window open until the new season") : `window closed: it opens after matchday ${Math.floor(vw.rounds / 2)} and at the end of the season`}</small></h2>
    <p class="g-caption">Prices come from performances only: a player's recent match ratings (recent ones count more), how much is known about him,
    and the level he earned them at. A club asks more for one of its best five, and decides on your bid by a threshold you do not see:
    a refused bid can be raised once. Free agents can be signed any time, for their wage only. The wage is what he would earn with you
    a season: a tenth of his value when he signs. Click a player for his stats.</p>
    <div class="co-filters" id="co-filters"></div>
    <div class="co-mkt">${t}</div>${n > shown.length ? `<div class="gh-acts"><button type="button" class="ks-btn2" id="co-more">Show all ${n}</button></div>` : n ? "" : '<p class="gh-empty">No player fits.</p>'}</section>
    ${recentDeals(c)}`;
}
function wireMarket(v, c, vw) {
  const box = $("#co-filters", v);
  if (!box) return;
  const redo = () => render(c, vw);
  box.append(seg("Show", FILTERS, st.filter, (i) => { st.filter = i; st.more = false; redo(); }).el,
    seg("Division", ["All", "Top", "Second", "Third", "Fourth"], st.div + 1, (i) => { st.div = i - 1; st.more = false; redo(); }).el,
    seg("Sort by", SORTS.map((s) => s[0]), st.sort, (i) => { st.sort = i; redo(); }).el);
  $("#co-more", v)?.addEventListener("click", () => { st.more = true; redo(); });
  // a click anywhere on a row (but its Bid / Sign button) opens the player's card
  for (const b of v.querySelectorAll(".co-mkt [data-pl]")) {
    const open = () => playerPanel(c, vw, b.dataset.pl);
    b.onclick = open;
    b.closest("tr").addEventListener("click", (e) => { if (!e.target.closest("button")) open(); });
  }
}
// what a player would earn with you a season: a tenth of his value, set when he signs (coach.py WAGE_RATE, _move)
const wageWithYou = (vw, pl) => Math.floor(pl.value * (vw.wage_rate ?? 0.1));
const ratingPills = (pl, vw) => pl.r.slice(-12).map(([r, d]) => `<span class="lg-rt" style="--rc:${RAT(r)}" title="${esc(vw.divisions[d] || "")}">${r.toFixed(1)}</span>`).join("");
// a player's card: price and wage, this season and his whole career, his last match ratings, his value over time, his moves
function playerPanel(c, vw, pid) {
  const pl = c.players[pid], p = vw.players[pid], mine = vw.squad.includes(pid);
  const club = pl.club ? team(pl.club) : null, fee = pl.club && !mine ? p.ask : 0;
  const wNew = mine ? pl.wage : wageWithYou(vw, pl), perDay = vw.rounds ? wNew / vw.rounds : 0;
  const s = pl.season, tot = pl.total, per = (x, n) => (n ? (x / n).toFixed(2) : "–");
  const tr = pl.trend, lo = Math.min(...tr), hi = Math.max(...tr), ch = tr.length > 1 ? (tr[tr.length - 1] - tr[0]) / tr[0] : 0;
  const moves = c.transfers.filter((t) => t.player === pid).slice().reverse();
  const full = vw.squad.length >= vw.squad_max, noClub = c.sacked || c.retired;
  const action = mine ? "" : !pl.club ? `<button type="button" class="ks-go" id="co-pp-sign" ${full || noClub ? "disabled" : ""}>Sign him (free)</button>`
    : `<button type="button" class="ks-go" id="co-pp-bid" ${vw.can_buy ? "" : 'disabled title="Bids only while the transfer window is open"'}>Make a bid</button>`;
  const why = mine ? "" : !pl.club ? (full ? `Your squad is full (${vw.squad_max}): release or sell a player first.` : noClub ? "You have no club." : "")
    : vw.can_buy ? "" : "The transfer window is closed: bids only while it is open.";
  const after = vw.wages + wNew;
  const o = overlay(`<div class="co-panel co-pp" role="dialog" aria-label="${esc(pl.name)}">
      <div class="co-panel-top">${face(c, pid, 84)}<div><h2>${esc(pl.name)}</h2>
        ${club ? `<span class="teamcell">${Draw.logoTag(pl.club, 22)}<span>${esc(club.name)} · <small class="g-caption">${esc(vw.divisions[p.div] || "")}</small></span></span>` : '<span class="g-caption">Free agent</span>'}
        ${about(pl) ? `<small class="g-caption">${esc(about(pl))}</small>` : ""}${pl.unproven ? '<small class="co-tag">Unproven: little known about him yet</small>' : ""}</div>
        <button type="button" class="co-x" id="co-pp-x" aria-label="Close">✕</button></div>
      <h3>Price and salary</h3>
      <div class="lg-stats">${stat("Value", money(pl.value))}${stat(mine ? "Signed for" : "Transfer fee", mine ? (pl.paid != null ? money(pl.paid) : "original") : pl.club ? money(fee) : "free")}
        ${stat(mine ? "Wage a season" : "Wage with you", money(wNew))}${stat("Wage a matchday", money(perDay))}</div>
      <p class="g-caption">${mine ? `He earns ${money(pl.wage)} a season (renewed from his value every new season).`
        : `${club ? `He earns ${money(pl.wage)} a season at ${esc(club.name)}. ` : ""}With you he would earn <b>${money(wNew)}</b> a season, a tenth of his value
        when he signs. Your wages would go from ${money(vw.wages)} to <b>${money(after)}</b> a season; the first season costs you <b>${money(fee + wNew)}</b>
        (fee + wages) of your ${money(vw.money)} budget${fee + wNew > vw.money ? ' · <span class="g-bad">more than you have</span>' : ""}.`}</p>
      <h3>Form</h3>
      <div class="lg-stats">${stat("Form", p.form.toFixed(1))}${stat("Avg rating", p.avg != null ? p.avg.toFixed(1) : "–")}${stat("Value trend", tr.length > 1 ? `${ch >= 0 ? "+" : "−"}${Math.round(Math.abs(ch) * 100)}%` : "–")}</div>
      ${pl.r.length ? `<div class="co-panel-row"><small class="g-caption">Last ${Math.min(12, pl.r.length)} match ratings, oldest first (hover: the division)</small><div class="co-rts">${ratingPills(pl, vw)}</div></div>`
        : '<p class="g-caption">No matches yet: his form is what was known about him before.</p>'}
      <div class="co-panel-row">${spark(tr, 500, 54)}<small class="g-caption">Value over his last ${plural(tr.length, "matchday")}: low ${money(lo)}, high ${money(hi)}</small></div>
      <h3>Stats</h3>
      ${table([{ t: "" }, { t: "Apps", a: "r" }, { t: "Goals", a: "r" }, { t: "Assists", a: "r" }, { t: "G / match", a: "r" }, { t: "G+A / match", a: "r" }],
        [["This season", s], ["Career", tot]].map(([k, x]) => ({ cells: [`<b>${k}</b>`, x.apps, x.goals, x.assists, per(x.goals, x.apps), per(x.goals + x.assists, x.apps)] })))}
      ${moves.length ? `<h3>Transfers</h3>${table([{ t: "When" }, { t: "From" }, { t: "To" }, { t: "Fee", a: "r" }],
        moves.map((t) => ({ cells: [`S${t.season} · MD ${t.round}`, t.from ? nameOf(t.from) : "free", t.to ? nameOf(t.to) : "free", t.fee ? money(t.fee) : t.note || "–"] })))}` : ""}
      ${why ? `<p class="g-caption">${why}</p>` : ""}
      <div class="gh-acts"><button type="button" class="ks-btn2" id="co-pp-close">Close</button>${action}</div></div>`);
  fillArt(o);
  const close = () => o.remove();
  $("#co-pp-x", o).onclick = close;
  $("#co-pp-close", o).onclick = close;
  o.addEventListener("click", (e) => { if (e.target === o) close(); });
  $("#co-pp-bid", o)?.addEventListener("click", () => { close(); bidPanel(c, vw, pid); });
  $("#co-pp-sign", o)?.addEventListener("click", () => { close(); act(c, "sign", "", { player: pid }); });
  o.tabIndex = -1; o.focus();
  o.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } });
}
function recentDeals(c) {
  const rows = c.transfers.filter((t) => t.fee > 0).slice(-8).reverse();
  if (!rows.length) return "";
  return `<section class="gp-card"><h2>Latest deals</h2>${wtable([{ t: "When", w: 90 }, { t: "Player" }, { t: "From" }, { t: "To" }, { t: "Fee", w: 100, a: "r" }],
    rows.map((t) => ({ hl: t.from === c.club || t.to === c.club, cells: [`S${t.season} · MD ${t.round}`, esc(t.name), t.from ? nameOf(t.from) : "free", t.to ? nameOf(t.to) : "free", money(t.fee)] })))}</section>`;
}
// the bid: an amount (the asking price to start with), quick steps, and optionally one of your players in part-exchange
function bidPanel(c, vw, pid) {
  const pl = c.players[pid], p = vw.players[pid], seller = team(pl.club);
  let amount = Math.min(p.ask, vw.money), swap = "";
  const swaps = vw.squad.map((id) => `<option value="${esc(id)}">${esc(c.players[id].name)} (${money(c.players[id].value)})</option>`).join("");
  const o = overlay(`<div class="co-panel" role="dialog" aria-label="Bid for ${esc(pl.name)}">
      <div class="co-panel-top">${face(c, pid, 72)}<div><h2>${esc(pl.name)}</h2><span class="teamcell">${Draw.logoTag(pl.club, 22)}${esc(seller.name)}</span></div></div>
      <div class="lg-stats">${stat("Form", p.form.toFixed(1))}${stat("Value", money(pl.value))}${stat("Asking", money(p.ask))}${stat("Wage with you", money(wageWithYou(vw, pl)))}${stat("Your budget", money(vw.money))}</div>
      <div class="co-panel-row">${spark(pl.trend, 260, 40)}<small class="g-caption">${plural(pl.season.apps, "match", "matches")} this season, ${plural(pl.season.goals, "goal")}, ${plural(pl.season.assists, "assist")}</small></div>
      <label class="lg-field"><span>Your offer</span><input id="co-amt" class="pl-q" inputmode="numeric"></label>
      <div class="co-steps">${[0.85, 0.95, 1, 1.1, 1.25].map((k) => `<button type="button" class="ks-btn2" data-k="${k}">${Math.round(k * 100)}%</button>`).join("")}</div>
      <label class="lg-field"><span>Part-exchange (optional): counted at his value</span><select id="co-swap" class="pl-q"><option value="">Nobody, cash only</option>${swaps}</select></label>
      <p class="g-caption" id="co-sum"></p>
      <div class="gh-acts"><button type="button" class="ks-btn2" id="co-cancel">Cancel</button><button type="button" class="ks-go" id="co-offer">Make the offer</button></div></div>`);
  fillArt(o);
  const inp = $("#co-amt", o);
  const sum = () => {
    const sv = swap ? c.players[swap].value : 0;
    $("#co-sum", o).innerHTML = `${money(amount)}${swap ? ` + ${esc(c.players[swap].name)} (${money(sv)})` : ""} = <b>${money(amount + sv)}</b> for a price of ${money(p.ask)}${amount > vw.money ? ' · <span class="g-bad">more than your budget</span>' : ""}`;
  };
  const setAmt = (x) => { amount = Math.max(0, Math.round(x / 5000) * 5000); inp.value = String(amount); sum(); };
  inp.oninput = () => { amount = Math.max(0, Number(inp.value.replace(/[^0-9]/g, "")) || 0); sum(); };
  for (const b of o.querySelectorAll("[data-k]")) b.onclick = () => setAmt(p.ask * Number(b.dataset.k) - (swap ? c.players[swap].value : 0));
  $("#co-swap", o).onchange = (e) => { swap = e.target.value; setAmt(p.ask - (swap ? c.players[swap].value : 0)); };
  $("#co-cancel", o).onclick = () => o.remove();
  $("#co-offer", o).onclick = () => { o.remove(); act(c, "bid", "", { player: pid, amount, swap: swap || null }); };
  setAmt(amount); inp.focus(); inp.select();
  o.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); o.remove(); } });
}

// ---------- Table ----------
function tableTab(c, vw) {
  const sc = vw.scorers.length ? wtable([{ t: "#", w: 36 }, { t: "Player" }, { t: "Team" }, { t: "Goals", w: 70, a: "r" }],
    vw.scorers.map((s, k) => ({ hl: s.team === c.club, cells: [{ text: k + 1, color: "var(--g-muted)" }, esc(s.name), `<span class="teamcell">${Draw.logoTag(s.team, 20)}${nameOf(s.team)}</span>`, { text: s.goals, bold: true }] })))
    : '<p class="gh-empty">No goals in the division yet.</p>';
  return `<section class="gp-card"><h2>${esc(vw.division_name)}</h2>${standings(c.club, vw, vw.division)}
      <div class="g-caption">${zoneCaption(vw)}</div></section>
    <section class="gp-card"><h2>Top scorers</h2>${sc}</section>`;
}

// ---------- Club: the board, the money, the seasons, the trophies, your transfers ----------
function clubTab(c, vw) {
  const ladder = vw.titles.map(([p, n]) => `<div class="${c.points >= p ? "on" : ""}"><b>${esc(n)}</b><small>${p} pts</small></div>`).join("");
  const led = c.ledger.slice(-14).reverse();
  const ledger = led.length ? wtable([{ t: "When", w: 100 }, { t: "What" }, { t: "Amount", w: 110, a: "r" }],
    led.map((l) => ({ cells: [`S${l.season} · MD ${l.round}`, esc(l.what), signed(l.amount)] }))) : '<p class="gh-empty">No money in or out yet.</p>';
  const seasons = c.history.length ? wtable([{ t: "Season", w: 70 }, { t: "Club" }, { t: "Division", w: 150 }, { t: "Pos", w: 56, a: "r" }, { t: "W-D-L", w: 90, a: "r" }, { t: "Target" }, { t: "Budget", w: 100, a: "r" }, { t: "", w: 200 }],
    c.history.slice().reverse().map((h) => ({ cells: [h.season, `<span class="teamcell">${Draw.logoTag(h.club, 22)}${nameOf(h.club)}</span>`, { text: vw.divisions[h.div], color: "var(--g-muted)" },
      ordinal(h.pos), `${h.w}-${h.d}-${h.l}`, { text: `${h.target}: ${h.hit ? "done" : "missed"}`, color: h.hit ? "var(--g-good)" : "var(--g-bad)" }, money(h.money),
      { text: [h.note, ...(h.awards || [])].filter(Boolean).join(", ") || "–", color: "var(--g-muted)" }] }))) : '<p class="gh-empty">Your first season is still on.</p>';
  const mine = c.transfers.filter((t) => t.to === c.club || t.from === c.club).slice(-12).reverse();
  const deals = mine.length ? wtable([{ t: "When", w: 90 }, { t: "Player" }, { t: "", w: 60 }, { t: "Club" }, { t: "Fee", w: 96, a: "r" }, { t: "Worth now", w: 110, a: "r" }],
    mine.map((t) => { const inn = t.to === c.club, other = inn ? t.from : t.to, now = c.players[t.player].value;
      return { cells: [`S${t.season} · MD ${t.round}`, esc(t.name), { text: inn ? "in" : "out", color: inn ? "var(--g-good)" : "var(--g-bad)" }, other ? nameOf(other) : "free agents", t.fee ? money(t.fee) : "–",
        inn && t.fee ? `${money(now)} ${signed(now - t.fee)}` : money(now)] }; })) : '<p class="gh-empty">No transfers yet.</p>';
  return `<section class="gp-card"><h2>The board</h2><p class="lg-big">${c.target ? `This season's target: <b>${esc(c.target.text)}</b>.` : "No target until the new season."}
      Confidence <b>${Math.round(c.confidence)}</b> of 100.</p><p class="g-caption">The target comes from what your squad is worth next to the other clubs of your
      division. Results better than your line-up's form promised raise the board's confidence; worse ones, missing the target or running out of money lower it. At 0 you are sacked.</p></section>
    <section class="gp-card"><h2>The coaching ladder</h2><div class="lg-ladder">${ladder}</div>
      <p class="g-caption">Wins earn points (more in higher divisions), and so do titles, promotions, hitting the target and the deal of the season.</p></section>
    <section class="gp-card"><h2>Money</h2><div class="lg-stats">${stat("Budget", money(vw.money))}${stat("Squad worth", money(vw.worth))}${stat("Wages a season", money(vw.wages))}</div>${ledger}</section>
    ${c.trophies.length ? `<section class="gp-card"><h2>Trophies</h2><div class="lg-awards">${c.trophies.map((t) => `<span>${t.what === "Sacked" ? "✗" : "🏆"} ${esc(t.what)} <small>season ${t.season}, ${nameOf(t.club)}</small></span>`).join("")}</div></section>` : ""}
    <section class="gp-card"><h2>Seasons</h2>${seasons}</section>
    <section class="gp-card"><h2>Your transfers</h2>${deals}</section>`;
}
