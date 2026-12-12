"""Experiment runner: takes experiment specs from exp/queue/, trains each one with rl/selfplay.py, evaluates it, decides, repeats.

An experiment is one small JSON file (exp/queue/<NN>_<name>.json), run in file-name order:
  {"name": "win_bonus", "start": "out_5v5/team46_start.pt", "updates": 300, "lr": 5e-5,
   "rewards": {"w_win": 3.0, "w_draw": 1.0}, "notes": "does the win/draw bonus help on top of the minimal set?"}
`rewards` overrides MINIMAL below (goals, passing, cooperation, spacing while attacking, kick discipline); any selfplay option can be given
in "args" (e.g. {"workers_rule": 2}). Per experiment the runner:
  1. estimates the start net's Elo (update 0 of the run); with `fast_rules` 1 also its fixed rule-bot checks (fast + full, cached),
  2. trains; every `fast_every` updates selfplay pauses for a check: an estimated Elo (lab/ladder.py estimate, on while `elo_pairs`
     > 0: pickups with placed players until its 95% interval is within ±`est_ci`, exp/elo_estimates.jsonl), plus the fixed
     rule-bot matches when `fast_rules` is 1,
  3. stops early: `diverged` (training points vs the rule bots fall under 70% of their start value, for a run that starts at 1
     point per match or more; a spec with "diverge": false switches it off, e.g. to see whether a new size recovers from a dip)
     or `regressed`
     (two estimated Elos in a row below the start net's by more than 2 standard errors of the difference; "regress": false switches
     it off, for a run that may trade Elo for a style),
  4. otherwise runs a FULL evaluation (behaviour, scouting) of the last checkpoint and of the one with the highest estimated Elo,
     keeps the better of the two by estimated Elo as the run's best checkpoint (x_<run>_best), makes it the run's player
     (lab/players.py: a net player with a name of its own) and places it: pickups with it in every match until its Elo is within
     ±200. There is no better / worse verdict: a run is judged by its player's squad Elo and player Elo (pickups near its level), which keep settling
     as more matches are played.
Stages short of NvN (an empty pitch, "opp": "none", or fewer opponents, "opp_n" 1..size-1: the drill curriculum 1v0 .. 5v0, 5v1 ..
5v4, docs/training_guide.md) get their estimated Elo at 5v5 every SHORT_EST_EVERY updates (the trend in the real game), have no
regression, plateau or divergence stop, and keep their last checkpoint as their best (it leads to the next stage).
Curricula (phase D): a spec may train another team size ("size" 1..5, "obs": "slots" or a block layout), on an empty pitch ("opp": "none", the 1v0
stage), from a fresh net ("start": "scratch") or from an earlier run's best checkpoint ("start": "best:<run>"), and stop on a
plateau ("plateau": K = stop once K estimated Elos in a row have not beaten the best one by PLATEAU_GAIN, after "min_updates").
`lab.py queue add` turns a curriculum spec ({"name", "stages": [...]}) into one such spec per stage (tracker.expand). Below 5v5
there is no full evaluation: the best checkpoint is the one with the highest estimated Elo at the stage's size (the last one on
an empty pitch, or with "keep": "last"); it becomes the stage's player and is placed in that size's ratings.
Everything is written to exp/ (see lab/tracker.py). After a reboot the runner resumes the running experiment from its last checkpoint.

  lab/run.sh                                         (the usual way: all cores, health sampler, thermal guard; lab/SETUP.md)
  python3 lab/exp_runner.py --loop [--viewer]          (with the venv active, lab/SETUP.md)

While the queue is empty (--loop) it plays rounds of the Elo ranking (lab/ladder.py round: 6 pairs, 2 matches each, 3 niced
workers, a few minutes) and looks at the queue again after each round. `touch local/refine_off` stops that (and the web
app's refining); a finished run is still placed.
At the end of every run (and on an error in a spec) a short summary goes to Telegram when local/telegram.json is set (lab/notify.py).
"""
import argparse
import glob
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

if __name__ == "__main__":      # started in a git worktree: the same command in the main checkout (lab/home.py)
    import runpy
    runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "home.py"))["to_main_checkout"](__file__)
if os.path.realpath(sys.path[0]) == os.path.dirname(os.path.realpath(__file__)):
    del sys.path[0]                 # run as lab/<script>.py: lab/ would come first and lab/lab.py would hide the lab package
from lab import procs, tracker

ROOT, EXP = tracker.ROOT, tracker.EXP
from soccer import fileio            # noqa: E402
from soccer.paths import CKPT, LOGS   # noqa: E402
MINIMAL, DEFAULTS = tracker.MINIMAL, tracker.DEFAULTS
DIVERGE_FRACTION = 0.7          # training points vs the rule bots below this share of their starting value: stop
DIVERGE_MIN = 1.0               # ... only for a run that starts at least this strong (points per match): near 0 the share is noise
REGRESS_SE = 2.0                # estimated Elo below the start net's by more than this many standard errors, twice in a row: stop
SHORT_EST_EVERY = 200           # updates between two estimated Elos of a stage short of NvN (played at 5v5)
PLATEAU_GAIN = 25.0             # Elo: an estimate counts as progress only when it beats the best one so far by this much


def log(msg):
    line = "[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line, flush=True)
    with open(os.path.join(EXP, "runner.log"), "a") as f:
        f.write(line + "\n")


json_of = tracker.json_of


EVAL_TIMEOUT = 4 * 3600         # s: a full evaluation that takes longer is stuck (it takes ~10-20 min)
ESTIMATE_TIMEOUT = 2 * 3600     # s: an estimated Elo (~2-10 min)


def stop_stale_workers():
    """Leftovers of a runner that was killed: the trainer (with its env workers and its estimate), evaluations, the live match.
    Only the process groups this runner recorded (lab/procs.py), never a check someone runs by hand or another checkout's."""
    procs.stop_recorded(log=log)


def evaluate(model, out, mode, refs=None, extra=()):
    """Runs rl/eval_checkpoint.py (blocking). refs: [(name, model)] extra head-to-head opponents. Returns True if the file was written."""
    if os.path.exists(os.path.join(ROOT, out)):
        os.remove(os.path.join(ROOT, out))
    cmd = [sys.executable, os.path.join(ROOT, "rl", "eval_checkpoint.py"), "--model", os.path.join(ROOT, model), "--out", os.path.join(ROOT, out), "--mode", mode, "--paused"]
    for name, ref in refs or []:
        cmd += ["--ref", "%s=%s" % (name, ref)]
    p = procs.run(cmd + list(extra), timeout=EVAL_TIMEOUT, cwd=os.path.join(ROOT, "rl"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if p.returncode == -9:
        log("evaluation of %s timed out after %.0f h" % (model, EVAL_TIMEOUT / 3600))
    return os.path.exists(os.path.join(ROOT, out))


def baseline(start_json):
    """Fast + full evaluation of the start net, done once per start file. Returns its name in exp/results.jsonl."""
    name = "start:" + os.path.basename(start_json)[:-5]
    for kind in ("fast", "full"):
        if tracker.latest(name, kind):
            continue
        out = "logs/sp_eval/%s_%s.txt" % (name.replace(":", "_"), kind)
        log("baseline %s evaluation of %s" % (kind, start_json))
        if evaluate(start_json, out, kind):
            tracker.add_result(name, 0, kind, os.path.join(ROOT, out))
    return name


def selfplay_cmd(spec, tag, start, start_update, started=None):
    """start: the checkpoint to continue from (a resume) or the spec's start (None: a fresh net)."""
    rewards, args = tracker.effective(spec, started)
    first = tracker.start_model(spec)
    cmd = [sys.executable, os.path.join(ROOT, "rl", "selfplay.py"), "--obs", spec.get("obs", "team"), "--start", start or "scratch",
           "--start_update", str(start_update), "--tag", tag, "--eval_every", "0", "--log_every", "2",
           "--size", str(spec.get("size", 5)), "--opp_mode", spec.get("opp", "rules")]
    if first:                                                        # the frozen benchmark is always the net the experiment started from
        cmd += ["--fast_ref", json_of(first), "--baseline", os.path.join(ROOT, first)]
    if spec.get("act"):                                              # the net's action heads (soccer/ai/nets/heads.py)
        cmd += ["--act", spec["act"]]
    if spec.get("opp") == "none" and "workers_self" not in args:
        cmd += ["--workers_self", "0"]
    if "opp_n" in spec and "opp_n" not in args:                     # fewer opponents (5v1 .. 5v4)
        cmd += ["--opp_n", str(spec["opp_n"])]
    if tracker.short_stage(spec):                                    # short of NvN: the estimated Elo in the real game, 5v5,
        own = spec.get("args") or {}                                 # every SHORT_EST_EVERY updates (unless the spec sets them)
        args = {**args, "est_size": own.get("est_size", 5), "fast_every": own.get("fast_every", SHORT_EST_EVERY)}
    for k, v in {**args, **rewards}.items():
        cmd += ["--" + k, str(v)]
    return cmd


def last_checkpoint(tag):
    found = [(int(re.search(r"_u(\d+)\.pt$", p).group(1)), p) for p in glob.glob(os.path.join(CKPT, tag + "_u*.pt"))]
    return max(found) if found else (0, None)


def progress(tag):
    """(update, training points per match vs the rule bots, number of matches) of the last logged update."""
    rows = tracker.train_rows(tag)
    if not rows:
        return 0, None, 0
    r = rows[-1]
    return int(r["upd"]), r.get("rules"), int(r.get("n_rules") or 0)


def elo_estimate(model, tag, update, pairs, size=5, ci=200.0, fg=1):
    """lab/ladder.py estimate of one checkpoint at a team size (blocking): pickups until ±ci. The record, or None. pairs <= 0: off.
    fg 1: on the performance cores (option est_fg, lab/ladder.py --fg)."""
    if pairs <= 0:
        return None
    p = procs.run([sys.executable, os.path.join(ROOT, "lab", "ladder.py"), "estimate", "--model", os.path.join(ROOT, model), "--tag", tag,
                   "--update", str(update), "--ci", str(ci), "--workers", "3", "--size", str(size), "--fg", str(int(fg))],
                  timeout=ESTIMATE_TIMEOUT, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        return json.loads(p.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        log("estimated Elo of %s u%d failed: %s" % (tag, update, p.stdout.strip()[-300:]))
        return None


def sync_tracking():
    """Reads what changed into the tracking database (local/lab.db, lab/labdb.py); never stops the runner."""
    try:
        from lab import labdb
        labdb.sync()
    except Exception as e:
        log("tracking database sync failed: %r" % e)


def keep_best(tag, update):
    """Makes checkpoint `update` the run's best (out_5v5/ckpt/<tag>_best.json/.pt, logs/<tag>_best.json): the ladder entry of the run."""
    src = os.path.join(CKPT, "%s_u%d" % (tag, update))
    if not os.path.exists(src + ".json"):
        return
    fileio.copy(src + ".json", os.path.join(CKPT, tag + "_best.json"))     # atomic: the web app may be loading it
    if os.path.exists(src + ".pt"):
        fileio.copy(src + ".pt", os.path.join(CKPT, tag + "_best.pt"))
    fileio.write_json(os.path.join(LOGS, tag + "_best.json"), {"checkpoint": "%s_u%d" % (tag, update), "update": update, "by": "estimated Elo",
                      "model": os.path.relpath(os.path.join(CKPT, tag + "_best.json"), ROOT)})   # the copy: u<N> files may be pruned


def place_in_ladder(name, size=5):
    """Makes the run's best checkpoint its player (lab/players.py) and places it right away: pickups of the run's size with it in
    every match until its Elo is within ±200 (at most 800 matches; lab/ladder.py place): otherwise a busy queue would leave it
    unrated. Runs even while local/refine_off exists (a finished run is always placed)."""
    t0 = time.time()
    p = procs.run([sys.executable, os.path.join(ROOT, "lab", "ladder.py"), "place", "--run", name, "--size", str(size), "--workers", "3"],
                  timeout=3 * 3600, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if p.returncode == -9:
        log("%s: placing its player timed out" % name)
        return
    log("%s: %s (%.0f s)" % (name, (p.stdout.strip().splitlines() or ["placing failed"])[-1] if p.returncode == 0
                              else "placing failed: " + p.stdout.strip()[-300:], time.time() - t0))


def _paused_for_check(flag):
    """True while the trainer is paused for a check (logs/<tag>_eval_running.json without "parallel": an estimate played next to
    the training does not pause it, rl/selfplay.py)."""
    d = fileio.read_json(flag)
    return d is not None and not d.get("parallel")


def run_experiment(spec_path, viewer=False):
    spec = json.load(open(spec_path))
    name = spec["name"]
    tag = "x_" + name
    st = tracker.run_status(name)
    if os.path.dirname(spec_path) != os.path.join(EXP, "running"):          # a new experiment: check it, then it owns exp/running/
        errs = tracker.validate_spec(spec)
        if errs:
            log("refusing %s: %s" % (os.path.basename(spec_path), "; ".join(errs)))
            shutil.move(spec_path, os.path.join(EXP, "failed", os.path.basename(spec_path)))
            if not st:
                tracker.set_status(name, state="failed", stop_reason="invalid spec", error="; ".join(errs))
            return
        dest = os.path.join(EXP, "running", os.path.basename(spec_path))
        shutil.move(spec_path, dest)
        spec_path = dest
    rewards, args = tracker.effective(spec, st.get("started"))      # a resumed run keeps the defaults it started with
    first = tracker.start_model(spec)                               # None: a fresh net
    size, opp = int(spec.get("size", 5)), spec.get("opp", "rules")
    short = tracker.short_stage(spec)                               # Nv0, 5v1 .. 5v4: estimated at 5v5, the last checkpoint kept
    if first and not os.path.exists(os.path.join(ROOT, first)):    # a curriculum stage whose previous stage left no best checkpoint
        log("refusing %s: its start %s does not exist" % (name, first))
        tracker.set_status(name, state="failed", stop_reason="no start", error="start %s not found" % first, spec=spec)
        shutil.move(spec_path, os.path.join(EXP, "failed", os.path.basename(spec_path)))
        return
    start_json = json_of(first) if first else None
    fast_rules = int(args.get("fast_rules", 1) or 0) if size == 5 and opp == "rules" and not short else 0
    base_name = (baseline(start_json) if fast_rules else "start:" + os.path.basename(start_json)[:-5]) if start_json else None
    base_fast = tracker.latest(base_name, "fast") if base_name else None
    plateau, min_updates = int(spec.get("plateau", 0) or 0), int(spec.get("min_updates", 0) or 0)
    upd_end = int(spec.get("updates", DEFAULTS["updates"]))
    start_update, ckpt = last_checkpoint(tag)
    restarts = st.get("restarts", [])
    boot = tracker.boot_id()
    if ckpt and st.get("state") == "running":
        reason = "reboot" if st.get("boot_id") and st.get("boot_id") != boot else "runner restart"
        restarts.append({"at": int(time.time()), "update": start_update, "reason": reason})
        log("resuming %s from update %d (%s)" % (name, start_update, reason))
        start = os.path.relpath(ckpt, ROOT)
    else:
        start, start_update = first, 0
    elo_pairs = int(args.get("elo_pairs", 0) or 0) if opp == "rules" or short else 0
    est_size = int(args.get("est_size") or (5 if short else size))   # the size the estimated Elo plays
    est_ci = float(args.get("est_ci", 200) or 200)
    est_fg = int(args.get("est_fg", 1))
    from lab import ladder
    if elo_pairs and start_json and not any(e.get("update") == 0 for e in ladder.estimates(run=name)):
        log("%s: estimated Elo of the start net at %dv%d" % (name, est_size, est_size))
        elo_estimate(start_json, tag, 0, elo_pairs, est_size, est_ci, est_fg)
    commit, dirty = tracker.git_commit()
    tracker.set_status(name, state="running", spec=spec, baseline_run=base_name, started=st.get("started", int(time.time())), tag=tag,
                       target_updates=upd_end, effective_rewards=rewards, effective_args=args, seed=args.get("seed"), git_commit=commit,
                       git_dirty=dirty, boot_id=boot, restarts=restarts, control=spec.get("control"), net=tracker.net_info(first),
                       size=size, opp=opp, curriculum=spec.get("curriculum"), stage=spec.get("stage"))
    done = set(st.get("recorded", []))
    done_est = set(st.get("recorded_est", []))
    base_train = st.get("base_train")
    bad_checks = st.get("bad_checks", 0)
    train_s = st.get("train_s", 0.0)
    stop_reason = st.get("stop_pending") or "budget"                # a stop decided before a runner restart still holds
    viewers = []
    cancel_flag = os.path.join(EXP, "running", name + ".cancel")
    no_gain = st.get("no_gain", 0)
    eval_flag = os.path.join(LOGS, tag + "_eval_running.json")
    if os.path.exists(eval_flag):                                   # left by a trainer that was killed during a check
        os.remove(eval_flag)
    if start_update < upd_end and stop_reason == "budget":
        if viewer and start_json:
            viewers.append(procs.start(tracker.viewer_cmd(tag, start_json), cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        out = open(os.path.join(LOGS, tag + ".out"), "a")
        proc = procs.start(selfplay_cmd(spec, tag, os.path.join(ROOT, start) if start else None, start_update, st.get("started")), cwd=ROOT,
                           stdout=out, stderr=subprocess.STDOUT)
        log("started %s (pid %d)" % (name, proc.pid))
        last = time.time()
        try:
            while proc.poll() is None:
                time.sleep(30)
                now = time.time()
                if not _paused_for_check(eval_flag):
                    train_s += now - last                                # wall time spent training (blocking checks excluded)
                last = now
                if viewer and viewers and viewers[-1].poll() is not None:
                    log("viewer closed (exit %s): starting it again" % viewers[-1].returncode)
                    procs.forget(viewers[-1].pid)
                    viewers[-1] = procs.start(tracker.viewer_cmd(tag, start_json), cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                upd, pts, n = progress(tag)
                if pts is not None and n >= 96 and base_train is None:
                    base_train = pts
                for path in sorted(glob.glob(os.path.join(LOGS, "sp_eval", tag + "_u*_fast.txt"))):
                    u = int(re.search(r"_u(\d+)_fast", path).group(1))
                    if u in done:
                        continue
                    done.add(u)
                    rec = tracker.add_result(name, u, "fast", path)
                    c = tracker.compare(rec, base_fast)
                    if c.get("z") is not None:
                        log("%s u%d fast: pts %.2f, vs start %+.2f ± %.2f (%s, z %.1f)" % (name, u, rec["league"]["all"]["pts"], c["pts"], c["pts_se"],
                                                                                         "paired" if c["paired"] else "unpaired", c["z"]))
                ests = ladder.estimates(run=name)
                e0 = next((e for e in ests if e.get("update") == 0), None)
                new_est = False
                for e in ests:                                         # the regression check: estimated Elo against the start net's
                    if not e.get("update") or e["update"] in done_est:
                        continue
                    done_est.add(e["update"])
                    new_est = True
                    best_before = max((x["elo"] for x in ests if x.get("update") and x["update"] < e["update"]), default=None)
                    no_gain = 0 if best_before is None or e["elo"] > best_before + PLATEAU_GAIN else no_gain + 1
                    if e0:
                        z = (e["elo"] - e0["elo"]) / max(1e-9, (e["se"] ** 2 + e0["se"] ** 2) ** 0.5)
                        bad_checks = bad_checks + 1 if z < -REGRESS_SE else 0
                        log("%s u%d estimated Elo %.0f ± %.0f, vs start %+.0f (z %.1f), GF %.2f GA %.2f" % (name, e["update"], e["elo"], 1.96 * e["se"],
                                                                                                        e["elo"] - e0["elo"], z, e["gf"], e["ga"]))
                if new_est:
                    sync_tracking()                                    # a new estimate: the tracking database follows
                tracker.set_status(name, update=upd, train_pts=pts, base_train=base_train, bad_checks=bad_checks, recorded=sorted(done),
                                   recorded_est=sorted(done_est), train_s=round(train_s), no_gain=no_gain)
                if os.path.exists(cancel_flag):
                    stop_reason = "cancelled"
                elif plateau and not short and no_gain >= plateau and upd >= min_updates:
                    stop_reason = "plateau"
                elif spec.get("regress", True) and not short and bad_checks >= 2:
                    stop_reason = "regressed"
                elif spec.get("diverge", True) and not short and pts is not None and base_train and base_train >= DIVERGE_MIN and upd >= start_update + 60 \
                        and n >= 96 and pts < DIVERGE_FRACTION * base_train:
                    stop_reason = "diverged"
                if stop_reason != "budget":
                    log("%s: %s at update %d (training points %.2f, start %.2f) - stopping" % (name, stop_reason, upd, pts or 0, base_train or 0))
                    tracker.set_status(name, stop_pending=stop_reason)  # a runner restart from here on finishes the run, it does not train on
                    break
        finally:                                                       # also after an error in this loop: never leave a trainer behind
            if proc.poll() is None:
                try:
                    os.killpg(proc.pid, signal.SIGINT)                 # lets selfplay close its env workers
                    proc.wait(120)
                except (ProcessLookupError, subprocess.TimeoutExpired):
                    procs.kill_group(proc.pid)
                    proc.wait()
            procs.forget(proc.pid)
            out.close()
            for p in viewers:                                          # the live match
                procs.kill_group(p.pid, grace=5)
                p.wait()
                procs.forget(p.pid)
        if proc.returncode not in (0, None) and stop_reason == "budget" and last_checkpoint(tag)[0] < upd_end:
            stop_reason = "error"
            log("%s: trainer exited with code %s before the end" % (name, proc.returncode))
    stop_stale_workers()
    final_update, final_ckpt = last_checkpoint(tag)
    full_evals = []
    finished = stop_reason in ("budget", "plateau")
    if finished and final_ckpt and (size != 5 or opp != "rules" or short):   # a curriculum stage below 5v5: no full evaluation
        ests = {e["update"]: e for e in ladder.estimates(run=name) if e.get("update")}
        if elo_pairs and final_update not in ests:
            rec = elo_estimate("out_5v5/ckpt/%s_u%d.json" % (tag, final_update), tag, final_update, elo_pairs, est_size, est_ci, est_fg)
            if rec:
                ests[final_update] = rec
        have = [u for u in ests if os.path.exists(os.path.join(CKPT, "%s_u%d.json" % (tag, u)))]
        keep_last = spec.get("keep") == "last" or short                # e.g. spacing: the best-by-Elo pick is an early, unspread one;
        best_u = final_update if keep_last or not have else max(have, key=lambda u: ests[u]["elo"])   # a short stage leads to the next
        keep_best(tag, best_u)
        log("%s: best checkpoint u%d (%s)" % (name, best_u, "the last one (keep: last, or a stage short of NvN)" if keep_last else
                                               "estimated Elo %.0f at %dv%d" % (ests[best_u]["elo"], est_size, est_size) if best_u in ests else "the last one"))
    elif finished and final_ckpt:
        cands = {final_update}
        rows = tracker.load_results()
        ests = {e["update"]: e for e in ladder.estimates(run=name) if e.get("update")}
        if ests:                                                       # also the checkpoint with the highest estimated Elo
            best = max(ests.values(), key=lambda e: e["elo"])
            if os.path.exists(os.path.join(CKPT, "%s_u%d.json" % (tag, best["update"]))):
                cands.add(best["update"])
        else:                                                          # older runs without estimates: the best fast check
            fasts = [r for r in rows if r["run"] == name and r["kind"] == "fast" and r["league"].get("all")]
            if fasts:
                best = max(fasts, key=lambda r: r["league"]["all"]["pts"])
                if os.path.exists(os.path.join(CKPT, "%s_u%d.json" % (tag, best["update"]))):
                    cands.add(best["update"])
        for u in sorted(cands):
            model = "out_5v5/ckpt/%s_u%d.json" % (tag, u)
            out = "logs/sp_eval/%s_u%d.txt" % (tag, u)
            log("%s: full evaluation of update %d" % (name, u))
            if evaluate(model, out, "full", refs=[("start", start_json)] if start_json else []):
                full_evals.append(tracker.add_result(name, u, "full", os.path.join(ROOT, out)))
    if full_evals and elo_pairs:
        ests = {e["update"]: e for e in ladder.estimates(run=name)}
        if final_update not in ests:
            ests[final_update] = elo_estimate("out_5v5/ckpt/%s_u%d.json" % (tag, final_update), tag, final_update, elo_pairs, size, est_ci, est_fg)
        ok = [u for u in {r["update"] for r in full_evals} if ests.get(u)]
        if ok:
            best_u = max(ok, key=lambda u: ests[u]["elo"])
            keep_best(tag, best_u)
            log("%s: best checkpoint u%d (estimated Elo %.0f)" % (name, best_u, ests[best_u]["elo"]))
    eval_s = sum(r.get("seconds") or 0 for r in tracker.load_results() if r["run"] == name)
    state = {"budget": "done", "plateau": "done", "error": "failed"}.get(stop_reason, stop_reason)
    no_player = None
    if state != "failed" and not os.path.exists(os.path.join(CKPT, tag + "_best.json")):
        no_player = ("no estimated Elo (elo_pairs 0)" if not elo_pairs else "no full evaluation succeeded" if finished and size == 5 and opp == "rules"
                     else "no best checkpoint")
        log("%s: no player made from this run (%s)" % (name, no_player))
    tracker.set_status(name, state=state, stop_reason=stop_reason, finished=int(time.time()), final_update=final_update, verdict=None,
                       stop_pending=None, no_player=no_player, cost_hours={"train": round(train_s / 3600, 2), "eval": round(eval_s / 3600, 2)})
    shutil.move(spec_path, os.path.join(EXP, "failed" if state == "failed" else "done", os.path.basename(spec_path)))
    if os.path.exists(cancel_flag):
        os.remove(cancel_flag)
    log("%s finished: %s" % (name, state))
    if os.path.exists(os.path.join(CKPT, tag + "_best.json")) and state != "failed":
        place_in_ladder(name, size=size)
    if state == "done":
        try:                                       # the checkpoints the finished run no longer needs (lab/retention.py)
            from lab import retention
            pr = retention.prune(run=name, dry_run=False)
            log("%s: pruned %d checkpoint files (%.0f MB)" % (name, pr["files"], pr["bytes"] / 1e6))
        except Exception as e:
            log("%s: pruning checkpoints failed: %r" % (name, e))
    sync_tracking()
    try:                                           # a short summary on Telegram (lab/notify.py; local/telegram.json, off without it)
        from lab import notify
        notify.notify_run_end(name, log)
    except Exception as e:
        log("%s: Telegram summary failed: %r" % (name, e))


def next_spec():
    """The running experiment first (resume after a reboot), else the first spec of the queue."""
    running = sorted(glob.glob(os.path.join(EXP, "running", "*.json")))
    if running:
        return running[0]
    queue = sorted(glob.glob(os.path.join(EXP, "queue", "*.json")))
    for p in queue:                                                    # older layout: the running spec stayed in the queue
        try:
            if tracker.run_status(json.load(open(p)).get("name", "")).get("state") == "running":
                dest = os.path.join(EXP, "running", os.path.basename(p))
                shutil.move(p, dest)
                return dest
        except ValueError:
            pass
    return queue[0] if queue else None


LADDER_PAIRS = 6


def ladder_round(size=None, force=False):
    """One round of the ratings (elo/: every size, the one that needs it most unless `size`) while nothing else runs. True if it
    played (so the loop looks at the queue right away). Nothing while local/refine_off exists, unless `force` (placing a run)."""
    from elo.api import rounds_off
    if rounds_off() and not force:
        return False
    t0 = time.time()
    p = procs.run([sys.executable, os.path.join(ROOT, "lab", "ladder.py"), "round", "--pairs", str(LADDER_PAIRS), "--workers", "3"]
                  + (["--size", str(size)] if size else []), timeout=3600, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if p.returncode == -9:
        log("ladder round timed out")
        return False
    first = (p.stdout.strip().splitlines() or [""])[0]
    if p.returncode != 0:
        log("ladder round failed: %s" % p.stdout.strip()[-300:])
        return False
    log("ladder: %s (%.0f s)" % (first, time.time() - t0))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true", help="keep waiting for new specs (the service); default: run the queue once and exit")
    ap.add_argument("--viewer", action="store_true", help="play the live match (headless; the dashboard's Live page shows it)")
    a = ap.parse_args()
    other = procs.read_pid(procs.RUNNER)
    if other and other != os.getpid():
        print("a runner is already running (pid %d, logs/runner.pid)" % other, file=sys.stderr)
        sys.exit(1)
    procs.write_pid(procs.RUNNER, "exp_runner.py")

    def on_term(*_):                                          # pkill / kill: end the jobs too; the run resumes at the next start
        log("runner stopped (signal): ending its jobs, the running experiment resumes at the next start")
        stop_stale_workers()
        procs.clear_pid(procs.RUNNER)
        os._exit(0)

    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGHUP, on_term)
    try:
        for d in ("queue", "running", "runs", "done", "failed", "parked"):
            os.makedirs(os.path.join(EXP, d), exist_ok=True)
        tracker.write_markdown()
        stop_stale_workers()
        while True:
            try:
                with tracker.queue_lock():
                    spec = next_spec()
            except OSError as e:                                  # a spec moved by a queue edit meanwhile: look again
                log("reading the queue failed: %r" % e)
                time.sleep(5)
                continue
            if spec is None:
                if not a.loop:
                    return
                if not ladder_round():
                    time.sleep(60)
                continue
            try:
                run_experiment(spec, a.viewer)
            except Exception as e:                                 # a broken spec must not stop the queue
                log("ERROR in %s: %r" % (spec, e))
                name = None
                try:
                    name = json.load(open(spec)).get("name")
                except (OSError, ValueError):
                    pass
                if name:                                           # a spec file that vanished (a queue edit) is no run of its own
                    tracker.set_status(name, state="failed", stop_reason="error", error=repr(e), stop_pending=None)
                if os.path.exists(spec):
                    shutil.move(spec, os.path.join(EXP, "failed", os.path.basename(spec)))
                stop_stale_workers()
                try:
                    from lab import notify
                    notify.notify_text("❌ runner error in <b>%s</b>: <code>%s</code>" % (notify._e(name or os.path.basename(spec)),
                                                                                    notify._e(repr(e))[:300]), log)
                except Exception:
                    pass
                time.sleep(30)
    finally:
        procs.clear_pid(procs.RUNNER)


if __name__ == "__main__":
    main()
