"""Who is rated. Two kinds of entry, each with an id that never changes while its files stay the same, and two ratings that
never mix (elo/model.py):

  player:<id>   a player of data/players (rule-based or a net; every finished Lab run is a net player, lab/players.py). It is
                rated from pickup matches only: it takes the pitch in random sides with random other players, never as copies
  team:<id>     a team (curated, mixed, one player five times, or built in the game): one rating of its own, from team-vs-team
                matches only
  team:squad_<player id>   every player's squad (since 2026-12-12): the player as a team of copies of itself (N at NvN), rated
                on the team scale like any team (its `sub` is "squad", so it never enters the team scale's pin). A player that
                already has a team of copies of itself (curated or built in the game) has that team as its squad, not a second one
                (Roster.squads)

Every entry knows the sizes it can play and the version of what its results depend on (`sha`): a player's is its brain
(`brain_sha`: its kind, a rule-based player's algorithm and settings with its skill, a net's model file), never its name, its
origin or a note, so renaming a player or editing its description keeps its ratings (since 2026-12-05; before, the raw bytes of
its file). When the brain changes, the results it took part in stop counting (its pickups, and the team results of every team it
plays in). Code is not hashed: a change of behaviour bumps elo.ENGINE (with the golden tests), so a change that keeps every match identical (a
speed-up, a comment) keeps the ratings."""
import glob
import hashlib
import json
import os
import threading
import time

from soccer.game import data as sd
from soccer.game.teams import Team

from . import ROOT, SIZES

_lock = threading.Lock()
_cache = {"sig": None, "roster": None, "checked": 0.0, "db": None}
SWEEP_S = 1.0          # the file sweep that decides whether the roster changed runs at most this often (a request asks hundreds of times)


def file_sha(*paths):
    """The first 10 hex digits of the SHA-1 of the files' contents, one after another (a missing file counts as "?")."""
    h = hashlib.sha1()
    for p in paths:
        try:
            with open(p, "rb") as f:
                h.update(f.read())
        except OSError:
            h.update(b"?")
    return h.hexdigest()[:10]


def brain_sha(p):
    """The first 10 hex digits of the SHA-1 of what a player's brain uses (p: a PlayerDef): its kind, a rule-based player's
    algorithm and settings (skill included, numbers as the brain reads them), a net's model file. The file's other fields (name,
    description, origin, league, hidden) are not in it, nor is the form of the file (top-level `skill` or `settings.skill`)."""
    brain = {"kind": p.kind}
    if p.kind != "net":
        brain["algorithm"] = p.algorithm
        brain["settings"] = {k: float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v
                             for k, v in p.settings.items()}
        brain["skill"] = int(p.skill)
    h = hashlib.sha1(json.dumps(brain, sort_keys=True).encode())
    if p.kind == "net":
        try:
            with open(p.model_path, "rb") as f:
                h.update(f.read())
        except OSError:
            h.update(b"?")
    return h.hexdigest()[:10]


class Entry:
    """One rated thing: a player (`unit`: rated from pickups) or a team (rated from team matches)."""

    def __init__(self, eid, kind, name, league, team, sha, sub, model=None):
        self.id, self.kind, self.name, self.league, self.team, self.sha = eid, kind, name, league, team, sha
        self.sub = sub                      # "rules" | "net" | "mixed" (what drives it) | "squad" (a player's squad of copies)
        self.model = model                  # a net player's model path from the project root
        self.unit = kind == "player"
        self.players = []                   # PlayerDef of the line-up (a player: itself)
        self.pid = eid.split(":", 1)[1]     # the player's or team's own id
        self._sizes = None

    def sizes(self):
        """The sizes it can play, worked out once (asking the players is slow, and a pickup check asks it for every player of
        every match)."""
        if self._sizes is None:
            self._sizes = [n for n in SIZES if self.team.can_play(n)]
        return self._sizes

    def spec(self):
        """What a worker process needs to field this team (a plain dict): the line-up as player descriptors."""
        return {"id": self.id, "name": self.name, "sha": self.sha, "lineup": [desc(p) for p in self.players]}


def desc(p):
    """A player as a worker needs it: its id (a checkpoint that is no player also its model)."""
    return {"id": p.id, "model": p.model} if p.kind == "net" and p.id.startswith("ckpt:") else {"id": p.id}


def side_spec(sid, players, sha=""):
    """An ad-hoc side of a pickup match (players = PlayerDef or descriptor dicts) for elo.play."""
    return {"id": sid, "name": "pickup", "sha": sha, "lineup": [p if isinstance(p, dict) else desc(p) for p in players]}


class Roster:
    def __init__(self, entries):
        self.entries = entries              # {id: Entry}
        self.by_model = {}                  # {model stem: player entry id} of every net player
        for e in entries.values():
            if e.model and e.unit:
                self.by_model[os.path.splitext(os.path.basename(e.model))[0]] = e.id
        self.by_run = {}                    # {Lab run name: player entry id} (a net player's origin.run)
        for e in entries.values():
            run = e.unit and e.players and (e.players[0].origin or {}).get("run")
            if run:
                self.by_run[run] = e.id
        self.squads = {}                    # {player entry id: its squad's team entry id}
        for e in entries.values():
            if not e.unit and e.players and len({p.id for p in e.players}) == 1:
                pe = "player:" + e.players[0].id
                if pe in entries and (pe not in self.squads or e.sub != "squad"):    # a curated / built team of copies wins
                    self.squads[pe] = e.id
        self._at = {}

    def squad_of(self, player_id):
        """The team entry id of a player's squad (player_id: "player:<id>" or "<id>"), or None."""
        return self.squads.get(player_id if player_id.startswith("player:") else "player:" + player_id)

    def at(self, size):
        """The entries (players and teams) that can play this size."""
        if size not in self._at:
            self._at[size] = {i: e for i, e in self.entries.items() if size in e.sizes()}
        return self._at[size]

    def players_at(self, size):
        return {i: e for i, e in self.at(size).items() if e.unit}

    def teams_at(self, size):
        return {i: e for i, e in self.at(size).items() if not e.unit}


def _signature():
    sig = []
    for pat in ("data/players/**/*.json", "data/teams/*.json", "models/*.json", "data/models/*.json"):
        for f in sorted(glob.glob(os.path.join(ROOT, pat), recursive=True)):
            st = os.stat(f)
            sig.append((f, st.st_mtime_ns, st.st_size))
    from soccer.paths import local_models_dir, local_players_dir
    for pat in (os.path.join(sd.my_teams_dir(), "*.json"), os.path.join(local_players_dir(), "*.json"),   # the run players (lab/players.py)
                os.path.join(local_models_dir(), "*.json")):                                              # and their nets
        for f in sorted(glob.glob(pat)):
            try:
                st = os.stat(f)
            except OSError:                 # removed between the glob and the stat
                continue
            sig.append((f, st.st_mtime_ns, st.st_size))
    return tuple(sig)


def get(force=False):
    """The roster, rebuilt when a file it depends on changed (a stat sweep decides: hashing every net takes a while). The sweep
    (~6 ms) runs at most every SWEEP_S seconds, and at once after the game data was reloaded in this process (a team built or
    deleted in the game: soccer/game/data.py reload) or with force."""
    with _lock:
        now = time.monotonic()
        if (not force and _cache["roster"] is not None and now - _cache["checked"] < SWEEP_S
                and _cache["db"] is sd.database()):
            return _cache["roster"]
        sig = _signature()
        if force or _cache["sig"] != sig:
            if _cache["sig"] is not None:
                sd.reload()                 # the game data changed on disk: read it again
            _cache["roster"], _cache["sig"] = _build(), sig
        _cache["checked"], _cache["db"] = time.monotonic(), sd.database()
        return _cache["roster"]


def _solo_team(eid, name, players):
    t = Team({"id": eid, "name": name, "lineup": [p.id for p in players]})
    t.players = list(players)
    return t


def _build():
    db = sd.database()
    entries, units_sha = {}, {}
    for p in sorted(db.players.values(), key=lambda p: p.id):
        if p.hidden or not p.available:                 # a net whose model is not on this machine: not rated (nor its teams)
            continue
        eid = "player:" + p.id
        e = Entry(eid, "player", p.name, p.league, None, brain_sha(p), p.kind, p.model or None)
        e.players = [p]
        e.team = _solo_team(eid, p.name, [p] * 5)          # only to ask which sizes it can play
        entries[eid] = e
        units_sha[p.id] = e.sha
    for t in sorted(db.teams.values(), key=lambda t: t.id):
        ids = [p.id for p in t.players]
        if not ids or not all(i in units_sha for i in ids):
            continue                                                    # a player that is not rated (hidden): the team is not either
        eid = "team:" + t.id
        kinds = {p.kind for p in t.players}
        e = Entry(eid, "team", t.name, t.league, t, _sha_of(units_sha[i] for i in ids),   # the line-up's player brains in order
                  "mixed" if len(kinds) > 1 else kinds.pop())
        e.players = list(t.players)
        entries[eid] = e
    mono = {e.players[0].id for e in entries.values() if not e.unit and len({p.id for p in e.players}) == 1}
    for pid, sha in units_sha.items():                                  # every player's squad of copies (team scale)
        if pid in mono:
            continue                                                    # it has a team of copies already: that is its squad
        p = db.players[pid]
        eid = "team:squad_" + pid
        e = Entry(eid, "team", p.name + " (squad)", p.league, _solo_team(eid, p.name, [p] * 5), _sha_of([sha] * 5), "squad")
        e.players = [p] * 5
        entries[eid] = e
    return Roster(entries)


def _sha_of(parts):
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:10]
