"""The numbers the video shows (docs/video.md), read-only from this machine's lab: the estimated Elo of a run's checkpoints
during training (local/lab.db, table estimates) and the ratings of players and teams (local/elo.db, the newest history row
of each size). Both databases are opened immutable: the video never writes to them.

Player Elo and team Elo are separate scales (AGENTS.md "Judge correctly" 2); an estimate during training is on the scale of
its own team size and protocol, not the final rating."""
import functools
import glob
import json
import os
import re
import sqlite3

from sim import LOCAL, REPO, net_file


def _rows(db, sql, args=()):
    p = os.path.join(LOCAL, db)
    if not os.path.exists(p):
        return []
    con = sqlite3.connect("file:%s?immutable=1" % p, uri=True)
    try:
        return con.execute(sql, args).fetchall()
    except sqlite3.Error:
        return []
    finally:
        con.close()


@functools.lru_cache(maxsize=None)
def estimates(run):
    """[(update, elo, lo, hi, size, protocol)] of a run (without the x_ prefix), by update."""
    return _rows("lab.db", 'SELECT "update", elo, lo, hi, size, protocol FROM estimates WHERE run = ? ORDER BY "update"', (run,))


@functools.lru_cache(maxsize=None)
def ratings(size):
    """{"player:<id>" | "team:<id>": elo} of the newest ratings snapshot of a size."""
    r = _rows("elo.db", "SELECT elo FROM history WHERE size = ? ORDER BY t DESC LIMIT 1", (size,))
    return json.loads(r[0][0]) if r else {}


@functools.lru_cache(maxsize=None)
def players():
    """{net file name: (player id, name)} of every net player (committed and this machine's)."""
    out = {}
    for f in glob.glob(os.path.join(REPO, "data", "players", "nets", "*.json")) + glob.glob(os.path.join(LOCAL, "players", "nets", "*.json")):
        try:
            with open(f) as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        if d.get("model"):
            out.setdefault(os.path.basename(d["model"]), (d["id"], d.get("name", d["id"])))
    return out


@functools.lru_cache(maxsize=None)
def team_name(team_id):
    try:
        with open(os.path.join(REPO, "data", "teams", team_id + ".json")) as f:
            return json.load(f).get("name", team_id)
    except OSError:
        return team_id


def player_of(brain):
    """(id, name) of the player a net brain is, or None."""
    p = net_file(brain)
    return players().get(os.path.basename(p)) if p and not brain.startswith("random:") else None


_CKPT = re.compile(r"^x_(.+)_u(\d+)$")


def describe(brain, size=5):
    """What is known of a brain's strength: {"elo", "lo"?, "hi"?, "what": "player Elo" | "team Elo" | "estimated Elo",
    "size", "update"?, "player"?} or {} (a random net, a net never rated)."""
    if brain.startswith("random:"):
        return {"update": 0}
    if brain.startswith("team:"):
        e = ratings(size).get("team:" + brain[5:])
        return {"elo": e, "what": "team Elo", "size": size} if e is not None else {}
    name = brain.split(":", 1)[1] if ":" in brain else brain
    if brain.startswith("best:"):
        name = "x_%s_best" % name
    m = _CKPT.match(name)
    if m:
        run, upd = m.group(1), int(m.group(2))
        for u, elo, lo, hi, sz, _ in estimates(run):
            if u == upd:
                return {"elo": elo, "lo": lo, "hi": hi, "what": "estimated Elo", "size": sz, "update": upd}
        return {"update": upd}
    pl = player_of(brain)
    if pl:
        for s in (size, 5, 4, 3, 2, 1):
            e = ratings(s).get("player:" + pl[0])
            if e is not None:
                return {"elo": e, "what": "player Elo", "size": s, "player": pl[1]}
        return {"player": pl[1]}
    return {}


def elo_badge(info):
    """A short badge text: "Elo 1222 · 1v1" (or "" when nothing is known)."""
    if info.get("elo") is None:
        return ""
    s = info.get("size", 5)
    kind = {"team Elo": "Team Elo", "estimated Elo": "Elo (est.)"}.get(info.get("what"), "Elo")
    return "%s %d · %dv%d" % (kind, round(info["elo"]), s, s)
