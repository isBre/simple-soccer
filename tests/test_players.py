"""The rule-based archetypes (soccer/ai/rules/) play as they say: 10 short 5v5 matches between the Rule Based League teams
(fixed seeds), then one check per archetype on what defines it, and a sanity check of the matches themselves.

  matches      every match ends, goals per match in a football range, every archetype took part
  sweeper      the deepest player of its team most of the time, calling cover
  shadow       stays in our half
  winger       the widest player on average
  poacher      high up the pitch: higher than the box-to-box players
  target man   the highest on average
  playmaker    passes and hardly shoots
  dribbler     hardly passes: fewer passes than the playmakers
  ball winner  wins the ball more often than the shadows and calls "ball" a lot
  presser      near the ball more often than the box-to-box players
  box-to-box   calls both "open" and "run"

and the style tags (soccer/metrics/style.py) on the real metrics of the same matches (each player's match a profile, traced and
analyzed like a rated pickup; the tags never read the algorithm): poachers are Finishers more often than sweepers, sweepers Deep
more often than poachers, wingers Wide more often than anyone, pressers Pressers more often than shadows and sweepers, dribblers
Dribblers more often than sweepers and shadows; a sentence and three look-alikes for everyone.

and the position (style.position): each limit from both sides on made-up profiles, none at 1v1, without touches or with too few
matches; over the same matches the sweepers come out Keeper, poachers and target men Forward, wingers Midfielder.

and the four roles (keeper, defender, midfielder, forward): two sides of them play 8 short matches against the rule teams; every
role comes out at its own position, the keeper calls cover at the back, the midfielder is the nearest to the ball, the forward
stands highest, and two forwards of a side keep apart.

  python3 tests/test_players.py"""
import collections
import random
import sys

from soccer.game.data import database
from soccer.core.public import ENDED, PLAYING
from soccer.game import make_config, new_match
from soccer.game.teams import Team
from soccer.metrics import style
from soccer.metrics.analyze import analyze
from soccer.metrics.trace import Tracer

N, SECONDS = 10, 60.0


def measure():
    db = database()
    teams = sorted(t.id for t in db.teams.values() if t.league == "rules")
    rng = random.Random(12)
    acc = collections.defaultdict(collections.Counter)
    goals, ended = [], 0
    profiles, rows = {}, collections.defaultdict(list)
    for i in range(N):
        a, b = rng.sample(teams, 2)
        m = new_match(make_config(a, b, "arena", 5, SECONDS, rng.randrange(1, 1 << 30)))
        tr = Tracer(m)                                          # only reads the match: the same play with or without it
        hw, hh = m.pitch.half_w, m.pitch.half_h
        while m.state != ENDED and m.tick < SECONDS * 60 * 4:
            tr.step()
            if m.tick % 10 or m.state != PLAYING or m.kickoff_active:
                continue
            for t in (0, 1):
                ax = 1.0 if t == 0 else -1.0
                deep = min(m.team_lists[t], key=lambda p: p.pos.real * ax)
                for p in m.team_lists[t]:
                    c = acc[p.label.algorithm]
                    c["n"] += 1
                    c["x"] += p.pos.real * ax / hw
                    c["y"] += abs(p.pos.imag) / hh
                    c["deep"] += p is deep
                    c["near"] += abs(p.pos - m.ball.pos) < 60.0
                    c["i_" + p.intent] += 1
        ended += m.state == ENDED
        met = analyze(tr.finish())
        for row in met["players"]:
            rows[db.players[row["id"]].algorithm].append({**row, "play_ticks": met["play_ticks"]})
            profiles["%s#%d" % (row["id"], i)] = {"name": row["name"], "matches": 1,
                                                 "m": style.profile([{**row, "play_ticks": met["play_ticks"]}])}
        r = m.make_result()
        goals.append(sum(r["scores"]))
        for pl in r["players"]:
            c = acc[db.players[pl["id"]].algorithm]
            c["games"] += 1
            for k in ("shots", "passes_ok", "tackles", "interceptions", "goals"):
                c[k] += pl[k]
    out = {}
    for k, c in acc.items():
        n, g = max(c["n"], 1), max(c["games"], 1)
        out[k] = {"x": c["x"] / n, "y": c["y"] / n, "deep": c["deep"] / n, "near": c["near"] / n,
                  **{i: c["i_" + i] / n for i in ("ball", "open", "run", "cover", "none")},
                  "shots": c["shots"] / g, "passes": c["passes_ok"] / g, "wins": (c["tackles"] + c["interceptions"]) / g}
    tags = collections.defaultdict(collections.Counter)
    styles = style.annotate(profiles, 1)
    for key, st in styles.items():
        alg = db.players[key.split("#")[0]].algorithm
        tags[alg]["n"] += 1
        for t in st["tags"]:
            tags[alg][t["id"]] += 1
    share = {alg: {t[0]: c[t[0]] / c["n"] for t in style.TAGS} for alg, c in tags.items()}
    told = all(st["text"] and len(st["like"]) == style.LIKE for st in styles.values())
    pos = {alg: (style.position(style.profile(rs)) or {}).get("id") for alg, rs in rows.items()}
    return out, goals, ended, share, told, pos


ROLE_SIDES = (("tadeo_salinas", "benoit_garnier", "fabian_corsi", "renzo_barbieri", "ruairi_nolan"),
              ("walter_lindholm", "olaf_steiner", "gustav_hallberg", "leandro_pinto", "dominik_farkas"))


def roles():
    """({role: {position, depth, ball, cover}}, mean px between the two forwards of the first side) over 8 matches of ROLE_SIDES."""
    db = database()
    teams = sorted(t.id for t in db.teams.values() if t.league == "rules")
    rows, acc, gap = collections.defaultdict(list), collections.defaultdict(collections.Counter), []
    for i in range(8):
        cfg = make_config(teams[0], teams[(3 * i + 1) % len(teams)], "arena", 5, SECONDS, 500 + i)
        side = ROLE_SIDES[i % 2]
        cfg.teams[0] = Team({"id": "roles", "name": "Roles", "lineup": list(side)})
        cfg.teams[0].players = [db.players[k] for k in side]
        m = new_match(cfg)
        tr = Tracer(m)
        while m.state != ENDED and m.tick < SECONDS * 60 * 4:
            tr.step()
            if m.tick % 10 or m.state != PLAYING or m.kickoff_active:
                continue
            for p in m.team_lists[0]:
                c = acc[p.label.algorithm]
                c["n"] += 1
                c["ball"] += abs(p.pos - m.ball.pos)
                c["cover"] += p.intent == "cover"
            fw = [p for p in m.team_lists[0] if p.label.algorithm == "forward"]
            if len(fw) == 2:
                gap.append(abs(fw[0].pos - fw[1].pos))
        met = analyze(tr.finish())
        for row in met["players"]:
            if row["id"] in side:
                rows[db.players[row["id"]].algorithm].append({**row, "play_ticks": met["play_ticks"]})
    out = {}
    for k, rs in rows.items():
        prof = style.profile(rs)
        out[k] = {"position": (style.position(prof) or {}).get("id"), "depth": prof["depth"]["v"],
                  "ball": acc[k]["ball"] / acc[k]["n"], "cover": acc[k]["cover"] / acc[k]["n"]}
    return out, sum(gap) / max(len(gap), 1)


def made_up():
    """[what went wrong] of the position rule on made-up profiles."""
    base = {"depth": 0.0, "deepest_pct": 20.0, "highest_pct": 20.0, "ball_dist_in": 300.0, "ball_dist_out": 300.0, "touches": 10.0, "shots": 0.5,
            "key_passes": 0.0, "interceptions": 0.5, "saves": 0.0, "clearances": 0.0, "blocks": 0.0}          # line 0: a midfielder
    of = lambda **kw: (style.position({k: {"v": v} for k, v in {**base, **kw}.items()}) or {}).get("id")      # noqa: E731
    want = [("plain", "midfielder", {}), ("near the ball", "chaser", {"ball_dist_in": 120.0, "ball_dist_out": 139.0}),
            ("a little further", "midfielder", {"ball_dist_in": 121.0, "ball_dist_out": 140.0}), ("no touches", None, {"touches": 0.9}),
            ("1v1", None, {"deepest_pct": None, "highest_pct": None}), ("a chaser at the back", "chaser", {"depth": -0.9, "ball_dist_in": 90.0, "ball_dist_out": 90.0})]
    for d, lo, hi in ((-1.3, "keeper", "defender"), (-0.35, "defender", "midfielder"), (0.45, "midfielder", "forward")):
        want += [("below %.2f" % d, lo, {"depth": d - 0.01}), ("above %.2f" % d, hi, {"depth": d + 0.01})]
    want += [("a close case that defends", "defender", {"depth": -0.2, "shots": 0.0, "interceptions": 2.0}),
             ("a close case that attacks", "midfielder", {"depth": -0.45, "shots": 2.0, "interceptions": 0.0})]
    bad = ["%s: %s, not %s" % (n, of(**kw), w) for n, w, kw in want if of(**kw) != w]
    few = style.annotate({"a": {"name": "a", "matches": 29, "m": {k: {"v": v} for k, v in base.items()}}}, 30)["a"]
    return bad + (["a position from too few matches"] if few["position"] or few["enough"] else [])


def main():
    a, goals, ended, tg, told, pos = measure()
    wrong = made_up()
    ro, gap = roles()
    tag = lambda alg, t: tg[alg][t]                                           # noqa: E731
    others = lambda key, me: [v[key] for k, v in a.items() if k != me]      # noqa: E731
    checks = [
        ("matches", ended == N and 0.4 <= sum(goals) / N * 90.0 / SECONDS <= 6.0 and len(a) == 10,
         "%d of %d ended, %.1f goals per 90 s, %d archetypes" % (ended, N, sum(goals) / N * 90.0 / SECONDS, len(a))),
        ("sweeper", a["sweeper"]["deep"] > 0.6 and a["sweeper"]["cover"] > 0.6, "deepest %.0f%%, calls cover %.0f%%" % (100 * a["sweeper"]["deep"], 100 * a["sweeper"]["cover"])),
        ("shadow", a["shadow"]["x"] < -0.2, "average depth %.2f" % a["shadow"]["x"]),
        ("winger", a["winger"]["y"] > max(others("y", "winger")), "width %.2f (next %.2f)" % (a["winger"]["y"], max(others("y", "winger")))),
        ("poacher", a["poacher"]["x"] > a["box_to_box"]["x"] + 0.2, "depth %.2f vs box-to-box %.2f" % (a["poacher"]["x"], a["box_to_box"]["x"])),
        ("target man", a["target_man"]["x"] >= max(others("x", "target_man")) - 0.05, "depth %.2f (next %.2f)" % (a["target_man"]["x"], max(others("x", "target_man")))),
        ("playmaker", a["playmaker"]["passes"] > 0.5 and a["playmaker"]["shots"] < 0.5, "%.1f passes, %.1f shots per match" % (a["playmaker"]["passes"], a["playmaker"]["shots"])),
        ("dribbler", a["dribbler"]["passes"] < a["playmaker"]["passes"], "%.1f passes vs playmaker %.1f" % (a["dribbler"]["passes"], a["playmaker"]["passes"])),
        ("ball winner", a["ball_winner"]["wins"] > a["shadow"]["wins"] and a["ball_winner"]["ball"] > 0.15,
         "%.1f balls won vs shadow %.1f, calls ball %.0f%%" % (a["ball_winner"]["wins"], a["shadow"]["wins"], 100 * a["ball_winner"]["ball"])),
        ("presser", a["presser"]["near"] > a["box_to_box"]["near"], "near the ball %.0f%% vs box-to-box %.0f%%" % (100 * a["presser"]["near"], 100 * a["box_to_box"]["near"])),
        ("box-to-box", a["box_to_box"]["open"] > 0.05 and a["box_to_box"]["run"] > 0.03, "calls open %.0f%%, run %.0f%%" % (100 * a["box_to_box"]["open"], 100 * a["box_to_box"]["run"])),
        ("tag finisher", tag("poacher", "finisher") > tag("sweeper", "finisher"),
         "poachers %.0f%%, sweepers %.0f%%" % (100 * tag("poacher", "finisher"), 100 * tag("sweeper", "finisher"))),
        ("tag deep", tag("sweeper", "deep") > 0.6 and tag("sweeper", "deep") > tag("poacher", "deep"),
         "sweepers %.0f%%, poachers %.0f%%" % (100 * tag("sweeper", "deep"), 100 * tag("poacher", "deep"))),
        ("tag wide", tag("winger", "wide") > max(tg[k]["wide"] for k in tg if k != "winger"),
         "wingers %.0f%% (next %.0f%%)" % (100 * tag("winger", "wide"), 100 * max(tg[k]["wide"] for k in tg if k != "winger"))),
        ("tag presser", tag("presser", "presser") > max(tag("shadow", "presser"), tag("sweeper", "presser")),
         "pressers %.0f%%, shadows %.0f%%, sweepers %.0f%%" % (100 * tag("presser", "presser"), 100 * tag("shadow", "presser"), 100 * tag("sweeper", "presser"))),
        ("tag dribbler", tag("dribbler", "dribbler") > max(tag("sweeper", "dribbler"), tag("shadow", "dribbler")),
         "dribblers %.0f%%, sweepers %.0f%%, shadows %.0f%%" % (100 * tag("dribbler", "dribbler"), 100 * tag("sweeper", "dribbler"), 100 * tag("shadow", "dribbler"))),
        ("position", (pos["sweeper"], pos["poacher"], pos["target_man"], pos["winger"]) == ("keeper", "forward", "forward", "midfielder"),
         ", ".join("%s %s" % x for x in sorted(pos.items()))),
        ("position rule", not wrong, "; ".join(wrong) or "every limit from both sides"),
        ("role position", all(v["position"] == k for k, v in ro.items()) and len(ro) == 4, ", ".join("%s %s" % (k, v["position"]) for k, v in sorted(ro.items()))),
        ("role keeper", ro["keeper"]["cover"] > 0.5, "calls cover %.0f%%" % (100 * ro["keeper"]["cover"])),
        ("role midfielder", min(ro, key=lambda k: ro[k]["ball"]) == "midfielder", ", ".join("%s %.0f px" % (k, v["ball"]) for k, v in sorted(ro.items()))),
        ("role forward", max(ro, key=lambda k: ro[k]["depth"]) == "forward" and gap > 150.0,
         "depth %.2f (midfielder %.2f), the two %.0f px apart" % (ro["forward"]["depth"], ro["midfielder"]["depth"], gap)),
        ("style text", told, "every player has a sentence and %d look-alikes" % style.LIKE),
    ]
    ok = True
    for name, good, detail in checks:
        print("%-12s %s    %s" % (name, "OK" if good else "FAIL", detail))
        ok &= bool(good)
    print("TOTAL -> %s" % ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
