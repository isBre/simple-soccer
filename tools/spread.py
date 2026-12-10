"""How a player spreads out: a side of copies of it plays rule teams, and this measures the side's shape (user, 2026-12-10:
"i hate when they group and just try to push the ball in a small area ... ideally one should wait for a pass and the other stay
a bit back in the attack phase").

    python3 tools/spread.py fabricio_balogun haile_bui yusuf_demir [--size 3] [--matches 8] [--json]

Per player (only while the ball is in play):
  mate_px     mean distance from each copy to its nearest teammate
  mate100     share of time a copy has a teammate within 100 px
  crowd       share of time 2+ of the side are within 120 px of the ball
  corner      share of time the ball is in a corner (150 x 110 px from the corner of the pitch)
  back        while the side has the ball (last touch): share of time its rearmost player other than the one nearest the ball is
              150-500 px behind the ball (the rl/env.py `w_back` condition)
  open        while one of the side is on the ball (within 45 px, last touch): share of time a teammate is 120-450 px from it
              with no opponent within 45 px of the passing lane (the `w_open` condition)
  gf, ga      goals per match
Opponents: the rule teams of data/teams in turn (their first `size` players), each match played with sides swapped."""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _seg(p, a, b):
    ab = b - a
    l2 = ab.real * ab.real + ab.imag * ab.imag
    if l2 == 0:
        return abs(p - a)
    t = ((p - a).real * ab.real + (p - a).imag * ab.imag) / l2
    t = min(max(t, 0.0), 1.0)
    return abs(p - (a + ab * t))


def measure(player_id, size=3, matches=8, seed=1):
    from soccer.game import MatchConfig, new_match
    from soccer.game.setup import database
    from soccer.game.teams import Team
    from soccer.core.public import ENDED, PLAYING
    db = database()
    me = db.players[player_id]
    rule_teams = sorted((t for t in db.teams.values() if t.can_play(size) and t.kinds() == ["rules"] and not t.custom),
                        key=lambda t: t.id)
    if not rule_teams:
        raise SystemExit("no rule teams")
    side = Team({"id": "spread_" + player_id, "name": me.name, "lineup": [me.id]})
    side.players = [me]
    pd = db.pitches["arena"]
    acc = {k: 0.0 for k in ("ticks", "mate", "mate100", "crowd", "corner", "att", "back", "carry", "open", "gf", "ga")}
    for i in range(matches):
        opp = rule_teams[(seed + i) % len(rule_teams)]
        us = i % 2                                  # the side of the copies
        c = MatchConfig()
        c.pitch = pd
        c.teams = [side, opp] if us == 0 else [opp, side]
        c.team_size = size
        c.duration = 90.0
        c.match_seed = seed * 1000 + i
        m = new_match(c)
        ours, theirs = m.team_lists[us], m.team_lists[1 - us]
        ad = m.attack_dir(us)
        while m.state != ENDED and m.tick < 90 * 60 * 4:
            m.step()
            if m.state != PLAYING:
                continue
            bp = m.ball.pos
            acc["ticks"] += 1
            for p in ours:
                d = min(abs(p.pos - q.pos) for q in ours if q is not p)
                acc["mate"] += d / size
                acc["mate100"] += (d < 100) / size
            acc["crowd"] += sum(abs(p.pos - bp) < 120 for p in ours) >= 2
            acc["corner"] += abs(bp.real) > pd.half_w - 150 and abs(bp.imag) > pd.half_h - 110
            lt = m.last_touch
            if lt is not None and lt in ours:
                acc["att"] += 1
                near = min(ours, key=lambda b: abs(b.pos - bp))
                rear = min((b for b in ours if b is not near), key=lambda b: b.pos.real * ad)
                acc["back"] += 150 <= (bp.real - rear.pos.real) * ad <= 500
                if abs(lt.pos - bp) < 45:
                    acc["carry"] += 1
                    acc["open"] += any(120 <= abs(q.pos - lt.pos) <= 450 and all(_seg(o.pos, lt.pos, q.pos) >= 45 for o in theirs)
                                       for q in ours if q is not lt)
        s = m.scores
        acc["gf"] += s[us]
        acc["ga"] += s[1 - us]
    t = max(acc["ticks"], 1)
    return {"player": player_id, "matches": matches, "mate_px": round(acc["mate"] / t), "mate100": round(acc["mate100"] / t, 2),
            "crowd": round(acc["crowd"] / t, 2), "corner": round(acc["corner"] / t, 2),
            "back": round(acc["back"] / max(acc["att"], 1), 2), "open": round(acc["open"] / max(acc["carry"], 1), 2),
            "gf": round(acc["gf"] / matches, 2), "ga": round(acc["ga"] / matches, 2)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("players", nargs="+", help="player ids (data/players, local/players)")
    ap.add_argument("--size", type=int, default=3)
    ap.add_argument("--matches", type=int, default=8)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    for pid in a.players:
        r = measure(pid, a.size, a.matches, a.seed)
        print(json.dumps(r) if a.json else
              "%-22s mate %4d px  mate<100 %3.0f%%  crowd %3.0f%%  corner %3.0f%%  back %3.0f%%  open %3.0f%%  gf %.2f ga %.2f"
              % (pid, r["mate_px"], 100 * r["mate100"], 100 * r["crowd"], 100 * r["corner"], 100 * r["back"], 100 * r["open"],
                 r["gf"], r["ga"]), flush=True)


if __name__ == "__main__":
    main()
