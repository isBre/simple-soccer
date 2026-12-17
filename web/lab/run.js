// The Lab (web/lab/core.js has the overview): one run's page (summary, training, evaluation, setup). A run and its player are one to one
// (lab/players.py: its best checkpoint becomes a net player), and the player's numbers are on one page only, in the Game
// (web/game/players.js playerPage): the header and the tabs link to it, at the size the run trained.
"use strict";

// ---------- RUN ----------
const TABS = [["summary", "Summary"], ["training", "Training"], ["evaluation", "Evaluation"], ["setup", "Setup"]];
const OLD_TABS = { config: "setup" };
const PLAYER_TABS = ["player", "play", "behaviour", "scouting"];   // links from when the player was a tab here: they open its page
function viewRun(name, tab) {
  const d = state.detail[name]; ensureDetail(name);
  if (!d) return '<div class="empty">Loading…</div>';
  if (d.error) return `<div class="empty">${esc(d.error)}</div>`;
  const pl = runPlayer(d);
  if (PLAYER_TABS.includes(tab) && pl) { location.replace(playerHref(pl.id, pl.size, "stats")); return '<div class="empty">Opening its player…</div>'; }
  tab = TABS.some((t) => t[0] === tab) ? tab : OLD_TABS[tab] || "summary";
  return runHead(d, name) + `<nav class="tabs">${TABS.map(([t, l]) => `<a class="${t === tab ? "on" : ""}" href="#/run/${encodeURIComponent(name)}/${t}">${l}</a>`).join("")}${pl ? `<a class="out" href="${playerHref(pl.id, pl.size)}" title="${esc(`${pl.name}: this run's player, with all its stats (opens in the Game)`)}">${esc(pl.name)} ›</a>` : ""}</nav>`
    + ({ summary: runSummary, training: runTraining, evaluation: runEvaluation, setup: runSetup }[tab])(d);
}
// the run's player, {id, name, size} (null: it has none), and why there is none
function runPlayer(d) {
  const p = (d.row || {}).player;                                  // an imported run can be rated through its team: that is no player
  return p && String(p.id).startsWith("player:") ? { id: p.id, name: p.name || p.id, size: +(d.row.size || 5) } : null;
}
function noPlayer(d) {
  const st = (d.row || {}).state;
  return st === "running" ? "when it finishes" : st === "queued" ? "after it has run" : st === "imported" || st === "reference" ? "none" : `none: it ${{ done: "kept no best net", regressed: "regressed", diverged: "diverged", cancelled: "was cancelled", failed: "failed" }[st] || "has no best net"}`;
}
// the header: name, state, what it changes and its notes (2 lines, "more" opens them) on the left; the facts on the right
function runHead(d, name) {
  const st = d.status || {}, row = d.row || {}, spec = st.spec || {};
  const fact = (k, v) => (v ? `<dt>${k}</dt><dd>${v}</dd>` : "");
  const pl = runPlayer(d);
  const facts = fact("player", pl ? `<a href="${playerHref(pl.id, pl.size)}"><b>${esc(pl.name)}</b> ›</a>` : `<span class="muted">${noPlayer(d)}</span>`) + fact("update", row.update != null ? `<b>${row.update}</b>${row.target ? " / " + row.target : ""}` : "") + fact("started", row.started ? ago(row.started) : "")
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
  const { e, est, se, g } = runElo(d), pl = runPlayer(d), n = `${d.row?.size || 5}v${d.row?.size || 5}`;      // the size it trained: its player has an Elo at every size
  const cur = e ? e.elo : est ? est.elo : null, dStart = cur != null && se ? cur - se.elo : null;
  const goalSub = (v) => `per match vs the average rated team${v != null ? " · ±" + f(1.96 * v) : ""}${g?.est ? " · estimate" : ""}`;
  const kp = `<div class="kpis">
    ${kpi(`Single Elo · ${n}`, e ? eloText(e.elo, (e.hi - e.lo) / 2) : "–", e ? (e.placed ? `#${e.rank} of the players · ${e.games} pickups · ${e.w}–${e.d}–${e.l}` : `placing: ${e.games} pickups`) : "no player yet (its best checkpoint becomes one when it finishes)")}
    ${kpi(`<span title="${esc("the Elo of a team of copies of its player (N at NvN), from its matches against every other player's squad. Squads play squads only; the average squad of a rule-based player is 1500. Its own scale: never compared with the single Elo")}">Squad Elo · ${n}</span>`, e && e.squad_elo != null && e.squad_games ? eloText(e.squad_elo, (e.squad_hi - e.squad_lo) / 2) : "–", e && e.squad_elo != null && e.squad_games ? `${e.squad_games} team games${e.squad_placed ? "" : " · placing"}${e.squad_agf != null ? ` · GF ${f(e.squad_agf)} GA ${f(e.squad_aga)}` : ""}` : "comes when its player is placed")}
    ${kpi(`<span title="how well its player plays on average, as in soccer: 3 to 10, everyone starts a match at 6.0 (elo/metrics.py grades). Measured mostly against players near its level; the Elo judges">Grade · ${n}</span>`, gradeText(e), e && e.grade != null ? `${pl ? `<a href="${playerHref(pl.id, pl.size, "ratings")}">why ›</a> · ` : ""}average of ${e.grade_n} pickups` : "comes with 30 traced pickups")}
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
    <p class="muted small pad">Every player decides on its own from its own observation. Training samples every head from the net's probabilities; the rated matches and the evaluations sample too.</p></section>`;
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
