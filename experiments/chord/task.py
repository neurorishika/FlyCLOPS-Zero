"""Chord family task (legacy closed_loop_chord_blueback)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional

import numpy as np

from flyclopszero.stimulus import geometry as geo
from flyclopszero.stimulus.geometry import LEGACY_MM_PER_PX
from flyclopszero.stimulus.scene import Scene


# ============================================================================ chord
@dataclass
class ChordParams:
    """Parameters of :class:`ChordTask`.

    ``half_length``: the line runs from ``-half_length`` to ``+half_length`` (mm) through the
    centre. ``width``: its stroke (mm). ``max_engagement_angle``: rad between the direction
    of motion and the direction to the centre. Gating: ``min_speed_mm_s`` (raw
    ``Fly.speed``) and ``max_angular_velocity`` (rad/s, ``|Fly.angular_velocity_smooth|``).
    ``timeout_s``: how long a line stays. ``path_steps``: points of the logged path.
    """

    half_length: float = 50.0  # mm, legacy "imaginary engagement circle" radius
    width: float = 100 * LEGACY_MM_PER_PX  # legacy: 100 px line
    max_engagement_angle: float = np.deg2rad(15)
    min_speed_mm_s: float = 150 * LEGACY_MM_PER_PX
    max_angular_velocity: float = np.pi / 4
    timeout_s: float = 3.0
    path_steps: int = 30


class ChordTask:
    """Legacy closed_loop_chord_blueback: when a fly heads toward the centre (within
    ``max_engagement_angle``), draw a line through the centre parallel to its heading;
    it disappears after ``timeout_s``."""

    def __init__(self, p: ChordParams, color=(1, 0, 0)):
        self.p = p
        self.color = tuple(color)
        self.states: Dict[int, dict] = {}
        self._last_t: Optional[float] = None

    def step(self, t: float, flies) -> None:
        """Advance the task to time ``t`` (s).

        A fly whose direction of motion (``Fly.direction``) points to the centre within
        ``max_engagement_angle`` and that passes the speed and turn gates gets a line through
        the centre parallel to that direction; the line is removed ``timeout_s`` after it
        appeared.
        """
        dt = 0.0 if self._last_t is None else t - self._last_t
        self._last_t = t
        p = self.p
        for fly in flies:
            st = self.states.setdefault(fly.id, {"in_task": False, "engaged": False, "path": None, "timer": 0.0, "angle_diff": np.nan})
            if not fly.valid or not np.isfinite(fly.direction):
                st["in_task"] = False
                st["angle_diff"] = np.nan
            else:
                desired = np.arctan2(-fly.y, -fly.x)
                st["angle_diff"] = float(abs(geo.wrap_pi(fly.direction - desired)))
                st["in_task"] = st["angle_diff"] < p.max_engagement_angle
            if st["in_task"] and not st["engaged"]:
                ok = (
                    np.isfinite(fly.speed)
                    and fly.speed >= p.min_speed_mm_s
                    and np.isfinite(fly.angular_velocity_smooth)
                    and abs(fly.angular_velocity_smooth) <= p.max_angular_velocity
                )
                if ok:
                    v = np.array([np.cos(fly.direction), np.sin(fly.direction)])
                    st["path"] = np.linspace(p.half_length * v, -p.half_length * v, p.path_steps)
                    st["engaged"] = True
                    st["timer"] = 0.0
            else:
                # legacy quirk preserved: the timer also runs while not in task
                st["timer"] += dt
                if st["timer"] > p.timeout_s:
                    st["engaged"] = False
                    st["path"] = None
                    st["timer"] = 0.0

    def draw(self, scene: Scene) -> Scene:
        """Add every active line to ``scene``; returns ``scene``."""
        for st in self.states.values():
            if st["engaged"] and st["path"] is not None:
                scene.polyline(st["path"], self.p.width, self.color)
        return scene

    def record(self, fly) -> dict:
        """Per-fly log fields: ``in_task``, ``engaged``, ``angle_to_center`` (rad),
        ``distance_from_center`` (mm) and ``engagement_path`` ((path_steps, 2) mm, NaN
        without a line).
        """
        st = self.states.get(fly.id, {})
        path = st.get("path")
        return {
            "in_task": bool(st.get("in_task", False)),
            "engaged": bool(st.get("engaged", False)),
            "angle_to_center": float(st.get("angle_diff", np.nan)),
            "distance_from_center": float(np.hypot(fly.x, fly.y)),
            "engagement_path": path if path is not None else np.full((self.p.path_steps, 2), np.nan),
        }
