"""Five conditions in counterbalanced order: blank, strip, strip-surround, gradient, grating.

All vertical around the centreline, red on black. The blank ``burn_in`` is one of the
counterbalanced conditions (as in the legacy script), shorter than the others. The order
is the least-used one among this dataset's earlier included runs of the same genotype and
sex (all 120 permutations).
"""

from flyclopszero.experiments.base import Experiment, Schedule

from experiments.strip.conditions import Blank, Gradient, Grating, Strip, SurroundOnStrip, record


class RandomizedStripSurroundGradientGrating(Experiment):
    LOOP = "mixed"
    ASSAY = "strip"

    def setup(self):
        c = self.cfg
        band = dict(width=c["width"], color=c["color"], background=c["background"])
        g = c["grating"]
        self.conditions = {
            "burn_in": Blank(**band),
            "strip": Strip(**band),
            "surround": SurroundOnStrip(radius=c["surround_radius"], **band),
            "gradient": Gradient.legacy(gradient_width=c["gradient_width"], **band),
            "grating": Grating(bar_width=g["bar_width"], gap_width=g["gap_width"], speed=g["speed"], direction=g["direction"], **band),
        }
        order = self.ctx.balanced_order(["burn_in", "strip", "surround", "gradient", "grating"], "permutations")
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
