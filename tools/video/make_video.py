"""Makes the "how the AI learned to play" video from a storyboard, in Python only (docs/video.md).

  python3 tools/video/make_video.py                         # the whole video, English: local/video/learning_en.mp4
  python3 tools/video/make_video.py --lang it               # Italian captions and voice
  python3 tools/video/make_video.py --only rl_1v0_random    # one scene (ids: --list); several: --only a,b or a chapter id
  python3 tools/video/make_video.py --preview               # 960x540 at 15 fps: a quick draft
  python3 tools/video/make_video.py --list                  # the scenes, their length and what is missing
  python3 tools/video/make_video.py --sheet rl_curriculum   # a contact sheet (PNG) of a scene's frames instead of a video

Voice: put one audio file per scene in local/video/voice/<lang>/<scene id>.{m4a,mp3,wav}; a scene then lasts as long as its voice
(and at least its "seconds"), and the voice is mixed in. Without voice files the video is silent with captions.
Next to the video: narration_<lang>.md (what to say per scene, with the time it has) and <name>.srt (subtitles).

Needs the video extra: pip install -e '.[video]' (Pillow, matplotlib, imageio-ffmpeg: ffmpeg comes with it)."""
import argparse
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import imageio_ffmpeg                # noqa: E402
from PIL import Image                # noqa: E402

import draw                          # noqa: E402
import scenes                        # noqa: E402
import sim                           # noqa: E402

STORY = os.path.join(HERE, "storyboard.json")
VOICE_EXT = (".m4a", ".mp3", ".wav", ".aac", ".ogg", ".flac")
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()


def load_story(path):
    """The storyboard's scenes in order, each with its chapter's defaults and the chapter id."""
    with open(path) as f:
        story = json.load(f)
    out = []
    for ch in story["chapters"]:
        for sc in ch["scenes"]:
            spec = {**ch.get("defaults", {}), **sc, "chapter": ch["id"]}
            if sc.get("type") == "match" or ch.get("defaults", {}).get("type") == "match":
                spec.setdefault("type", "match")
            out.append(spec)
    return story, out


def voice_file(lang, sid):
    for ext in VOICE_EXT:
        p = os.path.join(sim.OUT, "voice", lang, sid + ext)
        if os.path.exists(p):
            return p
    return None


def audio_seconds(path):
    r = subprocess.run([FFMPEG, "-hide_banner", "-i", path], capture_output=True, text=True)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


LEAD = 0.4                           # seconds of picture before the voice starts, and after it ends


def plan(specs, lang):
    """[(scene, seconds, voice file, missing brains)] for the specs."""
    out = []
    for spec in specs:
        sc, missing = scenes.make(spec, lang)
        v = voice_file(lang, spec["id"])
        sec = float(spec.get("seconds", 8))
        if v:
            sec = max(sec, audio_seconds(v) + 2 * LEAD)
        out.append((sc, sec, v, missing))
    return out


def fmt(t, srt=False):
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return ("%02d:%02d:%06.3f" % (h, m, s)).replace(".", ",") if srt else ("%d:%02d" % (h * 60 + m, int(s)))


def say(spec, lang):
    v = spec.get("say", {})
    return (v.get(lang) or "") if isinstance(v, dict) else str(v)


def write_narration(items, lang, path, title):
    lines = ["# %s — narration (%s)" % (title, lang), "",
             "One audio file per scene: local/video/voice/%s/<id>.m4a (or .mp3 / .wav). A scene lasts as long as its voice, and at"
             " least the time below. Re-run make_video.py after recording." % lang, ""]
    t = 0.0
    chapter = None
    for sc, sec, v, missing in items:
        if sc.spec["chapter"] != chapter:
            chapter = sc.spec["chapter"]
            lines += ["## %s" % chapter, ""]
        lines.append("### `%s`  %s  (%.0f s%s)" % (sc.id, fmt(t), sec, ", voice recorded" if v else ""))
        what = sc.spec.get("title")
        what = what.get(lang) if isinstance(what, dict) else what
        lines.append("On screen: %s: %s%s" % (sc.spec.get("type", "title"), what or "",
                                               " (NOT TRAINED YET: %s)" % ", ".join(missing) if missing else ""))
        lines.append("")
        lines.append("> " + (say(sc.spec, lang) or "(no text yet)"))
        lines.append("")
        t += sec
    lines.append("Total: %s" % fmt(t))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


def write_srt(items, lang, path):
    """Subtitles: each scene's narration split into chunks of about two lines, spread over the scene."""
    out, n, t = [], 1, 0.0
    for sc, sec, v, missing in items:
        txt = say(sc.spec, lang)
        if txt:
            words = txt.split()
            chunks, cur = [], []
            for w in words:
                cur.append(w)
                if len(" ".join(cur)) > 80 or w.endswith((".", "?", "!")) and len(" ".join(cur)) > 40:
                    chunks.append(" ".join(cur))
                    cur = []
            if cur:
                chunks.append(" ".join(cur))
            span = sec - 2 * LEAD
            total = sum(len(c) for c in chunks) or 1
            a = t + LEAD
            for c in chunks:
                b = a + span * len(c) / total
                out += [str(n), "%s --> %s" % (fmt(a, True), fmt(b, True)), c, ""]
                n += 1
                a = b
        t += sec
    with open(path, "w") as f:
        f.write("\n".join(out))


def build_audio(items, lang, path):
    """One audio track: every scene's voice (LEAD s in) padded with silence to the scene's length."""
    tmp = os.path.join(sim.OUT, "tmp_audio")
    os.makedirs(tmp, exist_ok=True)
    parts = []
    for i, (sc, sec, v, _) in enumerate(items):
        p = os.path.join(tmp, "%04d.wav" % i)
        if v:
            cmd = [FFMPEG, "-y", "-loglevel", "error", "-i", v, "-af", "adelay=%d:all=1,apad" % int(LEAD * 1000), "-t", "%.3f" % sec,
                   "-ar", "48000", "-ac", "2", p]
        else:
            cmd = [FFMPEG, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "%.3f" % sec, p]
        subprocess.run(cmd, check=True)
        parts.append(p)
    lst = os.path.join(tmp, "list.txt")
    with open(lst, "w") as f:
        f.writelines("file '%s'\n" % p for p in parts)
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", path], check=True)
    return path


def render(items, out, preview=False, crf=18):
    fps = 15 if preview else scenes.FPS
    size = (960, 540) if preview else (draw.W, draw.H)
    writer = imageio_ffmpeg.write_frames(out, size, fps=fps, codec="libx264", pix_fmt_out="yuv420p", macro_block_size=1,
                                         output_params=["-crf", str(crf), "-preset", "medium"], ffmpeg_log_level="error")
    writer.send(None)
    step = scenes.FPS // fps
    t0 = time.time()
    total = 0
    for sc, sec, v, missing in items:
        sc.prepare(sec)
        n = int(round(sec * fps))
        for j in range(n):
            im = sc.frame(j * step)
            if im.size != size:
                im = im.resize(size, Image.BILINEAR)
            writer.send(im.tobytes())
        total += n
        print("  %-28s %5.1f s  %s%s" % (sc.id, sec, sc.kind, "  [missing: %s]" % ", ".join(missing) if missing else ""),
              file=sys.stderr, flush=True)
    writer.close()
    print("%d frames in %.0f s" % (total, time.time() - t0), file=sys.stderr)


def mux(video, audio, out):
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-i", video, "-i", audio, "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-shortest", out], check=True)


def contact_sheet(sc, sec, path, n=12):
    sc.prepare(sec)
    cols = 4
    rows = (n + cols - 1) // cols
    tw, th = 480, 270
    sheet = Image.new("RGB", (cols * tw, rows * th), (0, 0, 0))
    for i in range(n):
        k = int(i * (sc.frames - 1) / max(1, n - 1))
        sheet.paste(sc.frame(k).resize((tw, th), Image.LANCZOS), ((i % cols) * tw, (i // cols) * th))
    sheet.save(path)
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--story", default=STORY)
    ap.add_argument("--lang", default="en")
    ap.add_argument("--only", default="", help="scene or chapter ids, comma-separated")
    ap.add_argument("--out", default="")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--sheet", default="", help="a scene id: write a contact sheet PNG of it instead of a video")
    ap.add_argument("--crf", type=int, default=18)
    a = ap.parse_args()

    story, specs = load_story(a.story)
    if a.only:
        want = set(a.only.split(","))
        specs = [s for s in specs if s["id"] in want or s["chapter"] in want]
        if not specs:
            sys.exit("no scene or chapter called %s (see --list)" % a.only)
    if a.sheet:
        specs = [s for s in specs if s["id"] == a.sheet]
        if not specs:
            sys.exit("no scene %s" % a.sheet)
    items = plan(specs, a.lang)
    os.makedirs(sim.OUT, exist_ok=True)
    if a.list:
        t = 0.0
        for sc, sec, v, missing in items:
            print("%s  %-8s %-28s %-10s %5.0f s %s%s" % (fmt(t), sc.spec["chapter"][:8], sc.id, sc.spec.get("type", "title"), sec,
                                                      "voice " if v else "", "MISSING " + ",".join(missing) if missing else ""))
            t += sec
        print("total %s" % fmt(t))
        return
    if a.sheet:
        p = os.path.join(sim.OUT, "sheet_%s_%s.png" % (a.sheet, a.lang))
        print(contact_sheet(items[0][0], items[0][1], p))
        return
    name = "learning_%s%s%s" % (a.lang, "_preview" if a.preview else "", "_" + a.only.replace(",", "+") if a.only else "")
    out = a.out or os.path.join(sim.OUT, name + ".mp4")
    write_narration(items, a.lang, os.path.join(sim.OUT, "narration_%s.md" % a.lang), story.get("title", "Video"))
    write_srt(items, a.lang, os.path.splitext(out)[0] + ".srt")
    silent = os.path.splitext(out)[0] + ".silent.mp4"
    render(items, silent, a.preview, a.crf)
    if any(v for _, _, v, _ in items):
        mux(silent, build_audio(items, a.lang, os.path.join(sim.OUT, "tmp_audio", "voice.wav")), out)
        os.remove(silent)
    else:
        os.replace(silent, out)
    print(out)


if __name__ == "__main__":
    main()
