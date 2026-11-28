"""Closed-loop ring trail with engagement lassos.

After a blank burn-in, a ring trail is shown. When a fly off the trail walks towards
it fast and straight enough, a *lasso* is drawn: a path in the trail colour from the
fly onto the ring (legacy lasso ODE, see task.py). A fly is in the task while it stays
on the ring, and leaves it when it strays more than 5 mm beyond the ring or 10 s off it.

Variants: blueback / noblueback (magenta on blue / red on black, r 50 mm, 5 mm),
thick_blueback (r 40, 20 mm), thin_blueback (r 40, 1.5 mm).
"""

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus.scene import Scene

from experiments.trail.task import LassoParams, TrailTask


class ClosedLoopTrail(Experiment):
    LOOP = "closed"
    ASSAY = "trail"

    def setup(self):
        c = self.cfg
        self.schedule = Schedule([("burn_in", c["burn_in_s"]), ("stim", c["stim_s"])])
        self.task = TrailTask(
            radius=c["radius"], width=c["width"], trail_color=c["trail_color"], background_color=c["background"],
            lasso=True, lasso_params=LassoParams.from_config(c.get("lasso_params")),
            task_rule="closed_loop", task_boundary_mm=5.0, rng=self.ctx.rng,
        )

    def update(self, t, flies):
        seg = self.schedule.at(t)
        self.entered(seg)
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
