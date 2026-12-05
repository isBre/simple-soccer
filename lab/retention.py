"""Which checkpoints a run still needs (out_5v5/ckpt, never pushed). A run writes <tag>_u<N>.json / .pt / .train_state every
ckpt_every updates; after it, almost none of them is read again:

  a finished run (state done) keeps   <tag>_best.json / .pt (its player's net, `best:<run>` starts, the Live opponents), the
                                      checkpoint named in logs/<tag>_best.json (rl/export_team.py) and its last <tag>_u<N>.json
                                      (the Live page of the newest run); its other u<N> files and every .train_state go
  any other run that is not running   keeps its weights (it may be resumed or looked at) and only its newest .train_state
  a running run                       is left alone (rl/selfplay.py drops its older .train_state itself)
  pinned, never removed               every checkpoint a spec names (start, teacher, teacher2, opp_models, baseline, fast_ref; in
                                      local/exp queue / running / done / parked / failed and every run's status) and the nets
                                      of PINNED

  python3 lab/lab.py ckpt prune [--run NAME]          what would go, and how much space that frees
  python3 lab/lab.py ckpt prune [--run NAME] --yes    removes it (recorded in local/lab.db checkpoints, kept 0)

The runner prunes a run as soon as it is done (lab/exp_runner.py)."""
import fnmatch
import glob
import json
import os
import re

from lab import labdb

PINNED = ("jit8_best", "t48_u100", "t48_best", "team46_*", "rank56_long", "human_bc*", "x_rank_*start*", "rl_v5_start")
CKPT_RE = re.compile(r"^(.+)_u(\d+)\.(pt|json|train_state)(\.tmp)?$")
SPEC_FIELDS = ("start", "teacher", "teacher2", "opp_models", "baseline", "fast_ref", "opp_model")


def _stems(value):
    """The checkpoint stems a spec field names ("out_5v5/ckpt/x_a_u400.pt", "a.json,b.json", "res://..."): file names without
    folder and extension."""
    out = set()
    for v in (value if isinstance(value, list) else str(value or "").split(",")):
        v = str(v).strip()
        if not v or v.startswith("best:") or v == "scratch":
            continue
        out.add(re.sub(r"\.(pt|json|train_state)$", "", os.path.basename(v)))
    return out


def pinned_stems(exp):
    """Every checkpoint stem a spec or a run's status names."""
    out = set()
    files = []
    for d in ("queue", "running", "done", "parked", "failed"):
        files += glob.glob(os.path.join(exp, d, "*.json"))
    statuses = glob.glob(os.path.join(exp, "runs", "*", "status.json"))
    for f in files + statuses:
        try:
            with open(f) as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        specs = [d.get("spec") or {}] if f in statuses else [d]
        specs += [s for s in specs[0].get("stages") or [] if isinstance(s, dict)]
        for s in specs:
            for src in (s, s.get("args") or {}, d.get("effective_args") or {} if f in statuses else {}):
                for k in SPEC_FIELDS:
                    if k in src:
                        out |= _stems(src[k])
    return out


def _is_pinned(stem, pins):
    return stem in pins or any(fnmatch.fnmatch(stem, p) for p in PINNED)


def plan(run=None, root=None):
    """[{run, state, remove: [paths], keep: [names], bytes}] for every run (or one) and the pins used."""
    w = labdb.where(root)
    pins = pinned_stems(w["exp"])
    by_tag = {}
    try:
        names = os.listdir(w["ckpt"])
    except OSError:
        names = []
    for b in names:
        m = CKPT_RE.match(b)
        if m:
            by_tag.setdefault(m.group(1), []).append((int(m.group(2)), m.group(3), b))
    out = []
    for p in sorted(glob.glob(os.path.join(w["exp"], "runs", "*", "status.json"))):
        name = os.path.basename(os.path.dirname(p))
        if run and name != run:
            continue
        try:
            with open(p) as f:
                st = json.load(f)
        except (OSError, ValueError):
            continue
        state, tag = st.get("state"), st.get("tag") or "x_" + name
        files = by_tag.get(tag, [])
        if state in ("running", "queued", None) or not files:
            continue
        ups = sorted({u for u, ext, _ in files})
        keep_u = set()
        if state == "done":
            if not os.path.exists(os.path.join(w["ckpt"], tag + "_best.json")):
                continue                                       # no best copy: nothing is removed
            keep_u.add(st.get("final_update") if st.get("final_update") in ups else ups[-1])
            try:
                with open(os.path.join(w["logs"], tag + "_best.json")) as f:
                    named = json.load(f).get("checkpoint") or ""
                mm = re.match(r"^.+_u(\d+)$", named)
                if mm:
                    keep_u.add(int(mm.group(1)))
            except (OSError, ValueError):
                pass
            remove = [b for u, ext, b in files if not _is_pinned("%s_u%d" % (tag, u), pins)
                      and (ext != "json" or u not in keep_u)]
            keep = sorted({b for u, ext, b in files} - set(remove)) + [tag + "_best.json", tag + "_best.pt"]
        else:
            newest = max((u for u, ext, _ in files if ext == "train_state"), default=None)
            remove = [b for u, ext, b in files if ext == "train_state" and u != newest and not _is_pinned("%s_u%d" % (tag, u), pins)]
            keep = ["weights of every checkpoint", "the newest .train_state (u%s)" % newest]
        remove += [b for u, ext, b in files if b.endswith(".tmp") and b not in remove]
        paths = [os.path.join(w["ckpt"], b) for b in remove]
        size = sum(os.path.getsize(f) for f in paths if os.path.exists(f))
        if paths:
            out.append({"run": name, "state": state, "remove": paths, "keep": keep, "bytes": size})
    return out, pins


def prune(run=None, dry_run=True, root=None):
    """Removes what plan() lists (dry_run: only says it). {dry_run, runs, files, bytes, by_run: [{run, state, files, bytes, keep}]}."""
    items, pins = plan(run, root)
    removed = []
    if not dry_run:
        for it in items:
            for f in it["remove"]:
                try:
                    os.remove(f)
                    removed.append(f)
                except OSError:
                    pass
        try:
            if os.path.exists(labdb.where(root)["db"]):
                labdb.mark_pruned(removed, root)
        except Exception:
            pass
    return {"dry_run": dry_run, "runs": len(items), "files": sum(len(i["remove"]) for i in items),
            "bytes": sum(i["bytes"] for i in items), "gb": round(sum(i["bytes"] for i in items) / 1e9, 2), "pinned": sorted(pins),
            "by_run": [{"run": i["run"], "state": i["state"], "files": len(i["remove"]), "mb": round(i["bytes"] / 1e6, 1),
                        "keep": i["keep"]} for i in sorted(items, key=lambda i: -i["bytes"])]}
