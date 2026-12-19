"""The user's answers on the Lab's Moments page (lab/moments.py) and the metrics' answer to the same question, so the two can be compared.
The page follows one player through a match and asks, after each thing he did, what he wanted to do. The rules of every answer are in
docs/match_metrics.md "Your labels"; nothing here changes a metric.

  actions(trace, k)      what player k did, one entry per question: his touches with less than GAP ticks between them, as one action
                         ([first tick, last tick, whether it ended with a kick]). Someone else's touch in between splits it unless he
                         has the ball back within BACK ticks (a bounce); a ball he keeps at his feet is one action however long. Only the
                         touches and positions are read, no metric threshold, so a tuned metric never moves a question
  WANTS                  the answers: pass, shot, past (get past someone), send (forward or away), keep, nothing, defend (save, block, win the
                         ball); or unsure. FIRST: those that come before something else (past, defend), with a second answer `then`
  KINDS                  what is compared: the same, with `send` told apart by where it was (clear: in his own third, else forward)
  metric_wants(m, k, actions)   what the metrics (analyze.detail) take each action for, [{"end": kind, "word": their own word}], and their
                         take-ons, each as the actions it spans [[index, ...], ...]
  counted(m, k, actions) every event the metrics count in each action, in words ("save", "pass cut out"): shown next to a difference
  compare(m, record)     one match: [{"key", "slot", "you", "metric", "word"}]; slot `end` = how the action ended, slot `past` = a take-on,
                         slot `defend` = a save, a block or a ball won from an opponent (a loose ball picked up only counts as found)
  mattered(m, k, actions)   the TOP actions that changed the danger of a goal most (danger.py), for the user to judge
  score(comparisons)     per kind how often the metrics are right when they say it, how often they find the user's, what they say
                         instead; pooled over matches, with intervals that resample whole matches
  held_back(file)        3 matches in 10, picked by their name: never used to tune a threshold (tools/metrics_tune.py)

A record (what the page stores, data.db match_labels):
  {"v": 2, "k": the player, "actions": [[t0, t1, kick], ...] (frozen at the first save), "answers": {key: {"want", "then"}},
   "notes": [{"tick", "text"}], "why": {key: {"reason"}}, "first": the answers as they were before the metrics' were shown,
   "defend": True (defend was among the answers; a match labelled before it was, 2026-12-19, is not judged on it),
   "judged": {key: {"say": "agree" | "high" | "low", "value"}} (the danger the page showed, and what the user thinks of it)}
`then`: after "past" or "defend", what he did next. Records without "v" (tags of every touch of a 5v5 match, 2026-12-19) are kept and not counted."""
import collections
import hashlib

import numpy as np

from . import danger

VERSION = 2
GAP, BACK = 60, 20              # ticks
HOLD_PX = 40.0                  # the ball at his feet: the discs touch at 25 px
WANTS = ("pass", "shot", "past", "send", "keep", "nothing", "defend", "unsure")
FIRST = ("past", "defend")
SAYS = ("agree", "high", "low")
KINDS = {"pass": "Pass", "shot": "Shot", "past": "Get past someone", "forward": "Send it forward", "clear": "Send it away (own third)",
         "keep": "Keep the ball", "nothing": "Nothing", "defend": "Defend"}
OWN_THIRD = -1.0 / 3.0
# the metrics' kinds of kick (analyze.py): what they take the player to have wanted, and their own word for it
KICKS = {"shot": ("shot", "shot"), "pass": ("pass", "pass"), "combo": ("keep", "short touch"), "knock": ("keep", "knock-on"),
         "clear": ("send", "clearance"), "loose": ("send", "loose kick")}
EVENTS = {"save": "save", "block": "block", "intercept": "ball won", "recovery": "loose ball picked up", "pass_ok": "pass arrived",
          "pass_fail": "pass cut out", "shot_on": "shot on target", "shot": "shot off target", "clear": "clearance", "goal": "goal",
          "own_goal": "own goal", "take_on": "got past someone", "take_on_fail": "take-on lost"}
WON = ("save", "block", "intercept")    # what the metrics call defending; a recovery is often just the ball coming to him
TOP, TOP_MIN = 5, 0.03          # actions shown as "what mattered most", and the least change of danger that is worth asking about
GOAL_OF = 30                    # answers of a kind that are enough to judge its definition
HOLD = 3                        # of 10 matches


def held_back(file):
    return int(hashlib.sha1(file.encode()).hexdigest()[:8], 16) % 10 < HOLD


def key_of(a):
    return str(int(a[0]))


def actions(tr, k):
    """[[t0, t1, kick], ...] of player k (above), t1 being when the ball left him."""
    T = sorted(tr.touches.tolist(), key=lambda r: (r[0], -r[2], r[1]))
    gap = np.hypot(*(tr.bodies[:, k, :2] - tr.bodies[:, -1, :2]).T)
    goals = sorted(int(g["tick"]) for g in tr.meta.get("goals", []))
    period = lambda t: sum(g < t for g in goals)

    def held_to(t, end):
        """The last tick up to `end` he has had the ball at his feet since t."""
        i, e = tr.row_of(t), tr.row_of(end)
        far = np.nonzero(gap[i:e + 1] > HOLD_PX)[0]
        return int(tr.tick[e if not len(far) else max(i, i + int(far[0]) - 1)])

    out, other = [], False                             # other: someone else touched it since his last touch
    for j, (t, who, kicked) in enumerate(T):
        if who != k:
            other = True
            continue
        cur = out[-1] if out else None
        same = cur is not None and period(cur[1]) == period(t) and t - cur[1] < (BACK if other else GAP)
        if same:
            cur[1], cur[2] = max(cur[1], t), bool(kicked) or (cur[2] and t - cur[3] <= 2)     # his own contact as the ball leaves his foot
        else:
            cur = [t, t, bool(kicked), t]
            out.append(cur)
        if kicked:
            cur[3] = t
        else:                                          # a body contact: it lasts while the ball stays with him
            nxt = next((x[0] for x in T[j + 1:] if x[1] != k or x[2]), int(tr.tick[-1]))
            if not cur[2]:
                cur[1] = max(cur[1], held_to(t, min(nxt, int(tr.tick[-1]))))
        other = False
    return [[int(a), int(b), bool(c)] for a, b, c, _ in out]


def _place(m, k, t):
    """`send` by where the ball was: clear in his own third, else forward."""
    return "clear" if m.ball_at(t)[0] * m.ax(m.team[k]) / m.hw < OWN_THIRD else "forward"


def metric_wants(m, k, acts):
    out = []
    for t0, t1, _ in acts:
        kicks = [c for c in m.kk if c.k == k and t0 <= c.tick <= t1]
        if kicks:
            end, word = KICKS[kicks[-1].kind]
        elif any(s.k == k and not s.defl and s.t0 <= t1 and s.t1 >= t0 for s in m.sp):
            end, word = "keep", "kept it"
        else:
            end, word = "nothing", "a bounce"
        out.append({"end": _place(m, k, kicks[-1].tick) if end == "send" else end, "word": word})
    runs = [[i for i, a in enumerate(acts) if a[0] <= e["end"] and a[1] >= e["tick"]]
            for e in m.events if e["kind"] in ("take_on", "take_on_fail") and e["k"] == k]
    return out, [h for h in runs if h]


def _events(m, k, acts):
    """The metrics' events of player k by action: [[event, ...], ...]. A goal belongs to his last action before it."""
    out = [[] for _ in acts]
    for e in m.events:
        if e["k"] != k or e["kind"] not in EVENTS:
            continue
        if e["kind"] in ("goal", "own_goal"):
            hit = [i for i, a in enumerate(acts) if a[0] <= e["tick"]]
        else:
            hit = [i for i, a in enumerate(acts) if a[0] <= e["tick"] <= a[1] + 1]
        if hit:
            out[hit[-1]].append(e)
    return out


def counted(m, k, acts):
    out = []
    for es in _events(m, k, acts):
        kinds = list(dict.fromkeys(e["kind"] for e in es))
        out.append([EVENTS[x] for x in kinds if x != "recovery" or not set(kinds) & set(WON)])
    return out


def mattered(m, k, acts):
    if m.n // 2 not in danger.sizes():
        return []
    rows = [{"key": key_of(a), **danger.value(m, k, a[0], a[1])} for a in acts]
    return sorted((r for r in rows if abs(r["value"]) >= TOP_MIN), key=lambda r: -abs(r["value"]))[:TOP]


def compare(m, record):
    """One match, its answered actions only. An unsure action is left out; after "past" or "defend" without a `then` only that is judged."""
    k, acts, ans = int(record["k"]), record["actions"], record.get("answers") or {}
    ends, runs = metric_wants(m, k, acts)
    want = [(ans.get(key_of(a)) or {}).get("want") for a in acts]
    past = {([i for i in h if want[i] == "past"] or h)[-1] for h in runs}       # a take-on over several actions: where the user has it
    rows, events = [], _events(m, k, acts)
    for i, a in enumerate(acts):
        if not want[i] or want[i] == "unsure":
            continue
        mine, stops = want[i] == "past", want[i] == "defend"
        won = [e["kind"] for e in events[i] if e["kind"] in WON or stops and e["kind"] == "recovery"]
        if stops or won and record.get("defend"):
            rows.append({"key": key_of(a), "slot": "defend", "you": "defend" if stops else "", "metric": "defend" if won else "",
                         "word": EVENTS[won[0]] if won else ""})
        if mine or i in past:
            rows.append({"key": key_of(a), "slot": "past", "you": "past" if mine else "", "metric": "past" if i in past else "", "word": ""})
        end = ans[key_of(a)].get("then") if want[i] in FIRST else want[i]
        if end and end != "unsure":
            rows.append({"key": key_of(a), "slot": "end", "you": _place(m, k, a[1]) if end == "send" else end, "metric": ends[i]["end"],
                         "word": ends[i]["word"]})
    return {"rows": rows}


def _counts(c):
    """{kind: [the metrics say it, right, you say it, found]} and the confusions of one comparison."""
    n, conf = collections.defaultdict(lambda: np.zeros(4)), collections.Counter()
    for r in c["rows"]:
        same = r["you"] == r["metric"]
        if r["metric"]:
            n[r["metric"]] += (1, same, 0, 0)
        if r["you"]:
            n[r["you"]] += (0, 0, 1, same)
        if not same:
            conf[(r["you"], r["metric"])] += 1
    return n, conf


def score(comparisons, draws=500):
    """{kind: {"says", "right", "yours", "found", "right_pct", "found_pct", "right_ci", "found_ci", "instead", "really"}}.
    right: of the metrics' events, the share the user agrees with; found: of the user's, the share the metrics have. instead: what
    the metrics say where the user has this kind; really: what the user says where the metrics have it. Intervals (95%) resample
    whole matches, from 5 matches on (the actions of one match are alike)."""
    parts = [_counts(c) for c in comparisons]
    rng = np.random.default_rng(0)
    pick = rng.integers(0, len(parts), (draws, len(parts))) if draws and len(parts) >= 5 else None
    out = {}
    for kind in KINDS:
        a = np.array([p[0][kind] if kind in p[0] else np.zeros(4) for p in parts]).reshape(-1, 4)
        says, right, yours, found = (int(x) for x in a.sum(0))
        row = {"says": says, "right": right, "yours": yours, "found": found,
               "right_pct": round(100.0 * right / says, 1) if says else None,
               "found_pct": round(100.0 * found / yours, 1) if yours else None, "right_ci": None, "found_ci": None}
        for name, i, j in (("right_ci", 1, 0), ("found_ci", 3, 2)):
            if pick is not None and a[:, j].sum():
                s = a[pick].sum(1)
                s = s[s[:, j] > 0]
                row[name] = [round(float(x), 1) for x in np.percentile(100.0 * s[:, i] / s[:, j], [2.5, 97.5])]
        ins, rea = collections.Counter(), collections.Counter()
        for p in parts:
            for (you, metric), n in p[1].items():
                if you == kind:
                    ins[metric] += n
                if metric == kind:
                    rea[you] += n
        row["instead"], row["really"] = ins.most_common(3), rea.most_common(3)
        out[kind] = row
    return out
