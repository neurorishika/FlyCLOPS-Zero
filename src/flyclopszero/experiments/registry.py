"""Find, load and snapshot experiments under ``<repo>/experiments``.

An experiment is a folder below ``experiments/`` that contains ``experiment.py`` and
either

* one ``config.yaml``: the experiment id is the folder path relative to ``experiments/``
  (``chord/closed_loop_chord_blueback``), or
* several ``<variant>.yaml``: the *same procedure* with different numbers or colours;
  each variant is its own experiment, id ``<folder>/<variant>``
  (``trail/closed_loop_trail/blueback``).

Folders above it hold building blocks shared by a family (``experiments/trail/task.py``),
imported as regular packages, so the repo root must be importable. A name also resolves
when it is a unique last path component, or listed under ``legacy:`` in a variant file
(the legacy FlyProjection script name).
"""

from __future__ import annotations

import hashlib
import importlib
import inspect
import json
import os
import shutil
import sys
from typing import Dict, List, Optional, Tuple

import yaml

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))


def experiments_root(repo_root: Optional[str] = None) -> str:
    """Path of the ``experiments/`` folder of ``repo_root`` (default: this checkout)."""
    return os.path.join(repo_root or REPO_ROOT, "experiments")


def _scan(repo_root: Optional[str] = None) -> Dict[str, Tuple[str, str, List[str]]]:
    """id -> (code dir, config file, legacy names)."""
    root = experiments_root(repo_root)
    out: Dict[str, Tuple[str, str, List[str]]] = {}
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if not x.startswith((".", "_")))
        if "experiment.py" not in files:
            continue
        rel = os.path.relpath(d, root).replace(os.sep, "/")
        yamls = sorted(f for f in files if f.endswith(".yaml"))
        if "config.yaml" in yamls and len(yamls) > 1:
            raise RuntimeError(f"{d}: use either config.yaml or variant .yaml files, not both")
        for y in yamls:
            path = os.path.join(d, y)
            with open(path) as f:
                legacy = (yaml.safe_load(f) or {}).get("legacy") or []
            exp_id = rel if y == "config.yaml" else f"{rel}/{y[:-5]}"
            out[exp_id] = (d, path, [legacy] if isinstance(legacy, str) else list(legacy))
    return out


def discover(repo_root: Optional[str] = None) -> List[str]:
    """All experiment ids (variants included), sorted."""
    return sorted(_scan(repo_root))


def resolve(name: str, repo_root: Optional[str] = None) -> str:
    """Experiment id for a full id, a unique last component, or a legacy name."""
    name = name.strip("/").replace(os.sep, "/")
    if name.startswith("experiments/"):
        name = name[len("experiments/"):]
    table = _scan(repo_root)
    if name in table:
        return name
    hits = sorted({i for i, (_, _, legacy) in table.items() if name in legacy or i.rsplit("/", 1)[-1] == name})
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise KeyError(f"experiment {name!r} is ambiguous: {hits}")
    raise KeyError(f"no experiment {name!r}; available: {sorted(table)}")


def paths(exp_id: str, repo_root: Optional[str] = None) -> Tuple[str, str]:
    """(code dir, config file) of an experiment id."""
    d, cfg, _ = _scan(repo_root)[exp_id]
    return d, cfg


def experiment_dir(exp_id: str, repo_root: Optional[str] = None) -> str:
    """Code folder (the one with ``experiment.py``) of experiment id ``exp_id``."""
    return paths(exp_id, repo_root)[0]


def legacy_names(exp_id: str, repo_root: Optional[str] = None) -> List[str]:
    """Legacy FlyProjection script names listed under ``legacy:`` in the experiment's YAML (may be empty)."""
    return _scan(repo_root)[exp_id][2]


def family(exp_id: str) -> str:
    """Family of an experiment id: its first path component (``trail`` for
    ``trail/closed_loop_trail/blueback``), or ``""`` for a top-level id.
    """
    return exp_id.split("/")[0] if "/" in exp_id else ""


def _ensure_importable(repo_root: str) -> None:
    if repo_root not in sys.path:
        sys.path.insert(0, repo_root)


def load_experiment_class(exp: str, repo_root: Optional[str] = None):
    """Import the leaf module and return its single Experiment subclass.

    ``exp`` is an experiment id, a leaf name, or a path to the experiment folder."""
    from .base import Experiment

    repo_root = repo_root or REPO_ROOT
    code_dir = os.path.abspath(exp) if os.path.isdir(exp) else experiment_dir(resolve(exp, repo_root), repo_root)
    rel = os.path.relpath(code_dir, experiments_root(repo_root)).replace(os.sep, "/")
    _ensure_importable(repo_root)
    modname = "experiments." + rel.replace("/", ".") + ".experiment"
    mod = importlib.import_module(modname)
    classes = [
        c for _, c in inspect.getmembers(mod, inspect.isclass)
        if issubclass(c, Experiment) and c is not Experiment and c.__module__ == mod.__name__
    ]
    if len(classes) != 1:
        raise RuntimeError(f"{mod.__file__} must define exactly one Experiment subclass, found {[c.__name__ for c in classes]}")
    cls = classes[0]
    if cls.LOOP not in ("closed", "open", "mixed"):
        raise RuntimeError(f"{cls.__name__} must set LOOP = 'closed' | 'open' | 'mixed' (got {cls.LOOP!r})")
    return cls


def describe(exp_id: str, repo_root: Optional[str] = None) -> dict:
    """Static facts about an experiment, for metadata and the run form."""
    cls = load_experiment_class(exp_id, repo_root)
    doc = (inspect.getdoc(sys.modules[cls.__module__]) or "").strip().split("\n\n")[0]
    legacy = legacy_names(exp_id, repo_root)
    duration = schedule = setup_error = None
    try:  # dry setup (no flies, empty balancing history) for the planned schedule
        import tempfile

        from ..utils.config_loader import load_config
        from .base import ExperimentContext

        cfg = load_config(exp_id, repo_root or REPO_ROOT)
        e = cfg["experiment"]
        exp = cls(ExperimentContext(e, cfg, 75.0, int(e.get("n_targets", 1)), 0, tempfile.gettempdir(), lambda *a, **k: None))
        exp.setup()
        if exp.schedule is not None:
            duration, schedule = exp.schedule.total, exp.schedule.describe()
    except Exception as e:  # shown in the catalogue instead of a silent "duration unknown"
        import logging

        setup_error = f"{type(e).__name__}: {e}"
        logging.getLogger("registry").warning("dry setup of %s failed: %s", exp_id, setup_error, exc_info=True)
    return {
        "duration_s": duration,
        "setup_error": setup_error,
        "schedule": schedule,
        "id": exp_id,
        "legacy": legacy,
        "class": cls.__name__,
        "loop": cls.LOOP,
        "assay": cls.ASSAY or family(exp_id) or exp_id,
        "summary": " ".join(doc.split()),
        # display hint for the run form: the experiment counterbalances its segment order
        "balanced": "balanced_order(" in inspect.getsource(sys.modules[cls.__module__]),
    }


def snapshot(exp_id: str, dest: str, repo_root: Optional[str] = None) -> dict:
    """Copy everything the experiment runs: its folder (all variant files) plus the files
    of every family folder above it (and ``experiments/__init__.py``), preserving paths
    under ``dest``. Writes ``MANIFEST.json`` (experiment, config file, sha256 per file)."""
    root = experiments_root(repo_root)
    leaf, cfg_path = paths(exp_id, repo_root)
    rel = os.path.relpath(leaf, root).replace(os.sep, "/")
    shutil.copytree(leaf, os.path.join(dest, *rel.split("/")), ignore=shutil.ignore_patterns("__pycache__"), dirs_exist_ok=True)
    parts = rel.split("/")
    for i in range(len(parts)):
        fam = os.path.join(root, *parts[:i])
        out = os.path.join(dest, *parts[:i])
        os.makedirs(out, exist_ok=True)
        for f in sorted(os.listdir(fam)):
            if f.endswith((".py", ".yaml", ".md")) and os.path.isfile(os.path.join(fam, f)) and (i > 0 or f == "__init__.py"):
                shutil.copy2(os.path.join(fam, f), os.path.join(out, f))
    files = {}
    for d, _, fs in os.walk(dest):
        for f in sorted(fs):
            p = os.path.join(d, f)
            rel = os.path.relpath(p, dest).replace(os.sep, "/")
            if rel != "MANIFEST.json":
                with open(p, "rb") as fh:
                    files[rel] = hashlib.sha256(fh.read()).hexdigest()
    manifest = {"experiment": exp_id, "config": os.path.relpath(cfg_path, root).replace(os.sep, "/"), "files": files}
    with open(os.path.join(dest, "MANIFEST.json"), "w") as f:
        json.dump(manifest, f, indent=2)
    return manifest
