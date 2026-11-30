"""Strip-family stimulus conditions: building blocks for strip experiments.

Each condition draws one full-arena stimulus around a straight centreline through the
arena centre (``axis="vertical"``: the band |x| < width/2; ``"horizontal"``: |y| < width/2)
and reports, per fly, the distance from the centreline, whether it is inside the band,
and the colour under it (computed from geometry, never read back from the projector).

    Blank(background)                         nothing drawn
    Strip(width, color, background)            solid band
    SurroundOnStrip(width, radius, ...)        nothing drawn except a disk of ``radius`` around
                                               each fly that is inside the (invisible) band
    Gradient(ramp_start, ramp_end, ...)        full colour to ramp_start, linear ramp to the
                                               background at ramp_end (``Gradient.legacy`` for the
                                               legacy width / gradient_width / multiplier form)
    Grating(bar_width, gap_width, speed, ...)  mirrored bars moving out from (or into) the centreline

``condition.render(t, R, flies, states)`` returns the Scene and fills ``states[fly.id]``;
``record(states, fly)`` gives the per-fly log fields. All lengths in mm, colours RGB 0-1.
"""

from __future__ import annotations

from typing import Dict, List, Sequence

import numpy as np

from flyclopszero.stimulus import geometry as geo
from flyclopszero.stimulus.scene import Scene

from .drawing import StripSpec, draw_grating, draw_strip, grating_bars

BLACK, RED = (0.0, 0.0, 0.0), (1.0, 0.0, 0.0)


class Condition:
    """Base condition: the background disk only (``KIND`` ``"blank"``, ``CODE`` 0).

    Subclasses override :meth:`draw` (the stimulus), :meth:`colour_at` (colour under a fly)
    and optionally :meth:`per_fly`. ``background`` and ``color`` are RGB drive levels 0-1;
    ``width`` (mm) is the band that defines ``on_strip``; ``axis`` is ``"vertical"`` (band
    |x| < width/2) or ``"horizontal"`` (|y| < width/2). ``KIND`` names the condition and
    ``CODE`` is logged as ``stimulus_mode`` (legacy numbering).
    """

    KIND = "blank"
    CODE = 0  # logged as stimulus_mode (legacy numbering)

    def __init__(self, background: Sequence[float] = BLACK, width: float = 20.0, axis: str = "vertical", color: Sequence[float] = RED):
        self.background, self.width, self.axis, self.color = tuple(background), float(width), axis, tuple(color)

    # ---- per kind
    def draw(self, scene: Scene, t: float, extent: float) -> None:
        """Draw the stimulus into ``scene``: ``t`` is the time within the segment (s),
        ``extent`` the half-size (mm) shapes must cover.
        """
        pass

    def colour_at(self, d: float, on: bool) -> tuple:
        """RGB under a fly at distance ``d`` (mm) from the centreline; ``on`` = inside the band."""
        return self.background

    # ---- shared
    def render(self, t: float, R: float, flies, states: Dict[int, dict]) -> Scene:
        """``t`` = time within the segment (s)."""
        scene = Scene().disk((0, 0), R, self.background)
        self.draw(scene, t, R + 1.0)
        for f in flies:
            st = states.setdefault(f.id, {})
            if not f.valid:
                st.update(dist=np.inf, on_strip=False, color=self.background)
                continue
            d = geo.strip_distance(f.pos, self.axis)
            on = d < self.width / 2
            st.update(dist=d, on_strip=on, color=self.colour_at(d, on))
            self.per_fly(scene, f, on)
        return scene

    def per_fly(self, scene: Scene, fly, on: bool) -> None:
        """Draw per-fly stimulus after :meth:`draw` (default nothing); ``on`` = the fly is inside the band."""
        pass


class Blank(Condition):
    """No stimulus: the background disk only."""

    pass


class Strip(Condition):
    """Solid band of ``color``, ``width`` wide, along the centreline."""

    KIND, CODE = "strip", 1

    def draw(self, scene, t, extent):
        """Draw the band."""
        draw_strip(scene, StripSpec(width=self.width, axis=self.axis), self.color, extent)

    def colour_at(self, d, on):
        """``color`` inside the band, else the background."""
        return self.color if on else self.background


class SurroundOnStrip(Condition):
    """Invisible band: a disk of ``radius`` (mm) in ``color`` around each fly inside it, nothing else."""

    KIND, CODE = "surround", 2

    def __init__(self, radius: float = 5.0, **kw):
        super().__init__(**kw)
        self.radius = float(radius)

    def colour_at(self, d, on):
        """``color`` inside the band, else the background."""
        return self.color if on else self.background

    def per_fly(self, scene, fly, on):
        """Disk of ``radius`` around the fly while it is inside the band."""
        if on:
            scene.disk((fly.x, fly.y), self.radius, self.color)


class Gradient(Condition):
    """Solid ``color`` out to ``ramp_start`` (mm from the centreline), a linear ramp to the
    background at ``ramp_end``, background beyond. ``width`` still defines ``on_strip``.
    """

    KIND, CODE = "gradient", 3

    def __init__(self, ramp_start: float, ramp_end: float, **kw):
        super().__init__(**kw)
        self.r0, self.r1 = float(ramp_start), float(ramp_end)

    @classmethod
    def legacy(cls, width: float = 20.0, gradient_width: float = 20.0, multiplier: float = 1.0, **kw) -> "Gradient":
        """Legacy 5-mode definition: ramp from w/2 - gw/2 to w/2 + gw/2, scaled by multiplier."""
        r0 = max(width / 2 - gradient_width / 2, 0.0) * multiplier
        r1 = (width / 2 + gradient_width / 2) * multiplier
        return cls(r0, r1, width=width, **kw)

    def draw(self, scene, t, extent):
        """Draw the solid core and the two mirrored ramps."""
        r0, r1, c, b = self.r0, self.r1, self.color, self.background
        if r0 > 0:
            draw_strip(scene, StripSpec(width=2 * r0, axis=self.axis), c, extent)
        for sign in (1, -1):
            a0, a1 = (c, b) if sign > 0 else (b, c)
            if self.axis == "vertical":
                scene.gradient_rect((r0 if sign > 0 else -r1, -extent), r1 - r0, 2 * extent, a0, a1, axis="x")
            else:
                scene.gradient_rect((-extent, r0 if sign > 0 else -r1), 2 * extent, r1 - r0, a0, a1, axis="y")

    def colour_at(self, d, on):
        """Colour at distance ``d``: linear in drive level between ``ramp_start`` and ``ramp_end``."""
        a = 0.0 if d < self.r0 else (min(1.0, (d - self.r0) / (self.r1 - self.r0)) if self.r1 > self.r0 else 1.0)
        return tuple(self.color[j] * (1 - a) + self.background[j] * a for j in range(3))


class Grating(Condition):
    """Mirrored bars of ``bar_width`` separated by ``gap_width`` (mm), moving at ``speed``
    (mm/s) away from (``direction="outward"``) or towards (``"inward"``) the centreline.
    """

    KIND, CODE = "grating", 4

    def __init__(self, bar_width: float = 5.0, gap_width: float = 5.0, speed: float = 15.0, direction: str = "outward", **kw):
        super().__init__(**kw)
        self.bar_width, self.gap_width, self.speed, self.direction = float(bar_width), float(gap_width), float(speed), direction
        self.bars: List[tuple] = []

    def draw(self, scene, t, extent):
        """Compute the bars at ``t`` (:func:`grating_bars`) and draw them on both sides of the centreline."""
        self.bars = grating_bars(t, self.bar_width, self.gap_width, self.speed, extent, self.direction)
        draw_grating(scene, self.bars, self.axis, self.color, extent)

    def colour_at(self, d, on):
        """``color`` if ``d`` falls in a bar as last drawn, else the background."""
        return self.color if any(d0 <= d < d1 for d0, d1 in self.bars) else self.background


def record(states: Dict[int, dict], fly) -> dict:
    """Per-fly log fields (same names as legacy where they exist)."""
    st = states.get(fly.id, {})
    col = st.get("color", BLACK)
    return {
        "distance_from_centerline": float(st.get("dist", np.inf)),
        "on_strip": bool(st.get("on_strip", False)),
        "red_at_position": float(col[0]),
        "green_at_position": float(col[1]),
        "blue_at_position": float(col[2]),
    }
