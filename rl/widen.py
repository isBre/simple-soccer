"""Make a net's two hidden layers wider without changing how it plays: the old units keep their weights, the new ones start with
random inputs and zero outputs (actor and critic), so the first update can already use them.

  python3 rl/widen.py --model out_5v5/ckpt/x_nc3_g2_best.pt --hidden 256 --out out_5v5/ckpt/nc3_g2_w256.pt"""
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, help="the checkpoint (.pt)")
    ap.add_argument("--hidden", type=int, default=256)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    n_in, obs, spec, h = read_io(args.model)
    sd = torch.load(args.model, weights_only=False)
    sd.setdefault("_extra_state", {"obs": obs, "act": spec.name})
    new = widen(sd, args.hidden)
    nets = []
    for s, w in ((sd, h), (new, args.hidden)):
        a = Agent(n_in, w, obs_name=obs, act=spec, critic_in=s["critic.0.weight"].shape[1])
        a.load_state_dict(s)
        nets.append(a)
    x = torch.randn(512, n_in)
    with torch.no_grad():
        gap = float((nets[0].actor(x) - nets[1].actor(x)).abs().max())
    assert gap < 1e-3, gap
    torch.save(nets[1].state_dict(), args.out)
    with open(args.out[:-3] + ".json", "w") as f:                   # its game model, next to it (lab/tracker.py wants both)
        json.dump(nets[1].to_game_dict(), f)
    print("%s: %d -> %d wide, the same outputs (largest difference %.1e)" % (args.out, h, args.hidden, gap))


if __name__ == "__main__":
    main()
