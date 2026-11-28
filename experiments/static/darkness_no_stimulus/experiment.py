"""No stimulus (legacy darkness_no_stimulus): projector black, tracking and recording only."""

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus.scene import Scene


class DarknessNoStimulus(Experiment):
    LOOP = "open"
    ASSAY = "darkness"

    def setup(self):
        self.schedule = Schedule([("darkness", float(self.cfg.get("duration_s", 600)))])
        self.color = self.cfg.get("background", [0, 0, 0])

    def update(self, t, flies):
        return Scene().disk((0, 0), self.R, self.color)
