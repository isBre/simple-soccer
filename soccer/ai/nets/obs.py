"""What a net player sees: its observation, a list of numbers computed from its team's public view (soccer/core/view.py,
docs/public_view.md) and nothing else. Every function takes the view as `m` and the player's own body as `p`. Training
(rl/env.py), the game recorder and every match build it from a View, so a net sees in play exactly what it saw in training
(tests/test_view.py also checks that the Match itself would give the same numbers).

Layouts (a net file says "obs": "slots76"; older files are recognised by their input size, features_for / LAYOUTS):
  slots76   every team size, with the teammates' calls (features_slots)
  team46    5v5, role-free: teammates and opponents nearest first (features_team)
  rank56    team46 + each player's rank by distance to the ball and by depth (features_rank)
  ego       8n + 14 numbers (54 at 5v5): slot order, the ball and the goal relative to me, my slot (features_ego; the oldest nets)
  blocks    any combination of BLOCKS, named by its blocks: "me+ball+goals" (features_blocks; user, 2026-12-05). The file says
            the name; a layout without `mates` / `opps` ignores everybody else, and every block layout plays every size.

The observation functions are replaced by their compiled twins (_obs.pyx: the same numbers bit for bit) when that module is built
(setup.py); SOCCER_PURE=1 keeps these. COMPILED says which runs."""
import os

from ...core.public import HOLD, INTENTS, ball_held

LEGACY_OBS = 54                   # the ego observation at 5v5 (8n + 14, features_ego): the first RL teams
TEAM_OBS = 46                     # role-free team observation (features_team)
RANK_OBS = 56                     # features_team + 10 rank numbers (features_rank)
SLOTS_OBS = 76                    # every size, with the teammates' calls (features_slots); the net file says "obs": "slots76"
SLOTS_NAME = "slots76"


# ---------------------------------------------------------------- observations

def _push(out, pos: complex, vel: complex, s: float, pd):
    out += (pos.real * s / pd.out_x, pos.imag / pd.out_y, vel.real * s / 5.0, vel.imag / 5.0)


def features_team(m, p):
    """Role-free observation (46 numbers, no player ID): the same picture for every player, from its own point of view (the
    pitch is mirrored so the team always attacks to the right). Me, my 4 teammates NEAREST FIRST, the 5 opponents NEAREST
    FIRST (position and speed each, scaled by the pitch and by 5), the ball (position and speed), kickoff on (0/1), goal
    celebration on (0/1). Sorting by distance instead of by slot keeps a player from knowing which "role" it has."""
    s = m.attack_dir(p.team)
    pd = m.pitch
    out = []
    _push(out, p.pos, p.vel, s, pd)
    key = lambda o: (abs(o.pos - p.pos) ** 2, o.uid)
    for group in ([o for o in m.team_lists[p.team] if o is not p], list(m.team_lists[1 - p.team])):
        group.sort(key=key)
        for o in group:
            _push(out, o.pos, o.vel, s, pd)
    _push(out, m.ball_pos, m.ball_vel, s, pd)
    out.append(1.0 if m.kickoff_active else 0.0)
    out.append(1.0 if m.state == 1 else 0.0)
    return out


def features_slots(m, p, present=None):
    """The observation of every team size (76 numbers, SLOTS_NAME), from the public view (or the match itself, in training).
    The pitch is mirrored so the team attacks to the right; positions are scaled by the pitch, speeds by 5.
      me                    position and speed                                                    4
      4 teammate slots      nearest first: position and speed, on the pitch (1), its call (5, INTENTS order)    4 x 10
      5 opponent slots      nearest first: position and speed, on the pitch (1)                    5 x 5
      ball                  position and speed                                                    4
      flags                 kickoff on, our kickoff, goal celebration                             3
    A slot nobody fills (a smaller size, a player removed in training) is zeros with "on the pitch" 0, so one net plays every
    size. `present`: the uids of the players on the pitch (training removes some); default all of m.players."""
    s = m.attack_dir(p.team)
    pd = m.pitch
    on = present if present is not None else {o.uid for o in m.players}
    out = []
    _push(out, p.pos, p.vel, s, pd)
    key = lambda o: (abs(o.pos - p.pos) ** 2, o.uid)
    mates = sorted((o for o in m.team_lists[p.team] if o is not p and o.uid in on), key=key)[:4]
    for o in mates:
        _push(out, o.pos, o.vel, s, pd)
        out.append(1.0)
        out += [1.0 if o.intent == c else 0.0 for c in INTENTS]
    out += [0.0] * (10 * (4 - len(mates)))
    opps = sorted((o for o in m.team_lists[1 - p.team] if o.uid in on), key=key)[:5]
    for o in opps:
        _push(out, o.pos, o.vel, s, pd)
        out.append(1.0)
    out += [0.0] * (5 * (5 - len(opps)))
    _push(out, m.ball_pos, m.ball_vel, s, pd)
    out.append(1.0 if m.kickoff_active else 0.0)
    out.append(1.0 if m.kickoff_active and m.kickoff_team == p.team else 0.0)
    out.append(1.0 if m.state == 1 else 0.0)
    return out


def ranks(m, p):
    """10 role-free derived numbers (user OK, 2026-11-21): for me and my 4 teammates in the order of features_team (nearest
    first), the player's rank in our team by distance to the ball (0 = nearest) and by depth (0 = deepest, nearest our own
    goal), each divided by (team size - 1). They fix no role: a rank changes with the situation, and two players swap ranks as
    they move. The same information is in the 46 positions, but a small net cannot sort 5 points easily."""
    s = m.attack_dir(p.team)
    team = m.team_lists[p.team]
    n = max(len(team) - 1, 1)
    key = lambda o: (abs(o.pos - p.pos) ** 2, o.uid)
    order = [p] + sorted([o for o in team if o is not p], key=key)
    by_ball = {o.uid: i for i, o in enumerate(sorted(team, key=lambda o: (abs(o.pos - m.ball_pos) ** 2, o.uid)))}
    by_depth = {o.uid: i for i, o in enumerate(sorted(team, key=lambda o: (o.pos.real * s, o.uid)))}
    out = []
    for o in order:
        out += (by_ball[o.uid] / n, by_depth[o.uid] / n)
    return out


def features_rank(m, p):
    """features_team followed by ranks (56 numbers for 5 players)."""
    return _features_team_py(m, p) + _ranks_py(m, p)


def features_ego(m, p):
    """Older ego observation (8n + 14 numbers: 54 at 5v5): me, ball, teammates and opponents in slot order, then the ball
    relative to me (fine scale, so the kick range is learnable), the opponent goal relative to me and the one-hot of my slot."""
    s = m.attack_dir(p.team)
    pd = m.pitch
    out = []
    _push(out, p.pos, p.vel, s, pd)
    _push(out, m.ball_pos, m.ball_vel, s, pd)
    for o in m.team_lists[p.team]:
        if o is not p:
            _push(out, o.pos, o.vel, s, pd)
    for o in m.team_lists[1 - p.team]:
        _push(out, o.pos, o.vel, s, pd)
    rel = m.ball_pos - p.pos
    out.append(min(max(rel.real * s / 40.0, -6.0), 6.0))
    out.append(min(max(rel.imag / 40.0, -6.0), 6.0))
    out.append(min(abs(rel) / 40.0, 6.0))
    out.append((s * pd.half_w - p.pos.real) * s / 400.0)
    out.append((0.0 - p.pos.imag) / 400.0)
    out += [1.0 if p.slot == k else 0.0 for k in range(5)]      # one-hot of the player's slot: lets roles emerge
    return out


# ---------------------------------------------------------------- blocks: observations made of parts (user, 2026-12-05)

def _b_me(m, p, c):
    out = []
    _push(out, p.pos, p.vel, c["s"], m.pitch)
    return out


def _b_ball(m, p, c):
    out = []
    _push(out, m.ball_pos, m.ball_vel, c["s"], m.pitch)
    return out


def _b_ball_rel(m, p, c):
    rel = m.ball_pos - p.pos                                    # fine scale (40 px), so the kick range is learnable; as the ego layout
    return [min(max(rel.real * c["s"] / 40.0, -6.0), 6.0), min(max(rel.imag / 40.0, -6.0), 6.0), min(abs(rel) / 40.0, 6.0)]


def _b_goals(m, p, c):
    """Both goal mouths relative to me (x, y, distance; / 400 px). The absolute goal positions would be constants (the
    observation is mirrored so the team always attacks +x): only where they are FROM ME says something."""
    s, hw = c["s"], m.pitch.half_w
    out = []
    for gx in (s * hw, -s * hw):                                # the goal we attack, then ours
        rel = complex(gx, 0.0) - p.pos
        out += (rel.real * s / 400.0, rel.imag / 400.0, abs(rel) / 400.0)
    return out


def _sorted(m, p, c, key):
    got = c.get(key)
    if got is None:
        on = c["on"]
        near = lambda o: (abs(o.pos - p.pos) ** 2, o.uid)
        if key == "mates":
            got = sorted((o for o in m.team_lists[p.team] if o is not p and o.uid in on), key=near)[:4]
        else:
            got = sorted((o for o in m.team_lists[1 - p.team] if o.uid in on), key=near)[:5]
        c[key] = got
    return got


def _b_mates(m, p, c):
    out = []
    mates = _sorted(m, p, c, "mates")
    for o in mates:
        _push(out, o.pos, o.vel, c["s"], m.pitch)
        out.append(1.0)
    return out + [0.0] * (5 * (4 - len(mates)))


def _b_calls(m, p, c):
    out = []
    mates = _sorted(m, p, c, "mates")                           # the same teammates, in the same order, as `mates`
    for o in mates:
        out += [1.0 if o.intent == k else 0.0 for k in INTENTS]
    return out + [0.0] * (5 * (4 - len(mates)))


def _b_opps(m, p, c):
    out = []
    opps = _sorted(m, p, c, "opps")
    for o in opps:
        _push(out, o.pos, o.vel, c["s"], m.pitch)
        out.append(1.0)
    return out + [0.0] * (5 * (5 - len(opps)))


def _b_flags(m, p, c):
    return [1.0 if m.kickoff_active else 0.0, 1.0 if m.kickoff_active and m.kickoff_team == p.team else 0.0,
            1.0 if m.state == 1 else 0.0]


def _b_clock(m, p, c):
    return [min(max(m.time_left / max(m.duration, 1.0), 0.0), 1.0), 1.0 if m.overtime else 0.0]


def _b_score(m, p, c):
    d = m.scores[p.team] - m.scores[1 - p.team]
    return [min(max(d, -3), 3) / 3.0]


# ---------------------------------------------------------------- relative blocks: no absolute coordinate (user, 2026-12-12: "what if we
# remove the current position of the player and set the observation relative to the player? would allow training on different
# courts"). Positions are from me, in px / REL_SCALE (clipped to +-REL_CLIP), the same on every pitch; where the walls and the
# goals are comes from `walls` / `goals`, the pitch's own size from `pitch`. Speeds as everywhere (/ 5). Mirrored like the rest.
REL_SCALE = 400.0
REL_CLIP = 4.0


def _rel(out, p, o, s):
    d = o.pos - p.pos
    out += (min(max(d.real * s / REL_SCALE, -REL_CLIP), REL_CLIP), min(max(d.imag / REL_SCALE, -REL_CLIP), REL_CLIP),
            o.vel.real * s / 5.0, o.vel.imag / 5.0)


def _b_vel(m, p, c):
    return [p.vel.real * c["s"] / 5.0, p.vel.imag / 5.0]


def _b_ball_vec(m, p, c):
    out = []
    _rel(out, p, m.ball, c["s"])
    return out


def _b_walls(m, p, c):
    """How far the four lines are from me (px / REL_SCALE): the goal line we attack, ours, the touch line at +y, at -y."""
    s, pd, x, y = c["s"], m.pitch, p.pos.real * c["s"], p.pos.imag
    return [(pd.half_w - x) / REL_SCALE, (pd.half_w + x) / REL_SCALE, (pd.half_h - y) / REL_SCALE, (pd.half_h + y) / REL_SCALE]


def _b_pitch(m, p, c):
    """The pitch's own size (1.0 each on the arena): half length, half width, goal half-width."""
    pd = m.pitch
    return [pd.half_w / 640.0, pd.half_h / 300.0, pd.goal_half / 115.0]


def _b_mates_rel(m, p, c):
    out = []
    mates = _sorted(m, p, c, "mates")
    for o in mates:
        _rel(out, p, o, c["s"])
        out.append(1.0)
    return out + [0.0] * (5 * (4 - len(mates)))


def _b_opps_rel(m, p, c):
    out = []
    opps = _sorted(m, p, c, "opps")
    for o in opps:
        _rel(out, p, o, c["s"])
        out.append(1.0)
    return out + [0.0] * (5 * (5 - len(opps)))


def _b_touch(m, p, c):
    """Who touched the ball last: 1 us, -1 them, 0 nobody yet."""
    t = m.last_touch
    return [0.0 if t is None else 1.0 if t.team == p.team else -1.0]


def _b_hold(m, p, c):
    """How long one side has had the ball: 0 at its first touch, 1 (us) / -1 (them) from HOLD on."""
    t = m.last_touch
    return [0.0 if t is None else min(ball_held(m, t.team) / HOLD, 1.0) * (1.0 if t.team == p.team else -1.0)]


# name -> (width, function, what it is). The order here is the order in the observation, whatever the order in the name.
BLOCKS = {
    "me":       (4, _b_me, "my position and speed"),
    "ball":     (4, _b_ball, "the ball's position and speed"),
    "ball_rel": (3, _b_ball_rel, "the ball relative to me (x, y, distance; fine scale)"),
    "goals":    (6, _b_goals, "both goals relative to me (x, y, distance each)"),
    "mates":    (20, _b_mates, "4 teammate slots, nearest first: position and speed, on the pitch"),
    "calls":    (20, _b_calls, "the call of each teammate slot (5 each, INTENTS order)"),
    "opps":     (25, _b_opps, "5 opponent slots, nearest first: position and speed, on the pitch"),
    "flags":    (3, _b_flags, "kickoff on, our kickoff, goal celebration"),
    "clock":    (2, _b_clock, "share of the match left, golden-goal overtime"),
    "score":    (1, _b_score, "goal difference (ours - theirs, clipped to 3, / 3)"),
    # relative blocks (2026-12-12): with these and ball_rel / goals / flags a layout has no absolute coordinate (REL_LAYOUT)
    "vel":       (2, _b_vel, "my speed only (no position)"),
    "ball_vec":  (4, _b_ball_vec, "the ball relative to me (x, y; coarse scale, / 400 px) and its speed"),
    "walls":     (4, _b_walls, "distance from me to the goal line we attack, ours, the touch line at +y, at -y (/ 400 px)"),
    "pitch":     (3, _b_pitch, "the pitch's half length, half width and goal half-width (1 each on the arena)"),
    "mates_rel": (20, _b_mates_rel, "4 teammate slots, nearest first: position relative to me (/ 400 px), speed, on the pitch"),
    "opps_rel":  (25, _b_opps_rel, "5 opponent slots, nearest first: position relative to me (/ 400 px), speed, on the pitch"),
    "touch":     (1, _b_touch, "who touched the ball last: 1 us, -1 them, 0 nobody yet"),       # 2026-12-16, role5_*
    "hold":      (1, _b_hold, "how long one side has had the ball: 0 at its first touch, 1 us / -1 them from 1 s on"),   # for the zone "outlet"
}
# every relative block a net needs to play: nothing in it says where on the pitch I am except through walls / goals
REL_LAYOUT = "vel+ball_rel+ball_vec+goals+walls+pitch+mates_rel+opps_rel+flags+clock+score"


_PARSED = {}


def parse_blocks(name):
    """'ball+me+goals' -> ('me', 'ball', 'goals') (BLOCKS order, no repeats); None when the name is not a block layout.
    Remembered per name (every net asks every tick)."""
    try:
        return _PARSED[name]
    except KeyError:
        got = _PARSED[name] = _parse_blocks(name)
        return got
    except TypeError:                                           # an unhashable name
        return _parse_blocks(name)


def _parse_blocks(name):
    parts = [x.strip() for x in str(name or "").split("+") if x.strip()]
    if not parts or any(x not in BLOCKS for x in parts):
        return None
    return tuple(b for b in BLOCKS if b in parts)


def blocks_name(blocks):
    return "+".join(blocks)


def blocks_width(blocks):
    return sum(BLOCKS[b][0] for b in blocks)


def features_blocks(m, p, blocks, present=None):
    """The observation made of these blocks (parse_blocks), from the public view: mirrored so the team attacks +x, positions /
    the pitch, speeds / 5 (as every layout). `present`: the uids on the pitch (training removes some); default all players."""
    c = {"s": m.attack_dir(p.team), "on": present if present is not None else {o.uid for o in m.players}}
    out = []
    for b in blocks:
        out += BLOCKS[b][1](m, p, c)
    return out


def layout_of(n_in, name=""):
    """The layout a net reads: its file's name when it has one ('slots76', a block name), else its input size
    (46 team, 56 rank, 76 slots, anything else the ego layout of some size). Returns a key of LAYOUT_DIMS or a block name."""
    if name and parse_blocks(name):
        return blocks_name(parse_blocks(name))
    if name == SLOTS_NAME or n_in == SLOTS_OBS:
        return "slots"
    return {TEAM_OBS: "team", RANK_OBS: "rank"}.get(n_in, "legacy")


LAYOUT_DIMS = {"legacy": LEGACY_OBS, "team": TEAM_OBS, "rank": RANK_OBS, "slots": SLOTS_OBS}


def layout_dim(layout):
    """Numbers of a layout (rl/env.py's names or a block name)."""
    b = parse_blocks(layout)
    return blocks_width(b) if b else LAYOUT_DIMS[layout]


def features_for(m, p, n_in, name=""):
    """The observation a net of this input size (and file layout name) expects (LAYOUTS; a block name: features_blocks; any
    other size: the ego layout of its team size)."""
    b = parse_blocks(name) if name else None
    if b:
        return features_blocks(m, p, b)
    return LAYOUTS.get(n_in, features_ego)(m, p)


class _Frame:
    """What every observation of one tick shares, computed once: each player's 4 scaled numbers from both teams' points of
    view, the squared distance of every pair, and each team's ranks by distance to the ball and by depth. features_many builds
    from it exactly the lists features_team / features_rank / features_ego return (same values, same order)."""

    def __init__(self, m):
        pd = m.pitch
        ox, oy = pd.out_x, pd.out_y
        self.m = m
        self.teams = m.team_lists
        players = [o for t in self.teams for o in t]
        self.push = {}                                 # (uid, s) -> 4 numbers
        for o in players + [m.ball]:
            pos, vel = o.pos, o.vel
            y, vy = pos.imag / oy, vel.imag / 5.0
            key = id(o) if o is m.ball else o.uid
            self.push[key, 1.0] = (pos.real * 1.0 / ox, y, vel.real * 1.0 / 5.0, vy)
            self.push[key, -1.0] = (pos.real * -1.0 / ox, y, vel.real * -1.0 / 5.0, vy)
        self.ball_key = id(m.ball)
        self.d2 = {}                                   # (uid_a, uid_b) -> abs(a.pos - b.pos) ** 2 (symmetric)
        for i, a in enumerate(players):
            for b in players[i + 1:]:
                d = abs(a.pos - b.pos) ** 2
                self.d2[a.uid, b.uid] = self.d2[b.uid, a.uid] = d
        self.flags = (1.0 if m.kickoff_active else 0.0, 1.0 if m.state == 1 else 0.0)
        self._ranks = {}

    def team_ranks(self, team):
        r = self._ranks.get(team)
        if r is None:
            m, lst = self.m, self.teams[team]
            s = m.attack_dir(team)
            bp = m.ball_pos
            by_ball = {o.uid: i for i, o in enumerate(sorted(lst, key=lambda o: (abs(o.pos - bp) ** 2, o.uid)))}
            by_depth = {o.uid: i for i, o in enumerate(sorted(lst, key=lambda o: (o.pos.real * s, o.uid)))}
            r = self._ranks[team] = (by_ball, by_depth, max(len(lst) - 1, 1))
        return r


def features_many(m, players, team=True, rank=False, legacy=False, frame=None):
    """The observations of several players of the same tick, concatenated: per player features_team (team), then ranks (rank,
    after the team observation), then the legacy ego features with the slot one-hot (legacy). Identical to calling those."""
    f = frame if isinstance(frame, _PyFrame) else _PyFrame(m)
    push, d2 = f.push, f.d2
    out = []
    for p in players:
        s = m.attack_dir(p.team)
        if team:
            uid = p.uid
            out += push[uid, s]
            mates = [o for o in f.teams[p.team] if o is not p]
            mates.sort(key=lambda o: (d2[uid, o.uid], o.uid))
            for o in mates:
                out += push[o.uid, s]
            opps = list(f.teams[1 - p.team])
            opps.sort(key=lambda o: (d2[uid, o.uid], o.uid))
            for o in opps:
                out += push[o.uid, s]
            out += push[f.ball_key, s]
            out += f.flags
            if rank:
                by_ball, by_depth, n = f.team_ranks(p.team)
                out += (by_ball[uid] / n, by_depth[uid] / n)
                for o in mates:
                    out += (by_ball[o.uid] / n, by_depth[o.uid] / n)
        if legacy:
            out += push[p.uid, s]
            out += push[f.ball_key, s]
            for o in f.teams[p.team]:
                if o is not p:
                    out += push[o.uid, s]
            for o in f.teams[1 - p.team]:
                out += push[o.uid, s]
            pd = m.pitch
            rel = m.ball_pos - p.pos
            out.append(min(max(rel.real * s / 40.0, -6.0), 6.0))
            out.append(min(max(rel.imag / 40.0, -6.0), 6.0))
            out.append(min(abs(rel) / 40.0, 6.0))
            out.append((s * pd.half_w - p.pos.real) * s / 400.0)
            out.append((0.0 - p.pos.imag) / 400.0)
            out += [1.0 if p.slot == k else 0.0 for k in range(5)]
    return out


def features_group(m, players, n_in, name=""):
    """features_for for several players of the same tick: one list per player."""
    b = parse_blocks(name) if name else None
    if b:
        on = {o.uid for o in m.players}
        return [features_blocks(m, p, b, on) for p in players]
    if n_in == SLOTS_OBS:
        on = {o.uid for o in m.players}
        return [features_slots(m, p, on) for p in players]
    if n_in in (TEAM_OBS, RANK_OBS):
        f = m.__dict__.get("_frame")                   # a View keeps one per state (reset by its refresh): every net of the tick shares it
        if f is None:
            f = _Frame(m)
            if "_frame" in m.__dict__:
                m._frame = f
        return [features_many(m, [p], True, n_in == RANK_OBS, False, f) for p in players]
    return [features_ego(m, p) for p in players]


def fits(n_in, team_size, name=""):
    """A net can play this team size: a block layout, the slots observation (76) and the ego layout (8n+14) at any size; the
    team (46) and rank (56) observations exist only for 5v5 (features_for picks them by input size, so a 46-input net is never
    read as the ego layout of 4v4)."""
    b = parse_blocks(name) if name else None
    if b:
        return blocks_width(b) == n_in and 1 <= team_size <= 5
    if n_in == SLOTS_OBS:
        return 1 <= team_size <= 5
    if n_in in (TEAM_OBS, RANK_OBS):
        return team_size == 5
    return n_in == 8 * team_size + 14


# the layouts a net's input size selects (features_for; any other size is the ego layout of its team size)
LAYOUTS = {SLOTS_OBS: features_slots, TEAM_OBS: features_team, RANK_OBS: features_rank}

# the Python versions under names the compiled twins never replace (the fallback and the reference of tests/test_compiled.py)
_features_team_py, _ranks_py, _PyFrame = features_team, ranks, _Frame

COMPILED = False
if not os.environ.get("SOCCER_PURE"):
    try:
        from . import _obs
    except ImportError:
        _obs = None
    if _obs is not None:
        _PY = {"features_team": features_team, "features_slots": features_slots, "ranks": ranks, "features_rank": features_rank,
               "features_ego": features_ego, "features_blocks": features_blocks, "features_many": features_many, "_Frame": _Frame}
        _obs._py.update(_PY)
        features_team, features_slots, ranks, features_rank = _obs.features_team, _obs.features_slots, _obs.ranks, _obs.features_rank
        features_ego, features_blocks, features_many, _Frame = _obs.features_ego, _obs.features_blocks, _obs.features_many, _obs._Frame
        LAYOUTS = {SLOTS_OBS: features_slots, TEAM_OBS: features_team, RANK_OBS: features_rank}
        COMPILED = True
