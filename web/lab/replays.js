// The Lab (web/lab/core.js has the overview): the Replays page and the match card on Now. Both show rated matches of this machine,
// played again from their seed on the server (lab/replays.py: a match that does not end with the stored score is refused) and sent
// whole in the Game's stream format; the Game's renderer draws them (Game.viewer = web/game/render.js), timed by this page's clock,
// so they can be paused, searched and sped up. A "show" is one such player: rv.page (the Replays page) and rv.card (Now).
// The page's state is in its address: #/replays?player=<id>&size=N&kind=squad|pickup&id=<match>.
"use strict";

const FS_ICON = [   // enter / leave full screen
  '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>',
  '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5"/></svg>'];
const CARD_ZOOM = 2.2;               // the Now card is small: its camera follows the ball closer than the Game's
const RV_FPS = 30, RV_HOLD_S = 2.5;  // frames a second of a replay; how long the last one stays before the next match
const RV_KINDS = [["squad", "Squad"], ["pickup", "Pickup"]];
// a choice kept in this browser, on until it is switched off
function rvPref(key, v) {
  try { if (v === undefined) return localStorage.getItem(key) !== "0"; localStorage.setItem(key, v ? "1" : "0"); } catch (e) {}
  return v ?? true;
}
const rv = { player: "", size: 5, kind: "squad", result: "all", at: 0, id: 0, list: null, listKey: "", msg: "", who: null, synced: null, raf: 0, speed: 1,
  follow: rvPref("replayFollow"), names: rvPref("replayNames"), calls: rvPref("replayCalls") };
const newShow = (card) => ({ card, d: null, want: "", i: 0, playing: true, hold: 0, last: 0, err: "", goalAt: -1, onEnd: null,
  M: { viewer: true, p: {}, meta: null, frames: [], cam: null, parts: [], mes: [], goal: null, lastStep: 0, partAcc: 0, paused: false, delay: 20, zoom: "",
    noHud: card, hideCalls: true, waitText: "", cv: null } });
rv.page = newShow(false); rv.card = newShow(true);

// the newest finished run whose player has ratings: what the page and the card open with
function latestPlayerRun() {
  return (state.ov?.runs || []).filter((r) => r.finished && r.player && !r.hidden).sort((a, b) => (a.finished < b.finished ? 1 : -1))[0] || null;
}
const pidOf = (id) => String(id || "").replace(/^player:/, "");
async function rvJSON(url) {                     // like getJSON, with the server's reason when it refuses
  const r = await fetch(url, { cache: "no-store" }), d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || "the server answered " + r.status);
  return d;
}

// ---------- a show: load a match, draw it at its position ----------
function showMatch(S, kind, id, player, onLoad) {
  const key = kind + ":" + id + ":" + player;
  Object.assign(S, { want: key, d: null, err: "", i: 0, hold: 0, goalAt: -1 });
  Object.assign(S.M, { meta: null, frames: [], cam: null, parts: [], goal: null, callSeen: null, waitText: "Playing the match again…" });
  rvJSON(`/api/replays/match?kind=${kind}&id=${id}&player=${encodeURIComponent(player)}`).then((d) => {
    if (S.want !== key) return;                  // another match was picked meanwhile
    Game.viewer.prepareMeta(S.M, d.meta);
    const ring = d.kind === "pickup" && d.size > 1;
    S.M.overlay = ring ? (ctx, m, a, b, L) => rvRing(ctx, m, a, b, L, d.mine) : null;
    Object.assign(S, { d, i: 0, playing: true });
    onLoad?.(d);
  }).catch((e) => { if (S.want === key) { S.err = e.message; S.M.waitText = "This match cannot be shown"; onLoad?.(null); } });
}
// the followed player among the ten of a pickup
function rvRing(ctx, m, a, b, L, mine) {
  m.players.forEach((p, k) => {
    if (!mine.includes(p.uid)) return;
    ctx.save(); ctx.beginPath(); ctx.arc(L(a.p[2 * k], b.p[2 * k]), L(a.p[2 * k + 1], b.p[2 * k + 1]), p.r + 7, 0, 2 * Math.PI);
    ctx.lineWidth = 4; ctx.strokeStyle = "#ffd60a"; ctx.stroke(); ctx.restore();
  });
}
function showSeek(S, i) {
  if (!S.d) return;
  S.i = Math.max(0, Math.min(S.d.frames.length - 1, i)); S.hold = 0;
  Object.assign(S.M, { cam: null, parts: [], callSeen: null });
}
function showStep(S, ts) {
  const dt = S.last ? Math.min(0.25, (ts - S.last) / 1000) : 0, M = S.M;
  S.last = ts;
  if (!S.d) { Game.viewer.drawMatch(M, ts); return; }
  const fr = S.d.frames, n = fr.length, pace = S.playing ? (S.card ? 1 : rv.speed) : 0;
  // a call is drawn for a moment of real time (render.js drawCalls): here that moment follows the match, so it stays while paused
  for (const c of Object.values(M.callSeen || {})) {
    const d = dt * 1000 * (1 - pace); c.at += d; for (const k in c.last) c.last[k] += d;
    if (!pace) c.at = Math.min(c.at, performance.now() - 300);                             // paused as it fades in (or after a seek): fully there
  }
  if (S.playing) {
    if (S.i < n - 1) S.i = Math.min(n - 1, S.i + dt * RV_FPS * pace);
    else if ((S.hold += dt) > RV_HOLD_S) { S.hold = 0; S.playing = false; S.onEnd?.(); if (!S.d) return; }
  }
  // drawMatch shows the moment (now - delay): only the frames around the position are handed over, timed so that it falls there
  const i0 = Math.max(0, Math.floor(S.i) - 1), now = performance.now();
  M.frames = fr.slice(i0, i0 + 4);
  M.frames.forEach((x, j) => { x.at = now - M.delay - (S.i - i0 - j) * (1000 / RV_FPS); });
  M.paused = !S.playing;
  const cur = fr[Math.min(n - 1, Math.ceil(S.i))], g = cur.st === 1 ? S.d.goals.findLastIndex((x) => x.i <= Math.ceil(S.i) + 1) : -1;
  if (g !== S.goalAt) {                          // a goal pause begins (or the seek bar landed in one): the banner, as in the Game
    S.goalAt = g;
    if (g >= 0) { const x = S.d.goals[g]; Game.viewer.onGoal(M, { team: x.team, scorer_name: x.scorer, own: x.own }); if (!S.playing) M.parts = []; }
  }
  Game.viewer.drawMatch(M, ts);
}
function rvLoop(ts) {
  rv.raf = 0;
  let any = false;
  for (const S of [rv.page, rv.card]) if (S.M.cv && S.M.cv.isConnected) { any = true; showStep(S, ts); }
  if (!any) return;
  if (rv.page.M.cv?.isConnected) rvControls();
  if (rv.card.M.cv?.isConnected) rvCardFoot();
  rv.raf = requestAnimationFrame(rvLoop);
}
// called after every render: the canvases of the new page become the shows' (the match goes on where it was)
function mountReplays(root) {
  const page = $("#rv-cv", root), card = $("#rv-card", root);
  rv.page.M.cv = page; rv.card.M.cv = card;
  Object.assign(rv.page.M, { zoom: rv.follow ? "" : "fit", hideNames: !rv.names, hideCalls: !rv.calls }); rv.card.M.zoom = CARD_ZOOM;
  if (card) startCard();
  if ((page || card) && !rv.raf) { rv.page.last = rv.card.last = 0; rv.raf = requestAnimationFrame(rvLoop); }
}
function stopReplays() { cancelAnimationFrame(rv.raf); rv.raf = 0; rv.page.M.cv = rv.card.M.cv = null; }

// ---------- the Replays page: its state, the list ----------
const rvQuery = () => new URLSearchParams({ player: rv.player, size: rv.size, kind: rv.kind, ...(rv.id ? { id: rv.id } : {}) }).toString();
function rvAddress() { rv.synced = rvQuery(); history.replaceState(null, "", "#/replays?" + rv.synced); }
// the address leads: a link (run page, Now card, a shared one) sets the page; the controls write it back (rvAddress)
function rvSync(params) {
  const qs = params.toString();
  if (rv.synced !== null && (qs === rv.synced || (!qs && rv.player))) return;
  const id = +params.get("id") || 0, run = latestPlayerRun();
  if (!qs && !run && !rv.who) return;            // nothing to open with yet (the runs or the players are still loading)
  rv.synced = qs;
  rv.kind = params.get("kind") === "pickup" ? "pickup" : "squad";
  rv.player = pidOf(params.get("player")) || (id ? "" : pidOf(run?.player.id) || rv.who?.players?.[0]?.id || "");
  rv.size = +params.get("size") || (params.get("player") ? 5 : run?.size || 5);
  Object.assign(rv, { result: "all", at: 0, id, list: null, listKey: "", msg: "" });
  if (id) rvPlay(id, false);
  else Object.assign(rv.page, { d: null, want: "", err: "" });
}
function loadWho() {
  if (rv.who || pending._rvw) return;
  pending._rvw = true;
  rvJSON("/api/replays/players").then((d) => { rv.who = d; }).catch((e) => { rv.who = { players: [], error: e.message }; })
    .finally(() => { delete pending._rvw; render(); });
}
function loadMatches() {
  if (!rv.player) return;
  const key = [rv.player, rv.size, rv.kind, rv.result, rv.at].join("|");
  if (rv.listKey === key) return;
  rv.listKey = key;
  rvJSON(`/api/replays?player=${encodeURIComponent(rv.player)}&size=${rv.size}&kind=${rv.kind}&result=${rv.result}&page=${rv.at}`).then((d) => {
    if (rv.listKey !== key) return;
    if (!d.player.sizes.includes(rv.size) && d.player.sizes.length) { rv.size = d.player.sizes[d.player.sizes.length - 1]; rerender(); return; }
    rv.list = d; rv.msg = "";
    if (!rv.id && d.rows.length && route().view === "replays") rvPlay(d.rows[0].id);
    rerender();
  }).catch((e) => { if (rv.listKey === key) { rv.list = null; rv.msg = e.message; rerender(); } });
}
function rvPlay(id, write = true) {
  rv.id = id;
  if (write) rvAddress();
  showMatch(rv.page, rv.kind, id, rv.player, (d) => {
    if (d && !rv.player) { rv.player = d.player.id; rv.size = d.size; rvAddress(); }       // a link with only the match
    rerender();
  });
}
// the next match is the one below in the list (older)
function rvStep(by) {
  const rows = rv.list?.rows || [], k = rows.findIndex((r) => r.id === rv.id), to = rows[k + by];
  if (k >= 0 && to) { rvPlay(to.id); rerender(); $(".rv-row.on")?.scrollIntoView({ block: "nearest" }); return true; }
  return false;
}
rv.page.onEnd = () => rvStep(1);
// another player, size or kind: a new list, and its newest match
function rvPick(change) {
  Object.assign(rv, change, { at: 0, id: 0, list: null, listKey: "", msg: "" });
  Object.assign(rv.page, { d: null, want: "", err: "" });
  Object.assign(rv.page.M, { meta: null, frames: [], waitText: "" });
  rvAddress(); rerender();
}
onSeg.rvsize = (v) => rvPick({ size: +v });
onSeg.rvkind = (v) => rvPick({ kind: v });
onSeg.rvres = (v) => { rv.result = v; rv.at = 0; rerender(); };                             // a filter: the match on screen goes on
onSeg.rvcam = (v) => {
  rv.follow = rvPref("replayFollow", v === "1"); rv.page.M.cam = null; rerender();
};
onSeg.rvnames = (on) => { rv.names = rvPref("replayNames", on); rerender(); };
onSeg.rvcalls = (on) => { rv.calls = rvPref("replayCalls", on); rv.page.M.callSeen = null; rerender(); };
onSeg.rvspeed = (v) => { rv.speed = +v; rerender(); };
const whoLabel = (p) => (p.run ? `${p.name} · ${p.run}` : p.name);

// ---------- the Replays page: its parts ----------
function viewReplays(r) {
  loadWho(); rvSync(r.params); loadMatches();
  const S = rv.page, d = S.d, n = d ? d.frames.length : 0;
  const silent = d && !d.frames.some((x) => x.c.some(Boolean));
  const marks = d ? d.goals.map((g) => `<i class="${g.team === d.me ? "for" : "against"}" style="left:${((100 * g.i) / Math.max(1, n - 1)).toFixed(2)}%" title="${esc(`${clockText(d.frames[g.i].tl)} left: ${g.team === d.me ? "goal" : "goal against"}${g.scorer ? " · " + g.scorer : ""}${g.own ? " (own goal)" : ""}`)}"></i>`).join("") : "";
  return `<div class="rv-wrap fit">
      <div class="rv-main"><canvas id="rv-cv"></canvas>
        <div class="rv-bar"><div class="rv-line"><button class="rv-btn" data-rv="play" id="rv-play" title="Play / pause (space)" aria-label="Play or pause">❚❚</button>
          <button class="rv-btn" data-rv="next" title="Next match (N)" aria-label="Next match">⏭</button>
          <div class="rv-seek"><input type="range" id="rv-seek" min="0" max="${Math.max(1, n - 1)}" value="${Math.floor(S.i)}" ${d ? "" : "disabled"} aria-label="Position in the match"><div class="rv-marks">${marks}</div></div>
          <span id="rv-clock" class="mono small"></span></div>
          <div class="rv-line">${seg("rvspeed", [[0.5, "½×"], [1, "1×"], [2, "2×"], [4, "4×"]], rv.speed)}
          ${seg("rvcam", [["1", "Follow ball"], ["0", "Whole pitch"]], rv.follow ? "1" : "0")}
          ${rvSwitch("rvnames", "Names", rv.names, "The players' names under them (L)")}${rvSwitch("rvcalls", silent ? "Calls (none)" : "Calls", rv.calls, silent ? "Nobody calls in this match: its players are nets that never learned to" : "What the players call to each other: on the ball (dotted line), free (disc), running (wedge), cover (crescent) (C)")}
          <button class="rv-btn" data-fs title="Full screen" aria-label="Full screen">${FS_ICON[document.body.classList.contains("rv-fs") ? 1 : 0]}</button></div></div></div>
      <aside class="card rv-side">${rvSide(d)}</aside></div>`;
}
const rvSwitch = (key, label, on, tip) => `<label class="rv-switch" title="${esc(tip)}"><input type="checkbox" role="switch" aria-label="${label}" data-sel="${key}" ${on ? "checked" : ""}><i></i>${label}</label>`;
function rvSide(d) {
  const me = (rv.who?.players || []).find((p) => p.id === rv.player), sizes = rv.list?.player.sizes || me?.sizes || [rv.size], l = rv.list, c = l?.counts;
  const pick = `<input id="rv-who" class="search" list="rv-wholist" value="${esc(me ? whoLabel(me) : rv.player)}" placeholder="Player or run…" aria-label="Player or run"><datalist id="rv-wholist">${(rv.who?.players || []).map((p) => `<option value="${esc(whoLabel(p))}">`).join("")}</datalist>`;
  const links = me ? `<div class="rv-links small">${me.run ? runLink(me.run) : ""}<a href="#/game/players/${encodeURIComponent(me.id)}">player page ›</a></div>` : "";
  const about = rv.kind === "squad" ? "Copies of it against another player's copies: its squad Elo." : "Mixed sides near its level: its single Elo. Yellow ring: the player.";
  const now = rv.page.err ? `<p class="neg small">${esc(rv.page.err)}</p>`
    : d ? `<div class="rv-now"><div class="lc-score"><span class="nm rv-blue">${esc(d.meta.teams[d.me].name)}</span><b>${d.score[0]} – ${d.score[1]}</b><span class="nm r rv-red">${esc(d.meta.teams[1 - d.me].name)}</span></div>
        <div class="muted small">${d.size}v${d.size} · ${esc(d.t.replace("T", " ").slice(0, 16))} · it attacks ${d.me === 0 ? "right →" : "← left"}</div></div>` : '<p class="muted small">Playing the match again…</p>';
  const row = (r) => `<button class="rv-row${r.id === rv.id ? " on" : ""}" data-rvid="${r.id}" title="${esc((r.mates.length && rv.kind === "pickup" ? `with ${r.mates.join(", ")}\n` : "") + "against " + r.opp.join(", "))}"><b class="${r.res === "w" ? "pos" : r.res === "l" ? "neg" : "muted"}">${r.gf}–${r.ga}</b><span class="nm">${esc(r.opp.join(", "))}</span><time>${esc(r.t.slice(5, 16).replace("T", " "))}</time></button>`;
  const from = l ? l.page * l.per_page : 0;
  const rows = rv.msg ? `<p class="neg small">${esc(rv.msg)}</p>` : !l ? '<p class="muted small">Loading the matches…</p>'
    : l.rows.length ? l.rows.map(row).join("") : `<p class="muted small">${c.all ? "None with this result." : `No ${rv.kind} match at ${rv.size}v${rv.size} that can be played again yet.`}</p>`;
  const pages = l && l.total > l.per_page ? `<div class="pager"><span>${from + 1}–${from + l.rows.length} of ${l.total}</span><span class="pg"><button data-rvpage="${l.page - 1}" ${l.page ? "" : "disabled"} aria-label="newer matches">‹</button><button data-rvpage="${l.page + 1}" ${from + l.per_page < l.total ? "" : "disabled"} aria-label="older matches">›</button></span></div>` : "";
  return `<div class="rv-pick">${pick}${links}<div class="rv-segs">${seg("rvsize", sizes.map((s) => [s, s + "v" + s]), rv.size)}${seg("rvkind", RV_KINDS, rv.kind)}</div>
      <p class="muted small">${about}</p></div>
    ${rv.id ? now : ""}
    ${seg("rvres", [["all", "All", c?.all], ["w", "Won", c?.w], ["d", "Drawn", c?.d], ["l", "Lost", c?.l]], rv.result)}
    <div class="rv-list">${rows}</div>${pages}`;
}
// what moves with the match: the seek bar, the clock, the play button
function rvControls() {
  const S = rv.page, bar = $("#rv-seek"), btn = $("#rv-play"), clock = $("#rv-clock");
  if (btn) { const t = S.playing && S.d ? "❚❚" : "►"; if (btn.textContent !== t) btn.textContent = t; }
  if (!S.d) { if (clock) clock.textContent = ""; return; }
  if (bar && !bar.matches(":active")) bar.value = Math.floor(S.i);
  const fr = S.d.frames[Math.floor(S.i)], t = fr.st === 2 ? "full time" : fr.ot ? "overtime" : clockText(fr.tl);
  if (clock && clock.textContent !== t) clock.textContent = t;
}
function rvToggle() {
  const S = rv.page; if (!S.d) return;
  if (!S.playing && S.i >= S.d.frames.length - 1) showSeek(S, 0);
  S.playing = !S.playing;
}

// ---------- the card on Now: the newest squad matches of the latest finished run's player, one after the other ----------
const replayCard = () => {
  const run = latestPlayerRun();
  return `<a class="card s4 live-card" id="rv-cardlink" href="#/replays" title="Open this match on the Replays page">${cardHead("Replay" + (run ? " · " + esc(run.name) : ""), '<span class="muted small">open →</span>')}
  <div class="lc-view"><canvas id="rv-card"></canvas></div><div id="lc-foot" class="lc-foot"></div></a>`;
};
function startCard() {
  const run = latestPlayerRun(), S = rv.card, key = run ? pidOf(run.player.id) + "|" + (run.size || 5) : "";
  if (S.of === key) return;
  Object.assign(S, { of: key, d: null, want: "", err: "", rows: [], k: 0 });
  S.M.waitText = run ? "Looking for its matches…" : "No finished run has a player yet";
  if (!run) return;
  const load = (kind) => rvJSON(`/api/replays?player=${encodeURIComponent(pidOf(run.player.id))}&size=${run.size || 5}&kind=${kind}`).then((l) => {
    if (S.of !== key) return null;
    if (!l.rows.length) return kind === "squad" ? load("pickup") : Promise.reject(new Error("No rated match to show yet"));
    Object.assign(S, { rows: l.rows.slice(0, 10), kind });
    return cardPlay(0);
  });
  load("squad").catch((e) => { if (S.of === key) { S.err = e.message; S.M.waitText = "No match to show"; } });
}
function cardPlay(k) {
  const S = rv.card; S.k = k;
  showMatch(S, S.kind, S.rows[k].id, S.of.split("|")[0]);
}
rv.card.onEnd = () => { if (rv.card.rows.length) cardPlay((rv.card.k + 1) % rv.card.rows.length); };
function rvCardFoot() {
  const S = rv.card, el = $("#lc-foot"), link = $("#rv-cardlink"); if (!el) return;
  let html;
  if (!S.d) html = `<div class="muted small">${esc(S.err || (S.rows?.length ? "Playing the match again…" : ""))}</div>`;
  else {
    const d = S.d, fr = d.frames[Math.floor(S.i)], t = d.meta.teams;
    html = `<div class="lc-score"><span class="nm rv-blue">${esc(t[d.me].name)}</span><b>${fr.sc[d.me]} – ${fr.sc[1 - d.me]}</b><span class="nm r rv-red">${esc(t[1 - d.me].name)}</span></div>
      <div class="lc-elo muted"><span>${esc(d.kind)} match · ${d.size}v${d.size}</span><span>${fr.st === 2 ? "full time" : clockText(fr.tl)}</span><span>${esc(d.t.slice(5, 16).replace("T", " "))}</span></div>`;
    const to = `#/replays?player=${encodeURIComponent(d.player.id)}&size=${d.size}&kind=${d.kind}&id=${d.id}`;
    if (link && link.getAttribute("href") !== to) link.setAttribute("href", to);
  }
  if (S.footHtml !== html || !el.innerHTML) { S.footHtml = html; el.innerHTML = html; }
}

// ---------- events ----------
document.addEventListener("click", (e) => {
  const t = e.target, row = t.closest("[data-rvid]"), pg = t.closest("[data-rvpage]"), b = t.closest("[data-rv]");
  if (row) { rvPlay(+row.dataset.rvid); rerender(); }
  else if (pg) { rv.at = +pg.dataset.rvpage; rerender(); }
  else if (b && b.dataset.rv === "play") rvToggle();
  else if (b && b.dataset.rv === "next") rvStep(1);
});
document.addEventListener("input", (e) => { if (e.target.id === "rv-seek") showSeek(rv.page, +e.target.value); });
document.addEventListener("change", (e) => {
  if (e.target.id === "rv-seek") { e.target.blur(); return; }                               // the keys go back to the match
  if (e.target.id !== "rv-who") return;
  const q = e.target.value.trim().toLowerCase(), all = rv.who?.players || [];
  const p = all.find((x) => whoLabel(x).toLowerCase() === q) || all.find((x) => x.name.toLowerCase() === q || (x.run || "").toLowerCase() === q);
  if (p && p.id !== rv.player) rvPick({ player: p.id, size: p.sizes.includes(rv.size) ? rv.size : p.sizes[p.sizes.length - 1] });
  else rerender();
});
document.addEventListener("focusin", (e) => { if (e.target.id === "rv-who") e.target.select(); });
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && document.body.classList.contains("rv-fs")) { toggleFullscreen(false); return; }
  if (route().view !== "replays" || ["INPUT", "SELECT"].includes(e.target.tagName) || e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.key === " ") { e.preventDefault(); rvToggle(); }
  else if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); showSeek(rv.page, rv.page.i + (e.key === "ArrowLeft" ? -3 : 3) * RV_FPS); }
  else if (e.key.toLowerCase() === "n") rvStep(1);
  else if (e.key.toLowerCase() === "l") onSeg.rvnames(!rv.names);                            // the Game's own keys
  else if (e.key.toLowerCase() === "c") onSeg.rvcalls(!rv.calls);
});
// full screen (like a video player): only the match and its controls; the browser goes full screen too when it can. The button or Esc leaves it.
function toggleFullscreen(on) {
  on = on ?? !document.body.classList.contains("rv-fs");
  document.body.classList.toggle("rv-fs", on);
  try {
    if (on && !document.fullscreenElement && document.documentElement.requestFullscreen) document.documentElement.requestFullscreen().catch(() => {});
    if (!on && document.fullscreenElement) document.exitFullscreen().catch(() => {});
  } catch (e) {}
  const b = $("[data-fs]"); if (b) { b.innerHTML = FS_ICON[on ? 1 : 0]; b.title = on ? "Exit full screen" : "Full screen"; }
}
document.addEventListener("fullscreenchange", () => { if (!document.fullscreenElement && document.body.classList.contains("rv-fs")) toggleFullscreen(false); });
