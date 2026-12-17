// The Game (web/game.js has the overview): a player's numbers as the pages draw them, shared by the player page and yours (players.js)
// and Ranked (ranked.js): a metric's row (statRow) with the spread of all the players under it (spread), the heatmap (heatPitch), the
// grade (gradeBlock, gradeBars) and an Elo over time (eloChart). The numbers come from elo/metrics.py card (docs/match_metrics.md).
import { esc } from "./core.js";

export const STAT_GROUPS = ["Attack", "Creating", "Passing", "Dribbling", "Defending", "Keeping", "Work"];
export const STYLE_GROUPS = ["Position", "Talk"];                    // no better side: where it stands and what it calls
export const TOP_COLORS = ["#5b9bf0", "#f08a4b", "#3cc488", "#ad7ff0", "#e86a9a"];   // the strongest players, marked on a spread
const num = (v, dec) => v.toFixed(dec).replace("-", "−");

// the number of a metric and, small, what it rests on: a ratio's count ("73% 338 passes"); `full`: a rate's 95% interval too
function statValue(m, full) {
  const pct = m.key.endsWith("_pct");
  const v = pct ? Math.round(m.v) + "%" : Math.abs(m.v) >= 1000 ? Math.round(m.v).toLocaleString("en") : num(m.v, m.dec);
  if (m.of && m.n != null) return `${v}<small>${Number(m.n).toLocaleString("en")} ${esc(m.of)}</small>`;
  if (!full || m.ci == null) return v;
  const dec = m.ci > 0 && m.ci < 0.5 * 10 ** -m.dec ? m.dec + 1 : m.dec;                       // an interval that would round to 0
  return `${v}<small>±${m.ci >= 1000 ? Math.round(m.ci).toLocaleString("en") : m.ci.toFixed(dec)}</small>`;
}
// one metric: the label, the number per 90 s, a bar of where it stands among the players of that size (turned so that full is best;
// a metric without a better side is grey and the bar is just how high it is), the median as a notch, and "top 17%" / "bottom 8%".
// `full`: with the interval; `open` (true / false): the row is a button that shows its spread
export function statRow(m, shown, { full = false, open = null } = {}) {
  const p = m.better ? m.dir_pct : m.pct;
  const where = !shown || p == null ? "" : p >= 50 ? `top ${Math.max(1, 100 - p)}%` : `bottom ${Math.max(1, p)}%`;
  const tip = (m.hint ? m.hint + ". " : "") + (p == null ? "" : m.better ? `Better than ${p}% of the players` : `Higher than ${p}% of the players (a style: no better side)`);
  const tag = open == null ? "div" : "button";
  return `<${tag} class="pl-pr${m.better ? "" : " style"}${open ? " open" : ""}" title="${esc(tip)}"${open == null ? "" : ` type="button" data-metric="${esc(m.key)}" aria-expanded="${open}"`}><span>${esc(m.label)}</span><b>${statValue(m, full)}</b>
    <i>${shown && p != null ? `<b style="width:${Math.max(2, p)}%"></b>` : ""}<u></u></i><em>${where}</em></${tag}>`;
}

const quantile = (xs, q) => { const a = [...xs].sort((x, y) => x - y), p = (a.length - 1) * q, i = Math.floor(p); return a[i] + (a[Math.min(i + 1, a.length - 1)] - a[i]) * (p - i); };
// how a metric is spread over the players of the size (m.values): a kernel density of their values, the player as a line and the
// strongest players (top: [{name, elo, v: {key: value}}]) as dots on the curve; under it the count in words and the typical range
export function spread(m, top, me) {
  const vals = m.values || [], v = m.v, n = vals.length;
  if (n < 2 || v == null) return '<div class="pl-spread"><p>No other player to compare with yet.</p></div>';
  // Silverman's bandwidth: a curve that follows the data, two humps where there are two groups (no fitted bell)
  const q1 = quantile(vals, 0.25), q3 = quantile(vals, 0.75), mean = vals.reduce((a, b) => a + b, 0) / n, sd = Math.sqrt(vals.reduce((a, b) => a + (b - mean) ** 2, 0) / (n - 1));
  const range = Math.max(...vals) - Math.min(...vals) || Math.abs(mean) || 1, h = Math.max(0.9 * Math.min(sd, (q3 - q1) / 1.34 || sd) * n ** -0.2, range / 25);
  const dens = (x) => vals.reduce((a, xi) => a + Math.exp(-0.5 * ((x - xi) / h) ** 2), 0);
  const floor = Math.min(v, ...vals) >= 0 ? 0 : -Infinity, lo = Math.max(floor, Math.min(v, ...vals) - 2 * h), hi = Math.max(v, ...vals) + 2 * h;   // counts never go below zero
  const W = 320, H = 58, base = H - 6, X = (x) => 6 + ((x - lo) / (hi - lo)) * (W - 12);
  const xs = Array.from({ length: 81 }, (_, i) => lo + ((hi - lo) * i) / 80), most = Math.max(...xs.map(dens)) || 1, Y = (x) => base - (dens(x) / most) * (base - 6);
  const line = xs.map((x, i) => (i ? "L" : "M") + X(x).toFixed(1) + "," + Y(x).toFixed(1)).join("");
  const dots = top.map((t, i) => (t.v[m.key] == null ? "" : `<circle cx="${X(t.v[m.key]).toFixed(1)}" cy="${Y(t.v[m.key]).toFixed(1)}" r="4.5" fill="${TOP_COLORS[i]}"><title>${esc(t.name)} (Elo ${t.elo}): ${num(t.v[m.key], m.dec)}</title></circle>`)).join("");
  const below = vals.filter((x) => x < v).length, above = vals.filter((x) => x > v).length, tie = n - below - above;
  const say = (m.better === "lower" ? `Lower than ${above} of ${n} players` : `Higher than ${below} of ${n} players`) + (tie > 1 ? `, level with ${tie - 1}` : "");
  return `<div class="pl-spread"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(say)}"><path d="${line}L${X(hi).toFixed(1)},${base}L${X(lo).toFixed(1)},${base}Z" class="area"/><path d="${line}" class="curve"/>
    <line x1="6" x2="${W - 6}" y1="${base}" y2="${base}" class="axis"/>${dots}<line x1="${X(v).toFixed(1)}" x2="${X(v).toFixed(1)}" y1="3" y2="${base}" class="me"><title>${esc(me)}: ${num(v, m.dec)}</title></line></svg>
    <p><span>${say}</span><span>typical ${num(q1, m.dec)} to ${num(q3, m.dec)}</span></p></div>`;
}

// one heatmap on a pitch, in the Game's colours: shares of its play time per cell, its side attacking right. part: "all", "in" (its side has
// the ball) or "out"; depth, med (-1 own goal line .. +1 the other): marks under the pitch for its average place and the median player's
export function heatPitch(h, part = "all", depth = null, med = null) {
  const W = 480, H = 226, cw = W / h.gx, ch = H / h.gy, grid = h[part] || h.all, mx = Math.max(...grid, 1e-9);
  let g = `<rect width="${W}" height="${H}" rx="8" fill="var(--g-panel2)"/>`;
  grid.forEach((v, i) => { if (v > 0) g += `<rect x="${((i % h.gx) * cw).toFixed(1)}" y="${(Math.floor(i / h.gx) * ch).toFixed(1)}" width="${cw.toFixed(1)}" height="${ch.toFixed(1)}" fill="var(--g-accent)" opacity="${(0.04 + 0.92 * (v / mx)).toFixed(3)}"><title>${(100 * v).toFixed(1)}% of the time</title></rect>`; });
  const box = H * 0.63, bw = W * 0.13;
  g += `<g fill="none" stroke="color-mix(in srgb, var(--g-text) 22%, transparent)" stroke-width="1.5"><rect x="1" y="1" width="${W - 2}" height="${H - 2}" rx="8"/><line x1="${W / 2}" x2="${W / 2}" y1="0" y2="${H}"/><circle cx="${W / 2}" cy="${H / 2}" r="${H * 0.18}"/>
    <rect x="0" y="${(H - box) / 2}" width="${bw}" height="${box}"/><rect x="${W - bw}" y="${(H - box) / 2}" width="${bw}" height="${box}"/></g>`;
  const mark = (d, cls, t) => { const x = Math.max(8, Math.min(W - 8, ((d + 1) / 2) * W)); return `<path d="M${x - 7},${H + 15}L${x + 7},${H + 15}L${x},${H + 3}Z" class="${cls}"><title>${t} ${num(d, 2)}</title></path>`; };
  if (med != null) g += mark(med, "med", "The median player's average depth");
  if (depth != null) g += mark(depth, "me", "Its average depth");
  return `<svg class="pl-heat" viewBox="0 0 ${W} ${H + (depth != null || med != null ? 17 : 0)}" role="img" aria-label="Where it plays: a heatmap of its time on the pitch, attacking right">${g}</svg>`;
}

const pts = (v) => (v < -0.005 ? "−" : v > 0.005 ? "+" : "") + Math.abs(v).toFixed(2);
// the grade of a card (elo/metrics.py grades or outside_grade): its average match, 3 to 10 with 6.0 to start, and the points each kind
// of action gives it per match; nothing without one
export function gradeBlock(g, of = "its") {
  if (!g || g.grade == null) return "";
  const pm = g.grade_n > 1 ? ` ± ${((g.grade_hi - g.grade_lo) / 2).toFixed(2)}` : "";
  return `<div class="pl-grade" title="Graded as in soccer: 6 to start each match, good actions add, mistakes subtract. It compares ${of} play with the others on the pitch, not strength: that is the Elo."><b>${g.grade.toFixed(2)}</b><span>Average grade${pm}<small>${g.grade_n} graded match${g.grade_n === 1 ? "" : "es"} · ${Math.round(100 * g.good)}% at 7 or more · best ${g.best.toFixed(1)}</small></span></div>
    <div class="pl-chips pl-gparts">${g.parts.map((x) => `<span class="pl-chip" title="points per match">${esc(x.label)} ${pts(x.v)}</span>`).join("")}</div>`;
}

// what a grade is made of: the points per match of each kind of action as a bar from a common zero, the most helpful first
export function gradeBars(g) {
  const xs = [...g.parts].sort((a, b) => b.v - a.v), lo = Math.min(0, ...xs.map((x) => x.v)), hi = Math.max(0, ...xs.map((x) => x.v)), span = hi - lo || 1, at = (v) => (100 * (v - lo)) / span;
  return `<div class="pl-gbars" title="Points per match: good actions add, mistakes subtract">${xs.map((x) => `<div><span>${esc(x.label)}</span><i><b class="${x.v < 0 ? "bad" : ""}" style="left:${at(Math.min(0, x.v)).toFixed(1)}%;width:${((100 * Math.abs(x.v)) / span).toFixed(1)}%"></b><u style="left:${at(0).toFixed(1)}%"></u></i><em>${pts(x.v)}</em></div>`).join("")}</div>`;
}

// an Elo after each match (or round of matches) into `host`, as large as it is: a line on the scale of its own values, the 95% band behind it
// when the points have one (pm; cut where it leaves the chart). `full`: with the scale's lines and their numbers; `time`: the points
// ({t, elo}) lie at their time, with the days under them; `what`: what the line is, for a screen reader
const day = (t) => new Date(t).toLocaleDateString(undefined, { day: "numeric", month: "short" });
export function eloChart(host, hist, full = false, { time = false, what = "Your Elo after each match", none = "No matches yet", one = "One match so far" } = {}) {
  const pts = hist.filter((h) => h.elo != null);
  if (pts.length < 2) { host.innerHTML = `<div class="ds-empty">${pts.length ? one : none}</div>`; return; }
  const draw = () => {
    const W = host.clientWidth, H = Math.max(60, host.clientHeight), L = full ? 40 : 4, R = 8, B = time ? 20 : 0;
    const es = pts.map((h) => h.elo), mid = (Math.min(...es) + Math.max(...es)) / 2, half = Math.max(full ? 60 : 30, (Math.max(...es) - Math.min(...es)) * 0.65), lo = mid - half, hi = mid + half;
    const ts = time ? pts.map((h) => new Date(h.t).getTime()) : pts.map((_, i) => i), t0 = ts[0], span = ts[ts.length - 1] - t0 || 1;
    const x = (i) => L + ((ts[i] - t0) * (W - L - R)) / span, y = (v) => Math.max(-2, Math.min(H - B + 2, H - B - 4 - ((v - lo) * (H - B - 8)) / (hi - lo)));
    const step = [10, 20, 50, 100, 200, 500, 1000].find((k) => (hi - lo) / k <= 5) || 2000, marks = [];
    if (full) for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) marks.push(v);
    const line = pts.map((h, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(h.elo).toFixed(1)}`).join("");
    const band = pts.map((h, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(h.elo + (h.pm || 0)).toFixed(1)}`).join("") + pts.slice().reverse().map((h, k) => `L${x(pts.length - 1 - k).toFixed(1)},${y(h.elo - (h.pm || 0)).toFixed(1)}`).join("") + "Z";
    const last = pts.length - 1, days = time ? [0, 1, 2, 3, 4].map((k) => ({ x: L + (k * (W - L - R)) / 4, t: day(t0 + (k * span) / 4), at: k ? (k === 4 ? "end" : "middle") : "start" })).filter((d, k, all) => !k || d.t !== all[k - 1].t) : [];
    const dot = (h, i) => (time ? `<circle cx="${x(i)}" cy="${y(h.elo)}" r="${i === last ? 5 : 6}" class="${i === last ? "dot" : "ghost"}"><title>${esc(new Date(h.t).toLocaleString())}: ${Math.round(h.elo)}</title></circle>`
      : `<circle cx="${x(i)}" cy="${y(h.elo)}" r="${i === last ? 5 : 3}" class="dot"><title>Match ${i + 1}: ${Math.round(h.elo)} ± ${Math.round(h.pm || 0)}</title></circle>`);
    host.innerHTML = `<svg class="rnk-chart" width="${W}" height="${H}" role="img" aria-label="${esc(what)}: ${Math.round(es[0])} to ${Math.round(es[last])}">${full && pts.some((h) => h.pm) ? `<path d="${band}" class="band"/>` : ""}
      ${marks.map((v) => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join("")}${days.map((d) => `<text x="${d.x}" y="${H - 4}" text-anchor="${d.at}">${esc(d.t)}</text>`).join("")}<path d="${line}" class="line"/>
      ${full ? pts.map(dot).join("") : `<circle cx="${x(last)}" cy="${y(es[last])}" r="4" class="dot"/>`}</svg>`;
  };
  draw();
  let was = host.clientWidth + "x" + host.clientHeight;
  const seen = new ResizeObserver(() => { const at = host.clientWidth + "x" + host.clientHeight; if (!host.isConnected) seen.disconnect(); else if (at !== was) { was = at; draw(); } });
  seen.observe(host);
}
