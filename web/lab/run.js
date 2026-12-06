// The Lab (web/lab/core.js has the overview): one run's page (summary, training, evaluation, behaviour, scouting, setup).
"use strict";

// ---------- RUN ----------
const TABS = [["summary", "Summary"], ["training", "Training"], ["evaluation", "Evaluation"], ["behaviour", "Behaviour"], ["scouting", "Scouting"], ["play", "Play"], ["setup", "Setup"]];
function viewRun(name, tab) {
  const d = state.detail[name]; ensureDetail(name);
  if (!d) return '<div class="empty">Loading…</div>';
  if (d.error) return `<div class="empty">${esc(d.error)}</div>`;
  tab = TABS.some((t) => t[0] === tab) ? tab : tab === "config" ? "setup" : "summary";
  return runHead(d, name) + `<nav class="tabs">${TABS.map(([t, l]) => `<a class="${t === tab ? "on" : ""}" href="#/run/${encodeURIComponent(name)}/${t}">${l}</a>`).join("")}</nav>`
    + ({ summary: runSummary, training: runTraining, evaluation: runEvaluation, behaviour: runBehaviour, scouting: runScouting, play: runPlay, setup: runSetup }[tab])(d);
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
// the run's Elo: its player's rating (the best checkpoint as a player, in random pickup sides) once placed, the estimates of its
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
    ${kpi(e && e.player_name ? `Player Elo <span class="muted">${esc(e.player_name)}</span>` : "Player Elo", e ? eloText(e.elo, (e.hi - e.lo) / 2) : "–", e ? (e.placed ? `#${e.rank} of the players · ${e.games} pickups · ${e.w}–${e.d}–${e.l}` : `placing: ${e.games} pickups`) : "no player yet (its best checkpoint becomes one when it finishes)")}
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
  const startRow = se && se.games && !se.estimate ? `<tr class="dim"><td>start net <span class="muted small">${esc(se.name)}</span></td><td class="r">${eloText(se.elo, (se.hi - se.lo) / 2)}</td><td class="r">${f(se.agf)}</td><td class="r">${f(se.aga)}</td><td class="r">${se.agf != null ? sgn(se.agf - se.aga) : "–"}</td><td></td><td></td><td class="r">${se.games}</td></tr>` : "";
  const table = `<section class="card flush s7">${cardHead("Player Elo and goals", '<span class="muted small">in random pickup sides · goals per 90 s match of a side with average players · raw = as played</span>')}<table><thead><tr><th>Checkpoint</th><th class="r">Elo</th><th class="r">GF</th><th class="r">GA</th><th class="r">GD</th><th class="r">W–D–L</th><th class="r">raw GF – GA</th><th class="r">Games</th></tr></thead>
    <tbody>${ladderRow}${rowsE || (ladderRow ? "" : '<tr><td colspan="8" class="muted">No estimate yet: one comes with every check (every fast_every updates, 100 by default).</td></tr>')}${startRow}</tbody></table>${pg.html}</section>`;
  const sel = es.length ? `<select data-estpick="${esc(d.run)}">${es.map((x) => `<option value="${x.update}" ${x === pick ? "selected" : ""}>u${x.update}</option>`).join("")}</select>` : "";
  const ms = (pick?.matches || []).slice().sort((a, b) => b.opp_elo - a.opp_elo || a.side - b.side), pm = pager("estm:" + d.run, ms, 12);
  const matches = pick ? `<section class="card flush s5">${cardHead(`Matches of the estimate ${sel}`, `<span class="muted small">${pick.games} games${pick.seconds ? " · took " + dur(pick.seconds) : ""}</span>`)}<table class="mini"><thead><tr><th>${pick.matches?.[0]?.mates ? "With · against" : "Opponent"}</th><th class="r">Their Elo</th><th class="r">Score</th><th class="r">Side</th></tr></thead><tbody>${pm.rows.map((m) => `<tr><td>${m.mates ? `<span class="muted small">${esc(m.mates.map((x) => name[x] || x).join(" + ") || "alone")} ·</span> ` : ""}${esc(name[m.opp] || m.opp)}</td><td class="r">${m.opp_elo}</td><td class="r ${tone(m.gf - m.ga)}"><b>${m.gf}–${m.ga}</b></td><td class="r muted small">${m.side ? "away" : "home"}</td></tr>`).join("")}</tbody></table>${pm.html}
    <p class="muted small pad">Opponents mixed: half spread over the ratings, half near its level.</p></section>` : "";
  return `<div class="grid"><section class="card s6">${cardHead("Estimated Elo", '<span class="muted small">each check · 95% interval</span>')}${estChart(d, "m", "ev")}</section>
    <section class="card s6">${cardHead("Goals per match", '<span class="muted small">estimates · vs the average rated team</span>')}${estGoalsChart(d, "m", "ev")}</section>
    ${table}${matches}</div>`;
}
// behaviour of the run's newest full evaluation against the strongest rated teams (dashboard.behaviour_refs: the 10 highest in the
// Elo ladder with measured behaviour). Per metric a curve of where those teams are (kernel density: it follows the data, no fitted
// bell), the top 5 as coloured marks on it, this run as a vertical line, and one phrase. Metrics: BEHAVIOUR_GROUPS.
const refName = (n) => n.replace(/^team:/, "").replace(/^old_/, "");
const TOP_COLORS = ["--c5", "--c1", "--c3", "--c4", "--c2"];
const TOP_N = TOP_COLORS.length;
// what the Behaviour tab compares: [source, key, label, better, decimals]; b = behaviour of the full evaluation, s = its scouting summary
const BEHAVIOUR_GROUPS = [
  ["Movement", [["b", "dir_changes_s", "Direction changes / s", "lower", 1], ["b", "idle_pct", "Idle %", "lower", 0], ["b", "spacing_px", "Teammate spacing px", "", 0],
    ["b", "keeper_dist_px", "Slot-0 distance from goal px", "", 0], ["s", "at_wall_pct", "Time against the wall %", "lower", 1]]],
  ["Ball and territory", [["s", "possession_pct", "Possession %", "higher", 0], ["s", "field_tilt_pct", "Field tilt % (final-third possession)", "higher", 0],
    ["s", "ball_own_half_pct", "Ball in our half %", "lower", 0], ["s", "ball_corner_pct", "Ball in a corner %", "", 1]]],
  ["Pressing and defence", [["s", "ppda", "PPDA (lower = harder pressing)", "lower", 2], ["s", "press_d1_px", "Nearest presser to the ball px", "lower", 0],
    ["s", "press_d2_px", "2nd presser px", "lower", 0], ["s", "recoveries_match", "Ball recoveries / match", "higher", 1], ["s", "goal_guarded_pct", "Goal guarded %", "", 0],
    ["s", "goal_empty_pct", "Goal empty %", "lower", 1], ["s", "xga_match", "xG against / match", "lower", 2]]],
  ["Attack", [["b", "passes_match", "Passes / match", "higher", 1], ["s", "pass_ok_pct", "Pass completion %", "higher", 0], ["s", "progressive_match", "Progressive passes / match", "higher", 1],
    ["b", "key_passes_match", "Key passes / match", "higher", 2], ["b", "shots_match", "Shots / match", "higher", 1], ["s", "xg_match", "xG / match", "higher", 2],
    ["s", "xg_per_shot", "xG per shot", "higher", 3], ["b", "xa_match", "xA / match", "higher", 2]]],
];
const quantile = (xs, q) => { const a = [...xs].sort((x, y) => x - y), p = (a.length - 1) * q, i = Math.floor(p); return a[i] + (a[Math.min(i + 1, a.length - 1)] - a[i]) * (p - i); };
function behaviourStrip(v, refs, src, k, dec, better, color) {
  const pts = refs.map((r, i) => ({ x: (src === "s" ? r.style : r.behaviour)?.[k], i, name: refName(r.name) })).filter((p) => p.x != null);
  return densityStrip(v, pts.map((p) => p.x), dec, better, color, pts.filter((p) => p.i < TOP_N).map((p) => ({ x: p.x, color: css(TOP_COLORS[p.i]), title: `#${p.i + 1} ${p.name}` })), "top teams", "this run");
}
// the density strip (docs/lab_design.md): a kernel density of the reference values (vals), coloured marks on it, this value
// (v) as a vertical line and one phrase ("higher than k of n <noun>"); green / red only outside the middle half, on the better /
// worse side. Used by the Behaviour tab (the top teams) and the Play tab (every player of the size).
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
  for (const m of marks || []) {                                   // the references named on the curve (the top teams / players)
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
function runBehaviour(d) {
  const e = d.evals.filter((x) => x.kind === "full").pop();
  if (!e) return '<div class="empty">Behaviour is measured in full evaluations: none yet</div>';
  const b = e.behaviour || {}, st = d.style_me || {}, refs = d.behaviour_refs || [], me = css("--ink");   // never one of the top teams' colours
  const card = ([src, k, label, better, dec]) => {
    const v = (src === "s" ? st : b)[k];
    if (v == null) return "";
    const gz = behaviourStrip(v, refs, src, k, dec, better, me);
    return `<div class="bh-cell"><div class="bh-h"><span>${label}</span><b>${f(v, dec)}</b></div>
      ${gz ? gz.svg : ""}
      <div class="bh-f"><span class="${gz?.cls || ""}">${gz ? gz.say : "no reference data"}</span><span class="muted" title="the middle half of the ${refs.length} top teams">${gz ? `typical ${f(gz.q1, dec)}–${f(gz.q3, dec)}` : ""}</span></div></div>`;
  };
  const groups = BEHAVIOUR_GROUPS.map(([title, list]) => { const c = list.map(card).join(""); return c ? `<h3 class="bh-group">${title}</h3><div class="bh-grid">${c}</div>` : ""; }).join("");
  const legend = `<span class="bh-k"><i class="me" style="background:${me}"></i>${esc(d.run)}</span>` + refs.slice(0, TOP_N).map((r, i) => `<span class="bh-k"><i style="background:${css(TOP_COLORS[i])}"></i><a href="#/run/${encodeURIComponent(r.name)}">${esc(refName(r.name))}</a></span>`).join("")
    + `<span class="bh-k"><i class="area"></i>curve: where the ${refs.length} top teams are</span>`;
  const heats = (d.heat || []).map((hm) => heatmap(hm, hm.slot === "ball" ? "Ball" : "Player slot " + (Number(hm.slot) + 1))).join("");
  return `<section class="card"><div class="card-h"><h2>Behaviour against the strongest teams</h2><span class="muted small">u${e.update} · green / red: outside the typical range of the top teams, on the better / worse side</span></div>
    <div class="bh-legend">${legend}</div>${groups || '<div class="empty">no behaviour data</div>'}
    <p class="muted small">Scouting numbers (possession, pressing, xG, …) exist for the teams with a scouting summary; a card counts only those.</p></section>
    <section class="card"><div class="card-h"><h2>Where the players are</h2><span class="muted small">share of time · attacking right</span></div><div class="heats">${heats || '<div class="empty">no heatmaps</div>'}</div>
    <div class="hlegend"><span>rare</span><i></i><span>often</span></div><p class="muted small">Per player slot: with no fixed roles a slot is not a position. Role-based views come with the scouting page.</p></section>`;
}
// ---------- PLAY ----------
// how the run's player plays (elo/metrics.py: the match metrics of its traced pickups, per 90 s of play), every metric against
// every player of the size with enough traced matches (density strips), the five strongest of them as marks
const PLAY_GROUPS = ["Attack", "Creating", "Passing", "Dribbling", "Defending", "Keeping", "Work"];
function runPlay(d) {
  const p = d.play;
  if (!p) return '<div class="empty">No player yet: the run\'s best checkpoint becomes a player when it finishes, and its pickups are traced from then on.</div>';
  if (p.error) return `<div class="empty">The play profile could not be read (${esc(p.error)}).</div>`;
  const c = p.card;
  if (!c) return `<div class="empty">${esc(p.name)} has no traced pickups at ${p.size}v${p.size} yet. New pickups are traced as they are played; <span class="mono">python3 -m elo metrics --size ${p.size}</span> replays older ones.</div>`;
  const me = css("--ink"), top = p.top || [];
  const cell = (m) => {
    if (m.v == null) return "";
    const marks = top.map((t, i) => ({ x: t.v[m.key], color: css(TOP_COLORS[i]), title: `${t.name} (${t.elo})` }));
    const gz = densityStrip(m.v, m.values || [], m.dec, m.better, me, marks, "players", c.name);
    const ci = m.ci != null ? ` <span class="muted small">±${f(m.ci, m.dec)}</span>` : m.n != null ? ` <span class="muted small">of ${m.n}</span>` : "";
    return `<div class="bh-cell"><div class="bh-h"><span>${esc(m.label)}</span><b>${f(m.v, m.dec)}${ci}</b></div>${gz ? gz.svg : ""}
      <div class="bh-f"><span class="${gz?.cls || ""}">${gz ? gz.say : "no reference yet"}</span><span class="muted" title="the middle half of the players">${gz ? `typical ${f(gz.q1, m.dec)}–${f(gz.q3, m.dec)}` : ""}</span></div></div>`;
  };
  const groups = PLAY_GROUPS.map((g) => { const cs = c.metrics.filter((m) => m.group === g).map(cell).join(""); return cs ? `<h3 class="bh-group">${g}</h3><div class="bh-grid">${cs}</div>` : ""; }).join("");
  const n = (c.metrics.find((m) => m.values) || {}).values?.length || 0;
  const legend = `<span class="bh-k"><i class="me" style="background:${me}"></i>${esc(c.name)}</span>` + top.map((t, i) => `<span class="bh-k"><i style="background:${css(TOP_COLORS[i])}"></i>${t.run ? `<a href="#/run/${encodeURIComponent(t.run)}">${esc(t.name)}</a>` : esc(t.name)} <span class="muted small">${t.elo}</span></span>`).join("")
    + `<span class="bh-k"><i class="area"></i>curve: the ${n} players with at least ${c.min_matches} traced matches</span>`;
  return `<section class="card"><div class="card-h"><h2>How ${esc(c.name)} plays · ${c.size}v${c.size}</h2><span class="muted small">${c.matches} traced pickups (${f(c.minutes, 0)} min) · per 90 s of play · ± 95% · metrics v${c.version}</span></div>
    ${c.shown ? "" : `<p class="neg small">Fewer than ${c.min_matches} traced matches: the numbers are still rough.</p>`}
    ${metricCard(p, c)}<div class="bh-legend">${legend}</div>${groups}
    <p class="muted small">Pickup sides are random, so a profile averages over many teammates and opponents. Marks: the five highest-rated players. Definitions: <a href="#/docs/docs__match_metrics.md">match metrics</a>. Green / red: outside the middle half of the players, on the better / worse side; metrics without a direction (style) stay grey.</p></section>`;
}
// the metric Elo (elo/metrics.py predicted): its Elo predicted from how it plays, next to its Elo, the three metrics that move it
// most from the size's median player, and how well the fit predicts (leave-one-out over the players with enough traced matches)
function metricCard(p, c) {
  const m = p.metric;
  if (!m || m.error) return m?.error ? `<p class="muted small">Metric Elo: ${esc(m.error)}</p>` : "";
  const fit = m.fit;
  if (!fit) return `<p class="muted small">No metric Elo at ${c.size}v${c.size}: ${esc(m.reason || "no fit yet")}.</p>`;
  if (m.elo_m == null) return `<p class="muted small">Metric Elo: from 30 traced pickups.</p>`;
  const push = (m.push || []).map((x) => `<span class="chip" title="${esc(x.label)}: ${f(x.v, 2)} per 90 s (or average) against the median player's ${f(x.med, 2)}"><b class="${tone(x.elo)}">${sgn(x.elo, 0)}</b> ${esc(x.label)}</span>`).join(" ");
  return `<div class="kpis">
    ${kpi("Player Elo", m.elo != null ? eloText(m.elo, (m.hi - m.lo) / 2) : "–", m.placed ? "pickups · it judges the run" : "placing")}
    ${kpi("Metric Elo", eloText(m.elo_m, (m.elo_m_hi - m.elo_m_lo) / 2), `from its play · ± its ${m.matches} pickups`)}
    ${kpi("Difference", m.elo != null ? sgn(m.elo - m.elo_m, 0) : "–", "Elo − metric Elo: + wins more than its play says")}
    ${kpi("Fit", `<span title="leave-one-out over ${fit.players} players; split-half reliability ${f(fit.split_half, 2)}">R² ${f(fit.r2_loo, 2)}</span>`, `${fit.players} players · ±${f(fit.rmse_loo, 0)} Elo rmse`)}</div>
    <p class="small">Moves it most from the median player: ${push}</p>
    <p class="muted small">A ridge fit of the Elo of every player with ${fit.min_matches}+ traced pickups at ${c.size}v${c.size} on its metrics per 90 s (<a href="#/docs/docs__match_metrics.md">Metric Elo</a>). Its interval is how precisely the play is measured; the fit's error (rmse) comes on top. The Elo judges the run.</p>`;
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

// ---------- SCOUTING ----------
const STYLE = [
  ["possession_pct", "Possession %", 0], ["field_tilt_pct", "Field tilt % (our possession in the final third)", 0], ["ball_own_half_pct", "Ball in our half %", 0],
  ["ppda", "PPDA (opp. passes per our defensive action, their build-up zone)", 1], ["press_d1_px", "Pressing: nearest player to the ball px", 0], ["press_d2_px", "Pressing: 2nd nearest px", 0],
  ["at_wall_pct", "Time pressed against the wall % (per player)", 1], ["ball_corner_pct", "Ball in a corner % of the time", 1], ["ball_corner_ours_pct", "Ball in a corner after our touch %", 1], ["goal_guarded_pct", "Goal guarded % (someone within 180 px)", 0], ["goal_empty_pct", "Goal empty % (nobody within 300 px)", 0], ["deepest_to_goal_px", "Deepest player to our goal px", 0],
  ["passes_match", "Passes / match", 1], ["pass_ok_pct", "Pass completion %", 0], ["progressive_match", "Progressive passes / match", 1],
];
function styleTags(sc) {
  const t = [], sh = sc.shape || {};
  if (sc.possession_pct >= 56) t.push("possession"); else if (sc.possession_pct <= 44) t.push("counter-attacking");
  if (sc.press_d1_px <= 110) t.push("high press"); else if (sc.press_d1_px >= 220) t.push("sits back");
  if (sh.out && sh.out.back_line_px >= 520) t.push("high line"); else if (sh.out && sh.out.back_line_px <= 260) t.push("deep block");
  if (sc.goal_guarded_pct <= 35) t.push("no fixed keeper"); else if (sc.goal_guarded_pct >= 75) t.push("keeper stays home");
  if (sc.goal_empty_pct >= 15) t.push("empty goal often");
  const pl = (sc.pass_len || []).slice().sort((a, b) => a - b), med = pl.length ? pl[Math.floor(pl.length / 2)] : null;
  if (med !== null && med <= 40) t.push("short touches"); else if (med !== null && med >= 150) t.push("long balls");
  if (sh.in && sh.in.width_px >= 380) t.push("wide"); else if (sh.in && sh.in.width_px <= 200) t.push("narrow");
  return t;
}
function pitch(content, W = 640, H = 300) {
  const X = (x) => ((x + 1) / 2) * W, Y = (y) => ((y + 1) / 2) * H;
  let g = `<rect width="${W}" height="${H}" rx="6" fill="color-mix(in srgb, var(--c3) 9%, var(--panel-2))" stroke="var(--line)"/>`;
  g += `<line x1="${W / 2}" x2="${W / 2}" y1="0" y2="${H}" stroke="var(--line)"/><circle cx="${W / 2}" cy="${H / 2}" r="${H * 0.2}" fill="none" stroke="var(--line)"/>`;
  g += `<rect x="0" y="${Y(-0.63)}" width="${W * 0.13}" height="${Y(0.63) - Y(-0.63)}" fill="none" stroke="var(--line)"/><rect x="${W * 0.87}" y="${Y(-0.63)}" width="${W * 0.13}" height="${Y(0.63) - Y(-0.63)}" fill="none" stroke="var(--line)"/>`;
  g += `<rect x="-5" y="${Y(-0.38)}" width="5" height="${Y(0.38) - Y(-0.38)}" fill="var(--muted)"/><rect x="${W}" y="${Y(-0.38)}" width="5" height="${Y(0.38) - Y(-0.38)}" fill="var(--bad)"/>`;
  return `<svg viewBox="-6 -2 ${W + 12} ${H + 4}" class="pitchsvg">${g}${content(X, Y)}</svg>`;
}
const RANK = ["deepest", "2nd deepest", "middle", "2nd most advanced", "most advanced"];
function runScouting(d) {
  const sc = d.scout, ref = d.scout_ref;
  if (!sc) return '<div class="empty">No scouting data yet: it comes with the next full evaluation (or a scout evaluation).</div>';
  const c = runColor(d.run), tags = styleTags(sc);
  const formation = pitch((X, Y) => ["out", "in"].map((ph) => (sc.avg_pos[ph] || []).map((p, i) => `<circle cx="${X(p[0])}" cy="${Y(p[1])}" r="14" fill="${ph === "in" ? c : "var(--panel)"}" stroke="${c}" stroke-width="2.5" ${ph === "out" ? 'stroke-dasharray="4 3"' : ""}><title>${RANK[i]} · ${ph === "in" ? "in" : "out of"} possession</title></circle><text x="${X(p[0])}" y="${Y(p[1]) + 4.5}" text-anchor="middle" class="pnum" style="fill:${ph === "in" ? "#0d1117" : "var(--ink)"}">${i + 1}</text>`).join("")).join(""));
  const sh = sc.shape || {};
  const shapeRows = [["Width", "width_px"], ["Depth", "depth_px"], ["Last man from goal line", "last_man_px"], ["Back line (2nd deepest)", "back_line_px"]].map(([l, k]) => `<tr><td>${l}</td><td class="r">${f(sh.in?.[k], 0)}</td><td class="r">${f(sh.out?.[k], 0)}</td></tr>`).join("");
  const nm = sc.matches || 1, xgF = (sc.shots || []).reduce((a, s) => a + s[2], 0), xgA = (sc.shots_against || []).reduce((a, s) => a + s[2], 0);
  const shots = pitch((X, Y) => (sc.shots_against || []).map((s) => `<circle cx="${X(s[0])}" cy="${Y(s[1])}" r="${4 + 20 * Math.sqrt(s[2])}" fill="${s[3] ? "var(--bad)" : "none"}" fill-opacity=".45" stroke="var(--bad)" stroke-width="1.5"><title>against · xG ${f(s[2])}${s[3] ? " · on target" : ""}</title></circle>`).join("") +
    (sc.shots || []).map((s) => `<circle cx="${X(s[0])}" cy="${Y(s[1])}" r="${4 + 20 * Math.sqrt(s[2])}" fill="${s[3] ? c : "none"}" fill-opacity=".55" stroke="${c}" stroke-width="1.5"><title>for · xG ${f(s[2])}${s[3] ? " · on target" : ""}</title></circle>`).join(""));
  // pass network: a slot sits where its depth ranks put it (role share x average position in possession)
  const heatPos = (d.heat || []).filter((h) => h.slot !== "ball").map((h) => { let x = 0, y = 0, n = 0; h.v.forEach((v, i) => { x += v * (((i % h.w) + 0.5) / h.w * 2 - 1); y += v * ((Math.floor(i / h.w) + 0.5) / h.h * 2 - 1); n += v; }); return n ? [x / n, y / n] : null; });
  const slotPos = heatPos.length === 5 && heatPos.every(Boolean) ? heatPos      // each slot at its mean position (heatmap of the same evaluation)
    : (sc.role_share || []).map((row) => { let x = 0, y = 0; row.forEach((pct, r) => { const p = sc.avg_pos.in[r] || [0, 0]; x += (pct / 100) * p[0]; y += (pct / 100) * p[1]; }); return [x, y]; });
  const maxE = Math.max(1, ...(sc.edges || []).map((e) => e[2]));
  const net = pitch((X, Y) => (sc.edges || []).filter((e) => e[0] !== e[1]).map((e) => { const a = slotPos[e[0]], b = slotPos[e[1]]; return a && b ? `<line x1="${X(a[0])}" y1="${Y(a[1])}" x2="${X(b[0])}" y2="${Y(b[1])}" stroke="${c}" stroke-width="${1 + 7 * (e[2] / maxE)}" stroke-opacity=".55" stroke-linecap="round"><title>slot ${e[0] + 1} → ${e[1] + 1}: ${e[2]} passes</title></line>` : ""; }).join("") +
    slotPos.map((p, i) => `<circle cx="${X(p[0])}" cy="${Y(p[1])}" r="13" fill="${c}"/><text x="${X(p[0])}" y="${Y(p[1]) + 4.5}" text-anchor="middle" class="pnum" style="fill:#0d1117">${i + 1}</text>`).join(""));
  const recov = pitch((X, Y) => (sc.recoveries || []).map((r) => `<circle cx="${X(r[0])}" cy="${Y(r[1])}" r="4.5" fill="${r[2] === "t" ? "var(--c2)" : r[2] === "i" ? "var(--c1)" : "var(--c5)"}" fill-opacity=".8"><title>${{ t: "tackle", i: "interception", r: "loose ball" }[r[2]]}</title></circle>`).join(""));
  const roleRows = (sc.role_share || []).map((row, i) => `<tr><td>slot ${i + 1}</td>${row.map((v) => `<td class="r rs" style="background:color-mix(in srgb, ${c} ${Math.round(v * 0.85)}%, transparent)">${f(v, 0)}</td>`).join("")}</tr>`).join("");
  const nums = STYLE.map(([k, l, dec]) => `<tr><td>${l}</td><td class="r"><b>${f(sc[k], dec)}</b></td>${ref ? `<td class="r muted">${f(ref[k], dec)}</td>` : ""}</tr>`).join("");
  return `<div class="tagrow">${tags.map((t) => `<span class="tag">${esc(t)}</span>`).join("") || '<span class="muted">no strong style signals</span>'}<span class="muted small">${esc(sc.kind)} evaluation u${sc.update} · ${nm} matches of 60 s vs 4 rule teams · sampled moves</span></div>
    <div class="grid g2"><section class="card"><div class="card-h"><h2>Formation by depth rank</h2><span class="muted small">filled = in possession · dashed = out · attacking right</span></div>${formation}
      <table class="mini"><thead><tr><th>Shape px</th><th class="r">in poss.</th><th class="r">out of poss.</th></tr></thead><tbody>${shapeRows}</tbody></table></section>
      <section class="card"><div class="card-h"><h2>Shots</h2><span class="muted small">size = xG · filled = on target · red = against</span></div>${shots}
      <div class="statline"><span>for <b>${f((sc.shots || []).length / nm, 1)}</b> shots · xG <b>${f(xgF / nm)}</b> / match · ${f(xgF / Math.max((sc.shots || []).length, 1))} per shot</span><span>against <b>${f((sc.shots_against || []).length / nm, 1)}</b> · xG <b>${f(xgA / nm)}</b></span></div></section></div>
    <div class="grid g2"><section class="card"><div class="card-h"><h2>Pass network</h2><span class="muted small">completed passes between slots · node = the slot's mean position</span></div>${net}</section>
      <section class="card"><div class="card-h"><h2>Where the ball is won</h2><span class="muted small"><i class="lgd" style="background:var(--c2)"></i>tackle <i class="lgd" style="background:var(--c1)"></i>interception <i class="lgd" style="background:var(--c5)"></i>loose ball</span></div>${recov}</section></div>
    <div class="grid g2"><section class="card flush"><div class="card-h pad"><h2>Style numbers</h2>${ref ? `<span class="muted small">grey: ${esc(ref.name)}</span>` : ""}</div><div class="tbl-wrap"><table><tbody>${nums}</tbody></table></div></section>
      <section class="card flush"><div class="card-h pad"><h2>Who plays where</h2><span class="muted small">% of time each slot is at each depth rank</span></div><div class="tbl-wrap"><table><thead><tr><th></th>${RANK.map((r) => `<th class="r small">${r}</th>`).join("")}</tr></thead><tbody>${roleRows}</tbody></table></div>
      <p class="muted small pad">No fixed roles: a slot that is the deepest most of the time is the de-facto keeper.</p></section></div>`;
}
