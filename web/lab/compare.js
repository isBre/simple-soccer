// The Lab (web/lab/core.js has the overview): the Compare page: two players head to head, how they play (docs/lab_design.md "Mirrored
// row"). Every number comes from their traced pickups (elo/metrics.py, docs/match_metrics.md), per 90 s of play; a bar is the
// percentile among the players of the size. Team play leads: does a net pass and give space, or follow the ball?
// #/compare?a=<player>&b=<player>&size=N; ?runs=x,y (the Runs page's ticks) opens those runs' players. A description, never a
// verdict: the Elo judges runs (AGENTS.md).
"use strict";

const CMP_MS = 60000;                                            // the lists and the two cards are read again after this long
const cmp = { lists: {}, cards: {}, msg: "" };                   // size -> {t, rows, play}; "size/id" -> {t, card}
// the rows: [metric, label, unit, what it means]; the other metrics wait behind "Show every metric" with their own labels
const CMP_ROWS = [
  ["Team play", [["passes_ok", "Passes completed", "", "passes of 60 px or more that a teammate controlled"], ["pass_pct", "Pass completion"],
    ["progressive_passes", "Progressive passes", "", "passes that gain at least 20% of half the pitch towards goal"], ["key_passes", "Key passes", "", "the last pass before a teammate's shot"], ["assists", "Assists"],
    ["mate_dist", "To the nearest teammate", " px", "average distance: short = the side stands together, long = it spreads out"],
    ["ball_dist_in", "To the ball, our ball", " px", "average distance to the ball while its side has it: short = follows the ball, long = gives space"],
    ["ball_dist_out", "To the ball, their ball", " px", "average distance to the ball while the other side has it"],
    ["combos", "Scrambles (close touches)", "", "kicks to a teammate under 60 px away (\"combinations\"): mostly scrambles around the ball, not counted as passes"]]],
  ["Attack", [["goals", "Goals"], ["xg", "xG"], ["shots", "Shots"]]],
  ["Dribbling", [["take_ons_won", "Take-ons won"], ["dispossessed", "Dispossessed", "", "carries and knock-ons lost to an opponent"]]],
  ["Defending", [["interceptions", "Interceptions"], ["recoveries", "Recoveries", "", "loose balls won and kept"], ["saves", "Saves"]]],
];
const CMP_TEAM = new Set(["passes_ok", "passes_failed", "pass_pct", "pass_len", "progressive_passes", "key_passes", "assists", "xa", "combos", "mate_dist", "deepest_pct", "highest_pct"]);   // needs a teammate: not at 1v1
const cmpShort = (id) => String(id).replace(/^player:/, "");

// a metric's value as the pages say it: a ratio in % with what it counts ("62% · 55 shots"), a rate with its 95% interval
function metricValue(m) {
  if (m.v == null) return { v: "–", sub: "" };
  const pct = m.key.endsWith("_pct");
  const v = pct ? `${Math.round(m.v)}%` : Math.abs(m.v) >= 1000 ? Math.round(m.v).toLocaleString("en") : f(m.v, m.dec);
  const cd = m.ci != null && m.ci > 0 && m.ci < 0.5 * 10 ** -m.dec ? m.dec + 1 : m.dec;   // an interval that would round to 0
  const sub = m.of && m.n != null ? `${Number(m.n).toLocaleString("en")} ${m.of}` : m.ci != null ? `±${Math.abs(m.ci) >= 1000 ? Math.round(m.ci) : f(m.ci, cd)}` : "";
  return { v, sub };
}

// ---------- data ----------
function cmpLists(size) {
  const have = cmp.lists[size], busy = document.activeElement?.dataset?.sel?.startsWith("cmp");      // never redraw under someone typing
  if (pending["_cl" + size] || (have && (busy || Date.now() - have.t < CMP_MS))) return have;
  pending["_cl" + size] = true;
  Promise.all([getJSON("/api/v1/ranking?size=" + size), getJSON("/api/metrics?size=" + size)])
    .then(([r, play]) => { cmp.lists[size] = { t: Date.now(), rows: r.data.rows.filter((x) => x.entry === "player"), play }; })
    .catch(() => { cmp.lists[size] = { ...(have || { error: true }), t: Date.now() }; }).finally(() => { delete pending["_cl" + size]; render(); });
  return have;
}
function cmpCard(size, id) {
  const key = size + "/" + id, have = cmp.cards[key];
  if (pending["_cc" + key] || (have && Date.now() - have.t < CMP_MS)) return have;
  pending["_cc" + key] = true;
  getJSON(`/api/game/player_metrics?id=${encodeURIComponent(cmpShort(id))}&size=${size}`)
    .then((d) => { cmp.cards[key] = { t: Date.now(), card: d.card }; })
    .catch(() => { cmp.cards[key] = { ...(have || { error: true }), t: Date.now() }; }).finally(() => { delete pending["_cc" + key]; render(); });
  return have;
}
// the quick picks of a size: the newest net (its Elo may still be settling) and the placed players it is worth comparing with, all
// with enough traced matches
function cmpPicks(L) {
  const traced = L.rows.filter((r) => (L.play.players[r.id]?.matches || 0) >= L.play.min_matches), fresh = traced.filter((r) => r.kind === "net");
  const ok = traced.filter((r) => r.placed), nets = ok.filter((r) => r.kind === "net");
  const best = (rows, val) => rows.reduce((a, r) => (a && val(a) >= val(r) ? a : r), null), passes = (r) => L.play.players[r.id].v.passes_ok ?? 0;
  const day = fresh.reduce((a, r) => (r.made > a ? r.made : a), ""), end = (r) => state.ov?.runs.find((x) => x.name === r.run)?.finished || "";
  const newest = fresh.filter((r) => r.made === day).reduce((a, r) => (a && end(a) >= end(r) ? a : r), null);
  return { newest, strongest: best(nets, (r) => r.elo), passer: best(nets.filter((r) => passes(r) > 0), passes), rules: best(ok.filter((r) => r.kind !== "net"), (r) => r.elo) };
}
// the two players of the page: the link's, the ticked runs' players, else the newest net against the strongest one
function cmpPair(L, params) {
  const byId = (id) => id && (L.rows.find((r) => r.id === "player:" + cmpShort(id)) || { id: "player:" + cmpShort(id), name: cmpShort(id), missing: true });
  const runs = (params.get("runs") || "").split(",").filter(Boolean), notes = [], found = [];
  for (const n of runs) { const r = L.rows.find((x) => x.run === n); if (r) found.push(r); else notes.push(`${n} has no player at this size yet: a run's player comes when it finishes.`); }
  if (found.length > 2) notes.push(`Two players at a time: the first two of the ${found.length} runs are shown.`);
  const pick = cmpPicks(L), a = byId(params.get("a")) || found[0] || pick.newest || pick.strongest || L.rows[0];
  const b = byId(params.get("b")) || found[1] || [pick.strongest, pick.rules, pick.passer, ...L.rows].find((r) => r && r.id !== a?.id);
  return { a, b, pick, notes };
}

// ---------- controls ----------
const cmpSize = (params) => { const n = +params.get("size"); return n >= 1 && n <= 5 ? n : 5; };
function cmpGo(change) {
  const p = route().params, size = cmpSize(p), L = cmp.lists[size];
  if (!L || L.error) return;
  const { a, b } = cmpPair(L, p), next = { a: a?.id, b: b?.id, size, ...change };
  const q = new URLSearchParams({ a: cmpShort(next.a || ""), b: cmpShort(next.b || ""), size: next.size });
  const hash = "#/compare?" + q;
  if (location.hash === hash) rerender(); else location.hash = hash;
}
// a typed name: a player's or a run's, whole, else the only one that contains it
function cmpFind(text) {
  const L = cmp.lists[cmpSize(route().params)], q = text.trim().toLowerCase();
  if (!q || !L || L.error) return null;
  const names = (r) => [r.name, r.run].filter(Boolean).map((x) => x.toLowerCase());
  const whole = L.rows.find((r) => names(r).includes(q)), part = whole ? [] : L.rows.filter((r) => names(r).some((x) => x.includes(q)));
  cmp.msg = whole || part.length === 1 ? "" : part.length ? `${part.length} players match "${text.trim()}": pick one from the list.` : `No player or run called "${text.trim()}" at this size.`;
  return whole || (part.length === 1 ? part[0] : null);
}
const cmpSet = (side) => (text) => { const r = cmpFind(text); document.activeElement?.blur(); if (r) cmpGo({ [side]: r.id }); else rerender(); };
onSeg.cmpa = cmpSet("a");
onSeg.cmpb = cmpSet("b");
onSeg.cmppick = (id) => { cmp.msg = ""; cmpGo({ b: id }); };
onSeg.cmpsize = (v) => { cmp.msg = ""; cmpGo({ size: +v }); };
onSeg.cmpswap = () => { const L = cmp.lists[cmpSize(route().params)]; if (!L || L.error) return; const { a, b } = cmpPair(L, route().params); cmp.msg = ""; cmpGo({ a: b?.id, b: a?.id }); };

// ---------- the page ----------
function viewCompare(params) {
  const size = cmpSize(params), L = cmpLists(size);
  const head = `<div class="head"><div><h1>Compare</h1><p>Two players head to head: how they play, per 90 s of play.</p></div>${seg("cmpsize", [1, 2, 3, 4, 5].map((n) => [n, `${n}v${n}`]), size)}</div>`;
  if (!L || (!state.ov && !state.firstFail)) return head + '<div class="empty">Loading the players…</div>';   // the overview knows which run finished last (the newest net)
  if (L.error) return head + '<div class="empty">The players could not be read (see the web app\'s log).</div>';
  const { a, b, pick, notes } = cmpPair(L, params);
  if (!a || !b) return head + `<div class="empty">Two rated players are needed, and ${size}v${size} has fewer so far.</div>`;
  const input = (side, r) => `<input class="search" list="cmplist" data-sel="cmp${side}" placeholder="${esc(r.name)}" aria-label="${side === "a" ? "Left" : "Right"} player: ${esc(r.name)}. Type a player or a run">`;
  const quick = [["strongest net", pick.strongest, "the net with the highest single Elo"], ["net that passes most", pick.passer, "the net with the most completed passes per 90 s"], ["strongest rule-based", pick.rules, "the rule-based player with the highest single Elo"]]
    .filter(([, r]) => r && r.id !== a.id).map(([l, r, tip]) => `<button class="pill ${r.id === b.id ? "on" : ""}" data-seg="cmppick" data-val="${esc(r.id)}" title="${esc(`${tip}: ${r.name}`)}">${l}</button>`).join("");
  const bar = `<div class="fbar cmp-bar">${input("a", a)}<span class="rseg"><button data-seg="cmpswap" title="Swap the two players">⇄ Swap</button></span>${input("b", b)}<span class="pills"><span class="muted small">against the</span>${quick}</span></div>
    <datalist id="cmplist">${L.rows.map((r) => `<option value="${esc(r.name)}">${esc([r.run, `Elo ${Math.round(r.elo)}`].filter(Boolean).join(" · "))}</option>`).join("")}${L.rows.filter((r) => r.run).map((r) => `<option value="${esc(r.run)}">${esc(r.name)}</option>`).join("")}</datalist>`;
  const said = [cmp.msg, ...notes].filter(Boolean).map((t) => `<p class="warn small">${esc(t)}</p>`).join("");
  const ca = a.missing ? null : cmpCard(size, a.id), cb = b.missing ? null : cmpCard(size, b.id);
  return head + bar + said + `<section class="card cmp"><div class="cmp-who">${cmpWho(a, ca, size)}<span class="muted">vs</span>${cmpWho(b, cb, size)}</div></section>${cmpRows(a, b, ca, cb, size, L)}`;
}
// one player: who it is, its ratings (they judge, the bars describe), its position, tags and style in a sentence
function cmpWho(r, c, size) {
  if (r.missing) return `<div><h2>${esc(r.name)}</h2><p class="muted">No rated player with this name at ${size}v${size}.</p></div>`;
  const st = c?.card?.style || {}, fact = (l, v, tip) => `<span title="${esc(tip)}"><small>${l}</small>${v}</span>`;
  return `<div><h2><a href="${playerHref(r.id, size)}" title="All its stats at ${size}v${size} (opens in the Game)">${esc(r.name)}</a></h2>
    <p class="muted small">${r.kind === "net" ? "net" : "rule-based"}${r.run ? ` · ${runLink(r.run)}` : ""}</p>
    <div class="cmp-facts">${fact("Single Elo", r.games ? eloText(r.elo, (r.hi - r.lo) / 2) : "–", "the player alone, in pickups near its level")}${fact("Squad Elo", r.squad_games ? eloText(r.squad_elo, (r.squad_hi - r.squad_lo) / 2) : "–", "a team of copies of it, against other squads: its own scale")}${fact("Grade", gradeText(r), "how well it plays on average, 3 to 10, 6.0 to start")}${fact("Matches", c?.card ? c.card.matches.toLocaleString("en") : "–", "traced pickups the numbers below come from")}</div>
    <p class="cmp-style">${posTag(st.position, "sm")} ${(st.tags || []).map((t) => `<span class="pp-tag sm">${esc(t.label)}</span>`).join(" ")} ${esc(st.text || "")}</p></div>`;
}
// the mirrored rows: number · bar towards the middle · label · bar · number. The higher number is bold only when both have an interval
// and the two do not overlap
function cmpRows(a, b, ca, cb, size, L) {
  if (a.missing || b.missing) return "";
  if (!ca || !cb) return '<div class="empty">Loading how they play…</div>';
  const none = [[a, ca], [b, cb]].filter(([, c]) => !c.card).map(([r]) => r.name);
  if (none.length) return `<div class="empty">${esc(none.join(" and "))}: no traced pickups at ${size}v${size} yet. New pickups are traced as they are played.</div>`;
  const A = Object.fromEntries(ca.card.metrics.map((m) => [m.key, m])), B = Object.fromEntries(cb.card.metrics.map((m) => [m.key, m]));
  const row = ([key, label, unit = "", tip = ""]) => {
    const fine = (m) => m && (m.dec === 1 && Math.abs(m.v ?? 0) < 10 ? { ...m, dec: 2 } : m);      // 0.49 and 0.38 passes, not 0.5 and 0.4
    const x = fine(A[key]), y = fine(B[key]);
    if (!x || !y || (x.v == null && y.v == null) || (size === 1 && CMP_TEAM.has(key))) return "";
    const sure = x.ci != null && y.ci != null && Math.abs(x.v - y.v) > x.ci + y.ci;
    const num = (m, o, cls) => { const t = metricValue(m); return `<span class="cmp-n ${cls}${sure && m.v > o.v ? " hi" : ""}" title="${esc(`${t.v}${m.v == null ? "" : unit}${t.sub ? ` (${t.sub})` : ""}${m.pct == null ? "" : ` · more than ${m.pct}% of the players`}`)}">${t.v}${m.v == null ? "" : unit}</span>`; };
    const track = (m, cls) => `<span class="cmp-t ${cls}"><i style="width:${m.pct ?? 0}%"></i></span>`;
    return `<div class="cmp-r">${num(x, y, "l")}${track(x, "l")}<span class="cmp-l"${tip || x.hint ? ` title="${esc(tip || x.hint)}"` : ""}>${esc(label || x.label)}</span>${track(y, "r")}${num(y, x, "r")}</div>`;
  };
  const group = ([title, rows]) => { const html = rows.map(row).join(""); return html && `<section class="card"><h3 class="cmp-g">${esc(title)}</h3>${html}</section>`; };
  const shown = new Set(CMP_ROWS.flatMap(([, rows]) => rows.map(([k]) => k))), rest = {};
  for (const m of ca.card.metrics) if (!shown.has(m.key)) (rest[m.group] = rest[m.group] || []).push([m.key, m.label]);
  const few = [ca.card, cb.card].filter((c) => !c.shown).map((c) => c.name), n = Math.max(0, ...Object.values(L.play.ref).map((r) => r.n));
  const more = (title) => { const m = state.open.cmpall && rest[title]; delete rest[title]; return m || []; };
  const lead = CMP_ROWS.map(([title, rows], i) => [size === 1 && !i ? "On the pitch" : title, [...rows, ...more(title)]]);
  return `${few.length ? `<p class="warn small">${esc(few.join(" and "))}: fewer than ${L.play.min_matches} traced pickups, the numbers are still rough.</p>` : ""}
    <div class="cmp-cards">${lead.map(group).join("")}${state.open.cmpall ? Object.entries(rest).map(group).join("") : ""}</div>
    <div class="cmp-more"><button class="linkbtn" data-open="cmpall">${state.open.cmpall ? "Show fewer metrics" : "Show every metric"}</button></div>
    <p class="muted small">Bar: the percentile among the ${n} players at ${size}v${size} with enough matches. A long bar means more, not better. Bold: higher beyond the 95% intervals. The numbers come from pickups with other players near its level, not from a team of its copies. <a href="#/docs/docs__match_metrics.md">How each is measured</a></p>`;
}
