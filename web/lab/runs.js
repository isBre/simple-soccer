// The Lab (web/lab/core.js has the overview): the Runs table.
"use strict";

// ---------- RUNS ----------
// what a run changes against its control, in two steps (docs/lab_design.md "Changes cell"): one line with the first CHG_SHOWN settings
// and how many more; a click opens the row under it (changesRow) with every setting before and after, the control, the start net and the notes
const CHG_SHOWN = 2;
const isList = (v) => typeof v === "string" && v.includes(",");
const listOf = (v) => (v === null || v === undefined || v === "" ? [] : String(v).split(","));
// the places of a list (a line-up's seats) that differ from the list before; null: not comparable place by place
function listDiff(c) {
  const now = listOf(c.v), was = listOf(c.was);
  return now.length === was.length ? now.map((x, i) => x !== was[i]) : null;
}
function changeShort(c) {
  if (isList(c.v) || isList(c.was)) {
    const diff = listDiff(c), n = diff ? diff.filter(Boolean).length : listOf(c.v).length, one = c.k === "lineup" ? "seat" : "item";
    return c.v == null || c.v === "" ? "off" : `${n} ${one}${n === 1 ? "" : "s"}`;
  }
  const v = shortVal(c.v), was = c.was === undefined || c.was === null ? "" : shortVal(c.was);
  return was && (was + v).length <= 14 ? `<span class="was">${esc(was)} →</span> ${esc(v)}` : esc(v);
}
// the start net says least when there is a control (it is the control's own best net), so it comes last
const changeOrder = (list) => [...(list || [])].sort((a, b) => (a.kind === "start") - (b.kind === "start"));
const hasChanges = (r) => !["imported", "reference"].includes(r.state);
function changesCell(r) {
  if (r.state === "imported") return `<span class="muted small">${r.name.startsWith("start:") ? "imported checkpoint" : "older run"}</span>`;
  if (r.state === "reference") return '<span class="muted small">shipped team</span>';
  const list = changeOrder(r.changes), more = list.length - CHG_SHOWN, open = !!state.open["chg:" + r.name];
  const chip = (c) => `<span class="chip ${c.kind === "reward" ? "rw" : ""}">${esc(c.k)} <b>${changeShort(c)}</b></span>`;
  return `<button class="chg" data-open="chg:${esc(r.name)}" aria-expanded="${open}" title="${open ? "Hide" : "Show"} every change"><i>${open ? "▾" : "▸"}</i>${list.slice(0, CHG_SHOWN).map(chip).join("") || '<span class="muted small">same as reference</span>'}${more > 0 ? `<span class="muted small">+${more}</span>` : ""}</button>`;
}
function changesRow(r, cols) {
  if (!state.open["chg:" + r.name] || !hasChanges(r)) return "";
  const val = (c, v, mark) => {
    if (v === undefined) return '<span class="muted">default</span>';
    if (!isList(v)) return esc(shortVal(v));
    const diff = mark ? listDiff(c) : null;
    return `<ol class="seats">${listOf(v).map((x, i) => `<li class="${diff && diff[i] ? "hl" : ""}">${esc(x === "LEARN" ? "this run's net" : shortVal(x))}</li>`).join("")}</ol>`;
  };
  const rows = changeOrder(r.changes).map((c) => `<tr><td class="mono">${esc(c.k)}</td><td class="muted">${val(c, c.was)}</td><td>${val(c, c.v, true)}</td></tr>`).join("");
  const facts = [["Compared with", r.vs ? runLink(r.vs) : r.type === "imitation" ? "nothing: trained on the recorded play" : "the default settings"],
    ["Starts from", r.start ? esc(shortVal(r.start)) : ""], ["Net", r.net ? esc(r.net) : ""], ["Seed", r.seed != null ? esc(r.seed) : ""], ["Notes", r.notes ? esc(r.notes) : ""]];
  return `<tr class="chg-row"><td colspan="${cols}"><div class="chg-in">
    ${rows ? `<table class="mini"><thead><tr><th>Setting</th><th>Before</th><th>This run</th></tr></thead><tbody>${rows}</tbody></table>` : '<p class="muted small">Every setting is the same as the reference.</p>'}
    <dl class="kv">${facts.filter(([, v]) => v).map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl></div></td></tr>`;
}
function stateCell(r, o) {
  const run = o.status.runner.running;
  let sub = "";
  if (r.state === "running" && run && run.run === r.name) sub = run.evaluating ? "evaluating…" : run.eta_hours != null ? dur(run.eta_hours * 3600) + " left" : "";
  else if (r.queued) sub = `#${r.qpos} in queue`;
  else if (["diverged", "regressed", "failed", "cancelled"].includes(r.state)) sub = r.stop_reason && r.stop_reason !== r.state ? esc(r.stop_reason) : r.update != null ? `stopped at ${r.update}` : "";
  if (r.restarts) sub += `${sub ? " · " : ""}${r.restarts} restart${r.restarts > 1 ? "s" : ""}`;
  const st = r.state === "evaluating" ? "evaluating" : r.state || "unknown";
  return `<span class="st ${esc(st)}">${esc(st)}</span>${sub ? `<div class="muted small">${sub}</div>` : ""}`;
}
function updateCell(r) {
  if (r.update == null && !r.target) return r.queued ? "" : "–";
  if (r.update_unit) return `${r.update}<span class="pm"> ${esc(r.update_unit)}</span>`;
  const pct = r.target ? Math.min(100, (100 * (r.update || 0)) / r.target) : 0;
  const cls = ["diverged", "regressed", "failed"].includes(r.state) ? "bad" : r.state === "cancelled" || r.queued ? "off" : "";
  return `${r.update ?? 0}${r.target ? `<span class="pm">/${r.target}</span><div class="upd-bar ${cls}"><i style="width:${pct}%"></i></div>` : ""}`;
}
// goals scored / conceded per 90 s match by a side of the run's player and average players against a side of average players
// (elo/ goal model: adjusted for who was played); from the ratings once the run's player is rated, else from its latest estimate
const ladderGoals = (e, est) => (e && e.games && e.agf != null ? { gf: e.agf, ga: e.aga, gd: e.agf - e.aga, gf_se: e.agf_se, ga_se: e.aga_se, est: false }
  : est && est.gf != null ? { gf: est.gf, ga: est.ga, gd: est.gf - est.ga, gf_se: est.gf_se, ga_se: est.ga_se, est: true } : null);
const estTip = "estimated Elo: the checkpoint played pickups (random sides) with placed players during training and only its own rating was fitted (lab/ladder.py estimate); the run's player's rating replaces it once it is placed";
const placing = '<span class="small muted"> placing</span>';
function eloCell(e, top, est) {                            // one line: the number and its interval; who, the rank and the games on hover
  if (!e && est) return `<span title="${esc(`at update ${est.update}, ${est.games} games. ${estTip}`)}">${eloText(est.elo, 1.96 * est.se, true)}</span>`;
  if (!e) return '<span class="muted" title="no player yet (the run has no best checkpoint, or lab.py players sync has not made it one)">–</span>';
  const tip = `${e.player_name ? e.player_name + ": " : ""}${e.placed ? `#${e.rank}, ` : "still being placed, "}${e.games} games (${e.w} won, ${e.d} drawn, ${e.l} lost)${e.stored ? "; rated from matches played before, this machine has no copy of the weights" : ""}`;
  return `<span class="${e.id === top ? "pos" : ""}" title="${esc(tip)}">${eloText(e.elo, e.hi != null ? (e.hi - e.lo) / 2 : null)}${e.placed ? "" : placing}</span>`;
}
const squadOf = (e) => (e && e.squad_elo != null && e.squad_games ? e.squad_elo : null);
const squadCell = (e) => (squadOf(e) == null ? '<span class="muted">–</span>' : `<span title="${esc(`${e.squad_games} team games`)}">${eloText(e.squad_elo, (e.squad_hi - e.squad_lo) / 2)}${e.squad_placed ? "" : placing}</span>`);
const gdCell = (g) => (g ? `<span class="${g.est ? "est" : tone(g.gd)}" title="${esc(`${f(g.gf)} scored, ${f(g.ga)} conceded per match${g.est ? " (estimated during training)" : ""}`)}">${sgn(g.gd)}</span>` : '<span class="muted">–</span>');
const STOPPED = ["diverged", "regressed", "failed", "cancelled"];
const RF0 = { state: "all", type: "all", net: "", change: "", vs: "", ranked: false, hidden: false, where: "", group: false };
// the SQL filter and the seed groups come from the tracking database (lab/labdb.py, GET /api/runs/where): fetched once per condition
function whereResult(q) {
  state.rw = state.rw || {};
  if (!(q in state.rw)) { state.rw[q] = null; getJSON("/api/runs/where?q=" + encodeURIComponent(q)).then((d) => { state.rw[q] = d; rerender(); }).catch((e) => { state.rw[q] = { error: String(e), recipes: {} }; rerender(); }); }
  return state.rw[q];
}
const mean = (xs) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null);
const sd = (xs) => { if (xs.length < 2) return null; const m = mean(xs); return Math.sqrt(xs.reduce((a, b) => a + (b - m) ** 2, 0) / (xs.length - 1)); };
function seedGroups(rows, recipes) {                       // one row per recipe (the spec without its seed): mean ± sd over seeds
  const by = new Map();
  for (const r of rows) { const k = recipes[r.name] || "run:" + r.name; if (!by.has(k)) by.set(k, []); by.get(k).push(r); }
  return [...by.entries()].map(([k, rs]) => {
    const all = (fn) => rs.map(fn).filter((x) => x != null), elo = all((r) => r.elo?.elo ?? r.elo_estimate?.elo);
    return { key: k, runs: rs, elo: mean(elo), elo_sd: sd(elo), squad: mean(all((r) => squadOf(r.elo))), grade: mean(all((r) => r.elo?.grade)), gd: mean(all((r) => ladderGoals(r.elo, r.elo_estimate)?.gd)) };
  }).sort((a, b) => (b.elo ?? -1e9) - (a.elo ?? -1e9));
}
function groupTable(groups) {
  const body = groups.map((g) => `<tr><td class="wrap"><div class="chips">${g.runs.map((r) => runLink(r.name)).join(" ")}</div><div class="muted small">${g.runs.length} run${g.runs.length > 1 ? "s" : ""}${g.key.startsWith("run:") ? "" : " · recipe " + esc(g.key)}</div></td>
      <td>${changesCell(g.runs[0])}</td><td class="r small">${g.runs.map((r) => r.seed ?? "–").join(", ")}</td>
      <td class="r elo">${g.elo != null ? `<b>${Math.round(g.elo)}</b>${g.elo_sd != null ? `<span class="pm">±${Math.round(g.elo_sd)} sd</span>` : ""}` : "–"}</td>
      <td class="r elo">${g.squad != null ? `<b>${Math.round(g.squad)}</b>` : "–"}</td><td class="r">${f(g.grade)}</td><td class="r ${tone(g.gd)}">${sgn(g.gd)}</td></tr>${changesRow(g.runs[0], 7)}`).join("");
  return `<div class="card flush"><div class="tbl-wrap"><table class="runs"><thead><tr><th>Runs of one recipe</th><th>Changes</th><th class="r">Seeds</th><th class="r" title="mean of the runs' Elo (their players', else the latest estimate); ± the standard deviation over seeds: a difference between two recipes smaller than that is noise">Elo</th><th class="r" title="mean of the runs' squad Elo">Squad Elo</th><th class="r">Grade</th><th class="r">GD</th></tr></thead><tbody>${body || '<tr><td colspan="7" class="muted">No runs match</td></tr>'}</tbody></table></div></div>`;
}
function runsFilter() {                                    // the Runs page filters, remembered in this browser
  if (!state.rf) { let saved = {}; try { saved = JSON.parse(localStorage.getItem("runsFilter") || "{}"); } catch (e) {} state.rf = { ...RF0, ...saved }; }
  return state.rf;
}
function setRunsFilter(k, v) {
  const rf = runsFilter();
  if (k === "reset") { state.rf = { ...RF0 }; state.filter = ""; } else rf[k] = v;
  try { localStorage.setItem("runsFilter", JSON.stringify(state.rf)); } catch (e) {}
  state.page.runs = 0;
  rerender();
}
function viewRuns() {
  const o = state.ov; if (!o) return '<div class="empty">Loading…</div>';
  const rf = runsFilter();
  const queued = o.queue.queued.map((s, i) => ({ name: s.name, net: s.net, state: "queued", type: "rl", notes: s.notes, changes: s.changes, vs: s.vs, start: s.start, target: s.updates, queued: true, qpos: i + 1 }));
  const all = o.runs.concat(o.imitation || [], queued);
  const stateOf = (r) => (STOPPED.includes(r.state) ? "stopped" : r.state);
  const tests = {
    search: (r) => !state.filter || (r.name + " " + (r.notes || "") + " " + (r.changes || []).map((c) => c.k + " " + shortVal(c.v)).join(" ")).toLowerCase().includes(state.filter.toLowerCase()),
    state: (r) => rf.state === "all" || stateOf(r) === rf.state,
    type: (r) => rf.type === "all" || r.type === rf.type,
    net: (r) => !rf.net || r.net === rf.net,
    change: (r) => !rf.change || (r.changes || []).some((c) => c.k === rf.change),
    vs: (r) => !rf.vs || r.vs === rf.vs || r.name === rf.vs,
    ranked: (r) => !rf.ranked || !!r.elo,
    hidden: (r) => rf.hidden || !r.hidden,                // local/exp/hidden_runs.json: failed, empty and leftover runs
    where: (r) => { if (!rf.where) return true; const w = whereResult(rf.where); return !w || !w.names || w.names.includes(r.name); },
  };
  const pass = (r, skip) => Object.entries(tests).every(([k, t]) => k === skip || t(r));
  let rows = all.filter((r) => pass(r));
  const k = state.sort.key, dir = state.sort.dir;
  const cost = (r) => (r.cost_hours ? (r.cost_hours.train || 0) + (r.cost_hours.eval || 0) : null);
  const val = { name: (r) => r.name, state: (r) => r.state, role: (r) => r.elo?.position?.label, elo: (r) => r.elo?.elo ?? r.elo_estimate?.elo, squad: (r) => squadOf(r.elo), grade: (r) => r.elo?.grade,
    gd: (r) => ladderGoals(r.elo, r.elo_estimate)?.gd, cost, fin: (r) => r.finished || r.started || null }[k] || ((r) => r.name);
  rows = rows.map((r) => [val(r) ?? null, r]).sort(([x], [y]) => (x === null) - (y === null) || (x > y ? dir : x < y ? -dir : 0)).map((x) => x[1]);      // without a value: last either way
  const th = (key, l, cls = "", tip = "") => `<th class="sort ${cls}" data-sort="${key}"${tip ? ` title="${esc(tip)}"` : ""}>${l}${k === key ? (dir > 0 ? " ↑" : " ↓") : ""}</th>`;
  // each choice shows how many runs it would leave, given the other filters
  const fseg = (key, list) => `<div class="rseg">${list.map(([v, l]) => { const c = all.filter((r) => pass(r, key) && (v === "all" || (key === "state" ? stateOf(r) : r[key]) === v)).length; return `<button class="${rf[key] === v ? "on" : ""}" data-rf="${key}" data-rv="${v}" ${c || v === "all" ? "" : "disabled"}>${l}<span>${c}</span></button>`; }).join("")}</div>`;
  const uniq = (xs) => [...new Set(xs.filter(Boolean))].sort();
  const sel = (key, label, opts, tip = "") => `<label class="fsel ${rf[key] ? "on" : ""}" title="${esc(tip)}"><span>${label}</span><select data-rf="${key}"><option value="">any</option>${opts.map(([v, l]) => `<option value="${esc(v)}" ${rf[key] === v ? "selected" : ""}>${esc(l)}</option>`).join("")}</select></label>`;
  const nets = uniq(all.map((r) => r.net)).map((n) => [n, n]);
  const keys = uniq(all.flatMap((r) => (r.changes || []).map((c) => c.k))).map((x) => [x, x === "start" ? "start net" : x]);
  const ctrls = uniq(all.map((r) => r.vs)).map((x) => [x, x]);
  const active = rf.state !== "all" || rf.type !== "all" || rf.net || rf.change || rf.vs || rf.ranked || rf.hidden || rf.where || rf.group || state.filter;
  const wr = rf.where ? whereResult(rf.where) : null;
  const chk = (key, label, tip = "") => `<label class="fchk ${rf[key] ? "on" : ""}"${tip ? ` title="${esc(tip)}"` : ""}><input type="checkbox" data-rf="${key}" ${rf[key] ? "checked" : ""}> ${label}</label>`;
  const typeSel = `<label class="fsel ${rf.type !== "all" ? "on" : ""}" title="how the net was trained"><span>Type</span><select data-rf="type">${[["all", "any"], ["rl", "self-play (RL)"], ["imitation", "imitation"]].map(([v, l]) => `<option value="${v}" ${rf.type === v ? "selected" : ""}>${l}</option>`).join("")}</select></label>`;
  const filters = `<div class="card fpanel"><div class="fbar">
      <input class="search" placeholder="Search name, notes, settings…" value="${esc(state.filter)}" data-filter>
      ${fseg("state", [["all", "All"], ["running", "Running"], ["queued", "Queued"], ["done", "Done"], ["stopped", "Stopped"], ["imported", "Imported"], ["reference", "Reference"]])}
      <button class="linkbtn" data-rf="reset" ${active ? "" : "disabled"}>Clear filters</button>
    </div>
    <div class="fbar">
      ${typeSel}${sel("net", "Net", nets)}${sel("change", "Changes", keys)}${sel("vs", "Experiment", ctrls, "a control run and the runs judged against it")}
      ${chk("ranked", "Has Elo")}${chk("hidden", `Show hidden <span class="muted">${all.filter((r) => r.hidden).length}</span>`, "failed, empty and leftover runs listed in local/exp/hidden_runs.json")}${chk("group", "Group seeds", "one row per recipe (the spec without its seed): the mean Elo over its seeds ± their standard deviation")}
      <input class="search sql ${rf.where ? "on" : ""}" placeholder="SQL on any setting: w_wall > 0 and lr < 1e-4" value="${esc(rf.where)}" data-rf="where" aria-label="SQL filter, Enter to apply" title="Enter to apply. A condition over run_view of the tracking database (lab/labdb.py): every run column (state, size, seed, start, control, ...) and every setting (lr, rollout, w_xa, ...)">
    </div>${rf.where ? `<p class="small muted">SQL: ${!wr ? "asking…" : wr.error ? `<span class="neg">${esc(wr.error)}</span>` : `${wr.names.length} runs match`}</p>` : ""}</div>`;
  const rated = o.runs.filter((r) => r.elo && !r.hidden && +(r.size || 5) === 5 && r.elo.player);          // each size has its own scale: the best of 5v5
  const best = (v, placed) => rated.filter((r) => v(r.elo) != null && r.elo[placed]).sort((x, y) => v(y.elo) - v(x.elo))[0];
  const topE = best((e) => e.elo, "placed"), topS = best(squadOf, "squad_placed"), top = topE?.elo.id;
  const run = o.status.runner.running, dayAgo = Date.now() / 1000 - 86400, fresh = o.runs.filter((r) => parseT(r.finished) > dayAgo && !["imported", "reference"].includes(r.state)), halted = fresh.filter((r) => STOPPED.includes(r.state)).length;
  const kpis = `<div class="kpis">${kpi("Running", run ? runLink(run.run) : "nothing", run ? (run.evaluating ? "evaluating" : run.eta_hours != null ? dur(run.eta_hours * 3600) + " left" : "") : "the runner is idle")}
    ${kpi("Queued", queued.length, queued.length ? "next: " + esc(queued[0].name) : "nothing waits")}${kpi("Finished, last 24 h", fresh.length - halted, halted ? `${halted} stopped early` : "none stopped early")}
    ${kpi("Best Elo, 5v5", topE ? eloText(topE.elo.elo, (topE.elo.hi - topE.elo.lo) / 2) : "–", topE ? runLink(topE.name) : "")}${kpi("Best squad Elo, 5v5", topS ? eloText(topS.elo.squad_elo, (topS.elo.squad_hi - topS.elo.squad_lo) / 2) : "–", topS ? runLink(topS.name) : "")}</div>`;
  const pg = pager("runs", rows, 25);
  const body = pg.rows.map((r) => {
    const link = !r.queued && r.type !== "imitation", e = r.elo;
    return `<tr class="${link ? "link" : "queued"}" data-run="${link ? esc(r.name) : ""}"><td>${link ? `<input type="checkbox" data-pick="${esc(r.name)}" ${state.selected.has(r.name) ? "checked" : ""} aria-label="select ${esc(r.name)}">` : ""}</td>
      <td title="${esc(r.notes || "")}" class="${r.hidden ? "hid" : ""}">${link ? runLink(r.name) : `<span class="rl"><i class="dot" style="background:${r.queued ? "var(--line)" : runColor(r.name)}"></i>${esc(r.name)}</span>`}${r.type === "imitation" ? ' <span class="type imitation" title="behaviour cloning on the recorded play (il/train.py)">imitation</span>' : ""}${r.size && +r.size !== 5 ? ` <span class="muted small">${r.size}v${r.size}</span>` : ""}</td>
      <td>${stateCell(r, o)}</td><td>${changesCell(r)}</td><td>${r.queued ? "" : roleTag(e?.position)}</td>
      <td class="r elo">${r.queued ? "" : eloCell(e, top, r.elo_estimate)}</td><td class="r elo">${r.queued ? "" : squadCell(e)}</td><td class="r">${r.queued ? "" : e?.grade != null ? gradeText(e) : '<span class="muted">–</span>'}</td><td class="r">${r.queued ? "" : gdCell(ladderGoals(e, r.elo_estimate))}</td>
      <td class="r">${updateCell(r)}</td><td class="r small">${cost(r) != null ? f(cost(r), 1) + " h" : ""}</td><td class="r small muted">${r.finished ? ago(r.finished) : r.started ? "since " + ago(r.started).replace(" ago", "") : ""}</td></tr>${changesRow(r, 12)}`;
  }).join("");
  const n = state.selected.size;
  return `<div class="head"><h1>Runs</h1>
      <div class="tools"><span class="muted small">${rows.length} of ${all.length} runs</span><a class="btn ${n ? "" : "disabled"}" title="tick two runs: how their players play, head to head" href="#/compare?runs=${[...state.selected].map(encodeURIComponent).join(",")}">Compare${n ? ` (${n})` : ""}</a></div></div>
    ${kpis}${filters}
    ${rf.group ? (() => { const g = whereResult(""); return g ? (g.error ? `<div class="empty">${esc(g.error)}</div>` : groupTable(seedGroups(rows.filter((r) => !r.queued), g.recipes || {}))) : '<div class="empty">Loading…</div>'; })() : `
    <div class="card flush"><div class="tbl-wrap"><table class="runs"><thead><tr><th></th>${th("name", "Run")}${th("state", "State")}<th title="what this run changes against its control, or against the default recipe; click a row's changes for the details">Changes</th>${th("role", "Role", "", ROLE_TIP)}${th("elo", "Elo", "r", "the run's player alone: its single Elo in pickups near its level, ±95%. ~ = estimated during training, until its player is placed. Each team size has its own scale")}${th("squad", "Squad Elo", "r", "a team of copies of the run's player against other squads, ±95%: its own scale, never compared with the Elo")}${th("grade", "Grade", "r", "how well it plays on average, 3 to 10 with 6.0 to start, as in soccer: not a strength, the Elo judges")}${th("gd", "GD", "r", "goals scored minus conceded per 90 s match by a side of the run's player and average players (opponent-adjusted); both numbers on hover")}<th class="r">Update</th>${th("cost", "Cost", "r", "machine hours: training + evaluation")}${th("fin", "When", "r")}</tr></thead><tbody>${body || '<tr><td colspan="12" class="muted">No runs match</td></tr>'}</tbody></table></div>${pg.html}</div>`}`;
}
