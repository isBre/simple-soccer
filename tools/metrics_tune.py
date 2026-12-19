"""How well the match metrics agree with the user's tags of whole matches (the Lab's Moments page, lab/moments.py; local/data.db
match_labels), and which value of each threshold agrees best. Only finished matches count. Per event (soccer/metrics/tags.py score):
  right   of the events the metrics say, the share the user agrees with
  found   of the events the user tagged, the share the metrics have
with 95% intervals that resample whole matches (from 5 matches on), because the touches of one match are alike.

  python3 tools/metrics_tune.py                  both rates per event, what the two say instead of each other, events inside scrambles
  python3 tools/metrics_tune.py --sweep          also every threshold of lab/moments.py THRESHOLDS at a few values (right / found)
  python3 tools/metrics_tune.py --held-back      the rates on the matches held back

About 3 matches in 10 are held back, picked by their file name (tags.held_back): they are never in the rates above or in a sweep. Look
at them once, after a definition was changed, to see that the gain is real.

Change a default only when a value agrees clearly better on enough tags (about 30 of the event, and say so in docs/match_metrics.md);
bump METRICS_VERSION with it."""
import argparse
import multiprocessing
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from lab import moments                                   # noqa: E402
from soccer.game import datadb                            # noqa: E402
from soccer.metrics import tags                           # noqa: E402
from soccer.metrics.analyze import detail                 # noqa: E402
from soccer.metrics.defs import DEFAULT                   # noqa: E402

WORKERS = 4


def split(saved):
    """(the finished matches to tune on, the ones held back): file names, sorted."""
    done = sorted(f for f, r in saved.items() if r["finished"])
    return [f for f in done if not tags.held_back(f)], [f for f in done if tags.held_back(f)]


def values(name, lo, hi):
    """The values a sweep tries for a threshold: the ends, the current one and the middles."""
    cur = getattr(DEFAULT, name)
    mid = (lambda a: (a + cur) / 2) if isinstance(cur, float) else (lambda a: (a + cur) // 2)
    return sorted({type(cur)(v) for v in (lo, mid(lo), cur, mid(hi), hi)})


def one(job):
    """One match under many definitions: [tags.compare, ...], the trace read once; None when its file is gone."""
    file, record, changes = job
    try:
        tr = moments.load(file)
    except KeyError:
        return None
    return [tags.compare(detail(tr, DEFAULT.but(**c)), record) for c in changes]


def run(files, saved, changes):
    """[score of every definition] over the matches."""
    jobs = [(f, saved[f]["record"], changes) for f in files]
    if len(jobs) > 1 and len(changes) > 1:
        with multiprocessing.Pool(min(WORKERS, len(jobs))) as pool:
            got = pool.map(one, jobs)
    else:
        got = [one(j) for j in jobs]
    got = [g for g in got if g]
    return [tags.score([g[i] for g in got], draws=500 if len(changes) == 1 else 0) for i in range(len(changes))]


def rate(v, ci=None):
    return "-" if v is None else "%.0f%%%s" % (v, " (%.0f-%.0f)" % tuple(ci) if ci else "")


def table(score):
    print("%-16s %5s %16s %5s %16s %9s  %s" % ("event", "says", "right", "yours", "found", "scramble", "instead"))
    name = lambda k: tags.KINDS.get(k, k) or "nothing"
    for k, r in score.items():
        mix = "; ".join(x for x in (", ".join("you: %s %d" % (name(a), n) for a, n in r["really"]),
                                    ", ".join("metrics: %s %d" % (name(a), n) for a, n in r["instead"])) if x)
        print("%-16s %5d %16s %5d %16s %9d  %s" % (tags.KINDS[k], r["says"], rate(r["right_pct"], r["right_ci"]), r["yours"],
                                                  rate(r["found_pct"], r["found_ci"]), r["scramble"], mix))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sweep", action="store_true")
    ap.add_argument("--held-back", action="store_true")
    a = ap.parse_args()
    saved = datadb.match_labels()
    tune, held = split(saved)
    files = held if a.held_back else tune
    print("%d finished matches: %d to tune on, %d held back" % (len(tune) + len(held), len(tune), len(held)))
    if not files:
        print("nothing to compare yet: tag a whole match on the Lab's Moments page (#/moments)")
    else:
        print()
        table(run(files, saved, [{}])[0])
    old = moments.old_agreement()
    if old and not a.held_back:
        print("\nyes / no clips (before 2026-12-19, exact touches only): " + ", ".join("%s %d/%d" % (k, x, n) for k, (x, n) in sorted(old.items())))
    if not a.sweep or not tune:
        return 0
    print("\nthresholds (right / found, * = now), on the %d matches to tune on" % len(tune))
    tries = [(k, name, v) for k, ths in moments.THRESHOLDS.items() for name, lo, hi in ths for v in values(name, lo, hi)]
    distinct = sorted({(name, v) for _, name, v in tries})
    got = dict(zip(distinct, run(tune, saved, [{name: v} for name, v in distinct])))
    for k, ths in moments.THRESHOLDS.items():
        for name, lo, hi in ths:
            row = ["%s%g=%s/%s" % ("*" if v == getattr(DEFAULT, name) else "", v, rate(got[name, v][k]["right_pct"]), rate(got[name, v][k]["found_pct"]))
                   for v in values(name, lo, hi)]
            print("%-16s %-17s %s" % (tags.KINDS[k], name, "  ".join(row)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
