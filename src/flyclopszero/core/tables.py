"""Append-only HDF5 tables with buffered writes.

Each table is a 1-D structured dataset. Its dtype is inferred from the *first block* of
rows (everything buffered when the table is first written), taking the widest type seen
per field: bool < int < float; ``None`` defers to any other type; strings are
variable-length (never truncated).

Rows are never dropped from their table. A value that does not fit its column (a float in an
int column, a wrong array shape, a type change) is written as the column's fill value
(NaN / -1 / "" / False) and the original goes, with the row's key fields, to the
``_rejected`` table as JSON; keys first seen after the table was created are kept there the
same way. Counts per table: ``TableFile.rejected`` and the file attribute ``rows_rejected``.

A table whose fields are all ``None`` so far waits (at most ``UNTYPED_WAIT_S``) for a typed
value before its dtype is fixed. The file is flushed every ``flush_interval`` seconds.
The file uses the HDF5 1.8 (v108) format: a SIGKILLed writer leaves a readable file (with
libver="latest" the stale "open for write" superblock flag made it unopenable).
"""

from __future__ import annotations

import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple

import h5py
import numpy as np

log = logging.getLogger("tables")

UNTYPED_WAIT_S = 5.0
_RANK = {"b": 0, "i": 1, "f": 2}
_VSTR = h5py.string_dtype("utf-8")
_KEY_FIELDS = ("frame_id", "seq", "id", "t_ns", "event", "render_idx", "video_index")


def _kind(value: Any) -> Tuple[Optional[str], tuple]:
    """(kind, shape): kind in b/i/f/S, None for None (no information)."""
    if value is None:
        return None, ()
    if isinstance(value, (bool, np.bool_)):
        return "b", ()
    if isinstance(value, (int, np.integer)):
        return "i", ()
    if isinstance(value, (float, np.floating)):
        return "f", ()
    if isinstance(value, (str, bytes)):
        return "S", ()
    arr = np.asarray(value)
    k = arr.dtype.kind
    return ("i" if k in "iu" else "b" if k == "b" else "f"), arr.shape


def infer_dtype_rows(rows: List[Dict[str, Any]]) -> np.dtype:
    """Widest compatible type per field over ``rows`` (field order = first appearance)."""
    kinds: Dict[str, Optional[str]] = {}
    shapes: Dict[str, tuple] = {}
    for r in rows:
        for k, v in r.items():
            kd, shape = _kind(v)
            if k not in kinds:
                kinds[k], shapes[k] = kd, shape
            if kd is None:
                continue
            cur = kinds[k]
            if cur is None:
                kinds[k], shapes[k] = kd, shape
            elif "S" in (kd, cur):
                pass  # number vs string: the first concrete kind wins; the misfits are quarantined
            elif shape == shapes[k] and _RANK[kd] > _RANK[cur]:
                kinds[k] = kd
    fields = []
    for k, kd in kinds.items():
        if kd == "S":
            fields.append((k, _VSTR))
            continue
        dt = {None: np.float64, "b": np.bool_, "i": np.int64, "f": np.float64}[kd]
        fields.append((k, dt, shapes[k]) if shapes[k] else (k, dt))
    return np.dtype(fields)


def infer_dtype(row: Dict[str, Any]) -> np.dtype:
    """Structured dtype for a single row (:func:`infer_dtype_rows` with one row)."""
    return infer_dtype_rows([row])


def _fill_value(dt: np.dtype):
    if dt.kind == "O":
        return b""
    base = dt.base if dt.subdtype else dt
    if base.kind == "f":
        return np.nan
    if base.kind in "iu":
        return -1
    if base.kind == "b":
        return False
    return b""


class _Reject(Exception):
    pass


def _coerce(v: Any, fdt: np.dtype):
    """Value for a column of dtype ``fdt``, or raise _Reject (never truncates / rounds)."""
    if fdt.kind == "O":  # variable-length string
        if isinstance(v, bytes):
            return v
        if isinstance(v, str):
            return v.encode()
        raise _Reject(f"{type(v).__name__} in string column")
    shape = fdt.shape
    base = fdt.base if fdt.subdtype else fdt
    if shape:
        a = np.asarray(v)
        if a.shape != shape:
            raise _Reject(f"shape {a.shape} != {shape}")
        if base.kind in "iu" and a.dtype.kind == "f":
            if not np.all(np.isfinite(a) & (a == np.round(a))):
                raise _Reject("non-integer values in int array")
        elif base.kind == "b" and a.dtype.kind != "b":
            raise _Reject("non-bool values in bool array")
        return a
    k = base.kind
    if isinstance(v, (str, bytes)) or np.ndim(v) != 0:
        raise _Reject(f"{type(v).__name__} in numeric column")
    if k == "f":
        return float(v)
    if k in "iu":
        if isinstance(v, (float, np.floating)):
            if not (np.isfinite(v) and float(v).is_integer()):
                raise _Reject(f"float {v!r} in int column")
        return int(v)
    if k == "b":
        if isinstance(v, (bool, np.bool_)) or (isinstance(v, (int, np.integer)) and v in (0, 1)):
            return bool(v)
        raise _Reject(f"{v!r} in bool column")
    return v


def _jsonable(v: Any):
    if isinstance(v, np.ndarray):
        return v.tolist()
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        return float(v)
    if isinstance(v, bytes):
        return v.decode(errors="replace")
    return str(v)


class Table:
    """One append-only table (1-D structured dataset) in a :class:`TableFile`.

    Rows are buffered and written in blocks of ``block``; the dataset and its dtype are
    created on the first write (see the module docstring for typing and rejects).
    """

    def __init__(self, tf: "TableFile", name: str, block: int):
        self.tf = tf
        self.name = name
        self.block = block
        self.ds: Optional[h5py.Dataset] = None
        self.dtype: Optional[np.dtype] = None
        self.rows: List[Dict[str, Any]] = []
        self.count = 0
        self.t_first = 0.0
        self._keys: set = set()
        self._typed: set = set()

    def append(self, row: Dict[str, Any]) -> None:
        """Buffer one row (dict of field -> value); writes once ``block`` rows are buffered."""
        if self.ds is None:  # incremental bookkeeping for the untyped-field wait (no rescans)
            if not self.t_first:
                self.t_first = time.monotonic()
            self._keys.update(row)
            self._typed.update(k for k, v in row.items() if v is not None)
        self.rows.append(row)
        if len(self.rows) >= self.block:
            self.write()

    def write(self, force: bool = False) -> None:
        """Write the buffered rows to the dataset, creating it on the first call.

        While a field has only been seen as ``None``, creation waits up to ``UNTYPED_WAIT_S``
        unless ``force``. Values that do not fit their column are written as fill values and
        passed to :meth:`TableFile.reject`.
        """
        if not self.rows:
            return
        if self.ds is None:
            if not force and self._keys - self._typed and time.monotonic() - self.t_first < UNTYPED_WAIT_S:
                return  # a field seen only as None has no type yet
            self.dtype = infer_dtype_rows(self.rows)
            self.ds = self.tf.f.create_dataset(self.name, shape=(0,), maxshape=(None,), dtype=self.dtype,
                                               chunks=(max(256, self.block),), **self.tf.compression)
        dtype = self.dtype
        names = dtype.names
        nameset = set(names)
        fields = [(nm, dtype.fields[nm][0]) for nm in names]
        arr = np.empty(len(self.rows), dtype=dtype)
        for i, r in enumerate(self.rows):
            rec = arr[i]  # np.void view into arr
            bad = None
            for name, fdt in fields:
                v = r.get(name)
                if v is None:
                    rec[name] = _fill_value(fdt)
                    continue
                try:
                    rec[name] = _coerce(v, fdt)
                except (_Reject, TypeError, ValueError, OverflowError) as e:
                    rec[name] = _fill_value(fdt)
                    bad = bad or {}
                    bad[name] = (v, str(e))
            extra = r.keys() - nameset
            if extra:
                bad = bad or {}
                for k in extra:
                    bad[k] = (r[k], "key not in table")
            if bad:
                self.tf.reject(self.name, r, bad)
        n = len(arr)
        self.ds.resize((self.count + n,))
        self.ds[self.count:] = arr
        self.count += n
        self.rows = []


class TableFile:
    """An HDF5 file (``data.h5``) of append-only tables, written by the logger stage.

    Opened for writing (truncates ``path``) in the v108 format; ``compression="gzip"`` uses
    level 1 with shuffle. Tables are created on first :meth:`append`.
    """

    def __init__(self, path: str, block: int = 512, flush_interval: float = 1.0, compression: Optional[str] = "gzip"):
        self.f = h5py.File(path, "w", libver=("earliest", "v108"))
        self.block = block
        self.flush_interval = flush_interval
        # gzip level 1 + shuffle: 16.4 -> 3.1 MB per minute (3 flies; engagement_path is NaN in
        # 99.995 % of rows) for ~72 ms logger CPU per minute; gzip is readable by any HDF5 tool.
        self.compression = {"compression": compression, "compression_opts": 1, "shuffle": True} if compression == "gzip" else (
            {"compression": compression} if compression else {})
        self.tables: Dict[str, Table] = {}
        self.rejected: Dict[str, int] = {}
        self._rej_ds: Optional[h5py.Dataset] = None
        self._rej_rows: List[Tuple[str, str, str]] = []
        self._last_flush = time.monotonic()

    def append(self, table: str, row: Dict[str, Any]) -> None:
        """Append ``row`` to ``table`` (created on first use); buffered, see :meth:`maybe_flush`."""
        t = self.tables.get(table)
        if t is None:
            t = self.tables[table] = Table(self, table, self.block)
        t.append(row)

    def reject(self, table: str, row: Dict[str, Any], bad: Dict[str, Tuple[Any, str]]) -> None:
        """Keep the values that did not fit (plus the row's key fields) as JSON. Never raises.

        :param bad: field -> (original value, reason). Queued for the ``_rejected`` table and
            counted in ``rejected[table]``; the first 5 per table are also logged.
        """
        n = self.rejected.get(table, 0)
        why = "; ".join(f"{k}: {msg}" for k, (_, msg) in bad.items())
        if n < 5:
            log.warning("table %s: values kept in _rejected (%s)", table, why)
        self.rejected[table] = n + 1
        rec = {k: row[k] for k in _KEY_FIELDS if k in row}
        rec.update({k: v for k, (v, _) in bad.items()})
        try:
            js = json.dumps(rec, default=_jsonable)
        except Exception as e:  # cyclic / unserialisable: keep a repr rather than lose the logger
            js = json.dumps({"repr": repr(rec)[:10000], "json_error": repr(e)})
        self._rej_rows.append((table, why, js))

    def _write_rejected(self) -> None:
        if not self._rej_rows:
            return
        if self._rej_ds is None:
            dt = np.dtype([("table", _VSTR), ("reason", _VSTR), ("values_json", _VSTR)])
            self._rej_ds = self.f.create_dataset("_rejected", shape=(0,), maxshape=(None,), dtype=dt, chunks=(64,))
        arr = np.empty(len(self._rej_rows), dtype=self._rej_ds.dtype)
        for i, (t, w, js) in enumerate(self._rej_rows):
            arr[i] = (t.encode(), w.encode(), js.encode())
        n0 = self._rej_ds.shape[0]
        self._rej_ds.resize((n0 + len(arr),))
        self._rej_ds[n0:] = arr
        self._rej_rows = []

    def set_attrs(self, attrs: Dict[str, Any], group: Optional[str] = None) -> None:
        """Set HDF5 attributes on the file root (or on ``group``, created if needed).

        Dicts, lists and tuples are stored as JSON strings and ``None`` as ``"None"``.
        """
        target = self.f if group is None else self.f.require_group(group)
        for k, v in attrs.items():
            if isinstance(v, (dict, list, tuple)):
                v = json.dumps(v, default=str)
            elif v is None:
                v = "None"
            target.attrs[k] = v

    def maybe_flush(self, force: bool = False) -> None:
        """Write all tables and rejects and flush the file if ``flush_interval`` s have passed.

        ``force`` flushes now and creates tables still waiting for a typed value.
        """
        if force or time.monotonic() - self._last_flush > self.flush_interval:
            for t in self.tables.values():
                t.write(force=force)
            self._write_rejected()
            self.f.flush()
            self._last_flush = time.monotonic()

    def close(self) -> None:
        """Flush everything, record ``rows_rejected`` (if any) as a file attribute, and close."""
        try:
            self.maybe_flush(force=True)
        finally:
            if self.rejected:
                self.f.attrs["rows_rejected"] = json.dumps(self.rejected)
            self.f.close()
