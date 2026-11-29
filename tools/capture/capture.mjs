// Re-captures the README's screenshots (PNG) and goal clips (GIF) from the browser game into docs/screenshots/.
//
//   cd tools/capture && npm install && npx playwright install chromium     # once
//   node capture.mjs [--only name,name] [--port 8097]                      # about 5 minutes
//
// It starts its own web app (python3 web/app.py --no-helpers on 127.0.0.1:<port>, on the code of this checkout even in a worktree;
// SOCCER_LOCAL picks the ratings database, as for the app) and drives headless Chromium at 1280x720. A clip: the setup is played at x8 until its first goal after 10 s (seeds
// 1, 2, ... until one has such a goal), then again with the same seed (the match is deterministic) at x8 until 4 s before that
// goal, and recorded at x1: the canvas downscaled to 640 px, 20 frames a second, one 96-colour palette per frame (gifenc).
import { spawn } from "node:child_process";
import { existsSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";
import gifenc from "gifenc";
const { GIFEncoder, applyPalette, quantize } = gifenc;                 // a CommonJS module

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..", "..");
const OUT = join(ROOT, "docs", "screenshots");
const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d; };
const PORT = Number(arg("--port", 8097));
const ONLY = arg("--only", "") ? arg("--only").split(",") : null;
const URL = `http://127.0.0.1:${PORT}/`;
const PLAYING = 0;                                                   // soccer/core/public.py: PLAYING, GOAL, ENDED = 0, 1, 2
const W = 1280, H = 720, GW = 640, GH = 360, FPS = 20, BEFORE = 4 * 60, SECONDS = 7;

// the goal clips of the README
const CLIPS = [
  { name: "classic_3v3", setup: { home: "owls", away: "ember", pitch: "classic", size: 3 } },
  { name: "futsal_2v2", setup: { home: "harbor", away: "dune", pitch: "futsal", size: 2 } },
  { name: "big_4v4", setup: { home: "arrows", away: "bulls", pitch: "big", size: 4 } },
  { name: "pillars_5v5", setup: { home: "rose", away: "tide", pitch: "big_pillars", size: 5 } },
  { name: "rl_derby", setup: { home: "rl_team_2", away: "rl_team_4", pitch: "arena", size: 5 } },
  { name: "rl4_vs_cobalt", setup: { home: "rl_team_4", away: "cobalt", pitch: "arena", size: 5 } },
  { name: "rl3_vs_aurora", setup: { home: "rl_team_3", away: "aurora", pitch: "arena", size: 5 } },
];
const want = (name) => !ONLY || ONLY.includes(name);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function python() {
  if (process.env.PYTHON) return process.env.PYTHON;
  for (const p of [join(ROOT, ".venv", "bin", "python"), join(ROOT, "..", "..", "..", ".venv", "bin", "python")]) if (existsSync(p)) return p;
  return "python3";
}

async function startServer() {
  try { await fetch(URL); throw new Error(`port ${PORT} is taken (another server); pick a free one with --port`); }
  catch (e) { if (e.message.startsWith("port")) throw e; }
  const srv = spawn(python(), ["web/app.py", "--port", String(PORT), "--host", "127.0.0.1", "--no-helpers"],
    { cwd: ROOT, env: { ...process.env, PYTHONPATH: ROOT, SOCCER_LAB_HERE: "1" }, stdio: ["ignore", "inherit", "inherit"] });
  for (let i = 0; i < 100; i++) {
    try { if ((await fetch(URL + "api/game/catalog")).ok) return srv; } catch (e) { /* not up yet */ }
    await sleep(200);
  }
  srv.kill();
  throw new Error("the web app did not start on port " + PORT);
}

// ---------- in the page ----------
async function open(page, hash, settle = 1500) {
  await page.evaluate((h) => { location.hash = h; }, hash);
  await page.waitForLoadState("networkidle");
  await sleep(settle);
}

// starts a match with the game's own play() (web/game/match.js): AI vs AI, nobody at the controls
async function startMatch(page, setup) {
  await open(page, "#/game", 300);
  await page.evaluate(async (s) => {
    const m = await import("/game/match.js");
    m.play({ setup: { duration: 180, control: "none", record: false, ...s }, done: () => {}, quit: () => {} });
  }, setup);
  await page.waitForFunction(async () => { const { G } = await import("/game/core.js"); return !!(G.match && G.match.frames.length); });
}

const matchState = (page) => page.evaluate(async () => {
  const { G } = await import("/game/core.js");
  const M = G.match, f = M && M.frames[M.frames.length - 1];
  return f ? { t: f.t, sc: f.sc, st: f.st, intro: f.in, ended: !!M.result } : { t: 0, sc: [0, 0], st: 0, intro: 0, ended: !!(M && M.result) };
});

const setSpeed = (page, speed) => page.evaluate(async (s) => {
  const { G } = await import("/game/core.js");
  G.match.speed = s; G.match.ws.send(JSON.stringify({ speed: s }));
}, speed);

// the tick of the first goal at or after 10 s, or null (the match ends without one)
async function firstGoal(page, setup) {
  await startMatch(page, setup);
  await setSpeed(page, 8);
  let last = await matchState(page);
  for (;;) {
    await sleep(30);
    const s = await matchState(page);
    if (s.ended) return null;
    if (s.sc[0] + s.sc[1] > last.sc[0] + last.sc[1]) {
      if (last.t >= 600) return last.t;
    }
    last = s;
  }
}

async function recordClip(page, clip) {
  let seed = 0, goal = null;
  while (goal === null && seed < 20) goal = await firstGoal(page, { ...clip.setup, seed: ++seed });
  if (goal === null) throw new Error(clip.name + ": no goal in 20 seeds");
  console.log(`${clip.name}: seed ${seed}, goal at tick ${goal}`);
  await startMatch(page, { ...clip.setup, seed });
  await setSpeed(page, 8);
  while ((await matchState(page)).t < goal - BEFORE - 16) await sleep(5);
  await setSpeed(page, 1);
  const n = await page.evaluate(async ({ gw, gh, fps, seconds }) => {
    const cv = document.querySelector(".g-match canvas"), small = document.createElement("canvas");
    small.width = gw; small.height = gh;
    const ctx = small.getContext("2d", { willReadFrequently: true });
    ctx.imageSmoothingQuality = "high";
    window.__frames = [];
    await new Promise((done) => {
      const id = setInterval(() => {
        ctx.drawImage(cv, 0, 0, gw, gh);
        window.__frames.push(ctx.getImageData(0, 0, gw, gh).data);
        if (window.__frames.length >= fps * seconds) { clearInterval(id); done(); }
      }, 1000 / fps);
    });
    return window.__frames.length;
  }, { gw: GW, gh: GH, fps: FPS, seconds: SECONDS });
  const gif = GIFEncoder();
  for (let i = 0; i < n; i++) {
    const b64 = await page.evaluate((k) => {
      const d = window.__frames[k]; let s = "";
      for (let j = 0; j < d.length; j += 0x8000) s += String.fromCharCode.apply(null, d.subarray(j, j + 0x8000));
      return btoa(s);
    }, i);
    const rgba = new Uint8Array(Buffer.from(b64, "base64"));
    const palette = quantize(rgba, 96);
    gif.writeFrame(applyPalette(rgba, palette), GW, GH, { palette, delay: 1000 / FPS });
  }
  gif.finish();
  writeFileSync(join(OUT, clip.name + ".gif"), gif.bytes());
  await page.evaluate(() => { window.__frames = null; });
  console.log(`  -> docs/screenshots/${clip.name}.gif (${n} frames, ${(gif.bytes().length / 1e6).toFixed(1)} MB)`);
}

async function shot(page, name) {
  await page.screenshot({ path: join(OUT, name + ".png") });
  console.log(`  -> docs/screenshots/${name}.png`);
}

async function screenshots(page) {
  const pages = [["menu", "#/game"], ["quick_match", "#/game/quick"], ["teams", "#/game/teams/aurora"], ["players", "#/game/players"],
    ["rankings", "#/game/rankings/5"], ["tournament_setup", "#/game/tournament/new"], ["builder", "#/game/build"]];
  for (const [name, hash] of pages) if (want(name)) { await open(page, hash, 2500); await shot(page, name); }
  if (want("match_kickoff") || want("match_play")) {
    await startMatch(page, { home: "rl_team", away: "aurora", pitch: "arena", size: 5, seed: 3 });
    await sleep(900);                                              // the camera half way into the kickoff zoom
    if (want("match_kickoff")) await shot(page, "match_kickoff");
    for (let s = await matchState(page); s.t < 60 * 8 || s.st !== PLAYING; s = await matchState(page)) await sleep(20);
    if (want("match_play")) await shot(page, "match_play");      // open play, before the first goal of this seed
  }
  if (want("report")) {
    await startMatch(page, { home: "owls", away: "ember", pitch: "classic", size: 3, seed: 2, duration: 90 });
    await setSpeed(page, 8);
    while (!(await matchState(page)).ended) await sleep(200);
    await page.evaluate(async () => {
      const { G, go } = await import("/game/core.js"), { showReport } = await import("/game/report.js");
      const res = G.match.result; go("#/game"); await new Promise((r) => setTimeout(r, 500)); showReport(res, "#/game/quick");
    });
    await sleep(2000);
    await shot(page, "report");
  }
}

const srv = await startServer();
const browser = await chromium.launch();
try {
  const page = await (await browser.newContext({ viewport: { width: W, height: H }, deviceScaleFactor: 1 })).newPage();
  page.on("pageerror", (e) => console.error("page error:", e.message));
  await page.goto(URL + "#/game");
  await page.waitForLoadState("networkidle");
  await screenshots(page);
  for (const clip of CLIPS) if (want(clip.name)) await recordClip(page, clip);
} finally {
  await browser.close();
  srv.kill();
}
