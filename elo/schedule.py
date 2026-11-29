"""Which matches to play next, per size. Every job plays two matches (sides swapped, same seed).

Pickups (player Elo): `pickup_batch` draws 2N distinct players for every match, weighted by how uncertain their rating still is
(se squared: a new player is in most matches of the next rounds, a settled one now and then), and splits them into two random
sides. A `focus` player (just placed after its run, or a checkpoint being estimated) is in every match.

Teams (team Elo): `choose_pairs`
  placement   a team with fewer than PLACEMENT games is paired first, with opponents spread over the ranking (a random
              quantile each time), so it lands near its place quickly
  informative then the pairs that tell the most: close ratings (p * (1 - p)), uncertain ratings, and pairs that rarely met
A team plays in at most two pairs of a round."""
from . import PLACEMENT


def weighted_sample(ids, weight, k, rng):
    """k distinct ids drawn with probability proportional to weight (Efraimidis-Spirakis)."""
    keys = sorted(((rng.random() ** (1.0 / max(weight[i], 1e-9)), i) for i in ids), reverse=True)
    return [i for _, i in keys[:k]]


def pickup_batch(ids, rat, size, k, rng, focus=None, pool=None):
    """k pickups [(side A ids, side B ids)] of `size` from the players `ids` (rat: {id: {se}}). focus: an id in every match
    (it need not be in ids). pool: draw the others only from these (default ids)."""
    pool = [i for i in (pool or ids) if i != focus]
    weight = {i: max(rat[i]["se"] if i in rat else 400.0, 20.0) ** 2 for i in pool}
    need = 2 * size - (1 if focus else 0)
    if len(pool) < need:
        return []
    out = []
    for _ in range(k):
        chosen = weighted_sample(pool, weight, need, rng) + ([focus] if focus else [])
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
