"""Chord paradigm (legacy closed_loop_chord_blueback): a line through the arena centre,
parallel to the fly's heading, appears when the fly moves toward the centre."""

import numpy as np

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus.scene import Scene

from experiments.chord.task import ChordParams, ChordTask


class ClosedLoopChordBlueback(Experiment):
    LOOP = "closed"
    ASSAY = "chord"

    def setup(self):
        c = self.cfg
        p = ChordParams(**{k: v for k, v in c.get("chord", {}).items() if k in ChordParams.__dataclass_fields__})
        if "max_engagement_angle_deg" in c.get("chord", {}):
            p.max_engagement_angle = np.deg2rad(c["chord"]["max_engagement_angle_deg"])
        self.task = ChordTask(p, color=c.get("chord_color", [1, 0, 0]))
        self.bg = c.get("background", [0, 0, 1])
        self.schedule = Schedule([(s["name"], s["duration_s"], s.get("params", {})) for s in c["segments"]])

    def update(self, t, flies):
        seg = self.schedule.at(t)
        s = Scene().disk((0, 0), self.R, self.bg)
        if seg.params.get("show", True):
            self.task.step(t, flies)
            self.task.draw(s)
        return s

    def fly_record(self, fly):
        return self.task.record(fly)
