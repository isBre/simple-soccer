// The Game (web/game.js has the overview): teams and their players.
import { $, G, fillArt, eloSizes, eloText, esc, go, leagueTeams, mount, playerLink, playsText, prefs, savePrefs, shell, table, whoDrives } from "./core.js";
import { RANK_COLS, SIZES, badge, rankCells, rankTable, ratingsOf, sizeOk, sortRows, tagChips } from "./players.js";
import { match, play } from "./match.js";
import { menu } from "./menu.js";
import { closeLists, listPick } from "./quick.js";
import { text } from "./render.js";

// ---------- the team ranking (#/game/teams/ranking/<size>): each team's own Elo from its matches against other teams ----------
const rst = { sort: { key: "rank", dir: 1 } };
export async function teamRanking(size) {
  size = sizeOk(size || prefs.rankSize);
  prefs.rankSize = size; savePrefs();
  history.replaceState(null, "", "#/game/teams/ranking/" + size);
  G.rk = {};
  const v = mount(shell(`<section class="gp-hero row rk-head"><div class="gt-info"><div class="gp-pill">Teams · ${size}v${size}</div><h1 class="gt-name">Team ranking</h1>
      <p class="gt-plays">A team's Elo comes only from its own matches against other teams on this computer (${size} per side, arena, 90 s), never from its
      players' ratings: the average all-rule team is 1500, and ± is the 95% range. Player Elo is a separate scale (Players).</p></div>
      <a class="ks-btn2" href="#/game/teams">All teams ›</a></section>
    <div class="pl-filters"><div class="pl-seg" id="rk-size">${SIZES.map((n) => `<button type="button" data-n="${n}" class="${n === size ? "on" : ""}">${n}v${n}</button>`).join("")}</div>
      <span class="g-caption" id="rk-meta"></span></div>
    <section class="gp-card" id="rk-table"><p class="gh-empty">Loading the ratings…</p></section>`, [["1-5", "size"], ["Esc", "teams"]]));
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
  $("#rk-meta", v).textContent = d.matches ? `${(d.team_matches ?? d.matches).toLocaleString()} team matches · last ${d.last ? d.last.replace("T", " ") : "–"}` : "No ratings yet: run python3 -m elo init";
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

// ---------- teams: one league at a time (strongest first), the picked team in its colours with its line-up ----------
export function teams(id) {
  const L = G.cat.leagues;
  let team = G.byId[id] || G.cat.teams[0];
  let li = Math.max(0, L.findIndex((l) => l.id === team.league));
  const list = () => leagueTeams(L[li].id);
  const v = mount(shell(`<div class="gt"><div class="gt-side"><a class="gt-rank" href="#/game/teams/ranking">Team ranking<span>Elo ›</span></a><div class="gt-lgpick" id="t-lg"></div><nav class="gt-list" id="t-list" aria-label="Teams"></nav></div><div class="gt-detail" id="t-detail"></div></div>`,
    [["↑ ↓", "team"], ["← →", "league"], ["Enter", "quick match with it"], ["Esc", "menu"]]));
  const lg = listPick(L.map((l) => ({ label: l.name, count: l.count })), li, (k) => { li = k; fillList(); showTeam(list()[0]); });
  $("#t-lg", v).append(lg.el);
  function fillList() {
    const nav = $("#t-list", v);
    nav.innerHTML = list().map((t, i) => `<button type="button" class="gt-row" data-team="${esc(t.id)}" style="--kc:#${t.colors[0]}"><span class="k">${i + 1}</span>${Draw.logoTag(t.id, 26)}<span class="n">${esc(t.name)}</span><span class="e">${t.elo ?? "–"}</span></button>`).join("");
    fillArt(nav);
    for (const b of nav.querySelectorAll("[data-team]")) {
      b.addEventListener("mousedown", (e) => e.preventDefault());
      b.addEventListener("click", () => showTeam(G.byId[b.dataset.team]));
    }
  }
  const league = (d) => { li = (li + d + L.length) % L.length; lg.set(li); fillList(); showTeam(list()[0]); };
  const playWith = (t) => { prefs.sides = [t.id, (prefs.sides || [])[1] && prefs.sides[1] !== t.id ? prefs.sides[1] : G.cat.teams.find((x) => x.id !== t.id).id]; savePrefs(); go("#/game/quick"); };
  function showTeam(t) {
    if (!t) return;
    team = t;
    history.replaceState(null, "", "#/game/teams/" + encodeURIComponent(t.id));
    for (const b of v.querySelectorAll("[data-team]")) b.classList.toggle("on", b.dataset.team === t.id);
    v.querySelector(`[data-team="${CSS.escape(t.id)}"]`)?.scrollIntoView({ block: "nearest" });
    // the line-up: each player once, with how many slots it fills
    const counts = {};
    t.lineup.forEach((id) => { counts[id] = (counts[id] || 0) + 1; });
    const cols = [{ t: "", w: 46 }, { t: "Player" }, { t: "Type", w: 130 }, { t: "Style", w: 250 }, { t: "Elo", w: 70, a: "r" }, { t: "Slots", w: 60, a: "r" }, { t: "Sizes", w: 90, a: "r" }];
    const prow = Object.keys(counts).map((id) => G.playerById[id]).filter(Boolean).map((p) => ({
      cells: [badge(p, 30), playerLink(p.id, p.name), { text: p.kind_label, color: "var(--g-muted)" },
        tagChips(p) || { text: "–", color: "var(--g-muted)" }, p.elo ?? { text: "unrated", color: "var(--g-muted)" }, "×" + counts[p.id],
        { text: p.sizes.length === 5 ? "all" : p.sizes.map((n) => n + "v" + n).join(" "), color: "var(--g-muted)" }] }));
    const d = $("#t-detail", v);
    d.innerHTML = `<section class="gp-hero row" style="--kc:#${t.colors[0]}"><div class="ks-mark" aria-hidden="true"></div><span class="gt-crest"></span>
        <div class="gt-info"><div class="gp-pill">${esc(t.league_name)}</div><h1 class="gt-name">${esc(t.name)}</h1><div class="ks-elo">${esc(eloText(t))}</div><div class="elo-sizes">${eloSizes(t)}</div>
        <p class="gt-plays">${esc(playsText(t))}</p><div class="gt-who">${esc(whoDrives(t))}</div></div>
        <div class="gt-actions"><button type="button" class="ks-go gt-play" id="t-play">Quick match</button>
          <a class="ks-btn2 gt-edit" href="#/game/build/${encodeURIComponent(t.id)}${t.custom ? "" : "/copy"}">${t.custom ? "Edit team" : "Copy and edit"}</a></div></section>
      <section class="gp-card"><h2>Line-up</h2>${table(cols, prow)}
        <div class="g-caption">Every player has the same body and the same view of the match. Style: the position and the tags its rated matches earn; Elo: the player's own, from pickups with random sides (a different scale from the team's). A match of N per side fields the first N of the line-up who can play that size. Click a player for who it is and how it was made.</div></section>`;
    $(".ks-mark", d).append(Draw.logoCanvas(t.logo, 560));
    $(".gt-crest", d).append(Draw.logoCanvas(t.logo, 150));
    fillArt(d);                                                   // the line-up's faces
    $("#t-play", d).onclick = () => playWith(t);
  }
  const stepTeam = (d) => { const l = list(), k = l.indexOf(team); showTeam(l[(k + d + l.length) % l.length]); };
  fillList(); showTeam(team);
  G.keyHandler = (e, down) => {
    if (!down) return;
    if (e.key === "Escape" && !e.repeat) go("#/game");
    else if (e.key === "Enter" && !e.repeat) { e.preventDefault(); playWith(team); }
    else if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); stepTeam(e.key === "ArrowUp" ? -1 : 1); }
    else if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && !e.repeat) { e.preventDefault(); closeLists(); league(e.key === "ArrowLeft" ? -1 : 1); }
  };
}
