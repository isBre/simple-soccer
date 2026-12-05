"""Speed of the match core: fixed matches (sim ticks/s, median of --repeat runs) and the RL training environment (steps/s, rule
opponents). A speed-up of the engine or the bots must leave play identical: --save writes every match's fingerprint (final score
and a hash of every body's position each tick), --check compares against it (exit 1 when anything moved).

  python3 tools/bench.py [--repeat 3] [--save FILE | --check FILE] [--no-env]"""
import argparse
import hashlib
import json
import os
import random
import statistics
import struct
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from soccer.core.public import ENDED                     # noqa: E402
from soccer.game import make_config, new_match           # noqa: E402

MAX_TICKS = 90 * 60 * 4
# (label, home, away, size, seconds, seed, net model for the home side or None)
MATCHES = [
    ("rules 5v5", "aurora", "cobalt", 5, 90.0, 101, None),
    ("rules 5v5 b", "granite", "tide", 5, 90.0, 102, None),
    ("rules 3v3", "aurora", "granite", 3, 90.0, 103, None),
    ("rules 1v1", "cobalt", "tide", 1, 90.0, 104, None),
    ("net 5v5", "arrows", "aurora", 5, 90.0, 105, "models/jit8_best.json"),
]


def build(home, away, size, secs, seed, net):
    c = make_config(home, away, "arena", size, secs, seed)
    if net:
        c.nets[0] = {"model": os.path.join(ROOT, net)}
    return new_match(c)


def play(m, h=None):
    pack = struct.Struct("<dd").pack
    while m.state != ENDED and m.tick < MAX_TICKS:
        m.step()
        if h is not None:
            for p in m.players:
                h.update(pack(p.pos.real, p.pos.imag))
            h.update(pack(m.ball.pos.real, m.ball.pos.imag))
    return m


def fingerprint(spec):
    h = hashlib.blake2b(digest_size=12)
    m = play(build(*spec[1:]), h)
    return {"ticks": m.tick, "score": list(m.scores), "hash": h.hexdigest()}


def env_speed(n=2000):
    from rl.env import RLEnv
    e = RLEnv()
    e.configure({"pitch": "arena", "size": 5, "n_active": 5, "with_keeper": True, "opp": "aurora,cobalt,granite", "match_mode": True,
                 "duration": 90.0, "obs": "team", "seed": 3, "own_team": "owls"})
    e.reset()
    rng = random.Random(5)
    t0 = time.time()
    for _ in range(n):
        r = e.step([x for _ in range(5) for x in (rng.randrange(9), int(rng.random() < 0.2))])
        e.observe()
        if r[1]:
            e.reset()
    return n / (time.time() - t0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=3, help="timed runs per match (the median is shown)")
    ap.add_argument("--save", help="write the fingerprints to this file")
    ap.add_argument("--check", help="compare the fingerprints with this file")
    ap.add_argument("--no-env", action="store_true", help="skip the training environment")
    a = ap.parse_args()
    prints, total_t, total_ticks = {}, 0.0, 0
    for spec in MATCHES:
        times = []
        for _ in range(a.repeat):
            m = build(*spec[1:])
            t0 = time.perf_counter()
            play(m)
            times.append(time.perf_counter() - t0)
        dt = statistics.median(times)
        total_t, total_ticks = total_t + dt, total_ticks + m.tick
        prints[spec[0]] = fingerprint(spec)
        print("%-12s %5d ticks  %.3f s  %6.0f ticks/s  %4.0fx real time" % (spec[0], m.tick, dt, m.tick / dt, m.tick / dt / 60), flush=True)
    print("%-12s %5d ticks  %.3f s  %6.0f ticks/s" % ("all", total_ticks, total_t, total_ticks / total_t))
    if not a.no_env:
        print("training env: %.0f steps/s (one process)" % env_speed())
    if a.save:
        with open(a.save, "w") as f:
            json.dump(prints, f, indent=1)
        print("fingerprints saved to", a.save)
    if a.check:
        with open(a.check) as f:
            want = json.load(f)
        bad = [k for k in want if prints.get(k) != want[k]]
        print("identical play" if not bad else "PLAY CHANGED: %s" % ", ".join(bad))
        return 1 if bad else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
