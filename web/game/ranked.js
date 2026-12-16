// The Game (web/game.js has the overview): Ranked, your own Elo per size (web/backend/ranked.py, elo/ranked.py).
// Every match is a rated pickup: you on one spot of a random side, the others drawn near your Elo from every player of that size
// (a net made by a run takes part as soon as it is promoted), 3 minutes in the arena. Your Elo is fitted against everyone's current
// ratings held fixed; it never moves theirs. A drawn match waits until it is played (no reroll); leaving it after the kickoff is a loss.
// Two sections, one size for both (the switcher in the bar shows your Elo at each). Play (#/game/ranked) is the lobby: your card and
// record on the left, on the right the cards of the players nearest your Elo, until "Find match" deals both sides (face down, then turned
// over) and "Kick off" starts it. Stats (#/game/ranked/stats): your Elo match by match, the matches, how you play (your key stats,
// measured like the players' own) and the standings of that size with you among them, opened on your page.
import { cardDown } from "./card.js";
import { $, G, KIND_SHORT, api, dash, esc, fillArt, go, mount, pagedGrid, prefs, savePrefs, wireTabs } from "./core.js";
import { play } from "./match.js";
import { recToggle } from "./quick.js";
import { showReport } from "./report.js";
import { chipRow, heatPitch, playerCard, ratingsOf, statRow, youCard, youFace } from "./players.js";

const SIZES = [1, 2, 3, 4, 5];
const elo = (r) => (r && r.games ? String(r.elo) : "–");
const resOf = (h) => (h.status === "quit" ? "l" : h.gf > h.ga ? "w" : h.gf < h.ga ? "l" : "d");
const diff = (a, b) => { if (a == null || b == null) return ""; const d = Math.round(b) - Math.round(a); return `<span class="${d >= 0 ? "g-good" : "g-bad"}">${d >= 0 ? "+" : ""}${d}</span>`; };

// your Elo after each match of a size into `host`, as large as it is: a line on the scale of its own values, the 95% band behind it
// (cut where it leaves the chart); `full`: with the scale's lines and their numbers
function eloChart(host, hist, full = false) {
  const pts = hist.filter((h) => h.elo != null);
  if (pts.length < 2) { host.innerHTML = `<div class="ds-empty">${pts.length ? "One match so far" : "No matches yet"}</div>`; return; }
  const draw = () => {
    const W = host.clientWidth, H = Math.max(60, host.clientHeight), L = full ? 40 : 4, R = 8;
    const es = pts.map((h) => h.elo), mid = (Math.min(...es) + Math.max(...es)) / 2, half = Math.max(full ? 60 : 30, (Math.max(...es) - Math.min(...es)) * 0.65), lo = mid - half, hi = mid + half;
    const x = (i) => L + (i * (W - L - R)) / (pts.length - 1), y = (v) => Math.max(-2, Math.min(H + 2, H - 4 - ((v - lo) * (H - 8)) / (hi - lo)));
    const step = [10, 20, 50, 100, 200, 500, 1000].find((k) => (hi - lo) / k <= 5) || 2000, marks = [];
    if (full) for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) marks.push(v);
    const line = pts.map((h, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(h.elo).toFixed(1)}`).join("");
    const band = pts.map((h, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(h.elo + (h.pm || 0)).toFixed(1)}`).join("") + pts.slice().reverse().map((h, k) => `L${x(pts.length - 1 - k).toFixed(1)},${y(h.elo - (h.pm || 0)).toFixed(1)}`).join("") + "Z";
    host.innerHTML = `<svg class="rnk-chart" width="${W}" height="${H}" role="img" aria-label="Your Elo after each match: ${Math.round(es[0])} to ${Math.round(es[es.length - 1])}">${full ? `<path d="${band}" class="band"/>` : ""}
      ${marks.map((v) => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text x="${L - 8}" y="${y(v) + 4}" text-anchor="end">${v}</text>`).join("")}<path d="${line}" class="line"/>
      ${full ? pts.map((h, i) => `<circle cx="${x(i)}" cy="${y(h.elo)}" r="${i === pts.length - 1 ? 5 : 3}" class="dot"><title>Match ${i + 1}: ${Math.round(h.elo)} ± ${Math.round(h.pm || 0)}</title></circle>`).join("") : `<circle cx="${x(pts.length - 1)}" cy="${y(es[es.length - 1])}" r="4" class="dot"/>`}</svg>`;
  };
  draw();
  let was = host.clientWidth + "x" + host.clientHeight;
  const seen = new ResizeObserver(() => { const at = host.clientWidth + "x" + host.clientHeight; if (!host.isConnected) seen.disconnect(); else if (at !== was) { was = at; draw(); } });
  seen.observe(host);
}

function lastLine(r) {
  const h = r.history[r.history.length - 1];
  if (!h) return "";
  const prev = r.history.length > 1 ? r.history[r.history.length - 2].elo : null;
  return `<p class="rnk-last"><span class="wdl ${resOf(h)}">${resOf(h).toUpperCase()}</span><span>Last match ${h.status === "quit" ? "(quit)" : `${h.gf}–${h.ga}`}</span>${diff(prev, h.elo)}</p>`;
}

// both sides as rows of cards in their shirts. `r`: your rating at size n; `deal`: just drawn, so the cards are dealt face down and turned over
const under = (p) => `<span>${esc(KIND_SHORT[p.kind] || p.kind)}${p.new ? ' · <b class="rnk-new" title="A new player, or not placed yet at this size">New</b>' : ""}</span>`;
function previewHtml(d, r, n, deal) {
  let i = 0;
  const one = (p, team) => {
    const known = G.playerById[p.id], rating = { games: p.elo == null ? 0 : 1, elo: p.elo, pm: p.pm, placed: p.placed }, at = `<div class="cr-c${p.you ? " you" : ""}" style="--i:${i++}">`;
    if (p.you) return `${at}${youCard(r, n, { team, cls: "small mine", deal, px: 170 })}You</div>`;
    return `${at}${known ? playerCard(known, { size: n, rating, team, deal, px: 170 }) : cardDown()}${known ? under(p) : esc(p.name)}</div>`;
  };
  return `<div class="rnk-vs${deal ? " deal" : ""}">${d.preview.map((s) => `<div class="rnk-side" style="--kc:#${s.info.colors[0]}">
      <div class="rnk-team">${Draw.logoTag(s.info.id, 30)}<b>${esc(s.info.name)}</b>${s.you ? '<span class="you-pill">Your side</span>' : ""}</div>
      <div class="cr"><div class="cr-in">${s.players.map((p) => one(p, s.info)).join("")}</div></div></div>`).join('<b class="rnk-x">VS</b>')}</div>`;
}
// before the draw: the ten players nearest your Elo, the strongest first (face down while the ratings load or when there are none)
function lobbyHtml(rk, r, n) {
  const at = r.games ? r.elo : 1500, near = (rk?.players || []).filter((x) => x.games && G.playerById[x.player]).sort((a, b) => Math.abs(a.elo - at) - Math.abs(b.elo - at)).slice(0, 10).sort((a, b) => b.elo - a.elo);
  const one = (x) => `<div class="cr-c">${x ? playerCard(G.playerById[x.player], { size: n, rating: x, position: x.position || null, px: 170 }) : cardDown()}</div>`;
  const all = Array.from({ length: 10 }, (_, i) => near[i]);
  return `<div class="rnk-vs lobby">${[all.slice(0, 5), all.slice(5)].map((row) => `<div class="cr"><div class="cr-in">${row.map(one).join("")}</div></div>`).join("")}</div>`;
}

// your key stats of a size (elo/metrics.py outside_card through /api/game/you): the rows of a player page and the heatmap
function howYouPlay(c, n) {
  if (!c) return `<div class="ds-empty">No ranked ${n}v${n} match measured yet</div>`;
  const st = c.shown && c.style && c.style.enough ? c.style : null;
  const rows = (c.key_stats || []).map((k) => c.metrics.find((m) => m.key === k)).filter((m) => m && m.v != null);
  return `${chipRow(st)}<div class="pl-prs slim">${rows.map((m) => statRow(m, c.shown)).join("")}</div>
    ${c.shown ? "" : `<span class="g-caption">Compared with the players from ${c.min_matches} matches (${c.matches} so far)</span>`}
    ${c.heat?.all ? `<div class="rnk-heat">${heatPitch(c.heat)}</div>` : ""}`;
}

export async function rankedPage(section) {
  const stats = section === "stats";
  const v = mount(dash("Ranked", '<div class="ds-empty">Loading your ratings…</div>', { tabs: ["Play", "Stats"], tab: stats ? 1 : 0, cls: "rnk",
    right: '<div class="rnk-szs" role="radiogroup" aria-label="Size"></div>', keys: [["← →", "size"], ...(stats ? [] : [["Enter", "find a match"]]), ["Esc", "menu"]] }));
  wireTabs(v, (i) => go("#/game/ranked" + (i ? "/stats" : "")));
  const box = $(".ds-body", v);
  let st;
  try { st = await api("/api/game/ranked"); }
  catch (e) { box.innerHTML = `<p class="g-error">The ratings are not available: ${esc(e.message)}</p>`; return; }
  if (!v.isConnected || !box.isConnected) return;
  let size = SIZES.includes(prefs.rankedSize) ? prefs.rankedSize : st.last_size || 1;
  let drawn = null, busy = false;
  G.rk = {};                                                           // fresh ratings on every visit
  const got = {}, once = (k, f) => (got[k] = got[k] || f());
  // an element of the page filled when its data arrives, if the page still shows that size
  const later = (n, p, id, fill) => p.then((d) => d, (e) => ({ error: e.message })).then((d) => { const el = $(id, box); if (el && el.isConnected && n === size) fill(el, d); });

  function sizes() {
    const host = $(".rnk-szs", v);
    host.innerHTML = SIZES.map((n) => { const x = st.sizes[String(n)];
      return `<button type="button" role="radio" aria-checked="${n === size}" class="${n === size ? "on" : ""}" data-n="${n}" title="${x.games ? `± ${x.pm} · ${x.w}-${x.d}-${x.l}${x.placed ? " · placed" : ` · about ${x.to_go} more matches to ±200`}` : "Not rated yet"}"><small>${n}v${n}</small><b>${elo(x)}</b></button>`; }).join("");
    for (const b of host.children) { b.addEventListener("mousedown", (e) => e.preventDefault()); b.onclick = () => pick(Number(b.dataset.n)); }
  }
  function paint(deal = false) {
    sizes();
    box.className = "ds-body " + (stats ? "rnk-stats" : "rnk-play");
    (stats ? paintStats : paintPlay)(st.sizes[String(size)], deal);
    fillArt(box);
  }
  function paintPlay(r, deal) {
    const last = r.history[r.history.length - 1];
    box.innerHTML = `<section class="gp-card rnk-me">${youCard(r, size, { cls: "mid", px: 290 })}
        <div class="ds-kpis"><div><b>${r.games ? `${r.w}-${r.d}-${r.l}` : "–"}</b><small>W-D-L</small></div><div><b>${r.games ? "± " + r.pm : "–"}</b><small title="The 95% interval of your Elo; placed from ±200">${r.placed ? "Placed" : `≈ ${r.to_go} matches to ±200`}</small></div></div>
        <div class="ds-grow rnk-line" id="rnk-line"></div>${last ? lastLine(r) : ""}</section>
      <section class="gp-card rnk-next"><h2>${drawn ? "Your match" : r.games ? "Players near your Elo" : "Players near 1500"}<span class="sp"></span><small>${drawn ? "Leaving after the kickoff is a loss" : `${st.rules.seconds / 60} min · arena`}</small></h2>
        <div class="ds-grow rnk-table" id="rnk-near">${drawn ? previewHtml(drawn, r, size, deal) : lobbyHtml(null, r, size)}</div>
        <div class="rnk-acts"><span id="rnk-rec"></span><button type="button" class="ks-go pz-go" id="rnk-go"${busy ? " disabled" : ""}>${drawn ? "Kick off" : busy ? "Drawing…" : r.pending ? "Show the match" : "Find match"}</button></div></section>`;
    eloChart($("#rnk-line", box), r.history);
    $("#rnk-rec", box).append(recToggle());
    $("#rnk-go", box).onclick = act;
    if (!drawn) later(size, once("s" + size, () => ratingsOf(size)), "#rnk-near", (el, rk) => { if (!drawn) { el.innerHTML = lobbyHtml(rk, r, size); fillArt(el); } });
  }
  function paintStats(r) {
    box.innerHTML = `<div class="ds-col"><section class="gp-card rnk-elo"><h2>Your ${size}v${size} Elo<span class="sp"></span></h2><div class="rnk-now"><b>${elo(r)}</b>${r.games ? `<small>± ${r.pm}</small>` : ""}</div><div class="ds-grow" id="rnk-line"></div></section>
        <section class="gp-card rnk-hist"><h2>Matches<span class="sp"></span><small>${r.games ? `${r.w} won, ${r.d} drawn, ${r.l} lost` : ""}</small></h2><div class="ds-grow" id="rnk-list"></div><div id="rnk-lfoot"></div></section></div>
      <section class="gp-card"><h2>How you play<span class="sp"></span><a class="pl-link" href="#/game/players/you/${size}">Your page</a></h2><div class="ds-grow ds-scroll rnk-how" id="rnk-how"><div class="ds-empty">Measuring your matches…</div></div></section>
      <section class="gp-card"><h2>Standings<span class="sp"></span><small id="rnk-place"></small></h2><div class="ds-grow" id="rnk-stand"><div class="ds-empty">Loading the ratings…</div></div><div id="rnk-sfoot"></div></section>`;
    eloChart($("#rnk-line", box), r.history, true);
    const L = $("#rnk-list", box), hist = r.history.map((h, i) => [h, i ? r.history[i - 1].elo : null]).reverse();
    if (!hist.length) L.innerHTML = '<div class="ds-empty">No matches yet</div>';
    else pagedGrid(L, $("#rnk-lfoot", box), (xs) => { L.innerHTML = xs.map(([h, prev]) => `<div class="ds-row"><span class="wdl ${resOf(h)}">${resOf(h).toUpperCase()}</span><b>${h.status === "quit" ? "Quit" : `${h.gf}–${h.ga}`}</b>
        <span class="t"><small>${new Date(h.t).toLocaleDateString(undefined, { day: "numeric", month: "short" })}</small></span>${diff(prev, h.elo)}<b>${h.elo == null ? "–" : Math.round(h.elo)}</b></div>`).join(""); }, { row: 34 }).set(hist);
    later(size, once("y" + size, () => api("/api/game/you?size=" + size)), "#rnk-how", (el, d) => { el.innerHTML = d.error ? `<div class="ds-empty">${esc(d.error)}</div>` : howYouPlay(d.card, size); });
    later(size, once("s" + size, () => ratingsOf(size)), "#rnk-stand", (el, rk) => {
      const rows = (rk.players || []).filter((x) => x.games && G.playerById[x.player]).map((x) => ({ id: x.player, name: G.playerById[x.player].name, elo: x.elo, pm: x.pm }));
      if (!rows.length) { el.innerHTML = `<div class="ds-empty">${rk.error ? esc(rk.error) : "No ratings yet"}</div>`; return; }
      if (r.games) rows.push({ you: true, name: "You", elo: r.elo, pm: r.pm });
      rows.sort((a, b) => b.elo - a.elo).forEach((x, i) => { x.at = i + 1; });
      const mine = rows.findIndex((x) => x.you);
      $("#rnk-place", box).textContent = mine >= 0 ? `#${mine + 1} of ${rows.length}` : `${rows.length} players`;
      el.innerHTML = "";
      pagedGrid(el, $("#rnk-sfoot", box), (xs) => {
        el.innerHTML = xs.map((x) => `<div class="ds-row${x.you ? " me" : ""}"><span class="n">${x.at}</span>${x.you ? youFace(26) : Draw.faceTag(x.id, 26, "pl-face")}<span class="t">${x.you ? "You" : `<a href="#/game/players/${encodeURIComponent(x.id)}">${esc(x.name)}</a>`}</span><small>± ${x.pm}</small><b>${x.elo}</b></div>`).join("");
        fillArt(el);
      }, { row: 34 }).set(rows, Math.max(0, mine));
    });
  }
  function pick(n) {
    if (n === size || busy) return;
    size = n; prefs.rankedSize = n; savePrefs(); drawn = null; paint();
  }
  async function act() {
    if (busy) return;
    if (drawn) return kickoff();
    busy = true; paint();
    try { drawn = await api("/api/game/ranked", { size }); st.sizes[String(size)].pending = true; }
    catch (e) { alert("Could not draw a match: " + e.message); }
    busy = false;
    if (v.isConnected) { for (const s of drawn?.preview || []) G.byId[s.info.id] = s.info; paint(true); }
  }
  function kickoff() {
    for (const s of drawn.preview) G.byId[s.info.id] = s.info;               // the match report finds the made-up sides
    play({ setup: { ...drawn.setup, record: !!prefs.record }, ranked: true,
      done: (res) => showReport(res, "#/game/ranked"), quit: () => go("#/game/ranked") });
  }
  paint();
  G.keyHandler = (e, down) => {
    if (!down || e.repeat || e.metaKey || e.ctrlKey || e.altKey) return;
    const n = Number(e.key);
    if (n >= 1 && n <= 5) { pick(n); return; }
    if (stats && e.key === "Enter") return;
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); pick(Math.max(1, Math.min(5, size + (e.key === "ArrowLeft" ? -1 : 1)))); }
    else if (e.key === "Escape") go("#/game");
    else if (e.key === "Enter" && !["BUTTON", "A"].includes(document.activeElement?.tagName)) { e.preventDefault(); act(); }
  };
}

// the menu's Ranked button: your Elo at your last ranked size, or an invitation
export async function rankedLine() {
  try {
    const st = await api("/api/game/ranked");
    const n = SIZES.includes(prefs.rankedSize) ? prefs.rankedSize : st.last_size;
    const r = n && st.sizes[String(n)];
    return r && r.games ? `You · ${n}v${n} Elo ${r.elo} ± ${r.pm}` : "Find out your Elo";
  } catch (e) { return "Find out your Elo"; }
}
