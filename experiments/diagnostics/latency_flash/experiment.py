"""End-to-end latency check (rig diagnostic, not a behavioural assay).

Needs the camera to see the projector: camera and projector filters on the polarisers, IR
backlight off (``--set hardware.ir_backlight.enabled=false``). The whole arena switches between
black and ``color`` after a random hold of ``hold_min_s``-``hold_max_s``. The switch happens in
the update for a camera frame, so ``experiment_frames`` records which frame caused it (``lit``,
``frame_id``, ``t_cam_ns``); the camera then films when the light actually changed. Analysis:
``scripts/projector_latency.py --session DIR``.
"""

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus.scene import Scene


class LatencyFlash(Experiment):
    LOOP = "closed"  # the stimulus follows the camera frames (no fly dependence)
    ASSAY = "diagnostics"

    def setup(self):
        c = self.cfg
        self.schedule = Schedule([("flash", float(c["duration_s"]))])
        self.color = c["color"]
        self.hold = (float(c["hold_min_s"]), float(c["hold_max_s"]))
        self.rng = self.ctx.rng
        self.lit = 0
        self.next_t = self.hold[1]

    def update(self, t, flies):
        if t >= self.next_t:
            self.lit ^= 1
            self.next_t = t + self.rng.uniform(*self.hold)
        return Scene().disk((0, 0), self.R, self.color if self.lit else [0, 0, 0])

    def frame_record(self, t):
        d = super().frame_record(t)
        d["lit"] = self.lit
        return d
