"""Which matches to play next, per size. Every job plays two matches (sides swapped, same seed).

Pickups (player Elo): `pickup_batch` draws 2N distinct players for every match, weighted by how uncertain their rating still is
(se squared: a new player is in most matches of the next rounds, a settled one now and then) times how near their Elo is to the
match's level (a Gaussian of NEAR_SIGMA, the cut and minimum of elo/ranked.py near_weights; since 2026-12-12, the user: a close
match tells more than a lopsided one), and splits them into two random sides. The level is the focus's (a player being placed,
a checkpoint being estimated: it is in every match), else an anchor drawn by se squared. RANDOM_SHARE of the matches ignore the
level, so the strong and the weak stay linked to the pin (the average rule player) and the scale does not drift apart.

Teams (team Elo): `choose_pairs`
  placement   a team with fewer than PLACEMENT games is paired first, with opponents spread over the ranking (a random
              quantile each time), so it lands near its place quickly
  informative then the pairs that tell the most: close ratings (p * (1 - p)), uncertain ratings, and pairs that rarely met
A team plays in at most two pairs of a round."""
from . import PLACEMENT

NEAR_SIGMA = 150.0    # Elo: how near the level the players of a pickup are drawn
RANDOM_SHARE = 0.2    # share of pickups drawn without a level (the old draw: se squared only)


def weighted_sample(ids, weight, k, rng):
    """k distinct ids drawn with probability proportional to weight (Efraimidis-Spirakis)."""
    keys = sorted(((rng.random() ** (1.0 / max(weight[i], 1e-9)), i) for i in ids), reverse=True)
    return [i for _, i in keys[:k]]


def pickup_batch(ids, rat, size, k, rng, focus=None, pool=None, level=None, sigma=NEAR_SIGMA, random_share=RANDOM_SHARE):
    """k pickups [(side A ids, side B ids)] of `size` from the players `ids` (rat: {id: {se, elo}}). focus: an id in every match
    (it need not be in ids). pool: draw the others only from these (default ids). level: the Elo the others are drawn near
    (default: the focus's rating if it has one; without a focus, an anchor drawn by se squared). Without an elo for every
    player of the pool (or with no level for a focus) the draw is by se squared only."""
    from .ranked import near_weights
    pool = [i for i in (pool or ids) if i != focus]
    weight = {i: max(rat[i]["se"] if i in rat else 400.0, 20.0) ** 2 for i in pool}
    need = 2 * size - (1 if focus else 0)
    if len(pool) < need:
        return []
    elo = {i: rat[i]["elo"] for i in pool if i in rat and rat[i].get("elo") is not None}
    near_on = sigma and len(elo) == len(pool)
    if focus and level is None and near_on and focus in rat and rat[focus].get("elo") is not None:
        level = rat[focus]["elo"]
    out = []
    for _ in range(k):
        chosen = None
        if near_on and (level is not None or not focus) and rng.random() >= random_share:
            anchor = None if focus else weighted_sample(pool, weight, 1, rng)[0]
            lv = level if focus else elo[anchor]
            keep, _ = near_weights([(i, elo[i]) for i in pool if i != anchor], lv, sigma)
            w = {i: weight[i] * nw for i, nw in keep}
            n = need - (0 if focus else 1)
            if len(w) >= n:
                chosen = weighted_sample(list(w), w, n, rng) + ([anchor] if anchor else [])
        if chosen is None:
            chosen = weighted_sample(pool, weight, need, rng)
        chosen = chosen + ([focus] if focus else [])
        rng.shuffle(chosen)
        out.append((chosen[:size], chosen[size:]))
    return out


def pair_games(groups):
    out = {}
    for g in groups:
        key = tuple(sorted((g["a"], g["b"])))
        out[key] = out.get(key, 0) + g["n"]
    return out


def choose_pairs(ids, rat, games, k, rng):
    """Up to k pairs (a, b) from the entries `ids` (rat: {id: {elo, se, games}}, games: pair_games)."""
    order = sorted(ids, key=lambda i: rat[i]["elo"])
    load, pairs = {}, []

    def add(i, j):
        pairs.append((i, j))
        load[i] = load.get(i, 0) + 1
        load[j] = load.get(j, 0) + 1

    new = sorted([i for i in ids if rat[i]["games"] < PLACEMENT], key=lambda i: (rat[i]["games"], rng.random()))
    placed = [i for i in order if rat[i]["games"] >= PLACEMENT] or order
    for i in new:
        if len(pairs) >= k:
            break
        if load.get(i, 0) >= 2:
            continue
        cands = [j for j in placed if j != i and load.get(j, 0) < 2 and games.get(tuple(sorted((i, j))), 0) == 0] or \
                [j for j in placed if j != i and load.get(j, 0) < 2]
        if cands:                                        # spread over the ranking: a random quantile each time
            add(i, cands[min(len(cands) - 1, int(rng.random() * len(cands)))])
    scored = []
    for x in range(len(ids)):
        for y in range(x + 1, len(ids)):
            i, j = ids[x], ids[y]
            p = 1.0 / (1.0 + 10 ** ((rat[j]["elo"] - rat[i]["elo"]) / 400.0))
            info = p * (1 - p) * (rat[i]["se"] ** 2 + rat[j]["se"] ** 2) / (1 + games.get(tuple(sorted((i, j))), 0))
            scored.append((info * (0.9 + 0.2 * rng.random()), i, j))
    for _, i, j in sorted(scored, reverse=True):
        if len(pairs) >= k:
            break
        if load.get(i, 0) < 2 and load.get(j, 0) < 2 and (i, j) not in pairs and (j, i) not in pairs:
            add(i, j)
    return pairs


def pick_size(sizes, summary, need=2):
    """The size to play next: one that still has unplaced entries (the most of them first), else the one where the entries
    are least settled. summary: {size: (entries, unplaced, unsettledness)}; teams: unsettledness = -games per team,
    players: the median 95% interval. need: entries a size must have (2 teams, 2N players: a callable of the size)."""
    todo = [s for s in sizes if summary[s][0] >= (need(s) if callable(need) else need)]
    if not todo:
        return None
    unplaced = [s for s in todo if summary[s][1] > 0]
    if unplaced:
        return max(unplaced, key=lambda s: summary[s][1])
    return max(todo, key=lambda s: summary[s][2])
