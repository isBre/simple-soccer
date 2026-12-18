// The Game (web/game.js has the overview): the teams, a dashboard with two sections. Clubs (#/game/teams/<id>): the list of a league in
// pages, the picked club in its colours with its five on a pitch, and its numbers at one size (rank, matches won, goals, its Elo at every
// size, the clubs closest to it); a click on a size shows the numbers there. Ranking (#/game/teams/ranking/<size>): every team by its own
// Elo. A team's Elo comes only from its own matches against other teams on this computer, never from its players' ratings.
import { $, G, dash, fillArt, eloText, esc, go, leagueTeams, mount, pagedGrid, playsText, prefs, savePrefs, whoDrives, wireTabs } from "./core.js";
import { RANK_COLS, SIZES, playerCard, rankCells, rankTable, ratingsOf, sizeOk, sortRows } from "./players.js";
import { closeLists, dropdown } from "./quick.js";

const TABS = ["Clubs", "Ranking"], SCALE = "From its own matches against other teams on this computer: the average all-rule team is 1500. A different scale from the Elo of its players";
const MENU = ["#/game", "Menu"];
const toTab = (i) => go(i ? "#/game/teams/ranking" : "#/game/teams");

// ---------- the team ranking: each team's own Elo from its matches against other teams ----------
const rst = { sort: { key: "rank", dir: 1 } };
export async function teamRanking(size) {
  size = sizeOk(size || prefs.rankSize);
  prefs.rankSize = size; savePrefs();
  Nav.set("#/game/teams/ranking/" + size);
  G.rk = {};
  const v = mount(dash("Teams", '<section class="gp-card"><div class="ds-grow ds-scroll" id="rk-table"><div class="ds-empty">Loading the ratings…</div></div></section>', { tabs: TABS, tab: 1, cls: "tm", parent: MENU, keys: [["1-5", "size"], ["Esc", "clubs"]],
    right: `<span class="g-caption" id="rk-meta" title="${SCALE}"></span><div class="pl-seg" id="rk-size">${SIZES.map((n) => `<button type="button" data-n="${n}" class="${n === size ? "on" : ""}">${n}v${n}</button>`).join("")}</div>` }));
  wireTabs(v, toTab);
  v.querySelectorAll("#rk-size button").forEach((b) => (b.onclick = () => go("#/game/teams/ranking/" + b.dataset.n)));
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    if (e.key === "Escape") go("#/game/teams");
    else if (e.key >= "1" && e.key <= "5") go("#/game/teams/ranking/" + e.key);
  };
  let d;
  try { d = await ratingsOf(size); }
  catch (e) { $("#rk-table", v).innerHTML = `<p class="g-bad">The ratings could not be read: ${esc(e.message)}</p>`; return; }
  if (!v.isConnected) return;
  $("#rk-meta", v).textContent = d.matches ? `${(d.team_matches ?? d.matches).toLocaleString()} matches` : "No ratings yet: run python3 -m elo init";
  const rated = new Set(d.teams.map((r) => r.team));
  const rows = d.teams.filter((r) => G.byId[r.team]).concat(G.cat.teams.filter((t) => !rated.has(t.id) && t.sizes.includes(size))
    .map((t) => ({ team: t.id, name: t.name, games: 0, w: 0, d: 0, l: 0 })));
  const paint = () => {
    const cols = [{ t: "#", w: 44, k: "rank" }, { t: "", w: 44 }, { t: "Team", k: "name" }, ...RANK_COLS];
    rankTable($("#rk-table", v), cols, sortRows(rows, rst.sort).map((r) => ({ cells: [{ text: r.games ? r.rank : "–", color: "var(--g-muted)" }, Draw.logoTag(r.team, 30),
      `<a class="pl-link" href="#/game/teams/${encodeURIComponent(r.team)}">${esc(r.name)}</a><small class="pl-sub">${esc(G.byId[r.team].league_name)}</small>`,
      ...rankCells(r, "fewer than 6 games")] })), rst.sort, paint);
  };
  paint();
}

// ---------- the clubs ----------
export function teams(id) {
  const L = G.cat.leagues;
  let team = G.byId[id] || G.cat.teams[0], league = team.league, size = 5, list = null;
  if (!L.some((l) => l.id === league)) league = L[0].id;
  const v = mount(dash("Teams", `<section class="gp-card tm-side"><div id="t-lg"></div><nav class="ds-grow ds-rows" id="t-list" aria-label="Teams"></nav><div id="t-foot"></div></section>
      <section class="tm-club" id="t-club"></section><div class="ds-col" id="t-stats"></div>`, { tabs: TABS, tab: 0, cls: "tm", parent: MENU, right: '<a class="ks-btn2" href="#/game/build">Build a team</a>',
    keys: [["↑ ↓", "club"], ["← →", "league"], ["1-5", "its numbers at a size"], ["Enter", "quick match with it"], ["Esc", "back"]] }));
  $(".ds-body", v).classList.add("tm-grid");
  wireTabs(v, toTab);
  const clubs = () => leagueTeams(league);
  const lg = dropdown(L.map((l) => [l.id, `${l.name} (${l.count})`]), league, (k) => { league = k; show(clubs()[0]); }, "League");
  $("#t-lg", v).append(lg.el);
  list = pagedGrid($("#t-list", v), $("#t-foot", v), (ts, host) => {
    host.innerHTML = ts.map((t) => `<button type="button" class="ds-row tm-row${t.id === team.id ? " on" : ""}" data-team="${esc(t.id)}" data-pad="y" style="--kc:#${t.colors[0]}"><span class="n">${clubs().indexOf(t) + 1}</span>${Draw.logoTag(t.id, 26)}<span class="t">${esc(t.name)}</span><b>${t.elo ?? "–"}</b></button>`).join("");
    fillArt(host);
    for (const b of host.querySelectorAll("[data-team]")) { b.onmousedown = (e) => e.preventDefault(); b.onclick = () => show(G.byId[b.dataset.team]); }
  }, { row: 40 });
  const playWith = (t) => { prefs.sides = [t.id, (prefs.sides || [])[1] && prefs.sides[1] !== t.id ? prefs.sides[1] : G.cat.teams.find((x) => x.id !== t.id).id]; savePrefs(); go("#/game/quick"); };
  function show(t) {
    if (!t) return;
    team = t;
    Nav.set("#/game/teams/" + encodeURIComponent(t.id));
    if (!leagueTeams(league).includes(t)) { league = t.league; lg.set(league); }
    if (!(t.ratings?.[String(size)]?.games)) size = 5;
    list.set(clubs(), clubs().indexOf(t));
    const five = t.lineup.map((x) => G.playerById[x]).filter(Boolean), card = (p) => playerCard(p, { team: t, px: 170 });
    const el = $("#t-club", v);
    el.style.setProperty("--kc", "#" + t.colors[0]);
    el.innerHTML = `<header class="tm-head"><span class="po-mark">${Draw.logoTag(t.id, 380)}</span><span class="tm-crest">${Draw.logoTag(t.id, 92)}</span>
        <div><small>${esc(t.league_name)}</small><b title="${esc(`${playsText(t)} ${whoDrives(t)}`)}">${esc(t.name)}</b><span title="${SCALE}">${esc(eloText(t))}</span></div>
        <div class="tm-acts"><button type="button" class="ks-go" id="t-play">Quick match</button><a class="ks-btn2" href="#/game/build/${encodeURIComponent(t.id)}${t.custom ? "" : "/copy"}">${t.custom ? "Edit team" : "Copy and edit"}</a></div></header>
      <div class="co-pitch tm-pitch ds-grow"><svg class="co-lines" viewBox="0 0 100 60" preserveAspectRatio="none" aria-hidden="true"><path d="M1 1h98v58H1zM50 1v58M1 18h12v24H1M99 18H87v24h12"/><ellipse cx="50" cy="30" rx="9" ry="12"/></svg>
        ${[five.slice(0, 3), five.slice(3)].map((ps) => `<div class="co-line">${ps.map((p) => `<div class="co-slot">${card(p)}</div>`).join("")}</div>`).join("")}</div>`;
    fillArt(el);
    $("#t-play", v).onclick = () => playWith(t);
    stats();
  }
  // the numbers on the right: at `size`, from the ratings of this computer
  async function stats() {
    const host = $("#t-stats", v), t = team, n = size;
    let d = null, err = "";
    try { d = await ratingsOf(n); } catch (e) { err = e.message; }
    if (!host.isConnected || t !== team || n !== size) return;
    const r = d?.teams.find((x) => x.team === t.id && x.games), ranked = (d?.teams || []).filter((x) => x.games && G.byId[x.team]);
    const pct = r ? Math.round((100 * r.w) / r.games) : 0, elos = SIZES.map((k) => t.ratings?.[String(k)]).map((x) => (x?.games ? x.elo : null)), known = elos.filter((x) => x != null), lo = Math.min(...known, 1300) - 100, hi = Math.max(...known, 1700);
    const at = ranked.findIndex((x) => x.team === t.id), near = at < 0 ? [] : ranked.slice(Math.max(0, Math.min(at - 2, ranked.length - 5)), Math.max(5, at + 3));
    host.innerHTML = `<section class="gp-card"><h2>At ${n}v${n}<span class="sp"></span>${r ? `<small>${r.games} matches</small>` : ""}</h2>${r ? `<div class="ds-kpis tm-kpis"><div><b>${r.rank}<small> / ${ranked.length}</small></b><small>Rank</small></div><div><b>${pct}%</b><small>Won</small></div>
          <div title="A match, against an average team"><b>${r.agf?.toFixed(1) ?? "–"}</b><small>Goals scored</small></div><div title="A match, against an average team"><b>${r.aga?.toFixed(1) ?? "–"}</b><small>Goals conceded</small></div></div>
        <div class="tm-wdl" title="${r.w} won, ${r.d} drawn, ${r.l} lost">${[["w", r.w], ["d", r.d], ["l", r.l]].map(([k, x]) => (x ? `<i class="${k}" style="flex:${x}">${x}</i>` : "")).join("")}</div>` : `<div class="ds-empty">${err ? esc(err) : "No rated matches yet"}</div>`}</section>
      <section class="gp-card"><h2>Elo by size</h2><div>${SIZES.map((k, i) => `<button type="button" class="tm-size${k === n ? " on" : ""}" data-size="${k}" ${elos[i] == null ? "disabled" : ""}><span>${k}v${k}</span><i><b style="width:${elos[i] == null ? 0 : (100 * (elos[i] - lo)) / (hi - lo)}%"></b></i><em>${elos[i] ?? "–"}</em></button>`).join("")}</div></section>
      <section class="gp-card ds-grow"><h2>Closest rivals</h2><div class="ds-grow ds-scroll">${near.map((x) => `<button type="button" class="ds-row tm-row${x.team === t.id ? " me" : ""}" data-team="${esc(x.team)}"><span class="n">${x.rank}</span>${Draw.logoTag(x.team, 24)}<span class="t">${esc(x.name)}</span><b>${Math.round(x.elo)}</b></button>`).join("") || '<div class="ds-empty">Not ranked yet</div>'}</div></section>`;
    fillArt(host);
    for (const b of host.querySelectorAll("button")) b.onmousedown = (e) => e.preventDefault();
    for (const b of host.querySelectorAll("[data-size]")) b.onclick = () => { size = Number(b.dataset.size); stats(); };
    for (const b of host.querySelectorAll("[data-team]")) b.onclick = () => show(G.byId[b.dataset.team]);
  }
  G.rk = {};
  show(team);
  const step = (d) => { const l = clubs(), k = l.findIndex((x) => x.id === team.id); show(l[(k + d + l.length) % l.length]); };
  // a controller on the list (data-pad): ↑ ↓ show the next club and the highlight goes with it (at the ends it leaves the list), A shows the
  // highlighted club, then goes on to its Quick match button
  function padKey(e) {
    const row = document.activeElement?.closest?.("#t-list .tm-row"), d = { ArrowUp: -1, ArrowDown: 1 }[e.key];
    if (!row || !(d || e.key === "Enter")) return false;
    const l = clubs(), here = G.byId[row.dataset.team], to = d ? l[l.indexOf(here) + d] : here;
    if (!to) return true;
    e.preventDefault();
    if (!d && here === team) { $("#t-play", v).focus(); return true; }
    show(to); $("#t-list .tm-row.on", v)?.focus();
    return true;
  }
  G.padHints = { lr: "league" };
  G.keyHandler = (e, down) => {
    if (!down) return;
    if (e.padIndex != null && padKey(e)) return;
    if (e.key === "Escape") { if (!e.repeat) Nav.back(MENU); }
    else if (e.key === "Enter" && !e.repeat) { e.preventDefault(); playWith(team); }
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); step(e.key === "ArrowUp" ? -1 : 1); }
    else if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !e.repeat) { e.preventDefault(); closeLists(); const k = L.findIndex((l) => l.id === league); league = L[(k + (e.key === "ArrowLeft" ? -1 : 1) + L.length) % L.length].id; lg.set(league); show(clubs()[0]); }
    else if (e.key >= "1" && e.key <= "5" && team.ratings?.[e.key]?.games) { size = Number(e.key); stats(); }
  };
}
