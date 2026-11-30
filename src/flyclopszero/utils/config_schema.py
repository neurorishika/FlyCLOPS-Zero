"""Which configuration keys exist.

Stages read settings with ``cfg.get(key, default)``, so a misspelt key in ``config.yaml``
or ``--set`` used to run silently with the default (``display.late_latch_m: 3`` -> 5 ms).
This module lists every key the code reads; :func:`validate` rejects anything else, with
the closest valid name.

Schema nodes: ``LEAF`` (any value), ``OPEN`` (a mapping with free keys, e.g. metadata
vocabularies or per-stage CPU maps) or a dict of child nodes (a closed section).

The ``experiment:`` section is experiment-specific, so only the framework keys are listed
(:data:`EXPERIMENT_FRAMEWORK_KEYS`); experiment files may set nothing *outside*
``experiment:`` (and ``legacy:``), so an experiment can never change the rig.
Top-level keys starting with ``_`` are runtime values added by the supervisor.

Adding a config option = add it here (``tests/test_config.py`` checks that every key the
code reads with ``.get("...")`` and every key in ``config.yaml`` is listed).
"""

from __future__ import annotations

import difflib
from typing import Any, Dict, List

LEAF = "leaf"
OPEN = "open"


def _leaves(*names: str) -> Dict[str, Any]:
    return {n: LEAF for n in names}


def _tracker_keys() -> Dict[str, Any]:
    from ..behavior.tracker import TrackerParams

    keys = _leaves(*TrackerParams.__dataclass_fields__)
    # legacy aliases accepted by TrackerParams.from_config
    keys.update(_leaves("max_distance_threshold", "fallback_to_last_position", "kalman_noise_covariance",
                        "kalman_measurement_noise_covariance", "process_noise", "measurement_noise"))
    # read by processes/tracker_process.py
    keys.update(_leaves("mask_arena", "arena_mask_margin_mm", "debug_every", "debug_size", "arena_check", "arena_check_frames"))
    return keys


_RECORDER = _leaves("enabled", "scale", "codec", "preset", "qp", "crf", "lossless", "fps", "out_pix_fmt", "fragmented", "gop")

#: Framework keys of the ``experiment:`` section (processes/experiment_process.py, run/session.py).
EXPERIMENT_FRAMEWORK_KEYS = (
    "n_targets", "seed", "start_on", "min_update_hz", "max_duration_s", "init_timeout_s", "fit_duration_s",
)


def schema() -> Dict[str, Any]:
    """The full config schema: a nested dict of section -> key -> ``LEAF`` / ``OPEN`` / sub-dict.

    Built on each call (the tracker keys come from :class:`TrackerParams`).
    """
    return {
        "data_dir": LEAF,
        "unassigned_keep_days": LEAF,
        # scripts/backup_data.py, datasets/backup.py (defaults: backup.DEFAULTS)
        "backup": _leaves("enabled", "dest", "time", "calibrations", "include_archived", "include_unassigned",
                          "bwlimit_mbps", "wait_for_run_min", "stale_after_h"),
        "metadata": OPEN,
        "experiment": OPEN,  # experiment-specific; see validate_override for --set
        # calibration_id / calibration_error / calibration_original: set at load / run time (calibration/store.py), not in config.yaml
        "rig": _leaves("id", "state_dir", "calibration", "calibration_method", "calibration_id", "calibration_error", "calibration_original"),
        "camera": _leaves(
            "type", "index", "serial", "width", "height", "offset_x", "offset_y", "exposure_us", "ir_target_level",
            "max_exposure_us", "gain", "fps", "nominal_fps", "driver_buffers", "ring_slots", "pixel_format",
            # replay / synthetic camera: realtime = pace frames at the camera rate (false: as fast as possible)
            "path", "loop", "start_frame", "realtime",
            # synthetic camera
            "n_flies", "noise", "seed", "speed_px_s", "fly_length_px", "arena_center_px", "arena_radius_px",
        ),
        "tracker": _tracker_keys(),
        "display": _leaves(
            "position", "fullscreen", "sync_display", "refresh_hz", "late_latch_ms", "canvas_scale", "msaa", "mask_arena",
            "mask_margin_mm", "gain", "flatfield", "dither", "thumb_size", "preview", "preview_position", "headless",
            "projector_width", "projector_height", "finish_after_flip", "stale_scene_ms", "stale_scene_policy",
        ),
        "recording": {"camera": dict(_RECORDER), "stimulus": dict(_RECORDER)},
        "postprocess": _leaves("legacy_export", "overlay_speedup", "overlay_size"),
        "hardware": {
            "ir_backlight": _leaves("enabled", "host", "required", "off_at_end"),
            "led_panel": _leaves("enabled", "host", "port", "rows", "cols", "color", "autostart", "ssh_user", "client_dir"),
        },
        "realtime": {"cpu_affinity": OPEN, "nice": OPEN, "sched_fifo": OPEN},
        "logging": _leaves("level"),
        "calibration": _leaves("exposure_us"),  # scripts/run_calibration.py (older CLI)
    }


class ConfigError(ValueError):
    """An unknown or disallowed config key (the message lists each one, with the nearest valid name)."""

    pass


def _suggest(key: str, options) -> str:
    close = difflib.get_close_matches(key, list(options), n=1, cutoff=0.6)
    return f" (did you mean {close[0]!r}?)" if close else ""


def _walk(node: Any, value: Any, path: str, errors: List[str]) -> None:
    if node in (LEAF, OPEN) or not isinstance(value, dict):
        return
    for k, v in value.items():
        p = f"{path}.{k}" if path else str(k)
        if not path and str(k).startswith("_"):
            continue  # runtime values (_experiment_id, _metadata, ...)
        if k not in node:
            errors.append(f"unknown config key {p!r}{_suggest(str(k), node)}")
            continue
        _walk(node[k], v, p, errors)


def validate(cfg: Dict[str, Any], source: str = "config") -> None:
    """Raise :class:`ConfigError` listing every key the code does not know."""
    errors: List[str] = []
    _walk(schema(), cfg, "", errors)
    if errors:
        raise ConfigError(f"{source}: " + "; ".join(errors) + " (valid keys: src/flyclopszero/utils/config_schema.py)")


def validate_experiment_file(data: Dict[str, Any], path: str) -> None:
    """Experiment YAML may only hold ``experiment:`` and ``legacy:``: it cannot change the rig."""
    extra = sorted(set(data) - {"experiment", "legacy"})
    if extra:
        raise ConfigError(f"{path}: experiment files may only set 'experiment:' (and 'legacy:'), not {extra}; "
                          "rig settings belong in config.yaml or --set")


def validate_override(cfg: Dict[str, Any], tokens: List[Any], key: str) -> None:
    """``--set`` may only change keys that exist: a schema key for the rig sections, an
    existing key (or a framework key) for ``experiment``. Typos must not create new keys."""
    if not tokens or isinstance(tokens[0], int):
        raise ConfigError(f"--set {key}: bad key")
    if str(tokens[0]).startswith("_"):
        raise ConfigError(f"--set {key}: runtime keys cannot be set")

    def index(d: Any, i: int) -> Any:
        """Item ``i`` of list ``d``, or a ConfigError if it does not exist."""
        if not isinstance(d, list) or i >= len(d):
            raise ConfigError(f"--set {key}: index [{i}] does not exist")
        return d[i]

    if tokens[0] == "experiment":
        d: Any = cfg.get("experiment") or {}
        for depth, tok in enumerate(tokens[1:]):
            if isinstance(tok, int):
                d = index(d, tok)
                continue
            if depth == 0 and tok in EXPERIMENT_FRAMEWORK_KEYS and tok not in d:
                return  # framework key with a default in code
            if not isinstance(d, dict) or tok not in d:
                opts = list(d) if isinstance(d, dict) else []
                if depth == 0:
                    opts += list(EXPERIMENT_FRAMEWORK_KEYS)
                raise ConfigError(f"--set {key}: this experiment has no key {tok!r}{_suggest(str(tok), opts)}")
            d = d[tok]
        return

    node: Any = schema()
    d = cfg
    for tok in tokens:
        if isinstance(tok, int):
            d, node = index(d, tok), LEAF
            continue
        if node == OPEN:
            return
        if node == LEAF:
            raise ConfigError(f"--set {key}: {tok!r} is below a plain value")
        if tok not in node:
            raise ConfigError(f"--set {key}: unknown config key {tok!r}{_suggest(str(tok), node)}")
        node = node[tok]
        d = d.get(tok) if isinstance(d, dict) else None
