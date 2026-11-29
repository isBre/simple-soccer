"""A person at the controls as a brain: the buttons they hold now. The match asks a person every tick (`person = True`), and the
rules involving people apply to the seat it sits in (it takes its team's kickoff, it is never steered in a goal celebration).
Whoever reads the keyboard or the pad calls press(); soccer.game moves a person between seats in TEAM control.
A person also picks a call for the teammates (docs/public_view.md: ball / open / run / cover), like any other brain: call()
sets it and it stays until another call, the same one again (back to "none"), a new player (a switch) or a kickoff."""
from ..core.act import Act
from ..core.public import INTENTS


class Person:
    person = True

    def __init__(self):
        self.dir, self.kick, self.intent = 0j, False, "none"
        self._uid, self._kickoff = None, False

    def press(self, d: complex, kick: bool):
        self.dir, self.kick = d, kick

    def call(self, intent: str):
        """Picks a call (the same one again takes it back)."""
        if intent in INTENTS:
            self.intent = "none" if intent == self.intent else intent

    def decide(self, view, me):
        if me.uid != self._uid or (view.kickoff_active and not self._kickoff):
            self.intent = "none"                # a new player or a new kickoff: nothing said yet
        self._uid, self._kickoff = me.uid, view.kickoff_active
        return Act(self.dir, self.kick, self.intent)
