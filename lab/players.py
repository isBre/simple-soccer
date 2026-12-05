"""Every run is a player: the best checkpoint of a finished Lab run becomes a net player with a name of its own (this machine's,
never pushed: local/players/nets, its net in local/models; soccer/paths.py), so a run and its player are one thing (the Runs page shows the run's player and its Elo; the player shows the run it came
from in `origin.run`). Its rating is that player's Elo in random pickup sides (elo/, docs/ratings.md).

  promote(run)     after a run: copies out_5v5/ckpt/<tag>_best.json to local/models/ ("local:models/..." in the player) and writes or
                   updates the run's player (a new run gets a new name; a run that is promoted again keeps its name and gets the
                   new net, so its old results stop counting)
  sync()           the backfill: a player for every finished run with a best checkpoint and for every models/*.json or
                   local/models/*.json net that is no player's yet (start nets, earlier checkpoints)
  player_of(run)   the player id of a run (None if it has none)

  python3 lab/lab.py players                 who is whose (run -> player)
  python3 lab/lab.py players sync [--yes]    the backfill (without --yes: only what it would do)

Names are drawn from the pools below, deterministically from the run's name, never one a player already has."""
import datetime
import glob
import hashlib
import json
import os
import random
import re
import shutil

from soccer.paths import LOCAL_PREFIX, exp_dir, local_dir, local_players_dir, model_file

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FIRST = ["Aksel", "Albin", "Alva", "Arne", "Astrid", "Bastian", "Bjarne", "Bo", "Carl", "Casper", "Dag", "Ebba", "Edvin", "Einar",
         "Elin", "Emil", "Erik", "Frida", "Gustav", "Hanna", "Harald", "Ida", "Ingrid", "Isak", "Jakob", "Jonas", "Karin", "Klara",
         "Lars", "Lene", "Linnea", "Lukas", "Magnus", "Maja", "Mats", "Mikkel", "Nora", "Ole", "Oskar", "Paul", "Rasmus", "Rune",
         "Selma", "Sigrid", "Sven", "Tilde", "Tobias", "Tove", "Ulrik", "Vera", "Viggo", "Wilma", "Yrsa", "Felix", "Greta", "Henrik",
         "Johan", "Lotta", "Moritz", "Signe"]
LAST = ["Aalto", "Arnesen", "Bauer", "Berger", "Brandt", "Dahlgren", "Eklund", "Engel", "Falk", "Fjord", "Graf", "Hagen", "Holm",
        "Horn", "Iversen", "Jansson", "Kessler", "Krause", "Lang", "Lund", "Lorenz", "Mohr", "Moller", "Nyberg", "Olsen", "Petersen",
        "Quist", "Roth", "Sandberg", "Schulz", "Seidel", "Strand", "Thiel", "Ulvaeus", "Vik", "Voss", "Wagner", "Wendt", "Wolff",
        "Zimmer", "Ahlgren", "Brenner", "Carlsen", "Dietrich", "Ekberg", "Forsberg", "Gerber", "Hedlund", "Jung", "Keller",
        "Lindgren", "Maurer", "Norberg", "Ostberg", "Pfeiffer", "Ruud", "Sjoberg", "Trapp", "Unger", "Winkler"]


def _rel(path, root):
    return os.path.relpath(path, root)


def players(root=ROOT):
    """Every player file, the repository's and this machine's: [{file, id, name, kind, model, origin, ...}]."""
    out = []
    for f in sorted(glob.glob(os.path.join(root, "data", "players", "**", "*.json"), recursive=True)) + \
            sorted(glob.glob(os.path.join(local_players_dir(root), "*.json"))):
        try:
            with open(f) as fh:
                d = json.load(fh)
        except (OSError, ValueError):
            continue
        out.append({**d, "file": f})
    return out


def _status(run, root):
    try:
        with open(os.path.join(exp_dir(root), "runs", run, "status.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _tag(run, st):
    return st.get("tag") or "x_" + run


def _is_net(path):
    try:
        with open(path) as f:
            return "sizes" in json.load(f)
    except (OSError, ValueError):
        return False


def player_of(run, root=ROOT):
    """The id of the run's player, or None."""
    for p in players(root):
        if p.get("kind") == "net" and (p.get("origin") or {}).get("run") == run:
            return p["id"]
    return None


def _slug(name):
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def new_name(key, taken_names, taken_ids):
    """A first and last name for `key` (a run's name), the same every time, that no player has."""
    rng = random.Random(int(hashlib.sha1(key.encode()).hexdigest()[:12], 16))
    for _ in range(10000):
        name = "%s %s" % (rng.choice(FIRST), rng.choice(LAST))
        if name.lower() not in taken_names and _slug(name) not in taken_ids:
            return name
    raise RuntimeError("no free name left for %s" % key)


def _description(run, st, label):
    spec = st.get("spec") or {}
    size = spec.get("size", 5)
    parts = ["Neural net from the Lab %s %s" % ("run" if st else "checkpoint", label)]
    if st:
        parts.append(" (%dv%d%s)" % (size, size, ", from %s" % spec["start"] if spec.get("start") else ""))
    notes = (spec.get("notes") or "").strip()
    return "".join(parts) + (": " + (notes[:280] + ("…" if len(notes) > 280 else "")) if notes else ".")


def _model(path, root):
    """The file of a model path ("local:models/..." under local/, else from root)."""
    return model_file(path, root)


def _same_path(a, b, root):
    return os.path.normpath(_model(a, root)) == os.path.normpath(_model(b, root))


def candidates(root=ROOT):
    """What sync() would give a player: [{run, source (the net), target (its place: local:models/...)}]. A run: every finished
    one with a best checkpoint. A net in models/ or local/models/ that no player has: `run` is the run it was the best of
    (x_<run>_best) or None (a start net or an earlier checkpoint, then it is named by its file)."""
    out, seen = [], set()
    for d in sorted(glob.glob(os.path.join(exp_dir(root), "runs", "*", "status.json"))):
        run = os.path.basename(os.path.dirname(d))
        st = _status(run, root)
        if st.get("state") in ("running", "queued", None):
            continue
        tag = _tag(run, st)
        src = os.path.join(root, "out_5v5", "ckpt", tag + "_best.json")
        if os.path.exists(src) and _is_net(src):
            target = LOCAL_PREFIX + "models/%s_best.json" % tag
            out.append({"run": run, "source": _rel(src, root), "target": target})
            seen.add(os.path.normpath(_model(target, root)))
    nets = [(f, _rel(f, root)) for f in sorted(glob.glob(os.path.join(root, "models", "*.json")))] + \
        [(f, LOCAL_PREFIX + _rel(f, local_dir(root))) for f in sorted(glob.glob(os.path.join(local_dir(root), "models", "*.json")))]
    for f, rel in nets:
        if os.path.normpath(f) in seen or not _is_net(f):
            continue
        stem = os.path.basename(f)[:-5]
        run = stem[2:-5] if stem.startswith("x_") and stem.endswith("_best") else None
        out.append({"run": run, "checkpoint": stem, "source": rel, "target": rel})
    return out


def _same(a, b):
    try:
        with open(a, "rb") as fa, open(b, "rb") as fb:
            return fa.read() == fb.read()
    except OSError:
        return False


def promote(run=None, source=None, target=None, checkpoint=None, root=ROOT, dry_run=False, today=None, reserved=()):
    """Makes the net `source` (default: the run's best checkpoint) the run's player. Returns {action: created | updated | same,
    id, name, run, model}. A player is found by its origin.run (or, for a net without a run, by its model path). reserved:
    players not written yet (a dry run's) whose names and ids are taken."""
    st = _status(run, root) if run else {}
    if source is None:
        source = "out_5v5/ckpt/%s_best.json" % _tag(run, st)
    target = target or LOCAL_PREFIX + "models/%s" % os.path.basename(source)
    if not os.path.exists(_model(source, root)):
        raise FileNotFoundError("no checkpoint %s" % source)
    ps = players(root) + list(reserved)
    mine = next((p for p in ps if p.get("kind") == "net" and run and (p.get("origin") or {}).get("run") == run), None) or \
        next((p for p in ps if p.get("kind") == "net" and _same_path(p.get("model", ""), target, root)), None)
    today = today or datetime.date.today().isoformat()
    if mine:
        model = mine["model"]
        if _same_path(source, model, root) or _same(_model(source, root), _model(model, root)):
            return {"action": "same", "id": mine["id"], "name": mine["name"], "run": run, "model": model}
        if not dry_run:
            shutil.copy2(_model(source, root), _model(model, root))
            mine.setdefault("origin", {})["updated"] = today
            _write(mine)
        return {"action": "updated", "id": mine["id"], "name": mine["name"], "run": run, "model": model}
    name = new_name(run or checkpoint or target, {p.get("name", "").lower() for p in ps}, {p.get("id") for p in ps})
    pid = _slug(name)
    label = run or checkpoint or os.path.basename(target)[:-5]
    spec = st.get("spec") or {}
    origin = {"made": today, "lab": True}
    if run:
        origin.update({"run": run, "size": spec.get("size", 5)})
        if spec.get("start"):
            origin["start"] = spec["start"]
    else:
        origin["checkpoint"] = label
    d = {"id": pid, "name": name, "kind": "net", "model": target, "description": _description(run, st, label), "origin": origin,
         "file": os.path.join(local_players_dir(root), pid + ".json")}
    if not dry_run:
        if not _same_path(source, target, root):
            os.makedirs(os.path.dirname(_model(target, root)), exist_ok=True)
            shutil.copy2(_model(source, root), _model(target, root))
        _write(d)
    return {"action": "created", "id": pid, "name": name, "run": run, "model": target}


def _write(d):
    path = d.pop("file")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(d, f, indent=1, ensure_ascii=False)
        f.write("\n")
    os.replace(tmp, path)
    d["file"] = path


def sync(root=ROOT, dry_run=True):
    """The backfill: promote() for every candidate. [{action, id, name, run, model}] (dry_run: what it would do, with the same
    names a real run gives)."""
    out, reserved = [], []
    for c in candidates(root):
        r = promote(c["run"], c["source"], c["target"], c.get("checkpoint"), root, dry_run=dry_run, reserved=reserved)
        out.append(r)
        if r["action"] == "created":
            reserved.append({"id": r["id"], "name": r["name"], "kind": "net", "model": r["model"], "origin": {"run": r["run"]}})
    return out


def table(root=ROOT):
    """Who is whose: [{run, player, name, model}] for every net player that came from a run or a checkpoint."""
    out = []
    for p in players(root):
        o = p.get("origin") or {}
        if p.get("kind") == "net":
            out.append({"run": o.get("run"), "checkpoint": o.get("checkpoint"), "player": p["id"], "name": p.get("name"),
                        "model": p.get("model"), "lab": bool(o.get("lab"))})
    return sorted(out, key=lambda x: (x["run"] is None, x["run"] or x["checkpoint"] or "", x["player"]))
