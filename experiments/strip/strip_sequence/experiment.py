"""Static strips in a fixed sequence after a blank burn-in (open loop).

Each entry of ``strips`` is shown for ``strip_s``: a vertical band of its width through
the arena centre, ``color`` on ``background``. Variants: blueback (one 10 mm magenta
strip on blue), noblueback (5 mm then 10 mm red strip on black).
"""

from flyclopszero.experiments.base import Experiment, Schedule

from experiments.strip.conditions import Blank, Strip, record


class StripSequence(Experiment):
    LOOP = "open"
    ASSAY = "strip"

    def setup(self):
        c = self.cfg
        self.conditions = {"burn_in": Blank(background=c["burn_in_background"])}
        for s in c["strips"]:
            self.conditions[s["name"]] = Strip(width=s["width"], color=c["color"], background=c["background"])
        self.schedule = Schedule([("burn_in", c["burn_in_s"])] + [(s["name"], c["strip_s"]) for s in c["strips"]])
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
