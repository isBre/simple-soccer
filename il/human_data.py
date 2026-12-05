"""Reads the dataset of the user's play (local/recordings/*.npz, indexed in local/data.db, written by soccer/game/recorder.py; format in its docstring).

  python3 il/human_data.py                 one line per recorded match and the totals
  python3 il/human_data.py --check         also rebuilds every row's observation from the stored raw state and compares it
                                           with the stored one (the raw state is enough to compute any observation later)

In code: `files()`, `load(path)` -> dict of arrays + "meta", `observation(d, i)` -> the 46 numbers of row i recomputed from the
state, `snapshot(d, i)` -> a light match-like object of row i for any feature function of soccer/ai/nets/obs.py, `slots(d, i)` ->
the 76 numbers of the slots observation (the phase D nets' input) of row i.

The slots observation needs two things a row does not store: the teammates' calls and whose kickoff it is.
  calls        every teammate calls "none": files before version 2 keep no calls, and il/train.py makes a slots imitation net
               blind to them (version 2 files store them, column "calls", for later use)
  kickoff team stored from version 2 on; before, the match's rule (soccer/core/match.py): team 0 kicks off first, after a goal the
               team that conceded, read from the score column (`kickoff_teams`)"""
import argparse
import glob
import json
import os
import sys

import numpy as np

from soccer.game.recorder import data_dir
from soccer.ai.nets.obs import features_slots, features_team

MOVES = ["stand", "up", "up-fwd", "fwd", "down-fwd", "down", "down-back", "back", "up-back"]   # soccer.core.public.DIRS, own frame


def files(folder=None):
    """The recordings (local/recordings/*.npz), without the ones left out in the index (local/data.db recordings.use = 0)."""
    fs = sorted(glob.glob(os.path.join(folder or data_dir(), "*.npz")))
    if folder is None:
        from soccer.game import datadb
        out = datadb.left_out()
        fs = [f for f in fs if os.path.basename(f) not in out]
    return fs


def load(path):
    with np.load(path, allow_pickle=False) as z:
        d = {k: z[k] for k in z.files}
    d["meta"] = json.loads(str(d["meta"]))
    return d


class _P:
    __slots__ = ("pos", "vel", "uid", "team", "intent")


class _Pitch:
    def __init__(self, p):
        self.out_x, self.out_y = p["out_x"], p["out_y"]


class Snapshot:
    """What the feature functions read from a Match (attack_dir, pitch, team_lists, ball, kickoff, state), rebuilt from one row."""

    def __init__(self, d, i, kickoff_team=0):
        meta = d["meta"]
        self.pitch = _Pitch(meta["pitch"])
        st = d["state"][i].astype(np.float64)
        self.team_lists = [[], []]
        self.by_uid = {}
        for k, pl in enumerate(meta["players"]):
            p = _P()
            x, y, vx, vy = st[4 * k:4 * k + 4]
            p.pos, p.vel, p.uid, p.team, p.intent = complex(x, y), complex(vx, vy), pl["uid"], pl["team"], "none"
            self.team_lists[p.team].append(p)
            self.by_uid[p.uid] = p
        b = st[4 * len(meta["players"]):]
        self.ball_pos, self.ball_vel = complex(b[0], b[1]), complex(b[2], b[3])
        self.kickoff_active = bool(d["kickoff"][i])
        self.kickoff_team = int(kickoff_team)
        self.players = [p for t in self.team_lists for p in t]
        self.state = 0                              # rows are only taken in play
        self.controlled = self.by_uid[int(d["ctrl"][i])]

    @staticmethod
    def attack_dir(team):
        return 1.0 if team == 0 else -1.0


def snapshot(d, i, kickoff_team=0):
    return Snapshot(d, i, kickoff_team)


def kickoff_teams(d):
    """The team that has (or last had) the kickoff at every row: stored from version 2 on; before, 0 at the start, then the team
    that conceded the last goal (a goal shows as a rise in one team's score between two rows)."""
    if "kickoff_team" in d:
        return d["kickoff_team"].astype(np.int64)
    sc = d["score"].astype(np.int64)
    out = np.zeros(len(sc), np.int64)
    k = 0
    for i in range(1, len(sc)):
        up = sc[i] - sc[i - 1]
        if up[0] > 0 and up[1] <= 0:
            k = 1
        elif up[1] > 0 and up[0] <= 0:
            k = 0
        out[i] = k
    return out


def slots(d, i, kick=None):
    """The 76-number slots observation (features_slots) of row i; `kick`: kickoff_teams(d), computed once per file."""
    kt = kickoff_teams(d) if kick is None else kick
    s = Snapshot(d, i, kt[i])
    return features_slots(s, s.controlled, {p.uid for p in s.players})


def observation(d, i):
    s = Snapshot(d, i)
    return features_team(s, s.controlled)


def summary(path, d):
    m = d["meta"]
    n = len(d["tick"])
    teams = m["teams"]
    res = m["result"]
    score = "%d-%d" % tuple(res["scores"]) if res else "%d-%d (left early)" % tuple(m["scores_at_save"])
    moves = np.bincount(d["move"].astype(np.int64), minlength=9) / max(1, n)
    changes = int(np.count_nonzero(np.diff(d["move"].astype(np.int64)))) / max(1e-9, n / 30.0)
    return ("%-44s %-6s %-12s vs %-12s %-18s rows %5d  stand %3.0f%%  kick %3.0f%%  changes/s %.1f" %
            (os.path.basename(path), m["control"], teams[m["human_team"]]["id"], teams[1 - m["human_team"]]["id"], score, n,
             100 * moves[0], 100 * d["kick"].mean(), changes))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=None)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    fs = files(a.dir)
    total, worst = 0, 0.0
    for f in fs:
        d = load(f)
        print(summary(f, d))
        total += len(d["tick"])
        if a.check:
            for i in range(len(d["tick"])):
                err = float(np.max(np.abs(np.asarray(observation(d, i), np.float32) - d["obs"][i])))
                worst = max(worst, err)
    print("%d matches, %d decisions (%.1f min of play)" % (len(fs), total, total / 30.0 / 60.0))
    if a.check:
        ok = worst < 1e-5
        print("observation rebuilt from state: max difference %.2g -> %s" % (worst, "OK" if ok else "MISMATCH"))
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
