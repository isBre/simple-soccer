// The Game (web/game.js has the overview): how a match looks. A look = the field's tone and mowing pattern and the ball's design,
// picked per match (prepareMeta, web/game/match.js) from the graphics options (gfx(), web/game/core.js); web/game/render.js draws
// it, web/game/options.js previews it. Tones are small shifts of the pitch file's own colours, so a futsal court stays a court.

const lum = (c) => Draw.luminance(c);
const sat = (c, k) => { const l = lum(c); return c.map((x) => Math.max(0, Math.min(1, l + (x - l) * k))); };
export const TONES = {
  standard: { label: "Standard", f: (c) => c },
  lush: { label: "Lush", f: (c) => Draw.darkened(sat(c, 1.22), 0.06) },
  sunny: { label: "Sunny", f: (c) => Draw.mix(Draw.lightened(c, 0.08), [0.86, 0.84, 0.45], 0.1) },
  evening: { label: "Evening", f: (c) => Draw.mix(Draw.darkened(c, 0.16), [0.22, 0.3, 0.45], 0.12), vignette: true },
  worn: { label: "Worn", f: (c) => Draw.lightened(sat(c, 0.78), 0.03), patches: true },
};
// mowing patterns, on pitches that have stripes (the classic and futsal courts stay plain)
export const MOWS = { vertical: "Stripes", wide: "Wide stripes", horizontal: "Across", checker: "Checks" };

// ---------- balls: a base colour and marks drawn around (0, 0) inside the clipped disc, turned by the roll angle ----------
const ink = (ctx, col) => { ctx.fillStyle = col; ctx.strokeStyle = col; };
const PENT = [0, 1, 2, 3, 4].map((k) => -Math.PI / 2 + (k * 2 * Math.PI) / 5);
function patches(ctx, r, col) {                                    // the classic: a pentagon in the middle, five more at the edge
  ink(ctx, col);
  Draw.path(ctx, PENT.map((a) => [Math.cos(a) * r * 0.36, Math.sin(a) * r * 0.36])); ctx.fill();
  for (const a of PENT) { ctx.beginPath(); ctx.arc(Math.cos(a + Math.PI / 5) * r * 1.02, Math.sin(a + Math.PI / 5) * r * 1.02, r * 0.3, 0, 2 * Math.PI); ctx.fill(); }
}
function seams(ctx, r, col) {                                      // a pentagon outline with five seams out to the edge
  ink(ctx, col); ctx.lineWidth = r * 0.13; ctx.lineJoin = "round";
  const p = PENT.map((a) => [Math.cos(a) * r * 0.42, Math.sin(a) * r * 0.42]);
  Draw.path(ctx, p); ctx.stroke();
  ctx.beginPath(); for (const [x, y] of p) { ctx.moveTo(x, y); ctx.lineTo(x * 2.6, y * 2.6); } ctx.stroke();
}
export const BALLS = {
  classic: { label: "Classic", base: "#ffffff", draw: (ctx, r) => patches(ctx, r, "#23272e") },
  pro: { label: "Pro", base: "#ffffff", draw: (ctx, r) => {
    ctx.lineWidth = r * 0.3; ctx.lineCap = "round";
    ctx.strokeStyle = "#2f6fe0"; ctx.beginPath(); ctx.arc(0, -r * 1.05, r * 0.95, 0.2 * Math.PI, 0.8 * Math.PI); ctx.stroke();
    ctx.strokeStyle = "#e5413b"; ctx.beginPath(); ctx.arc(0, r * 1.05, r * 0.95, 1.2 * Math.PI, 1.8 * Math.PI); ctx.stroke();
    ctx.fillStyle = "#23272e"; ctx.beginPath(); ctx.arc(0, 0, r * 0.16, 0, 2 * Math.PI); ctx.fill();
  } },
  retro: { label: "Retro", base: "#b97a3e", draw: (ctx, r) => {
    ink(ctx, "#4a2a12"); ctx.lineWidth = r * 0.12;
    ctx.beginPath(); for (const x of [-0.42, 0.42]) { ctx.moveTo(x * r, -r); ctx.lineTo(x * r, r); } ctx.moveTo(-r, 0); ctx.lineTo(r, 0); ctx.stroke();
    ctx.lineWidth = r * 0.08; ctx.beginPath(); for (const y of [-0.3, -0.1, 0.1, 0.3]) { ctx.moveTo(-r * 0.12, y * r); ctx.lineTo(r * 0.12, y * r); } ctx.stroke();   // the lacing
  } },
  orange: { label: "Orange", base: "#ff8a1f", draw: (ctx, r) => patches(ctx, r, "#1d1f24") },
  gold: { label: "Gold", base: "#e9c04a", draw: (ctx, r) => seams(ctx, r, "#5b4310") },
};

const pick = (o) => { const k = Object.keys(o); return k[Math.floor(Math.random() * k.length)]; };
// the look of a new match: "varied" picks the field and the ball at random, a named one pins it, "classic" = the pitch file as it is
export function pickLook(g) {
  const field = g.field === "classic" ? { tone: "standard", mow: "vertical" } : { tone: pick(TONES), mow: pick(MOWS) };
  return { ...field, ball: BALLS[g.ball] ? g.ball : pick(BALLS) };
}
// the pitch colours of the look (from the pitch's own hex colours; the lines keep theirs)
export function dressPitch(m) {
  const P = m.pitch, t = TONES[m.look?.tone] || TONES.standard;
  P.cPitch = t.f(Draw.rgb(P.pitch)); P.cOuter = t.f(Draw.rgb(P.outer)); P.cLine = Draw.rgb(P.line);
}
