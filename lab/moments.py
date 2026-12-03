"""The Lab's Moments page: short replay clips of the match metrics' events (soccer/metrics) for the user to judge, and the labels
that come back. The labels are the ground truth the thresholds are tuned on (tools/metrics_tune.py, docs/match_metrics.md).

  clip(kind, mode)   a random event of `kind` from the traces (tools/metrics_corpus.py, <lab home>/local/traces):
                     mode "random"      any event the default definitions find
                     mode "borderline"  an event that one threshold decides: it appears or disappears when one of the kind's
                                        thresholds moves (low / high below). It may not be an event by the default definitions
                                        (in_default false): those catch what the definitions miss
  label(body)        appends one judgement to data/metrics/labels.jsonl: {clip, kind, verdict yes|no|unsure, note, in_default,
                     version, t}; agreement = the share of yes/no labels where the user and the definitions agree
  summary()          the kinds, what the user is asked for each, the labels so far and the agreement per kind"""
import glob
import json
import os
import random
import threading
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LABELS = os.path.join(ROOT, "data", "metrics", "labels.jsonl")
CLIP_S = 3.0                     # seconds of play shown before and after the event

# kind -> (the question, the thresholds whose low / high values make the borderline cases)
KINDS = {
    "pass_ok": ("Was this a completed pass to a teammate (not a short combination, not a loose ball he happened to get)?",
                [("min_pass_px", 35.0, 90.0), ("aim_px", 25.0, 60.0), ("pass_slack", 0, 45)]),
    "pass_fail": ("Was this a pass to a teammate that the opponents got (not a dribble kick, not a clearance)?",
                  [("aim_px", 25.0, 60.0), ("pass_slack", 0, 45), ("min_pass_px", 35.0, 90.0)]),
    "shot_on": ("Was this a shot on target?", [("shot_min_speed", 0.4, 1.5)]),
    "shot": ("Was this a shot (going wide)?", [("shot_margin", 20.0, 80.0), ("shot_min_speed", 0.4, 1.5)]),
    "goal": ("Are the scorer and the assist right (ringed: scorer; dashed ring: assist; none = no assist)?",
             [("assist_ticks", 180, 600), ("deflect_ticks", 6, 24)]),
    "own_goal": ("Did he put the ball into his own goal (it was not going in before he touched it, or he had it)?",
                 [("deflect_ticks", 6, 24)]),
    "intercept": ("Did he win the ball from an opponent who had it (a pass, a knock-on or a carry) and keep it?",
                  [("win_keep_ticks", 15, 60), ("carry_ticks", 7, 28), ("intercept_ticks", 45, 150), ("deflect_ticks", 6, 24)]),
    "recovery": ("Did he win a loose ball (nobody of theirs had it) and keep it?", [("win_keep_ticks", 15, 60), ("carry_ticks", 7, 28),
                                                                                    ("deflect_ticks", 6, 24)]),
    "take_on": ("Did he dribble past an opponent and keep the ball?", [("engage_px", 40.0, 75.0), ("beat_margin", 4.0, 25.0),
                                                                     ("keep_ticks", 15, 60)]),
    "take_on_fail": ("Did he try to dribble past an opponent and lose the ball to him?", [("engage_px", 40.0, 75.0),
                                                                                         ("attempt_ticks", 0, 45)]),
    "save": ("Did he stop a ball that was going into his goal?", [("save_horizon", 90, 240), ("save_min_speed", 0.1, 1.0)]),
    "block": ("Did he block a shot (one that was not going in)?", [("shot_margin", 20.0, 80.0), ("intercept_ticks", 45, 150)]),
    "clear": ("Was this a clearance (kicked away from his own third, to nobody in particular)?", [("clear_zone", -0.5, -0.15),
                                                                                                 ("aim_px", 25.0, 60.0)]),
}
_lock = threading.Lock()
_cache = {}                      # (file, defs) -> events


def traces_dir():
    import runpy
    return runpy.run_path(os.path.join(ROOT, "tools", "metrics_corpus.py"), run_name="corpus")["traces_dir"]()


def _files():
    return sorted(glob.glob(os.path.join(traces_dir(), "*.npz")))


def _events(path, defs):
    from soccer.metrics.analyze import analyze
    from soccer.metrics.trace import Trace
    key = (path, defs)
    with _lock:
        if key in _cache:
            return _cache[key]
    tr = Trace.load(path)
    ev = analyze(tr, defs)["events"]
    with _lock:
        if len(_cache) > 400:
            _cache.clear()
        _cache[key] = (tr, ev)
    return tr, ev


def _ident(e):
    return (e["kind"], e["tick"], e["k"], e.get("assist", None))


def clip(kind, mode="random", source="any", tries=40):
    from soccer.metrics.defs import DEFAULT, METRICS_VERSION
    if kind not in KINDS:
        raise KeyError(kind)
    files = _files()
    if source == "replay":
        files = [f for f in files if os.path.basename(f).startswith("replay_")]
    elif source == "human":
        files = [f for f in files if os.path.basename(f).startswith("human_")]
    if not files:
        return {"empty": True}
    rng = random.Random()
    for _ in range(tries):
        path = rng.choice(files)
        tr, ev = _events(path, DEFAULT)
        mine = [e for e in ev if e["kind"] == kind]
        if mode == "borderline":
            base = {_ident(e) for e in mine}
            alt = []
            for name, lo, hi in KINDS[kind][1]:
                for v in (lo, hi):
                    _, ev2 = _events(path, DEFAULT.but(**{name: v}))
                    other = {_ident(e): e for e in ev2 if e["kind"] == kind}
                    for idn, e in other.items():
                        if idn not in base:
                            alt.append((e, False, "%s = %s finds it" % (name, v)))
                    for e in mine:
                        if _ident(e) not in other:
                            alt.append((e, True, "%s = %s loses it" % (name, v)))
            if not alt:
                continue
            e, in_default, why = rng.choice(alt)
        else:
            if not mine:
                continue
            e, in_default, why = rng.choice(mine), True, ""
        return _frames(tr, path, e, in_default, why, kind, METRICS_VERSION)
    return {"empty": True, "kind": kind}


KITS = [("2f80ed", "0d2c5a"), ("eb5757", "5a1010")]   # always blue (team 0, attacks right) and red: easier to judge than kits
PLAYER_R = 15.0


def _pitch(pm):
    """The Game's pitch description (web/backend/session.py meta) for a trace's pitch: colours and posts from data/pitches."""
    from soccer.core.pitch import Pitch
    try:
        raw = json.load(open(os.path.join(ROOT, "data", "pitches", "%s.json" % pm.get("id", "arena"))))
    except (OSError, ValueError):
        raw = {k: v for k, v in pm.items()}
    pd = Pitch(raw)
    colors = raw.get("colors", {})
    statics = [[sx * pd.half_w, sy * pd.goal_half, pd.post_r] for sx in (-1, 1) for sy in (-1, 1)] + [list(o) for o in pd.obstacles]
    return {**{k: getattr(pd, k) for k in ("half_w", "half_h", "goal_half", "net_depth", "out_x", "out_y", "center_r", "box_depth",
                                           "box_half", "post_r")},
            "stripes": int(raw.get("stripes", 0)), "pitch": str(colors.get("pitch", "718c5a")).lstrip("#"),
            "outer": str(colors.get("outer", "5b7347")).lstrip("#"), "line": str(colors.get("line", "c7e6bd")).lstrip("#"),
            "statics": statics}


def game_clip(tr, rows):
    """The clip as the Game streams a match (web/backend/session.py meta + frames, what the Live page draws): the Game's own
    renderer plays it (web/game/render.js drawMatch), the Moments page only adds its marks on top."""
    rate = int(tr.meta.get("rate", 1))
    players = tr.meta["players"]
    names = ["Blue", "Red"]
    meta = {"k": "m", "control": 0, "human_team": int(tr.meta.get("human_team", 0) or 0), "humans": [], "ball_r": 10.0,
            "intents": ["none"], "warnings": [],
            "teams": [{"id": "t%d" % t, "name": names[t], "short": names[t][:3].upper(), "kit": list(KITS[t]), "pattern": "solid",
                       "logo": {"shape": "circle", "pattern": "solid", "symbol": "none", "c1": KITS[t][0], "c2": KITS[t][1],
                                "c3": "ffffff"}, "kinds": []} for t in (0, 1)],
            "players": [{"uid": k, "team": int(pl["team"]), "slot": int(pl.get("slot", k)), "number": int(pl.get("slot", k)) + 1,
                         "name": pl.get("name") or "#%d" % k, "player": pl.get("id", ""), "kind": pl.get("kind", ""), "r": PLAYER_R}
                        for k, pl in enumerate(players)],
            "pitch": _pitch(tr.meta["pitch"])}
    if tr.meta.get("duration"):
        duration = float(tr.meta["duration"])
    elif tr.meta.get("source") == "replay":
        from elo import DURATION
        duration = float(DURATION)
    else:
        duration = float((tr.state == 0).sum() * rate) / 60.0
    played = np.cumsum(tr.state == 0) * rate / 60.0             # seconds of play so far: the clock runs only while playing
    goals = sorted(tr.meta.get("goals", []), key=lambda g: g["tick"])
    n = tr.n_players
    out = []
    for i in rows:
        st, t = int(tr.state[i]), int(tr.tick[i])
        el = float(played[i])
        f = {"k": "f", "t": t, "st": st, "sc": [int(x) for x in tr.score[i]], "tl": max(0.0, duration - el), "ot": el > duration + 1e-6,
             "ots": max(0.0, el - duration), "ko": bool(tr.kickoff[i]), "kt": 0, "gt": -1, "gs": -1, "gp": 0, "gtm": 0, "w": -1,
             "cu": -1, "nx": -1, "nw": False, "hu": [], "in": 0, "ev": [],
             "b": [round(float(tr.bodies[i, n, 0]), 1), round(float(tr.bodies[i, n, 1]), 1)],
             "p": [round(float(v), 1) for v in tr.bodies[i, :n, :2].reshape(-1)], "h": [0] * n, "c": [0] * n}
        if st == 1:                                              # the goal pause: which goal, and how far into it
            g = [x for x in goals if x["tick"] <= t + 2 * rate]
            if g:
                f["gt"] = int(g[-1]["team"])
            j0 = i
            while j0 > 0 and int(tr.state[j0 - 1]) == 1:
                j0 -= 1
            j1 = i
            while j1 + 1 < len(tr.state) and int(tr.state[j1 + 1]) == 1:
                j1 += 1
            f["gp"] = (j1 - j0 + 1) * rate
            f["gtm"] = f["gp"] - (i - j0) * rate
        out.append(f)
    return {"meta": meta, "frames": out}


def _frames(tr, path, e, in_default, why, kind, version):
    rate = int(tr.meta.get("rate", 1))
    t0 = e["tick"] - int(CLIP_S * 60)
    t1 = max(e["tick"], int(e.get("end", e["tick"]))) + int(CLIP_S * 60)
    i0, i1 = tr.row_of(max(t0, int(tr.tick[0]))), tr.row_of(t1)
    step = max(1, 2 // rate)                                   # 30 frames a second
    rows = list(range(i0, i1 + 1, step))
    touches = [[int(t), int(k), int(kk)] for t, k, kk in tr.touches.tolist() if tr.tick[i0] <= t <= tr.tick[i1]]
    return {"clip": {"file": os.path.basename(path), "kind": kind, "tick": e["tick"], "k": e["k"]}, "kind": kind,
            "question": KINDS[kind][0], "event": e, "in_default": in_default, "why": why, "version": version,
            "source": tr.meta.get("source"), "exact": tr.meta.get("exact", True), "players": tr.meta["players"],
            "tick": [int(tr.tick[i]) for i in rows], "touches": touches, "game": game_clip(tr, rows)}


def label(body):
    """One judgement from the page; returns the stored row (ValueError on a malformed one)."""
    from soccer.metrics.defs import METRICS_VERSION
    c = body.get("clip") or {}
    if body.get("kind") not in KINDS or body.get("verdict") not in ("yes", "no", "unsure"):
        raise ValueError("kind / verdict")
    row = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "clip": {"file": str(c.get("file", ""))[:120], "tick": int(c.get("tick", 0)),
                                                              "k": int(c.get("k", -1))},
           "kind": body["kind"], "verdict": body["verdict"], "in_default": bool(body.get("in_default")),
           "note": str(body.get("note", ""))[:400], "why": str(body.get("why", ""))[:120], "version": METRICS_VERSION}
    os.makedirs(os.path.dirname(LABELS), exist_ok=True)
    with _lock, open(LABELS, "a") as f:
        f.write(json.dumps(row) + "\n")
    return row


def labels():
    out = []
    try:
        for line in open(LABELS):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    except OSError:
        pass
    return out


def summary():
    L = labels()
    kinds = []
    for k, (q, th) in KINDS.items():
        mine = [x for x in L if x["kind"] == k]
        judged = [x for x in mine if x["verdict"] in ("yes", "no")]
        agree = sum(1 for x in judged if (x["verdict"] == "yes") == x["in_default"])
        kinds.append({"kind": k, "question": q, "thresholds": [t[0] for t in th], "labels": len(mine), "judged": len(judged),
                      "agree": agree, "agree_pct": round(100.0 * agree / len(judged), 1) if judged else None})
    return {"kinds": kinds, "recent": L[-15:][::-1], "file": os.path.relpath(LABELS, ROOT), "traces": len(_files())}
