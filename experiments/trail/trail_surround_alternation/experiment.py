"""Visible ring, then the same ring invisible with a fly-centred disk (surround).

After a black burn-in: ``trail`` shows the ring (open loop); ``surround`` hides it and
draws a disk of ``surround_radius`` around each fly, in trail colour while the fly is on
the ring (closed loop). No lassos; in-task uses the timer rule and carries over.
"""

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus.scene import Scene

from experiments.trail.task import TrailTask


class TrailSurroundAlternation(Experiment):
    LOOP = "mixed"
    ASSAY = "trail"

    def setup(self):
        c = self.cfg
        self.schedule = Schedule([("burn_in", c["burn_in_s"]), ("trail", c["trail_s"]), ("surround", c["surround_s"])])
        self.task = TrailTask(
            radius=c["radius"], width=c["width"], trail_color=c["trail_color"], background_color=c["background"],
            lasso=False, surround_radius=c["surround_radius"], task_rule="timer", rng=self.ctx.rng,
        )

    def update(self, t, flies):
        seg = self.schedule.at(t)
        self.entered(seg)
        if seg.name == "burn_in":
            self.task.configure(background=self.cfg["burn_in_background"])
            self.task.pause(t, flies)
            return Scene().disk((0, 0), self.R, self.cfg["burn_in_background"])
        self.task.configure(background=self.cfg["background"], mode="surround" if seg.name == "surround" else "visible")
        self.task.step(t, flies)
        return self.task.draw(Scene().disk((0, 0), self.R, self.cfg["background"]), flies)

    def frame_record(self, t):
        return {**super().frame_record(t), **self.task.frame_record(shown=self.schedule.at(t).name != "burn_in")}

    def fly_record(self, fly):
        return self.task.record(fly)
