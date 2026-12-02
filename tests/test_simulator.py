"""Experiment simulator: baked fly model, bake round trip, engine on every experiment,
rasteriser, and the simulator window."""

import os
import subprocess
import sys

import numpy as np
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from flyclopszero.experiments.registry import discover  # noqa: E402
from flyclopszero.sim.engine import DEFAULT_MODEL, SimRun  # noqa: E402
from flyclopszero.sim.flymodel import FlyModel, FlySim, measure, simulate_frames  # noqa: E402
from flyclopszero.stimulus.raster import rasterize  # noqa: E402
from flyclopszero.stimulus.scene import Scene  # noqa: E402

MODEL = FlyModel.load(DEFAULT_MODEL)


def test_baked_model_is_sane():
    p = MODEL.params
    assert p["source"]["n_sessions"] >= 5 and p["source"]["fly_hours"] > 5
    assert 0.3 < p["walk_fraction"] < 0.95 and 5 < np.median(p["speed_q"]) < 25
    rep = p["report"]
    assert abs(rep["walk_fraction"]["model"] - rep["walk_fraction"]["data"]) < 0.05
    assert np.max(np.abs(np.subtract(rep["approach_by_bin"]["model"], rep["approach_by_bin"]["data"]))) < 0.06


def test_flysim_stays_in_arena_and_moves():
    sim = FlySim(MODEL, 6, 75.0, seed=1)
    p0 = sim.pos.copy()
    rs = []
    for _ in range(3000):
        sim.step(0.02)
        rs.append(np.hypot(sim.pos[:, 0], sim.pos[:, 1]).max())
    assert max(rs) <= 75.0
    assert np.hypot(*(sim.pos - p0).T).mean() > 5.0
    f = sim.flies[0]
    assert np.isfinite([f.x, f.y, f.heading, f.speed, f.angular_velocity_smooth]).all() and f.detected


def test_bake_round_trip(tmp_path):
    """Write model-simulated tracks as a FlyCLOPS-Zero session and re-bake them."""
    import h5py

    from flyclopszero.sim.bake import bake

    dt, n = 0.05, 4
    frames = simulate_frames(MODEL, n, 70.0, 900.0, dt=dt, seed=3)
    rows, tfr = [], []
    for i, (pos, _, _) in enumerate(frames):
        tfr.append((i, int(i * dt * 1e9)))
        rows += [(i, k, True, pos[k, 0], pos[k, 1]) for k in range(n)]
    d = tmp_path / "sess"
    d.mkdir()
    with h5py.File(d / "data.h5", "w") as f:
        f["tracking"] = np.array(rows, dtype=[("frame_id", "i8"), ("id", "i4"), ("detected", "?"), ("x_mm", "f8"), ("y_mm", "f8")])
        f["tracker_frames"] = np.array(tfr, dtype=[("frame_id", "i8"), ("t_cam_ns", "i8")])
    # the assertions use the fitted bouts/speeds, not the social tuning or the report: simulate those briefly
    m = bake([str(d)], name="round trip", calib_iters=2, say=lambda *_: None, tune_sim_s=300.0, report_sim_s=300.0)
    true_wf = float(np.mean(np.concatenate([w for _, _, w in frames])))
    assert abs(m.params["walk_fraction"] - true_wf) < 0.1
    assert abs(np.median(m.params["speed_q"]) - np.median(MODEL.params["speed_q"])) < 3.0


@pytest.mark.parametrize("exp_id", discover(ROOT))
def test_every_experiment_simulates(exp_id):
    r = SimRun(exp_id, MODEL, seed=0, dt=0.05, overrides=["experiment.fit_duration_s=40"])
    while not r.finished:
        r.advance_to(r.t + 10.0)
    assert r.error is None, r.error
    assert r.t >= 39.0 and r.summary()
    assert r.scene is not None and len(r.scene.vertices()) > 0


def test_engine_reports_experiment_errors():
    r = SimRun("trail/closed_loop_trail/blueback", MODEL, seed=0)

    def boom(t, flies):
        raise ZeroDivisionError("bad design")

    r.exp.update = boom
    r.advance_to(1.0)
    assert r.finished and "ZeroDivisionError" in r.error and "t=0.00" in r.error


def test_rasterize_disk_and_gradient():
    s = Scene().disk((0, 0), 75, (0, 0, 1)).disk((20, 0), 10, (1, 0, 0)).gradient_rect((-40, -5), 20, 10, (0, 1, 0), (0, 0, 0))
    img = rasterize(s.vertices(), size=300, radius_mm=75.0)
    c = 150
    px = lambda x, y: img[int(round(c + y * 300 / 154)), int(round(c + x * 300 / 154))]  # noqa: E731
    assert tuple(px(20, 0)) == (255, 0, 0) and tuple(px(-60, 30)) == (0, 0, 255)
    g0, g1 = px(-39, 0)[1], px(-21, 0)[1]
    assert g0 > 200 and g1 < 50  # linear ramp
    assert tuple(img[2, 2]) == (25, 25, 25)  # outside the arena


def test_simulator_window_autotest(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    out = tmp_path / "sim.png"
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "simulate_experiment.py"), "strip/gradient_motion",
                        "--autotest", str(out), "--autotest-s", "3"], capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert out.exists() and "error=False" in r.stdout


def test_parse_overrides():
    from flyclopszero.sim.launcher import parse_overrides

    assert parse_overrides("") == []
    assert parse_overrides("a.b=1\n\n# note\nc=2; d.e=[1, 2]") == ["a.b=1", "c=2", "d.e=[1, 2]"]
    with pytest.raises(ValueError):
        parse_overrides("not_an_override")


def test_launcher_quick_check_and_overrides():
    """Quick check runs in a thread to the end; overrides reach the SimRun (n_targets)."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide2 import QtCore, QtWidgets

    from flyclopszero.sim.launcher import SimLauncher
    from flyclopszero.utils import theme

    app = theme.app()
    w = SimLauncher(ROOT, data_dir=None, select="static/darkness_no_stimulus")
    assert w.current() == "static/darkness_no_stimulus"
    assert "Duration" in w.details.toHtml()
    w.overrides.setPlainText("experiment.n_targets=2")
    sim = w.open_simulator()
    assert sim is not None and sim.run.n == 2
    w._apply_filter("surround trail")
    visible = [w.tree.topLevelItem(i).child(j).data(0, QtCore.Qt.UserRole)
               for i in range(w.tree.topLevelItemCount()) for j in range(w.tree.topLevelItem(i).childCount())
               if not w.tree.topLevelItem(i).child(j).isHidden()]
    assert visible and all("surround" in v and "trail" in v for v in visible)
    w.quick_check()
    import time

    t_end = time.monotonic() + 60
    while w._check is not None and time.monotonic() < t_end:
        app.processEvents(QtCore.QEventLoop.AllEvents, 50)
        time.sleep(0.02)
    assert w._check is None and "EXPERIMENT ERROR" not in w.result.toPlainText()
    w.close()
    QtWidgets.QApplication.processEvents()


def test_simulator_launcher_autotest(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    out = tmp_path / "launcher.png"
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "simulate_experiment.py"),
                        "--launcher-autotest", str(out), "--launcher-select", "strip/gradient_motion"],
                       capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert out.exists() and "selected=True window=True" in r.stdout


def test_install_shortcuts(tmp_path):
    env = dict(os.environ, FLYCLOPS_DESKTOP_DIR=str(tmp_path / "desk"), FLYCLOPS_APPS_DIR=str(tmp_path / "apps"),
               FLYCLOPS_TERMINAL="xterm -T %TITLE% -e")
    script = os.path.join(ROOT, "install_shortcuts.sh")
    r = subprocess.run(["bash", script], capture_output=True, text=True, env=env, timeout=60)
    assert r.returncode == 0, r.stderr
    names = {"FlyCLOPS-Experiments.desktop": "run_experiments.sh", "FlyCLOPS-Calibration.desktop": "calibrate.sh",
             "FlyCLOPS-Verify.desktop": "calibrate.sh --verify", "FlyCLOPS-Simulator.desktop": "simulate.sh"}
    for d in ("desk", "apps"):
        for f, cmd in names.items():
            text = (tmp_path / d / f).read_text()
            exec_line = next(l for l in text.splitlines() if l.startswith("Exec="))
            assert exec_line.endswith(os.path.join(ROOT, cmd)), exec_line
            icon = next(l for l in text.splitlines() if l.startswith("Icon="))[5:]
            assert os.path.isfile(icon)
    assert "--verify" not in (tmp_path / "desk" / "FlyCLOPS-Calibration.desktop").read_text()
    r = subprocess.run(["bash", script, "--uninstall"], capture_output=True, text=True, env=env, timeout=60)
    assert r.returncode == 0 and not list((tmp_path / "desk").glob("*.desktop"))
    assert not list((tmp_path / "apps").glob("*.desktop"))
