// The Lab (web/lab/core.js has the overview): the Moments page. Short clips of the match metrics' events (soccer/metrics) for you
// to judge: your yes / no is stored (data/metrics/labels.jsonl) and the thresholds are tuned to agree with you
// (lab/moments.py, tools/metrics_tune.py, docs/match_metrics.md).
"use strict";

const mo = { kind: "pass_ok", mode: "random", source: "any", sum: null, sumT: 0, clip: null, loading: false, anim: null, msg: "", done: 0 };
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

const MO_NAMES = { pass_ok: "Completed pass", pass_fail: "Failed pass", shot_on: "Shot on target", shot: "Shot, wide", goal: "Goal + assist",
  intercept: "Interception", tackle: "Tackle", recovery: "Recovery", take_on: "Take-on won", take_on_fail: "Take-on lost", save: "Save",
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
    clipCard = `<section class="card s8"><canvas id="mo-cv" style="width:100%;display:block;border-radius:8px;background:var(--panel-2)"></canvas>
      <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-top:10px">
        <button class="pill" id="mo-play">⏸ pause</button><span class="pills" style="margin:0">${[0.25, 0.5, 1].map((v) => `<button class="pill${v === 0.5 ? " on" : ""}" data-mospeed="${v}">${v}×</button>`).join("")}</span>
        <input type="range" id="mo-seek" min="0" max="${c.tick.length - 1}" value="0" style="flex:1;min-width:200px"><span id="mo-info" class="mono small"></span></div>
      <p class="muted small" style="margin-top:6px">Yellow ring: the player of the event${c.kind === "goal" ? "; dashed ring: the assist" : ""}. Flashes: a touch (white) or a kick (orange). The clip plays ${"3"} s before and after the moment, slowed down, and loops.</p></section>`;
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

// ---------- the clip ----------
function startClip() {
  stopClip();
  const c = mo.clip;
  if (!c || !c.tick) return;
  const A = mo.anim = { i: 0, playing: true, speed: 0.5, last: 0, raf: 0, hold: 0 };
  A.raf = requestAnimationFrame((t) => clipFrame(A, t));
}
function stopClip() { if (mo.anim) cancelAnimationFrame(mo.anim.raf); mo.anim = null; }
function clipFrame(A, ts) {
  if (mo.anim !== A) return;
  A.raf = requestAnimationFrame((t) => clipFrame(A, t));
  const c = mo.clip, n = c.tick.length, dt = A.last ? Math.min(0.1, (ts - A.last) / 1000) : 0;
  A.last = ts;
  if (A.playing) {
    if (A.i >= n - 1) { A.hold += dt; if (A.hold > 1.2) { A.i = 0; A.hold = 0; } } else A.i = Math.min(n - 1, A.i + dt * 30 * A.speed);
  }
  const i = Math.max(0, Math.min(n - 1, Math.floor(A.i)));
  const cv = $("#mo-cv"); if (!cv) return;
  const pd = c.pitch, W = cv.clientWidth, H = Math.round(W * (pd.out_y / pd.out_x)), dpr = window.devicePixelRatio || 1;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); cv.style.height = H + "px"; }
  const ctx = cv.getContext("2d"); ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  const s = W / (2 * pd.out_x), X = (x) => W / 2 + x * s, Y = (y) => H / 2 + y * s;
  ctx.fillStyle = "#5f7d4c"; ctx.fillRect(0, 0, W, H);
  ctx.fillStyle = "#6f8f5a"; ctx.fillRect(X(-pd.half_w), Y(-pd.half_h), 2 * pd.half_w * s, 2 * pd.half_h * s);
  ctx.strokeStyle = "rgba(230,245,225,.8)"; ctx.lineWidth = 2;
  ctx.strokeRect(X(-pd.half_w), Y(-pd.half_h), 2 * pd.half_w * s, 2 * pd.half_h * s);
  ctx.beginPath(); ctx.moveTo(X(0), Y(-pd.half_h)); ctx.lineTo(X(0), Y(pd.half_h)); ctx.stroke();
  ctx.beginPath(); ctx.arc(X(0), Y(0), 80 * s, 0, 2 * Math.PI); ctx.stroke();
  for (const sx of [-1, 1]) ctx.strokeRect(X(sx > 0 ? pd.half_w - pd.box_depth : -pd.half_w), Y(-pd.box_half), pd.box_depth * s, 2 * pd.box_half * s);
  ctx.lineWidth = 4; ctx.strokeStyle = "#fff";
  for (const gx of [-pd.half_w, pd.half_w]) { ctx.beginPath(); ctx.moveTo(X(gx), Y(-pd.goal_half)); ctx.lineTo(X(gx), Y(pd.goal_half)); ctx.stroke(); }
  const e = c.event, tick = c.tick[i], P = c.p[i];
  // the event's own marks: where it happened (and where the ball went, for passes)
  if (e.a) {
    ctx.strokeStyle = "rgba(255,214,10,.9)"; ctx.lineWidth = 2;
    if (e.b) { ctx.setLineDash([6, 5]); ctx.beginPath(); ctx.moveTo(X(e.a[0]), Y(e.a[1])); ctx.lineTo(X(e.b[0]), Y(e.b[1])); ctx.stroke(); ctx.setLineDash([]); }
    const x = X(e.a[0]), y = Y(e.a[1]); ctx.beginPath(); ctx.moveTo(x - 6, y - 6); ctx.lineTo(x + 6, y + 6); ctx.moveTo(x + 6, y - 6); ctx.lineTo(x - 6, y + 6); ctx.stroke();
  }
  c.players.forEach((pl, k) => {
    const x = X(P[2 * k]), y = Y(P[2 * k + 1]);
    disc(ctx, x, y, 15 * s, c.colors[pl.team], "rgba(0,0,0,.6)", 1.5);
    if (k === e.k) { ctx.beginPath(); ctx.arc(x, y, 15 * s + 5, 0, 2 * Math.PI); ctx.lineWidth = 3; ctx.strokeStyle = "#ffd60a"; ctx.stroke(); }
    if (c.kind === "goal" && k === e.assist) { ctx.setLineDash([4, 4]); ctx.beginPath(); ctx.arc(x, y, 15 * s + 5, 0, 2 * Math.PI); ctx.lineWidth = 2.5; ctx.strokeStyle = "#ffd60a"; ctx.stroke(); ctx.setLineDash([]); }
    for (const [tt, kk, kicked] of c.touches) {
      if (kk !== k || tick < tt || tick - tt > 8) continue;
      const a = 1 - (tick - tt) / 9;
      ctx.beginPath(); ctx.arc(x, y, 15 * s + 9, 0, 2 * Math.PI); ctx.lineWidth = 3; ctx.strokeStyle = kicked ? `rgba(255,140,40,${a})` : `rgba(255,255,255,${a})`; ctx.stroke();
    }
  });
  disc(ctx, X(c.b[i][0]), Y(c.b[i][1]), 10 * s, "#fff", "#000", 1.5);
  const near = Math.abs(tick - e.tick);
  ctx.fillStyle = "rgba(0,0,0,.55)"; ctx.fillRect(0, 0, W, 28);
  ctx.fillStyle = near <= 12 ? "#ffd60a" : "#fff"; ctx.font = "600 14px system-ui, sans-serif"; ctx.textAlign = "center";
  const sc = c.score[i];
  ctx.fillText(`${sc[0]} – ${sc[1]}     ${tick < e.tick ? "−" : "+"}${(Math.abs(tick - e.tick) / 60).toFixed(1)} s${near <= 12 ? "   ◆ the moment" : ""}`, W / 2, 19);
  const seek = $("#mo-seek"); if (seek && document.activeElement !== seek) seek.value = i;
  const info = $("#mo-info"); if (info) info.textContent = `${i + 1} / ${n}`;
  const pb = $("#mo-play"); if (pb) pb.textContent = A.playing ? "⏸ pause" : "▶ play";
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
