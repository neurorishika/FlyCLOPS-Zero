"""Invisible ring trail; a disk around each fly lights up while the fly is on the ring.

Nothing is drawn but a disk of ``surround_radius`` centred on every fly: trail colour
while the fly is on the (invisible) ring, background colour otherwise. No lassos. In-task
uses the timer rule: a fly enters on the ring and leaves after 10 s continuously off it.
"""

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus.scene import Scene

from experiments.trail.task import TrailTask


class SurroundTrail(Experiment):
    LOOP = "closed"
    ASSAY = "trail"

    def setup(self):
        c = self.cfg
        self.schedule = Schedule([("burn_in", c["burn_in_s"]), ("stim", c["stim_s"])])
        self.task = TrailTask(
            radius=c["radius"], width=c["width"], trail_color=c["trail_color"], background_color=c["background"],
            lasso=False, mode="surround", surround_radius=c["surround_radius"], task_rule="timer", rng=self.ctx.rng,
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
