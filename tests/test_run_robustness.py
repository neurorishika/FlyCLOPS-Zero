"""Run supervision failure modes, on the synthetic camera (hardware-free).

* tracking that never initialises ends the run (init_timeout_s) instead of waiting forever;
* SIGTERM to the supervisor = ordered shutdown, data.h5 closed;
* a supervisor killed outright (SIGKILL) does not leave stages running or the camera ring in /dev/shm;
* dropped log rows are reported, the live-view debug image is built small.
"""

from __future__ import annotations

import glob
import json
import os
import re
import signal
import subprocess
import sys
import time

import h5py
import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
EXP = "strip/gradient_motion"


def _cmd(tmp_path, *extra):
    return [sys.executable, os.path.join(ROOT, "scripts", "run_experiment.py"), EXP, "--camera", "synthetic", "--headless",
            "--no-record", "--data-dir", str(tmp_path), *extra]


def _session_dir(tmp_path, timeout=60.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        d = glob.glob(str(tmp_path / "_unassigned" / "*"))
        if d and os.path.exists(os.path.join(d[0], "logs", "logger.log")):
            return d[0]
        time.sleep(0.2)
    raise AssertionError("no session folder")


def _stage_pids(session_dir):
    pids = {}
    for f in glob.glob(os.path.join(session_dir, "logs", "*.log")):
        m = re.search(r"stage (\w+) started \(pid (\d+)\)", open(f).read())
        if m:
            pids[m.group(1)] = int(m.group(2))
    return pids


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:  # a zombie is dead for our purposes
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split()[2] != "Z"
    except OSError:
        return False


def _wait_running(session_dir, timeout=60.0):
    """Until the experiment clock has started (all stages up)."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if "experiment clock started" in open(os.path.join(session_dir, "logs", "experiment.log")).read():
                return
        except OSError:
            pass
        time.sleep(0.2)
    raise AssertionError("run did not start")


def test_init_timeout_ends_run(tmp_path):
    """Synthetic camera has 4 flies; asking for 5 used to wait forever (seen: a 60 s test run alive 12 h)."""
    t0 = time.monotonic()
    r = subprocess.run(_cmd(tmp_path, "--n-targets", "5", "--duration", "60", "--set", "camera.n_flies=4",
                            "--set", "experiment.init_timeout_s=4"), capture_output=True, text=True, timeout=120)
    assert r.returncode != 0
    assert time.monotonic() - t0 < 90
    (d,) = glob.glob(str(tmp_path / "_unassigned" / "*"))
    res = json.load(open(os.path.join(d, "experiment_result.json")))
    assert res["reason"] == "init_timeout" and not res["started"] and "4 of 5" in res["error"], res
    assert "did not initialise" in r.stdout


def test_sigterm_finalises(tmp_path):
    p = subprocess.Popen(_cmd(tmp_path, "--duration", "120"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        d = _session_dir(tmp_path)
        _wait_running(d)
        pids = _stage_pids(d)
        p.send_signal(signal.SIGTERM)
        out, _ = p.communicate(timeout=90)
    finally:
        if p.poll() is None:
            p.kill()
    assert "SIGTERM: stopping" in out and "logger exited (0)" in out, out[-2000:]
    assert not any(_alive(x) for x in pids.values())
    with h5py.File(os.path.join(d, "data.h5"), "r") as f:
        assert f["tracker_frames"].shape[0] > 0
    assert json.load(open(os.path.join(d, "experiment_result.json")))["reason"] == "stopped"
    assert not os.path.exists(f"/dev/shm/fcz_{p.pid}_cam")


def test_supervisor_killed_stages_exit(tmp_path):
    p = subprocess.Popen(_cmd(tmp_path, "--duration", "120"), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        d = _session_dir(tmp_path)
        _wait_running(d)
        pids = _stage_pids(d)
        assert {"camera", "tracker", "experiment", "renderer", "logger"} <= set(pids)
        p.kill()
        p.wait(10)
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline and any(_alive(x) for x in pids.values()):
            time.sleep(0.5)
    finally:
        for x in _stage_pids(d).values() if "d" in dir() else ():
            if _alive(x):
                os.kill(x, signal.SIGKILL)
    assert not [n for n, x in pids.items() if _alive(x)]
    assert "supervisor (pid" in open(os.path.join(d, "logs", "logger.log")).read()
    with h5py.File(os.path.join(d, "data.h5"), "r") as f:  # closed normally by the logger
        assert f["tracker_frames"].shape[0] > 0
    deadline = time.monotonic() + 10  # the resource tracker unlinks the ring once the last child is gone
    while time.monotonic() < deadline and os.path.exists(f"/dev/shm/fcz_{p.pid}_cam"):
        time.sleep(0.5)
    assert not os.path.exists(f"/dev/shm/fcz_{p.pid}_cam")


def test_dropped_rows_reported(tmp_path):
    import zmq

    from flyclopszero.analysis.summary import summarize_session
    from flyclopszero.core.bus import StreamSender
    from flyclopszero.core.tables import TableFile

    zctx = zmq.Context()
    s = StreamSender(zctx, f"ipc://{tmp_path}/nobody", hwm=5)  # nobody receives -> queue fills
    for i in range(50):
        s.send("tracking", {"i": i})
    assert s.dropped > 0 and s.dropped_by_topic == {"tracking": s.dropped}
    s.sock.setsockopt(zmq.LINGER, 0)
    s.close()
    zctx.term()
    os.makedirs(tmp_path / "logs")
    (tmp_path / "logs" / "tracker.log").write_text(f"2026-11-28 x WARNING [bus] log rows dropped: {s.dropped} {{'tracking': {s.dropped}}}\n")
    tf = TableFile(str(tmp_path / "data.h5"))
    tf.append("events", {"t_ns": 1, "source": "x", "event": "y", "data": "z"})
    tf.close()
    out = summarize_session(str(tmp_path))
    assert out["log_rows_dropped"] == {"tracker": s.dropped} and "log rows dropped" in out["text"]
    assert json.load(open(tmp_path / "summary.json"))["log_rows_dropped"] == {"tracker": s.dropped}


@pytest.mark.parametrize("size", [0, 1024, 512])
def test_debug_image_size(size):
    from flyclopszero.behavior.tracker import FlyTracker, TrackerParams
    from flyclopszero.camera.synthetic import SyntheticCamera

    H = 2048
    cam = SyntheticCamera({"fps": 100, "realtime": False, "n_flies": 2, "arena_center_px": [H / 2, H / 2], "arena_radius_px": 900,
                           "seed": 1, "width": H, "height": H})
    cam.open()
    tr = FlyTracker(TrackerParams(n_targets=2), (H, H), (H / 2, H / 2), 910)
    for i in range(60):
        g = cam.grab()
        _, dbg = tr.process(g.frame, i / 100, return_debug=True, debug_size=size)
    assert tr.initialized
    exp = H if size == 0 else size
    assert dbg.shape == (exp, exp, 3)
    k = exp / H
    for x, y in cam.truth:  # each fly is tinted red (R well above B) at its true position
        px = dbg[int(y * k), int(x * k)]
        assert int(px[2]) > int(px[0]) + 60, (x, y, px)
