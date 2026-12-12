"""Neural-net players: loading game-model JSON files, the forward pass and action sampling. What a net sees (its observation,
a function of the public view) is soccer/ai/nets/obs.py.

A game model is {"sizes": [n_in, h1, ..., n_out], "W": [flat row-major weights per layer], "B": [biases], "kick_bias": k,
"obs"?: its layout name, "act"?: its heads (heads.py), "log_std"?: a stick net's spread}: ReLU hidden layers, linear output.
Older files: outputs 0..8 are move logits (DIRS, in the player's own frame: +x towards the opponent goal), output 9 the kick
logit, 10..14 the call logits."""
import json
import math
import os
import random
import threading

import numpy as np

from ...core.act import Act
from ...core.public import DIRS, INTENTS
from .heads import act_of, to_disk
from .obs import SLOTS_NAME, SLOTS_OBS, features_group, layout_dim, parse_blocks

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
        self.obs = str(d.get("obs", ""))        # the observation it was trained on ("slots76", a block name; older files leave it out)
        if parse_blocks(self.obs):
            if layout_dim(self.obs) != self.n_in:
                raise ValueError("a %d-input net with observation %r (%d numbers)" % (self.n_in, self.obs, layout_dim(self.obs)))
        elif self.n_in == SLOTS_OBS and self.obs not in ("", SLOTS_NAME):
            raise ValueError("a 76-input net with observation %r" % self.obs)
        self.act = act_of(self.n_out, str(d.get("act", "")))     # its heads: moves (9 directions or a stick), kick, (call)
        if self.act.n_out != self.n_out:
            raise ValueError("a %d-output net with heads %s (%d outputs)" % (self.n_out, self.act.name, self.act.n_out))
        self.std = [math.exp(float(x)) for x in d.get("log_std", [-0.5, -0.5])]   # a stick net's spread at temperature 1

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
                feats += features_group(views[t], mine, self.n_in, self.obs)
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
        """out: this player's net outputs (a list of floats) -> its Act (a net without the call head calls nothing)."""
        if self.net.act.stick:
            return self._act_stick(m, p, out)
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
        zk = min(max(out[self.net.act.kick] + self.net.kick_bias, -60.0), 60.0)
        kick = self.rng.random() < 1.0 / (1.0 + math.exp(-zk)) if t > 0.0 else zk > 0.0
        d = DIRS[best]
        d = complex(d.real * m.attack_dir(p.team), d.imag)
        l = abs(d)
        return Act(d / l if l > 0.0 else 0j, kick, self._call(out), "")

    def _call(self, out):
        """The call from the call logits (softmax / T; T = 0: the best one), "none" for a net without the call head."""
        sp = self.net.act.calls
        if sp is None:
            return "none"
        o = sp.start
        c = max(range(5), key=lambda k: out[o + k])
        t = self.temperature
        if t > 0.0:
            w = [math.exp((out[o + k] - out[o + c]) / t) for k in range(5)]
            r = self.rng.random() * sum(w)
            for k in range(5):
                r -= w[k]
                if r <= 0.0:
                    c = k
                    break
        return INTENTS[c]

    def _act_stick(self, m, p, out):
        """A stick net: the Gaussian's mean at T = 0, a sample with the spread x T otherwise, projected onto the unit disk (so
        it may walk slower than full speed); the kick as for every net."""
        t = self.temperature
        x, y = out[0], out[1]
        if t > 0.0:
            x += self.rng.gauss(0.0, 1.0) * self.net.std[0] * t
            y += self.rng.gauss(0.0, 1.0) * self.net.std[1] * t
        x, y = to_disk(x, y)
        zk = min(max(out[self.net.act.kick] + self.net.kick_bias, -60.0), 60.0)
        kick = self.rng.random() < 1.0 / (1.0 + math.exp(-zk)) if t > 0.0 else zk > 0.0
        return Act(complex(x * m.attack_dir(p.team), y), kick, self._call(out), "")


COMPILED = False
if not os.environ.get("SOCCER_PURE"):
    try:
        from . import _netact
        NetBot._act_py = NetBot.act
        NetBot.act = _netact.act                  # the same Act and random draws (_netact.pyx); a stick net still runs _act_stick
        COMPILED = True
    except ImportError:
        pass
