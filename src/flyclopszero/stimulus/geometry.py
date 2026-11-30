"""Geometry helpers in arena mm (membership tests are computed from geometry, not by
reading projector pixels back as legacy did, so there is no one-frame lag)."""

from __future__ import annotations

from typing import Sequence

import numpy as np

#: Legacy rig scale (2026-02 calibration); converts legacy pixel parameters to mm.
LEGACY_MM_PER_PX = 0.0797585862287513


def ring_distance(p, radius: float, center=(0.0, 0.0)) -> float:
    """Unsigned distance from point to the circle of ``radius`` (legacy ``distance_from_trail``)."""
    p = np.asarray(p, dtype=float)
    return float(abs(np.hypot(p[0] - center[0], p[1] - center[1]) - radius))


def on_ring(p, radius: float, width: float, center=(0.0, 0.0)) -> bool:
    """True if ``p`` is strictly within ``width / 2`` (mm) of the circle of ``radius`` about ``center``."""
    return ring_distance(p, radius, center) < width / 2


def on_strip(p, width: float, axis: str = "vertical", offset: float = 0.0) -> bool:
    """Strip through the arena: ``vertical`` = band |x - offset| < w/2 (legacy strip scripts)."""
    d = abs(p[0] - offset) if axis == "vertical" else abs(p[1] - offset)
    return bool(d < width / 2)


def strip_distance(p, axis: str = "vertical", offset: float = 0.0) -> float:
    """Distance (mm) from ``p`` to the strip centreline: ``|x - offset|`` for
    ``axis="vertical"``, else ``|y - offset|``.
    """
    return float(abs(p[0] - offset) if axis == "vertical" else abs(p[1] - offset))


def point_to_polyline_distance(p, pts) -> float:
    """Minimum distance from p to a polyline (continuous, not just the vertices)."""
    pts = np.asarray(pts, dtype=float)
    pts = pts[np.all(np.isfinite(pts), axis=1)]
    if len(pts) == 0:
        return float("inf")
    if len(pts) == 1:
        return float(np.hypot(*(np.asarray(p) - pts[0])))
    a, b = pts[:-1], pts[1:]
    ab = b - a
    ap = np.asarray(p, dtype=float) - a
    L2 = np.einsum("ij,ij->i", ab, ab)
    t = np.clip(np.einsum("ij,ij->i", ap, ab) / np.where(L2 > 0, L2, 1), 0, 1)
    proj = a + ab * t[:, None]
    return float(np.min(np.hypot(*(np.asarray(p) - proj).T)))


def segments_intersect(p1, p2, q1, q2) -> bool:
    """True if segment ``p1``-``p2`` crosses segment ``q1``-``q2`` (orientation test; collinear
    segments count as not crossing).
    """
    def orient(a, b, c):
        """Sign of the orientation of triangle a, b, c."""
        return np.sign((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))

    o1, o2, o3, o4 = orient(p1, p2, q1), orient(p1, p2, q2), orient(q1, q2, p1), orient(q1, q2, p2)
    return bool(o1 != o2 and o3 != o4)


def paths_intersect(path_a, path_b) -> bool:
    """True if two polylines cross (legacy ``paths_intersect``), vectorised."""
    A = np.asarray(path_a, dtype=float)
    B = np.asarray(path_b, dtype=float)
    if len(A) < 2 or len(B) < 2:
        return False
    a1, a2 = A[:-1, None, :], A[1:, None, :]
    b1, b2 = B[None, :-1, :], B[None, 1:, :]

    def orient(p, q, r):
        """Element-wise sign of the orientation of triangles p, q, r."""
        return np.sign((q[..., 0] - p[..., 0]) * (r[..., 1] - p[..., 1]) - (q[..., 1] - p[..., 1]) * (r[..., 0] - p[..., 0]))

    o1, o2 = orient(a1, a2, b1), orient(a1, a2, b2)
    o3, o4 = orient(b1, b2, a1), orient(b1, b2, a2)
    return bool(np.any((o1 != o2) & (o3 != o4)))


def bboxes_overlap(path_a, path_b) -> bool:
    """Axis-aligned bounding boxes of two point sets overlap (== legacy paths_intersect)."""
    A = np.asarray(path_a, dtype=float)
    B = np.asarray(path_b, dtype=float)
    A, B = A[np.all(np.isfinite(A), 1)], B[np.all(np.isfinite(B), 1)]
    if len(A) == 0 or len(B) == 0:
        return False
    return not (A[:, 0].max() < B[:, 0].min() or B[:, 0].max() < A[:, 0].min() or A[:, 1].max() < B[:, 1].min() or B[:, 1].max() < A[:, 1].min())


def cartesian_to_polar(p) -> np.ndarray:
    """``[r, theta]`` of point ``p`` (``theta = atan2(y, x)``, rad)."""
    return np.array([np.hypot(p[0], p[1]), np.arctan2(p[1], p[0])])


def polar_to_cartesian(rt) -> np.ndarray:
    """``[x, y]`` of the polar point ``rt = (r, theta)``."""
    return np.array([rt[0] * np.cos(rt[1]), rt[0] * np.sin(rt[1])])


def resample_path(pts: Sequence, n: int) -> np.ndarray:
    """Resample a polyline to ``n`` points evenly spaced in arc length."""
    pts = np.asarray(pts, dtype=float)
    if len(pts) < 2:
        return np.repeat(pts[:1], n, axis=0) if len(pts) else np.zeros((0, 2))
    seg = np.hypot(*np.diff(pts, axis=0).T)
    s = np.r_[0, np.cumsum(seg)]
    if s[-1] == 0:
        return np.repeat(pts[:1], n, axis=0)
    u = np.linspace(0, s[-1], n)
    return np.c_[np.interp(u, s, pts[:, 0]), np.interp(u, s, pts[:, 1])]


def wrap_pi(a):
    """Wrap angle(s) in rad to ``[-pi, pi)``, elementwise."""
    return (np.asarray(a) + np.pi) % (2 * np.pi) - np.pi
