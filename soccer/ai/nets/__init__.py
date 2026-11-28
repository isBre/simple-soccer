"""Net players: a game model (net.py: Net, load, the NetBot brain that plays a seat from its outputs) and what it sees (obs.py: the
observation layouts, built from the public view)."""
from .net import CALL_OUT, Net, NetBot, load

__all__ = ["CALL_OUT", "Net", "NetBot", "load"]
