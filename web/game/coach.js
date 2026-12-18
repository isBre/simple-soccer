// The Game (web/game.js has the overview): Become a Coach, a career on the bench (soccer/game/coach.py; POST /api/game/coach).
// #/game/coach/new: your name and face (the face picker of web/game/season.js) and the match length; the world is 4 divisions of
// made-up clubs, every player in one squad only (the rest are free agents). #/game/coach: the hub, a dashboard with the sections
// Overview (your card, the board's confidence and target; your match: watch it or simulate it, every match of every division is
// played by the match core; your starting 5 as cards on a pitch with the bench under it: drag a card onto another or click two to swap
// them), Squad (your players as cards, the bids for them), Market (every other player as a card: price from his performances, never his
// Elo; a card opens his panel to bid, part-exchange or sign), Table, Divisions and Club (the board, the money, seasons, trophies,
// transfers). The career is kept in this browser (localStorage "soccer.coach").
import { $, G, RAT, api, dash, esc, fillArt, go, mount, overlay, pagedGrid, prefs, savePrefs, table, wireTabs } from "./core.js";
import { play } from "./match.js";
import { dropdown, seg } from "./quick.js";
import { showReport } from "./report.js";
import { withTemp } from "./tournament.js";
import { cardRows, stickerCard } from "./card.js";
import { MINUTES } from "./legend.js";
import { actor, champions, divisionZones, divisionsSection, farewell, formTiles, ladder, meColumn, nameOf, newCareer, ordinal, panel, placeNote, poster, randomFace, rowsInto, stat, store, tableRows, tableSection, team,
  wireMe } from "./season.js";

const { load: loadCo, save: saveCo } = store("soccer.coach");
export { loadCo };
const TABS = ["Overview", "Squad", "Market", "Table", "Divisions", "Club"];
const st = { tab: 0, filter: "all", div: "-1", sort: "value", said: undefined };
const KIND = { rules: "Rule-based", net: "Neural net" };
// under a name: "unproven", and what drives him (rule-based or a net) only if you ask for it (the button of Squad and Market; prefs.coachKinds)
const about = (pl) => [prefs.coachKinds ? KIND[pl.kind] || pl.kind : "", pl.unproven ? "unproven" : ""].filter(Boolean).join(" · ");
const plural = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;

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

// a player of this career as a card in his club's shirt; `top` and its label: what the page is about (his form, his value, his price)
function plCard(c, pid, { top, label, tag, ...more }) {
  const pl = c.players[pid], t = pl.club ? team(pl.club) : null;
  return stickerCard({ name: pl.name, faceHtml: face(c, pid, 150, "pc-facecv", true), elo: top, eloLabel: label, number: null, tag, team: t, c1: t ? t.colors[0] : "8a94a6", c2: t ? t.colors[1] : "2a3240",
    cls: "small", button: true, ...more, attrs: `title="${esc(pl.name)}" ${more.attrs || ""}` });
}

// ---------- a new career ----------
export function coachNew() {
  const s = { name: prefs.coachName || "", minutes: MINUTES.includes(prefs.coachMinutes) ? prefs.coachMinutes : 2, face: randomFace() };
  newCareer({ title: "Become a Coach", what: "coach", s, busy: "Drawing the clubs…", save: (n) => { prefs.coachName = n; savePrefs(); }, specOf: (f) => coachSpec({ coach: { name: "new", face: f } }, null),
    card: () => ({ tag: "Coach" }),
    els: [seg("Match length (minutes)", MINUTES.map(String), MINUTES.indexOf(s.minutes), (i) => { s.minutes = MINUTES[i]; prefs.coachMinutes = s.minutes; savePrefs(); }).el],
    begin: async () => {
      const old = loadCo();
      if (old && !old.retired && !confirm(`This ends ${old.coach.name}'s career (season ${old.season}). Start a new one?`)) return;
      const d = await api("/api/game/coach", { action: "new", coach: { name: s.name.trim(), face: s.face }, minutes: s.minutes });
      saveCo(d.c); st.tab = 0; go("#/game/coach");
    } });
}

// ---------- the hub ----------
export async function coachHub() {
  const c0 = loadCo();
  if (!c0) { Nav.set("#/game/coach/new"); return coachNew(); }
  const at = location.hash;
  let d;
  try { d = await api("/api/game/coach", { action: "view", c: c0 }); }
  catch (e) { if (location.hash !== at) return; mount(dash("Become a Coach", `<p class="g-error">${esc(e.message)}</p>`)); return; }
  if (location.hash !== at) return;                         // left while it loaded: the page there now stays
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
  Music.play(vw.my_fixture != null && !c.season_over && !c.retired && !c.sacked ? "hype" : "menu");
  const v = mount(dash("Coach", "", { cls: "th", tab: st.tab, keys: [["← →", "section"], ["Enter", "watch the match"], ["Esc", "menu (saved)"]],
    tabs: TABS.map((x, i) => { const dot = i === 1 && c.bids.length ? c.bids.length : i === 2 && vw.can_buy ? "open" : ""; return x + (dot ? ` <b class="lg-dot">${dot}</b>` : ""); }),
    right: `<span class="gp-pill">Season ${c.season} · ${esc(vw.division_name)}</span>${st.tab === 1 || st.tab === 2 ? `<button type="button" class="ks-btn2" id="co-kinds" aria-pressed="${!!prefs.coachKinds}">${prefs.coachKinds ? "Hide" : "Show"} player types</button>` : '<a class="ks-btn2" href="#/game/coach/new">New career</a>'}` }));
  const body = $(".ds-body", v), tab = (i) => { st.tab = (i + TABS.length) % TABS.length; render(c, vw); };
  wireTabs(v, tab);
  [overview, squadTab, marketTab, () => tableSection(v, body, c.club, vw, (r) => r.team === c.club), () => divisionsSection(v, body, c.club, vw), clubTab][st.tab](v, body, c, vw);
  fillArt(body); wireMe(v);
  const on = (sel, f) => $(sel, v)?.addEventListener("click", f);
  for (const b of v.querySelectorAll("[data-go-tab]")) b.onclick = () => tab(Number(b.dataset.goTab));
  on("#co-kinds", () => { prefs.coachKinds = !prefs.coachKinds; savePrefs(); render(c, vw); });
  on("#co-watch", () => watchMine(c));
  on("#co-sim", () => act(c, "simulate", "Playing the matchday…"));
  on("#co-next", () => act(c, "next_season", "Drawing the new season…"));
  on("#co-retire", () => { if (confirm("Retire? The career ends here (it stays in your history until you start a new one).")) act(c, "retire"); });
  for (const b of v.querySelectorAll("[data-job]")) b.onclick = () => act(c, "job", "", { club: b.dataset.job });
  for (const b of v.querySelectorAll("[data-sell]")) b.onclick = () => act(c, "sell", "", { bid: b.dataset.sell });
  for (const b of v.querySelectorAll("[data-decline]")) b.onclick = () => act(c, "decline", "", { player: b.dataset.decline });
  say(c, v);
  G.keyHandler = (e, down) => {
    if (!down || e.repeat || document.querySelector(".g-overlay")) return;
    const at = document.activeElement?.tagName;
    if (e.key === "Escape") go("#/game");
    else if (at !== "INPUT" && (e.key === "ArrowLeft" || e.key === "ArrowRight")) { e.preventDefault(); tab(st.tab + (e.key === "ArrowLeft" ? -1 : 1)); }
    else if (e.key === "Enter" && !["BUTTON", "A", "INPUT"].includes(at)) { e.preventDefault(); ($("#co-watch", v) || $("#co-sim", v))?.click(); }
  };
}
// what came of your last deal (c.last), once, for a few seconds over the page
function say(c, v) {
  const text = JSON.stringify(c.last || null), isNew = st.said !== undefined && st.said !== text;
  st.said = text;
  if (!isNew || !c.last) return;
  const el = document.createElement("div");
  el.className = `co-note ${c.last.ok ? "ok" : "no"}`; el.setAttribute("role", "status"); el.textContent = c.last.text;
  ($(".dash", v) || v).append(el); setTimeout(() => el.remove(), 6000);
}

// ---------- Overview ----------
function column(c, vw) {
  const club = team(c.club), out = c.sacked || c.retired, conf = Math.round(c.confidence), spec = { ...coachSpec(c, out ? null : club), bare: true };
  const card = stickerCard({ name: c.coach.name, faceHtml: Draw.faceTagSpec(spec, 220, "pc-facecv"), elo: money(vw.money), eloLabel: "budget", number: 0, tag: "Coach", team: out ? null : club, c1: spec.c1, c2: spec.c2, cls: "mid",
    back: cardRows([["Squad worth", money(vw.worth)], ["Wages a season", money(vw.wages)], ["Title", vw.title], ["Points", c.points], ["Seasons", c.history.length + (c.season_over ? 0 : 1)],
      ["Trophies", c.trophies.filter((t) => t.what !== "Sacked").length]]) });
  const banner = c.bids.length ? `<button type="button" class="lg-banner" data-go-tab="1"><b>Clubs want your players</b><span>${plural(c.bids.length, "offer")} ›</span></button>`
    : c.window && !out ? '<button type="button" class="lg-banner" data-go-tab="2"><b>Transfer window open</b><span>Market ›</span></button>' : "";
  return { card, html: meColumn(card, club, `${out ? "" : Draw.logoTag(club.id, 28)}<span><b>${esc(club.name)}</b><small>${c.retired ? "retired" : c.sacked ? "sacked" : c.target ? "target: " + esc(c.target.text) : ""}</small></span>`,
    [{ label: "Board confidence", value: conf, text: conf, cls: conf < 30 ? "bad" : "" }, { label: vw.title, value: c.points, max: vw.next_title || c.points || 1, cls: "gold", text: `${c.points}${vw.next_title ? " / " + vw.next_title : ""}` }], banner) };
}
function overview(v, body, c, vw) {
  const me = column(c, vw);
  if (c.retired) {
    const tot = c.history.reduce((a, h) => ({ w: a.w + h.w, d: a.d + h.d, l: a.l + h.l }), { w: 0, d: 0, l: 0 });
    body.classList.add("tro-wrap");
    body.innerHTML = farewell({ club: team(c.club), card: me.card, kicker: `${c.sacked ? "Sacked, no offers" : "Retired"} · ${vw.title}`, title: c.coach.name,
      line: `${plural(c.history.length, "season")} · ${tot.w} won · ${tot.d} drawn · ${tot.l} lost · ${plural(c.trophies.filter((t) => t.what !== "Sacked").length, "trophy", "trophies")}`, acts: '<a class="ks-go" href="#/game/coach/new">New career</a>' });
    return;
  }
  body.classList.add("me-grid");
  const r = c.rounds[c.round_index], i = vw.my_fixture, mine = c.sacked || c.season_over ? null : i != null ? r.fixtures[i] : r.fixtures.find((f) => f.home === c.club || f.away === c.club);
  const opp = mine && (mine.home === c.club ? mine.away : mine.home), log = c.log.slice(-6);
  const form = log.length ? `<section class="gp-card"><h2>Form</h2>${formTiles(log, (l) => (l.star ? " · best: " + (c.players[l.star]?.name || "") : ""))}</section>` : "";
  const rail = `<div class="ds-col">${panel("co-table", esc(vw.division_name), "P &nbsp; GD &nbsp; Pts", "ds-grow")}${opp ? `<section class="gp-card"><h2>${Draw.logoTag(opp, 20)}Their five<span class="sp"></span><small>form</small></h2><div>${c.teams[opp].lineup.map((pid, k) =>
    `<div class="ds-row"><span class="n">${k + 1}</span>${face(c, pid, 24)}<span class="t">${esc(c.players[pid].name)}</span>${formPill(vw.players[pid].form)}</div>`).join("")}</div></section>` : form}</div>`;
  if (c.sacked) {
    body.innerHTML = `${me.html}<section class="gp-card"><h2>You have been sacked</h2><div class="lg-offers ds-grow ds-scroll">${c.jobs.map((j) => { const t = team(j.club);
      return `<div class="lg-offer" style="--kc:#${t.colors[0]}">${Draw.logoTag(j.club, 96)}<b>${esc(t.name)}</b><small>${esc(vw.divisions[j.div])}</small><small>budget ${money(c.money[j.club] || 0)}</small><button type="button" class="ks-go" data-job="${esc(j.club)}">Take the job</button></div>`; }).join("")}</div>
      <div class="gh-acts"><button type="button" class="ks-btn2" id="co-retire">Retire</button></div></section>${rail}`;
  } else if (c.season_over) {
    const e = c.ends || {}, h = c.history[c.history.length - 1] || {};
    const moved = h.note === "promoted" ? `<b class="g-good">Promoted to the ${esc(vw.divisions[Math.max(0, e.div - 1)])}!</b>` : h.note === "relegated" ? `<b class="g-bad">Relegated to the ${esc(vw.divisions[Math.min(3, e.div + 1)])}</b>` : "";
    const deal = e.deal && e.deal.gain > 0 ? `<div class="ds-row"><span class="t">Deal of the season: <b>${esc(e.deal.name)}</b></span><small>${money(e.deal.paid)} → ${money(e.deal.now)}</small></div>` : "";
    body.innerHTML = `${me.html}<section class="gp-card lg-end"><h2>Season ${c.season} is over</h2><div class="ds-grow ds-scroll">
      <p class="lg-big">${Draw.logoTag(h.club, 54)}<span><b>${ordinal(e.pos)}</b> in the ${esc(vw.divisions[e.div])}${moved ? "<br>" + moved : ""}</span></p>
      <p class="co-verdict ${e.hit ? "ok" : "no"}">${e.hit ? "✓" : "✗"} Target: ${esc(e.target)}</p>
      <div class="ds-kpis">${stat("Won", h.w)}${stat("Drawn", h.d)}${stat("Lost", h.l)}${stat("Goals", `${h.gf}–${h.ga}`)}${stat("Budget", money(h.money))}</div>
      ${h.awards?.length ? `<div class="lg-awards">${h.awards.map((a) => `<span>🏆 ${esc(a)}</span>`).join("")}</div>` : ""}${deal}<h2 class="ds-h">Champions</h2>${champions(e.champions, vw)}</div>
      <div class="gh-acts"><button type="button" class="ks-btn2" id="co-retire">Retire</button><button type="button" class="ks-go" id="co-next">Start season ${c.season + 1}</button></div></section>${rail}`;
  } else {
    const acts = i != null ? '<button type="button" class="ks-btn2" id="co-sim" title="Every match of the matchday is played at once">Simulate</button><button type="button" class="ks-go" id="co-watch">Watch the match</button>'
      : vw.pending ? '<button type="button" class="ks-go" id="co-sim">Play the rest of the matchday</button>' : "";
    body.innerHTML = `${me.html}<div class="ds-col">${mine ? poster({ f: mine, mine: c.club, cards: false, kicker: `${vw.round_name} of ${vw.rounds}`, notes: { [mine.home]: placeNote(vw, mine.home), [mine.away]: placeNote(vw, mine.away) }, acts }) : ""}
      <section class="co-pitch ds-grow" id="co-pitch" aria-label="Your starting five and the bench"></section></div>${rail}`;
    pitch($("#co-pitch", v), c, vw);
  }
  const rows = vw.tables[vw.division];
  rowsInto(v, "co-table", tableRows(rows, c.club, divisionZones(vw, vw.division)), { at: rows.findIndex((x) => x.id === c.club) });
}
// your starting five on the pitch (the place in the line-up = the shirt number), the bench under it. Drag a card onto another, or click
// two, to swap them; every swap is five different players of your squad, so it is kept at once (the server checks it with the next action)
function pitch(host, c, vw) {
  let order = [...c.teams[c.club].lineup, ...vw.squad.filter((p) => !c.teams[c.club].lineup.includes(p))], picked = -1;
  const slot = (pid, k) => `<div class="co-slot" data-slot="${k}">${pid ? `${plCard(c, pid, { top: vw.players[pid].form.toFixed(1), label: "form", tag: `${c.players[pid].season.goals} G · ${c.players[pid].season.assists} A`, attrs: `data-k="${k}" aria-pressed="false"` })}${k < 5 ? `<b class="co-num">${k + 1}</b>` : ""}`
    : '<button type="button" class="co-free" data-market>+<small>Sign a player</small></button>'}</div>`;
  const marks = () => { for (const b of host.querySelectorAll("[data-k]")) { const on = Number(b.dataset.k) === picked; b.classList.toggle("pick", on); b.setAttribute("aria-pressed", on); } };
  function draw() {
    const bench = order.slice(5); while (bench.length < vw.squad_max - 5) bench.push(null);
    host.innerHTML = `<svg class="co-lines" viewBox="0 0 100 60" preserveAspectRatio="none" aria-hidden="true"><path d="M1 1h98v58H1zM50 1v58M1 18h12v24H1M99 18H87v24h12"/><ellipse cx="50" cy="30" rx="9" ry="12"/></svg>
      <div class="co-line">${order.slice(0, 3).map((p, i) => slot(p, i)).join("")}</div><div class="co-line">${order.slice(3, 5).map((p, i) => slot(p, i + 3)).join("")}</div>
      <div class="co-bench"><small>Bench</small>${bench.map((p, i) => slot(p, i + 5)).join("")}</div>`;
    fillArt(host); wire(); marks();
  }
  function swap(a, b) {
    if (a === b || !order[a] || !order[b]) { picked = -1; marks(); return; }
    const from = [a, b].map((k) => host.querySelector(`[data-slot="${k}"]`).getBoundingClientRect());
    [order[a], order[b]] = [order[b], order[a]]; picked = -1; draw();
    [[a, 1], [b, 0]].forEach(([k, i]) => { const el = host.querySelector(`[data-slot="${k}"] .pc`), r = el.parentElement.getBoundingClientRect(), f = from[i];
      el.animate([{ transform: `translate(${f.left - r.left}px, ${f.top - r.top}px)` }, { transform: "none" }], { duration: 260, easing: "ease-out" }); });
    c.teams[c.club].lineup = order.slice(0, 5); saveCo(c);
    host.querySelector(`[data-k="${b}"]`)?.focus({ preventScroll: true });
  }
  function wire() {
    host.querySelectorAll("[data-market]").forEach((b) => (b.onclick = () => { st.tab = 2; render(c, vw); }));
    for (const b of host.querySelectorAll("[data-k]")) {
      const k = Number(b.dataset.k);
      let moved = false;
      b.onclick = () => { if (moved) { moved = false; return; } if (picked < 0) { picked = k; marks(); } else swap(picked, k); };
      b.onpointerdown = (e) => {
        if (e.pointerType === "touch" || e.button !== 0) return;                             // a finger scrolls the page: two taps swap
        const x = e.clientX, y = e.clientY; moved = false;
        b.setPointerCapture(e.pointerId);
        const under = (ev) => { b.style.pointerEvents = "none"; const s = document.elementFromPoint(ev.clientX, ev.clientY)?.closest("[data-slot]"); b.style.pointerEvents = ""; return s && host.contains(s) ? s : null; };
        const clear = () => host.querySelectorAll(".over").forEach((s) => s.classList.remove("over"));
        b.onpointermove = (ev) => {
          if (!moved && Math.hypot(ev.clientX - x, ev.clientY - y) < 6) return;
          moved = true; b.classList.add("drag"); b.style.transform = `translate(${ev.clientX - x}px, ${ev.clientY - y}px)`;
          clear(); under(ev)?.classList.add("over");
        };
        const end = (ev) => {
          b.onpointermove = b.onpointerup = b.onpointercancel = null; b.classList.remove("drag"); b.style.transform = ""; clear();
          const s = moved && ev.type === "pointerup" ? under(ev) : null;
          if (s) swap(k, Number(s.dataset.slot));
          setTimeout(() => { moved = false; });
        };
        b.onpointerup = b.onpointercancel = end;
      };
    }
  }
  draw();
}

// ---------- Squad ----------
function squadTab(v, body, c, vw) {
  const enough = vw.squad.length > vw.squad_min, lu = c.teams[c.club].lineup;
  body.classList.add("sq-grid");
  body.innerHTML = `<section class="gp-card"><div class="ds-kpis">${stat(`Players (${vw.squad_min} to ${vw.squad_max})`, vw.squad.length)}${stat("Squad worth", money(vw.worth))}${stat("Wages a season", money(vw.wages))}${stat("Budget", money(vw.money))}</div>
      <div class="co-squad ds-grow">${vw.squad.map((pid) => squadCard(c, vw, pid, lu.indexOf(pid) + 1)).join("")}</div></section>
    <div class="ds-col"><section class="gp-card${c.bids.length ? " ds-grow co-bids" : ""}"><h2>Offers for your players</h2>${c.bids.length ? `<div class="ds-grow ds-scroll">${c.bids.map((b) => `<div class="co-bid"><span>${Draw.logoTag(b.club, 24)}<b>${nameOf(b.club)}</b></span><span><b>${esc(c.players[b.player].name)}</b> for <b>${money(b.amount)}</b> ${signed(b.amount - c.players[b.player].value)}</span>
        <span><button type="button" class="ks-btn2" data-decline="${esc(b.player)}">No</button><button type="button" class="ks-go" data-sell="${esc(b.id)}" ${enough ? "" : `disabled title="You need ${vw.squad_min} players: sign a free agent first"`}>Sell</button></span></div>`).join("")}</div>` : '<div class="ds-empty">Nobody is asking</div>'}</section>
      ${panel("co-mine", "Your transfers")}</div>`;
  for (const b of v.querySelectorAll(".co-squad [data-pl]")) b.onclick = () => playerPanel(c, vw, b.dataset.pl);
  rowsInto(v, "co-mine", transferRows(c, vw), { row: 46, empty: "No transfers yet" });
}
// one of your players: his card (a click opens his panel), his form, the line of his value, his numbers
function squadCard(c, vw, pid, k) {
  const pl = c.players[pid], s = pl.season, row = (a, b) => `<div><span>${a}</span><b>${b}</b></div>`;
  return `<div class="co-sq">${plCard(c, pid, { top: money(pl.value), label: "value", tag: k ? "Number " + k : "Bench", attrs: `data-pl="${esc(pid)}"` })}
    <span class="co-line2">${formPill(vw.players[pid].form)}${arrow(change(pl))}${unproven(pl)}</span>${spark(pl.trend, 150, 34)}
    <div class="co-nums">${row("Matches", s.apps)}${row("Goals", s.goals)}${row("Assists", s.assists)}${row("Wage", money(pl.wage))}${pl.paid != null ? row("Paid", pl.paid ? money(pl.paid) : "free") : ""}${prefs.coachKinds ? row("Type", esc(KIND[pl.kind] || pl.kind)) : ""}</div></div>`;
}
const unproven = (pl) => (pl.unproven ? '<b class="co-new" title="Unproven: little known about him yet">?</b>' : "");
// players as cards with pages: about(pid) -> [the card's numbers, a line under it, a smaller line]; a card opens the player's panel
function grid(v, c, vw, ids, about2, at = 0) {
  const host = $("#co-cards", v);
  const list = pagedGrid(host, $("#co-cards-foot", v), (xs) => {
    host.innerHTML = xs.map((pid) => { const [o, line, small] = about2(pid); return `<div class="co-card">${plCard(c, pid, { ...o, attrs: `data-pl="${esc(pid)}"`, cls: "small" + (o.dear ? " dear" : "") })}<span>${line}${unproven(c.players[pid])}</span><small>${small}</small>${prefs.coachKinds ? `<small>${esc(KIND[c.players[pid].kind] || "")}</small>` : ""}</div>`; }).join("") || '<div class="gh-empty">No player fits</div>';
    fillArt(host);
    for (const b of host.querySelectorAll("[data-pl]")) b.onclick = () => playerPanel(c, vw, b.dataset.pl);
  }, { want: 138, extra: prefs.coachKinds ? 70 : 54 });
  list.set(ids, at);
  return list;
}
// your deals, the newest first: what you paid or got, and what he is worth now
const transferRows = (c) => c.transfers.filter((t) => t.to === c.club || t.from === c.club).slice().reverse().map((t) => { const inn = t.to === c.club, other = inn ? t.from : t.to, now = c.players[t.player].value;
  return `<div class="ds-row two"><span class="co-dir ${inn ? "in" : "out"}" title="${inn ? "In" : "Out"}">${inn ? "→" : "←"}</span><span class="t">${esc(t.name)}<small>S${t.season} MD ${t.round} · ${other ? nameOf(other) : "free agent"}</small></span><span class="r"><b>${t.fee ? money(t.fee) : "free"}</b>${inn && t.fee ? `<small>${signed(now - t.fee)}</small>` : ""}</span></div>`; });

// ---------- Market ----------
const FILTERS = [["all", "All players", () => true], ["free", "Free agents", (r) => !r.pl.club], ["rising", "Rising", (r) => change(r.pl) > 0.05], ["new", "Unproven", (r) => r.pl.unproven]];
const DIVS = [["-1", "Every division"], ["0", "Top Division"], ["1", "Second Division"], ["2", "Third Division"], ["3", "Fourth Division"]];
const SORTS = [["value", "Highest value", (a, b) => b.pl.value - a.pl.value], ["form", "Best form", (a, b) => b.p.form - a.p.form], ["goals", "Most goals", (a, b) => b.pl.season.goals - a.pl.season.goals || b.p.form - a.p.form],
  ["price", "Lowest price", (a, b) => a.p.ask - b.p.ask]];
function marketTab(v, body, c, vw) {
  const mine = new Set(vw.squad), all = Object.entries(c.players).filter(([pid]) => !mine.has(pid)).map(([pid, pl]) => ({ pid, pl, p: vw.players[pid] }));
  body.classList.add("sq-grid");
  body.innerHTML = `<section class="gp-card"><div class="co-filters" id="co-filters"><span class="g-caption" id="co-n"></span></div><div class="ds-cards ds-grow" id="co-cards"></div><div id="co-cards-foot"></div></section>
    <div class="ds-col"><section class="gp-card"><h2>${c.window ? "The window is open" : "The window is closed"}</h2><div class="ds-kpis">${stat("Budget", money(vw.money))}${stat("Squad", `${vw.squad.length} / ${vw.squad_max}`)}</div>
      <small class="g-caption" title="Prices come from the recent match ratings; a club asks more for one of its best five. Free agents can be signed at any time.">${c.window ? (c.window === "mid" ? "until the next matchday" : "until the new season") : `opens after matchday ${Math.floor(vw.rounds / 2)} and after the season; free agents sign at any time`}</small></section>${panel("co-deals", "Latest deals")}</div>`;
  const fill = (at = 0) => {
    let rows = all.filter(FILTERS.find((f) => f[0] === st.filter)[2]);
    if (st.div !== "-1") rows = rows.filter((r) => String(r.p.div) === st.div);
    rows.sort(SORTS.find((s) => s[0] === st.sort)[2]);
    $("#co-n", v).textContent = plural(rows.length, "player");
    list ? list.set(rows.map((r) => r.pid), at) : (list = grid(v, c, vw, rows.map((r) => r.pid), (pid) => { const pl = c.players[pid], p = vw.players[pid], price = pl.club ? money(p.ask) : "Free";
      return [{ top: price, label: pl.club ? "price" : "agent", dear: pl.club && p.ask > vw.money, tag: pl.club ? vw.divisions[p.div] : "Free agent" }, `${formPill(p.form)}${arrow(change(pl))}`, `wage ${money(wageWithYou(vw, pl))}`]; }, at));
  };
  let list = null;
  fill();
  const pick = (k) => (x) => { st[k] = x; fill(); };
  $("#co-filters", v).prepend(dropdown(FILTERS, st.filter, pick("filter"), "Show").el, dropdown(DIVS, st.div, pick("div"), "Division").el, dropdown(SORTS, st.sort, pick("sort"), "Sort by").el);
  rowsInto(v, "co-deals", c.transfers.filter((t) => t.fee > 0).slice(-60).reverse().map((t) => `<div class="ds-row two${t.from === c.club || t.to === c.club ? " me" : ""}"><span class="t">${esc(t.name)}<small>${t.from ? nameOf(t.from) : "free"} → ${t.to ? nameOf(t.to) : "free"}</small></span><span class="r"><b>${money(t.fee)}</b><small>S${t.season} MD ${t.round}</small></span></div>`), { row: 46, empty: "No deals yet" });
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
  const action = mine ? (vw.squad.length > vw.squad_min && !noClub ? '<button type="button" class="ks-btn2" id="co-pp-release">Release him</button>' : "") : !pl.club ? `<button type="button" class="ks-go" id="co-pp-sign" ${full || noClub ? "disabled" : ""}>Sign him (free)</button>`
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
        ${stat(mine ? "Wage a season" : "Wage with you", money(wNew))}${mine ? stat("Wage a matchday", money(perDay)) : `${stat("Your wages after", money(after))}<div title="Fee and wages of the first season"><b class="${fee + wNew > vw.money ? "g-bad" : ""}">${money(fee + wNew)}</b><small>First season costs</small></div>`}</div>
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
  $("#co-pp-release", o)?.addEventListener("click", () => { if (confirm(`Release ${pl.name}? He becomes a free agent and you get nothing for him.`)) { close(); act(c, "release", "", { player: pid }); } });
  $("#co-pp-sign", o)?.addEventListener("click", () => { close(); act(c, "sign", "", { player: pid }); });
  o.tabIndex = -1; o.focus();
  o.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); close(); } });
}
// the bid: an amount (the asking price to start with), quick steps, and optionally one of your players in part-exchange
function bidPanel(c, vw, pid) {
  const pl = c.players[pid], p = vw.players[pid], seller = team(pl.club);
  let amount = Math.min(p.ask, vw.money), swap = "";
  const o = overlay(`<div class="co-panel" role="dialog" aria-label="Bid for ${esc(pl.name)}">
      <div class="co-panel-top">${face(c, pid, 72)}<div><h2>${esc(pl.name)}</h2><span class="teamcell">${Draw.logoTag(pl.club, 22)}${esc(seller.name)}</span></div></div>
      <div class="lg-stats">${stat("Form", p.form.toFixed(1))}${stat("Value", money(pl.value))}${stat("Asking", money(p.ask))}${stat("Wage with you", money(wageWithYou(vw, pl)))}${stat("Your budget", money(vw.money))}</div>
      <div class="co-panel-row">${spark(pl.trend, 260, 40)}<small class="g-caption">${plural(pl.season.apps, "match", "matches")} this season, ${plural(pl.season.goals, "goal")}, ${plural(pl.season.assists, "assist")}</small></div>
      <label class="lg-field"><span>Your offer</span><input id="co-amt" class="pl-q" inputmode="numeric"></label>
      <div class="co-steps">${[0.85, 0.95, 1, 1.1, 1.25].map((k) => `<button type="button" class="ks-btn2" data-k="${k}">${Math.round(k * 100)}%</button>`).join("")}</div>
      <div class="lg-field"><span>Part-exchange (optional): counted at his value</span><div id="co-swap"></div></div>
      <p class="g-caption" id="co-sum"></p>
      <div class="gh-acts"><button type="button" class="ks-btn2" id="co-cancel">Cancel</button><button type="button" class="ks-go" id="co-offer">Make the offer</button></div></div>`);
  fillArt(o);
  const inp = $("#co-amt", o);
  const sum = () => {
    const sv = swap ? c.players[swap].value : 0;
    $("#co-sum", o).innerHTML = `${money(amount)}${swap ? ` + ${esc(c.players[swap].name)} (${money(sv)})` : ""} = <b>${money(amount + sv)}</b> for a price of ${money(p.ask)}${amount > vw.money ? ' · <span class="g-bad">more than your budget</span>' : ""}`;
    $("#co-offer", o).disabled = amount > vw.money;
  };
  const setAmt = (x) => { amount = Math.max(0, Math.round(x / 5000) * 5000); inp.value = String(amount); sum(); };
  inp.oninput = () => { amount = Math.max(0, Number(inp.value.replace(/[^0-9]/g, "")) || 0); sum(); };
  for (const b of o.querySelectorAll("[data-k]")) b.onclick = () => setAmt(p.ask * Number(b.dataset.k) - (swap ? c.players[swap].value : 0));
  $("#co-swap", o).append(dropdown([["", "Nobody, cash only"], ...vw.squad.map((id) => [id, `${c.players[id].name} (${money(c.players[id].value)})`])], "", (id) => { swap = id; setAmt(p.ask - (swap ? c.players[swap].value : 0)); }, "Part-exchange").el);
  $("#co-cancel", o).onclick = () => o.remove();
  $("#co-offer", o).onclick = () => { o.remove(); act(c, "bid", "", { player: pid, amount, swap: swap || null }); };
  setAmt(amount); inp.focus(); inp.select();
  o.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); o.remove(); } });
}

// ---------- Club: the board, the money, the seasons, the trophies, your transfers ----------
function clubTab(v, body, c, vw) {
  const seasons = c.history.slice().reverse().map((h) => `<div class="ds-row two"><span class="n">${h.season}</span>${Draw.logoTag(h.club, 26)}<span class="t">${ordinal(h.pos)} in the ${esc(vw.divisions[h.div])}<small>${h.w}-${h.d}-${h.l} · ${[h.note, ...(h.awards || [])].filter(Boolean).map(esc).join(", ") || nameOf(h.club)}</small></span><span class="r"><b class="${h.hit ? "g-good" : "g-bad"}" title="${esc(h.target)}">target ${h.hit ? "✓" : "✗"}</b><small>${money(h.money)}</small></span></div>`);
  body.classList.add("tb-three");
  body.innerHTML = `<div class="ds-col"><section class="gp-card"><h2>The board</h2><p class="lg-big small">${c.target ? esc(c.target.text) : "No target until the new season"}</p>
      <div class="lg-meters"><div class="lg-meter ${c.confidence < 30 ? "bad" : ""}" title="It rises when you beat what your line-up's form promised. At 0 you are sacked."><span>Confidence</span><em>${Math.round(c.confidence)}</em><i><b style="width:${c.confidence}%"></b></i></div></div></section>
      <section class="gp-card"><h2>${esc(vw.title)}<span class="sp"></span><small>${c.points} points</small></h2>${ladder(vw.titles.map(([p, n]) => [n, p]), c.points)}</section>
      <section class="gp-card ds-grow"><h2>Trophies</h2><div class="ds-grow ds-scroll">${c.trophies.length ? `<div class="lg-awards">${c.trophies.map((t) => `<span>${t.what === "Sacked" ? "✗" : "🏆"} ${esc(t.what)} <small>season ${t.season}, ${nameOf(t.club)}</small></span>`).join("")}</div>` : '<div class="ds-empty">The cabinet is empty</div>'}</div></section></div>
    <section class="gp-card"><h2>Money</h2><div class="ds-kpis">${stat("Budget", money(vw.money))}${stat("Squad worth", money(vw.worth))}${stat("Wages a season", money(vw.wages))}</div><div class="ds-grow ds-rows" id="co-led"></div><div id="co-led-foot"></div></section>
    <div class="ds-col">${panel("co-seasons", "Seasons")}${panel("co-mine", "Your transfers")}</div>`;
  rowsInto(v, "co-led", c.ledger.slice().reverse().map((l) => `<div class="ds-row two"><span class="t">${esc(l.what)}<small>S${l.season} MD ${l.round}</small></span><b>${signed(l.amount)}</b></div>`), { row: 46, empty: "No money in or out yet" });
  rowsInto(v, "co-seasons", seasons, { row: 46, empty: "Your first season is still on" });
  rowsInto(v, "co-mine", transferRows(c), { row: 46, empty: "No transfers yet" });
}
