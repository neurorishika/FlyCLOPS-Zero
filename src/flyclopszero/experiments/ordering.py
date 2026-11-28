"""Counterbalanced segment orders (legacy ``select_balanced_order``).

Candidate orders are all permutations, or the rows of a Williams square (each condition
once per position, each ordered pair adjacent once). The least-used candidate among the
earlier runs of the same balancing cell is chosen (random tie-break).

The history is supplied by the caller: the supervisor collects the orders of earlier
*included, completed* runs of the same dataset x experiment x genotype x sex from the
dataset's run metadata (see :mod:`flyclopszero.datasets`). A new dataset therefore
starts balancing from scratch, and a run rejected in the post-run review frees its slot.
"""

from __future__ import annotations

import itertools
from typing import Iterable, List, Sequence

import numpy as np


def williams_square(n: int) -> List[List[int]]:
    if n % 2:
        raise ValueError("Williams square needs an even number of conditions")
    first = [0]
    lo, hi = 1, n - 1
    while len(first) < n:
        first.append(lo)
        lo += 1
        if len(first) < n:
            first.append(hi)
            hi -= 1
    return [[(c + r) % n for c in first] for r in range(n)]


def candidate_orders(conditions: Sequence[str], scheme: str = "permutations") -> List[tuple]:
    if scheme == "williams":
        return [tuple(conditions[i] for i in row) for row in williams_square(len(conditions))]
    if scheme != "permutations":
        raise ValueError(f"unknown order scheme {scheme!r}")
    return list(itertools.permutations(conditions))


def count_orders(orders: List[tuple], history: Iterable[Sequence[str]]) -> dict:
    counts = {o: 0 for o in orders}
    for h in history:
        o = tuple(h)
        if o in counts:
            counts[o] += 1
    return counts


def select_balanced_order(conditions: Sequence[str], history: Iterable[Sequence[str]], rng: np.random.Generator, scheme: str = "permutations") -> dict:
    orders = candidate_orders(conditions, scheme)
    history = [list(h) for h in history]
    counts = count_orders(orders, history)
    m = min(counts.values())
    pool = [o for o, c in counts.items() if c == m]
    chosen = pool[int(rng.integers(len(pool)))]
    return {
        "order": list(chosen),
        "scheme": scheme,
        "n_candidates": len(orders),
        "n_history": len(history),
        "n_history_matching": sum(counts.values()),
        "min_count": m,
        "pool_size": len(pool),
    }
