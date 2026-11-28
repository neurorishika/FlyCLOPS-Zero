"""Minimal example: pre / stim / post with a static ring trail (open loop) and per-fly in-trail logging."""

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus.scene import Scene
from flyclopszero.stimulus import geometry as geo


class SampleExperiment(Experiment):
    LOOP = "open"
    ASSAY = "sample"

    def setup(self):
        c = self.cfg
        self.schedule = Schedule([("pre", c["duration_pre_s"]), ("stim", c["duration_stim_s"]), ("post", c["duration_post_s"])])
        self.bg = c["colors"]["background"]
        self.fg = c["colors"]["stimulus"]
        self.r, self.w = c["trail_radius_mm"], c["trail_width_mm"]

    def update(self, t, flies):
        seg = self.schedule.at(t)
        s = Scene().disk((0, 0), self.R, self.bg)
        if seg.name == "stim":
            s.ring((0, 0), self.r, self.w, self.fg)
        for f in flies:
            f.state["on_trail"] = f.valid and geo.on_ring(f.pos, self.r, self.w)
        return s

    def fly_record(self, fly):
        return {"on_trail": fly.state.get("on_trail", False), "dist_trail_mm": geo.ring_distance(fly.pos, self.r)}
