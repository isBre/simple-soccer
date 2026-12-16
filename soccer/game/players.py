"""Players (data/players): a player is a brain with a name. Every player on the pitch has the same body (speed, kick,
size); what differs is how it decides. Two kinds:

  rules   a rule-based player: the recipe of its brain, an algorithm (`algorithm`, soccer/ai/rules: poacher, playmaker,
          sweeper, ...) and its `settings` for that algorithm, among them `skill` (0-100)
  net     a trained neural net (`model`, a game-model JSON); it can only play the team sizes its observation fits

Every player is the same kind of agent to everything outside its brain: its strength is its Elo (elo/, docs/ratings.md) and its
style is what its match statistics say (soccer/metrics/style.py), never a hand-written label. `settings.skill` is a hidden setting
of a rule-based brain: its precision and reaction (soccer/ai/rules/skill.py: aim errors, positioning noise, perception delay,
thinking time), never the physics, never shown and never used as strength. Files of the older form (a top-level `skill` and a
hand-written `description`, before 2026-12-05: tools/migrate_players.py) are still read. Every player decides alone, in any team
(soccer/game/teams.py): there are no positions, no keeper role and no tactics, and players talk only through their calls
(docs/public_view.md).

Where a player's file lives says what it is (the loader, soccer/game/data.py, refuses a file in the wrong folder):

  data/players/rules/<algorithm>/<id>.json   a rule-based player, in the folder of its archetype
  data/players/nets/<id>.json                a net player (its model stays where `model` points: data/models/, models/)
  local/players/nets/<id>.json               a net player made on this machine (a Lab run's; its model "local:models/...")

A net player whose model file is missing here (a clone without this machine's local/) plays no size: it is listed but never
fielded, and nothing crashes."""
import json
import os
import sys

KINDS = ("rules", "net")
LEAGUES = ("rules", "rl", "il")   # how a player was made: handmade rules, reinforcement learning, imitation learning (the user's play)
DEFAULT_SKILL = 70             # a rule-based brain's precision when its settings do not say (the generic player, soccer/core/view.py)
_N_IN = {}                     # (model file, mtime_ns, bytes) -> input size: kept when the game data is reloaded (a team was saved), read again when the file changes


def model_inputs(path):
    """Input size of a game-model JSON. Reading every net takes seconds, so an unchanged file is read once per process."""
    st = os.stat(path)
    key = (path, st.st_mtime_ns, st.st_size)
    n = _N_IN.get(key)
    if n is None:
        with open(path) as f:
            n = _N_IN[key] = int(json.load(f)["sizes"][0])
    return n


def player_dir(root, kind, algorithm=""):
    """The folder a player of this kind (and archetype, for rule-based players) belongs in."""
    if kind == "net":
        return os.path.join(root, "data", "players", "nets")
    return os.path.join(root, "data", "players", "rules", algorithm)


def player_file(root, d):
    """Where the player of the dict `d` (a data/players JSON) belongs: write a new player here."""
    return os.path.join(player_dir(root, str(d.get("kind", "rules")), str(d.get("algorithm", "box_to_box"))), str(d["id"]) + ".json")


class PlayerDef:
    def __init__(self, d, root):
        self.raw = d
        self.id = str(d.get("id", ""))
        self.name = str(d.get("name", self.id))
        self.kind = str(d.get("kind", "rules"))
        if self.kind not in KINDS:
            raise ValueError("player %s: unknown kind %r (one of %s)" % (self.id, self.kind, ", ".join(KINDS)))
        self.algorithm = str(d.get("algorithm", "box_to_box"))  # rules: the archetype (soccer/ai/rules)
        settings = dict(d.get("settings", {}))
        # rules: the brain's precision and reaction (hidden; the older files had it at the top level)
        self.skill = int(settings.pop("skill", d.get("skill", DEFAULT_SKILL)))
        self.settings = settings                        # rules: the algorithm's own numbers (its SETTINGS)
        self.model = str(d.get("model", ""))            # net: path from the project root
        self.description = str(d.get("description", ""))   # nets: how it was made (a rule-based player has none: style.py says how it plays)
        self.origin = d.get("origin", {})                # how it was made (nets: run, recipe, start net, date, rating)
        self.hidden = bool(d.get("hidden", False))       # kept for old matches, not offered in the game
        self.league = str(d.get("league") or ("rl" if self.kind == "net" else "rules"))   # nets: "rl" unless set ("il": imitation)
        if self.league not in LEAGUES or (self.kind == "rules") != (self.league == "rules"):
            raise ValueError("player %s: league %r does not fit kind %r" % (self.id, self.league, self.kind))
        self._root = root
        self.path = player_file(root, {**d, "id": self.id})   # its file (the loader checks the file it came from is this one)
        self._n_in = None
        self._missing = False
        if self.kind == "net" and not self.model:
            raise ValueError("player %s: a net player needs a model" % self.id)

    @property
    def model_path(self):
        from ..paths import model_file
        return model_file(self.model, self._root)

    @property
    def n_in(self):
        """Input size of a net player's model (None for rule-based players, and for a net whose model file is missing or
        unreadable here: such a player plays no size)."""
        if self.kind != "net" or self._missing:
            return None
        if self._n_in is None:
            try:
                self._n_in = model_inputs(self.model_path)
            except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
                self._missing = True
                print("data: player %s plays no size (model %s: %s)" % (self.id, self.model, type(e).__name__), file=sys.stderr)
                return None
        return self._n_in

    @property
    def available(self):
        """False for a net player whose model is not on this machine."""
        return self.kind != "net" or self.n_in is not None

    def sizes(self):
        """Team sizes this player can play (its kind's brain says: a net only those its observation fits)."""
        from ..ai.registry import sizes
        return sizes(self)

    def can_play(self, size):
        return size in self.sizes()

    def to_dict(self):
        return {"id": self.id, "name": self.name, "kind": self.kind, "algorithm": self.algorithm, "settings": {**self.settings, "skill": self.skill} if self.kind == "rules" else self.settings,
                "model": self.model, "description": self.description, "origin": self.origin, "sizes": self.sizes(),
                "hidden": self.hidden, "league": self.league}
