"""Config loading: root ``config.yaml`` (rig) deep-merged with ``experiments/<name>/config.yaml``."""

from __future__ import annotations

import os
from typing import Any, Dict

import yaml


def deep_merge(override: Dict, base: Dict) -> Dict:
    """Recursively merge ``override`` into ``base`` (override wins). Mutates and returns base."""
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            deep_merge(value, base[key])
        else:
            base[key] = value
    return base


def load_config(experiment_name: str, root: str = ".") -> Dict[str, Any]:
    base_path = os.path.join(root, "config.yaml")
    exp_path = os.path.join(root, "experiments", experiment_name, "config.yaml")
    with open(base_path) as f:
        cfg = yaml.safe_load(f) or {}
    if os.path.exists(exp_path):
        with open(exp_path) as f:
            deep_merge(yaml.safe_load(f) or {}, cfg)
    cfg.setdefault("experiment", {})
    return cfg


def set_dotted(cfg: Dict[str, Any], key: str, value: str) -> None:
    """``set_dotted(cfg, "experiment.segments[0].duration_s", "960")`` (value parsed as YAML)."""
    import re

    tokens = []
    for part in key.split("."):
        m = re.fullmatch(r"([^\[\]]+)((?:\[\d+\])*)", part)
        if not m:
            raise ValueError(f"bad key {key!r}")
        tokens.append(m.group(1))
        tokens += [int(i) for i in re.findall(r"\[(\d+)\]", m.group(2))]
    d: Any = cfg
    for tok, nxt in zip(tokens[:-1], tokens[1:]):
        if isinstance(tok, int):
            d = d[tok]
        else:
            if tok not in d or d[tok] is None:
                d[tok] = [] if isinstance(nxt, int) else {}
            d = d[tok]
    d[tokens[-1]] = yaml.safe_load(value)
