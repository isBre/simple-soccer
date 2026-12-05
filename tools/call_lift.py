"""python3 tools/call_lift.py out_5v5/ckpt/<net>.json [matches]   (review 2026-11-29)

Per call: does a teammate making that call when a pass is kicked receive it more often than chance? Runs behaviour matches
(rl/evaluate.py) of one model against the rule teams and prints, for the model's team and the rule team, the lift of each call:
P(call | receiver of a completed pass) / P(call | any teammate at the pass kick). 1.0 = the call says nothing about who gets the ball."""
import json, sys
from multiprocessing import Pool
from rl import evaluate as ev
from soccer.core.public import ENDED, INTENTS
from soccer.game import new_match
from soccer.workers import watch_parent

def run(args):
    i, model = args
    m = new_match(ev.behaviour_cfg(i, {"model": model}, False))
    key, calls, prev_recv = [None, None], [{}, {}], {}
    at_kick = [{c: 0 for c in INTENTS} for _ in range(2)]
    at_recv = [{c: 0 for c in INTENTS} for _ in range(2)]
    while m.state != ENDED and m.tick < 60 * 120:
        m.step()
        if m.tick % 2:
            continue
        lt = m.last_touch
        for t in (0, 1):
            team = m.team_lists[t]
            if lt is not None and lt.team == t and m.last_touch_kicked and m.last_touch_kind == "pass" and (lt.uid, m.last_touch_tick) != key[t]:
                key[t] = (lt.uid, m.last_touch_tick)
                calls[t] = {p.uid: p.intent for p in team if p is not lt}
                for c in calls[t].values():
                    at_kick[t][c] += 1
            for p in team:
                got = p.ps.passes_received - prev_recv.get(p.uid, p.ps.passes_received)
                if got > 0 and p.uid in calls[t]:
                    at_recv[t][calls[t][p.uid]] += got
                prev_recv[p.uid] = p.ps.passes_received
    return at_kick, at_recv

if __name__ == "__main__":
    model, n = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 12
    with Pool(2, initializer=watch_parent) as pool:
        res = pool.map(run, [(i, model) for i in range(n)])
    out = {}
    for t, name in ((0, "net"), (1, "rules")):
        k = {c: sum(r[0][t][c] for r in res) for c in INTENTS}
        v = {c: sum(r[1][t][c] for r in res) for c in INTENTS}
        nk, nv = max(1, sum(k.values())), max(1, sum(v.values()))
        out[name] = {"receptions": nv, **{c: {"at_kick_pct": round(100 * k[c] / nk, 1), "of_receivers_pct": round(100 * v[c] / nv, 1),
                                                "lift": round((v[c] / nv) / (k[c] / nk), 2) if k[c] else None} for c in INTENTS}}
    print(json.dumps({"model": model.rsplit("/", 1)[-1], **out}))
