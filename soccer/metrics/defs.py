"""Every threshold of the match metrics in one place (docs/match_metrics.md explains each one and the evidence for its value).
Times are in ticks (60 per second), distances in px (the arena is 1280 x 600, a player is 30 px wide, the ball 20 px).

Change a value only with evidence (tools/metrics_explore.py, the labels of the Lab's Moments page, tools/metrics_tune.py) and bump
METRICS_VERSION: every stored result names the version it was computed with."""
from dataclasses import asdict, dataclass, replace

METRICS_VERSION = 3               # 2 (2026-12-03): tackles folded into interceptions, which must keep the ball;
                                  # own goals by where the ball was going before the defender's touch
                                  # 3 (2026-12-05): positions (depth, width, distance to the ball and to the nearest
                                  # teammate, deepest / most advanced) and calls, the inputs of the style tags (style.py)


@dataclass(frozen=True)
class Defs:
    # touches and spells
    merge_ticks: int = 8              # touches by one player this close together are one touch (the engine's touch count does the same)
    deflect_ticks: int = 12           # a spell without a kick that lasts at most this long, after which the player does not stay
    hold_px: float = 38.0             # within this of the ball for deflect_ticks more, is a deflection: the ball bounced off him,
                                      # nobody controlled it (an opponent's deflection does not end a chain or kill an assist).
                                      # (A player who keeps the ball against his body makes one touch only: contact never breaks.)

    # kicks: shot, pass, knock-on, clearance (the reach model decides who the ball was going to)
    horizon: int = 300                # ticks of ball path the reach model looks at (5 s; a kick from rest rolls ~500 px)
    self_grace: int = 10              # the kicker cannot be the expected receiver of his own kick in the first ticks after it
    shot_margin: float = 45.0         # a kick whose path reaches the goal line within this of the goal mouth is a shot (wide if outside it)
    shot_min_speed: float = 0.8       # ... and still has this much speed (px/tick) at the line (a dying ball is no shot)
    aim_px: float = 40.0              # the ball's path passes this close to where a teammate is heading: the pass was aimed at him
    pass_slack: int = 20              # or a teammate reaches the ball at most this long after the first opponent: the target
    min_pass_px: float = 60.0         # a completed pass shorter than this is a combination touch, not a pass (close one-twos)
    progressive: float = 0.2          # a pass or carry gaining this share of half the pitch's length towards goal is progressive
    clear_zone: float = -1.0 / 3.0    # a kick with no teammate as target from behind this (own third, -1 own goal line .. +1) is a clearance

    # assists, key passes, xA
    assist_ticks: int = 360           # the goal (or shot) at most this long after the scorer received the pass (6 s); the scorer
                                      # may touch the ball any number of times in between, opponents may deflect it

    # winning the ball
    carry_ticks: int = 14             # the opponent had the ball: his last touch at most this long before ours (a carry), or
    intercept_ticks: int = 90         # his pass or knock-on at most this long before: winning it is an interception
    win_keep_ticks: int = 30          # ... only if the winner keeps the ball: no opponent controls it within this long (passing it
                                      # on to a teammate is keeping it); a ball won and lost at once is nobody's (also for recoveries)

    # take-ons (dribbles)
    engage_px: float = 55.0           # an opponent goal-side of the carrier who came this close to him ...
    beat_margin: float = 12.0         # ... and the carrier got this far past him (towards goal) ...
    keep_ticks: int = 30              # ... keeping the ball at least this long after: a successful take-on
    attempt_ticks: int = 20           # a carry lost to an engaged opponent is a failed take-on only if it lasted this long

    # saves
    save_horizon: int = 150           # a ball that would cross our goal line inside the mouth within this many ticks is goal-bound
    save_min_speed: float = 0.3       # ... arriving with at least this speed
    save_shared: float = 0.4          # goals prevented by a save when a teammate could still have reached the ball before the line

    # big chance
    big_chance_xg: float = 0.3

    def dict(self):
        return asdict(self)

    def but(self, **kw):
        return replace(self, **kw)


DEFAULT = Defs()
