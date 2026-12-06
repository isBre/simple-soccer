"""Training data from the user's recorded play (local/recordings/, soccer/game/recorder.py; indexed in local/data.db) for the ML / DL leagues (docs/imitation_plan.md).

  X        the 46-number observation of the controlled player (the nets' input)
  move     the move label 0..8 (soccer.core.public.DIRS, the player's own frame), taken `lag` decisions LATER than the observation: the
           user reacts to what they see with a delay, so the key they press at t+lag answers the picture at t
  kick     the kick label (same lag)
  match    the index of the match each row comes from (splits are always by match: neighbouring rows are near copies)

Options of load():
  obs="rank"       the 46 numbers plus the 10 ranks of soccer/ai/nets/obs.py (by distance to the ball and by depth, me and my 4
                   mates: "am I the last one back?"), recomputed from the stored state; the game plays a 56-input net with them
  obs="slots"      the 76-number slots observation of the phase D nets (features_slots), recomputed from the stored state, every
                   teammate calling "none" and the kickoff team from the score (il/human_data.py slots)
  smooth=K         the move label is the most frequent move of the K decisions from t+lag on (ties: the earliest), so the model
                   learns the direction the user commits to, not every tap
  outcome="won"    only matches the user's team won ("not_lost": won or drawn): imitation of the good games only
  near_ball=R      only rows where the controlled player is within R px of the ball when it sees the picture (the user's play
                   on the ball: rl/selfplay.py --human_bc)

Mirror augmentation (`mirror=True`): the pitch is symmetric top / bottom, so every row also exists upside down: every y position
and y speed in the observation changes sign, up and down moves swap. Sorting by distance does not change.
"""
import os

import numpy as np

from il import human_data
from soccer.ai.nets.obs import SLOTS_OBS, ranks
from soccer.core.public import AI_PERIOD

N_OBS = 46
Y_INDEX = [4 * k + j for k in range(11) for j in (1, 3)]      # y position and y speed of me, 4 mates, 5 opponents, the ball
SLOTS_Y = [1, 3] + [4 + 10 * k + j for k in range(4) for j in (1, 3)] + [44 + 5 * k + j for k in range(5) for j in (1, 3)] + [70, 72]
MIRROR_MOVE = np.array([0, 5, 4, 3, 2, 1, 8, 7, 6])           # up <-> down in the own frame (DIRS)


def result(meta):
    """+1 / 0 / -1: the user's team won / drew / lost (a match left early: the score when it was saved)."""
    s = (meta.get("result") or {}).get("scores") or meta.get("scores_at_save") or [0, 0]
    h = meta["human_team"]
    return int(np.sign(s[h] - s[1 - h]))


def smooth_moves(move, tick, first, k):
    """For each row index in `first`: the most frequent move of rows first..first+k-1 that are in the same stretch of play
    (ties go to the earliest)."""
    n = len(move)
    votes = np.zeros((len(first), 9))
    for j in range(k):
        idx = np.minimum(first + j, n - 1)
        ok = (first + j < n) & (tick[idx] - tick[first] == j * AI_PERIOD)
        votes[np.nonzero(ok)[0], move[idx[ok]]] += 1.0 + (k - j) * 1e-3
    return votes.argmax(1)


def rank_features(d, rows):
    """The 10 ranks (soccer/ai/nets/obs.py ranks) of the given rows, from the stored state."""
    return np.array([ranks(s, s.controlled) for s in (human_data.snapshot(d, i) for i in rows)], np.float32).reshape(len(rows), 10)


def slots_features(d, rows):
    """The slots observation (76 numbers) of the given rows, from the stored state."""
    kt = human_data.kickoff_teams(d)
    return np.array([human_data.slots(d, i, kt) for i in rows], np.float32).reshape(len(rows), SLOTS_OBS)


def width(obs):
    return SLOTS_OBS if obs == "slots" else N_OBS + (10 if obs == "rank" else 0)


def ball_dist(d, rows):
    """The controlled player's distance to the ball (px) in the given rows, from the stored state (inf: no player controlled)."""
    n = len(d["meta"]["players"])
    k_of = {p["uid"]: k for k, p in enumerate(d["meta"]["players"])}
    k = np.array([k_of.get(int(c), -1) for c in d["ctrl"][rows]], np.int64)
    st = d["state"][rows]
    r = np.arange(len(rows))
    kk = np.maximum(k, 0)
    out = np.hypot(st[r, 4 * kk] - st[:, 4 * n], st[r, 4 * kk + 1] - st[:, 4 * n + 1])
    return np.where(k >= 0, out, np.inf)


def load(folder=None, lag=0, control=None, obs="team", smooth=0, outcome=None, near_ball=0.0):
    """All matches -> dict(X, move, kick, match, names). Rows without a label `lag` decisions later in the same play
    (end of match, a goal celebration in between) are dropped."""
    Xs, ms, ks, ids, names = [], [], [], [], []
    for i, f in enumerate(human_data.files(folder)):
        d = human_data.load(f)
        if control and d["meta"]["control"] != control:
            continue
        if d["obs"].shape[1] != N_OBS:                            # another team size: another observation length
            continue
        if outcome == "won" and result(d["meta"]) < 1 or outcome == "not_lost" and result(d["meta"]) < 0:
            continue
        tick = d["tick"].astype(np.int64)
        n = len(tick)
        src = np.arange(n - lag)
        ok = tick[src + lag] - tick[src] == lag * AI_PERIOD       # the same stretch of play
        src = src[ok]
        if near_ball > 0:
            src = src[ball_dist(d, src) <= near_ball]
        X = d["obs"][src].astype(np.float32)
        if obs == "slots":
            X = slots_features(d, src)
        elif obs == "rank":
            X = np.concatenate([X, rank_features(d, src)], 1)
        Xs.append(X)
        mv = d["move"].astype(np.int64)
        ms.append(smooth_moves(mv, tick, src + lag, smooth) if smooth > 1 else mv[src + lag])
        ks.append(d["kick"][src + lag].astype(np.float32))
        ids.append(np.full(len(src), len(names)))
        names.append(os.path.basename(f)[:-4])
    if not Xs:
        return {"X": np.zeros((0, width(obs)), np.float32), "move": np.zeros(0, np.int64), "kick": np.zeros(0, np.float32),
                "match": np.zeros(0, np.int64), "names": []}
    return {"X": np.concatenate(Xs), "move": np.concatenate(ms), "kick": np.concatenate(ks), "match": np.concatenate(ids), "names": names}


def mirror(X, move, kick):
    Xm = X.copy()
    Xm[:, SLOTS_Y if X.shape[1] == SLOTS_OBS else Y_INDEX] *= -1.0
    return Xm, MIRROR_MOVE[move], kick


def subset(d, sel):
    return {k: (v[sel] if isinstance(v, np.ndarray) else v) for k, v in d.items()}
