"""The rating model, per team size. Two ratings that never mix:

  player Elo  from pickup matches only (random players in random sides, elo/schedule.py pickup_batch). A pickup side is an
              ad-hoc group, not a rated team, so its expected result uses the mean of its players' strengths:
              P(A wins) = logistic(mean theta_A - mean theta_B), a draw counts half. A win lifts everyone on the winning side,
              a surprise lifts them more. Pinned: the average rule-based player of the size is BASE (1500).
  team Elo    every team is one rating of its own, from team-vs-team matches only: P(A beats B) = logistic(theta_A - theta_B).
              Its players' ratings do not enter it. Pinned: the average team made only of rule-based players is BASE.

Both are maximum a posteriori fits with a Gaussian prior (PRIOR_SD) by Newton's method over all results at once (the order of
the matches does not matter: the order-free form of match-by-match Elo updates), refitted after every round; the covariance of
the fit gives every rating's interval, relative to the pinned average (adding entries does not move the scale).

  goals       a Poisson model of the goals with an attack and a defence strength per player (a side's are the mean of its
              players') or per team: the goals scored and conceded per 90 s match against the average opponent, adjusted for
              who was met (`agf`, `aga`). For a player: a side of it and average players against a side of average players.

A fit takes results summed per pairing (elo/db.py), and its design is sparse (a row touches the 2N players of one match), so
it stays fast with many players and many matches."""
import math

import numpy as np

from . import BASE, GOAL_PRIOR_SD, K, PLACEMENT, PLAYER_CI, PRIOR_SD

CHUNK = 20000                      # rows per block of the Hessian (keeps memory flat with many pickups)


# ---------------------------------------------------------------- sparse Newton fits


def _eta(idx, coef, th):
    return (coef * th[idx]).sum(1) if len(idx) else np.zeros(0)


def _grad(idx, coef, r, P):
    if not len(idx):
        return np.zeros(P)
    return np.bincount(idx.ravel(), weights=(coef * r[:, None]).ravel(), minlength=P)


def _hess(idx, coef, w, P):
    """X^T diag(w) X of the sparse design (idx, coef)."""
    H = np.zeros(P * P)
    for s in range(0, len(idx), CHUNK):
        i, c, ww = idx[s:s + CHUNK], coef[s:s + CHUNK], w[s:s + CHUNK]
        flat = (i[:, :, None] * P + i[:, None, :]).ravel()
        H += np.bincount(flat, weights=(c[:, :, None] * c[:, None, :] * ww[:, None, None]).ravel(), minlength=P * P)
    return H.reshape(P, P)


def fit_logistic(P, idx, coef, n, score, prec, iters=60):
    """MAP of theta (P strengths) with logit P(row's first side wins) = X theta, `score` = wins + draws / 2 out of `n` per row,
    prior precision `prec`. Returns (theta, covariance)."""
    th = np.zeros(P)
    H = -np.diag(prec)
    if len(idx):
        for _ in range(iters):
            p = 1.0 / (1.0 + np.exp(-_eta(idx, coef, th)))
            g = _grad(idx, coef, score - n * p, P) - prec * th
            H = -_hess(idx, coef, n * p * (1 - p), P) - np.diag(prec)
            step = np.linalg.solve(H, g)
            th -= step
            if np.max(np.abs(step)) < 1e-9:
                break
    return th, np.linalg.inv(-H)


def fit_poisson(P, idx, coef, ex, y, prec, th0, iters=60):
    """MAP of theta with y ~ Poisson(ex * exp(X theta)) per row. Returns (theta, covariance)."""
    th = np.array(th0, dtype=float)
    H = -np.diag(prec) - 1e-9 * np.eye(P)
    for _ in range(iters if len(idx) else 0):
        lam = ex * np.exp(_eta(idx, coef, th))
        g = _grad(idx, coef, y - lam, P) - prec * th
        H = -_hess(idx, coef, lam, P) - np.diag(prec) - 1e-9 * np.eye(P)
        step = np.linalg.solve(H, g)
        th -= step
        if np.max(np.abs(step)) < 1e-9:
            break
    return th, np.linalg.inv(-H)


# ---------------------------------------------------------------- which results count


def split_side(s):
    return s.split(",") if s else []


def valid_groups(ros, size, pairs):
    """Team results that still count: both teams exist, play this size and are in the file version the games were played with.
    Two teams or two squads (a squad never counts against a team: separate scales, elo/roster.py)."""
    out = []
    for g in pairs:
        ea, eb = ros.entries.get(g["a"]), ros.entries.get(g["b"])
        if ea is None or eb is None or ea.kind != eb.kind or ea.kind not in ("team", "squad") or ea.sha != g["a_sha"] or eb.sha != g["b_sha"]:
            continue
        if size in ea.sizes() and size in eb.sizes():
            out.append(g)
    return out


def valid_pickups(ros, size, pairs):
    """Pickup results that still count: every player of both sides exists, plays this size and is in the file version the game
    was played with. Adds `A` and `B` (the player entry ids of each side) to every group."""
    out = []
    for g in pairs:
        a, b = split_side(g["a"]), split_side(g["b"])
        sa, sb = split_side(g["a_sha"]), split_side(g["b_sha"])
        if len(a) != size or len(b) != size or len(sa) != size or len(sb) != size:
            continue
        ok = True
        for pid, sha in zip(a + b, sa + sb):
            e = ros.entries.get("player:" + pid)
            if e is None or e.sha != sha or size not in e.sizes():
                ok = False
                break
        if ok:
            out.append({**g, "A": ["player:" + p for p in a], "B": ["player:" + p for p in b]})
    return out


# ---------------------------------------------------------------- ratings


def _sides(groups, ix, size, teams):
    """The design of the groups: (idx, coef) with a row per group, side A +1/N, side B -1/N (teams: one member each, weight 1)."""
    if teams:
        idx = np.array([[ix[g["a"]], ix[g["b"]]] for g in groups], dtype=int).reshape(-1, 2)
        coef = np.tile([1.0, -1.0], (len(groups), 1))
    else:
        idx = np.array([[ix[i] for i in g["A"]] + [ix[i] for i in g["B"]] for g in groups], dtype=int).reshape(-1, 2 * size)
        coef = np.tile([1.0 / size] * size + [-1.0 / size] * size, (len(groups), 1))
    return idx, coef


def _members(g, teams):
    return ([g["a"]], [g["b"]]) if teams else (g["A"], g["B"])


def _record(ids, groups, teams):
    rec = {i: {"games": 0, "w": 0, "d": 0, "l": 0, "gf": 0, "ga": 0} for i in ids}
    for g in groups:
        n, w, d = g["n"], int(g["w"] or 0), int(g["d"] or 0)
        A, B = _members(g, teams)
        for side, w_, l_, gf, ga in ((A, w, n - w - d, g["ga"], g["gb"]), (B, n - w - d, w, g["gb"], g["ga"])):
            for me in side:
                r = rec[me]
                r["games"] += n
                r["w"] += w_
                r["d"] += d
                r["l"] += l_
                r["gf"] += gf
                r["ga"] += ga
    return rec


def _fit(ents, size, groups, teams):
    ids = list(ents)
    ix = {k: j for j, k in enumerate(ids)}
    P = len(ids)
    prec = np.full(P, (K / PRIOR_SD) ** 2)
    idx, coef = _sides(groups, ix, size, teams)
    n = np.array([g["n"] for g in groups], dtype=float)
    S = np.array([g["score"] for g in groups], dtype=float)
    th, C = fit_logistic(P, idx, coef, n, S, prec)
    ref_ids = [i for i in ids if ents[i].sub == "rules"] or ids
    r = np.zeros(P)
    for i in ref_ids:
        r[ix[i]] = 1.0 / len(ref_ids)
    rec = _record(ids, groups, teams)
    out = {}
    for i in ids:
        l = -r.copy()
        l[ix[i]] += 1.0                                # the rating relative to the pinned average
        elo = BASE + K * float(l @ th)
        se = K * math.sqrt(max(float(l @ C @ l), 0.0))
        placed = rec[i]["games"] >= PLACEMENT if teams else 1.96 * se <= PLAYER_CI
        out[i] = {"elo": elo, "se": se, "lo": elo - 1.96 * se, "hi": elo + 1.96 * se, **rec[i], "placed": placed}
    return out


def fit_players(ros, size, pickups):
    """{player entry id: {elo, se, lo, hi, games, w, d, l, gf, ga, placed}} for every player that can play `size`, from the
    valid pickups of the size (valid_pickups). `placed` = the 95% interval is within PLAYER_CI."""
    return _fit(ros.players_at(size), size, pickups, teams=False)


def fit_teams(ros, size, groups):
    """{team entry id: {elo, se, lo, hi, games, w, d, l, gf, ga, placed}} for every team that can play `size`, from team-vs-team
    results only (valid_groups). `placed` = at least PLACEMENT games."""
    return _fit(ros.teams_at(size), size, [g for g in groups if g["a"] in ros.entries and ros.entries[g["a"]].kind == "team"], teams=True)


def fit_squads(ros, size, groups):
    """{squad entry id: rating} for every player's squad that can play `size`, from squad-vs-squad results only (valid_groups),
    pinned so that the average squad of a rule-based player is BASE. `placed` = at least PLACEMENT games."""
    return _fit(ros.squads_at(size), size, [g for g in groups if g["a"] in ros.entries and ros.entries[g["a"]].squad], teams=True)


# ---------------------------------------------------------------- goals


def goal_model(ids, size, groups, teams):
    """Attack and defence strength of every id (players: a side's are the mean of its players'; teams: their own), MAP with
    N(0, GOAL_PRIOR_SD) priors: goals of side A ~ Poisson(exp(mu + att_A - def_B)). Returns {"mu", "att": {id: (value, se)},
    "def": ..., "ref": ids that have played, "cov", "ix", "n", "w" (a member's weight in its side)}."""
    ids = list(ids)
    ix = {k: i for i, k in enumerate(ids)}
    n = len(ids)
    P = 2 * n + 1
    w = 1.0 if teams else 1.0 / size
    rows_i, rows_c, y, ex = [], [], [], []
    played = set()
    for g in groups:
        A, B = _members(g, teams)
        played.update(A)
        played.update(B)
        for att, dfn, goals in ((A, B, g["ga"]), (B, A, g["gb"])):
            rows_i.append([0] + [1 + ix[i] for i in att] + [1 + n + ix[i] for i in dfn])
            rows_c.append([1.0] + [w] * len(att) + [-w] * len(dfn))
            y.append(goals)
            ex.append(g["n"])
    m = 1 + 2 * (1 if teams else size)
    idx = np.array(rows_i, dtype=int).reshape(-1, m)
    coef = np.array(rows_c, dtype=float).reshape(-1, m)
    y, ex = np.array(y, dtype=float), np.array(ex, dtype=float)
    th0 = np.zeros(P)
    th0[0] = math.log(max(y.sum() / ex.sum(), 1e-3)) if len(y) else 0.0
    prec = np.r_[0.0, np.full(2 * n, 1.0 / GOAL_PRIOR_SD ** 2)]
    th, cov = fit_poisson(P, idx, coef, ex, y, prec, th0)
    se = np.sqrt(np.maximum(np.diag(cov), 0.0))
    return {"mu": float(th[0]), "att": {k: (float(th[1 + i]), float(se[1 + i])) for k, i in ix.items()},
            "def": {k: (float(th[1 + n + i]), float(se[1 + n + i])) for k, i in ix.items()}, "ref": sorted(played), "cov": cov,
            "ix": ix, "n": n, "w": w}


def adjusted_goals(gm, att, deff, skip=None, w=None):
    """Goals scored and conceded per match against the average opponent (the mean over the ids that have played): {gf, ga,
    gf_se, ga_se}. att / deff = (value, se). w = the member's weight in its side (gm["w"] by default): 1 for a team (its goals
    against each opponent, averaged), 1/N for a player (a side of it and N-1 average players against a side of average players)."""
    w = gm.get("w", 1.0) if w is None else w
    opp = [k for k in gm["ref"] if k != skip] or gm["ref"]
    if not opp:
        return {"gf": None, "ga": None, "gf_se": None, "ga_se": None}
    if w >= 1.0:
        gf = sum(math.exp(gm["mu"] + att[0] - gm["def"][j][0]) for j in opp) / len(opp)
        ga = sum(math.exp(gm["mu"] + gm["att"][j][0] - deff[0]) for j in opp) / len(opp)
    else:
        ma = sum(gm["att"][j][0] for j in opp) / len(opp)
        md = sum(gm["def"][j][0] for j in opp) / len(opp)
        gf = math.exp(gm["mu"] + w * att[0] + (1 - w) * ma - md)
        ga = math.exp(gm["mu"] + ma - w * deff[0] - (1 - w) * md)
    return {"gf": gf, "ga": ga, "gf_se": gf * w * att[1], "ga_se": ga * w * deff[1]}   # the entry's own uncertainty only


def _goal_se(gm, k, opp):
    """se of an entry's adjusted goals from the full covariance of the fit (mu, attacks and defences are estimated together)."""
    n, ix, cov, w = gm["n"], gm["ix"], gm["cov"], gm["w"]
    i = ix[k]
    gf_g, ga_g = np.zeros(2 * n + 1), np.zeros(2 * n + 1)
    if w >= 1.0:
        for j in opp:
            e = math.exp(gm["mu"] + gm["att"][k][0] - gm["def"][j][0]) / len(opp)
            gf_g[0] += e
            gf_g[1 + i] += e
            gf_g[1 + n + ix[j]] -= e
            e = math.exp(gm["mu"] + gm["att"][j][0] - gm["def"][k][0]) / len(opp)
            ga_g[0] += e
            ga_g[1 + ix[j]] += e
            ga_g[1 + n + i] -= e
    else:
        g = adjusted_goals(gm, gm["att"][k], gm["def"][k], skip=k)
        gf, ga = g["gf"], g["ga"]
        gf_g[0], ga_g[0] = gf, ga
        gf_g[1 + i] += w * gf
        ga_g[1 + n + i] -= w * ga
        for j in opp:
            gf_g[1 + ix[j]] += (1 - w) * gf / len(opp)
            gf_g[1 + n + ix[j]] -= gf / len(opp)
            ga_g[1 + ix[j]] += ga / len(opp)
            ga_g[1 + n + ix[j]] -= (1 - w) * ga / len(opp)
    return float(np.sqrt(max(gf_g @ cov @ gf_g, 0.0))), float(np.sqrt(max(ga_g @ cov @ ga_g, 0.0)))


def goal_table(gm):
    """{id: {gf, ga, gf_se, ga_se, att, def}}: every entry's opponent-adjusted goals, se from the fit's covariance."""
    out = {}
    for k in gm["att"]:
        opp = [j for j in gm["ref"] if j != k] or gm["ref"]
        g = adjusted_goals(gm, gm["att"][k], gm["def"][k], skip=k)
        if g["gf"] is not None:
            g["gf_se"], g["ga_se"] = _goal_se(gm, k, opp)
        out[k] = {**g, "att": gm["att"][k][0], "def": gm["def"][k][0]}
    return out


# ---------------------------------------------------------------- one entry against fixed others (training estimates)


def rating_with_offsets(offsets, scores, w=1.0):
    """MAP rating (Elo scale) of one unknown strength x with logit P(win) = w * x + offset_k per match (everyone else's strengths
    held fixed, on the pinned scale), the same prior as the fits. (elo, se). A player in a pickup: w = 1/N."""
    tau = PRIOR_SD / K
    th = 0.0
    h = -1.0 / tau ** 2
    for _ in range(60):
        g, h = -th / tau ** 2, -1.0 / tau ** 2
        for off, s in zip(offsets, scores):
            p = 1.0 / (1.0 + math.exp(-(w * th + off)))
            g += w * (s - p)
            h -= w * w * p * (1 - p)
        step = g / h
        th -= step
        if abs(step) < 1e-10:
            break
    return BASE + K * th, K / math.sqrt(-h)


def rating_vs_fixed(opp_elo, scores):
    """MAP rating (Elo scale) of one team against opponents whose ratings are held fixed, with the same prior. (elo, se)."""
    return rating_with_offsets([-(oe - BASE) / K for oe in opp_elo], scores, 1.0)


def strength_vs_fixed(base, y, sign, w=1.0):
    """MAP attack (sign +1: goals scored) or defence (sign -1: goals conceded) of one entry against everything else held fixed:
    y_k ~ Poisson(exp(base_k + sign * w * x)), prior N(0, GOAL_PRIOR_SD). w = its weight in its side (1/N for a player). (x, se)."""
    x = 0.0
    h = -1.0 / GOAL_PRIOR_SD ** 2
    for _ in range(60):
        lam = [math.exp(b + sign * w * x) for b in base]
        g = sign * w * sum(yy - l for yy, l in zip(y, lam)) - x / GOAL_PRIOR_SD ** 2
        h = -w * w * sum(lam) - 1.0 / GOAL_PRIOR_SD ** 2
        step = g / h
        x -= step
        if abs(step) < 1e-10:
            break
    return x, 1.0 / math.sqrt(-h)
