"""Static colour quadrants (legacy thermal_quadrants): four filled sectors, no closed loop.

Quadrant names follow the screen (camera image) orientation: top_right is +x / -y.
Tracking still runs and is logged (legacy didn't track or save anything)."""

import numpy as np

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus.scene import Scene

# sector angle ranges in the y-down image frame
SECTORS = {"bottom_right": (0, 0.5 * np.pi), "bottom_left": (0.5 * np.pi, np.pi), "top_left": (np.pi, 1.5 * np.pi), "top_right": (1.5 * np.pi, 2 * np.pi)}


class ThermalQuadrants(Experiment):
    LOOP = "open"
    ASSAY = "quadrants"

    def setup(self):
        self.colors = self.cfg["colors"]
        self.schedule = Schedule([("quadrants", float(self.cfg.get("duration_s", 3600)))])
        self.rot = np.deg2rad(float(self.cfg.get("rotation_deg", 0)))

    def update(self, t, flies):
        s = Scene()
        for name, (a0, a1) in SECTORS.items():
            s.sector((0, 0), self.R, a0 + self.rot, a1 + self.rot, self.colors[name])
        return s

    def fly_record(self, fly):
        if not fly.valid:
            return {"quadrant": ""}
        a = (np.arctan2(fly.y, fly.x) - self.rot) % (2 * np.pi)
        for name, (a0, a1) in SECTORS.items():
            if a0 <= a < a1:
                return {"quadrant": name}
        return {"quadrant": ""}
