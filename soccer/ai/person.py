"""A person at the controls as a brain: the buttons they hold now. The match asks a person every tick (`person = True`), and the
rules involving people apply to the seat it sits in (it takes its team's kickoff, it is never steered in a goal celebration).
Whoever reads the keyboard or the pad calls press(); soccer.game moves a person between seats in TEAM control.
A person can call too (the "ask for the ball" button): "open" (to my feet) standing still, "run" (into the space ahead) moving;
a short tap keeps the call up for CALL_MIN ticks so the teammates can hear it (they decide every few ticks)."""
from ..core.act import Act

CALL_MIN = 60           # ticks (1 s) a call stays up after a tap of the button


class Person:
    person = True

    def __init__(self):
        self.dir, self.kick, self.call = 0j, False, False
        self._call_until = -1

    def press(self, d: complex, kick: bool, call: bool = False):
        self.dir, self.kick, self.call = d, kick, call

    def decide(self, view, me):
        if self.call:
            self._call_until = view.tick + CALL_MIN
        calling = self.call or view.tick < self._call_until
        return Act(self.dir, self.kick, ("run" if self.dir else "open") if calling else "none")
