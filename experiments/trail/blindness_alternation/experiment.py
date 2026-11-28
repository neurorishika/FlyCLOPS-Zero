"""Blindness check: the closed-loop lasso trail alternating between two colour schemes.

Blank pre period, then the ``blocks`` (each its own background and trail colour) in
order, the whole sequence ``n_repeats`` times, then a blank post period. Lassos and the
closed-loop in-task rule as in closed_loop_trail; the fly's task state carries over from
block to block.
"""

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus.scene import Scene

from experiments.trail.task import LassoParams, TrailTask


class BlindnessAlternation(Experiment):
    LOOP = "closed"
    ASSAY = "trail"

    def setup(self):
        c = self.cfg
        self.blocks = {b["name"]: b for b in c["blocks"]}
        blocks = [(b["name"], c["block_s"]) for b in c["blocks"]] * int(c["n_repeats"])
        self.schedule = Schedule([("pre", c["pre_s"])] + blocks + [("post", c["post_s"])])
        first = c["blocks"][0]
        self.task = TrailTask(
            radius=c["radius"], width=c["width"], trail_color=first["trail_color"], background_color=first["background"],
            lasso=True, lasso_params=LassoParams.from_config(c.get("lasso_params")),
            task_rule="closed_loop", task_boundary_mm=5.0, rng=self.ctx.rng,
        )

    def update(self, t, flies):
        seg = self.schedule.at(t)
        self.entered(seg)
        if seg.name in ("pre", "post"):
            self.task.configure(background=self.cfg["blank_background"])
            self.task.pause(t, flies)
            return Scene().disk((0, 0), self.R, self.cfg["blank_background"])
        b = self.blocks[seg.name]
        self.task.configure(background=b["background"], trail_color=b["trail_color"])
        self.task.step(t, flies)
        return self.task.draw(Scene().disk((0, 0), self.R, b["background"]), flies)

    def frame_record(self, t):
        return {**super().frame_record(t), **self.task.frame_record(shown=self.schedule.at(t).name in self.blocks)}

    def fly_record(self, fly):
        return self.task.record(fly)
