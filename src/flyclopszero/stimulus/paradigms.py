"""Reusable stimulus paradigms ported from legacy FlyProjection experiments.

Everything is in arena mm (origin = arena centre). Legacy pixel parameters were
converted with the legacy scale (~0.0798 mm/px); see docs/legacy-flyprojection.md §8
for the original definitions. Behavioural logic follows the legacy code line by line,
with these deliberate changes:

* "Is the fly on the red stimulus?" is computed from the geometry that is being drawn
  (continuous distance to trails/lassos) instead of reading back last frame's projector
  pixel (legacy had a one-frame lag and, in surround mode, a dotted 30-point test).
* Timers use the real elapsed time between updates.
* Colours sampled "at position" are computed from geometry and logged in the correct
  R, G, B order (legacy mislabelled green as blue).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence

import numpy as np
from numba import njit

from . import geometry as geo
from .scene import Scene

LEGACY_MM_PER_PX = 0.0797585862287513  # legacy rig scale (2026-02 calibration), for unit conversion


# ============================================================================ lasso
@njit(cache=True)
def _lasso_integrate(r, theta, r_dot, theta_dot, r0, k_r, c_r, w, c_theta, eps, dt, max_steps):
    out = np.empty((max_steps, 4))
    out[0, 0] = r
    out[0, 1] = theta
    out[0, 2] = r_dot
    out[0, 3] = theta_dot
    n = 1
    while abs(r - r0) >= eps and n < max_steps:
        # explicit Euler, identical to legacy integrate_with_stopping
        dr = r_dot
        dth = theta_dot
        ddr = -c_r * r_dot - k_r * (r - r0)
        ddth = -c_theta * (theta_dot - w)
        r += dr * dt
        theta += dth * dt
        r_dot += ddr * dt
        theta_dot += ddth * dt
        out[n, 0] = r
        out[n, 1] = theta
        out[n, 2] = r_dot
        out[n, 3] = theta_dot
        n += 1
    return out[:n]


@dataclass
class LassoParams:
    k_r: float = 1.0
    c_r: Optional[float] = None  # default critical damping 2*sqrt(k_r)
    w: float = 0.2
    c_theta: float = 1.0
    epsilon_mm: float = 0.01 * LEGACY_MM_PER_PX  # legacy: 0.01 px
    t_max: float = 1000.0
    dt: float = 0.05
    path_steps: int = 30
    min_speed_mm_s: float = 150 * LEGACY_MM_PER_PX  # legacy: 150 px/s on raw velocity
    max_angular_velocity: float = np.pi / 4
    task_boundary_mm: float = 5.0
    avoid_intersections: bool = True
    # Legacy resampled the 4-column (x, y, x_dot, y_dot) trajectory, so the 30 path points are
    # spaced by arc length in position *and velocity*. Reproduce that (the drawn shape) exactly.
    legacy_resample: bool = True
    # Legacy's sweep-line paths_intersect reports an intersection whenever the two paths'
    # bounding boxes overlap (verified 1500/1500 against the legacy function), so a new lasso
    # was refused whenever another fly's lasso was roughly nearby. "legacy_bbox" reproduces the
    # paradigm as run in all existing data; "exact" only refuses true crossings.
    intersection_rule: str = "legacy_bbox"

    @classmethod
    def from_config(cls, d: Optional[dict]) -> "LassoParams":
        d = d or {}
        return cls(**{k: v for k, v in d.items() if k in cls.__dataclass_fields__})


def make_lasso(fly, radius: float, width: float, p: LassoParams, other_paths: Sequence[np.ndarray] = ()) -> Optional[np.ndarray]:
    """Legacy ``attempt_engagement``: guide path from the fly onto the ring of ``radius``.

    Returns a (path_steps, 2) mm path, or None if the gating conditions fail.
    Gating (legacy): finite state; raw speed >= min; |angular velocity| <= max; fly farther
    than width/2 + task_boundary from the ring; heading (direction of motion) toward the ring;
    path does not cross another fly's lasso.
    """
    x, y, d, v, av = fly.x, fly.y, fly.direction, fly.speed, fly.angular_velocity_smooth
    if not (np.isfinite(x) and np.isfinite(y) and np.isfinite(d) and np.isfinite(v) and np.isfinite(av)):
        return None
    if v < p.min_speed_mm_s or abs(av) > p.max_angular_velocity:
        return None
    r = float(np.hypot(x, y))
    mag = abs(radius - r)
    if mag < width / 2 + p.task_boundary_mm:
        return None
    if r == 0.0:
        return None
    vx, vy = mag * np.cos(d), mag * np.sin(d)
    theta = np.arctan2(y, x)
    r_dot = (x * vx + y * vy) / r
    theta_dot = (x * vy - y * vx) / r**2
    if (r < radius and r_dot < 0) or (r > radius and r_dot > 0):  # check_orientation
        return None
    w_ = p.w * np.sign(theta_dot)
    c_r = p.c_r if p.c_r is not None else 2 * np.sqrt(p.k_r)
    max_steps = int(p.t_max / p.dt)
    traj = _lasso_integrate(r, theta, r_dot, theta_dot, radius, p.k_r, c_r, w_, p.c_theta, p.epsilon_mm, p.dt, max_steps)
    R, TH, RD, THD = traj[:, 0], traj[:, 1], traj[:, 2], traj[:, 3]
    cos, sin = np.cos(TH), np.sin(TH)
    xy = np.c_[R * cos, R * sin]
    if p.avoid_intersections and other_paths:
        test = geo.bboxes_overlap if p.intersection_rule == "legacy_bbox" else geo.paths_intersect
        if any(test(xy, o) for o in other_paths):
            return None
    if not p.legacy_resample:
        return geo.resample_path(xy, p.path_steps)
    state = np.c_[xy, RD * cos - R * THD * sin, RD * sin + R * THD * cos]
    seg = np.sqrt((np.diff(state, axis=0) ** 2).sum(axis=1))
    s = np.r_[0.0, np.cumsum(seg)]
    if s[-1] == 0:
        return np.repeat(xy[:1], p.path_steps, axis=0)
    u = np.linspace(0, 1, p.path_steps)
    return np.c_[np.interp(u, s / s[-1], xy[:, 0]), np.interp(u, s / s[-1], xy[:, 1])]


# ============================================================================ trail task
@dataclass
class TrailFlyState:
    in_task: bool = False
    engaged: bool = False
    path: Optional[np.ndarray] = None
    time_since_last_encounter: float = 0.0
    distance_from_trail: float = np.inf
    on_stimulus: bool = False
    shown_color: tuple = (0.0, 0.0, 0.0)
    n_engagements: int = 0
    n_task_entries: int = 0


class TrailTask:
    """Ring trail(s) + optional lasso engagement + optional fly-centred surround.

    Covers legacy closed_loop_trail_{blue,noblue}back, thin/thick, *_nolasso, *_surround,
    *_surround_nolasso, open_loop_trail_*, dynamic and multi-ring variants.

    Parameters
    ----------
    radius, width : ring radius / thickness (mm). ``radii`` may be updated every frame via
        :meth:`set_radii` (dynamic / expanding rings; distance = nearest ring).
    lasso : enable engagement paths.
    mode : "visible" (draw rings and lassos) or "surround" (draw nothing but a disk of
        ``surround_radius`` around each fly, in trail colour while on the virtual trail or
        its own lasso, else background colour).
    closed_loop_task : run the in-task state machine (always on in legacy closed-loop and
        nolasso scripts; open-loop scripts only logged distance).
    """

    def __init__(
        self,
        radius: float,
        width: float,
        trail_color,
        background_color,
        lasso: bool = True,
        lasso_params: Optional[LassoParams] = None,
        mode: str = "visible",
        surround_radius: float = 10.0,
        max_time_outside_pretask: float = 3.0,
        max_time_outside_intask: float = 10.0,
        task_boundary_mm: Optional[float] = None,
        rng: Optional[np.random.Generator] = None,
        task_rule: str = "closed_loop",
    ):
        # task_rule "closed_loop": legacy closed-loop scripts (enter on trail or red; leave beyond
        #   width/2 + task_boundary or after max_time_outside_intask; lasso engagement).
        # task_rule "timer": legacy open-loop / *_nolasso surround / alternation-surround scripts
        #   (enter on trail; leave only after max_time_outside_intask continuously off it).
        self.radii = [float(radius)]
        self.width = float(width)
        self.trail_color = tuple(trail_color)
        self.bg_color = tuple(background_color)
        self.lasso = lasso
        self.lp = lasso_params or LassoParams()
        if task_boundary_mm is not None:
            self.lp.task_boundary_mm = task_boundary_mm
        assert mode in ("visible", "surround")
        self.mode = mode
        assert task_rule in ("closed_loop", "timer")
        self.task_rule = task_rule
        self.surround_radius = surround_radius
        self.max_out_pre = max_time_outside_pretask
        self.max_out_in = max_time_outside_intask
        self.rng = rng or np.random.default_rng()
        self.states: Dict[int, TrailFlyState] = {}
        self._last_t: Optional[float] = None
        self.lasso_radius_index = 0  # which ring the lasso targets (first)

    # -------------------------------------------------------------- params
    def set_radii(self, radii: Sequence[float]) -> None:
        self.radii = [float(r) for r in radii]

    def set_width(self, width: float) -> None:
        self.width = float(width)

    def set_colors(self, trail_color, background_color) -> None:
        self.trail_color, self.bg_color = tuple(trail_color), tuple(background_color)

    def reset(self) -> None:
        self.states.clear()

    # -------------------------------------------------------------- geometry
    def ring_distance(self, p) -> float:
        if not self.radii or not np.all(np.isfinite(p)):
            return np.inf
        r = float(np.hypot(p[0], p[1]))
        return float(min(abs(r - R) for R in self.radii))

    def _on_paths(self, p, paths) -> bool:
        return any(geo.point_to_polyline_distance(p, path) < self.width / 2 for path in paths)

    # -------------------------------------------------------------- update
    def step(self, t: float, flies, on_red_override: Optional[Dict[int, bool]] = None, shuffle: bool = True) -> None:
        """Advance the task one update. ``on_red_override`` (fly id -> bool) replaces the
        geometric "fly is on red" test; used to replay legacy sessions, which logged the
        projector pixel under the fly."""
        dt = 0.0 if self._last_t is None else max(0.0, t - self._last_t)
        self._last_t = t
        order = list(flies)
        if shuffle:
            self.rng.shuffle(order)  # legacy: shuffle so no fly always gets priority
        w2 = self.width / 2
        for fly in order:
            st = self.states.setdefault(fly.id, TrailFlyState())
            p = (fly.x, fly.y)
            valid = fly.valid
            d = self.ring_distance(p) if valid else np.inf
            st.distance_from_trail = d
            # what is red under the fly right now (geometry, not pixel readback)
            if not valid:
                on_red = False
            elif d < w2:
                on_red = True
            elif self.mode == "visible":
                on_red = self._on_paths(p, [s.path for s in self.states.values() if s.path is not None])
            else:  # surround: only the fly's own (invisible) lasso counts
                on_red = st.path is not None and self._on_paths(p, [st.path])
            if on_red_override is not None and fly.id in on_red_override:
                on_red = bool(on_red_override[fly.id])
            st.on_stimulus = on_red

            if self.task_rule == "timer":
                if not st.in_task and d < w2:
                    st.in_task = True
                    st.n_task_entries += 1
                    st.time_since_last_encounter = 0.0
                if st.in_task:
                    if d < w2:
                        st.time_since_last_encounter = 0.0
                    else:
                        st.time_since_last_encounter += dt
                        if st.time_since_last_encounter > self.max_out_in:
                            st.in_task = False
                            st.time_since_last_encounter = 0.0
                else:
                    st.time_since_last_encounter = 0.0
                if self.mode == "surround":
                    st.on_stimulus = d < w2  # timer-rule surround scripts light the disk on the trail only
                continue

            if not st.in_task and d < w2:
                st.in_task = True
                st.n_task_entries += 1
                st.engaged = False
                st.path = None
                st.time_since_last_encounter = 0.0
            if st.in_task:
                st.time_since_last_encounter = 0.0 if d < w2 else st.time_since_last_encounter + dt
            else:
                st.time_since_last_encounter = 0.0 if on_red else st.time_since_last_encounter + dt

            if not st.engaged:
                path = None
                if st.in_task:
                    if st.time_since_last_encounter > self.max_out_in or d > w2 + self.lp.task_boundary_mm:
                        st.in_task = False
                        path = self._try_lasso(fly)
                else:
                    if on_red:
                        st.in_task = True
                        st.n_task_entries += 1
                    else:
                        path = self._try_lasso(fly)
                if path is not None:
                    st.engaged = True
                    st.path = path
                    st.n_engagements += 1
            else:
                if st.time_since_last_encounter > self.max_out_pre:
                    st.in_task = False
                    st.engaged = False
                    st.path = None
                    st.time_since_last_encounter = 0.0

    def measure_only(self, flies) -> None:
        """Blank segments: log distance to the (virtual) trail without running the task."""
        for fly in flies:
            st = self.states.setdefault(fly.id, TrailFlyState())
            st.distance_from_trail = self.ring_distance((fly.x, fly.y)) if fly.valid else np.inf
            st.on_stimulus = False
            st.shown_color = self.bg_color

    def _try_lasso(self, fly) -> Optional[np.ndarray]:
        if not self.lasso or not self.radii:
            return None
        others = [s.path for i, s in self.states.items() if i != fly.id and s.path is not None]
        return make_lasso(fly, self.radii[self.lasso_radius_index], self.width, self.lp, others)

    # -------------------------------------------------------------- drawing
    def draw(self, scene: Scene, flies) -> Scene:
        if self.mode == "visible":
            for R in self.radii:
                scene.ring((0.0, 0.0), R, self.width, self.trail_color)
            for st in self.states.values():
                if st.path is not None:
                    scene.polyline(st.path, self.width, self.trail_color)
            for fly in flies:
                st = self.states.get(fly.id)
                if st is not None:
                    st.shown_color = self.trail_color if st.on_stimulus else self.bg_color
        else:
            for fly in flies:
                st = self.states.get(fly.id)
                if st is None or not fly.valid:
                    continue
                st.shown_color = self.trail_color if st.on_stimulus else self.bg_color
                scene.disk((fly.x, fly.y), self.surround_radius, st.shown_color)
        return scene

    def record(self, fly, path_steps: Optional[int] = None) -> dict:
        st = self.states.get(fly.id, TrailFlyState())
        n = path_steps or self.lp.path_steps
        path = st.path if st.path is not None else np.full((n, 2), np.nan)
        c = st.shown_color
        return {
            "in_task": st.in_task,
            "engaged": st.engaged,
            "on_stimulus": st.on_stimulus,
            "distance_from_trail": st.distance_from_trail,
            "time_since_last_encounter": st.time_since_last_encounter,
            "red_at_position": float(c[0]),
            "green_at_position": float(c[1]),
            "blue_at_position": float(c[2]),
            "engagement_path": path,
        }


# ============================================================================ strips
@dataclass
class StripSpec:
    width: float = 20.0  # mm
    axis: str = "vertical"  # vertical: band |x| < w/2 ; horizontal: |y| < w/2
    offset: float = 0.0


def draw_strip(scene: Scene, s: StripSpec, color, extent: float) -> Scene:
    if s.axis == "vertical":
        return scene.rect((s.offset - s.width / 2, -extent), s.width, 2 * extent, color)
    return scene.rect((-extent, s.offset - s.width / 2), 2 * extent, s.width, color)


def draw_gradient_strip(scene: Scene, s: StripSpec, gradient_width: float, color, background, extent: float) -> Scene:
    """Legacy gradient: solid to |d| = w/2 - gw/2, linear ramp to background at w/2 + gw/2."""
    g0 = max(0.0, s.width / 2 - gradient_width / 2)
    g1 = s.width / 2 + gradient_width / 2
    o = s.offset
    if s.axis == "vertical":
        if g0 > 0:
            scene.rect((o - g0, -extent), 2 * g0, 2 * extent, color)
        scene.gradient_rect((o + g0, -extent), g1 - g0, 2 * extent, color, background, axis="x")
        scene.gradient_rect((o - g1, -extent), g1 - g0, 2 * extent, background, color, axis="x")
    else:
        if g0 > 0:
            scene.rect((-extent, o - g0), 2 * extent, 2 * g0, color)
        scene.gradient_rect((-extent, o + g0), 2 * extent, g1 - g0, color, background, axis="y")
        scene.gradient_rect((-extent, o - g1), 2 * extent, g1 - g0, background, color, axis="y")
    return scene


def gradient_color_at(d: float, s: StripSpec, gradient_width: float, color, background) -> tuple:
    g0 = max(0.0, s.width / 2 - gradient_width / 2)
    g1 = s.width / 2 + gradient_width / 2
    d = abs(d)
    if d < g0:
        return tuple(color)
    if d <= g1 and g1 > g0:
        a = (d - g0) / (g1 - g0)
        return tuple(color[j] * (1 - a) + background[j] * a for j in range(3))
    return tuple(background)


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
    for d0, d1 in bars:
        w = d1 - d0
        if axis == "vertical":
            scene.rect((d0, -extent), w, 2 * extent, color)
            scene.rect((-d1, -extent), w, 2 * extent, color)
        else:
            scene.rect((-extent, d0), 2 * extent, w, color)
            scene.rect((-extent, -d1), 2 * extent, w, color)
    return scene


def on_bars(d: float, bars) -> bool:
    d = abs(d)
    return any(d0 <= d < d1 for d0, d1 in bars)


# ============================================================================ chord
@dataclass
class ChordParams:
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
        for st in self.states.values():
            if st["engaged"] and st["path"] is not None:
                scene.polyline(st["path"], self.p.width, self.color)
        return scene

    def record(self, fly) -> dict:
        st = self.states.get(fly.id, {})
        path = st.get("path")
        return {
            "in_task": bool(st.get("in_task", False)),
            "engaged": bool(st.get("engaged", False)),
            "angle_to_center": float(st.get("angle_diff", np.nan)),
            "distance_from_center": float(np.hypot(fly.x, fly.y)),
            "engagement_path": path if path is not None else np.full((self.p.path_steps, 2), np.nan),
        }


# ============================================================================ expanding rings
class ExpandingRings:
    """Legacy dynamic trails.

    * ``spawn_fraction=None``: single ring cycling start->end over ``expansion_s``, held at
      ``end`` for ``hold_s``, then restarting (closed_loop_*_nolasso_dynamic,
      open_loop_trail_nolasso_dynamic).
    * ``spawn_fraction=f``: a new ring starts when the newest reaches ``f`` of its expansion;
      rings disappear on reaching ``end`` (open_loop_trail_nolasso_dynamic_mult).
    """

    def __init__(self, start: float, end: float, expansion_s: float, hold_s: float = 0.0, spawn_fraction: Optional[float] = None):
        self.start, self.end = float(start), float(end)
        self.expansion_s, self.hold_s = float(expansion_s), float(hold_s)
        self.spawn_fraction = spawn_fraction
        self._births: List[float] = []

    def radii(self, t: float) -> List[float]:
        if self.spawn_fraction is None:
            cyc = self.expansion_s + self.hold_s
            ct = t % cyc if cyc > 0 else 0.0
            f = min(1.0, ct / self.expansion_s) if self.expansion_s > 0 else 1.0
            return [self.start + f * (self.end - self.start)]
        if not self._births:
            self._births.append(t)
        radii, alive = [], []
        for b in self._births:
            f = (t - b) / self.expansion_s
            r = self.start + min(1.0, f) * (self.end - self.start)
            radii.append(r)
            if r < self.end:
                alive.append(b)
        self._births = alive
        trig = self.start + self.spawn_fraction * (self.end - self.start)
        if not self._births or self.start + min(1.0, (t - self._births[-1]) / self.expansion_s) * (self.end - self.start) >= trig:
            self._births.append(t)
        return radii
