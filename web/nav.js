// The trail of pages visited, shared by the Game and the Lab, so that "back" returns to the page you came from (docs/design.md "Back").
// Every entry of the browser's history carries its place in the trail (history.state.nav); what each place was ({hash, name}) is kept in
// sessionStorage, so it survives a reload. Only this file may call history.* or location.replace: anything else would erase the place.
"use strict";
window.Nav = (() => {
  const KEY = "soccer.trail", norm = (h) => new URL(h || "#", location.href).hash;
  let trail = [], at = 0, dir = 0, leaving = 0;
  const kept = new Map();                                                // place -> {page, obj}: unsaved state of a visit, gone with the page
  const save = () => { try { sessionStorage.setItem(KEY, JSON.stringify(trail)); } catch (e) {} };
  // two addresses of one page: the album's sizes, the sections of Teams, your sizes, a player's sizes and sections, a run's tabs
  function page(hash) {
    const [a, b, c] = String(hash).replace(/^#\/?/, "").split("?")[0].split("/");
    if (a !== "game") return a === "run" ? "run/" + b : a || "now";
    if (b === "rankings" || (b === "players" && (!c || c === "size"))) return "album";
    return b === "players" ? "player/" + c : "game/" + (b || "");
  }
  function stamp(i, hash) {
    const old = trail[i];
    at = i; trail[i] = old && page(old.hash) === page(hash) ? { ...old, hash } : { hash, name: "" };
    if (kept.has(i) && kept.get(i).page !== page(hash)) kept.delete(i);
    if (history.state?.nav !== i || location.hash !== hash) history.replaceState({ nav: i }, "", hash || location.href);
    save();
  }
  // after the address changed: a place already in the trail (back, forward), the same place (replaced), or a step to a new page
  function sync() {
    clearTimeout(leaving); leaving = 0;
    const i = history.state?.nav, hash = location.hash;
    if (Number.isInteger(i)) { if (i !== at || trail[i]?.hash !== hash) { dir = Math.sign(i - at); stamp(i, hash); } return; }
    if (trail[at] && trail[at].hash === hash) return stamp(at, hash);
    dir = 1; trail.length = Math.min(trail.length, at + 1);
    for (const k of [...kept.keys()]) if (k > at) kept.delete(k);
    stamp(at + 1, hash);
  }
  // where back leads: the last page before this one that is another page, else `parent` ([address, name])
  function find() {
    const here = page(location.hash);
    for (let k = at - 1; k >= 0 && trail[k]; k--) if (page(trail[k].hash) !== here) return k;
    return -1;
  }
  function from(parent) {
    const k = find(), [href, label] = k < 0 ? parent : [trail[k].hash, trail[k].name || "Back"];
    return { href, label, page: page(href) };
  }
  function back(parent) {
    if (leaving) return;                                                 // a second press before the first has arrived
    const k = find(), open = (h) => { location.hash = h; };
    if (k < 0) { replace(parent[0]); return; }                           // nothing behind it: the parent in its place, so it does not lead back here
    leaving = setTimeout(() => { leaving = 0; open(trail[k].hash); }, 700);   // the browser did not move: open the page itself
    history.go(k - at);
  }
  const set = (hash) => stamp(at, norm(hash));                            // another address for this page, not a step
  const replace = (hash) => { hash = norm(hash); trail[at] = { hash, name: "" }; kept.delete(at); location.replace(hash); };   // another page in place of this one
  const name = (text) => { if (trail[at] && trail[at].name !== text) { trail[at].name = text; save(); } };

  const i0 = history.state?.nav;
  if (Number.isInteger(i0)) { try { trail = JSON.parse(sessionStorage.getItem(KEY)) || []; } catch (e) {} stamp(i0, location.hash); }
  else stamp(0, location.hash);                                          // a fresh start: whatever an older trail said is not behind this page
  window.addEventListener("popstate", sync);
  window.addEventListener("hashchange", sync);
  document.addEventListener("click", (e) => {                            // ‹ of a page (web/game/core.js dash); a modified click opens the link as usual
    const a = e.target.closest?.("a[data-nav]");
    if (!a || e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    e.preventDefault(); back([a.getAttribute("href"), ""]);
  });
  return { set, replace, from, back, name, page, dir: () => dir, keep: (obj) => kept.set(at, { page: page(location.hash), obj }), kept: () => kept.get(at)?.obj || null };
})();
