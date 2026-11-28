"""Every experiment config loads and runs through its whole schedule with simulated flies."""

import glob
import os
import sys

import numpy as np
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from flyclopszero.experiments.base import ExperimentContext, Fly  # noqa: E402
from flyclopszero.stimulus.paradigms import LassoParams, TrailTask, make_lasso  # noqa: E402
from flyclopszero.stimulus.scene import Scene  # noqa: E402
from flyclopszero.utils.config_loader import load_config  # noqa: E402
from processes.experiment_process import load_experiment_class  # noqa: E402

EXPERIMENTS = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(ROOT, "experiments", "*", "config.yaml")))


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
    code_dir = os.path.join(ROOT, "experiments", ecfg.get("base", name))
    if not os.path.exists(os.path.join(code_dir, "experiment.py")):
        code_dir = os.path.join(ROOT, "experiments", name)
    cfg["data_dir"] = str(tmp_path)
    events = []
    ctx = ExperimentContext(ecfg, cfg, 75.0, int(ecfg.get("n_targets", 3)), 1, str(tmp_path), _strict_log(events))
    exp = load_experiment_class(code_dir)(ctx)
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
