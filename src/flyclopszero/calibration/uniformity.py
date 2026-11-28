"""Projector illumination uniformity: measurement and flat-field correction.

The projector is off-axis, so a "100 %" field is brighter on one side of the arena.
Using the calibrated camera (polariser filters on both camera and projector, IR
backlight off) we:

1. Measure a dark frame and full-field images per channel (R, G, B) at several levels,
   averaging many frames.
2. Resample each dark-subtracted image into *projector* pixels through ``proj_to_cam``
   and low-pass it (``smooth_mm``) so the arena surface texture is not "corrected".
3. Per channel, fit the projector response ``I(level) = a * level ** gamma`` (spatial
   mean) -> ``gamma``; spatial profile ``P(q) = I_full(q) / median`` -> non-uniformity.
4. Correction (linear light): ``corr(q) = clip(target / P(q), 0, 1)`` with ``target`` a
   low percentile of P inside the arena (we can only attenuate). The renderer applies
   ``out = (in ** gamma * corr) ** (1 / gamma)`` per channel.
5. Re-measure with the correction applied and report coefficient of variation (CV) and
   min/max ratio before and after.

Caveat: the camera measures light scattered toward it, which includes the camera lens
vignetting. With the camera centred above the arena this is radially symmetric and small
for this lens; pass ``camera_flat`` (a normalised image of a uniformly lit target) to
remove it if needed. A photometer spot-check is the ground truth.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, Optional, Sequence

import cv2
import numpy as np

CHANNELS = ("red", "green", "blue")


@dataclass
class UniformityResult:
    gamma: np.ndarray  # (3,)
    profile: np.ndarray  # (ph, pw, 3) relative intensity at full level (median 1 inside arena)
    correction: np.ndarray  # (ph, pw, 3) multiplicative linear-light gain in [0, 1]
    target: np.ndarray  # (3,)
    mask: np.ndarray  # (ph, pw) bool: projector pixels inside the analysed arena region
    metrics_before: Dict[str, dict] = field(default_factory=dict)
    metrics_after: Dict[str, dict] = field(default_factory=dict)
    levels: Sequence[float] = ()
    response: Dict[str, list] = field(default_factory=dict)


def arena_mask_projector(p2c: np.ndarray, cam_center, cam_radius, fraction: float = 0.95) -> np.ndarray:
    ok = p2c[..., 0] >= 0
    d = np.hypot(p2c[..., 0] - cam_center[0], p2c[..., 1] - cam_center[1])
    return ok & (d < fraction * cam_radius)


def to_projector(cam_img: np.ndarray, p2c: np.ndarray) -> np.ndarray:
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


def invert_response(levels: np.ndarray, stack: np.ndarray, target: float, gamma: float) -> np.ndarray:
    """Per pixel: drive level v at which the measured response I(v) (``stack`` = I at ``levels``,
    ascending) equals ``target``; piecewise linear between measured levels, power law below the
    lowest, 1.0 where even full drive is dimmer than the target."""
    K = len(levels)
    v = np.ones(stack.shape[1:], np.float32)
    lo = stack[0]
    below = target < lo
    v = np.where(below, levels[0] * (target / np.maximum(lo, 1e-6)) ** (1.0 / gamma), v)
    for k in range(1, K):
        a, b = stack[k - 1], stack[k]
        seg = (target >= a) & (target < b) & (b > a)
        frac = (target - a) / np.where(b > a, b - a, 1.0)
        v = np.where(seg, levels[k - 1] + frac * (levels[k] - levels[k - 1]), v)
    return np.clip(v, 0.0, 1.0).astype(np.float32)


def response_slope(levels: np.ndarray, stack: np.ndarray, v: np.ndarray, gamma: float) -> np.ndarray:
    """dI/dv of the measured per-pixel response at drive level ``v``."""
    s = gamma * stack[0] / levels[0] * (np.maximum(v, 1e-3) / levels[0]) ** (gamma - 1)  # below the lowest level
    for k in range(1, len(levels)):
        seg = (v >= levels[k - 1]) & (v <= levels[k])
        s = np.where(seg, (stack[k] - stack[k - 1]) / (levels[k] - levels[k - 1]), s)
    return np.maximum(s, 1e-6)


def extend_outside(corr: np.ndarray, mask: np.ndarray, sigma: float) -> np.ndarray:
    """Outside the analysed arena the correction is irrelevant: extend it smoothly (no seams)."""
    corr = np.clip(corr, 0, 1).astype(np.float32)
    for c in range(corr.shape[-1]):
        inside = np.where(mask, corr[..., c], 0).astype(np.float32)
        ext = smooth_masked(inside, mask, sigma * 2)
        corr[..., c] = np.where(mask, corr[..., c], np.where(ext > 0, ext, 1.0))
    return corr


def correction_from_profile(profile: np.ndarray, mask: np.ndarray, sigma: float, target_percentile: float = 2.0):
    """Flat-field gain (linear light, attenuation only) from a relative-brightness profile."""
    target = np.array([np.percentile(profile[..., c][mask], target_percentile) for c in range(profile.shape[-1])])
    corr = np.where(mask[..., None], np.clip(target / np.maximum(profile, 1e-3), 0, 1), 1.0).astype(np.float32)
    for c in range(profile.shape[-1]):  # outside the arena: extend smoothly (no seams)
        inside = corr[..., c].copy()
        inside[~mask] = 0
        ext = smooth_masked(inside, mask, sigma * 2)
        corr[..., c] = np.where(mask, corr[..., c], np.where(ext > 0, ext, 1.0))
    return corr, target


def stats(profile: np.ndarray, mask: np.ndarray) -> dict:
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

    def dark(self, exposure_us: float) -> np.ndarray:
        key = round(float(exposure_us), 1)
        if key not in self._dark:
            w, h = self.rig.projector_size
            current = getattr(self.rig, "current", None)
            self.rig.show(np.zeros((h, w, 3), np.uint8))
            self.rig.set_exposure(exposure_us)
            self._dark[key] = self._grab()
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
        if p0 >= 250:
            raise RuntimeError(f"camera saturated on {label} even at the base exposure {base:.0f} us; fix glare / polariser angle")
        signal_per_us = max(p0 - black, 0.5) / base
        n = int(np.clip(np.floor((H["sat_level"] - black) / signal_per_us / fu), 1, H["n_max"]))
        e = n * fu
        d = self.dark(e)
        self.rig.show(img)
        self.rig.set_exposure(e)
        f = self._grab()
        if np.percentile(f[self.cam_mask], 99.9) >= 250:  # non-linear surprise: fall back one frame
            e = max(1, n - 1) * fu
            d = self.dark(e)
            self.rig.show(img)
            self.rig.set_exposure(e)
            f = self._grab()
        self.used[label] = e
        self.rig.set_exposure(base)
        return (f - d) * (base / e)


def field_image(size, channel: int, level: float, correction: Optional[np.ndarray] = None, gamma: Optional[np.ndarray] = None) -> np.ndarray:
    """Full-field projector image for one channel; optionally flat-field corrected (as the renderer does)."""
    w, h = size
    img = np.zeros((h, w, 3), np.float32)
    img[..., channel] = level
    if correction is not None:
        g = gamma[channel]
        img[..., channel] = ((level**g) * correction[..., channel]) ** (1.0 / g)
    return np.clip(np.round(img * 255), 0, 255).astype(np.uint8)


def measure(
    rig,
    p2c: np.ndarray,
    cam_center,
    cam_radius: float,
    mm_per_cam_px: float,
    levels: Sequence[float] = (0.25, 0.5, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0),
    n_frames: int = 20,
    settle: float = 0.4,
    smooth_mm: float = 3.0,
    target_percentile: float = 2.0,
    camera_flat: Optional[np.ndarray] = None,
    progress: Optional[Callable[[str, float], None]] = None,
    hdr: Optional[dict] = None,
    glare_mask: Optional[np.ndarray] = None,
) -> UniformityResult:
    w, h = rig.projector_size
    mask = arena_mask_projector(p2c, cam_center, cam_radius)
    # projector px per mm (approx.) for the smoothing kernel
    proj_px_per_mm = np.sqrt(mask.sum() / np.pi) / (0.95 * cam_radius * mm_per_cam_px)
    sigma = max(1.0, smooth_mm * proj_px_per_mm)

    cap = FieldCapture(rig, n_frames, settle, hdr, camera_flat)

    def grab(img, label, frac):
        if progress:
            progress(label, frac)
        return cap.field(img, label)

    steps = 3 * len(levels)
    k = 0
    gamma = np.zeros(3)
    profile = np.zeros((h, w, 3), np.float32)
    response = {}
    top = [lv for lv in levels if lv >= 0.7 - 1e-9]  # the response near full brightness, measured per pixel
    stacks = {c: [] for c in range(3)}
    for c in range(3):
        means = []
        full = None
        for lv in levels:
            f = grab(field_image((w, h), c, lv), f"{CHANNELS[c]} {int(lv * 100)}%", k / steps)
            k += 1
            raw = to_projector(f, p2c)
            pimg = smooth_masked(raw, mask, sigma)
            means.append(float(np.median(pimg[mask])))
            if lv in top:
                stacks[c].append(pimg.astype(np.float32))  # absolute (grey levels @ base exposure), 3 mm smoothed
            if lv == max(levels):
                full = smooth_masked(raw, mask, max(1.0, 0.5 * proj_px_per_mm))  # light; final smoothing after glare rejection
        lv = np.asarray(levels, float)
        m = np.asarray(means, float)
        good = m > 0
        gamma[c] = float(np.polyfit(np.log(lv[good]), np.log(m[good]), 1)[0]) if good.sum() >= 2 else 2.2
        response[CHANNELS[c]] = means
        profile[..., c] = full / np.median(full[mask])
    profile_clean, glare = reject_glare(profile, mask, proj_px_per_mm, glare_mask=glare_mask)
    profile_clean = np.dstack([smooth_masked(profile_clean[..., c], mask, sigma) for c in range(3)])
    profile_clean /= np.median(profile_clean[mask], axis=0)
    profile = np.dstack([smooth_masked(profile[..., c], mask, sigma) for c in range(3)])  # displayed / stats: as measured
    profile /= np.median(profile[mask], axis=0)
    m_ok = mask & ~glare
    if len(top) >= 3:
        # Model-free one-shot correction: per pixel, find the drive level at which its OWN measured
        # response reaches the target (the dimmest ~2 % of the arena at full brightness). A power
        # law fitted to medians under-acts on projectors whose response flattens near full white.
        tl = np.asarray(top, float)
        st = np.stack([np.stack([_soft_fill(stacks[c][k], mask, glare, proj_px_per_mm) for k in range(len(top))]) for c in range(3)])
        target = np.array([np.percentile(st[c, -1][m_ok], target_percentile) for c in range(3)])
        v = np.stack([invert_response(tl, st[c], target[c], gamma[c]) for c in range(3)], -1)
        corr = extend_outside(np.where(mask[..., None], v, 1.0) ** gamma[None, None, :], mask, sigma)
        method = "per-pixel response inversion"
    else:
        corr, target = correction_from_profile(profile_clean, mask, sigma, target_percentile)
        tl, st, method = None, None, "power-law model"
    res = UniformityResult(gamma=gamma, profile=profile, correction=corr, target=target, mask=mask, levels=list(levels), response=response)
    res.top_levels, res.top_stack, res.method = tl, st, method
    res.glare = glare
    res.profile_clean = profile_clean  # what the correction is computed from (glare filled in)
    if hdr is not None and hdr.get("log") and glare.any():
        hdr["log"](f"uniformity: specular glare excluded from the correction ({100 * glare.sum() / mask.sum():.1f}% of the arena)")
    res.exposures = dict(cap.used)
    if hdr is not None and cap.used and hdr.get("log"):
        hdr["log"]("uniformity exposures (projector frames): " + ", ".join(f"{k} {v / hdr['frame_us']:.0f}" for k, v in cap.used.items()))
    m_ok = mask & ~glare  # before/after on the same pixels (glare is not light the fly receives)
    for c in range(3):
        res.metrics_before[CHANNELS[c]] = stats(profile[..., c] / np.median(profile[..., c][m_ok]), m_ok)
    return res


def verify(rig, res: UniformityResult, p2c, cam_center, cam_radius, mm_per_cam_px, n_frames=20, settle=0.4, smooth_mm=3.0, progress=None, hdr=None) -> UniformityResult:
    """Project corrected full fields and measure the achieved uniformity."""
    w, h = rig.projector_size
    mask = res.mask
    proj_px_per_mm = np.sqrt(mask.sum() / np.pi) / (0.95 * cam_radius * mm_per_cam_px)
    sigma = max(1.0, smooth_mm * proj_px_per_mm)
    cap = FieldCapture(rig, n_frames, settle, hdr)
    for c in range(3):
        if progress:
            progress(f"verify {CHANNELS[c]}", c / 3)
        f = cap.field(field_image((w, h), c, 1.0, res.correction, res.gamma), f"verify {CHANNELS[c]}")
        p = smooth_masked(to_projector(f, p2c), mask, sigma)
        m_ok = mask & ~getattr(res, "glare", np.zeros_like(mask))  # glare is still seen by the camera
        if getattr(res, "profile_after", None) is None:
            res.profile_after = np.zeros(mask.shape + (3,), np.float32)
            res.after_abs = np.zeros(mask.shape + (3,), np.float32)
        res.after_abs[..., c] = p
        res.profile_after[..., c] = p / np.median(p[m_ok])
        res.metrics_after[CHANNELS[c]] = stats(res.profile_after[..., c], m_ok)
    return res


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
