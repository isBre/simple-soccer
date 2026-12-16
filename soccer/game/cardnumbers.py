"""The number on every player's card: #0001, #0002, ... in the order the players were created, the same forever.

  local/players/numbers.json   {"next": the number the next new player gets, "numbers": {player id: number}}

The first time, every player there is gets a number, sorted by the day it was made (origin.made; only the day is recorded, so
players of one day follow their id). From then on a new player gets the next one, whatever its date. A number is never changed and
never given twice, not even when its player is deleted. Numbers belong to this machine, like the ratings. #0000 is yours (the
"You", Legend and Coach cards, web/game/players.js): no player ever gets it."""
import json
import os

from .. import fileio
from ..paths import local_dir


def numbers_file(root=None):
    return os.path.join(local_dir(root), "players", "numbers.json")


def _read(path):
    """The stored numbers; a missing file is an empty store. A damaged one raises: starting over would renumber every card."""
    try:
        with open(path) as f:
            d = json.load(f)
    except FileNotFoundError:
        return {"next": 1, "numbers": {}}
    given = {str(k): int(v) for k, v in d["numbers"].items()}
    return {"next": max([int(d["next"])] + [n + 1 for n in given.values()]), "numbers": given}


def _new(players, given):
    return sorted((p for p in players if p.id not in given), key=lambda p: (str((p.origin or {}).get("made") or "9999"), p.id))


def numbers(players, root=None):
    """{player id: card number} of every player ever numbered; `players` (PlayerDefs) without one get theirs now."""
    path, players = numbers_file(root), list(players)
    d = _read(path)
    if not _new(players, d["numbers"]):
        return d["numbers"]
    with fileio.locked(path + ".lock"):
        d = _read(path)                                      # another process may have numbered them meanwhile
        for p in _new(players, d["numbers"]):
            d["numbers"][p.id] = d["next"]
            d["next"] += 1
        fileio.write_json(path, d, indent=1)
    return d["numbers"]
