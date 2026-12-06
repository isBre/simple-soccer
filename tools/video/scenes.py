"""The scene types of the storyboard (docs/video.md). A scene knows its length in seconds and draws frame k (an RGB 1920x1080
Pillow image); make_video.py strings them together.

  title       a chapter card: tag, big title, a line under it
  text        a heading and bullets that appear one by one
  match       one match: a brain against a brain, from a kickoff or puzzle rounds (the Live page's), optional Elo chart beside it
  grid        the same puzzle played at the same time by up to 6 brains (who learned what, side by side)
  recording   your own play (local/recordings): the player you control gets a ring and "YOU"
  elo_curve   the estimated Elo of runs over training, drawing itself
  ranking     bars of player ratings (one size, one scale), growing in
  soon        a card for a part that is not trained yet"""
import math

import numpy as np
from PIL import Image, ImageDraw

import draw
import sim
import sources
from charts import EloCurve
from draw import H, W

FPS = 30
TOP = 92                                     # the band above the pitch (scorebug), and below it the caption
BOTTOM = 120


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def fade(im, k, n, fin=12, fout=12):
    """Fades a frame in from black at the start of a scene and out at its end."""
    a = min(1.0, (k + 1) / fin if fin else 1.0, (n - k) / fout if fout else 1.0)
    if a >= 1.0:
        return im
    return Image.blend(Image.new("RGB", im.size, (0, 0, 0)), im, max(0.0, a))


class Scene:
    kind = "scene"

    def __init__(self, spec, lang="en"):
        self.spec = spec
        self.lang = lang
        self.id = spec["id"]
        self.seconds = float(spec.get("seconds", 8))

    def t(self, key, default=""):
        """A text of the spec in the video's language: "title" or {"en": ..., "it": ...}."""
        v = self.spec.get(key, default)
        if isinstance(v, dict):
            return v.get(self.lang) or v.get("en") or default
        return v

    def prepare(self, seconds):
        self.seconds = seconds

    @property
    def frames(self):
        return int(round(self.seconds * FPS))

    def frame(self, k):
        raise NotImplementedError

    def on_screen(self):
        return self.t("title")


# ------------------------------------------------------------ cards

class Title(Scene):
    kind = "title"

    def prepare(self, seconds):
        super().prepare(seconds)
        self.bg = draw.backdrop()

    def frame(self, k):
        im = self.bg.copy()
        d = ImageDraw.Draw(im)
        e = ease(k / (0.8 * FPS))
        y = H / 2 - 90 + (1 - e) * 30
        tag = self.t("tag")
        if tag:
            draw.text(d, (W / 2, y - 70), tag.upper(), 34, draw.ACCENT, "demi", "mm")
        for i, ln in enumerate(draw.wrap(self.t("title"), 96, 1600, "bold")):
            draw.text(d, (W / 2, y + i * 110), ln, 96, draw.INK, "bold", "mm")
            last = y + i * 110
        sub = self.t("sub")
        if sub:
            for i, ln in enumerate(draw.wrap(sub, 40, 1400)):
                draw.text(d, (W / 2, last + 100 + i * 54), ln, 40, draw.MUTED, "regular", "mm")
        return fade(im, k, self.frames)


class Text(Scene):
    kind = "text"

    def prepare(self, seconds):
        super().prepare(seconds)
        self.bg = draw.backdrop()
        self.items = self.spec.get("bullets", [])

    def frame(self, k):
        im = self.bg.copy()
        d = ImageDraw.Draw(im)
        x = 200
        tag = self.t("tag")
        if tag:
            draw.text(d, (x, 150), tag.upper(), 30, draw.ACCENT, "demi")
        draw.text(d, (x, 200), self.t("title"), 72, draw.INK, "bold")
        n = max(1, len(self.items))
        span = max(1.0, (self.seconds - 2.0) / n)
        y = 340
        for i, it in enumerate(self.items):
            at = 0.6 + i * span
            e = ease((k / FPS - at) / 0.5)
            if e <= 0:
                break
            s = it.get(self.lang, it.get("en", "")) if isinstance(it, dict) else str(it)
            lines = draw.wrap(s, 44, W - 2 * x - 60)
            col = draw.mix(draw.BG, draw.INK, e)
            d.ellipse([x, y + 16, x + 16, y + 32], fill=draw.mix(draw.BG, draw.ACCENT, e))
            for j, ln in enumerate(lines):
                draw.text(d, (x + 44 + (1 - e) * 20, y + j * 56), ln, 44, col)
            y += 56 * len(lines) + 30
        return fade(im, k, self.frames)


class Soon(Scene):
    kind = "soon"

    def prepare(self, seconds):
        super().prepare(seconds)
        self.bg = draw.backdrop()

    def frame(self, k):
        im = self.bg.copy()
        d = ImageDraw.Draw(im)
        draw.text(d, (W / 2, H / 2 - 120), "COMING SOON" if self.lang != "it" else "IN ARRIVO", 34, draw.ACCENT, "demi", "mm")
        draw.text(d, (W / 2, H / 2 - 30), self.t("title"), 72, draw.INK, "bold", "mm")
        why = self.spec.get("_missing")
        msg = ("Still training: this part is rendered once the run has finished" if self.lang != "it"
               else "Ancora in allenamento: questa parte arriva quando la run è finita")
        draw.text(d, (W / 2, H / 2 + 60), msg, 34, draw.MUTED, "regular", "mm")
        if why:
            draw.text(d, (W / 2, H / 2 + 120), ", ".join(why), 26, (110, 118, 130), "regular", "mm")
        return fade(im, k, self.frames)


# ------------------------------------------------------------ footage

class Footage:
    """Traces played one after the other (puzzle rounds, or one long clip), drawn into a View. Knows the kits, who is who and,
    for a recording, which player the user controls."""

    def __init__(self, traces, view, kits, names, speed=1.0, ctrl=None, show_clock=True, you="YOU"):
        self.traces = traces
        self.view = view
        self.kits = kits                                      # [(primary, secondary, pattern, name)] home, away
        self.names = names
        self.speed = speed
        self.show_clock = show_clock
        self.offsets = []                                     # where each trace starts in footage ticks
        t0 = 0
        for tr in traces:
            self.offsets.append(t0)
            t0 += int(tr.tick[-1]) - int(tr.tick[0]) + 1
        self.length = t0
        gc = [self._goal_colour(kits[0][0]), self._goal_colour(kits[1][0])]
        self.pitch = draw.pitch_image(view, gc)
        self.rect = view.rect()
        self.r = 15.0 * view.s
        self.kicks = []
        for tr in traces:
            kk = {}
            for tk, pi, kicked in tr.touches:
                if kicked:
                    kk.setdefault(int(pi), []).append(int(tk))
            self.kicks.append({p: np.array(v) for p, v in kk.items()})
        self.you = you
        self.ctrl = ctrl                                      # per trace: (ticks array, ctrl uid array) or None

    @staticmethod
    def _goal_colour(c):
        g = draw.rgb(draw.PITCH["colors"]["pitch"])
        return c if sum((c[i] - g[i]) ** 2 for i in range(3)) ** 0.5 > 90 else (255, 255, 255)

    def seconds(self):
        return self.length / sim.TICKS / self.speed

    def at(self, sec):
        """(trace index, match tick) at `sec` seconds of footage (held on the last frame past the end)."""
        ft = min(int(sec * sim.TICKS * self.speed), self.length - 1)
        i = max(0, int(np.searchsorted(self.offsets, ft, side="right")) - 1)
        tr = self.traces[i]
        return i, int(tr.tick[0]) + ft - self.offsets[i]

    def draw(self, im, sec, scorebug=True, scale=1.0):
        i, tick = self.at(sec)
        tr = self.traces[i]
        row = tr.row_of(tick)
        x0, y0, _, _ = self.rect
        im.paste(self.pitch, (x0, y0))
        oy = draw.PITCH["out_y"] * 1.5
        meta = tr.meta["players"]
        ctrl_uid = None
        if self.ctrl and self.ctrl[i] is not None:
            ticks, uids = self.ctrl[i]
            ctrl_uid = int(uids[max(0, int(np.searchsorted(ticks, tick, side="right")) - 1)])
        me_xy = None
        for p in range(tr.n_players):
            x, y = tr.bodies[row, p, 0], tr.bodies[row, p, 1]
            if abs(y) > oy:
                continue                                       # a removed player (the empty half of a 1v0 stage)
            team = meta[p]["team"]
            k = self.kits[team]
            ks = self.kicks[i].get(p)
            kick = ks is not None and bool(np.any((ks <= tick) & (ks > tick - 8)))
            me = ctrl_uid is not None and meta[p]["uid"] == ctrl_uid
            spr = draw.disc(round(self.r, 1), k[0], k[1], k[2], meta[p]["slot"] + 1, draw.YOU if me else None, kick)
            px, py = self.view(x, y)
            draw.paste_center(im, spr, px, py)
            if me:
                me_xy = (px, py)
        bx, by = tr.bodies[row, -1, 0], tr.bodies[row, -1, 1]
        draw.paste_center(im, draw.ball(round(10.0 * self.view.s, 1)), *self.view(bx, by))
        d = ImageDraw.Draw(im)
        if me_xy:
            fs = max(14, 22 * scale)
            draw.text(d, (me_xy[0], me_xy[1] - self.r * 1.75 - fs * 0.6), self.you, fs, draw.YOU, "bold", "mm",
                      stroke=3, stroke_fill=(0, 0, 0))
        score = [int(tr.score[row, 0]), int(tr.score[row, 1])]
        if tr.meta.get("source") == "recording":
            goal_on = any(0 <= tick - g["tick"] < 90 for g in tr.meta.get("goals", []))
            scorer = next((g["team"] for g in tr.meta.get("goals", []) if 0 <= tick - g["tick"] < 90), None)
        else:
            goal_on = tr.state[row] == 1
            scorer = next((g["team"] for g in reversed(tr.meta.get("goals", [])) if g["tick"] <= tick), None)
        if scorebug:
            vx0, vy0, vw, vh = self.view.box
            clock = None
            if self.show_clock:
                s = int(tick / sim.TICKS)
                clock = "%02d:%02d" % (s // 60, s % 60)
            draw.scorebug(d, vx0 + vw / 2, vy0 - 74 * scale if vy0 > 74 * scale else vy0 + 6, self.names,
                          self.kits, score, clock, scale)
        if goal_on and scorer is not None:
            cx, cy = self.view(0, 0)
            fs = int(120 * self.view.s)
            col = self.kits[scorer][0]
            draw.text(d, (cx, cy), "GOAL!", fs, col if sum(col) > 200 else (255, 255, 255), "bold", "mm",
                      stroke=max(2, fs // 14), stroke_fill=(0, 0, 0))
        return im


def _kits(home_team, away_team):
    h = draw.team_kit(home_team)
    return [h, draw.away_kit(h, draw.team_kit(away_team))]


def _brain_label(brain):
    """A short default name for a brain."""
    if brain == "none":
        return "—"
    if brain.startswith("team:"):
        return sources.team_name(brain[5:])
    if brain.startswith("random:"):
        return "Random net"
    pl = sources.player_of(brain)
    if pl:
        return pl[1]
    name = brain.split(":", 1)[1]
    m = sources._CKPT.match(name)
    if m:                                        # an intermediate checkpoint: the name of the player its run became
        pl = sources.player_of("best:" + m.group(1))
        return pl[1] if pl else m.group(1)
    return name


def _team_of(brain, explicit):
    if explicit:
        return explicit
    if brain.startswith("team:"):
        return brain[5:]
    return sim.EMPTY_TEAM if brain == "none" else sim.NET_KIT


class Match(Scene):
    kind = "match"

    def brains(self):
        return [self.spec["home"], self.spec.get("away", "none")]

    def prepare(self, seconds):
        super().prepare(seconds)
        s = self.spec
        home, away = self.brains()
        size = int(s.get("size", 5))
        speed = float(s.get("speed", 1.0))
        need = seconds * speed + 0.5
        kw = dict(home_team=s.get("home_team"), away_team=s.get("away_team"), temperature=float(s.get("temperature", 1.0)))
        seed = int(s.get("seed", 1))
        if s.get("start", "kickoff") == "puzzle":
            traces = sim.rounds(home, away, size, seed, need, float(s.get("round_s", 14.0)), **kw)
        else:
            if s.get("want_goal"):
                seed = sim.find_seed(home, away, size, seed, "kickoff", need, team=0, **kw)
            traces = [sim.play(home, away, size, seed, "kickoff", need, **kw)]
        chart = s.get("chart")
        box = (0, TOP, W, H - TOP - BOTTOM) if not chart else (0, TOP, 1240, H - TOP - BOTTOM)
        self.view = draw.View(box)
        teams = traces[0].meta.get("kit_teams") or [_team_of(home, kw["home_team"]), _team_of(away, kw["away_team"])]
        kits = _kits(*teams)
        names = [s.get("home_name") or _brain_label(home), s.get("away_name") or ("—" if away == "none" else _brain_label(away))]
        self.footage = Footage(traces, self.view, kits, names, speed, show_clock=s.get("start", "kickoff") != "puzzle")
        self.info = sources.describe(home, size)
        self.badge = s.get("badge", sources.elo_badge(self.info))
        self.chart = None
        if chart:
            self.chart = EloCurve(chart["runs"], (640, 760), chart.get("labels"), chart.get("concat", True), chart.get("title"))
            self.highlight = chart.get("highlight")

    def frame(self, k):
        im = Image.new("RGBA", (W, H), draw.BG + (255,))
        self.footage.draw(im, k / FPS)
        d = ImageDraw.Draw(im)
        _caption(d, self.t("tag"), self.t("title") or self.footage.names[0], self.t("sub"), self.badge)
        if self.chart:
            a = self.chart.last_start                       # the stages before this one are already drawn
            prog = a + (1 - a) * ease((k / FPS - 0.5) / max(1.0, self.seconds * 0.6))
            p = self.chart.frame(prog if self.spec["chart"].get("draw", True) else 1.0, self.highlight)
            im.paste(p, (1260, TOP + 30))
        return fade(im.convert("RGB"), k, self.frames)

    def on_screen(self):
        return "%s vs %s" % tuple(self.footage.names) if hasattr(self, "footage") else self.t("title")


def _caption(d, tag, title, sub, badge):
    y0 = H - BOTTOM + 8
    x = 40
    if tag:
        draw.text(d, (x, y0 + 4), tag.upper(), 22, draw.ACCENT, "demi")
    draw.text(d, (x, y0 + 32), title, 40, draw.INK, "bold")
    tw = draw.font(40, "bold").getlength(title)
    if badge:
        draw.badge(d, x + tw + 24, y0 + 32, badge, size=24)
    if sub:
        draw.text(d, (x, y0 + 82), sub, 26, draw.MUTED)


class Grid(Scene):
    kind = "grid"

    def prepare(self, seconds):
        super().prepare(seconds)
        s = self.spec
        cells = s["cells"]
        n = len(cells)
        cols = 3 if n > 4 else 2 if n > 1 else 1
        rows = math.ceil(n / cols)
        top = 150
        cw, ch = W / cols, (H - top - 20) / rows
        self.cells = []
        size = int(s.get("size", 5))
        seed = int(s.get("seed", 1))
        need = seconds + 0.5
        for i, c in enumerate(cells):
            cx, cy = (i % cols) * cw, top + (i // cols) * ch
            view = draw.View((cx, cy + 56, cw, ch - 60), margin=10)
            home, away = c["home"], c.get("away", s.get("away", "none"))
            kw = dict(home_team=c.get("home_team"), away_team=c.get("away_team", s.get("away_team")))
            traces = sim.rounds(home, away, size, seed, need, float(s.get("round_s", 14.0)), **kw)
            teams = traces[0].meta.get("kit_teams")
            f = Footage(traces, view, _kits(*teams), [_brain_label(home), _brain_label(away)], show_clock=False)
            lab = c.get("label") or _brain_label(home)
            if isinstance(lab, dict):
                lab = lab.get(self.lang) or lab.get("en")
            self.cells.append((f, (cx, cy), lab, sources.elo_badge(sources.describe(home, size))))

    def frame(self, k):
        im = Image.new("RGBA", (W, H), draw.BG + (255,))
        d = ImageDraw.Draw(im)
        tag = self.t("tag")
        if tag:
            draw.text(d, (40, 30), tag.upper(), 24, draw.ACCENT, "demi")
        draw.text(d, (40, 64), self.t("title"), 52, draw.INK, "bold")
        for f, (cx, cy), lab, badge in self.cells:
            f.draw(im, k / FPS, scorebug=False)
            tr_i, tick = f.at(k / FPS)
            tr = f.traces[tr_i]
            row = tr.row_of(tick)
            sc = "%d - %d" % (int(tr.score[row, 0]), int(tr.score[row, 1]))
            draw.text(d, (cx + 24, cy + 10), lab, 30, draw.INK, "bold")
            if badge:
                draw.text(d, (cx + 24, cy + 46), badge, 20, draw.MUTED)
        return fade(im.convert("RGB"), k, self.frames)


class Recording(Scene):
    kind = "recording"

    def prepare(self, seconds):
        super().prepare(seconds)
        s = self.spec
        rec = sim.pick_recording(s.get("pick", {"won": True}))
        if rec is None:
            raise LookupError("no recording matches %s" % s.get("pick"))
        self.rec = rec
        tr = sim.recording_trace(rec)
        h = rec["human_team"]
        goals = [g["tick"] for g in tr.meta.get("goals", []) if g["team"] == h]
        start_tick = int(tr.tick[0])
        if s.get("goal") and goals:
            g = goals[min(len(goals), int(s["goal"])) - 1]
            start_tick = max(int(tr.tick[0]), g - int(float(s.get("lead", 7.0)) * sim.TICKS))
        elif s.get("at") is not None:
            start_tick = int(tr.tick[0]) + int(float(s["at"]) * sim.TICKS)
        cut = tr.row_of(start_tick)
        from soccer.metrics.trace import Trace
        sub = Trace(tr.bodies[cut:], tr.tick[cut:], tr.state[cut:], tr.kickoff[cut:], tr.score[cut:], tr.touches, tr.meta)
        setup = tr.meta.get("setup") or {}
        kh = draw.kit_of_setup(setup.get("home", {})) if setup.get("home") else draw.team_kit(rec["teams"][0])
        ka = draw.kit_of_setup(setup.get("away", {})) if setup.get("away") else draw.team_kit(rec["teams"][1])
        kits = [kh, draw.away_kit(kh, ka)]
        names = list(rec["names"])
        names[h] = (names[h] + " (you)") if self.lang != "it" else (names[h] + " (io)")
        ctrl = (np.asarray(tr.tick[cut:]), np.asarray(tr.meta["ctrl"][cut:]))
        self.view = draw.View((0, TOP, W, H - TOP - BOTTOM))
        self.footage = Footage([sub], self.view, kits, names, float(s.get("speed", 1.0)), ctrl=[ctrl],
                               you="TU" if self.lang == "it" else "YOU")
        self.footage.traces[0].meta["goals"] = tr.meta.get("goals", [])
        self.final = rec["scores"]

    def frame(self, k):
        im = Image.new("RGBA", (W, H), draw.BG + (255,))
        self.footage.draw(im, k / FPS)
        d = ImageDraw.Draw(im)
        h = self.rec["human_team"]
        badge = ("Final %d - %d" % tuple(self.final)) if self.spec.get("show_final", True) else ""
        _caption(d, self.t("tag"), self.t("title") or "You", self.t("sub") or None, badge)
        return fade(im.convert("RGB"), k, self.frames)

    def on_screen(self):
        return "your match: %s %d - %d %s" % (self.rec["names"][0], self.final[0], self.final[1], self.rec["names"][1])


class EloChart(Scene):
    kind = "elo_curve"

    def prepare(self, seconds):
        super().prepare(seconds)
        s = self.spec
        self.chart = EloCurve(s["runs"], (W - 160, H - 230), s.get("labels"), s.get("concat", True), None)

    def frame(self, k):
        im = Image.new("RGB", (W, H), draw.BG)
        d = ImageDraw.Draw(im)
        tag = self.t("tag")
        if tag:
            draw.text(d, (80, 40), tag.upper(), 26, draw.ACCENT, "demi")
        draw.text(d, (80, 76), self.t("title"), 56, draw.INK, "bold")
        draw.text(d, (80, 150), self.t("sub"), 28, draw.MUTED)
        p = self.chart.frame(ease((k / FPS - 0.5) / max(1.0, self.seconds * 0.7)))
        im.paste(p, (80, 200))
        return fade(im, k, self.frames)


class Ranking(Scene):
    kind = "ranking"

    def prepare(self, seconds):
        super().prepare(seconds)
        s = self.spec
        size = int(s.get("size", 5))
        rows = []
        for e in s["entries"]:
            b = e["brain"]
            info = sources.describe(b, size)
            if info.get("elo") is None:
                continue
            lab = e.get("label") or _brain_label(b)
            if isinstance(lab, dict):
                lab = lab.get(self.lang) or lab.get("en")
            rows.append((lab, float(info["elo"]), draw.rgb(e.get("color", "7c9cff")), e.get("note", "")))
        rows.sort(key=lambda r: -r[1])
        self.rows = rows
        self.lo = min([r[1] for r in rows] + [1500]) - 150
        self.hi = max([r[1] for r in rows] + [1600]) + 40

    def frame(self, k):
        im = Image.new("RGB", (W, H), draw.BG)
        d = ImageDraw.Draw(im)
        tag = self.t("tag")
        if tag:
            draw.text(d, (80, 40), tag.upper(), 26, draw.ACCENT, "demi")
        draw.text(d, (80, 76), self.t("title"), 56, draw.INK, "bold")
        draw.text(d, (80, 150), self.t("sub"), 28, draw.MUTED)
        x0, x1 = 560, W - 200
        n = max(1, len(self.rows))
        rh = min(80, (H - 260) / n)
        y = 220
        sx = lambda e: x0 + (e - self.lo) / (self.hi - self.lo) * (x1 - x0)
        ref = sx(1500)
        d.line([ref, y - 10, ref, y + n * rh], fill=(90, 98, 110), width=2)
        draw.text(d, (ref, y + n * rh + 8), "1500 = average rule-based player" if self.lang != "it" else "1500 = giocatore a regole medio",
                  22, draw.MUTED, "regular", "ma")
        for i, (lab, elo, col, note) in enumerate(self.rows):
            e = ease((k / FPS - 0.4 - i * 0.25) / 1.0)
            yy = y + i * rh
            draw.text(d, (x0 - 24, yy + rh * 0.42), lab, min(34, rh * 0.45), draw.mix(draw.BG, draw.INK, e), "demi", "rm")
            w = (sx(elo) - x0) * e
            if w > 2:
                d.rounded_rectangle([x0, yy + rh * 0.12, x0 + w, yy + rh * 0.72], 8, fill=col)
            if e > 0.6:
                draw.text(d, (x0 + w + 16, yy + rh * 0.42), "%d" % round(elo * e + self.lo * (1 - e) if e < 1 else elo),
                          min(30, rh * 0.42), draw.INK, "bold", "lm")
        return fade(im, k, self.frames)


KINDS = {c.kind: c for c in (Title, Text, Soon, Match, Grid, Recording, EloChart, Ranking)}


def brains_of(spec):
    """Every brain a scene needs (to tell whether it can be rendered yet)."""
    out = []
    if spec.get("type") == "match":
        out += [spec["home"], spec.get("away", "none")]
    if spec.get("type") == "grid":
        for c in spec["cells"]:
            out += [c["home"], c.get("away", spec.get("away", "none"))]
    if spec.get("type") == "ranking":
        out += [e["brain"] for e in spec["entries"] if e.get("required")]
    return out


def make(spec, lang):
    missing = [b for b in brains_of(spec) if not sim.exists(b)]
    if missing:
        spec = dict(spec, _missing=missing)
        return Soon(spec, lang), missing
    return KINDS[spec.get("type", "title")](spec, lang), []
