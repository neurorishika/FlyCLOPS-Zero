"""Config validation: unknown keys are rejected instead of silently running on defaults."""

from __future__ import annotations

import glob
import os
import re

import pytest
import yaml

from flyclopszero.experiments.registry import REPO_ROOT, discover, paths
from flyclopszero.utils.config_loader import load_config, load_rig_config, set_dotted
from flyclopszero.utils.config_schema import EXPERIMENT_FRAMEWORK_KEYS, LEAF, OPEN, ConfigError, schema, validate, validate_experiment_file


def _rig():
    return load_rig_config(REPO_ROOT)


def test_rig_config_and_every_experiment_validate():
    validate(_rig())
    for exp_id in discover(REPO_ROOT):
        load_config(exp_id, REPO_ROOT)


def test_unknown_rig_key_rejected_with_suggestion():
    cfg = _rig()
    cfg["display"]["late_latch_m"] = 3
    with pytest.raises(ConfigError, match=r"display\.late_latch_m.*late_latch_ms"):
        validate(cfg)
    cfg = _rig()
    cfg["tracker"]["treshold_value"] = 40
    with pytest.raises(ConfigError, match="threshold_value"):
        validate(cfg)
    cfg = _rig()
    cfg["_runtime"] = 1  # supervisor-added keys are allowed
    cfg["realtime"]["sched_fifo"] = {"tracker": 50}  # open mapping
    validate(cfg)


def test_experiment_file_cannot_change_the_rig():
    validate_experiment_file({"experiment": {"stim_s": 1}, "legacy": "x"}, "e.yaml")
    with pytest.raises(ConfigError, match="display"):
        validate_experiment_file({"experiment": {}, "display": {"gain": [1, 1, 1]}}, "e.yaml")


def test_set_dotted_strict():
    cfg = load_config("trail/closed_loop_trail/blueback", REPO_ROOT)
    set_dotted(cfg, "experiment.stim_s", "960")
    set_dotted(cfg, "experiment.init_timeout_s", "0")  # framework key, default in code
    set_dotted(cfg, "display.gain[1]", "0.9")
    set_dotted(cfg, "tracker.accel_noise_px_s2", "2000")  # schema key absent from config.yaml
    set_dotted(cfg, "realtime.sched_fifo.tracker", "50")
    assert cfg["experiment"]["stim_s"] == 960 and cfg["display"]["gain"][1] == 0.9
    for bad, hint in (("experiment.stim_seconds", "stim_s"), ("display.late_latch_m", "late_latch_ms"),
                      ("camera.exposure", "exposure_us"), ("display.gain[7]", r"\[7\]"), ("_metadata.x", "runtime")):
        with pytest.raises(ConfigError, match=hint):
            set_dotted(cfg, bad, "1")
    set_dotted(cfg, "experiment.brand_new", "1", strict=False)  # explicit opt-out
    assert cfg["experiment"]["brand_new"] == 1


# ---------------------------------------------------------------- code <-> schema drift
_SECTION_VARS = {  # variable name used for a config section in processes/ -> schema path
    "dcfg": ("display",),
    "tcfg": ("tracker",),
    "rcfg": ("recording", "camera"),
    "cam_cfg": ("camera",),
    "ir": ("hardware", "ir_backlight"),
    "led": ("hardware", "led_panel"),
}


def _node(path):
    n = schema()
    for p in path:
        n = n[p]
    return n


def test_every_key_the_code_reads_is_in_the_schema():
    files = glob.glob(os.path.join(REPO_ROOT, "processes", "*.py")) + [os.path.join(REPO_ROOT, "src", "flyclopszero", "run", "session.py")]
    missing = []
    for f in files:
        src = open(f).read()
        for var, path in _SECTION_VARS.items():
            node = _node(path)
            for k in re.findall(rf"\b{var}\.get\(\"([a-z_0-9]+)\"", src):
                if k not in node and k != "n_targets":  # tracker n_targets comes from experiment.n_targets
                    missing.append(f"{os.path.basename(f)}: {'.'.join(path)}.{k}")
        for k in re.findall(r"\becfg\.get\(\"([a-z_0-9]+)\"", src):
            if k not in EXPERIMENT_FRAMEWORK_KEYS:
                missing.append(f"{os.path.basename(f)}: experiment.{k} (add to EXPERIMENT_FRAMEWORK_KEYS)")
    for f in glob.glob(os.path.join(REPO_ROOT, "src", "flyclopszero", "camera", "*.py")):
        for k in re.findall(r"cfg\.get\(\"([a-z_0-9]+)\"", open(f).read()):
            if k not in schema()["camera"] and k != "realtime":
                missing.append(f"{os.path.basename(f)}: camera.{k}")
    assert not missing, missing


def _yaml_keys(d, out):
    for k, v in d.items():
        out.add(k)
        if isinstance(v, dict):
            _yaml_keys(v, out)
        elif isinstance(v, list):
            for x in v:
                if isinstance(x, dict):
                    _yaml_keys(x, out)
    return out


def test_every_experiment_key_is_read_by_some_code():
    """A key in an experiment YAML that no code mentions is a typo or dead parameter."""
    exp_root = os.path.join(REPO_ROOT, "experiments")
    fw = "".join(open(f).read() for f in glob.glob(os.path.join(REPO_ROOT, "src", "flyclopszero", "**", "*.py"), recursive=True))
    unused = []
    for exp_id in discover(REPO_ROOT):
        code_dir, cfg_path = paths(exp_id, REPO_ROOT)
        code = fw
        d = code_dir
        while os.path.commonpath([d, exp_root]) == exp_root:
            code += "".join(open(f).read() for f in glob.glob(os.path.join(d, "*.py")))
            if d == exp_root:
                break
            d = os.path.dirname(d)
        data = yaml.safe_load(open(cfg_path)) or {}
        for k in sorted(_yaml_keys(data.get("experiment") or {}, set())):
            if not re.search(rf"\b{re.escape(str(k))}\b", code):
                unused.append(f"{exp_id}: {k}")
    assert not unused, unused


def test_schema_nodes_well_formed():
    def walk(n):
        if n in (LEAF, OPEN):
            return
        assert isinstance(n, dict)
        for v in n.values():
            walk(v)

    walk(schema())
