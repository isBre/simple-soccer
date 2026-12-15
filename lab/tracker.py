"""Experiment tracker: parses evaluation files, keeps one record per evaluation in local/exp/results.jsonl and writes local/exp/results.md
(local/exp: this machine's experiments, soccer/paths.py; never pushed). The tracking database (lab/labdb.py, local/lab.db) indexes them.

Plain files on purpose: the runner, the web dashboard (lab/dashboard.py), the agent CLI (lab/lab.py) and people all read the same ones.
Standard library only, so every one of them can import it.
  exp/queue/<NN>_<name>.json   specs waiting        exp/running/   the spec being trained     exp/done/ exp/failed/ exp/parked/
  exp/runs/<name>/status.json  state of a run (state, update, stop_reason, restarts, effective settings, verdict, cost)
  exp/results.jsonl            one record per evaluation: run, update, kind fast|full, protocol, provenance (git commit, checkpoint hash),
                               league / greedy / head-to-head summaries, behaviour, and every match (paired comparisons)
  exp/results.md               table for humans, regenerated after every evaluation
Comparisons (compare()) are only made within one evaluation protocol (fast and full are never mixed). When both records have the
per-match results they are PAIRED (same opponent, side and seed), which removes most of the noise; otherwise unpaired with a floor
on the standard error.
"""
import hashlib
import json
import math
import os
import re
import subprocess
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from soccer import fileio        # noqa: E402
from soccer.paths import EXP     # noqa: E402  local/exp (soccer/paths.py): this machine's experiments, never pushed
RESULTS = os.path.join(EXP, "results.jsonl")
SCHEMA_VERSION = 2
MIN_SE_PER_MATCH = 0.5          # floor of the per-match spread of points (3/1/0) when a sample shows none (e.g. 8 wins out of 8)


# the experiment defaults (lab/exp_runner.py): every spec's "rewards" override MINIMAL, its "args" override DEFAULTS
MINIMAL = {"pass_individual": 1, "w_recv": 0.1, "w_open": 0.003, "w_key_pass": 0.25, "w_xa": 2.5, "coop_cap": 8, "random_start": 0.6,
           "shaping": 0, "w_keeper": 0, "w_jitter": 0, "w_far": 0, "w_xg": 0, "w_xga": 0, "w_win": 0, "w_draw": 0, "w_tackle": 0,
           "w_goalside": 0, "w_opp_half": 0, "w_compact": 0, "w_wall": 0.02, "w_corner": 0, "w_box": 0}
WALL_ON = 1795001830             # since this moment (2026-11-18, user decision after `anchor_wall_strong`) the minimal set includes w_wall 0.02; earlier runs had 0


def minimal_for(started):
    """The minimal reward set as it was when a run started (so older runs do not show w_wall as a change)."""
    m = dict(MINIMAL)
    if not started or started < WALL_ON:
        m["w_wall"] = 0
    return m

DEFAULTS = {"lr": 5e-5, "updates": 300, "workers_rule": 2, "workers_self": 1, "envs_per_worker": 16, "rollout": 256, "minibatch": 4096,
            "ckpt_every": 25, "fast_every": 100, "elo_pairs": 12, "est_ci": 200, "est_fg": 1, "fast_rules": 0, "learn_threads": 2, "seed": 7,
            "bootstrap_end": 1}
ROLLOUT_ON = 1795503346          # since this moment (2026-11-24, user decision after the batch-size runs `anchor_bigbatch*`) the default rollout is 256; earlier runs had 128
EST_FG_ON = 1796393684          # since this moment (2026-12-04, user decision for speed) an estimated Elo every 100 updates (was 50), played on the
                                 # performance cores (est_fg 1); earlier runs had fast_every 50 and est_fg 0. Speed only, nothing learned changes
BOOTSTRAP_ON = 1796477165       # since this moment (2026-12-05, user decision after the code review) a match cut off by the whistle or the
                                 # step cap is valued on (selfplay.py --bootstrap_end 1: the net sees no clock); earlier runs: terminal (0)


def defaults_for(started):
    """The training defaults as they were when a run started (a resumed or displayed older run keeps rollout 128); None = starting now."""
    d = dict(DEFAULTS)
    if started is not None and not (isinstance(started, (int, float)) and started >= ROLLOUT_ON):
        d["rollout"] = 128
    if started is not None and not (isinstance(started, (int, float)) and started >= EST_FG_ON):
        d["fast_every"], d["est_fg"] = 50, 0
    if started is not None and not (isinstance(started, (int, float)) and started >= BOOTSTRAP_ON):
        d["bootstrap_end"] = 0
    return d


FINISHED = ("done", "diverged", "regressed", "cancelled", "failed")


TRAIN_RE = re.compile(r"^\[(\d+:\d+:\d+)\] sp upd (\d+) \| pts/m vs rules (\S+?)(?:\((\d+)\))? \| vs frozen benchmark (\S+?)(?:\(\d+\))? \| "
                      r"vs league (\S+?)(?:\(\d+\))? \| rew/step (\S+) \| ent (\S+) \| pool \d+ \| (\d+) dec/s sim (\S+)s learn (\S+)s \| (\d+)s")


def _float(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def train_rows(tag):
    """The training progress of a run, one dict per logged update (clock, upd, rules, n_rules, bench, league, rew, ent, dps, sim,
    learn, elapsed), in log order over every (re)start: logs/<tag>_train.jsonl (rl/selfplay.py), or for runs that started before
    that file existed, the progress lines of logs/<tag>.out (whichever has more rows: a resumed old run has both)."""
    rows = []
    try:
        with open(os.path.join(ROOT, "logs", tag + "_train.jsonl"), errors="replace") as f:
            for line in f:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    except OSError:
        pass
    old = []
    try:
        with open(os.path.join(ROOT, "logs", tag + ".out"), errors="replace") as f:
            for line in f:
                m = TRAIN_RE.match(line)
                if m:
                    old.append({"upd": int(m.group(2)), "rules": _float(m.group(3)), "n_rules": int(m.group(4) or 0), "bench": _float(m.group(5)),
                                "league": _float(m.group(6)), "rew": _float(m.group(7)), "ent": _float(m.group(8)), "dps": int(m.group(9)),
                                "sim": _float(m.group(10)), "learn": _float(m.group(11)), "elapsed": int(m.group(12)), "clock": m.group(1)})
    except OSError:
        pass
    return rows if len(rows) >= len(old) else old


def selfplay_args():
    """rl/selfplay_args.py (the training options without torch), loaded from its file."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("selfplay_args", os.path.join(ROOT, "rl", "selfplay_args.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def selfplay_options():
    """Option names rl/selfplay.py accepts."""
    return {a.dest for a in selfplay_args().parser()._actions if a.option_strings and a.dest != "help"}


def net_info(model):
    """The network a run starts from (and trains), read from the game-model JSON next to the checkpoint: {"sizes": [46, 128, 128, 10],
    "label": "46-128-128-10", "params": 24.4k}. None when the file is missing."""
    if not model:
        return None
    path = model if os.path.isabs(model) else os.path.join(ROOT, model)
    path = os.path.splitext(path)[0] + ".json"
    try:
        sizes = json.load(open(path))["sizes"]
    except (OSError, ValueError, KeyError):
        return None
    params = sum(a * b + b for a, b in zip(sizes, sizes[1:]))
    return {"sizes": sizes, "label": "-".join(str(x) for x in sizes), "params": params}


def start_model(spec):
    """The checkpoint (.pt, relative to the project) a spec starts from: "scratch" -> None (a fresh net), "best:<run>" -> that
    run's best checkpoint (out_5v5/ckpt/x_<run>_best.pt: the previous stage of a curriculum), else the path itself."""
    start = spec.get("start", "")
    if start == "scratch":
        return None
    if start.startswith("best:"):
        return "out_5v5/ckpt/x_%s_best.pt" % start[5:]
    return start


def opp_count(spec):
    """Opponents on the pitch in a spec's matches: 0 on an empty pitch ("opp": "none"), else "opp_n" (top level or in "args")
    when it is 0..size-1, else the size."""
    size = int(spec.get("size", 5))
    if spec.get("opp", "rules") == "none":
        return 0
    n = int(spec.get("opp_n", (spec.get("args") or {}).get("opp_n", -1)))
    return n if 0 <= n < size else size


def short_stage(spec):
    """A stage short of NvN (Nv0, 5v1 .. 5v4): estimated at 5v5, keeps its last checkpoint, no regression or plateau stop."""
    return opp_count(spec) < int(spec.get("size", 5))


def expand(spec):
    """A curriculum spec ({"name", "stages": [{"size", "opp", "opp_n", "tag", "updates", ...}, ...], everything else shared}) as
    one spec per stage, in order: <name>_<N>v<M>[_<tag>] (M: 0 on an empty pitch, "opp_n" for fewer opponents, e.g. 5v2; "tag"
    keeps names unique when a size repeats), the first from scratch (unless the spec gives a start), each next one from the
    previous stage's best checkpoint; every stage uses the slots observation (one net for every size) unless the spec names a
    block layout ("obs": "me+ball+mates+opps+flags", every block layout plays every size too). A plain spec: [spec]."""
    if "stages" not in spec:
        return [spec]
    base = {k: v for k, v in spec.items() if k != "stages"}
    out, prev = [], None
    for st in spec["stages"]:
        size, opp = int(st.get("size", 5)), st.get("opp", "rules")
        label = "%dv%d" % (size, opp_count({**st, "size": size, "opp": opp}))
        name = "%s_%s%s" % (spec["name"], label, "_" + str(st["tag"]) if st.get("tag") else "")
        s = {**base, **{k: v for k, v in st.items() if k not in ("args", "rewards", "tag")}, "name": name,
             "obs": base.get("obs", "slots"), "size": size, "opp": opp, "curriculum": spec["name"], "stage": label,
             "args": {**base.get("args", {}), **st.get("args", {})}, "rewards": {**base.get("rewards", {}), **st.get("rewards", {})}}
        s["start"] = "best:" + prev if prev else base.get("start", "scratch")
        out.append(s)
        prev = s["name"]
    return out


def validate_spec(spec, earlier=()):
    """List of problems of an experiment spec (empty = fine). `earlier`: names of runs queued before it in the same batch (a
    curriculum stage may start from the best checkpoint of one of them)."""
    errs = []
    name = spec.get("name", "")
    if not re.fullmatch(r"[a-z0-9][a-z0-9_]{1,40}", str(name)):
        errs.append("name must be 2-41 chars of a-z, 0-9, _")
    elif run_status(name).get("state") in FINISHED or os.path.exists(os.path.join(EXP, "runs", name)) and run_status(name).get("state") != "running":
        errs.append("name %r is already used by a run (pick a new name)" % name)
    start = spec.get("start", "")
    size = int(spec.get("size", 5))
    if not 1 <= size <= 5:
        errs.append("size must be 1..5")
    sa = selfplay_args()
    obs, act = spec.get("obs", "team"), spec.get("act", "")
    try:
        obs = sa.obs_name(obs)
    except Exception as e:                                          # argparse.ArgumentTypeError
        errs.append(str(e))
    try:
        act = sa.act_name(act)
    except Exception as e:
        errs.append(str(e))
    if size != 5 and obs in ("team", "rank", "legacy"):
        errs.append("sizes below 5 need \"obs\": \"slots\" or a block layout (e.g. \"me+ball+mates+opps+flags\")")
    if spec.get("opp", "rules") not in ("rules", "none"):
        errs.append("opp must be \"rules\" or \"none\"")
    if "opp_n" in spec or "opp_n" in (spec.get("args") or {}):
        try:
            n = int(spec.get("opp_n", (spec.get("args") or {}).get("opp_n")))
            if not (n == -1 or 0 <= n <= size):
                errs.append("opp_n must be 0..size (or -1 = size)")
            elif spec.get("opp", "rules") == "none" and n > 0:
                errs.append("opp_n needs \"opp\": \"rules\" (an empty pitch has no opponents)")
        except (TypeError, ValueError):
            errs.append("opp_n must be a whole number")
    if start == "scratch":
        pass
    elif start.startswith("best:"):
        prev = start[5:]
        if prev not in earlier and not os.path.isfile(os.path.join(ROOT, start_model(spec))):
            errs.append("start %r: no such run before it, nor its best checkpoint" % start)
    elif not start or not os.path.isfile(os.path.join(ROOT, start)):
        errs.append("start checkpoint %r not found" % start)
    elif not os.path.isfile(os.path.join(ROOT, start[:-3] + ".json" if start.endswith(".pt") else start)):
        errs.append("start needs its game-model JSON next to it")
    else:                                                           # the start net must have the run's heads (else: rl/distill.py)
        try:
            from soccer.ai.nets.heads import ActSpec, act_of, parse_act
            with open(os.path.join(ROOT, start[:-3] + ".json" if start.endswith(".pt") else start)) as f:
                d = json.load(f)
            have = act_of(d["sizes"][-1], d.get("act", ""))
            want = parse_act(act) if act else ActSpec("dirs9", obs == "slots")
            if have != want:
                errs.append("start %r has the heads %s, the run %s (copy it first: rl/distill.py --act %s)" % (
                    start, have.name, want.name, want.name))
        except (OSError, ValueError, KeyError):
            pass
    opts = selfplay_options()
    for k in list(spec.get("rewards", {})) + list(spec.get("args", {})):
        if k not in opts:
            errs.append("unknown selfplay option %r" % k)
    args = spec.get("args") or {}
    named = [x.strip() for k in ("lineup", "opp_squads") for x in str(args.get(k, "")).split(",") if x.strip()]
    for x in named:                                                 # rl/selfplay.py named_net: a player id, best:<run> or a game model
        if x == "LEARN":
            continue
        if x.startswith("best:"):
            if x[5:] not in earlier and not os.path.isfile(os.path.join(ROOT, "out_5v5", "ckpt", "x_%s_best.json" % x[5:])):
                errs.append("%r: no such run before it, nor its best checkpoint" % x)
        elif x.endswith(".json"):
            if not os.path.isfile(os.path.join(ROOT, x)):
                errs.append("net %r not found" % x)
        else:
            from soccer.game.data import database
            if x not in database().players:
                errs.append("no player %r" % x)
    if args.get("lineup"):
        seats = str(args["lineup"]).split(",")
        if len(seats) != size or [x.strip() for x in seats].count("LEARN") != 1:
            errs.append("lineup needs %d seats, exactly one of them LEARN" % size)
    if spec.get("keep", "best") not in ("best", "last"):
        errs.append("keep must be \"best\" or \"last\"")
    if not 1 <= int(spec.get("updates", DEFAULTS["updates"])) <= 20000:
        errs.append("updates must be 1..20000")
    if spec.get("control") and spec["control"] not in earlier and not (run_status(spec["control"]) or latest_any(spec["control"])):
        errs.append("control run %r does not exist" % spec["control"])
    return errs


def effective(spec, started=None):
    """(rewards, args) a spec really trains with: the defaults (as of `started`, the run's first start; None = now) merged with its overrides."""
    rewards = {**MINIMAL, **spec.get("rewards", {})}
    args = {**defaults_for(started), **{k: spec[k] for k in ("lr", "updates") if k in spec}, **spec.get("args", {})}
    return rewards, args


def latest_any(run):
    return next((r for r in reversed(load_results()) if r["run"] == run), None)


def boot_id():
    """Changes at every reboot: the boot time (macOS kern.boottime) as 8 hex digits, like lab/health_log.py's boot key."""
    try:
        m = re.search(r"sec = (\d+)", subprocess.run(["sysctl", "-n", "kern.boottime"], capture_output=True, text=True, timeout=5).stdout)
    except (OSError, subprocess.SubprocessError):
        return None
    return "%08x" % (int(m.group(1)) & 0xffffffff) if m else None


def _num(pattern, text, cast=float):
    m = re.search(pattern, text)
    return cast(m.group(1)) if m else None


def load_eval(path):
    """An evaluation (rl/eval_checkpoint.py --out path) -> dict: its JSON record (<path without .txt>.json), else the parsed text."""
    try:
        with open(os.path.splitext(path)[0] + ".json") as f:
            return json.load(f)
    except (OSError, ValueError):
        return parse_eval(path)


def parse_eval(path):
    """Evaluation text file (rl/eval_checkpoint.py) -> dict, for files written before the JSON record. Missing parts are
    simply absent."""
    text = open(path).read()
    r = {"league": {}, "greedy": {}, "h2h": {}, "behaviour": {}, "matches": []}
    for line in text.splitlines():
        m = re.match(r"^EVAL (\S+)(?: \| mode (\w+))? \| league games/side (\d+) \| duration (\d+)s \| h2h games/side (\d+)", line)
        if m:
            r["checkpoint"] = m.group(1)
            r["protocol"] = "%s/g%s/d%s" % (m.group(2) or "full", m.group(3), m.group(4))      # what makes league numbers comparable
            r["h2h_games"] = int(m.group(5))
        m = re.match(r"^(greedy )?SUMMARY (\w+)\s*: pts/m (\S+)\s+GF (\S+) GA (\S+)\s+\((\d+) matches\) se (\S+)(?: gd (\S+) gdse (\S+))?", line)
        if m:
            g, gf, ga = m.group(1), float(m.group(4)), float(m.group(5))
            d = {"pts": float(m.group(3)), "se": float(m.group(7)), "gf": gf, "ga": ga, "n": int(m.group(6)),
                 "gd": float(m.group(8)) if m.group(8) else round(gf - ga, 3), "gd_se": float(m.group(9)) if m.group(9) else None}
            (r["greedy"] if g else r["league"])[m.group(2)] = d
        m = re.match(r"^H2H (.+?): W (\d+) D (\d+) L (\d+) \| pts/m (\S+) \| GF/GA (\S+)/(\S+) \| (\d+) matches \| se (\S+)(?: \| gd (\S+) gdse (\S+))?", line)
        if m:
            gf, ga = float(m.group(6)), float(m.group(7))
            r["h2h"][m.group(1)] = {"pts": float(m.group(5)), "se": float(m.group(9)), "gf": gf, "ga": ga, "n": int(m.group(8)),
                                    "w": int(m.group(2)), "d": int(m.group(3)), "l": int(m.group(4)),
                                    "gd": float(m.group(10)) if m.group(10) else round(gf - ga, 3), "gd_se": float(m.group(11)) if m.group(11) else None}
        m = re.match(r"^(greedy )?MATCH (\S+) (\d) (\d+) (\d+) (\d+)", line)
        if m:                                   # [group, opponent, side, seed, goals for, goals against]
            opp = m.group(2)
            group = "h2h" if opp.startswith("h2h:") else ("greedy" if m.group(1) else "league")
            r["matches"].append([group, opp[4:].replace("_", " ") if group == "h2h" else opp, int(m.group(3)), int(m.group(4)), int(m.group(5)), int(m.group(6))])
        if line.startswith("SCOUT "):                          # scouting summary (rl/evaluate.py behaviour_stats): shape, roles, pressing, events
            try:
                r["scout"] = json.loads(line[6:])
            except ValueError:
                pass
        m = re.match(r"^rule-based: (.*)", line)                # the rule bots' numbers in the same matches: the reference
        if m:
            t = m.group(1)
            r.setdefault("behaviour_rule", {}).update({k: v for k, v in {
                "dir_changes_s": _num(r"dir changes/s ([\d.]+)", t), "idle_pct": _num(r"idle (\d+)%", t), "spacing_px": _num(r"teammates spacing (\d+) px", t),
                "keeper_dist_px": _num(r"keeper dist from own goal (\d+) px", t), "passes_match": _num(r"passes/match ([\d.]+)", t),
                "shots_match": _num(r"shots/match ([\d.]+)", t), "key_passes_match": _num(r"key passes/match ([\d.]+)", t),
                "xa_match": _num(r"xA/match ([\d.]+)", t)}.items() if v is not None})
        m = re.match(r"^(greedy )?RL Team: (.*)", line)
        if m and not m.group(1):
            t = m.group(2)
            vals = {"dir_changes_s": _num(r"dir changes/s ([\d.]+)", t), "idle_pct": _num(r"idle (\d+)%", t),
                    "spacing_px": _num(r"teammates spacing (\d+) px", t), "keeper_dist_px": _num(r"keeper dist from own goal (\d+) px", t)}
            r["behaviour"].update({k: v for k, v in vals.items() if v is not None})
        if line.startswith("RL Team: players within 250px"):
            r["behaviour"].update({k: v for k, v in {"passes_match": _num(r"passes/match ([\d.]+)", line), "shots_match": _num(r"shots/match ([\d.]+)", line),
                                                    "key_passes_match": _num(r"key passes/match ([\d.]+)", line), "xa_match": _num(r"xA/match ([\d.]+)", line)}.items() if v is not None})
        m = re.match(r"^(greedy )?(RL Team|rule-based): (.*)", line)     # spacing and calls (rl/evaluate.py behaviour_report)
        if m and not m.group(1):
            t, key = m.group(3), "behaviour" if m.group(2) == "RL Team" else "behaviour_rule"
            vals = {"nn_dist_px": _num(r"nearest-teammate dist (\d+) px", t), "close_pairs": _num(r"pairs closer than 110px ([\d.]+)", t),
                    "pass_to_caller_pct": _num(r"passes to a teammate calling open / run (\d+)%", t),
                    "mates_calling_pct": _num(r"teammates calling at pass kicks (\d+)%", t)}
            if t.startswith("calls "):
                vals["calls_pct"] = {c: float(v) for c, v in re.findall(r"(none|ball|open|run|cover) ([\d.]+)%", t.split("|")[0])}
            r.setdefault(key, {}).update({k: v for k, v in vals.items() if v is not None})
    m = re.search(r"^DONE (\d+)", text, re.M)
    r["seconds"] = int(m.group(1)) if m else None
    return r


def git_commit():
    """(short commit, dirty) of the project, or (None, None)."""
    try:
        c = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=10).stdout.strip()
        d = subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--untracked-files=no", "--", "soccer", "rl", "lab"],
                           capture_output=True, text=True, timeout=10).stdout.strip()
        return c or None, bool(d)
    except (OSError, subprocess.SubprocessError):
        return None, None


def file_hash(path):
    try:
        return hashlib.sha1(open(path, "rb").read()).hexdigest()[:12]
    except OSError:
        return None


def add_result(run, update, kind, path, extra=None):
    """Appends one evaluation to exp/results.jsonl (kind: 'fast' | 'full'), regenerates results.md.
    The numbers come from the JSON record rl/eval_checkpoint.py writes next to the text file; text files without one (written
    before it existed) are parsed."""
    parsed = load_eval(path)
    commit, dirty = git_commit()
    ck = parsed.get("checkpoint")
    rec = {"schema": SCHEMA_VERSION, "id": "%s@u%d:%s:%d" % (run, update, kind, int(time.time())), "time": int(time.time()), "run": run,
           "update": update, "kind": kind, "file": os.path.relpath(os.path.abspath(path), ROOT), "git_commit": commit, "git_dirty": dirty,
           "checkpoint_sha1": file_hash(os.path.join(ROOT, ck)) if ck else None, **parsed, **(extra or {})}
    fileio.append_jsonl(RESULTS, rec)
    write_markdown()
    return rec


_results_cache = {}              # path -> ((mtime_ns, size), records): the dashboard polls every 10 s, the file only grows per evaluation


def load_results():
    """Every evaluation record (a line a crash left half-written is skipped). Parsed again only when the file changed."""
    try:
        st = os.stat(RESULTS)
    except OSError:
        return []
    key = (st.st_mtime_ns, st.st_size)
    hit = _results_cache.get(RESULTS)
    if hit is None or hit[0] != key:
        out = []
        for rec in fileio.read_jsonl(RESULTS):
            if not isinstance(rec, dict) or "run" not in rec:
                continue
            rec.setdefault("protocol", "full/g1/d90" if rec.get("kind") == "full" else "fast/g2/d60")
            rec.setdefault("matches", [])
            out.append(rec)
        hit = _results_cache[RESULTS] = (key, out)
    return [dict(r) for r in hit[1]]


def latest(run, kind="full", update=None, rows=None):
    rows = [r for r in (rows if rows is not None else load_results()) if r["run"] == run and r["kind"] == kind and (update is None or r["update"] == update)]
    return rows[-1] if rows else None


def _pts(gf, ga):
    return 3.0 if gf > ga else (1.0 if gf == ga else 0.0)


def _mean_se(xs):
    n = len(xs)
    if n == 0:
        return None, None
    m = sum(xs) / n
    var = sum((x - m) ** 2 for x in xs) / max(n - 1, 1)
    return m, math.sqrt(var / n)


def p_two_sided(z):
    return math.erfc(abs(z) / math.sqrt(2.0))


def compare(a, b, group="league", subset="all"):
    """Difference a - b of two evaluation records (a = the candidate, b = the reference) in points and goal difference.
    Same protocol only. Paired over identical matches (opponent, side, seed) when both records have them, else unpaired.
    Returns {pts, pts_se, z, p, gd, gd_se, z_gd, n, paired, mde, verdict}; verdict at |z| > 1.96 (no multiple-comparison correction:
    use holm() over a batch of arms)."""
    if a is None or b is None:
        return {"verdict": "unknown", "reason": "missing evaluation"}
    if a.get("protocol") != b.get("protocol"):
        return {"verdict": "incomparable", "reason": "different protocols: %s vs %s" % (a.get("protocol"), b.get("protocol"))}
    ma = {(m[1], m[2], m[3]): m for m in a.get("matches", []) if m[0] == group}
    mb = {(m[1], m[2], m[3]): m for m in b.get("matches", []) if m[0] == group}
    keys = sorted(set(ma) & set(mb))
    if group == "league" and subset != "all":
        keys = []                                              # tiers: per-match tiers are not stored, use the summaries
    out = {}
    if len(keys) >= 8:
        dp = [_pts(ma[k][4], ma[k][5]) - _pts(mb[k][4], mb[k][5]) for k in keys]
        dg = [(ma[k][4] - ma[k][5]) - (mb[k][4] - mb[k][5]) for k in keys]
        (mp, sp), (mg, sg) = _mean_se(dp), _mean_se(dg)
        floor = MIN_SE_PER_MATCH / math.sqrt(len(keys))
        out = {"pts": mp, "pts_se": max(sp, floor), "gd": mg, "gd_se": max(sg, floor), "n": len(keys), "paired": True}
    else:
        src = a["league"] if group == "league" else a.get(group, {})
        ref = b["league"] if group == "league" else b.get(group, {})
        x, y = src.get(subset), ref.get(subset)
        if not x or not y:
            return {"verdict": "unknown", "reason": "no %s/%s summary" % (group, subset)}
        se = lambda s: max(s["se"], MIN_SE_PER_MATCH / math.sqrt(max(s["n"], 1)))
        gse = lambda s: max(s.get("gd_se") or s["se"] * 1.6, MIN_SE_PER_MATCH / math.sqrt(max(s["n"], 1)))
        out = {"pts": x["pts"] - y["pts"], "pts_se": math.hypot(se(x), se(y)), "gd": x["gd"] - y["gd"], "gd_se": math.hypot(gse(x), gse(y)),
               "n": min(x["n"], y["n"]), "paired": False}
    out["z"] = out["pts"] / out["pts_se"]
    out["z_gd"] = out["gd"] / out["gd_se"]
    out["p"] = p_two_sided(out["z"])
    out["mde"] = 2.8 * out["pts_se"]                           # smallest difference detectable at 5% two-sided, 80% power
    out["verdict"] = "better" if out["z"] > 1.96 else ("worse" if out["z"] < -1.96 else "no difference")
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in out.items()}


def holm(pvals, alpha=0.05):
    """Holm-Bonferroni over a batch of comparisons that share a reference: list of booleans 'significant' in input order."""
    order = sorted(range(len(pvals)), key=lambda i: pvals[i])
    sig = [False] * len(pvals)
    for rank, i in enumerate(order):
        if pvals[i] <= alpha / (len(pvals) - rank):
            sig[i] = True
        else:
            break
    return sig


def run_status(name):
    return fileio.read_json(os.path.join(EXP, "runs", name, "status.json"), {}) or {}


def set_status(name, **kw):
    """Updates a run's status.json (atomically). results.md shows the state only, so it is rewritten when the state changes
    (the runner calls this every 30 s with the progress)."""
    st = run_status(name)
    state_before = st.get("state")
    st.update(kw)
    st["name"] = name
    st["updated"] = int(time.time())
    fileio.write_json(os.path.join(EXP, "runs", name, "status.json"), st, indent=1)
    if st.get("state") != state_before:
        write_markdown()


def tag_of(run, st=None):
    """The checkpoint / log prefix of a run: its status's tag (x_<name> for runs of the runner), old_<tag> and start:<stem> entries."""
    st = st if st is not None else run_status(run)
    if st.get("tag"):
        return st["tag"]
    if run.startswith("old_"):
        return run[4:]
    if run.startswith("start:"):
        return re.sub(r"_u\d+$", "", run[6:])
    return "x_" + run


def queue_lock():
    """The queue folder's lock, shared by the runner (picking the next spec) and lab/lab.py queue (add, move, cancel): the runner
    never reads the queue half-renumbered."""
    return fileio.locked(os.path.join(EXP, "queue.lock"))


def json_of(path):
    """game-model JSON next to a checkpoint (.pt) or a model (.json), relative to the project"""
    p = path[:-3] + ".json" if path.endswith(".pt") else path
    return os.path.relpath(os.path.abspath(os.path.join(ROOT, p)), ROOT)


def viewer_cmd(tag, model):
    """The live demo match of a run: lab/live.py (the runner's --viewer and the web app's follow_live start it)."""
    import sys
    return [sys.executable, os.path.join(ROOT, "lab", "live.py"), "--tag", tag, "--start", model]


def viewer_window(tag, model):
    return subprocess.Popen(viewer_cmd(tag, model), cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def viewer_target():
    """(tag, start model) the live demo should show: the running experiment, else the most recently updated one.
    (None, None) when there is none."""
    import glob
    best = None
    for f in glob.glob(os.path.join(EXP, "runs", "*", "status.json")):
        try:
            st = json.load(open(f))
            key = (st.get("state") == "running", os.path.getmtime(f))
            if st.get("tag") and (best is None or key > best[0]):
                best = (key, st["tag"], json_of(st["spec"]["start"]))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return (best[1], best[2]) if best else (None, None)


def write_markdown():
    rows = load_results()
    run_dir = os.path.join(EXP, "runs")
    runs = sorted({r["run"] for r in rows} | (set(os.listdir(run_dir)) if os.path.isdir(run_dir) else set()))
    lines = ["# Experiment results", "", "Updated %s. pts = league points per match (16 rule teams, both sides), gd = goal difference per match, "
             "mean ± standard error. Verdicts compare within one protocol (fast and full are never mixed), paired over identical matches "
             "when possible. `python3 lab/lab.py` gives the same data as JSON." % time.strftime("%Y-%m-%d %H:%M"), "",
             "| run | net | state | update | protocol | pts ± se | gd | GA | vs RL4 | vs RL5 | dir chg/s | idle % | verdict |", "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for run in runs:
        st = run_status(run)
        for kind in ("full", "fast"):
            r = latest(run, kind, rows=rows)
            if not r:
                continue
            a, h, b = r["league"].get("all", {}), r["h2h"], r["behaviour"]
            v = (st.get("verdict") or {}) if kind == "full" else {}
            lines.append("| %s | %s | %s | %s | %s | %s ± %s | %s | %s | %s | %s | %s | %s | %s |" % (
                run, (st.get("net") or net_info(st.get("spec", {}).get("start")) or {}).get("label", "-"), st.get("state", "imported"), r["update"], r.get("protocol"), a.get("pts", "-"), a.get("se", "-"), a.get("gd", "-"), a.get("ga", "-"),
                (h.get("RL Team 4") or {}).get("pts", "-"), (h.get("RL Team 5") or {}).get("pts", "-"),
                b.get("dir_changes_s", "-"), b.get("idle_pct", "-"), ("%s (vs %s)" % (v.get("verdict"), v.get("reference"))) if v.get("verdict") else ""))
    lines += ["", "Runs: " + ", ".join("%s (%s)" % (r, run_status(r).get("state", "imported")) for r in runs), ""]
    fileio.write_text(os.path.join(EXP, "results.md"), "\n".join(lines))
