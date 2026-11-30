// The Game (web/game.js has the overview): the Rankings, one page per team size (#/game/rankings/<size>), players and teams.
// The ratings are this machine's (elo/, local/elo.db: python3 -m elo init after cloning; the web server keeps refining them).
import { $, G, api, esc, go, mount, playerLink, shell, table } from "./core.js";
import { badge } from "./players.js";

const SIZES = [1, 2, 3, 4, 5];
const st = { tab: "players", sort: { key: "rank", dir: 1 } };
// a click on a column header sorts by it (again: the other way); [value of a row (null last), first direction]; unrated rows sort as no value
const SORT = {
  rank: [(r) => r.rank, 1], name: [(r) => r.name.toLowerCase(), 1], made: [(r) => r.made, -1], elo: [(r) => (r.games ? r.elo : null), -1],
  games: [(r) => r.games, -1], wdl: [(r) => (r.games ? (r.w + r.d / 2) / r.games : null), -1], agf: [(r) => (r.games ? r.agf : null), -1],
  aga: [(r) => (r.games ? r.aga : null), 1],
};
function sorted(rows) {
  const [val] = SORT[st.sort.key] || SORT.rank, dir = st.sort.dir;
  return rows.map((r) => [val(r), r]).sort((a, b) => (a[0] == null) - (b[0] == null) || (a[0] < b[0] ? -dir : a[0] > b[0] ? dir : a[1].rank - b[1].rank)).map((x) => x[1]);
}
const made = (iso) => new Date(iso + "T12:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });

export async function rankingsPage(size) {
  size = SIZES.includes(size) ? size : 5;
  history.replaceState(null, "", "#/game/rankings/" + size);
  const v = mount(shell(`<section class="gp-hero row rk-head"><div class="gt-info"><div class="gp-pill">Rankings</div><h1 class="gt-name">${size}v${size}</h1>
      <p class="gt-plays">Elo from matches played on this computer (${size} per side, arena, 90 s); ± is the 95% range. Two separate ratings:
      a player's comes from pickup matches in random sides with random players (the average rule-based player is 1500); a team's only from
      its own matches against other teams (the average all-rule team is 1500), never from its players' ratings.</p></div></section>
    <div class="pl-filters"><div class="pl-seg" id="rk-size">${SIZES.map((n) => `<button type="button" data-n="${n}" class="${n === size ? "on" : ""}">${n}v${n}</button>`).join("")}</div>
      <div class="pl-seg" id="rk-tab"><button type="button" data-t="players">Players</button><button type="button" data-t="teams">Teams</button></div>
      <span class="g-caption" id="rk-meta"></span></div>
    <section class="gp-card" id="rk-table"><p class="gh-empty">Loading…</p></section>`, [["1-5", "size"], ["Tab", "players / teams"], ["Esc", "menu"]]));
  v.querySelectorAll("#rk-size button").forEach((b) => (b.onclick = () => go("#/game/rankings/" + b.dataset.n)));
  v.querySelectorAll("#rk-tab button").forEach((b) => (b.onclick = () => { st.tab = b.dataset.t; paint(); }));
  let d = null;
  try { d = await api("/api/game/rankings?size=" + size); }
  catch (e) { $("#rk-table", v).innerHTML = `<p class="g-bad">The ratings could not be read: ${esc(e.message)}</p>`; return; }
  function paint() {
    for (const b of v.querySelectorAll("#rk-tab button")) b.classList.toggle("on", b.dataset.t === st.tab);
    const n = st.tab === "players" ? d.pickups ?? d.matches : d.team_matches ?? d.matches;
    $("#rk-meta", v).textContent = d.matches ? `${n.toLocaleString()} ${st.tab === "players" ? "pickup matches" : "team matches"} · last ${d.last ? d.last.replace("T", " ") : "–"}` : "No matches yet: run python3 -m elo init";
    const rows = sorted(st.tab === "players" ? d.players : d.teams);
    const cols = [{ t: "#", w: 40, k: "rank" }, { t: "", w: 40 }, { t: st.tab === "players" ? "Player" : "Team", k: "name" }, { t: "Created", w: 110, k: "made" },
      { t: "Elo", w: 110, a: "r", k: "elo" }, { t: "Games", w: 70, a: "r", k: "games" }, { t: "W-D-L", w: 100, a: "r", k: "wdl" },
      { t: "Scored", w: 70, a: "r", k: "agf" }, { t: "Conceded", w: 80, a: "r", k: "aga" }];
    for (const c of cols) if (c.k && st.sort.key === c.k) c.t += st.sort.dir > 0 ? " ↑" : " ↓";
    const elo = (r) => `<b>${r.elo}</b> <span class="g-caption">±${r.pm}</span>${r.placed ? "" : ` <span class="g-caption" title="${st.tab === "players" ? "the 95% range is still wider than ±200" : "fewer than 6 games"}">prov.</span>`}`;
    $("#rk-table", v).innerHTML = rows.length ? table(cols, rows.map((r) => ({
      hl: !r.games ? false : undefined,
      cells: [{ text: r.rank, color: "var(--g-muted)" },
        st.tab === "players" ? (G.playerById[r.player] ? badge(G.playerById[r.player], 28) : "") : Draw.logoTag(r.team, 28),
        st.tab === "players" ? playerLink(r.player, r.name) : `<a class="pl-link" href="#/game/teams/${encodeURIComponent(r.team)}">${esc(r.name)}</a>`,
        r.made ? { text: made(r.made), color: "var(--g-muted)" } : { text: "–", color: "var(--g-muted)" },
        r.games ? elo(r) : { text: "unrated", color: "var(--g-muted)" }, r.games, r.games ? `${r.w}-${r.d}-${r.l}` : "–",
        r.agf ?? "–", r.aga ?? "–"] })))
      : `<p class="gh-empty">Nobody here can play ${size}v${size}.</p>`;
    Draw.fillLogos($("#rk-table", v), G.byId);
    v.querySelectorAll("#rk-table th").forEach((th, i) => {
      const k = cols[i].k;
      if (!k) return;
      th.style.cursor = "pointer";
      th.title = k === "wdl" ? "sort by points per game (a draw is half a win)" : "sort by this column (again: the other way)";
      th.onclick = () => { st.sort = { key: k, dir: st.sort.key === k ? -st.sort.dir : SORT[k][1] }; paint(); };
    });
  }
  paint();
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    if (e.key === "Escape") go("#/game");
    else if (e.key >= "1" && e.key <= "5") go("#/game/rankings/" + e.key);
    else if (e.key === "Tab") { e.preventDefault(); st.tab = st.tab === "players" ? "teams" : "players"; paint(); }
  };
}
