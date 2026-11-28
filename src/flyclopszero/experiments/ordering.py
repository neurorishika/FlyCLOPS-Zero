"""Counterbalanced segment orders across sessions (legacy ``select_balanced_order``).

Candidate orders are all permutations, or the rows of a Williams square (each condition
once per position, each ordered pair adjacent once). The least-used candidate in the
history file is chosen (random tie-break). History lives under ``<data_dir>/order_history``
(legacy wrote CSVs into the source tree); only runs that completed are counted.
Legacy history CSVs can be imported via ``legacy_history`` so counterbalancing continues.
"""

from __future__ import annotations

import csv
import datetime
import itertools
import os
from typing import List, Optional, Sequence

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
    return list(itertools.permutations(conditions))


def _read_counts(paths: Sequence[str], orders: List[tuple], n: int, completed_only: bool) -> dict:
    counts = {o: 0 for o in orders}
    for p in paths:
        if not p or not os.path.exists(p):
            continue
        with open(p) as f:
            for row in csv.DictReader(f):
                if completed_only and row.get("completed", "True") not in ("True", "true", "1"):
                    continue
                try:
                    o = tuple(row[f"segment_{i}"] for i in range(n))
                except KeyError:
                    continue
                if o in counts:
                    counts[o] += 1
    return counts


def select_balanced_order(
    conditions: Sequence[str],
    history_csv: str,
    rng: np.random.Generator,
    scheme: str = "permutations",
    legacy_history: Optional[Sequence[str]] = None,
) -> dict:
    orders = candidate_orders(conditions, scheme)
    counts = _read_counts([history_csv, *(legacy_history or [])], orders, len(conditions), completed_only=True)
    m = min(counts.values())
    pool = [o for o, c in counts.items() if c == m]
    chosen = pool[int(rng.integers(len(pool)))]
    return {"order": list(chosen), "scheme": scheme, "n_candidates": len(orders), "min_count": m, "pool_size": len(pool)}


def log_order(history_csv: str, order: Sequence[str], session_dir: str, experiment: str, scheme: str, completed: bool) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(history_csv)), exist_ok=True)
    exists = os.path.exists(history_csv)
    fields = ["timestamp", "experiment_name", "experiment_dir", "order_scheme", "completed"] + [f"segment_{i}" for i in range(len(order))]
    with open(history_csv, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if not exists:
            w.writeheader()
        row = {
            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "experiment_name": experiment,
            "experiment_dir": session_dir,
            "order_scheme": scheme,
            "completed": completed,
        }
        row.update({f"segment_{i}": o for i, o in enumerate(order)})
        w.writerow(row)
