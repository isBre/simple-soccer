"""How a player plays, said from its match statistics alone: tags, the players it plays like and a one-line description. Every
player goes through the same path (a rule-based player, a net, an imitation of a person): its profile per 90 s of play
(elo/metrics.py: its traced pickups at one size), compared with every other profiled player of that size. Nothing here reads a
player's file, its algorithm or its settings; how strong it is, is its Elo (elo/, docs/ratings.md), never a tag.

  tags        a tag (Finisher, Creator, ...) is earned by standing in the top TAG_PCT of the size's players on the tag's
              statistics (the mean of their percentiles, a low value counting for the "lower" ones); each tag carries its
              evidence: every statistic with the player's value and percentile
  position    Keeper, Defender, Midfielder, Forward or Ball chaser, from where it stands and what it does (`position`): fixed limits,
              not percentiles, so a keeper stays one however many keepers there are. Described, never given: nothing in a match reads it
  like        the LIKE nearest players by the standardized profile (z-scores over the size's players) of LIKE_KEYS
  text        a generated sentence, one phrase per beat (where it plays; with the ball; without it; how much it talks), each the
              most extreme of the beat's statistics beyond TEXT_PCT (the pattern of the team sentence, web/backend/api.py describe)

Only players with at least `min_matches` traced matches are compared and described (fewer: too noisy, `enough` False).

  annotate(players, min_matches)   {id: {"position", "tags", "like", "text", "enough"}} from {id: {"name", "matches", "m": {key: {"v"}}}}
  position(m)                      the position of one profile's "m"
  profile(rows)                    the "m" of one player from analyzed match rows (soccer/metrics/analyze.py, tests and tools)

docs/match_metrics.md "Style" has the definitions."""
import math

from .analyze import COUNTS, SUMS

PER90 = 90.0 * 60.0
# derived values: key -> (numerator, denominator parts, scale) = sum(numerator) / sum(denominator parts) * scale (elo/metrics.py too)
RATIOS = {
    "on_target_pct": ("shots_on_target", ("shots",), 100.0), "pass_pct": ("passes_ok", ("passes_ok", "passes_failed"), 100.0),
    "take_on_pct": ("take_ons_won", ("take_ons_won", "take_ons_failed"), 100.0), "pass_len": ("pass_px", ("passes_ok",), 1.0),
    "depth": ("depth_s", ("pos_t",), 1.0), "width": ("width_s", ("pos_t",), 1.0),
    "ball_dist_in": ("ball_in_s", ("ball_in_t",), 1.0), "ball_dist_out": ("ball_out_s", ("ball_out_t",), 1.0),
    "mate_dist": ("mate_s", ("mate_t",), 1.0), "deepest_pct": ("deepest_t", ("mate_t",), 100.0),
    "highest_pct": ("highest_t", ("mate_t",), 100.0),
    "call_ball_pct": ("call_ball_t", ("call_t",), 100.0), "call_open_pct": ("call_open_t", ("call_t",), 100.0),
    "call_run_pct": ("call_run_t", ("call_t",), 100.0), "call_cover_pct": ("call_cover_t", ("call_t",), 100.0),
}

LABELS = {"shots": "Shots", "xg": "xG", "xa": "xA", "key_passes": "Key passes", "take_ons_won": "Take-ons won",
          "interceptions": "Interceptions", "recoveries": "Recoveries", "ball_dist_out": "To the ball, their ball (px)",
          "depth": "Depth", "deepest_pct": "Deepest of its side %", "width": "Width", "calls": "Calls",
          "passes_ok": "Passes", "highest_pct": "Most advanced of its side %"}

# id, label, [(statistic, +1 higher earns it | -1 lower earns it)]
TAGS = (
    ("finisher", "Finisher", (("shots", 1), ("xg", 1))),
    ("creator", "Creator", (("xa", 1), ("key_passes", 1))),
    ("dribbler", "Dribbler", (("take_ons_won", 1),)),
    ("ball_winner", "Ball winner", (("interceptions", 1), ("recoveries", 1))),
    ("presser", "Presser", (("ball_dist_out", -1),)),
    ("deep", "Deep", (("depth", -1), ("deepest_pct", 1))),
    ("wide", "Wide", (("width", 1),)),
    ("talker", "Talker", (("calls", 1),)),
)
TAG_PCT = 80                      # a tag: the mean percentile of its statistics at least this (the top fifth of the size)
MAX_TAGS = 3

# the position (user, 2026-12-16): who follows the ball wherever it goes has none of the four and is a Ball chaser; the others go by
# their line = depth + (most advanced of its side - deepest, shares of the time) + WAY x (-1 all defending .. +1 all attacking)
POSITIONS = {"keeper": "Keeper", "defender": "Defender", "midfielder": "Midfielder", "forward": "Forward", "chaser": "Ball chaser"}
CHASE_PX = 130.0                  # mean distance to the ball, ours and theirs: two groups, swarming nets at ~100 and the rest from ~140
LINES = (("keeper", -1.3), ("defender", -0.35), ("midfielder", 0.45), ("forward", math.inf))      # each up to its line
WAY = 0.3
MIN_TOUCHES = 1.0                 # per 90 s: a player that never touches the ball (a broken net standing still) plays no position

LIKE_KEYS = ("shots", "xg", "xa", "key_passes", "passes_ok", "pass_len", "take_ons_won", "interceptions", "recoveries", "clearances",
             "touches", "depth", "width", "ball_dist_in", "ball_dist_out", "deepest_pct", "highest_pct", "mate_dist", "calls",
             "call_ball_pct", "call_open_pct", "call_run_pct", "call_cover_pct")
LIKE = 3

# the sentence: beats of (statistic, said when high, said when low); a phrase only beyond TEXT_PCT (or below 100 - TEXT_PCT)
BEATS = (
    (("depth", "plays high up the pitch", "stays back near its own goal"), ("width", "hugs a touchline", "keeps to the middle")),
    (("shots", "shoots at every chance", "rarely shoots"), ("xa", "sets up chances for others", ""),
     ("take_ons_won", "takes players on", ""), ("passes_ok", "moves the ball on with passes", "hardly passes")),
    (("ball_dist_out", "keeps its distance when the other side has the ball", "closes down the ball"),
     ("interceptions", "reads passes and cuts them out", ""), ("recoveries", "mops up loose balls", "")),
    (("calls", "talks to its teammates all the time", "hardly calls"),),
)
TEXT_PCT = 80
PLAIN = "A bit of everything: no part of its game stands out."


def profile(rows):
    """{key: {"v": value}} of one player from its analyzed match rows (analyze()["players"] rows, each with "play_ticks"):
    counts and sums per 90 s of play, RATIOS as the ratio of the sums (None without a denominator)."""
    tot, t = {}, 0.0
    for r in rows:
        t += float(r["play_ticks"])
        for k, v in r.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                tot[k] = tot.get(k, 0.0) + float(v)
    m = {k: {"v": tot.get(k, 0.0) / max(t, 1.0) * PER90} for k in COUNTS + SUMS}
    for k, (num, den, scale) in RATIOS.items():
        bottom = sum(tot.get(x, 0.0) for x in den)
        m[k] = {"v": tot.get(num, 0.0) / bottom * scale if bottom else None}
    return m


def _val(p, k):
    v = (p.get("m") or {}).get(k, {})
    v = v.get("v") if isinstance(v, dict) else v
    return None if v is None or (isinstance(v, float) and math.isnan(v)) else float(v)


def position(m):
    """{"id", "label", "why"} of a profile's "m": where it stands decides, what it does settles the close cases. None without
    teammates (1v1) and for a player that hardly touches the ball."""
    v = {k: _val({"m": m}, k) for k in ("depth", "deepest_pct", "highest_pct", "ball_dist_in", "ball_dist_out", "touches", "shots",
                                        "key_passes", "interceptions", "saves", "clearances", "blocks")}
    if any(x is None for x in v.values()) or v["touches"] < MIN_TOUCHES:
        return None
    ball = (v["ball_dist_in"] + v["ball_dist_out"]) / 2.0
    attack, defence = v["shots"] + v["key_passes"], v["interceptions"] + v["saves"] + v["clearances"] + v["blocks"]
    line = v["depth"] + (v["highest_pct"] - v["deepest_pct"]) / 100.0 + WAY * (attack - defence) / (attack + defence + 0.5)
    pid = "chaser" if ball < CHASE_PX else next(p for p, top in LINES if line < top)
    does = "%.1f shots and key passes, %.1f balls won, saved or cleared per 90 s" % (attack, defence)
    stands = "%.0f px from the ball on average" % ball if pid == "chaser" else \
        "the most advanced of its side %.0f%% of the time" % v["highest_pct"] if pid == "forward" else \
        "the deepest of its side %.0f%% of the time, the most advanced %.0f%%" % (v["deepest_pct"], v["highest_pct"]) if pid == "midfielder" else \
        "the deepest of its side %.0f%% of the time" % v["deepest_pct"]
    return {"id": pid, "label": POSITIONS[pid], "why": "%s; %s" % (stands, does)}


def _pct(vals, v):
    below = sum(1 for x in vals if x < v) + 0.5 * sum(1 for x in vals if x == v)
    return 100.0 * below / len(vals)


def annotate(players, min_matches=1, outside=(), only=None):
    """{id: {"position": {id, label, why} or None, "tags": [{id, label, score, evidence: [{key, label, v, pct}]}], "like": [{id, name, d}], "text", "enough"}} for every
    player of `players` ({id: {"name", "matches", "m": {key: {"v"}}}}, one size); the reference is the players with at least
    min_matches matches. `outside`: ids scored against that reference without joining it (the person of the Ranked page, whatever
    its number of matches; the caller decides when to show it); `only`: the ids to return (default: every player)."""
    outside = set(outside)
    ref = {i: p for i, p in players.items() if p.get("matches", 0) >= min_matches and i not in outside}
    scored = {**ref, **{i: players[i] for i in outside if i in players}}
    keys = {k for _, _, fs in TAGS for k, _ in fs} | set(LIKE_KEYS) | {k for b in BEATS for k, _, _ in b}
    vals = {k: sorted(v for v in (_val(p, k) for p in ref.values()) if v is not None) for k in keys}
    pct = {i: {k: _pct(vals[k], v) for k in keys if vals[k] and (v := _val(p, k)) is not None} for i, p in scored.items()}
    # standardized profiles for "plays like"
    stats = {}
    for k in LIKE_KEYS:
        xs = vals[k]
        if len(xs) >= 2:
            mu = sum(xs) / len(xs)
            sd = math.sqrt(sum((x - mu) ** 2 for x in xs) / (len(xs) - 1))
            if sd > 1e-9:
                stats[k] = (mu, sd)
    z = {i: {k: (_val(p, k) - mu) / sd for k, (mu, sd) in stats.items() if _val(p, k) is not None} for i, p in scored.items()}
    out = {}
    for i, p in players.items():
        if only is not None and i not in only:
            continue
        if i not in scored:
            out[i] = {"position": None, "tags": [], "like": [], "text": "", "enough": False}
            continue
        mine = pct[i]
        tags = []
        for tid, label, feats in TAGS:
            have = [(k, s) for k, s in feats if k in mine]
            if not have:
                continue
            score = sum(mine[k] if s > 0 else 100.0 - mine[k] for k, s in have) / len(have)
            if score >= TAG_PCT:
                tags.append({"id": tid, "label": label, "score": round(score),
                             "evidence": [{"key": k, "label": LABELS.get(k, k), "v": round(_val(p, k), 3), "pct": round(mine[k]),
                                           "lower": s < 0} for k, s in have]})
        tags.sort(key=lambda t: -t["score"])
        like = []
        for j, q in ref.items():
            if j == i:
                continue
            common = [k for k in z[i] if k in z[j]]
            if common:
                d = math.sqrt(sum((z[i][k] - z[j][k]) ** 2 for k in common) / len(common))
                like.append({"id": j, "name": q.get("name", j), "d": round(d, 2)})
        like.sort(key=lambda x: (x["d"], x["id"]))
        out[i] = {"position": position(p.get("m") or {}), "tags": tags[:MAX_TAGS], "like": like[:LIKE], "text": describe(mine), "enough": True}
    return out


def describe(pct):
    """'Plays high up the pitch; shoots at every chance; closes down the ball.' from {statistic: percentile}."""
    said = []
    for beat in BEATS:
        best, best_score = "", 0.0
        for key, hi, lo in beat:
            if key not in pct:
                continue
            v = pct[key]
            text = hi if v >= TEXT_PCT else lo if v <= 100 - TEXT_PCT else ""
            if text and abs(v - 50.0) > best_score:
                best, best_score = text, abs(v - 50.0)
        if best:
            said.append(best)
    if not said:
        return PLAIN
    s = "; ".join(said) + "."
    return s[0].upper() + s[1:]
