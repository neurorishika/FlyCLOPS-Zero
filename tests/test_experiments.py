"""Every experiment config loads and runs through its whole schedule with simulated flies."""

import os
import sys

import numpy as np
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from experiments.trail.task import LassoParams, TrailTask, make_lasso  # noqa: E402
from flyclopszero.experiments.base import ExperimentContext, Fly  # noqa: E402
from flyclopszero.experiments.registry import discover, load_experiment_class, resolve, snapshot  # noqa: E402
from flyclopszero.stimulus.scene import Scene  # noqa: E402
from flyclopszero.utils.config_loader import load_config  # noqa: E402

EXPERIMENTS = discover(ROOT)


def _strict_log(events):
    def log_event(event, /, **data):  # same signature as the real one
        events.append((event, data))

    return log_event


class Walker:
    """Flies doing persistent random walks inside the arena, in mm."""

    def __init__(self, n, R=75.0, seed=0):
        self.rng = np.random.default_rng(seed)
        r = self.rng.uniform(0, R * 0.8, n)
        a = self.rng.uniform(0, 2 * np.pi, n)
        self.p = np.c_[r * np.cos(a), r * np.sin(a)]
        self.h = self.rng.uniform(-np.pi, np.pi, n)
        self.R = R
        self.flies = [Fly(id=i) for i in range(n)]

    def step(self, dt):
        self.h += self.rng.normal(0, 0.3, len(self.h))
        v = 15.0
        new = self.p + dt * v * np.c_[np.cos(self.h), np.sin(self.h)]
        out = np.hypot(*new.T) > self.R - 3
        self.h[out] += np.pi
        new[out] = self.p[out]
        for f, q, h in zip(self.flies, new, self.h):
            f.x, f.y = q
            f.detected = True
            f.direction = f.heading = h
            f.speed = f.speed_smooth = v
            f.angular_velocity_smooth = 0.1
        self.p = new
        return self.flies


@pytest.mark.parametrize("name", EXPERIMENTS)
def test_experiment_runs(name, tmp_path):
    cwd = os.getcwd()
    os.chdir(ROOT)
    try:
        cfg = load_config(name)
    finally:
        os.chdir(cwd)
    ecfg = cfg["experiment"]
    assert "base" not in ecfg, "experiments define their own code (no experiment.base)"
    cfg["data_dir"] = str(tmp_path)
    events = []
    ctx = ExperimentContext(ecfg, cfg, 75.0, int(ecfg.get("n_targets", 3)), 1, str(tmp_path), _strict_log(events))
    cls = load_experiment_class(name)
    assert cls.LOOP in ("closed", "open", "mixed")
    exp = cls(ctx)
    exp.setup()
    total = exp.schedule.total if exp.schedule else 10.0
    w = Walker(max(1, ctx.n_targets))
    dt = max(0.05, total / 400)
    t = 0.0
    nverts = 0
    while not exp.is_finished(t):
        flies = w.step(dt)
        s = exp.update(t, flies)
        assert isinstance(s, Scene)
        v = s.vertices()
        assert np.all(np.isfinite(v))
        nverts = max(nverts, len(v))
        exp.frame_record(t)
        for f in flies:
            rec = exp.fly_record(f)
            assert isinstance(rec, dict)
        t += dt
    exp.teardown()
    assert nverts > 0


def test_lasso_engages_and_reaches_ring():
    p = LassoParams()
    f = Fly(id=0, x=0.0, y=20.0, direction=np.pi / 2, speed=20.0, angular_velocity_smooth=0.0)
    path = make_lasso(f, 50.0, 5.0, p)
    assert path is not None and path.shape == (30, 2)
    assert np.allclose(path[0], [0, 20], atol=1e-6)
    assert abs(np.hypot(*path[-1]) - 50.0) < 0.05
    # heading away from the ring -> no lasso
    f.direction = -np.pi / 2
    assert make_lasso(f, 50.0, 5.0, p) is None
    # too slow -> no lasso
    f.direction, f.speed = np.pi / 2, 5.0
    assert make_lasso(f, 50.0, 5.0, p) is None


def test_trail_task_state_machine():
    task = TrailTask(50, 5, (1, 0, 1), (0, 0, 1), lasso=True, rng=np.random.default_rng(0))
    f = Fly(id=0, x=0.0, y=20.0, direction=np.pi / 2, speed=20.0, angular_velocity_smooth=0.0, detected=True)
    task.step(0.0, [f])
    st = task.states[0]
    assert st.engaged and st.path is not None and not st.in_task
    # walk along the lasso onto the ring -> in task, lasso cleared
    f.x, f.y = 0.0, 50.0
    task.step(0.1, [f])
    assert st.in_task and not st.engaged and st.path is None
    # leave far from the trail -> task ends
    f.x, f.y, f.direction = 0.0, 30.0, np.pi  # heading tangentially: no new lasso
    task.step(0.2, [f])
    assert not st.in_task


LEGACY_NAMES = [
    "blindness_trail_alternation", "closed_loop_chord_blueback", "closed_loop_thick_trail_blueback", "closed_loop_thin_trail_blueback",
    "closed_loop_trail_alternation_nolasso", "closed_loop_trail_blueback", "closed_loop_trail_blueback_nolasso_dynamic",
    "closed_loop_trail_noblueback", "closed_loop_trail_noblueback_nolasso_dynamic", "closed_loop_trail_strip_blueback",
    "closed_loop_trail_strip_noblueback", "closed_loop_trail_surround", "closed_loop_trail_surround_nolasso", "darkness_no_stimulus",
    "gradient_motion", "gradient_width_variation", "open_loop_trail_blueback", "open_loop_trail_noblue_nolasso", "open_loop_trail_nolasso",
    "open_loop_trail_nolasso_dynamic", "open_loop_trail_nolasso_dynamic_mult", "randomized_strip_surround_gradient_grating",
    "randomized_strip_surround_smooth", "strip_alternation_surround_noblueback", "thermal_quadrants", "trail_alternation_surround_blueback",
    "trail_alternation_surround_noblueback", "trail_blueback_nolasso",
]


def test_layout_and_names():
    behavioural = [e for e in EXPERIMENTS if not e.startswith("diagnostics/")]
    assert len(behavioural) == 28  # the legacy-equivalent set
    assert [e for e in EXPERIMENTS if e.startswith("diagnostics/")] == ["diagnostics/latency_flash"]  # rig checks
    assert all("/" in e for e in EXPERIMENTS), "every experiment lives in a family folder"
    # every legacy script name resolves to exactly one experiment (variant)
    for n in LEGACY_NAMES:
        resolve(n, ROOT)
    assert resolve("closed_loop_trail_blueback", ROOT) == "trail/closed_loop_trail/blueback"
    assert resolve("trail_blueback_nolasso", ROOT) == resolve("open_loop_trail_nolasso", ROOT) == "trail/static_trail/blueback"
    assert resolve("trail/surround_trail", ROOT) == "trail/surround_trail"
    with pytest.raises(KeyError):
        resolve("blueback", ROOT)  # ambiguous variant name
    with pytest.raises(KeyError):
        resolve("no_such_experiment", ROOT)
    # variants of one folder share one experiment.py; no runner base classes / paradigm module
    assert load_experiment_class("trail/closed_loop_trail/blueback") is load_experiment_class("trail/closed_loop_trail/thin_blueback")
    for gone in ("src/flyclopszero/stimulus/paradigms.py", "experiments/trail/base.py", "experiments/strip/base.py"):
        assert not os.path.exists(os.path.join(ROOT, gone)), gone


def _ctx(cfg, tmp_path, history=(), events=None):
    ev = [] if events is None else events
    return ExperimentContext(cfg["experiment"], cfg, 75.0, 3, 0, str(tmp_path), _strict_log(ev), order_history=[list(h) for h in history])


def test_balanced_order_uses_cell_history(tmp_path):
    cwd = os.getcwd()
    os.chdir(ROOT)
    try:
        cfg = load_config("gradient_motion")
    finally:
        os.chdir(cwd)
    names = ["burn_in", "gradient", "grating"]
    import itertools

    perms = [list(p) for p in itertools.permutations(names)]
    # every order used once except the last -> that one must be chosen
    history = perms[:-1]
    cls = load_experiment_class("gradient_motion")
    events = []
    exp = cls(_ctx(cfg, tmp_path, history, events))
    exp.setup()
    assert exp.ctx.chosen_order["order"] == perms[-1]
    assert [s.name for s in exp.schedule.segments] == perms[-1]
    assert any(e == "segment_order" for e, _ in events)
    # empty history (new dataset) -> any order, from the full candidate set
    exp = cls(_ctx(cfg, tmp_path))
    exp.setup()
    assert exp.ctx.chosen_order["n_history"] == 0 and exp.ctx.chosen_order["pool_size"] == len(perms)


def test_snapshot_contains_family_code(tmp_path):
    m = snapshot("trail/closed_loop_trail/blueback", str(tmp_path / "src"), ROOT)
    files = set(m["files"])
    for f in ("__init__.py", "trail/__init__.py", "trail/task.py",
              "trail/closed_loop_trail/experiment.py", "trail/closed_loop_trail/blueback.yaml"):
        assert f in files, f
    assert m["config"] == "trail/closed_loop_trail/blueback.yaml"
    assert not any(f.startswith("trail/static_trail") for f in files), "sibling experiments are not copied"


def test_docs_catalogue_covers_every_experiment():
    """docs/experiments/index.md cards come from docs/assets/experiments/catalogue.yaml: every
    experiment needs an entry (run docs/tools/experiment_catalogue.py after adding one)."""
    import yaml

    texts = yaml.safe_load(open(os.path.join(ROOT, "docs", "assets", "experiments", "catalogue.yaml")))["experiments"]
    ids = set(discover(ROOT))
    assert ids <= set(texts), f"missing in catalogue.yaml: {sorted(ids - set(texts))}"
    assert set(texts) <= ids, f"catalogue.yaml lists unknown experiments: {sorted(set(texts) - ids)}"
    index = open(os.path.join(ROOT, "docs", "experiments", "index.md")).read()
    for e in ids:
        assert f"thumbs/{e.replace('/', '__')}.jpg" in index, f"no catalogue card for {e}: run docs/tools/experiment_catalogue.py"
