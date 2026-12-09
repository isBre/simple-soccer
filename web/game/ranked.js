// The Game (web/game.js has the overview): Ranked, your own Elo per size (web/backend/ranked.py, elo/ranked.py).
// Every match is a rated pickup: you on one spot of a random side, the others drawn near your Elo from every player of that size
// (a net made by a run takes part as soon as it is promoted), 3 minutes in the arena. Your Elo is fitted against everyone's current
// ratings held fixed; it never moves theirs. A drawn match waits until it is played (no reroll); leaving it after the kickoff is a loss.
// Under it: where you stand among the players of that size (the ones just above and below your Elo) and how you play (your key
// stats from your ranked matches, measured like the players' own; the whole card is your player page, #/game/players/you).
import { $, G, KIND_SHORT, api, esc, fillArt, go, mount, prefs, savePrefs, shell } from "./core.js";
import { play } from "./match.js";
import { recToggle } from "./quick.js";
import { showReport } from "./report.js";
import { evidenceText, ratingsOf, statRow, youFace } from "./players.js";

const SIZES = [1, 2, 3, 4, 5];
const elo = (r) => (r && r.games ? String(r.elo) : "–");

// your Elo after each match of a size as a small line with its 95% band
function spark(hist) {
  const pts = hist.filter((h) => h.elo != null);
  if (pts.length < 2) return `<div class="rnk-spark empty">${pts.length ? "One match so far" : "No matches yet"}</div>`;
  const W = 320, H = 90, lo = Math.min(...pts.map((h) => h.elo - (h.pm || 0))), hi = Math.max(...pts.map((h) => h.elo + (h.pm || 0)));
  const x = (i) => 4 + (i * (W - 8)) / (pts.length - 1), y = (v) => H - 6 - ((v - lo) * (H - 12)) / Math.max(1, hi - lo);
  const line = pts.map((h, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(h.elo).toFixed(1)}`).join("");
  const band = pts.map((h, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(h.elo + (h.pm || 0)).toFixed(1)}`).join("")
    + pts.slice().reverse().map((h, k) => `L${x(pts.length - 1 - k).toFixed(1)},${y(h.elo - (h.pm || 0)).toFixed(1)}`).join("") + "Z";
  return `<svg class="rnk-spark" viewBox="0 0 ${W} ${H}" preserveAspectRatio="none" role="img" aria-label="Your Elo after each match">
    <path d="${band}" class="band"/><path d="${line}" class="line"/><circle cx="${x(pts.length - 1)}" cy="${y(pts[pts.length - 1].elo)}" r="3.5" class="dot"/></svg>`;
}

function lastLine(r) {
  const h = r.history[r.history.length - 1];
  if (!h) return "";
  const res = h.status === "quit" ? "Quit (a loss)" : h.gf > h.ga ? "Won" : h.gf < h.ga ? "Lost" : "Drew";
  const prev = r.history.length > 1 ? r.history[r.history.length - 2].elo : null;
  const d = prev == null ? null : Math.round(h.elo) - Math.round(prev);
  return `<p class="rnk-last">Last match: <b>${res} ${h.gf}–${h.ga}</b> · Elo ${prev == null ? "" : Math.round(prev) + " → "}<b>${Math.round(h.elo)}</b>${d == null ? "" : ` <span class="${d >= 0 ? "up" : "down"}">${d >= 0 ? "+" : ""}${d}</span>`}</p>`;
}

const playerRow = (p, me) => (p.you
  ? `<li class="you"><span class="rnk-pn">You</span><span class="rnk-tags"></span><span class="rnk-pe">${me}</span></li>`
  : `<li><span class="rnk-pn">${G.playerById[p.id] ? `<a class="pl-link" href="#/game/players/${encodeURIComponent(p.id)}">${esc(p.name)}</a>` : esc(p.name)}</span>
      <span class="rnk-tags"><i class="rnk-kind ${p.kind}">${esc(KIND_SHORT[p.kind] || p.kind)}</i>${p.new ? '<i class="rnk-new" title="A new player, or not placed yet at this size">New</i>' : ""}</span>
      <span class="rnk-pe">${p.elo ?? "–"}<small>${p.placed ? "" : " ±" + p.pm}</small></span></li>`);

function previewHtml(d, me) {
  return `<div class="rnk-vs">${d.preview.map((s) => `<div class="rnk-side${s.you ? " mine" : ""}" style="--kc:#${s.info.colors[0]}">
      <div class="rnk-team">${Draw.logoTag(s.info.id, 30)}<b>${esc(s.info.name)}</b>${s.you ? '<span class="you-pill">Your side</span>' : ""}</div>
      <ul>${s.players.map((p) => playerRow(p, me)).join("")}</ul></div>`).join('<span class="rnk-x">vs</span>')}</div>`;
}

// you among the rated players of a size: the four players nearest your Elo (the places below yours move down by one)
function standing(rk, r, n) {
  if (!r.games) return `<p class="g-caption">Play a ranked ${n}v${n} match to find your place among the players of that size.</p>`;
  const rated = (rk.players || []).filter((x) => x.games).sort((a, b) => b.elo - a.elo);
  const above = rated.filter((x) => x.elo > r.elo).length;
  const row = (x, at) => `<li><span class="rnk-at">#${at}</span><span class="rnk-pn">${G.playerById[x.player] ? `<a class="pl-link" href="#/game/players/${encodeURIComponent(x.player)}">${esc(x.name)}</a>` : esc(x.name)}</span>
      <span class="rnk-tags"><i class="rnk-kind ${x.kind}">${esc(KIND_SHORT[x.kind] || x.kind)}</i></span><span class="rnk-pe">${x.elo}<small> ±${x.pm}</small></span></li>`;
  const from = Math.max(0, Math.min(above - 2, rated.length - 4));       // the four players nearest your place (two either side when there are)
  const lis = rated.slice(from, above).map((x, i) => row(x, from + i + 1)).join("")
    + `<li class="you"><span class="rnk-at">#${above + 1}</span><span class="rnk-pn"><a class="pl-link" href="#/game/players/you/${n}">You</a></span><span class="rnk-tags"></span><span class="rnk-pe">${r.elo}<small> ±${r.pm}</small></span></li>`
    + rated.slice(above, from + 4).map((x, i) => row(x, above + i + 2)).join("");
  return `<div class="rnk-big rnk-place">#${above + 1}<small>of ${rated.length + 1}</small></div>
    <ul class="rnk-list">${lis}</ul>
    <p class="g-caption">By Elo among the rated ${n}v${n} players; your matches never change theirs. <a class="pl-link" href="#/game/players/size/${n}">The whole ranking ›</a></p>`;
}

// your key stats of a size (elo/metrics.py outside_card through /api/game/you): the rows of a player page
function howYouPlay(c, n) {
  if (!c) return `<p class="g-caption">No ranked ${n}v${n} match measured yet: every ranked match is measured by the same code as the players' own matches.</p>`;
  const st = c.shown && c.style && c.style.enough ? c.style : null;
  const rows = (c.key_stats || []).map((k) => c.metrics.find((m) => m.key === k)).filter((m) => m && m.v != null);
  return `${st && st.tags.length ? `<div class="pl-chips">${st.tags.map((t) => `<span class="pl-chip" title="${esc(evidenceText(t))}">${esc(t.label)}</span>`).join("")}</div>` : ""}
    ${st ? `<p class="gt-plays rnk-style">${esc(st.text)}</p>` : ""}
    <div class="pl-prs">${rows.map((m) => statRow(m, c.shown)).join("")}</div>
    <p class="g-caption">Per 90 s of play from your ${c.matches} ranked match${c.matches === 1 ? "" : "es"}${c.shown ? `, against the ${n}v${n} players (full bar is best)` : `: percentiles from ${c.min_matches}`}. <a class="pl-link" href="#/game/players/you/${n}">Your player page ›</a></p>`;
}

export async function rankedPage() {
  const v = mount(shell(`<div class="rk"><p class="g-caption">Loading your ratings…</p></div>`, [["← →", "size"], ["Enter", "find a match"], ["Esc", "menu"]]));
  let st;
  try { st = await api("/api/game/ranked"); }
  catch (e) { $(".rk", v).innerHTML = `<p class="g-error">The ratings are not available: ${esc(e.message)}</p>`; return; }
  if (!v.isConnected) return;
  let size = SIZES.includes(prefs.rankedSize) ? prefs.rankedSize : st.last_size || 1;
  let drawn = null, busy = false;
  const box = $(".rk", v);
  function paint() {
    const r = st.sizes[String(size)];
    box.innerHTML = `<section class="gp-card rnk-intro"><h2>Ranked</h2>
        <p>Find out your Elo. Every match puts you on one spot of a random side; your teammates and opponents are players near your level, rule-based players and the nets the Lab has made (a new one joins as soon as its run ends). ${st.rules.seconds % 60 ? st.rules.seconds + " s" : st.rules.seconds / 60 + " minutes"} in the arena, one Elo per size, on the same scale as the players' ratings, which your matches never change.</p>
        <div class="rnk-sizes" role="radiogroup" aria-label="Size">${SIZES.map((n) => {
          const x = st.sizes[String(n)];
          return `<button type="button" role="radio" aria-checked="${n === size}" class="rnk-size${n === size ? " on" : ""}" data-n="${n}">
            <small>${n}v${n}</small><b>${elo(x)}</b><span>${x.games ? `± ${x.pm} · ${x.w}-${x.d}-${x.l}` : "Not rated yet"}</span>
            <em>${x.placed ? "Placed" : `≈ ${x.to_go} more to ±200`}</em></button>`;
        }).join("")}</div></section>
      <div class="rnk-grid">
        <section class="gp-card rnk-me"><h2>Your ${size}v${size} Elo</h2>
          <div class="rnk-big">${elo(r)}${r.games ? `<small>± ${r.pm}</small>` : ""}</div>
          <p class="g-caption">${r.games ? `${r.games} match${r.games > 1 ? "es" : ""} · ${r.w} won, ${r.d} drawn, ${r.l} lost${r.placed ? " · placed" : ` · about ${r.to_go} more until ±200`}`
            : `About ${r.to_go} matches until ±200: one player is 1/${size} of a side, so bigger sizes take longer.`}${r.stale ? ` · ${r.stale} older match${r.stale > 1 ? "es" : ""} no longer count (a player changed)` : ""}</p>
          ${spark(r.history)}${lastLine(r)}</section>
        <section class="gp-card rnk-next"><h2>${drawn ? "Your match" : "Next match"}</h2>
          ${drawn ? previewHtml(drawn, r.games ? r.elo : "–") : `<p class="rnk-hint">${r.pending ? "A match is already drawn for this size: it waits until you play it." : `A ${size}v${size} pickup with players near ${r.games ? "your Elo" : "1500, the average rule-based player"}.`}</p>`}
          <div class="rnk-bar"><span id="rnk-rec"></span><button type="button" class="ks-go" id="rnk-go"${busy ? " disabled" : ""}>${drawn ? "Kick off" : busy ? "Drawing…" : r.pending ? "Show the match" : "Find match"}</button></div>
          ${drawn ? '<p class="g-caption">Leaving after the kickoff counts as a loss. Your keyboard and every controller move you.</p>' : ""}</section></div>
      <div class="rnk-grid">
        <section class="gp-card rnk-stand"><h2>Where you stand · ${size}v${size}</h2><div id="rnk-stand"><p class="g-caption">Loading the ratings…</p></div></section>
        <section class="gp-card rnk-play"><h2>How you play · ${size}v${size}</h2><div id="rnk-play"><p class="g-caption">Measuring your matches…</p></div></section></div>`;
    fillArt(box);
    more(size, r);
    $("#rnk-rec", box).append(recToggle());
    for (const b of box.querySelectorAll(".rnk-size")) {
      b.addEventListener("mousedown", (e) => e.preventDefault());
      b.onclick = () => pick(Number(b.dataset.n));
    }
    $("#rnk-go", box).onclick = act;
  }
  // the cards under the match: filled when their data arrives (once per size and visit), if the page still shows that size
  const got = {};
  function more(n, r) {
    const fill = (id, html) => { const el = $(id, box); if (el && v.isConnected && n === size) { el.innerHTML = html; fillArt(el); } };
    got["s" + n] = got["s" + n] || ratingsOf(n);
    got["y" + n] = got["y" + n] || api("/api/game/you?size=" + n);
    got["s" + n].then((rk) => fill("#rnk-stand", standing(rk, r, n))).catch((e) => fill("#rnk-stand", `<p class="g-caption">The ratings are not available: ${esc(e.message)}</p>`));
    got["y" + n].then((d) => fill("#rnk-play", howYouPlay(d.card, n))).catch((e) => fill("#rnk-play", `<p class="g-caption">Your matches could not be measured: ${esc(e.message)}</p>`));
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
    if (v.isConnected) { for (const s of drawn?.preview || []) G.byId[s.info.id] = s.info; paint(); }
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
