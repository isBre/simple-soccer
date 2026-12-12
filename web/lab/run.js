// The Lab (web/lab/core.js has the overview): one run's page (summary, training, evaluation, player, setup).
"use strict";

// ---------- RUN ----------
const TABS = [["summary", "Summary"], ["training", "Training"], ["evaluation", "Evaluation"], ["player", "Player"], ["setup", "Setup"]];
const OLD_TABS = { config: "setup", play: "player", behaviour: "player", scouting: "player" };   // links from before the Player tab
function viewRun(name, tab) {
  const d = state.detail[name]; ensureDetail(name);
  if (!d) return '<div class="empty">Loading…</div>';
  if (d.error) return `<div class="empty">${esc(d.error)}</div>`;
  tab = TABS.some((t) => t[0] === tab) ? tab : OLD_TABS[tab] || "summary";
  return runHead(d, name) + `<nav class="tabs">${TABS.map(([t, l]) => `<a class="${t === tab ? "on" : ""}" href="#/run/${encodeURIComponent(name)}/${t}">${l}</a>`).join("")}</nav>`
    + ({ summary: runSummary, training: runTraining, evaluation: runEvaluation, player: runPlayer, setup: runSetup }[tab])(d);
}
// the header: name, state, what it changes and its notes (2 lines, "more" opens them) on the left; the facts on the right
function runHead(d, name) {
  const st = d.status || {}, row = d.row || {}, spec = st.spec || {};
  const fact = (k, v) => (v ? `<dt>${k}</dt><dd>${v}</dd>` : "");
  const facts = fact("update", row.update != null ? `<b>${row.update}</b>${row.target ? " / " + row.target : ""}` : "") + fact("started", row.started ? ago(row.started) : "")
    + fact("finished", row.finished ? ago(row.finished) : "") + fact("from", row.start ? esc(shortVal(row.start)) : "") + fact("control", row.control ? runLink(row.control) : "")
    + fact("commit", st.git_commit ? `<span class="mono">${esc(st.git_commit)}</span>${st.git_dirty ? " (dirty)" : ""}` : "") + fact("restarts", (st.restarts || []).length || "")
    + `<dt></dt><dd><a href="/api/v1/run/${encodeURIComponent(name)}" target="_blank">JSON</a> · <button class="linkbtn" data-copy="${esc(name)}">copy summary</button></dd>`;
  const text = row.notes || (row.state === "imported" ? "Imported from an older run (no spec)." : "");
  return `<div class="crumbs"><a href="#/runs">Runs</a> / ${esc(name)}</div>
    <div class="run-head"><div class="min0"><div class="strip-title"><h1>${runLink(name)}</h1>${badge(row.state)}</div>
        ${row.state === "imported" ? "" : `<div class="chips">${chips({ net: row.net, stage: row.stage, curriculum: row.curriculum, rewards_changed_vs_minimal: row.rewards_changed_vs_minimal, args: spec.args || {} })}</div>`}
        ${notes("run:" + name, text, 2)}</div>
      <dl class="facts">${facts}</dl></div>`;
}
// the run's Elo: its player's rating (the best checkpoint as a player, in pickups near its level) and its squad's (copies of it, the
// against squads) once placed, the estimates of its
// checkpoints during training, the start net
function runElo(d) {
  const row = (state.ov?.runs || []).find((r) => r.name === d.run) || {}, e = row.elo, es = d.estimates || [], est = es[es.length - 1];
  return { e: e && e.games ? e : null, est, se: d.start_elo, g: ladderGoals(e && e.games ? e : null, est) };
}
function runSummary(d) {
  const { e, est, se, g } = runElo(d);
  const cur = e ? e.elo : est ? est.elo : null, dStart = cur != null && se ? cur - se.elo : null;
  const goalSub = (v) => `per match vs the average rated team${v != null ? " · ±" + f(1.96 * v) : ""}${g?.est ? " · estimate" : ""}`;
  const kp = `<div class="kpis">
    ${kpi(e && e.player_name ? `Single Elo <span class="muted">${esc(e.player_name)}</span>` : "Single Elo", e ? eloText(e.elo, (e.hi - e.lo) / 2) : "–", e ? (e.placed ? `#${e.rank} of the players · ${e.games} pickups · ${e.w}–${e.d}–${e.l}` : `placing: ${e.games} pickups`) : "no player yet (its best checkpoint becomes one when it finishes)")}
    ${kpi(`<span title="${esc("the Elo of a team of copies of its player (N at NvN), from its matches against every other player's squad. Squads play squads only; the average squad of a rule-based player is 1500. Its own scale: never compared with the single Elo")}">Squad Elo</span>`, e && e.squad_elo != null && e.squad_games ? eloText(e.squad_elo, (e.squad_hi - e.squad_lo) / 2) : "–", e && e.squad_elo != null && e.squad_games ? `${e.squad_games} team games${e.squad_placed ? "" : " · placing"}${e.squad_agf != null ? ` · GF ${f(e.squad_agf)} GA ${f(e.squad_aga)}` : ""}` : "comes when its player is placed")}
    ${kpi(`Metric Elo <span class="muted" title="its Elo predicted from how it plays (elo/metrics.py): supports reading the Elo, never replaces it">from its play</span>`, e && e.elo_m != null ? eloText(e.elo_m, (e.elo_m_hi - e.elo_m_lo) / 2) : "–", e && e.elo_m != null ? `<a href="#/run/${encodeURIComponent(d.run)}/play">why →</a> · ± its own traced matches` : "comes with 30 traced pickups")}
    ${kpi(`Estimated Elo <span class="muted">${est ? "u" + est.update : ""}</span>`, est ? eloText(est.elo, 1.96 * est.se, true) : "–", est ? `${est.games} games · ${est.w}–${est.d}–${est.l}` : "comes with every check")}
    ${kpi("vs start net", dStart != null ? sgn(dStart, 0) : "–", se ? `${esc(se.name)} ${se.estimate ? "~" : ""}${f(se.elo, 0)}${se.estimate ? " (estimate u0)" : ""}` : "start net not rated", tone(dStart))}
    ${kpi("Goals scored", g ? f(g.gf) : "–", g ? goalSub(g.gf_se) : "")}
    ${kpi("Goals conceded", g ? f(g.ga) : "–", g ? goalSub(g.ga_se) : "")}
    ${kpi("Goal difference", g ? sgn(g.gd) : "–", g ? "scored − conceded" : "", tone(g?.gd))}</div>`;
  return `${kp}<div class="grid">
    <section class="card s6">${cardHead("Estimated Elo", '<span class="muted small">each check · 95% interval</span>')}${estChart(d, "m", "sum")}</section>
    <section class="card s6">${cardHead("Goals per match", '<span class="muted small">estimates · vs the average rated team</span>')}${estGoalsChart(d, "m", "sum")}</section>
    <section class="card s12">${cardHead("Training points", `<span class="muted small">sampled play during training, a trend signal</span>${smoothControl()}`)}${trainingChart(d, "m", "run")}</section></div>`;
}
function runTraining(d) {
  const p = d.ppo || [], t = d.training || [], a = state.smooth;
  const small = (title, sub, yTitle, series, opt = {}) => `<section class="card s4">${cardHead(title, sub ? `<span class="muted small">${sub}</span>` : "")}${lineChart(series, { size: "s", xTitle: "update", yTitle, ...opt })}</section>`;
  const s = (k, c, name, extra = {}) => ({ name, color: css(c), points: ema(p.map((r) => ({ x: r.upd, y: r[k] })), a), ...extra });
  const hasTeacher = p.some((r) => r.kl_teacher != null);
  const terms = d.terms || [];
  const keys = [...new Set(terms.flatMap((r) => Object.keys(r).filter((k) => k !== "upd")))];
  const recent = terms.slice(-20);
  const means = keys.map((k) => ({ k, v: recent.reduce((acc, r) => acc + (r[k] || 0), 0) / Math.max(recent.length, 1) })).filter((m) => m.v).sort((x, y) => Math.abs(y.v) - Math.abs(x.v));
  const tot = means.reduce((acc, m) => acc + Math.abs(m.v), 0) || 1;
  const shareSeries = means.slice(0, 8).map((m, i) => ({ name: TERM_LABEL[m.k] || m.k, color: css(PALETTE[i % PALETTE.length]), points: ema(terms.map((r) => { const tt = keys.reduce((acc, kk) => acc + Math.abs(r[kk] || 0), 0) || 1; return { x: r.upd, y: (100 * Math.abs(r[m.k] || 0)) / tt }; }), a) }));
  const table = means.map((m) => `<tr><td>${esc(TERM_LABEL[m.k] || m.k)}</td><td class="r ${tone(m.v)}">${sgn(m.v * DECISIONS_PER_MATCH, 2)}</td><td class="r">${f((100 * Math.abs(m.v)) / tot, 0)}%</td></tr>`).join("");
  return `<div class="toolbar">${smoothControl()}</div><div class="grid">
    ${small("Approx. KL per update", "healthy 0.001–0.02", "KL", [s("kl", "--c1", "KL")], { bands: [{ y0: 0.001, y1: 0.02, color: "var(--good)" }], fmt: (v) => f(v, 4), key: "kl" })}
    ${small("Clip fraction", "samples clipped by PPO", "share", [s("clipfrac", "--c2", "clip fraction")], { fmt: (v) => f(v, 3), key: "cf" })}
    ${small("Critic explained variance", "1 = perfect values", "explained var.", [s("ev", "--c3", "explained variance")], { yMax: 1, key: "evr" })}
    ${small("Move entropy", "randomness of the moves", "entropy", [s("ent_move", "--c4", "move")], { key: "em" })}
    ${small("Kick entropy", "", "entropy", [s("ent_kick", "--c5", "kick")], { fmt: (v) => f(v, 3), key: "ek" })}
    ${hasTeacher ? small("Teacher KL", "distance to the teacher, and its weight", "KL", [s("kl_teacher", "--c6", "KL to teacher"), s("kl_w", "--c7", "weight", { dashed: true })], { key: "klt" })
      : small("Decisions / s", "simulation speed", "decisions / s", [{ name: "dec/s", color: css("--c6"), points: t.map((r) => ({ x: r.upd, y: r.dps })) }], { key: "dps", yMin: 0 })}
    <section class="card s7">${cardHead("Reward composition", '<span class="muted small">share of |reward| per term</span>')}${lineChart(shareSeries, { size: "m", yMin: 0, key: "terms", xTitle: "update", yTitle: "share %", fmt: (v) => f(v, 1) + "%" })}</section>
    <section class="card flush s5">${cardHead("Reward per player and match", '<span class="muted small">mean of the last 20 updates</span>')}<table><thead><tr><th>Term</th><th class="r">per match</th><th class="r">share</th></tr></thead><tbody>${table || '<tr><td colspan="3" class="muted">no data</td></tr>'}</tbody></table></section></div>`;
}
function runEvaluation(d) {
  loadRanking();
  const { e, se } = runElo(d), es = d.estimates || [];
  const name = Object.fromEntries((rk.data?.rows || []).map((r) => [r.id, r.name]));
  const pick = es.find((x) => x.update === state.estPick[d.run]) || es[es.length - 1];
  const pg = pager("est:" + d.run, es.slice().reverse(), 10);
  const rowsE = pg.rows.map((x) => `<tr class="${x === pick ? "focus" : ""}"><td>u${x.update}${x.update === 0 ? ' <span class="muted small">start net</span>' : ""}</td><td class="r">${eloText(x.elo, 1.96 * x.se)}</td>
    <td class="r">${f(x.gf)}</td><td class="r">${f(x.ga)}</td><td class="r ${tone(x.gf - x.ga)}">${sgn(x.gf - x.ga)}</td><td class="r nowrap">${x.w}–${x.d}–${x.l}</td><td class="r muted small">${f(x.raw_gf)} – ${f(x.raw_ga)}</td><td class="r">${x.games}</td></tr>`).join("");
  const ladderRow = e ? `<tr class="lad"><td><b>rated</b> <span class="muted small">${esc(e.player_name || "its player")}</span></td><td class="r">${eloText(e.elo, (e.hi - e.lo) / 2)}</td><td class="r">${f(e.agf)}</td><td class="r">${f(e.aga)}</td><td class="r ${tone(e.agf - e.aga)}">${sgn(e.agf - e.aga)}</td><td class="r nowrap">${e.w}–${e.d}–${e.l}</td><td class="r muted small">${f(e.gf / e.games)} – ${f(e.ga / e.games)}</td><td class="r">${e.games}${e.placed ? "" : ' <span class="muted small">placing</span>'}</td></tr>` : "";
  const squadRow = e && e.squad_elo != null && e.squad_games ? `<tr class="lad"><td><b>squad</b> <span class="muted small">copies of it</span></td><td class="r">${eloText(e.squad_elo, (e.squad_hi - e.squad_lo) / 2)}</td><td class="r">${f(e.squad_agf)}</td><td class="r">${f(e.squad_aga)}</td><td class="r ${tone(e.squad_agf - e.squad_aga)}">${e.squad_agf != null ? sgn(e.squad_agf - e.squad_aga) : "–"}</td><td></td><td></td><td class="r">${e.squad_games}${e.squad_placed ? "" : ' <span class="muted small">placing</span>'}</td></tr>` : "";
  const startRow = se && se.games && !se.estimate ? `<tr class="dim"><td>start net <span class="muted small">${esc(se.name)}</span></td><td class="r">${eloText(se.elo, (se.hi - se.lo) / 2)}</td><td class="r">${f(se.agf)}</td><td class="r">${f(se.aga)}</td><td class="r">${se.agf != null ? sgn(se.agf - se.aga) : "–"}</td><td></td><td></td><td class="r">${se.games}</td></tr>` : "";
  const table = `<section class="card flush s7">${cardHead("Single Elo, squad Elo and goals", '<span class="muted small">single: in pickups near its level · squad: a team of copies of it · goals per 90 s match against average opposition · raw = as played</span>')}<table><thead><tr><th>Checkpoint</th><th class="r">Elo</th><th class="r">GF</th><th class="r">GA</th><th class="r">GD</th><th class="r">W–D–L</th><th class="r">raw GF – GA</th><th class="r">Games</th></tr></thead>
    <tbody>${ladderRow}${squadRow}${rowsE || (ladderRow ? "" : '<tr><td colspan="8" class="muted">No estimate yet: one comes with every check (every fast_every updates, 100 by default).</td></tr>')}${startRow}</tbody></table>${pg.html}</section>`;
  const sel = es.length ? `<select data-estpick="${esc(d.run)}">${es.map((x) => `<option value="${x.update}" ${x === pick ? "selected" : ""}>u${x.update}</option>`).join("")}</select>` : "";
  const ms = (pick?.matches || []).slice().sort((a, b) => b.opp_elo - a.opp_elo || a.side - b.side), pm = pager("estm:" + d.run, ms, 12);
  const matches = pick ? `<section class="card flush s5">${cardHead(`Matches of the estimate ${sel}`, `<span class="muted small">${pick.games} games${pick.seconds ? " · took " + dur(pick.seconds) : ""}</span>`)}<table class="mini"><thead><tr><th>${pick.matches?.[0]?.mates ? "With · against" : "Opponent"}</th><th class="r">Their Elo</th><th class="r">Score</th><th class="r">Side</th></tr></thead><tbody>${pm.rows.map((m) => `<tr><td>${m.mates ? `<span class="muted small">${esc(m.mates.map((x) => name[x] || x).join(" + ") || "alone")} ·</span> ` : ""}${esc(name[m.opp] || m.opp)}</td><td class="r">${m.opp_elo}</td><td class="r ${tone(m.gf - m.ga)}"><b>${m.gf}–${m.ga}</b></td><td class="r muted small">${m.side ? "away" : "home"}</td></tr>`).join("")}</tbody></table>${pm.html}
    <p class="muted small pad">Opponents mixed: half spread over the ratings, half near its level.</p></section>` : "";
  return `<div class="grid"><section class="card s6">${cardHead("Estimated Elo", '<span class="muted small">each check · 95% interval</span>')}${estChart(d, "m", "ev")}</section>
    <section class="card s6">${cardHead("Goals per match", '<span class="muted small">estimates · vs the average rated team</span>')}${estGoalsChart(d, "m", "ev")}</section>
    ${table}${matches}</div>`;
}
// ---------- PLAYER ----------
// how the run's player plays (elo/metrics.py card: the match metrics of its traced pickups, per 90 s of play, each with its
// percentile among every player of the size with enough traced matches), docs/lab_design.md "Percentile row" and "Pitch heatmap":
// who it is (tags, style, players it plays like), its Elo and metric Elo, the key stats the Game's player page leads with, every
// metric as a percentile row by group (a click opens its density strip with the five strongest players as marks), and where it
// stands (one heatmap from its pickups) next to its style numbers
const TOP_COLORS = ["--c5", "--c1", "--c3", "--c4", "--c2"];
const PLAY_GROUPS = ["Attack", "Creating", "Passing", "Dribbling", "Defending", "Keeping", "Work"];
const STYLE_GROUPS = ["Position", "Talk"];                     // no better side: where it stands and what it calls (grey)
const quantile = (xs, q) => { const a = [...xs].sort((x, y) => x - y), p = (a.length - 1) * q, i = Math.floor(p); return a[i] + (a[Math.min(i + 1, a.length - 1)] - a[i]) * (p - i); };
// the density strip (docs/lab_design.md): a kernel density of the reference values (vals), coloured marks on it, this value
// (v) as a vertical line and one phrase ("higher than k of n <noun>"); green / red only outside the middle half, on the better /
// worse side. The expanded view of a percentile row.
function densityStrip(v, vals, dec, better, color, marks, noun, me) {
  if (vals.length < 2 || v == null) return null;
  const n = vals.length, q1 = quantile(vals, 0.25), q3 = quantile(vals, 0.75);
  // kernel density of the values (Silverman's bandwidth): a curve that follows the data, two humps where there are two
  // groups, a one-sided pile where many share a value (no fitted bell)
  const mean = vals.reduce((a, b) => a + b, 0) / n, sd = Math.sqrt(vals.reduce((a, b) => a + (b - mean) ** 2, 0) / (n - 1));
  const spread = Math.max(...vals) - Math.min(...vals) || Math.abs(mean) || 1;
  const h = Math.max(0.9 * Math.min(sd, (q3 - q1) / 1.34 || sd) * n ** -0.2, spread / 25);
  const dens = (x) => vals.reduce((a, xi) => a + Math.exp(-0.5 * ((x - xi) / h) ** 2), 0);
  const floor = Math.min(v, ...vals) >= 0 ? 0 : -Infinity;      // counts, distances, shares: never below zero
  const lo = Math.max(floor, Math.min(v, ...vals) - 2 * h), hi = Math.max(v, ...vals) + 2 * h;
  const W = 300, H = 56, base = H - 8, X = (x) => 8 + ((x - lo) / (hi - lo)) * (W - 16);
  const xs = Array.from({ length: 81 }, (_, i) => lo + ((hi - lo) * i) / 80), top = Math.max(...xs.map(dens)) || 1;
  const Y = (x) => base - (dens(x) / top) * (base - 6);
  const line = xs.map((x, i) => (i ? "L" : "M") + X(x).toFixed(1) + "," + Y(x).toFixed(1)).join("");
  let g = `<path d="${line}L${X(hi).toFixed(1)},${base}L${X(lo).toFixed(1)},${base}Z" fill="var(--muted)" opacity=".14"/>`;
  g += `<path d="${line}" fill="none" stroke="var(--muted)" stroke-width="1.6" stroke-linejoin="round"/>`;
  g += `<line x1="8" x2="${W - 8}" y1="${base}" y2="${base}" stroke="var(--line)"/>`;
  for (const m of marks || []) {                                   // the references named on the curve (the top players)
    if (m.x == null) continue;
    g += `<circle cx="${X(m.x)}" cy="${Y(m.x)}" r="4" fill="${m.color}" stroke="var(--panel)" stroke-width="1.5"><title>${esc(m.title)}: ${f(m.x, dec)}</title></circle>`;
  }
  const vx = X(v);
  g += `<line x1="${vx}" x2="${vx}" y1="4" y2="${base}" stroke="${color}" stroke-width="2"><title>${esc(me)}: ${f(v, dec)}</title></line>`;
  const below = vals.filter((x) => x < v).length, above = vals.filter((x) => x > v).length, tie = n - below - above;
  const say = (better === "lower" ? `lower than ${above} of ${n} ${noun}` : `higher than ${below} of ${n} ${noun}`) + (tie ? `, level with ${tie}` : "");
  const out = v < q1 ? "low" : v > q3 ? "high" : "";
  const cls = !out || !better ? "" : (out === "high") === (better === "higher") ? "pos" : "neg";
  return { svg: `<svg viewBox="0 0 ${W} ${H}" class="bh-gauss">${g}</svg>`, say, cls, q1, q3 };
}
// a metric's value as the pages say it: a ratio in % with what it counts ("62% · 55 shots"), a rate with its 95% interval
function metricValue(m) {
  if (m.v == null) return { v: "–", sub: "" };
  const pct = m.key.endsWith("_pct");
  const v = pct ? `${Math.round(m.v)}%` : Math.abs(m.v) >= 1000 ? Math.round(m.v).toLocaleString("en") : f(m.v, m.dec);
  const cd = m.ci != null && m.ci > 0 && m.ci < 0.5 * 10 ** -m.dec ? m.dec + 1 : m.dec;   // an interval that would round to 0
  const sub = m.of && m.n != null ? `${Number(m.n).toLocaleString("en")} ${m.of}` : m.ci != null ? `±${Math.abs(m.ci) >= 1000 ? Math.round(m.ci) : f(m.ci, cd)}` : "";
  return { v, sub };
}
// the percentile row (docs/lab_design.md): label · value · a 0-100 track (middle half shaded, the median ticked) with the player
// as a dot · the percentile. Directional metrics use dir_pct (right is better; green / red outside the middle half); style metrics
// (no better side) the raw percentile, grey. opts: open (key of state.open), extra (html under the row when open), tag (a chip)
function pctRow(m, opts = {}) {
  const p = m.better ? m.dir_pct : m.pct, { v, sub } = metricValue(m);
  const cls = !m.better || p == null ? "" : p > 75 ? "pos" : p < 25 ? "neg" : "";
  const tip = (m.hint ? m.hint + ". " : "") + (m.better ? `Better than ${p}% of the players (${m.better} is better)` : `More than ${p}% of the players (style: no better side)`);
  const open = opts.open && state.open[opts.open];
  return `<div class="pr${opts.open ? " click" : ""}${open ? " open" : ""}"${opts.open ? ` data-open="${esc(opts.open)}"` : ""} title="${p == null ? "no reference yet" : tip}">
    <span class="pr-l">${esc(m.label)}${opts.tag ? ` <span class="pp-tag sm">${esc(opts.tag)}</span>` : ""}</span>
    <span class="pr-v">${v}${sub ? ` <small>${sub}</small>` : ""}</span>
    <span class="pr-t"><i class="pr-band"></i><i class="pr-med"></i>${p != null ? `<b class="pr-dot ${cls}${m.better ? "" : " style"}" style="left:${p}%"></b>` : ""}</span>
    <span class="pr-p">${p ?? "–"}</span></div>${open && opts.extra ? `<div class="pr-x">${opts.extra}</div>` : ""}`;
}
// one heatmap on a pitch (docs/lab_design.md "Pitch heatmap"): shares of time per cell of a gx x gy grid, attacking right, on a
// linear scale (one player's time is spread thin: a square root would flatten it), with
// ticks on the bottom edge for the player's average depth and the median player's (depth: -1 own goal line .. +1 the other)
function pitchHeat(grid, gx, gy, depth, medDepth) {
  const W = 480, H = 226, cw = W / gx, ch = H / gy, mx = Math.max(...grid, 1e-9), base = css("--c3");
  let g = `<rect width="${W}" height="${H}" fill="var(--panel-2)"/>`;
  grid.forEach((v, i) => { if (v > 0) g += `<rect x="${((i % gx) * cw).toFixed(1)}" y="${(Math.floor(i / gx) * ch).toFixed(1)}" width="${cw.toFixed(1)}" height="${ch.toFixed(1)}" fill="${base}" opacity="${(0.04 + 0.96 * (v / mx)).toFixed(3)}"><title>${f(100 * v, 1)}% of the time</title></rect>`; });
  const box = H * 0.63, bw = W * 0.13;
  g += `<g fill="none" stroke="var(--line)"><rect x=".5" y=".5" width="${W - 1}" height="${H - 1}"/><line x1="${W / 2}" x2="${W / 2}" y1="0" y2="${H}"/><circle cx="${W / 2}" cy="${H / 2}" r="${H * 0.18}"/>
    <rect x="0" y="${(H - box) / 2}" width="${bw}" height="${box}"/><rect x="${W - bw}" y="${(H - box) / 2}" width="${bw}" height="${box}"/></g>`;
  g += `<rect x="0" y="${H / 2 - H * 0.19}" width="4" height="${H * 0.38}" fill="var(--muted)"/><rect x="${W - 4}" y="${H / 2 - H * 0.19}" width="4" height="${H * 0.38}" fill="var(--bad)"/>`;
  const X = (d) => Math.max(6, Math.min(W - 6, ((d + 1) / 2) * W)), tri = (x, fill, stroke, t) => `<path d="M${x - 6},${H + 11}L${x + 6},${H + 11}L${x},${H + 2}Z" fill="${fill}" stroke="${stroke}" stroke-width="1.5"><title>${t}</title></path>`;
  if (medDepth != null) g += tri(X(medDepth), "var(--panel)", "var(--muted)", `the median player's average depth ${f(medDepth, 2)}`);
  if (depth != null) g += tri(X(depth), "var(--ink)", "var(--ink)", `its average depth ${f(depth, 2)}`);
  return `<svg viewBox="0 0 ${W} ${H + 13}" class="pitchheat">${g}</svg>`;
}
onSeg.ppheat = (v) => { state.ppheat = v; rerender(); };
function runPlayer(d) {
  const p = d.play;
  if (!p) return '<div class="empty">No player yet: the run\'s best checkpoint becomes a player when it finishes, and its pickups are traced from then on.</div>';
  if (p.error) return `<div class="empty">The play profile could not be read (${esc(p.error)}).</div>`;
  const c = p.card;
  if (!c) return `<div class="empty">${esc(p.name)} has no traced pickups at ${p.size}v${p.size} yet. New pickups are traced as they are played; <span class="mono">python3 -m elo metrics --size ${p.size}</span> replays older ones.</div>`;
  const me = css("--ink"), top = p.top || [], st = c.style || {}, byKey = Object.fromEntries(c.metrics.map((m) => [m.key, m]));
  const tagOf = {};                                               // metric -> the tag it earns (soccer/metrics/style.py TAGS)
  for (const t of st.tags || []) for (const e of t.evidence || []) tagOf[e.key] = t.label;
  const n = (c.metrics.find((m) => m.values) || {}).values?.length || 0;
  const strip = (m) => {
    const gz = densityStrip(m.v, m.values || [], m.dec, m.better, me, top.map((t, i) => ({ x: t.v[m.key], color: css(TOP_COLORS[i]), title: `${t.name} (${t.elo})` })), "players", c.name);
    return gz ? `${gz.svg}<div class="bh-f"><span class="${gz.cls}">${gz.say}</span><span class="muted">typical ${f(gz.q1, m.dec)}–${f(gz.q3, m.dec)}</span></div>` : '<span class="muted small">no reference yet</span>';
  };
  const row = (m, tag, key = "pr:") => pctRow(m, { open: key + m.key, extra: state.open[key + m.key] ? strip(m) : "", tag });
  // who it is: name, tags (their evidence on hover), its style in a sentence, the players it plays like, the Game's page
  const tagChips = (st.tags || []).map((t) => `<span class="pp-tag" title="${esc(t.evidence.map((e) => `${e.label} ${f(e.v, 2)} (top ${Math.max(1, e.lower ? e.pct : 100 - e.pct)}%${e.lower ? ", lowest first" : ""})`).join("; "))}">${esc(t.label)}</span>`).join("");
  const like = (st.like || []).map((x) => `<a href="#/game/players/${encodeURIComponent(x.id.split(":").pop())}">${esc(x.name)}</a>`).join(", ");
  const head = `<section class="card pp-head"><div class="min0"><div class="pp-name"><h2>${esc(c.name)}</h2><span class="muted small">net · this run's player · ${c.size}v${c.size}</span></div>
      <div class="pp-style">${tagChips}${st.text ? `<span>${esc(st.text)}</span>` : st.enough === false ? '<span class="muted">its style comes with 30 traced pickups</span>' : ""}${like ? `<span class="muted">Plays like ${like}.</span>` : ""}</div></div>
    <a class="pp-game" href="#/game/players/${encodeURIComponent(p.game_id || c.id.split(":").pop())}">Open in the Game ›</a></section>`;
  const keys = (c.key_stats || []).map((k) => byKey[k]).filter((m) => m && m.v != null);
  const groupHtml = (g) => {
    const ms = c.metrics.filter((m) => m.group === g && m.v != null);
    if (!ms.length) return "";
    const gs = c.groups?.[g];
    return `<div class="pr-group"><h3 class="pr-gh"><span>${esc(g)}</span>${gs != null ? `<span title="the mean percentile of its metrics, turned so that higher is better">avg ${gs}</span>` : ""}</h3>${ms.map((m) => row(m, tagOf[m.key])).join("")}</div>`;
  };
  const styleRows = c.metrics.filter((m) => STYLE_GROUPS.includes(m.group) && m.v != null).map((m) => row(m, tagOf[m.key])).join("");
  const legend = top.map((t, i) => `<span class="bh-k"><i style="background:${css(TOP_COLORS[i])}"></i>${t.run ? `<a href="#/run/${encodeURIComponent(t.run)}">${esc(t.name)}</a>` : esc(t.name)} <span class="muted small">${t.elo}</span></span>`).join("");
  const scale = `per 90 s of play (one rated match) · percentile among the ${n} players with ${c.min_matches}+ traced pickups`;
  return `<div class="pp">${head}${metricCard(p, c)}
    ${c.shown ? "" : `<p class="neg small">Fewer than ${c.min_matches} traced pickups: the numbers are still rough.</p>`}
    <section class="card">${cardHead("Key stats", `<span class="muted small">${scale} · the ten the Game's player page shows</span>`)}<div class="pr-cols">${keys.map((m) => row(m, tagOf[m.key], "prk:")).join("")}</div></section>
    <section class="card">${cardHead("Every metric", '<span class="muted small">band: the middle half of the players · tick: the median · right is better · click a row for its spread</span>')}
      <div class="pr-cols groups">${PLAY_GROUPS.map(groupHtml).join("")}</div>
      <p class="muted small">Pickup sides are random, so a profile averages over many teammates and opponents. Green / red: outside the middle half, on the better / worse side. A row's spread marks the five highest-rated players: <span class="bh-legend inl">${legend}</span>. Definitions: <a href="#/docs/docs__match_metrics.md">match metrics</a>.</p></section>
    ${wherePlays(p, c, byKey, styleRows)}</div>`;
}
// where it stands: one heatmap from its pickups (elo/metrics.py heat) next to its style numbers (Position and Talk, no better side)
function wherePlays(p, c, byKey, styleRows) {
  const h = p.heat, part = state.ppheat || "all";
  const depth = byKey.depth || {};
  const pitchHtml = h && !h.error && h[part]
    ? `${pitchHeat(h[part], h.gx, h.gy, depth.v, depth.med)}<div class="ph-leg"><span><i class="me"></i>its average depth</span><span><i></i>the median player's</span><span>${h.matches} pickups · attacking right</span></div>`
    : `<div class="empty">${h?.error ? esc(h.error) : `No position grid yet: it is kept for every pickup from now on; <span class="mono">python3 -m elo metrics --heat --size ${c.size}</span> replays older ones.`}</div>`;
  return `<section class="card">${cardHead("Where it plays", seg("ppheat", [["all", "All play"], ["in", "Our ball"], ["out", "Their ball"]], part))}
    <div class="grid pp-where"><div class="s6">${pitchHtml}</div><div class="s6"><h3 class="pr-gh"><span>Style</span><span>no better side</span></h3>${styleRows}
      <p class="muted small">Its tags come from these and the rows above: top fifth of the players on their numbers.</p></div></div></section>`;
}
// the KPI row: its Elo and its squad's (they judge the run), its metric Elo (elo/metrics.py predicted: the Elo predicted from how it plays, muted,
// never alone), their difference and the sample; under it the three metrics that move the metric Elo most from the median player
function metricCard(p, c) {
  const m = p.metric || {}, fit = m.fit, has = !m.error && fit && m.elo_m != null;
  const why = m.error ? `Metric Elo: ${esc(m.error)}` : !fit ? `No metric Elo at ${c.size}v${c.size}: ${esc(m.reason || "no fit yet")}.` : m.elo_m == null ? "Metric Elo: from 30 traced pickups." : "";
  const push = (m.push || []).map((x) => `<span class="chip" title="${esc(x.label)}: ${f(x.v, 2)} per 90 s (or average) against the median player's ${f(x.med, 2)}"><b class="${tone(x.elo)}">${sgn(x.elo, 0)}</b> ${esc(x.label)}</span>`).join(" ");
  return `<div class="kpis">
    ${kpi("Single Elo", m.elo != null ? eloText(m.elo, (m.hi - m.lo) / 2) : "–", m.placed ? "pickups near its level" : "placing")}
    ${kpi("Squad Elo", m.squad_elo != null && m.squad_games ? eloText(m.squad_elo, (m.squad_hi - m.squad_lo) / 2) : "–", m.squad_elo != null ? `a team of copies of it · ${m.squad_games} team games` : "a team of copies of it")}
    ${kpi("Metric Elo", has ? `<span class="muted">${eloText(m.elo_m, (m.elo_m_hi - m.elo_m_lo) / 2)}</span>` : "–", has ? `<span title="a ridge fit of the Elo of every player with ${fit.min_matches}+ traced pickups at ${c.size}v${c.size} on its metrics per 90 s; leave-one-out over ${fit.players} players, split-half reliability ${f(fit.split_half, 2)}">from its play · R² ${f(fit.r2_loo, 2)} · ±${f(fit.rmse_loo, 0)} rmse</span>` : "from its play")}
    ${kpi("Elo − metric Elo", has && m.elo != null ? sgn(m.elo - m.elo_m, 0) : "–", "+ : it wins more than its play says")}
    ${kpi("Sample", `${c.matches}`, `traced pickups · ${f(c.minutes, 0)} min · metrics v${c.version}`)}</div>
    ${push ? `<p class="small pp-push">Moves its metric Elo most from the median player: ${push} <a class="muted" href="#/docs/docs__match_metrics.md">what is the metric Elo?</a></p>` : why ? `<p class="muted small">${why}</p>` : ""}`;
}
// ---------- SETUP ----------
// how the run was trained (dashboard.training_setup), as four tables: what the net sees, what it can do, what it is rewarded for,
// how it learns. Highlighted (.hl) = differs from the minimal reward set / the Lab's default
const OPP_MODE = { rules: "the rule teams (the first N players of each line-up) and snapshots of itself", none: "none: an empty pitch, first-goal episodes from random starts" };
const sameVal = (x, y) => x === y || (x == null && y == null) || String(x) === String(y);
const setVal = (v) => (v === "" || v == null ? '<span class="muted">–</span>' : esc(shortVal(v)));
function runSetup(d) {
  const su = d.setup; if (!su) return '<div class="empty">No setup recorded for this run</div>';
  return `<div class="grid">${setupObs(su)}${setupActions(su)}${setupRewards(su)}${setupTraining(su)}${setupRaw(d)}</div>`;
}
function setupObs(su) {
  const o = su.obs, a = su.actions, blocks = o.blocks || [], slots = blocks.some((b) => b.filled != null), cols = slots ? 5 : 4;
  const fill = (b) => (b.filled == null ? '<span class="muted">always</span>' : b.filled === b.count ? `all ${b.count}` : b.filled ? `${b.filled} of ${b.count} <span class="muted small">· rest zeros</span>` : '<span class="muted">empty · zeros</span>');
  const rows = blocks.map((b) => `<tr class="${b.filled === 0 ? "dim" : ""}"><td class="mono">${b.from === b.to ? b.from : `${b.from}–${b.to}`}</td><td><b>${esc(b.block)}</b></td>
    <td class="r">${b.count > 1 ? `<span class="muted">${b.count} × ${b.each} =</span> ` : ""}<b>${b.count * b.each}</b></td><td class="wrap">${esc(b.what)}</td>${slots ? `<td class="nowrap">${fill(b)}</td>` : ""}</tr>`).join("");
  const total = `<tr class="lad"><td></td><td><b>total</b></td><td class="r"><b>${o.inputs ?? "–"}</b></td><td colspan="${cols - 3}" class="muted small">numbers per player, every decision</td></tr>`;
  const net = `${o.inputs} → ${o.hidden.length ? o.hidden.join(" → ") + " → " : ""}${a.outputs}`;
  return `<section class="card flush s7">${cardHead("Observation", `<span class="muted small"><span class="mono">${esc(o.name)}</span> · ${o.inputs} inputs · ${o.size}v${o.size}</span>`)}
    ${blocks.length ? `<table class="setup"><thead><tr><th>Indices</th><th>Block</th><th class="r">Numbers</th><th>Contents</th>${slots ? `<th>At ${o.size}v${o.size}</th>` : ""}</tr></thead><tbody>${rows}${total}</tbody></table>` : ""}
    <div class="pad"><dl class="kv"><dt>Scaling</dt><dd>${esc(o.scale || "")}</dd><dt>Opponents</dt><dd>${esc(OPP_MODE[o.opp_mode] || o.opp_mode)}</dd>
      <dt>Net</dt><dd><span class="mono">${net}</span> · one net shared by every player</dd></dl>
      ${o.about ? `<p class="muted small">${esc(o.about)}</p>` : ""}</div></section>`;
}
function setupActions(su) {
  const a = su.actions;
  const rows = (a.heads || []).map((h) => `<tr class="${h.off ? "dim" : ""}"><td class="mono">${esc(h.outputs)}</td><td><b>${esc(h.head)}</b></td><td class="wrap">${esc(h.choices)}</td><td class="wrap">${esc(h.pick)}</td></tr>`).join("");
  return `<section class="card flush s5">${cardHead("Actions", `<span class="muted small">${a.outputs} outputs · ${a.per_second ?? 30} decisions / s</span>`)}
    <table class="setup"><thead><tr><th>Outputs</th><th>Head</th><th>Choices</th><th>How it is picked</th></tr></thead><tbody>${rows}</tbody></table>
    <p class="muted small pad">Every player decides on its own from its own observation. Training samples every head from the net's probabilities; the Live match and the evaluations sample too.</p></section>`;
}
function setupRewards(su) {
  const showOff = state.open["setup-off"], rs = su.rewards || [];
  const changed = (r) => !r.fixed && !sameVal(r.v, r.minimal);
  const pChanged = (p) => !sameVal(p.v, p.minimal);
  const on = (r) => r.fixed || !!r.v;
  const prm = (p) => `<span class="prm${pChanged(p) ? " hl" : ""}" title="${esc(p.k)}: ${esc(p.help)}${pChanged(p) ? ` · minimal ${esc(shortVal(p.minimal))}` : ""}">${esc(p.label)} <b>${p.k === "pass_individual" ? (p.v ? "yes" : "no") : esc(shortVal(p.v))}</b></span>`;
  const w = (v) => (v ? esc(shortVal(v)) : '<span class="muted">off</span>');
  const row = (r) => `<tr class="${on(r) ? "" : "dim"}"><td><b>${esc(r.label)}</b><div class="mono muted small">${r.fixed ? "always on" : esc(r.k)}</div></td>
    <td class="r">${r.fixed ? '<span class="muted">fixed</span>' : `<span class="${changed(r) ? "hl" : ""}">${w(r.v)}</span>`}</td>
    <td class="r">${r.fixed ? "" : w(r.minimal)}</td><td>${esc(r.who)}</td><td class="wrap when">${esc(r.when)}</td>
    <td class="wrap">${(r.params || []).map(prm).join(" ")}</td><td class="wrap what">${esc(r.help)}</td></tr>`;
  const shown = (r) => on(r) || changed(r) || showOff;
  const body = (su.reward_groups || []).map((g) => {
    const list = rs.filter((r) => r.group === g.name && shown(r));
    return list.length ? grpRow(g.name, 7, (g.params || []).map(prm).join(" ")) + list.map(row).join("") : "";
  }).join("");
  const nOn = rs.filter(on).length, nOff = rs.length - nOn;
  const nCh = rs.filter(changed).length + (su.reward_groups || []).flatMap((g) => g.params || []).concat(rs.flatMap((r) => r.params || [])).filter(pChanged).length;
  const side = `<span class="muted small">${nOn} on · ${nCh ? `<b class="hl">${nCh} changed</b>` : "nothing changed"} vs the minimal set</span>
    <button class="linkbtn" data-open="setup-off">${showOff ? "hide" : "show"} the ${nOff} terms that are off</button>`;
  return `<section class="card flush s12">${cardHead("Rewards", side)}
    <table class="setup"><thead><tr><th>Term</th><th class="r">Weight</th><th class="r">Minimal</th><th>Goes to</th><th>When</th><th>Settings</th><th>What it does</th></tr></thead><tbody>${body}</tbody></table>
    <p class="muted small pad">Summed over the match. <i>player</i>: that player's own reward · <i>team</i>: every player of the team gets it. What we know about each term: <a href="#/docs/docs__rewards.md">the reward register</a>.</p></section>`;
}
function setupTraining(su) {
  const ts = su.training || [], diff = (t) => t.k !== "start" && !sameVal(t.v, t.default);
  const groups = [...new Set(ts.map((t) => t.group))];
  const row = (t) => `<tr><td class="mono">${esc(t.k)}</td><td class="r" title="${esc(t.v ?? "")}"><span class="${diff(t) ? "hl" : ""}">${setVal(t.v)}</span></td>
    <td class="r muted">${t.k === "start" ? "" : setVal(t.default)}</td><td class="wrap what">${esc(t.help)}</td></tr>`;
  const n = ts.filter(diff).length;
  return `<section class="card flush s12">${cardHead("Training", `<span class="muted small">PPO self-play · ${n ? `<b class="hl">${n} differ</b>` : "nothing differs"} from the Lab's defaults</span>`)}
    <table class="setup"><thead><tr><th>Setting</th><th class="r">Value</th><th class="r">Lab default</th><th>Meaning</th></tr></thead>
    <tbody>${groups.map((g) => grpRow(g, 4) + ts.filter((t) => t.group === g).map(row).join("")).join("")}</tbody></table></section>`;
}
function setupRaw(d) {
  const c = d.config || {};
  return `<details class="card s12"><summary>Spec and all ${Object.keys(c).length} settings</summary><div class="grid"><pre class="s5">${esc(JSON.stringify(d.status.spec || {}, null, 1))}</pre>
    <dl class="kv s7">${Object.keys(c).sort().map((k) => `<dt>${esc(k)}</dt><dd>${esc(typeof c[k] === "object" ? JSON.stringify(c[k]) : c[k])}</dd>`).join("")}</dl></div></details>`;
}
