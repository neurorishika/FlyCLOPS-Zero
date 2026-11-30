"""Strip family drawing helpers: strips, gradients and mirrored gratings (arena mm)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List

from flyclopszero.stimulus.scene import Scene


# ============================================================================ strips
@dataclass
class StripSpec:
    """Band of ``width`` (mm): ``axis="vertical"`` is |x - offset| < width/2, ``"horizontal"``
    is |y - offset| < width/2.
    """

    width: float = 20.0  # mm
    axis: str = "vertical"  # vertical: band |x| < w/2 ; horizontal: |y| < w/2
    offset: float = 0.0


def draw_strip(scene: Scene, s: StripSpec, color, extent: float) -> Scene:
    """Add band ``s`` in ``color`` as a rectangle reaching ``+/-extent`` (mm) along its length; returns ``scene``."""
    if s.axis == "vertical":
        return scene.rect((s.offset - s.width / 2, -extent), s.width, 2 * extent, color)
    return scene.rect((-extent, s.offset - s.width / 2), 2 * extent, s.width, color)


def grating_bars(t: float, bar_width: float, gap_width: float, speed: float, extent: float, direction: str = "outward") -> List[tuple]:
    """Legacy mirrored grating: bar intervals [d0, d1] (distance from centreline)."""
    period = bar_width + gap_width
    phase = (speed * t) % period
    if direction == "inward":
        phase = (period - phase) % period
    bars = []
    d = phase - period
    while d < extent:
        d0, d1 = max(d, 0.0), min(d + bar_width, extent)
        if d1 > d0:
            bars.append((d0, d1))
        d += period
    return bars


def draw_grating(scene: Scene, bars, axis: str, color, extent: float) -> Scene:
    """Add each bar ``(d0, d1)`` (mm from the centreline, :func:`grating_bars`) on both sides
    of the centreline, spanning ``+/-extent`` along it; returns ``scene``.
    """
    for d0, d1 in bars:
        w = d1 - d0
        if axis == "vertical":
            scene.rect((d0, -extent), w, 2 * extent, color)
            scene.rect((-d1, -extent), w, 2 * extent, color)
        else:
            scene.rect((-extent, d0), 2 * extent, w, color)
            scene.rect((-extent, -d1), 2 * extent, w, color)
    return scene
