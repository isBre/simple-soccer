"""The game's HTTP API (served by web/app.py under /api/game/):
  GET  /api/game/catalog          leagues, players, teams (logos, kits, line-ups, ratings), pitches, builder options
  POST /api/game/tournament       {"action": ..., "t": tournament?, ...} -> {"t": tournament, "view": {...}} (soccer/game/tournament.py)
       new       {"league" ("all" = every league, mixed), "user", "count", "format", "pitch", "size", "duration", "legs" (2: home and away)}:
                 a new tournament (random opponents and seed); with "random": true the teams are made up for it ("draft": your team, from
                 draft) and kept in the tournament ("teams": {id: team dict})
       draft     {"size"} -> {"team": team dict, "info"}: a random team for you (random-teams tournament; again = another one)
       view      the derived view of a stored tournament (view["temp"]: the page's fields of its made-up teams)
       simulate  plays every unplayed match of the current round (all cores), then records them
       fixture   -> {"setup", "index"}: the player's next match, to play live (/ws/match)
       record    {"index", "result"}: stores the result of the player's live match
  POST /api/game/career           {"action": ..., "c": career?, ...} -> {"c": career, "view": {...}} (soccer/game/career.py: Become a Legend)
       new       {"you": {"name", "face", "role"}, "minutes", "pitch", "random"}: a new career (the world: every team by its 5v5 Elo;
                 "random": true: 32 teams made up for it, five random players each, kept in the career as "teams", like a tournament's)
       fixture   -> {"setup", "index"}: your next match, to play live (you as the guest of your spot)
       record    {"index", "result"}: stores your live match
       simulate  plays the rest of the matchday (your division by the match core, the others from Elo; your match too if unplayed)
       accept    {"club"} / decline: the transfer window's offers;  next_season;  retire;  view
  POST /api/game/coach            {"action": ..., "c": career?, ...} -> {"c": career, "view": {...}} (soccer/game/coach.py: Become a Coach)
       new       {"coach": {"name", "face"}, "minutes", "pitch"}: made-up clubs, every player in one squad only (the rest free agents),
                 priors from the players' match metrics (api.performance_priors, never Elo)
       fixture   -> {"setup", "index"}: your next match, to watch live (nobody controls anybody)
       record    {"index", "result"}: stores your watched match
       simulate  plays the rest of the matchday by the match core, every division (your match too if unplayed)
       lineup    {"ids"}: your starting 5;  bid {"player", "amount", "swap"?};  sign {"player"};  release {"player"}
       sell      {"bid"}: accept a club's bid for your player;  decline {"player"?};  job {"club"}: after a sacking;  next_season;  retire;  view
  GET  /api/game/climb[?run=ID]   The Climb (soccer/game/climb.py; the runs and the friends are in local/data.db): {"run": the open run (or
                                  run ID), "view", "friends", "runs": the finished ones as rows, "totals": every friend over all runs, "open": a run is open}
  POST /api/game/climb            {"action": ..., "id": run?, ...} -> the same answer
       friend    {"friend": {"id"?, "name", "face"}}: adds or changes a friend;  friend_remove {"friend": id}
       new       {"club": {"name", "colors", "kit", "logo"}, "friends": [ids], "minutes", "pitch"}: a new run (an open one ends)
       choose    {"k"}: the opponent;  fixture -> {"setup"}: the match, to play live
       record    {"round", "attempt", "result"}: its result (null: they left it, a loss)
       reward    {"kind", "player"?, "leaves"?}: steal, head_start, scout or life;  abandon
  GET  /api/game/ranked           your own Elo per size (Ranked, web/backend/ranked.py status): rating, matches to go, history
  POST /api/game/ranked           {"size"} -> the ranked match to play (the pending draw of that size, else a new one near your Elo):
                                  {"setup", "preview"}; the server records its result itself (web/backend/session.py)
  GET  /api/game/puzzle           your Puzzle history (soccer/game/datadb.py puzzle_stats): totals, sessions with their rounds, best per length;
                                  the server stores every finished round itself (web/backend/session.py keep_puzzle)
  GET  /api/game/you[?size=N]     your player page (ranked.you): your rating per size and how you play in your ranked matches
  GET  /api/game/rankings?size=N  the ratings of one size (elo/: this machine's ratings): players (Players page) and teams (Teams)
  GET  /api/game/player_metrics?id=P[&size=N]   how a player plays: its match metrics per 90 s with percentiles (elo/metrics.py)
  GET  /api/game/player_stats?id=P[&size=N]     everything the player page shows at one size: the same metrics with every player's
                                  values, its single and squad Elo, its Elo over time (api.player_stats)
  GET  /api/game/lan              {"ip": this machine's LAN IPv4 (127.0.0.1 without a network), "port": the server's port (from the
                                  Host header)}: the address a phone on the same Wi-Fi opens (the controller's QR, web/phones.py)
  POST /api/game/team             {"action": "save", "team": {...}} -> {"team": team_info} | {"action": "delete", "id"}: the teams built in
                                  the game (local/my_teams, this machine only; the teams of data/teams can only be copied)
The browser keeps the tournament (localStorage); the server keeps the built teams and your ranked matches (local/data.db)."""
import random
import socket
import threading
import time
import uuid

from elo import BASE
from web.backend import api
from soccer.game import career as cr
from soccer.game import climb as cl
from soccer.game import coach as co
from soccer.game import datadb
from soccer.game import tournament as tn


class BadRequest(Exception):
    pass


def _pow2(n):
    return n >= 4 and n & (n - 1) == 0


def new_random_tournament(b):
    """A tournament of made-up teams (api.random_teams): your drafted team and count - 1 others."""
    size = int(b.get("size", 3))
    mine = b.get("draft")
    if not isinstance(mine, dict):
        raise BadRequest("draft your team first")
    me = api.team_from(mine)
    if not me.can_play(size):
        raise BadRequest("your team cannot play %dv%d: draft again" % (size, size))
    count = max(2, min(16, int(b.get("count", 8))))
    fmt = int(b.get("format", tn.LEAGUE))
    if fmt not in (tn.LEAGUE, tn.KNOCKOUT, tn.GROUPS) or (fmt != tn.LEAGUE and not _pow2(count)):
        fmt = tn.LEAGUE
    mine = dict(mine, league=api.RANDOM_LEAGUE)
    others = api.random_teams(count - 1, size, taken=[mine])
    t = tn.create(fmt, [mine["id"]] + [d["id"] for d in others], mine["id"], str(b.get("pitch", "arena")), size,
                  float(b.get("duration", 180.0)), random.randrange(100000), legs=int(b.get("legs", 1)))
    t["teams"] = {d["id"]: d for d in [mine] + others}
    t["title"] = "Random teams - %s" % t["title"]
    return t


def _embed(t, setup):
    """The made-up teams of a tournament or a career travel inside the match setup (api.config builds them)."""
    for k in ("home", "away"):
        if setup[k] in t.get("teams", {}):
            setup[k] = t["teams"][setup[k]]
    return setup


def view(t):
    v = tn.view(t)
    if t.get("teams"):
        v["temp"] = {i: api.temp_team_info(d) for i, d in t["teams"].items()}
    return v


def new_tournament(b):
    if b.get("random"):
        return new_random_tournament(b)
    size = int(b.get("size", 3))
    teams = [t for t in api.team_list() if (b.get("league") == api.ALL_LEAGUES or t.league == b.get("league"))   # "all": every league
             and t.can_play(size)]                       # teams of 5v5-only nets sit out the smaller sizes
    ids = [t.id for t in teams]
    user = b.get("user")
    if user not in ids or len(ids) < 2:
        raise BadRequest("pick a team of the league that can play %dv%d" % (size, size))
    count = max(2, min(len(ids), int(b.get("count", len(ids)))))
    fmt = int(b.get("format", tn.LEAGUE))
    if fmt not in (tn.LEAGUE, tn.KNOCKOUT, tn.GROUPS) or (fmt != tn.LEAGUE and not _pow2(count)):
        fmt = tn.LEAGUE                                  # knockout and groups need 4, 8 or 16 teams
    others = [i for i in ids if i != user]
    random.shuffle(others)                               # random opponents when fewer than all teams play
    t = tn.create(fmt, [user] + others[:count - 1], user, str(b.get("pitch", "arena")), size,
                  float(b.get("duration", 180.0)), random.randrange(100000), legs=int(b.get("legs", 1)))
    t["title"] = "%s - %s" % (api.league_name(b["league"]), t["title"])
    return t


def tournament(b):
    action = b.get("action")
    if action == "draft":
        d = api.random_teams(1, int(b.get("size", 3)))[0]
        return {"team": d, "info": api.temp_team_info(d)}
    if action == "new":
        t = new_tournament(b)
        return {"t": t, "view": view(t)}
    t = b.get("t")
    if not isinstance(t, dict) or not t.get("rounds"):
        raise BadRequest("no tournament")
    if action == "simulate":
        idx = tn.pending_fixtures(t)
        results = api.simulate([_embed(t, tn.setup_for(t, i)) for i in idx])
        for i, res in zip(idx, results):                 # the last one completes the round, which then advances
            tn.record(t, i, res)
    elif action == "fixture":
        i = tn.user_fixture(t)
        if i is None:
            raise BadRequest("no match to play")
        setup = _embed(t, tn.setup_for(t, i))
        f = tn.current_round(t)["fixtures"][i]
        setup["human_team"] = 0 if f["home"] == t["user_team"] else 1
        return {"setup": setup, "index": i}
    elif action == "record":
        i, res = b.get("index"), b.get("result")
        if i is None or not isinstance(res, dict) or tn.current_round(t)["fixtures"][int(i)]["played"]:
            raise BadRequest("nothing to record")
        tn.record(t, int(i), res)
    elif action != "view":
        raise BadRequest("unknown action %r" % action)
    return {"t": t, "view": view(t)}


UNRATED = BASE                   # an unrated entry counts as the average of its scale (1500) until it is placed


def career_elos():
    """{team id: 5v5 Elo} of every team that can play 5v5; an unrated team counts as average (UNRATED)."""
    elo = api.elo_table()
    out = {}
    for t in api.teams().values():
        if not t.can_play(cr.SIZE):
            continue
        r = api._ratings(elo.get("team:" + t.id)).get(str(cr.SIZE))
        out[t.id] = float(r["elo"]) if r and r["games"] else UNRATED
    return out


def random_team_elos(teams):
    """{team id: Elo} of made-up teams, for the divisions and the quick results: the average 5v5 player Elo of the line-up (an
    unrated player counts as average, UNRATED). An estimate on the player scale; it only has to order the teams."""
    elo = api.elo_table()

    def one(pid):
        r = api._ratings(elo.get("player:" + pid)).get(str(cr.SIZE))
        return float(r["elo"]) if r and r["games"] else UNRATED
    return {d["id"]: sum(one(p) for p in d["lineup"]) / len(d["lineup"]) for d in teams}


def career_view(c):
    v = cr.view(c)
    if c.get("teams"):
        v["temp"] = {i: api.temp_team_info(d) for i, d in c["teams"].items()}
    return v


def career(b):
    action = b.get("action")
    if action == "new":
        you = b.get("you") or {}
        if not str(you.get("name", "")).strip():
            raise BadRequest("your player needs a name")
        minutes = max(1, min(5, int(b.get("minutes", 2))))
        teams = api.random_teams(cr.PER_DIV * len(cr.DIVISIONS), cr.SIZE) if b.get("random") else None
        elos = random_team_elos(teams) if teams else career_elos()
        c = cr.create(you, elos, random.randrange(1 << 30), str(b.get("pitch", "arena")), 60.0 * minutes)
        if teams:
            c["teams"] = {d["id"]: d for d in teams}
        return {"c": c, "view": career_view(c)}
    c = b.get("c")
    if not isinstance(c, dict) or not c.get("rounds"):
        raise BadRequest("no career")
    if action == "fixture":
        i = cr.my_fixture(c)
        if i is None:
            raise BadRequest("no match to play")
        return {"setup": _embed(c, cr.setup_for(c, i, you=True)), "index": i}
    if action == "record":
        i, res = b.get("index"), b.get("result")
        if i is None or not isinstance(res, dict) or cr.current_round(c)["fixtures"][int(i)]["played"]:
            raise BadRequest("nothing to record")
        cr.record(c, int(i), dict(res, live=True))
        cr.finish_round(c)
    elif action == "simulate":
        idx = cr.pending(c)
        div = cr.division_of(c, c["club"])
        fx = cr.current_round(c)["fixtures"]
        real = [i for i in idx if fx[i]["div"] == div]
        for i, res in zip(real, api.simulate([_embed(c, cr.setup_for(c, i, you=False)) for i in real])):
            cr.record(c, i, res)
        for i in idx:
            if i not in real:
                cr.record(c, i, cr.quick_result(c, fx[i], i))
        cr.finish_round(c)
    elif action == "accept":
        cr.accept(c, str(b.get("club", "")))
    elif action == "decline":
        cr.decline(c)
    elif action == "next_season":
        cr.next_season(c)
    elif action == "retire":
        cr.retire(c)
    elif action != "view":
        raise BadRequest("unknown action %r" % action)
    return {"c": c, "view": career_view(c)}


def coach_view(c):
    v = co.view(c)
    v["temp"] = {i: api.temp_team_info(d) for i, d in c["teams"].items()}
    return v


def new_coach(b):
    you = b.get("coach") or {}
    if not str(you.get("name", "")).strip():
        raise BadRequest("your coach needs a name")
    minutes = max(1, min(5, int(b.get("minutes", 2))))
    pool = api.player_pool(co.SIZE)
    per = co.per_division(len(pool))
    seed = random.randrange(1 << 30)
    clubs = api.random_teams(per * len(co.DIVISIONS), co.SIZE, random.Random(seed), deal=True)
    used = {p for d in clubs for p in d["lineup"]}
    free = [p for p in pool if p not in used]
    db = api.players()
    info = {p: {"name": db[p].name, "kind": db[p].kind} for p in pool}
    return co.create(you, clubs, free, info, api.performance_priors(pool), seed, str(b.get("pitch", "arena")), 60.0 * minutes)


def coach(b):
    action = b.get("action")
    if action == "new":
        c = new_coach(b)
        return {"c": c, "view": coach_view(c)}
    c = b.get("c")
    if not isinstance(c, dict) or not c.get("rounds") or "squads" not in c:
        raise BadRequest("no coach career")
    c["last"] = None
    if action == "fixture":
        i = co.my_fixture(c)
        if i is None:
            raise BadRequest("no match to play")
        return {"setup": co.setup_for(c, i), "index": i}
    if action == "record":
        i, res = b.get("index"), b.get("result")
        if i is None or not isinstance(res, dict) or cr.current_round(c)["fixtures"][int(i)]["played"]:
            raise BadRequest("nothing to record")
        co.record(c, int(i), dict(res, live=True))
        co.finish_round(c)
    elif action == "simulate":
        if c["sacked"] or c["retired"] or c["season_over"]:
            raise BadRequest("no matchday to play")
        idx = cr.pending(c)
        for i, res in zip(idx, api.simulate([co.setup_for(c, i) for i in idx])):
            co.record(c, i, res)
        co.finish_round(c)
    elif action == "lineup":
        co.set_lineup(c, b.get("ids") or [])
    elif action == "bid":
        swap = b.get("swap") or None
        co.bid(c, str(b.get("player", "")), int(b.get("amount", 0)), str(swap) if swap else None)
    elif action == "sign":
        co.sign_free(c, str(b.get("player", "")))
    elif action == "release":
        co.release(c, str(b.get("player", "")))
    elif action == "sell":
        co.accept_bid(c, str(b.get("bid", "")))
    elif action == "decline":
        co.decline_bids(c, b.get("player"))
    elif action == "job":
        co.accept_job(c, str(b.get("club", "")))
    elif action == "next_season":
        co.next_season(c)
    elif action == "retire":
        co.retire(c)
    elif action != "view":
        raise BadRequest("unknown action %r" % action)
    return {"c": c, "view": coach_view(c)}


_climb_lock = threading.Lock()         # one step at a time: two pages (or two presses) never take the same one twice


def climb_world():
    """Who is how strong, for The Climb: the rated 5v5 teams and players that can play here. Without ratings (a fresh clone) every
    player counts as average (UNRATED) and there are no teams: every opponent is made up."""
    elo = api.elo_table()

    def rating(eid):
        r = api._ratings(elo.get(eid)).get(str(cl.SIZE))
        return float(r["elo"]) if r and r["games"] else None
    can = {p.id for p in api.players().values() if not p.hidden and p.available and p.can_play(cl.SIZE)}
    rated = {i: rating("player:" + i) for i in can}
    people = {i: e for i, e in rated.items() if e is not None}
    teams = {t.id: {"name": t.name, "elo": rating("team:" + t.id), "lineup": [p.id for p in t.players]} for t in api.teams().values()
             if t.players and all(p.id in can for p in t.players)}
    return {"players": people if len(people) >= 4 * cl.SIZE else {i: e or UNRATED for i, e in rated.items()},
            "teams": {i: t for i, t in teams.items() if t["elo"] is not None}}


def _open_climb():
    """The run being played (mended if a player or a team of it was deleted meanwhile), or None."""
    c = datadb.climb_open()
    if c and cl.mend(c, climb_world(), api.random_identity, api.teams()):
        datadb.climb_save(c)
    return c


def climb_state(run=None):
    """The whole answer of /api/game/climb; run: the one to show (default: the open one)."""
    runs = datadb.climbs()
    run = run or _open_climb()
    out = {"run": run, "view": None, "friends": datadb.friends(), "totals": cl.friend_totals(runs), "open": any(c["phase"] != "over" for c in runs),
           "runs": sorted((cl.summary(c) for c in runs if c["phase"] == "over"), key=lambda r: (-r["points"], -r["round"], r["t"]))}
    if run:
        known = api.players()                                      # a finished run may name players who are gone: those teams stay out
        out["view"] = {**cl.view(run), "temp": {i: api.temp_team_info(d) for i, d in run["teams"].items() if all(p in known for p in d["lineup"])}}
    return out


def climb(b):
    action = b.get("action")
    with _climb_lock:
        if action == "friend":
            f = b.get("friend") or {}
            name = " ".join(str(f.get("name", "")).split())
            if not 1 <= len(name) <= 24:
                raise BadRequest("a name needs 1 to 24 characters")
            known = {x["id"]: x for x in datadb.friends()}
            fid = str(f.get("id") or "") or "friend_" + uuid.uuid4().hex[:10]
            if f.get("id") and fid not in known:
                raise BadRequest("no such friend")
            if any(x["name"].lower() == name.lower() for i, x in known.items() if i != fid):
                raise BadRequest("there is already a friend called %s" % name)
            datadb.friend_save(fid, name, dict(f.get("face") or {}))
            return {**climb_state(), "saved": fid}
        if action == "friend_remove":
            if not datadb.friend_hide(str(b.get("friend", ""))):
                raise BadRequest("no such friend")
            return climb_state()
        c = _open_climb()
        if action == "new":
            known = {x["id"]: x for x in datadb.friends()}
            ids = [str(i) for i in b.get("friends") or []]
            if any(i not in known for i in ids):
                raise BadRequest("no such friend")
            if b.get("minutes", 3) not in (1, 2, 3, 5):
                raise BadRequest("a match lasts 1, 2, 3 or 5 minutes")
            run = cl.create(uuid.uuid4().hex[:12], api.team_look(b.get("club") or {}), [known[i] for i in ids], climb_world(), api.random_identity,
                            random.randrange(1 << 30), str(b.get("pitch", "arena")), 60.0 * int(b.get("minutes", 3)), time.strftime("%Y-%m-%dT%H:%M:%S"))
            if c:
                datadb.climb_save(cl.abandon(c))
            datadb.climb_save(run)
            return climb_state(run)
        if c is None or b.get("id") != c["id"]:
            raise BadRequest("this run is not being played any more")
        if action == "fixture":
            return {"setup": cl.setup_for(c)}
        if action == "choose":
            cl.choose(c, int(b.get("k", -1)))
        elif action == "record":
            if (b.get("round"), b.get("attempt")) != (c["round"], c["attempt"]):
                raise BadRequest("this match is already recorded")
            cl.record(c, b.get("result"), climb_world(), api.random_identity)
        elif action == "reward":
            cl.reward(c, str(b.get("kind", "")), climb_world(), api.random_identity, str(b.get("player", "")), str(b.get("leaves", "")))
        elif action == "abandon":
            cl.abandon(c)
        else:
            raise BadRequest("unknown action %r" % action)
        datadb.climb_save(c)
        return climb_state(c)


def lan_ip():
    """This machine's IPv4 address on the local network: the source address of a route to a public address (a UDP "connect" sends
    no packet); 127.0.0.1 without a network."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.254.254.254", 1))
        ip = s.getsockname()[0]
    except OSError:
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip


def lan(host_header):
    """{"ip", "port"} for the phone controller's address; the port is the one the page reached the server on (8080 without one)."""
    port = (host_header or "").rsplit("]", 1)[-1].rpartition(":")[2]
    return {"ip": lan_ip(), "port": int(port) if port.isdigit() else 8080}


def handle(method, path, body, query=None, headers=None):
    """(status, JSON-able answer) for /api/game/<...>; headers: the request's (only the Host header is read)."""
    try:
        if method == "GET" and path == "/api/game/lan":
            return 200, lan((headers or {}).get("Host", ""))
        if method == "GET" and path == "/api/game/catalog":
            return 200, api.catalog()
        if method == "GET" and path.startswith("/api/game/rankings"):
            size = int((query or {}).get("size", 5))
            if size not in (1, 2, 3, 4, 5):
                raise BadRequest("size must be 1 to 5")
            return 200, api.rankings(size)
        if method == "GET" and path.startswith("/api/game/player_metrics"):
            q = query or {}
            size = int(q["size"]) if str(q.get("size", "")).isdigit() else None
            return 200, {"card": api.player_metrics(str(q.get("id", "")), size)}
        if method == "GET" and path.startswith("/api/game/player_stats"):
            q = query or {}
            size = int(q["size"]) if str(q.get("size", "")).isdigit() else None
            st = api.player_stats(str(q.get("id", "")), size)
            if st is None:
                raise BadRequest("unknown player")
            return 200, st
        if method == "GET" and path == "/api/game/ranked":
            from web.backend import ranked
            return 200, ranked.status()
        if method == "GET" and path == "/api/game/puzzle":
            return 200, datadb.puzzle_stats()
        if method == "GET" and path.startswith("/api/game/you"):
            from web.backend import ranked
            q = query or {}
            return 200, ranked.you(int(q["size"]) if str(q.get("size", "")).isdigit() else None)
        if method == "POST" and path == "/api/game/ranked":
            from web.backend import ranked
            size = int((body or {}).get("size", 1))
            if size not in (1, 2, 3, 4, 5):
                raise BadRequest("size must be 1 to 5")
            return 200, ranked.draw(size)
        if method == "POST" and path == "/api/game/tournament":
            return 200, tournament(body or {})
        if method == "POST" and path == "/api/game/career":
            return 200, career(body or {})
        if method == "POST" and path == "/api/game/coach":
            return 200, coach(body or {})
        if method == "GET" and path == "/api/game/climb":
            rid = str((query or {}).get("run", ""))
            run = next((c for c in datadb.climbs() if c["id"] == rid), None) if rid else None
            if rid and run is None:
                raise BadRequest("no such run")
            return 200, climb_state(run)
        if method == "POST" and path == "/api/game/climb":
            return 200, climb(body or {})
        if method == "POST" and path == "/api/game/team":
            b = body or {}
            if b.get("action") == "save":
                return 200, {"team": api.save_team(b.get("team") or {})}
            if b.get("action") == "delete":
                api.delete_team(b.get("id"))
                return 200, {"deleted": b.get("id")}
            raise BadRequest("unknown action %r" % b.get("action"))
        return 404, {"error": "unknown: %s %s" % (method, path)}
    except (BadRequest, api.Invalid) as e:
        return 400, {"error": str(e)}
    except (KeyError, IndexError, TypeError, ValueError) as e:
        return 400, {"error": "%s: %s" % (type(e).__name__, e)}
