"""A live match in the browser: the match core plays it in real time (60 ticks/s) and every tick is sent to the page; the page
sends the keyboard back. One WebSocket per match (web/ws.py).

Page -> server (JSON):
  {"setup": {...}, "puzzle": seed?}        first message: the match (web/backend/api.py setup; "record": true saves the human's play as a
                                           dataset file, soccer/game/recorder.py). With "puzzle": a random layout of every player and the
                                           ball (Match.puzzle_layout), a short "get ready" hold, and the round ends PUZZLE_GOAL_TICKS
                                           after the first goal (or at the final whistle); setup "player": "random" = the human
                                           controls a random player of their team (keeper included). The Puzzle page plays rounds of
                                           these back to back.
                                           With "showcase": true: the match behind the main menu (web/game/menu.js), which nobody plays:
                                           the server may restart on new code during it (web/app.py); ignored when a person plays
  {"in": [dx, dy, kick], "h": n?}         the keys of person n (default 0: local multiplayer has one per device, in the order of the
                                           setup's "humans"; direction normalised by the page), sent when they change
  {"call": "ball"|"open"|"run"|"cover", "h": n?}   person n picks a call for the teammates (the same one again takes it back;
                                           soccer/ai/person.py)
  {"switch": 1, "h": n?}                   TEAM control: the teammate nearest the ball; again within 1 s: the next nearest (soccer.game.humans People.switch_controlled)
  {"pause": true|false}  {"speed": 1|2|4|8}  {"quit": 1}
Server -> page:
  {"k": "m", ...}   once: teams (kits, logos), players, pitch, statics, "intents" (the calls, soccer.core.public.INTENTS)
  {"k": "f", ...}   every tick while playing (see frame(); "hu": [[controlled uid, next-Q uid, in the Q window], ...] per person;
                    "c": every player's call as an index of "intents", in the order of "p"; the game draws them on the pitch,
                    web/game/render.js drawCalls)
  {"k": "r", "result": {...}}   once, after the final whistle ("humans": [{team, mode, played: [uids]}, ...] per person; a ranked
                                match: "ranked": your Elo before / after, web/backend/ranked.py finish; the match is traced and what you did is
                                stored after it, ranked.store_trace)
  {"k": "e", "error": "..."}    the match could not start

Ranked: a setup with "ranked": <id> plays the stored setup of that pending ranked match (web/backend/ranked.py), only the page's
"record" flag is taken; the server stores the result at the final whistle, and a quit or a lost connection once the clock has run as
a quit (a loss); before that the draw stays pending (the same match comes back).

Kickoff intro: at every kickoff the match is held for INTRO_TICKS while the page zooms in.
The Lab's replays (lab/moments.py game_clip, lab/replays.py) use the same meta / frames, drawn by the same renderer."""
import math
import random
import time

from web.backend import api
from soccer.game import recorder
from soccer.core.public import ENDED, GOAL, INTENTS, PLAYING
from soccer.game import new_game
from soccer.game.humans import SINGLE

TICK = 1.0 / 60.0
INTRO_TICKS = 130
PUZZLE_READY = 75                 # ticks the puzzle's random layout is shown before play starts
PUZZLE_GOAL_TICKS = 100           # a puzzle round ends this long after the first goal (the banner is half shown)


def meta(g):
    """The match's description for the page (g: soccer.game.Game)."""
    m, cfg = g.match, g.cfg
    p = m.pitch
    raw = p.raw
    colors = raw.get("colors", {})
    kits = api.resolve_kits(*cfg.teams)
    teams = []
    for t in (0, 1):
        tm = cfg.teams[t]
        teams.append({"id": tm.id, "name": tm.name, "short": str(tm.raw.get("short", tm.name[:3].upper())), "kit": kits[t],
                      "pattern": str(tm.raw.get("kit", "solid")), "logo": tm.raw.get("logo", {}), "kinds": tm.kinds()})
    return {"k": "m", "teams": teams, "control": cfg.control, "human_team": cfg.human_team, "duration": cfg.duration,
            "humans": [{"team": h.team, "mode": h.mode} for h in g.people.humans],
            "ball_r": m.ball.radius, "intents": list(INTENTS),
            "players": [{"uid": q.uid, "team": q.team, "slot": q.slot, "number": q.slot + 1, "name": q.label.name, "player": q.label.id,
                         "kind": q.label.kind, "r": q.radius} for t in (0, 1) for q in m.team_lists[t]],
            "pitch": {**{k: getattr(p, k) for k in ("half_w", "half_h", "goal_half", "net_depth", "out_x", "out_y", "center_r",
                                                    "box_depth", "box_half", "post_r")},
                      "stripes": int(raw.get("stripes", 0)), "pitch": str(colors.get("pitch", "718c5a")).lstrip("#"),
                      "outer": str(colors.get("outer", "5b7347")).lstrip("#"), "line": str(colors.get("line", "c7e6bd")).lstrip("#"),
                      "statics": [[s.pos.real, s.pos.imag, s.radius] for s in m.statics]},
            "warnings": list(g.warnings)}


class KickoffIntro:
    """Holds the match at every kickoff for INTRO_TICKS (the page zooms in meanwhile); `left` = ticks of hold still to come."""

    def __init__(self, ticks=0):
        self.left, self._kickoff = ticks, -1

    def hold(self, m):
        """Call once per tick: True = do not step the match this tick."""
        if m.state == PLAYING and m.kickoff_active and m.kickoff_start != self._kickoff:
            self._kickoff, self.left = m.kickoff_start, INTRO_TICKS
        if self.left > 0:
            self.left -= 1
            return True
        return False


_CALL = {c: i for i, c in enumerate(INTENTS)}     # a call as its index in INTENTS (the frame's "c")


def _finite(v):
    """A key axis from the page as a finite float (anything else, NaN and infinities included, is 0: it would poison the physics)."""
    try:
        f = float(v)
    except (TypeError, ValueError):
        return 0.0
    return f if math.isfinite(f) else 0.0


def _uid(p):
    return p.uid if p is not None else -1


def frame(g, intro, events, clock=0):
    """One frame for the page (g: soccer.game.Game)."""
    m, ppl = g.match, g.people
    pos, flags, calls = [], [], []
    for t in (0, 1):
        for q in m.team_lists[t]:
            pos += [round(q.pos.real, 2), round(q.pos.imag, 2)]
            calls.append(_CALL.get(q.intent, 0))
            flags.append((1 if q.is_human else 0) | (2 if q.input_kick else 0) | (4 if q.kick_used else 0))
    return {"k": "f", "t": m.tick, "st": m.state, "sc": list(m.scores), "tl": m.time_left, "ot": bool(m.overtime), "ots": round(m.ot_time, 2),
            "ko": bool(m.kickoff_active), "kt": m.kickoff_team, "gt": m.goal_team, "gs": _uid(m.goal_scorer), "gp": m.goal_pause,
            "gtm": m.goal_timer, "w": m.winner, "cu": _uid(ppl.controlled),
            "nx": _uid(ppl.next_switch(clock)), "nw": ppl.in_switch_window(clock),
            "hu": [[_uid(h.controlled), _uid(ppl.next_switch(clock, h)), ppl.in_switch_window(clock, h)] for h in ppl.humans],
            "in": intro, "b": [round(m.ball.pos.real, 2), round(m.ball.pos.imag, 2)], "p": pos, "h": flags, "c": calls, "ev": events}


def keep_puzzle(setup, g, result):
    """Stores a finished puzzle round for the Puzzle page's history (soccer/game/datadb.py puzzles), also with Record off."""
    h = g.cfg.human_team
    if not setup.get("session") or h not in (0, 1):
        return
    try:
        from soccer.game import datadb
        total = setup.get("length")
        datadb.puzzle_import()                                    # first, or a round recorded now would be copied as an old one
        datadb.puzzle_add({"session": str(setup["session"])[:40], "round": int(setup.get("round") or 1), "t": time.strftime("%Y-%m-%dT%H:%M:%S"),
                           "me": result["teams"][h], "opp": result["teams"][1 - h], "control": setup.get("control"), "gf": int(result["scores"][h]),
                           "ga": int(result["scores"][1 - h]), "secs": result["puzzle"]["seconds"],
                           "total": total if total in datadb.PUZZLE_LENGTHS else None, "source": "live"})
    except Exception as e:                                        # noqa: BLE001  the round goes on without its history
        print("puzzle: could not store the round (%s: %s)" % (type(e).__name__, e), flush=True)


def run(ws, on_showcase=None):
    """Plays one match on an accepted WebSocket until it closes. A recorded match is saved when it ends, or when the page quits
    or disconnects (if long enough). on_showcase() is called once when it is the main menu's background match."""
    rec, ranked = [], {}
    try:
        _run(ws, rec, ranked, on_showcase)
    finally:
        if ranked.get("id") is not None and ranked["match"].elapsed() > 0:   # left a ranked match once the clock ran: a loss
            try:
                from web.backend import ranked as rk
                rk.finish(ranked["id"], list(ranked["match"].scores), quit=True)
                rk.store_trace(ranked["id"], ranked.get("trace"))
            except Exception as e:
                print("ranked: could not store the quit (%s: %s)" % (type(e).__name__, e), flush=True)
        if rec and not rec[0].saved:
            try:
                rec[0].save()
            except Exception as e:                          # never let a failed save break the game server
                print("recorder: could not save (%s: %s)" % (type(e).__name__, e), flush=True)


def _run(ws, rec, ranked, on_showcase=None):
    first = None
    while first is None:
        msgs = ws.poll(30.0)
        if not msgs:
            return
        first = next((x for x in msgs if isinstance(x, dict) and "setup" in x), None)
    try:
        if first["setup"].get("ranked") is not None:           # a ranked match: the stored setup, never the page's copy
            from web.backend import ranked as rk
            stored = rk.setup_of(first["setup"]["ranked"])
            if stored is None:
                raise ValueError("this ranked match was already played: find a new one")
            first["setup"] = {**stored, "record": bool(first["setup"].get("record"))}
        g = new_game(api.config(first["setup"]))
        m, ppl = g.match, g.people
        puzzle = first.get("puzzle") is not None
        if puzzle:
            m.puzzle_layout(int(first["puzzle"]))
            if first["setup"].get("player") == "random" and g.cfg.control == SINGLE:
                ppl.set_controlled(random.Random(int(first["puzzle"])).choice(m.team_lists[g.cfg.human_team]))
    except Exception as e:                                  # bad setup: tell the page
        ws.send({"k": "e", "error": "%s: %s" % (type(e).__name__, e)})
        ws.close()
        return
    if on_showcase and first.get("showcase") is True and not ppl.humans:
        on_showcase()
    if first["setup"].get("ranked") is not None:
        from web.backend import ranked as rk
        ranked.update(id=first["setup"]["ranked"], match=m, trace=rk.tracer(m))   # what you do in it (soccer/metrics)
    if recorder.wanted(first["setup"], g):
        rec.append(recorder.Recorder(g, {**first["setup"], "puzzle": first.get("puzzle")}, min_rows=30 if puzzle else recorder.MIN_ROWS))
    ws.send({**meta(g), "rec": bool(rec)})
    paused, speed, clock = False, 1, 0                      # clock: frames played (the Q window)
    keys = [(0j, False) for _ in ppl.humans]                # every person's keys (local multiplayer: one per device)
    switch = set()                                          # who pressed Q since the last frame
    intro, result_sent = KickoffIntro(PUZZLE_READY if puzzle else 0), False
    goal_end = None
    next_t = time.monotonic()
    ws.send(frame(g, intro.left, []))
    while True:
        msgs = ws.poll(next_t - time.monotonic())
        if msgs is None:
            return
        for x in msgs:
            if not isinstance(x, dict):
                continue
            who = x.get("h", 0)
            who = who if isinstance(who, int) and 0 <= who < len(keys) else None
            if isinstance(x.get("in"), list) and who is not None:
                dx, dy, k = (x["in"] + [0, 0, 0])[:3]
                d = complex(_finite(dx), _finite(dy))
                ln = abs(d)                                 # a stick pushed half way walks at half speed (user, 2026-12-05):
                keys[who] = (d / ln if ln > 1.0 else (d if ln > 1e-9 else 0j), bool(k))   # only longer than 1 is scaled down
            if isinstance(x.get("call"), str) and who is not None:
                ppl.call(x["call"], who)
            if x.get("switch") and who is not None:
                switch.add(who)
            if "pause" in x:
                paused = bool(x["pause"])
            if x.get("speed") in (1, 2, 4, 8):
                speed = int(x["speed"])
            if x.get("quit"):
                ws.close()
                return
        now = time.monotonic()
        if now < next_t:
            continue
        next_t += TICK
        if now - next_t > 0.25:                             # far behind (a busy machine): do not race to catch up
            next_t = now + TICK
        if paused or result_sent:
            continue
        events = []
        clock += 1
        held = intro.hold(m)
        for k in sorted(switch):                            # at once, also during the kickoff intro (picks the kickoff taker)
            ppl.press(*keys[k], k)
            ppl.switch_controlled(clock, k)
        switch.clear()
        if not held:
            for k, ks in enumerate(keys):
                ppl.press(*ks, k)
            n_ev = len(m.events)
            for _ in range(speed):
                if m.state == ENDED:
                    break
                if rec and rec[0].due():
                    rec[0].sample(*keys[0], speed)
                st = m.state
                m.step()
                if rec:
                    rec[0].after_step(st)
                if ranked.get("trace") is not None:
                    try:
                        ranked["trace"].after(st)
                    except Exception as e:                  # noqa: BLE001  the match goes on without its metrics
                        print("ranked: tracing stopped (%s: %s)" % (type(e).__name__, e), flush=True)
                        ranked["trace"] = None
                if puzzle and goal_end is None and m.state == GOAL:
                    goal_end = m.tick + PUZZLE_GOAL_TICKS
            events = m.events[n_ev:]
        ws.send(frame(g, intro.left, events, clock))
        if (m.state == ENDED or goal_end is not None and m.tick >= goal_end) and not result_sent:
            result = m.make_result()
            if ppl.humans:
                result["humans"] = [{"team": h.team, "mode": h.mode, "played": list(h.played)} for h in ppl.humans]
            if puzzle:
                result["puzzle"] = {"end": "goal" if goal_end is not None else "time", "seconds": round(m.elapsed(), 2)}
                keep_puzzle(first["setup"], g, result)
            if ranked.get("id") is not None:
                try:
                    from web.backend import ranked as rk
                    rid = ranked.pop("id")
                    result["ranked"] = rk.finish(rid, list(m.scores))
                    rk.store_trace(rid, ranked.pop("trace", None))
                except Exception as e:
                    print("ranked: could not store the result (%s: %s)" % (type(e).__name__, e), flush=True)
            if rec:
                try:
                    rec[0].save(result)
                except Exception as e:
                    print("recorder: could not save (%s: %s)" % (type(e).__name__, e), flush=True)
            ws.send({"k": "r", "result": result})
            result_sent = True
