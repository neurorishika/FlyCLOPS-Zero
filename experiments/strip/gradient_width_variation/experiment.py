"""Darkness and five gradient ramp widths, in a Williams-balanced order.

Vertical red-on-black gradients with the legacy profile (``gradient_width`` around a
``width`` band) scaled by each multiplier, plus a blank ``dark`` condition. The order is
the least-used row of a 6x6 Williams square (each condition once per position, each
ordered pair adjacent once) among this dataset's earlier included runs of the same
genotype and sex.
"""

from flyclopszero.experiments.base import Experiment, Schedule

from experiments.strip.conditions import Blank, Gradient, record


class GradientWidthVariation(Experiment):
    LOOP = "open"
    ASSAY = "strip"

    def setup(self):
        c = self.cfg
        band = dict(width=c["width"], color=c["color"], background=c["background"])
        self.conditions = {"dark": Blank(**band)}
        for m in c["multipliers"]:
            self.conditions[f"grad_{m:g}x"] = Gradient.legacy(gradient_width=c["gradient_width"], multiplier=m, **band)
        order = self.ctx.balanced_order(list(self.conditions), "williams")
        self.schedule = Schedule([(n, c["condition_s"]) for n in order])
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
