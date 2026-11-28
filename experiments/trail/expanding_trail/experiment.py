"""Expanding ring trail(s), no lassos (open loop).

After a black burn-in, a ring grows from ``rings.start`` to ``rings.end`` mm over
``rings.expansion_s``, holds for ``rings.hold_s`` and restarts. With
``rings.spawn_fraction`` set, a new ring starts whenever the newest has covered that
fraction of its growth, and rings vanish on reaching ``end`` (several rings at once).

``in_task_rule`` only changes how in-task is *logged* (the stimulus never depends on the
flies): ``closed_loop`` as in the legacy closed_loop_*_dynamic scripts, ``timer`` as in
the open_loop_*_dynamic ones (see task.py).

Variants: blueback_slow / noblueback_slow (5 -> 60 mm over 10 min), fast (5 -> 75 mm
every 10 s), fast_multi (overlapping rings, new one at 60 %).
"""

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus.scene import Scene

from experiments.trail.task import ExpandingRings, TrailTask


class ExpandingTrail(Experiment):
    LOOP = "open"
    ASSAY = "trail"

    def setup(self):
        c = self.cfg
        self.schedule = Schedule([("burn_in", c["burn_in_s"]), ("stim", c["stim_s"])])
        self.task = TrailTask(
            radius=c["rings"]["start"], width=c["width"], trail_color=c["trail_color"], background_color=c["background"],
            lasso=False, task_rule=c["in_task_rule"], task_boundary_mm=5.0, rng=self.ctx.rng,
        )

    def update(self, t, flies):
        seg = self.schedule.at(t)
        if self.entered(seg):  # rings restart at each segment (also logged during burn-in)
            r = self.cfg["rings"]
            self.rings = ExpandingRings(r["start"], r["end"], r["expansion_s"], r.get("hold_s", 0.0), r.get("spawn_fraction"))
        self.task.set_radii(self.rings.radii(seg.t))
        if seg.name == "burn_in":
            self.task.configure(background=self.cfg["burn_in_background"])
            self.task.pause(t, flies)
            return Scene().disk((0, 0), self.R, self.cfg["burn_in_background"])
        self.task.configure(background=self.cfg["background"])
        self.task.step(t, flies)
        return self.task.draw(Scene().disk((0, 0), self.R, self.cfg["background"]), flies)

    def frame_record(self, t):
        return {**super().frame_record(t), **self.task.frame_record(shown=self.schedule.at(t).name == "stim")}

    def fly_record(self, fly):
        return self.task.record(fly)
