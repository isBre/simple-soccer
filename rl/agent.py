"""The net the RL teams train: one shared policy for all the players of a team, and the helpers around it.
Actor layout = the game-model layout: [n_in, h, h, n_out] (ReLU), its outputs the action heads of soccer/ai/nets/heads.py: 9 move
logits (or a stick's 2 means, with a learned log-std `actor.log_std`), 1 kick logit, (5 call logits, INTENTS order). Exported as
game JSON with its observation's and its heads' names (soccer/ai/nets/net.py plays it); a .pt keeps them too (`_extra_state`).
Used by rl/selfplay.py (training) and rl/distill.py (copying a net into a new observation or new heads)."""
import json
import os

import numpy as np
import torch
import torch.nn as nn
from torch.distributions import Bernoulli, Categorical, Normal

from soccer.ai.nets.heads import ActSpec, act_of, parse_act
from soccer.core.public import DIRS
from soccer.ai.nets.obs import LEGACY_OBS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "out_5v5")
OBS_DIM = LEGACY_OBS


def team_pools():
    """Training pools by tier from rl/teams_info.json (written by rl/evaluate.py league_eval); held-out teams excluded."""
    info = json.load(open(os.path.join(ROOT, "rl", "teams_info.json")))
    pools = {}
    for t in info:
        if not t["held_out"]:
            pools.setdefault(t["tier"], []).append(t["id"])
    return pools


def mlp(sizes):
    layers = []
    for i in range(len(sizes) - 1):
        layers.append(nn.Linear(sizes[i], sizes[i + 1]))
        if i < len(sizes) - 2:
            layers.append(nn.ReLU())
    return nn.Sequential(*layers)


STICK_LOG_STD = -0.5                       # a fresh stick's spread (std about 0.6 per axis)


class Agent(nn.Module):
    """act: the heads (an ActSpec or a name like "stick+kick"); default 9 directions + kick (+ call when `calls`)."""

    def __init__(self, obs_dim=OBS_DIM, hidden=128, calls=False, obs_name="", act=None, critic_in=None):
        super().__init__()
        spec = parse_act(act) if isinstance(act, str) else (act or ActSpec("dirs9", calls))
        self.spec, self.calls, self.obs_name = spec, spec.call, obs_name
        self.sizes = [obs_dim, hidden, hidden, spec.n_out]
        self.actor = mlp(self.sizes)
        if spec.stick:
            self.actor.log_std = nn.Parameter(torch.full((2,), STICK_LOG_STD))
        self.critic = mlp([critic_in or obs_dim, hidden, hidden, 1])   # critic_in: a centralised critic's own input (training only)
        with torch.no_grad():
            self.actor[-1].weight.mul_(0.01)
            self.actor[-1].bias.zero_()
            self.actor[-1].bias[spec.kick] = -1.0

    def get_extra_state(self):
        return {"obs": self.obs_name, "act": self.spec.name}

    def set_extra_state(self, state):
        pass                                    # the names are read before the net is built (load_net, read_io)

    def policy(self, obs):
        return Policy(self.actor(obs), self.spec, getattr(self.actor, "log_std", None))

    def act(self, obs):
        """(action [..., spec.wire] as floats: the move (index, or the stick's raw sample), kick, (call); log-probability)."""
        pol = self.policy(obs)
        a = pol.sample()
        return a, pol.log_prob(a)

    def value(self, obs):
        return self.critic(obs).squeeze(-1)

    def to_game_dict(self):
        ws, bs = [], []
        for layer in self.actor:
            if isinstance(layer, nn.Linear):
                ws.append(layer.weight.detach().numpy().astype(np.float32).reshape(-1).tolist())
                bs.append(layer.bias.detach().numpy().astype(np.float32).tolist())
        d = {"sizes": self.sizes, "W": ws, "B": bs, "kick_bias": 0.0, "act": self.spec.name}
        if self.obs_name:
            d["obs"] = self.obs_name
        if self.spec.stick:
            d["log_std"] = self.actor.log_std.detach().numpy().astype(np.float32).tolist()
        return d


# the 9 moves as unit vectors in the player's own frame (DIRS normalised; 0 = stand still): a stick's view of a dirs9 move
DIR_VECS = torch.tensor([[d.real / max(abs(d), 1e-9), d.imag / max(abs(d), 1e-9)] for d in DIRS], dtype=torch.float32)


class Policy:
    """The distributions of an actor's output z for its heads: move (Categorical over 9, or a 2-D Normal for a stick), kick
    (Bernoulli), call (Categorical over 5, or None). An action is [..., spec.wire] floats in the order of the heads."""

    def __init__(self, z, spec, log_std=None):
        self.spec, self.z = spec, z
        if spec.stick:
            ls = log_std if log_std is not None else torch.full((2,), STICK_LOG_STD)
            self.move = Normal(z[..., :2], ls.exp().expand_as(z[..., :2]))
        else:
            self.move = Categorical(logits=z[..., :9])
        self.kick = Bernoulli(logits=z[..., spec.kick])
        self.call = Categorical(logits=z[..., spec.calls]) if spec.call else None

    def sample(self):
        m = self.move.sample()
        parts = [m] if self.spec.stick else [m.float().unsqueeze(-1)]
        parts.append(self.kick.sample().unsqueeze(-1))
        if self.call is not None:
            parts.append(self.call.sample().float().unsqueeze(-1))
        return torch.cat(parts, -1)

    def log_prob(self, a):
        if self.spec.stick:
            lp, j = self.move.log_prob(a[..., :2]).sum(-1), 2
        else:
            lp, j = self.move.log_prob(a[..., 0].long()), 1
        lp = lp + self.kick.log_prob(a[..., j])
        if self.call is not None:
            lp = lp + self.call.log_prob(a[..., j + 1].long())
        return lp

    def ent_move(self):
        e = self.move.entropy()
        return e.sum(-1) if self.spec.stick else e

    def wire(self, a):
        """The action as the environment reads it (rl/env.py step): the same numbers (a stick is projected there)."""
        return a


def to_wire(a, src, dst):
    """An action of heads `src` for an environment that reads heads `dst` (a dirs9 opponent in a stick learner's match: its
    move index becomes the unit vector; the call is dropped or "none"). Only dirs9 -> stick and same -> same."""
    if src == dst:
        return a
    assert not src.stick or dst.stick, "a stick net cannot play in a 9-direction environment"
    j = 2 if src.stick else 1
    move = a[..., :2] if src.stick else DIR_VECS[a[..., 0].long()]
    parts = [move] if dst.stick else [a[..., :1]]
    parts.append(a[..., j:j + 1])
    if dst.call:
        parts.append(a[..., j + 1:j + 2] if src.call else torch.zeros_like(a[..., :1]))
    return torch.cat(parts, -1)


def teacher_loss(zs, s_spec, s_log_std, zt, t_spec, t_log_std):
    """How far the student's moves and kick are from the teacher's on the same states (kickstarting, distillation):
    KL(teacher || student) when both have the same move head; a stick student of a 9-direction teacher: the cross-entropy of
    the teacher's 9 moves (as unit vectors, stand still = 0) under the student's Normal; both sticks: the Normals' KL.
    Plus the kick Bernoulli KL. A 9-direction student of a stick teacher is not supported."""
    import torch.nn.functional as F
    if not s_spec.stick and not t_spec.stick:
        km = (F.softmax(zt[:, :9], -1) * (F.log_softmax(zt[:, :9], -1) - F.log_softmax(zs[:, :9], -1))).sum(-1).mean()
    elif s_spec.stick and not t_spec.stick:
        pt = F.softmax(zt[:, :9], -1)                                   # [n, 9]
        std = (s_log_std if s_log_std is not None else torch.full((2,), STICK_LOG_STD)).exp()
        nd = Normal(zs[:, None, :2], std)                               # [n, 1, 2] against the 9 points
        km = -(pt * nd.log_prob(DIR_VECS[None]).sum(-1)).sum(-1).mean()
    elif s_spec.stick and t_spec.stick:
        ts = (t_log_std if t_log_std is not None else torch.full((2,), STICK_LOG_STD)).exp()
        ss = (s_log_std if s_log_std is not None else torch.full((2,), STICK_LOG_STD)).exp()
        km = torch.distributions.kl_divergence(Normal(zt[:, :2], ts), Normal(zs[:, :2], ss)).sum(-1).mean()
    else:
        raise ValueError("a 9-direction student cannot learn from a stick teacher")
    pt, ps = torch.sigmoid(zt[:, t_spec.kick]), torch.sigmoid(zs[:, s_spec.kick]).clamp(1e-6, 1 - 1e-6)
    kk = (pt * (torch.log(pt.clamp(1e-6)) - torch.log(ps)) + (1 - pt) * (torch.log((1 - pt).clamp(1e-6)) - torch.log(1 - ps))).mean()
    return km + kk


def read_io(path):
    """(input size, observation name, ActSpec, hidden width) of a checkpoint (.pt) or game model (.json), without building it."""
    if path.endswith(".json"):
        d = json.load(open(path))
        sz = d["sizes"]
        return sz[0], d.get("obs", ""), act_of(sz[-1], d.get("act", "")), sz[1]
    sd = torch.load(path, weights_only=False)
    ex = sd.get("_extra_state") or {}
    n_out = sd["actor.4.weight"].shape[0]
    act = ex.get("act") or ("stick+kick" + ("+call" if n_out > 3 else "") if "actor.log_std" in sd else "")
    from soccer.ai.nets.obs import SLOTS_NAME
    obs = ex.get("obs", SLOTS_NAME if not act and n_out >= 15 else "")
    return sd["actor.0.weight"].shape[1], obs, act_of(n_out, act), sd["actor.0.weight"].shape[0]


def dists(z):
    """The distributions of an actor's output z: move (9 logits), kick (1), call (5, when z has 15 columns; else None)."""
    return Categorical(logits=z[..., :9]), Bernoulli(logits=z[..., 9]), (Categorical(logits=z[..., 10:15]) if z.shape[-1] >= 15 else None)


def load_padded(agent, path, fresh_critic=False):
    """Load a checkpoint; if it has fewer input features than the agent (49 -> 54), pad the first layers with zeros.
    fresh_critic: a critic whose input does not fit the agent's (a centralised critic, rl/selfplay.py --critic full) is not
    loaded: the agent keeps its fresh one."""
    sd = torch.load(path, weights_only=False)
    sd.setdefault("_extra_state", agent.get_extra_state())     # older checkpoints carry no names
    obs_dim, c_in = agent.sizes[0], agent.critic[0].in_features
    if fresh_critic and sd["critic.0.weight"].shape[1] != c_in:
        for k in [k for k in sd if k.startswith("critic.")]:
            sd[k] = agent.state_dict()[k]
    for key, n in (("actor.0.weight", obs_dim), ("critic.0.weight", c_in)):
        w = sd[key]
        if w.shape[1] < n:
            sd[key] = torch.cat([w, torch.zeros(w.shape[0], n - w.shape[1])], 1)
    agent.load_state_dict(sd)


def save_model(agent, name):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, name)
    with open(path, "w") as f:
        json.dump(agent.to_game_dict(), f)
    return path
