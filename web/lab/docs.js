// The Lab (web/lab/core.js has the overview): the Docs page: the project's Markdown files. Its groups, names and descriptions come from
// lab/dashboard.py DOC_FILES. #/docs = one line per document · #/docs/<id>[/<section>] = a document between the groups and its outline.
"use strict";

const docs = { list: null, text: {}, html: {}, heads: {}, index: {}, loading: new Set(), q: "", last: null, at: null, spy: null };
function loadDocs(id) {
  const key = id || "*";
  if (docs.loading.has(key)) return;
  docs.loading.add(key);
  (id ? fetchDoc(id) : fetch("/api/docs").then((r) => r.json()).then((d) => { docs.list = d.docs; }).catch(() => { docs.list = []; }))
    .finally(() => { docs.loading.delete(key); rerender(); });
}
const fetchDoc = (id) => fetch("/api/docs/" + encodeURIComponent(id)).then((r) => (r.ok ? r.text() : Promise.reject())).then((t) => { docs.text[id] = t; }).catch(() => { docs.text[id] = null; });
function loadAllDocs() {                    // the search reads every document once
  if (docs.loading.has("all")) return;
  docs.loading.add("all");
  Promise.all(docs.list.filter((d) => docs.text[d.id] === undefined).map((d) => fetchDoc(d.id))).finally(() => { docs.loading.delete("all"); rerender(); });
}
const docHref = (id, section) => `#/docs/${encodeURIComponent(id)}${section ? "/" + encodeURIComponent(section) : ""}`;
const docSlug = (t) => t.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
const docPlain = (t) => t.replace(/!?\[([^\]]*)\]\([^)]*\)/g, "$1").replace(/[`*]/g, "");        // Markdown -> plain text
function headId(text, used) {               // a heading's id, unique in its document (md() and the search index must agree)
  const s = docSlug(text) || "section", n = used[s] = (used[s] || 0) + 1;
  return n > 1 ? `${s}-${n}` : s;
}

// ---------- Markdown: a small renderer (headings, tables, lists, code, links; no libraries) ----------
function resolveDoc(href, base) {          // a relative link of a document -> a path from the project root
  const dir = base.includes("/") ? base.slice(0, base.lastIndexOf("/") + 1) : "";
  return (dir + href).split("/").reduce((a, p) => { if (p === "..") a.pop(); else if (p && p !== ".") a.push(p); return a; }, []).join("/");
}
// ---------- maths in the docs: a small TeX subset ($inline$, $$display$$) rendered to HTML, no external library ----------
// Only for documents with a display formula (a line starting with $$), so a stray $ elsewhere is never touched.
let mdMath = false;
const TEX_SYM = { alpha: "α", beta: "β", gamma: "γ", delta: "δ", epsilon: "ε", theta: "θ", lambda: "λ", mu: "μ", pi: "π", sigma: "σ",
  tau: "τ", phi: "φ", Sigma: "Σ", sum: "Σ", le: "≤", leq: "≤", ge: "≥", geq: "≥", cdot: "·", times: "×", sim: "∼", in: "∈",
  propto: "∝", leftarrow: "←", rightarrow: "→", to: "→", infty: "∞", approx: "≈", ne: "≠", pm: "±", top: "⊤", ldots: "…",
  lfloor: "⌊", rfloor: "⌋", ln: "ln", log: "log", exp: "exp", min: "min", max: "max", cos: "cos", sin: "sin",
  quad: "\u2003", qquad: "\u2003\u2003", ",": "\u2009", ";": "\u2005", " ": " ", "!": "", "{": "{", "}": "}", "|": "‖", "%": "%" };
function tex(s) {
  let i = 0;
  const skip = () => { while (s[i] === " ") i++; };
  const raw = () => {                       // the argument as plain text (\text, \mathrm)
    skip();
    if (s[i] !== "{") return esc(s[i++] || "");
    let d = 0, j = i;
    for (; j < s.length; j++) { if (s[j] === "{") d++; else if (s[j] === "}" && --d === 0) break; }
    const t = s.slice(i + 1, j); i = j + 1; return esc(t);
  };
  const arg = () => { skip(); if (s[i] === "{") { i++; return parse(true); } if (s[i] === "\\") return cmd(); return atom(s[i++] || ""); };
  const atom = (c) => (/[a-zA-Z]/.test(c) ? `<i>${c}</i>` : esc(c));
  function cmd() {
    i++;
    let name;
    if (/[a-zA-Z]/.test(s[i])) { let j = i; while (j < s.length && /[a-zA-Z]/.test(s[j])) j++; name = s.slice(i, j); i = j; } else name = s[i++];
    switch (name) {
      case "frac": case "tfrac": case "dfrac": { const a = arg(), b = arg(); return `<span class="tx-frac"><span>${a}</span><span>${b}</span></span>`; }
      case "sqrt": return `√<span class="tx-sqrt">${arg()}</span>`;
      case "mathbf": case "boldsymbol": return `<b class="tx-bf">${arg().replace(/<\/?i>/g, "")}</b>`;
      case "mathrm": case "text": case "operatorname": return `<span class="tx-rm">${raw()}</span>`;
      case "mathcal": return `<span class="tx-cal">${raw()}</span>`;
      case "overline": case "bar": return `<span class="tx-over">${arg()}</span>`;
      case "left": case "right": case "big": case "Big": case "bigg": case "Bigg": return "";
      default: return TEX_SYM[name] !== undefined ? TEX_SYM[name] : esc("\\" + name);
    }
  }
  function parse(inGroup) {
    let out = "";
    while (i < s.length) {
      const c = s[i];
      if (c === "}") { i++; if (inGroup) return out; continue; }
      if (c === "{") { i++; out += parse(true); continue; }
      if (c === "^") { i++; out += `<sup>${arg()}</sup>`; continue; }
      if (c === "_") { i++; out += `<sub>${arg()}</sub>`; continue; }
      if (c === "\\") { out += cmd(); continue; }
      out += atom(c); i++;
    }
    return out;
  }
  return parse(false);
}
function mdInline(t, base) {
  const maths = [];
  if (mdMath) t = t.replace(/\$([^$]+?)\$/g, (_, m) => { maths.push(m); return "\u0000" + (maths.length - 1) + "\u0000"; });
  t = esc(t);
  t = t.replace(/`([^`]+)`/g, (_, c) => `<code>${c}</code>`);
  t = t.replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/(^|[\s(])\*([^*\s][^*]*)\*(?=[\s).,;:]|$)/g, "$1<i>$2</i>");
  t = t.replace(/!\[([^\]]*)\]\(([^)\s]+)\)/g, (_, alt, src) => `<img class="md-img" loading="lazy" alt="${alt}" src="/api/docfile?path=${encodeURIComponent(resolveDoc(src.replace(/&amp;/g, "&"), base))}">`);
  t = t.replace(/&lt;br\s*\/?&gt;/g, "<br>");
  t = t.replace(/\[([^\]]+)\]\(([^)\s]+)\)/g, (_, label, href) => {
    href = href.replace(/&amp;/g, "&");
    if (/^https?:/.test(href)) return `<a href="${esc(href)}" target="_blank" rel="noopener">${label}</a>`;
    const [file, section] = href.split("#"), norm = file ? resolveDoc(file, base) : base;
    const d = (docs.list || []).find((x) => x.path === norm);
    return d ? `<a href="${esc(docHref(d.id, section && docSlug(section)))}">${label}</a>` : label;
  });
  if (maths.length) t = t.replace(/\u0000(\d+)\u0000/g, (_, k) => `<span class="tx">${tex(maths[+k])}</span>`);
  return t;
}
function md(src, base, heads = []) {          // heads: filled with the document's headings, {n: level, id, text, label: without a closing "(`file.py`)"}
  const used = {};
  src = src.replace(/<img\s[^>]*?src="([^"]+)"[^>]*?alt="([^"]*)"[^>]*>/g, "![$2]($1)").replace(/<\/?p[^>]*>/g, "");   // the few HTML tags of the READMEs
  mdMath = /^\s*\$\$/m.test(src);
  const lines = src.replace(/\r/g, "").split("\n"), out = [];
  let i = 0, para = [];
  const flush = () => { if (para.length) { out.push(`<p>${mdInline(para.join(" "), base)}</p>`); para = []; } };
  const cells = (l) => l.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
  while (i < lines.length) {
    const l = lines[i];
    if (/^```/.test(l)) { flush(); const buf = []; i++; while (i < lines.length && !/^```/.test(lines[i])) buf.push(lines[i++]); i++; out.push(`<pre>${esc(buf.join("\n"))}</pre>`); continue; }
    const dm = mdMath && /^\s*\$\$(.+)\$\$\s*$/.exec(l);
    if (dm) { flush(); out.push(`<div class="tx tx-display">${tex(dm[1])}</div>`); i++; continue; }
    const h = /^(#{1,4})\s+(.*)$/.exec(l);
    if (h) { flush(); const n = h[1].length, id = headId(h[2], used); heads.push({ n, id, text: docPlain(h[2]), label: docPlain(h[2].replace(/\s*\([^()]*`[^()]*\)\s*$/, "")) }); out.push(`<h${n} id="${id}">${mdInline(h[2], base)}</h${n}>`); i++; continue; }
    if (/^\s*---+\s*$/.test(l)) { flush(); out.push("<hr>"); i++; continue; }
    if (/^\s*\|/.test(l) && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
      flush(); const head = cells(l); i += 2; const rows = [];
      while (i < lines.length && /^\s*\|/.test(lines[i])) rows.push(cells(lines[i++]));
      out.push(`<div class="tbl-wrap"><table class="md">${head.some((c) => c) ? `<thead><tr>${head.map((c) => `<th>${mdInline(c, base)}</th>`).join("")}</tr></thead>` : ""}<tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${mdInline(c, base)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
      continue;
    }
    if (/^\s*>/.test(l)) { flush(); const buf = []; while (i < lines.length && /^\s*>/.test(lines[i])) buf.push(lines[i++].replace(/^\s*>\s?/, "")); out.push(`<blockquote>${mdInline(buf.join(" "), base)}</blockquote>`); continue; }
    const li = /^(\s*)([-*]|\d+\.)\s+(.*)$/.exec(l);
    if (li) {
      flush(); const ordered = /\d/.test(li[2]), items = [];
      while (i < lines.length) {
        const m = /^(\s*)([-*]|\d+\.)\s+(.*)$/.exec(lines[i]);
        if (m) { items.push({ depth: Math.min(3, Math.floor(m[1].length / 2)), text: m[3] }); i++; }
        else if (/^\s{2,}\S/.test(lines[i]) && items.length) { items[items.length - 1].text += " " + lines[i].trim(); i++; }
        else break;
      }
      out.push(`<${ordered ? "ol" : "ul"} class="md">${items.map((it) => `<li style="margin-left:${it.depth * 18}px">${mdInline(it.text.replace(/^\[ \]/, "☐").replace(/^\[x\]/i, "☑"), base)}</li>`).join("")}</${ordered ? "ol" : "ul"}>`);
      continue;
    }
    if (!l.trim()) { flush(); i++; continue; }
    para.push(l.trim()); i++;
  }
  flush();
  return out.join("\n");
}

// ---------- search: names, headings and text of every document, in the browser ----------
function docIndex(id) {                     // a document as blocks {head, hid, text}: one per heading, paragraph, list item or table row
  if (docs.index[id]) return docs.index[id];
  const out = [], used = {};
  let head = "", hid = "", code = false, buf = [];
  const flush = () => { if (buf.length) out.push({ head, hid, text: docPlain(buf.join(" ")).replace(/^\s*([-*]|\d+\.)\s+/, "").replace(/\s*\|\s*/g, " · ").replace(/^ · | · $/g, "") }); buf = []; };
  for (const l of (docs.text[id] || "").replace(/\r/g, "").split("\n")) {
    if (/^```/.test(l)) { flush(); code = !code; continue; }
    const h = !code && /^(#{1,4})\s+(.*)$/.exec(l);
    if (h) { flush(); hid = headId(h[2], used); head = docPlain(h[2]); out.push({ head, hid, text: head, title: true, top: h[1].length === 1 }); continue; }
    if (!l.trim() || /^\s*\|?[\s:|-]+$/.test(l)) { flush(); continue; }
    if (code || /^\s*(\||[-*]\s|\d+\.\s)/.test(l)) flush();
    buf.push(l.trim());
  }
  flush();
  return (docs.index[id] = out);
}
// every word must start a word of the block ("grade" does not find "upgrade"); w_wall, jit8 and numbers work as they are
const docWords = (q) => q.toLowerCase().split(/\s+/).filter(Boolean).map((w) => new RegExp("(^|[^a-z0-9])(" + w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "i"));
function docSnippet(text, words) {
  const m = words[0].exec(text), at = m ? m.index : 0, from = Math.max(0, at - 70), to = Math.min(text.length, at + 150);
  let s = (from ? "…" : "") + text.slice(from, to).trim() + (to < text.length ? "…" : "");
  const marks = [];
  for (const w of words) { const g = new RegExp(w.source, "gi"); for (let k; (k = g.exec(s));) marks.push([k.index + k[1].length, k.index + k[0].length]); }
  marks.sort((a, b) => a[0] - b[0]);
  let out = "", p = 0;
  for (const [a, b] of marks) { if (a < p) continue; out += esc(s.slice(p, a)) + `<mark>${esc(s.slice(a, b))}</mark>`; p = b; }
  return out + esc(s.slice(p));
}
function docResults() {
  if (docs.list.some((d) => docs.text[d.id] === undefined)) { loadAllDocs(); return '<div class="empty">Reading the documents…</div>'; }
  const words = docWords(docs.q), all = (t) => words.every((w) => w.test(t));
  const found = docs.list.map((d) => {
    const hits = docIndex(d.id).filter((b) => !b.top && all(b.text)).sort((a, b) => !!b.title - !!a.title);
    const named = all(d.name + " " + d.title);
    return { d, hits, score: (d.group === "Archive" ? -1000 : 0) + (named ? 200 : all(d.about) ? 50 : 0) + 20 * Math.min(5, hits.filter((h) => h.title).length) + Math.min(19, hits.length), any: named || all(d.about) || hits.length };
  }).filter((r) => r.any).sort((a, b) => b.score - a.score);
  if (!found.length) return `<div class="empty">No document contains “${esc(docs.q.trim())}”. Try fewer or shorter words.</div>`;
  const total = found.reduce((n, r) => n + r.hits.length, 0);
  return `<p class="muted small doc-count">${total} place${total === 1 ? "" : "s"} in ${found.length} document${found.length === 1 ? "" : "s"}</p>` + found.map(({ d, hits }) => {
    const key = "dochits:" + d.id, show = state.open[key] ? hits : hits.slice(0, 3);
    return `<section class="doc-res"><a class="doc-hit name" href="${docHref(d.id)}"><b>${esc(d.name)}</b><span class="muted small">${esc(d.group)}</span></a>` +
      show.map((h) => `<a class="doc-hit" href="${docHref(d.id, h.hid)}">${h.title ? `<b>${docSnippet(h.text, words)}</b>` : `${h.head ? `<span class="muted small">${esc(h.head)}</span>` : ""}<span>${docSnippet(h.text, words)}</span>`}</a>`).join("") +
      (hits.length > 3 ? `<button class="linkbtn" data-open="${esc(key)}">${state.open[key] ? "Show fewer" : `Show ${hits.length - 3} more`}</button>` : "") + "</section>";
  }).join("");
}
const docSearching = () => docs.q.trim().length > 1;
const docSearch = () => `<input class="doc-q" type="search" data-filter="docq" value="${esc(docs.q)}" placeholder="Search all documents  /" aria-label="Search all documents" autocomplete="off" spellcheck="false">`;
onSeg.docq = (v) => { const before = docSearching(); docs.q = v; rerender(); if (docSearching() !== before) window.scrollTo(0, 0); };

// ---------- the page ----------
const docGroups = () => { const g = new Map(); for (const d of docs.list) { if (!g.has(d.group)) g.set(d.group, []); g.get(d.group).push(d); } return [...g]; };
const docFold = (key, label, n, open) => `<button class="doc-fold" data-open="${esc(key)}" aria-expanded="${!!open}"><i>${open ? "▾" : "▸"}</i>${esc(label)}${n ? `<small>${n}</small>` : ""}</button>`;
function docsHome() {
  const rows = (ds) => ds.map((d) => `<a class="doc-r" href="${docHref(d.id)}"><b>${esc(d.name)}</b><span>${esc(d.about)}</span></a>`).join("");
  const body = docSearching() ? docResults() : docGroups().map(([g, ds]) => (g === "Archive"
    ? `<section class="card s12">${docFold("docarchive", "Archive: old logs, plans and snapshots", ds.length, state.open.docarchive)}${state.open.docarchive ? rows(ds) : ""}</section>`
    : `<section class="card s6"><h2>${esc(g)}</h2>${rows(ds)}</section>`)).join("");
  return `<div class="doc-home"><div class="head"><h1>Docs</h1></div>${docSearch()}${docSearching() ? `<div class="card doc-list">${body}</div>` : `<div class="grid doc-cards">${body}</div>`}</div>`;
}
const DOC_ENTRY = /^(Note|Review)\s+\d{4}-(\d\d)-(\d\d)(?:\s+(\d\d:\d\d|\([^)]*\)))?\s*:\s*(.*)$/;      // a dated entry of the notebook's logs
function docOutline(id) {
  const heads = docs.heads[id].filter((h) => h.n === 2 || h.n === 3), entries = heads.filter((h) => DOC_ENTRY.test(h.text));
  if (heads.length < 2) return "";
  const log = entries.length > heads.length / 2, few = heads.length <= 24;
  let items;
  if (log) {
    items = entries.slice().reverse().map((h) => {
      const [, kind, m, d, t, text] = DOC_ENTRY.exec(h.text);
      return `<a class="doc-o entry" data-h="${h.id}" href="${docHref(id, h.id)}" title="${esc(h.text)}"><small>${+d} ${MONTHS[+m - 1]}${t ? " " + esc(t.replace(/[()]/g, "")) : ""} · ${kind}</small><span>${esc(text.replace(/\s*\(user.*$/, ""))}</span></a>`;
    }).join("");
  } else {
    let parent = "";
    items = heads.map((h) => { if (h.n === 2) parent = h.id; return `<a class="doc-o${h.n === 3 ? " sub" : ""}${h.n === 2 || few || !parent ? " show" : ""}" data-h="${h.id}" data-p="${parent}" href="${docHref(id, h.id)}">${esc(h.label)}</a>`; }).join("");
  }
  return `<nav class="doc-out${state.open.docout ? " show" : ""}" aria-label="On this page"><button class="doc-out-h" data-open="docout" aria-expanded="${!!state.open.docout}">${log ? `${entries.length} entries, newest first` : "On this page"}</button><div class="doc-out-l">${items}</div></nav>`;
}
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function viewDocs(id) {
  if (docs.list === null) { loadDocs(""); return '<div class="empty">Loading…</div>'; }
  const d = docs.list.find((x) => x.id === id);
  if (docs.last !== id) {                   // another document: its group open, the others folded
    docs.last = id; state.open.docside = false;
    for (const [g] of docGroups()) state.open["docg:" + g] = !!d && g === d.group;
  }
  if (!id) return docsHome();
  let body, out = "";
  if (docSearching()) body = `<div class="card doc-list">${docResults()}</div>`;
  else if (!d) body = '<div class="empty">This document is not in the list. Pick one on the left, or search.</div>';
  else if (docs.text[id] === undefined) { loadDocs(id); body = '<div class="empty">Loading…</div>'; }
  else if (docs.text[id] === null) body = '<div class="empty">Could not load this document. Reload the page to try again.</div>';
  else {
    if (!docs.html[id]) { docs.heads[id] = []; docs.html[id] = md(docs.text[id], d.path, docs.heads[id]); }
    out = docOutline(id);
    body = `<article class="card doc-body"><div class="doc-meta"><div><a href="#/docs">Docs</a> › ${esc(d.group)} › <b>${esc(d.name)}</b></div><div class="muted small">${esc(d.about)}</div><div class="muted small mono">${esc(d.path)} · updated ${esc(ago(d.updated))}</div></div>${docs.html[id]}</article>`;
  }
  const side = docGroups().map(([g, ds]) => { const k = "docg:" + g, open = state.open[k];
    return docFold(k, g, ds.length, open) + (open ? ds.map((x) => `<a class="doc-l${x.id === id ? " on" : ""}"${x.id === id ? ' aria-current="page"' : ""} href="${docHref(x.id)}" title="${esc(x.about)}">${esc(x.name)}</a>`).join("") : ""); }).join("");
  return `<div class="docs-wrap${out ? "" : " no-out"}"><nav class="doc-side" aria-label="Documents">${docSearch()}<button class="doc-all" data-open="docside" aria-expanded="${!!state.open.docside}">All documents ${state.open.docside ? "▾" : "▸"}</button><div class="doc-tree${state.open.docside ? " show" : ""}"><a class="doc-l" href="#/docs">Overview</a>${side}</div></nav>${out}<div class="doc-main">${body}</div></div>`;
}
const docTitle = (id) => (docs.list || []).find((d) => d.id === id)?.name || "Docs";

// ---------- after a render: go to the section in the address, then mark in the outline the section being read ----------
function docSection(section) {              // the heading of a section name; links written for GitHub may differ in their dashes
  const bare = (x) => x.replace(/-/g, "");
  return !section ? null : [...document.querySelectorAll(".doc-body [id]")].find((h) => h.id === section || bare(h.id) === bare(section));
}
function mountDocs(view, r) {
  if (docs.spy) { window.removeEventListener("scroll", docs.spy); docs.spy = null; }
  if (r.view !== "docs") { docs.at = null; docs.last = null; docs.q = ""; return; }
  const body = $(".doc-body", view);
  if (!body) return;
  if (docs.at !== location.hash) { docs.at = location.hash; docSection(r.section)?.scrollIntoView(); }
  const list = $(".doc-out-l", view);
  if (!list) return;
  const links = new Map([...list.children].map((a) => [a.dataset.h, a])), heads = [...body.querySelectorAll("h2, h3")].filter((h) => links.has(h.id));
  let on = null;
  docs.spy = () => {
    const root = document.documentElement, end = root.scrollTop > 0 && root.scrollTop + innerHeight >= root.scrollHeight - 2, target = end && docSection(route().section);
    const h = target && links.has(target.id) ? target : end ? heads[heads.length - 1] : heads.filter((x) => x.getBoundingClientRect().top < 100).pop();
    if (h === on) return;
    on = h;
    for (const [k, a] of links) { a.classList.toggle("on", k === h?.id); if (a.classList.contains("sub")) a.classList.toggle("near", !!h && a.dataset.p === (links.get(h.id).dataset.p)); }
    const a = h && links.get(h.id);
    if (a) { const t = a.offsetTop - list.offsetTop; if (t < list.scrollTop || t + a.offsetHeight > list.scrollTop + list.clientHeight) list.scrollTop = t - list.clientHeight / 3; }
  };
  window.addEventListener("scroll", docs.spy, { passive: true });
  docs.spy();
}
document.addEventListener("click", (e) => {
  const a = e.target.closest('a[href^="#/docs"]');
  if (!a || e.metaKey || e.ctrlKey || e.shiftKey) return;
  docs.q = ""; state.open.docout = false;                  // following a link ends the search
  if (a.getAttribute("href") === location.hash) { docs.at = null; rerender(); }      // the address does not change: go there again
});
document.addEventListener("keydown", (e) => {
  if (e.target.dataset?.filter !== "docq") return;
  if (e.key === "Escape" && docs.q) { e.preventDefault(); onSeg.docq(""); }
  if (e.key === "Enter") $(".doc-hit")?.click();
});
