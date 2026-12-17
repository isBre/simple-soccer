// The Lab (web/lab/core.js has the overview): the Replays page and the match card on Now. Both show rated matches of this machine,
// played again from their seed on the server (lab/replays.py: a match that does not end with the stored score is refused) and sent
// whole in the Game's stream format; the Game's renderer draws them (Game.viewer = web/game/render.js), timed by this page's clock,
// so they can be paused, searched and sped up. A "show" is one such player: rv.page (the Replays page) and rv.card (Now).
// The Players tab and the pitch show every player's grade at the moment on screen (d.grades: the server sends it action by action).
// The page's state is in its address: #/replays?player=<id>&size=N&kind=squad|pickup&id=<match>.
"use strict";

const FS_ICON = [   // enter / leave full screen
  '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>',
  '<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5"/></svg>'];
const CARD_ZOOM = 2.2;               // the Now card is small: its camera follows the ball closer than the Game's
const RV_FPS = 30, RV_HOLD_S = 2.5;  // frames a second of a replay; how long the last one stays before the next match
const RV_KINDS = [["squad", "Squad"], ["pickup", "Pickup"]];
const RV_BACK_S = 2;                 // a click on a graded action starts this long before it
const RV_INK = { hi: "#46c98d", lo: "#f0705f", "": "#ffffff" };   // a grade on the pitch: always on a dark label, in both themes
// a choice kept in this browser, on until it is switched off
function rvPref(key, v) {
  try { if (v === undefined) return localStorage.getItem(key) !== "0"; localStorage.setItem(key, v ? "1" : "0"); } catch (e) {}
  return v ?? true;
}
const rv = { player: "", size: 5, kind: "squad", result: "all", at: 0, id: 0, list: null, listKey: "", msg: "", who: null, synced: null, raf: 0, speed: 1, sel: -1, facts: {}, tab: rvPref("replayPlayers") ? "players" : "matches",
  follow: rvPref("replayFollow"), names: rvPref("replayNames"), calls: rvPref("replayCalls"), grades: rvPref("replayGrades") };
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
    S.M.overlay = (ctx, m, a, b, L) => rvOverlay(S, ctx, m, a, b, L);
    Object.assign(S, { d, i: 0, playing: true });
    if (!S.card) {
      rv.sel = d.mine[0];                        // every match starts with the followed player's details open
      const ids = [...new Set(d.meta.players.map((p) => p.player))], of = ids.join(",") + "|" + d.size;
      d.who = rv.facts.of === of ? rv.facts.players : {};
      rvJSON(`/api/replays/who?size=${d.size}&ids=${ids.map(encodeURIComponent).join(",")}`)            // the match does not wait for the ratings
        .then((w) => { rv.facts = { of, players: w.players }; d.who = w.players; if (S.d === d) rerender(); }).catch(() => {});
    }
    onLoad?.(d);
  }).catch((e) => { if (S.want === key) { S.err = e.message; S.M.waitText = "This match cannot be shown"; onLoad?.(null); } });
}
// on top of the players: a yellow ring round the followed player of a pickup; on the page also a white one round the player whose
// details are open, and every player's grade so far above it. It keeps where everyone is drawn, for the clicks on the pitch (rvHit).
function rvOverlay(S, ctx, m, a, b, L) {
  const d = S.d, followed = d.kind === "pickup" && d.size > 1 ? d.mine : [];
  ctx.save();
  const at = m.players.map((p, k) => [L(a.p[2 * k], b.p[2 * k]), L(a.p[2 * k + 1], b.p[2 * k + 1])]);
  m.players.forEach((p, k) => {
    const mine = followed.includes(p.uid);
    if (!mine && (S.card || p.uid !== rv.sel)) return;
    ctx.beginPath(); ctx.arc(...at[k], p.r + 7, 0, 2 * Math.PI);
    ctx.lineWidth = mine ? 4 : 2.5; ctx.strokeStyle = mine ? "#ffd60a" : "#ffffff"; ctx.stroke();
  });
  if (!S.card) {
    S.hit = { T: ctx.getTransform(), at };
    if (rv.grades) {
      ctx.font = "700 13px system-ui, sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
      m.players.forEach((p, k) => {
        const g = rvGrade(d, k, S.i), x = at[k][0], y = at[k][1] - p.r - 19;
        ctx.fillStyle = "rgba(11,14,19,0.82)"; ctx.beginPath(); ctx.roundRect(x - 16, y - 9, 32, 18, 5); ctx.fill();
        ctx.fillStyle = RV_INK[rvTone(d, g)]; ctx.fillText(f(g, 1), x, y + 0.5);
      });
    }
  }
  ctx.restore();
}
function rvHit(S, e) {                           // the player at a click on the pitch, or -1
  if (!S.d || !S.hit) return -1;
  const cv = S.M.cv, box = cv.getBoundingClientRect(), q = S.hit.T.inverse().transformPoint(new DOMPoint((e.clientX - box.left) * cv.width / box.width, (e.clientY - box.top) * cv.height / box.height));
  let best = -1, dist = 34;                      // a bit more than a player's disc
  S.hit.at.forEach(([x, y], k) => { const r = Math.hypot(x - q.x, y - q.y); if (r < dist) { dist = r; best = k; } });
  return best < 0 ? -1 : S.d.meta.players[best].uid;
}
// the grade of a seat at a position of the match: how many of its graded actions have happened, and the grade after them
const rvDone = (d, k, i) => d.grades.steps[k].findLastIndex((s) => s.i <= i + 0.001) + 1;
const rvGrade = (d, k, i) => { const n = rvDone(d, k, i); return n ? d.grades.steps[k][n - 1].g : d.grades.base; };
const rvTone = (d, g) => (g >= d.grades.good ? "hi" : g < d.grades.poor ? "lo" : "");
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
onSeg.rvgrades = (on) => { rv.grades = rvPref("replayGrades", on); rerender(); };
onSeg.rvtab = (v) => { rv.tab = v; rvPref("replayPlayers", v === "players"); rerender(); };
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
          <div class="rv-seek"><input type="range" id="rv-seek" min="0" max="${Math.max(1, n - 1)}" value="0" ${d ? "" : "disabled"} aria-label="Position in the match"><div class="rv-marks">${marks}</div></div>
          <span id="rv-clock" class="mono small"></span></div>
          <div class="rv-line">${seg("rvspeed", [[0.5, "½×"], [1, "1×"], [2, "2×"], [4, "4×"]], rv.speed)}
          ${seg("rvcam", [["1", "Follow ball"], ["0", "Whole pitch"]], rv.follow ? "1" : "0")}
          ${rvSwitch("rvnames", "Names", rv.names, "The players' names under them (L)")}${rvSwitch("rvcalls", silent ? "Calls (none)" : "Calls", rv.calls, silent ? "Nobody calls in this match: its players are nets that never learned to" : "What the players call to each other: on the ball (dotted line), free (disc), running (wedge), cover (crescent) (C)")}${rvSwitch("rvgrades", "Grades", rv.grades, "Every player's grade in this match so far, above it (G)")}
          <button class="rv-btn" data-fs title="Full screen" aria-label="Full screen">${FS_ICON[document.body.classList.contains("rv-fs") ? 1 : 0]}</button></div></div></div>
      <aside class="card rv-side">${rvSide(d)}</aside></div>`;
}
const rvSwitch = (key, label, on, tip) => `<label class="rv-switch" title="${esc(tip)}"><input type="checkbox" role="switch" aria-label="${label}" data-sel="${key}" ${on ? "checked" : ""}><i></i>${label}</label>`;
function rvSide(d) {
  const me = (rv.who?.players || []).find((p) => p.id === rv.player), sizes = rv.list?.player.sizes || me?.sizes || [rv.size];
  const pick = `<input id="rv-who" class="search" list="rv-wholist" value="${esc(me ? whoLabel(me) : rv.player)}" placeholder="Player or run…" aria-label="Player or run"><datalist id="rv-wholist">${(rv.who?.players || []).map((p) => `<option value="${esc(whoLabel(p))}">`).join("")}</datalist>`;
  return `<div class="rv-pick">${pick}<div class="rv-segs">${seg("rvsize", sizes.map((s) => [s, s + "v" + s]), rv.size)}${seg("rvkind", RV_KINDS, rv.kind)}</div></div>
    <div class="rv-tabs">${seg("rvtab", [["players", "Players"], ["matches", "Matches", rv.list?.counts.all]], rv.tab)}</div>
    ${rv.tab === "players" ? rvPlayers(d) : rvMatches(d, me)}`;
}
// the Matches tab: the match on screen and the player's matches
function rvMatches(d, me) {
  const l = rv.list, c = l?.counts;
  const links = me ? `<div class="rv-links small">${me.run ? runLink(me.run) : ""}<a href="${playerHref(me.id, rv.size)}">player page ›</a></div>` : "";
  const about = rv.kind === "squad" ? "Copies of it against another player's copies: its squad Elo." : "Mixed sides near its level: its single Elo. Yellow ring: the player.";
  const now = rv.page.err ? `<p class="neg small">${esc(rv.page.err)}</p>`
    : d ? `<div class="rv-now">${rvScore(d, d.score)}
        <div class="muted small">${d.size}v${d.size} · ${esc(d.t.replace("T", " ").slice(0, 16))} · it attacks ${d.me === 0 ? "right →" : "← left"}</div></div>` : '<p class="muted small">Playing the match again…</p>';
  const row = (r) => `<button class="rv-row${r.id === rv.id ? " on" : ""}" data-rvid="${r.id}" title="${esc((r.mates.length && rv.kind === "pickup" ? `with ${r.mates.join(", ")}\n` : "") + "against " + r.opp.join(", "))}"><b class="${r.res === "w" ? "pos" : r.res === "l" ? "neg" : "muted"}">${r.gf}–${r.ga}</b><span class="nm">${esc(r.opp.join(", "))}</span><time>${esc(r.t.slice(5, 16).replace("T", " "))}</time></button>`;
  const from = l ? l.page * l.per_page : 0;
  const rows = rv.msg ? `<p class="neg small">${esc(rv.msg)}</p>` : !l ? '<p class="muted small">Loading the matches…</p>'
    : l.rows.length ? l.rows.map(row).join("") : `<p class="muted small">${c.all ? "None with this result." : `No ${rv.kind} match at ${rv.size}v${rv.size} that can be played again yet.`}</p>`;
  const pages = l && l.total > l.per_page ? `<div class="pager"><span>${from + 1}–${from + l.rows.length} of ${l.total}</span><span class="pg"><button data-rvpage="${l.page - 1}" ${l.page ? "" : "disabled"} aria-label="newer matches">‹</button><button data-rvpage="${l.page + 1}" ${from + l.per_page < l.total ? "" : "disabled"} aria-label="older matches">›</button></span></div>` : "";
  return `${links}<p class="muted small rv-about">${about}</p>
    ${rv.id ? now : ""}
    ${seg("rvres", [["all", "All", c?.all], ["w", "Won", c?.w], ["d", "Drawn", c?.d], ["l", "Lost", c?.l]], rv.result)}
    <div class="rv-list">${rows}</div>${pages}`;
}
const rvScore = (d, sc) => `<div class="lc-score"><span class="nm rv-blue">${esc(d.meta.teams[d.me].name)}</span><b>${sc[0]} – ${sc[1]}</b><span class="nm r rv-red">${esc(d.meta.teams[1 - d.me].name)}</span></div>`;
// the Players tab: both line-ups with every player's grade so far, and the open player's details; rvLive fills in what moves
function rvPlayers(d) {
  if (rv.page.err) return `<p class="neg small">${esc(rv.page.err)}</p>`;
  if (!d) return `<p class="muted small">${rv.msg ? esc(rv.msg) : rv.list && !rv.list.counts.all ? `No ${rv.kind} match at ${rv.size}v${rv.size} that can be played again yet.` : "Playing the match again…"}</p>`;
  const squad = d.kind === "squad";
  const side = (t) => {
    const seats = d.meta.players.filter((p) => p.team === t), w = d.who[seats[0].player] || {};       // of a squad: the one player it is made of
    const name = squad ? `<span class="nm">${esc(seats[0].name)}</span>${d.size > 1 ? roleTag(w.position) : ""}` : `<span class="nm">${esc(d.meta.teams[t].name)}</span>`;
    return `<div class="rv-team ${t === d.me ? "rv-blue" : "rv-red"}"><b class="rv-sc" data-rvsc="${t}"></b>${name}<small title="today's single Elo, and the grade in this match up to the moment on screen">${squad ? "Elo " + f(w.elo, 0) : "Elo"} · grade</small></div>${seats.map((p) => {
      const x = d.who[p.player] || {};
      return `<button class="rv-pl" data-rvp="${p.uid}"><span class="muted">${p.number}</span><span class="nm">${squad ? "No. " + p.number : esc(p.name)}${!squad && x.position ? ` <small>${esc(x.position.label)}</small>` : ""}</span><span class="r muted">${squad ? "" : f(x.elo, 0)}</span><b class="rv-g" data-rvg="${p.uid}"></b></button>`;
    }).join("")}`;
  };
  return `<div class="rv-teams">${side(d.me)}${side(1 - d.me)}</div><div id="rv-one" class="rv-one"></div>`;
}
// the open player: who it is, its grade through the match, the points per part and its graded actions so far, the newest first
function rvOne(d, k) {
  const p = d.meta.players[k], x = d.who[p.player] || {}, G = d.grades, n = rvDone(d, k, rv.page.i), steps = G.steps[k].slice(0, n), last = steps[n - 1];
  const what = x.run ? runLink(x.run) : `<span class="muted">${x.kind === "rules" ? "rule-based" + (x.algorithm ? ", " + esc(x.algorithm) : "") : p.kind === "rules" ? "rule-based" : "net"}</span>`;
  const fact = (label, v, tip) => `<span title="${esc(tip)}"><small>${label}</small>${v}</span>`;
  const when = (s) => { const fr = d.frames[s.i]; return fr.st === 2 ? "end" : fr.ot ? "OT" : clockText(fr.tl); };
  const tiny = (v) => (Math.abs(v) < 0.005 ? "0.00" : (v > 0 ? "+" : "−") + f(Math.abs(v), 2));
  const parts = last ? G.parts.map((l, j) => [l, last.p[j]]).filter(([, v]) => Math.abs(v) >= 0.005) : [];
  return `<div class="rv-onehead"><a class="nm" href="${playerHref(p.player, d.size)}" title="Its player page">${esc(p.name)}${d.kind === "squad" && d.size > 1 ? " · No. " + p.number : ""}</a>${d.size > 1 && x.position ? roleTag(x.position) : ""}<span class="rv-what small">${what}</span></div>
    <div class="rv-facts">${fact("Single Elo", eloText(x.elo, x.elo == null ? null : (x.hi - x.lo) / 2), "today's rating from pickups, with its 95% interval")}${fact("Squad", eloText(x.squad_elo), "today's rating of a team of its copies: another scale")}${fact("Usual grade", `<b>${f(x.grade, 2)}</b>`, `its average grade over its rated pickups${x.grade == null ? "" : ", ± " + f((x.grade_hi - x.grade_lo) / 2, 2)}`)}</div>
    ${rvLine(d, k)}
    <div class="chips">${parts.map(([l, v]) => `<span class="chip">${esc(l)} <b class="${tone(v)}">${tiny(v)}</b></span>`).join("") || `<span class="muted small">Nothing graded yet: everyone starts a match at ${f(G.base, 2)}.</span>`}</div>
    <div class="rv-acts">${steps.map((s) => `<button class="rv-act" data-rvat="${s.i}" title="Watch it"><time>${when(s)}</time><span class="nm">${esc(G.actions[s.w] || s.w)}</span><b class="${tone(s.d)}">${tiny(s.d)}</b><span class="r muted">${f(s.g, 2)}</span></button>`).reverse().join("")}</div>`;
}
// its grade through the match as steps, drawn up to the moment on screen (rvLive moves the clip)
function rvLine(d, k) {
  const G = d.grades, W = 320, H = 36, n = d.frames.length - 1, all = G.steps[k].map((s) => s.g), lo = Math.min(5.5, ...all) - 0.1, hi = Math.max(6.5, ...all) + 0.1;
  const y = (g) => (H - ((g - lo) / (hi - lo)) * H).toFixed(1);
  const path = `M0 ${y(G.base)}` + G.steps[k].map((s) => `H${((s.i / n) * W).toFixed(1)}V${y(s.g)}`).join("") + `H${W}`;
  return `<svg class="rv-line-g" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Its grade through the match, from ${f(G.base, 1)}"><clipPath id="rv-clip"><rect x="0" y="-2" width="0" height="${H + 4}"/></clipPath>
    <path class="base" d="M0 ${y(G.base)}H${W}"/><path class="g" clip-path="url(#rv-clip)" d="${path}"/></svg>`;
}
// the numbers of the Players tab at the moment on screen: only what changed is written
function rvLive(S) {
  const d = S.d, one = $("#rv-one"); if (!one) return;
  const set = (el, t) => { if (el.textContent !== t) el.textContent = t; };
  const fr = d.frames[Math.floor(S.i)];
  for (const el of document.querySelectorAll("[data-rvsc]")) set(el, String(fr.sc[el.dataset.rvsc]));
  for (const el of document.querySelectorAll("[data-rvg]")) {
    const g = rvGrade(d, d.meta.byUid[el.dataset.rvg].i, S.i), cls = "rv-g " + rvTone(d, g);
    set(el, f(g, 2)); if (el.className !== cls) el.className = cls;
    el.parentElement.classList.toggle("on", +el.dataset.rvg === rv.sel);
  }
  const k = d.meta.byUid[rv.sel]?.i; if (k == null) return;
  const key = `${k}|${rvDone(d, k, S.i)}`;
  if (one.rvKey !== key) { if (one.rvKey?.split("|")[0] !== String(k)) one.scrollTop = 0; one.rvKey = key; one.innerHTML = rvOne(d, k); }
  $("#rv-clip rect")?.setAttribute("width", ((S.i / (d.frames.length - 1)) * 320).toFixed(1));
}
// what moves with the match: the seek bar, the clock, the play button
function rvControls() {
  const S = rv.page, bar = $("#rv-seek"), btn = $("#rv-play"), clock = $("#rv-clock");
  if (btn) { const t = S.playing && S.d ? "❚❚" : "►"; if (btn.textContent !== t) btn.textContent = t; }
  if (!S.d) { if (clock) clock.textContent = ""; return; }
  if (bar && !bar.matches(":active")) bar.value = Math.floor(S.i);
  const fr = S.d.frames[Math.floor(S.i)], t = fr.st === 2 ? "full time" : fr.ot ? "overtime" : clockText(fr.tl);
  if (clock && clock.textContent !== t) clock.textContent = t;
  rvLive(S);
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
  const t = e.target, row = t.closest("[data-rvid]"), pg = t.closest("[data-rvpage]"), b = t.closest("[data-rv]"), pl = t.closest("[data-rvp]"), act = t.closest("[data-rvat]");
  if (row) { rvPlay(+row.dataset.rvid); rerender(); }
  else if (pg) { rv.at = +pg.dataset.rvpage; rerender(); }
  else if (pl) rv.sel = +pl.dataset.rvp;
  else if (act) showSeek(rv.page, +act.dataset.rvat - RV_BACK_S * RV_FPS);
  else if (t.id === "rv-cv") { const uid = rvHit(rv.page, e); if (uid >= 0) { rv.sel = uid; if (rv.tab !== "players") onSeg.rvtab("players"); } }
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
  else if (e.key.toLowerCase() === "g") onSeg.rvgrades(!rv.grades);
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
