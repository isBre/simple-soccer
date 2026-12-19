"""Smoke test of the web app (web/app.py): starts it on a free port and checks
  pages      the shell, styles and scripts are served; the Lab API answers (/api/v1/runs, /api/docs)
  docs       the Docs page (lab/dashboard.py DOC_FILES): every Markdown file of docs/ in git is listed, every listed one has a group, a
             name of its own and a description, and is served
  lab        a run's page says how it was trained (/api/run/<name> "setup": observation blocks, action heads, grouped rewards with their
             meaning, grouped training settings)
  catalog    leagues, players, teams (line-ups of known players), pitches, formations
  team select a mixed team fields the players who can play the size; a team of 5v5 nets is refused at 3v3
  ranked     /api/game/ranked: a 2v2 draw (you on one spot, two sides of made-up teams) is kept until played; a page's changed setup
             is ignored (the server plays the stored one); a quit before the clock runs leaves it pending; played to the end, the
             server stores the result and your Elo of that size, traces the match and stores what you did (/api/game/you: your
             card with 1 match and its heatmap); the next draw is a new one
  puzzle     a puzzle round played over the WebSocket with Record off is in /api/game/puzzle, once, seen from the person's side; a page's
             made-up session length is not stored
  live       a match played over the WebSocket (/ws/match, at 8x speed) ends with the same result as the same setup simulated
             in one go (web/backend/api.py play): the live path and the simulation are the same match
  showcase   the match behind the main menu does not hold back a restart on new code (web/app.py _sessions); a watched match, and a
             match a person plays that says it is a showcase, do until they close
  calls      every frame of it carries every player's call ("c", indexes of meta "intents", drawn at the sides by the game): the
             rule team calls (on the ball and something else), RL Team 4 (a net without calls) stays silent
  input      the human's keys move the controlled player
  multiplayer three people in one live match (two on one side, one player each; one alone on the other side, whole team):
             each person's keys move only their own player, a Q switches only the one who pressed it, the result says who played
             whom; a shared side with whole-team control, or two people on one player, is refused
  dataset    the Lab's Dataset page API analyses that file (/api/dataset) and serves it for the replay (/api/dataset/match/<id>)
  moments    the Moments page (/api/moments, lab/moments.py): the list answers; an unknown match is refused, and so are answers from another
             site and for a match that is not there
  record     a match with "record" saves the human's play (soccer/game/recorder.py): the picked slot is the one recorded, the keys become
             the right net moves, the observation can be rebuilt from the stored state (il/human_data.py), the calls and the kickoff
             team are stored (the slots observation), a match without it saves nothing
  ranking    after one round of 3v3 ratings (elo/, a temporary database): the Lab's ranking of a size (/api/ranking?size=3) and the
             game's Rankings page (/api/game/rankings) list players and teams, sorted, each rating inside its interval, and the
             teams and players in the catalog carry their Elo per size
  play metrics a pickup round is traced (pmetrics): goals add up to the scores, a pickup replays to the same numbers,
             /api/metrics, /api/v1/metrics, /api/game/player_metrics and the player page's /api/game/player_stats (rating, squad, spread
             values, the strongest players, Elo history); a run has at most one player and a player at most one run
  replays    the Replays page (/api/replays, lab/replays.py): a stored squad match and a stored pickup play again to the stored score in
             the Game's stream format, every player to its stored grade; a row with a wrong score or a changed player is refused, the changed one not listed
  tournament new -> simulate a round -> fixture -> record a result -> view, through /api/game/tournament; a random-teams
             tournament (draft, then two legs): its made-up teams play a match and come back in the view
  career     Become a Legend (/api/game/career): new -> your match (you are in it under your name) -> record -> the rest of the
             matchday -> view; a career of random teams: 32 made-up teams, your match is set up from their dicts
  coach      Become a Coach (/api/game/coach): new (every player in one squad only) -> your starting 5 -> the match you watch has
             them -> record -> the rest of the matchday by the match core -> every player who played has a rating and a new value;
             a bid outside the transfer window is refused
  climb      The Climb (/api/game/climb): three friends and their club -> an opponent -> a made-up win, recorded once only -> the head
             start -> the next match played live by three people: it starts 1-0, each has their own name and statistics; leaving it costs
             a life; the past run, the friends' totals; no rating is touched
  my team    a team built in the game (/api/game/team): saved in My Teams (a temporary folder here), plays 3v3 without its 5v5-only net
             and 5v5 with it, refused when a player is unknown, when it would edit a team of data/teams or from another origin; deleted

  python3 tests/test_web.py"""
import base64
import json
import os
import re
import socket
import struct
import subprocess
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.request

from web.backend import api, session
from soccer.game import make_config, new_game

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class WS:
    """A tiny WebSocket client (enough for the match protocol)."""

    def __init__(self, port):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(("GET /ws/match HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (port, key)).encode())
        head = b""
        while b"\r\n\r\n" not in head:
            head += self.s.recv(1)
        assert b" 101 " in head.split(b"\r\n")[0], head
        self.buf = b""

    def send(self, obj):
        d, m = json.dumps(obj).encode(), os.urandom(4)
        hdr = bytes([0x81, 0x80 | len(d)]) if len(d) < 126 else bytes([0x81, 0xFE]) + struct.pack(">H", len(d))
        self.s.sendall(hdr + m + bytes(c ^ m[i % 4] for i, c in enumerate(d)))

    def recv(self):
        while True:
            b = self.buf
            if len(b) >= 2:
                n, i = b[1] & 0x7F, 2
                if n == 126:
                    n, i = struct.unpack(">H", b[2:4])[0], 4
                elif n == 127:
                    n, i = struct.unpack(">Q", b[2:10])[0], 10
                if len(b) >= i + n:
                    self.buf = b[i + n:]
                    return {"k": "closed"} if b[0] & 15 == 8 else json.loads(b[i:i + n])
            chunk = self.s.recv(65536)
            if not chunk:
                return {"k": "closed"}
            self.buf += chunk


def get(port, path):
    with urllib.request.urlopen("http://127.0.0.1:%d%s" % (port, path), timeout=60) as r:
        return r.status, r.read()


def status(port, path):
    """The HTTP status of a GET, also of a refusal."""
    try:
        return get(port, path)[0]
    except urllib.error.HTTPError as e:
        return e.code


def post(port, path, body):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())


def post_status(port, path, body, headers=None):
    """(HTTP status, JSON answer) of a POST, errors included."""
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def _rated_first(rows):
    """The game's Rankings rows: rated entries first, sorted by Elo, then the unrated ones."""
    rated = [r for r in rows if r["games"]]
    return rows[:len(rated)] == rated and all(rated[i]["elo"] >= rated[i + 1]["elo"] for i in range(len(rated) - 1))


def ws_result(port, setup, **more):
    """The result of a whole match played over the WebSocket at 8x speed (more: other fields of the first message)."""
    ws = WS(port)
    ws.send({"setup": setup, **more})
    ws.recv()
    ws.send({"speed": 8})
    while True:
        m = ws.recv()
        if m["k"] != "f":
            return m.get("result")


def ranked_play(port, setup):
    """A match played to the end over the WebSocket at 8x speed by people who run at the ball and kick (Ranked: one, The Climb: several)."""
    ws = WS(port)
    ws.send({"setup": setup})
    meta = ws.recv()
    if meta.get("k") != "m":
        return None
    order = [p["uid"] for p in meta["players"]]
    ws.send({"speed": 8})
    while True:
        m = ws.recv()
        if m["k"] != "f":
            return m.get("result")
        for h, (uid, *_) in enumerate(m["hu"]):
            if uid in order:
                me = order.index(uid)
                dx, dy = m["b"][0] - m["p"][2 * me], m["b"][1] - m["p"][2 * me + 1]
                ws.send({"in": [dx, dy, 1], "h": h})


def restart_holds():
    """How many connections hold back a restart of the server (web/app.py _sessions) during the menu's match, a watched one and a
    played one that claims to be the menu's, and after each closed. The server runs in this process to read its count."""
    import threading
    from http.server import ThreadingHTTPServer
    from web import app

    class Quiet(app.Handler):
        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    out = []
    try:
        for more, control in (({"showcase": True}, "none"), ({}, "none"), ({"showcase": True}, "single")):
            ws = WS(srv.server_address[1])
            ws.send({"setup": {"home": "cobalt", "away": "dune", "pitch": "big", "size": 3, "duration": 60, "control": control}, **more})
            kinds = [ws.recv()["k"], ws.recv()["k"]]
            out.append((kinds, app._sessions[0]))
            ws.send({"quit": 1})
            while ws.recv()["k"] != "closed":
                pass
            ws.s.close()
            end = time.time() + 5
            while app._sessions[0] and time.time() < end:
                time.sleep(0.02)
            out.append(app._sessions[0])
    finally:
        srv.shutdown()
        srv.server_close()
    return out


def check(name, ok, detail=""):
    print("%-11s %s  %s" % (name, "OK  " if ok else "FAIL", detail))
    return ok


def main():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    rec_dir = tempfile.mkdtemp(prefix="soccer_human_")
    my_dir = tempfile.mkdtemp(prefix="soccer_my_teams_")
    os.environ["SOCCER_MY_TEAMS"] = my_dir                  # the teams built in the game: a temporary folder, here and in the server
    local_dir = tempfile.mkdtemp(prefix="soccer_local_")
    os.environ["SOCCER_LOCAL"] = local_dir                  # the ratings database and the Lab's experiments: temporary ones
    os.makedirs(os.path.join(local_dir, "exp", "runs", "fixture"))   # one finished run for the Lab pages (local/exp, soccer/paths.py)
    with open(os.path.join(local_dir, "exp", "runs", "fixture", "status.json"), "w") as f:
        json.dump({"name": "fixture", "state": "done", "tag": "x_fixture", "started": 1795467463, "update": 100, "size": 5,
                   "spec": {"name": "fixture", "start": "out_5v5/ckpt/t48_u100.pt", "updates": 100, "lr": 5e-5,
                            "rewards": {"w_wall": 0.02}, "args": {"seed": 7}, "notes": "test fixture"}}, f)
    os.environ["SOCCER_LAB_HERE"] = "1"                     # the server and `-m elo` of this checkout, even in a worktree (lab/home.py)
    srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "web", "app.py"), "--port", str(port), "--host", "127.0.0.1", "--no-helpers"],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, "SOCCER_HUMAN_DIR": rec_dir})
    results = []
    try:
        for _ in range(100):
            try:
                get(port, "/")
                break
            except OSError:
                time.sleep(0.1)
        pages = [get(port, p) for p in ("/", "/style.css", "/game.css", "/draw.js", "/nav.js", "/game.js", "/game/core.js", "/game/render.js", "/lab/core.js", "/lab/app.js", "/api/docs")]
        runs = json.loads(get(port, "/api/v1/runs")[1])
        results.append(check("pages", all(c == 200 and len(b) > 100 for c, b in pages) and "data" in runs, "%d files, %d runs" % (len(pages), len(runs["data"]))))

        # the way back (web/nav.js, docs/design.md "Back"): a page that touches the browser's history itself erases its place in the trail
        web, direct = os.path.join(ROOT, "web"), []
        for folder, _, names in os.walk(web):
            for n in names:
                path = os.path.relpath(os.path.join(folder, n), web)
                if n.endswith(".js") and path != "nav.js":
                    with open(os.path.join(folder, n), encoding="utf-8") as f:
                        direct += ["%s:%d" % (path, i) for i, line in enumerate(f, 1)
                                   if re.search(r"\bhistory\.(back|forward|go|pushState|replaceState)\(|\blocation\.replace\(", line)]
        results.append(check("way back", not direct, "use web/nav.js instead: " + ", ".join(direct) if direct else "only web/nav.js moves in the history"))

        listed = json.loads(get(port, "/api/docs")[1])["docs"]
        tracked = subprocess.run(["git", "ls-files", "docs/*.md"], cwd=ROOT, capture_output=True, text=True).stdout.split()
        missing = sorted(set(tracked) - {x["path"] for x in listed})
        unnamed = [x["path"] for x in listed if not (x["group"] and x["name"] and x["about"])]
        served = all(get(port, "/api/docs/" + x["id"])[0] == 200 for x in listed)
        results.append(check("docs", listed and not missing and not unnamed and served and len({x["name"] for x in listed}) == len(listed),
                             "%d documents in %d groups%s" % (len(listed), len({x["group"] for x in listed}),
                                                              "; add to lab/dashboard.py DOC_FILES: " + ", ".join(missing) if missing else "")))

        run = next((r["name"] for r in runs["data"] if r.get("net")), runs["data"][0]["name"])
        su = json.loads(get(port, "/api/run/" + run)[1]).get("setup") or {}
        rewards = {r["k"]: r for r in su.get("rewards", [])}
        results.append(check("lab", su.get("obs", {}).get("about") and su.get("actions", {}).get("moves") == 9 and "goals" in rewards
                             and su["obs"].get("blocks") and len(su["actions"].get("heads", [])) == 3 and su.get("reward_groups")
                             and all(t.get("group") for t in su.get("training", []))
                             and all(r.get("help") for k, r in rewards.items() if r.get("v")),
                             "%s: %s observation, %d outputs, %d reward terms on" % (
                                 run, su.get("obs", {}).get("name"), su.get("actions", {}).get("outputs", 0), sum(1 for r in rewards.values() if r.get("v")))))

        cat = json.loads(get(port, "/api/game/catalog")[1])
        players = {p["id"]: p for p in cat["players"]}
        results.append(check("catalog", len(cat["leagues"]) == 5 and len(cat["teams"]) >= 16 and cat["pitches"]
                             and len(players) >= 30 and all(i in players for t in cat["teams"] for i in t["lineup"]),
                             "%d teams, %d players, %d pitches" % (len(cat["teams"]), len(players), len(cat["pitches"]))))
        # teams are line-ups of players: a mixed team plays every size its players can, a team of 5v5 nets only 5v5
        rated = [t for t in cat["teams"] if t["elo"] is not None]
        described = [p for p in players.values() if p["brain"] and "tags" in p and "position" in p and "style" in p and "skill" not in p and "plays" not in p]
        mixed = api.play({"home": "all_stars", "away": "high_flyers", "pitch": "arena", "size": 3, "duration": 20.0, "seed": 5, "control": "none"})
        names = {p["name"] for p in mixed["players"] if p["team"] == 0}
        try:
            api.config({"home": "rl_team_5", "away": "cobalt", "size": 3})
            refused = False
        except ValueError:
            refused = True
        nets_only = [t for t in cat["teams"] if t["net"]]
        results.append(check("team select", refused and names == {"Lars Holm", "Viktor Lund", "Mateo Alonso"} and all(t["sizes"] == [5] for t in nets_only)
                             and len(described) == len(players) and all("plays" in t and "elo" in t for t in cat["teams"]),
                             "%d players with a brain and a style (no skill, no archetype label), %d teams rated, 3v3 all_stars fields %s" % (len(described), len(rated), ", ".join(sorted(names)))))

        empty = json.loads(get(port, "/api/game/puzzle")[1])
        pz = {"home": "cobalt", "away": "ember", "pitch": "arena", "size": 5, "duration": 6.0, "seed": 4, "control": "single", "human_team": 1, "record": False, "session": "test", "round": 1}
        r1 = ws_result(port, {**pz, "length": 600}, puzzle=11)
        ws_result(port, {**pz, "round": 2, "length": 7}, puzzle=12)
        ph = json.loads(get(port, "/api/game/puzzle")[1])
        rounds = ph["sessions"][0]["rounds"] if ph["sessions"] else []
        want = "W" if r1["scores"][1] > r1["scores"][0] else "L" if r1["scores"][1] < r1["scores"][0] else "D"
        results.append(check("puzzle", empty["sessions"] == [] and len(ph["sessions"]) == 1 and len(rounds) == 2 and rounds[0]["o"] == want and rounds[0]["me"] == r1["teams"][1]
                             and ph["sessions"][0]["total"] == 600 and not ph["sessions"][0]["finished"] and ph["totals"]["rounds"] == 2,
                             "2 rounds kept, %d points" % ph["totals"]["pts"]))

        # Ranked (web/backend/ranked.py): a draw near your Elo, kept until it is played; the server plays its own copy of the setup
        # and stores the result; a quit before the clock runs leaves the draw pending
        st0 = json.loads(get(port, "/api/game/ranked")[1])
        d1, d2 = post(port, "/api/game/ranked", {"size": 2}), post(port, "/api/game/ranked", {"size": 2})
        mine = d1["preview"][d1["side"]]["players"]
        ws = WS(port)
        ws.send({"setup": {**d1["setup"], "home": "cobalt", "away": "ember"}})
        meta = ws.recv()
        ws.send({"quit": 1})
        ws.recv()
        still = post(port, "/api/game/ranked", {"size": 2})
        ranked_res = ranked_play(port, still["setup"])
        st1 = json.loads(get(port, "/api/game/ranked")[1])
        you = None                                         # what you did: traced while played, analysed in the background
        for _ in range(60):
            you = json.loads(get(port, "/api/game/you?size=2")[1])
            if you.get("card"):
                break
            time.sleep(0.5)
        yc = you.get("card") or {}
        again = post(port, "/api/game/ranked", {"size": 2})
        results.append(check("ranked", all(st0["sizes"][str(n)]["games"] == 0 for n in range(1, 6)) and d1["id"] == d2["id"] == still["id"]
                             and len(mine) == 2 and sum(1 for p in mine if p.get("you")) == 1
                             and [t["name"] for t in meta["teams"]] == [x["info"]["name"] for x in d1["preview"]] and len(meta["humans"]) == 1
                             and ranked_res and ranked_res.get("ranked") and ranked_res["ranked"]["status"] == "played"
                             and st1["sizes"]["2"]["games"] == 1 and st1["last_size"] == 2 and again["id"] != d1["id"]
                             and yc.get("matches") == 1 and yc.get("id") == "you" and not yc.get("shown") and you["sizes"]["2"]["traced"] == 1
                             and len(yc.get("key_stats", ())) == 10 and (yc.get("heat") or {}).get("matches") == 1,
                             "draw %d kept until played; %s; your 2v2 Elo after it %s ± %s; your metrics: %s touches, %s min of play" % (
                                 d1["id"], ranked_res and "%d-%d" % (ranked_res["ranked"]["gf"], ranked_res["ranked"]["ga"]),
                                 st1["sizes"]["2"]["elo"], st1["sizes"]["2"]["pm"],
                                 next((m["v"] for m in yc.get("metrics", ()) if m["key"] == "touches"), None), yc.get("minutes"))))

        setup = {"home": "cobalt", "away": "rl_team_4", "pitch": "arena", "size": 5, "duration": 40.0, "seed": 21, "control": "none",
                 "allow_draw": False}
        ws = WS(port)
        ws.send({"setup": setup})
        meta = ws.recv()
        ws.send({"speed": 8})
        frames, t0 = 0, time.time()
        calls, call_ok = [set(), set()], True
        while True:
            m = ws.recv()
            if m["k"] == "f":
                frames += 1
                c = m.get("c", [])
                call_ok = call_ok and len(c) == len(m["p"]) // 2 and all(0 <= x < len(meta.get("intents", [])) for x in c)
                for pl, x in zip(meta["players"], c):
                    calls[pl["team"]].add(meta["intents"][x])
            else:
                break
        live = m.get("result")
        sim = api.play(setup)
        results.append(check("live", meta["k"] == "m" and live is not None and live == json.loads(json.dumps(sim)),
                             "%d frames in %.1f s, score %s (%s) = simulated %s" % (frames, time.time() - t0, live and live["scores"],
                                                                                   "golden goal" if live and live["overtime"] else "no overtime", sim["scores"])))
        results.append(check("calls", call_ok and "ball" in calls[0] and len(calls[0] - {"none", "ball"}) > 0 and calls[1] == {"none"},
                             "cobalt called %s, rl_team_4 %s" % (sorted(calls[0]), sorted(calls[1]))))

        holds = restart_holds()
        results.append(check("showcase", holds == [(["m", "f"], 0), 0, (["m", "f"], 1), 0, (["m", "f"], 1), 0],
                             "holding back a restart: the menu's match %d, a watched one %d, a played one %d; closed: 0" % (
                                 holds[0][1], holds[2][1], holds[4][1])))

        ws = WS(port)
        ws.send({"setup": {**setup, "control": "single", "human_team": 0, "duration": 30.0}})
        ws.recv()
        ws.send({"speed": 4})
        start = None
        moved = 0.0
        for _ in range(400):
            f = ws.recv()
            if f["k"] != "f":
                break
            if f["cu"] >= 0 and f["in"] == 0:
                i = next(k for k, h in enumerate(f["h"]) if h & 1)
                pos = (f["p"][2 * i], f["p"][2 * i + 1])
                if start is None:
                    start = pos
                    ws.send({"in": [0, 1, 0]})              # down
                moved = max(moved, pos[1] - start[1])
        ws.send({"quit": 1})
        results.append(check("input", moved > 40, "the controlled player moved %.0f px down" % moved))

        mp_setup = {"home": "cobalt", "away": "aurora", "pitch": "arena", "size": 3, "duration": 20.0, "seed": 31, "allow_draw": True,
                    "varied_kickoffs": False,               # a person takes the kickoff (with varied kickoffs, any player may)
                    "humans": [{"team": 0, "control": "single", "player": "0"}, {"team": 0, "control": "single", "player": "1"},
                               {"team": 1, "control": "team"}]}
        refusals = []
        for bad in ([{"team": 0, "control": "single"}, {"team": 0, "control": "team"}],
                    [{"team": 1, "control": "single", "player": "2"}, {"team": 1, "control": "single", "player": "2"}]):
            try:
                api.config({**mp_setup, "humans": bad})
                refusals.append(False)
            except ValueError:
                refusals.append(True)
        ws = WS(port)
        ws.send({"setup": {**mp_setup, "humans": [{"team": 0, "control": "team"}, {"team": 0, "control": "single"}]}})
        refused_live = ws.recv()
        ws = WS(port)
        ws.send({"setup": mp_setup})
        mp_meta = ws.recv()
        uid_slot = {q["uid"]: q["slot"] for q in mp_meta["players"]}
        start, moves, first_hu, switched, mp_res = None, [0.0, 0.0], None, None, None
        for _ in range(3000):
            f = ws.recv()
            if f["k"] == "r":
                mp_res = f["result"]
                break
            if f["k"] != "f":
                break
            if f["in"] != 0 or f["st"] != 0:
                continue
            first_hu = first_hu or f["hu"]
            idx = [next(k for k, q in enumerate(mp_meta["players"]) if q["uid"] == f["hu"][h][0]) for h in (0, 1)]
            pos = [(f["p"][2 * i], f["p"][2 * i + 1]) for i in idx]
            if start is None:
                start = pos
                ws.send({"in": [0, 1, 0], "h": 1})          # person 2 goes down, person 1 only kicks (a human takes the kickoff)
                ws.send({"in": [0, 0, 1], "h": 0})
                ws.send({"in": [0, 0, 1], "h": 2})
                ws.send({"switch": 1, "h": 2})              # person 3 switches
            else:
                moves = [max(moves[k], abs(pos[k][1] - start[k][1])) for k in (0, 1)]
                if switched is None and f["hu"][2][0] != first_hu[2][0]:
                    switched = (f["hu"][0][0], f["hu"][1][0])
                if moves[1] > 40 and switched:
                    ws.send({"speed": 8})
        ws.send({"quit": 1})
        ok = (all(refusals) and refused_live.get("k") == "e" and len(mp_meta.get("humans", [])) == 3
              and [uid_slot[first_hu[h][0]] for h in (0, 1)] == [0, 1] and uid_slot[first_hu[2][0]] >= 0 and first_hu[2][0] >= 16
              and moves[1] > 40 and moves[0] < 15 and switched == (first_hu[0][0], first_hu[1][0])
              and mp_res is not None and [h["played"] for h in mp_res["humans"][:2]] == [[first_hu[0][0]], [first_hu[1][0]]]
              and len(mp_res["humans"][2]["played"]) >= 2)
        results.append(check("multiplayer", ok, "P2 moved %.0f px, P1 %.0f px, P3 switched %s, played %s, refused %d + live" % (
            moves[1], moves[0], "yes" if switched else "no", mp_res and [h["played"] for h in mp_res["humans"]], sum(refusals))))

        from il import human_data
        unrecorded = len(human_data.files(rec_dir))          # the matches above did not ask for recording
        ws = WS(port)
        ws.send({"setup": {**setup, "home": "rl_team_4", "away": "cobalt", "control": "single", "human_team": 1, "player": "0",
                           "duration": 20.0, "record": True}})
        meta = ws.recv()
        ws.send({"speed": 8})
        ws.send({"in": [-1, 0, 0]})                          # team 1 attacks left: left is "forward" for the human
        while ws.recv()["k"] == "f":
            pass
        fs = human_data.files(rec_dir)
        ok = meta.get("rec") is True and unrecorded == 0 and len(fs) == 1
        detail = "%d files" % len(fs)
        if len(fs) == 1:
            d = human_data.load(fs[0])
            gk = next(p for p in d["meta"]["players"] if p["team"] == 1 and p["slot"] == 0)
            worst = max(float(abs(human_data.observation(d, i) - d["obs"][i]).max()) for i in range(0, len(d["tick"]), 7))
            fwd = float((d["move"] == 3).mean())
            ok = ok and d["meta"]["complete"] and set(d["ctrl"].tolist()) == {gk["uid"]} and d["obs"].shape[1] == 46 and fwd > 0.9 \
                and worst < 1e-5 and len(d["tick"]) > 400 and d["calls"].shape == (len(d["tick"]), 10) and len(d["kickoff_team"]) == len(d["tick"]) \
                and len(human_data.slots(d, 0)) == 76
            # version 3: every touch of every tick, the same the engine counted (soccer/metrics reads them)
            from soccer.metrics.analyze import analyze
            from soccer.metrics.trace import from_recording
            tr = from_recording(fs[0])
            got = sum(r["touches"] for r in analyze(tr)["players"])
            want = sum(t["touches"] for t in d["meta"]["result"]["team_stats"])
            ok = ok and d["meta"]["version"] == 3 and tr.meta["exact"] and len(d["touches"]) > 0 and got == want
            detail = "%d rows, slot-0 uid %d, forward moves %.0f%%, obs rebuilt within %.1g, calls and kickoff team stored, touches %d / %d" % (
                len(d["tick"]), gk["uid"], 100 * fwd, worst, got, want)
        results.append(check("record", ok, detail))

        ds = json.loads(get(port, "/api/dataset")[1])
        mid = ds["matches"][0]["id"] if ds.get("matches") else ""
        rp = json.loads(get(port, "/api/dataset/match/" + mid)[1]) if mid else {}
        ok = ds.get("files") == 1 and ds["matches"][0].get("outcome") in ("W", "D", "L") and abs(sum(ds["moves"]) - 100) < 1e-6 \
            and sum(r["rows"] for r in ds["ranks"]) == ds["rows"] and ds["heat"]["player"]["n"] == ds["rows"] \
            and len(rp.get("p", [])) == ds["rows"] and len(rp["p"][0]) == 20
        mo = json.loads(get(port, "/api/moments")[1])
        no = [status(port, "/api/moments/match?file=..%2Fdata.db"), post_status(port, "/api/moments/match", {"file": "x.npz"}, {"Origin": "http://evil.example"})[0],
              post_status(port, "/api/moments/match", {"file": "x.npz", "record": {}})[0]]
        results.append(check("moments", isinstance(mo["matches"], list) and len(mo["kinds"]) == 7 and mo["sizes"] == [2, 3] and no == [404, 403, 400], "%d matches, refused %s" % (len(mo["matches"]), no)))
        results.append(check("dataset", ok, "%d rows, forward moves %.0f%%, replay %d frames" % (
            ds.get("rows", 0), ds["moves"][3] if ds.get("moves") else 0, len(rp.get("p", [])))))

        subprocess.run([sys.executable, "-m", "elo", "round", "--size", "3", "--pairs", "6", "--workers", "2", "--kind", "team"], cwd=ROOT,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        rk = json.loads(get(port, "/api/ranking?size=3")[1])
        rows = rk.get("rows", [])
        kinds = {r["kind"] for r in rows}
        gr = json.loads(get(port, "/api/game/rankings?size=3")[1])
        cat3 = json.loads(get(port, "/api/game/catalog")[1])
        rated = [t for t in cat3["teams"] + cat3["players"] if t["ratings"].get("3", {}).get("games")]
        lists = [[r for r in rows if r["entry"] == k] for k in ("player", "team")]       # two separate scales, each ranked on its own
        ok = rk.get("size") == 3 and rk.get("matches") == 12 and len(rows) >= 21 and {"rules", "team"} <= kinds \
            and all(r["lo"] <= r["elo"] <= r["hi"] for r in rows) and all(lst for lst in lists) \
            and all(bool(r["algorithm"]) == (r["kind"] == "rules") for r in rows) \
            and all([r["rank"] for r in lst] == list(range(1, len(lst) + 1)) for lst in lists) \
            and all(lst[i]["elo"] >= lst[i + 1]["elo"] for lst in lists for i in range(len(lst) - 1)) \
            and len(gr["players"]) >= 20 and gr["teams"] and _rated_first(gr["players"]) and _rated_first(gr["teams"]) \
            and rated and os.path.exists(os.path.join(local_dir, "elo.db"))
        pg = json.loads(get(port, "/api/ranking/progress")[1])
        c3 = [c for c in pg.get("cells", []) if c["size"] == 3]
        roles = {r["id"]: r["position"] for r in lists[0] if "position" in r}             # the Lab's Role column: the Game's position
        ok = ok and len(roles) == len(lists[0]) and all(roles["player:" + p["player"]] == p["position"] for p in gr["players"])
        ok = ok and {c["kind"] for c in c3} >= {"pickup", "team"} and all(0 <= c["placed"] <= c["entries"] and c["seconds"] >= 0 for c in pg["cells"]) \
            and pg.get("last", {}).get("size") == 3
        results.append(check("ranking", ok, "3v3: %d entries (%s), %d matches, game page %d players / %d teams, %d teams / players rated in the catalog" % (
            len(rows), ", ".join(sorted(kinds)), rk.get("matches", 0), len(gr["players"]), len(gr["teams"]), len(rated))))

        # a pickup round traces every pickup (elo/metrics.py): one row per player, goals adding up to each side's score; a stored
        # pickup replays to the same score and the same numbers; the Lab, the API and the game serve the profiles
        import sqlite3
        from elo.play import replay_pickup
        subprocess.run([sys.executable, "-m", "elo", "round", "--size", "3", "--pairs", "3", "--workers", "2", "--kind", "pickup"],
                       cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        con = sqlite3.connect(os.path.join(local_dir, "elo.db"))
        con.row_factory = sqlite3.Row
        picks = [dict(r) for r in con.execute("SELECT * FROM pickups WHERE size = 3 AND stalled = 0")]
        pm = [dict(r) for r in con.execute("SELECT * FROM pmetrics WHERE size = 3")]
        con.close()
        by = {}
        for r in pm:
            by.setdefault(r["pickup"], []).append(r)
        adds = all(len(by.get(r["id"], [])) == 6 and all(
            sum(x["goals"] for x in by[r["id"]] if x["team"] == t) + sum(x["own_goals"] for x in by[r["id"]] if x["team"] != t)
            == next(x["gf"] for x in by[r["id"]] if x["team"] == t) for t in (0, 1)) for r in picks)
        rp = replay_pickup(picks[0]) if picks else {}
        same = rp.get("ok") and sorted((p["id"], p["goals"], p["touches"]) for p in rp["metrics"]["players"]) == sorted(
            (x["player"], x["goals"], x["touches"]) for x in by.get(picks[0]["id"], []))
        mt = json.loads(get(port, "/api/metrics?size=3")[1])
        v1 = json.loads(get(port, "/api/v1/metrics?size=3")[1]).get("data", {})
        one = next(iter(mt.get("players", {})), "")
        pc = json.loads(get(port, "/api/game/player_metrics?size=3&id=" + one.split(":", 1)[-1])[1]).get("card") or {}
        ps = json.loads(get(port, "/api/game/player_stats?size=3&id=" + one.split(":", 1)[-1])[1])
        me, sc = ps.get("rating") or {}, ps.get("card") or {}
        runs_of = [p["run"] for p in json.loads(get(port, "/api/game/catalog")[1])["players"] if p["run"]]
        parts = {"size": ps.get("size") == 3, "rating": me.get("id") == one and {"elo", "rank", "games", "w", "d", "l", "agf"} <= set(me),
                 "squad": "squad_elo" in me, "values": bool(sc) and all("values" in m for m in sc["metrics"]), "heat": "heat" in sc, "grade": "grade" in sc,
                 "top": isinstance(ps.get("top"), list) and len(ps["top"]) <= 5, "history": len(ps.get("history", [])) >= 1, "rated": ps.get("rated", 0) >= 6,
                 "the run page keeps no copy": "play" not in json.loads(get(port, "/api/run/" + run)[1]), "one player per run": len(runs_of) == len(set(runs_of))}
        page = [k for k, v in parts.items() if not v]                                     # what is missing
        ok = picks and adds and same and len(mt.get("players", {})) >= 6 and len(v1.get("rows", [])) == len(mt["players"]) \
            and pc.get("id") == one and pc.get("matches", 0) >= 1 and len(pc.get("metrics", [])) > 20 and not page
        results.append(check("play metrics", ok, "%d pickups traced, %d player rows, replay %s, %d players profiled, %s: %s matches; player page %s" % (
            len(by), len(pm), "same" if same else "DIFFERENT", len(mt.get("players", {})), one, pc.get("matches"),
            "lacks " + ", ".join(page) if page else "has every number")))

        # the Replays page (lab/replays.py): a stored squad match and a stored pickup play again to the stored score in the Game's
        # stream format; a row with a wrong score is refused, one whose player changed is refused and not listed
        subprocess.run([sys.executable, "-m", "elo", "round", "--size", "3", "--pairs", "2", "--workers", "2", "--kind", "squad"],
                       cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
        con = sqlite3.connect(os.path.join(local_dir, "elo.db"))
        con.row_factory = sqlite3.Row
        from soccer.metrics.grade import COLUMNS, grade
        said, notes = True, []
        gm = set(session.meta(new_game(make_config("rl_team_5", "ember", "arena", 5, 90.0, 1)))) - {"duration"}
        for kind, table in (("squad", "results"), ("pickup", "pickups")):
            rows = [dict(r) for r in con.execute("SELECT * FROM %s WHERE size = 3 AND stalled = 0%s ORDER BY id DESC" % (
                table, " AND a LIKE 'squad:%'" if kind == "squad" else ""))]
            good, wrong, changed = rows[0], rows[1], rows[2]
            who = good["b"].split(",")[-1].split(":")[-1]                 # a player of side b: the score is from its side
            url = "/api/replays?player=%s&size=3&kind=%s" % (who, kind)
            listed = json.loads(get(port, url)[1])
            mine = next((x for x in listed["rows"] if x["id"] == good["id"]), {})
            code, body = get(port, "/api/replays/match?kind=%s&id=%d&player=%s" % (kind, good["id"], who))
            d = json.loads(body)
            last = d["frames"][-1]
            # every seat's grade action by action: in order, adding up from 6.0, ending on the grade of the stored numbers (pickups)
            steps, end = d["grades"]["steps"], len(d["frames"]) - 1
            graded = len(steps) == 6 and any(steps) and all(
                [s["i"] for s in line] == sorted(s["i"] for s in line) and (not line or line[-1]["i"] <= end)
                and abs(6.0 + sum(s["d"] for s in line) - (line[-1]["g"] if line else 6.0)) < 0.01
                and all(s["w"] in d["grades"]["actions"] and len(s["p"]) == len(d["grades"]["parts"]) for s in line) for line in steps)
            if kind == "pickup":
                stored = {r["player"]: r for r in con.execute("SELECT * FROM pmetrics WHERE pickup = ?", (good["id"],))}
                for p, line in zip(d["meta"]["players"], steps):
                    r = stored.get(p["player"])
                    want = r and grade({c: r[c] for c in COLUMNS}, 3, r["gf"], r["ga"])[0]
                    graded = graded and r is not None and abs((line[-1]["g"] if line else 6.0) - want) < 0.005
            ids = sorted({p["player"] for p in d["meta"]["players"]})
            facts = json.loads(get(port, "/api/replays/who?size=3&ids=" + ",".join(ids + ["nobody"]))[1])["players"]
            graded = graded and sorted(facts) == ids and all(x["elo"] and x["kind"] in ("rules", "net") for x in facts.values())
            with con:
                con.execute("UPDATE %s SET ga = ga + 1 WHERE id = ?" % table, (wrong["id"],))
                con.execute("UPDATE %s SET a_sha = 'x' || a_sha WHERE id = ?" % table, (changed["id"],))
            refused = [status(port, "/api/replays/match?kind=%s&id=%d" % (kind, r["id"])) for r in (wrong, changed)]
            left = json.loads(get(port, "/api/replays?player=%s&size=3&kind=%s" % (changed["a"].split(",")[0].split(":")[-1], kind))[1])
            fine = (code == 200 and (mine.get("gf"), mine.get("ga")) == (good["gb"], good["ga"]) and d["score"] == [good["gb"], good["ga"]]
                    and [last["sc"][d["me"]], last["sc"][1 - d["me"]]] == d["score"] and last["st"] == 2 and len(d["meta"]["intents"]) == 5
                    and all(len(f["c"]) == 6 and max(f["c"]) < 5 for f in d["frames"]) and gm <= set(d["meta"])
                    and len(d["goals"]) == good["ga"] + good["gb"] and len(d["mine"]) == (3 if kind == "squad" else 1)
                    and graded and d["meta"]["teams"][d["me"]]["kit"][0] == "2f80ed" and refused == [404, 404]
                    and changed["id"] not in [x["id"] for x in left["rows"]])
            said = said and fine
            notes.append("%s %d: %s, %d frames" % (kind, good["id"], "-".join(map(str, d["score"])), len(d["frames"])))
        con.close()
        results.append(check("replays", said, "; ".join(notes) + "; a wrong score and a changed player are refused"))

        d = post(port, "/api/game/tournament", {"action": "new", "league": "rules", "user": "aurora", "count": 4, "format": 1,
                                                "pitch": "classic", "size": 3, "duration": 60})
        t = d["t"]
        fx = post(port, "/api/game/tournament", {"action": "fixture", "t": t})
        res = api.play(fx["setup"])
        d = post(port, "/api/game/tournament", {"action": "record", "t": t, "index": fx["index"], "result": res})
        d = post(port, "/api/game/tournament", {"action": "simulate", "t": d["t"]})
        rounds = d["t"]["rounds"]
        results.append(check("tournament", len(rounds) >= 2 or d["t"]["finished"],
                             "%s: %s" % (d["t"]["title"], ", ".join("%s %d-%d %s" % (f["home"], f["hg"], f["ag"], f["away"]) for f in rounds[0]["fixtures"]))))
        # random teams, two legs: the drafted team and the made-up ones play (their dicts travel in the setup)
        dr = post(port, "/api/game/tournament", {"action": "draft", "size": 3})
        d = post(port, "/api/game/tournament", {"action": "new", "random": True, "draft": dr["team"], "count": 4, "format": 1, "legs": 2,
                                                "pitch": "classic", "size": 3, "duration": 20})
        fx = post(port, "/api/game/tournament", {"action": "fixture", "t": d["t"]})
        res = api.play(fx["setup"])
        d = post(port, "/api/game/tournament", {"action": "record", "t": d["t"], "index": fx["index"], "result": res})
        results.append(check("random cup", d["t"]["user_team"] == dr["team"]["id"] and len(d["view"]["temp"]) == 4
                             and isinstance(fx["setup"]["home"], dict) and res["teams"] == [fx["setup"]["home"]["id"], fx["setup"]["away"]["id"]]
                             and d["t"]["legs"] == 2, "%s: %s" % (d["t"]["title"], ", ".join(x["name"] for x in d["view"]["temp"].values()))))
        # Become a Legend: your match has you in it, the matchday is finished by the server
        d = post(port, "/api/game/career", {"action": "new", "you": {"name": "Ada Pitch", "role": "fwd"}, "minutes": 1})
        fx = post(port, "/api/game/career", {"action": "fixture", "c": d["c"]})
        res = api.play({**fx["setup"], "duration": 15.0, "humans": [], "control": "none"})
        me = [p for p in res["players"] if p["id"] == "you"]
        d = post(port, "/api/game/career", {"action": "record", "c": d["c"], "index": fx["index"], "result": res})
        d = post(port, "/api/game/career", {"action": "simulate", "c": d["c"]})
        results.append(check("career", len(me) == 1 and me[0]["name"] == "Ada Pitch" and d["c"]["round_index"] == 1 and d["c"]["me"]["apps"] == 1
                             and len(d["view"]["tables"]) == 4, "%s at %s, matchday 1 rating %.1f" % (me[0]["name"] if me else "?", d["c"]["club"], d["c"]["log"][0]["rating"])))
        d = post(port, "/api/game/career", {"action": "new", "random": True, "you": {"name": "Ada Pitch", "role": "def"}, "minutes": 1})
        fx = post(port, "/api/game/career", {"action": "fixture", "c": d["c"]})
        res = api.play({**fx["setup"], "duration": 10.0, "humans": [], "control": "none"})
        results.append(check("random career", len(d["c"]["teams"]) == 32 and len(d["view"]["temp"]) == 32 and isinstance(fx["setup"]["home"], dict)
                             and any(p["id"] == "you" and p["name"] == "Ada Pitch" for p in res["players"]),
                             "%s in the %s" % (d["c"]["teams"][d["c"]["club"]]["name"], d["view"]["division_name"])))
        # Become a Coach: unique squads, your five in your match, a whole matchday by the match core, values from the ratings
        d = post(port, "/api/game/coach", {"action": "new", "coach": {"name": "Ada Bench"}, "minutes": 1})
        c = d["c"]
        squads = [p for sq in c["squads"].values() for p in sq]
        five = list(reversed(c["squads"][c["club"]]))[:5]
        d = post(port, "/api/game/coach", {"action": "lineup", "c": c, "ids": five})
        fx = post(port, "/api/game/coach", {"action": "fixture", "c": d["c"]})
        side = 0 if fx["setup"]["home"]["id"] == d["c"]["club"] else 1
        res = api.play({**fx["setup"], "duration": 15.0})
        d = post(port, "/api/game/coach", {"action": "record", "c": d["c"], "index": fx["index"], "result": res})
        d = post(port, "/api/game/coach", {"action": "simulate", "c": d["c"]})
        c = d["c"]
        rated = [p for p in c["players"].values() if p["r"]]
        other = next(p for t, sq in c["squads"].items() if t != c["club"] for p in sq)
        closed = post_status(port, "/api/game/coach", {"action": "bid", "c": c, "player": other, "amount": 1})
        results.append(check("coach", len(squads) == len(set(squads)) and (fx["setup"]["home"], fx["setup"]["away"])[side]["lineup"] == five
                             and c["round_index"] == 1 and len(rated) == 10 * sum(len(x) for x in c["divisions"]) // 2
                             and all(len(p["trend"]) == 2 for p in c["players"].values()) and closed[0] == 400 and len(d["view"]["temp"]) == len(c["teams"]),
                             "%d clubs, %d free agents, %s %s" % (len(c["teams"]), len(c["free"]), c["log"][0]["gf"], c["log"][0]["ga"])))
        # a mixed tournament: "all" draws its teams from every league
        d = post(port, "/api/game/tournament", {"action": "new", "league": "all", "user": "aurora", "count": len(cat["teams"]), "format": 0,
                                                "pitch": "arena", "size": 5, "duration": 60})
        ids = {x for r in d["t"]["rounds"] for f in r["fixtures"] for x in (f["home"], f["away"]) if x}
        leagues = {next(c["league"] for c in cat["teams"] if c["id"] == i) for i in ids}
        results.append(check("mixed cup", len(ids) == len(cat["teams"]) and leagues == {lg["id"] for lg in cat["leagues"] if lg["count"]},
                             "%s: %d teams from %s" % (d["t"]["title"], len(ids), ", ".join(sorted(leagues)))))

        # The Climb: three friends, a made-up win, then a live match with the head start; leaving a match is a loss
        url = "/api/game/climb"
        elo_db = os.path.join(local_dir, "elo.db")
        before = open(elo_db, "rb").read() if os.path.exists(elo_db) else b""
        ids = [post(port, url, {"action": "friend", "friend": {"name": n, "face": {}}})["saved"] for n in ("Ada", "Bea", "Cy")]
        twice = post_status(port, url, {"action": "friend", "friend": {"name": "ada"}})[0]
        alone = post_status(port, url, {"action": "new", "club": {"name": "X"}, "friends": ids[:1], "minutes": 1})[0]
        d = post(port, url, {"action": "new", "friends": ids, "minutes": 1, "club": {"name": "Test Climbers", "colors": {"primary": "ff8800", "secondary": "202020"},
                             "kit": "band", "logo": {"shape": "hex", "pattern": "halves", "symbol": "star", "c3": "ffffff"}}})
        rid = d["run"]["id"]
        post(port, url, {"action": "choose", "id": rid, "k": 0})
        win = {"action": "record", "id": rid, "round": 1, "attempt": 1, "result": {"winner": 0, "scores": [2, 0], "overtime": False,
               "players": [{"id": i, "team": 0, "goals": 2 if i == ids[0] else 0} for i in ids]}}
        d = post(port, url, win)
        again = post_status(port, url, win)[0]
        d = post(port, url, {"action": "reward", "id": rid, "kind": "head_start"})
        post(port, url, {"action": "choose", "id": rid, "k": 0})
        res = ranked_play(port, post(port, url, {"action": "fixture", "id": rid})["setup"])
        us = {p["id"]: p for p in (res or {}).get("players", []) if p["team"] == 0 and p["id"] in ids}
        scored = sum(p["goals"] for p in (res or {}).get("players", []) if p["team"] == 0) + sum(p.get("own_goals", 0) for p in (res or {}).get("players", []) if p["team"] == 1)
        d = post(port, url, {"action": "record", "id": rid, "round": 2, "attempt": 1, "result": res})
        lives = d["run"]["lives"]
        if d["run"]["phase"] == "reward":
            post(port, url, {"action": "reward", "id": rid, "kind": "scout"})
        d = post(port, url, {"action": "choose", "id": rid, "k": 0})
        d = post(port, url, {"action": "record", "id": rid, "round": 3, "attempt": 1, "result": None})
        left = lives - d["run"]["lives"]
        post(port, url, {"action": "abandon", "id": rid})
        now, past = json.loads(get(port, url)[1]), json.loads(get(port, url + "?run=" + rid)[1])
        tot = {r["name"]: r for r in now["totals"]}
        results.append(check("climb", twice == 400 and alone == 400 and again == 400 and len(us) == 3 and {p["name"] for p in us.values()} == {"Ada", "Bea", "Cy"}
                             and res["scores"][0] == scored + 1 and res["scores"][0] != res["scores"][1] and left == 1 and now["run"] is None and not now["open"]
                             and len(now["runs"]) == 1 and past["run"]["id"] == rid and past["view"]["awards"]["mvp"] in ids
                             and tot["Ada"]["matches"] == 2 and tot["Ada"]["goals"] == 2 + us[ids[0]]["goals"]
                             and (open(elo_db, "rb").read() if os.path.exists(elo_db) else b"") == before,
                             "head start: %s with %d goals scored, %d friends in it, leaving costs %d life" % ("-".join(map(str, (res or {}).get("scores", []))), scored, len(us), left)))

        # a team built in the game: a net first (it sits out 3v3), then rule-based players
        team = {"name": "Test Builders", "colors": {"primary": "ff8800", "secondary": "202020"}, "kit": "band",
                "logo": {"shape": "hex", "pattern": "halves", "symbol": "star", "c3": "ffffff"},
                "lineup": ["finn_dahl", "lars_holm", "felix_wagner", "marco_bellini", "nikolai_orlov"]}
        code, saved = post_status(port, "/api/game/team", {"action": "save", "team": team})
        tid = saved.get("team", {}).get("id", "")
        cat2 = json.loads(get(port, "/api/game/catalog")[1])
        mine = next((t for t in cat2["teams"] if t["id"] == tid), None)
        base = {"away": "cobalt", "pitch": "arena", "duration": 15.0, "seed": 9, "control": "none", "allow_draw": True}
        r3 = ws_result(port, {**base, "home": tid, "size": 3})
        r5 = ws_result(port, {**base, "home": tid, "size": 5})
        on3 = [p["name"] for p in (r3 or {}).get("players", []) if p["team"] == 0]
        on5 = [p["name"] for p in (r5 or {}).get("players", []) if p["team"] == 0]
        bad_player = post_status(port, "/api/game/team", {"action": "save", "team": {**team, "lineup": ["nobody"] * 5}})[0]
        edit_curated = post_status(port, "/api/game/team", {"action": "save", "team": {**team, "id": "aurora"}})[0]
        foreign = post_status(port, "/api/game/team", {"action": "save", "team": team}, {"Origin": "http://evil.example"})[0]
        files = os.listdir(my_dir)
        gone = post_status(port, "/api/game/team", {"action": "delete", "id": tid})[0] == 200 and not os.listdir(my_dir) \
            and tid not in {t["id"] for t in json.loads(get(port, "/api/game/catalog")[1])["teams"]}
        results.append(check("my team", code == 200 and mine is not None and mine["league"] == "mine" and mine["sizes"] == [1, 2, 3, 4, 5]
                             and on3 == ["Lars Holm", "Felix Wagner", "Marco Bellini"] and on5[0] == "Finn Dahl" and bad_player == 400
                             and edit_curated == 400 and foreign == 403 and files == [tid + ".json"] and gone,
                             "%s saved, 3v3 fields %s, refused %d/%d/%d, deleted" % (tid, ", ".join(on3), bad_player, edit_curated, foreign)))
    finally:
        srv.terminate()
        shutil.rmtree(rec_dir, ignore_errors=True)
        shutil.rmtree(my_dir, ignore_errors=True)
        shutil.rmtree(local_dir, ignore_errors=True)
    ok = all(results)
    print("TOTAL ->", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
