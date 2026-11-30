"""Projector illumination uniformity: measurement and flat-field correction.

The projector is off-axis, so a field is brighter on one side of the arena. Using the
calibrated camera (camera polariser, projector filter as in experiments, IR backlight off):

Model (per channel c): light at projector pixel q for drive level d is
``L(q, d) = s(q) * R(d)``: a spatial pattern ``s`` (median 1 in the arena) times ONE response
curve ``R`` (``R(0) = 0``, ``R(1) = 1``). Real projectors do not follow a power law (this
rig's response flattens near full drive), so ``R`` is measured, not fitted.

1. Measure full fields per channel at many drive levels (dense sweep, 4-100 %), each
   dark-subtracted, at the longest whole-frame exposure that does not saturate (dim levels
   get long exposures), resample into projector pixels and low-pass (``smooth_mm``, so the
   surface texture is not "corrected").
2. ``R`` = arena-median light per level, normalised to full drive, as a 256-entry table
   (log-log interpolation between measured levels, power law below the lowest reliable one).
3. ``s`` from the full-drive field, specular glare filled in. Separability check: the
   pattern at every reliable level must match ``s``; otherwise one table cannot correct it.
4. Gain (linear light, attenuation only): ``g(q) = target / s(q)``, ``target`` a low
   percentile of ``s``. The renderer outputs ``R^-1( g(q) * R(in) )`` per channel, with an
   ordered dither before the 8-bit output, so EVERY drive level is uniform (not just 100 %).
   :class:`FlatField` is the CPU reference of exactly that shader code.
5. Verify by projecting corrected fields at several levels plus linear gradients across
   the arena (what the strip/gradient experiments show) and measuring what is left.

Calibrations from before 2026-11-30 store ``flatfield`` = per-pixel drive^gamma at 100 % and
a power-law ``flatfield_gamma`` (``mode="powerlaw"``): exact at full drive only.

Caveat: the camera measures light scattered toward it, which includes the camera lens
vignetting. Pass ``camera_flat`` to remove it if needed. A photometer spot-check is the
ground truth.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, Optional, Sequence

import cv2
import numpy as np

CHANNELS = ("red", "green", "blue")
RESPONSE_N = 256  # response table entries (one per 8-bit drive code)
# drive levels of the measurement sweep: down to where the camera still measures it (dim levels
# use long exposures), dense at the top where the gains land (drive ~0.8-1) and the response bends
SWEEP_LEVELS = (0.04, 0.06, 0.08, 0.1, 0.13, 0.16, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0)
VERIFY_LEVELS = (1.0, 0.75, 0.5, 0.25, 0.1)
# 4x4 ordered-dither thresholds (shared with the shader)
BAYER4 = np.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]], np.float64)
# pass criteria of the corrected field (CV inside the arena, glare excluded)
TOL_CV = 0.01  # at drive >= 25 %
TOL_CV_DIM = 0.02  # at drive 10 %
TOL_GRADIENT_CV = 0.015  # along linear gradients: same drive -> same light (per drive band, from GRADIENT_MIN_DRIVE)
# Per-channel exceptions. TEMPORARY (operator, 2026-11-30): blue's brightness pattern changes with
# drive level on this projector (~1 % at 60 %), so one gain map leaves its gradient at ~1.6 %.
# Accepted until the follow-ups in docs/agent/open-items.md (projector picture modes off, or a
# drive-dependent correction); then remove this.
TOL_GRADIENT_CV_CHANNEL = {"blue": 0.02}


def tol_gradient(channel: str) -> float:
    """Gradient pass limit (CV per drive band) for ``channel``: ``TOL_GRADIENT_CV`` unless
    ``TOL_GRADIENT_CV_CHANNEL`` relaxes it (blue, temporarily)."""
    return TOL_GRADIENT_CV_CHANNEL.get(channel, TOL_GRADIENT_CV)
# Below ~50 % drive the stray light (real rig 2026-11-30: ~2.5 % of full drive, uneven across the
# arena) is a large share of a gradient's light, so those bands measure the stray light, not the
# flat-field (the uniform fields check those levels); they are reported, not judged.
GRADIENT_MIN_DRIVE = 0.5
TOL_SEPARABLE = 0.01  # spatial pattern at any level vs at full drive (std of the ratio)


# =========================================================================== response model
def response_table(levels: Sequence[float], light: Sequence[float], n: int = RESPONSE_N) -> np.ndarray:
    """Monotone response table ``R(i / (n - 1))`` with ``R(0) = 0`` and ``R(1) = 1`` from
    measured (drive level, light) pairs (any units; normalised to the light at the highest
    level, which must be 1.0). Log-log interpolation between levels (exact for a power law,
    no chord error between coarse levels), power law below the lowest level with the slope of
    the lowest two."""
    lv = np.asarray(levels, float)
    li = np.asarray(light, float)
    o = np.argsort(lv)
    lv, li = lv[o], li[o]
    ok = li > 0
    lv, li = lv[ok], li[ok]
    if len(lv) < 2 or abs(lv[-1] - 1.0) > 1e-9:
        raise ValueError("response table needs >= 2 levels with light, including 1.0")
    li = li / li[-1]
    x, y = np.log(lv), np.log(li)
    k0 = float(np.clip((y[1] - y[0]) / max(x[1] - x[0], 1e-9), 1.0, 4.0))
    d = np.linspace(0.0, 1.0, n)
    ld = np.log(np.maximum(d, 1e-12))
    out = np.where(d < lv[0], np.exp(y[0] + k0 * (ld - x[0])), np.exp(np.interp(ld, x, y)))
    out[0] = 0.0
    out = np.maximum.accumulate(out)
    out = out + 1e-6 * np.linspace(0.0, 1.0, n)  # strictly increasing: well-defined inverse
    return (out / out[-1]).astype(np.float32)


def lut_eval(lut: np.ndarray, x):
    """Piecewise-linear table lookup at drive ``x`` in [0, 1] (as the shader does)."""
    lut = np.asarray(lut, np.float64)
    return np.interp(np.clip(x, 0.0, 1.0), np.linspace(0.0, 1.0, len(lut)), lut)


def lut_invert(lut: np.ndarray, y):
    """Drive at which the (strictly increasing) table reaches ``y`` (as the shader does)."""
    lut = np.asarray(lut, np.float64)
    return np.interp(np.clip(y, 0.0, 1.0), lut, np.linspace(0.0, 1.0, len(lut)))


def dither_threshold(h: int, w: int) -> np.ndarray:
    """(h, w) ordered-dither threshold in (0, 1) for projector pixel (row, col), row 0 = top."""
    yy, xx = np.mgrid[0:h, 0:w]
    return (BAYER4[yy & 3, xx & 3] + 0.5) / 16.0


@dataclass
class FlatField:
    """A flat-field correction as the renderer applies it (CPU reference of the shader).

    ``mode="lut"``: ``gain`` (h, w, 3) linear-light gain in (0, 1], ``response`` (3, N) table;
    output drive ``R^-1(gain * R(in))``, then ordered dither to 8 bits (``dither``).
    ``mode="powerlaw"`` (calibrations before 2026-11-30): ``gain`` = per-pixel drive^gamma at
    full drive, ``gamma`` (3,); output ``(in^gamma * gain)^(1/gamma)``, no dither."""

    gain: np.ndarray
    response: Optional[np.ndarray] = None
    gamma: Optional[np.ndarray] = None
    mode: str = "lut"
    dither: bool = True

    @classmethod
    def from_calibration(cls, cal, dither: bool = True) -> Optional["FlatField"]:
        """The flat-field stored in a ``Calibration``, by its ``flatfield_mode``: ``"lut"``
        (``flatfield_gain`` + ``flatfield_response``) or ``"powerlaw"`` (``flatfield`` +
        ``flatfield_gamma``, never dithered). ``None`` if the calibration has no flat-field."""
        m = getattr(cal, "flatfield_mode", None)
        if m == "lut":
            return cls(gain=cal.flatfield_gain, response=cal.flatfield_response, mode="lut", dither=dither)
        if m == "powerlaw":
            return cls(gain=cal.flatfield, gamma=np.asarray(cal.flatfield_gamma), mode="powerlaw", dither=False)
        return None

    def drive(self, img: np.ndarray) -> np.ndarray:
        """Corrected output drive (h, w, 3) float in [0, 1] for a drive image ``img``, before
        the 8-bit quantisation."""
        img = np.clip(np.asarray(img, np.float64), 0.0, 1.0)
        out = np.empty_like(img)
        for c in range(3):
            if self.mode == "lut":
                out[..., c] = lut_invert(self.response[c], lut_eval(self.response[c], img[..., c]) * self.gain[..., c])
            else:
                g = float(self.gamma[c])
                out[..., c] = (img[..., c] ** g * self.gain[..., c]) ** (1.0 / g)
        return out

    def image(self, img: np.ndarray) -> np.ndarray:
        """The uint8 projector image the renderer shows for drive image ``img`` (h, w, 3)."""
        d = self.drive(img)
        if self.mode == "lut" and self.dither:
            t = dither_threshold(*d.shape[:2])[..., None]
            return np.clip(np.floor(d * 255.0 + t), 0, 255).astype(np.uint8)
        return np.clip(np.round(d * 255.0), 0, 255).astype(np.uint8)

    @classmethod
    def from_powerlaw(cls, ff: np.ndarray, gamma, levels: Sequence[float], light: Sequence[float]) -> "FlatField":
        """Convert an old power-law flat-field to the table model, using the response measured
        with it (``levels``, arena-median ``light``). The old ``ff`` holds, per pixel, the drive
        ``v`` that brings that pixel to the target at full drive, as ``v^gamma``; the gain that
        does the same at every level is ``R(v) / R(1)``."""
        gamma = np.asarray(gamma, float)
        R = np.stack([response_table(levels, light[c]) for c in range(3)])
        gain = np.empty_like(ff, dtype=np.float32)
        for c in range(3):
            v = np.clip(ff[..., c], 0.0, 1.0) ** (1.0 / gamma[c])
            gain[..., c] = lut_eval(R[c], v)
        return cls(gain=np.clip(gain, 0.0, 1.0), response=R, mode="lut")


@dataclass
class UniformityResult:
    """What :func:`measure` computes from the captured sweep (arrays in projector pixels):
    ``profile`` = ``s``, ``correction`` = linear-light gain ``g = target / s``, ``lut`` = the
    response tables ``R``. ``metrics_after`` is filled by :func:`verify`. ``gamma`` is a
    power-law slope fitted for display only. ``flatfield()`` gives the :class:`FlatField`."""

    gamma: np.ndarray  # (3,)
    profile: np.ndarray  # (ph, pw, 3) relative intensity at full level (median 1 inside arena)
    correction: np.ndarray  # (ph, pw, 3) multiplicative linear-light gain in [0, 1]
    target: np.ndarray  # (3,)
    mask: np.ndarray  # (ph, pw) bool: projector pixels inside the analysed arena region
    metrics_before: Dict[str, dict] = field(default_factory=dict)
    metrics_after: Dict[str, dict] = field(default_factory=dict)
    levels: Sequence[float] = ()
    response: Dict[str, list] = field(default_factory=dict)  # arena-median light per level (camera units)
    lut: Optional[np.ndarray] = None  # (3, RESPONSE_N) normalised response table

    def flatfield(self, dither: bool = True) -> "FlatField":
        """The correction as the renderer applies it (``correction`` = linear-light gain)."""
        return FlatField(gain=self.correction, response=self.lut, mode="lut", dither=dither)


def arena_mask_projector(p2c: np.ndarray, cam_center, cam_radius, fraction: float = 0.95) -> np.ndarray:
    """Projector-pixel mask (from the ``proj_to_cam`` map ``p2c``) of pixels that map to a
    valid camera pixel within ``fraction`` of the arena circle (camera px centre and radius)."""
    ok = p2c[..., 0] >= 0
    d = np.hypot(p2c[..., 0] - cam_center[0], p2c[..., 1] - cam_center[1])
    return ok & (d < fraction * cam_radius)


def to_projector(cam_img: np.ndarray, p2c: np.ndarray) -> np.ndarray:
    """Resample a camera image into projector pixels through ``p2c`` (projector px -> camera
    px, bilinear; invalid pixels become 0)."""
    return cv2.remap(cam_img.astype(np.float32), p2c[..., 0], p2c[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=0)


def smooth_masked(img: np.ndarray, mask: np.ndarray, sigma_px: float) -> np.ndarray:
    """Gaussian low-pass that ignores pixels outside ``mask`` (normalised convolution)."""
    m = mask.astype(np.float32)
    num = cv2.GaussianBlur(img * m, (0, 0), sigma_px)
    den = cv2.GaussianBlur(m, (0, 0), sigma_px)
    return np.where(den > 1e-3, num / np.maximum(den, 1e-3), 0)


def reject_glare(profile: np.ndarray, mask: np.ndarray, px_per_mm: float, thresh: float = 1.03, broad_mm: float = 12.0, grow_mm: float = 4.0,
                 glare_mask: Optional[np.ndarray] = None):
    """Remove specular glare from a brightness profile (h, w, 3). Apply it to a lightly
    smoothed profile, *before* the final smoothing, or the glare's blurred halo survives as a
    ring.

    Glare is a mirror reflection of the projector lens seen only by the camera: a compact
    spot brighter than the smooth off-axis fall-off. Pixels where any channel exceeds the
    broad (``broad_mm``) trend by more than ``thresh`` are grown by ``grow_mm`` and replaced
    by the trend computed without them, blended in with a soft edge (no seam).
    Returns (profile without glare, glare mask)."""
    big = max(1.0, broad_mm * px_per_mm)
    ratio = np.zeros(mask.shape, np.float32)
    for c in range(profile.shape[-1]):
        trend = smooth_masked(profile[..., c], mask, big)
        ratio = np.maximum(ratio, np.where(mask & (trend > 0), profile[..., c] / np.maximum(trend, 1e-6), 0))
    if glare_mask is not None:  # measured: regions that change with the polariser angle
        glare = glare_mask & mask
    else:
        core = cv2.morphologyEx(((ratio > thresh) & mask).astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
        n, lab, st, _ = cv2.connectedComponentsWithStats(core)
        glare = np.zeros(mask.shape, bool)
        for i in range(1, n):  # compact spots (glare): larger than surface texture / specks (~2 mm),
            area = st[i, cv2.CC_STAT_AREA]  # smaller than broad bright regions (real fall-off)
            if (2.0 * px_per_mm) ** 2 <= area < (15 * px_per_mm) ** 2:
                glare |= lab == i
    if not glare.any():
        return profile.copy(), glare
    k = int(2 * grow_mm * px_per_mm) | 1
    glare = cv2.dilate(glare.astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))).astype(bool) & mask
    w = np.clip(2.0 * cv2.GaussianBlur(glare.astype(np.float32), (0, 0), grow_mm * px_per_mm / 2), 0, 1)[..., None]
    keep = mask & ~glare
    fill = np.dstack([_surface_fill(profile[..., c], keep, mask) for c in range(profile.shape[-1])])
    return (profile * (1 - w) + fill * w).astype(np.float32), glare


def _surface_fill(img: np.ndarray, keep: np.ndarray, mask: np.ndarray, order: int = 4) -> np.ndarray:
    """Smooth 2-D polynomial (degree ``order``) fitted to ``img`` on ``keep`` and evaluated
    everywhere: a fill for holes of any size (local smoothing returns 0 deep inside big holes)."""
    ys, xs = np.nonzero(mask)
    cx, cy, sc = xs.mean(), ys.mean(), max(np.ptp(xs), np.ptp(ys)) / 2 + 1e-6
    ky, kx = np.nonzero(keep)
    step = max(1, len(kx) // 40000)
    kx, ky = kx[::step], ky[::step]
    terms = [(i, j) for i in range(order + 1) for j in range(order + 1 - i)]

    def design(x, y):
        """Polynomial design matrix (terms up to ``order``) at normalised coordinates (x, y)."""
        u, v = (x - cx) / sc, (y - cy) / sc
        return np.stack([u**i * v**j for i, j in terms], 1)

    coef, *_ = np.linalg.lstsq(design(kx, ky), img[ky, kx], rcond=None)
    out = np.zeros_like(img, dtype=np.float32)
    out[ys, xs] = design(xs, ys) @ coef
    return out


def _soft_fill(img: np.ndarray, mask: np.ndarray, glare: np.ndarray, px_per_mm: float, grow_mm: float = 4.0) -> np.ndarray:
    """Replace the (already grown) glare region of a single-channel image by a smooth surface
    fitted to the rest of the arena, with a soft edge."""
    if glare is None or not glare.any():
        return img
    w = np.clip(2.0 * cv2.GaussianBlur(glare.astype(np.float32), (0, 0), grow_mm * px_per_mm / 2), 0, 1)
    return (img * (1 - w) + _surface_fill(img, mask & ~glare, mask) * w).astype(np.float32)


def extend_outside(corr: np.ndarray, mask: np.ndarray, sigma: float) -> np.ndarray:
    """Outside the analysed arena the correction is irrelevant: extend it smoothly (no seams)."""
    corr = np.clip(corr, 0, 1).astype(np.float32)
    for c in range(corr.shape[-1]):
        inside = np.where(mask, corr[..., c], 0).astype(np.float32)
        ext = smooth_masked(inside, mask, sigma * 2)
        corr[..., c] = np.where(mask, corr[..., c], np.where(ext > 0, ext, 1.0))
    return corr


def stats(profile: np.ndarray, mask: np.ndarray) -> dict:
    """Uniformity of ``profile`` inside ``mask``: ``cv`` (std / mean), the 1st and 99th
    percentiles ``p1`` / ``p99`` and their ratio ``min_over_max``."""
    v = profile[mask]
    return {
        "cv": float(np.std(v) / np.mean(v)),
        "min_over_max": float(np.percentile(v, 1) / np.percentile(v, 99)),
        "p1": float(np.percentile(v, 1)),
        "p99": float(np.percentile(v, 99)),
    }


class FieldCapture:
    """Dark-subtracted captures of projected fields, optionally with an exposure sweep.

    Without ``hdr`` every field is taken at the current exposure and dark-subtracted with a
    dark frame at that exposure (legacy behaviour). With ``hdr`` (see
    ``CalibrationEngine._hdr``) each field is first probed at the base exposure, then captured
    at the *longest* whole-projector-frame exposure (1..n_max frames) that keeps the arena's
    p99.9 below ``sat_level``: dim fields (low levels, the weak channel) use the camera's full
    dynamic range instead of a few grey levels, and whole-frame exposures integrate complete
    projector refreshes, so there is no beat flicker and dithered grey levels average out.
    Results are returned in grey levels *per base exposure* (linear in exposure time), so
    fields taken at different exposures are directly comparable.
    """

    def __init__(self, rig, n_frames: int, settle: float, hdr: Optional[dict] = None, camera_flat: Optional[np.ndarray] = None):
        self.rig, self.n, self.settle, self.hdr, self.flat = rig, n_frames, settle, hdr, camera_flat
        self._dark: Dict[float, np.ndarray] = {}
        self.used: Dict[str, float] = {}
        if hdr is not None:
            w, h = rig.camera_size
            yy, xx = np.mgrid[0:h, 0:w]
            c, r = hdr["cam_center"], hdr["cam_radius"]
            self.cam_mask = np.hypot(xx - c[0], yy - c[1]) < 0.95 * r

    def _grab(self, n=None):
        f = self.rig.capture(settle=self.settle, n=n or self.n)
        return f / self.flat if self.flat is not None else f

    def dark(self, exposure_us: float, n: Optional[int] = None) -> np.ndarray:
        """Dark frame at ``exposure_us`` (captured from the rig with a black projector image,
        then the previous image restored), cached per exposure."""
        key = round(float(exposure_us), 1)
        if key not in self._dark:
            w, h = self.rig.projector_size
            current = getattr(self.rig, "current", None)
            self.rig.show(np.zeros((h, w, 3), np.uint8))
            self.rig.set_exposure(exposure_us)
            self._dark[key] = self._grab(n)
            if current is not None:
                self.rig.show(current)
        return self._dark[key]

    def field(self, img: np.ndarray, label: str = "") -> np.ndarray:
        """Show ``img`` and return the dark-subtracted camera image (grey levels @ base exposure)."""
        if self.hdr is None:
            e = float(self.rig.exposure_us)
            d = self.dark(e)
            self.rig.show(img)
            f = self._grab()
            if np.percentile(f, 99.9) >= 250:
                raise RuntimeError(f"camera saturated on {label} (p99.9 >= 250); reduce exposure or fix glare")
            return f - d
        H = self.hdr
        base, fu = H["base_us"], H["frame_us"]
        d0 = self.dark(base)
        self.rig.show(img)
        self.rig.set_exposure(base)
        probe = self._grab(2)
        p0 = float(np.percentile(probe[self.cam_mask], 99.9))
        black = float(np.percentile(d0[self.cam_mask], 50))
        if p0 >= 250:  # saturated at the base exposure: measure the signal at a shorter one first
            for div in (2, 4, 8):
                self.rig.set_exposure(base / div)
                probe = self._grab(2)
                p0 = float(np.percentile(probe[self.cam_mask], 99.9))
                if p0 < 250:
                    break
            else:
                self.rig.set_exposure(base)
                raise RuntimeError(f"camera saturated on {label} even at 1/8 of the base exposure; fix glare / polariser angle")
            signal_per_us = max(p0 - black, 0.5) / (base / div)
        else:
            signal_per_us = max(p0 - black, 0.5) / base
        frames = (H["sat_level"] - black) / signal_per_us / fu  # longest unsaturated exposure, in projector frames
        if frames >= 1:
            n = int(np.clip(np.floor(frames), 1, H["n_max"]))
            # frames averaged: the usual count up to 8-frame exposures, then fewer (same total
            # integration time) so dim levels with long exposures do not take minutes
            n_grab = max(3, int(np.ceil(self.n * min(1.0, 8.0 / n))))
            e = n * fu
        else:
            # brighter than one projector frame can take (e.g. projector filter removed): a
            # fraction of a frame, many more frames averaged (free-running camera: the flicker
            # phase varies frame to frame and averages out)
            div = 2 ** int(np.ceil(np.log2(1.0 / max(frames, 1e-3))))
            e = fu / div
            n_grab = 4 * self.n
            if H.get("log") and not getattr(self, "_subframe_noted", False):
                H["log"](f"uniformity: {label} needs a sub-frame exposure ({e:.0f} us); averaging {n_grab} frames against flicker")
                self._subframe_noted = True
        d = self.dark(e, n_grab)
        self.rig.show(img)
        self.rig.set_exposure(e)
        f = self._grab(n_grab)
        if np.percentile(f[self.cam_mask], 99.9) >= 250:  # non-linear surprise: one step shorter
            e = e - fu if e > fu else e / 2
            d = self.dark(e, n_grab)
            self.rig.show(img)
            self.rig.set_exposure(e)
            f = self._grab(n_grab)
        self.used[label] = e
        self.rig.set_exposure(base)
        return (f - d) * (base / e)


def field_image(size, channel: int, level, flat: Optional[FlatField] = None) -> np.ndarray:
    """Projector image of one channel at drive ``level`` (a number, or an (h, w) drive map),
    flat-field corrected exactly as the renderer does when ``flat`` is given."""
    w, h = size
    img = np.zeros((h, w, 3), np.float64)
    img[..., channel] = level
    if flat is not None:
        return flat.image(img)
    return np.clip(np.round(img * 255), 0, 255).astype(np.uint8)


def arena_mm_of_projector(p2c: np.ndarray, cam_center, mm_per_cam_px: float) -> np.ndarray:
    """(h, w, 2) arena mm (x right, y down, origin at ``cam_center``) of every projector pixel."""
    return (p2c - np.asarray(cam_center, np.float32)[None, None, :]) * float(mm_per_cam_px)


def gradient_drive(p2c: np.ndarray, cam_center, mm_per_cam_px: float, radius_mm: float, axis: int, lo: float = 0.1, hi: float = 1.0) -> np.ndarray:
    """(h, w) drive map: linear from ``lo`` to ``hi`` across the arena along ``axis`` (0 = x, 1 = y)."""
    u = arena_mm_of_projector(p2c, cam_center, mm_per_cam_px)[..., axis]
    return np.clip(lo + (hi - lo) * (u + radius_mm) / (2 * radius_mm), lo, hi)


def _px_per_mm(mask: np.ndarray, cam_radius: float, mm_per_cam_px: float) -> float:
    """Projector px per mm (approx.) from the analysed arena region (0.95 x ``cam_radius``)."""
    return float(np.sqrt(mask.sum() / np.pi) / (0.95 * cam_radius * mm_per_cam_px))


def _down(img: np.ndarray, f: int = 4) -> np.ndarray:
    h, w = img.shape[:2]
    return cv2.resize(img, (w // f, h // f), interpolation=cv2.INTER_AREA)


def measure(
    rig,
    p2c: np.ndarray,
    cam_center,
    cam_radius: float,
    mm_per_cam_px: float,
    levels: Sequence[float] = SWEEP_LEVELS,
    n_frames: int = 20,
    settle: float = 0.4,
    smooth_mm: float = 3.0,
    target_percentile: float = 2.0,
    camera_flat: Optional[np.ndarray] = None,
    progress: Optional[Callable[[str, float], None]] = None,
    hdr: Optional[dict] = None,
    glare_mask: Optional[np.ndarray] = None,
    min_signal: float = 3.0,
) -> UniformityResult:
    """Dense drive sweep per channel -> response table, spatial pattern, gain (module doc).
    A level counts for the response only if its arena-median signal, accumulated over the
    exposure actually used, is >= ``min_signal`` grey levels."""
    w, h = rig.projector_size
    levels = sorted(set(float(x) for x in levels) | {1.0})
    mask = arena_mask_projector(p2c, cam_center, cam_radius)
    pxmm = _px_per_mm(mask, cam_radius, mm_per_cam_px)
    sigma = max(1.0, smooth_mm * pxmm)
    cap = FieldCapture(rig, n_frames, settle, hdr, camera_flat)
    base_us = hdr["base_us"] if hdr else float(rig.exposure_us)

    steps = 3 * len(levels)
    k = 0
    profile = np.zeros((h, w, 3), np.float32)
    small = {c: {} for c in range(3)}  # level -> 4x-downsampled smoothed field (separability)
    for c in range(3):
        for lv in levels:
            label = f"{CHANNELS[c]} {lv * 100:g}%"
            if progress:
                progress(label, k / steps)
            k += 1
            f = cap.field(field_image((w, h), c, lv), label)
            raw = to_projector(f, p2c)
            small[c][lv] = _down(smooth_masked(raw, mask, sigma)).astype(np.float32)
            if lv == 1.0:
                full = smooth_masked(raw, mask, max(1.0, 0.5 * pxmm))  # light; final smoothing after glare rejection
                profile[..., c] = full / np.median(full[mask])
    profile_clean, glare = reject_glare(profile, mask, pxmm, glare_mask=glare_mask)
    profile_clean = np.dstack([smooth_masked(profile_clean[..., c], mask, sigma) for c in range(3)])
    profile_clean /= np.median(profile_clean[mask], axis=0)
    profile = np.dstack([smooth_masked(profile[..., c], mask, sigma) for c in range(3)])  # displayed / stats: as measured
    profile /= np.median(profile[mask], axis=0)
    m_ok = mask & ~glare
    ok_small = _down(m_ok.astype(np.float32)) > 0.999

    # response: arena median per level; reliable levels only
    response, lut, gamma, levels_ok, sep = {}, np.zeros((3, RESPONSE_N), np.float32), np.zeros(3), {}, {}
    for c in range(3):
        med = np.array([float(np.median(small[c][lv][ok_small])) for lv in levels])
        acc = np.array([med[i] * cap.used.get(f"{CHANNELS[c]} {lv * 100:g}%", base_us) / base_us for i, lv in enumerate(levels)])
        good = (acc >= min_signal) & (med > 0)
        good &= np.r_[True, np.diff(med) > 0] | (np.arange(len(levels)) == len(levels) - 1)  # light must rise with drive
        response[CHANNELS[c]] = [float(x) for x in med]
        lv_ok = [lv for lv, g in zip(levels, good) if g]
        levels_ok[CHANNELS[c]] = lv_ok
        lut[c] = response_table(lv_ok, med[good])
        top = np.array([lv for lv in lv_ok if lv >= 0.25])
        topm = np.array([med[levels.index(lv)] for lv in top])
        gamma[c] = float(np.polyfit(np.log(top), np.log(topm), 1)[0]) if len(top) >= 2 else 2.2  # display only
        # separability: the spatial pattern at each reliable level >= 10 % vs at full drive
        ref = small[c][1.0] / np.median(small[c][1.0][ok_small])
        worst = (0.0, 1.0)
        for lv in lv_ok:
            if lv < 0.1 or lv == 1.0:
                continue
            r = (small[c][lv] / np.median(small[c][lv][ok_small])) / np.maximum(ref, 1e-6)
            dev = float(np.std(r[ok_small]))
            if dev > worst[0]:
                worst = (dev, lv)
        sep[CHANNELS[c]] = {"std": worst[0], "worst_level": worst[1], "pass": worst[0] <= TOL_SEPARABLE}

    target = np.array([np.percentile(profile_clean[..., c][m_ok], target_percentile) for c in range(3)])
    gain = np.where(mask[..., None], np.clip(target / np.maximum(profile_clean, 1e-3), 0, 1), 1.0)
    gain = extend_outside(gain, mask, sigma)

    res = UniformityResult(gamma=gamma, profile=profile, correction=gain, target=target, mask=mask, levels=list(levels), response=response)
    res.lut, res.levels_ok, res.separability, res.method = lut, levels_ok, sep, "response table (all drive levels)"
    res.glare = glare
    res.profile_clean = profile_clean  # what the correction is computed from (glare filled in)
    res.px_per_mm = pxmm
    log = hdr.get("log") if hdr is not None else None
    if log and glare.any():
        log(f"uniformity: specular glare excluded from the correction ({100 * glare.sum() / mask.sum():.1f}% of the arena)")
    res.exposures = dict(cap.used)
    if log and cap.used:
        log("uniformity exposures (projector frames): " + ", ".join(f"{k} {v / hdr['frame_us']:.0f}" for k, v in cap.used.items()))
    for c in range(3):
        res.metrics_before[CHANNELS[c]] = stats(profile[..., c] / np.median(profile[..., c][m_ok]), m_ok)
    return res


def verify(rig, res: UniformityResult, p2c, cam_center, cam_radius, mm_per_cam_px, n_frames=20, settle=0.4, smooth_mm=3.0, progress=None, hdr=None,
           flat: Optional[FlatField] = None, levels: Sequence[float] = VERIFY_LEVELS, gradients: bool = True) -> UniformityResult:
    """Project flat-field-corrected fields exactly as the renderer would show them (``flat``,
    default: the result's own table model) and measure what is left, at every level of
    ``levels`` and along linear gradients (x and y, 10-100 %) across the arena.

    Fills ``metrics_levels[channel][level]`` (CV, min/max, ``rel`` = median light relative to
    full drive and ``rel_expected`` from the table), ``metrics_gradient[channel]`` (CV of
    measured / intended light within bands of equal drive; ``stray`` = additive stray light
    as a fraction of full-drive light, reported, not corrected), ``metrics_after`` (= full drive, for compatibility) and the
    per-level absolute fields for :func:`refine_gain`; ``res.verdict`` from :func:`assess`."""
    w, h = rig.projector_size
    mask = res.mask
    pxmm = _px_per_mm(mask, cam_radius, mm_per_cam_px)
    sigma = max(1.0, smooth_mm * pxmm)
    flat = flat or res.flatfield()
    glare = getattr(res, "glare", None)
    m_ok = mask & ~(glare if glare is not None else np.zeros_like(mask))  # glare is still seen by the camera
    cap = FieldCapture(rig, n_frames, settle, hdr)
    levels = sorted(set(float(x) for x in levels), reverse=True)
    res.metrics_levels = {c: {} for c in CHANNELS}
    res.metrics_gradient = {}
    res.after_levels = {c: {} for c in CHANNELS}
    res.profile_after = np.zeros(mask.shape + (3,), np.float32)
    res.after_abs = np.zeros(mask.shape + (3,), np.float32)
    lut = flat.response if flat.mode == "lut" else None
    n_steps = 3 * (len(levels) + (2 if gradients else 0))
    k = 0
    radius_mm = 0.95 * cam_radius * mm_per_cam_px
    for c in range(3):
        name = CHANNELS[c]
        full = None
        for lv in levels:
            if progress:
                progress(f"verify {name} {lv * 100:g}%", k / n_steps)
            k += 1
            f = cap.field(field_image((w, h), c, lv, flat), f"verify {name} {lv * 100:g}%")
            p = smooth_masked(to_projector(f, p2c), mask, sigma)
            med = float(np.median(p[m_ok]))
            full = med if lv == 1.0 else full
            st = stats(p / max(med, 1e-9), m_ok)
            st["rel"] = med / full if full else None
            st["rel_expected"] = float(lut_eval(lut[c], lv)) if lut is not None else None
            res.metrics_levels[name][lv] = st
            res.after_levels[name][lv] = p.astype(np.float32)
            if lv == 1.0:
                res.after_abs[..., c] = p
                res.profile_after[..., c] = p / med
                res.metrics_after[name] = {k2: v for k2, v in st.items() if k2 in ("cv", "min_over_max", "p1", "p99")}
        if gradients:
            cvs, bins, strays = [], {}, []
            for axis in (0, 1):
                if progress:
                    progress(f"verify {name} gradient {'xy'[axis]}", k / n_steps)
                k += 1
                drv = gradient_drive(p2c, cam_center, mm_per_cam_px, radius_mm, axis)
                f = cap.field(field_image((w, h), c, drv, flat), f"verify {name} gradient {'xy'[axis]}")
                p = smooth_masked(to_projector(f, p2c), mask, sigma)
                intended = lut_eval(lut[c], drv) if lut is not None else drv ** float(flat.gamma[c])
                e = smooth_masked(intended.astype(np.float32), mask, sigma)  # the same low-pass as the measurement
                # Stray light (projector flare, scatter in the arena, camera flare) adds roughly a
                # constant to a pattern: the dim end of a gradient gets light from the bright end.
                # A flat-field cannot remove it and a uniform field hides it, so it is reported
                # separately: least-squares measured = a * intended + b -> stray = b / a (fraction
                # of full-drive light).
                A = np.c_[e[m_ok], np.ones(int(m_ok.sum()))]
                (a_, b_), *_ = np.linalg.lstsq(A, p[m_ok], rcond=None)
                strays.append(float(b_ / a_) if a_ > 0 else float("nan"))
                # Uniformity along the gradient: pixels at the SAME drive (a band across the
                # gradient) must get the same light, wherever they are. Per band of drive, CV of
                # measured / intended (each band normalised by its own median, so the stray offset
                # cancels); pooled over the bands from GRADIENT_MIN_DRIVE (dimmer: reported).
                r = p / np.maximum(e, 1e-6)
                edges = np.linspace(0.1, 1.0, 19)
                pooled, n_pooled = 0.0, 0
                for lo_, hi_ in zip(edges[:-1], edges[1:]):
                    sel = m_ok & (drv >= lo_) & (drv < hi_ + (1e-9 if hi_ == 1.0 else 0))
                    if sel.sum() < 200:
                        continue
                    v = r[sel] / np.median(r[sel])
                    cv_b = float(np.std(v))
                    key = "0.1-0.25" if hi_ <= 0.25 + 1e-9 else "0.25-0.5" if hi_ <= 0.5 + 1e-9 else "0.5-0.75" if hi_ <= 0.75 + 1e-9 else "0.75-1"
                    bins.setdefault(key, []).append(cv_b)
                    if lo_ >= GRADIENT_MIN_DRIVE - 1e-9:
                        pooled += cv_b**2 * sel.sum()
                        n_pooled += int(sel.sum())
                cvs.append(float(np.sqrt(pooled / max(n_pooled, 1))))
            res.metrics_gradient[name] = {"cv": max(cvs), "cv_x": cvs[0], "cv_y": cvs[1],
                                          "cv_by_drive": {k2: round(float(np.sqrt(np.mean(np.square(v)))), 5) for k2, v in bins.items()},
                                          "stray": float(np.nanmean(strays))}
    res.verdict = assess(res)
    return res


def assess(res: UniformityResult) -> dict:
    """Pass/fail of a verified correction: CV at every level (<= ``TOL_CV`` from 25 %,
    ``TOL_CV_DIM`` below), gradients (``tol_gradient(channel)``: ``TOL_GRADIENT_CV``, blue relaxed)."""
    fails, rows = [], []
    for name, per in (getattr(res, "metrics_levels", None) or {}).items():
        for lv, st in per.items():
            tol = TOL_CV if lv >= 0.25 else TOL_CV_DIM
            if st["cv"] > tol:
                fails.append(f"{name} {lv * 100:g}% CV {100 * st['cv']:.2f}% > {100 * tol:g}%")
        g = (getattr(res, "metrics_gradient", None) or {}).get(name)
        if g and g["cv"] > tol_gradient(name):
            fails.append(f"{name} gradient CV {100 * g['cv']:.2f}% > {100 * tol_gradient(name):g}%")
        rows.append(f"{name}: " + ", ".join(f"{lv * 100:g}% {100 * st['cv']:.2f}%" for lv, st in sorted(per.items(), reverse=True))
                    + (f", gradient {100 * g['cv']:.2f}%" if g else ""))
    if not rows:
        return {"pass": None, "message": "not verified"}
    return {"pass": not fails, "fails": fails, "message": ("PASS" if not fails else "FAIL: " + "; ".join(fails)) + " | corrected CV " + " | ".join(rows)}


def refine_gain(res: UniformityResult, min_level: float = 0.25, step: float = 0.8) -> np.ndarray:
    """One closed-loop step in light (the gain is linear light, so no response slope is
    needed): divide the gain by what is left of the non-uniformity, pooled over the verified
    levels >= ``min_level`` (damped by ``step``), attenuation only. Returns the new gain."""
    mask = res.mask
    glare = getattr(res, "glare", None)
    m_ok = mask & ~(glare if glare is not None else np.zeros_like(mask))
    pxmm = getattr(res, "px_per_mm", 5.0)
    gain = res.correction.copy()
    for c, name in enumerate(CHANNELS):
        rs = []
        for lv, p in res.after_levels[name].items():
            if lv < min_level:
                continue
            p = _soft_fill(p, mask, glare, pxmm)
            rs.append(p / np.median(p[m_ok]))
        r = np.exp(np.mean(np.log(np.maximum(np.stack(rs), 1e-3)), axis=0))
        g = np.where(mask, gain[..., c] / r**step, gain[..., c])
        gain[..., c] = g / max(1.0, float(np.max(g[mask])))
    return extend_outside(gain, mask, max(1.0, 3.0 * pxmm))


def glare_from_polariser_pair(a: np.ndarray, b: np.ndarray, mask: np.ndarray, px_per_mm: float, change: float = 0.03) -> np.ndarray:
    """Glare map from two projector-space white-field profiles taken at different camera
    polariser angles: diffuse light scales uniformly with the angle, specular glare does not.
    Pixels whose A/B ratio departs from its arena median by more than ``change`` are glare."""
    sm = max(1.0, 1.0 * px_per_mm)
    ra = smooth_masked(a, mask, sm) / np.maximum(smooth_masked(b, mask, sm), 1e-6)
    ra = ra / np.median(ra[mask])
    g = (np.abs(ra - 1) > change) & mask
    return cv2.morphologyEx(g.astype(np.uint8), cv2.MORPH_OPEN, np.ones((3, 3), np.uint8)).astype(bool)


def _diverging_lut() -> np.ndarray:
    """256 x 3 uint8 RGB: blue (darker than median) -> white (median) -> red (brighter)."""
    t = np.linspace(-1, 1, 256)[:, None]
    blue, white, red = np.array([40, 90, 200.0]), np.array([255, 255, 255.0]), np.array([200, 40, 40.0])
    return np.where(t < 0, white + (blue - white) * (-t), white + (red - white) * t).clip(0, 255).astype(np.uint8)


def comparison_figure(before: np.ndarray, after: Optional[np.ndarray], mask: np.ndarray, glare: Optional[np.ndarray] = None,
                      cv_before=None, cv_after=None) -> np.ndarray:
    """Before/after relative-brightness maps (rows) per channel (columns) on ONE diverging
    scale fitted to the data (+-p99.5 deviation of the uncorrected maps, at least +-2 %),
    so the improvement is visible; glare region outlined (excluded from the correction)."""
    lut = _diverging_lut()
    ok = mask & (~glare if glare is not None else True)
    half = max(0.02, float(np.percentile(np.abs(before[ok] - 1.0), 99.5)))
    ys, xs = np.nonzero(mask)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    rows = [("before", before, cv_before)] + ([("after", after, cv_after)] if after is not None else [])
    out_rows = []
    for name, prof, cvs in rows:
        tiles = []
        for c in range(3):
            v = np.clip((prof[..., c] - 1.0) / half, -1, 1)
            img = lut[((v + 1) * 127.5).astype(np.int32).clip(0, 255)]
            img[~mask] = (25, 25, 25)
            if glare is not None and glare.any():
                cnt, _ = cv2.findContours(glare.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                cv2.drawContours(img, cnt, -1, (0, 0, 0), 2)
            t = np.ascontiguousarray(img[y0:y1, x0:x1])
            label = f"{CHANNELS[c]} {name}" + (f"  CV {100 * cvs[c]:.1f}%" if cvs is not None else "")
            cv2.putText(t, label, (10, 36), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 0), 2)
            tiles.append(np.pad(t, ((0, 10), (0, 10), (0, 0)), constant_values=25))
        out_rows.append(np.hstack(tiles))
    fig = np.vstack(out_rows)
    bar = lut[np.linspace(0, 255, fig.shape[1]).astype(np.int32)][None].repeat(34, 0).copy()
    for frac, txt in ((0.0, f"-{100 * half:.1f}%"), (0.5, "median"), (1.0, f"+{100 * half:.1f}%")):
        x = int(frac * (fig.shape[1] - 1))
        cv2.putText(bar, txt, (min(max(x - 40, 4), fig.shape[1] - 110), 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
    return np.ascontiguousarray(np.vstack([fig, bar]))


def heatmap(profile: np.ndarray, mask: np.ndarray, lo: float = 0.6, hi: float = 1.4) -> np.ndarray:
    """RGB visualisation of a relative-intensity map (for the GUI)."""
    v = np.clip((profile - lo) / (hi - lo), 0, 1)
    img = np.ascontiguousarray(cv2.applyColorMap((v * 255).astype(np.uint8), cv2.COLORMAP_TURBO)[..., ::-1])
    img[~mask] = 0
    return img
