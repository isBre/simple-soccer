// The Lab (web/lab/core.js has the overview): the Moments page. You follow one player through a whole match; after each thing he did it stops
// by itself and asks what he wanted to do. The match metrics (soccer/metrics) are tuned to agree with you (docs/match_metrics.md "Your
// labels", lab/moments.py, tools/metrics_tune.py).
//   #/moments               the matches of a size, the one to do next, how well the metrics agree with the finished ones
//   #/moments?match=<file>  one match: the Replays page's player (showStep, web/lab/replays.js) over the question. What the metrics say is
//                           not on the page, nor sent, before every question is answered.
// A question = one action of the followed player (soccer/metrics/tags.py actions). Every answer is saved at once.
"use strict";

const mo = { list: null, listKey: "", listT: 0, size: 2, file: "", d: null, rec: null, doc: null, sending: null, msg: "", ans: null, finished: false, raf: 0, note: false, key: "", S: null,
  q: 0,                                // the question it is at (an index of d.actions; their number: all answered)
  ask: "",                             // "" it plays on to the question, "want" it asks, "then" what came after getting past someone or defending,
                                       // "judge" (once finished) whether the danger of a goal it says is right
  judge: -1,                           // the moment of ans.mattered being judged, -1 none
  follow: rvPref("momentsFollow") };
const MO_SPEEDS = [[0.5, "½×"], [1, "1×"], [2, "2×"]];
const MO_TEAM = ["#5b9cf5", "#eb6b6b"];
const MO_AGAIN = 3;                    // seconds before the action a second look starts at
// key, answer, label, the rule in a few words (docs/match_metrics.md has them all)
const MO_WANTS = [["1", "pass", "Pass", "to a teammate, even if it was cut out"], ["2", "shot", "Shot", "at goal, even if blocked or wide"],
  ["3", "past", "Get past someone", "with the ball, also off the wall, even if it failed"], ["4", "send", "Send it forward or away", "into space or out of danger, to nobody"],
  ["5", "keep", "Just keep the ball", "control it, carry it, tap it on to themselves"], ["6", "nothing", "Nothing", "a swarm, or the ball just hit them"],
  ["7", "defend", "Defend", "save it, block it, win it from an opponent"]];
const MO_FIRST = ["past", "defend"];   // these come before something else: a kick after them is asked about too
const MO_SAYS = [["1", "agree", "About right"], ["2", "high", "Too high"], ["3", "low", "Too low"]];
const MO_NAME = { ...Object.fromEntries(MO_WANTS.map(([, v, l]) => [v, l])), unsure: "Not sure" };
const MO_WHY = [["", "Why? (optional)"], ["metric", "The metrics are wrong"], ["both", "Could be either"], ["me", "I was not sure"]];
const moS = () => (mo.S = mo.S || Object.assign(newShow(false), { speed: 1 }));

// ---------- data ----------
function loadMoments(force) {
  const key = String(mo.size);
  if (pending._mo || (!force && mo.list && mo.listKey === key && Date.now() - mo.listT < 6 * POLL_MS)) return;
  pending._mo = true;
  getJSON("/api/moments?size=" + key).then((d) => { mo.list = d; mo.listKey = key; }).catch(() => { if (mo.listKey !== key || !mo.list) { mo.list = { error: true }; mo.listKey = key; } })
    .finally(() => { mo.listT = Date.now(); delete pending._mo; if (String(mo.size) !== key) loadMoments(true); mo.key = ""; render(); });
}
function openMatch(file) {
  const S = moS();
  Object.assign(mo, { file, d: null, rec: null, doc: null, msg: "", ans: null, finished: false, note: false, key: "", q: 0, ask: "", judge: -1 });
  Object.assign(S, { d: null, i: 0, hold: 0, goalAt: -1, playing: false });
  Object.assign(S.M, { meta: null, frames: [], cam: null, parts: [], goal: null, waitText: "Loading the match…" });
  Promise.resolve(mo.sending).then(() => rvJSON("/api/moments/match?file=" + encodeURIComponent(file))).then((d) => {     // after the last save
    if (mo.file !== file) return;
    for (const g of d.goals) Object.assign(g, { scorer: "", own: false });
    Game.viewer.prepareMeta(S.M, d.meta);
    S.M.overlay = moOverlay;
    const rec = d.saved || {};
    Object.assign(mo, { d, finished: d.finished, ans: d.answer, rec: { answers: rec.answers || {}, notes: rec.notes || [], why: rec.why || {}, judged: rec.judged || {} } });
    mo.doc = { file, rev: d.rev, rec: mo.rec, finished: d.finished, busy: false, again: false, conflict: false };
    mo.q = moOpen();
    S.d = d;
    showSeek(S, mo.q && !mo.finished ? d.actions[mo.q - 1].stop : 0);
    S.playing = !mo.finished && mo.q < d.actions.length;
    rerender();
  }).catch((e) => { if (mo.file === file) { S.M.waitText = "This match cannot be shown"; mo.msg = e.message; rerender(); } });
}
// one save at a time and in order, again after a failure; `doc` is the open match's own, so leaving the page does not stop its last save
function moSave(finish) {
  const doc = mo.doc; if (!doc || doc.conflict) return;
  doc.finished = doc.finished || !!finish; doc.again = true; mo.key = "";
  if (!doc.busy) mo.sending = moSend(doc);
}
async function moSend(doc) {
  const open = () => mo.doc === doc;
  doc.busy = true;
  while (doc.again && !doc.conflict) {
    doc.again = false;
    const body = JSON.stringify({ file: doc.file, rev: doc.rev, finished: doc.finished, record: doc.rec });
    try {
      const r = await fetch("/api/moments/match", { method: "POST", headers: { "Content-Type": "application/json" }, body, keepalive: body.length < 60000 });
      if (r.status === 409) { doc.conflict = true; if (open()) mo.msg = "This match was changed in another tab."; break; }
      if (!r.ok) throw new Error();
      const d = await r.json();
      doc.rev = d.rev; mo.listT = 0;
      if (open()) { Object.assign(mo, { msg: "", ans: d.answer }); if (d.finished && !mo.finished) { mo.finished = true; loadMoments(true); } }
    } catch (e) {
      doc.again = true;
      if (open()) mo.msg = "Not saved yet: trying again…";
      mo.key = "";
      await new Promise((ok) => setTimeout(ok, 3000));
    }
  }
  doc.busy = false; mo.key = "";
}

// ---------- the questions ----------
const moOpen = () => { const i = mo.d.actions.findIndex((a) => !mo.rec.answers[a.key]); return i < 0 ? mo.d.actions.length : i; };       // the first one without an answer
const moAct = () => mo.d?.actions[mo.q];
const moAnswer = (a = moAct()) => (a && mo.rec.answers[a.key]) || {};
function moTo(q) {                                   // a question again: its moment, with the answer it has
  const a = mo.d?.actions[q]; if (!a) return;
  mo.q = q; mo.ask = "want"; mo.judge = -1;
  showSeek(moS(), a.stop); moS().playing = false;
}
function moBack() { if (mo.judge >= 0) moJudge(mo.judge - 1); else if (mo.ask === "then") mo.ask = "want"; else if (mo.q > 0) moTo(mo.q - 1); }
function moAgain(q) {
  if (q === undefined) q = mo.q; else mo.judge = -1;
  const a = mo.d?.actions[q]; if (!a) return;
  mo.q = q; mo.ask = "";
  showSeek(moS(), a.i - MO_AGAIN * RV_FPS); moS().playing = true;
}
// an answer: from the moment the action is over, so a quick hand does not have to wait for the stop
function moPick(v) {
  const a = moAct(), S = moS(); if (!a || (!mo.ask && S.i < a.j)) return;
  if (mo.judge >= 0) return;
  if (mo.ask === "then") { if (MO_FIRST.includes(v)) return; mo.rec.answers[a.key] = { want: moAnswer(a).want, then: v }; }
  else {
    const was = moAnswer(a);
    mo.rec.answers[a.key] = MO_FIRST.includes(v) && was.want === v && was.then ? was : { want: v };
    if (MO_FIRST.includes(v) && a.kick) { mo.ask = "then"; S.playing = false; moSave(); return; }
  }
  mo.ask = "";
  if (!mo.finished) { mo.q = moOpen(); S.playing = mo.q < mo.d.actions.length; }        // on from here, over the ones already answered
  moSave();
}
// what mattered most: the moments one after the other, each played and then judged (or left out)
const moTop = () => mo.ans?.mattered || [];
function moJudge(j) {
  const q = mo.d.actions.findIndex((a) => a.key === moTop()[j]?.key);
  if (q < 0) { mo.judge = -1; mo.ask = ""; moS().playing = false; mo.key = ""; return; }
  mo.judge = j; mo.q = q; mo.ask = "";
  showSeek(moS(), mo.d.actions[q].i - MO_AGAIN * RV_FPS); moS().playing = true;
}
function moSay(v) {
  const m = moTop()[mo.judge]; if (!m || mo.ask !== "judge") return;
  if (v) { mo.rec.judged[m.key] = { say: v }; moSave(); }
  moJudge(mo.judge + 1);
}
function moSpace() {
  const S = moS(); if (!mo.d) return;
  if (mo.ask === "judge") { moSay(""); return; }
  if (mo.ask) moPick("unsure");
  else if (mo.finished || mo.q < mo.d.actions.length) { if (S.i >= mo.d.frames.length - 1) showSeek(S, 0); S.playing = !S.playing; }
}
function moFinish() {
  if (!mo.d) return;
  if (!mo.finished) { if (mo.q >= mo.d.actions.length) moSave(true); }
  else if (mo.judge < 0 && !mo.ask && moTop().length) moJudge(0);
}
function moNote() { if (!mo.d || document.body.classList.contains("rv-fs")) return; moS().playing = false; mo.note = true; mo.key = ""; moDraw(); $("#lm-note")?.focus(); }
function moAddNote(text) {
  mo.note = false; mo.key = "";
  if (text.trim()) { mo.rec.notes.push({ tick: mo.d.tick[Math.floor(moS().i)], text: text.trim() }); moSave(); }
  if (!mo.ask && !mo.finished && mo.q < mo.d.actions.length) moS().playing = true;
}

// ---------- words ----------
const moTime = (i) => clockText(mo.d.frames[Math.max(0, Math.min(mo.d.frames.length - 1, Math.floor(i)))].tl | 0);
const moWho = () => { const p = mo.d.meta.players[mo.d.k]; return mo.d.you ? "you" : `${p.team ? "Red" : "Blue"} ${p.number}`; };
const moWords = (x) => (x.want ? MO_NAME[x.want] + (x.then ? ", then " + MO_NAME[x.then].toLowerCase() : "") : "");

// ---------- the matches ----------
function viewMoments(r) {
  const file = r.params.get("match") || "";
  if (file) { if (mo.file !== file) openMatch(file); return viewMatch(); }
  if (mo.file) { mo.file = ""; mo.d = mo.doc = null; moS().d = null; }
  loadMoments();
  const d = mo.listKey === String(mo.size) ? mo.list : null;
  const head = `<div class="head"><div><h1>Moments</h1><p>Follow one player. The match stops by itself and asks one question: what did that player want to do? The match metrics are tuned to agree with your answers.</p></div>${seg("mosize", [[2, "2v2"], [3, "3v3"]], mo.size)}</div>`;
  if (!d) return head + '<div class="card"><div class="empty">Looking for matches…</div></div>';
  if (d.error) return head + '<div class="card"><div class="empty">The matches could not be loaded.</div></div>';
  const href = (m) => "#/moments?match=" + encodeURIComponent(m.file);
  const next = d.matches.find((m) => m.file === d.next), score = (m) => (m.score ? `${m.score[0]}–${m.score[1]}` : "");
  const kind = (m) => (m.source === "you" ? "your match, you follow yourself" : `rated match, you follow ${esc(m.who)}`);
  const nextCard = next ? `<section class="card s12 lm-next"><div><span class="eyebrow">${next.state === "started" ? "Carry on with" : "Next match"}</span><h2>${esc(next.home)} <b>${score(next)}</b> ${esc(next.away)}</h2>
      <p class="muted small">${kind(next)} · ${clockText(next.secs)} of play${next.state === "started" ? ` · ${next.answers} of ${next.of} answered` : ""}</p></div><a class="lm-go" href="${href(next)}">${next.state === "started" ? "Carry on" : "Start"}</a></section>`
    : `<section class="card s12"><div class="empty">No calm ${mo.size}v${mo.size} match left: play one without ball chasers, or let the ratings run for a while.</div></section>`;
  const st = (m) => (m.state === "done" ? `<span class="st done">done · ${m.answers}</span>` : m.state === "started" ? `<span class="st evaluating">${m.answers} of ${m.of}</span>` : '<span class="muted">–</span>');
  const pg = pager("moments", d.matches, 15);
  const list = `<section class="card flush s5"><div class="card-h pad"><h2>Matches</h2><span class="muted small">no ball chasers · ${d.finished} done</span></div><div class="tbl-wrap"><table class="mini"><thead><tr><th>Match</th><th class="r">Play</th><th>Answers</th></tr></thead><tbody>${pg.rows.map((m) => `<tr><td><a class="clip lm-name" href="${href(m)}" title="${esc(m.home + " – " + m.away)}">${esc(m.home)} ${score(m)} ${esc(m.away)}</a><div class="muted small">${kind(m)}</div></td><td class="r">${clockText(m.secs)}</td><td>${st(m)}</td></tr>`).join("")}</tbody></table></div>${pg.html}</section>`;
  const pct = (v, ci, n, of) => (v == null ? '<span class="muted">–</span>' : `<b class="${n < 10 ? "" : v >= 85 ? "pos" : v < 65 ? "neg" : ""}">${f(v, 0)}%</b> <span class="muted small" title="${ci ? `95% interval ${f(ci[0], 0)}–${f(ci[1], 0)}%, over matches` : "an interval from 5 finished matches on"}">of ${n} ${of}</span>`);
  const mix = (a) => a.map(([k, n]) => `${esc(d.names[k] ?? k)} ${n}`).join(", ");
  const rows = d.kinds.map((k) => `<tr><td>${esc(k.name)}</td><td class="r nowrap">${k.yours} <span class="muted">/ ${d.target}</span><div class="upd-bar"><i style="width:${Math.min(100, (100 * k.yours) / d.target)}%"></i></div></td>
      <td class="nowrap">${pct(k.right_pct, k.right_ci, k.says, "")}</td><td class="nowrap">${pct(k.found_pct, k.found_ci, k.yours, "")}</td>
      <td class="muted small lm-mix">${k.really.length ? `you: ${mix(k.really)}` : ""}${k.instead.length ? `${k.really.length ? "<br>" : ""}metrics: ${mix(k.instead)}` : ""}</td></tr>`).join("");
  const dg = d.danger;
  const table = `<section class="card flush s7"><div class="card-h pad"><h2>Metrics against your answers</h2><span class="muted small">${d.finished} finished match${d.finished === 1 ? "" : "es"}, every size</span></div>
    ${d.finished ? `<div class="tbl-wrap"><table class="mini"><thead><tr><th>Wanted to</th><th class="r" title="your answers, and how many are enough to judge the definition">Yours</th><th title="when the metrics say it, how often you agree">Right when said</th><th title="of the ones you answered, how many the metrics have">Found</th><th title="where the two disagree: what you call the metrics' ones, and what the metrics call yours">Called instead</th></tr></thead><tbody>${rows}</tbody></table></div>${dg.agree + dg.high + dg.low ? `<p class="muted small lm-dg">The danger of a goal, as you judged it: ${dg.agree} about right, ${dg.high} too high, ${dg.low} too low.</p>` : ""}` : '<div class="empty">Finish a match to see where the metrics agree with you.</div>'}</section>`;
  return head + `<div class="grid">${nextCard}${list}${table}</div>`;
}
onSeg.mosize = (v) => { mo.size = +v; state.page.moments = 0; loadMoments(); rerender(); };

// ---------- one match ----------
function viewMatch() {
  const S = moS();
  return `<div class="rv-wrap fit"><div class="rv-main"><canvas id="lm-cv"></canvas>
      <div class="rv-bar"><div class="lm-ask" id="lm-ask"></div><div class="lm-prog" id="lm-prog"></div>
        <div class="rv-line"><button class="rv-btn" data-mo="play" id="lm-play" title="Play / pause (space)" aria-label="Play or pause">►</button>
          <button class="rv-btn lm-wide" data-mo="back" title="The question before (←)">‹ Back</button><button class="rv-btn lm-wide" data-mo="again" title="From ${MO_AGAIN} s before it (R)">Watch again</button>
          ${seg("mospeed", MO_SPEEDS, S.speed)}${seg("mocam", [["1", "Follow ball"], ["0", "Whole pitch"]], mo.follow ? "1" : "0")}
          <button class="rv-btn" data-fs title="Full screen (the keys still work)" aria-label="Full screen">${FS_ICON[document.body.classList.contains("rv-fs") ? 1 : 0]}</button></div></div></div>
    <aside class="card rv-side lm-side" id="lm-side"></aside></div>`;
}
onSeg.mospeed = (v) => { moS().speed = +v; rerender(); };
onSeg.mocam = (v) => { mo.follow = rvPref("momentsFollow", v === "1"); moS().M.cam = null; rerender(); };
// called after every render, as mountReplays
function mountMoments(root) {
  const cv = $("#lm-cv", root), S = moS();
  S.M.cv = cv;
  if (!cv) return;
  Object.assign(S.M, { zoom: mo.follow ? "" : "fit", hideCalls: true });
  mo.key = "";
  if (!mo.raf) { S.last = 0; mo.raf = requestAnimationFrame(moLoop); }
}
function moLoop(ts) {
  mo.raf = 0;
  const S = moS();
  if (!S.M.cv || !S.M.cv.isConnected) return;
  showStep(S, ts);
  const a = moAct();
  if (a && S.playing && !mo.ask && S.i >= a.stop && (!mo.finished || S.i < a.stop + 10)) { S.i = a.stop; S.playing = false; mo.ask = mo.judge >= 0 ? "judge" : "want"; }
  moDraw();
  mo.raf = requestAnimationFrame(moLoop);
}
function moOverlay(ctx, m, a, b, L) {
  const d = mo.d; if (!d) return;
  const at = m.players.map((p, k) => [L(a.p[2 * k], b.p[2 * k]), L(a.p[2 * k + 1], b.p[2 * k + 1])]), i = moS().i, r = m.players[d.k].r;
  ctx.save();
  for (const [t, k, kick] of d.touches) {                    // a touch flashes: a kick orange, any other white
    if (t > i + 0.5 || t < i - 7) continue;
    ctx.globalAlpha = 1 - (i + 0.5 - t) / 8; ctx.lineWidth = 3; ctx.strokeStyle = kick ? "#ff8c28" : "#ffffff";
    ctx.beginPath(); ctx.arc(...at[k], m.players[k].r + 13, 0, 2 * Math.PI); ctx.stroke();
  }
  ctx.globalAlpha = 1; ctx.lineWidth = 4; ctx.strokeStyle = "#ffd60a";
  ctx.beginPath(); ctx.arc(...at[d.k], r + 7, 0, 2 * Math.PI); ctx.stroke();
  ctx.restore();
}

// ---------- around the pitch: the question, the bar of questions, the side panel ----------
// asked every frame, written again only when something in it changed (mo.key "": write it)
function moDraw() {
  const S = moS(), btn = $("#lm-play"), d = mo.d;
  if (btn) { const t = S.playing && S.d ? "❚❚" : "►"; if (btn.textContent !== t) btn.textContent = t; }
  const head = $("#lm-head"); if (head && d) head.style.left = (100 * S.i) / (d.frames.length - 1) + "%";
  const a = moAct(), key = [mo.file, !!d, mo.q, mo.ask, mo.judge, !!a && S.i >= a.j, mo.msg, mo.finished, mo.note, mo.doc?.busy, mo.doc?.rev, mo.list?.next].join("|");
  if (mo.key === key) return;
  mo.key = key;
  const ask = $("#lm-ask"), prog = $("#lm-prog"), side = $("#lm-side"); if (!ask || !side) return;
  const text = $("#lm-note")?.value, body = $(".lm-body", side), top = body?.scrollTop;
  ask.innerHTML = d ? moQuestion() : "";
  prog.innerHTML = d ? moBar() : "";
  side.innerHTML = d ? moPanel() : `<a href="#/moments">‹ Matches</a><p class="${mo.msg ? "neg" : "muted"} small">${esc(mo.msg || "Loading the match…")}</p>`;
  const now = $(".lm-body", side); if (now) { if (mo.finished) now.scrollTop = $(".lm-diff", now) && body && !body.querySelector(".lm-diff") ? 0 : top || 0; else now.scrollTop = now.scrollHeight; }
  if (mo.note && text != null) { const n = $("#lm-note"); if (n) { n.value = text; n.focus(); } }
}
function moQuestion() {
  const n = mo.d.actions.length, a = moAct(), who = moWho(), x = moAnswer(), on = mo.ask === "then" ? x.then : x.want;
  const ready = mo.ask || (a && !mo.finished && moS().i >= a.j);
  if (!mo.finished && !a) return `<div class="lm-done"><div><b>That was the last one.</b> <span class="muted">${n} answers</span></div><button class="lm-go" data-mo="finish">See where the metrics disagree <kbd>Enter</kbd></button></div>`;
  if (mo.judge >= 0) return moJudging();
  if (mo.finished && mo.ans && !mo.ask && moTop().some((m) => !mo.rec.judged[m.key])) return `<div class="lm-done"><div><b>${moTop().length} moments mattered most.</b> <span class="muted">Do you feel the same?</span></div><button class="lm-go" data-mo="finish">Check them <kbd>Enter</kbd></button></div>`;
  const title = mo.ask === "then" ? "And then?" : mo.ask || !mo.finished ? `What did ${esc(who)} want to do?` : `${mo.ans ? "" : "Saving…"}`;
  const wait = mo.ask ? "" : mo.finished ? "Pick a difference on the right to watch it or change your answer" : `watching ${esc(who)}, the yellow ring`;
  const list = mo.ask === "then" ? MO_WANTS.filter((w) => !MO_FIRST.includes(w[1])) : MO_WANTS;
  return `<div class="lm-title"><b>${title}</b><span class="muted small">${wait}</span>${mo.finished ? "" : `<span class="muted small lm-count">${Math.min(mo.q + 1, n)} of ${n}</span>`}</div>
    <div class="lm-wants${ready ? "" : " off"}">${[...list, ["Space", "unsure", "Not sure", "leaves it out"]].map(([k, v, l, tip]) => `<button class="lm-want${on === v ? " on" : ""}" data-mowant="${v}" title="${esc(tip)}" ${ready ? "" : "disabled"}><kbd>${k}</kbd><b>${esc(l)}</b></button>`).join("")}</div>`;
}
const moPct = (v) => Math.round(100 * v);
const moWorth = (m) => `<b class="${m.value > 0 ? "pos" : "neg"}">${m.value > 0 ? "+" : "−"}${moPct(Math.abs(m.value))}</b>`;
// the chances of a goal within 5 s, before and after: the one that moved, or both
function moChances(m) {
  const one = (i, l) => (Math.max(m.before[i], m.after[i]) < 0.015 ? "" : `${l} ${moPct(m.before[i])} → ${moPct(m.after[i])}%`);
  return [one(0, "to score"), one(1, "to concede")].filter(Boolean).join(" · ");
}
function moJudging() {
  const m = moTop()[mo.judge], on = mo.rec.judged[m.key]?.say, ready = mo.ask === "judge";
  return `<div class="lm-title"><b>Worth ${moWorth(m)}</b><span class="muted small">chance ${moChances(m)} within 5 s</span><span class="muted small lm-count">${mo.judge + 1} of ${moTop().length}</span></div>
    <div class="lm-wants${ready ? "" : " off"}">${[...MO_SAYS, ["Space", "", "Skip"]].map(([k, v, l]) => `<button class="lm-want${v && on === v ? " on" : ""}" data-mosay="${v}" ${ready ? "" : "disabled"}><kbd>${k}</kbd><b>${l}</b></button>`).join("")}</div>`;
}
function moBar() {
  const N = mo.d.frames.length - 1, diff = mo.finished ? new Set(moDiffs().map((r) => r.key)) : null;
  return mo.d.goals.map((g) => `<s style="left:${(100 * g.i) / N}%" title="goal"></s>`).join("") + mo.d.actions.map((a, q) => `<button class="${diff ? (diff.has(a.key) ? "lm-off" : "lm-ok") : mo.rec.answers[a.key] ? "lm-ok" : ""}${q === mo.q ? " lm-cur" : ""}" style="left:${(100 * a.j) / N}%" data-moq="${q}" ${mo.rec.answers[a.key] ? "" : "disabled"} title="${moTime(a.j)} ${esc(moWords(moAnswer(a)))}" aria-label="Question ${q + 1}"></button>`).join("") + '<i id="lm-head"></i>';
}
function moPanel() {
  const p = mo.d.meta.players[mo.d.k], state = mo.doc.conflict ? '<button class="linkbtn small" data-mo="reload">load it again</button>' : mo.doc.busy ? "saving…" : mo.doc.rev ? "saved" : "";
  const notes = mo.rec.notes.map((q, j) => `<div class="lm-row"><span class="mono small muted">note</span><span class="nm">${esc(q.text)}</span><button class="linkbtn muted" data-monote="${j}" title="Remove">✕</button></div>`).join("");
  const past = mo.d.actions.map((a, q) => [a, q]).filter(([a]) => mo.rec.answers[a.key]);
  const mine = past.map(([a, q]) => `<button class="lm-row${q === mo.q ? " on" : ""}" data-moq="${q}" title="Change it"><span class="mono small muted">${moTime(a.j)}</span><span class="nm">${esc(moWords(moAnswer(a)))}</span></button>`).join("");
  return `<div class="lm-top"><a href="#/moments">‹ Matches</a><span class="muted small">${state}</span></div>${mo.msg ? `<p class="neg small">${esc(mo.msg)}</p>` : ""}
    <div class="lm-who"><span class="muted small">${mo.d.you ? "You are" : "Following"}</span> <b style="color:${MO_TEAM[p.team]}">${p.team ? "Red" : "Blue"} ${p.number}</b> <span class="nm">${mo.d.you ? "" : esc(p.name)}</span></div>
    <div class="lm-body">${mo.finished ? moDiffList() : mine || '<p class="muted small">Just watch. After each thing the player with the yellow ring does, the match stops and asks one question. Judge what they wanted, not how it ended.</p>'}${notes ? `<div class="eyebrow">Notes</div>${notes}` : ""}</div>
    ${mo.finished ? "" : `<div class="lm-rules">${MO_WANTS.map(([k, , l, tip]) => `<div><kbd>${k}</kbd><span><b>${esc(l)}</b> ${esc(tip)}</span></div>`).join("")}</div>`}
    ${mo.note ? '<input id="lm-note" class="search" placeholder="What happened? Enter saves it" maxlength="400">' : '<button class="pill" data-mo="note" title="Something the answers have no word for">+ Note <kbd>N</kbd></button>'}
    ${mo.finished && mo.list?.next && mo.list.next !== mo.file ? `<a class="lm-go" href="#/moments?match=${encodeURIComponent(mo.list.next)}">Next match</a>` : ""}`;
}
const moDiffs = () => (mo.ans?.rows || []).filter((r) => r.you !== r.metric);
function moDiffList() {
  const rows = moDiffs(), by = new Map(), at = new Map(mo.d.actions.map((a, q) => [a.key, q])), judged = new Set((mo.ans?.rows || []).map((r) => r.key));
  for (const r of rows) (by.get(r.key) || by.set(r.key, []).get(r.key)).push(r);
  const say = (r, v) => esc(r.slot === "past" ? (v ? "tried to get past someone" : "did not try to get past anyone") : r.slot === "defend" ? (v ? "defended" : "did not defend") : mo.ans.names[v] || "nothing");
  const also = (key) => { const c = mo.ans.counted[key]; return c ? `<div class="muted small">counted: ${esc(c.join(", "))}</div>` : ""; };
  const says = Object.fromEntries(MO_SAYS.map(([, v, l]) => [v, l.toLowerCase()]));
  const top = moTop().map((m, j) => { const a = mo.d.actions[at.get(m.key)], s = mo.rec.judged[m.key]?.say; return `<button class="lm-row lm-top5${j === mo.judge ? " on" : ""}" data-mojudge="${j}" title="Watch it and say whether that feels right"><span class="mono small muted">${moTime(a.j)}</span><span class="nm">${moWorth(m)} ${esc(moWords(moAnswer(a)))}<span class="muted small">${moChances(m)}</span>${mo.ans.counted[m.key] ? `<span class="muted small">counted: ${esc(mo.ans.counted[m.key].join(", "))}</span>` : ""}</span><span class="muted small">${s ? says[s] : ""}</span></button>`; }).join("");
  const metric = (r) => say(r, r.metric) + (r.word && r.word.toLowerCase() !== say(r, r.metric).toLowerCase() ? ` <span class="muted">(${esc(r.word)})</span>` : "");
  return `${top ? `<div class="eyebrow" title="How much it changed the chance that your side scores within 5 s, less the chance that it concedes">What mattered most</div>${top}<div class="eyebrow lm-gap">Where you differ</div>` : ""}${mo.ans?.unproven ? `<p class="muted small">What mattered most is not shown on your own ${mo.d.size}v${mo.d.size} matches yet: there are too few to know that its chances are right.</p>` : ""}<p class="small"><b>${judged.size - by.size} of ${judged.size}</b> <span class="muted">agree with the metrics${by.size ? ". Here you differ: click to watch it or change your answer." : "."}</span></p>
    ${[...by].map(([key, rs]) => { const q = at.get(key), a = mo.d.actions[q]; return `<div class="lm-diff${q === mo.q ? " on" : ""}"><button class="linkbtn" data-moagain="${q}">${moTime(a.j)}</button>${rs.map((r) => `<div class="small"><span class="muted">you</span> <b>${say(r, r.you)}</b><br><span class="muted">metrics</span> <b>${metric(r)}</b></div>`).join("")}${also(key)}
      <select class="lm-why" data-mowhy="${esc(key)}" aria-label="Why">${MO_WHY.map(([v, l]) => `<option value="${v}" ${(mo.rec.why[key]?.reason || "") === v ? "selected" : ""}>${l}</option>`).join("")}</select></div>`; }).join("")}`;
}

// ---------- events ----------
document.addEventListener("click", (e) => {
  if (!mo.d || route().view !== "moments") return;
  const of = (s) => e.target.closest(`[data-${s}]`), b = of("mo"), w = of("mowant"), q = of("moq"), g = of("moagain"), nt = of("monote"), sy = of("mosay"), jg = of("mojudge");
  if (w) moPick(w.dataset.mowant);
  else if (sy) moSay(sy.dataset.mosay);
  else if (jg) moJudge(+jg.dataset.mojudge);
  else if (q) moTo(+q.dataset.moq);
  else if (g) moAgain(+g.dataset.moagain);
  else if (nt) { mo.rec.notes.splice(+nt.dataset.monote, 1); moSave(); }
  else if (b) ({ play: () => (mo.ask ? moAgain() : moSpace()), back: moBack, again: () => moAgain(), finish: moFinish, note: moNote, reload: () => openMatch(mo.file) })[b.dataset.mo]?.();
  if (document.activeElement?.tagName === "BUTTON") document.activeElement.blur();          // the keys answer, they do not press the last button again
});
document.addEventListener("change", (e) => {
  const k = e.target.dataset?.mowhy; if (k === undefined || !mo.d) return;
  if (e.target.value) mo.rec.why[k] = { reason: e.target.value }; else delete mo.rec.why[k];
  e.target.blur(); moSave();
});
document.addEventListener("keydown", (e) => {
  if (!mo.d || route().view !== "moments" || e.metaKey || e.ctrlKey || e.altKey) return;
  if (e.target.id === "lm-note") { if (e.key === "Enter") moAddNote(e.target.value); else if (e.key === "Escape") moAddNote(""); return; }
  if (["INPUT", "SELECT"].includes(e.target.tagName) || (e.key === "Enter" && e.target.closest?.("a, button"))) return;
  const want = MO_WANTS.find((w) => w[0] === e.key), say = mo.judge >= 0 && MO_SAYS.find((w) => w[0] === e.key);
  const run = say ? () => moSay(say[1]) : want ? () => moPick(want[1]) : { " ": moSpace, arrowleft: moBack, r: () => moAgain(), n: moNote, enter: moFinish }[e.key.toLowerCase()];
  if (run) { e.preventDefault(); if (!e.repeat) run(); }
});
