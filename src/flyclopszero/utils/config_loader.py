"""Config loading: root ``config.yaml`` (rig) deep-merged with ``experiments/<family>/<name>/config.yaml``."""

from __future__ import annotations

import os
from typing import Any, Dict

import yaml

from .config_schema import validate, validate_experiment_file, validate_override


def deep_merge(override: Dict, base: Dict) -> Dict:
    """Recursively merge ``override`` into ``base`` (override wins). Mutates and returns base."""
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            deep_merge(value, base[key])
        else:
            base[key] = value
    return base


def load_rig_config(root: str = ".") -> Dict[str, Any]:
    """Only the root ``config.yaml`` (rig, data_dir, metadata defaults), with ``rig.calibration``
    resolved through the calibration store (``calibration/store.py``): an absolute file path,
    ``rig.calibration_id``, and the camera ROI offset / experiment exposure of that calibration."""
    with open(os.path.join(root, "config.yaml")) as f:
        cfg = yaml.safe_load(f) or {}
    cfg.setdefault("experiment", {})
    validate(cfg, "config.yaml")
    from ..calibration.store import apply_to_config

    return apply_to_config(cfg)  # rig.calibration -> file path; camera ROI / exposure from the calibration


def load_config(experiment_name: str, root: str = ".") -> Dict[str, Any]:
    """Root config deep-merged with the experiment's config. ``experiment_name`` is an
    experiment id (``trail/closed_loop_trail_blueback``) or a unique leaf name."""
    from ..experiments.registry import paths, resolve

    exp_id = resolve(experiment_name, os.path.abspath(root))
    _, exp_path = paths(exp_id, os.path.abspath(root))
    cfg = load_rig_config(root)
    with open(exp_path) as f:
        exp_cfg = yaml.safe_load(f) or {}
    validate_experiment_file(exp_cfg, exp_path)
    exp_cfg.pop("legacy", None)
    deep_merge(exp_cfg, cfg)
    cfg.setdefault("experiment", {})
    return cfg


def set_dotted(cfg: Dict[str, Any], key: str, value: str, strict: bool = True) -> None:
    """``set_dotted(cfg, "experiment.segments[0].duration_s", "960")`` (value parsed as YAML).

    ``strict`` (default): the key must already exist (see ``config_schema.validate_override``),
    so a typo raises instead of adding a key nothing reads."""
    import re

    tokens = []
    for part in key.split("."):
        m = re.fullmatch(r"([^\[\]]+)((?:\[\d+\])*)", part)
        if not m:
            raise ValueError(f"bad key {key!r}")
        tokens.append(m.group(1))
        tokens += [int(i) for i in re.findall(r"\[(\d+)\]", m.group(2))]
    if strict:
        validate_override(cfg, tokens, key)
    d: Any = cfg
    for tok, nxt in zip(tokens[:-1], tokens[1:]):
        if isinstance(tok, int):
            d = d[tok]
        else:
            if tok not in d or d[tok] is None:
                d[tok] = [] if isinstance(nxt, int) else {}
            d = d[tok]
    d[tokens[-1]] = yaml.safe_load(value)
