"""Make a net's two hidden layers wider without changing how it plays: the old units keep their weights, the new ones start with
random inputs and zero outputs (actor and critic), so the first update can already use them.

  python3 rl/widen.py --model out_5v5/ckpt/x_nc3_g2_best.pt --hidden 256 --out out_5v5/ckpt/nc3_g2_w256.pt

--from_size N instead of --hidden: the start of a run at a bigger size. The `mates` / `opps` blocks always have 4 and 5 slots, and a net
trained at N v N never saw the last ones filled: their weights are the random ones it was born with, noise as soon as a bigger match fills
them (five 3v3 nets at 5v5: 0-95-49 with them, 9-110-25 without, 2026-12-17). This sets them to zero; at N v N it plays the same.

  python3 rl/widen.py --model out_5v5/ckpt/x_role10_d_s7_best.pt --from_size 3 --out out_5v5/ckpt/s5_role10_d_s7.pt"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import torch                                                        # noqa: E402

from rl.agent import Agent, read_io                                # noqa: E402


def widen(sd, hidden, seed=0):
    """The state dict of the same net with `hidden` units per hidden layer."""
    torch.manual_seed(seed)
    out = dict(sd)
    for part in ("actor", "critic"):
        w0, w2, w4 = (sd["%s.%d.weight" % (part, i)] for i in (0, 2, 4))
        h = w0.shape[0]
        assert hidden > h, "the net is already %d wide" % h
        n = hidden - h
        new0 = torch.randn(n, w0.shape[1]) * w0.std()
        new2 = torch.randn(n, hidden) * w2.std()
        out[part + ".0.weight"] = torch.cat([w0, new0])
        out[part + ".0.bias"] = torch.cat([sd[part + ".0.bias"], torch.zeros(n)])
        out[part + ".2.weight"] = torch.cat([torch.cat([w2, torch.zeros(h, n)], 1), new2])
        out[part + ".2.bias"] = torch.cat([sd[part + ".2.bias"], torch.zeros(n)])
        out[part + ".4.weight"] = torch.cat([w4, torch.zeros(w4.shape[0], n)], 1)
    return out


def unseen_slots(obs, size):
    """The inputs of the `mates` / `opps` slots a match of `size` a side leaves empty, in a block layout."""
    from soccer.ai.nets.obs import BLOCKS
    names, at, out = obs.split("+"), 0, []
    for b, (n, *_rest) in BLOCKS.items():                           # the order in the observation is the order of BLOCKS
        if b not in names:
            continue
        if b in ("mates", "opps"):
            out += range(at + 5 * (size - 1 if b == "mates" else size), at + n)
        at += n
    return out


def forget_unseen(sd, obs, size):
    """The state dict with those inputs weighing nothing (actor and critic)."""
    out, i = dict(sd), unseen_slots(obs, size)
    for part in ("actor", "critic"):
        w = sd[part + ".0.weight"].clone()
        w[:, i] = 0.0
        out[part + ".0.weight"] = w
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="the checkpoint (.pt)")
    ap.add_argument("--hidden", type=int, default=256)
    ap.add_argument("--from_size", type=int, default=0, help="N: leave the width, set the inputs of the players an N v N match does not have to zero")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    n_in, obs, spec, h = read_io(args.model)
    sd = torch.load(args.model, weights_only=False)
    sd.setdefault("_extra_state", {"obs": obs, "act": spec.name})
    if args.from_size:
        args.hidden, new, gone = h, forget_unseen(sd, obs, args.from_size), unseen_slots(obs, args.from_size)
    else:
        new, gone = widen(sd, args.hidden), []
    nets = []
    for s, w in ((sd, h), (new, args.hidden)):
        a = Agent(n_in, w, obs_name=obs, act=spec, critic_in=s["critic.0.weight"].shape[1])
        a.load_state_dict(s)
        nets.append(a)
    x = torch.randn(512, n_in)
    x[:, gone] = 0.0                                                # as in a match of that size
    with torch.no_grad():
        gap = float((nets[0].actor(x) - nets[1].actor(x)).abs().max())
    assert gap < 1e-3, gap
    torch.save(nets[1].state_dict(), args.out)
    with open(args.out[:-3] + ".json", "w") as f:                   # its game model, next to it (lab/tracker.py wants both)
        json.dump(nets[1].to_game_dict(), f)
    if gone:
        print("%s: %d inputs of absent players set to zero, the same outputs at %dv%d (largest difference %.1e)" % (args.out, len(gone), args.from_size, args.from_size, gap))
    else:
        print("%s: %d -> %d wide, the same outputs (largest difference %.1e)" % (args.out, h, args.hidden, gap))


if __name__ == "__main__":
    main()
