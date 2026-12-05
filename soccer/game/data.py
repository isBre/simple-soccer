"""Game data: pitches (as soccer.core.pitch.Pitch), kickoff spots (formations.json), players (soccer/game/players.py) and teams
(soccer/game/teams.py), read from the JSON files under data/; the web game (web/backend/api.py) shows the same data."""
import glob
import json
import os
import sys
import time

from ..core.pitch import Pitch

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # the repository
DATA = os.path.join(ROOT, "data")
MY_LEAGUE = "mine"                 # the league of the teams built in the game (local/my_teams)


def res_path(path: str) -> str:
    """res://x -> <repository>/x; other paths unchanged. res:// (the repository root) is kept from the Godot days: older
    commands, specs and test scenarios still name models that way."""
    return os.path.join(ROOT, path[6:]) if path.startswith("res://") else path


def local_dir():
    """Everything that belongs to this machine only (git-ignored): local/, or $SOCCER_LOCAL (tests; soccer/paths.py)."""
    from ..paths import local_dir as _local
    return _local()


def my_teams_dir():
    """Where the teams built in the game are kept: local/my_teams, or $SOCCER_MY_TEAMS (tests)."""
    return os.environ.get("SOCCER_MY_TEAMS") or os.path.join(local_dir(), "my_teams")


_FORMATIONS = None


def formations():
    global _FORMATIONS
    if _FORMATIONS is None:
        with open(os.path.join(DATA, "formations.json")) as f:
            _FORMATIONS = json.load(f)
    return _FORMATIONS


def formation_slots(name):
    return formations()["formations"].get(name, [])


def default_formation(size):
    return formations()["defaults"].get(str(size), "1-2-1-1")


def kickoff_variants(size):
    """The spot sets a team may draw at a kickoff of this size with varied kickoffs ([[(line, fx, fy), ...], ...]; only sets
    with one spot per player; the default formation when the size lists none)."""
    names = formations().get("variants", {}).get(str(size)) or [default_formation(size)]
    out = [[(str(line), float(fx), float(fy)) for line, fx, fy in formation_slots(n)] for n in names]
    return [v for v in out if len(v) == size]


def _load_dir(path, skip_broken=False):
    """Every JSON file of a folder. A file that does not parse raises with its name (data/ is the game's own data), or with
    skip_broken (the teams built in the game) is left out with a note."""
    out = []
    for f in sorted(glob.glob(os.path.join(path, "*.json"))):
        with open(f) as fh:
            try:
                d = json.load(fh)
            except ValueError as e:
                if skip_broken:
                    print("data: %s skipped (not valid JSON: %s)" % (f, e))
                    continue
                raise ValueError("%s: not valid JSON (%s)" % (f, e)) from None
        out.append(d)
    return out


def _load_players(path):
    """[(file, dict)] of every player under data/players (rules/<algorithm>/*.json, nets/*.json; soccer/game/players.py). The
    file name must be the player's id; where the file sits is checked against its kind by the Database."""
    out = []
    for f in sorted(glob.glob(os.path.join(path, "**", "*.json"), recursive=True)):
        with open(f) as fh:
            try:
                d = json.load(fh)
            except ValueError as e:
                raise ValueError("%s: not valid JSON (%s)" % (f, e)) from None
        if str(d.get("id", "")) != os.path.basename(f)[:-5]:
            raise ValueError("%s: the file name must be the player's id (%r)" % (f, d.get("id")))
        out.append((f, d))
    return out


class Database:
    """Everything under data/: pitches, players and teams (line-ups of players). Loading checks that every team's line-up names
    known players and every rule-based player's archetype exists, so a broken file fails at once with its name."""

    def __init__(self, root=ROOT, my_teams=True):
        from ..ai.rules import ALGORITHMS
        from .players import PlayerDef
        from .teams import Team
        data = os.path.join(root, "data")
        self.pitches = {p.id: p for p in (Pitch(d) for d in _load_dir(os.path.join(data, "pitches")))}
        self.players = {}
        for f, d in _load_players(os.path.join(data, "players")):
            p = PlayerDef(d, root)
            if p.kind == "rules" and p.algorithm not in ALGORITHMS:
                raise ValueError("player %s: unknown algorithm %r (one of %s)" % (p.id, p.algorithm, ", ".join(ALGORITHMS)))
            if os.path.normpath(f) != os.path.normpath(p.path):
                raise ValueError("%s: a %s player belongs in %s" % (f, p.algorithm if p.kind == "rules" else "net",
                                                                    os.path.relpath(p.path, root)))
            if p.id in self.players:
                raise ValueError("%s: player id %s is already used by %s" % (f, p.id, self.players[p.id].path))
            p.local = False
            self.players[p.id] = p
        self._load_local_players(root)
        self.teams = {}
        mine = my_teams_dir() if my_teams else None
        for d in [os.path.join(data, "teams")] + ([mine] if mine else []):
            for t in (Team(x) for x in _load_dir(d, skip_broken=d == mine)):
                missing = [i for i in t.lineup_ids if i not in self.players]
                if missing or not t.lineup_ids:
                    if d == mine:                    # a built team whose player was removed: skipped, never fatal
                        print("data: %s skipped (%s)" % (t.id, "unknown players " + ", ".join(missing) if missing else "empty line-up"))
                        continue
                    raise ValueError("team %s: line-up %s" % (t.id, "names unknown players " + ", ".join(missing) if missing
                                                              else "is empty"))
                if d == mine:
                    t.custom, t.league, t.rl_eval = True, MY_LEAGUE, False
                    if not t.made:                   # built before teams kept their day: the file's
                        try:
                            t.made = time.strftime("%Y-%m-%d", time.localtime(os.path.getmtime(os.path.join(d, t.id + ".json"))))
                        except OSError:
                            pass
                t.players = [self.players[i] for i in t.lineup_ids]
                self.teams[t.id] = t

    def _load_local_players(self, root):
        """The net players made on this machine (local/players/nets, lab/players.py): never fatal, a broken file or a taken id is
        left out with a note. Their models are "local:models/..." (soccer/paths.py)."""
        from ..paths import local_players_dir
        from .players import PlayerDef
        for f in sorted(glob.glob(os.path.join(local_players_dir(root if root != ROOT else None), "*.json"))):
            try:
                with open(f) as fh:
                    d = json.load(fh)
                if str(d.get("id", "")) != os.path.basename(f)[:-5] or d.get("kind") != "net":
                    raise ValueError("the file name must be the id of a net player")
                p = PlayerDef(d, root)
            except (OSError, ValueError) as e:
                print("data: %s skipped (%s)" % (f, e), file=sys.stderr)
                continue
            if p.id in self.players:
                print("data: %s skipped (player id %s is already used by %s)" % (f, p.id, self.players[p.id].path), file=sys.stderr)
                continue
            p.path, p.local = f, True
            self.players[p.id] = p


def _hex(c, default):
    return str(c or default).lstrip("#").lower()[:6]


def team_colors(team):
    """[primary, secondary] kit colours of a team as "rrggbb"."""
    c = team.raw.get("colors", {})
    return [_hex(c.get("primary"), "e56e56"), _hex(c.get("secondary"), "ffffff")]


# How much of the shirt the second colour covers, per pattern, as web/draw.js kit() paints it on the disc (keep the two in step;
# "chevron" is not painted there, so it shows the first colour only).
KIT_SHARE = {"solid": 0.0, "chevron": 0.0, "stripes": 0.4102, "hoops": 0.4102, "halves": 0.5, "band": 0.3762}
WHITE, BLACK = "f2f2f2", "1d1d1f"
KIT_CONTRAST = 26.0                # the least kit_contrast (CIEDE2000 units) at which two kits are told apart at a glance


def _lab(h):
    """"rrggbb" -> CIE L*a*b* (D65)."""
    def lin(c):
        c = int(h[c:c + 2], 16) / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = lin(0), lin(2), lin(4)
    xyz = (0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047, 0.2126 * r + 0.7152 * g + 0.0722 * b, \
          (0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883
    f = [t ** (1.0 / 3.0) if t > 216.0 / 24389.0 else (24389.0 / 27.0 * t + 16.0) / 116.0 for t in xyz]
    return 116.0 * f[1] - 16.0, 500.0 * (f[0] - f[1]), 200.0 * (f[1] - f[2])


def color_diff(x, y):
    """CIEDE2000 colour difference of two "rrggbb" colours (0 = the same; about 2 is just noticeable; 100 = black / white)."""
    import math
    (l1, a1, b1), (l2, a2, b2) = _lab(x), _lab(y)
    cm = (math.hypot(a1, b1) + math.hypot(a2, b2)) / 2.0
    g = 0.5 * (1.0 - math.sqrt(cm ** 7 / (cm ** 7 + 25.0 ** 7)))
    a1, a2 = a1 * (1.0 + g), a2 * (1.0 + g)
    c1, c2 = math.hypot(a1, b1), math.hypot(a2, b2)
    h1, h2 = math.degrees(math.atan2(b1, a1)) % 360.0, math.degrees(math.atan2(b2, a2)) % 360.0
    dl, dc = l2 - l1, c2 - c1
    dh = 0.0 if c1 * c2 == 0 else h2 - h1 - 360.0 if h2 - h1 > 180.0 else h2 - h1 + 360.0 if h2 - h1 < -180.0 else h2 - h1
    dhh = 2.0 * math.sqrt(c1 * c2) * math.sin(math.radians(dh) / 2.0)
    lm, cm2 = (l1 + l2) / 2.0, (c1 + c2) / 2.0
    hm = h1 + h2 if c1 * c2 == 0 else (h1 + h2) / 2.0 if abs(h1 - h2) <= 180.0 else (h1 + h2 + 360.0) / 2.0 if h1 + h2 < 360.0 \
        else (h1 + h2 - 360.0) / 2.0
    t = 1.0 - 0.17 * math.cos(math.radians(hm - 30.0)) + 0.24 * math.cos(math.radians(2.0 * hm)) \
        + 0.32 * math.cos(math.radians(3.0 * hm + 6.0)) - 0.20 * math.cos(math.radians(4.0 * hm - 63.0))
    sl = 1.0 + 0.015 * (lm - 50.0) ** 2 / math.sqrt(20.0 + (lm - 50.0) ** 2)
    sc, sh = 1.0 + 0.045 * cm2, 1.0 + 0.015 * cm2 * t
    rt = -2.0 * math.sqrt(cm2 ** 7 / (cm2 ** 7 + 25.0 ** 7)) * math.sin(math.radians(60.0 * math.exp(-((hm - 275.0) / 25.0) ** 2)))
    return math.sqrt((dl / sl) ** 2 + (dc / sc) ** 2 + (dhh / sh) ** 2 + rt * (dc / sc) * (dhh / sh))


def kit_contrast(kit_a, kit_b, pattern_a="solid", pattern_b="solid"):
    """How far apart two kits look ([primary, secondary] "rrggbb" + pattern): each shirt is the colours it shows, weighted by the
    area they cover (KIT_SHARE), and the contrast is the least colour change (CIEDE2000) that turns one shirt into the other (the
    earth mover's distance of the two). So red-and-black halves against black-and-red halves is 0, red against red-and-white halves
    is half of red against white."""
    sa, sb = KIT_SHARE.get(pattern_a, 0.0), KIT_SHARE.get(pattern_b, 0.0)
    wa, wb = (1.0 - sa, sa), (1.0 - sb, sb)
    cost = [[color_diff(x, y) for y in kit_b] for x in kit_a]
    best = None
    for t in (max(0.0, wb[0] - wa[1]), min(wa[0], wb[0])):      # the flow from a's first colour to b's first: a linear cost, so an end
        flow = (t, wa[0] - t, wb[0] - t, wa[1] - wb[0] + t)
        c = flow[0] * cost[0][0] + flow[1] * cost[0][1] + flow[2] * cost[1][0] + flow[3] * cost[1][1]
        best = c if best is None else min(best, c)
    return best


def kit_choices(team):
    """The kits a team may wear, in order of preference: its own shirt, the colours swapped, its first colour only, its second colour
    only, white, black ([[primary, secondary], pattern]; a one-colour shirt is plain)."""
    p, s = team_colors(team)
    pattern = str(team.raw.get("kit", "solid"))
    return [[[p, s], pattern], [[s, p], pattern], [[p, p], "solid"], [[s, s], "solid"], [[WHITE, WHITE], "solid"],
            [[BLACK, BLACK], "solid"]]


def resolve_kits(team_a, team_b):
    """MatchConfig.resolve_kits: [[primary, secondary] of team A, of team B], "rrggbb". Team A wears its own shirt; team B wears the
    first of kit_choices (own, swapped, first colour, second colour, white, black) that stands KIT_CONTRAST apart from it, or the
    one that stands furthest apart when none does, so the teams never look the same."""
    ka, pa = team_colors(team_a), str(team_a.raw.get("kit", "solid"))
    best, best_c = None, -1.0
    for kb, pb in kit_choices(team_b):
        c = kit_contrast(ka, kb, pa, pb)
        if c >= KIT_CONTRAST:
            return [ka, kb]
        if c > best_c:
            best, best_c = kb, c
    return [ka, best]


_DB = None


def database():
    global _DB
    if _DB is None:
        _DB = Database()
    return _DB


def reload():
    """Forget the loaded data (after a team was built or deleted in the game); the next database() reads the files again."""
    global _DB
    _DB = None
    return database()
