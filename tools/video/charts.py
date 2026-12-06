"""Charts of the learning video (docs/video.md), drawn once with matplotlib and revealed frame by frame with Pillow:

  EloCurve   the estimated Elo of runs over their training updates. "concat": the curriculum stages one after the other on one
             axis (each stage estimated at its own team size: the sawtooth of starting lower every time the game gets bigger);
             otherwise every run from update 0, on top of each other (e.g. the 5v5 attempts that broke)
  ranking    horizontal bars of ratings (drawn with Pillow in scenes.py)

A chart is two layers the size of its panel: the axes (static) and the lines (transparent), so revealing a line up to an update
is cropping the lines layer at that update's x pixel."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt      # noqa: E402
import numpy as np                   # noqa: E402
from PIL import Image, ImageDraw     # noqa: E402

import draw                          # noqa: E402
from sources import estimates        # noqa: E402

SERIES = ["#7c9cff", "#ffb547", "#5fd39a", "#ff6b8a", "#b48cff", "#4fd1e8", "#e8e36a", "#ff8f5a"]


def _hex(c):
    return "#%02x%02x%02x" % c


def _render(fig):
    fig.canvas.draw()
    return Image.fromarray(np.asarray(fig.canvas.buffer_rgba()).copy(), "RGBA")


class EloCurve:
    def __init__(self, runs, size_px, labels=None, concat=True, title=None, band=True):
        self.w, self.h = size_px
        self.series = []
        x0 = 0
        for i, run in enumerate(runs):
            rows = estimates(run)
            if not rows:
                continue
            u = np.array([r[0] for r in rows], float)
            e = np.array([r[1] for r in rows], float)
            lo = np.array([r[2] if r[2] is not None else r[1] for r in rows], float)
            hi = np.array([r[3] if r[3] is not None else r[1] for r in rows], float)
            off = x0 if concat else 0.0
            lab = labels[i] if labels and i < len(labels) else run
            self.series.append({"run": run, "label": lab, "x": u + off, "y": e, "lo": lo, "hi": hi, "x0": off,
                                "color": SERIES[i % len(SERIES)], "size": rows[0][4]})
            if concat:
                x0 = off + u[-1] + 25
        self.concat = concat
        self.last_start = 0.0
        self.xmax = max([s["x"][-1] for s in self.series] or [1.0])
        if concat and self.series:
            self.last_start = self.series[-1]["x0"] / self.xmax      # where the newest stage begins (0..1)
        self._draw(title, band)

    def _draw(self, title, band):
        dpi = 100
        plt.rcParams.update({"font.size": 15, "axes.edgecolor": "#3a4250", "axes.labelcolor": _hex(draw.MUTED),
                             "xtick.color": _hex(draw.MUTED), "ytick.color": _hex(draw.MUTED)})
        fig = plt.figure(figsize=(self.w / dpi, self.h / dpi), dpi=dpi)
        ax = fig.add_axes([0.15, 0.12, 0.81, 0.74 if title else 0.82])
        fig.patch.set_facecolor(_hex(draw.PANEL))
        ax.set_facecolor(_hex(draw.PANEL))
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        ax.grid(True, color="#2a313c", lw=1)
        ax.set_xlim(0, self.xmax * 1.02)
        ys = np.concatenate([s["y"] for s in self.series]) if self.series else np.array([1000, 2000])
        ax.set_ylim(min(ys.min() - 120, 900), ys.max() + 150)
        ax.set_xlabel("training updates" + (" (stage after stage)" if self.concat else ""))
        ax.set_ylabel("estimated Elo")
        if title:
            fig.text(0.04, 0.95, title, color=_hex(draw.INK), fontsize=22, fontweight="bold", va="top")
        statics, lines = [], []
        for s in self.series:
            if self.concat:
                statics.append(ax.axvline(s["x0"], color="#3a4250", lw=1.2, ls="--"))
                statics.append(ax.text(s["x0"] + 8, ax.get_ylim()[1] - 30, s["label"], color=s["color"], fontsize=15,
                                       fontweight="bold", va="top"))
            if band:
                lines.append(ax.fill_between(s["x"], s["lo"], s["hi"], color=s["color"], alpha=0.16, lw=0))
            lines.append(ax.plot(s["x"], s["y"], color=s["color"], lw=3.2)[0])
            lines.append(ax.scatter(s["x"], s["y"], color=s["color"], s=22, zorder=3))
        if not self.concat:
            statics.append(ax.legend(handles=[l for l in lines if hasattr(l, "get_xdata")],
                                     labels=[s["label"] for s in self.series], loc="lower left", frameon=False,
                                     labelcolor=_hex(draw.INK), fontsize=14))
        for a in lines:
            a.set_visible(False)
        self.bg = _render(fig)
        for a in lines:
            a.set_visible(True)
        hidden = [ax.patch, fig.patch, *ax.spines.values(), *statics, *fig.texts, ax.xaxis, ax.yaxis]
        for a in hidden:
            a.set_visible(False)
        ax.grid(False)
        fig.patch.set_alpha(0)
        self.fg = _render(fig)
        self._tx = ax.transData
        self.H = self.h
        plt.close(fig)

    def px(self, x, y):
        """Data -> pixel of the layers (origin at the top left)."""
        a, b = self._tx.transform((x, y))
        return a, self.H - b

    def frame(self, progress, highlight=None):
        """The chart with every line drawn up to `progress` (0..1 of the x range), a dot at each line's head; `highlight` = (run,
        update) puts a ring on that checkpoint."""
        im = self.bg.copy()
        xr = progress * self.xmax
        cut = int(self.px(xr, 0)[0]) + 2 if progress < 1 else self.w
        if cut > 0:
            im.alpha_composite(self.fg.crop((0, 0, min(cut, self.w), self.h)), (0, 0))
        d = ImageDraw.Draw(im)
        for s in self.series:
            if xr < s["x"][0]:
                continue
            xx = min(xr, s["x"][-1])
            yy = float(np.interp(xx, s["x"], s["y"]))
            px, py = self.px(xx, yy)
            d.ellipse([px - 8, py - 8, px + 8, py + 8], fill=draw.rgb(s["color"]), outline=(255, 255, 255), width=2)
        if highlight:
            for s in self.series:
                if s["run"] == highlight[0]:
                    k = int(np.argmin(np.abs(s["x"] - s["x0"] - highlight[1])))
                    px, py = self.px(s["x"][k], s["y"][k])
                    d.ellipse([px - 15, py - 15, px + 15, py + 15], outline=draw.ACCENT, width=4)
        return im.convert("RGB")
