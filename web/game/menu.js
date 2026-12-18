// The Game (web/game.js has the overview): the main menu (a real match plays behind it).
import { $, G, esc, loadT, mount, prefs } from "./core.js";
import { loadC } from "./legend.js";
import { loadCo } from "./coach.js";
import { match, play, prepareMeta } from "./match.js";
import { clockText, drawMatch, drawNets, drawPitch, drawPlayers } from "./render.js";
import { teams } from "./teams.js";
import { climbLine } from "./climb.js";
import { moveFocus } from "./focus.js";
import { rankedLine } from "./ranked.js";

// ---------- main menu: a title screen. Behind it a real match plays between the two teams of your last quick match (showcase()).
// Two big buttons (Quick match, Ranked with your Elo), then the rest in three labelled rows: Play, Careers, Club; Options is the gear
// at the top. Every crest along the bottom opens its team.
// Keys: 1-9 jump to an entry in reading order, O opens the options, arrows move to the entry in that direction, Enter opens.
export const ICON = {
  resume: '<path d="M7 5v14l12-7z"/>',
  puzzle: '<circle cx="12" cy="13.5" r="7.5"/><path d="M12 9.5v4l2.6 2M9.5 2.5h5M12 2.5V6"/>',
  trophy: '<path d="M8 21h8M12 16.5V21M7 3.5h10V9a5 5 0 0 1-10 0zM7 5.5H4V7a3 3 0 0 0 3 3M17 5.5h3V7a3 3 0 0 1-3 3"/>',
  shield: '<path d="M12 3l8 3v6c0 4.8-3.4 8-8 9-4.6-1-8-4.2-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  people: '<circle cx="9" cy="8" r="3.2"/><path d="M3.5 20c.6-3.4 2.8-5.4 5.5-5.4s4.9 2 5.5 5.4"/><circle cx="17" cy="9" r="2.6"/><path d="M15.6 14.2c2.6-.3 4.4 1.5 4.9 4.8"/>',
  build: '<path d="M4 20h16M6 20V9l6-5 6 5v11"/><path d="M10 20v-5h4v5"/>',
  chart: '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>',
  coach: '<rect x="5" y="3.5" width="14" height="18" rx="2"/><path d="M9 3.5V2.5h6v1M8.5 9h7M8.5 13h7M8.5 17h4"/>',
  legend: '<path d="M12 2.5l2.8 5.9 6.4.8-4.7 4.4 1.2 6.4L12 16.9 6.3 20l1.2-6.4-4.7-4.4 6.4-.8z"/>',
  arrow: '<path d="M5 12h14M13 6l6 6-6 6"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
  climb: '<path d="M2.5 20 9.5 7l4 7 2.5-4 5.5 10z"/><path d="M9.5 7V2.5l4 1.5-4 1.5"/>',
  compare: '<path d="M4 8h15M15 4l4 4-4 4M20 16H5M9 12l-4 4 4 4"/>',
  flask: '<path d="M9 3h6M10 3v6.5L4.9 18.4A1.8 1.8 0 0 0 6.5 21h11a1.8 1.8 0 0 0 1.6-2.6L14 9.5V3M7.6 14.5h8.8"/>',
  external: '<path d="M14 4h6v6M20 4l-9 9M18 14.5V19a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V7a1 1 0 0 1 1-1h4.5"/>',
  team: '<circle cx="9.5" cy="8" r="3.4"/><path d="M3.5 20c.6-3.6 3-5.6 6-5.6s5.4 2 6 5.6M18.5 8v6M15.5 11h6"/>',
  ranked: '<path d="M4 20h4v-6H4zM10 20h4V9h-4zM16 20h4V4h-4z"/>',
};
export const icon = (k, px = 22) => `<svg width="${px}" height="${px}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICON[k]}</svg>`;
export function menu() {
  const C = G.cat, save = loadT(), career = loadC(), bench = loadCo();
  const last = (prefs.sides || []).map((id) => G.byId[id]).filter(Boolean);
  const pair = last.length === 2 && last[0].id !== last[1].id ? last : (() => {
    const a = C.teams[Math.floor(Math.random() * C.teams.length)];
    const rest = C.teams.filter((t) => t.id !== a.id && Draw.dist(Draw.rgb(t.colors[0]), Draw.rgb(a.colors[0])) > 0.45);
    return [a, rest[Math.floor(Math.random() * rest.length)] || C.teams.find((t) => t.id !== a.id)];
  })();
  const vs = `<span class="gm-vs">${Draw.logoTag(pair[0].id, 18)}<span>${esc(pair[0].name)}</span><i>vs</i><span>${esc(pair[1].name)}</span>${Draw.logoTag(pair[1].id, 18)}</span>`;
  // the rest in three groups; a saved tournament or career makes its entry a Continue
  const groups = [
    ["Play", [["puzzle", "Puzzle", "#/game/puzzle", "One-minute rounds"],
      save ? ["resume", "Tournament", "#/game/tournament", "Continue: " + (save.title || "your tournament")] : ["trophy", "Tournament", "#/game/tournament/new", "League or knockout"],
      ["climb", "The Climb", "#/game/climb", "2 to 5 friends"]]],
    ["Careers", [career && !career.retired ? ["legend", "Become a Legend", "#/game/legend", `Continue · ${career.you.name} · season ${career.season}`] : ["legend", "Become a Legend", "#/game/legend/new", "One player, a whole career"],
      bench && !bench.retired ? ["coach", "Become a Coach", "#/game/coach", `Continue · ${bench.teams?.[bench.club]?.name || "no club"} · season ${bench.season}`] : ["coach", "Become a Coach", "#/game/coach/new", "Run a club, buy and sell"]]],
    ["Club", [["shield", "Teams", "#/game/teams", `${C.teams.length} teams`], ["people", "Players", "#/game/players", `${C.players.length} players`],
      ["build", "Build a team", "#/game/build", "Your own line-up"]]]];
  let key = 2;
  const entry = ([ic, label, href, sub]) => `<a class="gm-item gm-link" href="${href}"><span class="gm-ic">${icon(ic, 18)}</span><span class="gm-t"><b>${esc(label)}</b><small>${esc(sub)}</small></span>${++key <= 9 ? `<kbd>${key}</kbd>` : ""}</a>`;
  const ranked = C.teams.slice().sort((a, b) => (b.elo || 0) - (a.elo || 0));
  const crests = ranked.map((t) => `<a href="#/game/teams/${encodeURIComponent(t.id)}" title="${esc(t.name)}${t.elo ? " · Elo " + t.elo : ""}" tabindex="-1">${Draw.logoTag(t.id, 34)}</a>`).join("");
  const bug = (t) => `${Draw.logoTag(t.id, 20)}<b>${esc(t.short || t.name.slice(0, 3).toUpperCase())}</b>`;
  Nav.name("Menu");
  const v = mount(`<div class="gm">
    <div class="gm-stage" aria-hidden="true"><canvas class="gm-pitch"></canvas></div><div class="gm-shade" aria-hidden="true"></div>
    <div class="gm-bug" aria-hidden="true" hidden><span class="gm-bug-l">Live</span>${bug(pair[0])}<span class="gm-score" id="gm-score">0 – 0</span>${bug(pair[1])}<span class="gm-clock" id="gm-clock"></span></div>
    <div class="gm-in">
      <div class="gm-head"><div class="gm-kicker">5-a-side football</div><a class="gm-opt gm-link" href="#/game/options" title="Options: graphics, calls, names, controls (O)" aria-label="Options">${icon("gear", 18)}<span>Options</span></a></div>
      <h1 class="gm-title"><span>Simple</span><span>Soccer</span></h1>
      <nav class="gm-list" aria-label="Main menu">
        <div class="gm-plays">
          <a class="gm-play gm-link" href="#/game/quick" data-pad-first><span class="gm-play-t"><b>Quick match</b>${last.length === 2 ? vs : "<span>Pick two teams and play</span>"}</span>${icon("arrow", 26)}</a>
          <a class="gm-play gm-rank gm-link" href="#/game/ranked"><span class="gm-play-t"><b>Ranked</b><span id="gm-rank">Find out your Elo</span></span>${icon("arrow", 26)}</a>
        </div>
        ${groups.map(([name, items]) => `<div class="gm-group"><span class="gm-gl">${esc(name)}</span><div class="gm-row">${items.map(entry).join("")}</div></div>`).join("")}
      </nav>
    </div>
    <div class="gm-reel" aria-label="Teams by Elo"><div class="gm-reel-track">${crests}${crests.replace(/<a /g, '<a aria-hidden="true" ')}</div></div>
  </div>`);
  const links = [...v.querySelectorAll(".gm-list .gm-link")];
  ([...v.querySelectorAll(".gm-link")].find((a) => a.getAttribute("href").split("/")[2] === G.menuAt) || links[0]).focus({ preventScroll: true });   // the entry you come back from
  climbLine().then((t) => { const el = $('[href="#/game/climb"] small', v); if (el) el.textContent = t; });
  rankedLine().then((t) => { const el = $("#gm-rank", v); if (el) el.textContent = t; });
  const scoreEl = $("#gm-score", v), clockEl = $("#gm-clock", v), bugEl = $(".gm-bug", v);
  let shown = "";
  showcase($(".gm-pitch", v), pair, (f) => {
    if (!f) { bugEl.hidden = true; return; }
    const s = `${f.sc[0]} – ${f.sc[1]}|${f.st === 2 ? "FT" : f.ot ? "OT " + clockText(f.ots) : clockText(f.tl)}`;
    if (s === shown) return;
    shown = s; bugEl.hidden = false; [scoreEl.textContent, clockEl.textContent] = s.split("|");
  }, () => { bugEl.classList.remove("goal"); void bugEl.offsetWidth; bugEl.classList.add("goal"); });
  G.keyHandler = (e, down) => {
    if (!down || e.metaKey || e.ctrlKey || e.altKey) return;
    const n = Number(e.key);
    if (n >= 1 && n <= links.length) { e.preventDefault(); location.hash = links[n - 1].getAttribute("href"); return; }
    if (e.key === "o" || e.key === "O") { e.preventDefault(); location.hash = "#/game/options"; return; }
    const dir = { ArrowDown: [0, 1], ArrowUp: [0, -1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] }[e.key];
    if (dir) { e.preventDefault(); moveFocus(...dir); }
  };
}

// the menu's background: a real match between the two teams, played by the match core on the server exactly like Watch in
// Quick match, drawn with the match's own pitch, players and nets and a still camera on the whole pitch (the CSS tilts it).
// A new match starts after each final whistle; it is paused while the tab is hidden and closed when the menu goes.
// "showcase" tells the server nobody plays it: a restart on new code does not wait for it, and start() connects again after it.
// With reduced motion: the kickoff line-up only.
export function showcase(cv, teams, onFrame, onGoalEv) {
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const S = { ws: null, meta: null, frames: [], timer: 0, done: false };
  const send = (o) => { try { if (S.ws && S.ws.readyState === 1) S.ws.send(JSON.stringify(o)); } catch (e) {} };
  const vis = () => send({ pause: document.hidden });
  S.stop = () => {
    if (S.done) return;
    S.done = true; clearTimeout(S.timer); document.removeEventListener("visibilitychange", vis);
    send({ quit: 1 }); try { S.ws.close(); } catch (e) {}
    if (G.showcase === S) G.showcase = null;
  };
  if (G.showcase) G.showcase.stop();
  G.showcase = S;
  document.addEventListener("visibilitychange", vis);
  function start() {
    if (S.done) return;
    const ws = S.ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws/match");
    let ended = false;
    ws.onopen = () => {
      ws.send(JSON.stringify({ showcase: true, setup: { home: teams[0].id, away: teams[1].id, pitch: "big", size: 5, duration: 300, control: "none", allow_draw: true, record: false } }));
      if (document.hidden) send({ pause: true });
    };
    ws.onmessage = (e) => {
      if (S.ws !== ws) return;
      const d = JSON.parse(e.data);
      if (d.k === "m") { prepareMeta(S, d); S.frames = []; }
      else if (d.k === "f") {
        d.at = performance.now();
        S.frames.push(d); if (S.frames.length > 8) S.frames.shift();
        for (const ev of d.ev || []) onGoalEv(ev);
        onFrame(d);
        if (still) { draw(); S.stop(); }
      } else if (d.k === "r" && !ended) {
        ended = true;
        S.timer = setTimeout(() => { send({ quit: 1 }); try { ws.close(); } catch (er) {} start(); }, 6000);
      } else if (d.k === "e") { onFrame(null); S.stop(); }
    };
    ws.onclose = () => { if (S.ws === ws && !ended && !S.done) S.timer = setTimeout(start, 5000); };   // the server went away: try again later
  }
  function draw() {
    const m = S.meta, fr = S.frames;
    const dpr = Math.min(2, window.devicePixelRatio || 1), cw = cv.clientWidth, ch = cv.clientHeight;
    if (!m || !fr.length || !cw || !ch) return;
    if (cv.width !== Math.round(cw * dpr) || cv.height !== Math.round(ch * dpr)) { cv.width = Math.round(cw * dpr); cv.height = Math.round(ch * dpr); }
    const ctx = cv.getContext("2d"), P = m.pitch, bx = P.out_x + 6, by = P.out_y + 6, u = Math.min(cw / (2 * bx), ch / (2 * by));
    ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, cv.width, cv.height);
    ctx.setTransform(dpr * u, 0, 0, dpr * u, (dpr * cw) / 2, (dpr * ch) / 2);
    // as drawMatch: positions interpolated between the two frames around (now - one tick)
    const rt = performance.now() - 20;
    let a = fr[fr.length - 1], b = a, k = 0;
    for (let i = fr.length - 1; i > 0; i--) if (fr[i - 1].at <= rt) { a = fr[i - 1]; b = fr[i]; k = Math.min(1, Math.max(0, (rt - a.at) / Math.max(b.at - a.at, 1))); break; }
    if (b.t < a.t || a.p.length !== b.p.length) { a = b; k = 0; }
    const L = (x, y) => x + (y - x) * k;
    ctx.save();
    ctx.beginPath(); ctx.roundRect(-bx, -by, 2 * bx, 2 * by, 16); ctx.clip();
    drawPitch(ctx, m); drawPlayers(ctx, S, m, a, b, L, b); drawNets(ctx, m);
    ctx.restore();
  }
  start();
  if (still) return;
  const loop = () => { if (S.done) return; if (!cv.isConnected) { S.stop(); return; } draw(); requestAnimationFrame(loop); };
  requestAnimationFrame(loop);
}
