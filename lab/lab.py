"""Soccer Lab CLI: the experiment pipeline as compact JSON, for agents (and people). Standard library only; reads the files directly,
so it works even when the dashboard is down. Every command prints one JSON object ({"schema_version", "generated_at", "data"}),
--pretty indents it. Exit code 1 on errors ({"error", "hint"}). The dashboard serves the same data under /api/v1/ (read-only).

  python3 lab/lab.py status                          machine, runner, running experiment (progress, ETA, stalled?), last reboot
  python3 lab/lab.py runs [--state done]             one row per run: settings changed, progress, cost, its player and its Elo
        [--where "w_wall > 0 and seed = 11"] [--sort elo|agf|aga|estimate|<any column or setting>] [--asc] [--group seed] [--limit N]
                                                     --where: SQL over run_view (lab/labdb.py: every run column and every setting)
                                                     --group seed: one row per recipe (the spec without its seed): mean ± sd over seeds
  python3 lab/lab.py query "SELECT ..."              read-only SQL on the tracking database (local/lab.db, lab/labdb.py)
  python3 lab/lab.py db status | sync | rebuild      the tracking database: what is in it, read what changed, start it over
  python3 lab/lab.py ckpt prune [--run NAME] [--yes] checkpoints done runs no longer need: all but _best and the last / best's
                                                    u<N>.json (lab/retention.py; without --yes: the list)
  python3 lab/lab.py backup [--to DIR] [--yes]       copies this machine's data (local/, logs/, kept checkpoints) to DIR (lab/backup.py)
  python3 lab/lab.py run NAME [--tail 20]            one run: status, evaluations (summaries), training / PPO tail
  python3 lab/lab.py evals [--run R] [--kind full] [--protocol full/g1/d90]
  python3 lab/lab.py best [--protocol full/g1/d90] [--k 5]       checkpoints ranked by the lower 95% bound of league points
  python3 lab/lab.py compare A B [--kind full] [--group league|greedy|h2h]   paired difference, z, p, MDE, verdict (same protocol only)
  python3 lab/lab.py ablation [--kind full]          every run vs its reference, Holm-corrected over the batch
  python3 lab/lab.py events [--since 2026-11-16T20:00]   runs started/resumed/finished, evaluations, reboots
  python3 lab/lab.py ranking [--size 5] [--league rl|il]  ratings of one size (elo/, this machine): players (in random sides) and teams, 95% intervals
  python3 lab/lab.py players [sync [--yes]]          every run is a player: who is whose; sync = the backfill (lab/players.py)
  python3 lab/lab.py estimates [--run NAME]          estimated Elo of the checkpoints during training (lab/ladder.py estimate)
  python3 lab/lab.py metrics [--size 5] [--run NAME | --player ID] [--keys goals,xg]   how players play: per 90 s of their
                                                     traced pickups (elo/metrics.py); one player: every metric, interval, percentile
  python3 lab/lab.py queue list | validate F | add F [--position N] | cancel NAME | move NAME N
  python3 lab/lab.py schema                          what every metric means (unit, direction, protocol)
  python3 lab/lab.py ladder archive [--label L] [--yes]   start the Elo ranking over (only when the user asks; matches kept)
Definitions: AGENTS.md and lab/schema.json. The experiments are this machine's (local/exp, soccer/paths.py), never pushed.
"""
import argparse
import datetime
import glob
import json
import os
import re
import shutil
import sqlite3
import sys
import time

if __name__ == "__main__":      # started in a git worktree: the same command in the main checkout (lab/home.py)
    import runpy
    runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "home.py"))["to_main_checkout"](__file__)
if os.path.realpath(sys.path[0]) == os.path.dirname(os.path.realpath(__file__)):
    del sys.path[0]                 # run as lab/<script>.py: lab/ would come first and lab/lab.py would hide the lab package
from lab import boot, tracker
from soccer import fileio   # noqa: E402

ROOT, EXP = tracker.ROOT, tracker.EXP
from soccer.paths import LOGS   # noqa: E402

class LabError(Exception):
    def __init__(self, error, hint=""):
        super().__init__(error)
        self.error, self.hint = error, hint


def iso(ts):
    return datetime.datetime.fromtimestamp(ts).isoformat(timespec="seconds") if ts else None


def num(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def jl(path):
    out = []
    if os.path.exists(path):
        for line in open(path, errors="replace"):
            try:
                out.append(json.loads(line))
            except ValueError:
                pass
    return out


def latest_segment(rows, key="upd"):
    """Rows of a log appended to across restarts: a restart from update N repeats the updates after N, so every row replaces the
    earlier rows at or after its update. Returns the rows in update order."""
    out, last = {}, None
    for r in rows:
        u = r.get(key)
        if u is None:
            continue
        if last is not None and u <= last:
            out = {k: v for k, v in out.items() if k < u}
        out[u] = r
        last = u
    return [out[k] for k in sorted(out)]


def thin(rows, n):
    if len(rows) <= n:
        return rows
    step = len(rows) / n
    out = [rows[int(i * step)] for i in range(n)]
    out[-1] = rows[-1]
    return out


tag_of = tracker.tag_of


def training(tag):
    """Per logged update: training points vs rule bots / frozen start net / own snapshots, reward per step, entropy, speed, seconds
    since the trainer's (re)start (tracker.train_rows)."""
    return latest_segment(tracker.train_rows(tag))


def speed(tr):
    """Seconds per update over the trainer's current start (elapsed restarts at 0 with every restart)."""
    seg = tr[-1:]
    for r in reversed(tr[:-1]):
        if r["elapsed"] >= seg[0]["elapsed"]:
            break
        seg.insert(0, r)
    if len(seg) < 2:
        return None
    a, b = seg[max(0, len(seg) - 30)], seg[-1]
    return (b["elapsed"] - a["elapsed"]) / max(b["upd"] - a["upd"], 1)


# ---------------------------------------------------------------- machine health
_health_cache = {}                # (path, mtime_ns, size, lines) -> rows: the dashboard asks several times per 10 s poll


def health(hours=12.0):
    """Health samples (every 10 s) of the last hours (lab/health_log.py): time (ISO), boot id, temperature, load, free memory, thermal pressure.
    Reads only the end of the log (it grows by ~2 MB a day)."""
    path = os.path.join(LOGS, "health.log")
    try:
        st = os.stat(path)
    except OSError:
        return []
    n = int(hours * 360)
    key = (path, st.st_mtime_ns, st.st_size, n)
    if key in _health_cache:
        return list(_health_cache[key])
    rows = _parse_health(fileio.tail_lines(path, n))
    if len(_health_cache) > 8:
        _health_cache.clear()
    _health_cache[key] = rows
    return list(rows)


def _parse_health(lines):
    rows = []
    for l in lines:
        parts = l.split(" ", 1)
        if len(parts) < 2:
            continue
        d = dict(re.findall(r"(\w+)=([^\s]*)", parts[1]))
        rows.append({"t": parts[0], "boot": d.get("boot"), "temp": num(d.get("temp", "").rstrip("'C")),
                     "load": num(d.get("load")), "mem_mb": num(d.get("memfree", "").rstrip("MB")),
                     "thermal": num(d.get("thermal")), "battery": num(d.get("battery")),
                     "power": d.get("power"), "machine": (d.get("machine") or "").replace("_", " ") or None,
                     "chip": (d.get("chip") or "").replace("_", " ") or None, "cores": num(d.get("cores")),
                     "mem_total_mb": num(d.get("memtotal", "").rstrip("MB")), "temp_src": d.get("temp_src")})
    return rows


THERMAL = ["nominal", "moderate", "heavy", "trapping", "sleeping"]       # macOS thermal pressure levels (CPU slowed from "moderate" up)


def machine(last):
    """What the health box describes: this machine, as its last health sample (lab/health_log.py) shows it."""
    th = last.get("thermal")
    return {"name": last.get("machine") or "This machine", "chip": last.get("chip"),
            "cores": int(last.get("cores") or os.cpu_count() or 4), "mem_total_mb": last.get("mem_total_mb"),
            "temp_label": "Battery temp" if last.get("temp_src") == "battery" else "Temperature", "temp_warn": 40 if last.get("temp_src") == "battery" else 75,
            "thermal": int(th) if th is not None else None, "thermal_text": THERMAL[int(th)] if th is not None and 0 <= th < len(THERMAL) else None,
            "power": last.get("power"), "battery_pct": last.get("battery"), "boot_time": boot.boot_time()}


REBOOT_HOURS = 72                 # how far back the Now and Machine pages look for reboots (Events: as far as its own list goes, at least this)


def reboots(hours=REBOOT_HOURS):
    """The reboots in the last hours of the health log: [{from_boot, to_boot, last_seen (before), back (first sample after), last_sample}].
    Only real ones: the boot ids of one boot may differ (lab/boot.py same_boot). Samples without an id are passed over."""
    out, prev, line = [], None, None           # the id of the last sample that has one, and that sample's line
    for l in fileio.tail_lines(os.path.join(LOGS, "health.log"), int(hours * 360), block=1 << 22):
        m = re.search(r" boot=(\S+)", l)
        if not m or not boot.known(m.group(1)):
            continue
        if prev and m.group(1) != prev and not boot.same_boot(prev, m.group(1)):
            a = _parse_health([line])[0]
            out.append({"from_boot": prev, "to_boot": m.group(1), "last_seen": a["t"], "back": l.split(" ", 1)[0], "last_sample": a})
        prev, line = m.group(1), l
    return out


def cmd_status(_a):
    hl = health(48)
    last = hl[-1] if hl else {}
    mc = machine(last)
    guard = {}
    try:                                                # lab/thermal_guard.py (fanless laptop): the run is paused to cool down
        guard = json.load(open(os.path.join(LOGS, "thermal_guard.json")))
        guard = guard if time.time() - guard.get("updated", 0) < 120 else {}
    except (OSError, ValueError):
        pass
    up = time.time() - mc["boot_time"] if mc["boot_time"] else None
    try:                                               # the runner is a process (lab/run.sh), not a service
        from lab import procs
        active = procs.read_pid(procs.RUNNER) is not None
    except OSError:
        active = None
    running, fresh = None, None
    for p in glob.glob(os.path.join(EXP, "runs", "*", "status.json")):
        st = tracker.run_status(os.path.basename(os.path.dirname(p)))
        if st.get("state") == "running":
            tag = st.get("tag", "x_" + st["name"])
            log_path = os.path.join(LOGS, tag + ".out")
            seen = max(os.path.getmtime(log_path) if os.path.exists(log_path) else 0, os.path.getmtime(p))
            if fresh is not None and seen <= fresh:     # two "running" states (one copied from another computer): the newest output wins
                continue
            fresh = seen
            tr = training(tag)
            spu = speed(tr) if tr else None
            age = time.time() - os.path.getmtime(log_path) if os.path.exists(log_path) else None
            flag = fileio.read_json(os.path.join(LOGS, tag + "_eval_running.json"))
            ev = flag is not None
            blocking = ev and not (isinstance(flag, dict) and flag.get("parallel"))   # an estimate next to training keeps the log going
            running = {"run": st["name"], "update": st.get("update"), "target": st.get("target_updates"), "sec_per_update": round(spu, 1) if spu else None,
                       "eta_hours": round(spu * max(st.get("target_updates", 0) - (st.get("update") or 0), 0) / 3600, 2) if spu else None,
                       "train_pts_vs_rules": st.get("train_pts"), "train_pts_at_start": st.get("base_train"), "evaluating": blocking,
                       "estimating": ev and not blocking,
                       "log_age_s": round(age) if age is not None else None, "stalled": bool(age is not None and age > 900 and not blocking and not guard.get("paused")),
                       "thermal_pause": guard if guard.get("paused") else None,
                       "thermal_cool": guard if guard.get("cool") and not guard.get("paused") else None,   # eased off to the efficiency cores
                       "bad_checks": st.get("bad_checks", 0), "restarts": st.get("restarts", []), "started": iso(st.get("started"))}
    queue = sorted(os.path.basename(p) for p in glob.glob(os.path.join(EXP, "queue", "*.json")))
    rb = reboots()
    return {"machine": {"uptime_hours": round(up / 3600, 2) if up else None, "boot_id": boot.boot_id() or last.get("boot"), "last_sample": last.get("t"),
                   "temp_c": last.get("temp"), "load_1m": last.get("load"),
                   "mem_free_mb": last.get("mem_mb"), **mc},
            "runner": {"active": active, "running": running, "queue": queue},
            "last_reboot": rb[-1] if rb else None}


# ---------------------------------------------------------------- runs and evaluations
def eval_row(r):
    a = r["league"].get("all", {})
    g = r.get("greedy", {}).get("all", {})
    return {"id": r.get("id"), "run": r["run"], "update": r["update"], "kind": r["kind"], "protocol": r.get("protocol"),
            "pts": a.get("pts"), "se": a.get("se"), "lcb95": round(a["pts"] - 1.96 * a["se"], 3) if a else None, "gd": a.get("gd"),
            "gd_se": a.get("gd_se"), "gf": a.get("gf"), "ga": a.get("ga"), "n": a.get("n"),
            "greedy_pts": g.get("pts"), "greedy_ga": g.get("ga"),
            "h2h": {k: {"pts": v["pts"], "se": v["se"], "gd": v["gd"], "n": v["n"]} for k, v in r.get("h2h", {}).items()},
            "style": {k: v for k, v in (r.get("scout") or {}).items() if not isinstance(v, (list, dict))},
            "behaviour": r.get("behaviour", {}), "behaviour_rule_bots": r.get("behaviour_rule", {}), "paired_matches": len(r.get("matches", [])), "git_commit": r.get("git_commit"),
            "checkpoint": r.get("checkpoint"), "file": r.get("file"), "eval_seconds": r.get("seconds"), "time": iso(r.get("time"))}


def all_runs():
    rows = tracker.load_results()
    names = list(dict.fromkeys([r["run"] for r in rows] + sorted(os.listdir(os.path.join(EXP, "runs")) if os.path.isdir(os.path.join(EXP, "runs")) else [])))
    return rows, names


def run_row(name, rows):
    st = tracker.run_status(name)
    spec = st.get("spec") or {}
    ev = [r for r in rows if r["run"] == name]
    full = next((r for r in reversed(ev) if r["kind"] == "full"), None)
    fast = next((r for r in reversed(ev) if r["kind"] == "fast"), None)
    from lab import ladder
    est = ladder.estimates(run=name)
    rewards = st.get("effective_rewards") or {}
    mn = tracker.minimal_for(st.get("started"))
    changed = {k: v for k, v in rewards.items() if mn.get(k) != v}
    return {"name": name, "state": st.get("state", "imported" if name.startswith(("old_", "start:")) else "reference" if name.startswith("team:") else "unknown"),
            "notes": spec.get("notes", ""), "start": spec.get("start"), "control": spec.get("control"),
            "size": spec.get("size", 5), "stage": spec.get("stage"), "curriculum": spec.get("curriculum"),
            "net": (st.get("net") or tracker.net_info(spec.get("start") or ("out_5v5/ckpt/" + name[6:] if name.startswith("start:") else None)) or {}).get("label"),
            "rewards_changed_vs_minimal": changed if rewards else spec.get("rewards", {}), "seed": st.get("seed"),
            "update": st.get("update"), "target": st.get("target_updates"), "stop_reason": st.get("stop_reason"),
            "restarts": len(st.get("restarts", [])), "verdict": st.get("verdict"), "cost_hours": st.get("cost_hours"),
            "started": iso(st.get("started")), "finished": iso(st.get("finished")),
            "latest_full": eval_row(full) if full else None, "latest_fast": eval_row(fast) if fast else None,
            "elo_estimate": est_row(est[-1]) if est else None, "elo_estimates": len(est),
            "player": player_info(name, st, spec.get("size", 5))}


def player_info(name, st, size=5):
    """The run's player (every finished run's best checkpoint is a net player, lab/players.py) at the run's size: its player Elo
    (pickups near its level) {id, name, elo, se, lo, hi, games, placed, agf, aga}, its squad's Elo (copies of it against other squads, SQUAD_KEYS:
    squad_elo ...) and its grade, or None (no player yet, or no ratings here)."""
    try:
        from lab import ladder
        r = ladder.run_entry(name, ladder.rows_cached(size), st)
    except Exception:                                  # no numpy, no database yet
        return None
    if r is None:
        return None
    return {"id": r.get("via") or r["id"], "name": r["name"], **{k: r.get(k) for k in ("elo", "se", "lo", "hi", "games", "placed", "agf", "aga")},
            **{k: r.get(k) for k in SQUAD_KEYS + GRADE_KEYS}}


GRADE_KEYS = ("grade", "grade_lo", "grade_hi", "grade_n")    # how well it plays on average, 3-10 (elo/metrics.py grades): next to the Elo, never instead
SQUAD_KEYS = ("squad_elo", "squad_lo", "squad_hi", "squad_games", "squad_placed", "squad_agf", "squad_aga")   # the player's squad
                                                       # (copies of it against squads, elo/roster.py): its own scale, never compared with the Elo


def est_row(e, matches=False):
    """An estimated-Elo record without its match list (unless matches)."""
    return {k: v for k, v in e.items() if matches or k != "matches"}


def cmd_estimates(a):
    from lab import ladder
    return [est_row(e, a.matches) for e in ladder.estimates(run=a.run, matches=bool(a.matches and a.run))]


PLAYER_KEYS = ("elo", "se", "lo", "hi", "games", "agf", "aga", "grade", "squad_elo", "squad_agf", "squad_aga")


def sort_value(r, key, extra):
    """The value a run row is sorted by: its player's Elo / agf / aga ..., its latest estimate, one of its own columns, or one of its
    settings (from the tracking database)."""
    if key in PLAYER_KEYS:
        return (r.get("player") or {}).get(key)
    if key == "estimate":
        return (r.get("elo_estimate") or {}).get("elo")
    if key in r and not isinstance(r[key], (dict, list)):
        return r[key]
    return ((extra or {}).get(r["name"]) or {}).get("params", {}).get(key)


def _sorted(out, key, asc, extra):
    have = [r for r in out if isinstance(sort_value(r, key, extra), (int, float, str))]
    rest = [r for r in out if r not in have]
    kinds = {type(sort_value(r, key, extra)) is str for r in have}
    if len(kinds) > 1:
        have.sort(key=lambda r: str(sort_value(r, key, extra)), reverse=not asc)
    else:
        have.sort(key=lambda r: sort_value(r, key, extra), reverse=not asc)
    return have + rest


def _mean_sd(xs):
    xs = [x for x in xs if isinstance(x, (int, float))]
    if not xs:
        return None, None
    m = sum(xs) / len(xs)
    sd = (sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5 if len(xs) > 1 else None
    return round(m, 3), (round(sd, 3) if sd is not None else None)


def group_seeds(out, extra):
    """One row per recipe (the spec without name, notes, control and seed; lab/labdb.py recipe): its runs, seeds and the mean ± sd
    of their players' Elo, agf and aga and of their latest estimated Elo. A difference between two recipes smaller than the sd
    over seeds is noise."""
    groups = {}
    for r in out:
        x = (extra or {}).get(r["name"]) or {}
        groups.setdefault(x.get("recipe") or "run:" + r["name"], []).append((r, x))
    res = []
    for key, members in groups.items():
        rs = [m[0] for m in members]
        g = {"recipe": key, "n": len(rs), "runs": [r["name"] for r in rs], "seeds": [r.get("seed") for r in rs],
             "states": sorted({r["state"] for r in rs})}
        for k in ("elo", "squad_elo", "grade", "agf", "aga"):
            g[k], g[k + "_sd"] = _mean_sd([(r.get("player") or {}).get(k) for r in rs])
        g["estimate"], g["estimate_sd"] = _mean_sd([(r.get("elo_estimate") or {}).get("elo") for r in rs])
        rj = members[0][1].get("recipe_json")
        g["spec"] = json.loads(rj) if rj else None
        res.append(g)
    return res


def cmd_runs(a):
    for k, v in (("where", None), ("group", None), ("sort", None), ("asc", False), ("limit", None)):
        if not hasattr(a, k):                     # called by the dashboard with only --state
            setattr(a, k, v)
    rows, names = all_runs()
    extra = None
    if a.where or a.group or a.sort:
        from lab import labdb
        try:
            labdb.sync(checkpoints=False)
            if a.where:
                keep = set(labdb.run_names(a.where))
                names = [n for n in names if n in keep]
            extra = labdb.run_extra(names)
        except sqlite3.Error as e:
            raise LabError("tracking database: %s" % e, 'the columns: python3 lab/lab.py query "SELECT * FROM run_view LIMIT 1"')
    out = [run_row(n, rows) for n in names]
    if a.state:
        out = [r for r in out if r["state"] == a.state]
    if a.group == "seed":
        out = group_seeds(out, extra)
        key = a.sort if a.sort in ("elo", "squad_elo", "grade", "agf", "aga", "estimate", "n") else "elo"
        out = _sorted(out, key, a.asc, None)
    elif a.sort:
        out = _sorted(out, a.sort, a.asc, extra)
    return out[:a.limit] if a.limit else out


def cmd_query(a):
    from lab import labdb
    try:
        labdb.sync(checkpoints=False)
        return labdb.query(a.sql, limit=a.limit)
    except (sqlite3.Error, ValueError) as e:
        raise LabError("query: %s" % e, "SELECT / WITH only; tables: runs, params, metrics, evaluations, estimates, estimate_matches, "
                                        "checkpoints, run_view (lab/labdb.py)")


def cmd_db(a):
    from lab import labdb
    if a.action == "sync":
        return labdb.sync()
    if a.action == "rebuild":
        return labdb.rebuild()
    return labdb.status()


def cmd_ckpt(a):
    from lab import retention
    out = retention.prune(run=a.run, dry_run=not a.yes)
    if a.yes:
        audit("ckpt_prune", run=a.run, files=out["files"], bytes=out["bytes"])
    return out


def cmd_backup(a):
    from lab import backup
    out = backup.backup(a.to, dry_run=not a.yes)
    if a.yes:
        audit("backup", to=out["to"], files=out["copied"], bytes=out["copied_bytes"])
    return out


def cmd_data(a):
    from soccer.game import datadb
    return datadb.sync() if a.action == "sync" else datadb.status()


def cmd_run(a):
    rows, names = all_runs()
    if a.name not in names:
        raise LabError("unknown run %r" % a.name, "python3 lab/lab.py runs lists the runs")
    st = tracker.run_status(a.name)
    tag = tag_of(a.name, st)
    tr = training(tag)
    ppo = latest_segment(jl(os.path.join(LOGS, tag + "_ppo.jsonl")))
    terms = latest_segment([{"upd": t["upd"], **t["terms"]} for t in jl(os.path.join(LOGS, tag + "_terms.jsonl"))])
    return {**run_row(a.name, rows), "status": st, "tag": tag, "config": json.load(open(os.path.join(LOGS, tag + "_config.json")))
            if os.path.exists(os.path.join(LOGS, tag + "_config.json")) else None,
            "evals": [eval_row(r) for r in rows if r["run"] == a.name], "training_tail": tr[-a.tail:], "ppo_tail": ppo[-a.tail:],
            "reward_terms_tail": terms[-a.tail:], "sec_per_update": speed(tr) if tr else None}


def cmd_evals(a):
    rows = tracker.load_results()
    return [eval_row(r) for r in rows if (not a.run or r["run"] == a.run) and (not a.kind or r["kind"] == a.kind)
            and (not a.protocol or r.get("protocol") == a.protocol)]


def cmd_best(a):
    rows = [r for r in tracker.load_results() if r.get("protocol") == a.protocol and r["league"].get("all")]
    ranked = sorted((eval_row(r) for r in rows), key=lambda e: e["lcb95"], reverse=True)
    return {"protocol": a.protocol, "ranked_by": "lcb95 = pts - 1.96 se (league, all 16 rule teams)", "top": ranked[:a.k]}


def pick(rows, run, kind, update=None):
    cands = [r for r in rows if r["run"] == run and r["kind"] == kind and (update is None or r["update"] == update)]
    if not cands:
        raise LabError("no %s evaluation of %r%s" % (kind, run, "" if update is None else " at update %d" % update),
                       "python3 lab/lab.py evals --run %s" % run)
    return cands[-1]


def cmd_compare(a):
    rows = tracker.load_results()
    x, y = pick(rows, a.a, a.kind, a.ua), pick(rows, a.b, a.kind, a.ub)
    return {"a": {"run": x["run"], "update": x["update"]}, "b": {"run": y["run"], "update": y["update"]}, "protocol": x.get("protocol"),
            "group": a.group, "difference_a_minus_b": tracker.compare(x, y, a.group if a.group != "h2h" else "h2h"),
            "a_summary": eval_row(x), "b_summary": eval_row(y)}


def cmd_ablation(a):
    rows, names = all_runs()
    out = []
    for n in names:
        st = tracker.run_status(n)
        v = st.get("verdict")
        if not v or v.get("p") is None:
            continue
        out.append({"run": n, "reference": v.get("reference"), "update": v.get("update"), "rewards_changed": run_row(n, rows)["rewards_changed_vs_minimal"],
                    "d_pts": v.get("pts"), "se": v.get("pts_se"), "z": v.get("z"), "p": v.get("p"), "d_gd": v.get("gd"), "paired": v.get("paired"),
                    "mde": v.get("mde"), "cost_hours": st.get("cost_hours")})
    sig = tracker.holm([r["p"] for r in out])
    for r, s in zip(out, sig):
        r["significant_holm"] = s
        r["verdict"] = ("better" if r["d_pts"] > 0 else "worse") if s else "no difference"
    return {"note": "each run vs its reference (control run or start net), Holm-corrected over these %d comparisons" % len(out), "rows": out}


def cmd_events(a):
    since = a.since or (datetime.datetime.now() - datetime.timedelta(days=1)).isoformat(timespec="seconds")
    ev = []
    log = os.path.join(EXP, "runner.log")
    if os.path.exists(log):
        for l in open(log, errors="replace"):
            m = re.match(r"^\[(\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d)\] (.*)", l.rstrip())
            if m:
                t = m.group(1) + "T" + m.group(2)
                kind = next((k for k, pat in (("started", r"^started "), ("resumed", r"^resuming "), ("finished", r" finished: "), ("fast_check", r" fast: "), ("estimate", r" estimated Elo \d"),
                                              ("stopped", r" - stopping"), ("error", r"^ERROR|exited with code"), ("baseline", r"^baseline "),
                                              ("full_eval", r"full evaluation")) if re.search(pat, m.group(3))), "info")
                ev.append({"t": t, "kind": kind, "text": m.group(3)})
    for r in tracker.load_results():
        ev.append({"t": iso(r.get("time")), "kind": "eval_recorded", "text": "%s u%d %s %s pts %s" % (r["run"], r["update"], r["kind"], r.get("protocol"),
                                                                                                    r["league"].get("all", {}).get("pts"))})
    try:                                               # as far back as the list itself
        hours = (datetime.datetime.now() - datetime.datetime.fromisoformat(since[:19])).total_seconds() / 3600
    except ValueError:                                 # a partial date ("2026-12"): the whole log
        hours = 24 * 3660
    for rb in reboots(max(hours, REBOOT_HOURS)):
        ev.append({"t": rb["back"], "kind": "reboot", "text": "%s rebooted (last sample %s, load %s, free %s MB, temp %s)" % (
            machine(rb["last_sample"])["name"], rb["last_seen"], rb["last_sample"]["load"], rb["last_sample"]["mem_mb"], rb["last_sample"]["temp"])})
    return sorted((e for e in ev if e["t"] and e["t"] >= since), key=lambda e: e["t"])


# ---------------------------------------------------------------- queue (writes: local files only, audited)
def audit(action, **kw):
    fileio.append_jsonl(os.path.join(EXP, "audit.jsonl"), {"t": iso(time.time()), "action": action, **kw})


def queue_files():
    """The queued specs in order. A renumbering that a crash interrupted left .tmp_NN files: they go back into the queue."""
    for t in sorted(glob.glob(os.path.join(EXP, "queue", ".tmp_*"))):
        try:
            os.replace(t, os.path.join(EXP, "queue", "99_%s.json" % json.load(open(t))["name"]))
        except (OSError, ValueError, KeyError):
            pass
    return sorted(glob.glob(os.path.join(EXP, "queue", "*.json")))


def renumber(files):
    """Rewrites the queue order as NN_name.json (two-step rename, so names never collide). Called under the queue lock."""
    tmp = []
    for i, f in enumerate(files):
        t = os.path.join(EXP, "queue", ".tmp_%02d" % i)
        os.replace(f, t)
        tmp.append((t, json.load(open(t))["name"]))
    for i, (t, name) in enumerate(tmp):
        os.replace(t, os.path.join(EXP, "queue", "%02d_%s.json" % (i + 1, name)))


def cmd_queue(a):
    """The queue (exp/queue): read and changed under the lock the runner takes to pick the next spec (lab/exp_runner.py queue_lock)."""
    queue_lock = tracker.queue_lock
    if a.action == "list":
        return _queue(a)
    with queue_lock():
        return _queue(a)


def _queue(a):
    if a.action == "list":
        out = []
        for f in queue_files():
            spec = json.load(open(f))
            rewards, args = tracker.effective(spec)
            out.append({"file": os.path.basename(f), "name": spec["name"], "start": spec.get("start"), "net": (tracker.net_info(spec.get("start")) or {}).get("label"), "updates": args["updates"], "lr": args["lr"],
                        "seed": args["seed"], "rewards_changed_vs_minimal": spec.get("rewards", {}), "args": spec.get("args", {}),
                        "control": spec.get("control"), "notes": spec.get("notes", "")})
        running = [json.load(open(f))["name"] for f in glob.glob(os.path.join(EXP, "running", "*.json"))]
        return {"running": running, "queued": out, "parked": sorted(os.path.basename(f) for f in glob.glob(os.path.join(EXP, "parked", "*.json")))}
    if a.action in ("validate", "add"):
        if not a.arg:
            raise LabError("give a spec file", "python3 lab/lab.py queue %s spec.json" % a.action)
        specs = tracker.expand(json.load(open(a.arg)))         # a curriculum: one spec per stage, in order
        taken = {json.load(open(f))["name"] for f in queue_files() + glob.glob(os.path.join(EXP, "running", "*.json"))}
        errs, earlier = [], list(taken)                       # a spec may start from (or name in its line-up) a run that waits before it
        for spec in specs:
            errs += [("%s: %s" % (spec.get("name"), e)) if len(specs) > 1 else e for e in tracker.validate_spec(spec, earlier)]
            if spec.get("name") in taken:
                errs.append("a spec named %r is already queued or running" % spec.get("name"))
            earlier.append(spec.get("name"))
        if a.action == "validate" or errs:
            if errs and a.action == "add":
                raise LabError("invalid spec: " + "; ".join(errs), "fix the spec, then python3 lab/lab.py queue validate FILE")
            return {"valid": not errs, "errors": errs, "stages": [s["name"] for s in specs] if len(specs) > 1 else None,
                    "effective": dict(zip(("rewards", "args"), tracker.effective(specs[0])))}
        files = queue_files()
        pos = min(max((a.position or len(files) + 1) - 1, 0), len(files))
        for k, spec in enumerate(specs):
            dest = os.path.join(EXP, "queue", "99_%s.json" % spec["name"])
            fileio.write_json(dest, spec, indent=1)
            files.insert(pos + k, dest)
        renumber(files)
        audit("queue_add", name=specs[0].get("curriculum") or specs[0]["name"], stages=[s["name"] for s in specs] if len(specs) > 1 else None, position=a.position)
        return _queue(argparse.Namespace(action="list"))
    if a.action == "cancel":
        running = {json.load(open(f))["name"]: f for f in glob.glob(os.path.join(EXP, "running", "*.json"))}
        if a.arg in running:
            open(os.path.join(EXP, "running", a.arg + ".cancel"), "w").write(iso(time.time()))
            audit("cancel_running", name=a.arg)
            return {"cancelling": a.arg, "note": "the runner stops it within 30 s (state 'cancelled', no full evaluation)"}
        for f in queue_files():
            if json.load(open(f))["name"] == a.arg:
                shutil.move(f, os.path.join(EXP, "parked", os.path.basename(f)))
                renumber(queue_files())
                audit("park", name=a.arg)
                return {"parked": a.arg, "note": "moved to exp/parked/ (requeue with: queue add exp/parked/<file>)"}
        raise LabError("%r is neither running nor queued" % a.arg, "python3 lab/lab.py queue list")
    if a.action == "move":
        files = queue_files()
        idx = next((i for i, f in enumerate(files) if json.load(open(f))["name"] == a.arg), None)
        if idx is None or not a.position:
            raise LabError("usage: queue move NAME --position N (NAME must be queued)", "python3 lab/lab.py queue list")
        f = files.pop(idx)
        files.insert(min(max(a.position - 1, 0), len(files)), f)
        renumber(files)
        audit("queue_move", name=a.arg, position=a.position)
        return _queue(argparse.Namespace(action="list"))
    raise LabError("unknown queue action %r" % a.action, "list | validate | add | cancel | move")


def cmd_ranking(a):
    """The ratings of one size (elo/, this machine's local database; 5v5 by default): rating with 95% interval, games, record."""
    from lab import ladder
    r = ladder.ranking(getattr(a, "size", None) or 5)
    rows = r["rows"] if not a.league else [x for x in r["rows"] if x["league"] == a.league]
    keep = ("rank", "id", "name", "entry", "league", "kind", "elo", "lo", "hi", "games", "w", "d", "l", "agf", "aga", "agf_se", "aga_se",
            "gf", "ga", "run", "placed", "made", "squad_of", "position") + SQUAD_KEYS + GRADE_KEYS
    return {"protocol": r["protocol"], "size": r["size"], "matches": r["matches"], "stale": r["stale"], "last": r["last"], "rounds_off": r["off"],
            "grades": r.get("grades"), "rows": [{k: x.get(k) for k in keep} for x in rows]}


def cmd_ladder(a):
    """Starts the ratings over, when the user decides: `ladder archive` shows what would move, `ladder archive --yes` moves this
    machine's database (local/elo.db) to local/elo_archive/<date>[_<label>].db (kept, no longer counted; audited)."""
    from elo import api as elo_api
    if a.action != "archive":
        raise LabError("unknown ladder action %r" % a.action, "python3 lab/lab.py ladder archive [--label NAME] [--yes]")
    info = elo_api.archive(a.label or "", dry_run=not a.yes)
    if not info["files"]:
        raise LabError("nothing to archive: no ratings database on this machine", "python3 -m elo status")
    if not a.yes:
        return {"dry_run": True, "would_archive": info,
                "hint": "this starts the ratings over (every entry back to the prior, placement games first); add --yes to do it"}
    audit("ladder_archive", folder=info["to"], matches=info["matches"], label=info["label"])
    return {"archived": info}


def cmd_players(a):
    """Every run is a player. `players`: who is whose (run -> net player, with its 5v5 Elo in random sides); `players sync`: the
    backfill (a player for every finished run with a best checkpoint and every models/ net without one); without --yes only
    what it would do."""
    from lab import players
    if a.action == "sync":
        out = players.sync(dry_run=not a.yes)
        made = [x for x in out if x["action"] != "same"]
        if a.yes and made:
            audit("players_sync", created=sum(1 for x in made if x["action"] == "created"), updated=sum(1 for x in made if x["action"] == "updated"))
        return {"dry_run": not a.yes, "changes": made, "unchanged": len(out) - len(made),
                **({"hint": "add --yes to write them (data/players/nets/, models/)"} if not a.yes and made else {})}
    rows = players.table()
    try:
        from lab import ladder
        table = ladder.rows_cached(5)                  # once, not once per player
    except Exception:
        table = {}
    try:
        from elo import metrics
        styles = metrics.main_styles()                 # how each plays (soccer/metrics/style.py), from its traced pickups (5v5, else its largest rated size)
    except Exception:
        styles = {}
    for x in rows:
        p = table.get("player:" + x["player"])
        x["elo_5v5"] = None if not p else {k: p.get(k) for k in ("elo", "lo", "hi", "games", "placed") + SQUAD_KEYS + GRADE_KEYS}
        x["style"] = _style_row(styles.get("player:" + x["player"]))
    return rows


def _style_row(st):
    """A player's style for the CLI: its position, tags with their evidence, the sentence, who it plays like (None before enough matches)."""
    if not st or not st.get("enough"):
        return None
    return {**({"size": st["size"]} if st.get("size") else {}), "position": (st.get("position") or {}).get("label"), "why": (st.get("position") or {}).get("why"),
            "tags": [{"tag": t["label"], "evidence": {e["key"]: {"v": e["v"], "pct": e["pct"]} for e in t["evidence"]}} for t in st["tags"]],
            "text": st["text"], "like": [x["id"] for x in st["like"]]}


METRIC_KEYS = ("goals", "xg", "shots", "assists", "xa", "passes_ok", "pass_pct", "take_ons_won", "interceptions", "recoveries",
               "saves", "distance", "depth", "width", "calls")


def cmd_metrics(a):
    """How players play (docs/match_metrics.md "Per player"): the match metrics of every player's traced pickups per 90 s of
    play. Without --run / --player: one row per player of the size (--keys, default a compact set) with its grade, most
    matches first; with one: every metric with its 95% interval, its percentile among the size's players and their median and
    quartiles, and its grade (elo/metrics.py grades: the average, the points per part, good and poor matches)."""
    from elo import metrics, roster
    ros = roster.get()
    eid = None
    if a.run:
        eid = ros.by_run.get(a.run)
        if not eid:
            raise LabError("run %r has no player yet" % a.run, "python3 lab/lab.py players")
    elif a.player:
        eid = a.player if ":" in a.player else "player:" + a.player
        if eid not in ros.entries:
            raise LabError("no player %r" % a.player, "python3 lab/lab.py ranking --size 5")
    size = a.size or (metrics.main_size(ros, eid) if eid else 5)
    if eid:
        c = metrics.card(size, eid, ros=ros)
        if c is None:
            raise LabError("no traced matches of %s at %dv%d yet" % (eid, size, size),
                           "new pickups are traced as they are played; python3 -m elo metrics --size %d fills older ones" % size)
        c["style"] = _style_row(c.get("style"))
        gr = metrics.grades(size, ros=ros)
        c["grade"] = {**(gr["players"].get(eid) or {}), "median": gr["median"]}
        return c
    p = metrics.profiles(size, ros=ros)
    gr = metrics.grades(size, ros=ros)
    keys = [k for k in (a.keys.split(",") if a.keys else METRIC_KEYS) if k]
    rows = [{"id": x["id"], "name": x["name"], "kind": x["kind"], "matches": x["matches"], **metrics.grade_row(gr, x["id"]),
             "position": ((x.get("style") or {}).get("position") or {}).get("label"),
             "tags": [t["label"] for t in (x.get("style") or {}).get("tags", [])],
             **{k: (x["m"].get(k) or {}).get("v") for k in keys}} for x in p["players"].values()]
    rows.sort(key=lambda r: -r["matches"])
    return {"size": size, "version": p["version"], "unit": "per 90 s of play (ratios in %)", "min_matches": p["min_matches"],
            "grades": metrics.grade_header(gr), "keys": keys, "medians": {k: p["ref"].get(k, {}).get("med") for k in keys}, "rows": rows}


def cmd_schema(_a):
    return json.load(open(os.path.join(ROOT, "lab", "schema.json")))


COMMANDS = {"status": cmd_status, "runs": cmd_runs, "run": cmd_run, "evals": cmd_evals, "best": cmd_best, "compare": cmd_compare,
            "ablation": cmd_ablation, "events": cmd_events, "queue": cmd_queue, "schema": cmd_schema, "ranking": cmd_ranking,
            "estimates": cmd_estimates, "ladder": cmd_ladder, "players": cmd_players, "metrics": cmd_metrics,
            "query": cmd_query, "db": cmd_db, "ckpt": cmd_ckpt, "backup": cmd_backup, "data": cmd_data}


def envelope(data):
    return {"schema_version": tracker.SCHEMA_VERSION, "generated_at": iso(time.time()), "data": data}


def parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pretty", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    p = sub.add_parser("runs")
    p.add_argument("--state")
    p.add_argument("--where", help='SQL condition over run_view (every run column and setting), e.g. "w_wall > 0 and seed = 11"')
    p.add_argument("--sort", help="elo | squad_elo | grade | agf | aga | estimate | a run column | a setting (default order: as started)")
    p.add_argument("--asc", action="store_true", help="ascending (default: descending)")
    p.add_argument("--group", choices=["seed"], help="seed: one row per recipe, mean ± sd over its seeds")
    p.add_argument("--limit", type=int)
    p = sub.add_parser("query", help='read-only SQL on the tracking database: query "SELECT ..."')
    p.add_argument("sql")
    p.add_argument("--limit", type=int, default=2000)
    p = sub.add_parser("db", help="the tracking database (local/lab.db): status | sync | rebuild")
    p.add_argument("action", nargs="?", choices=["status", "sync", "rebuild"], default="status")
    p = sub.add_parser("ckpt", help="ckpt prune [--run NAME] [--yes]: remove the checkpoints finished runs no longer need")
    p.add_argument("action", choices=["prune"])
    p.add_argument("--run", help="only this run")
    p.add_argument("--yes", action="store_true", help="really remove them (without it: only the list and the space)")
    p = sub.add_parser("backup", help="backup [--to DIR] [--yes]: copy this machine's data to DIR (remembered in local/backup.json)")
    p.add_argument("--to", help="the backup folder (an external disk, an iCloud Drive folder); default: the last one")
    p.add_argument("--yes", action="store_true", help="really copy (without it: only what would be copied)")
    p = sub.add_parser("data", help="data status | sync: the index of the recordings and the Moments labels (local/data.db)")
    p.add_argument("action", nargs="?", choices=["status", "sync"], default="status")
    p = sub.add_parser("run")
    p.add_argument("name")
    p.add_argument("--tail", type=int, default=20)
    p = sub.add_parser("evals")
    p.add_argument("--run")
    p.add_argument("--kind", choices=["fast", "full"])
    p.add_argument("--protocol")
    p = sub.add_parser("best")
    p.add_argument("--protocol", default="full/g1/d90")
    p.add_argument("--k", type=int, default=5)
    p = sub.add_parser("compare")
    p.add_argument("a")
    p.add_argument("b")
    p.add_argument("--kind", default="full", choices=["fast", "full"])
    p.add_argument("--ua", type=int, help="update of A (default: latest)")
    p.add_argument("--ub", type=int, help="update of B (default: latest)")
    p.add_argument("--group", default="league", choices=["league", "greedy", "h2h"])
    sub.add_parser("ablation")
    p = sub.add_parser("events")
    p.add_argument("--since", help="ISO time, default: last 24 h")
    p = sub.add_parser("queue")
    p.add_argument("action", choices=["list", "validate", "add", "cancel", "move"])
    p.add_argument("arg", nargs="?")
    p.add_argument("--position", type=int)
    sub.add_parser("schema")
    p = sub.add_parser("estimates")
    p.add_argument("--run")
    p.add_argument("--matches", action="store_true", help="with the match list of each estimate")
    p = sub.add_parser("ranking")
    p.add_argument("--league", help="rules | rl | il | mixed | mine")
    p.add_argument("--size", type=int, default=5, help="team size 1-5 (default 5)")
    p = sub.add_parser("metrics", help="how players play: per 90 s of their traced pickups (elo/metrics.py)")
    p.add_argument("--size", type=int, default=0, help="team size 1-5 (default: 5, or the player's largest)")
    p.add_argument("--run", help="a run: its player's profile")
    p.add_argument("--player", help="a player id: its profile")
    p.add_argument("--keys", help="comma-separated metrics for the table (default: a compact set)")
    p = sub.add_parser("players", help="players [sync [--yes]]: every run's player (sync: the backfill)")
    p.add_argument("action", nargs="?", choices=["list", "sync"], default="list")
    p.add_argument("--yes", action="store_true", help="really write the new players (without it: only show them)")
    p = sub.add_parser("ladder", help="ladder archive [--label NAME] [--yes]: start the Elo ranking over (only when the user asks)")
    p.add_argument("action", choices=["archive"])
    p.add_argument("--label", help="a word for the archive folder, e.g. before_v2_rewards")
    p.add_argument("--yes", action="store_true", help="really do it (without it: only show what would move)")
    return ap


def main():
    a = parser().parse_args()
    try:
        out, code = envelope(COMMANDS[a.cmd](a)), 0
    except LabError as e:
        out, code = {"error": e.error, "hint": e.hint}, 1
    except (OSError, ValueError, KeyError) as e:
        out, code = {"error": repr(e), "hint": "see python3 lab/lab.py -h"}, 1
    print(json.dumps(out, indent=1 if a.pretty else None, default=str))
    sys.exit(code)


if __name__ == "__main__":
    main()
