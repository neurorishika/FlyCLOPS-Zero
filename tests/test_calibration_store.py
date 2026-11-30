"""Calibration store (calibration/store.py): immutable entries, one active, lineage, lookups,
and the config glue that makes runs use the active calibration with its own ROI / exposure."""

import os
import stat

import numpy as np
import pytest

from flyclopszero.calibration.model import Calibration, load_calibration, save_calibration
from flyclopszero.calibration.store import CalibrationStore, apply_to_config, sha1_of


def _cal_file(path, offset=(260, 8), exposure=8091.0, simulated=False, tag=0.0):
    p2c = np.full((8, 10, 2), 3.0 + tag, np.float32)
    cal = Calibration(camera_size=(2048, 2048), projector_size=(10, 8), arena_center_px=np.array([1024.0, 1024.0]),
                      arena_radius_px=968.0, arena_radius_mm=75.0, proj_to_cam=p2c, method="dense")
    save_calibration(str(path), cal, {"camera_offset_x": offset[0], "camera_offset_y": offset[1], "experiment_exposure_us": exposure,
                                      "simulated": simulated})
    return str(path)


def test_store_lifecycle(tmp_path):
    st = CalibrationStore(str(tmp_path / "rig" / "calibrations"))
    a = st.add(_cal_file(tmp_path / "a.h5"), "full", notes="first", created="2026-11-30T11:13:11", status="active")
    assert a == "20261130-111311-full" and st.active_id() == a
    pa = st.path(a)
    assert not os.stat(pa).st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)  # stored read-only
    assert os.path.exists(str(tmp_path / "a.h5"))  # copied, not moved, unless asked
    # a derived calibration: new entry with its parent; activating it supersedes the old one
    b = st.add(_cal_file(tmp_path / "b.h5", exposure=8500.0, tag=1.0), "ff", parent=a, created="2026-11-30T11:54:14", move=True)
    assert st.get(b)["status"] == "candidate" and st.active_id() == a and not os.path.exists(str(tmp_path / "b.h5"))
    st.activate(b)
    assert st.active_id() == b and st.get(a)["status"] == "superseded" and st.get(b)["parent"] == a
    # lookups: "active", unique prefix, file path, old name, sha1
    assert st.resolve("active") == st.resolve(None) == st.path(b)
    assert st.resolve("20261130-1154") == st.path(b)
    assert st.resolve(pa) == pa
    assert st.resolve("calibrations/b.h5") == st.path(b)  # old repo path of a moved file
    assert st.find_sha1(sha1_of(pa))["id"] == a
    with pytest.raises(KeyError):
        st.get("20261130")  # ambiguous prefix
    # refused: duplicates, simulated, rejecting the active one, activating a rejected one
    with pytest.raises(ValueError, match="already stored"):
        st.add(pa, "full")
    with pytest.raises(ValueError, match="simulated"):
        st.add(_cal_file(tmp_path / "s.h5", simulated=True, tag=2.0), "full")
    with pytest.raises(ValueError, match="active"):
        st.set_status(b, "rejected")
    st.set_status(a, "rejected", reason="test")
    with pytest.raises(ValueError, match="rejected"):
        st.activate(a)
    assert [h["event"] for h in st.get(a)["history"]] == ["stored", "activated", "superseded", "rejected"]


def test_config_uses_the_active_calibration_with_its_roi_and_exposure(tmp_path):
    st = CalibrationStore(str(tmp_path / "calibrations"))
    cid = st.add(_cal_file(tmp_path / "a.h5", offset=(256, 4), exposure=9200.0), "full", status="active")
    cfg = {"rig": {"state_dir": str(tmp_path), "calibration": "active"}, "camera": {"offset_x": 0, "offset_y": 0, "exposure_us": 1}}
    apply_to_config(cfg)
    assert cfg["rig"]["calibration"] == st.path(cid) and cfg["rig"]["calibration_id"] == cid
    assert (cfg["camera"]["offset_x"], cfg["camera"]["offset_y"], cfg["camera"]["exposure_us"]) == (256, 4, 9200)
    assert load_calibration(cfg["rig"]["calibration"]).camera_offset == (256, 4)
    # a file outside the store: used as is, with the ROI / exposure it records
    other = _cal_file(tmp_path / "other.h5", offset=(268, 12), exposure=7000.0, tag=3.0)
    cfg = {"rig": {"state_dir": str(tmp_path), "calibration": other}, "camera": {"offset_x": 1, "offset_y": 2, "exposure_us": 3}}
    apply_to_config(cfg)
    assert cfg["rig"]["calibration"] == other and cfg["rig"]["calibration_id"] is None
    assert (cfg["camera"]["offset_x"], cfg["camera"]["offset_y"], cfg["camera"]["exposure_us"]) == (268, 12, 7000)
    # --set rig.calibration=<id or file> re-resolves (calibration and its ROI) before other overrides
    from flyclopszero.run.session import apply_overrides

    cfg = {"rig": {"state_dir": str(tmp_path), "calibration": "active"}, "camera": {"offset_x": 0, "offset_y": 0, "exposure_us": 1}, "experiment": {}}
    apply_to_config(cfg)
    apply_overrides(cfg, {"set": [f"rig.calibration={other}", "camera.exposure_us=5000"]})
    assert cfg["rig"]["calibration"] == other and cfg["camera"]["offset_x"] == 268 and cfg["camera"]["exposure_us"] == 5000
    # no store on this machine: a clear error instead of a path that does not exist ...
    cfg = {"rig": {"state_dir": str(tmp_path / "nowhere"), "calibration": "active"}, "camera": {}, "experiment": {}}
    apply_to_config(cfg)
    assert "no calibration store" in cfg["rig"]["calibration_error"]
    # ... and a file works there too (--set rig.calibration=<file>), with its own ROI
    apply_overrides(cfg, {"set": [f"rig.calibration={other}"]})
    assert "calibration_error" not in cfg["rig"] and cfg["rig"]["calibration"] == other and cfg["camera"]["offset_x"] == 268


def test_engine_saves_into_the_store(tmp_path):
    """The wizard's save path: staged file moved into a new entry, with the session log; a
    simulated save never enters the store."""
    from flyclopszero.calibration.procedure import CalibrationEngine

    st = CalibrationStore(str(tmp_path / "calibrations"))
    E = CalibrationEngine.__new__(CalibrationEngine)
    E.store, E.log_path = st, str(tmp_path / "wizard.log")
    open(E.log_path, "w").write("session log\n")
    E.log = lambda m: None
    out = E._out_path(None, "calibration_x.h5", str(tmp_path), simulated=False)
    assert os.path.dirname(out) == os.path.join(st.root, ".incoming")
    _cal_file(out)
    final = E._store_result(out, "full", activate=True, notes="n")
    cid = st.active_id()
    assert final == st.path(cid) and not os.path.exists(out)
    assert open(os.path.join(st.root, cid, "wizard.log")).read() == "session log\n"
    # an update of it records the parent
    upd = E._out_path(None, "calibration_x_ff.h5", str(tmp_path), simulated=False)
    _cal_file(upd, tag=5.0)
    final2 = E._store_result(upd, "ff", activate=False, parent_src=final)
    e2 = st.find_sha1(sha1_of(final2))
    assert e2["parent"] == cid and e2["status"] == "candidate" and st.active_id() == cid
    sim = E._out_path(None, "calibration_sim.h5", str(tmp_path), simulated=True)
    assert not sim.startswith(st.root)
    _cal_file(sim, simulated=True, tag=6.0)
    assert E._store_result(sim, "full", activate=True, simulated=True) == sim and len(st.entries()) == 2


def test_console_calibration_status(tmp_path):
    """The run console's setup line: active calibration, age, last verification (good / warn / bad)."""
    import json

    from flyclopszero.calibration.store import calibration_status

    (tmp_path / "config.yaml").write_text(f"rig:\n  state_dir: {tmp_path}\n  calibration: active\n")
    st = CalibrationStore(str(tmp_path / "calibrations"))
    cid = st.add(_cal_file(tmp_path / "a.h5"), "full", status="active")
    s = calibration_status(str(tmp_path))
    assert s["id"] == cid and s["level"] == "warn" and "not verified yet" in s["text"]
    rep = tmp_path / "verify_20991231_120000.json"  # (future date: age < 0 days -> recent)
    rep.write_text(json.dumps({"roi": {"pass": True}, "uniformity": {"pass": True}, "overall_pass": True}))
    st.add_verification(cid, str(rep))
    s = calibration_status(str(tmp_path))
    assert s["level"] == "good" and "passed" in s["text"]
    rep2 = tmp_path / "verify_20991231_130000.json"
    rep2.write_text(json.dumps({"roi": {"pass": True}, "uniformity": {"pass": False}, "overall_pass": False}))
    st.add_verification(cid, str(rep2))
    s = calibration_status(str(tmp_path))
    assert s["level"] == "bad" and "FAILED (uniformity)" in s["text"]
    # a --set rig.calibration=<id> override: the line shows that one
    cid2 = st.add(_cal_file(tmp_path / "b.h5", tag=9.0), "ff", parent=cid)
    s = calibration_status(str(tmp_path), ref=cid2)
    assert s["id"] == cid2 and s["status"] == "candidate" and s["level"] == "warn" and "--set override (candidate" in s["text"]
    (tmp_path / "config.yaml").write_text(f"rig:\n  state_dir: {tmp_path / 'none'}\n  calibration: active\n")
    assert calibration_status(str(tmp_path))["level"] == "bad"
