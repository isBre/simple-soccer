// The Game (web/game.js has the overview): drawing the match on the canvas (camera, pitch, players, scorebug, goal banner, sounds).
import { $, G, gfx } from "./core.js";
import { BALLS, TONES } from "./looks.js";
import { humanColor, match, play, syncOverlay } from "./match.js";
import { drawPuzzleHud } from "./puzzle.js";

// the camera uses the whole window (no HUD strip); TOP = just below the scorebug (the off-screen marker stays under it)
export const BASE_W = 1280, BASE_H = 720, TOP = 64, CAM_ZOOM = 1.15, CAM_SMOOTH = 0.08, INTRO = 130, INTRO_FROM = 0.86;
export const CAMERAS = { close: 1.4, normal: CAM_ZOOM, far: "fit" };       // the Camera option (gfx().camera)
export let FAMILY = "";
export const FONT = (px, wt = 400) => { if (!FAMILY) FAMILY = getComputedStyle(document.documentElement).getPropertyValue("--g-font").trim() || "sans-serif"; return `${wt} ${px}px ${FAMILY}`; };
export const ACC = [1, 213 / 255, 74 / 255];
// text at (x, y) = baseline start; align c / r inside [x, x + w]
export function text(ctx, s, x, y, align, w, px, color, outline = 0, outCol = "rgba(0,0,0,0.9)", wt = 400) {
  ctx.font = FONT(px, wt); ctx.textBaseline = "alphabetic";
  let tx = x;
  if (align === "c") { ctx.textAlign = "center"; tx = x + w / 2; } else if (align === "r") { ctx.textAlign = "right"; tx = x + w; } else ctx.textAlign = "left";
  if (outline) { ctx.lineJoin = "round"; ctx.lineWidth = outline; ctx.strokeStyle = outCol; ctx.strokeText(s, tx, y); }
  ctx.fillStyle = color; ctx.fillText(s, tx, y);
}
export const clockText = (s) => { s = Math.max(0, Math.floor(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };

export function onGoal(M, ev) {
  const m = M.meta; if (!m) return;
  const team = ev.team, col = Draw.lightened(m.kits[team][0], 0.15);
  M.goal = { name: m.teams[team].name.toUpperCase(), scorer: ev.scorer_name, own: ev.own, col };
  M.parts = [];
  if (!gfx().effects) return;                                // Goal effects off: the GOAL banner without confetti
  const W = M.size ? M.size[0] : BASE_W, H = M.size ? M.size[1] : BASE_H, cx = W / 2, cy = H / 2 + 5;
  const pal = [ACC, [1, 1, 1], col, Draw.lightened(col, 0.4)];
  const R = (a, b) => a + Math.random() * (b - a);
  for (let i = 0; i < 120; i++) {
    const a = Math.random() * 2 * Math.PI, sp = R(3, 16);
    M.parts.push({ x: cx + R(-120, 120), y: cy, vx: Math.cos(a) * sp * 1.4, vy: Math.sin(a) * sp * 0.8 - 3, life: Math.floor(R(70, 151)), age: 0, col: pal[i % 4], sz: R(3, 7), rot: Math.random() * 6.283, spin: R(-0.4, 0.4), grav: 0.22, kind: 0 });
  }
  for (let i = 0; i < 70; i++)
    M.parts.push({ x: R(0, W), y: -R(10, 400), vx: R(-1, 1), vy: R(2, 4.5), life: Math.floor(R(120, 191)), age: 0, col: pal[i % 4], sz: R(4, 8), rot: Math.random() * 6.283, spin: R(-0.2, 0.2), grav: 0, kind: 0 });
}
// the sounds of a new frame d, from what changed since the frames before it (web/sound.js makes them)
export function sfx(M, d) {
  const m = M.meta, fr = M.frames, a = fr[fr.length - 1], z = fr[fr.length - 2];
  if (!m || !a || d.t < a.t) return;                                                  // (the tick stands still during the kickoff intro)
  const P = m.pitch, pan = d.b[0] / (P.out_x || P.half_w) * 0.7, now = performance.now(), mine = (t) => m.control === 0 || t === m.human_team;
  if (a.in > 0 && !d.in && d.st === 0) Sound.whistle(Sound.WHISTLE.kickoff);          // every kickoff's intro is over: play
  if (!a.ot && d.ot) Sound.whistle(Sound.WHISTLE.overtime);
  if (a.st !== 1 && d.st === 1) { Sound.goal(mine(d.gt)); Sound.bounce("net", 0.8, pan); M.shot = null; M.bounceAt = now; }
  if (a.st !== 2 && d.st === 2) { Sound.whistle(Sound.WHISTLE.fulltime); setTimeout(() => G.match === M && Sound.fulltime(), 1300); }
  if (d.st === 2 || d.in) return;
  // the crowd: louder as the ball nears either goal, more so in front of it and when it moves fast
  if (d.st === 0 && !(d.t % 6)) {
    const near = Math.max(0, (Math.abs(d.b[0]) / P.half_w - 0.4) / 0.6), central = Math.abs(d.b[1]) < P.goal_half * 2.5 ? 1 : 0.6;
    const speed = Math.min(1, Math.hypot(d.b[0] - a.b[0], d.b[1] - a.b[1]) / (M.speed || 1) / 8);
    Sound.hype(Math.pow(near, 1.4) * central * (0.75 + 0.25 * speed));
  }
  // a kick: a player's "kick used" flag (it is set only when the kick reached the ball) goes on
  let kicked = false;
  for (let i = 0; i < d.h.length && !kicked; i++) if ((d.h[i] & 4) && !(a.h[i] & 4)) {
    const v = Math.hypot(d.b[0] - a.b[0], d.b[1] - a.b[1]) / (M.speed || 1), s = Math.min(1, Math.max(0.3, v / 7));
    Sound.kick(s * (d.h[i] & 1 ? 1 : 0.8), pan); kicked = true;
    // a shot: fast, towards the goal the player attacks, from the half nearer it (for an "ooh" if it misses)
    const goalX = Math.sign(d.b[0] - a.b[0]) * P.half_w;
    if (v > 5 && Math.abs(d.b[0]) > P.half_w * 0.3 && Math.sign(d.b[0]) === Math.sign(goalX)) M.shot = { at: now, x: goalX };
  }
  if (M.shot && now - M.shot.at > 2500) M.shot = null;
  if (M.speed !== 1) return;
  // two players of different teams run into each other fighting for the ball (hard enough to hear; at most one in 0.6 s)
  if (now - (M.tackleAt || 0) > 600 && d.p.length === a.p.length) {
    const n = d.p.length / 2, pl = m.players;
    pairs: for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
      if (pl[i].team === pl[j].team) continue;
      const r = pl[i].r + pl[j].r + 1.5;
      const dd = Math.hypot(d.p[2 * i] - d.p[2 * j], d.p[2 * i + 1] - d.p[2 * j + 1]), da = Math.hypot(a.p[2 * i] - a.p[2 * j], a.p[2 * i + 1] - a.p[2 * j + 1]);
      if (dd < r && da >= r && da - dd > 1.5 && Math.min(Math.hypot(d.p[2 * i] - d.b[0], d.p[2 * i + 1] - d.b[1]), Math.hypot(d.p[2 * j] - d.b[0], d.p[2 * j + 1] - d.b[1])) < 1.6 * r) {
        M.tackleAt = now; Sound.tackle(Math.min(1, (da - dd) / 3), d.p[2 * i] / (P.out_x || P.half_w) * 0.7);
        break pairs;
      }
    }
  }
  // the ball changed direction without a kick: off a post, the boards, the net or a player
  if (kicked || !z || now - (M.bounceAt || 0) < 90) return;
  const v1 = [a.b[0] - z.b[0], a.b[1] - z.b[1]], v2 = [d.b[0] - a.b[0], d.b[1] - a.b[1]], s1 = Math.hypot(...v1);
  if (s1 < 1.2 || Math.hypot(...v2) > 40 || !((v1[0] * v2[0] < 0 && Math.abs(v1[0]) > 0.8) || (v1[1] * v2[1] < 0 && Math.abs(v1[1]) > 0.8))) return;
  const br = m.ball_r, [bx, by] = a.b;
  const post = P.statics.some(([sx, sy, sr]) => Math.hypot(bx - sx, by - sy) < sr + br + 6);
  const net = !post && Math.abs(bx) > P.half_w && Math.abs(by) < P.goal_half + br;
  const wall = Math.abs(by) > P.half_h - br - 6 || Math.abs(bx) > P.half_w - br - 6;
  M.bounceAt = now;
  Sound.bounce(post ? "post" : net ? "net" : wall ? "wall" : "body", Math.min(1, s1 / 6), pan);
  // a near miss or a save: an "ooh" (a moment later, and not if it went in after all)
  const nearGoal = Math.abs(bx) > P.half_w * 0.7 && Math.abs(by) < P.goal_half * 2.5;
  if (!net && nearGoal && (post || (M.shot && s1 > 3.5 && Math.sign(bx) === Math.sign(M.shot.x)))) {
    const save = !post && !wall;
    M.shot = null;
    setTimeout(() => {
      const f = M.frames[M.frames.length - 1];
      if (G.match !== M || !f || f.st !== 0) return;
      Sound.ooh(post ? 1 : 0.75);
      if (save) Sound.applause(2, 0.45, 0.5);
    }, 160);
  }
}
export function stepParticles(M, f) {
  const P = M.parts;
  for (let i = P.length - 1; i >= 0; i--) {
    const q = P[i]; q.age += 1;
    if (q.age >= q.life) { P.splice(i, 1); continue; }
    q.x += q.vx; q.y += q.vy; q.vx *= 0.975; q.vy = q.vy * 0.985 + q.grav; q.rot += q.spin;
  }
  if (f && f.st === 1 && gfx().effects) {                   // sparks out of the banner edges while the word is on screen
    const age = f.gp - f.gtm;
    if (age > 8 && age < 70 && age % 2 === 0)
      for (const sgn of [-1, 1]) P.push({ x: M.size[0] / 2 + sgn * (60 + Math.random() * 200), y: M.size[1] / 2 + 5, vx: sgn * (1 + Math.random() * 4), vy: -7 + Math.random() * 5,
        life: Math.floor(30 + Math.random() * 26), age: 0, col: ACC, sz: 2 + Math.random() * 2, rot: 0, spin: 0, grav: 0.25, kind: 1 });
  }
}
export function drawParticles(ctx, M) {
  for (const q of M.parts) {
    const a = Math.max(0, Math.min(1, 1 - q.age / q.life)), col = Draw.css(q.col, Math.min(1, a * 2));
    ctx.fillStyle = col;
    if (q.kind === 1) { ctx.beginPath(); ctx.arc(q.x, q.y, q.sz * a + 0.5, 0, 2 * Math.PI); ctx.fill(); }
    else { ctx.save(); ctx.translate(q.x, q.y); ctx.rotate(q.rot); ctx.scale(1, Math.abs(Math.cos(q.rot * 0.7)) * 0.8 + 0.2); ctx.fillRect(-q.sz, -q.sz * 0.5, q.sz * 2, q.sz); ctx.restore(); }
  }
}

// M.viewer (the Lab's Replays page and its card on Now, web/lab/replays.js): no one plays, so no overlays; M.zoom "fit" shows the whole
// pitch, a number zooms the camera that much (instead of CAM_ZOOM), M.delay = how far behind the newest frame to draw (the Lab's replays have 30 frames/s), M.noHud = no scorebug (a small card),
// M.waitText = what to say before the first frame, M.overlay(ctx, m, a, b, L, f) = extra marks drawn on the pitch over the players
// (world coordinates; the Lab's Moments page rings the player of the event it asks about)
export function drawMatch(M, ts) {
  const cv = M.cv, dpr = window.devicePixelRatio || 1, cw = cv.clientWidth, ch = cv.clientHeight;
  if (cv.width !== Math.round(cw * dpr) || cv.height !== Math.round(ch * dpr)) { cv.width = Math.round(cw * dpr); cv.height = Math.round(ch * dpr); }
  const u = Math.min(cw / BASE_W, ch / BASE_H), W = cw / u, H = ch / u;     // a 1280x720 base, extended
  M.size = [W, H];
  const ctx = cv.getContext("2d");
  ctx.setTransform(dpr * u, 0, 0, dpr * u, 0, 0);
  ctx.fillStyle = "#0b0e13"; ctx.fillRect(0, 0, W, H);
  const m = M.meta, fr = M.frames;
  if (!m || !fr.length) {
    if (!M.error) text(ctx, M.waitText || "Starting the match…", 0, H / 2, "c", W, 22, "#8d98ab");
    if (!M.viewer) syncOverlay(M, null);
    return;
  }
  // positions: interpolated between the two frames around (now - one tick), so the 60 Hz stream looks smooth at any refresh rate
  const rt = performance.now() - (M.delay || 20);
  let a = fr[fr.length - 1], b = a, k = 0;
  for (let i = fr.length - 1; i > 0; i--) if (fr[i - 1].at <= rt) { a = fr[i - 1]; b = fr[i]; k = Math.min(1, Math.max(0, (rt - a.at) / Math.max(b.at - a.at, 1))); break; }
  if (b.t < a.t || a.p.length !== b.p.length) { a = b; k = 0; }
  const L = (x, y) => x + (y - x) * k, f = b;
  // particles and camera move at the game's 60 Hz
  const dt = M.lastStep ? Math.min(0.25, (ts - M.lastStep) / 1000) : 0; M.lastStep = ts;
  if (!M.paused) { M.partAcc += dt * 60; while (M.partAcc >= 1) { M.partAcc -= 1; stepParticles(M, f); } }
  const intro = f.in || 0;
  const zoomMul = intro > 0 ? (() => { const q = 1 - intro / INTRO; return INTRO_FROM + (1 - INTRO_FROM) * (1 - Math.pow(1 - q, 3)); })() : 1;
  const P = m.pitch, fit = Math.min(W / (2 * P.out_x + 16), H / (2 * P.out_y + 8));
  const zs = M.viewer ? M.zoom : CAMERAS[gfx().camera] ?? CAM_ZOOM;      // the Lab sets its own; a match follows the Camera option
  const zoom = (zs === "fit" ? fit : zs > 0 ? zs : CAM_ZOOM) * zoomMul;
  const ball = [L(a.b[0], b.b[0]), L(a.b[1], b.b[1])];
  if (!M.cam || intro > 0) M.cam = ball.slice();
  else if (!M.paused) { const s = 1 - Math.pow(1 - CAM_SMOOTH, dt * 60); M.cam[0] += (ball[0] - M.cam[0]) * s; M.cam[1] += (ball[1] - M.cam[1]) * s; }
  const centre = [W / 2, H / 2], half = [W / 2 / zoom, H / 2 / zoom], bound = [P.out_x + 8, P.out_y + 4];
  const cam = [half[0] >= bound[0] ? 0 : Math.max(-bound[0] + half[0], Math.min(bound[0] - half[0], M.cam[0])),
    half[1] >= bound[1] ? 0 : Math.max(-bound[1] + half[1], Math.min(bound[1] - half[1], M.cam[1]))];
  ctx.save();
  ctx.translate(centre[0] - cam[0] * zoom, centre[1] - cam[1] * zoom); ctx.scale(zoom, zoom);
  drawPitch(ctx, m);
  drawCalls(ctx, M, m, a, b, L, f);
  drawPlayers(ctx, M, m, a, b, L, f);
  drawNets(ctx, m);
  if (M.overlay) M.overlay(ctx, m, a, b, L, f);
  ctx.restore();
  for (const me of M.mes) drawOffscreen(ctx, M, m, [centre[0] + (me.x - cam[0]) * zoom, centre[1] + (me.y - cam[1]) * zoom], W, H, me);
  if (!M.noHud) drawHud(ctx, M, m, f, W, H, intro);
  if (!M.viewer) syncOverlay(M, f);
}
export function drawPitch(ctx, m) {
  const P = m.pitch, hw = P.half_w, hh = P.half_h, C = Draw.css;
  ctx.fillStyle = C(Draw.darkened(P.cOuter, 0.25)); ctx.fillRect(-2000, -1200, 4000, 2400);
  ctx.fillStyle = C(P.cOuter); ctx.fillRect(-P.out_x, -P.out_y, 2 * P.out_x, 2 * P.out_y);
  ctx.fillStyle = C(P.cPitch); ctx.fillRect(-hw, -hh, 2 * hw, 2 * hh);
  const look = m.look || { tone: "standard", mow: "vertical" }, tone = TONES[look.tone] || TONES.standard;
  if (P.stripes > 0) {                                        // the mowing pattern (web/game/looks.js MOWS)
    ctx.fillStyle = C(Draw.darkened(P.cPitch, 0.07));
    const cols = look.mow === "wide" ? Math.max(2, Math.round(P.stripes / 2)) : P.stripes, cw = (2 * hw) / cols;
    const rows = Math.max(4, Math.round((P.stripes * hh) / hw)), rh = (2 * hh) / rows;
    if (look.mow === "horizontal") { for (let j = 0; j < rows; j += 2) ctx.fillRect(-hw, -hh + j * rh, 2 * hw, rh + 0.4); }
    else if (look.mow === "checker") { for (let i = 0; i < cols; i++) for (let j = 0; j < rows; j++) if ((i + j) % 2 === 0) ctx.fillRect(-hw + i * cw, -hh + j * rh, cw + 0.4, rh + 0.4); }
    else for (let i = 0; i < cols; i += 2) ctx.fillRect(-hw + i * cw, -hh, cw + 0.4, 2 * hh);
  }
  if (tone.patches) {                                         // worn grass: lighter, greyer patches in both goalmouths and the middle
    const worn = Draw.lightened(sat0(P.cPitch), 0.18);
    for (const [x, rad] of [[-hw + P.goal_half * 0.6, P.goal_half * 1.3], [hw - P.goal_half * 0.6, P.goal_half * 1.3], [0, P.center_r * 0.75]]) {
      const g = ctx.createRadialGradient(x, 0, 0, x, 0, rad); g.addColorStop(0, C(worn, 0.55)); g.addColorStop(1, C(worn, 0));
      ctx.fillStyle = g; ctx.fillRect(x - rad, -rad, 2 * rad, 2 * rad);
    }
  }
  for (let t = 0; t < 2; t++) {                              // goal floor and goal line; the net goes on top later (drawNets)
    const sx = t === 0 ? -1 : 1, col = m.goalCols[t], x0 = sx * hw, x1 = sx * (hw + P.net_depth), gh = P.goal_half;
    ctx.fillStyle = C(Draw.darkened(P.cPitch, 0.2)); ctx.fillRect(Math.min(x0, x1), -gh, P.net_depth, 2 * gh);
    ctx.beginPath(); ctx.moveTo(x0, -gh); ctx.lineTo(x0, gh);
    ctx.lineWidth = 7.5; ctx.strokeStyle = "rgba(0,0,0,0.75)"; ctx.stroke(); ctx.lineWidth = 4; ctx.strokeStyle = C(col); ctx.stroke();
  }
  const lc = C(P.cLine);
  ctx.strokeStyle = lc; ctx.lineWidth = 3; ctx.strokeRect(-hw, -hh, 2 * hw, 2 * hh);
  ctx.beginPath(); ctx.moveTo(0, -hh); ctx.lineTo(0, hh); ctx.stroke();
  ctx.beginPath(); ctx.arc(0, 0, P.center_r, 0, 2 * Math.PI); ctx.stroke();
  ctx.fillStyle = lc; ctx.beginPath(); ctx.arc(0, 0, 4, 0, 2 * Math.PI); ctx.fill();
  ctx.lineWidth = 2.5;
  for (const sx of [-1, 1]) for (const sy of [-1, 1]) {        // corner arcs
    const a0 = Math.atan2(-sy, -sx);
    ctx.beginPath(); ctx.arc(sx * hw, sy * hh, 18, a0 - Math.PI / 4, a0 + Math.PI / 4); ctx.stroke();
  }
  if (P.box_depth > 0) {
    ctx.strokeRect(-hw, -P.box_half, P.box_depth, 2 * P.box_half); ctx.strokeRect(hw - P.box_depth, -P.box_half, P.box_depth, 2 * P.box_half);
    for (const sx of [-1, 1]) { ctx.beginPath(); ctx.arc(sx * (hw - P.box_depth * 0.7), 0, 3.5, 0, 2 * Math.PI); ctx.fill(); }   // penalty spots
  }
  if (tone.vignette) {                                        // evening: the edges of the ground a little darker
    const R = Math.hypot(P.out_x, P.out_y), g = ctx.createRadialGradient(0, 0, hh * 0.55, 0, 0, R);
    g.addColorStop(0, "rgba(8,12,30,0)"); g.addColorStop(1, "rgba(8,12,30,0.32)");
    ctx.fillStyle = g; ctx.fillRect(-P.out_x, -P.out_y, 2 * P.out_x, 2 * P.out_y);
  }
}
const sat0 = (c) => { const l = Draw.luminance(c); return c.map((x) => l + (x - l) * 0.6); };
// a soft ground shadow under a disc (the ball, players, posts: the Shadows option)
export function shadow(ctx, x, y, r, dx = 3, dy = 4, a = 0.22) { ctx.beginPath(); ctx.ellipse(x + dx, y + dy, r, r * 0.85, 0, 0, 2 * Math.PI); ctx.fillStyle = `rgba(0,0,0,${a})`; ctx.fill(); }
export function drawNets(ctx, m) {                                   // nets in the colour of the team defending them, over the ball and players
  const P = m.pitch, hw = P.half_w, C = Draw.css;
  for (let t = 0; t < 2; t++) {
    const sx = t === 0 ? -1 : 1, col = m.goalCols[t], x0 = sx * hw, x1 = sx * (hw + P.net_depth), gh = P.goal_half;
    ctx.strokeStyle = C(col, 0.55); ctx.lineWidth = 1; ctx.beginPath();
    for (let g = 0; g <= P.net_depth; g += 10) { ctx.moveTo(x0 + sx * g, -gh); ctx.lineTo(x0 + sx * g, gh); }
    for (let g = -gh; g <= gh; g += 10) { ctx.moveTo(x0, g); ctx.lineTo(x1, g); }
    ctx.stroke();
    const frame = () => { ctx.beginPath(); ctx.moveTo(x0, -gh); ctx.lineTo(x1, -gh); ctx.lineTo(x1, gh); ctx.lineTo(x0, gh); };
    ctx.lineJoin = "miter";
    frame(); ctx.lineWidth = 6.5; ctx.strokeStyle = "rgba(0,0,0,0.75)"; ctx.stroke();
    frame(); ctx.lineWidth = 3; ctx.strokeStyle = C(col); ctx.stroke();
  }
  for (const [x, y, r] of P.statics) {                        // posts (a dark tube ringed in the goal's colour) and obstacles (grey)
    const post = Math.abs(Math.abs(x) - hw) < 1 && Math.abs(Math.abs(y) - P.goal_half) < 1;
    if (gfx().shadows) shadow(ctx, x, y, r, 2, 3, 0.3);
    ctx.beginPath(); ctx.arc(x, y, r, 0, 2 * Math.PI); ctx.fillStyle = post ? "#1b1f26" : "#8b939e"; ctx.fill();
    ctx.lineWidth = 2; ctx.strokeStyle = "#000"; ctx.stroke();
    ctx.beginPath(); ctx.arc(x, y, r - 3, 0, 2 * Math.PI); ctx.lineWidth = 3;
    ctx.strokeStyle = post ? C(m.goalCols[x < 0 ? 0 : 1]) : "#c3c9d1"; ctx.stroke();
  }
}
export const surname = (name) => { const w = String(name).trim().split(/\s+/); return w[w.length - 1] || ""; };
// the marker on a person's player (Options: Marker, Marker colour; web/game/options.js MARKERS): the person's label (P1, P2 ...)
// written on the disc like a shirt number, a ring, a floating arrow or a spotlight on the grass, in white or the person's colour.
// layer "under" is drawn before the kit (spotlight, ring), "over" after it (label, arrow, the small P-tag above the player);
// tag = also write the label above the player (several people: the styles that keep the shirt number)
export const MARKERS = { label: "P-label", ring: "Ring", arrow: "Arrow", spot: "Spotlight", "ring+label": "Ring + P-label" };
export const markerHidesNumber = (style) => style === "label" || style === "ring+label";
export function markerColor(k) { return gfx().markerColor === "person" ? humanColor(k) : "#ffffff"; }
export function drawMarker(ctx, x, y, r, label, col, style, t, layer, tag = false) {
  if (!MARKERS[style]) style = "label";
  if (layer === "under") {
    if (style === "spot") {
      const c = Draw.rgb(col), rx = r * 2.4, ry = r * 2;
      ctx.save(); ctx.translate(x, y + 2); ctx.scale(1, ry / rx);
      const g = ctx.createRadialGradient(0, 0, r * 0.5, 0, 0, rx);
      g.addColorStop(0, Draw.css(c, 0.85)); g.addColorStop(0.65, Draw.css(c, 0.45)); g.addColorStop(1, Draw.css(c, 0.08));
      ctx.beginPath(); ctx.arc(0, 0, rx, 0, 2 * Math.PI); ctx.fillStyle = g; ctx.fill();
      ctx.restore();
      ctx.beginPath(); ctx.ellipse(x, y + 2, rx, ry, 0, 0, 2 * Math.PI); ctx.lineWidth = 1.5; ctx.strokeStyle = Draw.css(c, 0.75); ctx.stroke();
    }
    if (style === "ring" || style === "ring+label") {
      ctx.beginPath(); ctx.arc(x, y, r + 4.5, 0, 2 * Math.PI); ctx.lineWidth = 4.5; ctx.strokeStyle = "rgba(0,0,0,0.55)"; ctx.stroke();
      ctx.lineWidth = 2.5; ctx.strokeStyle = col; ctx.stroke();
    }
    return;
  }
  if (markerHidesNumber(style)) text(ctx, label, x - r, y + 5, "c", 2 * r, label.length > 2 ? 11.5 : 13, col, 4, "rgba(0,0,0,0.85)", 800);
  let top = y - r - 4;                                         // where the P-tag sits (above the disc, or above the arrow)
  if (style === "arrow") {
    const b = y - r - 7 - 2.5 * (1 + Math.sin(t / 220)), w = 7, h = 9;
    ctx.beginPath(); ctx.moveTo(x, b); ctx.lineTo(x - w, b - h); ctx.lineTo(x + w, b - h); ctx.closePath();
    ctx.lineJoin = "round"; ctx.lineWidth = 3; ctx.strokeStyle = "rgba(0,0,0,0.8)"; ctx.stroke(); ctx.fillStyle = col; ctx.fill();
    top = b - h - 3;
  }
  if (tag && !markerHidesNumber(style)) text(ctx, label, x - 20, top, "c", 40, 10.5, col, 3.5, "rgba(0,0,0,0.85)", 800);
}
// the ball in this match's design (web/game/looks.js BALLS); with "Ball rotation" on, its marks turn with the distance it rolls
// (M.roll), so it spins while it moves and rests when it stops; with "Shadows" on, it casts one
export function drawBall(ctx, M, x, y, r, design) {
  const g = gfx(), prev = M.ballAt, B = BALLS[design] || BALLS.classic;
  if (prev) { const d = Math.hypot(x - prev[0], y - prev[1]); if (d < 4 * r) M.roll = (M.roll || 0) + d; }
  M.ballAt = [x, y];
  if (g.shadows) shadow(ctx, x, y, r, 2.5, 3.5, 0.3);
  ctx.save(); ctx.beginPath(); ctx.arc(x, y, r, 0, 2 * Math.PI); ctx.fillStyle = B.base; ctx.fill(); ctx.clip();
  ctx.translate(x, y); if (g.ballSpin) ctx.rotate((M.roll || 0) / r);
  B.draw(ctx, r);
  ctx.restore();
  ctx.beginPath(); ctx.arc(x, y, r - 0.75, 0, 2 * Math.PI); ctx.lineWidth = 1.5; ctx.strokeStyle = "#000"; ctx.stroke();
}
// local multiplayer (more than one person): every person's player carries that person's label (P1, P2 ...) instead of its number
const multi = (m) => (m.humans || []).length > 1;
export function drawPlayers(ctx, M, m, a, b, L, f) {
  M.mes = [];
  const many = multi(m), hu = f.hu || [], g = gfx();
  if (g.shadows) m.players.forEach((pl, i) => {               // ground shadows first, so none falls on a neighbour's disc
    if (2 * i + 1 < b.p.length) shadow(ctx, L(a.p[2 * i], b.p[2 * i]), L(a.p[2 * i + 1], b.p[2 * i + 1]), pl.r);
  });
  const style = MARKERS[g.marker] ? g.marker : "label", t = performance.now();
  m.players.forEach((pl, i) => {
    if (2 * i + 1 >= b.p.length) return;
    const x = L(a.p[2 * i], b.p[2 * i]), y = L(a.p[2 * i + 1], b.p[2 * i + 1]), r = pl.r, fl = b.h[i] || 0, kit = m.teams[pl.team];
    const who = many ? hu.findIndex((q) => q[0] === pl.uid) : -1, next = many ? hu.findIndex((q) => q[1] === pl.uid) : -1;
    let mark = null;                                          // a person's player: [label, colour] (off screen: drawOffscreen)
    if (many && who >= 0) {
      mark = ["P" + (who + 1), markerColor(who)];
      M.mes.push({ x, y, pl, col: mark[1], label: mark[0] });
    } else if (many && next >= 0 && f.st !== 2) {             // who that person's next Q picks: a dashed ring in their marker colour
      ctx.save(); ctx.setLineDash([4, 4]); ctx.beginPath(); ctx.arc(x, y, r + 5, 0, 2 * Math.PI);
      ctx.globalAlpha = hu[next][2] ? 0.9 : 0.6; ctx.lineWidth = 1.5; ctx.strokeStyle = markerColor(next); ctx.stroke(); ctx.restore();
    } else if (!many && fl & 1) {                             // you: P1
      mark = ["P1", markerColor(0)];
      M.mes.push({ x, y, pl, col: mark[1], label: mark[0] });
    } else if (!many && pl.uid === f.nx && f.st !== 2) {      // who the next Q picks: a thin dashed ring, a bit brighter inside the 1 s window
      ctx.save(); ctx.setLineDash([4, 4]); ctx.beginPath(); ctx.arc(x, y, r + 5, 0, 2 * Math.PI);
      ctx.lineWidth = 1; ctx.strokeStyle = f.nw ? "rgba(255,255,255,0.7)" : "rgba(255,255,255,0.45)"; ctx.stroke(); ctx.restore();
    }
    if (mark) drawMarker(ctx, x, y, r, mark[0], mark[1], style, t, "under");
    Draw.kit(ctx, x, y, r, "#" + kit.kit[0], "#" + kit.kit[1], kit.pattern);
    ctx.beginPath(); ctx.arc(x, y, r - 1, 0, 2 * Math.PI); ctx.lineWidth = 2.5; ctx.strokeStyle = fl & 2 && !(fl & 4) ? "#fff" : "#000"; ctx.stroke();
    if (!mark || !markerHidesNumber(style)) text(ctx, String(pl.number), x - r, y + 5.5, "c", 2 * r, 14, "#fff", 5);
    if (mark) drawMarker(ctx, x, y, r, mark[0], mark[1], style, t, "over", many);
    if (!M.hideNames && pl.name) text(ctx, surname(pl.name), x - 45, y + r + 11, "c", 90, 9.5, "rgba(255,255,255,0.92)", 3);   // who wears the number (L)
  });
  if (f.st === 1 && f.gs >= 0 && m.byUid[f.gs] && g.effects) {   // celebration: pulsing rings and confetti around the scorer
    const sc = m.byUid[f.gs], i = sc.i, x = L(a.p[2 * i], b.p[2 * i]), y = L(a.p[2 * i + 1], b.p[2 * i + 1]);
    const age = f.gp - f.gtm, col = Draw.lightened(m.kits[sc.team][0], 0.35);
    for (let k = 0; k < 2; k++) {
      const ph = (age * 0.025 + k * 0.5) % 1;
      ctx.beginPath(); ctx.arc(x, y, sc.r + 6 + ph * 60, 0, 2 * Math.PI); ctx.lineWidth = 3; ctx.strokeStyle = Draw.css(col, 0.7 * (1 - ph)); ctx.stroke();
    }
    const pal = [ACC, [1, 1, 1], col];
    for (let j = 0; j < 24; j++) {
      const ang = j * 2.399 + 0.5, spd = 0.9 + 0.5 * ((j * 0.37) % 1), t = Math.min(age, 70);
      ctx.beginPath(); ctx.arc(x + Math.cos(ang) * (sc.r + t * spd), y + Math.sin(ang) * (sc.r + t * spd) + 0.012 * t * t, 3, 0, 2 * Math.PI);
      ctx.fillStyle = Draw.css(pal[j % 3], Math.max(0, Math.min(1, 1 - age / 110))); ctx.fill();
    }
  }
  drawBall(ctx, M, L(a.b[0], b.b[0]), L(a.b[1], b.b[1]), m.ball_r, m.look?.ball);
}
// you cannot be seen (off screen, on its very edge, or under the scorebug): an arrow on the window edge pointing at you, with your number
export function drawOffscreen(ctx, M, m, sp, W, H, me) {
  const col = me.col;
  const pad = 30, top = TOP + 10, e = 12, b = M.bug, c = M.pzCard;
  const under = (q) => q && sp[0] > q.x - 14 && sp[0] < q.x + q.w + 14 && sp[1] < q.y + q.h + 14;
  if (sp[0] >= e && sp[0] <= W - e && sp[1] >= e && sp[1] <= H - e && !under(b) && !under(c)) return;
  const cx = W / 2, cy = H / 2, dx = sp[0] - cx, dy = sp[1] - cy;
  const k = Math.min(Math.abs((W / 2 - pad) / (dx || 1e-6)), Math.abs((H / 2 - pad) / (dy || 1e-6)));
  const x = cx + dx * k, y = Math.max(c && x > c.x - 30 ? c.y + c.h + 27 : top, cy + dy * k), ang = Math.atan2(dy, dx);
  ctx.save(); ctx.translate(x, y);
  ctx.beginPath(); ctx.arc(0, 0, 17, 0, 2 * Math.PI); ctx.fillStyle = "rgba(11,14,19,0.85)"; ctx.fill(); ctx.lineWidth = 2.5; ctx.strokeStyle = col; ctx.stroke();
  ctx.rotate(ang);
  ctx.beginPath(); ctx.moveTo(27, 0); ctx.lineTo(18, -8); ctx.lineTo(18, 8); ctx.closePath(); ctx.fillStyle = col; ctx.fill();
  ctx.restore();
  text(ctx, me.label || String(me.pl.number), x - 17, y + 5.5, "c", 34, me.label ? 13 : 15, col, 0, "", 700);
}
export function roundRect(ctx, x, y, w, h, r, fill) { ctx.beginPath(); ctx.roundRect(x, y, w, h, r); ctx.fillStyle = fill; ctx.fill(); }
// the TV scorebug, top left: crest CODE | score | CODE crest | clock
export function drawScorebug(ctx, M, m, f) {
  const x0 = 16, y0 = 14, h = 38, pad = 12, crest = 13, bar = 5;
  ctx.font = FONT(15, 700);
  const codes = m.teams.map((t) => (t.short || t.name.slice(0, 3)).toUpperCase());
  const cw = codes.map((c) => ctx.measureText(c).width);
  ctx.font = FONT(20, 800);
  const score = `${f.sc[0]} – ${f.sc[1]}`, sw = ctx.measureText(score).width;
  const clock = f.ot ? "OT " + clockText(f.ots) : clockText(f.tl);
  ctx.font = FONT(15, 700);
  const kw = ctx.measureText(clock).width;
  const segT = (i) => pad + crest * 2 + 8 + cw[i] + pad;
  const total = segT(0) + bar + sw + 2 * pad + bar + segT(1) + kw + 2 * pad;
  ctx.save();
  ctx.shadowColor = "rgba(0,0,0,0.35)"; ctx.shadowBlur = 14; ctx.shadowOffsetY = 4;
  roundRect(ctx, x0, y0, total, h, 9, "#12161d");
  ctx.restore();
  ctx.save(); ctx.beginPath(); ctx.roundRect(x0, y0, total, h, 9); ctx.clip();
  let x = x0;
  // home: crest, code, colour bar
  Draw.logo(ctx, x + pad + crest, y0 + h / 2, crest, m.teams[0].logo);
  text(ctx, codes[0], x + pad + crest * 2 + 8, y0 + 25, "l", 0, 15, "#fff", 0, "", 700);
  x += segT(0);
  ctx.fillStyle = Draw.css(m.kits[0][0]); ctx.fillRect(x, y0, bar, h); x += bar;
  ctx.fillStyle = "#0b0e13"; ctx.fillRect(x, y0, sw + 2 * pad, h);
  text(ctx, score, x, y0 + 27, "c", sw + 2 * pad, 20, "#fff", 0, "", 800); x += sw + 2 * pad;
  ctx.fillStyle = Draw.css(m.kits[1][0]); ctx.fillRect(x, y0, bar, h); x += bar;
  text(ctx, codes[1], x + pad, y0 + 25, "l", 0, 15, "#fff", 0, "", 700);
  Draw.logo(ctx, x + pad + cw[1] + 8 + crest, y0 + h / 2, crest, m.teams[1].logo);
  x += segT(1);
  ctx.fillStyle = f.ot ? "#ef6a5b" : "#ffd54a"; ctx.fillRect(x, y0, kw + 2 * pad, h);
  text(ctx, clock, x, y0 + 25, "c", kw + 2 * pad, 15, "#12161d", 0, "", 700);
  ctx.restore();
  M.bug = { x: x0, y: y0, w: total, h };
  // chips to the right of the bug: recording, speed
  let cxp = x0 + total + 8;
  const cyc = y0 + h / 2;
  const chip = (label, col, dot) => {
    ctx.font = FONT(12, 700); const w = ctx.measureText(label).width + (dot ? 30 : 20);
    roundRect(ctx, cxp, cyc - 11, w, 22, 11, "rgba(11,14,19,0.75)");
    if (dot) { ctx.beginPath(); ctx.arc(cxp + 12, cyc, 4, 0, 2 * Math.PI); ctx.fillStyle = dot; ctx.fill(); }
    text(ctx, label, cxp + (dot ? 21 : 10), cyc + 4, "l", 0, 12, col, 0, "", 700);
    cxp += w + 6;
  };
  if (m.rec && f.cu >= 0 && f.st !== 2) chip("REC", "#ef6a5b", Math.floor(performance.now() / 700) % 2 ? "#ef6a5b" : "#b8463b");
  if (M.speed > 1) chip(`×${M.speed}`, "#ffd54a");
  (f.hu || []).forEach((q, k) => {                            // the call each person is making now (picked with 1-4 / the right stick)
    const pl = m.byUid[q[0]], call = pl && f.c ? m.intents[f.c[pl.i]] : "none";
    if (call && call !== "none" && CALL_COL[call]) chip(((f.hu.length > 1 ? `P${k + 1} ` : "") + CALL_WORD[call]).toUpperCase(), CALL_COL[call], CALL_COL[call]);
  });
}
// the calls (docs/public_view.md): soft shapes painted on the ground under the players (fills, so they never fight the selection
// rings, which are lines): "on ball" = a dotted line to the ball (who is chasing it), "free" = a disc of space around the player,
// "running" = a wedge ahead of it (its velocity plus a bit towards the goal it attacks, the way the bots lead a pass to a runner),
// "cover" = a crescent on the side of its own goal. A call is a moment, not a state: when a player starts one it fades in, stays
// CALL_SHOW ms and fades out; a call it already made in the last CALL_AGAIN ms (bots flicker between calls) shows nothing again.
// Playing: only the people's own side(s); watching: both. C / Quick match "More" / the pause card hide them (prefs.calls); the
// small replay card (M.noHud) has none.
const CALL_COL = { ball: "#ffd54a", open: "#62d26f", run: "#4fc3f7", cover: "#ba8cff" };
const CALL_WORD = { ball: "on ball", open: "free", run: "running", cover: "cover" };
const CALL_IN = 150, CALL_SHOW = 1600, CALL_OUT = 600, CALL_AGAIN = 1500;
const callEnv = (age) => (age < CALL_IN ? age / CALL_IN : age < CALL_SHOW ? 1 : Math.max(0, 1 - (age - CALL_SHOW) / CALL_OUT));
function callVel(M, m) {                                     // every player's velocity (px/tick), smoothed over the last frames
  const fr = M.frames, n = fr.length, d = fr[n - 1], c = fr[n - 2];
  const V = M.callVel || (M.callVel = {});
  if (!c || d.t === M.callVelT || d.t <= c.t || c.p.length !== d.p.length) return V;
  M.callVelT = d.t;
  const dt = d.t - c.t;
  m.players.forEach((pl, i) => {
    const vx = (d.p[2 * i] - c.p[2 * i]) / dt, vy = (d.p[2 * i + 1] - c.p[2 * i + 1]) / dt, o = V[pl.uid];
    V[pl.uid] = o ? [o[0] + (vx - o[0]) * 0.25, o[1] + (vy - o[1]) * 0.25] : [vx, vy];
  });
  return V;
}
export function drawCalls(ctx, M, m, a, b, L, f) {
  if (M.hideCalls || M.noHud || !f.c || !m.intents) return;
  const sides = (m.humans || []).length ? new Set(m.humans.map((h) => h.team)) : new Set([0, 1]);
  const now = performance.now(), seen = M.callSeen || (M.callSeen = {}), V = callVel(M, m);
  const bx = L(a.b[0], b.b[0]), by = L(a.b[1], b.b[1]), P = m.pitch;
  m.players.forEach((pl, i) => {
    if (!sides.has(pl.team) || 2 * i + 1 >= b.p.length) return;
    const call = m.intents[f.c[i]] || "none";
    const s = seen[pl.uid] || (seen[pl.uid] = { call: "none", shown: "", at: -1e9, last: {} });
    if (call !== s.call) {                                   // a new call: show it, unless it made the same one a moment ago
      if (CALL_COL[call] && now - (s.last[call] ?? -1e9) > CALL_AGAIN) { s.shown = call; s.at = now; }
      s.call = call;
    }
    if (call !== "none") s.last[call] = now;
    const env = s.shown ? callEnv(now - s.at) : 0;
    if (env <= 0) return;
    const x = L(a.p[2 * i], b.p[2 * i]), y = L(a.p[2 * i + 1], b.p[2 * i + 1]), r = pl.r, col = CALL_COL[s.shown];
    const grow = 0.7 + 0.3 * Math.min(1, (now - s.at) / CALL_IN);
    ctx.save(); ctx.fillStyle = col; ctx.strokeStyle = col; ctx.lineCap = "round";
    if (s.shown === "open") {
      ctx.globalAlpha = 0.38 * env; ctx.beginPath(); ctx.arc(x, y, (r + 15) * grow, 0, 2 * Math.PI); ctx.fill();
    } else if (s.shown === "run") {
      const v = V[pl.uid] || [0, 0], fwd = pl.team === 0 ? 1 : -1;
      const ang = Math.atan2(v[1] * 25, v[0] * 25 + fwd * 40), R = r + 4, tip = (r + 50) * grow;
      ctx.translate(x, y); ctx.rotate(ang); ctx.globalAlpha = 0.45 * env;
      ctx.beginPath(); ctx.moveTo(0, -R); ctx.lineTo(tip, 0); ctx.lineTo(0, R); ctx.arc(0, 0, R, Math.PI / 2, 3 * Math.PI / 2); ctx.fill();
    } else if (s.shown === "cover") {
      const ang = Math.atan2(-y, (pl.team === 0 ? -1 : 1) * P.half_w - x);     // towards the middle of its own goal
      ctx.globalAlpha = 0.7 * env; ctx.lineWidth = 7; ctx.beginPath(); ctx.arc(x, y, (r + 13) * grow, ang - 1.15, ang + 1.15); ctx.stroke();
    } else {
      const d = Math.hypot(bx - x, by - y), start = r + 4, end = (d - (m.ball_r || 6) - 6) * grow;
      if (end > start) {
        const ux = (bx - x) / d, uy = (by - y) / d;
        ctx.globalAlpha = 0.9 * env; ctx.lineWidth = 3; ctx.setLineDash([1, 8]);
        ctx.beginPath(); ctx.moveTo(x + ux * start, y + uy * start); ctx.lineTo(x + ux * end, y + uy * end); ctx.stroke();
      }
    }
    ctx.restore();
  });
}
export function drawHud(ctx, M, m, f, W, H, intro) {
  if (f.st === 1) drawGoalBanner(ctx, M, f, W, H);
  else if (intro > 0 && !M.p.session && f.st !== 2) drawKickoff(ctx, m, f, W, H, intro);
  drawParticles(ctx, M);
  drawScorebug(ctx, M, m, f);
  if (M.p.session && !M.error) drawPuzzleHud(ctx, M, f, W, H, intro);
  const ta = M.toast ? 1 - (performance.now() - M.toast.at) / 1400 : 0;                  // "Sound on / off" after N
  if (ta > 0) {
    ctx.save(); ctx.globalAlpha = Math.min(1, ta * 4);
    roundRect(ctx, W / 2 - 120, H - 64, 240, 36, 18, "rgba(11,14,19,0.85)");
    text(ctx, M.toast.text, W / 2 - 120, H - 40, "c", 240, 16, "#fff", 0, "", 700);
    ctx.restore();
  }
}
export function drawKickoff(ctx, m, f, W, H, intro) {
  const k = 1 - intro / INTRO, a = Math.max(0, Math.min(1, k / 0.15)) * Math.max(0, Math.min(1, (1 - k) / 0.2));
  if (a <= 0) return;
  const col = m.kits[f.kt][0], name = m.teams[f.kt].name, w = 300, h = 74, x = W / 2 - w / 2, y = H / 2 - 230 + (1 - a) * -12;
  ctx.save(); ctx.globalAlpha = a;
  ctx.shadowColor = "rgba(0,0,0,0.4)"; ctx.shadowBlur = 20; ctx.shadowOffsetY = 6;
  roundRect(ctx, x, y, w, h, 12, "rgba(11,14,19,0.88)");
  ctx.shadowColor = "transparent";
  ctx.save(); ctx.beginPath(); ctx.roundRect(x, y, w, h, 12); ctx.clip(); ctx.fillStyle = Draw.css(col); ctx.fillRect(x, y, w, 5); ctx.restore();
  Draw.logo(ctx, x + 38, y + h / 2 + 2, 20, m.teams[f.kt].logo);
  text(ctx, "KICK OFF", x + 70, y + 38, "l", 0, 26, "#fff", 0, "", 800);
  text(ctx, name, x + 70, y + 59, "l", 0, 14, Draw.css(Draw.lightened(col, 0.35)), 0, "", 600);
  ctx.restore();
}
export const easeOutBack = (t) => { const c1 = 1.9, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); };
// "GOAL" in big letters that pop in one by one, an accent band, team + scorer lines underneath
export function drawGoalBanner(ctx, M, f, W, H) {
  const g = M.goal || { name: "", scorer: "", own: false, col: [1, 1, 1] };
  const age = f.gp - f.gtm, fade = Math.max(0, Math.min(1, f.gtm / 22)), cy = H / 2 + 5, col = g.col;
  let open = Math.max(0, Math.min(1, age / 12)); open = 1 - Math.pow(1 - open, 3);
  const hh = 92 * open;
  ctx.fillStyle = `rgba(11,14,19,${0.72 * fade})`; ctx.fillRect(0, cy - hh, W, hh * 2);
  ctx.fillStyle = Draw.css(col, fade); ctx.fillRect(0, cy - hh - 5, W, 5); ctx.fillRect(0, cy + hh, W, 5);
  const sw = Math.max(0, Math.min(1, (age - 4) / 40));
  if (sw > 0 && sw < 1) {
    const sx = -200 + (W + 400) * sw;
    ctx.fillStyle = `rgba(255,255,255,${0.16 * fade})`;
    Draw.path(ctx, [[sx - 40, cy - hh], [sx + 20, cy - hh], [sx - 10, cy + hh], [sx - 70, cy + hh]]); ctx.fill();
  }
  const word = "GOAL", fs = 100, track = 8;
  ctx.font = FONT(fs, 800);
  const widths = [...word].map((ch) => ctx.measureText(ch).width);
  const total = widths.reduce((s, w) => s + w + track, 0) - track;
  let x = W / 2 - total / 2;
  const baseY = cy - 6;
  for (let i = 0; i < word.length; i++) {
    const t = Math.max(0, Math.min(1, (age - 6 - i * 4) / 16));
    if (t > 0) {
      const sc = easeOutBack(t), drop = (1 - t) * -50, wob = Math.sin(age * 0.12 + i) * 2 * t;
      ctx.save(); ctx.translate(x + widths[i] / 2, baseY - fs * 0.3 + drop + wob); ctx.scale(sc, sc);
      const ox = -widths[i] / 2, oy = fs * 0.3;
      text(ctx, word[i], ox + 4, oy + 5, "l", 0, fs, `rgba(0,0,0,${0.55 * fade})`, 0, "", 800);
      const fill = Draw.mix([1, 1, 1], col, Math.max(0, Math.min(0.45, (age - 30) / 30)));
      text(ctx, word[i], ox, oy, "l", 0, fs, Draw.css(fill, fade * t), 10, `rgba(0,0,0,${fade * t})`, 800);
      ctx.restore();
    }
    x += widths[i] + track;
  }
  const ul = Math.max(0, Math.min(1, (age - 24) / 14));
  if (ul > 0) { ctx.fillStyle = Draw.css(col, fade); ctx.fillRect(W / 2 - (total * ul) / 2, cy + 12, total * ul, 4); }
  const ta = Math.max(0, Math.min(1, (age - 28) / 12));
  if (ta > 0) {
    text(ctx, g.name, 0, cy + 44 + (1 - ta) * 18, "c", W, 24, Draw.css(Draw.lightened(col, 0.25), ta * fade), 0, "", 700);
    if (g.scorer) {
      const sa = Math.max(0, Math.min(1, (age - 36) / 12));
      text(ctx, g.scorer + (g.own ? "  (own goal)" : ""), 0, cy + 74 + (1 - sa) * 18, "c", W, 19, `rgba(255,255,255,${sa * fade})`, 0, "", 600);
    }
  }
}
