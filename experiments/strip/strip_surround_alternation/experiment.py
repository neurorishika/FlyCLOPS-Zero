"""Horizontal strip, then strip-surround: a disk around each fly while it is in the band.

After a blank burn-in: ``strip`` shows a horizontal band (open loop); ``surround`` hides
it and lights a disk of ``surround_radius`` around every fly inside the band (closed loop).
"""

from flyclopszero.experiments.base import Experiment, Schedule

from experiments.strip.conditions import Blank, Strip, SurroundOnStrip, record


class StripSurroundAlternation(Experiment):
    LOOP = "mixed"
    ASSAY = "strip"

    def setup(self):
        c = self.cfg
        band = dict(width=c["width"], axis="horizontal", color=c["color"], background=c["background"])
        self.conditions = {
            "burn_in": Blank(background=c["background"], width=c["width"], axis="horizontal"),
            "strip": Strip(**band),
            "surround": SurroundOnStrip(radius=c["surround_radius"], **band),
        }
        self.schedule = Schedule([("burn_in", c["burn_in_s"]), ("strip", c["condition_s"]), ("surround", c["condition_s"])])
        self.states = {}

    def update(self, t, flies):
        seg = self.schedule.at(t)
        self.entered(seg)
        return self.conditions[seg.name].render(seg.t, self.R, flies, self.states)

    def frame_record(self, t):
        seg = self.schedule.at(t)
        return {**super().frame_record(t), "condition": seg.name, "stimulus_mode": self.conditions[seg.name].CODE}

    def fly_record(self, fly):
        return record(self.states, fly)
