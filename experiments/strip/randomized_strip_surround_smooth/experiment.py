"""Strip, strip-surround and smooth gradient in counterbalanced order, after a burn-in.

All horizontal around the centreline, red on black: ``strip`` a solid band,
``surround`` a disk around each fly inside the (invisible) band, ``gradient`` full
colour at the centreline fading linearly to black at ``gradient_width`` (legacy
definition). The order of the three is the least-used one among this dataset's earlier
included runs of the same genotype and sex (all 6 permutations).
"""

from flyclopszero.experiments.base import Experiment, Schedule

from experiments.strip.conditions import Blank, Gradient, Strip, SurroundOnStrip, record


class RandomizedStripSurroundSmooth(Experiment):
    LOOP = "mixed"
    ASSAY = "strip"

    def setup(self):
        c = self.cfg
        band = dict(width=c["width"], axis="horizontal", color=c["color"], background=c["background"])
        self.conditions = {
            "burn_in": Blank(background=c["background"], width=c["width"], axis="horizontal"),
            "strip": Strip(**band),
            "surround": SurroundOnStrip(radius=c["surround_radius"], **band),
            "gradient": Gradient.legacy(gradient_width=c["gradient_width"], **band),
        }
        order = self.ctx.balanced_order(["strip", "surround", "gradient"], "permutations")
        self.schedule = Schedule([("burn_in", c["burn_in_s"])] + [(n, c["condition_s"]) for n in order])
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
