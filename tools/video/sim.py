"""The footage of the learning video (docs/video.md): matches played by any brain, recorded as traces (soccer.metrics.trace).

A brain is a short string:
  ckpt:<name>             a checkpoint of out_5v5/ckpt (<name>.json: x_cur2_1v0_u550, x_dist_team46_best, human_bc, ...)
  best:<run>              the best checkpoint of a Lab run (ckpt:x_<run>_best)
  model:<path>            a net file, relative to the repository or the lab's home (data/models/rl_5v5_arena_v5.json)
  random:<like>[:<seed>]  a net never trained: random weights in the shape of checkpoint <like> (the "update 0" brain)
  team:<id>               a team of data/teams playing with its own players (rule-based, net or mixed)
  none                    nobody: an empty half (the 1v0 stage of the curriculum)

The lab's data (out_5v5/, local/) lives in the main checkout (lab/SETUP.md "One home"); started in a worktree this module reads it
there. Matches are deterministic for a seed; every played clip is cached in local/video/cache/."""
import glob
import hashlib
import json
import os
import runpy
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
if REPO not in sys.path:
    sys.path.insert(0, REPO)                    # this checkout's code (a worktree's venv may point at the main checkout's)


def _home():
    try:
        return runpy.run_path(os.path.join(REPO, "lab", "home.py"))["main_checkout"](REPO)
    except Exception:
        return REPO


DATA = os.environ.get("SOCCER_VIDEO_DATA") or _home()            # where out_5v5/ and local/ are
os.environ.setdefault("SOCCER_LOCAL", os.path.join(DATA, "local"))   # local players and models resolve there too
CKPT = os.path.join(DATA, "out_5v5", "ckpt")
LOCAL = os.environ["SOCCER_LOCAL"]
OUT = os.path.join(LOCAL, "video")
CACHE = os.path.join(OUT, "cache")
TICKS = 60                                      # match ticks per second

from soccer.core.public import ENDED, GOAL, PLAYING          # noqa: E402
from soccer.game import new_match                            # noqa: E402
from soccer.game.data import database                        # noqa: E402
from soccer.game.setup import make_config                    # noqa: E402
from soccer.metrics.trace import Trace, Tracer, from_recording   # noqa: E402

NET_KIT = "net_lab"                            # the shirt of a net that plays without a team of its own
EMPTY_TEAM = "owls"                             # the team behind "none" (its players are removed from the pitch)


# ------------------------------------------------------------ brains

def _model_path(rel):
    for root in (REPO, DATA):
        p = rel if os.path.isabs(rel) else os.path.join(root, rel)
        if os.path.exists(p):
            return p
    return None


def net_file(brain):
    """The net file of a brain (None for team: / none, or when it does not exist yet)."""
    kind, _, rest = brain.partition(":")
    if kind == "best":
        kind, rest = "ckpt", "x_%s_best" % rest
    if kind == "ckpt":
        p = os.path.join(CKPT, rest + ".json")
        return p if os.path.exists(p) else None
    if kind == "model":
        return _model_path(rest)
    if kind == "random":
        return net_file("ckpt:" + rest.split(":")[0])
    return None


def exists(brain):
    """Can this brain play now? (A checkpoint of a run that has not been trained yet cannot: the video shows a card instead.)"""
    if brain == "none":
        return True
    if brain.startswith("team:"):
        return brain[5:] in database().teams
    return net_file(brain) is not None


def random_net(like, seed):
    """A net that has never learned anything: the shape of `like`, weights drawn as PyTorch draws a fresh layer
    (uniform +-1/sqrt(fan_in)), so it is exactly what training starts from."""
    with open(net_file("ckpt:" + like)) as f:
        d = json.load(f)
    rng = np.random.default_rng(seed)
    s = d["sizes"]
    d["W"] = [rng.uniform(-1, 1, s[i] * s[i + 1]).astype(np.float32) / np.sqrt(s[i]) for i in range(len(s) - 1)]
    d["B"] = [rng.uniform(-1, 1, s[i + 1]).astype(np.float32) / np.sqrt(s[i]) for i in range(len(s) - 1)]
    d["W"] = [w.tolist() for w in d["W"]]
    d["B"] = [b.tolist() for b in d["B"]]
    d["kick_bias"] = 0.0
    return d


def _net_spec(brain):
    if brain.startswith("random:"):
        like, _, seed = brain[7:].partition(":")
        return {"dict": random_net(like, int(seed or 1))}
    p = net_file(brain)
    return {"model": p} if p else None


def _fingerprint(brain):
    p = net_file(brain)
    if p and not brain.startswith("random:"):
        st = os.stat(p)
        return "%s|%d|%d" % (brain, st.st_size, int(st.st_mtime))
    return brain


# ------------------------------------------------------------ playing a clip

def _ghost(m, p):
    """Removes a player from the physics (rl/env.py RLEnv._ghost): the empty half of a 1v0 stage."""
    m.seat(p.uid, None)
    if p in m.movers:
        m.movers.remove(p)
    if p in m.players:
        m.players.remove(p)
    p.pos = complex(0.0, m.pitch.out_y * 2.5)
    p.vel = 0j


def _fields(team_id, size):
    try:
        database().teams[team_id].lineup(size)
        return True
    except (KeyError, ValueError):
        return False


def _engine():
    try:
        import elo
        return int(elo.ENGINE)
    except Exception:
        return 0


def play(home, away="none", size=5, seed=1, start="kickoff", seconds=20.0, until_goal=False, home_team=None, away_team=None,
         temperature=1.0, after_goal=1.5):
    """One clip: `home` (team 0, attacks right) against `away`, from a kickoff or a puzzle layout (Match.puzzle_layout(seed), the
    Live page's), for `seconds` or (until_goal) until `after_goal` s after the first goal. Cached; returns a Trace."""
    spec = {"v": 3, "home": _fingerprint(home), "away": _fingerprint(away), "size": size, "seed": seed, "start": start,
            "seconds": round(float(seconds), 2), "until_goal": bool(until_goal), "home_team": home_team, "away_team": away_team,
            "temperature": temperature, "after_goal": after_goal, "engine": _engine(), "kit": NET_KIT}
    key = hashlib.sha1(json.dumps(spec, sort_keys=True).encode()).hexdigest()[:16]
    path = os.path.join(CACHE, key + ".npz")
    if os.path.exists(path):
        return Trace.load(path)
    teams = []
    for brain, tid in ((home, home_team), (away, away_team)):
        if tid:
            teams.append(tid)
        elif brain.startswith("team:"):
            teams.append(brain[5:])
        else:
            teams.append(EMPTY_TEAM if brain == "none" else NET_KIT)
    if teams[0] == teams[1]:
        teams[1] = "cobalt" if teams[0] != "cobalt" else "owls"
    # the line-up of a team a net plays for only sets the seats: a team that cannot field this size lends its shirt only
    lineup = [t if (b.startswith("team:") or _fields(t, size)) else ("granite" if i == 0 else "arrows")
              for i, (t, b) in enumerate(zip(teams, (home, away)))]
    cfg = make_config(lineup[0], lineup[1], "arena", size, float(seconds) + 30.0, seed)
    cfg.nets = [None if b in ("none",) or b.startswith("team:") else _net_spec(b) for b in (home, away)]
    cfg.net_temperature = temperature
    m = new_match(cfg)
    if away == "none":
        for p in list(m.team_lists[1]):
            _ghost(m, p)
    if start == "puzzle":
        m.puzzle_layout(seed)
    tr = Tracer(m, clip=spec, brains=[home, away], kit_teams=teams)
    end = int(seconds * TICKS)
    goal_at = None
    while m.state != ENDED and m.tick < end:
        before = m.state
        tr.step()
        if until_goal and goal_at is None and before == PLAYING and m.state == GOAL:
            goal_at = m.tick
        if goal_at is not None and m.tick >= goal_at + int(after_goal * TICKS):
            break
    trace = tr.finish()
    trace.save(path)
    return trace


def rounds(home, away="none", size=5, seed=1, seconds=20.0, round_s=12.0, **kw):
    """Puzzle rounds one after the other (seed, seed+1, ...), each over at its first goal or after round_s seconds, until
    `seconds` of footage: what the Live page's puzzle mode shows. Returns [Trace]."""
    out, total, s = [], 0.0, seed
    while total < seconds - 0.05:
        t = play(home, away, size, s, "puzzle", min(round_s, seconds - total + 1.5), until_goal=True, **kw)
        out.append(t)
        total += (int(t.tick[-1]) - int(t.tick[0]) + 1) / TICKS
        s += 1
    return out


def first_goal(trace, team=None):
    for g in trace.meta.get("goals", []):
        if team is None or g["team"] == team:
            return int(g["tick"])
    return None


def find_seed(home, away, size=5, seed=1, start="kickoff", seconds=20.0, team=0, tries=40, **kw):
    """The first seed from `seed` on whose clip has a goal by `team` (as tools/capture/capture.mjs looks for a goal)."""
    for s in range(seed, seed + tries):
        t = play(home, away, size, s, start, seconds, **kw)
        if first_goal(t, team) is not None:
            return s
    return seed


# ------------------------------------------------------------ the user's recordings

def recordings():
    """Every recording of the user's play (local/recordings): [{file, teams, names, human_team, scores, won, size, rows,
    complete, started}] (the meta only, no footage)."""
    out = []
    for f in sorted(glob.glob(os.path.join(LOCAL, "recordings", "*.npz"))):
        try:
            with np.load(f, allow_pickle=False) as z:
                m = json.loads(str(z["meta"]))
        except (OSError, ValueError, KeyError):
            continue
        res = m.get("result") or {}
        sc = res.get("scores") or m.get("scores_at_save") or [0, 0]
        h = m.get("human_team")
        out.append({"file": f, "teams": [t["id"] for t in m.get("teams", [])], "names": [t.get("name", "") for t in m.get("teams", [])],
                    "human_team": h, "scores": sc, "won": h is not None and sc[h] > sc[1 - h], "size": len(m["players"]) // 2,
                    "rows": m.get("rows", 0), "complete": bool(m.get("complete")), "started": m.get("started", ""),
                    "setup": m.get("setup") or {}})
    return out


def pick_recording(pick):
    """A recording by name (pick["file"]: a file name in local/recordings) or by a rule: pick = {"won": true, "size": 5,
    "margin": 2, "index": -1 (the newest), "opponent": "<team name or id>"}."""
    recs = recordings()
    if pick.get("file"):
        for r in recs:
            if os.path.basename(r["file"]) == pick["file"]:
                return r
        return None
    sel = [r for r in recs if r["complete"] and r["human_team"] is not None and r["size"] == pick.get("size", 5)]
    if "won" in pick:
        sel = [r for r in sel if r["won"] == bool(pick["won"])]
    if pick.get("margin"):
        sel = [r for r in sel if r["scores"][r["human_team"]] - r["scores"][1 - r["human_team"]] >= pick["margin"]]
    if pick.get("opponent"):
        o = pick["opponent"].lower()
        sel = [r for r in sel if o in (r["teams"][1 - r["human_team"]].lower(), r["names"][1 - r["human_team"]].lower())]
    if not sel:
        return None
    i = int(pick.get("index", -1))
    return sel[max(-len(sel), min(i, len(sel) - 1))]


def recording_trace(rec):
    """The footage of a recording (soccer.metrics.trace.from_recording), with its kits and who the user controlled."""
    tr = from_recording(rec["file"])
    tr.meta["setup"] = rec.get("setup") or {}
    return tr
