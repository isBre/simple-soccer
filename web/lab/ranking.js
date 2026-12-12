// The Lab (web/lab/core.js has the overview): the Ranking page: this machine's ratings of one team size (elo/, local/elo.db;
// lab/ladder.py ranking; docs/ratings.md). Two separate ratings, never one list: players (their Elo in pickup sides of players near
// their level; every finished run is a net player, linked to its run) and teams (their own Elo, from team matches only; every
// player also plays as a squad, copies of it, against other squads only: a player's row shows its squad Elo next to its single
// Elo, filled dot for the single Elo, hollow for the squad's). The players' Play view: how
// they play, the match metrics of their traced pickups per 90 s (elo/metrics.py, /api/metrics), one group of metrics at a time.
"use strict";

const LEAGUES = [["all", "All leagues"], ["rules", "Rule based"], ["rl", "Reinforcement learning"], ["il", "Imitation learning"], ["mixed", "Mixed"], ["mine", "My teams"]];
const LEAGUE_COLOR = { rules: "--c5", rl: "--c1", il: "--c2", mixed: "--c3", mine: "--c4" };
const LEAGUE_SHORT = { rules: "Rules", rl: "RL", il: "IL", mixed: "Mixed", mine: "Mine" };
const WHAT = [["player", "Players", "Player"], ["team", "Teams", "Team"]];
const rk = { data: null, t: 0, league: "all", size: 5, what: "player", q: "", placed: false, sort: { key: "rank", dir: 1 }, view: "ratings", group: "Attack", play: null, playT: 0, prog: null, progT: 0 };
const PLAY_GROUPS_RK = ["Attack", "Creating", "Passing", "Dribbling", "Defending", "Keeping", "Work"];
// the sortable columns: the value a row is sorted by (null sorts last either way) and the first direction of a click (1 up, -1 down)
const RK_SORT = {
  rank: [(r) => r.rank, 1], name: [(r) => r.name.toLowerCase(), 1], league: [(r) => r.league, 1], made: [(r) => r.made, -1],
  elo: [(r) => r.elo, -1], elo_m: [(r) => r.elo_m, -1], squad: [(r) => r.squad_elo, -1], games: [(r) => r.games, -1], wdl: [(r) => (r.games ? (r.w + r.d / 2) / r.games : null), -1],
  gf: [(r) => (r.games ? r.agf : null), -1], ga: [(r) => (r.games ? r.aga : null), 1], gd: [(r) => (r.games && r.agf != null ? r.agf - r.aga : null), -1],
};
const rkPlayVal = (r, k) => rk.play?.players?.[r.id]?.v?.[k] ?? null;
function rkSortOf(key) {
  if (key.startsWith("m:")) { const m = (rk.play?.metrics || []).find((x) => x.key === key.slice(2)); return [(r) => rkPlayVal(r, key.slice(2)), m && m.better === "lower" ? 1 : -1]; }
  if (key === "traced") return [(r) => rk.play?.players?.[r.id]?.matches ?? null, -1];
  return RK_SORT[key] || RK_SORT.rank;
}
function rkSorted(rows) {
  const [val] = rkSortOf(rk.sort.key), dir = rk.sort.dir;
  return rows.map((r) => [val(r), r]).sort((a, b) => (a[0] == null) - (b[0] == null) || (a[0] < b[0] ? -dir : a[0] > b[0] ? dir : a[1].rank - b[1].rank)).map((x) => x[1]);
}
function loadPlay(force) {
  if (pending._rkp || (!force && rk.play && rk.play.size === rk.size && Date.now() - rk.playT < POLL_MS)) return;
  pending._rkp = true;
  getJSON("/api/metrics?size=" + rk.size).then((d) => { rk.play = d; rk.playT = Date.now(); render(); })
    .catch(() => { rk.play = { error: true, size: rk.size }; rk.playT = Date.now(); render(); }).finally(() => { delete pending._rkp; });
}
function loadRanking(force) {
  if (pending._rk || (!force && rk.data && rk.data.size === rk.size && Date.now() - rk.t < POLL_MS)) return;
  pending._rk = true;
  getJSON("/api/ranking?size=" + rk.size).then((d) => { rk.data = d; rk.t = Date.now(); render(); })
    .catch(() => { rk.data = { error: true }; rk.t = Date.now(); render(); }).finally(() => { delete pending._rk; });
}
function loadProgress(force) {
  if (pending._rkg || (!force && rk.prog && Date.now() - rk.progT < POLL_MS)) return;
  pending._rkg = true;
  getJSON("/api/ranking/progress").then((d) => { rk.prog = d; rk.progT = Date.now(); render(); })
    .catch(() => { rk.prog = { error: true }; rk.progT = Date.now(); render(); }).finally(() => { delete pending._rkg; });
}
// the progress card: per scale (rows) and size (columns) how many entries are placed and the time the rest takes at the pace of
// the latest matches (elo/progress.py); the cell being played now is marked, the page's size column tinted
const RP_KINDS = [["pickup", "Players", (p) => `to ±${f(p.player_ci, 0)}`, "pickups"], ["squad", "Squads", (p) => `${p.squad_games} games`, "squad matches"], ["team", "Teams", (p) => `${p.placement} games`, "team matches"]];
function progressCard() {
  loadProgress();
  const p = rk.prog;
  if (!p) return '<section class="card s12 rp"><div class="empty">Working out what the ratings still need…</div></section>';
  if (p.error) return '<section class="card s12 rp"><div class="empty">The ratings progress could not be computed (see the web app\'s log).</div></section>';
  const cell = (k, s) => p.cells.find((c) => c.kind === k && c.size === s);
  const left = p.cells.reduce((a, c) => a + c.left, 0);
  const lastT = p.last ? parseT(p.last.t) : null, live = lastT && Date.now() / 1000 - lastT < 180;
  const setup = (p.setups || [])[0];
  const bg = p.background === "on" ? "the background rounds (2 workers, while the machine is idle)" : p.background === "off" ? "nobody: the background rounds are switched off (local/refine_off)" : `nobody yet: the background rounds wait (${esc(p.background)})`;
  const who = setup ? `elo init${setup.workers ? `, ${f(setup.workers, 0)} workers` : ""}, running ${dur(setup.seconds)}` : bg;
  const teamsIdle = !(setup && setup.team_games !== 0) && p.background !== "on";      // nobody plays squads and teams now
  const now = live ? `<b>${p.last.size}v${p.last.size} ${esc(RP_KINDS.find((x) => x[0] === p.last.kind)?.[3] || p.last.kind)}</b> now, by ${who}` : `nothing for ${p.last ? esc(ago(p.last.t)) : "ever"} · next: ${who}`;
  if (!left) return `<section class="card s12 rp">${cardHead("Ratings progress", `<span class="muted small">${now}</span>`)}<p class="muted pad">Every player, squad and team of every size is placed; the background rounds keep narrowing the intervals.</p></section>`;
  const sizes = [...new Set(p.cells.map((c) => c.size))].sort();
  const td = (k, s) => {
    const c = cell(k, s);
    if (!c) return '<td class="muted">–</td>';
    const share = c.entries ? c.placed / c.entries : 1, here = live && p.last.kind === k && p.last.size === s;
    const tip = `${c.placed} of ${c.entries} placed; ${c.matches.toLocaleString()} ${RP_KINDS.find((x) => x[0] === k)[3]} still to play${c.capped ? " or more" : ""} at ${f(c.pace, 2)} s each${c.paced ? "" : " (this size's pickup pace: none of these were played lately)"}; median ${k === "pickup" ? "±" + f(c.median, 0) : f(c.median, 0) + " games"}`;
    return `<td class="${s === rk.size ? "here" : ""}" title="${esc(tip)}"><div class="rp-n">${here ? '<i class="rp-live"></i>' : ""}<b>${c.placed.toLocaleString()}</b><span class="muted"> / ${c.entries.toLocaleString()}</span>${c.left ? `<span class="rp-t ${c.paced && !(k !== "pickup" && teamsIdle) ? "" : "muted"}">~${dur(c.seconds)}</span>` : '<span class="rp-t muted">✓ placed</span>'}</div>
      <div class="progress"><i style="width:${(100 * share).toFixed(1)}%"></i></div></td>`;
  };
  const rows = RP_KINDS.filter(([k]) => p.cells.some((c) => c.kind === k)).map(([k, label, target]) => `<tr><th><b>${label}</b> <span class="muted small">${esc(target(p))}</span>${k !== "pickup" && teamsIdle && p.cells.some((c) => c.kind === k && c.left) ? '<br><span class="small warn-t">not being played</span>' : ""}</th>${sizes.map((s) => td(k, s)).join("")}</tr>`).join("");
  const sqLeft = p.cells.filter((c) => c.kind !== "pickup").reduce((a, c) => a + c.left, 0);
  const sqNote = !sqLeft || (setup && setup.team_games !== 0) ? "" : `${setup ? " The running init plays pickups only (team_games=0)." : ""} ${p.background === "off"
    ? "<b>Squads and teams: nothing places them while the background rounds are switched off</b> (<span class=\"mono\">local/refine_off</span>); remove that file, or run <span class=\"mono\">python3 -m elo init</span> with team games, and they start."
    : "Squads and teams are placed by the background rounds: 2 workers, only while the runner is down and the machine is idle, so expect them to take longer than shown."}`;
  return `<section class="card s12 rp">${cardHead("Ratings progress", `<span class="muted small">${now}</span>`)}
    <div class="rp-in"><div class="rp-sum">${kpi("Still to place", left.toLocaleString(), "entries, every size")}${kpi("Time left", "~" + dur(p.seconds), `players ~${dur(p.cells.filter((c) => c.kind === "pickup").reduce((a, c) => a + c.seconds, 0))} · squads ~${dur(p.cells.filter((c) => c.kind !== "pickup").reduce((a, c) => a + c.seconds, 0))}`)}</div>
    <table class="rp-grid"><thead><tr><th></th>${sizes.map((s) => `<th class="${s === rk.size ? "here" : ""}">${s}v${s}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>
    <p class="muted small pad">Placed: a player once its 95% interval is within ±${f(p.player_ci, 0)}, a squad after ${p.squad_games} games, a team after ${p.placement}. The time is the matches still needed (a player's interval shrinks like 1/√games; pickups seat the uncertain players first) at the seconds per match of the latest matches here; grey: no such matches lately, this size's pickup pace stands in.${sqNote}</p></section>`;
}
const leagueChip = (lg) => `<span class="chip" title="${esc((LEAGUES.find((l) => l[0] === lg) || [lg, lg])[1])} league" style="border-color:${css(LEAGUE_COLOR[lg] || "--muted")};color:${css(LEAGUE_COLOR[lg] || "--muted")}">${esc(LEAGUE_SHORT[lg] || lg)}</span>`;
const madeText = (iso) => iso ? `<span title="${esc(iso)}">${esc(new Date(iso + "T12:00:00").toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }))}</span>` : '<span class="muted">–</span>';
const rkReset = () => { state.page.rank = 0; rerender(); };
onSeg.rksize = (v) => { rk.size = +v; state.page.rank = 0; loadRanking(true); if (rk.view === "play") loadPlay(true); };
onSeg.rkview = (v) => { rk.view = v; if (v === "ratings" && (rk.sort.key.startsWith("m:") || rk.sort.key === "traced")) rk.sort = { key: "rank", dir: 1 }; rkReset(); };
onSeg.rkgroup = (v) => { rk.group = v; rkReset(); };
onSeg.rkwhat = (v) => { rk.what = v; rk.league = "all"; rkReset(); };
onSeg.rkleague = (v) => { rk.league = v; rkReset(); };
onSeg.rkplaced = (v) => { rk.placed = v; rkReset(); };
onSeg.rksearch = (v) => { rk.q = v; rkReset(); };
onSeg.rksort = (k) => { rk.sort = { key: k, dir: rk.sort.key === k ? -rk.sort.dir : rkSortOf(k)[1] }; rkReset(); };
function viewRanking() {
  loadRanking();
  const d = rk.data;
  const head = (extra = "") => `<div class="head"><div><h1>Ranking · ${rk.size}v${rk.size}</h1><p>This machine's ratings, two separate scales: a player's <b>single Elo</b> comes from pickup sides of players near its level (the average rule-based player is 1500); its <b>squad Elo</b> is the Elo of a team of copies of it, from matches against other players' squads only (the average squad of a rule-based player is 1500). A team's Elo comes from its own team matches (the average all-rule team is 1500). Three scales: compare single with single, squad with squad, team with team. 400 points more means 10:1 odds, ± is the 95% interval.
      <a href="#/docs/docs__ratings.md">About the ratings →</a></p></div>${seg("rksize", [1, 2, 3, 4, 5].map((n) => [n, `${n}v${n}`]), rk.size)}</div>${extra}`;
  if (!d) return head() + '<div class="empty">Loading…</div>';
  if (d.error) return head() + '<div class="empty">The ratings could not be computed (see the web app\'s log).</div>';
  if (!d.matches) return head() + '<div class="card"><h2>No matches yet</h2><p class="muted">Run <span class="mono">python3 -m elo init</span> once on this machine; after that the web app and the runner keep playing rounds whenever the machine is idle.</p></div>';
  if (!d.rows.some((r) => r.entry === rk.what)) rk.what = "player";
  const playing = rk.what === "player" && rk.view === "play";
  if (playing) loadPlay();
  const group = d.rows.filter((r) => r.entry === rk.what).map((r, i) => ({ ...r, rank: i + 1 }));     // ranked within its own list
  const q = rk.q.trim().toLowerCase();
  const rows = rkSorted(group).filter((r) => (rk.league === "all" || r.league === rk.league) && (!rk.placed || r.placed) && (!q || r.name.toLowerCase().includes(q)));
  const played = group.filter((r) => r.games), noun = WHAT.find((w) => w[0] === rk.what);
  const filters = `<div class="fbar">${seg("rkwhat", WHAT.map(([k, l]) => [k, l, d.rows.filter((r) => r.entry === k).length]), rk.what)}
      ${rk.what === "player" ? seg("rkview", [["ratings", "Ratings"], ["play", "Play"]], rk.view) : ""}
      ${playing ? seg("rkgroup", PLAY_GROUPS_RK.map((g) => [g, g]), rk.group) : ""}
      ${seg("rkleague", LEAGUES.filter(([k]) => k === "all" || group.some((r) => r.league === k)).map(([k, l]) => [k, l, group.filter((r) => k === "all" || r.league === k).length]), rk.league)}
      <input class="search" placeholder="Search a name…" value="${esc(rk.q)}" data-filter="rksearch">
      <label class="fchk ${rk.placed ? "on" : ""}"><input type="checkbox" data-sel="rkplaced" ${rk.placed ? "checked" : ""}> Placed only</label>
      <span class="fcount">${(rk.what === "player" ? d.pickups : d.team_matches ?? d.matches).toLocaleString()} ${rk.what === "player" ? "pickups" : "team matches"}${d.stale ? ` · ${d.stale} no longer count` : ""} · last ${d.last ? esc(ago(d.last)) : "–"}${d.off ? " · rounds off" : ""}</span></div>`;
  const pg = pager("rank", rows, 25);
  const mfit = d.metric_fit, mcol = rk.what === "player" && !!mfit;       // the metric Elo: players only, with a fit at this size
  const scol = rk.what === "player";                                        // the squad Elo (squads against squads): players only
  const W = scol ? 104 : 140;
  // an interval bar over the rows' own range: the single Elo a filled dot, the squad Elo a hollow one (two scales, two ranges)
  const mkBar = (val, lov, hiv, ok) => {
    const vs = rows.filter((r) => val(r) != null), lo = Math.min(...vs.map(lov)), hi = Math.max(...vs.map(hiv));
    const X = (v) => 6 + ((v - lo) / (hi - lo || 1)) * (W - 12);
    return (r, hollow) => val(r) == null ? "" : `<svg width="${W}" height="14" viewBox="0 0 ${W} 14" class="rkbar"><line x1="${X(lov(r))}" x2="${X(hiv(r))}" y1="7" y2="7" stroke="${css(LEAGUE_COLOR[r.league] || "--muted")}" stroke-width="3" stroke-linecap="round" opacity="${ok(r) ? 0.55 : 0.25}"/><circle cx="${X(val(r))}" cy="7" r="4" ${hollow ? `fill="${css("--panel")}" stroke-width="2" stroke` : "fill"}="${css(LEAGUE_COLOR[r.league] || "--muted")}" opacity="${ok(r) ? 1 : 0.5}"><title>${f(lov(r), 0)} – ${f(hiv(r), 0)}</title></circle></svg>`;
  };
  const bar = mkBar((r) => r.elo, (r) => r.lo, (r) => r.hi, (r) => r.placed);
  const sqVal = (r) => (r.squad_elo != null && r.squad_games ? r.squad_elo : null);
  const sqBar = mkBar(sqVal, (r) => r.squad_elo - 1.96 * r.squad_se, (r) => r.squad_elo + 1.96 * r.squad_se, (r) => r.squad_placed);
  const sub = (r) => r.entry === "player" ? (r.kind === "net" ? (r.run ? `net · ${runLink(r.run)}` : "net") : "rule-based") : r.sub === "mixed" ? "mixed" : r.sub === "net" ? "nets" : "";
  const body = pg.rows.map((r) => `<tr class="${r.placed ? "" : "dim"}"><td class="r muted">${r.rank}</td><td title="${esc(r.kind === "rules" ? "handmade AI" : r.model || "")}"><b>${esc(r.name)}</b> <span class="muted small">${sub(r)}</span></td><td>${leagueChip(r.league)}</td><td class="nowrap small">${madeText(r.made)}</td>
    <td class="r">${eloText(r.elo, 1.96 * r.se)}</td><td>${bar(r)}</td>${scol ? `<td class="r sqcol" title="${esc(`its squad: ${r.squad_games || 0} team games`)}">${sqVal(r) != null ? `${eloText(r.squad_elo, 1.96 * r.squad_se)}${r.squad_placed ? "" : ' <span class="small muted">placing</span>'}` : '<span class="muted">–</span>'}</td><td>${sqBar(r, true)}</td>` : ""}${mcol ? `<td class="r muted">${r.elo_m != null ? `${f(r.elo_m, 0)}<span class="pm">±${f((r.elo_m_hi - r.elo_m_lo) / 2, 0)}</span>` : "–"}</td>` : ""}<td class="r">${r.games}${r.placed ? "" : ' <span class="small muted">placing</span>'}</td>
    <td class="r nowrap">${r.w}–${r.d}–${r.l}</td><td class="r">${r.games && r.agf != null ? f(r.agf) : "–"}</td><td class="r">${r.games && r.aga != null ? f(r.aga) : "–"}</td><td class="r ${tone(r.agf - r.aga)}">${r.games && r.agf != null ? sgn(r.agf - r.aga) : "–"}</td></tr>`).join("");
  const th = (key, label, cls = "", tip = "") => `<th class="sort ${cls}" data-seg="rksort" data-val="${key}"${tip ? ` title="${esc(tip)}"` : ""}>${label}${rk.sort.key === key ? (rk.sort.dir > 0 ? " ↑" : " ↓") : ""}</th>`;
  const table = `<section class="card flush s12 sticky"><table class="rank"><thead><tr>${th("rank", "#", "r", "rank by Elo")}${th("name", `${noun[2]} <span class="muted small">${played.length} rated · ${esc(eloKind(rk.what))}</span>`)}${th("league", "League")}${th("made", "Created", "", `the day this ${noun[2].toLowerCase()} was created${rk.what === "player" ? " (a net player: the day its run finished)" : ""}`)}${th("elo", scol ? "Single Elo" : "Elo", "r", scol ? "the player alone among others: pickup sides of players drawn near its level (the average rule-based player is 1500)" : "")}<th></th>${scol ? th("squad", "Squad Elo", "r sqcol", "the Elo of a team of copies of this player (N at NvN), from its matches against every other player's squad. Squads play squads only; the average squad of a rule-based player is 1500. Its own scale: never compared with the single Elo") + "<th></th>" : ""}${mcol ? th("elo_m", `Metric Elo <span class="muted small">R² ${f(mfit.r2_loo, 2)}</span>`, "r", `its Elo predicted from how it plays (match metrics per 90 s; ± over its own traced pickups). Fit: ${mfit.players} players with ${mfit.min_matches}+ traced pickups, leave-one-out R² ${f(mfit.r2_loo, 2)}, rmse ${f(mfit.rmse_loo, 0)} Elo. It supports reading the Elo, never replaces it.`) : ""}${th("games", "Games", "r")}${th("wdl", "W–D–L", "r", "sorted by points per game (a draw is half a win)")}
    ${th("gf", "GF", "r", rk.what === "player" ? "goals scored per 90 s match by a side of this player and average players against a side of average players (adjusted for who was played)" : "goals scored per 90 s match against the average team (adjusted for who was played)")}${th("ga", "GA", "r", "goals conceded per 90 s match, adjusted the same way")}${th("gd", "GD", "r")}</tr></thead>
    <tbody>${body || `<tr><td colspan="${11 + (mcol ? 1 : 0) + (scol ? 2 : 0)}" class="muted">nothing matches</td></tr>`}</tbody></table>${pg.html}
    ${mcol ? `<p class="muted small pad">Metric Elo: the Elo predicted from the match metrics of a player's traced pickups (a ridge fit at ${rk.size}v${rk.size}, leave-one-out R² ${f(mfit.r2_loo, 2)}, ±${f(mfit.rmse_loo, 0)} Elo; <a href="#/docs/docs__match_metrics.md">Metric Elo</a>). It helps where the Elo intervals overlap; the Elo decides.</p>` : ""}</section>`;
  // history: the rating after each round, for the top 8 of the filtered list
  const top = rows.filter((r) => r.games).sort((a, b) => a.rank - b.rank).slice(0, 8);      // by Elo, whatever the table's order
  const series = top.map((r, i) => ({ name: r.name, color: css(PALETTE[i % PALETTE.length]), points: d.history.filter((h) => h.elo[r.id] != null).map((h) => ({ x: parseT(h.t), y: h.elo[r.id] })) }));
  const hist = `<section class="card s7">${cardHead("Rating history", `<span class="muted small">the top ${top.length} of the list, after every round</span>`)}${lineChart(series, { size: "m", time: true, key: "rkh", xTitle: "time", yTitle: "Elo", fmt: (v) => f(v, 0), emptyText: "The history starts with the next round" })}</section>`;
  const name = Object.fromEntries(d.rows.map((r) => [r.id, r.name]));
  const pr = pager("rkrecent", d.recent.slice().reverse(), 8);
  const rec = `<section class="card flush s5">${cardHead("Latest matches", '<span class="muted small">left side\'s goals first</span>')}<table class="mini"><tbody>${pr.rows.map((m) => `<tr><td class="muted small nowrap">${esc(ago(m.t))}</td><td class="r">${esc(name[m.a] || m.a)}</td><td class="r"><b>${m.ga}–${m.gb}</b></td><td>${esc(name[m.b] || m.b)}</td></tr>`).join("")}</tbody></table>${pr.html}</section>`;
  return head(filters) + `<div class="grid">${progressCard()}${playing ? playTable(rows, noun) : table}${hist}${rec}</div>`;
}
// the Play view: one row per player, the metrics of the chosen group per 90 s of play; green / red outside the middle half of the
// players on the better / worse side; dim: fewer traced matches than the reference needs
function playTable(rows, noun) {
  const P = rk.play;
  if (!P) return '<section class="card s12"><div class="empty">Loading the play profiles…</div></section>';
  if (P.error) return '<section class="card s12"><div class="empty">The play profiles could not be read (see the web app\'s log).</div></section>';
  const ms = (P.metrics || []).filter((m) => m.group === rk.group);
  const pg = pager("rank", rows, 25);
  const th = (key, label, cls = "", tip = "") => `<th class="sort ${cls}" data-seg="rksort" data-val="${key}"${tip ? ` title="${esc(tip)}"` : ""}>${label}${rk.sort.key === key ? (rk.sort.dir > 0 ? " ↑" : " ↓") : ""}</th>`;
  const cell = (r, m) => {
    const v = rkPlayVal(r, m.key), ref = P.ref[m.key];
    if (v == null) return '<td class="r muted">–</td>';
    const cls = !ref || !m.better ? "" : v > ref.q3 ? (m.better === "higher" ? "pos" : "neg") : v < ref.q1 ? (m.better === "higher" ? "neg" : "pos") : "";
    return `<td class="r ${cls}">${f(v, m.dec)}</td>`;
  };
  const body = pg.rows.map((r) => {
    const t = P.players[r.id]?.matches || 0;
    return `<tr class="${t >= P.min_matches ? "" : "dim"}"><td class="r muted">${r.rank}</td><td><b>${esc(r.name)}</b> <span class="muted small">${r.kind === "net" ? (r.run ? `net · ${runLink(r.run)}` : "net") : "rule-based"}</span></td><td>${leagueChip(r.league)}</td>
      <td class="r">${eloText(r.elo, 1.96 * r.se)}</td><td class="r">${t || '<span class="muted">–</span>'}</td>${ms.map((m) => cell(r, m)).join("")}</tr>`;
  }).join("");
  const med = `<tr class="muted small"><td></td><td>median of the players</td><td></td><td></td><td></td>${ms.map((m) => `<td class="r">${P.ref[m.key] ? f(P.ref[m.key].med, m.dec) : "–"}</td>`).join("")}</tr>`;
  return `<section class="card flush s12 sticky"><table class="rank"><thead><tr>${th("rank", "#", "r", "rank by Elo")}${th("name", noun[2])}${th("league", "League")}${th("elo", "Elo", "r")}${th("traced", "Traced", "r", "pickups traced (the match metrics), of its current file")}
    ${ms.map((m) => th("m:" + m.key, esc(m.label), "r", "per 90 s of play" + (m.better ? ` · better ${m.better}` : " · style"))).join("")}</tr></thead>
    <tbody>${med}${body || `<tr><td colspan="${5 + ms.length}" class="muted">nothing matches</td></tr>`}</tbody></table>${pg.html}
    <p class="muted small pad">Per 90 s of play, metrics v${P.version} (<a href="#/docs/docs__match_metrics.md">definitions</a>). Dim: fewer than ${P.min_matches} traced matches. New pickups are traced as they are played; <span class="mono">python3 -m elo metrics</span> fills older ones.</p></section>`;
}
