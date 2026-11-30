"""Synthetic arena with moving dark "flies" on a bright backlight.

Deterministic (seeded) and fast; exposes ground-truth positions so the whole
pipeline (tracking, latency, recording) can be tested end to end without hardware.
"""

from __future__ import annotations

import time
from typing import Optional

import cv2
import numpy as np

from .base import AbstractCamera, Grab


class SyntheticCamera(AbstractCamera):
    """Renders ``n_flies`` dark ellipses random-walking in a bright circular arena (px units).

    Seeded by ``seed``; paced at ``fps`` when ``realtime``. After each grab, ``truth`` holds
    the true fly centres (N x 2, px). ``t_cam_ns`` is the host monotonic clock.
    """

    def __init__(self, cfg: dict):
        h, w = int(cfg.get("height", 2048)), int(cfg.get("width", 2048))
        self.shape = (h, w)
        self.fps = float(cfg.get("fps") or cfg.get("nominal_fps", 100.0))
        self.n_flies = int(cfg.get("n_flies", 4))
        self.realtime = bool(cfg.get("realtime", True))
        self.center = np.array(cfg.get("arena_center_px", [w / 2, h / 2]), dtype=float)
        self.radius = float(cfg.get("arena_radius_px", min(h, w) * 0.45))
        self.fly_len = float(cfg.get("fly_length_px", 30))
        self.speed = float(cfg.get("speed_px_s", 150))
        self.noise = float(cfg.get("noise", 4))
        self.rng = np.random.default_rng(int(cfg.get("seed", 0)))
        self._i = 0
        self._bg = None

    def open(self) -> None:
        """Draw the background, place the flies at random and precompute the noise frames."""
        h, w = self.shape
        yy, xx = np.mgrid[0:h, 0:w]
        inside = (xx - self.center[0]) ** 2 + (yy - self.center[1]) ** 2 < self.radius**2
        self._bg = np.where(inside, 210, 60).astype(np.uint8)
        r = self.rng.uniform(0, self.radius * 0.7, self.n_flies)
        a = self.rng.uniform(0, 2 * np.pi, self.n_flies)
        self.pos = self.center + np.c_[r * np.cos(a), r * np.sin(a)]
        self.heading = self.rng.uniform(0, 2 * np.pi, self.n_flies)
        self._t0 = time.monotonic()
        self._noise = self.rng.integers(-int(self.noise), int(self.noise) + 1, size=(4,) + self.shape, dtype=np.int16) if self.noise else None

    def _step(self, dt: float) -> None:
        self.heading += self.rng.normal(0, 1.5 * np.sqrt(dt), self.n_flies)
        v = np.c_[np.cos(self.heading), np.sin(self.heading)] * self.speed * dt
        new = self.pos + v
        d = np.linalg.norm(new - self.center, axis=1)
        out = d > self.radius - self.fly_len
        self.heading[out] += np.pi  # bounce off the wall
        new[out] = self.pos[out]
        self.pos = new

    def grab(self, timeout_s: float = 1.0) -> Optional[Grab]:
        """Advance the flies by one frame period and render the frame; never times out."""
        dt = 1.0 / self.fps
        if self._i:
            self._step(dt)
        img = self._bg.copy()
        for (x, y), th in zip(self.pos, self.heading):
            cv2.ellipse(img, (int(x), int(y)), (int(self.fly_len / 2), int(self.fly_len / 5)), np.degrees(th), 0, 360, 35, -1)
        if self.noise:
            img = np.clip(img.astype(np.int16) + self._noise[self._i % 4], 0, 255).astype(np.uint8)
        if self.realtime:
            target = self._t0 + (self._i + 1) * dt
            delay = target - time.monotonic()
            if delay > 0:
                time.sleep(delay)
        t_ns = time.monotonic_ns()
        g = Grab(frame=img, frame_id=self._i, t_cam_ns=t_ns)
        self.truth = self.pos.copy()
        self._i += 1
        return g

    def close(self) -> None:
        """Nothing to release."""
        pass
