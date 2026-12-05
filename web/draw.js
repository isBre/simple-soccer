// Drawing shared by the game pages: colours, team logos and kits, star ratings.
// Logos are procedural: {shape: shield|circle|hex|diamond, pattern: solid|stripes|halves|chevron|band|quarters,
// symbol: none|star|bolt|crown|ring|cross, c1, c2, c3}.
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
  function shapePoints(shape, cx, cy, s) {
    const pts = [];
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
      default: return [];
    }
  }
  function path(ctx, pts, close = true) { ctx.beginPath(); pts.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y))); if (close) ctx.closePath(); }
  function fillOutlined(ctx, pts, fill) {
    path(ctx, pts); ctx.fillStyle = fill; ctx.fill();
    ctx.lineWidth = 1.2; ctx.strokeStyle = "rgba(0,0,0,0.55)"; ctx.stroke();
  }
  function symbol(ctx, cx, cy, s, sym, col) {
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
    symbol(ctx, cx, cy - s * 0.02, s * 0.42, spec.symbol || "none", c3);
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
  const SKINS = ["f7d7b8", "eebb92", "d9a06f", "b97a4c", "8d5a36", "5f3b24"];
  const HAIRS = ["1e1a17", "3b2416", "6b3e1f", "a5602a", "dca543", "efe0b0", "b8402c", "8c919b"];
  const FUN_HAIRS = ["2f7de1", "2bb673", "e04fa0", "8a5cf0"];
  const BGS = [["ffcf3f", "ff8a3d"], ["4fc3f7", "1e88e5"], ["81e07a", "2e9d57"], ["ff8fb1", "e2456f"], ["b49cff", "6a4fd8"], ["5fe0d0", "1b9e8f"],
    ["ffb74d", "e65100"], ["c5e86c", "7cb342"], ["90caf9", "5c6bc0"], ["ffab91", "d84315"]];
  const FACE = { hair: ["buzz", "short", "curly", "afro", "mohawk", "long", "bun", "bald", "side"], eyes: ["dot", "round", "sleepy", "wide"],
    mouth: ["smile", "grin", "flat", "o", "smirk"], beard: ["none", "none", "none", "stubble", "full", "moustache", "goatee"], brows: ["thin", "thick", "angry"] };
  function hash32(s) { let h = 2166136261; for (const ch of String(s)) { h ^= ch.codePointAt(0); h = Math.imul(h, 16777619); } return h >>> 0; }
  function faceSpec(seed, kit = {}, over = {}) {
    let a = hash32(seed) || 1;
    const rnd = () => { a = (a + 0x6d2b79f5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
    const pick = (l) => l[Math.floor(rnd() * l.length)];
    const s = { skin: pick(SKINS), hair: pick(FACE.hair), hairCol: rnd() < 0.1 ? pick(FUN_HAIRS) : pick(HAIRS), eyes: pick(FACE.eyes), mouth: pick(FACE.mouth),
      beard: pick(FACE.beard), brows: pick(FACE.brows), band: rnd() < 0.18, bg: pick(BGS), freckles: rnd() < 0.15 };
    s.c1 = String(kit.c1 || "e56e56").replace("#", ""); s.c2 = String(kit.c2 || "ffffff").replace("#", ""); s.pattern = kit.pattern || "solid";
    return Object.assign(s, over);
  }
  const ink = "rgba(0,0,0,0.7)";
  // the face in the square (x, y, size): background, hair behind, shirt, neck, ears, head, hair on top, features, beard, headband
  function face(ctx, x, y, size, sp) {
    const u = size / 100, X = (v) => x + v * u, Y = (v) => y + v * u;
    const skin = rgb(sp.skin), skinCss = css(skin), shade = css(darkened(skin, 0.18)), hairCss = "#" + sp.hairCol;
    const lw = Math.max(1, 2.2 * u);
    const outline = () => { ctx.lineWidth = lw; ctx.strokeStyle = ink; ctx.lineJoin = "round"; ctx.stroke(); };
    const ell = (cx, cy, rx, ry) => { ctx.beginPath(); ctx.ellipse(X(cx), Y(cy), rx * u, ry * u, 0, 0, 2 * Math.PI); };
    const poly = (pts) => path(ctx, pts.map(([px, py]) => [X(px), Y(py)]));
    ctx.save();
    ctx.beginPath(); ctx.rect(x, y, size, size); ctx.clip();
    // background: two tones split on a diagonal, with a soft ring behind the head
    ctx.fillStyle = "#" + sp.bg[0]; ctx.fillRect(x, y, size, size);
    poly([[100, 0], [100, 100], [0, 100]]); ctx.fillStyle = "#" + sp.bg[1]; ctx.globalAlpha = 0.55; ctx.fill(); ctx.globalAlpha = 1;
    ell(50, 46, 40, 40); ctx.fillStyle = "rgba(255,255,255,0.18)"; ctx.fill();
    // hair behind the head
    if (sp.hair === "afro") { ell(50, 38, 33, 30); ctx.fillStyle = hairCss; ctx.fill(); outline(); }
    if (sp.hair === "long") { ctx.beginPath(); ctx.roundRect(X(26), Y(26), 48 * u, 52 * u, 16 * u); ctx.fillStyle = hairCss; ctx.fill(); outline(); }
    // shirt in the kit's colours (pattern clipped to it) and a collar
    const shirt = [[8, 101], [12, 86], [22, 79], [40, 74], [50, 80], [60, 74], [78, 79], [88, 86], [92, 101]];
    poly(shirt); ctx.fillStyle = "#" + sp.c1; ctx.fill();
    ctx.save(); poly(shirt); ctx.clip(); ctx.fillStyle = "#" + sp.c2;
    if (sp.pattern === "stripes" || sp.pattern === "chevron") { ctx.fillRect(X(26), Y(70), 10 * u, 32 * u); ctx.fillRect(X(64), Y(70), 10 * u, 32 * u); }
    else if (sp.pattern === "halves") ctx.fillRect(X(50), Y(70), 50 * u, 32 * u);
    else if (sp.pattern === "hoops" || sp.pattern === "band") ctx.fillRect(X(0), Y(88), 100 * u, 7 * u);
    ctx.restore();
    poly(shirt); outline();
    // neck, then the collar over it
    ctx.beginPath(); ctx.roundRect(X(41), Y(60), 18 * u, 20 * u, 5 * u); ctx.fillStyle = shade; ctx.fill(); outline();
    poly([[39, 74], [50, 84], [61, 74], [57, 73], [50, 79], [43, 73]]); ctx.fillStyle = "#" + sp.c2; ctx.fill(); outline();
    // ears and head
    for (const ex of [29, 71]) { ell(ex, 49, 5, 6.5); ctx.fillStyle = skinCss; ctx.fill(); outline(); }
    ell(50, 47, 21, 25); ctx.fillStyle = skinCss; ctx.fill();
    // hair on top: a cap clipped to the head, its hairline by style
    const cap = (hl, dip = 8, alpha = 1) => {
      ctx.save(); ell(50, 47, 21.5, 25.5); ctx.clip();
      ctx.beginPath(); ctx.moveTo(X(0), Y(0)); ctx.lineTo(X(100), Y(0)); ctx.lineTo(X(100), Y(hl + dip));
      ctx.quadraticCurveTo(X(50), Y(hl - dip), X(0), Y(hl + dip)); ctx.closePath();
      ctx.globalAlpha = alpha; ctx.fillStyle = hairCss; ctx.fill(); ctx.restore();
    };
    if (sp.hair === "buzz") cap(34, 6, 0.75);
    else if (sp.hair === "short" || sp.hair === "afro" || sp.hair === "long") cap(35);
    else if (sp.hair === "bun") { cap(34); ell(50, 19, 8.5, 7.5); ctx.fillStyle = hairCss; ctx.fill(); outline(); }
    else if (sp.hair === "mohawk") { cap(34, 6, 0.3); ctx.beginPath(); ctx.roundRect(X(44), Y(11), 12 * u, 26 * u, 5 * u); ctx.fillStyle = hairCss; ctx.fill(); outline(); }
    else if (sp.hair === "curly") {
      cap(34);
      for (let i = 0; i <= 8; i++) { const ang = Math.PI * (1.05 + (0.9 * i) / 8); ell(50 + Math.cos(ang) * 21, 42 + Math.sin(ang) * 22, 6.5, 6.5); ctx.fillStyle = hairCss; ctx.fill(); outline(); }
    } else if (sp.hair === "side") {
      cap(33);
      ctx.beginPath(); ctx.moveTo(X(30), Y(36)); ctx.quadraticCurveTo(X(46), Y(20), X(72), Y(34)); ctx.quadraticCurveTo(X(52), Y(30), X(30), Y(40)); ctx.closePath();
      ctx.fillStyle = hairCss; ctx.fill(); outline();
    }
    ell(50, 47, 21, 25); outline();
    // headband across the forehead in the shirt's second colour
    if (sp.band) {
      ctx.save(); ell(50, 47, 21.5, 25.5); ctx.clip(); ctx.fillStyle = "#" + sp.c2; ctx.fillRect(X(25), Y(31), 50 * u, 6 * u);
      ctx.strokeStyle = ink; ctx.lineWidth = lw * 0.7; ctx.strokeRect(X(25), Y(31), 50 * u, 6 * u); ctx.restore();
    }
    // brows
    const browCol = sp.hair === "bald" || sp.hairCol === "efe0b0" ? css(darkened(skin, 0.55)) : hairCss;
    ctx.strokeStyle = browCol; ctx.lineCap = "round"; ctx.lineWidth = (sp.brows === "thick" ? 3.4 : 2.2) * u;
    for (const sgn of [-1, 1]) {
      ctx.beginPath();
      if (sp.brows === "angry") { ctx.moveTo(X(50 + sgn * 13), Y(40)); ctx.lineTo(X(50 + sgn * 4), Y(43)); }
      else { ctx.moveTo(X(50 + sgn * 13), Y(42)); ctx.quadraticCurveTo(X(50 + sgn * 8.5), Y(39), X(50 + sgn * 4), Y(42)); }
      ctx.stroke();
    }
    // eyes
    for (const ex of [41.5, 58.5]) {
      if (sp.eyes === "round" || sp.eyes === "wide") {
        ell(ex, 49, sp.eyes === "wide" ? 4.6 : 3.8, sp.eyes === "wide" ? 4 : 3.2); ctx.fillStyle = "#fff"; ctx.fill(); ctx.lineWidth = lw * 0.6; ctx.strokeStyle = ink; ctx.stroke();
        ell(ex + 0.6, 49.4, 1.9, 1.9); ctx.fillStyle = "#1d1d1d"; ctx.fill();
      } else if (sp.eyes === "sleepy") {
        ctx.beginPath(); ctx.moveTo(X(ex - 3.6), Y(49)); ctx.quadraticCurveTo(X(ex), Y(52), X(ex + 3.6), Y(49)); ctx.lineWidth = 2 * u; ctx.strokeStyle = "#1d1d1d"; ctx.stroke();
      } else { ell(ex, 49.5, 2.3, 2.6); ctx.fillStyle = "#1d1d1d"; ctx.fill(); }
    }
    // nose and cheeks
    ctx.beginPath(); ctx.moveTo(X(50), Y(51)); ctx.quadraticCurveTo(X(53.5), Y(57), X(49), Y(58)); ctx.lineWidth = 1.8 * u; ctx.strokeStyle = shade; ctx.stroke();
    for (const cx of [37, 63]) { ell(cx, 57, 4, 2.6); ctx.fillStyle = "rgba(240,90,90,0.18)"; ctx.fill(); }
    if (sp.freckles) for (const [fx, fy] of [[36, 55], [39, 57], [37.5, 59], [61, 57], [64, 55], [62.5, 59]]) { ell(fx, fy, 0.7, 0.7); ctx.fillStyle = css(darkened(skin, 0.35)); ctx.fill(); }
    // beard under the mouth
    if (sp.beard === "full" || sp.beard === "stubble") {
      ctx.save(); ell(50, 47, 21, 25); ctx.clip();
      ctx.beginPath(); ctx.moveTo(X(28), Y(52)); ctx.quadraticCurveTo(X(31), Y(61), X(40), Y(60)); ctx.quadraticCurveTo(X(50), Y(57), X(60), Y(60));
      ctx.quadraticCurveTo(X(69), Y(61), X(72), Y(52)); ctx.lineTo(X(72), Y(80)); ctx.lineTo(X(28), Y(80)); ctx.closePath();
      ctx.globalAlpha = sp.beard === "stubble" ? 0.28 : 1; ctx.fillStyle = hairCss; ctx.fill(); ctx.restore();
      ell(50, 47, 21, 25); outline();
    }
    if (sp.beard === "goatee") { ctx.beginPath(); ctx.ellipse(X(50), Y(69), 5 * u, 3.6 * u, 0, 0, 2 * Math.PI); ctx.fillStyle = hairCss; ctx.fill(); }
    // mouth
    ctx.lineWidth = 2 * u; ctx.strokeStyle = "#3a1f1a"; ctx.lineCap = "round";
    if (sp.mouth === "grin") {
      ctx.beginPath(); ctx.moveTo(X(43), Y(62)); ctx.quadraticCurveTo(X(50), Y(70), X(57), Y(62)); ctx.closePath(); ctx.fillStyle = "#fff"; ctx.fill(); ctx.stroke();
    } else if (sp.mouth === "o") { ell(50, 64, 2.6, 3); ctx.fillStyle = "#5a2a24"; ctx.fill(); }
    else if (sp.mouth === "flat") { ctx.beginPath(); ctx.moveTo(X(45), Y(64)); ctx.lineTo(X(55), Y(64)); ctx.stroke(); }
    else if (sp.mouth === "smirk") { ctx.beginPath(); ctx.moveTo(X(45), Y(64)); ctx.quadraticCurveTo(X(52), Y(65.5), X(56), Y(61.5)); ctx.stroke(); }
    else { ctx.beginPath(); ctx.moveTo(X(44), Y(62.5)); ctx.quadraticCurveTo(X(50), Y(67.5), X(56), Y(62.5)); ctx.stroke(); }
    if (sp.beard === "moustache" || sp.beard === "full") {
      ctx.beginPath(); ctx.moveTo(X(42), Y(61.5)); ctx.quadraticCurveTo(X(50), Y(56), X(58), Y(61.5)); ctx.quadraticCurveTo(X(50), Y(59.5), X(42), Y(61.5));
      ctx.fillStyle = hairCss; ctx.fill(); ctx.lineWidth = lw * 0.5; ctx.strokeStyle = ink; ctx.stroke();
    }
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
  // HTML of a face placeholder (like logoTag); fillFaces() draws them. data-spec (JSON) gives the face directly (your own player).
  const faceTag = (pid, px, cls = "") => `<span class="g-face-slot ${cls}" data-face="${pid}" data-px="${px}" style="width:${px}px;height:${px}px"></span>`;
  const faceTagSpec = (spec, px, cls = "") => `<span class="g-face-slot ${cls}" data-face="" data-spec="${encodeURIComponent(JSON.stringify(spec))}" data-px="${px}" style="width:${px}px;height:${px}px"></span>`;
  function fillFaces(root, playersById, teamsById) {
    for (const el of root.querySelectorAll("[data-face]")) {
      let spec = null;
      if (el.dataset.spec) { try { spec = JSON.parse(decodeURIComponent(el.dataset.spec)); } catch (e) {} }
      else { const p = playersById[el.dataset.face]; if (p) spec = playerFace(p, teamsById); }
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
    FACE, SKINS, HAIRS, faceSpec, face, faceCanvas, playerFace, faceTag, faceTagSpec, fillFaces, hash32 };
})();
