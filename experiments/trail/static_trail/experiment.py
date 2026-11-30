"""Static ring trail (open loop): a blank pre period, the ring, an optional blank post period.

The ring does not react to the flies (no lassos). In-task is still logged with the timer
rule: a fly enters on the ring and leaves after 10 s continuously off it.

Variants: blueback / noblueback (60 s black pre, 15 min ring), long_blueback (15 min
blue pre, 30 min ring r 42.5 mm, 15 min blue post).
"""

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus.scene import Scene

from experiments.trail.task import TrailTask


class StaticTrail(Experiment):
    LOOP = "open"
    ASSAY = "trail"

    def setup(self):
        c = self.cfg
        segments = [("pre", c["pre_s"]), ("stim", c["stim_s"])]
        if c.get("post_s"):
            segments.append(("post", c["post_s"]))
        self.schedule = Schedule(segments)
        self.task = TrailTask(
            radius=c["radius"], width=c["width"], trail_color=c["trail_color"], background_color=c["background"],
            lasso=False, task_rule="timer", rng=self.ctx.rng,
        )

    def update(self, t, flies):
        seg = self.schedule.at(t)
        self.entered(seg)
        if seg.name != "stim":
            bg = self.cfg["pre_background"] if seg.name == "pre" else self.cfg["post_background"]
            self.task.configure(background=bg)
            self.task.pause(t, flies)
            return Scene().disk((0, 0), self.R, bg)
        self.task.configure(background=self.cfg["background"])
        self.task.step(t, flies)
        return self.task.draw(Scene().disk((0, 0), self.R, self.cfg["background"]), flies)

    def frame_record(self, t):
        return {**super().frame_record(t), **self.task.frame_record(shown=self.schedule.at(t).name == "stim")}

    def fly_record(self, fly):
        return self.task.record(fly)
