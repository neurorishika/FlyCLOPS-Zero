"""Computational core of the legacy FlyProjection calibration (scripts/rig_configuration.py).

The procedure (see docs/legacy-flyprojection.md §3) is reproduced step for step; only
the numerics are cleaner/faster:

1. Arena circle in projector space and in camera space (operator clicks; algebraic circle fit).
2. Detail markers: ``detail//3+1`` rings x ``detail`` angles (ring-major), clicked in the
   camera image in index order. Each ring is fitted with an ellipse (Halir-Flusser) and
   subdivided (10 points between neighbours, equal ellipse parameter) in both spaces.
3. Coarse homography from the AprilTag corners (camera -> projector).
4. ``H_refined``: chessboard corners seen by the camera (found in the coarse-warped image,
   mapped back) vs. corners drawn on the projector. Least squares (legacy) or RANSAC.
5. Residual projector correction from the interpolated markers:
   observed = H_refined(camera markers) (where light landed, projector px) vs drawn markers.
   * homography: H_pdc = findHomography(observed, drawn)
   * distortion: scattered interpolation (griddata, cubic) drawn -> observed.
6. Composite backward map ``proj_to_cam(q) = H_refined^-1(M2(q))`` with
   M2 = H_pdc^-1 (homography) or the distortion interpolant. Legacy built the first map
   by griddata over all 4.2 M camera pixels; here it is evaluated analytically (exact).
"""

from __future__ import annotations

from typing import List, Tuple

import cv2
import numpy as np
from scipy.interpolate import griddata

INVALID = -1.0


# --------------------------------------------------------------------------- circles
def fit_circle(points) -> Tuple[np.ndarray, float]:
    """Algebraic least-squares circle (same as legacy ``skg.nsphere_fit``). Returns (center, radius)."""
    p = np.asarray(points, dtype=float)
    A = np.c_[2 * p, np.ones(len(p))]
    b = (p**2).sum(axis=1)
    sol, *_ = np.linalg.lstsq(A, b, rcond=None)
    c = sol[:2]
    r = float(np.sqrt(sol[2] + c @ c))
    return c, r


# --------------------------------------------------------------------------- markers
def detail_marker_polar(detail: int) -> List[Tuple[float, float]]:
    """Legacy marker layout: (radius fraction, angle), ring-major, no centre marker."""
    radial = np.linspace(0, 1, detail // 3 + 2)[1:]
    angular = np.linspace(0, 2 * np.pi, detail + 1)[:-1]
    return [(r, a) for r in radial for a in angular]


def detail_markers(center, radius: float, detail: int) -> np.ndarray:
    """Marker positions ``(N, 2)`` of :func:`detail_marker_polar` on the circle ``center``/``radius``.

    Same units as ``center`` (projector px for the drawn markers); angle 0 along +x.
    """
    return np.array([(center[0] + r * radius * np.cos(a), center[1] + r * radius * np.sin(a)) for r, a in detail_marker_polar(detail)])


def fit_ellipse(x, y):
    """Halir-Flusser direct least squares; returns (x0, y0, a, b, e, phi) like legacy."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    D1 = np.vstack([x**2, x * y, y**2]).T
    D2 = np.vstack([x, y, np.ones(len(x))]).T
    S1, S2, S3 = D1.T @ D1, D1.T @ D2, D2.T @ D2
    T = -np.linalg.inv(S3) @ S2.T
    M = S1 + S2 @ T
    C = np.array(((0, 0, 2), (0, -1, 0), (2, 0, 0)), dtype=float)
    M = np.linalg.inv(C) @ M
    eigval, eigvec = np.linalg.eig(M)
    con = 4 * eigvec[0] * eigvec[2] - eigvec[1] ** 2
    ak = np.real(eigvec[:, np.nonzero(np.real(con) > 0)[0]])
    coeffs = np.concatenate((ak, T @ ak)).ravel()
    a, b, c, d, f, g = coeffs[0], coeffs[1] / 2, coeffs[2], coeffs[3] / 2, coeffs[4] / 2, coeffs[5]
    den = b**2 - a * c
    if den > 0:
        raise ValueError("points do not define an ellipse")
    x0 = (c * d - b * f) / den
    y0 = (a * f - b * d) / den
    num = 2 * (a * f**2 + c * d**2 + g * b**2 - 2 * b * d * f - a * c * g)
    fac = np.sqrt((a - c) ** 2 + 4 * b**2)
    ap = np.sqrt(num / den / (fac - a - c))
    bp = np.sqrt(num / den / (-fac - a - c))
    wide = True
    if ap < bp:
        wide = False
        ap, bp = bp, ap
    r = (bp / ap) ** 2
    e = np.sqrt(1 - (1 / r if r > 1 else r))
    if b == 0:
        phi = 0 if a < c else np.pi / 2
    else:
        phi = np.arctan((2.0 * b) / (a - c)) / 2
        if a > c:
            phi += np.pi / 2
    if not wide:
        phi += np.pi / 2
    return (x0, y0, ap, bp, e, phi % np.pi)


def _ellipse_xy(params, t):
    x0, y0, ap, bp, _, phi = params
    t = np.asarray(t)
    return np.c_[x0 + ap * np.cos(t) * np.cos(phi) - bp * np.sin(t) * np.sin(phi), y0 + ap * np.cos(t) * np.sin(phi) + bp * np.sin(t) * np.cos(phi)]


def _closest_t(params, p) -> float:
    """Global minimiser of the distance to the ellipse (dense grid + Newton-free refine).
    Replaces legacy scipy.shgo (same optimum, ~100x faster)."""
    t = np.linspace(0, 2 * np.pi, 3600, endpoint=False)
    d = ((_ellipse_xy(params, t) - p) ** 2).sum(1)
    t0 = t[np.argmin(d)]
    tt = np.linspace(t0 - 2 * np.pi / 3600, t0 + 2 * np.pi / 3600, 401)
    d = ((_ellipse_xy(params, tt) - p) ** 2).sum(1)
    return float(tt[np.argmin(d)] % (2 * np.pi))


def subdivide_on_ellipse(points, params, subdivisions: int = 10) -> np.ndarray:
    """Points on the ellipse ``params`` (from :func:`fit_ellipse`) through ``points``, closed loop.

    Each point is projected onto the ellipse (closest parameter ``t``); between consecutive
    points (and from the last back to the first) ``subdivisions`` points are inserted at equal
    steps of ``t``. Returns ``len(points) * (subdivisions + 1)`` points, the originals' projections
    included.
    """
    ts = np.array([_closest_t(params, np.asarray(p, float)) for p in points])
    ts = np.unwrap(np.concatenate([ts, [ts[0] + 2 * np.pi]]))
    out = []
    for i in range(len(ts) - 1):
        for t in np.linspace(ts[i], ts[i + 1], subdivisions + 2)[:-1]:
            out.append(_ellipse_xy(params, [t])[0])
    return np.array(out)


def interpolate_rings(markers: np.ndarray, detail: int, subdivisions: int = 10) -> np.ndarray:
    """Per ring (ring-major order): ellipse fit + subdivision. 18 -> 198 points for detail=6."""
    out = []
    for i in range(detail // 3 + 1):
        ring = np.asarray(markers[i * detail : (i + 1) * detail], float)
        params = fit_ellipse(ring[:, 0], ring[:, 1])
        out.extend(subdivide_on_ellipse(ring, params, subdivisions))
    return np.array(out)


# --------------------------------------------------------------------------- patterns
def chessboard_image(proj_size, center, radius: float, n_squares: int = 20, border: float = 1.2) -> Tuple[np.ndarray, float]:
    """Legacy chessboard: inscribed square of the arena circle, white border x1.2."""
    w, h = proj_size
    img = np.zeros((h, w), np.uint8)
    half = radius / np.sqrt(2)
    cx, cy = center
    b = half * border
    cv2.rectangle(img, (int(cx - b), int(cy - b)), (int(cx + b), int(cy + b)), 255, -1)
    sq = 2 * half / n_squares
    x0, y0 = cx - half, cy - half
    for i in range(n_squares):
        for j in range(n_squares):
            if (i + j) % 2 == 1:
                cv2.rectangle(img, (int(x0 + i * sq), int(y0 + j * sq)), (int(x0 + (i + 1) * sq) - 1, int(y0 + (j + 1) * sq) - 1), 0, -1)
    return img, half


def find_chessboard(gray: np.ndarray, n_squares: int):
    """Inner corners ``((n_squares-1)**2, 2)`` of a chessboard in a uint8 image, or None.

    ``cv2.findChessboardCorners`` then ``cornerSubPix`` (11×11 window). The corner order may be
    rotated/flipped relative to another detection; see :func:`align_corner_order`.
    """
    ok, corners = cv2.findChessboardCorners(gray, (n_squares - 1, n_squares - 1), None)
    if not ok:
        return None
    corners = cv2.cornerSubPix(gray, corners, (11, 11), (-1, -1), (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.001))
    return corners.reshape(-1, 2)


def align_corner_order(ref: np.ndarray, pts: np.ndarray, n: int) -> np.ndarray:
    """The symmetric (n-1)x(n-1) grid can be detected rotated/flipped. Choose the grid
    symmetry of ``pts`` that best matches ``ref`` (both in the same space). Legacy did not
    check this."""
    g = pts.reshape(n - 1, n - 1, 2)
    best, best_err = pts, np.inf
    for k in range(4):
        for flip in (False, True):
            cand = np.rot90(g, k)
            if flip:
                cand = cand[:, ::-1]
            c = cand.reshape(-1, 2)
            err = np.mean(np.linalg.norm(c - ref, axis=1))
            if err < best_err:
                best, best_err = c, err
    return best


def preprocess(img: np.ndarray, clip: float = 2.0, tile: int = 8) -> np.ndarray:
    """Legacy camera preprocessing: CLAHE + Otsu threshold."""
    clahe = cv2.createCLAHE(clipLimit=clip, tileGridSize=(tile, tile))
    _, th = cv2.threshold(clahe.apply(img), 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return th


def detect_apriltag(gray: np.ndarray):
    """Corners ``(4, 2)`` of the single AprilTag in ``gray`` (``apriltag`` package), or None.

    Returns None unless exactly one tag is detected.
    """
    import apriltag

    dets = apriltag.Detector().detect(gray)
    if len(dets) != 1:
        return None
    return np.asarray(dets[0].corners, dtype=np.float64)


# --------------------------------------------------------------------------- homographies & maps
def homography(src, dst, ransac: bool = False):
    """Homography ``src -> dst`` and its RMS reprojection error over all points (same units as ``dst``).

    Least squares by default (legacy); ``ransac`` uses RANSAC with a 2 px threshold.

    :returns: ``(H, rms)``.
    """
    H, mask = cv2.findHomography(np.asarray(src, np.float64), np.asarray(dst, np.float64), cv2.RANSAC if ransac else 0, 2.0)
    pred = cv2.perspectiveTransform(np.asarray(src, np.float64).reshape(-1, 1, 2), H).reshape(-1, 2)
    rms = float(np.sqrt(np.mean(np.sum((pred - np.asarray(dst)) ** 2, axis=1))))
    return H, rms


def apply_h(H, pts) -> np.ndarray:
    """Apply homography ``H`` to points ``(N, 2)``; returns ``(N, 2)`` float64."""
    return cv2.perspectiveTransform(np.asarray(pts, np.float64).reshape(-1, 1, 2), H).reshape(-1, 2)


def build_proj_to_cam(
    H_refined: np.ndarray,
    proj_size: Tuple[int, int],
    camera_size: Tuple[int, int],
    method: str,
    drawn_markers: np.ndarray = None,
    observed_markers: np.ndarray = None,
    H_pdc: np.ndarray = None,
    interpolation: str = "cubic",
) -> np.ndarray:
    """Composite backward map (projector h x w x 2 -> camera px)."""
    w, h = proj_size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    q = np.c_[xx.ravel(), yy.ravel()]
    if method == "none":
        m2 = q
    elif method == "homography":
        m2 = apply_h(np.linalg.inv(H_pdc), q)
    elif method == "distortion":
        m2 = griddata(np.asarray(drawn_markers), np.asarray(observed_markers), q, method=interpolation)
    elif method == "field":  # precomputed (h, w, 2) field: projector px -> H_refined-projector px
        m2 = np.asarray(drawn_markers, np.float64).reshape(-1, 2)
    else:
        raise ValueError(method)
    cam = np.full_like(m2, INVALID)
    ok = np.all(np.isfinite(m2), axis=1)
    cam[ok] = apply_h(np.linalg.inv(H_refined), m2[ok])
    cw, ch = camera_size
    bad = ~ok | (cam[:, 0] < 0) | (cam[:, 1] < 0) | (cam[:, 0] > cw - 1) | (cam[:, 1] > ch - 1)
    cam[bad] = INVALID
    return cam.reshape(h, w, 2).astype(np.float32)


def warp_to_projector(cam_img: np.ndarray, proj_to_cam: np.ndarray) -> np.ndarray:
    """Resample a camera-px image into projector px through the backward map ``proj_to_cam``.

    Bilinear; invalid (-1) and out-of-image samples become 0. Computes only (no display).
    """
    return cv2.remap(cam_img, proj_to_cam[..., 0], proj_to_cam[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)


def aa_chessboard(size, x0: float, y0: float, sq: float, n_squares: int, border: float = 1.0, img: np.ndarray = None,
                  supersample: int = 8) -> Tuple[np.ndarray, np.ndarray]:
    """Anti-aliased chessboard with EXACT float geometry: ``n_squares`` x ``n_squares``
    squares of side ``sq`` px from top-left (x0, y0), white border of ``border`` squares.
    OpenCV pixel-centre convention (pixel i centred at i). Returns (uint8 image, expected
    inner corners (n-1)^2 x 2, row-major). Drawn into ``img`` if given (several boards)."""
    w, h = size
    S = supersample
    out = np.zeros((h, w), np.uint8) if img is None else img
    b = border * sq
    # only rasterise the board's bounding box at S x
    bx0, by0 = int(np.floor(x0 - b)) - 2, int(np.floor(y0 - b)) - 2
    bx1, by1 = int(np.ceil(x0 + n_squares * sq + b)) + 3, int(np.ceil(y0 + n_squares * sq + b)) + 3
    bx0, by0, bx1, by1 = max(bx0, 0), max(by0, 0), min(bx1, w), min(by1, h)
    if bx1 <= bx0 or by1 <= by0:
        return out, np.zeros((0, 2))
    big = np.zeros(((by1 - by0) * S, (bx1 - bx0) * S), np.uint8)
    SH = 4

    def P(x, y):  # camera coord -> fixed-point super-sampled coord (pixel edges at k*S)
        """Camera coordinate to fixed-point super-sampled canvas coordinate."""
        return [int(round(((x - bx0) + 0.5) * S * (1 << SH))), int(round(((y - by0) + 0.5) * S * (1 << SH)))]

    def quad(xa, ya, xb, yb, val):
        """Fill the axis-aligned rectangle (xa, ya)-(xb, yb) with ``val`` on the super-sampled canvas."""
        pts = np.array([P(xa, ya), P(xb, ya), P(xb, yb), P(xa, yb)], np.int32)
        cv2.fillConvexPoly(big, pts, val, cv2.LINE_8, SH)

    quad(x0 - b, y0 - b, x0 + n_squares * sq + b, y0 + n_squares * sq + b, 255)
    for i in range(n_squares):
        for j in range(n_squares):
            if (i + j) % 2 == 1:
                quad(x0 + i * sq, y0 + j * sq, x0 + (i + 1) * sq, y0 + (j + 1) * sq, 0)
    small = cv2.resize(big, (bx1 - bx0, by1 - by0), interpolation=cv2.INTER_AREA)
    region = out[by0:by1, bx0:bx1]
    np.maximum(region, small, out=region)
    gx, gy = np.meshgrid(np.arange(1, n_squares), np.arange(1, n_squares))
    corners = np.c_[(x0 + gx * sq).ravel(), (y0 + gy * sq).ravel()]
    return out, corners


def camera_space_chessboard(camera_size, center, radius: float, n_squares: int = 12) -> Tuple[np.ndarray, np.ndarray]:
    """Verification chessboard drawn in *camera* space, anti-aliased with exact float corners
    (the legacy integer-truncated drawing biased the corners by up to ~1.5 px, i.e. a ~0.15 mm
    error floor), inscribed in 0.9 x the circle, plus its expected inner corners."""
    half = radius * 0.9 / np.sqrt(2)
    sq = 2 * half / n_squares
    return aa_chessboard(camera_size, center[0] - half, center[1] - half, sq, n_squares, border=0.1 * n_squares)  # legacy: white border to 1.2 x half


# --------------------------------------------------------------------------- arena edge (automation)
def detect_arena_edge(img: np.ndarray, guess_center=None, r_min_frac: float = 0.3, r_max_frac: float = 0.52, n_rays: int = 720, polarity: int = 0,
                      r_expect: float = None, window_px: float = 12.0):
    """Find the physical arena boundary as the strongest radial intensity step.

    Works on IR-backlit frames (dark arena floor inside a brighter ring) and on projector-lit
    frames. ``polarity``: +1 = dark->bright going outward, -1 = bright->dark, 0 = either.
    Returns (center, radius, inlier_points) from a RANSAC circle fit, or None.
    """
    g = cv2.GaussianBlur(np.asarray(img, np.float32), (0, 0), 4)
    h, w = g.shape
    c0 = np.array(guess_center if guess_center is not None else (w / 2, h / 2), float)
    rmin, rmax = r_min_frac * min(h, w), r_max_frac * min(h, w)
    if r_expect is not None:
        # known edge: search only +-window_px around it, so a neighbouring edge (on this rig the
        # outer edge of the clear band, ~31 px further out) cannot capture the fit
        rmin, rmax = max(1.0, r_expect - window_px), r_expect + window_px
    for _ in range(2):  # re-centre once on the first fit
        r = np.arange(rmin, rmax, 1.0)
        th = np.linspace(0, 2 * np.pi, n_rays, endpoint=False)
        xs = c0[0] + r[None, :] * np.cos(th)[:, None]
        ys = c0[1] + r[None, :] * np.sin(th)[:, None]
        prof = cv2.remap(g, xs.astype(np.float32), ys.astype(np.float32), cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=np.nan)
        grad = np.gradient(prof, axis=1)
        if polarity == 0:
            grad = np.abs(grad)
        else:
            grad = grad * polarity
        grad = np.nan_to_num(grad, nan=-1e9)
        k = np.argmax(grad, axis=1)
        strength = grad[np.arange(n_rays), k]
        good = strength > np.percentile(strength, 30)
        pts = np.c_[xs[np.arange(n_rays), k], ys[np.arange(n_rays), k]][good]
        if len(pts) < 20:
            return None
        rng = np.random.default_rng(0)
        best, best_n = None, 0
        for _ in range(500):
            sample = pts[rng.choice(len(pts), 3, replace=False)]
            try:
                cc, rr = fit_circle(sample)
            except Exception:
                continue
            inl = np.abs(np.hypot(*(pts - cc).T) - rr) < 3.0
            if inl.sum() > best_n:
                best, best_n = inl, inl.sum()
        cc, rr = fit_circle(pts[best])
        c0 = cc
    return cc, float(rr), pts[best]
