// The Game (web/game.js has the overview): build a team. Two tabs. Line-up: five players in order, as cards on a pitch (an order, not
// positions: there is no tactic, every player plays its own style in any team), picked from the album below; rule-based and net players can
// be mixed. Crest and kit: colours, kit and crest (web/draw.js draws every choice of web/backend/api.py CREST), all from pictures.
// Saved on this machine only (POST /api/game/team -> local/my_teams/, web/backend/api.py save_team); the teams of data/teams can be
// copied, never edited. A click repaints the slots and the cards it changes, never the whole album.
import { TIERS, cardNo, tierOf } from "./card.js";
import { $, G, KIND_SHORT, api, esc, fillArt, go, mount, prefs, putTeam, savePrefs, shell, sizesText } from "./core.js";
import { ALBUM_SORT, KINDS, POSITIONS, SIZES, headline, inKind, lazyArt, playerCard, tagText } from "./players.js";

const PALETTE = ["e74c3c", "b3122d", "e67e22", "f1c40f", "2ecc71", "0b6e4f", "1abc9c", "00a8e8", "3498db", "1f3a93", "9b59b6", "e84393", "8d5a36", "2c3e50", "1d1d1f", "8d98ab", "f5f0e8", "ffffff"];
const pick = (xs) => xs[Math.floor(Math.random() * xs.length)];
const far = (a, b) => Draw.dist(Draw.rgb(a), Draw.rgb(b));
const upper = (s) => s.charAt(0).toUpperCase() + s.slice(1);

// a crest in two colours: the symbol in a third one that stands out from both
const symbolCol = (c1, c2) => ["ffffff", "ffd54a", "1d1d1f", "e74c3c"].map((c) => [Math.min(far(c, c1), far(c, c2)), c]).sort((a, b) => b[0] - a[0]).slice(0, 2).map((x) => x[1]);
const randomCrest = (opts, c1, c2) => ({ shape: pick(opts.crest.shape), pattern: pick(opts.crest.pattern), symbol: pick(opts.crest.symbol.filter((s) => s !== "none")),
  c3: pick(symbolCol(c1, c2)) });
function randomLook(opts) {
  const c1 = pick(PALETTE), c2 = pick(PALETTE.filter((c) => far(c, c1) > 0.45));
  return { colors: { primary: c1, secondary: c2 }, kit: pick(opts.kits), logo: randomCrest(opts, c1, c2) };
}

// which players take the pitch at each size: the first N of the line-up who can play it, repeated from the top if fewer (soccer/game/teams.py)
export function fielded(lineup, n) {
  const pool = lineup.map((id) => G.playerById[id]).filter((p) => p && p.sizes.includes(n));
  return pool.length ? Array.from({ length: n }, (_, i) => pool[i % pool.length]) : [];
}
// the sizes at which the player of slot i takes the pitch: those where fewer than N players before it can play
const playsAt = (lineup, i) => SIZES.filter((n) => {
  const can = (id) => G.playerById[id]?.sizes.includes(n);
  return can(lineup[i]) && lineup.slice(0, i).filter(can).length < n;
});
function fromText(lineup, i) {
  const at = playsAt(lineup, i);
  if (!at.length) return ["Never on the pitch", true];
  if (at.length === 1) return [`${at[0]}v${at[0]} only`, at[0] !== 5 || i < 4];
  return at.length === 6 - at[0] ? [at[0] === 1 ? "Every size" : `From ${at[0]}v${at[0]}`, false] : [at.map((n) => `${n}v${n}`).join(", "), true];
}

export async function builder(teamId, copy) {
  const opts = G.cat.builder;
  const src = G.byId[teamId];
  const edit = src && src.custom && !copy;
  const d = src ? { id: edit ? src.id : "", name: edit ? src.name : src.name.slice(0, 24) + " (mine)", short: edit ? src.short : "",
                    colors: { primary: src.colors[0], secondary: src.colors[1] }, kit: src.kit, logo: { ...src.logo },
                    lineup: src.lineup.slice() }
    : { id: "", name: "My Team", short: "", ...randomLook(opts), lineup: [G.builderSeed || "", "", "", "", ""] };
  G.builderSeed = null;
  let slot = Math.max(0, d.lineup.findIndex((x) => !x)), saving = false;
  const filt = { q: "", tier: "", pos: "", kind: "", sort: "elo" };
  const select = (id, label, items) => `<select class="pl-sel" id="bd-${id}" aria-label="${label}">${items.map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join("")}</select>`;

  const v = mount(shell(`<div class="bd">
    <section class="gp-hero row bd-head" id="bd-head"><div class="ks-mark" aria-hidden="true"></div><span class="bd-crest"></span>
      <div class="gt-info"><div class="gp-pill">${edit ? "Your team" : src ? "Copy of " + esc(src.name) : "New team"} · My Teams</div>
        <div class="bd-names"><input class="bd-name" id="bd-name" maxlength="30" value="${esc(d.name)}" aria-label="Team name">
          <label class="bd-short">Short name <input id="bd-short" maxlength="4" value="${esc(d.short)}"></label></div>
        <div class="gt-who" id="bd-sizes" aria-live="polite"></div></div>
      <div class="bd-actions"><button type="button" class="ks-go" id="bd-save">Save</button>
        ${edit ? '<button type="button" class="ks-btn2" id="bd-play">Quick match</button><button type="button" class="ks-btn2 bd-del" id="bd-del">Delete</button>' : ""}</div></section>
    <p class="g-bad bd-err" id="bd-err" role="alert" hidden></p>
    <div class="gp-tabs bd-tabs" role="tablist"><button type="button" role="tab" data-tab="line">Line-up</button><button type="button" role="tab" data-tab="look">Crest and kit</button></div>
    <div data-page="line">
      <section class="bd-pitch"><svg viewBox="0 0 1200 330" preserveAspectRatio="none" aria-hidden="true"><path d="M600 0V330M0 70H120V260H0M1200 70H1080V260H1200" vector-effect="non-scaling-stroke"/><ellipse cx="600" cy="165" rx="95" ry="95" vector-effect="non-scaling-stroke"/></svg>
        <div class="bd-slots cr"><div class="cr-in" id="bd-slots"></div></div></section>
      <p class="g-caption bd-note" id="bd-note"></p>
      <div class="bd-ph"><h2>Pick a player for slot <span id="bd-slotno"></span></h2><span class="g-caption" id="bd-count"></span></div>
      <div class="pl-filters"><input id="bd-q" class="pl-q" type="search" placeholder="Name, style or number" aria-label="Search players">
        ${select("tier", "Tier", [["", "Any tier"], ...TIERS.map(([k, l]) => [k, l]), ["none", "No tier"]])}${select("pos", "Position", [["", "Any position"], ...POSITIONS])}
        ${select("kind", "Brain", [["", "Any brain"], ...KINDS.slice(1)])}${select("sort", "Sort by", Object.entries(ALBUM_SORT).map(([k, [l]]) => [k, l]))}</div>
      <div class="pl-album" id="bd-pool"></div></div>
    <div data-page="look" class="bd-look">
      <section class="gp-card bd-live"><div class="bd-big" id="bd-big"></div>
        <button type="button" class="ks-btn2" id="bd-random">Surprise me</button>
        <div class="bd-h">Ideas in your colours<button type="button" class="ks-btn2" id="bd-more">Other ideas</button></div><div class="bd-ideas" id="bd-ideas"></div></section>
      <section class="gp-card"><div class="bd-cols">${[["c1", "Main colour"], ["c2", "Second colour"], ["c3", "Symbol colour"]].map(([k, l]) => `<div><div class="bd-h">${l}</div>
          <div class="bd-sws" role="group" aria-label="${l}" data-col="${k}">${PALETTE.map((c) => `<button type="button" class="bd-sw" data-c="${c}" style="--c:#${c}" aria-label="#${c}" title="#${c}"></button>`).join("")}<label class="bd-free">Other…<input type="color" aria-label="${l}: any colour"></label></div></div>`).join("")}</div>
        ${[["kit", "Kit", opts.kits], ["shape", "Crest shape", opts.crest.shape], ["pattern", "Crest pattern", opts.crest.pattern], ["symbol", "Crest symbol", opts.crest.symbol]]
          .map(([k, l, xs]) => `<div class="bd-h">${l}</div><div class="bd-tiles" role="group" aria-label="${l}" data-opt="${k}">${xs.map((x) => `<button type="button" class="bd-tile" data-v="${x}"><span class="bd-pic"></span>${upper(x)}</button>`).join("")}</div>`).join("")}</section></div>
    </div>`, [["1-5", "slot"], ["Enter", "save"], ["Esc", "back"]], "bd-page"));

  const root = $(".bd", v);                                             // gone once another page is shown (`v` stays)
  // ---------- the look ----------
  const short = () => (d.short.trim() || d.name.trim().slice(0, 3)).replace(/\s+/g, "").toUpperCase().slice(0, 4);
  const look = (over = {}) => ({ ...d.logo, c1: d.colors.primary, c2: d.colors.secondary, text: short(), ...over });
  const asTeam = () => ({ id: "draft", colors: [d.colors.primary, d.colors.secondary], kit: d.kit, logo: look() });
  let ideas = [];
  const newIdeas = () => { ideas = Array.from({ length: 8 }, () => randomCrest(opts, d.colors.primary, d.colors.secondary)); };
  function kitDisc(pattern, px) {                                      // the disc a player is on the pitch
    const cv = document.createElement("canvas"), k = window.devicePixelRatio || 1, x = cv.getContext("2d");
    cv.width = cv.height = px * k; cv.style.width = cv.style.height = px + "px"; x.scale(k, k);
    Draw.kit(x, px / 2, px / 2, px / 2 - 2, "#" + d.colors.primary, "#" + d.colors.secondary, pattern);
    return cv;
  }
  let queued = 0;
  const paintLook = () => { if (!queued) queued = requestAnimationFrame(() => { queued = 0; if (root.isConnected) drawLook(); }); };   // dragging a colour: once a frame
  function drawLook() {
    $(".bd-crest", v).replaceChildren(Draw.logoCanvas(look(), 110));
    $(".ks-mark", v).replaceChildren(Draw.logoCanvas(look(), 520));
    root.style.setProperty("--kc", "#" + d.colors.primary);
    $("#bd-head", v).style.setProperty("--kc", "#" + d.colors.primary);
    $("#bd-short", v).placeholder = short();
    if (tab !== "look") return;
    const p = d.lineup.map((id) => G.playerById[id]).find(Boolean);
    $("#bd-big", v).replaceChildren(Draw.logoCanvas(look(), 190), Draw.faceCanvas(Draw.faceSpec(p?.id || "shirt", { c1: d.colors.primary, c2: d.colors.secondary, pattern: d.kit }, p?.face || {}), 150));
    $("#bd-ideas", v).replaceChildren(...ideas.map((x, i) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "bd-tile"; b.dataset.i = i; b.title = `${upper(x.shape)}, ${x.pattern}, ${x.symbol}`; b.setAttribute("aria-label", b.title);
      b.append(Draw.logoCanvas(look(x), 62)); return b;
    }));
    for (const g of v.querySelectorAll("[data-opt]")) {
      const k = g.dataset.opt, cur = k === "kit" ? d.kit : d.logo[k];
      for (const b of g.children) {
        const on = b.dataset.v === cur, pic = k === "kit" ? kitDisc(b.dataset.v, 56) : Draw.logoCanvas(look({ [k]: b.dataset.v }), 60);
        b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on));
        $(".bd-pic", b).replaceChildren(pic);
      }
    }
    const cols = { c1: d.colors.primary, c2: d.colors.secondary, c3: d.logo.c3 || "ffffff" };
    for (const g of v.querySelectorAll("[data-col]")) {
      const cur = cols[g.dataset.col].toLowerCase();
      for (const b of g.querySelectorAll(".bd-sw")) { const on = b.dataset.c === cur; b.classList.toggle("on", on); b.setAttribute("aria-pressed", String(on)); }
      const free = $("input", g); free.value = "#" + cur; free.parentElement.classList.toggle("on", !PALETTE.includes(cur));
    }
  }
  // ---------- the line-up ----------
  function paintSlots() {
    const team = asTeam(), host = $("#bd-slots", v), had = host.contains(document.activeElement) ? document.activeElement.dataset : null;
    host.innerHTML = d.lineup.map((id, i) => {
      const p = G.playerById[id], [from, odd] = p ? fromText(d.lineup, i) : ["", false];
      return `<div class="cr-c bd-slot${i === slot ? " on" : ""}" data-i="${i}"${p ? ' draggable="true"' : ""}><span class="k">${i + 1}</span>
        ${p ? playerCard(p, { team, px: 170, button: true, attrs: `data-slot="${i}" aria-label="Slot ${i + 1}: ${esc(p.name)}"` }) : `<button type="button" class="bd-empty" data-slot="${i}">Pick a player</button>`}
        <span class="bd-from${odd ? " no" : ""}">${p ? esc(from) : "Empty"}</span>
        <span class="bd-moves"><button type="button" class="bd-mini" data-left="${i}" title="Earlier" aria-label="Move slot ${i + 1} earlier" ${i === 0 ? "disabled" : ""}>←</button><button type="button" class="bd-mini" data-right="${i}" title="Later" aria-label="Move slot ${i + 1} later" ${i === 4 ? "disabled" : ""}>→</button>
          <button type="button" class="bd-mini" data-clear="${i}" title="Empty the slot" aria-label="Empty slot ${i + 1}" ${p ? "" : "disabled"}>×</button></span></div>`;
    }).join("");
    Draw.fillLogos(host, { draft: team }); fillArt(host);
    if (had) { const k = ["slot", "left", "right", "clear"].find((x) => x in had); if (k) (host.querySelector(`[data-${k}="${slot}"]:not(:disabled)`) || host.querySelector(`[data-slot="${slot}"]`))?.focus(); }   // a keyboard user stays on the slot
    $("#bd-slotno", v).textContent = slot + 1;
    const full = d.lineup.every(Boolean), can = SIZES.filter((n) => fielded(d.lineup, n).length);
    $("#bd-sizes", v).textContent = full ? `Plays ${sizesText(can)}` : `${d.lineup.filter(Boolean).length} of 5 players: fill every slot to save the team.`;
    const out = [...new Set(d.lineup)].map((id) => G.playerById[id]).filter((p) => p && p.sizes.length < 5);
    $("#bd-note", v).textContent = "A match of N per side fields the first N who can play that size. The order is not a position: every player plays its own style in any team."
      + (out.length ? ` ${out.map((p) => `${p.name} plays ${sizesText(p.sizes)} only`).join(", ")}: ${out.length > 1 ? "they sit" : "it sits"} out at the other sizes.` : "");
    $("#bd-save", v).disabled = saving || !full || !can.length;
  }
  const cards = new Map();                                             // player id -> its card in the album
  function mark() {                                                    // which cards of the album are in the line-up: only these change
    for (const [id, el] of cards) {
      const at = d.lineup.map((x, i) => (x === id ? i + 1 : 0)).filter(Boolean);
      if (at.length) el.dataset.in = `Slot ${at.join(", ")}`; else if (el.dataset.in) delete el.dataset.in;
    }
  }
  const rows = G.cat.players.map((p) => { const r = headline(p); return { p, name: p.name, number: p.number ?? 1e9, games: r?.games || 0, elo: r?.elo ?? 0, tier: tierOf(r),
    text: `${p.name} ${tagText(p)} ${p.brain} ${KIND_SHORT[p.kind]} ${cardNo(p.number)}`.toLowerCase() }; });
  function paintPool() {
    const q = filt.q.trim().toLowerCase();
    const list = rows.filter((r) => inKind(r.p, filt.kind) && (!filt.pos || r.p.position?.id === filt.pos) && (!filt.tier || (r.tier || "none") === filt.tier) && (!q || r.text.includes(q)))
      .sort((a, b) => ALBUM_SORT[filt.sort][1](a, b) || a.name.localeCompare(b.name));
    const host = $("#bd-pool", v);
    $("#bd-count", v).textContent = `${list.length} card${list.length === 1 ? "" : "s"} · Elo at 5v5`;
    host.innerHTML = list.map(({ p }) => `<div class="bd-pick" data-p="${esc(p.id)}" draggable="true">${playerCard(p, { button: true })}<a class="bd-info" href="#/game/players/${encodeURIComponent(p.id)}" aria-label="About ${esc(p.name)}" title="About ${esc(p.name)}">i</a></div>`).join("")
      || '<p class="gh-empty">No player matches. Change a filter or the search.</p>';
    cards.clear();
    for (const el of host.querySelectorAll(".bd-pick")) cards.set(el.dataset.p, el);
    lazyArt(host, ".bd-pick"); mark();
  }
  const err = (msg) => { const e = $("#bd-err", v); e.hidden = !msg; e.textContent = msg || ""; };
  const changed = () => { paintSlots(); mark(); };
  const put = (id, i) => { d.lineup[i] = id; const next = d.lineup.findIndex((x) => !x); slot = next >= 0 ? next : i; changed(); };
  const swap = (i, j) => { [d.lineup[i], d.lineup[j]] = [d.lineup[j], d.lineup[i]]; slot = j; changed(); };
  let tab = "line";
  function showTab(k) {
    tab = k;
    for (const b of v.querySelectorAll("[data-tab]")) { b.classList.toggle("on", b.dataset.tab === k); b.setAttribute("aria-selected", String(b.dataset.tab === k)); }
    for (const p of v.querySelectorAll("[data-page]")) p.hidden = p.dataset.page !== k;
    if (k === "look") drawLook(); else paintSlots();                   // the cards in the colours picked meanwhile
  }

  // ---------- events ----------
  v.querySelectorAll("[data-tab]").forEach((b) => (b.onclick = () => showTab(b.dataset.tab)));
  const slots = $("#bd-slots", v), pool = $("#bd-pool", v);
  slots.onclick = (e) => {
    const b = e.target.closest("button"), box = e.target.closest(".bd-slot"); if (!box) return;
    const i = +box.dataset.i;
    if (b && "left" in b.dataset) return swap(i, i - 1);
    if (b && "right" in b.dataset) return swap(i, i + 1);
    if (b && "clear" in b.dataset) d.lineup[i] = "";
    slot = i; changed();
  };
  pool.onclick = (e) => { if (!e.target.closest(".pc")) return; put(e.target.closest(".bd-pick").dataset.p, slot); };   // the "i" opens the player's page
  // drag: a slot onto another swaps them, a card of the album onto a slot puts it there
  let drag = null;
  root.addEventListener("dragstart", (e) => {
    const s = e.target.closest?.(".bd-slot"), p = e.target.closest?.(".bd-pick");
    if (!s && !p) return;
    drag = s ? { i: +s.dataset.i } : { id: p.dataset.p };
    e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", "");
    e.dataTransfer.setDragImage((s || p).querySelector(".pc"), 60, 80);
  });
  const over = (e) => (drag ? e.target.closest?.(".bd-slot") : null);
  const unmark = () => slots.querySelectorAll(".drop").forEach((x) => x.classList.remove("drop"));
  slots.addEventListener("dragover", (e) => { const s = over(e); unmark(); if (s) { e.preventDefault(); s.classList.add("drop"); } });
  slots.addEventListener("dragleave", unmark);
  slots.addEventListener("drop", (e) => {
    const s = over(e); if (!s) return;
    e.preventDefault(); unmark();
    const j = +s.dataset.i, from = drag; drag = null;
    setTimeout(() => { if (from.id) put(from.id, j); else if (from.i !== j) swap(from.i, j); });   // once the browser has ended the drag: its card goes in the repaint
  });
  root.addEventListener("dragend", () => { drag = null; unmark(); });
  $("#bd-q", v).oninput = (e) => { filt.q = e.target.value; paintPool(); };
  for (const k of ["tier", "pos", "kind", "sort"]) $("#bd-" + k, v).onchange = (e) => { filt[k] = e.target.value; paintPool(); };
  $("#bd-name", v).oninput = (e) => { d.name = e.target.value; paintLook(); };
  $("#bd-short", v).oninput = (e) => { d.short = e.target.value; paintLook(); };
  $("#bd-name", v).onchange = $("#bd-short", v).onchange = () => { if (tab === "line") paintSlots(); };   // a crest with initials
  const setCol = (k, c) => { if (k === "c3") d.logo.c3 = c; else d.colors[k === "c1" ? "primary" : "secondary"] = c; paintLook(); };
  for (const g of v.querySelectorAll("[data-col]")) {
    g.onclick = (e) => { const b = e.target.closest(".bd-sw"); if (b) setCol(g.dataset.col, b.dataset.c); };
    $("input", g).oninput = (e) => setCol(g.dataset.col, e.target.value.slice(1));
  }
  for (const g of v.querySelectorAll("[data-opt]")) g.onclick = (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (g.dataset.opt === "kit") d.kit = b.dataset.v; else d.logo[g.dataset.opt] = b.dataset.v;
    paintLook();
  };
  $("#bd-ideas", v).onclick = (e) => { const b = e.target.closest("button"); if (b) { Object.assign(d.logo, ideas[+b.dataset.i]); paintLook(); } };
  $("#bd-more", v).onclick = () => { newIdeas(); paintLook(); };
  $("#bd-random", v).onclick = () => { const r = randomLook(opts); Object.assign(d, { colors: r.colors, kit: r.kit, logo: r.logo }); newIdeas(); paintLook(); };
  async function save() {
    if (saving) return;
    if (!d.lineup.every(Boolean)) { showTab("line"); return err("Fill all five slots first."); }
    err(""); saving = true;
    const b = $("#bd-save", v); b.disabled = true; b.textContent = "Saving…";
    try {
      const r = await api("/api/game/team", { action: "save", team: { ...d, logo: look() } });
      putTeam(r.team);
      if (root.isConnected) go("#/game/teams/" + encodeURIComponent(r.team.id));
    } catch (e) { saving = false; b.disabled = false; b.textContent = "Save"; err(e.message); }
  }
  $("#bd-save", v).onclick = save;
  if (edit) {
    $("#bd-del", v).onclick = async () => {
      if (!confirm(`Delete ${d.name}? It cannot be undone.`)) return;
      try { await api("/api/game/team", { action: "delete", id: d.id }); putTeam(null, d.id); go("#/game/teams"); } catch (e) { err(e.message); }
    };
    $("#bd-play", v).onclick = () => {
      prefs.sides = [d.id, (prefs.sides || [])[1] && prefs.sides[1] !== d.id ? prefs.sides[1] : G.cat.teams.find((x) => x.id !== d.id).id];
      savePrefs(); go("#/game/quick");
    };
  }
  newIdeas(); drawLook(); showTab("line"); paintPool();
  G.keyHandler = (e, down) => {
    if (!down || e.repeat) return;
    const tag = document.activeElement?.tagName, typing = tag === "INPUT" || tag === "SELECT";
    if (e.key === "Escape") { if (typing) document.activeElement.blur(); else history.length > 1 ? history.back() : go("#/game/teams"); }
    else if (!typing && e.key >= "1" && e.key <= "5") { slot = Number(e.key) - 1; if (tab === "line") changed(); else showTab("line"); }
    else if (e.key === "Enter" && tag !== "BUTTON" && tag !== "A" && tag !== "SELECT") { e.preventDefault(); save(); }
  };
}
