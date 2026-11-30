"""Hardware abstraction for calibration: a projector you can show images on and a camera
that streams continuously (for live preview) and can return *fresh*, averaged frames.

``RealRig``      Basler camera (background grab thread) + an injected projector display.
``SimulatedRig`` software rig with known geometry, lens-free radial projection distortion,
                 off-axis illumination fall-off, projector gamma, per-channel camera
                 sensitivity and polarisation-dependent glare. Used for tests and for
                 rehearsing the GUI without hardware.
"""

from __future__ import annotations

import hashlib
import threading
import time
from typing import Callable, Optional, Tuple

import cv2
import numpy as np


class BaseRig:
    """Interface the calibration engine drives: a projector plus a free-running camera.

    Camera images are in camera px of the current sensor ROI (``camera_size``), projector
    images in projector px (``projector_size``). Implemented by :class:`RealRig` and
    :class:`SimulatedRig`.
    """

    projector_size: Tuple[int, int]  # (w, h)
    camera_size: Tuple[int, int]  # (w, h)
    exposure_us: float

    def show(self, img: np.ndarray) -> None:  # (h, w, 3) uint8 RGB in projector pixels
        """Put ``img`` (projector px, uint8 RGB) on the projector."""
        raise NotImplementedError

    def latest(self) -> Optional[np.ndarray]:
        """Newest camera frame for live preview (no freshness guarantee; None before the first)."""
        raise NotImplementedError

    def capture(self, settle: float = 0.3, n: int = 1) -> np.ndarray:
        """Mean of ``n`` frames exposed after now + ``settle`` (float32)."""
        raise NotImplementedError

    def set_exposure(self, us: float) -> None:
        """Set the camera exposure time in µs."""
        raise NotImplementedError

    def set_backlight(self, on: bool) -> bool:
        """Switch the IR backlight; returns True if the state was set (False: no backlight)."""
        return False

    def close(self) -> None:
        """Release the hardware (no-op by default)."""
        pass


class RealRig(BaseRig):
    """The physical rig: a Basler camera grabbed continuously in a background thread.

    The camera is opened from ``cam_cfg`` (its ROI) at ``exposure_us`` with ``fps`` 0; the
    last 64 frames are kept with their host arrival time so :meth:`capture` can pick frames
    exposed after the last projector-image or exposure change. ``display`` is called with
    each projector image; ``backlight`` is an optional switch with ``set(on) -> bool`` (the
    IR backlight Kasa plug in ``scripts/calibrate.py``).
    """

    def __init__(self, cam_cfg: dict, projector_size, display: Callable[[np.ndarray], None], backlight=None, exposure_us: float = 40000):
        from ..camera.basler import BaslerCamera

        c = dict(cam_cfg)
        c["exposure_us"] = exposure_us
        c["fps"] = 0
        self.cam = BaslerCamera(c)
        self.cam.open()
        self.camera_size = (self.cam.shape[1], self.cam.shape[0])
        self.projector_size = tuple(projector_size)
        self._display = display
        self.backlight = backlight
        self.exposure_us = exposure_us
        self._cv = threading.Condition()
        self._t_change = 0.0  # last projector image / exposure change (monotonic s)
        self._hold_us = 0.0  # longest exposure that may still be in flight since that change
        self._frames = []  # (t_host, frame)
        self._latest = None
        self._stop = False
        self._pause = threading.Event()
        self._paused = threading.Event()
        self._t = threading.Thread(target=self._loop, daemon=True)
        self._t.start()

    # ------------------------------------------------------------ ROI
    def sensor_size(self):
        """Full sensor ``(width, height)`` in sensor px."""
        return self.cam.sensor_size()

    def roi(self):
        """Current ROI ``(width, height, offset_x, offset_y)`` in sensor px."""
        return self.cam.roi()

    def roi_increments(self):
        """Allowed ROI steps ``(offset_x_inc, offset_y_inc, width_inc, height_inc)``."""
        return self.cam.roi_increments()

    def set_roi(self, width, height, offset_x, offset_y):
        """Change the camera sensor ROI (sensor px); drives the camera.

        Pauses the grab thread (waits up to 3 s), restarts acquisition with the new ROI,
        updates ``camera_size`` and discards buffered frames.
        """
        self._pause.set()
        self._paused.wait(3.0)
        try:
            self.cam.set_roi(width, height, offset_x, offset_y)
            self.camera_size = (int(width), int(height))
            with self._cv:
                self._frames = []
                self._latest = None
        finally:
            self._pause.clear()

    def _loop(self):
        while not self._stop:
            if self._pause.is_set():
                self._paused.set()
                time.sleep(0.01)
                continue
            self._paused.clear()
            try:
                g = self.cam.grab(1.0)
            except Exception:
                time.sleep(0.05)
                continue
            if g is None:
                continue
            f = g.frame.copy()
            self.cam.release()
            t = time.monotonic()
            with self._cv:
                self._latest = f
                self._frames.append((t, f))
                if len(self._frames) > 64:
                    self._frames = self._frames[-64:]
                self._cv.notify_all()

    def show(self, img):
        """Display ``img`` on the projector and mark an image change for :meth:`capture`."""
        self.current = img
        self._display(img)
        self._changed(self.exposure_us)

    def _changed(self, old_us: float) -> None:
        """A frame being exposed when the image or exposure changed would mix the old state
        into a capture (and, after a long exposure, arrive late enough to look fresh)."""
        now = time.monotonic()
        with self._cv:
            in_flight = self._hold_us if now < self._t_change + self._hold_us / 1e6 + 0.1 else 0.0
            self._t_change = now
            self._hold_us = max(float(old_us), float(self.exposure_us), in_flight)

    def latest(self):
        """Newest grabbed frame (camera px, as grabbed), or None before the first."""
        with self._cv:
            return self._latest

    def capture(self, settle=0.3, n=1, timeout=10.0):
        """Mean of ``n`` frames exposed entirely after the last image / exposure change plus
        ``settle`` (projector latency): they must arrive after the change + settle + the longest
        exposure that may have been in flight + this exposure + readout margin."""
        now = time.monotonic()
        with self._cv:
            t_change, hold = self._t_change, self._hold_us
        t_req = max(now + settle, t_change + settle) + (hold + self.exposure_us) / 1e6 + 0.03
        deadline = t_req + timeout + n * self.exposure_us / 1e6
        out = []
        with self._cv:
            while len(out) < n:
                fresh = [f for t, f in self._frames if t >= t_req]
                if len(fresh) >= n:
                    out = fresh[:n]
                    break
                if not self._cv.wait(timeout=max(0.0, deadline - time.monotonic())):
                    raise TimeoutError("camera produced no fresh frames")
        return np.mean(np.stack(out).astype(np.float32), axis=0)

    def set_exposure(self, us):
        """Set the camera exposure (µs) on the device; a change counts as a change for :meth:`capture`."""
        old = self.exposure_us
        self.exposure_us = float(us)
        self.cam.set_exposure(self.exposure_us)
        if old != self.exposure_us:
            self._changed(old)

    def set_backlight(self, on):
        """Switch the IR backlight plug; drives hardware.

        The last successful state is cached, so a repeated request skips the network
        round trip. After a successful switch it sleeps 0.3 s to let the light settle.

        :returns: False if there is no backlight or the switch failed, else True.
        """
        if self.backlight is None:
            return False
        if getattr(self, "_bl", None) is bool(on):  # already in that state: skip the network round trip
            return True
        ok = bool(self.backlight.set(on))
        self._bl = bool(on) if ok else None
        if ok:
            time.sleep(0.3)  # LED panel switching settles before the next capture
        return ok

    def close(self):
        """Stop the grab thread and close the camera."""
        self._stop = True
        self._t.join(timeout=2)
        self.cam.close()


class SimulatedRig(BaseRig):
    """Software rig modelled on the real one: 2472x2064 sensor with a 2048x2048 ROI, the arena
    off-centre on the sensor (camera "moved"), IR-backlit view with a fly-sized object, adjustable
    camera/projector defocus, projector distortion, off-axis fall-off, gamma, glare."""

    SENSOR = (2472, 2064)

    def __init__(self, projector_size=(1280, 800), camera_size=(2048, 2048), seed=0, glare_angle=0.0, display=None,
                 arena_center_sensor=(1130.0, 1040.0), arena_radius=930.0, roi_offset=(212, 8)):
        self.display = display
        self.projector_size = tuple(projector_size)
        self.camera_size = tuple(camera_size)
        self.roi_offset = tuple(roi_offset)
        self.rng = np.random.default_rng(seed)
        self.arena_c = np.array(arena_center_sensor, float)
        self.arena_r = float(arena_radius)
        a, sc = np.deg2rad(3.0), 0.37
        # sensor px -> projector px (arena centre lands near the projector centre)
        R = np.array([[sc * np.cos(a), -sc * np.sin(a)], [sc * np.sin(a), sc * np.cos(a)]])
        t = np.array([520.0, 400.0]) - R @ self.arena_c
        self.H_sensor = np.array([[R[0, 0], R[0, 1], t[0]], [R[1, 0], R[1, 1], t[1]], [1e-6, -2e-6, 1.0]])
        self.H_sensor[2] -= np.array([0, 0, 1e-6 * self.arena_c[0] - 2e-6 * self.arena_c[1]])
        self.k = 6e-7
        self.gamma = np.array([2.2, 2.0, 2.4])
        # Projector response: "rig" = the shape measured on the real projector (2026-11-28:
        # flattens near full drive, NOT a power law), "power" = proj ** gamma.
        self.response_model = "rig"
        self.nonsep = 0.0  # > 0: the spatial fall-off changes with drive level (not one table)
        self.stray = 0.0  # stray light: this fraction of the mean projected light, added everywhere
        self.chan_sens = np.array([0.55, 1.0, 0.35])
        self.exposure_us = 40000.0
        self.glare_angle = glare_angle
        self.backlight = False
        self.cam_defocus = 0.0  # px sigma
        self.proj_defocus = 0.0
        self.current = np.zeros((self.projector_size[1], self.projector_size[0], 3), np.uint8)
        self._build()

    # ------------------------------------------------------------ geometry
    @property
    def H_true(self):
        """ROI camera px -> projector px (for the current ROI)."""
        T = np.array([[1, 0, self.roi_offset[0]], [0, 1, self.roi_offset[1]], [0, 0, 1.0]])
        return self.H_sensor @ T

    def _distort(self, q):
        c = np.array(self.projector_size) / 2
        d = q - c
        return c + d * (1 + self.k * (d**2).sum(-1, keepdims=True))

    def _build(self):
        sw, sh = self.SENSOR
        yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float64)
        landed = cv2.perspectiveTransform(np.c_[xx.ravel(), yy.ravel()].reshape(-1, 1, 2), self.H_sensor).reshape(-1, 2)
        q = landed.copy()
        for _ in range(8):
            q = q - (self._distort(q) - landed)
        self.map = q.reshape(sh, sw, 2).astype(np.float32)
        pw, ph = self.projector_size
        py, px = np.mgrid[0:ph, 0:pw] / np.array([ph, pw])[:, None, None]
        base = 1.0 - 0.35 * px - 0.10 * py
        self.falloff = np.stack([base * (1 - 0.05 * py), base, base * (1 + 0.08 * px - 0.04)], -1).clip(0.2, 1.2).astype(np.float32)
        tex = (1 + 0.03 * self.rng.standard_normal((sh // 8, sw // 8))).astype(np.float32)
        self.texture = cv2.resize(tex, (sw, sh), interpolation=cv2.INTER_LINEAR)
        # Machined rim (defines the 75 mm) sits ~1.3 mm outside the sprayed-coating edge that the IR
        # backlight shows, slightly off-centre; the operator's marker line on it is visible only
        # with the projector lit (dark line in the projected-light texture).
        self.machined_c = self.arena_c + np.array([3.0, -2.0])
        self.machined_r = self.arena_r + 17.0
        # marker lines: a few short marks at irregular angles (not a continuous line)
        self.marker_angles = np.array([18.0, 77.0, 131.0, 196.0, 262.0, 318.0])
        dm = np.hypot(xx - self.machined_c[0], yy - self.machined_c[1])
        am = np.degrees(np.arctan2(yy - self.machined_c[1], xx - self.machined_c[0])) % 360
        near = np.min(np.abs(((am[..., None] - self.marker_angles) + 180) % 360 - 180), axis=-1) < 2.5
        self.marker = np.where((np.abs(dm - self.machined_r) < 1.5) & near, 0.35, 1.0).astype(np.float32)
        # projector-lit: the sprayed coating scatters toward the camera, the clear band beyond it
        # much less (soft 2 px step at the coating edge)
        dc = np.hypot(xx - self.arena_c[0], yy - self.arena_c[1])
        self.marker *= (0.55 + 0.45 / (1 + np.exp(np.clip((dc - self.arena_r) / 1.0, -50, 50)))).astype(np.float32)
        self.glare_spot = np.exp(-(((xx - self.arena_c[0] + 80) ** 2 + (yy - self.arena_c[1] + 250) ** 2) / (2 * 120.0**2))).astype(np.float32)
        # IR-backlit scene: dark arena floor inside a bright ring, dark lens surround, a fly-sized object
        d = np.hypot(xx - self.arena_c[0], yy - self.arena_c[1])
        ir = np.where(d < self.arena_r, 150.0, 205.0)
        ir = np.where(np.hypot(xx - sw / 2, yy - sh / 2) > 1250, 25.0, ir)
        ir = ir * self.texture
        obj = np.zeros((sh, sw), np.uint8)
        oc = (int(self.arena_c[0] + 200), int(self.arena_c[1] - 150))
        cv2.ellipse(obj, oc, (16, 6), 30, 0, 360, 1, -1)
        cv2.line(obj, (oc[0] - 25, oc[1] + 12), (oc[0] + 25, oc[1] - 12), 1, 1)  # fine detail (legs)
        ir[obj > 0] = 40.0
        self.ir_scene = ir.astype(np.float32)
        self.focus_object = np.array(oc, float)

    # ------------------------------------------------------------ ROI API (mirrors RealRig)
    def sensor_size(self):
        """Full simulated sensor ``(width, height)``: 2472×2064."""
        return self.SENSOR

    def roi(self):
        """Current ROI ``(width, height, offset_x, offset_y)`` in sensor px."""
        return (*self.camera_size, *self.roi_offset)

    def roi_increments(self):
        """ROI steps ``(offset_x_inc, offset_y_inc, width_inc, height_inc)`` = (4, 2, 4, 2)."""
        return (4, 2, 4, 2)

    def set_roi(self, width, height, offset_x, offset_y):
        """Set the simulated ROI (sensor px); later images and :attr:`H_true` follow it."""
        self.camera_size = (int(width), int(height))
        self.roi_offset = (int(offset_x), int(offset_y))
        self._version = getattr(self, "_version", 0) + 1

    def set_backlight(self, on):
        """Switch the simulated IR backlight (on: images show the IR scene); always returns True."""
        self.backlight = bool(on)
        self._version = getattr(self, "_version", 0) + 1
        return True

    # ------------------------------------------------------------ imaging
    def show(self, img):
        """Project ``img`` (projector px; greyscale is expanded to RGB) and pass it to ``display`` if set."""
        self.current = img if img.ndim == 3 else np.repeat(img[..., None], 3, axis=2)
        self._version = getattr(self, "_version", 0) + 1
        if self.display is not None:
            self.display(self.current)

    def _render(self, noise=True):
        img = self._render_clean()
        if noise:
            img = np.round(img + self.rng.normal(0, 2.0, img.shape))  # 8-bit camera: integer grey levels
        return np.clip(img, 0, 255).astype(np.float32)

    def _render_key(self):
        """Every input of :meth:`_render_clean`. Scalars and small arrays by value, the fixed
        scene arrays by identity (built once in ``__init__``; replace, don't edit in place),
        the projected image by content (callers may edit it in place)."""
        proj = None
        if not self.backlight:
            cur = np.ascontiguousarray(self.current)
            proj = (cur.shape, cur.dtype.str, hashlib.blake2b(cur.data, digest_size=16).digest())
        return (tuple(self.roi_offset), tuple(self.camera_size), bool(self.backlight), float(self.exposure_us),
                float(self.glare_angle), float(self.cam_defocus), float(self.proj_defocus),
                getattr(self, "top_knee", None), getattr(self, "knee_slope", 0.25), getattr(self, "response_model", None),
                np.asarray(self.gamma).tobytes(), float(getattr(self, "nonsep", 0.0)), float(getattr(self, "stray", 0.0)),
                np.asarray(self.chan_sens).tobytes(),
                id(self.map), id(self.texture), id(self.marker), id(self.falloff), id(self.glare_spot), id(self.ir_scene), proj)

    def _render_clean(self):
        """The noise-free image for the current state, cached (one entry). n-frame captures and
        repeated captures of an unchanged scene re-render nothing; the noise is drawn per call
        exactly as before, so frames are bit-identical to the uncached code."""
        key = self._render_key()
        cached = getattr(self, "_clean_cache", None)
        if cached is not None and cached[0] == key:
            return cached[1]
        img = self._render_clean_uncached()
        img.flags.writeable = False  # shared between captures
        self._clean_cache = (key, img)
        return img

    def _render_clean_uncached(self):
        ox, oy = self.roi_offset
        w, h = self.camera_size
        scale = 200.0 * (self.exposure_us / 40000.0)
        if self.backlight:
            img = self.ir_scene[oy : oy + h, ox : ox + w] * (self.exposure_us / 9000.0)
        else:
            proj = self.current.astype(np.float32) / 255.0
            if self.proj_defocus > 0:
                proj = cv2.GaussianBlur(proj, (0, 0), self.proj_defocus)
            lin = self.response(proj)
            knee = getattr(self, "top_knee", None)
            if knee is not None:  # response flattens above the knee (slope x knee_slope): one-shot correction under-acts
                kv = knee**self.gamma
                lin = np.where(proj > knee, kv + (proj - knee) * self.gamma * knee ** (self.gamma - 1) * getattr(self, "knee_slope", 0.25), lin)
            lin = lin * (self.falloff ** (1.0 + self.nonsep * (1.0 - proj)) if self.nonsep else self.falloff)
            if self.stray:  # flare / scatter: a fraction of the mean projected light everywhere
                lin = lin + self.stray * lin.mean(axis=(0, 1), keepdims=True)
            mono = (lin * self.chan_sens).sum(-1)
            m = self.map[oy : oy + h, ox : ox + w]
            cam = cv2.remap(mono, m[..., 0], m[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT) * self.texture[oy : oy + h, ox : ox + w] * self.marker[oy : oy + h, ox : ox + w]
            glare = (np.sin(np.deg2rad(self.glare_angle)) ** 2) * self.glare_spot[oy : oy + h, ox : ox + w] * mono.mean() * 40
            img = 6 + scale * (cam + glare)
        if self.cam_defocus > 0:
            img = cv2.GaussianBlur(img, (0, 0), self.cam_defocus)
        return img

    # measured on the real projector, 2026-11-28 (arena median, per channel, at these levels)
    RIG_LEVELS = (0.25, 0.5, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0)
    RIG_LIGHT = ((1.58, 8.78, 20.36, 24.22, 27.32, 30.69, 32.81, 34.84, 35.94),
                 (4.67, 26.30, 65.41, 75.67, 85.51, 93.70, 100.52, 106.02, 108.67),
                 (1.48, 7.28, 17.59, 21.27, 24.82, 27.66, 29.32, 31.13, 31.83))

    def true_response(self, d: np.ndarray, c: int) -> np.ndarray:
        """Ground truth: relative light (1 at full drive) of channel ``c`` at drive ``d``."""
        if self.response_model == "power":
            return np.asarray(d, np.float64) ** self.gamma[c]
        lv = np.log(np.asarray(self.RIG_LEVELS))
        y = np.log(np.asarray(self.RIG_LIGHT[c]) / self.RIG_LIGHT[c][-1])
        k0 = (y[1] - y[0]) / (lv[1] - lv[0])
        ld = np.log(np.maximum(np.asarray(d, np.float64), 1e-9))
        return np.where(ld < lv[0], np.exp(y[0] + k0 * (ld - lv[0])), np.exp(np.interp(ld, lv, y)))

    def response(self, proj: np.ndarray) -> np.ndarray:
        """Relative light per channel for drive ``proj`` (``(..., 3)`` in [0, 1]).

        ``"power"``: ``proj ** gamma``; otherwise the measured real-projector shape
        (:meth:`true_response`) looked up per 8-bit code.
        """
        if self.response_model == "power":
            return proj**self.gamma
        lut_key = (self.response_model, np.asarray(self.gamma).tobytes())
        if getattr(self, "_resp_lut_key", None) != lut_key:  # per 8-bit code (projector input is uint8)
            codes = np.arange(256) / 255.0
            self._resp_lut = np.stack([self.true_response(codes, c) for c in range(3)], -1).astype(np.float32)
            self._resp_lut_key = lut_key
        idx = np.clip(np.round(proj * 255), 0, 255).astype(np.int32)
        return np.stack([self._resp_lut[idx[..., c], c] for c in range(3)], -1)

    def latest(self):
        """Noise-free uint8 image of the current state (preview), cached until the state changes."""
        key = (getattr(self, "_version", 0), self.exposure_us, self.glare_angle, self.cam_defocus, self.proj_defocus)
        if getattr(self, "_cache_key", None) != key:
            self._cache = self._render(noise=False).astype(np.uint8)
            self._cache_key = key
        return self._cache

    def capture(self, settle=0.0, n=1):
        """Mean of ``n`` noisy renders (float32, integer grey levels per frame); ``settle`` is ignored."""
        return np.mean([self._render() for _ in range(n)], axis=0).astype(np.float32)

    def set_exposure(self, us):
        """Set the simulated exposure (µs); image brightness scales with it."""
        self.exposure_us = float(us)

    def cam_of_projector_point(self, q):
        """Ground truth: camera px (current ROI) where projector px ``q`` (``(N, 2)``) lands.

        Applies the projector distortion, then the inverse of :attr:`H_true`.
        """
        landed = self._distort(np.asarray(q, float))
        return cv2.perspectiveTransform(landed.reshape(-1, 1, 2), np.linalg.inv(self.H_true)).reshape(-1, 2)
