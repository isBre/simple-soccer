"""Drawing the video's frames with Pillow (docs/video.md): the pitch as the web game draws it (web/game/render.js: stripes, lines,
boxes, nets, posts), players as kit discs with their number, the ball, a scorebug, captions and title cards.

Static parts (the pitch, the discs) are drawn once at 4x and scaled down, so their edges are smooth; a frame is the pitch image
plus pasted discs, which keeps a 20-minute video at a few minutes of rendering."""
import functools
import json
import math
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
W, H = 1920, 1080
SS = 4                                         # supersampling of the static parts

BG = (11, 14, 19)                              # the page background (web/game/render.js)
PANEL = (18, 22, 29)
INK = (236, 240, 244)
MUTED = (150, 160, 172)
ACCENT = (255, 213, 74)                        # the clock box / highlight yellow
YOU = (255, 77, 77)                            # the user's player (the game's "you" ring)


# ------------------------------------------------------------ colours and fonts

def rgb(h):
    h = str(h).lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def darker(c, k):
    return tuple(max(0, int(v * (1 - k))) for v in c)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


_FONT_FILES = [("/System/Library/Fonts/Avenir Next.ttc", {"regular": "Regular", "bold": "Bold", "demi": "Demi Bold"}),
               ("/System/Library/Fonts/HelveticaNeue.ttc", {"regular": "Regular", "bold": "Bold", "demi": "Medium"})]


@functools.lru_cache(maxsize=None)
def _font_file(style):
    for path, names in _FONT_FILES:
        if not os.path.exists(path):
            continue
        for i in range(32):
            try:
                f = ImageFont.truetype(path, 20, index=i)
            except OSError:
                break
            if f.getname()[1] == names[style]:
                return path, i
    import matplotlib
    d = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
    return os.path.join(d, "DejaVuSans-Bold.ttf" if style != "regular" else "DejaVuSans.ttf"), 0


@functools.lru_cache(maxsize=None)
def font(size, style="regular"):
    path, i = _font_file(style)
    return ImageFont.truetype(path, int(size), index=i)


def text(d, xy, s, size, fill=INK, style="regular", anchor="la", stroke=0, stroke_fill=(0, 0, 0)):
    d.text(xy, s, font=font(size, style), fill=fill, anchor=anchor, stroke_width=stroke, stroke_fill=stroke_fill)


def wrap(s, size, width, style="regular"):
    """Lines of `s` that fit `width` px."""
    f, out = font(size, style), []
    for para in str(s).split("\n"):
        line = ""
        for w in para.split():
            t = (line + " " + w).strip()
            if f.getlength(t) <= width or not line:
                line = t
            else:
                out.append(line)
                line = w
        out.append(line)
    return out


# ------------------------------------------------------------ teams

@functools.lru_cache(maxsize=None)
def team_kit(team_id):
    """(primary, secondary, pattern, name) of a team of data/teams."""
    p = os.path.join(REPO, "data", "teams", team_id + ".json")
    try:
        with open(p) as f:
            t = json.load(f)
        c = t.get("colors", {})
        return rgb(c.get("primary", "888888")), rgb(c.get("secondary", "222222")), t.get("kit", "solid"), t.get("name", team_id)
    except OSError:
        return rgb("888888"), rgb("222222"), "solid", team_id


def kit_of_setup(side):
    """A kit from a recording's setup ({"colors": {...}, "kit": ...}), the teams made for one match included."""
    c = side.get("colors", {})
    return rgb(c.get("primary", "888888")), rgb(c.get("secondary", "222222")), side.get("kit", "solid"), side.get("name", "")


def _contrast(a, b):
    return sum((a[i] - b[i]) ** 2 for i in range(3)) ** 0.5


def away_kit(home, away):
    """The away side wears its shirt, or its other colour / white / black when it looks too much like the home side
    (soccer.game.data.resolve_kits, simplified)."""
    choices = [away, (away[1], away[0], away[2], away[3]), ((240, 240, 240), away[0], "solid", away[3]),
               ((30, 30, 30), away[0], "solid", away[3])]
    for k in choices:
        if _contrast(home[0], k[0]) > 120:
            return k
    return max(choices, key=lambda k: _contrast(home[0], k[0]))


# ------------------------------------------------------------ the pitch

PITCH = {"half_w": 640, "half_h": 300, "goal_half": 115, "net_depth": 55, "out_x": 700, "out_y": 355, "center_r": 120,
         "post_r": 10, "box_depth": 165, "box_half": 190, "stripes": 12,
         "colors": {"pitch": "58874a", "outer": "3f6034", "line": "e2f2d9"}}
try:
    with open(os.path.join(REPO, "data", "pitches", "arena.json")) as _f:
        PITCH.update(json.load(_f))
except OSError:
    pass


class View:
    """Where the pitch sits in a frame: a box (x, y, w, h) of the frame; world (px of the match) -> frame px."""

    def __init__(self, box, margin=16):
        x, y, w, h = box
        ox, oy = PITCH["out_x"] + 8, PITCH["out_y"] + 8
        self.s = min((w - 2 * margin) / (2 * ox), (h - 2 * margin) / (2 * oy))
        self.cx, self.cy = x + w / 2, y + h / 2
        self.box = box

    def __call__(self, wx, wy):
        return self.cx + wx * self.s, self.cy + wy * self.s

    def rect(self):
        ox, oy = PITCH["out_x"] + 8, PITCH["out_y"] + 8
        a, b = self(-ox, -oy)
        c, d = self(ox, oy)
        return int(a), int(b), int(math.ceil(c)), int(math.ceil(d))


def pitch_image(view, goal_colours=((255, 255, 255), (255, 255, 255))):
    """The pitch of `view` as an RGB image the size of its rect (drawn at SS x, scaled down)."""
    x0, y0, x1, y1 = view.rect()
    w, h = x1 - x0, y1 - y0
    s = view.s * SS
    im = Image.new("RGB", (w * SS, h * SS), BG)
    d = ImageDraw.Draw(im)
    cx, cy = (view.cx - x0) * SS, (view.cy - y0) * SS

    def P(wx, wy):
        return cx + wx * s, cy + wy * s

    col = {k: rgb(v) for k, v in PITCH["colors"].items()}
    hw, hh, gh, nd = PITCH["half_w"], PITCH["half_h"], PITCH["goal_half"], PITCH["net_depth"]
    ox, oy = PITCH["out_x"], PITCH["out_y"]
    d.rectangle([*P(-ox - 8, -oy - 8), *P(ox + 8, oy + 8)], fill=darker(col["outer"], 0.25))
    d.rectangle([*P(-ox, -oy), *P(ox, oy)], fill=col["outer"])
    d.rectangle([*P(-hw, -hh), *P(hw, hh)], fill=col["pitch"])
    n = int(PITCH.get("stripes", 12))
    for i in range(n):
        if i % 2:
            a = -hw + 2 * hw * i / n
            d.rectangle([*P(a, -hh), *P(a + 2 * hw / n, hh)], fill=darker(col["pitch"], 0.07))
    lw = max(1, int(3 * s))
    line = col["line"]
    # goals: the floor, the net grid, the frame
    for side, gc in zip((-1, 1), goal_colours):
        gx0, gx1 = sorted((side * hw, side * (hw + nd)))
        d.rectangle([*P(gx0, -gh), *P(gx1, gh)], fill=darker(col["pitch"], 0.2))
        step = 10
        for k in range(1, int(nd / step) + 1):
            xx = side * (hw + k * step)
            d.line([*P(xx, -gh), *P(xx, gh)], fill=mix(darker(col["pitch"], 0.2), (255, 255, 255), 0.4), width=max(1, int(1 * s)))
        for k in range(-int(gh / step), int(gh / step) + 1):
            d.line([*P(side * hw, k * step), *P(side * (hw + nd), k * step)],
                   fill=mix(darker(col["pitch"], 0.2), (255, 255, 255), 0.4), width=max(1, int(1 * s)))
        frame = [P(side * hw, -gh), P(side * (hw + nd), -gh), P(side * (hw + nd), gh), P(side * hw, gh)]
        d.line(frame, fill=(0, 0, 0), width=max(1, int(6.5 * s)), joint="curve")
        d.line(frame, fill=gc, width=max(1, int(3 * s)), joint="curve")
    d.rectangle([*P(-hw, -hh), *P(hw, hh)], outline=line, width=lw)
    d.line([*P(0, -hh), *P(0, hh)], fill=line, width=lw)
    r = PITCH.get("center_r", 120)
    d.ellipse([*P(-r, -r), *P(r, r)], outline=line, width=lw)
    d.ellipse([*P(-4, -4), *P(4, 4)], fill=line)
    bd, bh = PITCH.get("box_depth", 165), PITCH.get("box_half", 190)
    for side in (-1, 1):
        xa, xb = sorted((side * hw, side * (hw - bd)))
        d.rectangle([*P(xa, -bh), *P(xb, bh)], outline=line, width=lw)
        px = side * (hw - 0.7 * bd)
        d.ellipse([*P(px - 3.5, -3.5), *P(px + 3.5, 3.5)], fill=line)
        for sy in (-1, 1):
            cxx, cyy = side * hw, sy * hh
            a0 = {(-1, -1): 0, (1, -1): 90, (1, 1): 180, (-1, 1): 270}[(side, sy)]
            d.arc([*P(cxx - 18, cyy - 18), *P(cxx + 18, cyy + 18)], a0, a0 + 90, fill=line, width=max(1, int(2.5 * s)))
    for side, gc in zip((-1, 1), goal_colours):
        d.line([*P(side * hw, -gh), *P(side * hw, gh)], fill=(0, 0, 0), width=max(1, int(7.5 * s)))
        d.line([*P(side * hw, -gh), *P(side * hw, gh)], fill=gc, width=max(1, int(4 * s)))
        pr = PITCH.get("post_r", 10)
        for sy in (-1, 1):
            d.ellipse([*P(side * hw - pr, sy * gh - pr), *P(side * hw + pr, sy * gh + pr)], fill=(27, 31, 38), outline=(0, 0, 0),
                      width=max(1, int(2 * s)))
            d.ellipse([*P(side * hw - pr * 0.55, sy * gh - pr * 0.55), *P(side * hw + pr * 0.55, sy * gh + pr * 0.55)], outline=gc,
                      width=max(1, int(2 * s)))
    return im.resize((w, h), Image.LANCZOS)


# ------------------------------------------------------------ sprites (antialiased once, pasted per frame)

@functools.lru_cache(maxsize=512)
def disc(radius_px, primary, secondary, pattern, number, ring=None, kick=False):
    """A player: its kit disc with the number, optionally a coloured ring around it (the user's player). RGBA, centred."""
    r = radius_px * SS
    pad = int(r * 0.9) + 4 * SS
    size = int(2 * (r + pad))
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    c = size / 2
    sh = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - r + 0.18 * r, c - r + 0.25 * r, c + r + 0.18 * r, c + r + 0.25 * r], fill=(0, 0, 0, 90))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(r * 0.15)))
    if ring:
        d = ImageDraw.Draw(im)
        rr = r + 0.55 * r
        d.ellipse([c - rr, c - rr, c + rr, c + rr], outline=ring + (255,), width=int(0.22 * r))
    body = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bd = ImageDraw.Draw(body)
    bd.ellipse([c - r, c - r, c + r, c + r], fill=primary + (255,))
    pat = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pat)
    sec = secondary + (255,)
    if pattern == "stripes":
        pd.rectangle([c - 0.55 * r, c - r, c - 0.2 * r, c + r], fill=sec)
        pd.rectangle([c + 0.2 * r, c - r, c + 0.55 * r, c + r], fill=sec)
    elif pattern == "halves":
        pd.rectangle([c, c - r, c + r, c + r], fill=sec)
    elif pattern == "hoops":
        pd.rectangle([c - r, c - 0.55 * r, c + r, c - 0.2 * r], fill=sec)
        pd.rectangle([c - r, c + 0.2 * r, c + r, c + 0.55 * r], fill=sec)
    elif pattern == "band":
        pd.rectangle([c - 0.3 * r, c - r, c + 0.3 * r, c + r], fill=sec)
    elif pattern == "chevron":
        pts = [(-1.2, -0.05), (0, 0.55), (1.2, -0.05), (1.2, -0.45), (0, 0.15), (-1.2, -0.45)]
        pd.polygon([(c + x * r, c + y * r) for x, y in pts], fill=sec)
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).ellipse([c - r, c - r, c + r, c + r], fill=255)
    body.alpha_composite(Image.composite(pat, Image.new("RGBA", (size, size), (0, 0, 0, 0)), mask))
    im.alpha_composite(body)
    d = ImageDraw.Draw(im)
    edge = (255, 255, 255) if kick else (0, 0, 0)
    d.ellipse([c - r + SS, c - r + SS, c + r - SS, c + r - SS], outline=edge, width=max(1, int(r * 0.17)))
    if number is not None:
        fs = r * 0.95
        d.text((c, c + 0.04 * r), str(number), font=font(fs, "bold"), fill=(255, 255, 255), anchor="mm",
               stroke_width=max(1, int(fs * 0.14)), stroke_fill=(0, 0, 0))
    out = im.resize((size // SS, size // SS), Image.LANCZOS)
    return out


@functools.lru_cache(maxsize=8)
def ball(radius_px):
    r = radius_px * SS
    size = int(2 * r + 8 * SS)
    c = size / 2
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    sh = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - r + 0.25 * r, c - r + 0.3 * r, c + r + 0.25 * r, c + r + 0.3 * r], fill=(0, 0, 0, 110))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(r * 0.2)))
    d = ImageDraw.Draw(im)
    d.ellipse([c - r, c - r, c + r, c + r], fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), width=max(1, int(0.15 * r)))
    for k in range(5):
        a = k * 2 * math.pi / 5 + 0.3
        px, py = c + math.cos(a) * r * 0.62, c + math.sin(a) * r * 0.62
        pr = r * 0.22
        d.ellipse([px - pr, py - pr, px + pr, py + pr], fill=(35, 39, 46, 255))
    d.ellipse([c - r * 0.25, c - r * 0.25, c + r * 0.25, c + r * 0.25], fill=(35, 39, 46, 255))
    return im.resize((size // SS, size // SS), Image.LANCZOS)


def paste_center(frame, sprite, x, y):
    frame.alpha_composite(sprite, (int(round(x - sprite.width / 2)), int(round(y - sprite.height / 2))))


# ------------------------------------------------------------ overlays

def rounded(d, box, r, fill, outline=None, width=1):
    d.rounded_rectangle(box, r, fill=fill, outline=outline, width=width)


def scorebug(d, x, y, names, kits, score, clock=None, scale=1.0):
    """The scorebug: [kit] HOME  2 - 1  AWAY [kit] (clock)."""
    fs = 30 * scale
    pad = 14 * scale
    hn, an = names
    f = font(fs, "demi")
    sc = "%d - %d" % (score[0], score[1])
    w_h, w_a, w_s = f.getlength(hn), f.getlength(an), font(fs, "bold").getlength(sc)
    sw = 16 * scale
    w = pad + sw + pad + w_h + pad * 1.5 + w_s + pad * 1.5 + w_a + pad + sw + pad
    cw = font(fs * 0.9, "bold").getlength("00:00") + 2 * pad if clock is not None else 0
    h = fs + 2 * pad
    x0 = x - (w + cw) / 2
    rounded(d, [x0, y, x0 + w + cw, y + h], 10 * scale, PANEL + (235,))
    cx = x0 + pad
    d.rectangle([cx, y + pad, cx + sw, y + h - pad], fill=kits[0][0])
    cx += sw + pad
    text(d, (cx, y + h / 2), hn, fs, INK, "demi", "lm")
    cx += w_h + pad * 1.5
    text(d, (cx + w_s / 2, y + h / 2), sc, fs, INK, "bold", "mm")
    cx += w_s + pad * 1.5
    text(d, (cx, y + h / 2), an, fs, INK, "demi", "lm")
    cx += w_a + pad
    d.rectangle([cx, y + pad, cx + sw, y + h - pad], fill=kits[1][0])
    if clock is not None:
        bx = x0 + w
        rounded(d, [bx, y, bx + cw, y + h], 10 * scale, ACCENT)
        text(d, (bx + cw / 2, y + h / 2), clock, fs * 0.9, (20, 20, 20), "bold", "mm")
    return h


def caption(d, box, title, sub=None, tag=None, align="l"):
    """A caption panel: a small tag line (chapter), a title and a line under it."""
    x0, y0, x1, y1 = box
    rounded(d, box, 14, PANEL + (225,))
    y = y0 + 18
    if tag:
        text(d, (x0 + 26, y), tag.upper(), 22, ACCENT, "demi")
        y += 34
    text(d, (x0 + 26, y), title, 40, INK, "bold")
    y += 52
    if sub:
        for ln in wrap(sub, 28, x1 - x0 - 52)[:2]:
            text(d, (x0 + 26, y), ln, 28, MUTED)
            y += 36


def caption_height(title, sub=None, tag=None, width=900):
    h = 18 + (34 if tag else 0) + 52 + (36 * min(2, len(wrap(sub, 28, width - 52))) if sub else 0) + 14
    return h


def badge(d, x, y, s, fill=ACCENT, ink=(20, 20, 20), size=26):
    f = font(size, "bold")
    w = f.getlength(s) + 28
    rounded(d, [x, y, x + w, y + size + 18], (size + 18) / 2, fill)
    text(d, (x + w / 2, y + (size + 18) / 2), s, size, ink, "bold", "mm")
    return w


def backdrop():
    """A dark frame with a faint pitch: the background of title cards and charts."""
    im = Image.new("RGB", (W, H), BG)
    v = View((0, 0, W, H), margin=40)
    p = pitch_image(v)
    x0, y0, _, _ = v.rect()
    dim = Image.blend(Image.new("RGB", p.size, BG), p, 0.12)
    im.paste(dim, (x0, y0))
    return im
