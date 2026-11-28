from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np


@dataclass
class Grab:
    frame: np.ndarray  # (H, W) uint8; may be a view valid only until the next grab()
    frame_id: int  # monotonically increasing; gaps mean frames were dropped upstream
    t_cam_ns: int  # device timestamp in ns, or -1 if the source has none


class AbstractCamera(ABC):
    """Frame source interface used by the camera stage."""

    shape: Tuple[int, int]  # (H, W)
    fps: float  # nominal frame rate (for video metadata / replay pacing)

    @abstractmethod
    def open(self) -> None: ...

    @abstractmethod
    def grab(self, timeout_s: float = 1.0) -> Optional[Grab]:
        """Block for the next frame; None on timeout. Raise StopIteration at end of stream."""

    def release(self) -> None:
        """Return the buffer of the last grab to the driver (no-op for most sources)."""

    @abstractmethod
    def close(self) -> None: ...

    def info(self) -> dict:
        return {"type": type(self).__name__, "shape": list(self.shape), "fps": self.fps}

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *exc):
        self.close()


def make_camera(cfg: dict) -> AbstractCamera:
    kind = cfg.get("type", "basler")
    if kind == "basler":
        from .basler import BaslerCamera

        return BaslerCamera(cfg)
    if kind == "replay":
        from .replay import ReplayCamera

        return ReplayCamera(cfg)
    if kind == "synthetic":
        from .synthetic import SyntheticCamera

        return SyntheticCamera(cfg)
    raise ValueError(f"unknown camera type {kind!r}")
