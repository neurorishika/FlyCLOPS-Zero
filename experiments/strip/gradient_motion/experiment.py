"""Blank, static gradient and moving grating in counterbalanced order.

Vertical, red on black: ``gradient`` is full colour at the centreline fading linearly to
black at ``gradient_width`` (legacy definition); ``grating`` is mirrored bars moving
outward from the centreline. The blank ``burn_in`` is one of the counterbalanced
conditions (as in the legacy script). The order is the least-used one among this
dataset's earlier included runs of the same genotype and sex (all 6 permutations).
"""

from flyclopszero.experiments.base import Experiment, Schedule

from experiments.strip.conditions import Blank, Gradient, Grating, record


class GradientMotion(Experiment):
    LOOP = "open"
    ASSAY = "strip"

    def setup(self):
        c = self.cfg
        band = dict(width=c["width"], color=c["color"], background=c["background"])
        g = c["grating"]
        self.conditions = {
            "burn_in": Blank(**band),
            "gradient": Gradient.legacy(gradient_width=c["gradient_width"], **band),
            "grating": Grating(bar_width=g["bar_width"], gap_width=g["gap_width"], speed=g["speed"], direction=g["direction"], **band),
        }
        order = self.ctx.balanced_order(["burn_in", "gradient", "grating"], "permutations")
        self.schedule = Schedule([(n, c["burn_in_s"] if n == "burn_in" else c["condition_s"]) for n in order])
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
