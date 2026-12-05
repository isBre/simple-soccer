"""Which brain plays a player of each kind (data/players "kind"), and which team sizes it can play: two plain functions per kind.
soccer.game seats players through it; a new kind of brain is one more entry."""
from ..core.public import SIZES
from . import nets, rules
from .nets import obs


def _rules_brain(pdef, seed, net, temperature):
    return rules.make(pdef, seed)


def _net_brain(pdef, seed, net, temperature):
    return nets.NetBot(net, temperature, seed)


KINDS = {
    "rules": (_rules_brain, lambda pdef: list(SIZES)),
    "net": (_net_brain, lambda pdef: [] if pdef.n_in is None else [n for n in SIZES if obs.fits(pdef.n_in, n)]),   # needs the loaded net: make(..., net=)
}


def make(kind, pdef, seed, net=None, temperature=1.0):
    """The brain of a player of `kind`, seeded with its seat's brain_seed (a net player's brain needs its loaded net)."""
    return KINDS[kind][0](pdef, seed, net, temperature)


def sizes(pdef):
    """The team sizes a player can play (any kind without an entry plays every size, as a rule-based fallback does)."""
    entry = KINDS.get(pdef.kind)
    return entry[1](pdef) if entry else list(SIZES)
