"""The Lab's Moments page: the user watches a whole match and tags what the players meant to do, and the metrics' answer (soccer/metrics)
is compared with it afterwards. The tags are the ground truth the definitions are tuned on (tools/metrics_tune.py; the rules of every
tag: docs/match_metrics.md "Your labels"; the words: soccer/metrics/tags.py).

  overview()     the matches that can be tagged (5v5, every touch exact, a minute or more of play): the user's own recordings (read from
                 local/recordings, so a match just played is there) and replayed pickups (local/traces, tools/metrics_corpus.py), how far
                 each is, the one suggested next, and how well the metrics agree with the finished ones
  match(file)    one whole match in the Game's stream format (game_clip, also used by lab/replays.py) with its touches and goals. The
                 metrics' answer is in it only once the match is finished: before that the page has nothing to show or to give away
  save(body)     stores a match's tags (local/data.db match_labels; soccer/game/datadb.py), after every change. Finishing keeps a copy of
                 the tags as they were before the answer was shown (`first`)

The yes / no judgements of single clips (until 2026-12-19) stay in data.db; old_agreement() still counts those on exact touches."""
import collections
import glob
import json
import os
import random
import threading

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# kind -> the thresholds it depends on with a low and a high value (tools/metrics_tune.py --sweep)
THRESHOLDS = {
    "pass_ok": [("min_pass_px", 35.0, 90.0), ("aim_px", 25.0, 60.0), ("pass_slack", 0, 45)],
    "pass_fail": [("aim_px", 25.0, 60.0), ("pass_slack", 0, 45), ("min_pass_px", 35.0, 90.0)],
    "shot_on": [("shot_min_speed", 0.4, 1.5)],
    "shot": [("shot_margin", 20.0, 80.0), ("shot_min_speed", 0.4, 1.5)],
    "assist": [("assist_ticks", 180, 600), ("deflect_ticks", 6, 24)],
    "intercept": [("win_keep_ticks", 15, 60), ("carry_ticks", 7, 28), ("intercept_ticks", 45, 150), ("deflect_ticks", 6, 24)],
    "recovery": [("win_keep_ticks", 15, 60), ("carry_ticks", 7, 28), ("deflect_ticks", 6, 24)],
    "take_on": [("engage_px", 40.0, 75.0), ("beat_margin", 4.0, 25.0), ("keep_ticks", 15, 60)],
    "take_on_fail": [("engage_px", 40.0, 75.0), ("attempt_ticks", 0, 45)],
    "save": [("save_horizon", 90, 240), ("save_min_speed", 0.1, 1.0)],
    "block": [("shot_margin", 20.0, 80.0), ("intercept_ticks", 45, 150)],
    "clear": [("clear_zone", -0.5, -0.15), ("aim_px", 25.0, 60.0)],
}
SIZE, MIN_S = 5, 60.0             # the matches offered: 5v5 with at least this much play
BOTS = 40                         # replayed pickups in the list (the newest; the tagged ones always)
TRY = 10                          # matches looked at for the suggestion
GOAL_HOLD = 45                    # frames a goal stays on screen in a recording, which keeps no goal pause
RECORD_KEYS = ("tags", "scrambles", "goals", "notes", "why", "seen")
_lock = threading.Lock()
_metas = {}                       # path -> (mtime, list row or None)
_items = collections.OrderedDict()   # (file, defs) -> (analysed match, the metrics' items): the last few


def traces_dir():
    from soccer.paths import traces_dir as d          # this lab home's local/traces (tools/metrics_corpus.py writes them)
    return d()


def _path(file):
    """Where a match is: its trace, or the recording it would be made from. KeyError for anything else (the name comes from the page)."""
    from soccer.paths import recordings_dir
    if file != os.path.basename(file) or not file.endswith(".npz"):
        raise KeyError(file)
    path = os.path.join(traces_dir(), file)
    if os.path.exists(path):
        return path
    if file.startswith("human_"):
        path = os.path.join(recordings_dir(), file[len("human_"):])
        if os.path.exists(path):
            return path
    raise KeyError(file)


def load(file):
    """The trace of a match of the list."""
    from soccer.metrics.trace import Trace, from_recording
    path = _path(file)
    return Trace.load(path) if os.path.basename(path) == file else from_recording(path)


def _row(path):
    """The list row of a match file (a trace or a recording; only its meta is read), or None when it cannot be tagged."""
    mtime = os.path.getmtime(path)
    have = _metas.get(path)
    if have and have[0] == mtime:
        return have[1]
    row, base = None, os.path.basename(path)
    with np.load(path, allow_pickle=False) as z:
        m = json.loads(str(z["meta"]))
        if "started" in m:                             # a recording
            res = m.get("result") or {}
            secs = m.get("rows", 0) * m.get("decision_ticks", 2) / 60.0
            if "touches" in z.files and m.get("complete") and not res.get("puzzle") and len(m["players"]) == 2 * SIZE and secs >= MIN_S:
                row = {"file": "human_" + base, "source": "you", "t": m["started"][:16], "secs": round(secs), "score": res.get("scores"),
                       "home": m["teams"][0].get("name", "Home"), "away": m["teams"][1].get("name", "Away"), "me": m.get("human_team")}
        elif m.get("source") == "replay" and m.get("exact") and len(m["players"]) == 2 * SIZE:
            secs = m.get("ticks", 0) / 60.0
            if secs >= MIN_S:
                names = [", ".join(p["name"].split(" ")[-1] for p in m["players"] if p["team"] == t) for t in (0, 1)]
                row = {"file": base, "source": "bots", "t": str(m.get("played", ""))[:16], "secs": round(secs), "score": m.get("scores"),
                       "home": names[0], "away": names[1], "me": None}
    _metas[path] = (mtime, row)
    return row


def matches(saved):
    """Every match that can be tagged, the user's own first, the newest first."""
    from soccer.paths import recordings_dir
    out = {}
    for path in glob.glob(os.path.join(recordings_dir(), "*.npz")) + glob.glob(os.path.join(traces_dir(), "replay_*.npz")):
        try:
            row = _row(path)
        except (OSError, ValueError, KeyError):
            continue                                   # a file that is being written or torn
        if row:
            out[row["file"]] = row
    for file in saved:                                 # a tagged match stays in the list whatever happened to its recording
        if file not in out:
            try:
                tr = load(file)
            except KeyError:
                continue
            out[file] = {"file": file, "source": "you" if file.startswith("human_") else "bots", "t": saved[file]["t"][:16],
                         "secs": round(tr.meta.get("ticks", 0) / 60), "score": tr.meta.get("scores"), "home": "Home", "away": "Away", "me": None}
    rows = sorted(out.values(), key=lambda r: r["t"], reverse=True)
    mine = [r for r in rows if r["source"] == "you"]
    bots = [r for r in rows if r["source"] == "bots"]
    return mine + [r for i, r in enumerate(bots) if i < BOTS or r["file"] in saved]


def analysed(file, defs=None):
    """(the analysed match, the metrics' items) of a file, the last few kept."""
    from soccer.metrics import tags
    from soccer.metrics.analyze import detail
    from soccer.metrics.defs import DEFAULT
    key = (file, defs or DEFAULT)
    with _lock:
        if key in _items:
            _items.move_to_end(key)
            return _items[key]
    m = detail(load(file), key[1])
    val = (m, tags.metric_items(m))
    with _lock:
        _items[key] = val
        while len(_items) > 48:
            _items.popitem(last=False)
    return val


def _suggest(rows, saved, counts):
    """The match to tag next: one that was started, else of a few picked at random the one that shows the most of what still has few
    examples for its number of touches (the work); two of the user's own for every one of bots."""
    from soccer.metrics import tags
    for r in rows:
        if r["file"] in saved and not saved[r["file"]]["finished"]:
            return r["file"]
    new = {s: [r["file"] for r in rows if r["source"] == s and r["file"] not in saved] for s in ("you", "bots")}
    source = "bots" if len(saved) % 3 == 2 else "you"
    pool = new[source] or new["you"] or new["bots"]
    if not pool:
        return None
    rng = random.Random(len(saved))                    # the same suggestion until a match is tagged
    best, most = None, -1.0
    for file in rng.sample(pool[:30], min(TRY, len(pool[:30]))):
        m, (items, _) = analysed(file)
        have = collections.Counter(it["kind"] for it in items)
        v = 100.0 / max(100, len(m.sp)) * sum(n * max(0.0, 1.0 - counts.get(k, 0) / tags.GOAL_OF) / (n + 3.0) for k, n in have.items() if k and k != "loose_kick")
        if v > most:
            best, most = file, v
    return best


def comparisons(saved, defs=None, files=None):
    """[(file, tags.compare)] of the finished matches."""
    from soccer.metrics import tags
    out = []
    for file, row in sorted(saved.items()):
        if row["finished"] and (files is None or file in files):
            try:
                m, items = analysed(file, defs)
            except KeyError:
                continue
            out.append((file, tags.compare(m, row["record"], items)))
    return out


def overview():
    from soccer.game import datadb
    from soccer.metrics import tags
    saved = datadb.match_labels()
    score = tags.score([c for _, c in comparisons(saved)])
    rows = matches(saved)
    for r in rows:
        s = saved.get(r["file"])
        if s:
            r.update(state="done" if s["finished"] else "started", tags=len(s["record"].get("tags") or {}),
                     part=min(1.0, round(s["seen"] / max(1.0, 60.0 * r["secs"]), 3)))
    return {"matches": rows, "next": _suggest(rows, saved, {k: v["yours"] for k, v in score.items()}),
            "kinds": [{"kind": k, "name": tags.KINDS[k], **v} for k, v in score.items()], "names": {**tags.KINDS, "": "nothing"},
            "target": tags.GOAL_OF, "finished": sum(1 for s in saved.values() if s["finished"])}


def _answer(file, record):
    from soccer.metrics import tags
    m, items = analysed(file)
    return {**tags.compare(m, record, items), "names": {**tags.KINDS, "": "nothing"}}


def match(file):
    """The whole match for the page: {"file", "meta", "frames", "tick" (per frame), "touches" (spells: key, player, side, first and last
    frame, kicks), "goals", "saved" (the record), "rev", "finished", "answer" (only when finished)}."""
    from soccer.game import datadb
    from soccer.metrics import tags
    tr = load(file)
    m, _ = analysed(file)
    clip = game_clip(tr, list(range(0, len(tr.tick), max(1, 2 // int(tr.meta.get("rate", 1))))))
    frames, goals = clip["frames"], []
    for g in m.goals:                                  # a recording has no rows of the goal pause: the last one before it is held
        i = next((j for j, f in enumerate(frames) if f["t"] >= g["tick"]), len(frames))
        if not any(f["st"] == 1 for f in frames[max(0, i - 2):i + 3]):
            f = dict(frames[max(0, i - 1)], st=1, gt=int(g["team"]), gp=2 * GOAL_HOLD)
            f["sc"] = [f["sc"][t] + (t == int(g["team"])) for t in (0, 1)]
            frames[i:i] = [{**f, "gtm": 2 * (GOAL_HOLD - j)} for j in range(GOAL_HOLD)]
        goals.append({"i": i, "team": int(g["team"]), "tick": int(g["tick"])})
    tick = [f["t"] for f in frames]
    at = lambda t: int(min(np.searchsorted(tick, t), len(tick) - 1))
    touches = [{"key": tags.key_of(s), "k": s.k, "team": s.team, "i": at(s.t0), "j": at(s.t1), "kicks": [at(t) for t in s.kicks]} for s in m.sp]
    row = datadb.match_labels().get(file)
    ctrl = np.asarray(tr.meta.get("ctrl") or [], int).reshape(len(tr.tick), -1) if tr.meta.get("ctrl") else None
    you = -1
    if ctrl is not None and ctrl.size:                 # the seat the user played for (nearly) the whole match
        vals, n = np.unique(ctrl[:, 0], return_counts=True)
        if n.max() > 0.9 * len(ctrl):
            you = next((k for k, p in enumerate(tr.meta["players"]) if p["uid"] == int(vals[n.argmax()])), -1)
    return {"file": file, "you": you, "meta": clip["meta"], "frames": frames, "tick": tick, "touches": touches, "goals": goals,
            "saved": row["record"] if row else None, "rev": row["rev"] if row else 0, "finished": bool(row and row["finished"]),
            "answer": _answer(file, row["record"]) if row and row["finished"] else None}


def _clean(record, m):
    """The page's record with only what it may hold, in the shapes of soccer/metrics/tags.py (ValueError otherwise)."""
    from soccer.metrics import tags
    if not isinstance(record, dict):
        raise ValueError("record")
    keys = {tags.key_of(s) for s in m.sp}
    out = {"tags": {}, "scrambles": [], "goals": {}, "notes": [], "why": {}, "seen": max(0, int(record.get("seen") or 0))}
    for key, t in (record.get("tags") or {}).items():
        if key not in keys or t.get("got") not in (None, *tags.GOT) or t.get("past") not in (None, "ok", "fail") or \
                t.get("did") not in (None, *tags.DID) or t.get("sub") not in (None, *tags.DID.get(t.get("did"), ())):
            raise ValueError("tag %s" % key)
        row = {x: t[x] for x in ("got", "past", "did", "sub") if t.get(x)}
        row.update({x: True for x in ("wall", "unsure") if t.get(x)})
        if row:
            out["tags"][key] = row
    for a, b in record.get("scrambles") or []:
        out["scrambles"].append(sorted((int(a), int(b))))
    for gi, g in (record.get("goals") or {}).items():
        k = int(g["assist"])
        if not (0 <= int(gi) < len(m.goals) and -1 <= k < m.n):
            raise ValueError("goal %s" % gi)
        out["goals"][str(int(gi))] = {"assist": k}
    for n in (record.get("notes") or [])[:200]:
        out["notes"].append({"tick": int(n["tick"]), "text": str(n["text"])[:400]})
    for key, w in (record.get("why") or {}).items():
        if key.rsplit(":", 1)[0] in keys or key.startswith("goal:"):
            out["why"][key] = {"reason": str(w.get("reason") or "")[:40], "text": str(w.get("text") or "")[:400]}
    return out


def save(body):
    """Stores the tags of a match: {"file", "rev", "record", "finished"} -> {"rev", "finished", "answer"}. ValueError for a malformed
    record; {"conflict": True} when another page saved this match in between (nothing is stored)."""
    from soccer.game import datadb
    from soccer.metrics.defs import METRICS_VERSION
    file = str(body.get("file", ""))
    try:
        m, _ = analysed(file)
    except KeyError:
        raise ValueError("unknown match")
    record, have = _clean(body.get("record"), m), datadb.match_labels().get(file)
    finished = bool(body.get("finished")) or bool(have and have["finished"])
    if have and "first" in have["record"]:
        record["first"] = have["record"]["first"]
    elif finished:
        record["first"] = {k: record[k] for k in RECORD_KEYS if k != "why"}
    trace = os.path.join(traces_dir(), file)
    if not have and not os.path.exists(trace):
        load(file).save(trace)                         # the tags outlive the recording they were made on
    rev = datadb.save_match_labels(file, record, finished, int(body.get("rev") or 0), METRICS_VERSION)
    if rev is None:
        return {"conflict": True}
    return {"rev": rev, "finished": finished, "answer": _answer(file, record) if finished else None}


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
    """The clip as the Game streams a match (web/backend/session.py meta + frames, what the Replays page draws): the Game's own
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


def old_agreement(defs=None):
    """{kind: [agree, judged]} of the yes / no labels of single clips (until 2026-12-19) whose match has exact touches."""
    from soccer.game import datadb
    out = collections.defaultdict(lambda: [0, 0])
    for x in datadb.labels():
        c = x["clip"]
        if x["verdict"] not in ("yes", "no") or c["file"].startswith("human_") and not _exact(c["file"]):
            continue
        try:
            m, _ = analysed(c["file"], defs)
        except KeyError:
            continue
        found = any(e["kind"] == x["kind"] and e["k"] == c["k"] and abs(e["tick"] - c["tick"]) <= 2 for e in m.events)
        out[x["kind"]][1] += 1
        out[x["kind"]][0] += found == (x["verdict"] == "yes")
    return out


def _exact(file):
    try:
        with np.load(_path(file), allow_pickle=False) as z:
            m = json.loads(str(z["meta"]))
            return bool(m.get("exact")) or ("started" in m and "touches" in z.files)
    except (KeyError, OSError, ValueError):
        return False
