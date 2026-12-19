"""The user's tags of a whole match (the Lab's Moments page, lab/moments.py) and the metrics' answer in the same words, so the two can
be compared touch by touch. The rules of every tag are in docs/match_metrics.md "Your labels"; nothing here changes a metric.

A touch here is a spell of analyze.py: one player's touches with nobody else's in between, known by its first tick and its player
(key "tick-player"), so it does not depend on any threshold. A touch has up to three answers (SLOTS):

  got    how he got the ball          won | loose | save | block
  past   he tried to pass an opponent ok | fail   (wall: played off the wall and collected by himself)
  did    what he did with it          pass ok | pass fail | shot on | shot wide | clear | forward ok | forward fail | lost

A record (what the page stores, data.db match_labels):
  {"tags": {key: {"got", "past", "wall", "did", "sub", "unsure"}}, "scrambles": [[tick, tick], ...], "goals": {"0": {"assist": k | -1}},
   "notes": [{"tick", "text"}], "why": {key: {"reason", "text"}}, "seen": the tick the match was checked up to}

  kind_of(tag, slot)            the event a tag stands for (KINDS), "" when it stands for none
  metric_items(detail(trace))   the metrics' events as [{"slot", "kind", "word", "spells": [spell index, ...]}], and the goals' assists
  compare(m, record)            one match: every touch where one of the two says something (rows), the goals, what fell in a scramble
  score(comparisons)            per event: how often the metrics are right when they say it, how often they find the user's, what they
                                say instead; pooled over matches, with intervals that resample whole matches
  held_back(file)               3 matches in 10, picked by their name: never used to tune a threshold (tools/metrics_tune.py)"""
import collections
import hashlib

import numpy as np

SLOTS = ("got", "past", "did")
GOT = ("won", "loose", "save", "block")
DID = {"pass": ("ok", "fail"), "shot": ("on", "wide"), "clear": (), "forward": ("ok", "fail"), "lost": ()}
# the events, in the order of the page; `loose_kick` is only the metrics' word (the user has no such tag: it is what "ball forward" is for)
KINDS = {"pass_ok": "Pass, arrived", "pass_fail": "Pass, failed", "shot_on": "Shot on target", "shot": "Shot, wide", "clear": "Clearance",
         "forward": "Ball forward", "take_on": "Take-on won", "take_on_fail": "Take-on failed", "lost": "Lost it", "intercept": "Won it",
         "recovery": "Loose ball", "save": "Save", "block": "Block", "assist": "Assist", "loose_kick": "Loose kick"}
WORDS = {"combo": "short touch", "knock": "knock-on"}     # what the metrics saw where they count no event
GOAL_OF = 30                    # examples of an event that are enough to judge its definition
HOLD = 3                        # of 10 matches


def held_back(file):
    return int(hashlib.sha1(file.encode()).hexdigest()[:8], 16) % 10 < HOLD


def key_of(s):
    return "%d-%d" % (s.t0, s.k)


def kind_of(tag, slot):
    """The event (KINDS) a tag stands for in a slot, "" for none."""
    if slot == "got":
        return {"won": "intercept", "loose": "recovery", "save": "save", "block": "block"}.get(tag.get("got"), "")
    if slot == "past":
        return {"ok": "take_on", "fail": "take_on_fail"}.get(tag.get("past"), "")
    did, sub = tag.get("did"), tag.get("sub")
    if did == "pass":
        return "pass_fail" if sub == "fail" else "pass_ok"
    if did == "shot":
        return "shot" if sub == "wide" else "shot_on"
    if not did and tag.get("past") == "fail":
        return "lost"                                       # a failed take-on loses the ball: no second tag asked for
    return did if did in ("clear", "forward", "lost") else ""


def metric_items(m):
    """The metrics' answer for an analysed match (analyze.detail): [{"slot", "kind", "word", "spells"}] (a take-on spans every spell
    of its carry, the rest one), one item per slot and spell, and {goal index: assist or -1} (own goals left out)."""
    at = {(s.t0, s.k): s for s in m.sp}
    out, assists = {}, {}

    def put(slot, kind, spells, word=""):
        out[(slot, spells[0])] = {"slot": slot, "kind": kind, "word": word or KINDS[kind], "spells": spells}

    for kc in m.kk:                                          # the last kick of a spell that is an event says what he did
        kind = {"pass": {"ok": "pass_ok", "lost": "pass_fail"}.get(kc.outcome, ""), "shot": "shot_on" if kc.on_target else "shot",
                "clear": "clear", "loose": "loose_kick"}.get(kc.kind, "")
        if kind or (kc.kind in WORDS and ("did", kc.spell.idx) not in out):
            put("did", kind, [kc.spell.idx], WORDS.get(kc.kind, ""))
    for tick, k, key, _ in m.ledger:
        if key == "dispossessed":                            # in the ledger at the winner's touch: the loser had it before
            win = next((s for s in m.sp if s.t0 == tick and not s.defl and s.team != m.team[k]), None)
            s = m.prev_control(win) if win is not None else None
            if s is not None and s.k == k:
                put("did", "lost", [s.idx])
    got = {"recovery": 0, "intercept": 1, "block": 2, "save": 3}     # a stop that is also a ball won: the stop
    for e in sorted(m.events, key=lambda e: got.get(e["kind"], 0)):
        kind, k, t = e["kind"], e["k"], e["tick"]
        if kind in got:
            if (t, k) in at:
                put("got", kind, [at[t, k].idx])
        elif kind in ("take_on", "take_on_fail"):
            spells = [s.idx for s in m.sp if s.k == k and t <= s.t0 <= e["end"]]
            if spells:
                put("past", kind, spells)
        elif kind == "goal":
            assists[m.goal_ticks.index(t)] = e["assist"]
    return list(out.values()), assists


def compare(m, record, defs_items=None):
    """One match. rows: [{"key", "slot", "you", "metric" (kinds, "" for none), "word" (the metrics' own word), "scramble"}] for the
    touches checked so far; a touch marked unsure is left out. A touch inside a scramble without a tag of the user is a row with
    scramble True: it counts neither for nor against an event. goals: [{"goal", "you", "metric"}] (assists, -1 none)."""
    items, assists = defs_items or metric_items(m)
    tags, seen = record.get("tags") or {}, int(record.get("seen", 0))
    scr = [sorted(x) for x in record.get("scrambles") or []]
    spells = [s for s in m.sp if s.t0 <= seen]
    ok = {s.idx for s in spells if not (tags.get(key_of(s)) or {}).get("unsure")}
    said = {(it["slot"], i): it for it in items for i in it["spells"]}
    rows, done = [], set()
    for s in spells:
        if s.idx not in ok:
            continue
        tag = tags.get(key_of(s)) or {}
        for slot in SLOTS:
            it = said.get((slot, s.idx))
            you = kind_of(tag, slot)
            if it is not None and len(it["spells"]) > 1:     # a take-on over several spells: one event, matched by a tag on any of them
                if id(it) in done:
                    if not you:
                        continue
                    it = None
                else:
                    mine = [x for x in it["spells"] if kind_of(tags.get(key_of(m.sp[x])) or {}, slot)]
                    if mine and mine[0] != s.idx:
                        continue                             # it is compared at the touch the user tagged
                    done.add(id(it))
            metric = it["kind"] if it else ""
            if you == "lost" and tag.get("did") != "lost" and metric != "lost":
                you = ""                                     # only implied by a failed take-on: not a claim of its own
            if you or metric:
                rows.append({"key": key_of(s), "slot": slot, "you": you, "metric": metric, "word": it["word"] if it else "",
                             "scramble": not any(kind_of(tag, x) for x in SLOTS) and any(a <= s.t0 <= b for a, b in scr)})
    goals = []
    for gi, g in enumerate(m.goals):
        mine = (record.get("goals") or {}).get(str(gi)) or {}
        if gi in assists and g["tick"] <= seen + 2 and mine.get("assist") is not None:
            goals.append({"goal": gi, "you": int(mine["assist"]), "metric": assists[gi]})
    return {"rows": rows, "goals": goals}


def _counts(c):
    """{kind: [the metrics say it, right, you say it, found]} and the confusions of one comparison."""
    n, conf, scr = collections.defaultdict(lambda: np.zeros(4)), collections.Counter(), collections.Counter()
    for r in c["rows"]:
        if r["scramble"]:
            if r["metric"]:
                scr[r["metric"]] += 1
            continue
        same = r["you"] == r["metric"]
        if r["metric"]:
            n[r["metric"]] += (1, same, 0, 0)
        if r["you"]:
            n[r["you"]] += (0, 0, 1, same)
        if not same:
            conf[(r["you"], r["metric"] or r["word"])] += 1
    for g in c["goals"]:
        same = g["you"] == g["metric"]
        n["assist"] += (g["metric"] >= 0, same and g["metric"] >= 0, g["you"] >= 0, same and g["you"] >= 0)
    return n, conf, scr


def score(comparisons, draws=500):
    """{kind: {"says", "right", "yours", "found", "right_pct", "found_pct", "right_ci", "found_ci", "scramble", "instead", "really"}}.
    right: of the metrics' events, the share the user agrees with; found: of the user's, the share the metrics have. instead: what
    the metrics say where the user has this event; really: what the user says where the metrics have it. Intervals (95%) resample
    whole matches, from 5 matches on (the touches of one match are alike)."""
    parts = [_counts(c) for c in comparisons]
    rng = np.random.default_rng(0)
    pick = rng.integers(0, len(parts), (draws, len(parts))) if draws and len(parts) >= 5 else None
    out = {}
    for kind in KINDS:
        a = np.array([p[0][kind] if kind in p[0] else np.zeros(4) for p in parts]).reshape(-1, 4)
        says, right, yours, found = (int(x) for x in a.sum(0))
        row = {"says": says, "right": right, "yours": yours, "found": found, "scramble": sum(p[2][kind] for p in parts),
               "right_pct": round(100.0 * right / says, 1) if says else None,
               "found_pct": round(100.0 * found / yours, 1) if yours else None, "right_ci": None, "found_ci": None}
        for name, i, j in (("right_ci", 1, 0), ("found_ci", 3, 2)):
            if pick is not None and a[:, j].sum():
                s = a[pick].sum(1)
                s = s[s[:, j] > 0]
                row[name] = [round(float(x), 1) for x in np.percentile(100.0 * s[:, i] / s[:, j], [2.5, 97.5])]
        ins, rea = collections.Counter(), collections.Counter()
        for p in parts:
            for (you, metric), k in p[1].items():
                if you == kind:
                    ins[metric] += k
                if metric == kind:
                    rea[you] += k
        row["instead"], row["really"] = ins.most_common(3), rea.most_common(3)
        out[kind] = row
    return out
