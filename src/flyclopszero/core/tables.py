"""Append-only HDF5 tables with buffered writes.

Each table is a 1-D structured dataset whose dtype is inferred from the first row
(dict of scalars / short strings / small fixed-shape arrays). Rows are buffered and
written in blocks; the file is flushed every ``flush_interval`` seconds so a crash
loses at most that much data. Unknown keys appearing later are ignored (logged once);
missing keys are filled with NaN / -1 / "".
"""

from __future__ import annotations

import logging
import time
from typing import Any, Dict, List, Optional

import h5py
import numpy as np

log = logging.getLogger("tables")

STR_LEN = 32


def _field_dtype(value: Any):
    if isinstance(value, (bool, np.bool_)):
        return np.bool_, ()
    if isinstance(value, (int, np.integer)):
        return np.int64, ()
    if isinstance(value, (float, np.floating)):
        return np.float64, ()
    if isinstance(value, (str, bytes)):
        return f"S{STR_LEN}", ()
    if value is None:
        return np.float64, ()
    arr = np.asarray(value)
    if arr.dtype.kind in "iu":
        return np.int64, arr.shape
    if arr.dtype.kind == "b":
        return np.bool_, arr.shape
    return np.float64, arr.shape


def infer_dtype(row: Dict[str, Any]) -> np.dtype:
    fields = []
    for k, v in row.items():
        dt, shape = _field_dtype(v)
        fields.append((k, dt, shape) if shape else (k, dt))
    return np.dtype(fields)


def _fill_value(dt: np.dtype):
    base = dt.base if dt.subdtype else dt
    if base.kind == "f":
        return np.nan
    if base.kind in "iu":
        return -1
    if base.kind == "b":
        return False
    return b""


class Table:
    def __init__(self, group: h5py.Group, name: str, dtype: np.dtype, block: int):
        self.dtype = dtype
        self.block = block
        self.ds = group.create_dataset(name, shape=(0,), maxshape=(None,), dtype=dtype, chunks=(max(256, block),))
        self.rows: List[Dict[str, Any]] = []
        self.count = 0
        self._warned_keys: set = set()

    def append(self, row: Dict[str, Any]) -> None:
        self.rows.append(row)
        if len(self.rows) >= self.block:
            self.write()

    def write(self) -> None:
        if not self.rows:
            return
        n = len(self.rows)
        arr = np.empty(n, dtype=self.dtype)
        names = self.dtype.names
        for name in names:
            fdt = self.dtype.fields[name][0]
            col = arr[name]
            fill = _fill_value(fdt)
            for i, r in enumerate(self.rows):
                v = r.get(name, None)
                if v is None:
                    col[i] = fill
                elif isinstance(v, str):
                    col[i] = v.encode()[:STR_LEN]
                else:
                    col[i] = v
        extra = set().union(*(r.keys() for r in self.rows)) - set(names) - self._warned_keys
        if extra:
            log.warning("table %s: ignoring keys not present in first row: %s", self.ds.name, sorted(extra))
            self._warned_keys |= extra
        self.ds.resize((self.count + n,))
        self.ds[self.count :] = arr
        self.count += n
        self.rows = []


class TableFile:
    def __init__(self, path: str, block: int = 512, flush_interval: float = 1.0):
        self.f = h5py.File(path, "w", libver="latest")
        self.block = block
        self.flush_interval = flush_interval
        self.tables: Dict[str, Table] = {}
        self._last_flush = time.monotonic()

    def append(self, table: str, row: Dict[str, Any]) -> None:
        t = self.tables.get(table)
        if t is None:
            t = Table(self.f, table, infer_dtype(row), self.block)
            self.tables[table] = t
        t.append(row)

    def set_attrs(self, attrs: Dict[str, Any], group: Optional[str] = None) -> None:
        import json

        target = self.f if group is None else self.f.require_group(group)
        for k, v in attrs.items():
            if isinstance(v, (dict, list, tuple)):
                v = json.dumps(v, default=str)
            elif v is None:
                v = "None"
            target.attrs[k] = v

    def maybe_flush(self, force: bool = False) -> None:
        if force or time.monotonic() - self._last_flush > self.flush_interval:
            for t in self.tables.values():
                t.write()
            self.f.flush()
            self._last_flush = time.monotonic()

    def close(self) -> None:
        self.maybe_flush(force=True)
        self.f.close()
