"""Datasets on disk.

::

    <data_dir>/
      <dataset>/                    one dataset = ONE experiment (variant), any number of groups
        dataset.yaml                name, experiment, groups, description, status, defaults
        runs.csv                    index of all runs (template columns + ours), rebuilt
        <group>/                    one folder per group = genotype x manipulation (schema.group_folder)
          <run_tag>/                a session: metadata.json, data.h5, camera.mp4, ...
      _unassigned/                  test / hardware-check runs outside any dataset

A dataset's experiment is fixed when it is created: another experiment means another
dataset. Its groups (genotype x manipulation) grow only by explicit confirmation (``add_group``).

Finished sessions are locked: their recorded files are read-only (``lock_session``, at the end
of ``RunSession.postprocess``); only ``metadata.json`` stays writable (review, corrections).
``scripts/datasets.py unlock SESSION`` for a deliberate re-processing.

Each session's ``metadata.json`` is the source of truth; ``runs.csv`` is regenerated
from them after every change, so it can always be rebuilt (``scripts/datasets.py
reindex``). Counterbalancing history comes only from the dataset's own runs: a new
dataset starts clean, and runs rejected in review (or not completed) do not count.
"""

from __future__ import annotations

import csv
import datetime as _dt
import json
import os
import re
import tempfile
from typing import Any, Dict, Iterable, List, Optional

import yaml

from . import schema as S

DATASET_FILE = "dataset.yaml"
INDEX_FILE = "runs.csv"
META_FILE = "metadata.json"
UNASSIGNED = "_unassigned"
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")
EXTRA_COLUMNS = ["dataset", "experiment", "code_hash", "starvation_h", "sex", "females_differ", "loop", "group", "status", "decision",
                 "rejection_category", "rejection_reason", "reviewed_by", "order", "session"]


def _atomic_write(path: str, text: str) -> None:
    d = os.path.dirname(os.path.abspath(path))
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp_", suffix=os.path.basename(path))
    with os.fdopen(fd, "w", newline="") as f:
        f.write(text)
    os.replace(tmp, path)


def write_json(path: str, obj: Any) -> None:
    """Write ``obj`` as indented JSON to ``path`` atomically (temporary file + ``os.replace``).

    Values JSON cannot encode are written as ``str(value)``.
    """
    _atomic_write(path, json.dumps(obj, indent=2, default=str) + "\n")


def counts_for_balancing(meta: Dict[str, Any]) -> bool:
    """A run counts towards counterbalancing iff it completed and was not rejected."""
    return (meta.get("run") or {}).get("status") == "completed" and (meta.get("post") or {}).get("decision") == "include"


class Dataset:
    """One dataset folder: ``dataset.yaml`` plus one sub-folder per group holding the sessions.

    ``info`` is the parsed ``dataset.yaml`` (read once, in the constructor); the setters below
    change it and rewrite the file. Run metadata is re-read from the sessions' ``metadata.json``
    on every call to :meth:`runs`; the ``runs`` arguments of the counting methods let a caller pass
    an already-loaded list instead.

    :param path: the dataset folder; it must contain ``dataset.yaml``.
    """
    def __init__(self, path: str):
        self.path = os.path.abspath(path)
        self.name = os.path.basename(self.path)
        with open(os.path.join(self.path, DATASET_FILE)) as f:
            self.info: Dict[str, Any] = yaml.safe_load(f) or {}

    # ------------------------------------------------------------------ info
    @property
    def description(self) -> str:
        """Free-text description from ``dataset.yaml`` (empty if none)."""
        return self.info.get("description", "")

    @property
    def archived(self) -> bool:
        """True if ``dataset.yaml: status`` is ``archived`` (default ``active``)."""
        return self.info.get("status", "active") == "archived"

    @property
    def experiment(self) -> str:
        """The dataset's experiment id, fixed at creation (empty if missing)."""
        return self.info.get("experiment", "")

    @property
    def groups(self) -> List[str]:
        """Genotype x manipulation groups of this dataset (``schema.group_label``)."""
        return list(self.info.get("groups") or [])

    def add_group(self, label: str) -> None:
        """Add a group (``schema.group_label``) to ``dataset.yaml: groups`` and save the file.

        Does nothing if ``label`` is empty or already listed. The group's folder is not created here.
        """
        if label and label not in self.groups:
            self.info["groups"] = self.groups + [label]
            self.save_info()

    def group_dir(self, label: str) -> str:
        """Path of a group's folder (``schema.group_folder(label)`` inside the dataset); it may not exist yet."""
        return os.path.join(self.path, S.group_folder(label))

    @property
    def defaults(self) -> Dict[str, Any]:
        """A copy of the dataset's pre-run form defaults (``dataset.yaml: defaults``)."""
        return dict(self.info.get("defaults") or {})

    def save_info(self) -> None:
        """Write :attr:`info` back to ``dataset.yaml`` atomically, keeping key order."""
        _atomic_write(os.path.join(self.path, DATASET_FILE), yaml.safe_dump(self.info, sort_keys=False))

    def set_archived(self, archived: bool) -> None:
        """Set ``status`` to ``archived`` or ``active`` and save ``dataset.yaml``."""
        self.info["status"] = "archived" if archived else "active"
        self.save_info()

    # ------------------------------------------------------------------ runs
    def session_dirs(self) -> List[str]:
        """``<dataset>/<genotype>/<run_tag>/`` folders that have a metadata.json."""
        out = []
        for g in sorted(os.listdir(self.path)):
            gp = os.path.join(self.path, g)
            if not os.path.isdir(gp):
                continue
            for d in sorted(os.listdir(gp)):
                if os.path.isfile(os.path.join(gp, d, META_FILE)):
                    out.append(os.path.join(gp, d))
        return out

    def runs(self) -> List[Dict[str, Any]]:
        """All run metadata, oldest first; each gets ``_session_dir``."""
        out = []
        for p in self.session_dirs():
            try:
                with open(os.path.join(p, META_FILE)) as f:
                    m = json.load(f)
            except (OSError, ValueError):
                continue
            m["_session_dir"] = p
            out.append(m)
        out.sort(key=lambda m: (m["pre"].get("date", ""), m["pre"].get("time", ""), m["pre"].get("run_number", 0)))
        return out

    def order_history(self, cell: Dict[str, str], runs: Optional[List[Dict]] = None) -> List[List[str]]:
        """Segment orders of earlier counted runs in ``cell`` (experiment x genotype x sex)."""
        out = []
        for m in runs if runs is not None else self.runs():
            if not counts_for_balancing(m):
                continue
            if S.balance_cell(m["pre"], m["experiment"]) != cell:
                continue
            o = ((m.get("balance") or {}).get("order") or {}).get("order")
            if o:
                out.append(list(o))
        return out

    def cell_counts(self, cell: Dict[str, str], runs: Optional[List[Dict]] = None) -> Dict[str, int]:
        """Count the runs of one counterbalancing cell by state (:func:`run_state`).

        :param cell: a ``schema.balance_cell`` dict (experiment, group, sex).
        :param runs: run metadata as from :meth:`runs`; read from disk if omitted.
        :returns: ``{"included", "rejected", "incomplete", "awaiting_review"}`` counts.
        """
        c = {"included": 0, "rejected": 0, "incomplete": 0, "awaiting_review": 0}
        for m in runs if runs is not None else self.runs():
            if S.balance_cell(m["pre"], m["experiment"]) != cell:
                continue
            c[run_state(m)] += 1
        return c

    def awaiting_review(self, runs: Optional[List[Dict]] = None) -> List[Dict]:
        """Runs with no review decision yet (:func:`run_state` ``awaiting_review``), oldest first."""
        return [m for m in (runs if runs is not None else self.runs()) if run_state(m) == "awaiting_review"]

    def summary(self, runs: Optional[List[Dict]] = None) -> Dict[str, int]:
        """Count all runs of the dataset, in total and by :func:`run_state`.

        :returns: ``{"runs", "included", "rejected", "incomplete", "awaiting_review"}``.
        """
        c = {"runs": 0, "included": 0, "rejected": 0, "incomplete": 0, "awaiting_review": 0}
        for m in runs if runs is not None else self.runs():
            c["runs"] += 1
            c[run_state(m)] += 1
        return c

    def last_activity(self) -> str:
        """Sort key for recency: ``date + time`` of the newest run (``YYYYMMDDHH:MM:SS``).

        A dataset without runs uses its ``created`` timestamp with separators removed
        (``YYYYMMDDHHMMSS``). Only meant for ordering, not for display.
        """
        runs = self.runs()
        if runs:
            p = runs[-1]["pre"]
            return f"{p.get('date', '')}{p.get('time', '')}"
        return str(self.info.get("created", "")).replace("-", "").replace("T", "").replace(":", "")

    def write_index(self) -> str:
        """Rebuild ``runs.csv`` from every session's ``metadata.json`` and write it atomically.

        Columns: the lab template columns (``schema.TEMPLATE_COLUMNS``) then ``EXTRA_COLUMNS``
        (dataset, experiment, code hash, group, run status, review decision, segment order, session path
        relative to the dataset, ...). One row per run, oldest first.

        :returns: the path of ``runs.csv``.
        """
        cols = S.TEMPLATE_COLUMNS + EXTRA_COLUMNS
        path = os.path.join(self.path, INDEX_FILE)
        rows = []
        for m in self.runs():
            pre, post, run = m["pre"], m.get("post") or {}, m.get("run") or {}
            r = {k: pre.get(k, "") for k in S.TEMPLATE_COLUMNS}
            r.update(
                dataset=self.name, experiment=m["experiment"], code_hash=m.get("code_hash", ""), starvation_h=pre.get("starvation_h", ""), sex=pre.get("sex", ""), females_differ=pre.get("females_differ", False),
                loop=pre.get("loop", ""), group=S.group_label(pre), status=run.get("status", ""), decision=post.get("decision", ""),
                rejection_category=post.get("rejection_category", ""), rejection_reason=post.get("rejection_reason", ""),
                reviewed_by=post.get("reviewed_by", ""), order=" ".join(((m.get("balance") or {}).get("order") or {}).get("order") or []),
                session=os.path.relpath(m["_session_dir"], self.path),
            )
            rows.append(r)
        import io

        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
        _atomic_write(path, buf.getvalue())
        return path


def run_state(m: Dict[str, Any]) -> str:
    """included | rejected | incomplete (not completed, not reviewed) | awaiting_review."""
    post = m.get("post") or {}
    status = (m.get("run") or {}).get("status")
    if post.get("decision") == "reject":
        return "rejected"
    if post.get("decision") == "include":
        return "included" if status == "completed" else "incomplete"
    return "awaiting_review"


class DataRoot:
    """The data folder: one sub-folder per dataset, plus ``_unassigned/`` for test runs.

    :param path: the data folder; it need not exist yet (then there are no datasets).
    """
    def __init__(self, path: str):
        self.path = os.path.abspath(path)

    def datasets(self, include_archived: bool = False) -> List[Dataset]:
        """All datasets (folders with a ``dataset.yaml``), most recently active first (:meth:`Dataset.last_activity`).

        :param include_archived: also return archived datasets.
        """
        out = []
        if not os.path.isdir(self.path):
            return out
        for d in os.listdir(self.path):
            if os.path.isfile(os.path.join(self.path, d, DATASET_FILE)):
                ds = Dataset(os.path.join(self.path, d))
                if include_archived or not ds.archived:
                    out.append(ds)
        out.sort(key=lambda ds: ds.last_activity(), reverse=True)
        return out

    def dataset(self, name: str) -> Dataset:
        """Open the dataset called ``name``.

        :raises KeyError: if ``<data_dir>/<name>/dataset.yaml`` does not exist.
        """
        p = os.path.join(self.path, name)
        if not os.path.isfile(os.path.join(p, DATASET_FILE)):
            raise KeyError(f"no dataset {name!r} in {self.path}")
        return Dataset(p)

    def create(self, name: str, experiment: str, description: str = "", defaults: Optional[Dict[str, Any]] = None, created_by: str = "") -> Dataset:
        """Create a new dataset folder with its ``dataset.yaml`` (no groups, status ``active``) and an empty ``runs.csv``.

        :param name: folder name: letters, digits, ``_``, ``-``, ``.``; not starting with ``_`` or ``.``.
        :param experiment: the experiment id; fixed for the life of the dataset.
        :param defaults: pre-run form defaults; empty and ``None`` values are dropped.
        :raises ValueError: for an invalid name or an empty experiment.
        :raises FileExistsError: if the folder already exists.
        """
        if not NAME_RE.match(name or "") or name.startswith("_"):
            raise ValueError("dataset name: letters, digits, '_', '-', '.'; must not start with '_' or '.'")
        if not experiment:
            raise ValueError("a dataset needs its experiment")
        p = os.path.join(self.path, name)
        if os.path.exists(p):
            raise FileExistsError(f"{p} already exists")
        os.makedirs(p)
        info = {
            "name": name,
            "experiment": experiment,
            "groups": [],
            "description": description,
            "created": _dt.datetime.now().isoformat(timespec="seconds"),
            "created_by": created_by,
            "status": "active",
            "schema_version": S.SCHEMA_VERSION,
            "defaults": {k: v for k, v in (defaults or {}).items() if v not in (None, "")},
        }
        _atomic_write(os.path.join(p, DATASET_FILE), yaml.safe_dump(info, sort_keys=False))
        ds = Dataset(p)
        ds.write_index()
        return ds

    @property
    def unassigned_dir(self) -> str:
        """``<data_dir>/_unassigned``: where test runs (synthetic, replay, hardware checks) are written."""
        return os.path.join(self.path, UNASSIGNED)

    def all_runs(self) -> List[Dict[str, Any]]:
        """Run metadata of every dataset, archived ones included, sorted by date and time.

        Each dict also gets ``_dataset`` (dataset name) and ``_session_dir``. Test runs in
        ``_unassigned`` are not included.
        """
        out = []
        for ds in self.datasets(include_archived=True):
            for m in ds.runs():
                m["_dataset"] = ds.name
                out.append(m)
        out.sort(key=lambda m: (m["pre"].get("date", ""), m["pre"].get("time", "")))
        return out

    def next_run_number(self, date: str, rig_id: str, runs: Optional[Iterable[Dict]] = None) -> int:
        """Run number of the day on this rig, across all datasets (starts at 1)."""
        n = 0
        for m in runs if runs is not None else self.all_runs():
            p = m["pre"]
            if p.get("date") == date and str(p.get("rig_id")) == str(rig_id):
                n = max(n, int(p.get("run_number") or 0))
        return n + 1

    def vocabulary(self, field: str, seeds: Iterable[str] = (), runs: Optional[Iterable[Dict]] = None) -> List[str]:
        """Known values of a vocabulary field, most recently used first (both sexes)."""
        seen: Dict[str, int] = {}
        keys = [f"{field}_male", f"{field}_female"] if field in S.COHORT_FIELDS else [field]
        for i, m in enumerate(runs if runs is not None else self.all_runs()):
            for k in keys:
                v = str(m["pre"].get(k, "")).strip()
                if v:
                    seen[v] = i
        for s in seeds:
            if s and s not in seen:
                seen[s] = -1
        return sorted(seen, key=lambda v: -seen[v])


def load_meta(session_dir: str) -> Dict[str, Any]:
    """Read a session's ``metadata.json``."""
    with open(os.path.join(session_dir, META_FILE)) as f:
        return json.load(f)


def save_meta(session_dir: str, meta: Dict[str, Any]) -> None:
    """Write a session's ``metadata.json`` atomically.

    Top-level keys starting with ``_`` (``_session_dir``, ``_dataset``, ...) are not written.
    """
    write_json(os.path.join(session_dir, META_FILE), {k: v for k, v in meta.items() if not k.startswith("_")})


def new_meta(dataset: str, experiment: str, pre: Dict[str, Any]) -> Dict[str, Any]:
    """A fresh run metadata dict: schema tags, ``pre`` as given, empty ``balance`` and ``post``,
    and run status ``running``. Nothing is written.
    """
    return {"schema": S.SCHEMA, "schema_version": S.SCHEMA_VERSION, "dataset": dataset, "experiment": experiment, "pre": pre,
            "balance": {}, "run": {"status": "running"}, "post": {}}


# ---------------------------------------------------------------------- finished sessions
_WRITE = 0o222


def lock_session(session_dir: str) -> int:
    """Make a finished session's recorded files read-only (videos, data.h5, calibration.h5,
    session.json, logs, ...), so analysis code cannot overwrite them. ``metadata.json`` stays
    writable (review, corrections) and folders stay writable (new analysis outputs can be
    added next to the raw files). Returns the number of files locked."""
    n = 0
    for d, _dirs, files in os.walk(session_dir):
        for f in files:
            p = os.path.join(d, f)
            if f == META_FILE and d == session_dir or os.path.islink(p):
                continue
            mode = os.stat(p).st_mode
            if mode & _WRITE:
                os.chmod(p, mode & ~_WRITE)
                n += 1
    return n


def unlock_session(session_dir: str) -> int:
    """Undo :func:`lock_session` (owner write) for a deliberate re-processing."""
    n = 0
    for d, _dirs, files in os.walk(session_dir):
        for f in files:
            p = os.path.join(d, f)
            if not os.path.islink(p):
                os.chmod(p, os.stat(p).st_mode | 0o200)
                n += 1
    return n


def session_locked(session_dir: str) -> bool:
    """True if the session's ``data.h5`` exists and has no write permission bit (see :func:`lock_session`)."""
    p = os.path.join(session_dir, "data.h5")
    return os.path.exists(p) and not os.stat(p).st_mode & _WRITE


# ---------------------------------------------------------------------- test runs
# Bulky files of a test run (synthetic / replay / hardware checks): worthless after a while,
# unlike its summary (latency, drops), config and logs, which are the record behind
# performance figures and are kept.
PRUNE_FILES = ("data.h5", "data_legacy.h5", "calibration.h5")
PRUNE_SUFFIXES = (".mp4",)
PRUNED_FILE = "PRUNED.json"


def _test_run_named(session_dir: str, sess: Dict[str, Any]) -> bool:
    """A test run given ``--name`` (``<stamp>_<experiment>_<name>``): deliberate, kept whole."""
    base = os.path.basename(session_dir.rstrip("/"))
    exp = str(sess.get("experiment") or "").replace("/", "-")
    m = re.match(r"^\d{8}_\d{6}_(.*)$", base)
    rest = m.group(1) if m else base
    return bool(exp) and rest.startswith(exp) and len(rest) > len(exp)


def prune_unassigned(unassigned_dir: str, older_than_days: float = 14.0, dry_run: bool = False,
                     now: Optional[float] = None) -> Dict[str, Any]:
    """Delete the bulky files (``data.h5``, videos, ``calibration.h5`` copy) of finished, unnamed
    test runs older than ``older_than_days``; keep ``summary.json``, ``session.json``, logs, the
    experiment snapshot and result files, and write ``PRUNED.json`` (what was removed). Only
    ``_unassigned`` runs: dataset runs are never touched. Returns a report."""
    import time as _time

    now = _time.time() if now is None else now
    rep: Dict[str, Any] = {"pruned": [], "kept_named": 0, "kept_recent": 0, "skipped_unfinished": 0, "freed_bytes": 0}
    if older_than_days <= 0 or not os.path.isdir(unassigned_dir):
        return rep
    for name in sorted(os.listdir(unassigned_dir)):
        d = os.path.join(unassigned_dir, name)
        sj = os.path.join(d, "session.json")
        if not os.path.isdir(d) or os.path.exists(os.path.join(d, PRUNED_FILE)):
            continue
        if not (os.path.exists(sj) and os.path.exists(os.path.join(d, "summary.json"))):
            rep["skipped_unfinished"] += 1  # running, crashed before the summary, or not a session
            continue
        try:
            sess = json.load(open(sj))
        except Exception:
            rep["skipped_unfinished"] += 1
            continue
        if _test_run_named(d, sess):
            rep["kept_named"] += 1
            continue
        if now - os.path.getmtime(os.path.join(d, "summary.json")) < older_than_days * 86400:
            rep["kept_recent"] += 1
            continue
        files = [f for f in os.listdir(d) if f in PRUNE_FILES or f.endswith(PRUNE_SUFFIXES)]
        size = sum(os.path.getsize(os.path.join(d, f)) for f in files)
        if not dry_run:
            for f in files:
                os.remove(os.path.join(d, f))  # read-only file in a writable folder: removable
            write_json(os.path.join(d, PRUNED_FILE), {"pruned": _dt.datetime.now().isoformat(timespec="seconds"), "files": files,
                                                      "bytes": size, "older_than_days": older_than_days,
                                                      "note": "test run: bulky files removed; summary, config and logs kept"})
        rep["pruned"].append({"session": name, "files": files, "bytes": size})
        rep["freed_bytes"] += size
    return rep
