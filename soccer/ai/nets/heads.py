"""What a net can do: its action heads (user, 2026-12-05). A net's outputs are, in this order,
  move    "dirs9": 9 logits, one per DIRS (stand still, then 8 directions), or
          "stick": 2 numbers, the mean of a 2-D Gaussian in the player's own frame (+x: towards the opponent goal); the sample
                   is projected onto the unit disk, so a net may also walk slower than full speed (as a controller's stick)
  kick    1 logit (the button held)
  call    5 logits, INTENTS order (optional: a net without it calls nothing)
named like "dirs9+kick+call" or "stick+kick". The file says "act" (older files: 10 outputs = dirs9+kick, 15 = dirs9+kick+call).
A stick net also stores "log_std" (2 numbers): how widely it samples at temperature 1."""
MOVES = {"dirs9": 9, "stick": 2}
CALLS = 5


class ActSpec:
    def __init__(self, move="dirs9", call=False):
        assert move in MOVES, "unknown move head %r (dirs9 or stick)" % move
        self.move, self.call = move, bool(call)
        self.n_move = MOVES[move]
        self.kick = self.n_move                        # output index of the kick logit
        self.calls = slice(self.n_move + 1, self.n_move + 1 + CALLS) if call else None
        self.n_out = self.n_move + 1 + (CALLS if call else 0)
        # numbers per player in an environment action (rl/env.py): the move (an index, or x and y), kick 0/1, (the call index)
        self.wire = (1 if move == "dirs9" else 2) + 1 + (1 if call else 0)

    @property
    def name(self):
        return "+".join([self.move, "kick"] + (["call"] if self.call else []))

    @property
    def stick(self):
        return self.move == "stick"

    def __eq__(self, other):
        return isinstance(other, ActSpec) and (self.move, self.call) == (other.move, other.call)

    def __repr__(self):
        return "ActSpec(%s)" % self.name


def parse_act(name):
    """'stick+kick+call' -> ActSpec; raises ValueError on an unknown or incomplete name."""
    parts = [x.strip() for x in str(name).split("+") if x.strip()]
    moves = [x for x in parts if x in MOVES]
    bad = [x for x in parts if x not in MOVES and x not in ("kick", "call")]
    if bad or len(moves) != 1 or "kick" not in parts:
        raise ValueError("action heads %r: one move head (dirs9 or stick), kick, and optionally call" % name)
    return ActSpec(moves[0], "call" in parts)


def act_of(n_out, name=""):
    """The heads of a net from its file: its "act" name, or (older files) its output count."""
    if name:
        return parse_act(name)
    if n_out == 10:
        return ActSpec("dirs9", False)
    if n_out == 9 + 1 + CALLS:
        return ActSpec("dirs9", True)
    raise ValueError("a net with %d outputs and no \"act\" name" % n_out)


def to_disk(x, y):
    """A stick sample projected onto the unit disk."""
    l2 = x * x + y * y
    if l2 > 1.0:
        l = l2 ** 0.5
        return x / l, y / l
    return x, y
