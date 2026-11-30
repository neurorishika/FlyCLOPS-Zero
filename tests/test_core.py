"""Hardware-free tests for the core building blocks. Run: pytest -q tests"""

import os
import uuid

import h5py
import numpy as np
import pytest

from flyclopszero.behavior.tracker import FlyTracker, TrackerParams, axis_diff
from flyclopszero.camera.synthetic import SyntheticCamera
from flyclopszero.core.shm import FrameRing, LatestReader, RingSpec, SequentialReader
from flyclopszero.core.tables import TableFile
from flyclopszero.experiments.base import Schedule
from flyclopszero.stimulus import geometry as geo
from flyclopszero.stimulus.scene import Scene


@pytest.fixture
def ring():
    spec = RingSpec(f"fcz_test_{uuid.uuid4().hex[:8]}", (8, 8), "uint8", 4)
    r = FrameRing(spec, create=True)
    yield r
    r.close()


def test_ring_latest_and_sequential(ring):
    seq = SequentialReader(ring, start_index=0)
    for i in range(3):
        ring.write(np.full((8, 8), i, np.uint8), frame_id=100 + i, t_host_ns=i)
    latest = LatestReader(ring)
    f, m = latest.next(timeout=0.1)
    assert m.frame_id == 102 and f[0, 0] == 2
    v, m = seq.next_view(timeout=0.1)
    assert m.frame_id == 100 and v[0, 0] == 0
    assert seq.commit(m)


def test_ring_overwrite_detected(ring):
    seq = SequentialReader(ring, start_index=0)
    for i in range(10):  # 4 slots -> early frames overwritten
        ring.write(np.full((8, 8), i, np.uint8), frame_id=i)
    v, m = seq.next_view(timeout=0.1)
    assert m.frame_id >= 10 - 4 + 1
    assert seq.lost > 0
    attacher = FrameRing(ring.spec)
    f, m2 = attacher.read(ring.write_count - 1)
    assert f[0, 0] == 9
    attacher.close()


def test_scene_geometry():
    s = Scene().ring((0, 0), 50, 5, (1, 0, 1)).disk((10, 0), 2, (1, 1, 1)).polyline([(0, 0), (10, 0), (10, 10)], 1, (0, 1, 0))
    v = s.vertices()
    assert v.shape[1] == 6 and len(v) % 3 == 0
    r = np.hypot(v[:, 0], v[:, 1])
    ring_v = v[: len(Scene().ring((0, 0), 50, 5, (1, 0, 1)).vertices())]
    rr = np.hypot(ring_v[:, 0], ring_v[:, 1])
    assert np.isclose(rr.min(), 47.5, atol=1e-3) and np.isclose(rr.max(), 52.5, atol=1e-3)
    assert np.all(np.isfinite(r))


def test_polygon_ear_clip_concave():
    L = [(0, 0), (2, 0), (2, 1), (1, 1), (1, 2), (0, 2)]
    v = Scene().polygon(L, (1, 1, 1)).vertices()
    tris = v[:, :2].reshape(-1, 3, 2)
    area = 0.5 * np.abs(np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])).sum()
    assert np.isclose(area, 3.0)


def test_geometry_helpers():
    assert geo.on_ring((50, 0), 50, 5)
    assert not geo.on_ring((53, 0), 50, 5)
    assert np.isclose(geo.point_to_polyline_distance((5, 3), [(0, 0), (10, 0)]), 3)
    assert geo.paths_intersect([(0, 0), (2, 2)], [(0, 2), (2, 0)])
    assert not geo.paths_intersect([(0, 0), (1, 0)], [(0, 1), (1, 1)])
    p = geo.resample_path([(0, 0), (10, 0)], 11)
    assert np.allclose(p[:, 0], np.arange(11))


def test_schedule():
    s = Schedule([("burn_in", 10), ("stim", 20, {"w": 5}), ("post", 5)])
    assert s.total == 35
    seg = s.at(15)
    assert seg.name == "stim" and np.isclose(seg.t, 5) and seg["w"] == 5
    assert s.at(100).name == "post"
    alt = Schedule.alternating(("a", 1), ("b", 1), 2, pre=("pre", 1))
    assert [x.name for x in alt.segments] == ["pre", "a", "b", "a", "b"]


def test_axis_diff_wraps_at_pi():
    assert np.isclose(axis_diff(np.deg2rad(179), np.deg2rad(1)), np.deg2rad(2))


def test_tracker_synthetic_accuracy():
    cfg = {"fps": 100, "realtime": False, "n_flies": 3, "arena_center_px": [512, 512], "arena_radius_px": 450, "seed": 1, "width": 1024, "height": 1024}
    cam = SyntheticCamera(cfg)
    cam.open()
    tr = FlyTracker(TrackerParams(n_targets=3), (1024, 1024), (512, 512), 460)
    errs = []
    for i in range(150):
        g = cam.grab()
        est, _ = tr.process(g.frame, i / 100)
        for e in est:
            if e["detected"]:
                errs.append(np.min(np.linalg.norm(cam.truth - [e["x_px"], e["y_px"]], axis=1)))
    assert tr.initialized
    assert np.median(errs) < 1.5


def test_tablefile(tmp_path):
    p = os.path.join(tmp_path, "t.h5")
    tf = TableFile(p, block=4)
    for i in range(10):
        tf.append("a", {"i": i, "x": float(i) / 2, "s": "hi", "flag": i % 2 == 0, "v": np.array([i, i])})
    tf.append("a", {"i": 99})  # missing keys -> fill values
    tf.close()
    with h5py.File(p) as f:
        a = f["a"][()]
    assert len(a) == 11 and a["i"][-1] == 99 and np.isnan(a["x"][-1]) and a["v"].shape == (11, 2)


def test_set_dotted():
    from flyclopszero.utils.config_loader import set_dotted

    cfg = {"experiment": {"segments": [{"duration_s": 900}]}}
    set_dotted(cfg, "experiment.segments[0].duration_s", "960", strict=False)
    set_dotted(cfg, "experiment.trail.radius", "45", strict=False)
    set_dotted(cfg, "display.gain", "[1, 0.9, 1]", strict=False)
    assert cfg["experiment"]["segments"][0]["duration_s"] == 960
    assert cfg["experiment"]["trail"]["radius"] == 45 and cfg["display"]["gain"] == [1, 0.9, 1]


def test_gl_renderer_matches_cpu_reference():
    """The GPU path (scene -> camera-space canvas -> proj_to_cam warp) must put a stimulus
    exactly where the CPU reference (draw in camera px, cv2.remap through the map) puts it:
    guards against half-pixel convention errors between the two shaders."""
    import cv2
    import pytest

    moderngl = pytest.importorskip("moderngl")
    try:
        ctx = moderngl.create_standalone_context(require=330)
    except Exception as e:  # no GL on this machine
        pytest.skip(f"no standalone GL context: {e}")
    from flyclopszero.calibration.model import Calibration
    from flyclopszero.projection.gl_renderer import GLRenderer, offscreen_projector, read_fbo
    from flyclopszero.stimulus.scene import Scene

    cw = ch = 512
    pw, ph = 400, 300
    # a non-trivial map: rotation + scale + offset (projector px -> camera px)
    yy, xx = np.mgrid[0:ph, 0:pw].astype(np.float32)
    a = np.deg2rad(7.0)
    cx = 256 + 1.13 * (np.cos(a) * (xx - 200) - np.sin(a) * (yy - 150)) + 0.3
    cy = 256 + 1.13 * (np.sin(a) * (xx - 200) + np.cos(a) * (yy - 150)) - 0.2
    p2c = np.dstack([cx, cy]).astype(np.float32)
    cal = Calibration(camera_size=(cw, ch), projector_size=(pw, ph), arena_center_px=np.array([255.3, 257.1]),
                      arena_radius_px=200.0, arena_radius_mm=75.0, proj_to_cam=p2c)
    for scale in (0.5, 1.0):
        r = GLRenderer(ctx, cal, canvas_scale=scale, msaa=8, thumb_size=None, mask_arena=False, flatfield=False)
        centre_mm = np.array([12.3, -7.9])
        r.set_vertices(Scene().disk(tuple(centre_mm), 9.0, (1, 1, 1)).vertices())
        r.render_canvas()
        fbo = offscreen_projector(ctx, (pw, ph))
        r.render_projector(fbo)
        gpu = read_fbo(fbo, (pw, ph))[..., 0].astype(np.float32)
        # CPU reference at 8x supersampling in camera px (OpenCV pixel-centre convention)
        c_px = cal.mm_to_px(centre_mm)
        S = 8
        big = np.zeros((ch * S, cw * S), np.uint8)
        cv2.circle(big, tuple(int(round((v + 0.5) * S * 16 - 0.5 * 16)) for v in c_px), int(round(9.0 * cal.px_per_mm * S * 16)), 255, -1, cv2.LINE_AA, 4)
        cam = cv2.resize(big, (cw, ch), interpolation=cv2.INTER_AREA).astype(np.float32)
        cpu = cv2.remap(cam, p2c[..., 0], p2c[..., 1], cv2.INTER_LINEAR)

        def centroid(im):
            ys, xs = np.mgrid[0 : im.shape[0], 0 : im.shape[1]]
            return np.array([(xs * im).sum(), (ys * im).sum()]) / im.sum()

        d = centroid(gpu) - centroid(cpu)
        assert np.hypot(*d) < 0.1, (scale, d)  # projector px; the old convention was off by ~0.5/scale camera px
