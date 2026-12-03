"""What the traces (tools/metrics_corpus.py) say about the match metrics' thresholds: the distributions behind each definition and how
the counts move when a threshold moves. Writes docs/match_metrics_data.md (the evidence of docs/match_metrics.md).

  python3 tools/metrics_explore.py [--replays 600] [--sweep 200] [--out docs/match_metrics_data.md]"""
import argparse
import collections
import glob
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import numpy as np                                                        # noqa: E402

from soccer.metrics.analyze import COUNTS, SUMS, analyze, detail          # noqa: E402
from soccer.metrics.defs import DEFAULT, METRICS_VERSION                  # noqa: E402
from soccer.metrics.trace import Trace, infer_touches                     # noqa: E402

FPS = 60.0


def traces_dir():
    import runpy
    return runpy.run_path(os.path.join(ROOT, "tools", "metrics_corpus.py"), run_name="corpus")["traces_dir"]()


def pct(a, qs=(10, 25, 50, 75, 90)):
    a = np.asarray(a, float)
    return " / ".join("%.0f" % v for v in np.percentile(a, qs)) if len(a) else "-"


def hist(a, edges, unit=""):
    a = np.asarray(a, float)
    rows = []
    lo = [-np.inf] + list(edges)
    hi = list(edges) + [np.inf]
    n = max(len(a), 1)
    for l, h in zip(lo, hi):
        c = int(((a >= l) & (a < h)).sum())
        lab = ("< %g%s" % (h, unit)) if l == -np.inf else (("≥ %g%s" % (l, unit)) if h == np.inf else "%g–%g%s" % (l, h, unit))
        rows.append("| %s | %d | %.0f%% | %s |" % (lab, c, 100.0 * c / n, "█" * int(round(40.0 * c / n))))
    return "| range | n | share | |\n|---|---|---|---|\n" + "\n".join(rows)


def kinds_of(tr):
    """Each player's kind: rules / net from the game data; in a human recording the controlled player is 'human'."""
    from soccer.game.data import database
    import runpy
    out = []
    try:
        db = _DB.get("db") or _DB.setdefault("db", runpy.run_path(os.path.join(ROOT, "tools", "metrics_corpus.py"),
                                                                    run_name="corpus")["game_data"]())
    except Exception:
        db = database()
    human = None
    if tr.meta.get("source") == "recording":
        ctrl = tr.meta.get("ctrl") or []
        if ctrl:
            uid = collections.Counter(ctrl).most_common(1)[0]
            if uid[1] >= 0.9 * len(ctrl):
                human = uid[0]
    for p in tr.meta["players"]:
        if human is not None and p["uid"] == human:
            out.append("human")
        elif tr.meta.get("source") == "recording":
            out.append("bot in human match")
        else:
            pl = db.players.get(p.get("id", ""))
            out.append(pl.kind if pl is not None else (p.get("kind") or "?"))
    return out


_DB = {}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--replays", type=int, default=600)
    ap.add_argument("--sweep", type=int, default=200, help="replays used for the threshold sweeps")
    ap.add_argument("--out", default=os.path.join(ROOT, "docs", "match_metrics_data.md"))
    a = ap.parse_args()
    t0 = time.time()
    folder = traces_dir()
    reps = sorted(glob.glob(os.path.join(folder, "replay_*.npz")))[:a.replays]
    hums = sorted(glob.glob(os.path.join(folder, "human_*.npz")))
    L = []
    w = L.append

    # ------------------------------------------------------------ pass 1: every replay, kept details
    kick_kind = collections.Counter()
    kick_kind_by = collections.defaultdict(collections.Counter)
    recv_px, recv_ticks, fail_px, combo_px = [], [], [], []
    spell_len, single_held, single_defl = [], 0, 0
    goal_rows = []
    shots = []
    per_kind = collections.defaultdict(lambda: collections.Counter())
    play_by_kind = collections.Counter()
    goals_total = 0
    for f in reps:
        tr = Trace.load(f)
        m = detail(tr)
        kinds = kinds_of(tr)
        for s in m.sp:
            spell_len.append(s.t1 - s.t0)
            if not s.kicks and s.t1 - s.t0 <= DEFAULT.deflect_ticks:
                if s.defl:
                    single_defl += 1
                else:
                    single_held += 1
        for kc in m.kk:
            kick_kind[kc.kind] += 1
            kick_kind_by[kinds[kc.k]][kc.kind] += 1
            if kc.outcome == "ok" and kc.kind in ("pass", "combo"):
                d = float(np.hypot(*(m.ball_at(kc.recv_tick)[:2] - kc.pos)))
                recv_px.append(d)
                recv_ticks.append(kc.recv_tick - kc.tick)
                if kc.kind == "combo":
                    combo_px.append(d)
            if kc.kind == "pass" and kc.outcome == "lost":
                fail_px.append(kc.length)
            if kc.kind == "shot":
                g = any(e["kind"] == "goal" and e["k"] == kc.k and 0 <= e["tick"] - kc.tick < 200 for e in m.events)
                shots.append((float(np.hypot(kc.pos[0] - (m.ax(kc.team) * m.hw), kc.pos[1])), kc.xg, g, kc.on_target))
        # goals: what happened between the last pass to the scorer and the goal
        for e in m.events:
            if e["kind"] != "goal":
                continue
            goals_total += 1
            k, gt = e["k"], e["tick"]
            passes = [kc for kc in m.kk if kc.kind in ("pass", "combo") and kc.outcome == "ok" and kc.receiver == k and kc.recv_tick <= gt
                      and m.period_of(kc.recv_tick) == m.period_of(gt)]
            row = {"assist": e.get("assist", -1) >= 0, "pass": bool(passes)}
            if passes:
                p = passes[-1]
                between = [s for s in m.sp if p.recv_tick < s.t0 <= gt]
                row["dt"] = gt - p.recv_tick
                row["scorer_touches"] = sum(s.n for s in between if s.k == k) + 1
                row["opp_defl"] = sum(1 for s in between if s.team != m.team[k] and s.defl)
                row["opp_ctrl"] = sum(1 for s in between if s.team != m.team[k] and not s.defl)
                row["mate_ctrl"] = sum(1 for s in between if s.team == m.team[k] and s.k != k and not s.defl)
                row["combo"] = p.kind == "combo"
            goal_rows.append(row)
        for r, kd in zip(m.result["players"], kinds):
            for key in COUNTS + SUMS:
                per_kind[kd][key] += r[key]
            play_by_kind[kd] += m.result["play_ticks"]
    n_rep = len(reps)

    w("# Match metrics: what the data says\n")
    w("Generated by `tools/metrics_explore.py` (metrics version %d, %s). Corpus: **%d replayed 5v5 rated pickups** (exact touches) "
      "and %d recordings of the user's play (touches inferred). %d goals in the replays." %
      (METRICS_VERSION, time.strftime("%Y-%m-%d"), n_rep, len(hums), goals_total))
    w("The definitions and the reasons behind each threshold: `docs/match_metrics.md`.\n")

    # ------------------------------------------------------------ inference
    w("## Touches inferred from 30 Hz positions (the human recordings)\n")
    tp = fn = fp = 0
    by = collections.Counter()
    hit = collections.Counter()
    for f in reps[:60]:
        tr = Trace.load(f)
        rows = np.arange(0, len(tr.tick), 2)
        t = infer_touches(tr.bodies[rows], tr.tick[rows], state=tr.state[rows])
        exact = [(int(x), int(k)) for x, k, kk in tr.touches.tolist() if kk]
        got = {(int(x), int(k)) for x, k, kk in t.tolist() if kk}
        for x, k in exact:
            sp = np.hypot(*tr.bodies[tr.row_of(x + 1), -1, 2:])
            b = "fast (ball leaves at ≥ 5 px/tick: passes, shots)" if sp >= 5 else ("medium (3–5)" if sp >= 3 else "slow (< 3: dribble kicks)")
            by[b] += 1
            h = any((x + d, k) in got for d in (0, 1))
            hit[b] += h
            tp += h
            fn += not h
        fp += sum(1 for x, k in got if not any((x - d, k) in exact for d in (0, 1)))
    w("Replays subsampled to every 2nd tick, kicks inferred and compared with the exact ones (60 matches): precision **%.0f%%** "
      "(inferred kicks that are real), recall by the speed the ball leaves with:\n" % (100.0 * tp / max(tp + fp, 1)))
    w("| kick | n | found |\n|---|---|---|")
    for b in sorted(by):
        w("| %s | %d | %.0f%% |" % (b, by[b], 100.0 * hit[b] / by[b]))
    w("\nSo the old recordings undercount slow dribble kicks (most become body touches); passes and shots are mostly found. "
      "Recordings from version 3 on store exact touches.\n")

    # ------------------------------------------------------------ kicks
    w("## What kicks are\n")
    tot = sum(kick_kind.values())
    w("Every kick of the replays judged by the reach model (`_target`): %.1f kicks per match.\n" % (tot / max(n_rep, 1)))
    cols = ["shot", "pass", "combo", "knock", "clear", "loose"]
    w("| players | kicks | " + " | ".join(cols) + " |\n|---|---|" + "---|" * len(cols))
    for kd, c in sorted(kick_kind_by.items()):
        n = sum(c.values())
        w("| %s | %d | " % (kd, n) + " | ".join("%.0f%%" % (100.0 * c[x] / max(n, 1)) for x in cols) + " |")
    w("")
    w("### Completed passes: distance from kick to reception (combos included)\n")
    w(hist(recv_px, [30, 60, 90, 120, 200, 300, 400], " px"))
    w("\nPercentiles 10/25/50/75/90: %s px; time to reception %s ticks. Failed passes, distance to where the target would "
      "have got it: %s px.\n" % (pct(recv_px), pct(recv_ticks), pct(fail_px)))

    # ------------------------------------------------------------ spells
    w("## Spells and deflections\n")
    w("Spell length (first to last touch, ticks) 10/25/50/75/90: %s. Short spells without a kick (≤ %d ticks): %d deflections, "
      "%d held (the player stayed with the ball: one long contact makes one touch only).\n" %
      (pct(spell_len), DEFAULT.deflect_ticks, single_defl, single_held))

    # ------------------------------------------------------------ goals
    w("## Goals and assists\n")
    gp = [g for g in goal_rows if g["pass"]]
    w("%d goals; %d had a completed pass (or combo) to the scorer earlier in the same period, %d got an assist with the "
      "default rule (%.0f%%).\n" % (len(goal_rows), len(gp), sum(g["assist"] for g in goal_rows),
                                    100.0 * sum(g["assist"] for g in goal_rows) / max(len(goal_rows), 1)))
    if gp:
        w("Between that pass and the goal (goals with such a pass):\n")
        w("- time from the reception to the goal, s: %s" % " / ".join("%.1f" % (v / FPS) for v in np.percentile([g["dt"] for g in gp], [10, 25, 50, 75, 90])))
        w("- the scorer's touches (the reception included): %s" % pct([g["scorer_touches"] for g in gp]))
        w("- opponent deflections: %.0f%% of goals have at least one" % (100.0 * np.mean([g["opp_defl"] > 0 for g in gp])))
        w("- an opponent controlled the ball in between: %.0f%%; a teammate did: %.0f%%" %
          (100.0 * np.mean([g["opp_ctrl"] > 0 for g in gp]), 100.0 * np.mean([g["mate_ctrl"] > 0 for g in gp])))
        w("- the last pass was a combination (shorter than %d px): %.0f%%\n" % (DEFAULT.min_pass_px, 100.0 * np.mean([g["combo"] for g in gp])))

    # ------------------------------------------------------------ shots
    w("## Shots and xG (v1: the angle formula)\n")
    if shots:
        S = np.array(shots, float)
        w("%d shots, %.0f%% on target, %.0f%% scored; mean xG %.2f (calibration: xG sum %.1f vs goals %d).\n" %
          (len(S), 100 * S[:, 3].mean(), 100 * S[:, 2].mean(), S[:, 1].mean(), S[:, 1].sum(), int(S[:, 2].sum())))
        w("| distance to goal | shots | scored | mean xG |\n|---|---|---|---|")
        for lo, hi in ((0, 150), (150, 250), (250, 350), (350, 500), (500, 2000)):
            sel = (S[:, 0] >= lo) & (S[:, 0] < hi)
            if sel.any():
                w("| %d–%d px | %d | %.0f%% | %.2f |" % (lo, hi, sel.sum(), 100 * S[sel, 2].mean(), S[sel, 1].mean()))
        w("\nA fitted xG (phase 4) replaces the formula where the two columns disagree.\n")

    # ------------------------------------------------------------ profiles
    w("## Per 90 s of play, by kind of player\n")
    keys = ["touches", "goals", "assists", "shots", "xg", "xa", "passes_ok", "passes_failed", "combos", "knock_ons", "take_ons_won",
            "take_ons_failed", "dispossessed", "interceptions", "recoveries", "clearances", "blocks", "saves"]
    w("| kind | players·matches | " + " | ".join(keys) + " |\n|---|---|" + "---|" * len(keys))
    for f in hums:
        tr = Trace.load(f)
        r = analyze(tr)
        for row, kd in zip(r["players"], kinds_of(tr)):
            if kd != "human":
                continue
            for key in COUNTS + SUMS:
                per_kind[kd][key] += row[key]
            play_by_kind[kd] += r["play_ticks"]
    for kd in sorted(per_kind):
        f90 = 90.0 * FPS / max(play_by_kind[kd], 1)
        nn = play_by_kind[kd] / (90.0 * FPS)
        w("| %s | %.0f | " % (kd, nn) + " | ".join("%.2f" % (per_kind[kd][k] * f90) for k in keys) + " |")
    w("\nPer player, per 90 s of play (a 5v5 side has five). Human: the player the user controlled (single control only), "
      "touches inferred.\n")

    # ------------------------------------------------------------ sweeps
    w("## How the counts move with each threshold\n")
    w("Per match totals over %d replays; the default in bold.\n" % min(a.sweep, n_rep))
    sw = [Trace.load(f) for f in reps[:a.sweep]]
    show = ["passes_ok", "passes_failed", "combos", "knock_ons", "loose_kicks", "assists", "key_passes", "take_ons_won",
            "take_ons_failed", "interceptions", "recoveries", "own_goals", "saves", "blocks"]
    sweeps = [("min_pass_px", [30.0, 45.0, 60.0, 90.0]), ("aim_px", [25.0, 40.0, 60.0]), ("pass_slack", [0, 20, 45]),
              ("deflect_ticks", [6, 12, 24]), ("assist_ticks", [180, 360, 600]), ("engage_px", [40.0, 55.0, 75.0]),
              ("attempt_ticks", [0, 20, 45]), ("save_horizon", [90, 150, 240]),
              ("win_keep_ticks", [15, 30, 60]), ("carry_ticks", [7, 14, 28])]
    for name, vals in sweeps:
        w("### `%s`\n" % name)
        w("| value | " + " | ".join(show) + " |\n|---|" + "---|" * len(show))
        for v in vals:
            d = DEFAULT.but(**{name: v})
            c = collections.Counter()
            for tr in sw:
                for r in analyze(tr, d)["players"]:
                    for k in show:
                        c[k] += r[k]
            lab = ("**%s**" % v) if v == getattr(DEFAULT, name) else str(v)
            w("| %s | " % lab + " | ".join("%.2f" % (c[k] / max(len(sw), 1)) for k in show) + " |")
        w("")
    with open(a.out, "w") as fh:
        fh.write("\n".join(L) + "\n")
    print("wrote %s (%.0f s)" % (a.out, time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
