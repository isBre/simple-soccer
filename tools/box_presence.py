"""Box presence: while a side has the ball wide in the final third (ball beyond a third of the half towards the goal it attacks
and further than 160 px from the middle line), how often a teammate other than the one nearest the ball stands in front of goal
(within 220 px of the goal line, inside the goal's width), and the median distance of the nearest such teammate to the goal.
Each side (5 player ids, copies allowed) plays N 90 s matches against a side of average rule players (about 1500-1550), home and
away in turn. The measurement behind --w_box (docs/rewards.md; user, 2026-12-07: nobody waits in the centre for the tap-in).

  python3 tools/box_presence.py '{"crit_k05 x5": "zakaria_buchanan,zakaria_buchanan,...", "mid rules": "yusuf_demir,..."}' 8

Players are read from the lab home's data (every run's player)."""
import json
import multiprocessing as mp
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
HW, HH, GH = 640.0, 300.0, 115.0
OPP = "joaquin_serra,kasper_toure,cian_gruber,edin_lindgren,xavi_vasquez"

def play(job):
    ids, seed, home = job
    from elo import DURATION, MAX_TICKS, PITCH
    from elo.play import _team
    from elo.roster import side_spec
    from soccer.core.public import ENDED
    from soccer.game import MatchConfig, new_match
    from soccer.game.players import PlayerDef
    from soccer.game.teams import Team
    from soccer.game.setup import database
    from soccer.metrics.trace import Tracer
    import runpy
    lab_home = runpy.run_path(os.path.join(ROOT, "lab", "home.py"), run_name="home")["main_checkout"](ROOT)
    from soccer.game.data import Database
    db = Database(root=lab_home, my_teams=False)
    sa = side_spec("a", [{"id": i} for i in ids.split(",")]); sb = side_spec("b", [{"id": i} for i in OPP.split(",")])
    c = MatchConfig(); c.pitch = db.pitches[PITCH]
    t = [_team(sa, db, PlayerDef, Team), _team(sb, db, PlayerDef, Team)]
    c.teams = t if home == 0 else t[::-1]
    c.team_size = 5; c.duration = DURATION; c.match_seed = seed
    m = new_match(c); tr = Tracer(m)
    while m.state != ENDED and m.tick < MAX_TICKS:
        tr.step()
    T = tr.finish()
    side = home                        # our team index in the match
    B = T.bodies; team = T.team; tick = T.tick
    touch = T.touches
    # last touch team per row
    last = np.full(len(tick), -1); j = 0; cur = -1
    for r, tk in enumerate(tick):
        while j < len(touch) and touch[j, 0] <= tk:
            cur = team[touch[j, 1]]; j += 1
        last[r] = cur
    sgn = 1.0 if side == 0 else -1.0
    ours = np.where(team == side)[0]
    play_ = T.state == 0
    bx, by = B[:, -1, 0] * sgn, B[:, -1, 1]
    px, py = B[:, ours, 0] * sgn, B[:, ours, 1]
    d2b = np.hypot(px - bx[:, None], py - by[:, None])
    near = d2b.argmin(1)
    cand = np.ones_like(px, bool); cand[np.arange(len(px)), near] = False
    central = (px > HW - 220) & (np.abs(py) < GH) & cand
    wide = play_ & (last == side) & (bx > HW / 3) & (np.abs(by) > 160)
    dgoal = np.where(cand, np.hypot(HW - px, py), 1e9).min(1)
    # opponents' view: same for the opponent side (rule side) for reference
    sc = list(m.scores)
    return dict(rows=int(wide.sum()), box=int((central.any(1) & wide).sum()), dgoal=float(np.median(dgoal[wide])) if wide.any() else None,
                poss=int((play_ & (last == side)).sum()), play=int(play_.sum()), gf=sc[side], ga=sc[1 - side])

if __name__ == "__main__":
    sides = json.loads(sys.argv[1]); n = int(sys.argv[2])
    jobs = [(ids, 1000 + k, k % 2, name) for name, ids in sides.items() for k in range(n)]
    with mp.Pool(3) as p:
        res = p.map(play, [j[:3] for j in jobs])
    out = {}
    for j, r in zip(jobs, res):
        out.setdefault(j[3], []).append(r)
    for name, rs in out.items():
        rows = sum(r["rows"] for r in rs); box = sum(r["box"] for r in rs)
        print(f"{name:14} wide-final-third rows {rows:6} ({rows/sum(r['poss'] for r in rs):.1%} of possession)  someone central {box/max(rows,1):.1%}  median nearest-mate-to-goal {np.median([r['dgoal'] for r in rs if r['dgoal']]):.0f} px  goals {sum(r['gf'] for r in rs)}-{sum(r['ga'] for r in rs)}")
