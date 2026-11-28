"""Static ring trail (no lassos) alternating between two colour schemes.

Blank pre period, then the ``blocks`` in order (each with its own background, trail
colour and ring width), the whole sequence ``n_repeats`` times, then a blank post
period. The ring does not react to the flies. In-task is logged with the closed-loop
rule (as the legacy script), and carries over from block to block.
"""

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus.scene import Scene

from experiments.trail.task import TrailTask


class BackgroundAlternation(Experiment):
    LOOP = "open"
    ASSAY = "trail"

    def setup(self):
        c = self.cfg
        self.blocks = {b["name"]: b for b in c["blocks"]}
        blocks = [(b["name"], c["block_s"]) for b in c["blocks"]] * int(c["n_repeats"])
        self.schedule = Schedule([("pre", c["pre_s"])] + blocks + [("post", c["post_s"])])
        first = c["blocks"][0]
        self.task = TrailTask(
            radius=c["radius"], width=first["width"], trail_color=first["trail_color"], background_color=first["background"],
            lasso=False, task_rule="closed_loop", task_boundary_mm=5.0, rng=self.ctx.rng,
        )

    def update(self, t, flies):
        seg = self.schedule.at(t)
        self.entered(seg)
        if seg.name in ("pre", "post"):
            self.task.configure(background=self.cfg["blank_background"])
            self.task.pause(t, flies)
            return Scene().disk((0, 0), self.R, self.cfg["blank_background"])
        b = self.blocks[seg.name]
        self.task.configure(background=b["background"], trail_color=b["trail_color"], width=b["width"])
        self.task.step(t, flies)
        return self.task.draw(Scene().disk((0, 0), self.R, b["background"]), flies)

    def frame_record(self, t):
        return {**super().frame_record(t), **self.task.frame_record(shown=self.schedule.at(t).name in self.blocks)}

    def fly_record(self, fly):
        return self.task.record(fly)
