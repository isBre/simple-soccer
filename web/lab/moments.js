// The Lab (web/lab/core.js has the overview): the Moments page. You watch a whole match and tag what the players meant to do; the match
// metrics (soccer/metrics) are tuned to agree with you (docs/match_metrics.md "Your labels", lab/moments.py, tools/metrics_tune.py).
//   #/moments               the matches, the one to do next, how well the metrics agree with the finished ones
//   #/moments?match=<file>  one match: the Replays page's player (showStep, web/lab/replays.js) with a timeline of every touch and
//                           the tags. What the metrics say is not on the page, nor sent, before you finish the match.
// A touch = one player on the ball with nobody else in between (key "tick-player"). Every change is saved at once.
"use strict";

const mo = { list: null, listT: 0, file: "", d: null, rec: null, doc: null, sending: null, sel: -1, seen: 0, from: -1, msg: "", dirty: false, timer: 0, ans: null,
  finished: false, tab: "tags", raf: 0, note: false, sideKey: "", S: null, drag: null, follow: rvPref("momentsFollow") };
const MO_SPEEDS = [[0.25, "¼×"], [0.5, "½×"], [1, "1×"], [2, "2×"]];
const MO_TEAM = ["#5b9cf5", "#eb6b6b"];
const MO_JUMP = 45;                   // frames: moving on by more than this skips something, so it does not count as checked
const MO_PILE = { gap: 8, n: 5 };     // a pile-up: this many touches, each starting within `gap` frames of the one before; the arrows hop over it
const MO_ZOOM = 6;                    // seconds shown on each side of the position in the close-up strip
// key, slot, value, label, the rule (on hover; docs/match_metrics.md has them all)
const MO_TAGS = [
  ["q", "got", "won", "Won it", "He took it from an opponent who had it, or cut out a pass"],
  ["w", "got", "loose", "Loose ball", "He got a ball nobody had"],
  ["e", "got", "save", "Save", "He stopped a ball that was going in"],
  ["r", "got", "block", "Block", "He stopped a shot that was not going in"],
  ["1", "did", "pass", "Pass", "He tried to find a teammate, even if it was cut out"],
  ["2", "did", "shot", "Shot", "He tried to score, even if it was blocked or went wide"],
  ["3", "did", "clear", "Clearance", "In his own third, he just wanted it away from his goal"],
  ["4", "did", "forward", "Ball forward", "Far from goal, he put it ahead into space with no one to pass to. Chasing it himself: no tag. A teammate running onto it: a pass"],
  ["5", "did", "lost", "Lost it", "He had the ball and an opponent took it"],
];
const MO_SUBS = { pass: [["ok", "arrived"], ["fail", "failed"]], shot: [["on", "on target"], ["wide", "wide"]], forward: [["ok", "worked"], ["fail", "cut out"]] };
const MO_WHY = [["", "Why? (optional)"], ["metric", "The metrics are wrong"], ["both", "Could be either"], ["me", "I was not sure"]];
const moS = () => (mo.S = mo.S || Object.assign(newShow(false), { speed: 1 }));

// ---------- data ----------
function loadMoments(force) {
  if (pending._mo || (!force && mo.list && Date.now() - mo.listT < 6 * POLL_MS)) return;
  pending._mo = true;
  getJSON("/api/moments").then((d) => { mo.list = d; }).catch(() => { mo.list = mo.list || { error: true }; })
    .finally(() => { mo.listT = Date.now(); delete pending._mo; render(); });
}
function openMatch(file) {
  const S = moS();
  Object.assign(mo, { file, d: null, rec: null, doc: null, sel: -1, seen: 0, from: -1, msg: "", dirty: false, ans: null, finished: false, tab: "tags", note: false, sideKey: "" });
  Object.assign(S, { d: null, i: 0, hold: 0, goalAt: -1, playing: false });
  Object.assign(S.M, { meta: null, frames: [], cam: null, parts: [], goal: null, waitText: "Loading the match…" });
  Promise.resolve(mo.sending).then(() => rvJSON("/api/moments/match?file=" + encodeURIComponent(file))).then((d) => {     // after the last save
    if (mo.file !== file) return;
    for (const g of d.goals) Object.assign(g, { scorer: "", own: false });
    Game.viewer.prepareMeta(S.M, d.meta);
    S.M.overlay = moOverlay;
    let n = 1;                                             // pile-ups: the touches the arrows hop over, by their first one
    d.touches.forEach((t, x) => { n = x && t.i - d.touches[x - 1].i <= MO_PILE.gap ? n + 1 : 1; if (n >= MO_PILE.n) for (let y = x - n + 1; y <= x; y++) d.touches[y].pile = x - n + 1; });
    const rec = d.saved || {};
    Object.assign(mo, { d, finished: d.finished, ans: d.answer, tab: d.finished ? "diff" : "tags",
      rec: { tags: rec.tags || {}, scrambles: rec.scrambles || [], goals: rec.goals || {}, notes: rec.notes || [], why: rec.why || {} } });
    mo.seen = d.saved ? moFrame(rec.seen || 0) : 0;
    mo.doc = { file, rev: d.rev, rec: mo.rec, seen: rec.seen || 0, finished: d.finished, busy: false, again: false, conflict: false };
    S.d = d;
    moSeek(d.finished || mo.seen >= d.frames.length - 1 ? 0 : mo.seen);
    rerender();
  }).catch((e) => { if (mo.file === file) { S.M.waitText = "This match cannot be shown"; mo.msg = e.message; rerender(); } });
}
// the frame a tick is drawn at (the last one at or before it)
function moFrame(tick) { let a = 0, b = mo.d.tick.length - 1; while (a < b) { const c = (a + b + 1) >> 1; if (mo.d.tick[c] <= tick) a = c; else b = c - 1; } return a; }
const moTick = (i) => mo.d.tick[Math.max(0, Math.min(mo.d.tick.length - 1, Math.round(i)))];
function moChanged(now) { mo.dirty = true; mo.sideKey = ""; clearTimeout(mo.timer); mo.timer = setTimeout(moSave, now ? 0 : 400); }
// one save at a time and in order, again after a failure; `doc` is the open match's own, so leaving the page does not stop its last save
function moSave(finish) {
  const doc = mo.doc; if (!doc || doc.conflict) return;
  const seen = moTick(mo.seen);
  if (!finish && !mo.dirty && seen <= doc.seen) return;
  clearTimeout(mo.timer); mo.dirty = false;
  doc.seen = Math.max(seen, doc.seen); doc.finished = doc.finished || !!finish; doc.again = true;
  if (!doc.busy) mo.sending = moSend(doc);
}
async function moSend(doc) {
  const open = () => mo.doc === doc;
  doc.busy = true;
  while (doc.again && !doc.conflict) {
    doc.again = false;
    const body = JSON.stringify({ file: doc.file, rev: doc.rev, finished: doc.finished, record: { ...doc.rec, seen: doc.seen } });
    try {
      const r = await fetch("/api/moments/match", { method: "POST", headers: { "Content-Type": "application/json" }, body, keepalive: body.length < 60000 });
      if (r.status === 409) { doc.conflict = true; if (open()) mo.msg = "This match was changed in another tab."; break; }
      if (!r.ok) throw new Error();
      const d = await r.json();
      doc.rev = d.rev; mo.listT = 0;
      if (open()) { Object.assign(mo, { msg: "", ans: d.answer }); if (d.finished && !mo.finished) { mo.finished = true; mo.tab = "diff"; } }
    } catch (e) {
      doc.again = true;
      if (open()) mo.msg = "Not saved yet: trying again…";
      mo.sideKey = "";
      await new Promise((ok) => setTimeout(ok, 3000));
    }
  }
  doc.busy = false; mo.sideKey = "";
}

// ---------- moving through the match ----------
// the touch on screen: the last one that has begun
function moTouchAt(i) { const T = mo.d.touches; let a = -1, b = T.length - 1; while (a < b) { const c = (a + b + 1) >> 1; if (T[c].i <= i + 0.5) a = c; else b = c - 1; } return a; }
// step: one touch on from here: what lies between was looked at, whatever its length
function moSeek(i, sel, step) {
  const S = moS(), was = S.i;
  showSeek(S, i); S.playing = false;
  if (step && was >= mo.seen - 2 && S.i > mo.seen) { mo.seen = S.i; mo.dirty = true; clearTimeout(mo.timer); mo.timer = setTimeout(moSave, 1500); }
  mo.sel = sel ?? moTouchAt(S.i);
}
function moStep(by, every) {
  const T = mo.d.touches;
  let x = mo.sel + by;
  if (!every && mo.sel >= 0 && T[mo.sel].pile != null) while (T[x] && T[x].pile === T[mo.sel].pile) x += by;
  if (!every && by < 0 && T[x]?.pile != null) x = T[x].pile;                      // back into a pile-up: to its start
  if (T[x]) moSeek(T[x].i, x, true);
  else if (by > 0) moSeek(mo.d.frames.length - 1, undefined, true);
}
function moPlay() {
  const S = moS(); if (!mo.d) return;
  if (!S.playing && S.i >= mo.d.frames.length - 1) showSeek(S, 0);
  S.playing = !S.playing;
  if (!S.playing) moSave();
}

// ---------- tagging ----------
const moKey = () => mo.d?.touches[mo.sel]?.key;
const moTag = (key = moKey()) => mo.rec?.tags[key] || {};
function moSet(change) {
  const key = moKey(); if (!key) return;
  const t = { ...moTag(key), ...change };
  for (const k of Object.keys(t)) if (!t[k]) delete t[k];
  if (!t.did) delete t.sub;
  if (!t.past) delete t.wall;
  if (Object.keys(t).length) mo.rec.tags[key] = t; else delete mo.rec.tags[key];
  moS().playing = false;                                    // it stays on the touch that was tagged
  moChanged();
}
// what happened next fills the switch in (who touched it, not what the metrics think); X turns it round
function moGuess(did) {
  const T = mo.d.touches, t = T[mo.sel], next = T.slice(mo.sel + 1, mo.sel + 40).find((x) => x.k !== t.k);
  if (did === "pass") return next && next.team === t.team ? "ok" : "fail";
  if (did === "forward") return next && next.team !== t.team && next.i - t.j < 15 ? "fail" : "ok";
  return did === "shot" ? "on" : "";
}
function moPress(slot, v) {
  const t = moTag();
  if (slot === "did") moSet(t.did === v ? { did: "", sub: "" } : { did: v, sub: moGuess(v), unsure: false });
  else if (slot === "got") moSet({ got: t.got === v ? "" : v, unsure: false });
  else if (slot === "past") moSet({ past: t.past === v ? "" : v, unsure: false });
  else if (slot === "wall") moSet(t.wall ? { wall: false } : { wall: true, past: t.past || "ok", unsure: false });
  else if (slot === "sub") moSet({ sub: v });
  else if (slot === "unsure") moSet(t.unsure ? { unsure: false } : { got: "", past: "", did: "", unsure: true });
}
function moFlip() {
  const t = moTag(), o = MO_SUBS[t.did];
  if (o) moSet({ sub: o[0][0] === t.sub ? o[1][0] : o[0][0] });
  else if (t.past) moSet({ past: t.past === "ok" ? "fail" : "ok" });
}
// the tags of this touch belong to the one before / after it (a key pressed a moment late)
function moMove(by) {
  const T = mo.d.touches, a = T[mo.sel], b = T[mo.sel + by];
  if (!a || !b || !mo.rec.tags[a.key] || mo.rec.tags[b.key]) return;
  mo.rec.tags[b.key] = mo.rec.tags[a.key]; delete mo.rec.tags[a.key];
  moSeek(b.i, mo.sel + by); moChanged();
}
function moScramble() {
  const i = moS().i;
  if (mo.from < 0) mo.from = i;
  else { moAddScramble(mo.from, i); mo.from = -1; }
  mo.sideKey = "";
}
function moAddScramble(a, b) {
  let [t0, t1] = [moTick(Math.min(a, b)), moTick(Math.max(a, b))];
  if (t1 - t0 < 10) return;
  for (const t of mo.d.touches) if (t.i >= Math.floor(Math.min(a, b)) && t.i <= Math.max(a, b)) t0 = Math.min(t0, +t.key.split("-")[0]);      // with the touch it starts on
  const rest = [];
  for (const s of mo.rec.scrambles) if (s[1] < t0 || s[0] > t1) rest.push(s); else { t0 = Math.min(t0, s[0]); t1 = Math.max(t1, s[1]); }
  mo.rec.scrambles = [...rest, [t0, t1]].sort((x, y) => x[0] - y[0]);
  moChanged();
}
function moAssist(g, k) { mo.rec.goals[g] = { assist: k }; moChanged(); }
// the goal on screen (from 3 s before it to the kickoff after it): a click on a player of that side names him
const moGoalNow = () => { const i = moS().i; return mo.d.goals.findIndex((g) => i >= g.i - 90 && i <= g.i + 60); };
function moNote() { moS().playing = false; mo.note = true; mo.tab = "tags"; mo.sideKey = ""; moSide(); $("#lm-note")?.focus(); }
function moAddNote(text) { mo.note = false; mo.sideKey = ""; if (text.trim()) { mo.rec.notes.push({ tick: moTick(moS().i), text: text.trim() }); moChanged(); } }

// ---------- words ----------
const moTime = (i) => clockText(mo.d.frames[Math.max(0, Math.min(mo.d.frames.length - 1, Math.floor(i)))].tl | 0);
const moWho = (k) => { const p = mo.d.meta.players[k]; return `${p.team ? "Red" : "Blue"} ${p.number}${k === mo.d.you ? " (you)" : ""}`; };
function moWords(t, short) {
  if (t.unsure) return short ? "?" : "Can't tell";
  const out = [], name = (slot, v) => MO_TAGS.find((x) => x[1] === slot && x[2] === v)[3];
  if (t.got) out.push(name("got", t.got));
  if (t.past) out.push((t.wall ? "Wall take-on" : "Take-on") + (t.past === "ok" ? " ✓" : " ✗"));
  if (t.did) { const s = (MO_SUBS[t.did] || []).find((x) => x[0] === t.sub); out.push(name("did", t.did) + (s ? (short ? (["ok", "on"].includes(t.sub) ? " ✓" : " ✗") : ", " + s[1]) : "")); }
  return out.join(short ? " + " : " · ");
}

// ---------- the matches ----------
function viewMoments(r) {
  const file = r.params.get("match") || "";
  if (file) { if (mo.file !== file) openMatch(file); return viewMatch(); }
  if (mo.file) { moSave(); mo.file = ""; mo.d = mo.doc = null; moS().d = null; }
  loadMoments();
  const d = mo.list;
  const head = `<div class="head"><div><h1>Moments</h1><p>Watch a whole match and tag what the players meant to do. The match metrics are tuned to agree with you.</p></div></div>`;
  if (!d) return head + '<div class="card"><div class="empty">Looking for matches…</div></div>';
  if (d.error) return head + '<div class="card"><div class="empty">The matches could not be loaded.</div></div>';
  const href = (m) => "#/moments?match=" + encodeURIComponent(m.file);
  const next = d.matches.find((m) => m.file === d.next), score = (m) => (m.score ? `${m.score[0]}–${m.score[1]}` : "");
  const nextCard = next ? `<section class="card s12 lm-next"><div><span class="eyebrow">${next.state === "started" ? "Carry on with" : "Next match"}</span><h2>${esc(next.home)} <b>${score(next)}</b> ${esc(next.away)}</h2>
      <p class="muted small">${next.source === "you" ? "your match" : "bots and nets"} · ${esc(next.t.replace("T", " "))} · ${clockText(next.secs)} of play${next.state === "started" ? ` · ${f(100 * next.part, 0)}% checked, ${next.tags} tags` : ""}</p></div><a class="lm-go" href="${href(next)}">${next.state === "started" ? "Carry on" : "Start"}</a></section>`
    : `<section class="card s12"><div class="empty">No match to tag: play a 5v5 match of a minute or more, or run <span class="mono">python3 tools/metrics_corpus.py --n 300</span></div></section>`;
  const st = (m) => (m.state === "done" ? `<span class="st done">done · ${m.tags} tags</span>` : m.state === "started" ? `<span class="st evaluating">${f(100 * m.part, 0)}% checked</span>` : '<span class="muted">–</span>');
  const pg = pager("moments", d.matches, 15);
  const list = `<section class="card flush s5"><div class="card-h pad"><h2>Matches</h2><span class="muted small">${d.finished} done</span></div><div class="tbl-wrap"><table class="mini"><thead><tr><th>Match</th><th class="r">Play</th><th>Tagged</th></tr></thead><tbody>${pg.rows.map((m) => `<tr><td><a class="clip lm-name" href="${href(m)}" title="${esc(m.home + " – " + m.away)}">${esc(m.home)} ${score(m)} ${esc(m.away)}</a><div class="muted small">${m.source === "you" ? "your match" : "bots and nets"} · ${esc(m.t.replace("T", " "))}</div></td><td class="r">${clockText(m.secs)}</td><td>${st(m)}</td></tr>`).join("")}</tbody></table></div>${pg.html}</section>`;
  const pct = (v, ci, n, of) => (v == null ? '<span class="muted">–</span>' : `<b class="${n < 10 ? "" : v >= 85 ? "pos" : v < 65 ? "neg" : ""}">${f(v, 0)}%</b> <span class="muted small" title="${ci ? `95% interval ${f(ci[0], 0)}–${f(ci[1], 0)}%, over matches` : "an interval from 5 finished matches on"}">${n} ${of}</span>`);
  const mix = (a) => a.map(([k, n]) => `${esc(d.names[k] ?? k)} ${n}`).join(", ");
  const rows = d.kinds.map((k) => {
    const only = k.kind === "loose_kick";                   // the metrics' word only: what you call those kicks is the answer
    return `<tr><td class="nowrap">${esc(k.name)}</td><td class="r">${only ? '<span class="muted">–</span>' : `${k.yours} <span class="muted">/ ${d.target}</span><div class="upd-bar"><i style="width:${Math.min(100, (100 * k.yours) / d.target)}%"></i></div>`}</td>
      <td>${only ? `<span class="muted small">${k.says}×</span>` : pct(k.right_pct, k.right_ci, k.says, "said")}</td><td>${only ? '<span class="muted">–</span>' : pct(k.found_pct, k.found_ci, k.yours, "yours")}</td>
      <td class="muted small lm-mix">${k.really.length ? `you: ${mix(k.really)}` : ""}${k.instead.length ? `${k.really.length ? "<br>" : ""}metrics: ${mix(k.instead)}` : ""}</td><td class="r muted">${k.scramble || ""}</td></tr>`;
  }).join("");
  const table = `<section class="card flush s7"><div class="card-h pad"><h2>Metrics against your tags</h2><span class="muted small">${d.finished} finished match${d.finished === 1 ? "" : "es"}</span></div>
    ${d.finished ? `<div class="tbl-wrap"><table class="mini"><thead><tr><th>Event</th><th class="r" title="your examples, and how many are enough to judge the definition">Yours</th><th title="when the metrics say it, how often you agree">Right when said</th><th title="of the ones you tagged, how many the metrics have">Found</th><th title="where the two disagree: what you call the metrics' events, and what the metrics call yours">Called instead</th><th class="r" title="events the metrics count inside your scrambles; not in the percentages">In scrambles</th></tr></thead><tbody>${rows}</tbody></table></div>` : '<div class="empty">Finish a match to see where the metrics agree with you.</div>'}</section>`;
  return head + `<div class="grid">${nextCard}${list}${table}</div>`;
}

// ---------- one match ----------
function viewMatch() {
  const S = moS();
  return `<div class="rv-wrap fit lm-wrap"><div class="rv-main"><canvas id="lm-cv"></canvas>
      <div class="rv-bar"><canvas id="lm-near" class="lm-strip" aria-label="Close-up of the touches"></canvas><canvas id="lm-line" class="lm-strip" aria-label="The whole match: click to go there, drag along the bottom to mark a scramble"></canvas>
        <div class="rv-line"><button class="rv-btn" data-mo="play" id="lm-play" title="Play / pause (space)" aria-label="Play or pause">►</button>
          <button class="rv-btn" data-mo="prev" title="Touch before (←)" aria-label="Touch before">‹</button><button class="rv-btn" data-mo="next" title="Next touch (→)" aria-label="Next touch">›</button>
          ${seg("mospeed", MO_SPEEDS, S.speed)}${seg("mocam", [["1", "Follow ball"], ["0", "Whole pitch"]], mo.follow ? "1" : "0")}
          <button class="linkbtn small" id="lm-back" data-mo="back" hidden></button><span id="lm-clock" class="mono small"></span>
          <button class="rv-btn" data-fs title="Full screen (the keys still tag)" aria-label="Full screen">${FS_ICON[document.body.classList.contains("rv-fs") ? 1 : 0]}</button></div></div></div>
    <aside class="card rv-side lm-side" id="lm-side"></aside></div>`;
}
onSeg.mospeed = (v) => { moS().speed = +v; rerender(); };
onSeg.mocam = (v) => { mo.follow = rvPref("momentsFollow", v === "1"); moS().M.cam = null; rerender(); };
onSeg.motab = (v) => { mo.tab = v; mo.sideKey = ""; };
// called after every render, as mountReplays
function mountMoments(root) {
  const cv = $("#lm-cv", root), S = moS();
  S.M.cv = cv;
  if (!cv) return;
  Object.assign(S.M, { zoom: mo.follow ? "" : "fit", hideCalls: true });
  mo.sideKey = "";
  if (!mo.raf) { S.last = 0; mo.raf = requestAnimationFrame(moLoop); }
}
function moLoop(ts) {
  mo.raf = 0;
  const S = moS();
  if (!S.M.cv || !S.M.cv.isConnected) { moSave(); return; }
  const was = S.i;
  showStep(S, ts);
  if (S.d && S.i !== was) {
    mo.sel = moTouchAt(S.i);
    if (S.i > mo.seen && was >= mo.seen - MO_JUMP) {        // watched on from where it was checked up to
      mo.seen = S.i;
      if (!S.playing || Math.floor(S.i / 300) !== Math.floor(was / 300)) moSave();       // every 10 s of it, and at the end
    }
  }
  moControls(); moSide();
  mo.raf = requestAnimationFrame(moLoop);
}
function moOverlay(ctx, m, a, b, L) {
  const d = mo.d; if (!d) return;
  const at = m.players.map((p, k) => [L(a.p[2 * k], b.p[2 * k]), L(a.p[2 * k + 1], b.p[2 * k + 1])]), S = moS(), t = d.touches[mo.sel];
  S.hit = { T: ctx.getTransform(), at };
  ctx.save();
  for (let x = mo.sel; x >= 0 && x > mo.sel - 12; x--) {     // the last touches flash: a kick orange, any other white
    const q = d.touches[x], kick = q.kicks.filter((i) => i <= S.i + 0.5).pop(), age = S.i - (kick ?? q.i);
    if (age > 7) continue;
    ctx.globalAlpha = Math.min(1, 1 - age / 8); ctx.lineWidth = 3; ctx.strokeStyle = kick != null ? "#ff8c28" : "#ffffff";
    ctx.beginPath(); ctx.arc(...at[q.k], m.players[q.k].r + 13, 0, 2 * Math.PI); ctx.stroke();
  }
  ctx.globalAlpha = 1;
  if (t) {                                                   // the touch the keys tag, with its tags above it
    const [x, y] = at[t.k], r = m.players[t.k].r, words = moWords(moTag(t.key));
    ctx.lineWidth = 4; ctx.strokeStyle = "#ffd60a"; ctx.beginPath(); ctx.arc(x, y, r + 7, 0, 2 * Math.PI); ctx.stroke();
    if (words) {
      ctx.font = "700 13px system-ui, sans-serif"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
      const w = ctx.measureText(words).width + 14;
      ctx.fillStyle = "rgba(11,14,19,0.86)"; ctx.beginPath(); ctx.roundRect(x - w / 2, y - r - 32, w, 20, 5); ctx.fill();
      ctx.fillStyle = "#ffd60a"; ctx.fillText(words, x, y - r - 21.5);
    }
  }
  ctx.restore();
}

// ---------- the two strips: the next and last seconds close up, and the whole match ----------
// lanes (px): blue touches, red touches, scrambles; a strip knows its frames [a, b] so a click finds its place (moStripAt)
function moStrip(cv, a, b, near) {
  const dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight, d = mo.d, S = moS();
  if (!W) return;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
  cv.span = [a, b];
  const c = cv.getContext("2d"), X = (i) => ((i - a) / (b - a)) * W, lane = (H - 10) / 2, scr = H - 8;
  c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, W, H);
  c.fillStyle = css("--panel-2"); c.fillRect(0, 0, W, H);
  c.fillStyle = css("--grid"); c.fillRect(0, scr, W, 8);
  if (X(mo.seen) < W) { c.fillStyle = css("--line"); c.globalAlpha = 0.75; c.fillRect(Math.max(0, X(mo.seen)), 0, W, scr); c.globalAlpha = 1; }        // not checked yet
  for (const g of d.goals) if (g.i >= a && g.i <= b) { c.fillStyle = css("--warn"); c.fillRect(X(g.i) - 1, 0, 2, scr); }
  const bands = mo.rec.scrambles.map(([x, y]) => [moFrame(x), moFrame(y)]);
  if (mo.from >= 0) bands.push([mo.from, S.i]);
  if (mo.drag?.band) bands.push(mo.drag.band);
  for (const [x, y] of bands) { const l = X(Math.min(x, y)), w = Math.max(2, X(Math.max(x, y)) - l); c.fillStyle = css("--c4"); c.fillRect(l, scr, w, 8); c.globalAlpha = 0.16; c.fillRect(l, 0, w, scr); c.globalAlpha = 1; }
  const diff = mo.finished ? moDiffKeys() : null;
  c.font = "600 11px system-ui, sans-serif"; c.textBaseline = "middle";
  for (let x = 0; x < d.touches.length; x++) {
    const t = d.touches[x]; if (t.j < a - 30 || t.i > b) continue;
    const tag = mo.rec.tags[t.key], y = 2 + t.team * lane, w = Math.max(near ? 4 : 1.5, X(t.j) - X(t.i));
    c.fillStyle = MO_TEAM[t.team]; c.globalAlpha = tag ? 1 : 0.42;
    c.fillRect(X(t.i), tag ? y : y + lane * 0.25, w, tag ? lane - 3 : lane * 0.45); c.globalAlpha = 1;
    if (diff?.has(t.key)) { c.fillStyle = css("--warn"); c.fillRect(X(t.i) - 1, y + lane - 4, Math.max(4, w), 3); }
    if (near && x === mo.sel) { c.strokeStyle = "#ffd60a"; c.lineWidth = 2; c.strokeRect(X(t.i) - 2, y - 1, w + 4, lane - 1); }
    if (near && tag) { c.fillStyle = css("--ink"); c.fillText(moWords(tag, true), X(t.i) + w + 4, y + lane / 2 - 1); }
  }
  c.fillStyle = css("--ink"); c.fillRect(X(S.i) - 1, 0, 2, H);
}
const moStripAt = (cv, e) => { const r = cv.getBoundingClientRect(), [a, b] = cv.span || [0, 1]; return Math.max(0, Math.min(mo.d.frames.length - 1, a + ((e.clientX - r.left) / r.width) * (b - a))); };
function moControls() {
  const S = moS(), btn = $("#lm-play"), clock = $("#lm-clock"), back = $("#lm-back");
  if (btn) { const t = S.playing && S.d ? "❚❚" : "►"; if (btn.textContent !== t) btn.textContent = t; }
  if (!mo.d) return;
  const t = moTime(S.i); if (clock && clock.textContent !== t) clock.textContent = t;
  if (back) { const skip = !mo.finished && S.i > mo.seen + MO_JUMP; if (back.hidden === skip) back.hidden = !skip; const w = `Skipped ahead: back to ${moTime(mo.seen)}`; if (skip && back.textContent !== w) back.textContent = w; }
  const span = MO_ZOOM * RV_FPS;
  moStrip($("#lm-near"), S.i - span, S.i + span, true);
  moStrip($("#lm-line"), 0, mo.d.frames.length - 1, false);
}

// ---------- the side panel ----------
// written again only when something in it changed (it is asked every frame)
function moSide() {
  const el = $("#lm-side"); if (!el) return;
  const d = mo.d, gi = d ? d.goals.filter((g) => g.i <= Math.max(mo.seen, moS().i)).length : 0;
  const key = [mo.file, !!d, mo.sel, mo.tab, gi, mo.from >= 0, mo.note, mo.msg, mo.doc?.busy || mo.dirty, d && mo.seen >= d.frames.length - 2, moTag(), mo.doc?.rev].map((x) => JSON.stringify(x)).join("|");
  if (mo.sideKey === key) return;
  const typing = $("#lm-note"), text = typing?.value, body = $(".lm-body", el), at = body ? [body.dataset.tab, body.scrollTop] : null;
  const open = [...el.querySelectorAll("details[open]")].map((x) => x.dataset.k);
  mo.sideKey = key;
  el.innerHTML = d ? moPanel(d, gi) : `<a href="#/moments">‹ Matches</a><p class="${mo.msg ? "neg" : "muted"} small">${esc(mo.msg || "Loading the match…")}</p>`;
  for (const x of el.querySelectorAll("details")) if (open.includes(x.dataset.k)) x.open = true;
  const now = $(".lm-body", el); if (now && at && at[0] === now.dataset.tab) now.scrollTop = at[1];
  if (mo.note && text != null) { const n = $("#lm-note"); if (n) { n.value = text; n.focus(); } }
}
function moPanel(d, gi) {
  const state = mo.doc.conflict ? '<button class="linkbtn small" data-mo="reload">load it again</button>' : mo.doc.busy || mo.dirty ? "saving…" : mo.doc.rev ? "saved" : "";
  const diff = mo.finished ? moDiffs() : null, n = diff ? diff.mine.length + diff.theirs.length + diff.goals.length : 0;
  return `<div class="lm-top"><a href="#/moments">‹ Matches</a><span class="muted small">${state}</span></div>
    ${mo.msg ? `<p class="neg small">${esc(mo.msg)}</p>` : ""}
    ${mo.finished ? `<div class="rv-tabs">${seg("motab", [["diff", "Differences", n], ["tags", "Tags"]], mo.tab)}</div>` : ""}
    <div class="lm-body" data-tab="${mo.tab}">${mo.finished && mo.tab === "diff" ? moDiffList(diff) : moTagPanel(d, gi)}</div>`;
}
const moBtn = (on, slot, v, label, key, tip, cls = "") => `<button class="lm-tag ${on ? "on" : ""} ${cls}" data-moslot="${slot}" data-mov="${v}" title="${esc(tip)}" aria-pressed="${!!on}"><span>${esc(label)}</span>${key ? `<kbd>${key}</kbd>` : ""}</button>`;
function moTagPanel(d, gi) {
  const x = d.touches[mo.sel], t = moTag(), grp = (slot) => MO_TAGS.filter((q) => q[1] === slot).map(([k, s, v, l, tip]) => moBtn(t[s] === v, s, v, l, k.toUpperCase(), tip)).join("");
  const subs = MO_SUBS[t.did], n = Object.keys(mo.rec.tags).length;
  const touch = x ? `<div class="lm-who"><b style="color:${MO_TEAM[x.team]}">${esc(moWho(x.k))}</b><span class="nm">${esc(d.meta.players[x.k].name)}</span><span class="mono small muted">${moTime(x.i)}</span></div>
    <div class="eyebrow">How he got it</div><div class="lm-tags">${grp("got")}</div>
    <div class="eyebrow">Past an opponent</div><div class="lm-tags">${moBtn(t.past === "ok", "past", "ok", "Beat him", "T", "He tried to get past an opponent and kept the ball")}${moBtn(t.past === "fail", "past", "fail", "Failed", "", "He tried to get past an opponent and did not (T again)")}${moBtn(t.wall, "wall", "1", "Off the wall", "Y", "He played it off the wall and collected it himself", "wide")}</div>
    <div class="eyebrow">What he did</div><div class="lm-tags">${grp("did")}${moBtn(t.unsure, "unsure", "1", "Can't tell", "U", "Leave this touch out")}</div>
    <div class="lm-sub">${subs ? `${subs.map(([v, l]) => moBtn(t.sub === v, "sub", v, l, "", "X switches")).join("")}<kbd>X</kbd>` : '<span class="muted small">Judge what he meant, not how it ended. No tag: nothing worth counting.</span>'}</div>`
    : '<p class="muted small">Press space to watch from the kickoff. Pause when something happens and tag the player with the yellow ring.</p>';
  const goals = d.goals.slice(0, gi).map((g, q) => {
    const a = mo.rec.goals[q]?.assist, pl = d.meta.players.filter((p) => p.team === g.team);
    return `<div class="lm-goal"><button class="linkbtn" data-mogo="${g.i - 90}" title="Watch it">${moTime(g.i)}</button><span style="color:${MO_TEAM[g.team]}">${g.team ? "Red" : "Blue"} goal</span><span class="lm-as"><button class="${a === -1 ? "on" : ""}" data-moas="${q},-1">none</button>${pl.map((p) => `<button class="${a === p.uid ? "on" : ""}" data-moas="${q},${d.meta.players.indexOf(p)}" title="${esc(p.name)}">${p.number}</button>`).join("")}</span></div>`;
  }).join("");
  const notes = mo.rec.notes.map((q, j) => `<div class="lm-goal"><button class="linkbtn" data-mogo="${moFrame(q.tick)}">${moTime(moFrame(q.tick))}</button><span class="nm">${esc(q.text)}</span><button class="linkbtn muted" data-monote="${j}" title="Remove">✕</button></div>`).join("");
  const end = mo.seen >= d.frames.length - 2, open = d.goals.filter((g, q) => mo.rec.goals[q] == null).length;
  return `${touch}
    ${goals ? `<div class="eyebrow">Who gave the assist?</div>${goals}` : ""}
    <div class="lm-acts"><button class="pill ${mo.from >= 0 ? "on" : ""}" data-mo="scramble" title="A stretch that is only a swarm: its touches mean nothing. Press at its start and at its end">${mo.from >= 0 ? "End the scramble" : "Scramble"} <kbd>G</kbd></button><button class="pill" data-mo="note" title="Something the tags have no word for: pressing, a good run…">+ Something else <kbd>N</kbd></button></div>
    ${mo.note ? '<input id="lm-note" class="search" placeholder="What happened? Enter saves it" maxlength="400">' : ""}${notes}
    ${mo.finished ? "" : `<div class="lm-end"><button class="lm-go" data-mo="finish" ${end ? "" : "disabled"} title="${end ? "" : "Watch the match to its end first"}">Finish and compare</button><p class="muted small">${n} tagged, ${d.touches.length - n} left as nothing${end && open ? ` · ${open} goal${open > 1 ? "s" : ""} without an answer` : ""}</p></div>`}
    <details class="lm-keys" data-k="keys"><summary>Keys</summary><p class="small muted">Space play · ← → touch by touch, over a pile-up in one go (Alt: every touch) · , . a moment back, on · Shift ← → gives these tags to the touch before, after · ⌫ clear</p></details>`;
}
// what the two say differently, per touch: where you tagged something, and where only the metrics have an event
function moDiffs() {
  const by = new Map(), x = mo.ans || { rows: [], goals: [] };
  for (const r of x.rows) if (!r.scramble && r.you !== r.metric && !(r.metric === "loose_kick" && !r.you)) (by.get(r.key) || by.set(r.key, []).get(r.key)).push(r);
  const at = new Map(mo.d.touches.map((t, j) => [t.key, j])), all = [...by].filter(([k]) => at.has(k)).map(([key, rows]) => ({ key, j: at.get(key), rows })).sort((a, b) => a.j - b.j);
  return { mine: all.filter((q) => q.rows.some((r) => r.you)), theirs: all.filter((q) => !q.rows.some((r) => r.you)), goals: x.goals.filter((g) => g.you !== g.metric) };
}
function moDiffKeys() { if (mo.diffOf !== mo.ans) { const q = moDiffs(); mo.diffOf = mo.ans; mo.diffKeys = new Set([...q.mine, ...q.theirs].map((z) => z.key)); } return mo.diffKeys; }
function moDiffList(q) {
  const nm = (r, side) => esc(side === "you" ? mo.ans.names[r.you] : r.metric ? mo.ans.names[r.metric] : r.word || "nothing");
  const row = ({ key, j, rows }) => `<div class="lm-diff${j === mo.sel ? " on" : ""}"><button class="linkbtn" data-modiff="${j}" title="Watch it from 3 s before">${moTime(mo.d.touches[j].i)} · ${esc(moWho(mo.d.touches[j].k))}</button>${rows.map((r) => `<div class="small"><span class="muted">you</span> <b>${nm(r, "you")}</b> <span class="muted">· metrics</span> <b>${nm(r)}</b></div>`).join("")}
    ${moWhy(key)}</div>`;
  const kinds = {};
  for (const z of q.theirs) (kinds[z.rows[0].metric] = kinds[z.rows[0].metric] || []).push(z);
  const who = (k) => (k < 0 ? "none" : esc(moWho(k)));
  const same = mo.ans.rows.filter((r) => r.you && r.you === r.metric).length;
  return `<p class="muted small">${same} of your tags agree. Click a difference to watch it; a misclick is corrected under Tags.</p>
    ${q.goals.map((g) => `<div class="lm-diff"><button class="linkbtn" data-mogo="${mo.d.goals[g.goal].i - 90}">${moTime(mo.d.goals[g.goal].i)} · goal</button><div class="small"><span class="muted">your assist</span> <b>${who(g.you)}</b> <span class="muted">· metrics</span> <b>${who(g.metric)}</b></div>${moWhy("goal:" + g.goal)}</div>`).join("")}
    ${q.mine.length ? `<div class="eyebrow">You tagged it</div>${q.mine.map(row).join("")}` : ""}
    ${q.theirs.length ? `<div class="eyebrow">Only the metrics count it</div>${Object.entries(kinds).sort((a, b) => b[1].length - a[1].length).map(([k, z]) => `<details data-k="${k}"><summary>${esc(mo.ans.names[k])} <span class="muted">${z.length}</span></summary>${z.map(row).join("")}</details>`).join("")}` : ""}`;
}
const moWhy = (key) => `<select class="lm-why" data-mowhy="${esc(key)}" aria-label="Why">${MO_WHY.map(([v, l]) => `<option value="${v}" ${(mo.rec.why[key]?.reason || "") === v ? "selected" : ""}>${l}</option>`).join("")}</select>`;

// ---------- events ----------
document.addEventListener("click", (e) => {
  if (!mo.d || route().view !== "moments") return;
  const t = e.target, of = (s) => t.closest(`[data-${s}]`), b = of("mo"), tg = of("moslot"), as = of("moas"), go = of("mogo"), df = of("modiff"), nt = of("monote");
  if (tg) moPress(tg.dataset.moslot, tg.dataset.mov);
  else if (as) moAssist(...as.dataset.moas.split(",").map(Number));
  else if (go) moSeek(+go.dataset.mogo);
  else if (df) { const j = +df.dataset.modiff; moSeek(mo.d.touches[j].i - 3 * RV_FPS); mo.sideKey = ""; moS().playing = true; }
  else if (nt) { mo.rec.notes.splice(+nt.dataset.monote, 1); moChanged(); }
  else if (t.id === "lm-cv") { const g = moGoalNow(), uid = rvHit(moS(), e), k = mo.d.meta.players.findIndex((p) => p.uid === uid); if (g >= 0 && k >= 0 && mo.d.meta.players[k].team === mo.d.goals[g].team) moAssist(g, k); }
  else if (b) ({ play: moPlay, prev: () => moStep(-1), next: () => moStep(1), back: () => moSeek(mo.seen), scramble: moScramble, note: moNote, finish: () => moSave(true), reload: () => openMatch(mo.file) })[b.dataset.mo]?.();
});
document.addEventListener("change", (e) => {
  const k = e.target.dataset?.mowhy; if (k === undefined || !mo.d) return;
  if (e.target.value) mo.rec.why[k] = { reason: e.target.value }; else delete mo.rec.why[k];
  e.target.blur(); moChanged();
});
// the strips: a click or drag goes there; along the bottom lane a drag marks a scramble and a click on one removes it
document.addEventListener("pointerdown", (e) => {
  const cv = e.target; if (!mo.d || !cv.classList?.contains("lm-strip")) return;
  const i = moStripAt(cv, e), low = e.clientY > cv.getBoundingClientRect().bottom - 11;
  moS().playing = false;
  mo.drag = { cv, i, low, span: cv.span.slice() };
  cv.setPointerCapture(e.pointerId);
  if (!low) moSeek(i);
});
document.addEventListener("pointermove", (e) => {
  const q = mo.drag; if (!q || !mo.d) return;
  if (q.cv.id === "lm-near" && !q.low) return;              // the close-up moves with the position: a click only
  const i = moStripAt(q.cv, e);
  if (q.low) q.band = Math.abs(i - q.i) > 4 ? [q.i, i] : null; else moSeek(i);
});
document.addEventListener("pointerup", () => {
  const q = mo.drag; mo.drag = null; if (!q || !q.low || !mo.d) return;
  if (q.band) moAddScramble(...q.band);
  else { const t = moTick(q.i), was = mo.rec.scrambles.length; mo.rec.scrambles = mo.rec.scrambles.filter(([a, b]) => t < a - 6 || t > b + 6); if (mo.rec.scrambles.length !== was) moChanged(); }
});
document.addEventListener("keydown", (e) => {
  if (!mo.d || route().view !== "moments" || e.metaKey || e.ctrlKey) return;
  if (e.target.id === "lm-note") { if (e.key === "Enter") moAddNote(e.target.value); else if (e.key === "Escape") moAddNote(""); return; }
  if (["INPUT", "SELECT"].includes(e.target.tagName)) return;
  const k = e.key.toLowerCase(), tag = MO_TAGS.find((x) => x[0] === k);
  const run = { " ": moPlay, arrowleft: () => (e.shiftKey ? moMove(-1) : moStep(-1, e.altKey)), arrowright: () => (e.shiftKey ? moMove(1) : moStep(1, e.altKey)),
    ",": () => moSeek(moS().i - 5), ".": () => moSeek(moS().i + 5, undefined, true), t: () => moPress("past", moTag().past === "ok" ? "fail" : moTag().past === "fail" ? "fail" : "ok"),
    y: () => moPress("wall"), x: moFlip, u: () => moPress("unsure"), g: moScramble, n: moNote,
    backspace: () => { if (moKey()) { delete mo.rec.tags[moKey()]; moChanged(); } } }[k] || (tag && !e.altKey && (() => moPress(tag[1], tag[2])));
  if (run) { e.preventDefault(); if (document.activeElement?.tagName === "BUTTON") document.activeElement.blur(); run(); }
});
window.addEventListener("pagehide", () => moSave());
