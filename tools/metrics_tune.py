"""How well the match metrics agree with the user's labels (local/data.db labels, soccer/game/datadb.py, from the Lab's Moments page), and which value
of each threshold agrees best. A label says whether the clip's moment IS an event of its kind (yes / no); a definition agrees when
it finds that event (same kind, same player, within 2 ticks) exactly when the user said yes.

  python3 tools/metrics_tune.py                  agreement per kind with the current definitions (soccer/metrics/defs.py)
  python3 tools/metrics_tune.py --sweep          also every threshold of lab/moments.py KINDS at a few values

Change a default only when a value agrees clearly better on enough labels (and say so in docs/match_metrics.md); bump
METRICS_VERSION with it."""
import argparse
import collections
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lab import moments                                   # noqa: E402
from soccer.metrics.analyze import analyze                # noqa: E402
from soccer.metrics.defs import DEFAULT                   # noqa: E402
from soccer.metrics.trace import Trace                    # noqa: E402

_tr = {}


def found(lab, defs):
    c = lab["clip"]
    path = os.path.join(moments.traces_dir(), c["file"])
    if path not in _tr:
        _tr[path] = Trace.load(path) if os.path.exists(path) else None
    tr = _tr[path]
    if tr is None:
        return None
    ev = analyze(tr, defs)["events"]
    return any(e["kind"] == lab["kind"] and e["k"] == c["k"] and abs(e["tick"] - c["tick"]) <= 2 for e in ev)


def agreement(labels, defs):
    """{kind: [agree, judged]} over the yes / no labels."""
    out = collections.defaultdict(lambda: [0, 0])
    for lab in labels:
        if lab["verdict"] not in ("yes", "no"):
            continue
        f = found(lab, defs)
        if f is None:
            continue
        out[lab["kind"]][1] += 1
        out[lab["kind"]][0] += f == (lab["verdict"] == "yes")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sweep", action="store_true")
    a = ap.parse_args()
    labels = moments.labels()
    if not labels:
        print("no labels yet: judge some clips on the Lab's Moments page (#/moments)")
        return 0
    base = agreement(labels, DEFAULT)
    print("%-14s %8s %8s" % ("kind", "labels", "agree"))
    for k in moments.KINDS:
        ag, n = base.get(k, (0, 0))
        print("%-14s %8d %8s" % (k, n, ("%.0f%%" % (100.0 * ag / n)) if n else "-"))
    if not a.sweep:
        return 0
    print()
    for k, (_, ths) in moments.KINDS.items():
        mine = [x for x in labels if x["kind"] == k]
        if not any(x["verdict"] in ("yes", "no") for x in mine):
            continue
        for name, lo, hi in ths:
            cur = getattr(DEFAULT, name)
            vals = sorted({lo, cur, hi, (lo + cur) / 2 if isinstance(cur, float) else (lo + cur) // 2,
                           (hi + cur) / 2 if isinstance(cur, float) else (hi + cur) // 2})
            row = []
            for v in vals:
                ag, n = agreement(mine, DEFAULT.but(**{name: type(cur)(v)})).get(k, (0, 0))
                row.append("%s%s=%s" % ("*" if v == cur else "", v, ("%.0f%%" % (100.0 * ag / n)) if n else "-"))
            print("%-14s %-16s %s" % (k, name, "  ".join(row)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
