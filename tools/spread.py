"""How a player spreads out: a side of copies of it plays rule teams, and this measures the side's shape (user, 2026-12-10:
"i hate when they group and just try to push the ball in a small area ... ideally one should wait for a pass and the other stay
a bit back in the attack phase").

    python3 tools/spread.py fabricio_balogun haile_bui yusuf_demir [--size 3] [--matches 8] [--vs PLAYER] [--json]
    python3 tools/spread.py out_5v5/ckpt/dbg_x_u300.json      # a checkpoint's game model (.json) as a player

Per player (only while the ball is in play):
  mate_px     mean distance from each copy to its nearest teammate
  mate100     share of time a copy has a teammate within 100 px
  crowd       share of time 2+ of the side are within 120 px of the ball
  corner      share of time the ball is in a corner (150 x 110 px from the corner of the pitch)
  back        while the side has the ball (last touch): share of time its rearmost player other than the one nearest the ball is
              150-500 px behind the ball (the rl/env.py `w_back` condition)
  open        while one of the side is on the ball (within 45 px, last touch): share of time a teammate is 120-450 px from it
              with no opponent within 45 px of the passing lane (the `w_open` condition)
  on_ball     mean number of the side within 120 px of the ball
  cover       while the opponents have the ball (last touch): share of time one of the side other than its player nearest the
              ball is goal-side (nearer our goal than the ball, within 120 px of the line ball -> goal: the rl/env.py w_goalside test)
              and more than 100 px from the ball (a cover, not a second presser)
  passes      completed passes of the side per match; key: key passes per match
  assisted    share of the side's goals scored after a completed pass (the engine's assist)
  gf, ga      goals per match
  real        per match, the real events (soccer/metrics/live.py; `passes` / `key` above are the engine's counters, which call any
              touch of a teammate after a kick a pass): passes ok / lost, progressive, key passes, assists, interceptions, saves, clearances
--lineup A,B,C: one side with a player per seat (seat 0 at the goal) instead of copies: ids, best:<run> or .json; also prints per
seat the real events, its mean distance to our goal, the share of time it is inside the keeper zone (250 px of our goal), and the
share of our possession (last touch) it spends 100+ px ahead of the ball (an outlet).
--jobs N: matches in N processes.
--scaffold RULE_PLAYER: the side as the scaffold trains it (rl/env.py scaffold): our player nearest the ball is the player
measured, the others move as RULE_PLAYER; judges what a net learned with the training wheels on. W-D-L is printed too.
Opponents: the rule teams of data/teams in turn (their first `size` players), each match played with sides swapped; with
--vs PLAYER, copies of that player instead (e.g. the swarm leader: does a spread side beat it?).
Targets of a cooperative side (2026-12-13, from the rule dribblers' copies at 3v3: 314 px, crowd 10%, open 48%): crowd <= 25%,
mate_px >= 150, open >= 30%, cover >= 50%, assisted >= 30%."""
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


def _player(db, pid):
    """A player id, or the path of a net's game model (.json): a net player made for this measurement."""
    if pid.endswith(".json") and pid not in db.players:
        from soccer.game.players import PlayerDef
        stem = os.path.splitext(os.path.basename(pid))[0]
        db.players[pid] = PlayerDef({"id": pid, "name": stem, "kind": "net", "model": os.path.abspath(pid)}, ROOT)
    return db.players[pid]


def _resolve(pid):
    """best:<run> -> that run's best game model."""
    if pid.startswith("best:"):
        from soccer.paths import CKPT
        return os.path.join(CKPT, "x_%s_best.json" % pid[5:])
    return pid


def _side(db, Team, pid):
    if "," in pid:                                  # --lineup: a player per seat
        ps = [_player(db, _resolve(x.strip())) for x in pid.split(",")]
        t = Team({"id": "lineup", "name": "line-up", "lineup": [p.id for p in ps]})
        t.players = ps
        return t
    p = _player(db, _resolve(pid))
    t = Team({"id": "spread_" + os.path.basename(pid), "name": p.name, "lineup": [p.id]})
    t.players = [p]
    return t


class _Scaffold:
    """--scaffold: the measured brain plays the seat while it is our player nearest the ball, the rule brain otherwise (the rule
    brain is asked every decision, so its own timers and memory run as in a match)."""
    batch = None

    def __init__(self, own, rule):
        self.own, self.rule = own, rule

    def decide(self, view, me):
        bp = view.ball.pos
        near = min(view.team_lists[me.team], key=lambda b: abs(b.pos - bp))
        r = self.rule.decide(view, me)
        return self.own.decide(view, me) if near.uid == me.uid else r


REAL = ("pass_ok", "prog", "pass_fail", "key_pass", "assist", "intercept", "save", "clear")


def _part(job):
    return _play(*job)


def measure(player_id, size=3, matches=8, seed=1, vs="", scaffold="", jobs=1):
    if jobs > 1 and matches > 1:
        import multiprocessing as mp
        with mp.get_context("spawn").Pool(min(jobs, matches)) as pool:
            parts = pool.map(_part, [(player_id, size, [i], seed, vs, scaffold) for i in range(matches)], chunksize=1)
    else:
        parts = [_play(player_id, size, range(matches), seed, vs, scaffold)]
    acc = {k: sum(p[k] for p in parts) for k in parts[0]}
    return _summary(acc, player_id, size, matches, vs, scaffold)


def _play(player_id, size, idxs, seed, vs, scaffold):
    from soccer.game import MatchConfig, new_match
    from soccer.game.setup import database
    from soccer.game.teams import Team
    from soccer.core.public import ENDED, PLAYING
    from soccer.metrics.live import Live
    db = database()
    rule_teams = [_side(db, Team, vs)] if vs else sorted(
        (t for t in db.teams.values() if t.can_play(size) and t.kinds() == ["rules"] and not t.custom), key=lambda t: t.id)
    if not rule_teams:
        raise SystemExit("no rule teams")
    side = _side(db, Team, player_id)
    pd = db.pitches["arena"]
    sdef = _player(db, scaffold) if scaffold else None
    acc = {k: 0.0 for k in ("w", "d", "l", "ticks", "mate", "mate100", "crowd", "corner", "att", "back", "carry", "open", "gf", "ga", "on_ball",
                            "def", "cover", "passes", "key", "goals", "assists")}
    acc.update({"real_" + k: 0 for k in REAL})
    for q in range(size):
        acc.update({"s%d_%s" % (q, k): 0.0 for k in REAL + ("goal_px", "home", "ball_px", "goals", "ahead")})
    for i in idxs:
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
        if sdef is not None:
            from soccer.ai import rules
            for p in ours:
                p.brain, p.batch = _Scaffold(p.brain, rules.make(sdef, p.brain_seed)), None
        ad = m.attack_dir(us)
        live, seat = Live(m), {p.uid: q for q, p in enumerate(ours)}
        og = complex(-pd.half_w * ad, 0.0)
        while m.state != ENDED and m.tick < 90 * 60 * 4:
            before = m.state
            m.step()
            live.after(before)
            for kind, uid, v in live.take():
                if uid in seat and kind in REAL:
                    for k in (kind,) + (("prog",) if kind == "pass_ok" and v else ()):
                        acc["real_" + k] += 1
                        acc["s%d_%s" % (seat[uid], k)] += 1
            if m.state != PLAYING:
                continue
            for q, p in enumerate(ours):
                dg = abs(p.pos - og)
                acc["s%d_goal_px" % q] += dg
                acc["s%d_home" % q] += dg <= 250.0
                acc["s%d_ball_px" % q] += abs(p.pos - m.ball.pos)
            bp = m.ball.pos
            acc["ticks"] += 1
            for p in ours:
                d = min(abs(p.pos - q.pos) for q in ours if q is not p)
                acc["mate"] += d / size
                acc["mate100"] += (d < 100) / size
            nb = sum(abs(p.pos - bp) < 120 for p in ours)
            acc["crowd"] += nb >= 2
            acc["on_ball"] += nb
            acc["corner"] += abs(bp.real) > pd.half_w - 150 and abs(bp.imag) > pd.half_h - 110
            lt = m.last_touch
            if lt is not None and lt in theirs:             # they have the ball: does one of ours (not the nearest) cover?
                acc["def"] += 1
                near = min(ours, key=lambda b: abs(b.pos - bp))
                db_ = abs(bp - og)
                acc["cover"] += any(abs(b.pos - og) < db_ and _seg(b.pos, bp, og) < 120 and abs(b.pos - bp) > 100
                                    for b in ours if b is not near)
            if lt is not None and lt in ours:
                acc["att"] += 1
                for q, p in enumerate(ours):
                    acc["s%d_ahead" % q] += (p.pos.real - bp.real) * ad >= 100
                near = min(ours, key=lambda b: abs(b.pos - bp))
                rear = min((b for b in ours if b is not near), key=lambda b: b.pos.real * ad)
                acc["back"] += 150 <= (bp.real - rear.pos.real) * ad <= 500
                if abs(lt.pos - bp) < 45:
                    acc["carry"] += 1
                    acc["open"] += any(120 <= abs(q.pos - lt.pos) <= 450 and all(_seg(o.pos, lt.pos, q.pos) >= 45 for o in theirs)
                                       for q in ours if q is not lt)
        s = m.scores
        acc["passes"] += sum(p.ps.passes_ok for p in ours)
        acc["key"] += sum(p.ps.key_passes for p in ours)
        acc["goals"] += sum(p.ps.goals for p in ours)
        acc["assists"] += sum(p.ps.assists for p in ours)
        acc["gf"] += s[us]
        acc["ga"] += s[1 - us]
        acc["w" if s[us] > s[1 - us] else "d" if s[us] == s[1 - us] else "l"] += 1
        for q, p in enumerate(ours):
            acc["s%d_goals" % q] += p.ps.goals
    return acc


def _summary(acc, player_id, size, matches, vs, scaffold):
    t = max(acc["ticks"], 1)
    return {"player": player_id, "matches": matches, "mate_px": round(acc["mate"] / t), "mate100": round(acc["mate100"] / t, 2),
            "crowd": round(acc["crowd"] / t, 2), "corner": round(acc["corner"] / t, 2),
            "back": round(acc["back"] / max(acc["att"], 1), 2), "open": round(acc["open"] / max(acc["carry"], 1), 2),
            "on_ball": round(acc["on_ball"] / t, 2), "cover": round(acc["cover"] / max(acc["def"], 1), 2),
            "passes": round(acc["passes"] / matches, 1), "key": round(acc["key"] / matches, 2),
            "assisted": round(acc["assists"] / max(acc["goals"], 1), 2),
            "gf": round(acc["gf"] / matches, 2), "ga": round(acc["ga"] / matches, 2),
            "wdl": "%d-%d-%d" % (acc["w"], acc["d"], acc["l"]), "real": {k: round(acc["real_" + k] / matches, 2) for k in REAL},
            "seats": [{**{k: round(acc["s%d_%s" % (q, k)] / matches, 2) for k in REAL + ("goals",)},
                       **{k: round(acc["s%d_%s" % (q, k)] / t) for k in ("goal_px", "ball_px")}, "home": round(acc["s%d_home" % q] / t, 2),
                       "ahead": round(acc["s%d_ahead" % q] / max(acc["att"], 1), 2)}
                      for q in range(size)], **({"vs": vs} if vs else {}), **({"scaffold": scaffold} if scaffold else {})}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("players", nargs="*", help="player ids (data/players, local/players)")
    ap.add_argument("--size", type=int, default=3)
    ap.add_argument("--matches", type=int, default=8)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--vs", default="", help="a player id: copies of it are the opponents instead of the rule teams")
    ap.add_argument("--scaffold", default="", help="a rule player id: our players not nearest the ball move as it (the training wheels)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--lineup", action="append", default=[], help="a side with a player per seat: A,B,C (may be given several times)")
    ap.add_argument("--jobs", type=int, default=1, help="processes")
    a = ap.parse_args()
    for pid in a.players + a.lineup:
        r = measure(pid, a.size, a.matches, a.seed, a.vs, a.scaffold, a.jobs)
        print(json.dumps(r) if a.json else
              "%-22s mate %4d px  crowd %3.0f%%  on ball %.1f  open %3.0f%%  cover %3.0f%%  back %3.0f%%  corner %3.0f%%  "
              "passes %4.1f  key %.2f  assisted %3.0f%%  gf %.2f ga %.2f  W-D-L %s"
              % (pid, r["mate_px"], 100 * r["crowd"], r["on_ball"], 100 * r["open"], 100 * r["cover"], 100 * r["back"],
                 100 * r["corner"], r["passes"], r["key"], 100 * r["assisted"], r["gf"], r["ga"], r["wdl"]), flush=True)
        if not a.json:
            line = lambda d: "  ".join("%s %.2f" % (k, d[k]) for k in REAL)
            print("    real: " + line(r["real"]), flush=True)
            for q, d in enumerate(r["seats"] if pid in a.lineup else []):
                print("    seat %d: goals %.2f  %s  | to our goal %d px, to the ball %d px, home %.0f%%, ahead %.0f%%" % (
                    q, d["goals"], line(d), d["goal_px"], d["ball_px"], 100 * d["home"], 100 * d["ahead"]), flush=True)


if __name__ == "__main__":
    main()
