"""Calibration: legacy method reproduces stored legacy results; simulated rig end to end."""

import json
import os
import subprocess
import sys

import h5py
import numpy as np
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from flyclopszero.calibration import legacy_method as L  # noqa: E402
from flyclopszero.calibration.model import load_calibration  # noqa: E402

LEGACY = "/mnt/sda1/Rishika/FlyProjection/configs/rig_config.json"


def test_fit_circle():
    t = np.linspace(0, 2 * np.pi, 7, endpoint=False)
    c, r = L.fit_circle(np.c_[3 + 5 * np.cos(t), -2 + 5 * np.sin(t)])
    assert np.allclose(c, [3, -2]) and np.isclose(r, 5)


def test_ring_interpolation_count():
    m = L.detail_markers((500, 400), 300, 6)
    assert len(m) == 18 and len(L.interpolate_rings(m, 6)) == 198


@pytest.mark.skipif(not os.path.exists(LEGACY), reason="legacy rig_config.json not available")
def test_reproduces_legacy_calibration():
    d = json.load(open(LEGACY))
    icam = L.interpolate_rings(np.array(d["projection_space_detail_markers"], float), 6)
    iproj = L.interpolate_rings(np.array(d["projector_space_detail_markers"], float), 6)
    assert np.abs(icam - np.array(d["interpolated_projection_space_detail_markers"])).max() < 0.05
    assert np.abs(iproj - np.array(d["interpolated_projector_space_detail_markers"])).max() < 0.05


def test_simulated_calibration_end_to_end(tmp_path):
    out = str(tmp_path / "sim.h5")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "run_calibration.py"), "--simulate", "--out", out], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout + r.stderr
    cal = load_calibration(out)
    from run_calibration import SimulatedRig  # ground truth
    from flyclopszero.utils.config_loader import load_rig_config

    cwd = os.getcwd()
    os.chdir(ROOT)
    cfg = load_rig_config()
    os.chdir(cwd)
    cfg["_projector_size"] = cal.projector_size
    rig = SimulatedRig(cfg)
    w, h = cal.projector_size
    yy, xx = np.mgrid[0:h:8, 0:w:8]
    q = np.c_[xx.ravel(), yy.ravel()].astype(float)
    truth = rig.cam_of_projector_point(q)
    est = cal.proj_to_cam[yy.ravel(), xx.ravel()]
    ok = est[:, 0] >= 0
    # inside the calibrated arena the composite map must match the true geometry
    inside = ok & (np.linalg.norm(truth - cal.arena_center_px, axis=1) < 0.8 * cal.arena_radius_px)
    err_mm = np.linalg.norm(est[inside] - truth[inside], axis=1) * cal.mm_per_px
    assert inside.sum() > 1000
    assert np.median(err_mm) < 0.3, np.median(err_mm)
    with h5py.File(out) as f:
        assert f.attrs["method"] == "distortion"


def test_engine_simulated_end_to_end(tmp_path):
    from flyclopszero.calibration.procedure import CalibrationEngine
    from flyclopszero.calibration.rig import SimulatedRig

    rig = SimulatedRig(glare_angle=0)
    E = CalibrationEngine(rig, {"offset_x": 268, "offset_y": 12}, log=lambda m: None)
    rig.set_backlight(True)  # step 2: position + ROI on the (off-centre) arena
    E.full_sensor()
    E.auto_exposure_scene()
    pos = E.camera_position()
    E.apply_roi(center=pos["center"], radius=pos["radius"])
    rig.set_backlight(False)
    E.auto_exposure()
    E.set_projector_circle((520, 400), 320)
    # arena edges: coating from IR (automatic), machined rim from clicks on the marker line
    E.ir_coating_edge()
    off = np.array(rig.roi_offset)
    assert np.hypot(*(E.coating[0] - (rig.arena_c - off))) < 1.5 and abs(E.coating[1] - rig.arena_r) < 1.5
    E.capture_rim_image()
    marks = E.find_rim_marks()
    assert len(marks) == len(rig.marker_angles)
    E.set_machined_edge(marks)
    assert abs(E.cr - rig.machined_r) < 0.5
    E.run_apriltag()
    E.markers_image()
    E.detect_markers_auto()
    assert np.abs(E.cam_markers - rig.cam_of_projector_point(E.proj_markers)).max() < 6
    E.run_chessboard()
    E.build_maps()
    ver = E.verify()
    assert E.method == "distortion" and ver["distortion"]["rms_mm"] < 0.4
    rad = E.radial_grid_check(with_arena=False)
    assert not rad["pass"] and rad["rms_mm"] < 0.4, rad["message"]  # legacy 18-marker map: ~0.2-0.4 mm, correctly rejected
    E.verify()  # re-verifying after a radial check must not trip over the radial entry
    E.measure_uniformity(n_frames=2)
    E.verify_uniformity(n_frames=2)
    u = E.uniformity
    assert np.allclose(u.gamma, rig.gamma, atol=0.1)
    for c in ("red", "green", "blue"):
        assert u.metrics_after[c]["cv"] < 0.3 * u.metrics_before[c]["cv"]
    out = E.save(out=str(tmp_path / "e.h5"), root=str(tmp_path), simulated=True)
    cal = load_calibration(out)
    assert cal.flatfield is not None and cal.flatfield.shape == (800, 1280, 3)
    assert abs(cal.arena_radius_px - rig.machined_r) < 0.5 and abs(cal.mask_radius_px - rig.arena_r) < 1.5
    # edges-only update of an existing file keeps the maps and rewrites both circles
    out2 = E.save_edges(out, out=str(tmp_path / "e_edges.h5"), root=str(tmp_path))
    cal2 = load_calibration(out2)
    assert np.array_equal(cal2.proj_to_cam, cal.proj_to_cam) and abs(cal2.mask_radius_px - cal.mask_radius_px) < 1e-6


def test_gui_autotest(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    out = str(tmp_path / "gui.h5")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "calibrate.py"), "--autotest", str(tmp_path / "shots"), "--out", out], capture_output=True, text=True, timeout=600, env=env)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert os.path.exists(out), r.stdout[-2000:]
    assert "save failed" not in r.stdout and "saved: None" not in r.stdout, r.stdout[-2000:]
    import h5py

    with h5py.File(out, "r") as f:  # a complete calibration, not a partial file
        for k in ("proj_to_cam", "dense_camera_dots", "dense_projector_dots", "machined_edge_points", "uniformity_profile", "flatfield"):
            assert k in f, k
        assert "coating_radius_px" in f.attrs and f.attrs["method"] == "dense"
    assert len(os.listdir(tmp_path / "shots")) >= 12
    # verification mode against the calibration just produced must pass
    rv = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "calibrate.py"), "--verify", "--calibration", out, "--autotest", str(tmp_path / "vshots")], capture_output=True, text=True, timeout=600, env=env)
    assert rv.returncode == 0, rv.stdout[-2000:] + rv.stderr[-2000:]
    assert "overall_pass: True" in rv.stdout, rv.stdout[-2000:]


def test_camera_position_and_roi():
    from flyclopszero.calibration.procedure import CalibrationEngine
    from flyclopszero.calibration.rig import SimulatedRig

    rig = SimulatedRig()
    E = CalibrationEngine(rig, {}, log=lambda m: None)
    rig.set_backlight(True)
    E.full_sensor()
    E.auto_exposure_scene()
    pos = E.camera_position()
    assert np.allclose(pos["center"], rig.arena_c, atol=2) and abs(pos["radius"] - rig.arena_r) < 3
    roi = E.apply_roi(center=pos["center"], radius=pos["radius"])
    assert roi["offset_x"] % 4 == 0 and abs(roi["offset_x"] + 1024 - rig.arena_c[0]) <= 4
    assert np.allclose(E.cc + [roi["offset_x"], roi["offset_y"]], rig.arena_c, atol=2)


def test_focus_scores_monotonic():
    from flyclopszero.calibration.procedure import CalibrationEngine
    from flyclopszero.calibration.rig import SimulatedRig

    rig = SimulatedRig()
    E = CalibrationEngine(rig, {}, log=lambda m: None)
    rig.set_backlight(True)
    rig.set_exposure(7000)
    oc = rig.focus_object - np.array(rig.roi_offset)
    box = (oc[0] - 40, oc[1] - 40, oc[0] + 40, oc[1] + 40)
    scores = []
    for blur in (0, 1, 2, 4):
        rig.cam_defocus = blur
        scores.append(E.focus_score(rig.latest(), box))
    assert all(a > b for a, b in zip(scores, scores[1:])), scores


def test_dense_registration_and_verification_suite():
    """Current wizard path: automatic projector arena, chessboard, dense dots only (no legacy
    markers), dense map, and the independent verification suite (held-out lattice, radial
    grid, multi-scale chessboards) - checked against the simulator's ground truth."""
    from flyclopszero.calibration.procedure import CalibrationEngine
    from flyclopszero.calibration.rig import SimulatedRig

    rig = SimulatedRig(glare_angle=0)
    E = CalibrationEngine(rig, {}, log=lambda m: None)
    rig.set_backlight(True)
    E.full_sensor()
    E.estimate_experiment_exposure()
    pos = E.camera_position()
    E.apply_roi(center=pos["center"], radius=pos["radius"])
    rig.set_backlight(False)
    E.auto_exposure()
    E.ir_coating_edge()
    E.capture_rim_image()
    E.set_machined_edge(E.find_rim_marks())
    r = E.register()
    assert r["n_detected"] == r["n_dots"] and not r["edge_gaps_deg"]
    E.build_maps()
    assert list(E.maps) == ["dense"] and E.cam_markers is None
    E.verify()
    assert E.method == "dense" and E.verification["dense"]["rms_mm"] < 0.1  # exact AA board (legacy drawing: ~0.15 floor)
    suite = E.verify_all()
    assert suite["pass"], {k: v.get("message") for k, v in suite.items() if isinstance(v, dict)}
    assert suite["heldout"]["rms_mm"] < 0.05 and suite["heldout"]["outer_radius_mm"] > E.coating[1] * E.arena_mm / E.cr - 2.0
    assert suite["multiboard"]["boards_found"] >= 18
    # held-out error tracks the true map error (simulator ground truth)
    p2c = E.maps["dense"]
    yy, xx = np.mgrid[0 : p2c.shape[0] : 8, 0 : p2c.shape[1] : 8]
    q = np.c_[xx.ravel(), yy.ravel()].astype(float)
    cam = p2c[yy, xx].reshape(-1, 2)
    ok = cam[:, 0] >= 0
    true = rig.cam_of_projector_point(q[ok])
    inside = np.hypot(*(cam[ok] - E.coating[0]).T) < E.coating[1]
    err = np.linalg.norm(cam[ok][inside] - true[inside], axis=1) * E.arena_mm / E.cr
    assert np.sqrt(np.mean(err**2)) < 0.03
    # projector arena = coating edge mapped through the map
    before = E.pc.copy()
    E.adopt_derived_projector_circle()
    assert "projector_rim_circle" in E.report and np.hypot(*(E.pc - before)) < 40


def test_uniformity_correction_with_flattening_projector_response():
    """Real DLP projectors respond less than a power law near full white; the one-shot
    power-law correction then under-acts (real rig: CV 3.1 % -> 2.3 %). The per-pixel response
    inversion must flatten the field anyway."""
    from flyclopszero.calibration.procedure import CalibrationEngine
    from flyclopszero.calibration.rig import SimulatedRig

    rig = SimulatedRig(glare_angle=0)
    E = CalibrationEngine(rig, {}, log=lambda m: None)
    rig.set_backlight(True)
    E.full_sensor()
    E.estimate_experiment_exposure()
    pos = E.camera_position()
    E.apply_roi(center=pos["center"], radius=pos["radius"])
    rig.set_backlight(False)
    E.auto_exposure()
    E.ir_coating_edge()
    E.capture_rim_image()
    E.set_machined_edge(E.find_rim_marks())
    E.register()
    E.build_maps()
    E.verify()
    rig.top_knee, rig.knee_slope = 0.8, 0.25
    u = E.measure_uniformity(n_frames=2)
    assert u.method == "per-pixel response inversion"
    E.verify_uniformity(n_frames=2)
    for c in ("red", "green", "blue"):
        assert u.metrics_before[c]["cv"] > 0.04 and u.metrics_after[c]["cv"] < 0.005, (c, u.metrics_before[c], u.metrics_after[c])
    E.refine_uniformity(iterations=1, n_frames=2)  # must not diverge
    assert all(u.metrics_after[c]["cv"] < 0.005 for c in ("red", "green", "blue"))


def test_registration_waits_for_cool_projector():
    """Bright full fields heat the projector (image grows / shifts ~0.1 mm); registration must
    wait out the cool-down after them, and not wait after dark or dim content."""
    import time

    from flyclopszero.calibration.procedure import CalibrationEngine
    from flyclopszero.calibration.rig import SimulatedRig

    rig = SimulatedRig()
    E = CalibrationEngine(rig, {}, log=lambda m: None)
    assert E.cooldown_s == 0.0  # simulator: no heat
    E.cooldown_s = 0.6
    E.show_white(0.4)  # dim: does not count
    assert E.wait_for_cool_projector() == 0.0
    E.show_white(1.0)
    t = time.monotonic()
    waited = E.wait_for_cool_projector()
    assert waited > 0.4 and time.monotonic() - t >= 0.4
    assert E.wait_for_cool_projector() == 0.0  # already cool
