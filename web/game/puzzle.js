// The Game (web/game.js has the overview): puzzle mode.
import { $, G, api, dash, esc, fillArt, go, mount, pagedGrid, prefs, savePrefs, wireTabs } from "./core.js";
import { match, play, stopMatch } from "./match.js";
import { recToggle, seg } from "./quick.js";
import { ACC, FONT, clockText, roundRect, text } from "./render.js";

// ---------- puzzle: rounds of at most 1 minute from a random layout, random teams every round, until the session time is used ----------
// Every round: two random teams (any league), random sides, every player and the ball at random places (web/backend/session.py), over at
// the first goal. Points: you score first 3, nobody scores in 60 s 1, they score first 0. Recorded for the dataset when "Record my
// play" is on (one file per round, grouped by session on the Lab's Dataset page). Every finished round is also kept in the puzzle
// history (GET /api/game/puzzle, soccer/game/datadb.py puzzles), which feeds this page's numbers and its History section.
export const PZ_LENGTHS = [300, 600, 900];
export const PZ_BEST = "soccer.puzzleBest";
export const pzBest = () => { try { return JSON.parse(localStorage.getItem(PZ_BEST) || "{}"); } catch (e) { return {}; } };
export const pzPlayed = (pz) => pz.rounds.reduce((s, r) => s + r.secs, 0);
// the medals of a session, by its length: the points of bronze, silver and gold
export const MEDALS = { 300: [12, 17, 22], 600: [25, 35, 45], 900: [37, 52, 67] };
const MEDAL = ["", "bronze", "silver", "gold"];
export const medalOf = (total, pts) => MEDAL[(MEDALS[total] || []).filter((x) => pts >= x).length];
const medalSvg = (m, px = 44) => `<svg class="pz-medal ${m}" width="${px}" height="${px}" viewBox="0 0 44 44" role="img" aria-label="${m || "no"} medal">
  <path d="M13 2h7l4 13h-7zM31 2h-7l-4 13h7z" fill="var(--mi)" opacity=".85"/><circle cx="22" cy="27" r="15" fill="var(--mc)"/><circle cx="22" cy="27" r="11" fill="var(--mi)"/>
  <path d="M22 18.5l2.6 5.3 5.8.8-4.2 4.1 1 5.8-5.2-2.7-5.2 2.7 1-5.8-4.2-4.1 5.8-.8z" fill="var(--mc)"/></svg>`;
// what a score of a session still misses: "6 more for silver"
const nextMedal = (total, pts) => { const k = (MEDALS[total] || []).findIndex((x) => (pts ?? -1) < x); return k < 0 ? "" : `${MEDALS[total][k] - (pts || 0)} more for ${MEDAL[k + 1]}`; };
const day = (t) => { const d = new Date(t); return isNaN(d) ? "–" : d.toLocaleDateString(undefined, { day: "numeric", month: "short" }); };
const dots = (R) => `<span class="pz-dots" title="Green: you scored, grey: no goal, red: they scored">${R.map((r) => `<i class="${r.o}"></i>`).join("")}</span>`;
const sessionRow = (s) => `<div class="ds-row"><span class="n">${day(s.t)}</span><span class="n">${s.total ? s.total / 60 + " min" : ""}</span>${dots(s.rounds)}
  ${s.finished ? "" : "<small>stopped</small>"}${medalSvg(s.finished ? medalOf(s.total, s.pts) : "", 24)}<b class="p">${s.pts}</b></div>`;
const kpi = (v, l) => `<div><b>${v}</b><small>${l}</small></div>`;
const pct = (a, b) => (b ? Math.round((100 * a) / b) + "%" : "–");
const totalsHtml = (t) => `<div class="ds-kpis">${kpi(t.rounds, "Rounds")}${kpi(pct(t.w, t.rounds), "You scored")}${kpi(t.goal_secs != null ? t.goal_secs.toFixed(1) + " s" : "–", "Time to score")}${kpi(t.rounds ? (t.pts / t.rounds).toFixed(2) : "–", "Points a round")}</div>`;

// a random situation on a pitch, easing to another one every few seconds (it stands still with reduced motion); stops with its canvas
function situation(cv) {
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches, teams = G.cat.teams, rnd = (a, b) => a + Math.random() * (b - a);
  const layout = () => { const at = []; while (at.length < 11) { const p = [rnd(0.07, 0.93), rnd(0.1, 0.9)]; if (at.every((q) => Math.hypot((q[0] - p[0]) * 1.8, q[1] - p[1]) > 0.13)) at.push(p); } return at; };
  const sides = () => { const a = teams[Math.floor(Math.random() * teams.length)]; let b = a; for (let k = 0; k < 30 && (b === a || Draw.dist(Draw.rgb(a.colors[0]), Draw.rgb(b.colors[0])) < 0.35); k++) b = teams[Math.floor(Math.random() * teams.length)]; return [a, b]; };
  let from = layout(), to = from, kits = sides(), me = Math.floor(Math.random() * 5), t0 = performance.now();
  const draw = (now) => {
    if (!cv.isConnected) return;
    const dpr = devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
    if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
    if (!still && now - t0 > 4200) { from = to; to = layout(); kits = sides(); me = Math.floor(Math.random() * 5); t0 = now; }
    const x = cv.getContext("2d"), k = Math.min(1, (now - t0) / 900), e = 1 - Math.pow(1 - k, 3);
    x.setTransform(dpr, 0, 0, dpr, 0, 0);
    const n = 12;
    for (let i = 0; i < n; i++) { x.fillStyle = i % 2 ? "#284631" : "#24402c"; x.fillRect((i * W) / n, 0, W / n + 1, H); }
    const m = 14, bw = W * 0.12, bh = H * 0.56, R = Math.max(11, Math.min(W, H) * 0.042);
    x.strokeStyle = "rgba(255,255,255,.3)"; x.lineWidth = 2;
    x.strokeRect(m, m, W - 2 * m, H - 2 * m);
    x.beginPath(); x.moveTo(W / 2, m); x.lineTo(W / 2, H - m); x.moveTo(W / 2 + H * 0.16, H / 2); x.arc(W / 2, H / 2, H * 0.16, 0, 7); x.stroke();
    x.strokeRect(m, (H - bh) / 2, bw, bh); x.strokeRect(W - m - bw, (H - bh) / 2, bw, bh);
    x.fillStyle = "rgba(255,255,255,.75)"; x.fillRect(m - 4, H * 0.38, 5, H * 0.24); x.fillRect(W - m - 1, H * 0.38, 5, H * 0.24);
    const at = to.map((p, i) => [(from[i][0] + (p[0] - from[i][0]) * e) * W, (from[i][1] + (p[1] - from[i][1]) * e) * H]);
    at.slice(0, 10).forEach(([px, py], i) => {
      const c = kits[i < 5 ? 0 : 1];
      x.fillStyle = "rgba(0,0,0,.28)"; x.beginPath(); x.ellipse(px, py + R * 0.75, R, R * 0.5, 0, 0, 7); x.fill();
      Draw.kit(x, px, py, R, "#" + c.colors[0], "#" + c.colors[1], c.kit);
      x.lineWidth = i === me ? 3.5 : 1.5; x.strokeStyle = i === me ? "#ffd54a" : "rgba(0,0,0,.55)"; x.beginPath(); x.arc(px, py, R + (i === me ? 3 : 0), 0, 7); x.stroke();
    });
    const [bx, by] = at[10];
    x.fillStyle = "#fff"; x.strokeStyle = "#111"; x.lineWidth = 1.5; x.beginPath(); x.arc(bx, by, R * 0.48, 0, 7); x.fill(); x.stroke();
    if (!still) requestAnimationFrame(draw);
  };
  requestAnimationFrame(draw);
  if (still) new ResizeObserver(() => draw(performance.now())).observe(cv);
}

export async function puzzlePage(section) {
  const pz = G.pz;
  if (pz && pz.done) return puzzleSummary(pz);
  const hist = section === "history";
  const st = { control: Math.min(1, prefs.pzControl ?? 0), len: Math.max(0, Math.min(2, prefs.pzLen ?? 1)) };
  let best = pzBest();
  const v = mount(dash("Puzzle", hist ? `<section class="gp-card"><h2>All your rounds</h2><div id="pz-totals"></div></section>
        <section class="gp-card"><h2>Sessions</h2><div class="ds-grow pz-last" id="pz-list"></div><div id="pz-foot"></div></section>`
    : `<div class="ds-col"><div class="pz-pitch ds-grow"><canvas aria-hidden="true"></canvas>
          <div class="pz-rules"><span><b style="--c:var(--g-good)">3</b>You score first</span><span><b style="--c:#cfd6e0">1</b>No goal in 60 s</span><span><b style="--c:var(--g-bad)">0</b>They score first</span></div></div>
          <div class="pz-modes" id="pz-modes" role="radiogroup" aria-label="Session"></div></div>
        <div class="ds-col"><section class="gp-card" id="pz-all"><h2>All your rounds</h2><div id="pz-totals"></div></section>
          <section class="gp-card ds-grow"><h2>Last sessions<span class="sp"></span><a class="pl-link" href="#/game/puzzle/history">All</a></h2><div class="ds-grow pz-last" id="pz-list"></div></section>
          <div class="pz-set" id="pz-set"></div><button type="button" class="ks-go pz-go" id="pz-go">Start</button></div>`,
    { tabs: ["Play", "History"], tab: hist ? 1 : 0, cls: "pz", keys: hist ? [["← →", "page"], ["Esc", "menu"]] : [["← →", "length"], ["Enter", "start"], ["Esc", "menu"]] }));
  $(".ds-body", v).classList.add(hist ? "pz-hist" : "pz-play");
  wireTabs(v, (i) => go("#/game/puzzle" + (i ? "/history" : "")));
  const modes = () => {
    const box = $("#pz-modes", v);
    if (!box) return;
    box.innerHTML = PZ_LENGTHS.map((l, i) => { const b = best[l], next = nextMedal(l, b);
      return `<button type="button" role="radio" aria-checked="${i === st.len}" class="pz-mode${i === st.len ? " on" : ""}" data-i="${i}" title="Bronze ${MEDALS[l][0]}, silver ${MEDALS[l][1]}, gold ${MEDALS[l][2]} points">${medalSvg(b != null ? medalOf(l, b) : "")}
        <span><b>${l / 60} min</b><small>${b != null ? `Best ${b}` : "Not played yet"}${next ? " · " + next : ""}</small></span></button>`; }).join("");
    for (const b of box.children) { b.onmousedown = (e) => e.preventDefault(); b.onclick = () => pick(Number(b.dataset.i)); }
  };
  const pick = (i) => { st.len = Math.max(0, Math.min(2, i)); prefs.pzLen = st.len; savePrefs(); modes(); };
  const start = () => {
    G.pz = { id: Date.now().toString(36) + Math.random().toString(36).slice(2, 6), total: PZ_LENGTHS[st.len], control: ["single", "team"][st.control], rounds: [], done: false };
    nextRound();
  };
  let list = null;
  if (!hist) {
    modes();
    situation($(".pz-pitch canvas", v));
    $("#pz-set", v).append(seg("You control", ["One player", "The team"], st.control, (i) => { st.control = i; prefs.pzControl = i; savePrefs(); }).el, recToggle());
    $("#pz-go", v).onclick = start;
  }
  G.padHints = { lr: hist ? "page" : "length" };
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    const d = e.key === "ArrowLeft" ? -1 : e.key === "ArrowRight" ? 1 : 0;
    if (e.key === "Escape") go("#/game");
    else if (d && hist) { e.preventDefault(); list?.turn(d); }
    else if (d) { e.preventDefault(); pick(st.len + d); }
    else if (!hist && e.key === "Enter" && document.activeElement?.tagName !== "BUTTON" && document.activeElement?.tagName !== "A") { e.preventDefault(); start(); }
  };
  let h;
  try { h = await api("/api/game/puzzle"); }
  catch (e) { h = { error: e.message, sessions: [], best: {}, totals: { rounds: 0 } }; }
  if (!v.isConnected || !$("#pz-list", v)) return;
  for (const l of PZ_LENGTHS) if (h.best[l] != null) best[l] = Math.max(best[l] ?? 0, h.best[l]);    // a best from another browser, or from before this one was cleared
  modes();
  const t = h.totals, full = (o) => h.sessions.filter((s) => s.finished && medalOf(s.total, s.pts) === o).length;
  $("#pz-totals", v).innerHTML = totalsHtml(t) + (hist && t.rounds ? `<div class="pz-more"><div class="pz-bar" role="img" aria-label="${t.w} scored, ${t.d} without a goal, ${t.l} conceded"><i style="--c:var(--g-good);flex:${t.w}"></i><i style="--c:#5b6577;flex:${t.d}"></i><i style="--c:var(--g-bad);flex:${t.l}"></i></div>
      <div class="pl-kv"><span>You scored first</span><b>${t.w}</b></div><div class="pl-kv"><span>No goal</span><b>${t.d}</b></div><div class="pl-kv"><span>They scored first</span><b>${t.l}</b></div>
      <div class="pl-kv"><span>Fastest goal</span><b>${t.fastest != null ? t.fastest.toFixed(1) + " s" : "–"}</b></div></div>
      <div class="pz-tally">${["gold", "silver", "bronze"].map((m) => `<span>${medalSvg(m, 40)}<b>${full(m)}</b></span>`).join("")}</div>` : "");
  const host = $("#pz-list", v);
  if (!h.sessions.length) { host.innerHTML = `<div class="ds-empty">${h.error ? "Could not read your sessions: " + esc(h.error) : "No session yet"}</div>`; return; }
  const draw = (xs) => { host.innerHTML = xs.map(sessionRow).join(""); };
  const foot = hist ? $("#pz-foot", v) : document.createElement("div");
  list = pagedGrid(host, foot, draw, { row: 38 });
  list.set(h.sessions);
}
export function nextRound() {
  const pz = G.pz, all = G.cat.teams;
  const a = Math.floor(Math.random() * all.length); let b = Math.floor(Math.random() * (all.length - 1)); if (b >= a) b += 1;
  const setup = { home: all[a].id, away: all[b].id, pitch: "arena", size: 5, duration: 60, seed: Math.floor(Math.random() * 2147483647), control: pz.control,
    human_team: Math.random() < 0.5 ? 0 : 1, allow_draw: true, player: "random", record: prefs.record, session: pz.id, round: pz.rounds.length + 1, length: pz.total };
  const p = { setup, puzzle: Math.floor(Math.random() * 2147483647), session: pz, done: (res) => roundOver(res, setup), quit: () => { pz.done = true; pz.quit = true; finishPuzzle(); } };
  if (location.hash === "#/game/match") { stopMatch(); G.pending = p; match(p); }
  else play(p);
}
export function roundOver(res, setup) {
  const pz = G.pz; if (!pz || pz.done) return;
  const h = setup.human_team, gf = res.scores[h], ga = res.scores[1 - h], goal = res.puzzle?.end === "goal";
  const outcome = goal ? (gf > ga ? "W" : "L") : "D";
  pz.rounds.push({ home: setup.home, away: setup.away, h, gf, ga, outcome, secs: Math.min(60, res.puzzle?.seconds ?? 60), pts: { W: 3, D: 1, L: 0 }[outcome] });
  if (pzPlayed(pz) >= pz.total) { pz.done = true; finishPuzzle(); } else nextRound();
}
export function finishPuzzle() {
  const pz = G.pz;
  if (!pz.quit) { const best = pzBest(), score = pz.rounds.reduce((s, r) => s + r.pts, 0); if (best[pz.total] == null || score > best[pz.total]) { best[pz.total] = score; pz.newBest = true; try { localStorage.setItem(PZ_BEST, JSON.stringify(best)); } catch (e) {} } }
  stopMatch();
  G.pending = null;
  if (location.hash === "#/game/puzzle") puzzlePage(); else go("#/game/puzzle");
}
export function puzzleSummary(pz) {
  const R = pz.rounds, score = R.reduce((s, r) => s + r.pts, 0), n = R.length, wins = R.filter((r) => r.outcome === "W");
  const medal = pz.quit ? "" : medalOf(pz.total, score), next = nextMedal(pz.total, score), team = (id) => G.byId[id] || { id, name: id };
  const WORD = { W: "You scored", L: "They scored", D: "No goal" }, COL = { W: "var(--g-good)", L: "var(--g-bad)", D: "var(--g-muted)" };
  const v = mount(dash("Puzzle", `<section class="gp-card pz-final">${medalSvg(medal, 120)}<div class="pz-score">${score}</div>
        <b>${pz.quit ? "Stopped early" : medal ? medal[0].toUpperCase() + medal.slice(1) + " medal" : "No medal"}${pz.newBest ? ' <span class="you-pill">New best</span>' : ""}</b>
        <span class="g-caption">${pz.total / 60} min${pz.quit || !next ? "" : " · " + next}</span>
        <div class="ds-kpis">${kpi(n, "Rounds")}${kpi(pct(wins.length, n), "You scored")}${kpi(wins.length ? (wins.reduce((s, r) => s + r.secs, 0) / wins.length).toFixed(1) + " s" : "–", "Time to score")}${kpi(n ? (score / n).toFixed(2) : "–", "Points a round")}</div>
        <div class="pz-acts"><button type="button" class="ks-btn2" id="pz-menu">Puzzle</button><button type="button" class="ks-go" id="pz-again">Play again</button></div></section>
      <section class="gp-card"><h2>Rounds</h2><div class="ds-grow" id="pz-rounds"></div><div id="pz-foot"></div></section>`, { keys: [["Enter", "play again"], ["← →", "page"], ["Esc", "back"]], back: ["#/game", "Menu"], cls: "pz" }));
  $(".ds-body", v).classList.add("pz-end");
  const host = $("#pz-rounds", v);
  const list = pagedGrid(host, $("#pz-foot", v), (xs) => {
    host.innerHTML = xs.map(([r, i]) => { const me = team(r.h === 0 ? r.home : r.away), them = team(r.h === 0 ? r.away : r.home);
      return `<div class="ds-row"><span class="n">${i + 1}</span>${Draw.logoTag(me.id, 24)}<span class="t">${esc(me.name)}</span><small>vs</small>${Draw.logoTag(them.id, 24)}<span class="t">${esc(them.name)}</span>
        <span style="width:96px;color:${COL[r.outcome]}">${WORD[r.outcome]}</span><small style="width:52px;text-align:right">${r.secs.toFixed(1)} s</small><b style="width:30px;text-align:right">+${r.pts}</b></div>`; }).join("") || '<div class="ds-empty">No round finished</div>';
    fillArt(host);
  }, { row: 34 });
  list.set(R.map((r, i) => [r, i]));
  const leave = () => { G.pz = null; puzzlePage(); };
  $("#pz-menu", v).onclick = leave;
  $("#pz-again", v).onclick = () => { const t = pz.total, c = pz.control; G.pz = { id: Date.now().toString(36) + Math.random().toString(36).slice(2, 6), total: t, control: c, rounds: [], done: false }; nextRound(); };
  $(".ds-back", v).onclick = () => { G.pz = null; };
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    if (e.key === "Enter" && document.activeElement?.tagName !== "BUTTON") { e.preventDefault(); $("#pz-again", v).click(); }
    else if (e.key === "Escape") leave();
    else if (e.key === "ArrowLeft" || e.key === "ArrowRight") list.turn(e.key === "ArrowLeft" ? -1 : 1);
  };
}
export function drawPuzzleHud(ctx, M, f, W, H, intro) {
  const n = M.p.session.rounds.length + 1;
  drawPuzzleCard(ctx, M, f, W);
  if (intro > 0) {
    const a = Math.min(1, intro / 20);
    ctx.fillStyle = `rgba(0,0,0,${0.45 * a})`; ctx.fillRect(0, H / 2 - 190, W, 96);
    text(ctx, `ROUND ${n}`, 0, H / 2 - 132, "c", W, 46, `rgba(255,255,255,${a})`, 6, `rgba(0,0,0,${a})`);
    text(ctx, M.meta.control === 1 ? "GET READY - FIND YOUR PLAYER" : "GET READY", 0, H / 2 - 104, "c", W, 18, Draw.css(ACC, a));
  }
  if (M.result) {
    const h = M.meta.human_team, sc = M.result.scores, goal = M.result.puzzle?.end === "goal";
    const [msg, col] = !goal ? ["TIME UP - NO GOAL   +1", "#fff"] : sc[h] > sc[1 - h] ? ["YOU SCORED   +3", "#46c98d"] : ["THEY SCORED   +0", "#ef6a5b"];
    ctx.fillStyle = "rgba(0,0,0,0.6)"; ctx.fillRect(0, H - 120, W, 64);
    text(ctx, msg, 0, H - 76, "c", W, 34, col);
  }
}

// the puzzle card, top right, one row as tall as the scorebug: ROUND n | one dot per round played | points | session time left
// (a thin bar along its bottom edge fills as the session goes)
export function drawPuzzleCard(ctx, M, f, W) {
  const pz = M.p.session, R = pz.rounds, n = R.length + 1, pts = R.reduce((s, r) => s + r.pts, 0);
  const left = Math.max(0, pz.total - pzPlayed(pz) - (60 - f.tl)), used = Math.min(1, 1 - left / pz.total), low = left < 30;
  const h = 38, pad = 12, y0 = 14, MUTED = "#8d98ab", step = 12, r = 4, MAXD = 8;
  const round = `ROUND ${n}`, clock = clockText(left), shown = R.slice(-MAXD);
  ctx.font = FONT(15, 700); const rw = ctx.measureText(round).width;
  ctx.font = FONT(20, 800); const pw = ctx.measureText(String(pts)).width;
  ctx.font = FONT(11, 700); const uw = ctx.measureText("PTS").width;
  ctx.font = FONT(15, 700); const kw = ctx.measureText(clock).width;
  const segR = rw + 2 * pad, segD = (shown.length + 1) * step - (step - 2 * r) + 2 * pad - 2, segP = pw + 5 + uw + 2 * pad, segK = kw + 2 * pad;
  const w = segR + segD + segP + segK, x0 = W - 16 - w;
  ctx.save();
  ctx.shadowColor = "rgba(0,0,0,0.35)"; ctx.shadowBlur = 14; ctx.shadowOffsetY = 4;
  roundRect(ctx, x0, y0, w, h, 9, "#12161d");
  ctx.restore();
  ctx.save(); ctx.beginPath(); ctx.roundRect(x0, y0, w, h, 9); ctx.clip();
  let x = x0;
  text(ctx, round, x, y0 + 25, "c", segR, 15, "#fff", 0, "", 700); x += segR;
  // dots: green = you scored, grey = no goal, red = they scored; the current round hollow (the newest MAXD rounds)
  const col = { W: "#46c98d", D: "#5b6577", L: "#ef6a5b" }, cy = y0 + h / 2 - 1;
  let dx = x + pad - 1 + r;
  for (const rd of shown) { ctx.beginPath(); ctx.arc(dx, cy, r, 0, 2 * Math.PI); ctx.fillStyle = col[rd.outcome]; ctx.fill(); dx += step; }
  const pulse = 0.55 + 0.45 * Math.abs(Math.sin(performance.now() / 400));
  ctx.beginPath(); ctx.arc(dx, cy, r - 0.75, 0, 2 * Math.PI); ctx.lineWidth = 1.5; ctx.strokeStyle = Draw.css(ACC, pulse); ctx.stroke();
  x += segD;
  ctx.fillStyle = "#0b0e13"; ctx.fillRect(x, y0, segP, h);
  text(ctx, String(pts), x + pad, y0 + 27, "l", 0, 20, "#ffd54a", 0, "", 800);
  text(ctx, "PTS", x + pad + pw + 5, y0 + 26, "l", 0, 11, MUTED, 0, "", 700); x += segP;
  ctx.fillStyle = low ? "#ef6a5b" : "#ffd54a"; ctx.fillRect(x, y0, segK, h);
  text(ctx, clock, x, y0 + 25, "c", segK, 15, "#12161d", 0, "", 700);
  // session progress along the bottom edge
  ctx.fillStyle = "rgba(255,255,255,0.08)"; ctx.fillRect(x0, y0 + h - 3, w, 3);
  ctx.fillStyle = low ? "#ef6a5b" : "#ffd54a"; ctx.fillRect(x0, y0 + h - 3, w * used, 3);
  ctx.restore();
  M.pzCard = { x: x0, y: y0, w, h };
}
