// The Game (web/game.js has the overview): the player card ("Night edition"): near black, the face on a glow in the club's colour. Used
// by the player pages and the album (players.js), Become a Legend (legend.js) and Become a Coach (coach.js); the look is .pc in
// web/game.css. stickerCard = its HTML, wireCard = the tilt and the turn to its other side, cardRows / cardBars = what a back is made of.
import { $, esc } from "./core.js";

// its metal says how strong the player is, from its Elo alone: the same thresholds at every size; a rating counts once it is placed.
// Display only, nothing reads it back. Without a tier ("") the card has no metal at all
export const TIERS = [["gold", "Gold", 2300], ["silver", "Silver", 2000], ["bronze", "Bronze", 1700]];
export const tierOf = (r) => (r && r.games && r.placed ? (TIERS.find((t) => r.elo >= t[2]) || [""])[0] : "");
// a player's number (soccer/game/cardnumbers.py: the order they were created in, never changed); 0 is yours, no player has it
export const cardNo = (n) => (n == null ? "" : "#" + String(n).padStart(4, "0"));

// the glow behind the face: the first of the club's colours that can glow on black and is not a near white, else steel
function glowOf(...cols) {
  const c = cols.find((x) => { const l = x ? Draw.luminance(Draw.rgb(x)) : 0; return l > 0.12 && l < 0.86; });
  return "#" + String(c || "6f7f95").replace("#", "");
}
// a font size in the card's em (a 30th of its width): `most`, or less so that the text fits `width` em
const fit = (text, most, width) => `font-size:${Math.min(most, width / (0.58 * Math.max(1, [...String(text)].length))).toFixed(2)}em`;
const TURN = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 11a8 8 0 0 1 14-4.5L20 9M20 4v5h-5M20 13a8 8 0 0 1-14 4.5L4 15M4 20v-5h5"/></svg>';

// cls: "" (300 px), "mid" (a career's page, Ranked) or "small" (the album, the Coach's squad; in a .cr row as wide as a fifth of it). faceHtml: a face without its background (spec.bare).
// tag: the line under the name; sign: a signature across the photo; href: the whole card is a link; back: the HTML of its other side;
// button: the whole card is a button (the team builder), attrs: more attributes; deal: it has a plain back to be turned from (.deal)
export function stickerCard({ name, faceHtml, elo, eloLabel = "", number, tier = "", tag = "", team, c1, c2, cls = "", back = "", sign = "", href = "", button = false, attrs = "", deal = false }) {
  const parts = String(name).trim().split(/\s+/), last = parts.length > 1 ? parts.pop() : parts[0], first = parts.length && parts[0] !== last ? parts.join(" ") : "";
  const top = elo ?? "New", el = href ? "a" : button ? "button" : "div";
  return `<${el} class="pc ${cls} ${tier}" style="--glow:${glowOf(c1, c2)}"${href ? ` href="${href}"` : button ? ' type="button"' : ""} ${attrs}><div class="pc-turn">
    <div class="pc-side pc-front"><i class="pc-bg"></i><div class="pc-face">${faceHtml}</div><i class="pc-fade"></i>
      <div class="pc-top"><b style="${fit(top, 4.4, 15)}">${esc(top)}</b>${eloLabel ? `<small class="pc-lab">${esc(eloLabel)}</small>` : ""}<small>${cardNo(number)}</small></div>
      ${team ? `<div class="pc-crest">${Draw.logoTag(team.id, /\bsmall\b/.test(cls) ? 24 : 36)}</div>` : ""}
      ${sign ? `<div class="pc-sign" aria-hidden="true"><span style="${fit(sign, 3.4, 14)}">${esc(sign)}</span></div>` : ""}
      <div class="pc-name">${first ? `<span>${esc(first)}</span>` : ""}<b style="${fit(last, 4.7, 26)}">${esc(last)}</b><em>${esc(tag)}</em></div><i class="pc-sweep"></i></div>
    ${back ? `<div class="pc-side pc-back" inert><i class="pc-bg"></i><div class="pc-bhead"><b style="${fit(last, 2.8, 19)}">${esc(last)}</b><small>${cardNo(number)}</small></div><div class="pc-body">${back}</div></div>` : deal ? DOWN : ""}</div>
    ${back ? `<button type="button" class="pc-flip" aria-pressed="false" aria-label="Turn the card" title="Turn the card">${TURN}</button>` : ""}</${el}>`;
}

// a card face down (a ranked match before its draw), and a line-up of one player `n` times: its card with the others fanned behind it
const DOWN = '<div class="pc-side pc-back pc-down" aria-hidden="true"><i class="pc-bg"></i><i class="pc-ball"></i></div>';
export const cardDown = (cls = "small") => `<div class="pc ${cls}" aria-hidden="true">${DOWN}</div>`;
export const cardFan = (html, n) => `<div class="pc-fan"><i></i><i></i>${html}<b class="pc-times">×${n}</b></div>`;

// the parts of a back: label - value rows, small label / value tiles, and bars of how many players one is better than
export const cardRows = (rows) => `<div class="pc-rows">${rows.map(([k, v]) => `<div><span>${esc(k)}</span><b>${esc(v)}</b></div>`).join("")}</div>`;
export const cardTiles = (rows) => `<div class="pc-tiles">${rows.map(([k, v]) => `<div><b>${esc(v)}</b><small>${esc(k)}</small></div>`).join("")}</div>`;
export const cardBars = (rows) => `<div class="pc-bars">${rows.map(([k, pct]) => `<div><span>${esc(k)}</span><i><i style="width:${Math.max(3, pct)}%"></i></i><em>top ${Math.max(1, 100 - pct)}%</em></div>`).join("")}</div>`;

// a light tilt that follows the pointer (not with reduced motion); a card with a back turns on its button or a click anywhere on it. The
// turn (web/game.css .pc-turn) goes edge-on, swaps the two sides and comes back: only one side exists at a time, so no browser has to hide
// the far one (Safari drew the mirrored back, or half of a side, for a moment)
export function wireCard(card) {
  if (!card) return;
  const flip = $(".pc-flip", card);
  if (flip) {
    const turn = () => {
      const on = card.classList.toggle("turned");
      card.classList.add("moved");
      flip.setAttribute("aria-pressed", String(on));
      $(".pc-front", card).inert = on; $(".pc-back", card).inert = !on;
    };
    flip.onclick = (e) => { e.stopPropagation(); turn(); };
    card.addEventListener("click", (e) => { if (!e.target.closest("a, button")) turn(); });
  }
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  card.addEventListener("pointermove", (e) => {
    const r = card.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
    card.style.transform = `perspective(900px) rotateY(${x * 9}deg) rotateX(${-y * 9}deg)`;
    card.style.setProperty("--fx", `${(x + 0.5) * 100}%`);
  });
  card.addEventListener("pointerleave", () => { card.style.transform = ""; });
}
