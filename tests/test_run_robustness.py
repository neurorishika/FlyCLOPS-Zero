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


def _rings(pid):
    """Shared-memory rings of supervisor ``pid`` (named ``fcz_<pid>_<ms>_<cam|stim>``, run/session.py)."""
    return glob.glob(f"/dev/shm/fcz_{pid}_*")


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


def test_stage_exception_fails_run(tmp_path):
    """A stage that raises sets stop itself and exits 1 only after its cleanup; the run must still be
    'failed' and name it (fault matrix: tracker/renderer/recorder/logger 'raise' ended as exit 0)."""
    env = dict(os.environ, FCZ_FAULT="tracker:raise:3")
    r = subprocess.run(_cmd(tmp_path, "--duration", "60"), capture_output=True, text=True, timeout=120, env=env)
    assert r.returncode != 0, r.stdout[-2000:]
    assert "!! stage tracker failed" in r.stdout
    (d,) = glob.glob(str(tmp_path / "_unassigned" / "*"))
    meta = json.load(open(os.path.join(d, "metadata.json"))) if os.path.exists(os.path.join(d, "metadata.json")) else None
    if meta is not None:
        assert meta["run"]["status"] == "failed"


def test_recorder_finishes_when_producer_gone():
    """After stop, a producer that never closes its stream (killed camera) must not hold the recorder:
    it waited for the supervisor's 300 s join, and after a dead supervisor ran forever."""
    import inspect

    import processes.recorder_process as rp

    assert 0 < rp.DRAIN_IDLE_S <= 10
    assert "DRAIN_IDLE_S" in inspect.getsource(rp.run)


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
    assert not _rings(p.pid)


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
    while time.monotonic() < deadline and _rings(p.pid):
        time.sleep(0.5)
    assert not _rings(p.pid)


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


def test_tables_promote_and_quarantine(tmp_path):
    """dtype from the first block (widest type), strings sized to the data, misfits kept whole."""
    from flyclopszero.core.tables import TableFile

    p = str(tmp_path / "t.h5")
    tf = TableFile(p, block=4)
    for v in (0, 0.75, 2, None):  # int then float: was stored as int, silently 0
        tf.append("a", {"x": v, "s": None})
    tf.append("a", {"x": 1, "s": "a string longer than thirty-two bytes"})  # None first, then str: used to kill the logger
    tf.maybe_flush(force=True)
    tf.append("a", {"x": 3, "s": "y" * 500})  # long string: variable-length, kept
    tf.append("a", {"x": 4, "s": "ok", "new": 1})  # key not in the table: row kept, value quarantined
    tf.append("b", {"path": None, "id": 1})
    tf.append("b", {"path": np.ones((30, 2)), "id": 2})
    tf.append("b", {"path": np.ones((5, 2)), "id": 3})  # wrong shape
    tf.append("c", {"n": 1})
    tf.maybe_flush(force=True)
    tf.append("c", {"n": 1.5})  # float into an existing int column
    tf.close()
    with h5py.File(p, "r") as f:
        a = f["a"][()]
        assert list(a["x"][:3]) == [0, 0.75, 2] and np.isnan(a["x"][3]) and len(a) == 7  # no row lost
        assert a["s"][4] == b"a string longer than thirty-two bytes" and a["s"][5] == b"y" * 500
        b = f["b"][()]
        assert list(b["id"]) == [1, 2, 3] and np.isnan(b["path"][0]).all() and (b["path"][1] == 1).all() and np.isnan(b["path"][2]).all()
        assert list(f["c"]["n"]) == [1, -1]  # misfit -> fill value, original kept in _rejected
        rej = [(r["table"].decode(), json.loads(r["values_json"])) for r in f["_rejected"][()]]
        assert ("a", {"new": 1}) in rej
        assert ("b", {"id": 3, "path": [[1.0, 1.0]] * 5}) in rej
        assert ("c", {"n": 1.5}) in rej and len(rej) == 3
        assert json.loads(f.attrs["rows_rejected"]) == {"a": 1, "b": 1, "c": 1}


def test_tables_wait_for_untyped_field(tmp_path):
    """A field that is None in every buffered row does not fix the column type until forced."""
    from flyclopszero.core.tables import TableFile

    p = str(tmp_path / "t.h5")
    tf = TableFile(p, block=2)
    for _ in range(5):
        tf.append("e", {"t": 1.0, "data": None})
    tf.maybe_flush()  # not forced: waits
    tf.append("e", {"t": 2.0, "data": "x" * 40})
    tf.close()
    with h5py.File(p, "r") as f:
        e = f["e"][()]
        assert e["data"][-1] == b"x" * 40 and e["data"][0] == b"" and len(e) == 6
        assert "_rejected" not in f


def test_block_id_unwrap():
    """GigE BlockID is 16-bit (1..65535): it wrapped after 10.1 min on the real rig (2026-11-28)."""
    from flyclopszero.camera.basler import BlockIdUnwrapper

    def run(seq):
        u = BlockIdUnwrapper()
        return [u(r) for r in seq], u.restarts

    assert run([65533, 65534, 65535, 1, 2, 4]) == ([65533, 65534, 65535, 65536, 65537, 65539], 0)  # wrap, then a drop
    assert run([65534, 65535, 0, 1]) == ([65534, 65535, 65536, 65537], 0)  # a camera that does emit 0
    assert run([65534, 2, 3]) == ([65534, 65537, 65538], 0)  # frame 1 (and 65535) dropped across the wrap
    ids, restarts = run([40000, 40001, 1, 2])  # acquisition restarted
    assert ids == [40000, 40001, 40002, 40003] and restarts == 1
    ids, restarts = run([5000, 1, 2])
    assert ids == [5000, 5001, 5002] and restarts == 1
    u = BlockIdUnwrapper()
    ids = [u(k % 65535 + 1) for k in range(3 * 65535 + 10)] + [u(r) for r in range(1, 10)]  # 3 wraps, then a restart
    assert np.all(np.diff(ids) >= 1)
    assert run([10_000_000, 10_000_001]) == ([10_000_000, 10_000_001], 0)  # extended-ID mode


def _two_fly_frames(n=300, hide=range(100, 140), jump=(0, 80)):
    """Fly A walks right at 300 px/s, vanishes for 0.4 s and reappears displaced by ``jump``
    (off its predicted path, beyond the 25 px gate); fly B sits still far away."""
    import cv2

    H = 1024
    for i in range(n):
        img = np.full((H, H), 200, np.uint8)
        ax = 300 + 3.0 * min(i, hide.start)
        ay = 500 + (jump[1] if i >= hide.stop else 0)
        ax += jump[0] if i >= hide.stop else 0
        if i not in hide:
            cv2.ellipse(img, (int(ax), int(ay)), (12, 5), 0, 0, 360, 40, -1)
        bx, by = 700 + 30 * np.cos(i / 30), 300 + 30 * np.sin(i / 30)  # B circles slowly (running-max bg)
        cv2.ellipse(img, (int(bx), int(by)), (12, 5), 45, 0, 360, 40, -1)
        yield i, img, (ax, ay)


@pytest.mark.parametrize("reacquire", [0.0, 800.0])
def test_tracker_reacquires_after_occlusion(reacquire):
    """Without re-acquisition a fly that reappears off its predicted path is lost for good
    (legacy 20 fps replay: 2 of 3 tracks lost within 6 s, scripts/tracker_parity.py)."""
    from flyclopszero.behavior.tracker import FlyTracker, TrackerParams

    tr = FlyTracker(TrackerParams(n_targets=2, reacquire_speed_px_s=reacquire), (1024, 1024), (512, 512), 500)
    events = []
    for i, img, (ax, ay) in _two_fly_frames():
        est, _ = tr.process(img, i / 100)
        events += tr.reacq_events
        tr.reacq_events.clear()
    assert tr.initialized
    a = min(est, key=lambda e: np.hypot(e["x_px"] - ax, e["y_px"] - ay) if np.isfinite(e["x_px"]) else 1e9)
    if reacquire:
        assert len(events) == 1 and events[0]["missing_s"] >= 0.39 and not events[0]["ambiguous"], events
        assert a["detected"] and np.hypot(a["x_px"] - ax, a["y_px"] - ay) < 2.0
    else:
        assert not events and sum(e["detected"] for e in est) == 1  # fly A never re-found


def test_tracker_reacquire_ignores_fragments():
    """A second blob right next to a tracked fly (fragment) must not capture a lost track."""
    import cv2

    from flyclopszero.behavior.tracker import FlyTracker, TrackerParams

    tr = FlyTracker(TrackerParams(n_targets=2), (1024, 1024), (512, 512), 500)
    for i in range(200):
        img = np.full((1024, 1024), 200, np.uint8)
        bx, by = 700 + 30 * np.cos(i / 30), 300 + 30 * np.sin(i / 30)
        cv2.ellipse(img, (int(bx), int(by)), (12, 5), 0, 0, 360, 40, -1)  # fly B
        if i < 100:
            cv2.ellipse(img, (300 + 2 * i, 500), (12, 5), 0, 0, 360, 40, -1)  # fly A, then gone
        else:
            cv2.ellipse(img, (int(bx) + 28, int(by)), (6, 3), 0, 0, 360, 40, -1)  # fragment next to B
        est, _ = tr.process(img, i / 100)
    assert tr.initialized and not tr.reacq_events
    b = [e for e in est if e["detected"]]
    assert len(b) == 1 and abs(b[0]["x_px"] - bx) < 3


def test_every_experiment_dry_setup_succeeds():
    """registry.describe() used to swallow setup() exceptions (the form showed 'duration unknown')."""
    from flyclopszero.experiments.registry import describe, discover

    ids = sorted(discover(ROOT))
    assert len(ids) >= 28
    errors = {i: describe(i, ROOT)["setup_error"] for i in ids}
    assert not {i: e for i, e in errors.items() if e}, errors
