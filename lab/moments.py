"""The Lab's Moments page: the user follows one player through a whole match; after each thing he did it stops and asks what he wanted
to do. The metrics' answer (soccer/metrics) is compared with the user's afterwards: the ground truth the definitions are tuned on
(tools/metrics_tune.py; the rules of every answer: docs/match_metrics.md "Your labels"; the questions: soccer/metrics/tags.py).

  overview(size)   the matches to label at a size (2v2, 3v3), how far each is, the one suggested next, and how well the metrics agree
                   with the finished ones of every size. Two sources, both with every touch exact and nobody but the followed player
                   on the ball all the time (no ball chaser: everyone else averages CHASE_PX or more from it, soccer/metrics/style.py):
                     you    the user's own recordings (local/recordings) in which they were one player throughout: they are followed
                     elo    rated pickups of this machine (local/elo.db, read only): the player with the most touches is followed
  match(file)      one whole match in the Game's stream format (game_clip, also used by lab/replays.py) with the followed player's actions
                   and when to stop for each. A pickup is played again from its seed the first time, in a niced process, and its trace
                   kept in local/traces (tools/metrics_corpus.py). The metrics' answer is in it only once the match is finished
  save(body)       stores a match's answers (local/data.db match_labels; soccer/game/datadb.py), after every one. Finishing keeps a copy
                   of the answers as they were before the metrics' were shown (`first`)

The yes / no judgements of single clips and the tags of every touch of a 5v5 match (both 2026-12) stay in data.db and are not counted."""
import collections
import glob
import json
import os
import random
import re
import sqlite3
import threading

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# kind -> the thresholds it depends on with a low and a high value (tools/metrics_tune.py --sweep)
THRESHOLDS = {
    "pass": [("min_pass_px", 35.0, 90.0), ("aim_px", 25.0, 60.0), ("pass_slack", 0, 45)],
    "shot": [("shot_margin", 20.0, 80.0), ("shot_min_speed", 0.4, 1.5)],
    "past": [("engage_px", 40.0, 75.0), ("beat_margin", 4.0, 25.0), ("keep_ticks", 15, 60), ("attempt_ticks", 0, 45)],
    "forward": [("aim_px", 25.0, 60.0), ("pass_slack", 0, 45)],
    "clear": [("aim_px", 25.0, 60.0), ("pass_slack", 0, 45)],
    "keep": [("min_pass_px", 35.0, 90.0), ("pass_slack", 0, 45), ("deflect_ticks", 6, 24)],
}
SIZES, MIN_S = (2, 3), 60.0       # the matches offered: at least this much play
PICKUPS, LISTED = 400, 40         # the newest pickups looked at per size, and how many of the calm ones are listed
MIN_TOUCHES = 20                  # of the followed player of a pickup: with fewer there is little to ask
RUN_ON = 21                       # frames (0.7 s) it goes on after an action before it stops to ask
GOAL_HOLD = 45                    # frames a goal stays on screen in a recording, which keeps no goal pause
_lock, _playing = threading.Lock(), threading.Lock()
_mine = {}                        # recording -> (mtime, list row or None)
_calm = {}                        # size -> (the newest pickup, its metrics rows, the roster's signature, list rows)
_done = collections.OrderedDict()    # (file, defs) -> analysed match: the last few


def traces_dir():
    from soccer.paths import traces_dir as d          # this lab home's local/traces (tools/metrics_corpus.py writes them)
    return d()


def _elo():
    from elo import db
    conn = sqlite3.connect("file:%s?mode=ro" % db.default_path(), uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


# ---------------------------------------------------------------- the matches
def seat_of(m):
    """The player to follow: the seat the user played for (nearly) the whole match, in a pickup the one with the most touches; None
    when there is none, or when the match is not for the page (its size, its length, inexact touches, a ball chaser in it)."""
    from soccer.metrics.style import CHASE_PX
    tr, limit = m.tr, CHASE_PX
    n, play = tr.n_players, tr.state == 0
    if n // 2 not in SIZES or not tr.meta.get("exact") or play.sum() * tr.meta.get("rate", 1) / 60.0 < MIN_S:
        return None
    if tr.meta.get("source") == "recording":
        ctrl = np.asarray(tr.meta.get("ctrl") or [], int)
        if not tr.meta.get("complete") or not len(ctrl):
            return None
        vals, many = np.unique(ctrl.reshape(len(tr.tick), -1)[:, 0], return_counts=True)
        uid = int(vals[many.argmax()])
        k = next((i for i, p in enumerate(tr.meta["players"]) if p["uid"] == uid), None)
        if many.max() < 0.9 * len(tr.tick):
            return None
    else:
        k, limit = int(np.argmax(m.st["touches"])), CHASE_PX - 5.0       # already chosen by the stored statistics (_pickups), summed a bit differently
    if k is None:
        return None
    far = np.hypot(*(tr.bodies[:, :-1, :2] - tr.bodies[:, -1:, :2]).transpose(2, 0, 1))[play].mean(0)
    return k if all(far[i] >= limit for i in range(n) if i != k) else None


def _recording(path):
    """The list row of a recording, or None when it is not for the page."""
    mtime = os.path.getmtime(path)
    if path in _mine and _mine[path][0] == mtime:
        return _mine[path][1]
    row = None
    with np.load(path, allow_pickle=False) as z:
        m, exact = json.loads(str(z["meta"])), "touches" in z.files
    if exact and m.get("complete") and len(m["players"]) // 2 in SIZES and not (m.get("result") or {}).get("puzzle"):
        if seat_of(analysed("human_" + os.path.basename(path))) is not None:
            row = {"file": "human_" + os.path.basename(path), "source": "you", "size": len(m["players"]) // 2, "t": m["started"][:16],
                   "secs": round(m["rows"] * m.get("decision_ticks", 2) / 60.0), "score": (m.get("result") or {}).get("scores"),
                   "home": m["teams"][0].get("name", "Home"), "away": m["teams"][1].get("name", "Away"), "who": "you", "pid": ""}
    _mine[path] = (mtime, row)
    return row


def _pickups(size):
    """The list rows of the calm ones among the newest rated pickups of a size that can be played again (every player's files
    unchanged): found from the stored statistics of their players (pmetrics), without playing any."""
    from elo import DURATION, ENGINE, roster
    from lab.replays import _current
    from soccer.metrics.style import CHASE_PX
    ros = roster.get()
    try:
        conn = _elo()
    except sqlite3.Error:
        return []                                      # no ratings on this machine
    try:
        top = conn.execute("SELECT MAX(id) FROM pickups WHERE size = ?", (size,)).fetchone()[0] or 0
        stored = conn.execute("SELECT MAX(pickup) FROM pmetrics WHERE size = ?", (size,)).fetchone()[0] or 0
        if size in _calm and _calm[size][:2] == (top, stored) and _calm[size][2] is ros:
            return _calm[size][3]
        rows = conn.execute("SELECT * FROM pickups WHERE size = ? AND engine = ? AND stalled = 0 AND id <= ? ORDER BY id DESC LIMIT ?",
                            (size, ENGINE, stored, PICKUPS)).fetchall()
        stats = collections.defaultdict(dict)
        if rows:
            for r in conn.execute("SELECT pickup, k, player, team, touches, version, ball_in_s, ball_in_t, ball_out_s, ball_out_t FROM pmetrics "
                                  "WHERE pickup BETWEEN ? AND ? AND size = ? ORDER BY version", (rows[-1]["id"], rows[0]["id"], size)):
                stats[r["pickup"]][r["k"]] = r         # the newest version of each
    except sqlite3.Error:
        return []
    finally:
        conn.close()
    out = []
    for r in rows:
        ps = stats.get(r["id"], {})
        if len(ps) != 2 * size or not _current(r, "pickup", ros):
            continue
        k = max(sorted(ps), key=lambda i: ps[i]["touches"])
        far = {i: (p["ball_in_s"] + p["ball_out_s"]) / max(1.0, p["ball_in_t"] + p["ball_out_t"]) for i, p in ps.items()}
        if ps[k]["touches"] < MIN_TOUCHES or any(far[i] < CHASE_PX for i in far if i != k):
            continue
        name = lambda i: ros.entries["player:" + ps[i]["player"]].name
        side = lambda t: ", ".join(name(i).split(" ")[-1] for i in sorted(ps) if ps[i]["team"] == t)
        out.append({"file": "replay_%d.npz" % r["id"], "source": "elo", "size": size, "t": r["t"][:16], "secs": round(DURATION),
                    "score": [r["ga"], r["gb"]] if r["a_side"] == 0 else [r["gb"], r["ga"]], "home": side(0), "away": side(1), "who": name(k),
                    "pid": ps[k]["player"]})
    _calm[size] = (top, stored, ros, out)
    return out


def _saved():
    """The matches with answers: {file: row of data.db match_labels}, the records of this page only."""
    from soccer.game import datadb
    from soccer.metrics import tags
    return {f: r for f, r in datadb.match_labels().items() if r["record"].get("v") == tags.VERSION}


def matches(size, saved):
    """The matches of a size, the user's own first, the newest first; a labelled one stays whatever became of its source."""
    from soccer.paths import recordings_dir
    mine = []
    for path in glob.glob(os.path.join(recordings_dir(), "*.npz")):
        try:
            row = _recording(path)
        except (OSError, ValueError, KeyError):
            continue                                   # a file that is being written or torn
        if row and row["size"] == size:
            mine.append(row)
    elo, got = _pickups(size), sum(1 for f in saved if f.startswith("replay_"))
    mine = sorted(mine, key=lambda r: r["t"], reverse=True) + [r for i, r in enumerate(elo) if i < LISTED + got or r["file"] in saved]
    have = {r["file"] for r in mine}
    for f, s in saved.items():
        about = s["record"].get("about") or {}
        if f not in have and about.get("size") == size:
            mine.append({"file": f, **about})
    return [dict(r) for r in mine]


def _suggest(rows, saved):
    """The match to label next: one that was started, else in turns one of the user's own and one of the rated ones, there with a
    player not followed yet if there is one."""
    for r in rows:
        if r["file"] in saved and not saved[r["file"]]["finished"]:
            return r["file"]
    new = {s: [r for r in rows if r["source"] == s and r["file"] not in saved] for s in ("you", "elo")}
    done = collections.Counter((s["record"].get("about") or {}).get("source") for s in saved.values())
    pool = new["you" if done["you"] <= done["elo"] else "elo"] or new["you"] or new["elo"]
    seen = {(s["record"].get("about") or {}).get("pid") for s in saved.values()}
    pool = [r for r in pool if r["source"] == "you" or r["pid"] not in seen] or pool
    return random.Random(len(saved)).choice(pool)["file"] if pool else None        # the same one until a match is labelled


# ---------------------------------------------------------------- one match
def _path(file):
    """Where a match is: its trace, or the recording it would be made from. KeyError for anything else (the name comes from the page)."""
    from soccer.paths import recordings_dir
    if not re.fullmatch(r"(human_[\w-]+|replay_\d+)\.npz", file):
        raise KeyError(file)
    path = os.path.join(traces_dir(), file)
    if os.path.exists(path):
        return path
    if file.startswith("human_"):
        path = os.path.join(recordings_dir(), file[len("human_"):])
        if os.path.exists(path):
            return path
    raise KeyError(file)


def _play(job):
    from tools.metrics_corpus import replay
    return replay(job)


def _replay(file):
    """Plays a rated pickup of the list again and keeps its trace; KeyError when it is not one, or no longer ends as it did."""
    import multiprocessing as mp
    from elo.play import _nice
    found = re.fullmatch(r"replay_(\d+)\.npz", file)
    if not found or not any(r["file"] == file for size in SIZES for r in _pickups(size)):
        raise KeyError(file)
    conn = _elo()
    try:
        row = conn.execute("select id, t, size, a, b, a_sha, b_sha, a_side, ga, gb, seed from pickups where id = ?", (int(found[1]),)).fetchone()
    finally:
        conn.close()
    with _playing:
        if not os.path.exists(os.path.join(traces_dir(), file)):
            os.makedirs(traces_dir(), exist_ok=True)
            with mp.get_context("spawn").Pool(1, initializer=_nice) as pool:      # a fresh process: it always loads the current players
                if pool.apply(_play, ((tuple(row), traces_dir()),)) is None:
                    raise KeyError(file)


def load(file):
    """The trace of a match of the list."""
    from soccer.metrics.trace import Trace, from_recording
    try:
        path = _path(file)
    except KeyError:
        _replay(file)
        path = _path(file)
    return Trace.load(path) if os.path.basename(path) == file else from_recording(path)


def analysed(file, defs=None):
    """The analysed match (analyze.detail) of a file, the last few kept."""
    from soccer.metrics.analyze import detail
    from soccer.metrics.defs import DEFAULT
    key = (file, defs or DEFAULT)
    with _lock:
        if key in _done:
            _done.move_to_end(key)
            return _done[key]
    m = detail(load(file), key[1])
    with _lock:
        _done[key] = m
        while len(_done) > 48:
            _done.popitem(last=False)
    return m


def comparisons(saved):
    """[tags.compare] of the finished matches."""
    from soccer.metrics import tags
    out = []
    for file, row in sorted(saved.items()):
        if row["finished"]:
            try:
                out.append(tags.compare(analysed(file), row["record"]))
            except KeyError:
                continue
    return out


def overview(size=SIZES[0]):
    from soccer.metrics import tags
    size = size if size in SIZES else SIZES[0]
    saved = _saved()
    rows = matches(size, saved)
    for r in rows:
        s = saved.get(r["file"])
        if s:
            r.update(state="done" if s["finished"] else "started", answers=len(s["record"]["answers"]), of=len(s["record"]["actions"]))
    says = collections.Counter(x["say"] for s in saved.values() for x in (s["record"].get("judged") or {}).values())
    judged = {x: says[x] for x in tags.SAYS}
    return {"size": size, "sizes": list(SIZES), "matches": rows, "next": _suggest(rows, saved),
            "kinds": [{"kind": k, "name": tags.KINDS[k], **v} for k, v in tags.score(comparisons(saved)).items()],
            "names": {**tags.KINDS, "": "none"}, "danger": judged, "target": tags.GOAL_OF, "finished": sum(1 for s in saved.values() if s["finished"])}


DANGER_OFF = (2,)         # sizes whose danger is not shown on the user's own matches: not shown to be honest there (docs/match_metrics.md "Danger")


def _unproven(m):
    return m.tr.meta.get("source") == "recording" and m.n // 2 in DANGER_OFF


def _mattered(m, k, acts):
    from soccer.metrics import tags
    return [] if _unproven(m) else tags.mattered(m, k, acts)


def _answer(file, record):
    """What the page shows once a match is finished: the comparison, all the metrics counted in each action ({key: [words]}) and the actions
    that changed the danger of a goal most."""
    from soccer.metrics import tags
    m, k, acts = analysed(file), int(record["k"]), record["actions"]
    return {**tags.compare(m, record), "names": {**tags.KINDS, "": "none"}, "mattered": _mattered(m, k, acts), "unproven": _unproven(m),
            "counted": {tags.key_of(a): c for a, c in zip(acts, tags.counted(m, k, acts)) if c}}


def _asked(file, row):
    """(the analysed match, the followed player, his actions): as stored once the match has answers."""
    from soccer.metrics import tags
    m = analysed(file)
    if row:
        return m, int(row["record"]["k"]), row["record"]["actions"]
    k = seat_of(m)
    if k is None:
        raise KeyError(file)
    return m, k, tags.actions(m.tr, k)


def match(file):
    """The whole match for the page: {"file", "size", "k" (the followed player), "you" (it is the user), "meta", "frames", "tick" (per
    frame), "actions": [{"key", "i", "j" (first and last frame), "stop" (where to ask), "kick"}], "touches": [[frame, player, kick]],
    "goals", "saved" (the record), "rev", "finished", "answer" (only when finished)}."""
    from soccer.metrics import tags
    row = _saved().get(file)
    m, k, acts = _asked(file, row)
    tr = m.tr
    clip = game_clip(tr, list(range(0, len(tr.tick), max(1, 2 // int(tr.meta.get("rate", 1))))))
    frames, goals = clip["frames"], []
    for g in m.goals:                                  # a recording has no rows of the goal pause: the last one before it is held
        i = next((j for j, f in enumerate(frames) if f["t"] >= g["tick"]), len(frames))
        if not any(f["st"] == 1 for f in frames[max(0, i - 2):i + 3]):
            f = dict(frames[max(0, i - 1)], st=1, gt=int(g["team"]), gp=2 * GOAL_HOLD)
            f["sc"] = [f["sc"][t] + (t == int(g["team"])) for t in (0, 1)]
            frames[i:i] = [{**f, "gtm": 2 * (GOAL_HOLD - j)} for j in range(GOAL_HOLD)]
        goals.append({"i": i, "team": int(g["team"])})
    tick = [f["t"] for f in frames]
    at = lambda t: int(min(np.searchsorted(tick, t), len(tick) - 1))
    asked = [{"key": tags.key_of(a), "i": at(a[0]), "j": at(a[1]), "kick": bool(a[2])} for a in acts]
    for a, b in zip(asked, asked[1:] + [None]):        # not into his next action
        a["stop"] = max(a["j"], min(a["j"] + RUN_ON, len(tick) - 1, b["i"] - 1 if b else len(tick)))
    return {"file": file, "size": tr.n_players // 2, "k": k, "you": tr.meta.get("source") == "recording", "meta": clip["meta"], "frames": frames,
            "tick": tick, "actions": asked, "touches": [[at(t), int(who), int(kick)] for t, who, kick in tr.touches.tolist()], "goals": goals,
            "saved": row["record"] if row else None, "rev": row["rev"] if row else 0, "finished": bool(row and row["finished"]),
            "answer": _answer(file, row["record"]) if row and row["finished"] else None}


def _clean(record, acts):
    """The page's record with only what it may hold, in the shape of soccer/metrics/tags.py (ValueError otherwise)."""
    from soccer.metrics import tags
    if not isinstance(record, dict):
        raise ValueError("record")
    kick = {tags.key_of(a): a[2] for a in acts}
    out = {"answers": {}, "notes": [], "why": {}, "judged": {}}
    for key, x in (record.get("answers") or {}).items():
        want, then = x.get("want"), x.get("then")
        if key not in kick or want not in tags.WANTS or then and (want not in tags.FIRST or not kick[key] or then not in tags.WANTS or then in tags.FIRST):
            raise ValueError("answer %s" % key)
        out["answers"][key] = {"want": want, **({"then": then} if then else {})}
    for n in (record.get("notes") or [])[:200]:
        out["notes"].append({"tick": int(n["tick"]), "text": str(n["text"])[:400]})
    for key, w in (record.get("why") or {}).items():
        if key in kick:
            out["why"][key] = {"reason": str(w.get("reason") or "")[:40]}
    for key, x in (record.get("judged") or {}).items():
        if key not in kick or x.get("say") not in tags.SAYS:
            raise ValueError("judged %s" % key)
        out["judged"][key] = {"say": x["say"]}
    return out


def _about(m, k):
    """The list row of a match that has left the list since it was opened (newer pickups), from its trace."""
    ps, mine = m.tr.meta["players"], m.tr.meta.get("source") == "recording"
    side = lambda t: ", ".join(p["name"].split(" ")[-1] for p in ps if p["team"] == t)
    return {"source": "you" if mine else "elo", "size": len(ps) // 2, "t": "", "secs": round(len(m.tr.tick) * m.tr.meta.get("rate", 1) / 60.0),
            "score": m.tr.meta.get("scores"), "home": side(0), "away": side(1), "who": "you" if mine else ps[k]["name"], "pid": "" if mine else ps[k]["id"]}


def save(body):
    """Stores the answers of a match: {"file", "rev", "record", "finished"} -> {"rev", "finished", "answer"}. ValueError for a malformed
    record, an unknown match or one finished with questions open; {"conflict": True} when another page saved this match in between
    (nothing is stored)."""
    from soccer.game import datadb
    from soccer.metrics import tags
    from soccer.metrics.defs import METRICS_VERSION
    file = str(body.get("file", ""))
    have = _saved().get(file)
    try:
        m, k, acts = _asked(file, have)
    except KeyError:
        raise ValueError("unknown match")
    record = _clean(body.get("record"), acts)
    finished = bool(body.get("finished")) or bool(have and have["finished"])
    if finished and len(record["answers"]) < len(acts):
        raise ValueError("questions are open")
    old = (have["record"].get("judged") or {}) if have else {}
    shown = {r["key"]: r["value"] for r in _mattered(m, k, acts)} if finished and set(record["judged"]) - set(old) else {}
    for key, x in list(record["judged"].items()):      # with the danger it was said of: the nets may be fitted again
        if key not in old and key not in shown:
            raise ValueError("judged %s" % key)
        x["value"] = old[key]["value"] if key in old else shown[key]
    record.update(v=tags.VERSION, k=k, actions=acts)
    if not have or have["record"].get("defend"):
        record["defend"] = True                        # it was among the answers from the start
    if have:
        record["about"] = have["record"].get("about")
    else:
        rows = matches(m.tr.n_players // 2, {})
        record["about"] = next(({x: v for x, v in r.items() if x != "file"} for r in rows if r["file"] == file), None) or _about(m, k)
    if have and "first" in have["record"]:
        record["first"] = have["record"]["first"]
    elif finished:
        record["first"] = record["answers"]
    if not have and not os.path.exists(os.path.join(traces_dir(), file)):
        m.tr.save(os.path.join(traces_dir(), file))    # the answers outlive the recording they were given on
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
