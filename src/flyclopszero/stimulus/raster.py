"""CPU rasteriser for Scenes (arena mm -> RGB image): previews and the experiment simulator.

Flat-coloured triangles go through ``cv2.fillConvexPoly``; triangles with per-vertex
colours (gradients) are shaded barycentrically. Drawn at 2x and area-downsampled (no
seams between adjacent triangles, smooth edges). Like the renderer, the
result is clipped to the arena disk. Not used on the projector path.
"""

from __future__ import annotations

from typing import Optional, Tuple

import cv2
import numpy as np


def mm_to_img(xy: np.ndarray, size: int, extent: float) -> np.ndarray:
    """Arena mm (origin at the centre, y down) -> image px for an image covering ±extent mm."""
    return (np.asarray(xy, float) + extent) * (size / (2.0 * extent))


def rasterize(vertices: np.ndarray, size: int = 512, radius_mm: float = 75.0, margin_mm: float = 2.0,
              outside: Tuple[int, int, int] = (25, 25, 25), mask_arena: bool = True) -> np.ndarray:
    """``vertices``: Scene.vertices() (N*3 rows of x, y, r, g, b, a). Returns uint8 RGB."""
    extent = radius_mm + margin_mm
    SS = 2
    big = size * SS
    img = np.zeros((big, big, 3), np.float32)
    v = np.asarray(vertices, np.float32).reshape(-1, 3, 6)
    if len(v):
        pts = mm_to_img(v[:, :, :2], big, extent)
        cols = v[:, :, 2:5]
        flat = np.all(np.abs(cols - cols[:, :1]) < 1e-4, axis=(1, 2))
        S = 4  # subpixel bits
        for i in np.where(flat)[0]:
            p = np.round(pts[i] * (1 << S)).astype(np.int32)
            cv2.fillConvexPoly(img, p, tuple(float(c) for c in cols[i, 0]), cv2.LINE_8, S)
        for i in np.where(~flat)[0]:
            _shade(img, pts[i], cols[i])
    img = cv2.resize(img, (size, size), interpolation=cv2.INTER_AREA)
    img = np.clip(img * 255.0, 0, 255).astype(np.uint8)
    if mask_arena:
        m = np.zeros((size, size), np.uint8)
        c = size / 2.0
        cv2.circle(m, (int(round(c * 16)), int(round(c * 16))), int(round(radius_mm * size / (2 * extent) * 16)), 255, -1, cv2.LINE_AA, 4)
        a = (m.astype(np.float32) / 255.0)[..., None]
        img = (img * a + np.array(outside, np.float32) * (1 - a)).astype(np.uint8)
    return img


def _shade(img: np.ndarray, p: np.ndarray, c: np.ndarray) -> None:
    """Barycentric (per-vertex colour) fill of one triangle."""
    h, w = img.shape[:2]
    x0, y0 = np.floor(p.min(0)).astype(int)
    x1, y1 = np.ceil(p.max(0)).astype(int)
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, w - 1), min(y1, h - 1)
    if x1 < x0 or y1 < y0:
        return
    ys, xs = np.mgrid[y0 : y1 + 1, x0 : x1 + 1].astype(np.float32) + 0.5
    (ax, ay), (bx, by), (cx, cy) = p
    den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    if abs(den) < 1e-9:
        return
    l1 = ((by - cy) * (xs - cx) + (cx - bx) * (ys - cy)) / den
    l2 = ((cy - ay) * (xs - cx) + (ax - cx) * (ys - cy)) / den
    l3 = 1 - l1 - l2
    inside = (l1 >= -1e-4) & (l2 >= -1e-4) & (l3 >= -1e-4)
    if not inside.any():
        return
    col = l1[..., None] * c[0] + l2[..., None] * c[1] + l3[..., None] * c[2]
    sub = img[y0 : y1 + 1, x0 : x1 + 1]
    sub[inside] = col[inside]


def draw_flies(img: np.ndarray, flies, radius_mm: float, margin_mm: float = 2.0, labels: bool = True,
               colours: Optional[dict] = None) -> np.ndarray:
    """Overlay flies (body ellipse + heading tick + id) on a rasterised arena image."""
    size = img.shape[0]
    extent = radius_mm + margin_mm
    s = size / (2 * extent)
    for f in flies:
        if not f.valid:
            continue
        c = mm_to_img([f.x, f.y], size, extent)
        h = f.heading if np.isfinite(f.heading) else 0.0
        col = (colours or {}).get(f.id, (255, 255, 255))
        L, W = max(2.0, 1.3 * s), max(1.0, 0.5 * s)  # ~2.6 x 1 mm body
        cv2.ellipse(img, (int(c[0]), int(c[1])), (int(round(L)), int(round(W))), float(np.degrees(h)), 0, 360, (20, 20, 20), -1, cv2.LINE_AA)
        cv2.ellipse(img, (int(c[0]), int(c[1])), (int(round(L)), int(round(W))), float(np.degrees(h)), 0, 360, col, 1, cv2.LINE_AA)
        cv2.circle(img, (int(c[0]), int(c[1])), int(round(max(6.0, 2.5 * s))), col, 1, cv2.LINE_AA)  # halo: visible at any size
        tip = c + 2.2 * L * np.array([np.cos(h), np.sin(h)])
        cv2.line(img, (int(c[0]), int(c[1])), (int(tip[0]), int(tip[1])), col, 1, cv2.LINE_AA)
        if labels:
            cv2.putText(img, str(f.id), (int(c[0] + L + 2), int(c[1] - L - 2)), cv2.FONT_HERSHEY_SIMPLEX, 0.4, col, 1, cv2.LINE_AA)
    return img
