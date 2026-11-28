"""Ring-trail paradigms (legacy closed/open-loop trail family), driven entirely by config.

Each schedule segment may override any of these keys (defaults from ``trail:``):

    show          draw the trail at all in this segment (false = blank arena, e.g. burn-in)
    background    RGB background colour of the arena
    trail_color   RGB trail / lasso / surround colour
    radius        ring radius (mm)          width   ring thickness (mm)
    lasso         enable engagement lassos   mode    visible | surround
    surround_radius  disk radius for surround mode (mm)
    dynamic       {start, end, expansion_s, hold_s, spawn_fraction} expanding rings

The per-fly task state (in_task, engagement, lasso path, timers) persists across
segments, as in legacy alternation scripts. Set ``reset_state_each_segment: true`` to
clear it at segment boundaries.

Legacy script -> config: see experiments/README.md.
"""

import numpy as np

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus.paradigms import ExpandingRings, LassoParams, TrailTask
from flyclopszero.stimulus.scene import Scene

DEFAULTS = {
    "show": True,
    "background": [0, 0, 1],
    "trail_color": [1, 0, 1],
    "radius": 50.0,
    "width": 5.0,
    "lasso": True,
    "mode": "visible",
    "surround_radius": 10.0,
    "dynamic": None,
}


class TrailExperiment(Experiment):
    def setup(self):
        c = self.cfg
        self.base = dict(DEFAULTS)
        self.base.update(c.get("trail", {}))
        segs = [(s["name"], s["duration_s"], s.get("params", {})) for s in c["segments"]]
        if c.get("repeat_segments"):
            segs = segs * int(c["repeat_segments"])
        pre = [(p["name"], p["duration_s"], p.get("params", {})) for p in c.get("pre_segments", [])]
        post = [(p["name"], p["duration_s"], p.get("params", {})) for p in c.get("post_segments", [])]
        if c.get("shuffle_segments"):
            order = self.ctx.rng.permutation(len(segs))
            segs = [segs[i] for i in order]
        self.schedule = Schedule(pre + segs + post)
        self.task = TrailTask(
            radius=self.base["radius"],
            width=self.base["width"],
            trail_color=self.base["trail_color"],
            background_color=self.base["background"],
            lasso=self.base["lasso"],
            lasso_params=LassoParams.from_config(c.get("lasso_params")),
            mode=self.base["mode"],
            surround_radius=self.base["surround_radius"],
            max_time_outside_pretask=c.get("max_time_outside_pretask_s", 3.0),
            max_time_outside_intask=c.get("max_time_outside_intask_s", 10.0),
            task_boundary_mm=c.get("task_boundary_mm", 5.0),
            rng=self.ctx.rng,
            task_rule=c.get("task_rule", "closed_loop"),
        )
        self._seg_index = -1
        self._dyn = None
        self._p = dict(self.base)

    def _params(self, seg):
        p = dict(self.base)
        p.update(seg.params)
        return p

    def update(self, t, flies):
        seg = self.schedule.at(t)
        if seg.index != self._seg_index:
            self._seg_index = seg.index
            self._p = p = self._params(seg)
            self.ctx.log_event("segment", index=seg.index, name=seg.name, params=p)
            if self.cfg.get("reset_state_each_segment"):
                self.task.reset()
            d = p.get("dynamic")
            self._dyn = ExpandingRings(d["start"], d["end"], d["expansion_s"], d.get("hold_s", 0.0), d.get("spawn_fraction")) if d else None
            self.task.set_width(p["width"])
            self.task.set_colors(p["trail_color"], p["background"])
            self.task.lasso = bool(p["lasso"])
            self.task.mode = p["mode"]
            self.task.surround_radius = p["surround_radius"]
            if not self._dyn:
                self.task.set_radii([p["radius"]])
        p = self._p
        if self._dyn is not None:
            self.task.set_radii(self._dyn.radii(seg.t))
        scene = Scene().disk((0, 0), self.R, p["background"])
        if p["show"]:
            self.task.step(t, flies)
            self.task.draw(scene, flies)
        else:
            self.task._last_t = t  # don't accumulate timers across blank segments
            self.task.measure_only(flies)
        return scene

    def frame_record(self, t):
        rec = super().frame_record(t)
        radii = self.task.radii
        rec.update(
            show=bool(self._p["show"]),
            radius=float(radii[0]) if radii else np.nan,
            n_rings=len(radii),
            width=float(self._p["width"]),
            mode=self._p["mode"],
            lasso=bool(self._p["lasso"]),
            background_r=float(self._p["background"][0]),
            background_g=float(self._p["background"][1]),
            background_b=float(self._p["background"][2]),
        )
        return rec

    def fly_record(self, fly):
        return self.task.record(fly)
