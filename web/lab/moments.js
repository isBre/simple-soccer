// The Lab (web/lab/core.js has the overview): the Moments page. Short clips of the match metrics' events (soccer/metrics) for you
// to judge: your yes / no is stored (data/metrics/labels.jsonl) and the thresholds are tuned to agree with you
// (lab/moments.py, tools/metrics_tune.py, docs/match_metrics.md). A clip comes in the Game's own stream format and the Game's
// renderer plays it (Game.viewer, as on the Live page); this page only adds the marks of the event (M.overlay) and the controls.
"use strict";

const mo = { kind: "pass_ok", mode: "random", source: "any", sum: null, sumT: 0, clip: null, loading: false, anim: null, msg: "", done: 0, follow: false };
function loadMoments(force) {
  if (pending._mo || (!force && mo.sum && Date.now() - mo.sumT < POLL_MS)) return;
  pending._mo = true;
  getJSON("/api/moments").then((d) => { mo.sum = d; mo.sumT = Date.now(); render(); })
    .catch(() => { mo.sum = { error: true }; mo.sumT = Date.now(); render(); }).finally(() => { delete pending._mo; });
}
function nextClip() {
  if (mo.loading) return;
  mo.loading = true; mo.clip = null; mo.msg = ""; stopClip(); rerender();
  getJSON(`/api/moments/clip?kind=${encodeURIComponent(mo.kind)}&mode=${mo.mode}&source=${mo.source}`)
    .then((c) => { mo.clip = c; }).catch(() => { mo.clip = { error: true }; })
    .finally(() => { mo.loading = false; rerender(); startClip(); });
}
function sendLabel(verdict) {
  const c = mo.clip;
  if (!c || !c.clip || mo.loading) return;
  const note = ($("#mo-note") || {}).value || "";
  fetch("/api/moments/label", { method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ clip: c.clip, kind: c.kind, verdict, in_default: c.in_default, note, why: c.why }) })
    .then((r) => { if (!r.ok) throw new Error(); mo.done += 1; loadMoments(true); nextClip(); })
    .catch(() => { mo.msg = "The label could not be saved."; rerender(); });
}
onSeg.momode = (v) => { mo.mode = v; nextClip(); };
onSeg.mosrc = (v) => { mo.source = v; nextClip(); };
onSeg.mokind = (v) => { mo.kind = v; nextClip(); };
onSeg.mocam = (v) => { mo.follow = v === "follow"; if (mo.anim) mo.anim.M.zoom = mo.follow ? "" : "fit"; rerender(); };

const MO_NAMES = { pass_ok: "Completed pass", pass_fail: "Failed pass", shot_on: "Shot on target", shot: "Shot, wide", goal: "Goal + assist",
  own_goal: "Own goal", intercept: "Interception", recovery: "Recovery", take_on: "Take-on won", take_on_fail: "Take-on lost", save: "Save",
  block: "Block", clear: "Clearance" };

function viewMoments() {
  loadMoments();
  if (!mo.clip && !mo.loading) setTimeout(nextClip, 0);
  const s = mo.sum, c = mo.clip;
  const kindSel = `<select data-sel="mokind" aria-label="Event kind">${Object.keys(MO_NAMES).map((k) => `<option value="${k}"${k === mo.kind ? " selected" : ""}>${MO_NAMES[k]}</option>`).join("")}</select>`;
  const head = `<div class="head"><div><h1>Moments</h1><p>Judge what the match metrics call an event. Your answers are the ground truth the definitions are tuned on (docs/match_metrics.md).</p></div>
    <div class="fbar">${kindSel}${seg("momode", [["random", "Random"], ["borderline", "Borderline"]], mo.mode)}${seg("mosrc", [["any", "All"], ["replay", "Bots & nets"], ["human", "Your play"]], mo.source)}</div></div>`;
  if (s && s.traces === 0) return head + `<div class="card"><h2>No traces yet</h2><p class="muted">Build them first: <span class="mono">python3 tools/metrics_corpus.py --n 300 --humans</span></p></div>`;
  let clipCard;
  if (mo.loading || !c) clipCard = `<section class="card s8"><div class="empty">Finding a moment…</div></section>`;
  else if (c.error || c.empty) clipCard = `<section class="card s8"><div class="empty">${c.empty ? `No ${esc(MO_NAMES[mo.kind] || mo.kind).toLowerCase()} found${mo.mode === "borderline" ? " near a threshold" : ""} in the traces tried: try again or another source.` : "The clip could not be loaded."}</div></section>`;
  else {
    clipCard = `<section class="card s8"><canvas id="mo-cv" style="width:100%;aspect-ratio:16/9;display:block;border-radius:8px;background:#0b0e13"></canvas>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:10px">
        <button class="pill" id="mo-play">⏸ pause</button><span class="pills" style="margin:0">${[0.25, 0.5, 1].map((v) => `<button class="pill${v === (mo.anim ? mo.anim.speed : 0.5) ? " on" : ""}" data-mospeed="${v}">${v}×</button>`).join("")}</span>
        ${seg("mocam", [["fit", "Whole pitch"], ["follow", "Follow the ball"]], mo.follow ? "follow" : "fit")}
        <input type="range" id="mo-seek" min="0" max="${c.tick.length - 1}" value="0" style="flex:1;min-width:160px"><span id="mo-info" class="mono small"></span></div>
      <p class="muted small" style="margin-top:6px">The match as the Game draws it (blue attacks right). Yellow ring: the player of the event${c.kind === "goal" ? "; dashed ring: the assist" : ""}; yellow cross: where it happened. Flashes: a touch (white) or a kick (orange). The clip plays 3 s before and after the moment, slowed down, and loops.</p></section>`;
  }
  const e = c && c.event, pl = e && c.players[e.k];
  const facts = e ? `<dl class="kv"><dt>Player</dt><dd><b>${esc(pl.name || pl.id || "#" + e.k)}</b> <span class="muted small">${esc(pl.kind || "")}${c.source === "recording" ? " · your recorded match" : ""}</span></dd>
      <dt>Team</dt><dd>${e.team === 0 ? "attacks right →" : "← attacks left"}</dd><dt>When</dt><dd class="mono">tick ${e.tick}</dd>
      ${e.v ? `<dt>Value</dt><dd>${f(e.v, 2)}</dd>` : ""}${e.length ? `<dt>Length</dt><dd>${f(e.length, 0)} px</dd>` : ""}
      ${c.kind === "goal" ? `<dt>Assist</dt><dd>${e.assist >= 0 ? esc(c.players[e.assist].name || "#" + e.assist) : "none"}</dd>` : ""}
      ${c.exact ? "" : `<dt>Touches</dt><dd class="muted small">inferred from positions (30 per second)</dd>`}</dl>` : "";
  const ask = `<section class="card s4"><div class="card-h"><h2>${esc(MO_NAMES[mo.kind] || mo.kind)}</h2><span class="muted small">${mo.mode === "borderline" ? "near a threshold" : "random"}</span></div>
    <p style="font-size:var(--fs-h);margin:4px 0 12px">${esc((c && c.question) || "")}</p>${facts}
    <div style="display:flex;gap:8px;margin:14px 0 8px;flex-wrap:wrap"><button class="pill on" data-molabel="yes">✓ Yes <span class="muted small">Y</span></button><button class="pill" data-molabel="no">✗ No <span class="muted small">N</span></button><button class="pill" data-molabel="unsure">? Unsure <span class="muted small">U</span></button><button class="pill" data-monext="1">Skip →</button></div>
    <input id="mo-note" placeholder="Note (optional): why not?" style="width:100%">
    ${mo.msg ? `<p class="neg small">${esc(mo.msg)}</p>` : ""}<p class="muted small" style="margin-top:8px">${mo.done ? `${mo.done} judged this session. ` : ""}Space: pause · ← →: step.</p></section>`;
  let table = "";
  if (s && s.kinds) {
    const rows = s.kinds.map((k) => `<tr class="${k.kind === mo.kind ? "focus" : ""}"><td>${esc(MO_NAMES[k.kind] || k.kind)}</td><td class="r">${k.labels}</td><td class="r">${k.judged}</td>
      <td class="r"><b class="${k.agree_pct == null ? "" : k.agree_pct >= 90 ? "pos" : k.agree_pct < 75 ? "neg" : ""}">${k.agree_pct == null ? "–" : f(k.agree_pct, 0) + "%"}</b></td><td class="muted small">${esc(k.thresholds.join(", "))}</td></tr>`).join("");
    const recent = (s.recent || []).map((x) => `<tr><td class="nowrap small">${esc(x.t.slice(5, 16).replace("T", " "))}</td><td>${esc(MO_NAMES[x.kind] || x.kind)}</td><td>${x.verdict === "yes" ? "✓" : x.verdict === "no" ? "✗" : "?"}${(x.verdict === "yes") !== x.in_default && x.verdict !== "unsure" ? ' <span class="neg small">disagrees</span>' : ""}</td><td class="muted small clip">${esc(x.note || x.why || "")}</td></tr>`).join("");
    table = `<section class="card flush s7"><div class="card-h pad"><h2>Agreement with your labels</h2><span class="muted small">${esc(s.file)} · ${s.traces} traces</span></div><div class="tbl-wrap"><table><thead><tr><th>Event</th><th class="r">labels</th><th class="r">yes / no</th><th class="r">agree</th><th>thresholds it depends on</th></tr></thead><tbody>${rows}</tbody></table></div></section>
      <section class="card flush s5"><div class="card-h pad"><h2>Your latest labels</h2></div><div class="tbl-wrap"><table class="mini"><tbody>${recent || '<tr><td class="muted">None yet.</td></tr>'}</tbody></table></div></section>`;
  }
  return head + `<div class="grid">${clipCard}${ask}</div><div class="grid">${table}</div>`;
}

// ---------- the clip: the Game's renderer, frames timed by this page's clock ----------
function startClip() {
  stopClip();
  const c = mo.clip, cv = $("#mo-cv");
  if (!c || !c.game || !cv || typeof Game === "undefined") return;
  const M = { cv, viewer: true, p: {}, meta: null, frames: c.game.frames, cam: null, parts: [], mes: [], goal: null, lastStep: 0, partAcc: 0,
    paused: false, delay: 20, zoom: mo.follow ? "" : "fit", noHud: false, waitText: "", hideCalls: true, overlay: (ctx, m, a, b, L, f) => clipMarks(ctx, m, a, b, L, f) };
  Game.viewer.prepareMeta(M, c.game.meta);
  const g = c.game.frames.find((fr) => fr.st === 1 && fr.gt >= 0);
  if (g) M.goal = { name: M.meta.teams[g.gt].name.toUpperCase(), scorer: "", own: false, col: Draw.lightened(M.meta.kits[g.gt][0], 0.15) };
  const A = mo.anim = { M, i: 0, playing: true, speed: 0.5, last: 0, raf: 0, hold: 0 };
  A.raf = requestAnimationFrame((t) => clipFrame(A, t));
}
function stopClip() { if (mo.anim) cancelAnimationFrame(mo.anim.raf); mo.anim = null; }
function clipFrame(A, ts) {
  if (mo.anim !== A) return;
  A.raf = requestAnimationFrame((t) => clipFrame(A, t));
  const c = mo.clip, fr = c.game.frames, n = fr.length, dt = A.last ? Math.min(0.1, (ts - A.last) / 1000) : 0;
  A.last = ts;
  if (A.playing) {
    if (A.i >= n - 1) { A.hold += dt; if (A.hold > 1.2) { A.i = 0; A.hold = 0; A.M.cam = null; } } else A.i = Math.min(n - 1, A.i + dt * 30 * A.speed);
  }
  if (!A.M.cv.isConnected) { const cv = $("#mo-cv"); if (!cv) return; A.M.cv = cv; }
  // drawMatch shows the frames around (now - delay): place frame j that far behind now as the clip position is ahead of it
  const now = performance.now(), D = 1000 / 30;
  for (let j = 0; j < n; j++) fr[j].at = now - A.M.delay - (A.i - j) * D;
  A.M.paused = !A.playing;
  Game.viewer.drawMatch(A.M, ts);
  const i = Math.max(0, Math.min(n - 1, Math.round(A.i))), dtk = c.tick[i] - c.event.tick, near = Math.abs(dtk) <= 12;
  const seek = $("#mo-seek"); if (seek && document.activeElement !== seek) seek.value = Math.floor(A.i);
  const info = $("#mo-info"); if (info) { info.textContent = `${dtk < 0 ? "−" : "+"}${(Math.abs(dtk) / 60).toFixed(1)} s${near ? "  ◆ the moment" : ""}`; info.style.color = near ? "#ffd60a" : ""; }
  const pb = $("#mo-play"); if (pb) pb.textContent = A.playing ? "⏸ pause" : "▶ play";
}
// the event's marks on the pitch (world coordinates, under the Game's camera)
function clipMarks(ctx, m, a, b, L, f) {
  const c = mo.clip, e = c.event, tick = L(a.t, b.t);
  if (e.a) {
    ctx.save(); ctx.strokeStyle = "rgba(255,214,10,.95)"; ctx.lineWidth = 3;
    if (e.b) { ctx.setLineDash([8, 7]); ctx.beginPath(); ctx.moveTo(e.a[0], e.a[1]); ctx.lineTo(e.b[0], e.b[1]); ctx.stroke(); ctx.setLineDash([]); }
    const [x, y] = e.a; ctx.beginPath(); ctx.moveTo(x - 9, y - 9); ctx.lineTo(x + 9, y + 9); ctx.moveTo(x + 9, y - 9); ctx.lineTo(x - 9, y + 9); ctx.stroke();
    ctx.restore();
  }
  m.players.forEach((pl, k) => {
    if (2 * k + 1 >= b.p.length) return;
    const x = L(a.p[2 * k], b.p[2 * k]), y = L(a.p[2 * k + 1], b.p[2 * k + 1]), r = pl.r + 7;
    ctx.save();
    if (k === e.k) { ctx.beginPath(); ctx.arc(x, y, r, 0, 2 * Math.PI); ctx.lineWidth = 4; ctx.strokeStyle = "#ffd60a"; ctx.stroke(); }
    if (c.kind === "goal" && k === e.assist) { ctx.setLineDash([6, 5]); ctx.beginPath(); ctx.arc(x, y, r, 0, 2 * Math.PI); ctx.lineWidth = 3; ctx.strokeStyle = "#ffd60a"; ctx.stroke(); }
    ctx.setLineDash([]);
    for (const [tt, kk, kicked] of c.touches) {
      if (kk !== k || tick < tt || tick - tt > 10) continue;
      const al = 1 - (tick - tt) / 11;
      ctx.beginPath(); ctx.arc(x, y, r + 6, 0, 2 * Math.PI); ctx.lineWidth = 3; ctx.strokeStyle = kicked ? `rgba(255,140,40,${al})` : `rgba(255,255,255,${al})`; ctx.stroke();
    }
    ctx.restore();
  });
}
document.addEventListener("click", (ev) => {
  const t = ev.target;
  const lb = t.closest("[data-molabel]"); if (lb) { sendLabel(lb.dataset.molabel); return; }
  if (t.closest("[data-monext]")) { nextClip(); return; }
  const sp = t.closest("[data-mospeed]");
  if (sp && mo.anim) { mo.anim.speed = +sp.dataset.mospeed; for (const b of document.querySelectorAll("[data-mospeed]")) b.classList.toggle("on", b === sp); return; }
  if (t.id === "mo-play" && mo.anim) { mo.anim.playing = !mo.anim.playing; if (mo.anim.playing && mo.anim.i >= mo.clip.tick.length - 1) mo.anim.i = 0; }
});
document.addEventListener("input", (ev) => { if (ev.target.id === "mo-seek" && mo.anim) { mo.anim.i = +ev.target.value; mo.anim.playing = false; } });
document.addEventListener("keydown", (ev) => {
  if (route().view !== "moments" || ev.target.tagName === "INPUT" || ev.target.tagName === "SELECT" || ev.metaKey || ev.ctrlKey) return;
  const k = ev.key.toLowerCase();
  if (k === "y") sendLabel("yes"); else if (k === "n") sendLabel("no"); else if (k === "u") sendLabel("unsure");
  else if (mo.anim && k === " ") { ev.preventDefault(); mo.anim.playing = !mo.anim.playing; }
  else if (mo.anim && (k === "arrowleft" || k === "arrowright")) { mo.anim.playing = false; mo.anim.i = Math.max(0, Math.min(mo.clip.tick.length - 1, mo.anim.i + (k === "arrowright" ? 3 : -3))); }
});
