"""The brains that play: every player decides alone, from its team's public view (soccer.core.view, docs/public_view.md),
and answers with an Act (soccer.core.act).

  rules/       rule-based archetypes (one file each, on base.py, the toolkit kit.py and skill.py)
  nets/        net players: the NetBot brain and the observation a net sees (obs.py)
  person.py    a person at the controls
  registry.py  which brain plays each kind of player, and the team sizes it can play

The match (soccer.core.match) asks them when they are due; soccer.game seats them."""
