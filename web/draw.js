// Drawing shared by the game pages: colours, team logos and kits, star ratings.
// Logos are procedural: {shape, pattern, symbol, c1, c2, c3, text}: every choice is in web/backend/api.py CREST; "text" is what the
// symbol "initials" writes. A logo that exists keeps its look: add choices, never redraw one.
"use strict";

const Draw = (() => {
  // ---------- colours (components 0..1) ----------
  const rgb = (hex) => { const v = parseInt(String(hex).replace("#", "").slice(0, 6), 16); return [(v >> 16 & 255) / 255, (v >> 8 & 255) / 255, (v & 255) / 255]; };
  const css = (c, a = 1) => `rgba(${Math.round(c[0] * 255)},${Math.round(c[1] * 255)},${Math.round(c[2] * 255)},${a})`;
  const darkened = (c, k) => c.map((x) => x * (1 - k));
  const lightened = (c, k) => c.map((x) => x + (1 - x) * k);
  const mix = (a, b, k) => a.map((x, i) => x + (b[i] - x) * k);
  const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
  const luminance = (c) => 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];

  // a team's goal colour: the kit colour that stands out most from the pitch, brightened if it is still too close to it
  function goalColour(kit, pitch) {
    let best = kit[0], bestD = -1;
    for (const c of kit) { const d = dist(c, pitch); if (d > bestD + 0.08) { bestD = d; best = c; } }
    if (bestD < 0.5) best = mix(best, luminance(pitch) < 0.6 ? [1, 1, 1] : [0, 0, 0], 0.65);
    return best;
  }

  // ---------- logos ----------
  const around = (n, rx, ry = rx, r2 = 1) => Array.from({ length: n }, (_, i) => { const a = -Math.PI / 2 + (2 * Math.PI * i) / n, k = i % 2 ? r2 : 1; return [Math.cos(a) * rx * k, Math.sin(a) * ry * k]; });
  // points along quadratic curves: [x, y] or [control x, control y, x, y], mirrored on the vertical axis (the right half, from the top)
  function curved(right) {
    const out = []; let [px, py] = right[0]; out.push([px, py]);
    for (const p of right.slice(1)) {
      if (p.length === 2) out.push(p);
      else for (let i = 1; i <= 10; i++) { const t = i / 10, u = 1 - t; out.push([u * u * px + 2 * u * t * p[0] + t * t * p[2], u * u * py + 2 * u * t * p[1] + t * t * p[3]]); }
      [px, py] = p.slice(-2);
    }
    return out.concat(out.slice().reverse().map(([x, y]) => [-x, y]));
  }
  const SHAPES = {
    classic: curved([[0, -0.88], [0.88, -0.88], [0.88, -0.05], [0.88, 0.62, 0, 1]]), swiss: curved([[0, -0.98], [0.36, -0.58, 0.88, -0.74], [0.98, 0.5, 0, 1]]),
    oval: around(44, 0.8, 1), octagon: [[-0.42, -0.96], [0.42, -0.96], [0.96, -0.42], [0.96, 0.42], [0.42, 0.96], [-0.42, 0.96], [-0.96, 0.42], [-0.96, -0.42]],
    pennant: [[-0.84, -0.92], [0.84, -0.92], [0.84, 0.42], [0, 1], [-0.84, 0.42]], seal: around(36, 1, 1, 0.88),
  };
  // symbols as SVG paths in a 24 x 24 square (holes: even-odd)
  const SYMBOLS = {
    ball: "M12 1A11 11 0 1 0 12 23A11 11 0 1 0 12 1ZM12 7L17 10.6L15 16.5H9L7 10.6ZM10.6 2.6H13.4L12 4.2ZM20.4 8.2L21.4 11.4L19.4 10.8ZM18.6 18.8L16.2 20.6L16.8 18.4ZM7.8 20.6L5.4 18.8L7.2 18.4ZM2.6 11.4L3.6 8.2L4.6 10.8Z",
    flame: "M12 1C13 7 19 9 19 15.5A7 7 0 0 1 5 15.5C5 12 8 11 8 7C10 8 11 10 11 11C12 8 12 5 12 1Z",
    moon: "M15 2A10.5 10.5 0 1 0 22 16A9 9 0 0 1 15 2Z",
    sun: "M" + around(24, 11, 11, 0.64).map(([x, y]) => `${(12 + x).toFixed(2)} ${(12 + y).toFixed(2)}`).join("L") + "Z",
    mountain: "M1 20L9 4L13 12L15.5 8.5L23 20Z", wave: "M1 14C4 5 11 4 14 8C9 9 10 14 14 15C18 16 21 14 23 12V21H1Z",
    tree: "M12 1L18 9H15L20 17H13.5V23H10.5V17H4L9 9H6Z", leaf: "M4 18C2 8 9 2 22 2C22 15 15 21 7 19L4 23L2 22Z",
    heart: "M12 22C4 16 1 12 1 8A5.5 5.5 0 0 1 12 6A5.5 5.5 0 0 1 23 8C23 12 20 16 12 22Z", gem: "M6 3H18L23 10L12 22L1 10Z",
    wings: "M12 10L23 3C22 11 18 15 14 15L12 21L10 15C6 15 2 11 1 3Z", sword: "M12 0L14.2 4V15H19V17.5H13.4V23H10.6V17.5H5V15H9.8V4Z",
    skull: "M12 1C5 1 2 6 2 11C2 14 4 16 7 17V22H17V17C20 16 22 14 22 11C22 6 19 1 12 1ZM8 9A2.3 2.3 0 1 1 8 13.6A2.3 2.3 0 1 1 8 9ZM16 9A2.3 2.3 0 1 1 16 13.6A2.3 2.3 0 1 1 16 9Z",
    paw: "M12 12C8 12 5 16 5 19C5 22 9 22 12 21C15 22 19 22 19 19C19 16 16 12 12 12ZM3.5 7A2.4 3 0 1 0 3.5 13A2.4 3 0 1 0 3.5 7ZM8.7 2A2.4 3 0 1 0 8.7 8A2.4 3 0 1 0 8.7 2ZM15.3 2A2.4 3 0 1 0 15.3 8A2.4 3 0 1 0 15.3 2ZM20.5 7A2.4 3 0 1 0 20.5 13A2.4 3 0 1 0 20.5 7Z",
    fox: "M2 2L8 7H16L22 2L21 13L12 22L3 13ZM8 11L10.5 13.5H7.5ZM16 11L13.5 13.5H16.5Z",
    anchor: "M12 1A3.2 3.2 0 0 0 10.7 7V18C8 17.5 6 16 5.5 14H7.5L4 10L1 14.5H3C4 19.5 7.5 22.5 12 23C16.5 22.5 20 19.5 21 14.5H23L20 10L16.5 14H18.5C18 16 16 17.5 13.3 18V7A3.2 3.2 0 0 0 12 1Z",
  };
  function shapePoints(shape, cx, cy, s) {
    const pts = [];
    if (SHAPES[shape]) return SHAPES[shape].map(([x, y]) => [cx + x * s, cy + y * s]);
    if (shape === "circle") for (let i = 0; i < 40; i++) { const a = (2 * Math.PI * i) / 40; pts.push([cx + Math.cos(a) * s, cy + Math.sin(a) * s]); }
    else if (shape === "hex") for (let i = 0; i < 6; i++) { const a = (2 * Math.PI * i) / 6 + Math.PI / 6; pts.push([cx + Math.cos(a) * s, cy + Math.sin(a) * s]); }
    else if (shape === "diamond") for (const [x, y] of [[0, -1], [0.8, 0], [0, 1], [-0.8, 0]]) pts.push([cx + x * s, cy + y * s]);
    else for (const [x, y] of [[-0.9, -0.85], [0.9, -0.85], [0.9, 0.1], [0.55, 0.62], [0, 1], [-0.55, 0.62], [-0.9, 0.1]]) pts.push([cx + x * s, cy + y * s]);
    return pts;
  }
  const rect = (cx, cy, s, x0, y0, x1, y1) => [[cx + x0 * s, cy + y0 * s], [cx + x1 * s, cy + y0 * s], [cx + x1 * s, cy + y1 * s], [cx + x0 * s, cy + y1 * s]];
  function patternPolys(p, cx, cy, s) {
    switch (p) {
      case "stripes": return [rect(cx, cy, s, -0.62, -1.2, -0.28, 1.2), rect(cx, cy, s, 0.28, -1.2, 0.62, 1.2)];
      case "halves": return [rect(cx, cy, s, 0, -1.2, 1.2, 1.2)];
      case "band": return [rect(cx, cy, s, -1.2, -0.22, 1.2, 0.22)];
      case "quarters": return [rect(cx, cy, s, -1.2, -1.2, 0, 0), rect(cx, cy, s, 0, 0, 1.2, 1.2)];
      case "chevron": return [[[-1.2, 0], [0, -0.55], [1.2, 0], [1.2, 0.4], [0, -0.15], [-1.2, 0.4]].map(([x, y]) => [cx + x * s, cy + y * s])];
      case "pinstripes": return [-0.8, -0.44, -0.08, 0.28, 0.64].map((x) => rect(cx, cy, s, x, -1.2, x + 0.16, 1.2));
      case "hoops": return [-0.62, -0.02, 0.58].map((y) => rect(cx, cy, s, -1.2, y, 1.2, y + 0.3));
      case "sash": return [[[-1.2, -1.1], [-1.2, -0.45], [1.2, 1.1], [1.2, 0.45]].map(([x, y]) => [cx + x * s, cy + y * s])];
      case "split": return [[[1.2, -1.2], [1.2, 1.2], [-1.2, 1.2]].map(([x, y]) => [cx + x * s, cy + y * s])];
      case "checks": { const out = []; for (let i = 0; i < 5; i++) for (let j = 0; j < 5; j++) if ((i + j) % 2 === 0) out.push(rect(cx, cy, s, -1 + i * 0.4, -1 + j * 0.4, -0.6 + i * 0.4, -0.6 + j * 0.4)); return out; }
      case "rays": return Array.from({ length: 8 }, (_, i) => [0, 1].map((k) => ((i + k / 2) * Math.PI) / 4).map((a) => [cx + 1.7 * s * Math.cos(a), cy + 1.7 * s * Math.sin(a)]).concat([[cx, cy]]));
      default: return [];
    }
  }
  function path(ctx, pts, close = true) { ctx.beginPath(); pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); if (close) ctx.closePath(); }
  function fillOutlined(ctx, pts, fill) {
    path(ctx, pts); ctx.fillStyle = fill; ctx.fill();
    ctx.lineWidth = 1.2; ctx.strokeStyle = "rgba(0,0,0,0.55)"; ctx.stroke();
  }
  function symbol(ctx, cx, cy, s, sym, col, text) {
    if (SYMBOLS[sym]) {
      const k = (s * 1.1) / 12, p = new Path2D(SYMBOLS[sym]);
      ctx.save(); ctx.translate(cx - 12 * k, cy - 12 * k); ctx.scale(k, k);
      ctx.fillStyle = col; ctx.fill(p, "evenodd"); ctx.lineJoin = "round"; ctx.lineWidth = Math.min(1.2, 1.2 / k); ctx.strokeStyle = "rgba(0,0,0,0.55)"; ctx.stroke(p);
      ctx.restore(); return;
    }
    if (sym === "initials") {
      const t = String(text || "").slice(0, 4) || "FC", px = s * [1.9, 1.7, 1.35, 1.05][t.length - 1];
      ctx.save(); ctx.font = `800 ${px}px "Avenir Next Condensed", "Roboto Condensed", "Arial Narrow", sans-serif`; ctx.textAlign = "center"; ctx.textBaseline = "alphabetic"; ctx.lineJoin = "round";
      ctx.lineWidth = Math.max(1.5, px * 0.12); ctx.strokeStyle = "rgba(0,0,0,0.65)"; ctx.strokeText(t, cx, cy + px * 0.36); ctx.fillStyle = col; ctx.fillText(t, cx, cy + px * 0.36);
      ctx.restore(); return;
    }
    const P = (list) => list.map(([x, y]) => [cx + x * s, cy + y * s]);
    switch (sym) {
      case "star": { const pts = []; for (let i = 0; i < 10; i++) { const r = i % 2 === 0 ? s : s * 0.42, a = -Math.PI / 2 + (2 * Math.PI * i) / 10; pts.push([cx + Math.cos(a) * r, cy + Math.sin(a) * r]); } fillOutlined(ctx, pts, col); break; }
      case "bolt": fillOutlined(ctx, P([[0.25, -1], [-0.6, 0.15], [-0.05, 0.15], [-0.3, 1], [0.65, -0.2], [0.1, -0.2]]), col); break;
      case "crown": fillOutlined(ctx, P([[-1, 0.7], [-1, -0.5], [-0.5, 0.1], [0, -0.8], [0.5, 0.1], [1, -0.5], [1, 0.7]]), col); break;
      case "ring":
        ctx.beginPath(); ctx.arc(cx, cy, s * 0.8, 0, 2 * Math.PI); ctx.lineWidth = s * 0.55; ctx.strokeStyle = "rgba(0,0,0,0.55)"; ctx.stroke();
        ctx.lineWidth = s * 0.35; ctx.strokeStyle = col; ctx.stroke(); break;
      case "cross": fillOutlined(ctx, P([[-0.3, -1], [0.3, -1], [0.3, -0.3], [1, -0.3], [1, 0.3], [0.3, 0.3], [0.3, 1], [-0.3, 1], [-0.3, 0.3], [-1, 0.3], [-1, -0.3], [-0.3, -0.3]]), col); break;
    }
  }
  function logo(ctx, cx, cy, s, spec) {
    spec = spec || {};
    const c1 = "#" + (spec.c1 || "e56e56"), c2 = "#" + (spec.c2 || "ffffff"), c3 = "#" + (spec.c3 || "ffffff");
    const shape = shapePoints(spec.shape || "shield", cx, cy, s);
    path(ctx, shape); ctx.fillStyle = c1; ctx.fill();
    ctx.save(); path(ctx, shape); ctx.clip();
    for (const pp of patternPolys(spec.pattern || "solid", cx, cy, s)) { path(ctx, pp); ctx.fillStyle = c2; ctx.fill(); }
    ctx.restore();
    symbol(ctx, cx, cy - s * 0.02, s * 0.42, spec.symbol || "none", c3, spec.text);
    path(ctx, shape); ctx.lineJoin = "round"; ctx.lineWidth = Math.max(1.5, s * 0.07); ctx.strokeStyle = "rgba(0,0,0,0.85)"; ctx.stroke();
  }
  // a <canvas> with a team logo of `px` CSS pixels (sharp on high-density screens)
  function logoCanvas(spec, px, cls = "") {
    const cv = document.createElement("canvas"), dpr = window.devicePixelRatio || 1;
    cv.width = cv.height = Math.round(px * dpr); cv.style.width = cv.style.height = px + "px"; cv.className = "g-logo " + cls;
    const ctx = cv.getContext("2d"); ctx.scale(dpr, dpr);
    logo(ctx, px / 2, px / 2, px * 0.46, spec);
    return cv;
  }
  // HTML of a logo placeholder; fill() turns every [data-logo] into a canvas (logos are drawn, not images)
  const logoTag = (team, px) => `<span class="g-logo-slot" data-logo="${team}" data-px="${px}" style="width:${px}px;height:${px}px"></span>`;
  function fillLogos(root, teamsById) {
    for (const el of root.querySelectorAll("[data-logo]")) {
      const t = teamsById[el.dataset.logo]; if (!t) continue;
      el.replaceWith(logoCanvas(t.logo, Number(el.dataset.px)));
    }
  }

  // ---------- faces: every player gets one, drawn like the crests (flat shapes, dark outlines, bold colours) ----------
  // faceSpec(seed, kit) picks the traits from a hash of the seed (the player id), so a player always has the same face; `kit`
  // ({c1, c2, pattern}) dresses the shirt (the player's team), `over` replaces single traits (Become a Legend: your own face).
  // The hash draws only from FACE_BASE, whose lists and order never change (a longer list would give every player another face);
  // FACE has every choice, for the faces people make (web/game/season.js facePicker): more hair, headwear (hat), accessories (acc).
  const SKINS = ["f7d7b8", "eebb92", "d9a06f", "b97a4c", "8d5a36", "5f3b24"];
  const HAIRS = ["1e1a17", "3b2416", "6b3e1f", "a5602a", "dca543", "efe0b0", "b8402c", "8c919b"];
  const FUN_HAIRS = ["2f7de1", "2bb673", "e04fa0", "8a5cf0"];
  const BGS = [["ffcf3f", "ff8a3d"], ["4fc3f7", "1e88e5"], ["81e07a", "2e9d57"], ["ff8fb1", "e2456f"], ["b49cff", "6a4fd8"], ["5fe0d0", "1b9e8f"],
    ["ffb74d", "e65100"], ["c5e86c", "7cb342"], ["90caf9", "5c6bc0"], ["ffab91", "d84315"]];
  const FACE_BASE = { hair: ["buzz", "short", "curly", "afro", "mohawk", "long", "bun", "bald", "side"], eyes: ["dot", "round", "sleepy", "wide"],
    mouth: ["smile", "grin", "flat", "o", "smirk"], beard: ["none", "none", "none", "stubble", "full", "moustache", "goatee"], brows: ["thin", "thick", "angry"] };
  const FACE = { ...FACE_BASE, beard: ["none", "stubble", "full", "moustache", "goatee"],
    hair: [...FACE_BASE.hair, "dreads", "cornrows", "braids", "ponytail", "pigtails", "spacebuns", "wavy", "bob", "fringe", "quiff", "spiky", "undercut", "mullet", "receding"],
    hat: ["none", "cap", "beanie", "headband", "bandana", "hijab"], acc: ["none", "glasses", "shades", "goggles", "paint", "strip", "earrings"] };
  function hash32(s) { let h = 2166136261; for (const ch of String(s)) { h ^= ch.codePointAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }
  function faceSpec(seed, kit = {}, over = {}) {
    let a = hash32(seed) || 1;
    const rnd = () => { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
    const pick = (l) => l[Math.floor(rnd() * l.length)];
    const s = { skin: pick(SKINS), hair: pick(FACE_BASE.hair), hairCol: rnd() < 0.1 ? pick(FUN_HAIRS) : pick(HAIRS), eyes: pick(FACE_BASE.eyes), mouth: pick(FACE_BASE.mouth),
      beard: pick(FACE_BASE.beard), brows: pick(FACE_BASE.brows), band: rnd() < 0.18, bg: pick(BGS), freckles: rnd() < 0.15 };
    s.c1 = String(kit.c1 || "e56e56").replace("#", ""); s.c2 = String(kit.c2 || "ffffff").replace("#", ""); s.pattern = kit.pattern || "solid";
    return Object.assign(s, over);
  }
  const INK = "#2b2421";                                            // solid: outlines that cross (curls, braids) stay one tone
  const SHIRT = "M5 101C7 86 13 82 24 79L40 73L50 80L60 73L76 79C87 82 93 86 95 101z", HEAD = "M50 22C64 22 71 32 71 46C71 60 62 72 50 72C38 72 29 60 29 46C29 32 36 22 50 22z";
  // hair that stands or falls over the forehead, drawn over the head's outline: [its shape, its shine]
  const TOPS = {
    quiff: ["M29 43Q22 13 46 14Q77 7 71 43Q69 32 60 30Q48 33 36 30Q31 33 29 43z", "M36 23q7-5 16-4"],
    spiky: ["M29 41L24 25L34 27L35 13L46 20L54 8L60 20L71 13L68 26L77 25L71 41Q50 28 29 41z", "M40 19l3 6M55 14l1 8"],
    fringe: ["M28 47Q22 16 50 17Q78 16 72 47L66 37L60 42L54 36L48 42L42 36L36 42L33 38z", "M36 25q7-5 16-4"],
    bob: ["M28 52Q21 17 50 17Q79 17 72 52L67 38Q50 35 33 38z", "M35 25q7-5 16-4"],
    undercut: ["M33 33Q29 14 53 15Q74 16 70 34Q58 24 33 33z", "M41 22q6-3 14-2"],
    side: ["M29 42Q25 17 50 18Q75 18 71 41Q66 31 54 29Q42 36 29 42z", "M38 25q6-4 13-3"],
    receding: ["M28 50Q25 35 34 29Q36 40 32 50zM72 50Q75 35 66 29Q64 40 68 50z", ""],
    mohawk: ["M44 13Q50 9 56 13V36Q50 34 44 36z", "M48 16v10"],
  };
  // the face in the square (x, y, size): background (not when sp.bare), hair behind, shirt, neck, ears, head, hair, features, headwear.
  // Shapes are SVG paths in a 100 x 100 square. sp.num: a shirt number on the chest.
  function face(ctx, x, y, size, sp) {
    const u = size / 100, skin = rgb(sp.skin), skinCss = css(skin), hairCss = "#" + sp.hairCol, c1 = "#" + sp.c1, c2 = "#" + sp.c2;
    const hat = sp.hat && sp.hat !== "none" ? sp.hat : "", acc = sp.acc || "", hijab = hat === "hijab", lidded = !!hat && hat !== "headband";
    const hair = hijab ? "" : sp.hair, lw = Math.max(1 / u, 1.8);
    const P = (d) => new Path2D(d);
    const E = (cx, cy, rx, ry) => { const p = new Path2D(); p.ellipse(cx, cy, rx, ry, 0, 0, 2 * Math.PI); return p; };
    const R = (rx, ry, w, h, r) => { const p = new Path2D(); p.roundRect(rx, ry, w, h, r); return p; };
    const fill = (p, col, a = 1) => { ctx.globalAlpha = a; ctx.fillStyle = col; ctx.fill(p); ctx.globalAlpha = 1; };
    const line = (p, col = INK, w = lw, a = 1) => { ctx.globalAlpha = a; ctx.strokeStyle = col; ctx.lineWidth = w; ctx.stroke(p); ctx.globalAlpha = 1; };
    const shape = (p, col) => { fill(p, col); line(p); };
    const shine = (d, a = 0.22) => line(P(d), "#fff", 2, a);
    ctx.save();
    ctx.beginPath(); ctx.rect(x, y, size, size); ctx.clip();
    ctx.translate(x, y); ctx.scale(u, u); ctx.lineJoin = ctx.lineCap = "round";
    if (!sp.bare) {                                                 // two tones split on a diagonal, with a soft disc behind the head
      fill(P("M0 0H100V100H0z"), "#" + sp.bg[0]); fill(P("M100 0V100H0z"), "#" + sp.bg[1], 0.55); fill(E(50, 46, 40, 40), "#fff", 0.18);
    }
    // ---- behind the head
    if (hijab) shape(P("M50 11Q20 11 21 48Q18 74 29 86H71Q82 74 79 48Q80 11 50 11z"), c1);
    if (hair === "afro") { if (lidded) { shape(E(27, 50, 9, 12), hairCss); shape(E(73, 50, 9, 12), hairCss); } else { shape(E(50, 38, 33, 30), hairCss); shine("M27 26q8-11 21-13"); } }
    if (hair === "curly" && lidded) for (const [cx, cy] of [[27, 42], [26, 50], [73, 42], [74, 50]]) shape(E(cx, cy, 5.5, 5.5), hairCss);
    if (hair === "long") { shape(P("M36 24H64Q76 28 75 44V70Q74 78 66 78H34Q26 78 25 70V44Q24 28 36 24z"), hairCss); shine("M28.5 46v16", 0.16); }
    if (hair === "wavy") { shape(P("M30 32q-11 9-5 17q-8 8-2 15q-7 9 3 17h48q10-8 3-17q6-7-2-15q6-8-5-17z"), hairCss); shine("M27 52q-3 5 0 9M74 52q3 5 0 9"); }
    if (hair === "bob") shape(R(24, 24, 52, 45, 19), hairCss);
    if (hair === "mullet") shape(P("M30 40h40l3 34q-5 8-11 5H38q-6 3-11-5z"), hairCss);
    if (hair === "ponytail") { shape(P("M62 22q27-2 24 30q-2 16-11 22q3-26-13-38z"), hairCss); shine("M76 30q5 8 3 20"); }
    if (hair === "pigtails") { shape(E(20, 60, 8, 15), hairCss); shape(E(80, 60, 8, 15), hairCss); shine("M17 53q-2 6 0 11M78 53q-2 6 0 11"); }
    if (hair === "spacebuns" && !lidded) { shape(E(31, 21, 10, 9.5), hairCss); shape(E(69, 21, 10, 9.5), hairCss); shine("M26 18q3-4 7-4M64 18q3-4 7-4"); }
    if (hair === "dreads") for (const [hx, h] of [[22, 38], [28, 45], [66, 45], [72, 38]]) shape(R(hx, 32, 7, h, 3.5), hairCss);
    if (hair === "braids") for (let i = 0; i < 4; i++) for (const bx of [25, 75]) shape(E(bx, 56 + i * 7.5, 5, 4.6), hairCss);
    // ---- the shirt in the kit's colours (pattern and a side shadow clipped to it), its number, the neck and the collar
    const shirt = P(SHIRT);
    fill(shirt, c1);
    ctx.save(); ctx.clip(shirt); ctx.fillStyle = c2;
    if (sp.pattern === "stripes" || sp.pattern === "chevron") { ctx.fillRect(26, 70, 10, 32); ctx.fillRect(64, 70, 10, 32); }
    else if (sp.pattern === "halves") ctx.fillRect(50, 70, 50, 32);
    else if (sp.pattern === "hoops" || sp.pattern === "band") ctx.fillRect(0, 88, 100, 7);
    fill(P("M58 70H100V102H70Q68 84 58 78z"), "#000", 0.16);
    ctx.restore();
    line(shirt); line(P("M19 89q2 6 1 12M81 89q-2 6-1 12"), INK, 1.4, 0.5);
    if (hijab) shape(P("M30 70Q50 90 70 70L72 82Q50 97 28 82z"), c1);
    else {
      fill(P("M41 62V75L50 83L59 75V62z"), skinCss); fill(P("M41 64Q50 78 59 64V75L50 81L41 72z"), "#000", 0.24); line(P("M41 66V74M59 66V74"));
      shape(P("M38.5 73.5L50 85L61.5 73.5L58 71.5L50 79.5L42 71.5z"), c2);
    }
    if (sp.num) {
      ctx.font = '800 12px "Avenir Next Condensed", "Roboto Condensed", "Arial Narrow", sans-serif'; ctx.textAlign = "center"; ctx.textBaseline = "alphabetic";
      ctx.strokeStyle = INK; ctx.lineWidth = 2.4; ctx.strokeText(sp.num, 25, 95); ctx.fillStyle = "#fff"; ctx.fillText(sp.num, 25, 95);
    }
    // ---- ears and head, with a side shadow and cheeks
    if (!hijab) { for (const ex of [29, 71]) shape(E(ex, 49, 4.6, 6.2), skinCss); line(P("M28.5 46.5q2 2 .5 5M71.5 46.5q-2 2-.5 5"), INK, 1.1, 0.4); }
    const head = P(HEAD), top = !lidded && TOPS[hair];
    fill(head, skinCss);
    ctx.save(); ctx.clip(head);
    fill(P("M63 20Q68 48 52 74H80V20z"), "#000", 0.09);
    for (const cx of [37, 63]) fill(E(cx, 57, 4.5, 3), "#f0553f", 0.18);
    if (sp.beard === "full" || sp.beard === "stubble") fill(P("M28 52Q31 61 40 60Q50 57 60 60Q69 61 72 52V80H28z"), hairCss, sp.beard === "stubble" ? 0.28 : 1);
    if (hair && hair !== "bald" && hair !== "receding" && !(top && !["undercut", "mohawk"].includes(hair)))
      fill(lidded ? P("M27 30H73V46Q71 48 70 50L67 40H33L30 50Q29 48 27 46z") : P("M20 10H80V43Q50 27 20 43z"), hairCss, { buzz: 0.75, mohawk: 0.3, undercut: 0.4 }[hair] || 1);
    if (hair === "receding" && lidded) fill(P("M27 36h5.5l-1 13H27zM73 36h-5.5l1 13H73z"), hairCss);
    ctx.restore();
    line(head);
    // ---- hair on top
    if (top) { shape(P(top[0]), hairCss); if (top[1]) shine(top[1]); }
    if (!lidded) {
      if (hair === "bun") { shape(E(50, 18, 8.5, 7.5), hairCss); shine("M46 15q2-2 5-2"); }
      if (hair === "curly") for (let i = 0; i <= 8; i++) { const a = Math.PI * (1.05 + (0.9 * i) / 8); shape(E(50 + Math.cos(a) * 21, 41 + Math.sin(a) * 21, 6.8, 6.8), hairCss); }
      if (hair === "dreads") { [[33, 19.5, 19], [41.5, 17.5, 17], [50.5, 17.5, 19], [59, 19.5, 17]].forEach(([hx, hy, h]) => shape(R(hx, hy, 7.6, h, 3.8), hairCss)); shine("M45 21v7M54 21v9", 0.16); }
      if (hair === "cornrows") line(P("M37 25Q32 30 31 37M43.5 23Q40 28 39 34M50 22V32M56.5 23Q60 28 61 34M63 25Q68 30 69 37"), skinCss, 1.6);
      if (hair === "pigtails") line(P("M50 22.5V31"), skinCss, 1.6);
      if (["short", "long", "ponytail", "spacebuns", "wavy", "mullet", "braids"].includes(hair)) shine("M36 29q6-5 14-5");
    }
    // ---- brows, eyes, nose, freckles, mouth, beard
    const darkBrow = ["bald", "receding"].includes(sp.hair) || sp.hairCol === "efe0b0" || hijab;
    line(P(sp.brows === "angry" ? "M37 40L46 43M63 40L54 43" : "M37 42Q41.5 38.8 46 41.8M63 42Q58.5 38.8 54 41.8"), darkBrow ? css(darkened(skin, 0.55)) : hairCss, sp.brows === "thick" ? 3.4 : 2.3);
    if (acc === "paint") for (const s of [1, -1]) { ctx.save(); if (s < 0) { ctx.translate(100, 0); ctx.scale(-1, 1); } fill(P("M32 54.5l11 1v2.6l-11-1z"), c1); fill(P("M32.6 58.2l10 .9v2.6l-9-.8z"), "#fff"); ctx.restore(); }
    for (const ex of [41.5, 58.5]) {
      if (sp.eyes === "round" || sp.eyes === "wide") {
        const w = sp.eyes === "wide", eye = E(ex, 49.2, w ? 4.6 : 3.8, w ? 4.1 : 3.5);
        fill(eye, "#fff"); line(eye, INK, Math.max(0.6 / u, 1)); fill(E(ex + 0.4, 49.5, 2.1, 2.3), "#2a1c16"); fill(E(ex + 1.2, 48.6, 0.7, 0.7), "#fff");
      } else if (sp.eyes === "sleepy") line(P(`M${ex - 3.6} 49Q${ex} 52 ${ex + 3.6} 49`), "#1d1d1d", 2.1);
      else { fill(E(ex, 49.5, 2.4, 2.8), "#1d1d1d"); fill(E(ex + 0.8, 48.6, 0.7, 0.7), "#fff"); }
    }
    line(P("M50.5 51Q54 56.6 49.4 57.8"), "#000", 1.7, 0.3);
    if (sp.freckles) for (const [fx, fy] of [[36, 55], [39, 57], [37.5, 59], [61, 57], [64, 55], [62.5, 59]]) fill(E(fx, fy, 0.75, 0.75), css(darkened(skin, 0.35)));
    if (sp.beard === "goatee") fill(E(50, 69, 5, 3.6), hairCss);
    const lip = "#4a2620";
    if (sp.mouth === "grin") { const m = P("M42.5 61.5Q50 64 57.5 61.5Q55.5 68.5 50 68.5Q44.5 68.5 42.5 61.5z"); fill(m, "#fff"); line(m, lip, 1.8); }
    else if (sp.mouth === "o") fill(E(50, 64, 2.8, 3.2), "#5a2a24");
    else line(P({ flat: "M45 64H55", smirk: "M45 64Q52 65.5 56 61.5" }[sp.mouth] || "M43.5 62.5Q50 67.5 56.5 62.5"), lip, 2);
    if (sp.beard === "moustache" || sp.beard === "full") { const m = P("M42 61.5Q50 56 58 61.5Q50 59.5 42 61.5z"); fill(m, hairCss); line(m, INK, 1); }
    // ---- headwear in the shirt's colours (band: the headband some players have by birth, in the second colour)
    if (sp.band && !hat) { const b = P("M29.8 36Q50 29.5 70.2 36L70.8 42Q50 35.5 29.2 42z"); shape(b, c2); }
    if (hat === "headband") shape(P("M29.5 36Q50 29 70.5 36L71 42.5Q50 35.5 29 42.5z"), c1);
    if (hijab) { const h = P("M50 11Q20 11 21 48Q21 70 50 80Q79 70 79 48Q80 11 50 11zM50 27Q68 27 67 48Q66 69 50 70Q34 69 33 48Q32 27 50 27z"); ctx.fillStyle = c1; ctx.fill(h, "evenodd"); line(h); shine("M30 30q6-11 17-13"); }
    if (hat === "cap") { shape(P("M28 37Q26 13 50 13Q74 13 72 37z"), c1); line(P("M50 13V30M39 15q-5 8-5 19M61 15q5 8 5 19"), INK, 1, 0.35); shape(P("M27 36Q50 27 83 33Q88 40 77 40Q50 33 27 39z"), c2); }
    if (hat === "beanie") { shape(E(50, 11, 6, 5.5), c2); shape(P("M28 35Q27 14 50 14Q73 14 72 35z"), c1); shape(R(26, 31, 48, 8.5, 3.5), c2); line(P("M34 33v4.5M42 33v4.5M50 33v4.5M58 33v4.5M66 33v4.5"), INK, 1, 0.35); }
    if (hat === "bandana") { shape(P("M70 33l12-5l-3 8l5 6l-14-3z"), c1); shape(P("M29 40Q27 16 50 16Q73 16 71 40Q50 29 29 40z"), c1); [[38, 27], [46, 22], [54, 27], [62, 22]].forEach(([dx, dy]) => fill(E(dx, dy, 1.4, 1.4), c2)); }
    // ---- accessories
    if (acc === "glasses") { for (const gx of [33, 52]) { const g = R(gx, 43.5, 15, 12, 5); fill(g, "#fff", 0.25); line(g); } line(P("M48 48Q50 46.6 52 48M33 47l-4-1M67 47l4-1")); }
    if (acc === "shades") { shape(P("M32.5 44.5H48.5L47 52.5Q41 57.5 35 53zM51.5 44.5H67.5L65 53Q59 57.5 53 52.5z"), "#1c2027"); line(P("M48 46H52"), INK, 2.2); shine("M36 47.5h4M55 47.5h4", 0.5); }
    if (acc === "goggles") { line(P("M29.5 47H33M67 47H70.5"), c1, 5); const g = R(32.5, 43, 35, 13, 6.5); fill(g, "#bfe9ff", 0.72); line(g); shine("M37 46.5h6", 0.8); }
    if (acc === "strip") shape(R(44.5, 51.5, 11, 4, 2), "#f7efe2");
    if (acc === "earrings" && !hijab) for (const ex of [28.4, 71.6]) shape(E(ex, 57, 1.9, 1.9), "#ffd54a");
    ctx.restore();
  }
  function faceCanvas(spec, px, cls = "") {
    const cv = document.createElement("canvas"), dpr = window.devicePixelRatio || 1;
    cv.width = cv.height = Math.round(px * dpr); cv.style.width = cv.style.height = px + "px"; cv.className = "g-face " + cls;
    const ctx = cv.getContext("2d"); ctx.scale(dpr, dpr);
    face(ctx, 0, 0, px, spec);
    return cv;
  }
  // a player's face: the shirt in the colours of its first team (players without a team wear the colours of their kind)
  const KIND_KIT = { rules: { c1: "4f8fd8", c2: "ffffff" }, net: { c1: "5fb87a", c2: "1d3b2a" } };
  function playerFace(p, teamsById) {
    const t = p && (p.teams || []).map((id) => teamsById[id]).find(Boolean);
    const kit = t ? { c1: t.colors[0], c2: t.colors[1], pattern: t.kit } : KIND_KIT[p?.kind] || {};
    return faceSpec(p?.id || "", kit, p?.face || {});
  }
  // HTML of a face placeholder (like logoTag); fillFaces() draws them. data-spec (JSON) gives the face directly (your own player);
  // bare (faceTag) or spec.bare: without the background, for a card that has its own.
  const faceTag = (pid, px, cls = "", bare = false) => `<span class="g-face-slot ${cls}" data-face="${pid}"${bare ? ' data-bare="1"' : ""} data-px="${px}" style="width:${px}px;height:${px}px"></span>`;
  const faceTagSpec = (spec, px, cls = "") => `<span class="g-face-slot ${cls}" data-face="" data-spec="${encodeURIComponent(JSON.stringify(spec))}" data-px="${px}" style="width:${px}px;height:${px}px"></span>`;
  function fillFaces(root, playersById, teamsById) {
    for (const el of root.querySelectorAll("[data-face]")) {
      let spec = null;
      if (el.dataset.spec) { try { spec = JSON.parse(decodeURIComponent(el.dataset.spec)); } catch (e) {} }
      else { const p = playersById[el.dataset.face]; if (p) spec = { ...playerFace(p, teamsById), bare: !!el.dataset.bare }; }
      if (!spec) continue;
      const cv = faceCanvas(spec, Number(el.dataset.px), el.className.replace("g-face-slot", "").trim());
      el.replaceWith(cv);
    }
  }

  // ---------- kits (a disc with the team's pattern) ----------
  function kit(ctx, x, y, r, primary, secondary, pattern) {
    ctx.save(); ctx.beginPath(); ctx.arc(x, y, r, 0, 2 * Math.PI); ctx.fillStyle = primary; ctx.fill(); ctx.clip();
    ctx.fillStyle = secondary;
    if (pattern === "stripes") { ctx.fillRect(x - 0.55 * r, y - r, 0.35 * r, 2 * r); ctx.fillRect(x + 0.2 * r, y - r, 0.35 * r, 2 * r); }
    else if (pattern === "halves") ctx.fillRect(x, y - r, r, 2 * r);
    else if (pattern === "hoops") { ctx.fillRect(x - r, y - 0.55 * r, 2 * r, 0.35 * r); ctx.fillRect(x - r, y + 0.2 * r, 2 * r, 0.35 * r); }
    else if (pattern === "band") ctx.fillRect(x - 0.3 * r, y - r, 0.6 * r, 2 * r);
    else if (pattern === "chevron") { path(ctx, [[-1.2, -0.05], [0, 0.55], [1.2, -0.05], [1.2, -0.45], [0, 0.15], [-1.2, -0.45]].map(([px, py]) => [x + px * r, y + py * r])); ctx.fill(); }
    ctx.restore();
  }

  // ---------- star rating (0..5 in half steps), as SVG ----------
  function stars(n, size = 22) {
    const pts = (cx, cy, r) => Array.from({ length: 10 }, (_, i) => { const a = -Math.PI / 2 + (i * Math.PI) / 5, rr = i % 2 === 0 ? r : r * 0.42; return `${(cx + Math.cos(a) * rr).toFixed(2)},${(cy + Math.sin(a) * rr).toFixed(2)}`; }).join(" ");
    const r = size / 2, w = size * 5 + 16, id = "st" + Math.random().toString(36).slice(2, 8);
    let out = `<svg class="g-stars" width="${w}" height="${size + 2}" viewBox="0 0 ${w} ${size + 2}">`;
    for (let i = 0; i < 5; i++) {
      const cx = r + i * (size + 4), fill = Math.max(0, Math.min(1, n - i)), p = pts(cx, r + 1, r);
      out += `<polygon points="${p}" fill="var(--g-panel3)"/>`;
      if (fill >= 1) out += `<polygon points="${p}" fill="var(--g-accent)"/>`;
      else if (fill > 0) out += `<clipPath id="${id}${i}"><rect x="${cx - r - 1}" y="0" width="${2 * r * fill + 1}" height="${size + 2}"/></clipPath><polygon points="${p}" fill="var(--g-accent)" clip-path="url(#${id}${i})"/>`;
    }
    return out + "</svg>";
  }

  return { rgb, css, darkened, lightened, mix, dist, luminance, goalColour, logo, logoCanvas, logoTag, fillLogos, kit, stars, path,
    FACE, SKINS, HAIRS, FUN_HAIRS, faceSpec, face, faceCanvas, playerFace, faceTag, faceTagSpec, fillFaces, hash32 };
})();
