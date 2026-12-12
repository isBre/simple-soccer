"""How far the ratings are from settled, and roughly how long the rest takes (the Lab's Ranking page, `python3 -m elo status`).

Per size and per scale (players from pickups, squads and teams from their own matches), how many entries are placed and how many
matches the rest still need, and the time that takes at the pace of the latest rounds on this machine:
  players  placed once the 95% interval is within PLAYER_CI. A player's interval shrinks like games^-b, b fitted over the size's
           players (shrink(): 0.5 for independent games, ~0.4 measured), and a pickup's seats go to players in proportion to se
           squared (schedule.pickup_batch): the pickups still needed are simulated with both, so the slow tail (seats going to
           players already placed) is counted.
  squads   placed after SQUAD_GAMES games (a run's squad's placement, api.squad_of); teams after PLACEMENT games (model.fit_teams).
           Each match gives two entries a game.
The pace: seconds per match of each size and table (pickups / squad and team matches): the latest matches' active time over their
number (gaps over GAP_S are idle time, not play; the pauses between rounds count); with no recent matches of a kind, that size's
pickup pace stands in. The
estimate is only as good as that pace: whoever plays next (an init with 6 workers, the background rounds with 2 when the machine is
idle) sets the real one."""
import datetime as _dt
import math
import re
import statistics
import subprocess

from . import PLACEMENT, PLAYER_CI, SIZES, SQUAD_GAMES, db, roster

GAP_S = 120.0          # a longer gap between two stored matches is idle time, not play
PACE_MATCHES = 1500    # the latest matches of a kind and size a pace is measured over
PACE_DEFAULT = {1: 0.05, 2: 0.1, 3: 0.12, 4: 0.15, 5: 0.2}    # s per match when nothing was ever played (6 workers, compiled)
SIM_STEPS = 4000       # cap of the pickup simulation's steps
SHRINK_MIN = 0.3       # the slowest shrink of a half interval with games that is believed (shrink())


def _ts(t):
    return _dt.datetime.fromisoformat(t)


def pace(conn, hours=24):
    """{("pickup" | "squad" | "team", size): (seconds per match, matches measured, iso time of the latest match)} from the latest
    stored matches: their active time over their number. A gap between two stored matches counts for the later one's kind and size
    when it is at most GAP_S (longer: idle), so the pause between rounds (the fits, a new pool) is in the pace."""
    out = {}
    for table, kinds in (("pickups", ("pickup",)), ("results", ("squad", "team"))):
        rows = conn.execute("SELECT t, size, count(*) AS n, max(a LIKE 'squad:%%') AS sq FROM %s WHERE t >= ? GROUP BY t, size ORDER BY t"
                            % table, ((_dt.datetime.now() - _dt.timedelta(hours=hours)).strftime("%Y-%m-%dT%H:%M:%S"),)).fetchall()
        seen, last = {}, {}
        for prev, r in zip(rows, rows[1:]):
            kind = kinds[0] if table == "pickups" else ("squad" if r["sq"] else "team")
            last[(kind, r["size"])] = r["t"]
            g = (_ts(r["t"]) - _ts(prev["t"])).total_seconds()
            if 0 <= g <= GAP_S:
                seen.setdefault((kind, r["size"]), []).append((g, r["n"]))
        for k, v in seen.items():
            used, m = [], 0
            for g, n in reversed(v):                       # the latest PACE_MATCHES matches
                used.append(g)
                m += n
                if m >= PACE_MATCHES:
                    break
            if sum(used) > 0:
                out[k] = (sum(used) / m, m, last.get(k))
    return out


def last_match(conn):
    """(iso time, "pickup" | "squad" | "team", size) of the latest stored match, or None."""
    best = None
    for table in ("pickups", "results"):
        r = conn.execute("SELECT t, size, a FROM %s ORDER BY id DESC LIMIT 1" % table).fetchone()
        if r and (best is None or r["t"] > best[0]):
            best = (r["t"], "pickup" if table == "pickups" else "squad" if r["a"].startswith("squad:") else "team", r["size"])
    return best


def shrink(rat, ids):
    """How fast the half interval shrinks with games at this size: b in half ~ games^-b, the slope over the players (log half
    against log games), within [SHRINK_MIN, 0.5]. 0.5 would be independent games; measured 2026-12-12 with near-level pickups:
    0.38 (1v1) to 0.48 (5v5), each player's rating leaning on the others' at once."""
    pts = [(math.log(rat[i]["games"]), math.log(1.96 * rat[i]["se"])) for i in ids if rat[i]["games"] > 0 and rat[i]["se"] > 0]
    if len(pts) < 5:
        return 0.5
    mx = sum(p[0] for p in pts) / len(pts)
    my = sum(p[1] for p in pts) / len(pts)
    vx = sum((x - mx) ** 2 for x, _ in pts)
    if vx < 1e-9:
        return 0.5
    b = -sum((x - mx) * (y - my) for x, y in pts) / vx
    return min(0.5, max(SHRINK_MIN, b))


def pickups_needed(rat, ids, size, ci=PLAYER_CI):
    """Pickups until every player of `ids` is within ±ci (rat: {id: rating}): simulated in steps, seats shared in proportion to
    se squared, each player's half interval = its constant / games^b (b: shrink())."""
    b = shrink(rat, ids)
    games = [max(0, rat[i]["games"]) for i in ids]
    half = [1.96 * rat[i]["se"] for i in ids]
    known = [h * g ** b for h, g in zip(half, games) if g > 0]
    c0 = statistics.median(known) if known else ci * (4 * size * size) ** b
    c = [h * g ** b if g > 0 else c0 for h, g in zip(half, games)]
    g = [float(x) if x > 0 else 0.5 for x in games]
    seats = 2 * size
    n = len(ids)
    step = max(1, n // (4 * seats)) if n else 1           # pickups per step: about a quarter of a seat per player
    done = 0
    for _ in range(SIM_STEPS):
        h = [ci_ / x ** b for ci_, x in zip(c, g)]
        if not any(v > ci for v in h):
            return done, False
        w = [v * v for v in h]
        tw = sum(w)
        add = step * seats
        g = [x + add * wi / tw for x, wi in zip(g, w)]
        done += step
    return done, True                                         # capped: more than this


def progress(conn=None, ros=None):
    """{"cells": [{kind, size, entries, placed, left, matches, seconds, pace, paced, median}], "seconds": total, "last": the latest match}:
    every (scale, size) that has entries. matches: still to play; seconds: at the pace (s per match, `paced` False when another
    size's or kind's pace stood in); median: the median 95% half interval (players) or games (squads, teams)."""
    from . import api
    own = conn is None
    conn = conn or db.connect()
    try:
        ros = ros or roster.get()
        pc = pace(conn)
        cells = []
        for s in SIZES:
            r = api.ratings(s, None, ros)                     # its own connection: a server may serve the last fit at once (stale)
            for kind in ("pickup", "squad", "team"):
                ids = list(ros.group_at(s, kind))
                if not ids:
                    continue
                rat = [r.rat[i] for i in ids]
                if kind == "pickup":
                    left = sum(1 for v in rat if 1.96 * v["se"] > PLAYER_CI)
                    matches, capped = pickups_needed(r.rat, ids, s) if left else (0, False)
                    med = statistics.median(1.96 * v["se"] for v in rat)
                else:
                    target = SQUAD_GAMES if kind == "squad" else PLACEMENT
                    left = sum(1 for v in rat if v["games"] < target)
                    matches = math.ceil(sum(max(0, target - v["games"]) for v in rat) / 2) if len(ids) >= 2 else 0
                    capped = False
                    med = statistics.median(v["games"] for v in rat)
                own_pace = pc.get((kind, s))
                spm = own_pace or pc.get(("pickup", s))
                spm = spm[0] if spm else PACE_DEFAULT[s]
                cells.append({"kind": kind, "size": s, "entries": len(ids), "placed": len(ids) - left, "left": left,
                              "matches": matches, "capped": capped, "pace": round(spm, 4), "paced": bool(own_pace),
                              "seconds": round(matches * spm), "median": round(med, 1),
                              "target": PLAYER_CI if kind == "pickup" else SQUAD_GAMES if kind == "squad" else PLACEMENT})
        lm = last_match(conn)
        return {"cells": cells, "seconds": sum(c["seconds"] for c in cells),
                "last": {"t": lm[0], "kind": lm[1], "size": lm[2]} if lm else None,
                "player_ci": PLAYER_CI, "squad_games": SQUAD_GAMES, "placement": PLACEMENT}
    finally:
        if own:
            conn.close()


def _etime(v):
    """ps etime ([[dd-]hh:]mm:ss) in seconds."""
    d, _, rest = v.rpartition("-")
    parts = [int(x) for x in rest.split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    return (int(d) if d else 0) * 86400 + parts[0] * 3600 + parts[1] * 60 + parts[2]


def setups():
    """The ratings setups running on this machine (`python3 -m elo init`, or elo.api.init called from a script): [{pid, seconds,
    workers, ci, team_games}] (a setting it was not given is None: the default)."""
    try:
        out = subprocess.run(["ps", "-Ao", "pid=,etime=,command="], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    found = []
    for line in out.splitlines():
        m = re.match(r"\s*(\d+)\s+(\S+)\s+(.*)", line)
        if not m:
            continue
        cmd = m.group(3)
        if not ("api.init(" in cmd or re.search(r"-m elo init\b", cmd)) or cmd.startswith(("caffeinate", "/bin/", "bash", "zsh", "sh ")):
            continue
        num = lambda k, flag: (re.search(r"%s=([\d.]+)" % k, cmd) or re.search(r"--%s[ =]([\d.]+)" % flag, cmd))
        val = lambda k, flag: float(num(k, flag).group(1)) if num(k, flag) else None
        found.append({"pid": int(m.group(1)), "seconds": _etime(m.group(2)), "workers": val("workers", "workers"),
                      "ci": val("ci", "ci"), "team_games": val("team_games", "team-games")})
    return found
