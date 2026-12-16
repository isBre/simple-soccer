"""Become a Coach: one person runs a club through seasons, from the bench. A coach career is plain JSON (the browser keeps it, like
Become a Legend's); the functions here take it, change it and return it. The web back end (web/backend/routes.py coach) plays the
matches. The league itself (divisions, fixtures, tables, promotion and relegation, match ratings) is Become a Legend's
(soccer/game/career.py).

  World      made-up clubs (web/backend/api.py random_teams(deal=True)) in 4 divisions of 6 or 8 (as many as the player pool
             fills): every player is in one squad only, the rest are free agents. Divisions are ranked by what the squads are worth.
             Every match of every division is played by the match core, so every player has real performances.
  You        a name and a face (web/draw.js). You pick your club's starting 5 from its squad (5-7 players) and watch the match
             or simulate it; the players decide alone, as always.
  Value      a player's price comes from how he plays, never from his Elo: his form (the match ratings of career.match_rating over
             his last matches, recent ones count more) shrunk toward a prior from his measured match metrics (elo/metrics.py
             percentiles; "unproven" without them), times the level he earned them at (a rating in the Top Division is worth more).
  Money      TV money every matchday, bonuses for wins and draws, prize money by final position, promotion bonuses; wages (a share
             of a player's value, set at signing and again every season) go out every matchday. The budget never goes below 0.
  Transfers  windows after half the matchdays and at the end of a season: bid for any player (his club asks more for one of its
             best five; a hidden threshold decides; one raise per player and window), part-exchange one of yours, accept the bids
             other clubs make for your players. Free agents can be signed any time. The other clubs trade among themselves too.
  Board      a target every season from your squad's worth in your division; its confidence moves with your results against
             expectation and with the target. At 0 you are sacked: clubs your reputation reaches may offer you a job.
  Ladder     points for wins (more in higher divisions), trophies and targets climb a ladder of coaching titles (TITLES).

  create(...)          a new career            view(c)               what the pages show
  my_fixture(c)        your unplayed match     setup_for(c, i)       the match setup of fixture i
  record(c, i, res)    stores a result         finish_round(c)       after every match of the matchday: wages, values, windows
  set_lineup(c, ids)   your starting 5         ask(c, pid)           a player's asking price
  bid(c, pid, amount, swap)   buy              sign_free / release   free agents      accept_bid / decline_bids   sell
  next_season(c)       the new season          accept_job(c, club)   after a sacking   retire(c)
"""
import math

from . import career as cr
from .career import DIVISIONS, UP, current_round, division_of, match_rating, pending, standings, store_result, title, top_scorers

SIZE = 5
SQUAD_MIN, SQUAD_MAX, AI_MAX = 5, 7, 6
PER_MAX, PER_MIN, FREE_MIN = 8, 4, 4          # clubs per division: as many as the pool fills, keeping a few free agents
FORM_N, DECAY, PRIOR_W, UNPROVEN_W = 12, 0.85, 3.0, 1.5
BASE, SLOPE = 400_000, 1.15                   # a form of 6.0 at the Third Division's level is worth 400k
DIV_FACTOR = [1.6, 1.25, 1.0, 0.8]            # a rating earned in division 0..3
WAGE_RATE = 0.1                               # wages per season, a share of the value at signing (renewed every season)
TV = [160_000, 100_000, 60_000, 35_000]        # every matchday, per division
WIN_BONUS, DRAW_BONUS = 1.0, 0.4              # times the TV money
PRIZE = [300_000, 180_000, 100_000, 60_000]    # per place above the bottom of the table at the end of a season
PROMOTION_BONUS = [0, 1_000_000, 600_000, 400_000]
START_MONEY = [6_000_000, 4_000_000, 2_500_000, 1_500_000]
YOUR_MONEY = 1_500_000
ASK_STAR, ASK_OTHER, RAISES = 1.3, 1.1, 2
TITLES = [(0, "Rookie Coach"), (40, "Manager"), (120, "Tactician"), (250, "Mastermind"), (450, "Legend of the Dugout")]
_rng = cr._rng


# ------------------------------------------------------------------ value: performance only

def form(pl):
    """A player's form (match-rating scale): his last ratings, recent ones weighing more, shrunk toward his prior."""
    w0 = UNPROVEN_W if pl["unproven"] else PRIOR_W
    num, den = w0 * pl["prior"], w0
    for age, (r, _) in enumerate(reversed(pl["r"][-FORM_N:])):
        w = DECAY ** age
        num += w * r
        den += w
    return num / den


def level(pl):
    """The level his ratings were earned at: the division factors of his matches, weighted like the form (the prior counts 1.0)."""
    w0 = UNPROVEN_W if pl["unproven"] else PRIOR_W
    num, den = w0 * 1.0, w0
    for age, (_, d) in enumerate(reversed(pl["r"][-FORM_N:])):
        w = DECAY ** age
        num += w * DIV_FACTOR[min(int(d), len(DIV_FACTOR) - 1)]
        den += w
    return num / den


def _round_money(x):
    step = 50_000 if x >= 1_000_000 else 10_000 if x >= 100_000 else 5_000
    return int(max(step, round(x / step) * step))


def value_of(pl):
    """What a player is worth: from his form and the level he earned it at. Nothing else (no Elo) goes in."""
    return _round_money(BASE * math.exp(SLOPE * (form(pl) - 6.0)) * level(pl))


def _new_player(info, prior):
    pl = {"name": str(info.get("name", "")), "kind": str(info.get("kind", "")), "club": "", "prior": 6.0 if prior is None else float(prior),
          "unproven": prior is None, "r": [], "value": 0, "trend": [], "wage": 0, "paid": None, "signed": None,
          "season": {"apps": 0, "goals": 0, "assists": 0, "rating_sum": 0.0}, "total": {"apps": 0, "goals": 0, "assists": 0}}
    pl["value"] = value_of(pl)
    pl["trend"] = [pl["value"]]
    pl["wage"] = int(pl["value"] * WAGE_RATE)
    return pl


# ------------------------------------------------------------------ the world

def per_division(n_players):
    """Clubs per division the pool of players fills (5 each, a few left over as free agents). An even number: with an odd one a club,
    maybe yours, would sit out every matchday."""
    per = min(PER_MAX, (n_players - FREE_MIN) // (SIZE * len(DIVISIONS))) // 2 * 2
    if per < PER_MIN:
        raise ValueError("a coach career needs at least %d players that can play 5v5" % (PER_MIN * SIZE * len(DIVISIONS) + FREE_MIN))
    return per


def create(coach, clubs, free, info, priors, seed, pitch="arena", duration=120.0):
    """A new career. coach: {"name", "face"}; clubs: team dicts (data/teams fields) of 5 different players each, no player in two
    of them (4 x per_division of them); free: the other players' ids; info: {player id: {"name", "kind"}}; priors: {player id:
    prior rating, or None (unproven)}. You start at one of the 3 weakest clubs of the bottom division."""
    c = {"version": 1, "seed": int(seed), "coach": {"name": str(coach.get("name") or "Coach")[:32], "face": dict(coach.get("face") or {})},
         "pitch": pitch, "duration": float(duration), "size": SIZE,
         "season": 1, "round_index": 0, "rounds": [], "season_over": False, "retired": False, "sacked": False,
         "rep": 10.0, "points": 0, "confidence": 60.0, "window": "", "bids": [], "jobs": [], "tries": {},
         "players": {}, "teams": {}, "squads": {}, "free": [], "money": {}, "ledger": [], "transfers": [], "last": None,
         "log": [], "history": [], "trophies": [], "scorers": {}, "ends": None, "target": None, "me": _blank()}
    used = set()
    for d in clubs:
        ids = list(d["lineup"])
        if len(ids) != SIZE or used & set(ids) or len(set(ids)) != SIZE:
            raise ValueError("every club needs 5 players of its own")
        used |= set(ids)
    for pid in list(used) + list(free):
        c["players"][pid] = _new_player(info.get(pid, {}), priors.get(pid))
    for d in clubs:
        c["teams"][d["id"]] = dict(d)
        c["squads"][d["id"]] = list(d["lineup"])
        for pid in d["lineup"]:
            c["players"][pid]["club"] = d["id"]
    c["free"] = sorted(p for p in free if p not in used)
    per = per_division(len(c["players"]))
    if len(clubs) < per * len(DIVISIONS):
        raise ValueError("a coach career needs %d clubs" % (per * len(DIVISIONS)))
    worth = {t: squad_worth(c, t) for t in c["teams"]}
    ranked = sorted(worth, key=lambda t: (-worth[t], t))[:per * len(DIVISIONS)]
    for t in [t for t in c["teams"] if t not in ranked]:            # clubs beyond the world: their players are free agents
        for pid in c["squads"].pop(t):
            c["players"][pid]["club"] = ""
            c["free"].append(pid)
        del c["teams"][t]
    c["divisions"] = [ranked[d * per:(d + 1) * per] for d in range(len(DIVISIONS))]
    for d, ids in enumerate(c["divisions"]):
        for t in ids:
            c["money"][t] = START_MONEY[d]
    bottom = c["divisions"][-1][-3:]
    c["club"] = bottom[_rng(c, "club").randrange(len(bottom))]
    c["money"][c["club"]] = YOUR_MONEY
    for t in c["teams"]:
        _ai_lineup(c, t)
    c["rounds"] = cr.season_rounds(c)
    c["target"] = make_target(c)
    return c


def _blank():
    return {"w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0}


def squad_worth(c, team):
    """What a club's best five are worth (the board's yardstick and the order of the divisions at the start)."""
    return sum(sorted((c["players"][p]["value"] for p in c["squads"][team]), reverse=True)[:SIZE])


def _best(c, team, n=SIZE):
    return sorted(c["squads"][team], key=lambda p: (-form(c["players"][p]), p))[:n]


def _ai_lineup(c, team):
    c["teams"][team]["lineup"] = _best(c, team)


def _fix_lineup(c, team):
    """Your line-up after a player left: the ones still here, the best of the rest after them."""
    lu = [p for p in c["teams"][team]["lineup"] if p in c["squads"][team]]
    lu += [p for p in _best(c, team, SQUAD_MAX) if p not in lu]
    c["teams"][team]["lineup"] = lu[:SIZE]


# ------------------------------------------------------------------ queries

def my_fixture(c):
    if c["season_over"] or c["retired"] or c["sacked"]:
        return None
    for i, f in enumerate(current_round(c)["fixtures"]):
        if not f["played"] and c["club"] in (f["home"], f["away"]):
            return i
    return None


def setup_for(c, i):
    """The match setup of fixture i (web/backend/api.py config): both clubs as team dicts with their starting 5; nobody controls
    anybody (you watch)."""
    f = current_round(c)["fixtures"][i]
    return {"home": dict(c["teams"][f["home"]]), "away": dict(c["teams"][f["away"]]), "pitch": c["pitch"], "size": SIZE,
            "duration": c["duration"], "seed": (c["seed"] * 7919 + c["season"] * 1009 + c["round_index"] * 37 + i) % 2147483647,
            "allow_draw": True, "control": "none"}


def ask(c, pid):
    """What a player's club wants for him: more for one of its best five. A free agent costs nothing."""
    pl = c["players"][pid]
    if not pl["club"]:
        return 0
    star = pid in sorted(c["squads"][pl["club"]], key=lambda p: -c["players"][p]["value"])[:SIZE]
    return _round_money(pl["value"] * (ASK_STAR if star else ASK_OTHER))


def make_target(c):
    """The board's target for the season, from your squad's worth among the clubs of your division: {"text", "pos"} (finish at
    pos or better)."""
    div = division_of(c, c["club"])
    ids = c["divisions"][div]
    rank = sorted(ids, key=lambda t: -squad_worth(c, t)).index(c["club"])
    per = len(ids)
    if rank < UP:
        return {"pos": UP, "text": "Promotion" if div > 0 else "Finish in the top %d" % UP}
    if rank < per // 2:
        return {"pos": per // 2, "text": "Finish in the top half"}
    if rank < per - UP or div < len(DIVISIONS) - 1:
        return {"pos": per - UP, "text": "Avoid relegation" if div < len(DIVISIONS) - 1 else "Stay off the bottom %d" % UP}
    return {"pos": per - 1, "text": "Don't finish last"}          # one of the poorest squads of the bottom division


def _expected(c, home, away):
    """Expected points of `home` against `away` from the forms of the two starting fives (and a little home advantage)."""
    fa = sum(form(c["players"][p]) for p in c["teams"][home]["lineup"]) / SIZE
    fb = sum(form(c["players"][p]) for p in c["teams"][away]["lineup"]) / SIZE
    pa = 1.0 / (1.0 + math.exp(-(1.5 * (fa - fb) + 0.1)))
    return 0.4 + 2.2 * pa


def view(c):
    """Everything the coach pages show that the career does not hold as it is."""
    div = division_of(c, c["club"])
    t, nxt = title(c["points"], TITLES)
    players = {pid: {"form": round(form(pl), 2), "ask": ask(c, pid), "div": division_of(c, pl["club"]) if pl["club"] else None,
                     "avg": round(pl["season"]["rating_sum"] / pl["season"]["apps"], 2) if pl["season"]["apps"] else None}
               for pid, pl in c["players"].items()}
    squad = sorted(c["squads"].get(c["club"], []), key=lambda p: -c["players"][p]["value"])
    return {"round_name": current_round(c)["name"], "round_index": c["round_index"], "rounds": len(c["rounds"]), "my_fixture": my_fixture(c),
            "pending": len(pending(c)), "division": div, "division_name": DIVISIONS[div], "divisions": DIVISIONS,
            "tables": [standings(c, d) for d in range(len(c["divisions"]))], "up": UP, "scorers": top_scorers(c, div),
            "title": t, "next_title": nxt, "titles": TITLES, "players": players, "squad": squad,
            "money": c["money"].get(c["club"], 0), "worth": squad_worth(c, c["club"]),
            "wages": sum(c["players"][p]["wage"] for p in squad), "wage_rate": WAGE_RATE, "squad_min": SQUAD_MIN, "squad_max": SQUAD_MAX,
            "can_buy": bool(c["window"]) and not c["retired"] and not c["sacked"]}


# ------------------------------------------------------------------ updates

def _ledger(c, what, amount):
    c["ledger"].append({"season": c["season"], "round": c["round_index"] + 1, "what": what, "amount": int(amount)})
    del c["ledger"][:-80]


def _pay(c, team, amount, what=""):
    c["money"][team] = int(c["money"].get(team, 0) + amount)
    if team == c["club"] and what and amount:
        _ledger(c, what, amount)


def record(c, i, res):
    """Stores the result of fixture i of the current matchday (a match result of the core): the table, every player's rating and
    statistics, both clubs' match money, and for your club the board, your reputation and your points."""
    f = store_result(c, i, res)
    for p in res.get("players", []):
        pl = c["players"].get(p["id"])
        if pl is None:
            continue
        side = int(p["team"])
        gf, ga = (f["hg"], f["ag"]) if side == 0 else (f["ag"], f["hg"])
        r = match_rating(p, gf, ga)
        pl["r"] = (pl["r"] + [[r, f["div"]]])[-FORM_N * 2:]
        for row in (pl["season"], pl["total"]):
            row["apps"] += 1
            row["goals"] += int(p.get("goals", 0))
            row["assists"] += int(p.get("assists", 0))
        pl["season"]["rating_sum"] += r
    tv = TV[f["div"]]
    for side, team in enumerate((f["home"], f["away"])):
        gf, ga = (f["hg"], f["ag"]) if side == 0 else (f["ag"], f["hg"])
        _pay(c, team, tv, "TV money")
        bonus = tv * (WIN_BONUS if gf > ga else DRAW_BONUS if gf == ga else 0)
        if bonus:
            _pay(c, team, bonus, "Win bonus" if gf > ga else "Draw bonus")
    if c["club"] in (f["home"], f["away"]):
        side = 0 if f["home"] == c["club"] else 1
        opp = f["away"] if side == 0 else f["home"]
        gf, ga = (f["hg"], f["ag"]) if side == 0 else (f["ag"], f["hg"])
        pts = 3 if gf > ga else 1 if gf == ga else 0
        exp = _expected(c, c["club"], opp) if side == 0 else 3.0 - _expected(c, opp, c["club"])
        div = f["div"]
        c["confidence"] = max(0.0, min(100.0, c["confidence"] + 5.0 * (pts - exp)))
        c["rep"] = max(0.0, min(100.0, c["rep"] + (pts - exp) * (1.6 - 0.3 * div)))
        c["points"] += (4 - div) if pts == 3 else (2 - div // 2) if pts == 1 else 0
        me = c["me"]
        me["w" if pts == 3 else "d" if pts == 1 else "l"] += 1
        me["gf"] += gf
        me["ga"] += ga
        mine = [p for p in res.get("players", []) if int(p["team"]) == side and p["id"] in c["players"]]
        star = max(mine, key=lambda p: (match_rating(p, gf, ga), p.get("goals", 0)), default=None)
        c["log"].append({"round": c["round_index"] + 1, "opp": opp, "home": side == 0, "gf": gf, "ga": ga, "exp": round(exp, 2),
                         "star": star["id"] if star else "", "star_rating": match_rating(star, gf, ga) if star else None,
                         "watched": bool(res.get("live"))})
    return c


def finish_round(c):
    """After every match of the matchday: wages, new values, line-ups; then the next matchday, the mid-season window or the end
    of the season. A board out of confidence sacks you."""
    if c["season_over"] or pending(c):
        return c
    n = len(c["rounds"])
    for team, squad in c["squads"].items():
        wages = sum(c["players"][p]["wage"] for p in squad) / n
        _pay(c, team, -wages, "Wages")
    for pl in c["players"].values():
        pl["value"] = value_of(pl)
        pl["trend"] = (pl["trend"] + [pl["value"]])[-30:]
    for team in c["teams"]:
        if team != c["club"]:
            _ai_lineup(c, team)
    _fix_lineup(c, c["club"])
    if c["money"][c["club"]] < 0:
        c["confidence"] = max(0.0, c["confidence"] - 8.0)
    if c["window"] == "mid":                                  # the window closes when the next matchday is played
        _close_window(c)
    if c["confidence"] <= 0 and not c["sacked"] and (c["season"] > 1 or c["round_index"] >= 2):   # never in your first three matches
        sack(c)
    if c["round_index"] + 1 < n:
        c["round_index"] += 1
        if c["round_index"] == n // 2:
            _open_window(c, "mid")
        return c
    return end_season(c)


def end_season(c):
    """Prize money, champions, promotion and relegation (for next season), the board's verdict, your trophies and the season's
    line in your history; the end-of-season window opens."""
    div = division_of(c, c["club"])
    tables, new, moved = cr.promote_relegate(c)
    for d, table in enumerate(tables):
        for k, row in enumerate(table):
            prize = PRIZE[d] * (len(table) - k)
            _pay(c, row["id"], prize, "Prize money (%s)" % _ordinal(k + 1))
            if moved.get(row["id"]) == "promoted":
                _pay(c, row["id"], PROMOTION_BONUS[d], "Promotion bonus")
    pos = next(k for k, r in enumerate(tables[div]) if r["id"] == c["club"]) + 1
    tgt = c["target"] or make_target(c)
    hit = pos <= tgt["pos"]
    awards = []
    if pos == 1:
        awards.append("%s champions" % DIVISIONS[div])
        c["points"] += cr.TITLE_POINTS[div]
        c["rep"] += 6 - div
    if moved.get(c["club"]) == "promoted":
        awards.append("Promoted")
        c["points"] += 10
        c["rep"] += 3
    if hit:
        c["points"] += 5
        c["rep"] += 2
        c["confidence"] = min(100.0, c["confidence"] + 20.0 + 5.0 * (tgt["pos"] - pos))
    else:
        c["confidence"] = max(0.0, c["confidence"] - 15.0 - 6.0 * (pos - tgt["pos"]))
        c["rep"] -= 3
    deal = best_deal(c)
    if deal and deal["gain"] > 0:
        awards.append("Deal of the season: %s" % deal["name"])
        c["points"] += 5
    c["rep"] = max(0.0, min(100.0, c["rep"]))
    for a in awards:
        c["trophies"].append({"season": c["season"], "what": a, "club": c["club"]})
    me = c["me"]
    sq = [p for p in c["squads"][c["club"]] if c["players"][p]["season"]["apps"]]
    best = max(sq, key=lambda p: c["players"][p]["season"]["rating_sum"] / c["players"][p]["season"]["apps"], default="")
    c["history"].append({"season": c["season"], "club": c["club"], "div": div, "pos": pos, "w": me["w"], "d": me["d"], "l": me["l"],
                         "gf": me["gf"], "ga": me["ga"], "target": tgt["text"], "hit": hit, "money": c["money"][c["club"]],
                         "worth": squad_worth(c, c["club"]), "best": best, "note": moved.get(c["club"], ""), "awards": awards})
    c["ends"] = {"tables": tables, "champions": [t[0]["id"] for t in tables], "moved": moved, "pos": pos, "div": div, "hit": hit,
                 "target": tgt["text"], "deal": deal}
    c["next_divisions"] = new
    c["season_over"] = True
    if c["confidence"] <= 0 and not c["sacked"]:
        sack(c)
    _open_window(c, "end")
    return c


def _ordinal(n):
    return "%d%s" % (n, "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def best_deal(c):
    """The player you signed this season whose value rose the most since: {"player", "name", "paid", "now", "gain"} or None."""
    rows = [(pid, pl) for pid, pl in c["players"].items() if pl["club"] == c["club"] and pl["signed"] == c["season"] and pl["paid"] is not None]
    if not rows:
        return None
    pid, pl = max(rows, key=lambda x: x[1]["value"] - x[1]["paid"])
    return {"player": pid, "name": pl["name"], "paid": pl["paid"], "now": pl["value"], "gain": pl["value"] - pl["paid"]}


# ------------------------------------------------------------------ the transfer market

def _move(c, pid, to, fee, note=""):
    """Moves a player to club `to` ("" = the free agents) for `fee` (paid by `to` to his club); his wage is set from his value."""
    pl = c["players"][pid]
    frm = pl["club"]
    if frm:
        c["squads"][frm].remove(pid)
        _pay(c, frm, fee, "Sold %s" % pl["name"] if fee else "")
    else:
        c["free"].remove(pid)
    if to:
        c["squads"][to].append(pid)
        _pay(c, to, -fee, "Bought %s" % pl["name"] if fee else "")
    else:
        c["free"].append(pid)
        c["free"].sort()
    pl["club"] = to
    pl["wage"] = int(pl["value"] * WAGE_RATE)
    if to == c["club"]:
        pl["paid"], pl["signed"] = int(fee), c["season"]
    elif frm == c["club"]:
        pl["paid"], pl["signed"] = None, None
    c["transfers"].append({"season": c["season"], "round": c["round_index"] + 1, "player": pid, "name": pl["name"], "from": frm, "to": to,
                           "fee": int(fee), "note": note})
    del c["transfers"][:-120]
    for t in (frm, to):
        if t and t in c["teams"]:
            (_fix_lineup if t == c["club"] else _ai_lineup)(c, t)


def _best_free(c):
    return max(c["free"], key=lambda p: (c["players"][p]["value"], p), default=None)


def _replace(c, team):
    """A club below 5 players signs the best free agent; False when there is none."""
    while len(c["squads"][team]) < SQUAD_MIN:
        pid = _best_free(c)
        if pid is None:
            return False
        _move(c, pid, team, 0, "free agent")
    return True


def _need_open(c):
    if c["retired"] or c["sacked"]:
        raise ValueError("you have no club")
    if not c["window"]:
        raise ValueError("the transfer window is closed")


def bid(c, pid, amount, swap=None):
    """Your bid of `amount` (and optionally one of your players, counted at his value) for player `pid`. His club accepts when
    the bid reaches its asking price times a threshold you do not see; a refused bid may be raised once per window. The answer is
    in c["last"] ({"ok", "text"})."""
    _need_open(c)
    pl = c["players"].get(pid)
    me = c["club"]
    if pl is None or not pl["club"] or pl["club"] == me:
        raise ValueError("bid for a player of another club")
    seller = pl["club"]
    amount = max(0, int(amount))
    if swap is not None and swap not in c["squads"][me]:
        raise ValueError("you can only offer a player of yours")
    if len(c["squads"][me]) + 1 - (1 if swap else 0) > SQUAD_MAX:
        raise ValueError("your squad is full (%d players): release or sell one first" % SQUAD_MAX)
    if amount > c["money"][me]:
        raise ValueError("you cannot afford %d" % amount)
    tries = c["tries"].get(pid, 0)
    if tries >= RAISES:
        raise ValueError("%s's club will not talk to you again before the next window" % pl["name"])
    if not swap and len(c["squads"][seller]) <= SQUAD_MIN and not c["free"]:
        raise ValueError("%s's club has no one to replace him" % pl["name"])
    offered = amount + (c["players"][swap]["value"] if swap else 0)
    need = ask(c, pid) * _rng(c, "threshold", c["season"], c["window"], pid).uniform(0.85, 1.05)
    c["tries"][pid] = tries + 1
    if offered < need:
        c["last"] = {"ok": False, "player": pid, "text": "%s turned down your offer for %s.%s" % (
            c["teams"][seller]["name"], pl["name"], " You can raise it once." if tries + 1 < RAISES else " They will not talk again this window.")}
        return c
    if swap:
        _move(c, swap, seller, 0, "part-exchange")
    _move(c, pid, me, amount, "part-exchange" if swap else "")
    _replace(c, seller)
    if len(c["squads"][seller]) > AI_MAX:
        _move(c, _best(c, seller, SQUAD_MAX)[-1], "", 0, "released")
    c["last"] = {"ok": True, "player": pid, "text": "%s joins you from %s." % (pl["name"], c["teams"][seller]["name"])}
    return c


def sign_free(c, pid):
    """Signs a free agent (any time: no fee, his wage only)."""
    if c["retired"] or c["sacked"]:
        raise ValueError("you have no club")
    if pid not in c["free"]:
        raise ValueError("%s is not a free agent" % pid)
    if len(c["squads"][c["club"]]) >= SQUAD_MAX:
        raise ValueError("your squad is full (%d players)" % SQUAD_MAX)
    _move(c, pid, c["club"], 0, "free agent")
    c["last"] = {"ok": True, "player": pid, "text": "%s signs as a free agent." % c["players"][pid]["name"]}
    return c


def release(c, pid):
    """Lets one of your players go to the free agents (no fee either way)."""
    if c["retired"] or c["sacked"]:
        raise ValueError("you have no club")
    if pid not in c["squads"][c["club"]]:
        raise ValueError("%s is not in your squad" % pid)
    if len(c["squads"][c["club"]]) <= SQUAD_MIN:
        raise ValueError("you need at least %d players" % SQUAD_MIN)
    _move(c, pid, "", 0, "released")
    c["bids"] = [b for b in c["bids"] if b["player"] != pid]
    c["last"] = {"ok": True, "player": pid, "text": "%s is a free agent now." % c["players"][pid]["name"]}
    return c


def set_lineup(c, ids):
    """Your starting 5: five different players of your squad."""
    ids = [str(x) for x in ids]
    if len(ids) != SIZE or len(set(ids)) != SIZE or any(p not in c["squads"][c["club"]] for p in ids):
        raise ValueError("pick %d different players of your squad" % SIZE)
    c["teams"][c["club"]]["lineup"] = ids
    return c


def accept_bid(c, bid_id):
    """Sells your player to the club that bid for him."""
    _need_open(c)
    b = next((x for x in c["bids"] if x["id"] == bid_id), None)
    if b is None:
        raise ValueError("no such bid")
    if len(c["squads"][c["club"]]) <= SQUAD_MIN:
        raise ValueError("you need at least %d players: sign a free agent first" % SQUAD_MIN)
    buyer = b["club"]
    if len(c["squads"][buyer]) >= AI_MAX:
        _move(c, _best(c, buyer, SQUAD_MAX)[-1], "", 0, "released")
    _move(c, b["player"], buyer, b["amount"])
    c["bids"] = [x for x in c["bids"] if x["player"] != b["player"]]
    c["last"] = {"ok": True, "player": b["player"], "text": "%s leaves for %s." % (c["players"][b["player"]]["name"], c["teams"][buyer]["name"])}
    return c


def decline_bids(c, pid=None):
    c["bids"] = [b for b in c["bids"] if pid is not None and b["player"] != pid]
    return c


def _divs(c):
    return c.get("next_divisions") if c["season_over"] and c.get("next_divisions") else c["divisions"]


def _open_window(c, which):
    c["window"], c["tries"], c["last"] = which, {}, None
    ai_market(c)
    c["bids"] = make_bids(c)


def _close_window(c):
    c["window"], c["bids"], c["tries"] = "", [], {}


def make_bids(c):
    """0-3 bids for your players in form, from clubs of your division or above that can pay (value x 1.0-1.4)."""
    if c["retired"] or c["sacked"]:
        return []
    rng = _rng(c, "bids", c["season"], c["window"])
    divs = _divs(c)
    mine = division_of(c, c["club"])
    clubs = [t for d in range(len(divs)) if d <= mine for t in divs[d] if t != c["club"]]
    hot = sorted(c["squads"][c["club"]], key=lambda p: -form(c["players"][p]))
    hot = [p for p in hot if form(c["players"][p]) >= 6.4][:3]
    out = []
    for pid in hot:
        if rng.random() > 0.7 or not clubs:
            continue
        amount = _round_money(c["players"][pid]["value"] * rng.uniform(1.0, 1.4))
        rich = [t for t in clubs if c["money"][t] >= amount]
        if rich:
            out.append({"id": "%d-%s-%d" % (c["season"], c["window"], len(out)), "club": rng.choice(rich), "player": pid, "amount": amount})
    return out


def ai_market(c):
    """The other clubs trade: some buy an in-form player from a club below them (or the same division) at his asking price, the
    seller signs a free agent if it has to; squads over 6 release their weakest."""
    rng = _rng(c, "market", c["season"], c["window"])
    divs = _divs(c)
    where = {t: d for d, ids in enumerate(divs) for t in ids}
    buyers = [t for t in sorted(c["teams"]) if t != c["club"]]
    rng.shuffle(buyers)
    moved = {x["player"] for x in c["transfers"] if x["season"] == c["season"] and x["round"] == c["round_index"] + 1}   # one move a window
    for buyer in buyers[:max(1, len(buyers) // 3)]:
        weakest = min(form(c["players"][p]) for p in c["teams"][buyer]["lineup"])
        cands = [pid for pid, pl in c["players"].items() if pl["club"] and pl["club"] not in (buyer, c["club"]) and pid not in moved
                 and where.get(pl["club"], 9) >= where[buyer] and form(pl) > weakest + 0.2 and ask(c, pid) <= 0.8 * c["money"][buyer]
                 and (len(c["squads"][pl["club"]]) > SQUAD_MIN or c["free"])]
        if not cands:
            continue
        pid = max(cands, key=lambda p: (form(c["players"][p]) + rng.random() * 0.3, p))
        moved.add(pid)
        seller = c["players"][pid]["club"]
        _move(c, pid, buyer, ask(c, pid))
        _replace(c, seller)
        if len(c["squads"][buyer]) > AI_MAX:
            _move(c, _best(c, buyer, SQUAD_MAX)[-1], "", 0, "released")
    return c


# ------------------------------------------------------------------ the board, seasons

def sack(c):
    """The board has had enough: you leave the club; clubs your reputation reaches may offer you a job (none: the career ends)."""
    c["sacked"] = True
    c["trophies"].append({"season": c["season"], "what": "Sacked", "club": c["club"]})
    rng = _rng(c, "jobs", c["season"], c["round_index"])
    n = 3 if c["rep"] >= 50 else 2 if c["rep"] >= 20 else 1
    c["jobs"] = [{"club": t, "div": d} for d, t in cr.reach_pool(_divs(c), c["rep"] * 0.8, c["club"], rng)[:n]]
    c["bids"] = []
    if not c["jobs"]:
        c["retired"] = True
    return c


def accept_job(c, club):
    """Takes the job at `club` (one of the offers after a sacking): its squad, its money, a fresh board."""
    if not c["sacked"] or not any(j["club"] == club for j in c["jobs"]):
        raise ValueError("no job offer from %s" % club)
    c["club"], c["sacked"], c["jobs"], c["confidence"] = club, False, [], 55.0
    c["me"] = _blank()
    c["target"] = make_target(c) if not c["season_over"] else None
    _fix_lineup(c, club)
    return c


def next_season(c):
    """The new season: the divisions after promotion and relegation, new fixtures, wages renewed from today's values, a new
    target from the board."""
    if not c["season_over"]:
        raise ValueError("the season is not over")
    if c["sacked"]:
        raise ValueError("take a job first")
    c["divisions"] = c.pop("next_divisions")
    c["season"] += 1
    c["round_index"] = 0
    c["season_over"] = False
    _close_window(c)
    for pl in c["players"].values():
        pl["season"] = {"apps": 0, "goals": 0, "assists": 0, "rating_sum": 0.0}
        if pl["club"]:
            pl["wage"] = int(pl["value"] * WAGE_RATE)
    c["me"], c["log"], c["scorers"], c["ends"] = _blank(), [], {}, None
    c["rounds"] = cr.season_rounds(c)
    c["target"] = make_target(c)
    return c


def retire(c):
    c["retired"] = True
    c["bids"], c["jobs"], c["window"] = [], [], ""
    return c
