"""Fits the danger nets (soccer/metrics/danger.py, soccer/metrics/danger.npz) on replayed rated matches of this machine, and says how honest
their percentages are: of the moments they give 30%, do 30% end in a goal within 5 s?

  python3 tools/danger_fit.py                     both sizes, 1500 matches each (a few minutes per size, low priority), then the report
  python3 tools/danger_fit.py --sizes 2 --matches 300 --out /tmp/danger.npz      a quick try that leaves the repository's file alone
  python3 tools/danger_fit.py --check             only the report on the user's own recordings, with the nets as they are

The matches are split by match: 70% to fit, 15% to stop, 15% for the report. Half of the moments are taken evenly over the play, half just
before and after touches, where danger.value reads them. Needs torch (the train extra); reading the nets needs only numpy."""
import argparse
import glob
import json
import multiprocessing
import os
import sys
import tempfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from soccer.metrics import danger                         # noqa: E402

WORKERS, EVERY, TOUCHES = 4, 40, 60                       # processes; ticks between even moments; touches taken per match
BINS = (0, 0.02, 0.05, 0.1, 0.2, 0.4, 0.7, 1.01)


def moments(tr, rng):
    """(features (M, 2 sides, F), labels (M, 2, 2): that side scores / concedes within the horizon) of one match."""
    teams, pitch = [p["team"] for p in tr.meta["players"]], tr.meta["pitch"]
    goals = sorted((int(g["tick"]), int(g["team"])) for g in tr.meta.get("goals", []))
    last = int(tr.tick[-1])
    play = np.flatnonzero(tr.state == 0)
    step = max(1, EVERY // int(tr.meta.get("rate", 1)))
    at = [(int(tr.tick[i]), tr.bodies[i]) for i in play[rng.integers(step)::step]]
    T = tr.touches[:, 0]
    for t in (rng.choice(T, min(len(T), TOUCHES), replace=False) if len(T) else []):
        i = tr.row_of(t - 1)
        at += [(int(t), tr.bodies[i] if t - tr.tick[i] <= 3 and tr.state[i] == 0 else tr.after(t)), (int(t), tr.after(t))]
    X, Y = [], []
    for t, now in at:
        nxt = next((g for g in goals if g[0] >= t), None)
        who = nxt[1] if nxt and nxt[0] - t <= danger.HORIZON else -1
        if who < 0 and last - t < danger.HORIZON:
            continue                                       # the whistle came first: nobody knows
        X.append(danger.features(now, teams, pitch))
        Y.append([[who == 0, who == 1], [who == 1, who == 0]])
    return np.asarray(X, np.float32), np.asarray(Y, np.float32)


def one(job):
    """One rated match, played again: its moments, or None when it does not end as it did."""
    from soccer.metrics.trace import Trace
    from tools.metrics_corpus import replay
    row, seed = job
    with tempfile.TemporaryDirectory(prefix="danger_") as tmp:
        if replay((row, tmp)) is None:
            return None
        tr = Trace.load(glob.glob(os.path.join(tmp, "*.npz"))[0])
    return moments(tr, np.random.default_rng(seed))


def corpus(size, n):
    from elo import ENGINE
    from lab.moments import _elo
    from tools.metrics_corpus import _nice, _shas, game_data, replayable
    conn = _elo()
    rows, _ = replayable(conn, size, n, ENGINE, _shas(game_data()))
    conn.close()
    got = []
    with multiprocessing.get_context("spawn").Pool(WORKERS, initializer=_nice) as pool:
        for r in pool.imap(one, [(tuple(r), i) for i, r in enumerate(rows)], chunksize=4):
            if r is not None and len(r[0]):
                got.append(r)
    return got


def cat(parts):
    return np.concatenate([p[0] for p in parts]), np.concatenate([p[1] for p in parts])


def fit(train, stop, epochs=25):
    import torch
    torch.manual_seed(0)
    torch.set_num_threads(2)
    (X, Y), (Xs, Ys) = cat(train), cat(stop)
    x, y, xs, ys = (torch.tensor(a.reshape(-1, a.shape[-1])) for a in (X, Y, Xs, Ys))
    net = torch.nn.Sequential(torch.nn.Linear(x.shape[1], 64), torch.nn.ReLU(), torch.nn.Dropout(0.1), torch.nn.Linear(64, 32), torch.nn.ReLU(),
                              torch.nn.Linear(32, 2))
    opt, loss = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=1e-2), torch.nn.BCEWithLogitsLoss()
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs)
    best, kept = np.inf, None
    for _ in range(epochs):
        net.train()
        for idx in torch.randperm(len(x)).split(1024):
            opt.zero_grad()
            loss(net(x[idx]), y[idx]).backward()
            opt.step()
        sched.step()
        net.eval()
        with torch.no_grad():
            v = float(loss(net(xs), ys))
        if v < best:
            best, kept = v, [(m.weight.detach().numpy().T.copy(), m.bias.detach().numpy().copy()) for m in net if isinstance(m, torch.nn.Linear)]
    return kept


def report(name, net, parts):
    """How honest the chance to score is: said against happened, by how much was said."""
    X, Y = cat(parts)
    p = danger.both(danger.run(net, X.reshape(-1, X.shape[-1])).reshape(Y.shape))[..., 0].ravel()
    y = Y[..., 0].ravel()
    q = np.clip(p, 1e-6, 1 - 1e-6)
    ll, base = -(y * np.log(q) + (1 - y) * np.log(1 - q)).mean(), y.mean()
    ll0 = -(base * np.log(base) + (1 - base) * np.log(1 - base))
    order = np.argsort(p, kind="stable")
    rank = np.empty(len(p))
    rank[order] = np.arange(1, len(p) + 1)
    n1 = y.sum()
    auc = (rank[y > 0].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(y) - n1))
    print("\n%s: %d matches, %d moments, a goal follows %.1f%%; AUC %.3f, log loss %.4f (%.4f always saying the average)" % (
        name, len(parts), len(y), 100 * base, auc, ll, ll0))
    for lo, hi in zip(BINS, BINS[1:]):
        z = (p >= lo) & (p < hi)
        if z.any():
            print("   says %3.0f-%3.0f%%: on average %5.1f%%, happened %5.1f%%   (%d moments)" % (
                100 * lo, min(100, 100 * hi), 100 * p[z].mean(), 100 * y[z].mean(), z.sum()))


def mine(size):
    """The moments of the user's own recordings of a size."""
    from soccer.metrics.trace import from_recording
    from soccer.paths import recordings_dir
    out = []
    for i, path in enumerate(sorted(glob.glob(os.path.join(recordings_dir(), "*.npz")))):
        with np.load(path, allow_pickle=False) as z:
            meta = json.loads(str(z["meta"]))
        if len(meta["players"]) == 2 * size and meta.get("complete") and not (meta.get("result") or {}).get("puzzle"):
            r = moments(from_recording(path), np.random.default_rng(i))
            if len(r[0]):
                out.append(r)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sizes", type=int, nargs="+", default=[2, 3])
    ap.add_argument("--matches", type=int, default=1500)
    ap.add_argument("--out", default=danger.PATH)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    nets = {}
    for size in a.sizes:
        if a.check:
            nets[size] = danger.nets()[size]
        else:
            got = corpus(size, a.matches)
            order = np.random.default_rng(size).permutation(len(got))
            cut = [int(0.7 * len(got)), int(0.85 * len(got))]
            train, stop, test = ([got[i] for i in part] for part in np.split(order, cut))
            nets[size] = fit(train, stop)
            report("%dv%d rated matches it has not seen" % (size, size), nets[size], test)
        own = mine(size)
        if own:
            report("%dv%d your own matches" % (size, size), nets[size], own)
        sys.stdout.flush()
    if not a.check:
        data = {"sizes": np.array(sorted(nets)), "layers": np.array(3)}
        for n, net in nets.items():
            for i, (W, b) in enumerate(net):
                data["w%d_%d" % (n, i)], data["b%d_%d" % (n, i)] = W.astype(np.float32), b.astype(np.float32)
        np.savez_compressed(a.out, **data)
        print("\nwritten: %s (%d KB)" % (a.out, os.path.getsize(a.out) // 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
