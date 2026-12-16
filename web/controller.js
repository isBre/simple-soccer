// The phone controller (web/controller.html; the protocol is in web/phones.py). A phone on the same Wi-Fi opens /controller?room=R
// from the QR of the quick match's kick-off screen and becomes a gamepad of that host page: it sends what the thumbs do, the host page
// turns it into match input. The host's "seat" message carries this phone's name, label, colour, side, what it controls and the
// mode (idle: no page for phones open, only the text; pick: a page of choices, the arrows and one button with the seat's "go" text; lobby: ‹ › side, ↑ ↓ player, Kick off = btn "start"; match; paused: Resume = btn "pause"). Match: a floating stick on the left half (quantised like a
// real pad's stick, web/game/pad.js inMatch), KICK on the right, the four calls, switch and pause. Plain script, no libraries.
"use strict";
(() => {
  const DEAD = 0.3, FULL = 0.9, STEPS = 32, SPEEDS = 8;      // as web/game/pad.js: dead zone and full push relative to the radius
  const $ = (id) => document.getElementById(id);
  const room = new URLSearchParams(location.search).get("room") || "";
  const idKey = "soccer-pad-id:" + room;
  const S = { ws: null, id: null, mode: "lobby", stick: null, kick: 0, sent: "", retry: 0, timer: 0, wake: null };

  // ---------- status covers ----------
  function status(title, text = "", tone = "") {
    const el = $("status");
    if (!title) { el.hidden = true; return; }
    el.hidden = false; el.className = "cover " + tone;
    $("statusTitle").textContent = title; $("statusText").textContent = text;
  }

  // ---------- connection ----------
  function storedId() { try { return sessionStorage.getItem(idKey) || ""; } catch (e) { return ""; } }
  function connect() {
    clearTimeout(S.timer);
    if (!room) { status("No room", "Open this page from the QR code on the game's kick-off screen.", "bad"); return; }
    const want = storedId();
    const url = (location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws/pad?room=" + encodeURIComponent(room) + (want ? "&id=" + encodeURIComponent(want) : "");
    let refused = "";
    const ws = new WebSocket(url);
    S.ws = ws;
    ws.onmessage = (ev) => {
      let m; try { m = JSON.parse(ev.data); } catch (e) { return; }
      if (m.k === "full" || m.k === "noroom") refused = m.k;
      handle(m);
    };
    ws.onclose = () => {
      if (S.ws !== ws) return;
      S.ws = null; S.sent = ""; releaseAll(false);
      let wait;
      if (refused === "noroom") { status("No game open", "Open a quick match or The Climb on the game's screen; this page joins as soon as it is there.", "warn"); wait = 3000; }
      else if (refused === "full") { status("Room full", "Ten phones are already in this game. Trying again…", "bad"); wait = 5000; }
      else { status("Connecting…", S.retry > 2 ? "Is the phone on the same Wi-Fi as the game?" : ""); wait = Math.min(5000, 500 * 2 ** S.retry); }
      S.retry++;
      S.timer = setTimeout(connect, wait);
    };
  }
  function send(m) { if (S.ws && S.ws.readyState === 1) S.ws.send(JSON.stringify(m)); }

  // ---------- what the host says ----------
  function handle(m) {
    if (m.k === "hi") {
      S.id = m.id; S.retry = 0; S.sent = "";
      try { sessionStorage.setItem(idKey, m.id); } catch (e) { /* private mode */ }
      status(null); keepAwake();
    } else if (m.k === "seat") seat(m);
    else if (m.k === "mode") setMode(m.m);              // older hosts; the host page sends the mode inside "seat"
    else if (m.k === "buzz") buzz(m.ms);
  }
  function seat(m) {
    if (m.color) document.documentElement.style.setProperty("--seat", m.color);
    const label = m.label || "··";
    $("label").textContent = label; $("bigLabel").textContent = label;
    const side = { home: "Home", away: "Away", watching: "Watching" }[m.side] || "";
    $("name").textContent = m.name || "";
    $("side").textContent = side; $("what").textContent = m.what && m.what !== side ? m.what : "";
    $("bigWhat").textContent = [side, m.what].filter((x, i, a) => x && a.indexOf(x) === i).join(" · ");
    $("go").textContent = m.go || "Kick off";
    if (m.mode) setMode(m.mode);
  }
  function setMode(mode) {           // idle: no page for phones on the big screen (lobby view, nothing to press); pick; lobby; match; paused
    if (!["idle", "pick", "lobby", "match", "paused"].includes(mode)) return;
    S.mode = mode;
    const inMatch = mode === "match" || mode === "paused";
    document.body.classList.toggle("in-match", inMatch);
    document.body.classList.toggle("idle", mode === "idle");
    document.body.classList.toggle("pick", mode === "pick");
    $("lobby").hidden = inMatch; $("match").hidden = !inMatch; $("paused").hidden = mode !== "paused";
    if (mode !== "match") releaseAll(true);
  }
  function buzz(ms) {                // browsers refuse vibration before the first tap on the page
    if (navigator.vibrate && navigator.userActivation?.hasBeenActive !== false) navigator.vibrate(Math.max(0, Math.min(1000, +ms || 0)));
  }

  // ---------- input ----------
  function sendInput() {
    const key = JSON.stringify([S.stick, S.kick]);
    if (key === S.sent) return;                    // only real changes
    S.sent = key;
    send({ k: "in", s: S.stick, kick: S.kick });
  }
  const stick = { id: null, ox: 0, oy: 0, r: 75 };
  const kicks = new Set();
  function releaseAll(tell) {
    stick.id = null; $("stickBase").hidden = true; kicks.clear(); $("kick").classList.remove("down");
    S.stick = null; S.kick = 0;
    if (tell) sendInput();
  }
  function quantise(dx, dy) {        // the stick: STEPS directions and SPEEDS speeds past the dead zone, like a real pad's
    const r = Math.hypot(dx, dy) / stick.r;
    if (r < DEAD) return null;
    const step = 2 * Math.PI / STEPS, a = Math.round(Math.atan2(dy, dx) / step) * step;
    const sp = Math.max(1, Math.round(Math.min(1, (r - DEAD) / (FULL - DEAD)) * SPEEDS)) / SPEEDS;
    return [Math.round(Math.cos(a) * sp * 1000) / 1000, Math.round(Math.sin(a) * sp * 1000) / 1000];
  }
  function drawStick(dx, dy) {
    const d = Math.hypot(dx, dy), k = d > stick.r ? stick.r / d : 1;
    $("stickKnob").style.transform = `translate(${dx * k}px, ${dy * k}px)`;
  }
  const zone = $("stickZone");
  zone.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    if (stick.id !== null || S.mode !== "match") return;
    stick.id = e.pointerId;
    const b = zone.getBoundingClientRect();
    stick.r = Math.max(50, Math.min(90, Math.min(b.width, b.height) * 0.22));
    stick.ox = e.clientX; stick.oy = e.clientY;
    const base = $("stickBase");
    base.style.width = base.style.height = stick.r * 2 + "px"; base.style.margin = -stick.r + "px 0 0 " + -stick.r + "px";
    base.style.left = e.clientX - b.left + "px"; base.style.top = e.clientY - b.top + "px"; base.hidden = false;
    drawStick(0, 0);
    try { zone.setPointerCapture(e.pointerId); } catch (err) { /* already gone */ }
  });
  zone.addEventListener("pointermove", (e) => {
    if (e.pointerId !== stick.id) return;
    const dx = e.clientX - stick.ox, dy = e.clientY - stick.oy;
    drawStick(dx, dy);
    const q = quantise(dx, dy);
    if (String(q) !== String(S.stick)) { S.stick = q; sendInput(); }
  });
  const stickUp = (e) => {
    if (e.pointerId !== stick.id) return;
    stick.id = null; $("stickBase").hidden = true;
    if (S.stick) { S.stick = null; sendInput(); }
  };
  zone.addEventListener("pointerup", stickUp);
  zone.addEventListener("pointercancel", stickUp);
  zone.addEventListener("lostpointercapture", stickUp);

  const kickEl = $("kick");
  kickEl.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    if (S.mode !== "match") return;
    kicks.add(e.pointerId);
    try { kickEl.setPointerCapture(e.pointerId); } catch (err) { /* already gone */ }
    kickEl.classList.add("down");
    if (!S.kick) { S.kick = 1; sendInput(); if (navigator.vibrate) navigator.vibrate(15); }
  });
  const kickUp = (e) => {
    if (!kicks.delete(e.pointerId) || kicks.size) return;
    kickEl.classList.remove("down");
    if (S.kick) { S.kick = 0; sendInput(); }
  };
  kickEl.addEventListener("pointerup", kickUp);
  kickEl.addEventListener("pointercancel", kickUp);
  kickEl.addEventListener("lostpointercapture", kickUp);

  // every button with data-b sends {"k": "btn", "b": ...} on touch (not on release: quicker, and a second finger can press another)
  for (const el of document.querySelectorAll("button[data-b]")) {
    el.addEventListener("pointerdown", (e) => {
      e.preventDefault();
      el.classList.add("down");
      send({ k: "btn", b: el.dataset.b });
      if (navigator.vibrate) navigator.vibrate(8);
    });
    const up = () => el.classList.remove("down");
    el.addEventListener("pointerup", up); el.addEventListener("pointercancel", up); el.addEventListener("pointerleave", up);
    el.addEventListener("click", (e) => e.preventDefault());
  }

  // ---------- the phone itself ----------
  function goFullscreen() {
    const d = document.documentElement;
    if (!document.fullscreenElement && d.requestFullscreen) d.requestFullscreen({ navigationUI: "hide" }).then(() => screen.orientation?.lock?.("landscape")).catch(() => {});
  }
  async function keepAwake() {
    try { if (navigator.wakeLock && !S.wake) { S.wake = await navigator.wakeLock.request("screen"); S.wake.addEventListener("release", () => { S.wake = null; }); } } catch (e) { /* not allowed */ }
  }
  document.addEventListener("pointerdown", goFullscreen, { capture: true });
  for (const t of ["contextmenu", "gesturestart", "dblclick", "selectstart"]) document.addEventListener(t, (e) => e.preventDefault());
  document.addEventListener("touchmove", (e) => e.preventDefault(), { passive: false });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) releaseAll(true);                   // a phone put away lets go of the stick and the kick
    else { keepAwake(); if (!S.ws) connect(); }
  });

  connect();
})();
