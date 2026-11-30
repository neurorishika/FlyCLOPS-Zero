"""Replay a recorded video as a live camera (offline testing without the rig)."""

from __future__ import annotations

import time
from typing import Optional

import cv2
import numpy as np

from .base import AbstractCamera, Grab


class ReplayCamera(AbstractCamera):
    """Plays a video file as a camera: grey frames resized to ``height`` x ``width``.

    Paced at ``fps`` when ``realtime`` (default), looping from ``start_frame`` when ``loop``
    (default). Frame ids count from 0; there is no device timestamp (``t_cam_ns`` -1).
    """

    def __init__(self, cfg: dict):
        self.path = cfg["path"]
        self.fps = float(cfg.get("fps") or cfg.get("nominal_fps", 100.0))
        self.loop = bool(cfg.get("loop", True))
        self.realtime = bool(cfg.get("realtime", True))
        self.start_frame = int(cfg.get("start_frame", 0))
        h, w = int(cfg.get("height", 2048)), int(cfg.get("width", 2048))
        self.shape = (h, w)
        self.cap = None
        self._i = 0
        self._next_t = 0.0

    def open(self) -> None:
        """Open the video (seeking to ``start_frame``); raises RuntimeError if it cannot be read."""
        self.cap = cv2.VideoCapture(self.path)
        if not self.cap.isOpened():
            raise RuntimeError(f"cannot open {self.path}")
        if self.start_frame:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, self.start_frame)
        self._next_t = time.monotonic()

    def grab(self, timeout_s: float = 1.0) -> Optional[Grab]:
        """Decode the next frame, sleeping to keep the nominal rate when ``realtime``.

        Raises StopIteration at the end of the video unless looping.
        """
        assert self.cap is not None
        ok, img = self.cap.read()
        if not ok:
            if not self.loop:
                raise StopIteration
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, self.start_frame)
            ok, img = self.cap.read()
            if not ok:
                raise StopIteration
        if img.ndim == 3:
            img = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        if img.shape != self.shape:
            img = cv2.resize(img, (self.shape[1], self.shape[0]), interpolation=cv2.INTER_LINEAR)
        if self.realtime:
            self._next_t += 1.0 / self.fps
            delay = self._next_t - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            elif delay < -0.5:  # decoder can't keep up; don't accumulate debt
                self._next_t = time.monotonic()
        g = Grab(frame=np.ascontiguousarray(img), frame_id=self._i, t_cam_ns=-1)
        self._i += 1
        return g

    def close(self) -> None:
        """Release the video."""
        if self.cap is not None:
            self.cap.release()
        self.cap = None

    def info(self) -> dict:
        """Base info plus the video ``path``."""
        d = super().info()
        d["path"] = self.path
        return d
