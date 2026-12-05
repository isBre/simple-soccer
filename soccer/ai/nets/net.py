"""Neural-net players: loading game-model JSON files, the forward pass and action sampling. What a net sees (its observation,
a function of the public view) is soccer/ai/nets/obs.py.

A game model is {"sizes": [n_in, h1, ..., 10], "W": [flat row-major weights per layer], "B": [biases], "kick_bias": k}: ReLU
hidden layers, linear output. Outputs 0..8 are move logits (DIRS, in the player's own frame: +x towards the opponent goal),
output 9 is the kick logit."""
import json
import math
import os
import random
import threading

import numpy as np

from ...core.act import Act
from ...core.public import DIRS, INTENTS
from .obs import SLOTS_NAME, SLOTS_OBS, features_group

CALL_OUT = 15                     # outputs of a net that calls: 9 moves, 1 kick, 5 calls (INTENTS order)


# ---------------------------------------------------------------- nets

class Net:
    """A game model loaded from JSON: batched forward pass with numpy."""

    def __init__(self, d):
        s = d["sizes"]
        self.W = [np.asarray(w, np.float32).reshape(s[i + 1], s[i]) for i, w in enumerate(d["W"])]
        self.WT = [np.ascontiguousarray(w.T) for w in self.W]      # (n_in, n_out) per layer: forward multiplies by these
        self.B = [np.asarray(b, np.float32) for b in d["B"]]
        self.kick_bias = float(d.get("kick_bias", 0.0))
        self.n_in = int(s[0])
        self.n_out = int(s[-1])                 # 10: moves and kick; CALL_OUT (15): and a call
        self.obs = str(d.get("obs", ""))        # the observation it was trained on ("slots76"; older files leave it out)
        if self.n_in == SLOTS_OBS and self.obs not in ("", SLOTS_NAME):
            raise ValueError("a 76-input net with observation %r" % self.obs)

    def forward(self, x):
        """x: (n, n_in) -> (n, n_out)."""
        h = np.asarray(x, np.float32)
        last = len(self.W) - 1
        for i, (w, b) in enumerate(zip(self.WT, self.B)):
            h = h @ w + b
            if i < last:
                np.maximum(h, 0.0, out=h)
        return h

    def decide_batch(self, views, seats):
        """Every NetBot of this net that is due this tick, in one forward pass: seats = [(bot, me)] sorted by team, views =
        both teams' views. Returns their Acts in the same order."""
        feats = []
        for t in (0, 1):
            mine = [me for _, me in seats if me.team == t]
            if mine:
                feats += features_group(views[t], mine, self.n_in)
        out = self.forward(feats).tolist()                       # Python floats: act() reads them one by one
        return [bot.act(views[me.team], me, o) for (bot, me), o in zip(seats, out)]


_cache = {}
_cache_lock = threading.Lock()


def load(spec):
    """spec: {"model": path} (a game-model JSON) or {"dict": game model} (in memory, e.g. a self-play snapshot).
    Model files are cached."""
    if "dict" in spec:
        return Net(spec["dict"])
    path = os.path.abspath(spec["model"])
    with _cache_lock:
        net = _cache.get(path)
        if net is None:
            with open(path) as f:
                net = Net(json.load(f))
            _cache[path] = net
    return net


# ---------------------------------------------------------------- the bot

class NetBot:
    """Plays one player from a net's output: samples the move from softmax(logits / T), the kick from sigmoid(logit) and, for a
    net that calls (CALL_OUT outputs), the call from softmax(call logits / T) (temperature 0 = the best move and call, kick when
    the logit is positive)."""

    def __init__(self, net, temperature=1.0, seed=0):
        self.net = net
        self.temperature = temperature
        self.rng = random.Random(seed)          # its own random numbers (soccer.game seats it with the seat's brain_seed)

    @property
    def batch(self):
        """All the NetBots of one net decide together (Net.decide_batch): one forward pass per net and tick."""
        return self.net

    def decide(self, view, me):
        return self.net.decide_batch([view, view], [(self, me)])[0]

    def act(self, m, p, out):
        """out: this player's net outputs (a list of floats) -> its Act (a net with 10 outputs calls nothing)."""
        best = 0
        for k in range(1, 9):
            if out[k] > out[best]:
                best = k
        t = self.temperature
        if t > 0.0:
            w = [math.exp((out[k] - out[best]) / t) for k in range(9)]
            r = self.rng.random() * sum(w)
            for k in range(9):
                r -= w[k]
                if r <= 0.0:
                    best = k
                    break
        zk = min(max(out[9] + self.net.kick_bias, -60.0), 60.0)
        kick = self.rng.random() < 1.0 / (1.0 + math.exp(-zk)) if t > 0.0 else zk > 0.0
        d = DIRS[best]
        d = complex(d.real * m.attack_dir(p.team), d.imag)
        l = abs(d)
        call = "none"
        if len(out) >= CALL_OUT:
            c = max(range(5), key=lambda k: out[10 + k])
            if t > 0.0:
                w = [math.exp((out[10 + k] - out[10 + c]) / t) for k in range(5)]
                r = self.rng.random() * sum(w)
                for k in range(5):
                    r -= w[k]
                    if r <= 0.0:
                        c = k
                        break
            call = INTENTS[c]
        return Act(d / l if l > 0.0 else 0j, kick, call, "")
