"""Camera interface: :class:`AbstractCamera`, the :class:`Grab` it returns, and :func:`make_camera`."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np


@dataclass
class Grab:
    """One frame from a camera, with its frame id and device timestamp."""

    frame: np.ndarray  # (H, W) uint8; may be a view valid only until the next grab()
    frame_id: int  # monotonically increasing; gaps mean frames were dropped upstream
    t_cam_ns: int  # device timestamp in ns, or -1 if the source has none


class AbstractCamera(ABC):
    """Frame source interface used by the camera stage."""

    shape: Tuple[int, int]  # (H, W)
    fps: float  # nominal frame rate (for video metadata / replay pacing)

    @abstractmethod
    def open(self) -> None:
        """Open the device or source and start acquisition; raises if it cannot."""
        ...

    @abstractmethod
    def grab(self, timeout_s: float = 1.0) -> Optional[Grab]:
        """Block for the next frame; None on timeout. Raise StopIteration at end of stream."""

    def release(self) -> None:
        """Return the buffer of the last grab to the driver (no-op for most sources)."""

    @abstractmethod
    def close(self) -> None:
        """Stop acquisition and release the device or source."""
        ...

    def info(self) -> dict:
        """Describe the source (type, shape, fps, ...); the camera stage writes it to ``logs/camera_info.json``."""
        return {"type": type(self).__name__, "shape": list(self.shape), "fps": self.fps}

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *exc):
        self.close()


def make_camera(cfg: dict) -> AbstractCamera:
    """Build the camera named by ``cfg["type"]`` (``basler`` default, ``replay``, ``synthetic``).

    :param cfg: the ``camera:`` config section.
    :raises ValueError: for an unknown type.
    """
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
