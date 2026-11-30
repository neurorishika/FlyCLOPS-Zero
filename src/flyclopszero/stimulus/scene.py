"""Stimulus scenes in arena millimetres, tessellated to triangles.

A :class:`Scene` is built by the experiment every update and sent to the renderer as
one packed float32 vertex buffer ``(n, 6) = [x_mm, y_mm, r, g, b, a]`` drawn as a
triangle list in painter's order (later primitives on top). Tessellation is done
in numpy on the experiment side, so the renderer is a trivial GPU upload + draw.

Geometry is exact: a stroked circle of width ``w`` covers radii ``r ± w/2`` (Cairo
semantics); a filled shape covers exactly its outline (legacy filled *and* stroked,
growing shapes by ``line_width/2`` — not reproduced). Colours are RGB(A) in 0..1,
as in legacy experiments.

Coordinates: origin at arena centre, x right, y down (camera image axes), mm.
"""

from __future__ import annotations

from typing import Iterable, Optional, Sequence, Tuple

import numpy as np

Color = Sequence[float]

# Max chord deviation (mm) used to choose segment counts for curves.
_TOL_MM = 0.05


def _rgba(c: Color) -> np.ndarray:
    c = list(c)
    if len(c) == 3:
        c.append(1.0)
    return np.asarray(c, dtype=np.float32)


def _n_segments(radius: float, sweep: float = 2 * np.pi, min_n: int = 16, max_n: int = 720) -> int:
    if radius <= _TOL_MM:
        return min_n
    step = 2 * np.arccos(max(-1.0, 1 - _TOL_MM / radius))
    return int(np.clip(np.ceil(abs(sweep) / max(step, 1e-3)), min_n, max_n))


def _rot(points: np.ndarray, angle: float, about) -> np.ndarray:
    if not angle:
        return points
    c, s = np.cos(angle), np.sin(angle)
    about = np.asarray(about, dtype=np.float64)
    p = points - about
    return np.c_[p[:, 0] * c - p[:, 1] * s, p[:, 0] * s + p[:, 1] * c] + about


class Scene:
    """One update's stimulus: primitives in arena mm, tessellated to triangles.

    Every primitive appends triangles in painter's order (later on top) and returns the
    scene, so calls chain: ``Scene().background(bg).ring((0, 0), 50.0, 5.0, red)``. Colours
    are RGB or RGBA sequences in 0..1: RGB are projector drive levels (the flat-field
    correction makes each level spatially uniform), alpha blends over what is already drawn
    (default 1). Angles are rad, 0 = +x, positive towards +y. The renderer clips the result
    to the calibrated arena surface (``display.mask_arena``).
    """

    def __init__(self) -> None:
        self._tris: list = []  # list of (k*3, 2) float arrays
        self._cols: list = []  # matching (k*3, 4) colour arrays

    # ------------------------------------------------------------ low level
    def triangles(self, xy: np.ndarray, color, per_vertex: bool = False) -> "Scene":
        """Append raw triangles: ``xy`` reshapes to (3k, 2) mm, every three vertices one triangle.

        ``color`` is one RGB(A) for all, or with ``per_vertex=True`` a (3k, 3 or 4) array,
        interpolated across each triangle.
        """
        xy = np.asarray(xy, dtype=np.float32).reshape(-1, 2)
        if len(xy) == 0:
            return self
        if per_vertex:
            cols = np.asarray(color, dtype=np.float32)
            if cols.shape[1] == 3:
                cols = np.c_[cols, np.ones(len(cols), np.float32)]
        else:
            cols = np.broadcast_to(_rgba(color), (len(xy), 4))
        self._tris.append(xy)
        self._cols.append(cols)
        return self

    def _strip_to_tris(self, outer: np.ndarray, inner: np.ndarray) -> np.ndarray:
        """Triangles between two matching polylines (closed if first==last appended by caller)."""
        a, b = outer[:-1], outer[1:]
        c, d = inner[:-1], inner[1:]
        return np.stack([a, b, c, b, d, c], axis=1).reshape(-1, 2)

    # ------------------------------------------------------------ primitives
    def disk(self, center, radius: float, color: Color) -> "Scene":
        """Filled disk of ``radius`` (mm) at ``center``."""
        return self.sector(center, radius, 0.0, 2 * np.pi, color)

    def ring(self, center, radius: float, width: float, color: Color) -> "Scene":
        """Annulus covering radii [radius - width/2, radius + width/2]."""
        return self.arc(center, radius, 0.0, 2 * np.pi, width, color)

    def circle(self, center, radius: float, color: Color, line_width: float = 0.0, fill: bool = False) -> "Scene":
        """Legacy-style ``add_circle``: filled disk, or a stroked ring of ``line_width``."""
        if fill:
            return self.disk(center, radius, color)
        return self.ring(center, radius, line_width, color)

    def sector(self, center, radius: float, start: float, end: float, color: Color) -> "Scene":
        """Filled pie slice of ``radius`` (mm) from angle ``start`` to ``end`` (rad)."""
        n = _n_segments(radius, end - start)
        t = np.linspace(start, end, n + 1)
        cx, cy = center
        rim = np.c_[cx + radius * np.cos(t), cy + radius * np.sin(t)]
        ctr = np.broadcast_to([cx, cy], (n, 2))
        tris = np.stack([ctr, rim[:-1], rim[1:]], axis=1).reshape(-1, 2)
        return self.triangles(tris, color)

    def arc(self, center, radius: float, start: float, end: float, width: float, color: Color) -> "Scene":
        """Arc stroke: the annulus section ``radius +/- width/2`` (mm) from angle ``start`` to
        ``end`` (rad); nothing for ``width <= 0``.
        """
        if width <= 0:
            return self
        r_in, r_out = max(0.0, radius - width / 2), radius + width / 2
        n = _n_segments(r_out, end - start)
        t = np.linspace(start, end, n + 1)
        cx, cy = center
        cos, sin = np.cos(t), np.sin(t)
        outer = np.c_[cx + r_out * cos, cy + r_out * sin]
        inner = np.c_[cx + r_in * cos, cy + r_in * sin]
        return self.triangles(self._strip_to_tris(outer, inner), color)

    def ellipse(self, center, rx: float, ry: float, color: Color, rotation: float = 0.0) -> "Scene":
        """Filled ellipse with semi-axes ``rx`` (along x) and ``ry`` (along y), rotated by
        ``rotation`` (rad) about ``center``.
        """
        n = _n_segments(max(rx, ry))
        t = np.linspace(0, 2 * np.pi, n + 1)
        rim = np.c_[center[0] + rx * np.cos(t), center[1] + ry * np.sin(t)]
        rim = _rot(rim, rotation, center)
        ctr = np.broadcast_to(center, (n, 2))
        return self.triangles(np.stack([ctr, rim[:-1], rim[1:]], axis=1).reshape(-1, 2), color)

    def rect(self, top_left, width: float, height: float, color: Color, rotation: float = 0.0, fill: bool = True, line_width: float = 0.0) -> "Scene":
        """Rectangle with corner ``top_left`` (smallest x and y) and size ``width`` x ``height`` (mm).

        It is rotated by ``rotation`` (rad) about its centre. Filled, or with ``fill=False`` its
        outline stroked with ``line_width`` (mm, round joins).
        """
        x, y = top_left
        corners = np.array([[x, y], [x + width, y], [x + width, y + height], [x, y + height]], dtype=np.float64)
        center = corners.mean(axis=0)
        corners = _rot(corners, rotation, center)
        if fill:
            return self.triangles(corners[[0, 1, 2, 0, 2, 3]], color)
        return self.polyline(np.vstack([corners, corners[:1]]), line_width, color, closed=True)

    def centered_rect(self, center, width: float, height: float, color: Color, rotation: float = 0.0) -> "Scene":
        """Filled ``width`` x ``height`` rectangle (mm) centred on ``center``, rotated by
        ``rotation`` (rad) about it.
        """
        return self.rect((center[0] - width / 2, center[1] - height / 2), width, height, color, rotation)

    def gradient_rect(self, top_left, width: float, height: float, color_a: Color, color_b: Color, axis: str = "x") -> "Scene":
        """Rectangle with a linear colour ramp from ``color_a`` to ``color_b`` along ``axis``."""
        x, y = top_left
        p = np.array([[x, y], [x + width, y], [x + width, y + height], [x, y + height]], dtype=np.float64)
        a, b = _rgba(color_a), _rgba(color_b)
        cols = np.array([a, b, b, a]) if axis == "x" else np.array([a, a, b, b])
        idx = [0, 1, 2, 0, 2, 3]
        return self.triangles(p[idx], cols[idx], per_vertex=True)

    def polygon(self, points, color: Color) -> "Scene":
        """Filled simple polygon (ear clipping; convex or concave, no self-intersections)."""
        pts = np.asarray(points, dtype=np.float64)
        if len(pts) >= 2 and np.allclose(pts[0], pts[-1]):
            pts = pts[:-1]
        if len(pts) < 3:
            return self
        return self.triangles(pts[_ear_clip(pts)].reshape(-1, 2), color)

    def polyline(self, points, width: float, color: Color, closed: bool = False, round_joins: bool = True) -> "Scene":
        """Thick polyline (legacy ``add_path``/``add_line`` stroke) with round joins and caps."""
        pts = np.asarray(points, dtype=np.float64)
        pts = pts[np.all(np.isfinite(pts), axis=1)]
        if len(pts) < 2 or width <= 0:
            return self
        if closed and not np.allclose(pts[0], pts[-1]):
            pts = np.vstack([pts, pts[:1]])
        d = np.diff(pts, axis=0)
        L = np.linalg.norm(d, axis=1)
        keep = L > 1e-9
        a, b, d, L = pts[:-1][keep], pts[1:][keep], d[keep], L[keep]
        if len(a) == 0:
            return self
        nrm = np.c_[-d[:, 1], d[:, 0]] / L[:, None] * (width / 2)
        q = np.stack([a + nrm, b + nrm, a - nrm, b + nrm, b - nrm, a - nrm], axis=1).reshape(-1, 2)
        self.triangles(q, color)
        if round_joins:
            r = width / 2
            n = _n_segments(r, min_n=8, max_n=48)
            t = np.linspace(0, 2 * np.pi, n + 1)
            unit = np.c_[np.cos(t), np.sin(t)] * r
            joints = pts if not closed else pts[:-1]
            rim = joints[:, None, :] + unit[None, :, :]  # (J, n+1, 2)
            ctr = np.broadcast_to(joints[:, None, :], (len(joints), n, 2))
            tris = np.stack([ctr, rim[:, :-1], rim[:, 1:]], axis=2).reshape(-1, 2)
            self.triangles(tris, color)
        return self

    def line(self, start, end, width: float, color: Color) -> "Scene":
        """Straight stroke of ``width`` (mm) from ``start`` to ``end``, with round caps."""
        return self.polyline([start, end], width, color)

    def background(self, color: Color, radius: float = 1000.0) -> "Scene":
        """Fill everything (the renderer clips to the arena if configured)."""
        return self.centered_rect((0.0, 0.0), 2 * radius, 2 * radius, color)

    def extend(self, other: "Scene") -> "Scene":
        """Append all primitives of ``other`` on top of this scene."""
        self._tris.extend(other._tris)
        self._cols.extend(other._cols)
        return self

    # ------------------------------------------------------------ output
    def vertices(self) -> np.ndarray:
        """All vertices as a (3n, 6) float32 array ``[x_mm, y_mm, r, g, b, a]`` (alpha 1 where only RGB was given)."""
        if not self._tris:
            return np.zeros((0, 6), np.float32)
        xy = np.concatenate(self._tris).astype(np.float32)
        col = np.concatenate(self._cols).astype(np.float32)
        return np.ascontiguousarray(np.c_[xy, col])

    def pack(self) -> bytes:
        """``vertices()`` as bytes: what the experiment stage sends to the renderer."""
        return self.vertices().tobytes()

    @staticmethod
    def unpack(data: bytes) -> np.ndarray:
        """Inverse of :meth:`pack`: a read-only (3n, 6) float32 view of ``data``."""
        return np.frombuffer(data, dtype=np.float32).reshape(-1, 6)

    def __len__(self) -> int:
        return sum(len(t) for t in self._tris) // 3


def _ear_clip(pts: np.ndarray) -> np.ndarray:
    n = len(pts)
    idx = list(range(n))
    area = 0.5 * np.sum(pts[:, 0] * np.roll(pts[:, 1], -1) - np.roll(pts[:, 0], -1) * pts[:, 1])
    if area < 0:
        idx.reverse()
    tris = []

    def cross(o, a, b):
        """2-D cross product of o->a and o->b."""
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    def inside(p, a, b, c):
        """True if ``p`` lies inside or on the positively oriented triangle a, b, c."""
        return cross(a, b, p) >= 0 and cross(b, c, p) >= 0 and cross(c, a, p) >= 0

    guard = 0
    while len(idx) > 3 and guard < 10 * n:
        guard += 1
        for k in range(len(idx)):
            i0, i1, i2 = idx[k - 1], idx[k], idx[(k + 1) % len(idx)]
            a, b, c = pts[i0], pts[i1], pts[i2]
            if cross(a, b, c) <= 0:
                continue
            if any(inside(pts[j], a, b, c) for j in idx if j not in (i0, i1, i2)):
                continue
            tris.append((i0, i1, i2))
            idx.pop(k)
            break
        else:
            break
    if len(idx) == 3:
        tris.append(tuple(idx))
    return np.array(tris, dtype=np.int64)
