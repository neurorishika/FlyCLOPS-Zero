"""UI-independent calibration engine (legacy methodology + verification + uniformity).

Every step is a method on :class:`CalibrationEngine` operating on a rig
(:mod:`flyclopszero.calibration.rig`). The GUI (``scripts/calibrate.py``), CLI and tests
drive the same code. State lives on the engine so steps can be revisited.
"""

from __future__ import annotations

import datetime
import time
import os
import shutil
import tempfile
from typing import Callable, Dict, Optional

import cv2
import h5py
import numpy as np

from . import legacy_method as L
from . import uniformity as U
from .model import Calibration, save_calibration
from .store import sha1_of as _sha1

#: BLAS threads for the thin-plate-spline solves and evaluations (52 solves of ~650 points
#: per registration). Insurance against load: on a busy machine OpenBLAS's default of one
#: thread per core (16) oversubscribes, 12.8 vs 3.7 ms per solve; on an idle one 4 threads
#: cost a little (5.5 vs 3.9 ms, ~0.1 s per registration). Measured 2026-11-30.
TPS_BLAS_THREADS = 4


def _blas_limited(fn):
    """Run ``fn`` with BLAS capped at :data:`TPS_BLAS_THREADS` (no-op without threadpoolctl)."""
    import functools

    @functools.wraps(fn)
    def wrapper(*a, **k):
        """Call ``fn`` with BLAS limited to ``TPS_BLAS_THREADS`` threads (unlimited without threadpoolctl)."""
        try:
            from threadpoolctl import threadpool_limits
        except ImportError:
            return fn(*a, **k)
        with threadpool_limits(TPS_BLAS_THREADS, user_api="blas"):
            return fn(*a, **k)

    return wrapper


class CalibrationEngine:
    """State and steps of one calibration (or verification) session on a rig.

    Frames: ``self.C`` / ``cc``, ``cr`` / ``coating`` / ``machined`` are camera px in the current
    ROI; ``self.P`` / ``pc``, ``pr`` are projector px; ``arena_mm`` is the machined-rim radius in
    mm (scale = ``arena_mm / cr``). ``maps`` holds candidate ``proj_to_cam`` backward maps by
    name and ``method`` the chosen one.

    Methods that capture drive the rig (projector image, IR backlight, exposure, ROI); the
    rest only compute. The constructor wraps ``rig.show`` to record when a bright image
    (mean drive >= ``bright_threshold``) was last shown, for the projector cool-down wait.

    :param rig: :class:`~flyclopszero.calibration.rig.RealRig` or ``SimulatedRig``.
    :param cam_cfg: camera config dict; its ``width``/``height``/``offset_*`` are updated
        when an ROI is applied, and ``exposure_us``, ``ir_target_level`` and
        ``max_exposure_us`` seed the experiment exposure.
    :param arena_mm: machined-rim radius in mm.
    :param detail: legacy marker detail (``detail//3+1`` rings of ``detail`` markers).
    :param n_squares: squares per side of the registration chessboard.
    :param projector_hz: projector refresh rate; sets the frame-locked exposure step.
    """

    def __init__(self, rig, cam_cfg: dict, arena_mm: float = 75.0, detail: int = 6, n_squares: int = 20, log: Callable[[str], None] = print,
                 projector_hz: float = 59.81, ir_target_level: Optional[float] = None, max_experiment_exposure_us: Optional[float] = None):
        self.rig = rig
        self.cam_cfg = cam_cfg
        # Two exposures, as in legacy:
        #  * experiment  - IR backlight + camera IR filter; what the tracker sees. Estimated on the
        #                  camera-position page so the backlit arena has a fixed brightness
        #                  (ir_target_level), capped so the camera keeps its frame rate.
        #  * calibration - projected patterns through the polarisers; deliberately bright and an
        #                  integer number of projector frames long, so every exposure integrates
        #                  whole refreshes (no projector/camera beat flicker).
        self.frame_us = 1e6 / float(projector_hz)
        self.ir_target_level = float(ir_target_level if ir_target_level is not None else cam_cfg.get("ir_target_level", 160))
        self.max_experiment_exposure_us = float(max_experiment_exposure_us if max_experiment_exposure_us is not None else cam_cfg.get("max_exposure_us", 9200))
        self.experiment_exposure_us = float(cam_cfg.get("exposure_us", 9000))
        self.calibration_exposure_us: Optional[float] = None
        self.arena_mm = arena_mm
        self.detail = detail
        self.n_squares = n_squares
        self.log = log
        self.P = tuple(rig.projector_size)
        self.C = tuple(rig.camera_size)
        self.pc = np.array([self.P[0] / 2, self.P[1] / 2])
        self.pr = min(self.P) * 0.42
        self.cc: Optional[np.ndarray] = None
        self.cr: Optional[float] = None
        self.cam_markers = None
        self.proj_markers = None
        self.H0 = self.H_refined = self.H_pdc = None
        self.maps: Dict[str, np.ndarray] = {}
        self.verification: Dict[str, dict] = {}
        self.verify_detail: Dict[str, tuple] = {}
        self.method: Optional[str] = None
        self.dense = None  # (projector dots, measured camera dots) from run_dense_dots
        # Two physical circles (camera px):
        #  coating  - edge of the sprayed coating = the edge the IR backlight shows; the projection
        #             is only calibrated inside it -> pattern placement, stimulus mask, arena check.
        #  machined - the machined rim (operator's marker lines, seen with the projector lit) =
        #             arena_mm by definition -> scale, centre, tracking area. Until it is measured,
        #             cc/cr hold the coating circle.
        self.coating: Optional[tuple] = None
        self.machined: Optional[tuple] = None
        # Projector heat state: bright full fields (filters page, auto-exposure, uniformity) grow the
        # image ~0.08 mm at the rim within 30 s and shift it ~0.1 mm over ~3 min (real rig,
        # 2026-11-27); black / blue / <=50 % grey stay within ~0.01 mm of the cool state. Every
        # image the projector shows is watched so registration can wait for the cool state.
        self.bright_threshold = 0.6  # mean drive level counted as "bright"
        self.cooldown_s = 0.0 if type(rig).__name__ == "SimulatedRig" else 240.0  # the simulator has no heat
        self.last_bright_t: Optional[float] = None
        #: ``status(label, frac)`` sink for long operations (the wizard's busy dialog); frac in
        #: [0, 1] or None when unknown. Set by the UI; a no-op otherwise.
        self.status_cb: Optional[Callable[[str, Optional[float]], None]] = None
        _show = rig.show

        def _watched_show(img, _show=_show):
            if float(np.mean(img)) / 255.0 >= self.bright_threshold:
                self.last_bright_t = time.monotonic()
            return _show(img)

        rig.show = _watched_show
        self.machined_points = None
        self.rim_image = None
        # Legacy puts the outer marker ring exactly on the projector arena circle. When that
        # circle is the *physical* edge (auto), pull the markers in so the outer ring stays on the dish.
        self.marker_frac = 1.0
        self.uniformity: Optional[U.UniformityResult] = None
        self.use_flatfield = True
        self.store = None  # calibration.store.CalibrationStore: where saved calibrations go (set by the wizard)
        self.log_path: Optional[str] = None  # this wizard session's log (stored with the calibration)
        self.report: dict = {}
        self.quality: dict = {}  # camera position / focus / projector focus records

    # ------------------------------------------------------------------ patterns
    def blank(self, value=0):
        """Uniform projector image (h, w, 3) uint8 at ``value``; computes only (not shown)."""
        return np.full((self.P[1], self.P[0], 3), value, np.uint8)

    def show_white(self, level: float = 1.0):
        """Project a uniform grey field at drive ``level`` (0-1) on all channels."""
        self.rig.show(self.blank(int(255 * level)))

    def show_circle(self, filled: bool = False, width: int = 2):
        """Project the projector arena circle (``pc``, ``pr``) in white: a ring ``width`` px wide, or filled."""
        img = self.blank()
        cv2.circle(img, tuple(int(round(v)) for v in self.pc), int(round(self.pr)), (255, 255, 255), -1 if filled else width, lineType=cv2.LINE_AA)
        self.rig.show(img)

    def markers_image(self, numbered=True):
        """Image of the legacy detail markers (3 px dots, optionally numbered); not shown.

        Side effect: sets ``proj_markers`` (projector px) on the circle ``pc``,
        ``marker_frac * pr``.
        """
        self.proj_markers = L.detail_markers(self.pc, self.marker_frac * self.pr, self.detail)
        img = self.blank()
        for i, m in enumerate(self.proj_markers):
            cv2.circle(img, tuple(int(v) for v in m), 3, (255, 255, 255), -1)
            if numbered:
                cv2.putText(img, str(i), (int(m[0]) + 6, int(m[1]) + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
        return img

    def tag_image(self):
        """Greyscale projector image with ``assets/apriltag.png`` filling the square inscribed in the projector arena circle; not shown."""
        tag = cv2.imread(os.path.join(os.path.dirname(__file__), "..", "..", "..", "assets", "apriltag.png"), cv2.IMREAD_GRAYSCALE)
        half = self.pr / np.sqrt(2)
        tag = cv2.resize(tag, (int(2 * half), int(2 * half)), interpolation=cv2.INTER_NEAREST)
        img = np.zeros((self.P[1], self.P[0]), np.uint8)
        x0, y0 = int(self.pc[0] - half), int(self.pc[1] - half)
        img[y0 : y0 + tag.shape[0], x0 : x0 + tag.shape[1]] = tag
        return img

    # ------------------------------------------------------------------ image metrics
    @staticmethod
    def glare_metrics(frame: np.ndarray) -> dict:
        """Glare indicators of a camera frame (computes only).

        :returns: ``saturated_pct`` (% of px >= 250), ``hotspot_ratio`` (max of a 15 px-sigma
            blur over the median of the brighter half), ``p99`` and ``median_lit`` (median of
            the px at or above the frame median).
        """
        f = frame.astype(np.float32)
        sat = float((f >= 250).mean())
        lit = f[f >= np.percentile(f, 50)]
        med = float(np.median(lit)) if lit.size else 0.0
        blur = cv2.GaussianBlur(f, (0, 0), 15)
        hotspot = float(blur.max() / max(med, 1.0))
        return {"saturated_pct": 100 * sat, "hotspot_ratio": hotspot, "p99": float(np.percentile(f, 99)), "median_lit": med}

    def visibility(self, settle=0.5) -> float:
        """Projector light seen by the camera: p90 of (white field - black field) in grey levels.

        Projects black then full white and captures 2 frames of each at the current exposure
        (backlight and exposure are not changed).
        """
        self.show_white(0)
        dark = self.rig.capture(settle, 2)
        self.show_white(1)
        bright = self.rig.capture(settle, 2)
        return float(np.percentile(bright - dark, 90))

    def frame_locked(self, us: float) -> float:
        """Nearest exposure that is a whole number (>= 1) of projector refresh periods."""
        return max(1, int(round(us / self.frame_us))) * self.frame_us

    def auto_exposure(self, target_median: float = 180, lo_us=200, hi_us=500000, iters=10, max_level: float = 225) -> float:
        """CALIBRATION exposure. Projected white field -> exposure with the *median lit* level ~
        ``target_median`` (bright: faint projected patterns are what made legacy need 40 ms), then
        snapped to a whole number of projector frames so captures do not flicker. Glare is not
        compensated on purpose: it shows up as saturated pixels for the operator to remove."""
        self.rig.set_backlight(False)  # projector light only: the IR backlight would bias it low
        self.show_white(1)
        e = float(self.rig.exposure_us)
        med = 0.0
        for _ in range(iters):
            f = self.rig.capture(0.3, 1)
            med = self.glare_metrics(f[::4, ::4])["median_lit"]
            if abs(med - target_median) < 8:
                break
            factor = target_median / max(med, 1.0) if med < 245 else 0.3
            e = float(np.clip(e * np.clip(factor, 0.2, 5.0), lo_us, hi_us))
            self.rig.set_exposure(e)
        n = max(1, int(round(e / self.frame_us)))
        while n > 1 and med * n * self.frame_us / e > max_level:
            n -= 1
        locked = n * self.frame_us
        pred = med * locked / max(e, 1.0)
        if pred > 240:  # even one projector frame saturates: keep the free exposure
            self.log(f"WARNING one projector frame ({self.frame_us:.0f} us) over-exposes (predicted median {pred:.0f}); "
                     f"using {e:.0f} us, captures may flicker - reduce light (polariser angle)")
            locked = e
        else:
            self.rig.set_exposure(locked)
            med = pred
        self.calibration_exposure_us = float(locked)
        self.quality["calibration_exposure_us"] = round(locked, 1)
        self.log(f"calibration exposure {locked:.0f} us ({locked / self.frame_us:.2f} projector frames), median lit level ~{med:.0f}")
        return locked

    def use_calibration_exposure(self) -> float:
        """Set the camera to the calibration exposure (µs), running :meth:`auto_exposure` first if it is unknown."""
        if self.calibration_exposure_us is None:
            return self.auto_exposure()
        self.rig.set_exposure(self.calibration_exposure_us)
        return self.calibration_exposure_us

    def projector_mode(self) -> float:
        """Conditions for every projector measurement: IR backlight OFF, calibration exposure."""
        self.rig.set_backlight(False)
        return self.use_calibration_exposure()

    def use_experiment_exposure(self) -> float:
        """Set the camera to ``experiment_exposure_us`` and return it."""
        self.rig.set_exposure(self.experiment_exposure_us)
        return self.experiment_exposure_us

    def estimate_experiment_exposure(self) -> float:
        """EXPERIMENT exposure: IR backlight on, camera IR filter. Brings the backlit arena to
        ``ir_target_level`` so tracking sees the same image brightness every session."""
        e = self.auto_exposure_scene(target_median=self.ir_target_level, hi_us=self.max_experiment_exposure_us, label="experiment exposure")
        self.experiment_exposure_us = float(e)
        self.quality["experiment_exposure_us"] = round(e, 1)
        return e

    def auto_exposure_scene(self, target_median: float = 120, lo_us=100, hi_us=500000, iters=10, label: str = "exposure") -> float:
        """Auto-exposure on whatever is currently lit (e.g. the IR backlight); no projector change."""
        e = float(self.rig.exposure_us)
        med = 0.0
        for _ in range(iters):
            f = self.rig.capture(0.25, 1)[::4, ::4]
            lit = f[f >= np.percentile(f, 20)]
            med = float(np.median(lit)) if lit.size else 0.0
            if abs(med - target_median) < 8:
                break
            factor = target_median / max(med, 1.0) if med < 245 else 0.3
            e_new = float(np.clip(e * np.clip(factor, 0.2, 5.0), lo_us, hi_us))
            if e_new == e:  # at a limit
                break
            e = e_new
            self.rig.set_exposure(e)
        self.log(f"{label} {e:.0f} us (median {med:.0f}, target {target_median:.0f})")
        if e >= hi_us and med < target_median - 8:
            self.log(f"WARNING {label} capped at {hi_us:.0f} us (frame-rate limit) with median {med:.0f} < target "
                     f"{target_median:.0f}: IR backlight dimmer than usual, or camera filter not on IR?")
        return e

    # ------------------------------------------------------------------ camera position, ROI, focus
    def full_sensor(self):
        """Switch the camera to (nearly) the full sensor for positioning."""
        sw, sh = self.rig.sensor_size()
        ix, iy, iw, ih = self.rig.roi_increments()
        w, h = sw - sw % max(iw, 1), sh - sh % max(ih, 1)
        self.rig.set_roi(w, h, 0, 0)
        self.C = (w, h)
        return w, h

    def _roi_tuple(self):
        r = self.report.get("roi")
        return None if not r else (r["width"], r["height"], r["offset_x"], r["offset_y"])

    def restore_roi(self) -> bool:
        """Re-apply the chosen ROI if the camera was switched to the full sensor (e.g. after
        going back to the camera-position page). Returns True if it changed anything."""
        want = self._roi_tuple()
        if want is None or tuple(int(v) for v in self.rig.roi()) == want:
            return False
        self.rig.set_roi(*want)
        self.C = (want[0], want[1])
        self.log(f"camera ROI restored to {want[0]}x{want[1]}+{want[2]}+{want[3]}")
        return True

    def require_roi(self, what: str = "this step") -> None:
        """Geometry must be measured in the ROI that will be saved; refuse otherwise."""
        want = self._roi_tuple()
        have = tuple(int(v) for v in self.rig.roi())
        if want is not None and have != want:
            raise RuntimeError(
                f"camera ROI is {have[0]}x{have[1]}+{have[2]}+{have[3]} but the calibration ROI is "
                f"{want[0]}x{want[1]}+{want[2]}+{want[3]}: {what} needs the calibration ROI "
                "(go back to step 2 and press 'Set ROI on arena')"
            )

    def camera_position(self, frame: Optional[np.ndarray] = None, roi_size: int = 2048) -> Optional[dict]:
        """Where the arena sits on the sensor (frame must be full-sensor, IR backlit)."""
        if frame is None:
            frame = self.rig.capture(0.2, 2)
        res = L.detect_arena_edge(frame, polarity=0)
        if res is None:
            return None
        c, r, pts = res
        out = self.position_from_circle(c, r, (frame.shape[1], frame.shape[0]), roi_size)
        out["edge_points"] = int(len(pts))
        return out

    def position_from_circle(self, c, r, frame_size, roi_size: int = 2048) -> dict:
        """Positioning metrics for an arena circle found on the full-sensor image."""
        c = np.asarray(c, float)
        w, h = frame_size
        mmpp = self.arena_mm / r
        off = c - np.array([w / 2, h / 2])
        ox, oy = self._roi_offsets(c, roi_size)
        margin = min(c[0] - r - ox, ox + roi_size - (c[0] + r), c[1] - r - oy, oy + roi_size - (c[1] + r))
        # how far the arena can be from the sensor centre and still be fully inside a centred ROI
        slack = np.array([(w - roi_size) / 2, (h - roi_size) / 2])
        return {
            "center": c, "radius": float(r), "offset_px": off, "offset_mm": off * mmpp,
            "roi_offset": (ox, oy), "roi_margin_px": float(margin), "roi_fits": bool(margin >= 0), "slack_px": slack,
            "diameter_frac": float(2 * r / roi_size),
        }

    def _roi_offsets(self, center, roi_size):
        sw, sh = self.rig.sensor_size()
        ix, iy, _, _ = self.rig.roi_increments()
        ox = int(np.clip(round((center[0] - roi_size / 2) / ix) * ix, 0, sw - roi_size))
        oy = int(np.clip(round((center[1] - roi_size / 2) / iy) * iy, 0, sh - roi_size))
        return ox, oy

    def apply_roi(self, roi_size: int = 2048, center: Optional[np.ndarray] = None, radius: Optional[float] = None) -> dict:
        """Set a roi_size^2 ROI centred (as far as the sensor allows) on the arena. If the arena
        circle is known (physical edge, full-sensor coords) it becomes the camera arena circle."""
        if center is None:
            self.full_sensor()
            pos = self.camera_position()
            if pos is None:
                raise RuntimeError("arena edge not found on the full sensor")
            center, radius = pos["center"], pos["radius"]
        ox, oy = self._roi_offsets(center, roi_size)
        self.rig.set_roi(roi_size, roi_size, ox, oy)
        self.C = (roi_size, roi_size)
        self.cam_cfg.update(width=roi_size, height=roi_size, offset_x=ox, offset_y=oy)
        self.report["roi"] = {"width": roi_size, "height": roi_size, "offset_x": ox, "offset_y": oy}
        if radius is not None:
            self.cc = np.asarray(center, float) - np.array([ox, oy])
            self.cr = float(radius)
            self.coating = (self.cc.copy(), self.cr)
            self.machined = None
            self.report["camera_arena_source"] = "physical edge (IR, full sensor)"
        self.log(f"camera ROI {roi_size}x{roi_size}+{ox}+{oy} (arena centre on sensor {np.round(center, 1)})")
        return self.report["roi"]

    @staticmethod
    def focus_score(frame: np.ndarray, box=None) -> float:
        """Normalised sharpness: variance of the Laplacian / mean^2 (exposure independent)."""
        f = np.asarray(frame, np.float32)
        if box is not None:
            x0, y0, x1, y1 = [int(v) for v in box]
            f = f[max(0, y0) : y1, max(0, x0) : x1]
        if f.size < 16:
            return 0.0
        lap = cv2.Laplacian(f, cv2.CV_32F, ksize=3)
        return float(lap.var() / max(f.mean(), 1.0) ** 2 * 1e3)

    def grid_image(self, step: int = 20, width: int = 1):
        """Legacy focus pattern (white grid on black), restricted to the projector arena if known."""
        img = self.blank()
        img[:, ::step] = 255
        img[::step, :] = 255
        if width > 1:
            img = cv2.dilate(img, np.ones((width, width), np.uint8))
        return img

    def projector_focus_score(self, frame: np.ndarray) -> float:
        """:meth:`focus_score` in a box of half-size 0.6 × ``cr`` around the camera arena centre (whole frame if unknown)."""
        box = None
        if self.cc is not None:
            r = 0.6 * self.cr
            box = (self.cc[0] - r, self.cc[1] - r, self.cc[0] + r, self.cc[1] + r)
        return self.focus_score(frame, box)

    # ------------------------------------------------------------------ verification of an existing calibration
    def load_for_verification(self, cal) -> None:
        """Set the engine up to verify an existing :class:`Calibration` (``--verify``); no hardware.

        Takes the arena and coating circles, ``arena_mm`` and the calibration exposure
        recorded in the file (if any); ``maps`` becomes ``{"active": cal.proj_to_cam}``.
        """
        # use the calibration's own capture settings, not a fresh estimate
        try:
            with h5py.File(cal.source, "r") as f:
                ce = f.attrs.get("calibration_exposure_us")
                if ce is not None and float(ce) > 0:
                    self.calibration_exposure_us = float(ce)
                    self.log(f"calibration exposure from the calibration file: {float(ce):.0f} us ({float(ce) / self.frame_us:.2f} projector frames)")
        except Exception:
            pass
        self.cc, self.cr = np.asarray(cal.arena_center_px, float), float(cal.arena_radius_px)
        self.coating = (np.asarray(cal.mask_center_px, float), float(cal.mask_radius_px))
        self.machined = (self.cc.copy(), self.cr) if cal.coating_radius_px is not None else None
        self.arena_mm = float(cal.arena_radius_mm)
        self.maps = {"active": cal.proj_to_cam}
        self.method = "active"
        self.active_cal = cal

    def check_roi(self, cal, cam_cfg: dict) -> dict:
        """``{"pass", "message"}`` from :meth:`Calibration.check_camera_roi` on ``cam_cfg``; computes only."""
        ok, msg = True, "ROI matches calibration"
        try:
            cal.check_camera_roi(cam_cfg)
        except ValueError as e:
            ok, msg = False, str(e)
        return {"pass": ok, "message": msg}

    def check_arena(self, cal, n_frames: int = 10, tol_mm: float = 1.0) -> dict:
        """IR backlight on: physical arena edge vs the calibration's arena circle."""
        frames = [self.rig.capture(0.1 if i else 0.4, 1) for i in range(n_frames)]
        img = np.max(np.stack(frames), axis=0)  # max over time removes walking flies
        res = L.detect_arena_edge(img, guess_center=cal.mask_center_px, polarity=+1, r_expect=cal.mask_radius_px, window_px=40.0)
        if res is None:
            return {"pass": False, "message": "arena edge not found"}
        c, r, pts = res
        # the IR backlight shows the coating edge
        off = float(np.hypot(*(c - cal.mask_center_px)) * cal.mm_per_px)
        dr = float((r - cal.mask_radius_px) * cal.mm_per_px)
        ok = off <= tol_mm and abs(dr) <= tol_mm
        return {"pass": ok, "center_offset_mm": off, "radius_diff_mm": dr, "detected_center": c.tolist(), "detected_radius": float(r),
                "message": f"arena centre {off:.2f} mm from calibration, radius {dr:+.2f} mm"}

    def check_projection(self, tol_rms_mm: float = 0.15, tol_max_mm: float = 0.3) -> dict:  # exact AA board: floor ~0.02-0.06 mm
        """Centred chessboard check of the ``active`` map (after :meth:`load_for_verification`).

        Runs :meth:`verify` (projects through the map and captures) and passes if the corner
        error RMS <= ``tol_rms_mm`` and max <= ``tol_max_mm``.
        """
        self.verify()
        v = self.verification.get("active")
        if not v:
            return {"pass": False, "message": "verification chessboard not detected"}
        ok = v["rms_mm"] <= tol_rms_mm and v["max_mm"] <= tol_max_mm
        return {"pass": ok, **v, "message": f"projection error RMS {v['rms_mm']:.3f} mm, max {v['max_mm']:.3f} mm"}

    def check_uniformity(self, cal, n_frames: int = 10, tol_cv: Optional[float] = None) -> dict:
        """Project corrected fields at several drive levels and gradients exactly as the
        renderer shows them with this calibration, and measure what is left (pass criteria:
        ``uniformity.assess``). An old power-law flat-field is checked the same way (and
        fails where it does not compensate)."""
        flat = U.FlatField.from_calibration(cal)
        if flat is None:
            return {"pass": None, "message": "calibration has no flat-field correction"}
        uc, ur = self._uniformity_circle(cal.mask_center_px, cal.mask_radius_px)
        res = U.UniformityResult(gamma=np.asarray(cal.flatfield_gamma if cal.flatfield_gamma is not None else [2.2] * 3), profile=None,
                                 correction=flat.gain, target=None, mask=U.arena_mask_projector(cal.proj_to_cam, uc, ur))
        try:  # the glare region excluded when the flat-field was built is excluded here too
            with h5py.File(cal.source, "r") as f:
                if "uniformity_glare_mask" in f:
                    res.glare = f["uniformity_glare_mask"][()].astype(bool)
        except Exception:
            pass
        base = self.projector_mode()
        try:
            U.verify(self.rig, res, cal.proj_to_cam, uc, ur, cal.mm_per_px, n_frames, hdr=self._hdr(base), flat=flat)
        finally:
            self.rig.set_exposure(base)
        v = res.verdict
        return {"pass": v["pass"], "mode": flat.mode, "per_level": res.metrics_levels, "gradient": res.metrics_gradient,
                "per_channel": res.metrics_after, "message": (f"[{flat.mode}] " if flat.mode != "lut" else "") + v["message"]}

    # ------------------------------------------------------------------ arena circles
    def set_projector_circle(self, center, radius):
        """Set the projector arena circle ``pc``, ``pr`` (projector px)."""
        self.pc, self.pr = np.asarray(center, float), float(radius)

    def detect_camera_circle(self, settle=0.5) -> Optional[tuple]:
        """Project the arena circle as a thin ring and fit it robustly in the camera image."""
        self.require_roi("camera arena detection")
        self.projector_mode()
        self.show_white(0)
        dark = self.rig.capture(settle, 2)
        self.show_circle(width=3)
        ring = self.rig.capture(settle, 2)
        d = cv2.GaussianBlur(np.clip(ring - dark, 0, None), (0, 0), 2)
        th = d > max(10.0, 0.4 * np.percentile(d, 99.9))
        ys, xs = np.nonzero(th)
        if len(xs) < 50:
            return None
        pts = np.c_[xs, ys].astype(float)
        rng = np.random.default_rng(0)
        best, best_in = None, 0
        for _ in range(300):  # RANSAC circle
            s = pts[rng.choice(len(pts), 3, replace=False)]
            try:
                c, r = L.fit_circle(s)
            except Exception:
                continue
            inl = np.abs(np.hypot(*(pts - c).T) - r) < 4
            if inl.sum() > best_in:
                best, best_in = inl, inl.sum()
        c, r = L.fit_circle(pts[best])
        self.cc, self.cr = c, float(r)
        self.log(f"camera arena circle: center {c.round(1)}, r {r:.1f} px ({self.arena_mm / r:.5f} mm/px), {best_in} edge px")
        return c, r

    def detect_physical_arena(self, polarity: int = 0, guess=None):
        """Fit the physical arena boundary in the current camera image (automation of the
        legacy 'click the arena edge' step). Uses the live frame as lit right now."""
        self.require_roi("camera arena detection")
        self.projector_mode()
        frame = self.rig.capture(0.3, 4)
        res = L.detect_arena_edge(frame, guess_center=guess if guess is not None else self.cc, polarity=polarity)
        if res is None:
            self.log("physical arena edge not found")
            return None
        c, r, pts = res
        self.coating = (np.asarray(c, float), float(r))
        if self.machined is None:
            self.cc, self.cr = np.asarray(c, float), float(r)
        self.log(f"physical (coating) edge: center {c.round(1)}, r {r:.1f} px, {len(pts)} edge points")
        return c, r

    # ------------------------------------------------------------------ coating + machined edges
    def ir_coating_edge(self, n_frames: int = 12) -> tuple:
        """Coating edge exactly as the in-run arena check sees it: IR backlight on, experiment
        exposure, per-pixel max over frames (flies vanish), radial-gradient circle fit."""
        self.require_roi("arena edge measurement")
        self.show_white(0)
        self.rig.set_backlight(True)
        self.use_experiment_exposure()
        try:
            frames = [self.rig.capture(0.8 if i == 0 else 0.05, 1) for i in range(n_frames)]
        finally:
            self.rig.set_backlight(False)
            self.use_calibration_exposure()
        img = np.max(np.stack(frames), axis=0)
        # IR: dark sprayed coating inside, brighter clear band outside -> polarity +1; search
        # near the last known edge so the band's outer edge (~31 px out) cannot be picked
        prev = self.coating if self.coating is not None else (self.cc, self.cr)
        res = L.detect_arena_edge(img, guess_center=prev[0], polarity=+1, r_expect=prev[1], window_px=40.0)
        if res is None:
            raise RuntimeError("coating (IR) edge not found: IR backlight on? camera filter?")
        c, r, pts = res
        if len(pts) >= 20:  # ellipse = camera tilt / lens anisotropy indicator
            (ex, ey), (a1, a2), ang = cv2.fitEllipse(pts.astype(np.float32))
            self.report["coating_ellipse"] = {"axis_ratio": round(float(min(a1, a2) / max(a1, a2)), 5), "angle_deg": round(float(ang), 1)}
            if min(a1, a2) / max(a1, a2) < 0.995:
                self.log(f"WARNING coating edge is elliptical (axis ratio {min(a1, a2) / max(a1, a2):.4f}): camera tilted?")
        self.coating = (np.asarray(c, float), float(r))
        if self.machined is None:
            self.cc, self.cr = self.coating[0].copy(), self.coating[1]
        self.report["coating_edge"] = {"center": np.round(c, 2).tolist(), "radius_px": round(float(r), 2), "edge_points": int(len(pts))}
        self.log(f"coating edge (IR): center {np.round(c, 1)}, r {r:.1f} px, {len(pts)} edge points")
        return self.coating

    def capture_rim_image(self, n: int = 6) -> np.ndarray:
        """Projector lit (white), IR backlight off, calibration exposure: the operator's marker
        lines on the machined rim are visible in this image."""
        self.require_roi("rim capture")
        self.rig.set_backlight(False)
        self.projector_mode()
        self.show_white(1)
        self.rim_image = self.rig.capture(0.6, n)
        if self.coating is not None:
            # the same coating edge seen in the calibration configuration (polariser, projector lit:
            # bright coating -> dimmer clear band, polarity -1): any shift between the two filter
            # configurations moves the mm origin (machined rim, measured here) relative to tracking (IR)
            res = L.detect_arena_edge(self.rim_image, guess_center=self.coating[0], polarity=-1, r_expect=self.coating[1], window_px=25.0)
            if res is not None:
                c, r, pts = res
                mmpp = self.arena_mm / self.cr
                dc, dr = float(np.hypot(*(c - self.coating[0])) * mmpp), float((r - self.coating[1]) * mmpp)
                self.report["coating_filter_check"] = {"centre_shift_mm": round(dc, 3), "radius_diff_mm": round(dr, 3), "edge_points": int(len(pts))}
                self.log(f"coating edge, projector-lit vs IR: centre shift {dc:.3f} mm, radius {dr:+.3f} mm" + ("  WARNING centre shift > 0.1 mm: the filter changes the image geometry" if dc > 0.1 else
                            "  (radius difference = the edge's different look under each lighting; harmless)" if abs(dr) > 0.1 else ""))
        return self.rim_image

    def rim_strips(self, n_strips: int = 4, band=(-25.0, 75.0), r_zoom: float = 2.5):
        """Geometry of the unwrapped rim view: the annulus ``band`` (camera px, relative to the
        coating edge) around the whole circumference, cut into ``n_strips`` strips. x = arc
        length at the coating radius (1 camera px per px), y = radius x ``r_zoom``."""
        c, r = self.coating if self.coating is not None else (self.cc, self.cr)
        span = 2 * np.pi / n_strips
        return {"c": np.asarray(c, float), "r": float(r), "band": tuple(band), "zoom": r_zoom, "n": n_strips, "span": span,
                "w": int(round(span * r)), "h": int(round((band[1] - band[0]) * r_zoom))}

    def _strip_polar(self, g, u, v):
        """Strip pixel (u, v) of the mosaic -> (theta, radius) about the coating centre."""
        k = int(v // g["h"])
        th = k * g["span"] + u / g["r"]
        rad = g["r"] + g["band"][0] + (v - k * g["h"]) / g["zoom"]
        return k, th, rad

    def rim_mosaic(self, n_strips: int = 4):
        """Unwrapped rim (projector lit) as stacked strips, contrast-stretched, with the coating
        edge (orange, straight), clicked points (red) and the fitted machined rim (green).
        Returns (mosaic RGB, geometry) for ``mosaic_to_camera``."""
        g = self.rim_strips(n_strips)
        img = np.asarray(self.rim_image, np.float32)
        c, r = g["c"], g["r"]
        uu, vv = np.meshgrid(np.arange(g["w"]), np.arange(g["h"]))
        rows = []
        for k in range(g["n"]):
            th = k * g["span"] + uu / r
            rad = r + g["band"][0] + vv / g["zoom"]
            strip = cv2.remap(img, (c[0] + rad * np.cos(th)).astype(np.float32), (c[1] + rad * np.sin(th)).astype(np.float32),
                              cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=0)
            lo, hi = np.percentile(strip, 1), np.percentile(strip, 99.5)
            z = cv2.cvtColor(((strip - lo) / max(hi - lo, 1) * 255).clip(0, 255).astype(np.uint8), cv2.COLOR_GRAY2RGB)
            y0 = int(round(-g["band"][0] * g["zoom"]))
            cv2.line(z, (0, y0), (g["w"] - 1, y0), (255, 160, 0), 1)
            if self.machined is not None:
                mc, mr = self.machined
                ths = k * g["span"] + np.arange(g["w"]) / r
                dv = c - mc  # radius of the machined circle along each ray from the coating centre
                b = np.cos(ths) * dv[0] + np.sin(ths) * dv[1]
                t = -b + np.sqrt(np.maximum(b * b - (dv @ dv - mr * mr), 0))
                ys = (t - r - g["band"][0]) * g["zoom"]
                cv2.polylines(z, [np.c_[np.arange(g["w"]), ys].astype(np.int32)], False, (0, 255, 0), 1, cv2.LINE_AA)
            for p in (self.machined_points if self.machined_points is not None else []):
                d = np.asarray(p, float) - c
                tp = np.arctan2(d[1], d[0]) % (2 * np.pi)
                if int(tp // g["span"]) != k:
                    continue
                u = (tp - k * g["span"]) * r
                v = (np.hypot(*d) - r - g["band"][0]) * g["zoom"]
                cv2.drawMarker(z, (int(u), int(v)), (255, 40, 40), cv2.MARKER_CROSS, 22, 2)
            a0 = np.degrees(k * g["span"])
            for a in range(int(np.ceil(a0 / 15) * 15), int(a0 + np.degrees(g["span"])), 15):
                x = int((np.radians(a) - k * g["span"]) * r)
                cv2.line(z, (x, 0), (x, 8), (0, 255, 255), 1)
                cv2.putText(z, f"{a}", (x + 3, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
            z[-2:] = (60, 60, 60)
            rows.append(z)
        return np.ascontiguousarray(np.vstack(rows)), g

    def mosaic_to_camera(self, u: float, v: float, g):
        """Click on the unwrapped rim mosaic -> camera px (None outside)."""
        if u < 0 or v < 0 or u >= g["w"] or v >= g["h"] * g["n"]:
            return None
        k, th, rad = self._strip_polar(g, u, v)
        return (g["c"][0] + rad * np.cos(th), g["c"][1] + rad * np.sin(th), k)

    def find_rim_marks(self, band=(-12.0, 80.0), min_weight: float = 600.0, group_px: float = 35.0, outlier_mm: float = 1.2):
        """Find the operator's rim marks (dark dots on the machined rim; the dot CENTRE marks
        the edge) in the projector-lit rim image: dark pixels in the annulus ``band`` (camera
        px outside the coating edge), holes/streaks inside a dot closed, fragments within
        ``group_px`` merged, darkness-weighted centroid per dot; dots off the best-fit circle by
        more than ``outlier_mm`` are dropped."""
        if self.rim_image is None:
            raise RuntimeError("no rim image")
        img = np.asarray(self.rim_image, np.float32)
        c, r = self.coating if self.coating is not None else (self.cc, self.cr)
        H, W = img.shape
        yy, xx = np.mgrid[0:H, 0:W]
        d = np.hypot(xx - c[0], yy - c[1])
        ring = (d > r + band[0]) & (d < r + band[1])
        # background as a function of radius (median over all angles): the rim is rotationally
        # symmetric (bright coating -> step -> clear band), so a dot straddling the step is
        # compared with the right background on both sides of it
        ri = np.round(d).astype(np.int32)
        rsel = ring.ravel()
        rb = ri.ravel()[rsel]
        vals = img.ravel()[rsel]
        order = np.argsort(rb, kind="stable")
        rb, vals = rb[order], vals[order]
        cuts = np.flatnonzero(np.diff(rb)) + 1
        med = {int(g[0]): float(np.median(v)) for g, v in zip(np.split(rb, cuts), np.split(vals, cuts))}
        lut = np.zeros(int(ri.max()) + 2, np.float32)
        for k, v in med.items():
            lut[k] = v
        bg = lut[np.clip(ri, 0, len(lut) - 1)]
        # x smooth per-angle gain: the off-axis projector makes one side of the rim dimmer;
        # median ratio in 10 deg bins (dots are ~2 deg wide, so they do not bias it)
        th = np.arctan2(yy - c[1], xx - c[0])
        nb = 36
        tb = ((th + np.pi) / (2 * np.pi) * nb).astype(np.int32) % nb
        ratio = (img / np.maximum(bg, 1.0)).ravel()[rsel]
        tbs = tb.ravel()[rsel]
        gain = np.array([np.median(ratio[tbs == k]) if np.any(tbs == k) else 1.0 for k in range(nb)])
        gain = np.convolve(np.r_[gain[-1], gain, gain[0]], [0.25, 0.5, 0.25], "valid")  # circular smoothing
        centres = (np.arange(nb) + 0.5) / nb * 2 * np.pi - np.pi
        g_px = np.interp(th.ravel(), np.r_[centres[-1] - 2 * np.pi, centres, centres[0] + 2 * np.pi], np.r_[gain[-1], gain, gain[0]]).reshape(th.shape)
        bg = bg * g_px
        dark = np.where(ring, np.clip(bg - img, 0, None), 0)
        thr = max(15.0, 0.12 * float(np.median(bg[ring])))
        mask = (dark > thr).astype(np.uint8)
        k = int(group_px) | 1
        grouped = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)))
        n, lab = cv2.connectedComponents(grouped)
        pts = []
        for i in range(1, n):
            sel = (lab == i) & (mask > 0)
            w = dark[sel]
            if w.sum() < min_weight:
                continue
            ys, xs = np.nonzero(sel)
            pts.append(((xs * w).sum() / w.sum(), (ys * w).sum() / w.sum()))
        P = np.array(pts, float).reshape(-1, 2)
        dropped = 0
        while len(P) >= 5:
            cc_, rr_ = L.fit_circle(P)
            res = np.abs(np.hypot(*(P - cc_).T) - rr_) * self.arena_mm / rr_
            if res.max() <= outlier_mm:
                break
            P = np.delete(P, int(np.argmax(res)), axis=0)
            dropped += 1
        self.log(f"rim marks: {len(P)} found" + (f" ({dropped} off-circle dropped)" if dropped else ""))
        return [tuple(p) for p in P]

    def set_machined_edge(self, points, tile_index=None) -> dict:
        """Fit the machined rim to points clicked on the operator's marker lines. It becomes the
        arena circle (arena_mm, centre); the coating circle is kept for the mask."""
        P = np.asarray(points, float)
        if len(P) < 4:
            raise RuntimeError("click at least 4 rim markers")
        ang = np.sort(np.degrees(np.arctan2(*(P - (self.coating[0] if self.coating else self.cc))[:, ::-1].T)) % 360)
        gap = float(np.max(np.diff(np.r_[ang, ang[0] + 360])))
        if gap > 200:
            raise RuntimeError(f"markers must be spread around the rim (largest gap between clicks {gap:.0f} deg > 200 deg)")
        c, r = L.fit_circle(P)
        resid = np.hypot(*(P - c).T) - r
        self.machined = (np.asarray(c, float), float(r))
        self.machined_points = P
        self.cc, self.cr = self.machined[0].copy(), self.machined[1]
        mmpp = self.arena_mm / r
        out = {"center": np.round(c, 2).tolist(), "radius_px": round(float(r), 2), "n_points": int(len(P)),
               "fit_rms_mm": float(np.sqrt(np.mean(resid**2)) * mmpp), "mm_per_px": mmpp}
        if self.coating is not None:
            out["coating_radius_mm"] = float(self.coating[1] * mmpp)
            out["coating_offset_mm"] = float(np.hypot(*(self.coating[0] - c)) * mmpp)
        self.report["machined_edge"] = out
        self.report["camera_arena_source"] = "machined rim (operator clicks on marker lines, projector lit)"
        self.log(f"machined rim: center {np.round(c, 1)}, r {r:.1f} px ({mmpp:.5f} mm/px), fit RMS {out['fit_rms_mm']:.3f} mm over {len(P)} points"
                 + (f"; coating edge at {out['coating_radius_mm']:.2f} mm, centre offset {out['coating_offset_mm']:.2f} mm" if self.coating else ""))
        return out
    def set_camera_circle(self, center, radius):
        """Set the camera arena circle ``cc``, ``cr`` (camera px in the ROI); ``coating``/``machined`` are untouched."""
        self.cc, self.cr = np.asarray(center, float), float(radius)

    # ------------------------------------------------------------------ registration
    def run_apriltag(self, attempts=10) -> np.ndarray:
        """Coarse homography ``H0`` (camera px -> projector px) from the AprilTag corners.

        Requires the calibration ROI; switches to :meth:`projector_mode` (backlight off,
        calibration exposure), projects :meth:`tag_image` and tries up to ``attempts`` captures.

        :raises RuntimeError: tag not detected.
        """
        self.require_roi("registration")
        self.projector_mode()
        tag = self.tag_image()
        self.rig.show(np.repeat(tag[..., None], 3, 2))
        proj_tag = L.detect_apriltag(tag)
        for a in range(attempts):
            img = self.rig.capture(0.5 if a == 0 else 0.2, 1).clip(0, 255).astype(np.uint8)
            cam_tag = L.detect_apriltag(L.preprocess(img))
            if cam_tag is not None:
                self.H0, _ = L.homography(cam_tag, proj_tag)
                self.log("AprilTag found")
                return self.H0
        raise RuntimeError("AprilTag not detected in the camera image (filters? exposure? focus?)")

    def detect_markers_auto(self, max_snap_px: float = 40) -> np.ndarray:
        """Find the legacy detail markers in the camera image automatically (legacy comparison only).

        Needs ``H0``. Projects black, then the unnumbered markers (:meth:`markers_image`, which
        sets ``proj_markers``), and assigns dot blobs ring by ring (inner first) to predictions
        of a homography refitted on what is matched so far. The match gate is the larger of
        ``max_snap_px`` and 0.35 × the smallest predicted marker spacing (camera px); each
        marker is then refined to the intensity-weighted centroid within 6 px. Sets and returns
        ``cam_markers`` (camera px). Does not change the backlight or exposure.

        :raises RuntimeError: too few dots visible, or a marker has no dot within the gate.
        """
        assert self.H0 is not None
        self.rig.show(self.blank())
        dark = self.rig.capture(0.4, 2)
        self.rig.show(self.markers_image(numbered=False))
        img = self.rig.capture(0.4, 2)
        d = np.clip(img - dark, 0, None)
        th = (d > max(15.0, 0.35 * np.percentile(d, 99.99))).astype(np.uint8)
        n, lab, stats, cents = cv2.connectedComponentsWithStats(th)
        blobs = cents[1:][(stats[1:, cv2.CC_STAT_AREA] >= 3) & (stats[1:, cv2.CC_STAT_AREA] < 5000)]
        if len(blobs) < len(self.proj_markers):
            raise RuntimeError(f"only {len(blobs)} projected dots visible, need {len(self.proj_markers)}")
        # Progressive matching, inner ring outward: predict each ring with a homography fitted to
        # everything matched so far (AprilTag corners initially), assign one-to-one, snap.
        from scipy.optimize import linear_sum_assignment

        cam = np.full_like(self.proj_markers, np.nan)
        H = self.H0
        n_rings = self.detail // 3 + 1
        used = np.zeros(len(blobs), bool)
        for ring in range(n_rings):
            idx = np.arange(ring * self.detail, (ring + 1) * self.detail)
            pred = L.apply_h(np.linalg.inv(H), self.proj_markers[idx])
            allpred = L.apply_h(np.linalg.inv(H), self.proj_markers)
            dd = np.linalg.norm(allpred[:, None] - allpred[None], axis=2)
            np.fill_diagonal(dd, np.inf)
            gate = max(max_snap_px, 0.35 * float(dd.min()))  # unambiguous: well below the dot spacing
            free = np.nonzero(~used)[0]
            cost = np.linalg.norm(pred[:, None] - blobs[free][None], axis=2)
            r, c = linear_sum_assignment(cost)
            if cost[r, c].max() > gate:
                bad = idx[r[np.argmax(cost[r, c])]]
                raise RuntimeError(f"marker {bad}: no dot within {gate:.0f}px of its predicted position")
            for ri, ci in zip(r, c):
                cam[idx[ri]] = blobs[free[ci]]
                used[free[ci]] = True
            done = ~np.isnan(cam[:, 0])
            if done.sum() >= 4:
                H, _ = L.homography(cam[done], self.proj_markers[done])
        for i in range(len(cam)):  # intensity-weighted centroid refinement
            x, y = cam[i]
            r = 6
            x0, x1, y0, y1 = int(x - r), int(x + r + 1), int(y - r), int(y + r + 1)
            patch = d[max(0, y0) : y1, max(0, x0) : x1]
            yy, xx = np.mgrid[max(0, y0) : y1, max(0, x0) : x1]
            wsum = patch.sum()
            if wsum > 0:
                cam[i] = np.array([(xx * patch).sum(), (yy * patch).sum()]) / wsum
        self.cam_markers = cam
        self.log(f"auto-detected {len(cam)} markers")
        return cam

    # ------------------------------------------------------------------ automatic projector arena
    def bootstrap_projector_circle(self) -> tuple:
        """Find the projector-space arena circle with no manual alignment: project an AprilTag
        in the middle of the projector, take the coarse camera->projector homography, and map
        the *physical* arena edge (camera circle from step 2) into projector pixels. Refined
        later from the full maps (``adopt_derived_projector_circle``)."""
        if self.cc is None:
            raise RuntimeError("camera arena circle unknown: do step 2 (physical edge) first")
        self.pc = np.array([self.P[0] / 2, self.P[1] / 2])
        self.pr = 0.3 * min(self.P)
        self.run_apriltag()
        th = np.linspace(0, 2 * np.pi, 120, endpoint=False)
        cc_, cr_ = self.coating if self.coating is not None else (self.cc, self.cr)  # patterns must land on the coating
        cam = np.c_[cc_[0] + cr_ * np.cos(th), cc_[1] + cr_ * np.sin(th)]
        c, r = L.fit_circle(L.apply_h(self.H0, cam))
        self.pc, self.pr = np.asarray(c, float), float(r)
        self.report["projector_arena_source"] = "auto: physical edge through AprilTag homography"
        self.marker_frac = 0.92
        self.log(f"projector arena (auto, from physical edge): center {self.pc.round(1)}, r {self.pr:.1f} px")
        return self.pc, self.pr

    def adopt_derived_projector_circle(self, max_rms_mm: float = 0.5):
        """After the maps exist: replace the projector circle by the physical edge mapped through
        the best map (it then matches the dish, not the operator's eye). Only done when that map
        passed the chessboard verification."""
        v = self.verification.get(self.method)
        if not v or v["rms_mm"] > max_rms_mm:
            self.log("derived projector arena not adopted: the chosen map did not pass verification")
            return None
        # the projector circle places calibration patterns, so it must be the COATING edge (the
        # bootstrap uses the coating too); the machined rim in projector px is kept as metadata
        d = self.projector_circle_from_camera(circle=self.coating)
        if d is None:
            return None
        if self.machined is not None:
            rim = self.projector_circle_from_camera(circle=self.machined)
            if rim is not None:
                self.report["projector_rim_circle"] = {"center": np.round(rim[0], 2).tolist(), "radius": round(rim[1], 2)}
        self.operator_projector_circle = (self.pc.copy(), self.pr)
        self.pc, self.pr = np.asarray(d[0], float), float(d[1])
        self.report["projector_arena_final"] = "derived from physical edge through the maps"
        return d

    # ------------------------------------------------------------------ dense registration
    def dense_dot_targets(self, spacing_mm: float = 5.0, r_max_mm: Optional[float] = None) -> np.ndarray:
        """Camera-space dot positions on concentric rings every ``spacing_mm`` with ~``spacing_mm``
        between neighbours on each ring (plus the centre), out to ``r_max_mm``."""
        s = self.cr / self.arena_mm
        cc_, cr_ = self.coating if self.coating is not None else (self.cc, self.cr)
        r_max = r_max_mm if r_max_mm is not None else cr_ / s - 0.5 * spacing_mm  # stay on the coating
        pts = [np.asarray(cc_, float)]
        for k, r in enumerate(np.arange(spacing_mm, r_max + 1e-6, spacing_mm)):
            n = max(6, int(round(2 * np.pi * r / spacing_mm)))
            th = np.linspace(0, 2 * np.pi, n, endpoint=False) + (k % 2) * np.pi / n
            pts.append(np.c_[cc_[0] + r * s * np.cos(th), cc_[1] + r * s * np.sin(th)])
        return np.vstack([p.reshape(-1, 2) for p in pts])

    @_blas_limited
    def run_dense_dots(self, spacing_mm: float = 5.0, dot_px: int = 3, require_edge_coverage: bool = True, max_edge_gap_deg: float = 10.0) -> dict:
        """Dense registration: ~650 projected dots over the whole arena (to 2.5 mm from the edge),
        each *measured* in the camera (legacy measured 18 and interpolated 198 along ellipses).
        Dots are placed through H_refined and matched to their predicted camera position, so no
        clicking and no ordering ambiguity; each is refined by an intensity-weighted centroid."""
        assert self.H_refined is not None and self.cc is not None
        self.require_roi("registration")
        self.projector_mode()
        cam_pred = self.dense_dot_targets(spacing_mm)
        proj = L.apply_h(self.H_refined, cam_pred)
        inside = (proj[:, 0] >= dot_px) & (proj[:, 1] >= dot_px) & (proj[:, 0] < self.P[0] - dot_px) & (proj[:, 1] < self.P[1] - dot_px)
        cam_pred, proj = cam_pred[inside], proj[inside]
        img = self.blank()
        sh = 4
        for q in proj:
            cv2.circle(img, (int(round(q[0] * (1 << sh))), int(round(q[1] * (1 << sh)))), dot_px << sh, (255, 255, 255), -1, cv2.LINE_AA, sh)
        self.rig.show(self.blank())
        dark = self.rig.capture(0.4, 4)
        self.rig.show(img)
        lit = self.rig.capture(0.4, 4)
        d = cv2.GaussianBlur(np.clip(lit - dark, 0, None).astype(np.float32), (0, 0), 1.0)
        gate = 0.3 * spacing_mm * self.cr / self.arena_mm  # px: well under the dot spacing
        win = int(np.ceil(0.25 * spacing_mm * self.cr / self.arena_mm))
        thr = max(10.0, 0.25 * np.percentile(d, 99.9))
        cam = np.full_like(cam_pred, np.nan)
        H, W = d.shape

        def locate(x, y):
            """Refine a dot near (x, y) by an iterated weighted centroid; None if the window has no dot."""
            for _ in range(3):  # re-centre the window on the dot, then centroid
                x0, x1 = int(max(0, x - win)), int(min(W, x + win + 1))
                y0, y1 = int(max(0, y - win)), int(min(H, y + win + 1))
                patch = d[y0:y1, x0:x1]
                if patch.size == 0 or patch.max() < thr:
                    return None
                wgt = np.clip(patch - 0.3 * patch.max(), 0, None)
                yy, xx = np.mgrid[y0:y1, x0:x1]
                x, y = (xx * wgt).sum() / wgt.sum(), (yy * wgt).sum() / wgt.sum()
            return x, y

        # Grow outward: predict each dot from H_refined corrected by a smooth fit to the dots
        # already measured (the homography alone drifts by >1 mm near the edge).
        from scipy.interpolate import RBFInterpolator

        rad = np.hypot(*(cam_pred - self.cc).T)
        corr = np.zeros_like(cam_pred)
        for it in range(6):
            self.status(f"Dense dots: locating (pass {it + 1}, {int(np.all(np.isfinite(cam), axis=1).sum())}/{len(cam)} found)",
                        np.all(np.isfinite(cam), axis=1).mean())
            todo = np.nonzero(~np.all(np.isfinite(cam), axis=1))[0]
            got = 0
            for i in todo:
                px, py = cam_pred[i] + corr[i]
                r = locate(px, py)
                if r is not None and np.hypot(r[0] - px, r[1] - py) < gate:
                    cam[i] = r
                    got += 1
            ok = np.all(np.isfinite(cam), axis=1)
            if got == 0 or ok.all() or ok.sum() < 10:
                break
            f = RBFInterpolator(cam_pred[ok], (cam - cam_pred)[ok], kernel="thin_plate_spline", smoothing=float(ok.sum()))
            corr = f(cam_pred)
        ok = np.all(np.isfinite(cam), axis=1)
        missing_r = rad[~ok] * self.arena_mm / self.cr
        candidate = (proj[ok], cam[ok])
        self.dense_image = (img, lit - dark)
        out = {"n_dots": int(len(proj)), "n_detected": int(ok.sum()), "spacing_mm": spacing_mm,
               "missing_radii_mm": np.round(np.sort(missing_r), 1).tolist()[:50],
               "max_radius_mm": float(np.max(np.hypot(*(cam[ok] - self.cc).T)) * self.arena_mm / self.cr) if ok.any() else 0.0}
        # Edge coverage: the map is only measured where dots were found; beyond the outermost
        # dots the thin-plate spline extrapolates (losing the outer 10 mm costs ~0.15 mm at the
        # rim). Require dots near the coating edge in every 30 deg sector.
        cc_, cr_ = self.coating if self.coating is not None else (self.cc, self.cr)
        mmpp = self.arena_mm / self.cr
        dc = cam[ok] - cc_
        ang = np.degrees(np.arctan2(dc[:, 1], dc[:, 0])) % 360
        rmm = np.hypot(*dc.T) * mmpp
        need = cr_ * mmpp - 4.0
        a_edge = np.sort(ang[rmm >= need])
        if len(a_edge):
            d_a = np.diff(np.r_[a_edge, a_edge[0] + 360])
            gaps = [[round(float(a_edge[i]), 1), round(float(d_a[i]), 1)] for i in np.flatnonzero(d_a > max_edge_gap_deg)]
        else:
            gaps = [[0.0, 360.0]]
        out["edge_gaps_deg"] = gaps  # [start angle, width] of every near-edge gap wider than max_edge_gap_deg
        self.report["dense"] = out
        self.log(f"dense registration: {out['n_detected']}/{out['n_dots']} dots measured (every {spacing_mm:g} mm, out to {out['max_radius_mm']:.1f} mm)")
        if ok.sum() < 0.8 * len(proj):
            self.log("WARNING many dense dots missing: glare / exposure / focus?")
        if gaps and require_edge_coverage:
            self.dense = None  # never build a map from an incompletely measured rim
            raise RuntimeError(f"dense dots missing near the coating edge (beyond {need:.1f} mm): gaps [start, width] deg {gaps} "
                               f"(> {max_edge_gap_deg:g} deg); glare / exposure / focus there - fix and re-run registration")
        self.dense = candidate
        return out

    def _dense_field(self, smoothing: float):
        """Thin-plate-spline residual field fitted to the dense dots; returns predict(q)."""
        from scipy.interpolate import RBFInterpolator

        drawn, cam = self.dense
        obs = L.apply_h(self.H_refined, cam)
        f = RBFInterpolator(drawn, obs - drawn, kernel="thin_plate_spline", smoothing=smoothing)
        return lambda q: q + f(q)

    @_blas_limited
    def fit_dense(self, smoothings=(0.0, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0, 300.0, 1000.0), folds: int = 5, _refit: bool = False) -> dict:
        """Choose the TPS smoothing by k-fold cross-validation (error on dots *not* used in the
        fit, in mm), then build the 'dense' map from all dots."""
        from scipy.interpolate import RBFInterpolator

        drawn, cam = self.dense
        obs = L.apply_h(self.H_refined, cam)
        res = obs - drawn
        rng = np.random.default_rng(0)
        fold = rng.integers(0, folds, len(drawn))
        Hi = np.linalg.inv(self.H_refined)
        mmpp = self.arena_mm / self.cr
        cv = {}
        for sm in smoothings:
            err = []
            for k in range(folds):
                tr, te = fold != k, fold == k
                f = RBFInterpolator(drawn[tr], res[tr], kernel="thin_plate_spline", smoothing=sm)
                pred_cam = L.apply_h(Hi, drawn[te] + f(drawn[te]))
                err.append(np.linalg.norm(pred_cam - cam[te], axis=1))
            e = np.concatenate(err)
            cv[sm] = float(np.sqrt(np.mean(e**2)) * mmpp)
        best = min(cv, key=cv.get)
        # Outliers (a mis-centred dot: glare, dust, a fly) would bend the spline locally:
        # reject dots whose held-out residual exceeds max(5 robust sigma, 0.05 mm), then refit.
        e_dot = np.zeros(len(drawn))
        for k in range(folds):
            tr, te = fold != k, fold == k
            fk = RBFInterpolator(drawn[tr], res[tr], kernel="thin_plate_spline", smoothing=best)
            e_dot[te] = np.linalg.norm(L.apply_h(Hi, drawn[te] + fk(drawn[te])) - cam[te], axis=1)
        sig = 1.4826 * np.median(np.abs(e_dot - np.median(e_dot)))
        bad = e_dot > max(5 * sig + np.median(e_dot), 0.05 / mmpp)
        if bad.any() and not _refit:
            self.log(f"dense map: {int(bad.sum())} outlier dot(s) rejected (held-out residual up to {e_dot.max() * mmpp:.3f} mm)")
            self.dense = (drawn[~bad], cam[~bad])
            self.report["dense_outliers"] = np.round(cam[bad], 1).tolist()
            return self.fit_dense(smoothings, folds, _refit=True)
        f = RBFInterpolator(drawn, res, kernel="thin_plate_spline", smoothing=best)
        w, h = self.P
        step = 4
        gy, gx = np.mgrid[0 : h + step : step, 0 : w + step : step].astype(np.float64)
        coarse = f(np.c_[gx.ravel(), gy.ravel()]).reshape(gy.shape + (2,)).astype(np.float32)
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        full = cv2.remap(coarse, xx / step, yy / step, cv2.INTER_LINEAR)
        m2 = np.dstack([xx, yy]) + full
        self.maps["dense"] = L.build_proj_to_cam(self.H_refined, self.P, self.C, "field", drawn_markers=m2)
        out = {"cv_rms_mm": cv[best], "smoothing": best, "cv_by_smoothing_mm": {str(k): round(v, 4) for k, v in cv.items()}, "n_dots": int(len(drawn))}
        self.report["dense_fit"] = out
        self.log(f"dense map: thin-plate spline (smoothing {best:g}), cross-validated error {cv[best]:.3f} mm on held-out dots")
        return out

    def status(self, label: str, frac: Optional[float] = None) -> None:
        """Report what a long operation is doing (shown in the wizard's busy dialog)."""
        if self.status_cb is not None:
            try:
                self.status_cb(str(label), None if frac is None else float(min(1.0, max(0.0, frac))))
            except Exception:
                pass

    def wait_for_cool_projector(self, stop: Optional[Callable[[], bool]] = None) -> float:
        """Register in the cool state experiments run in: if a bright full field was shown within
        ``cooldown_s``, show black until that much time has passed (count-down in the log)."""
        if self.last_bright_t is None or self.cooldown_s <= 0:
            return 0.0
        remaining = self.cooldown_s - (time.monotonic() - self.last_bright_t)
        if remaining <= 0:
            return 0.0
        self.show_white(0)
        self.log(f"projector cooling after bright fields: waiting {remaining:.0f} s before registration "
                 "(bright white grows/shifts the image ~0.1 mm; maps are made in the cool state experiments use)")
        t_end = time.monotonic() + remaining
        next_msg = time.monotonic() + 30
        next_status = 0.0
        while time.monotonic() < t_end:
            if stop is not None and stop():
                break
            if time.monotonic() >= next_status:
                left = t_end - time.monotonic()
                self.status(f"Projector cooling before registration: {left:.0f} s left (projector shows black)", 1.0 - left / remaining)
                next_status = time.monotonic() + 0.5
            time.sleep(0.25)
            if time.monotonic() >= next_msg:
                self.log(f"  cooling: {t_end - time.monotonic():.0f} s left")
                next_msg += 30
        self.report["cooldown_waited_s"] = round(float(remaining), 1)
        return remaining

    def _invalidate_maps(self) -> None:
        """Anything derived from a previous registration/map is stale: the save gate must never
        see an old verification result next to new data."""
        self.maps = {}
        self.verification = {}
        self.verify_detail = {}
        for k in ("verification_suite", "projector_arena_final", "dense_fit", "dense_outliers", "projector_rim_circle"):
            self.report.pop(k, None)
        for a in ("heldout_detail", "multiboard_detail", "radial_detail"):
            setattr(self, a, None)

    def register(self, legacy_markers: bool = False) -> dict:
        """Full automatic registration: projector arena estimate (AprilTag + physical coating
        edge) if not set yet, chessboard -> H_refined, dense dots. The legacy 18 markers only
        with ``legacy_markers`` (parity/comparison)."""
        self._invalidate_maps()
        self.dense = None
        self.cam_markers = self.proj_markers = None
        self.wait_for_cool_projector()
        self.status("Registration 1/3: projector arena (AprilTag + coating edge)", None)
        if self.report.get("projector_arena_source") != "manual":
            self.bootstrap_projector_circle()  # every run: the coating edge may have been re-measured
        else:
            self.run_apriltag()
        if legacy_markers:
            self.status("Registration: legacy 18 markers", None)
            self.markers_image()
            self.detect_markers_auto()
        self.status("Registration 2/3: chessboard", None)
        rms = self.run_chessboard()
        self.status("Registration 3/3: dense dots", None)
        dense = self.run_dense_dots()
        return {"H_refined_rms_proj_px": rms, **dense}

    def set_markers(self, cam_markers):
        """Set clicked legacy markers ``cam_markers`` (camera px, legacy index order) and recompute ``proj_markers``."""
        self.proj_markers = L.detail_markers(self.pc, self.marker_frac * self.pr, self.detail)
        self.cam_markers = np.asarray(cam_markers, float)

    def run_chessboard(self, attempts=10, ransac=False):
        """``H_refined`` (camera px -> projector px) from the legacy 20×20 chessboard.

        Projects the board inscribed in the projector arena circle; corners are found in the
        camera image warped by ``H0`` and mapped back to camera px. Least squares unless
        ``ransac``. Sets ``chess`` and ``report["H_refined_rms_proj_px"]``.

        :returns: RMS fit error in projector px.
        :raises RuntimeError: board not detected in ``attempts`` captures.
        """
        assert self.H0 is not None
        board, _ = L.chessboard_image(self.P, self.pc, self.pr, self.n_squares)
        self.rig.show(np.repeat(board[..., None], 3, 2))
        proj_c = L.find_chessboard(board, self.n_squares)
        for a in range(attempts):
            img = self.rig.capture(0.5 if a == 0 else 0.2, 1).clip(0, 255).astype(np.uint8)
            warped = cv2.warpPerspective(L.preprocess(img), self.H0, self.P)
            found = L.find_chessboard(warped, self.n_squares)
            if found is not None:
                found = L.align_corner_order(proj_c, found, self.n_squares)
                cam_c = L.apply_h(np.linalg.inv(self.H0), found)
                self.H_refined, rms = L.homography(cam_c, proj_c, ransac=ransac)
                self.report["H_refined_rms_proj_px"] = rms
                self.chess = (cam_c, proj_c)
                self.log(f"chessboard: {len(cam_c)} corners, H_refined RMS {rms:.2f} projector px")
                return rms
        raise RuntimeError("chessboard not detected")

    # ------------------------------------------------------------------ maps + verification
    @_blas_limited
    def build_maps(self, interpolation="cubic", legacy: bool = False):
        """The ``dense`` map (thin-plate spline through ~650 measured dots) is the calibration.
        The legacy maps (18 markers: 'distortion' and the residual 'homography') are built only
        with ``legacy=True`` or when no dense dots exist; they are kept for comparison/parity:
        on the real rig they are 2-4x less accurate and cover only ~30 % of projector pixels."""
        assert self.H_refined is not None
        self._invalidate_maps()
        if self.dense is not None and len(self.dense[0]) >= 30:
            self.fit_dense()
        if not (legacy or "dense" not in self.maps):
            return
        if self.cam_markers is None:
            if "dense" not in self.maps:
                raise RuntimeError("no dense dots and no legacy markers: run registration")
            return
        if self.proj_markers is None:
            self.proj_markers = L.detail_markers(self.pc, self.marker_frac * self.pr, self.detail)
        icam = L.interpolate_rings(self.cam_markers, self.detail)
        iproj = L.interpolate_rings(self.proj_markers, self.detail)
        obs = L.apply_h(self.H_refined, icam)
        self.H_pdc, _ = L.homography(obs, iproj)
        self.interp = (icam, iproj, obs)
        self.report["marker_residual_rms_proj_px"] = float(np.sqrt(np.mean(np.sum((obs - iproj) ** 2, axis=1))))
        self.maps["distortion"] = L.build_proj_to_cam(self.H_refined, self.P, self.C, "distortion", iproj, obs, interpolation=interpolation)
        self.maps["homography"] = L.build_proj_to_cam(self.H_refined, self.P, self.C, "homography", H_pdc=self.H_pdc)
        self.log(f"legacy maps built (marker residual {self.report['marker_residual_rms_proj_px']:.2f} projector px before correction)")

    def verify(self, squares: int = 12):
        """Centred chessboard check of every map in ``maps``; also picks ``method``.

        Switches to :meth:`projector_mode`, draws an anti-aliased ``squares``² board in camera
        space (inscribed in 0.9 × the arena circle), projects it through each map and compares
        detected and expected corners (px and mm). ``method`` becomes ``dense`` when it exists,
        else the map with the lowest RMS. Fills ``verification`` and ``verify_detail``.
        """
        assert self.cc is not None
        self.projector_mode()
        board, expect = L.camera_space_chessboard(self.C, self.cc, self.cr, squares)
        mmpp = self.arena_mm / self.cr
        for m, p2c in self.maps.items():
            self.rig.show(np.repeat(L.warp_to_projector(board, p2c)[..., None], 3, 2))
            img = self.rig.capture(0.5, 2).clip(0, 255).astype(np.uint8)
            found = L.find_chessboard(L.preprocess(img), squares)
            if found is None:
                self.verification[m] = None
                self.log(f"verification [{m}]: chessboard not found")
                continue
            found = L.align_corner_order(expect, found, squares)
            err = np.linalg.norm(found - expect, axis=1)
            self.verification[m] = {"rms_px": float(np.sqrt(np.mean(err**2))), "max_px": float(err.max()), "rms_mm": float(np.sqrt(np.mean(err**2)) * mmpp), "max_mm": float(err.max() * mmpp)}
            self.verify_detail[m] = (expect, found, img)
            v = self.verification[m]
            self.log(f"verification [{m}]: RMS {v['rms_mm']:.3f} mm, max {v['max_mm']:.3f} mm")
        ok = {m: v["rms_px"] for m, v in self.verification.items() if v and m in self.maps and "rms_px" in v}
        # dense is the calibration whenever it exists (the chessboard cannot rank maps below its
        # own ~0.02-0.06 mm floor); the chessboard is a check, not a selector
        self.method = "dense" if "dense" in self.maps else (min(ok, key=ok.get) if ok else next(iter(self.maps)))
        return self.verification

    def projector_circle_from_camera(self, method: Optional[str] = None, n: int = 180, circle=None):
        """Map a camera circle (default: the arena circle) into projector space by inverting the
        projector->camera map (nearest valid projector pixel) and fitting a circle."""
        from scipy.spatial import cKDTree

        p2c = self.maps[method or self.method]
        ok = p2c[..., 0] >= 0
        qy, qx = np.nonzero(ok)
        tree = cKDTree(p2c[ok])
        th = np.linspace(0, 2 * np.pi, n, endpoint=False)
        cc_, cr_ = circle if circle is not None else (self.cc, self.cr)
        cam_pts = np.c_[cc_[0] + cr_ * np.cos(th), cc_[1] + cr_ * np.sin(th)]
        dist, idx = tree.query(cam_pts)
        good = dist < 3.0  # camera px; points outside the calibrated region are skipped
        proj = np.c_[qx[idx], qy[idx]].astype(float)[good]
        if len(proj) < 10:
            return None
        c, r = L.fit_circle(proj)
        self.log(f"projector arena from camera circle: center {c.round(1)}, r {r:.1f} (operator-set: {self.pc.round(1)}, r {self.pr:.1f}; {good.sum()}/{n} points)")
        return c, float(r)

    def verification_image(self, method: str, scale: float = 20.0) -> Optional[np.ndarray]:
        """Camera image with expected (green) vs detected (red) corners; error vectors x``scale``."""
        if method not in self.verify_detail:
            return None
        expect, found, img = self.verify_detail[method]
        vis = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
        for e, f in zip(expect, found):
            cv2.circle(vis, tuple(int(v) for v in e), 5, (0, 255, 0), 2)
            tip = e + (f - e) * scale
            cv2.arrowedLine(vis, tuple(int(v) for v in e), tuple(int(v) for v in tip), (255, 60, 60), 3, tipLength=0.2)
        return vis

    # ------------------------------------------------------------------ radial grid check (legacy tester.py, now measured)
    def radial_rings(self, ring_mm: float = 5.0):
        """Rings of the radial check: concentric every ``ring_mm`` (about the arena centre) while
        they stay on the coating, then the coating edge itself (measured: its error is the
        projected-vs-physical boundary mismatch) and the machined rim (drawn only: it lies off
        the coating, on the operator's marker lines, for a visual check)."""
        s = self.cr / self.arena_mm
        cc_, cr_ = self.coating if self.coating is not None else (self.cc, self.cr)
        inner = (cr_ - np.hypot(*(np.asarray(cc_) - self.cc))) / s  # mm: coating's closest approach
        rings = [{"label": f"{k:g}", "center": np.asarray(self.cc, float), "r": k * s, "measure": True}
                 for k in np.arange(ring_mm, inner - 0.6 * ring_mm + 1e-6, ring_mm)]
        # A ring ON the coating edge is censored (an outward error moves it off the coating,
        # where it is invisible): measure a ring 1 mm inside the coating edge instead.
        rings.append({"label": "edge-1mm", "center": np.asarray(cc_, float), "r": float(cr_ - 1.0 * s), "measure": True})
        if self.machined is not None and abs(self.machined[1] - cr_) > 0.3 * s:
            rings.append({"label": "machined", "center": np.asarray(self.machined[0], float), "r": float(self.machined[1]), "measure": False})
        return rings, inner

    def radial_grid_camera(self, ring_mm: float = 5.0, spoke_deg: float = 30.0, width: int = 3) -> np.ndarray:
        """Radial mm grid in camera pixels: rings (``radial_rings``) and spokes every ``spoke_deg``
        from the arena centre to the coating edge."""
        w, h = self.C
        img = np.zeros((h, w), np.uint8)
        s = self.cr / self.arena_mm
        sh = 4  # sub-pixel drawing
        F = 1 << sh
        rings, inner = self.radial_rings(ring_mm)
        for rg in rings:
            cv2.circle(img, tuple(int(round(v * F)) for v in rg["center"]), int(round(rg["r"] * F)), 255, width, cv2.LINE_AA, sh)
        for a in np.deg2rad(np.arange(0, 360, spoke_deg)):
            r0, r1 = ring_mm * s * 0.5, inner * s
            p0 = (self.cc[0] + r0 * np.cos(a), self.cc[1] + r0 * np.sin(a))
            p1 = (self.cc[0] + r1 * np.cos(a), self.cc[1] + r1 * np.sin(a))
            cv2.line(img, tuple(int(round(v * F)) for v in p0), tuple(int(round(v * F)) for v in p1), 255, width, cv2.LINE_AA, sh)
        return img

    def radial_grid_check(self, method: Optional[str] = None, ring_mm: float = 5.0, spoke_deg: float = 30.0,
                          ray_step_deg: float = 2.0, with_arena: bool = True, tol_rms_mm: float = 0.15, tol_p95_mm: float = 0.3,
                          tol_edge_mm: float = 0.15) -> dict:
        """Project a radial mm grid *through the calibration* and measure, across the whole
        arena out to the boundary, where every ring and spoke actually lands:

        * radial error of each ring along rays every ``ray_step_deg`` (ring k should sit at
          k * ring_mm from the arena centre),
        * tangential error of each spoke on circles between the rings,
        * a ring drawn on the coating edge (IR), so its error is the projected-vs-physical
          boundary mismatch; the machined rim is drawn too (not measured: off the coating).

        With ``with_arena`` the IR-backlit arena is captured too (legacy tester overlay) for a
        visual check of the projection against the real dish."""
        m = method or self.method
        p2c = self.maps[m]
        mmpp = self.arena_mm / self.cr
        base = self.projector_mode()
        self.rig.set_backlight(False)
        grid = self.radial_grid_camera(ring_mm, spoke_deg)
        self.rig.show(np.zeros((self.P[1], self.P[0], 3), np.uint8))
        dark = self.rig.capture(0.5, 4)
        self.rig.show(np.repeat(L.warp_to_projector(grid, p2c)[..., None], 3, 2))
        lit = np.clip(self.rig.capture(0.5, 6) - dark, 0, None)
        arena = None
        if with_arena:
            self.rig.show(np.zeros((self.P[1], self.P[0], 3), np.uint8))
            if self.rig.set_backlight(True):
                self.use_experiment_exposure()
                arena = self.rig.capture(0.8, 4)
                self.rig.set_backlight(False)
            self.rig.set_exposure(base)
        d = cv2.GaussianBlur(lit.astype(np.float32), (0, 0), 1.0)
        rings, inner = self.radial_rings(ring_mm)
        meas = [i for i, rg in enumerate(rings) if rg["measure"]]
        spokes = np.deg2rad(np.arange(0, 360, spoke_deg))
        s = self.cr / self.arena_mm
        half = 0.4 * ring_mm * s  # search window (px) around each expected ring
        r_end = max(rg["r"] + np.hypot(*(rg["center"] - self.cc)) for rg in rings) + half
        rad = []  # (ring index, theta, err_mm, x, y, r_found)
        for th in np.deg2rad(np.arange(0, 360, ray_step_deg)):
            if np.min(np.abs(np.angle(np.exp(1j * (spokes - th))))) < np.deg2rad(4):
                continue  # skip rays on top of a spoke
            u = np.array([np.cos(th), np.sin(th)])
            rr = np.arange(0.5 * ring_mm * s, r_end, 0.25)
            xs, ys = self.cc[0] + rr * u[0], self.cc[1] + rr * u[1]
            prof = cv2.remap(d, xs.astype(np.float32)[None], ys.astype(np.float32)[None], cv2.INTER_LINEAR)[0]
            along = []
            for rg in rings:  # where each drawn ring crosses this ray: |cc + t u - c| = r
                dv = self.cc - rg["center"]
                b = float(u @ dv)
                along.append(-b + np.sqrt(max(b * b - (dv @ dv - rg["r"] ** 2), 0.0)))
            for i in meas:
                rg = rings[i]
                rp = along[i]
                # never let the window reach another drawn ring (e.g. the unmeasured rim ring)
                others = [abs(along[j] - rp) for j in range(len(rings)) if j != i]
                hw = min(half, 0.45 * min(others)) if others else half
                sel = np.abs(rr - rp) <= hw
                if sel.sum() < 5:
                    continue
                v = prof[sel]
                v = v - np.percentile(v, 20)
                if v.max() < 15:
                    continue
                pk = np.argmax(v)
                wsel = (np.abs(np.arange(len(v)) - pk) <= 12) & (v > 0.3 * v.max())
                r_found = float((rr[sel][wsel] * v[wsel]).sum() / v[wsel].sum())
                rad.append((i, th, (r_found - rp) * mmpp, self.cc[0] + rp * u[0], self.cc[1] + rp * u[1], r_found))
        tan = []  # (radius_mm, spoke, err_mm)
        conc = [rings[i]["r"] / s for i in meas if rings[i]["label"] not in ("edge-1mm", "machined")]
        for rk in np.asarray(conc[:-1]) + ring_mm / 2 if len(conc) > 1 else []:
            rp = rk * s
            for sp in spokes:
                dphi = np.linspace(-0.4, 0.4, 801) * np.deg2rad(spoke_deg)
                xs, ys = self.cc[0] + rp * np.cos(sp + dphi), self.cc[1] + rp * np.sin(sp + dphi)
                v = cv2.remap(d, xs.astype(np.float32)[None], ys.astype(np.float32)[None], cv2.INTER_LINEAR)[0]
                v = v - np.percentile(v, 20)
                if v.max() < 15:
                    continue
                w_ = v > 0.3 * v.max()
                phi = float((dphi[w_] * v[w_]).sum() / v[w_].sum())
                tan.append((rk, sp, rp * phi * mmpp))
        if not rad:
            return {"pass": False, "message": "radial grid not visible (filters / exposure?)"}
        R = np.array(rad)
        T = np.array(tan) if tan else np.zeros((0, 3))
        allerr = np.abs(np.r_[R[:, 2], T[:, 2]])
        ci = next(i for i, rg in enumerate(rings) if rg["label"] == "edge-1mm")
        edge = R[R[:, 0] == ci]
        per_ring = {rings[i]["label"]: float(np.sqrt(np.mean(R[R[:, 0] == i, 2] ** 2))) for i in meas if (R[:, 0] == i).any()}
        out = {
            "method": m,
            "n_ring_samples": int(len(R)), "n_spoke_samples": int(len(T)),
            "radial_rms_mm": float(np.sqrt(np.mean(R[:, 2] ** 2))), "radial_bias_mm": float(np.mean(R[:, 2])),
            "tangential_rms_mm": float(np.sqrt(np.mean(T[:, 2] ** 2))) if len(T) else None,
            "p95_mm": float(np.percentile(allerr, 95)), "max_mm": float(allerr.max()),
            "boundary_rms_mm": float(np.sqrt(np.mean(edge[:, 2] ** 2))) if len(edge) else None,
            "boundary_mean_mm": float(np.mean(edge[:, 2])) if len(edge) else None,
            "per_ring_rms_mm": per_ring,
        }
        rms_all = float(np.sqrt(np.mean(allerr**2)))
        out["rms_mm"] = rms_all
        edge_ok = len(edge) >= 30 and abs(out["boundary_mean_mm"]) <= tol_edge_mm
        out["edge_ring_ok"] = bool(edge_ok)
        out["pass"] = bool(rms_all <= tol_rms_mm and out["p95_mm"] <= tol_p95_mm and edge_ok)
        out["message"] = (f"radial grid: RMS {rms_all:.3f} mm (rings {out['radial_rms_mm']:.3f}, spokes {out['tangential_rms_mm'] or 0:.3f}), "
                          f"p95 {out['p95_mm']:.3f} mm, ring 1 mm inside the coating edge "
                          + (f"{out['boundary_mean_mm']:+.3f} mm (n={len(edge)})" if len(edge) else "NOT MEASURED (lines too faint: projector focus / exposure?)") + "; "
                          f"{len(R) + len(T)} samples")
        self.radial_detail = (grid, lit, arena, R, T)
        self.verification[f"radial_{m}"] = {k: v for k, v in out.items() if k != "per_ring_rms_mm"}
        self.log(out["message"])
        return out

    def radial_grid_image(self, scale: float = 20.0) -> Optional[np.ndarray]:
        """Legacy-tester style overlay: IR arena (grey) + projected grid as captured (magenta) +
        intended grid (green, thin) + measured ring errors as arrows (x ``scale``)."""
        if getattr(self, "radial_detail", None) is None:
            return None
        grid, lit, arena, R, T = self.radial_detail
        base = arena if arena is not None else np.zeros_like(lit)
        base = np.clip(base, 0, 255)
        litn = np.clip(lit * (255.0 / max(np.percentile(lit, 99.5), 1.0)), 0, 255)
        vis = np.stack([base * 0.6 + litn * 0.7, base * 0.6, base * 0.6 + litn * 0.7], -1)
        thin = cv2.erode(grid, np.ones((2, 2), np.uint8)) > 128
        vis[thin] = (0, 255, 0)
        vis = np.clip(vis, 0, 255).astype(np.uint8)
        for rk, th, e, x, y, _ in R[::3]:  # ~1 arrow per 6 degrees per ring
            u = np.array([np.cos(th), np.sin(th)])
            tip = np.array([x, y]) + u * (e / (self.arena_mm / self.cr)) * scale
            col = (255, 255, 0) if abs(e) < 0.3 else (255, 60, 60)
            cv2.arrowedLine(vis, (int(x), int(y)), (int(tip[0]), int(tip[1])), col, 2, tipLength=0.3)
        return np.ascontiguousarray(vis)

    # ------------------------------------------------------------------ independent verification
    def _project_camera_pattern(self, img_cam: np.ndarray, p2c: np.ndarray, n: int = 6):
        """Show a camera-space pattern through ``p2c`` exactly as the renderer would, return the
        dark-subtracted capture (projector mode)."""
        self.projector_mode()
        self.rig.show(np.zeros((self.P[1], self.P[0], 3), np.uint8))
        dark = self.rig.capture(0.4, 4)
        self.rig.show(np.repeat(L.warp_to_projector(img_cam, p2c)[..., None], 3, 2))
        return np.clip(self.rig.capture(0.5, n) - dark, 0, None)

    def heldout_check(self, method: Optional[str] = None, spacing_mm: float = 5.0, dot_mm: float = 0.6,
                      tol_rms_mm: float = 0.1, tol_p95_mm: float = 0.2, tol_max_mm: float = 0.3) -> dict:
        """Independent accuracy map: a dot lattice offset by half a spacing (radially and
        angularly) from the fitted dots, out to 1 mm inside the coating edge, drawn in CAMERA
        space and projected through the map (the runtime path). Each dot's measured centroid vs
        where it was meant to be = the error a stimulus has there. Never used in any fit."""
        m = method or self.method
        p2c = self.maps[m]
        s = self.cr / self.arena_mm
        mmpp = 1 / s
        cc_, cr_ = self.coating if self.coating is not None else (self.cc, self.cr)
        r_max = cr_ / s - 1.0 - dot_mm
        tg = []
        radii = list(np.arange(spacing_mm / 2, r_max + 1e-6, spacing_mm))
        if r_max - radii[-1] > 0.4 * spacing_mm:
            radii.append(r_max)  # always test right up to the edge of the usable area
        tree = None
        if self.dense is not None:
            from scipy.spatial import cKDTree

            tree = cKDTree(self.dense[1])
        for k, r in enumerate(radii):
            n = max(6, int(round(2 * np.pi * r / spacing_mm)))
            phases = [(0.5 + 0.25 * (k % 2))] if tree is None else np.linspace(0, 1, 16, endpoint=False)
            best, best_d = None, -1.0
            for ph in phases:  # choose the angular phase that keeps the ring farthest from fitted dots
                th = np.linspace(0, 2 * np.pi, n, endpoint=False) + ph * 2 * np.pi / n
                ring = np.c_[cc_[0] + r * s * np.cos(th), cc_[1] + r * s * np.sin(th)]
                dmin = float(np.min(tree.query(ring)[0])) if tree is not None else 0.0
                if dmin > best_d:
                    best, best_d = ring, dmin
            tg.append(best)
        tg = np.vstack(tg)
        if self.dense is not None:  # keep only targets >= 1.5 mm from every fitted dot (truly held out)
            from scipy.spatial import cKDTree

            dmin, _ = cKDTree(self.dense[1]).query(tg)
            tg = tg[dmin * mmpp >= 1.5]
        w, h = self.C
        F = 16
        img = np.zeros((h, w), np.uint8)
        for x, y in tg:
            cv2.circle(img, (int(round(x * F)), int(round(y * F))), int(round(dot_mm * s * F)), 255, -1, cv2.LINE_AA, 4)
        lit = self._project_camera_pattern(img, p2c)
        d = cv2.GaussianBlur(lit.astype(np.float32), (0, 0), 1.0)
        win = int(np.ceil(1.6 * dot_mm * s)) + 2
        thr = max(10.0, 0.25 * np.percentile(d, 99.9))
        found = np.full_like(tg, np.nan)
        H, W = d.shape
        for i, (x, y) in enumerate(tg):
            px, py = x, y
            for _ in range(3):
                x0, x1, y0, y1 = int(max(0, px - win)), int(min(W, px + win + 1)), int(max(0, py - win)), int(min(H, py + win + 1))
                patch = d[y0:y1, x0:x1]
                if patch.size == 0 or patch.max() < thr:
                    px = np.nan
                    break
                wgt = np.clip(patch - 0.3 * patch.max(), 0, None)
                yy, xx = np.mgrid[y0:y1, x0:x1]
                px, py = (xx * wgt).sum() / wgt.sum(), (yy * wgt).sum() / wgt.sum()
            if np.isfinite(px) and np.hypot(px - x, py - y) < 0.45 * spacing_mm * s:
                found[i] = (px, py)
        ok = np.all(np.isfinite(found), axis=1)  # a dot not found near its target is a FAILURE, not an exclusion
        if ok.sum() < 10:
            return {"pass": False, "message": "held-out lattice not visible (filters / exposure?)"}
        e = (found[ok] - tg[ok]) * mmpp
        en = np.hypot(*e.T)
        rr = np.hypot(*(tg[ok] - cc_).T) * mmpp
        bands = {}
        for lo in range(0, int(r_max) + 10, 10):
            sel = (rr >= lo) & (rr < lo + 10)
            if sel.any():
                bands[f"{lo}-{lo + 10}"] = round(float(np.sqrt(np.mean(en[sel] ** 2))), 4)
        worst = int(np.argmax(en))
        wv = (tg[ok][worst] - cc_) * mmpp
        # what kind of error is it? similarity fit (shift, scale, rotation) about the arena centre
        # + what is left: drift of the projector (heat, focus) shows up as scale/rotation/shift,
        # a bad map as a large remainder
        P = (tg[ok] - cc_) * mmpp
        A = np.zeros((2 * len(P), 4))
        A[0::2] = np.c_[np.ones(len(P)), np.zeros(len(P)), P[:, 0], -P[:, 1]]
        A[1::2] = np.c_[np.zeros(len(P)), np.ones(len(P)), P[:, 1], P[:, 0]]
        sol, *_ = np.linalg.lstsq(A, e.reshape(-1), rcond=None)
        resid = (e.reshape(-1) - A @ sol).reshape(-1, 2)
        decomposition = {"shift_mm": [round(float(sol[0]), 4), round(float(sol[1]), 4)], "scale_ppm": round(float(sol[2]) * 1e6, 1),
                         "rotation_mrad": round(float(sol[3]) * 1e3, 3),
                         "scale_at_rim_mm": round(float(sol[2]) * 72, 4), "rotation_at_rim_mm": round(float(sol[3]) * 72, 4),
                         "residual_rms_mm": round(float(np.sqrt(np.mean(np.sum(resid**2, 1)))), 4)}
        out = {"method": m, "n": int(ok.sum()), "n_targets": int(len(tg)), "n_missing": int((~ok).sum()), "rms_mm": float(np.sqrt(np.mean(en**2))),
               "decomposition": decomposition,
               "worst_at_mm": [round(float(wv[0]), 1), round(float(wv[1]), 1)],
               "p95_mm": float(np.percentile(en, 95)), "max_mm": float(en.max()), "mean_vector_mm": np.round(e.mean(0), 4).tolist(),
               "outer_radius_mm": float(rr.max()), "rms_by_radius_mm": bands}
        # a fly or a dust speck can spoil a dot or two: allow <= 1 % of dots missing or over the max
        # gate (reported), but not more
        over = en > tol_max_mm
        out["n_over_max"] = int(over.sum())
        if over.any():
            out["over_max_at_mm"] = [[round(float(v[0]), 1), round(float(v[1]), 1)] for v in (tg[ok][over] - cc_) * mmpp][:10]
        out["pass"] = bool(out["rms_mm"] <= tol_rms_mm and out["p95_mm"] <= tol_p95_mm
                           and out["n_missing"] + out["n_over_max"] <= max(1, int(0.01 * len(tg))))
        out["message"] = (f"held-out lattice: RMS {out['rms_mm']:.3f} mm, p95 {out['p95_mm']:.3f}, max {out['max_mm']:.3f} mm at "
                          f"({out['worst_at_mm'][0]:+.1f}, {out['worst_at_mm'][1]:+.1f}) mm ({out['n']}/{len(tg)} dots, {out['n_missing']} missing, "
                          f"out to {out['outer_radius_mm']:.1f} mm); of which shift {decomposition['shift_mm']} mm, scale "
                          f"{decomposition['scale_at_rim_mm']:+.3f} mm at the rim, rotation {decomposition['rotation_at_rim_mm']:+.3f} mm at the rim, "
                          f"remainder {decomposition['residual_rms_mm']:.3f} mm")
        self.heldout_detail = (tg[ok], found[ok], lit)
        self.verification[f"heldout_{m}"] = {k: v for k, v in out.items() if k != "rms_by_radius_mm"}
        self.log(out["message"])
        return out

    def stability_test(self, duration_s: float = 1200.0, interval_s: float = 30.0, load: str = "white",
                       stop: Optional[Callable[[], bool]] = None, progress=None, out_csv: Optional[str] = None) -> list:
        """Projection stability against a FIXED map: repeat the held-out lattice every
        ``interval_s`` for ``duration_s`` and log RMS and its shift / scale / rotation / remainder.
        Between checks the projector shows ``load`` ('white' = full white, the heat load of the
        calibration's own white-field steps; 'dark'; 'none' = leave the lattice up), so warm-up and
        content-dependent drift become visible. Rows are appended to ``out_csv`` as they come."""
        import csv
        import time as _t

        # load: "white"/"dark"/"white50"/"blue"/... for the whole run, or a sequence
        # [(load, seconds), ...] (e.g. a brightness sweep); every row records the load shown
        if isinstance(load, str):
            seq = [(load, float(duration_s))]
        else:
            seq = [(str(n), float(d)) for n, d in load]
            duration_s = sum(d for _, d in seq)
        bounds = np.cumsum([d for _, d in seq])

        def load_at(t):
            """The load shown at time ``t`` (s) in the load sequence."""
            return seq[min(int(np.searchsorted(bounds, t, side="right")), len(seq) - 1)][0]

        rows = []
        t0 = _t.monotonic()
        logs = self.store.logs_dir() if self.store is not None else os.path.join("calibrations", "logs")
        out_csv = out_csv or os.path.join(logs, datetime.datetime.now().strftime("stability_%Y%m%d_%H%M%S.csv"))
        os.makedirs(os.path.dirname(os.path.abspath(out_csv)), exist_ok=True)
        fields = ["t_s", "load", "rms_mm", "p95_mm", "max_mm", "shift_x_mm", "shift_y_mm", "scale_at_rim_mm", "rotation_at_rim_mm", "remainder_mm", "missing"]
        with open(out_csv, "w", newline="") as fh:
            wr = csv.writer(fh)
            wr.writerow(fields)
            k = 0
            while True:
                t = _t.monotonic() - t0
                if t > duration_s or (stop is not None and stop()):
                    break
                r = self.heldout_check()
                d = r.get("decomposition", {})
                cur = load_at(t)
                row = [round(t, 1), cur, r.get("rms_mm"), r.get("p95_mm"), r.get("max_mm"), *(d.get("shift_mm") or [None, None]),
                       d.get("scale_at_rim_mm"), d.get("rotation_at_rim_mm"), d.get("residual_rms_mm"), r.get("n_missing")]
                wr.writerow(row)
                fh.flush()
                rows.append(dict(zip(fields, row)))
                if progress:
                    progress(f"stability {t / 60:.1f} min", min(1.0, t / duration_s))
                k += 1
                self.rig.show(self.load_image(load_at(_t.monotonic() - t0)))
                t_next = t0 + k * interval_s
                while _t.monotonic() < t_next:
                    if stop is not None and stop():
                        break
                    _t.sleep(0.2)
        self.log(f"stability test: {len(rows)} checks over {(rows[-1]['t_s'] if rows else 0) / 60:.1f} min -> {out_csv}")
        self.stability = rows
        return rows

    def load_image(self, name: str) -> np.ndarray:
        """Full projector field for a stability load: 'dark', 'white', 'white25' (25 % grey),
        'blue', 'red', 'green', 'magenta', optionally with a percentage ('blue50')."""
        import re as _re

        m = _re.fullmatch(r"([a-z]+)(\d+)?", name.strip().lower())
        if not m:
            raise ValueError(f"unknown load {name!r}")
        base, pct = m.group(1), m.group(2)
        lv = (int(pct) if pct else 100) / 100.0
        col = {"dark": (0, 0, 0), "black": (0, 0, 0), "white": (1, 1, 1), "red": (1, 0, 0), "green": (0, 1, 0), "blue": (0, 0, 1),
               "magenta": (1, 0, 1), "cyan": (0, 1, 1), "yellow": (1, 1, 0)}.get(base)
        if col is None:
            raise ValueError(f"unknown load {name!r}")
        img = np.zeros((self.P[1], self.P[0], 3), np.uint8)
        img[:] = np.round(np.array(col) * lv * 255).astype(np.uint8)
        return img

    def heldout_image(self, scale: float = 50.0) -> Optional[np.ndarray]:
        """Captured lattice with error vectors (x ``scale``): yellow < 0.05 mm, red above."""
        if getattr(self, "heldout_detail", None) is None:
            return None
        tg, found, lit = self.heldout_detail
        v = np.clip(lit * (255.0 / max(np.percentile(lit, 99.5), 1.0)), 0, 255).astype(np.uint8)
        vis = cv2.cvtColor(v, cv2.COLOR_GRAY2RGB)
        mmpp = self.arena_mm / self.cr
        for t, f in zip(tg, found):
            err = np.hypot(*(f - t)) * mmpp
            tip = t + (f - t) * scale
            cv2.arrowedLine(vis, tuple(int(c) for c in t), tuple(int(c) for c in tip), (255, 255, 0) if err < 0.05 else (255, 60, 60), 2, tipLength=0.3)
        return vis

    def multiboard_check(self, method: Optional[str] = None, tol_rms_mm: float = 0.15, tol_max_mm: float = 0.3) -> dict:
        """Chessboards at several scales and positions, centre to the coating edge, drawn
        anti-aliased in camera space with exact corners and projected through the map; each
        board is detected in its own crop. Corner features are independent of the dot
        centroids used for fitting (floor ~0.02-0.06 mm, so a check, not a fit)."""
        m = method or self.method
        p2c = self.maps[m]
        s = self.cr / self.arena_mm
        mmpp = 1 / s
        cc_, cr_ = self.coating if self.coating is not None else (self.cc, self.cr)
        edge_mm = cr_ / s
        # (x_mm, y_mm, n_squares, square_mm) relative to the coating centre; boards + borders
        # never touch: centre +-20 mm, middle ring 30-54 mm, outer ring edge-15.5 .. edge-3.5 mm
        boards = [(0.0, 0.0, 6, 5.0)]
        for k in range(6):
            a = 2 * np.pi * k / 6 + np.pi / 6
            boards.append((42 * np.cos(a), 42 * np.sin(a), 6, 3.0))
        r_out = edge_mm - 9.5
        for k in range(12):
            a = 2 * np.pi * k / 12
            boards.append((r_out * np.cos(a), r_out * np.sin(a), 4, 2.0))
        w, h = self.C
        img = np.zeros((h, w), np.uint8)
        expect = []
        for bx, by, n, sq in boards:
            sqp = sq * s
            x0, y0 = cc_[0] + bx * s - n * sqp / 2, cc_[1] + by * s - n * sqp / 2
            img, ex = L.aa_chessboard((w, h), x0, y0, sqp, n, border=1.0, img=img)
            expect.append((ex, x0, y0, n, sqp))
        lit = self._project_camera_pattern(img, p2c)
        g = np.clip(lit * (255.0 / max(np.percentile(lit, 99.5), 1.0)), 0, 255).astype(np.uint8)
        per, errs, found_all = [], [], []
        for (bx, by, n, sq), (ex, x0, y0, nn, sqp) in zip(boards, expect):
            pad = 1.6 * sqp
            X0, Y0 = int(max(0, x0 - pad)), int(max(0, y0 - pad))
            X1, Y1 = int(min(w, x0 + n * sqp + pad)), int(min(h, y0 + n * sqp + pad))
            crop = g[Y0:Y1, X0:X1]
            ok, c = cv2.findChessboardCorners(crop, (n - 1, n - 1), cv2.CALIB_CB_ADAPTIVE_THRESH)
            if not ok:
                per.append({"x_mm": round(bx, 1), "y_mm": round(by, 1), "squares": n, "found": False})
                continue
            c = cv2.cornerSubPix(crop, c, (max(3, int(sqp / 3)), max(3, int(sqp / 3))), (-1, -1),
                                 (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 50, 0.001)).reshape(-1, 2) + (X0, Y0)
            c = L.align_corner_order(ex, c, n)
            e = np.linalg.norm(c - ex, axis=1) * mmpp
            if np.median(e) > 0.5 * sq:  # grid matched one square off (defocus): a detection failure, not a map error
                per.append({"x_mm": round(bx, 1), "y_mm": round(by, 1), "squares": n, "found": False, "mismatched": True})
                continue
            errs.append(e)
            found_all.append((ex, c))
            per.append({"x_mm": round(bx, 1), "y_mm": round(by, 1), "squares": n, "square_mm": sq, "found": True,
                        "rms_mm": round(float(np.sqrt(np.mean(e**2))), 4), "max_mm": round(float(e.max()), 4)})
        if not errs:
            return {"pass": False, "message": "no chessboard detected", "boards": per}
        E = np.concatenate(errs)
        nf = sum(p["found"] for p in per)
        out = {"method": m, "boards_found": nf, "boards": per, "rms_mm": float(np.sqrt(np.mean(E**2))),
               "p95_mm": float(np.percentile(E, 95)), "max_mm": float(E.max()), "n_corners": int(len(E))}
        # small boards (2 mm squares) pick up defocus bias of a few 0.1 mm: gate per-board medians,
        # not the single worst corner (the held-out lattice is the pass/fail map check)
        worst_board = max(float(np.median(e)) for e in errs)
        out["worst_board_median_mm"] = worst_board
        out["pass"] = bool(out["rms_mm"] <= tol_rms_mm and worst_board <= tol_max_mm and nf >= len(boards) - 1)
        out["message"] = (f"multi-scale chessboards: {nf}/{len(boards)} boards, {len(E)} corners, RMS {out['rms_mm']:.3f} mm, "
                          f"p95 {out['p95_mm']:.3f}, max {out['max_mm']:.3f} mm")
        self.multiboard_detail = (found_all, lit)
        self.verification[f"multiboard_{m}"] = {k: v for k, v in out.items() if k != "boards"}
        self.log(out["message"])
        return out

    def multiboard_image(self, scale: float = 50.0) -> Optional[np.ndarray]:
        """Display image of the last multi-scale chessboard check, or None if it was not run.

        Error vectors magnified ``scale``×: green below 0.05 mm, red otherwise. Computes only.
        """
        if getattr(self, "multiboard_detail", None) is None:
            return None
        found_all, lit = self.multiboard_detail
        v = np.clip(lit * (255.0 / max(np.percentile(lit, 99.5), 1.0)), 0, 255).astype(np.uint8)
        vis = cv2.cvtColor(v, cv2.COLOR_GRAY2RGB)
        mmpp = self.arena_mm / self.cr
        for ex, c in found_all:
            for t, f in zip(ex, c):
                err = np.hypot(*(f - t)) * mmpp
                tip = t + (f - t) * scale
                cv2.arrowedLine(vis, tuple(int(q) for q in t), tuple(int(q) for q in tip), (0, 255, 0) if err < 0.05 else (255, 60, 60), 2, tipLength=0.3)
        return vis

    def verify_all(self) -> dict:
        """Verification suite for the chosen map: held-out dot lattice (pass/fail: complete error
        map to 1 mm inside the coating edge), radial grid (independent line features + visual
        overlay on the IR arena), multi-scale chessboards (corner features, centre to edge) and
        the centred chessboard."""
        out = {"chessboard": self.verification.get(self.method), "heldout": self.heldout_check(),
               "radial": self.radial_grid_check(), "multiboard": self.multiboard_check()}
        # pass/fail = the map everywhere (held-out lattice) + the edge ring / line features (radial).
        # The chessboards are a secondary check: small boards pick up defocus bias in corner
        # detection that is not map error, so they warn instead of failing.
        out["pass"] = bool(out["heldout"].get("pass") and out["radial"].get("pass"))
        if not out["multiboard"].get("pass"):
            self.log("WARNING multi-scale chessboards outside tolerance (map passed): check projector focus")
        self.report["verification_suite"] = {k: ({kk: vv for kk, vv in v.items() if kk not in ("boards", "per_ring_rms_mm")} if isinstance(v, dict) else v)
                                             for k, v in out.items()}
        return out

    # ------------------------------------------------------------------ uniformity
    def glare_capture(self, label: str) -> None:
        """White field (projector-space profile) at the current camera-polariser angle, for the
        two-angle glare map (``A`` then ``B`` after rotating the camera polariser ~20-30 deg)."""
        base = self.projector_mode()
        p2c = self.maps[self.method]
        uc, ur = self._uniformity_circle()
        mask = U.arena_mask_projector(p2c, uc, ur)
        cap = U.FieldCapture(self.rig, 10, 0.4, self._hdr(base))
        try:
            f = cap.field(U.field_image(self.P, 1, 1.0), f"glare {label}")  # green: where glare was strongest
        finally:
            self.rig.set_exposure(base)
        self._glare_caps = getattr(self, "_glare_caps", {})
        self._glare_caps[label] = U.to_projector(f, p2c)
        self._glare_mask_proj = mask
        if {"A", "B"} <= set(self._glare_caps):
            pxmm = np.sqrt(mask.sum() / np.pi) / (0.95 * ur * self.arena_mm / self.cr)
            self.glare_mask = U.glare_from_polariser_pair(self._glare_caps["A"], self._glare_caps["B"], mask, pxmm)
            frac = 100 * self.glare_mask.sum() / mask.sum()
            self.report["glare_two_angle_pct"] = round(float(frac), 2)
            self.log(f"glare map (two polariser angles): {frac:.2f}% of the arena changes with the angle -> excluded from the flat-field")

    def measure_uniformity(self, levels=U.SWEEP_LEVELS, n_frames=10, smooth_mm=3.0, target_percentile=2.0, progress=None):
        """Measure the flat-field (:func:`uniformity.measure`) through the chosen map; drives the projector.

        In :meth:`projector_mode` with the exposure sweep of :meth:`_hdr`; the base exposure is
        restored afterwards. Uses the two-angle ``glare_mask`` if one was captured. Sets
        ``uniformity`` and logs per-channel CV, reliable levels and separability.
        """
        p2c = self.maps[self.method]
        base = self.projector_mode()
        try:
            uc, ur = self._uniformity_circle()
            self.uniformity = U.measure(self.rig, p2c, uc, ur, self.arena_mm / self.cr, levels, n_frames, smooth_mm=smooth_mm,
                                        target_percentile=target_percentile, progress=progress, hdr=self._hdr(base),
                                        glare_mask=getattr(self, "glare_mask", None))
        finally:
            self.rig.set_exposure(base)
        u = self.uniformity
        for c, m in u.metrics_before.items():
            sep = u.separability[c]
            self.log(f"uniformity {c}: CV {100 * m['cv']:.1f}%  min/max {m['min_over_max']:.2f}; response measured down to "
                     f"{100 * min(u.levels_ok[c]):g}% drive ({len(u.levels_ok[c])} levels); separable: "
                     f"{'yes' if sep['pass'] else 'NO'} (pattern differs by {100 * sep['std']:.2f}% at {100 * sep['worst_level']:g}%)")
        if not all(v["pass"] for v in u.separability.values()):
            self.log("WARNING: the brightness pattern changes with the drive level: one response table cannot flatten every level; "
                     "check the verification at each level (projector picture modes such as dynamic contrast / BrilliantColor off?)")
        self.report["uniformity_separability"] = u.separability
        self.report["uniformity_levels_ok"] = u.levels_ok
        return u

    def verify_uniformity(self, n_frames=10, progress=None):
        """Project the corrected fields and gradients of ``uniformity`` and measure them (:func:`uniformity.verify`).

        Same capture conditions as :meth:`measure_uniformity`. Stores the verdict in
        ``uniformity.verdict`` and ``report["uniformity_verification"]``.
        """
        base = self.projector_mode()
        try:
            uc, ur = self._uniformity_circle()
            U.verify(self.rig, self.uniformity, self.maps[self.method], uc, ur, self.arena_mm / self.cr, n_frames, progress=progress, hdr=self._hdr(base))
        finally:
            self.rig.set_exposure(base)
        u = self.uniformity
        for c, per in u.metrics_levels.items():
            g = u.metrics_gradient.get(c)
            self.log(f"corrected {c}: CV " + ", ".join(f"{100 * lv:g}% {100 * st['cv']:.2f}%" for lv, st in sorted(per.items(), reverse=True))
                     + (f"; gradient {100 * g['cv']:.2f}%" if g else ""))
        for c, per in u.metrics_levels.items():  # diagnostics: response table vs measured light, gradient by drive
            rel = ", ".join(f"{100 * lv:g}% {st['rel']:.4f}/{st['rel_expected']:.4f}" for lv, st in sorted(per.items(), reverse=True)
                            if st.get("rel") is not None and st.get("rel_expected") is not None and lv < 1.0)
            g = u.metrics_gradient.get(c, {})
            self.log(f"  {c}: light rel. to 100% measured/table: {rel}; gradient CV by drive band: {g.get('cv_by_drive', {})}; "
                     f"stray light {100 * g.get('stray', float('nan')):.2f}% of full drive")
        self.log(f"uniformity verification: {u.verdict['message'].split(' | ')[0]}")
        self.report["uniformity_verification"] = u.verdict
        return u

    def refine_uniformity(self, iterations: int = 3, n_frames: int = 10, progress=None) -> list:
        """Closed loop: project the corrected fields (every verified level), divide the gain by
        what is left (linear light, pooled over levels >= 25 %), re-verify. Stops when the
        verification passes. Attenuation only; glare region filled."""
        res = self.uniformity
        if res is None:
            raise RuntimeError("measure uniformity first")
        if not getattr(res, "metrics_levels", None):
            self.verify_uniformity(n_frames=n_frames, progress=progress)

        def worst():
            """Worst corrected CV over all channels and levels >= 25 %."""
            return max(st["cv"] for per in res.metrics_levels.values() for lv, st in per.items() if lv >= 0.25)

        import copy

        keep = ("correction", "metrics_levels", "metrics_gradient", "metrics_after", "after_levels", "after_abs", "profile_after", "verdict")

        def snapshot():
            """Deep copy of the result fields that a refinement iteration changes."""
            return {k: copy.deepcopy(getattr(res, k, None)) for k in keep}

        history = [{"iteration": 0, "worst_cv": round(worst(), 5), "pass": bool(res.verdict["pass"])}]
        best, best_cv = snapshot(), worst()
        for it in range(1, iterations + 1):
            if res.verdict["pass"]:
                break
            res.correction = U.refine_gain(res)
            self.verify_uniformity(n_frames=n_frames, progress=progress)
            cv = worst()
            history.append({"iteration": it, "worst_cv": round(cv, 5), "pass": bool(res.verdict["pass"])})
            self.log(f"refine uniformity {it}: worst CV (>= 25%) {100 * cv:.2f}%")
            if cv < best_cv:
                best, best_cv = snapshot(), cv
        if worst() > best_cv:  # never end worse than an earlier round (e.g. a level-dependent pattern)
            for k, v in best.items():
                setattr(res, k, v)
            self.log(f"refine uniformity: kept the best round (worst CV {100 * best_cv:.2f}%)")
        self.report["uniformity_refine"] = history
        return history

    def _uniformity_circle(self, center=None, radius=None):
        """Camera circle for the uniformity analysis, expressed so that uniformity's fixed
        0.95 x radius mask ends 1.5 mm inside the COATING edge (where stimuli are shown)."""
        c, r = (center, radius) if center is not None else (self.coating if self.coating is not None else (self.cc, self.cr))
        s = self.cr / self.arena_mm
        return np.asarray(c, float), float((r - 1.5 * s) / 0.95)

    def _hdr(self, base_us: float) -> dict:
        """Exposure sweep settings for photometric captures: each field gets the longest
        whole-frame exposure that keeps the arena's p99.9 below ``sat_level``."""
        uc, ur = self._uniformity_circle()
        return {"frame_us": self.frame_us, "base_us": float(base_us), "n_max": 32, "sat_level": 225.0,
                "cam_center": uc, "cam_radius": ur, "log": self.log}

    # ------------------------------------------------------------------ save
    def _out_path(self, out: Optional[str], name: str, root: str, simulated: bool) -> str:
        """Where to write a new calibration file: ``out``; else a staging file in the store
        (moved into its entry by :meth:`_store_result`); simulated ones to a temp folder (never
        into the store); without a store, ``<root>/calibrations``."""
        if out:
            return out
        if simulated:
            d = os.path.join(tempfile.gettempdir(), "flyclops-calibrations-sim")
        elif self.store is not None:
            d = os.path.join(self.store.root, ".incoming")
        else:
            d = os.path.join(root, "calibrations")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, name)

    def _store_result(self, path: str, kind: str, activate: bool, notes: str = "", parent_src: Optional[str] = None,
                      simulated: bool = False) -> str:
        """Put a just-written calibration into the store as a new entry (``active`` or
        ``candidate``) with this session's log. Returns the stored file's path."""
        if simulated and activate:
            self.log("simulated rig: saved, never activated")
        if simulated or self.store is None:
            if activate and not simulated:
                self.log("WARNING: no calibration store (rig.state_dir): saved, NOT activated")
            self.log(f"saved {path}")
            return path
        parent = None
        if parent_src:
            e = self.store.find_sha1(_sha1(parent_src))
            parent = e["id"] if e else None
        staged = os.path.dirname(os.path.abspath(path)) == os.path.join(self.store.root, ".incoming")
        cid = self.store.add(path, kind, parent=parent, notes=notes, log=self.log_path, status="active" if activate else "candidate",
                             move=staged, created=datetime.datetime.now().isoformat(timespec="seconds"))
        final = self.store.path(cid)
        self.log(f"stored as {cid} ({'ACTIVE: experiments use it now' if activate else 'candidate, not active'})" + (f", parent {parent}" if parent else ""))
        self.log(f"saved {final}")
        return final

    def save(self, out: Optional[str] = None, activate: bool = False, notes: str = "", root: str = ".", simulated: bool = False,
             force_activate: bool = False) -> str:
        """Write the full calibration and put it in the store (kind ``full``); returns the final path.

        Writes the native file (:func:`save_calibration`: chosen map, arena = ``cc``/``cr``,
        coating circle, flat-field if ``use_flatfield``) with the camera ROI offset, both
        exposures, homographies and reports as attributes, plus every built map
        (``proj_to_cam_<name>``), dense dots, markers, rim points and the uniformity profile.
        The file goes to ``out``, else into the store (``active`` if ``activate``, else
        ``candidate``), a temp folder if ``simulated`` (never stored or activated), or
        ``<root>/calibrations`` without a store.

        :raises RuntimeError: the camera is not on the calibration ROI; ``activate`` without a
            passed verification suite (unless ``force_activate``); or the camera arena centre
            is more than 0.25 × the image size from the image centre.
        """
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out = self._out_path(out, f"calibration_{stamp}{'_sim' if simulated else ''}.h5", root, simulated)
        self.require_roi("saving")
        verified = bool((self.report.get("verification_suite") or {}).get("pass"))
        if activate and not simulated and not verified and not force_activate:
            raise RuntimeError("not activated: the verification suite did not pass (or was not run). Save without "
                               "activating, or tick 'activate anyway'")
        if self.cc is None or np.hypot(*(np.asarray(self.cc) - np.array(self.C) / 2)) > 0.25 * min(self.C):
            raise RuntimeError(f"camera arena centre {self.cc} is implausible for a {self.C} image; redo the camera arena step")
        uni = self.uniformity if self.use_flatfield else None
        cal = Calibration(
            camera_size=self.C,
            projector_size=self.P,
            arena_center_px=np.asarray(self.cc),
            arena_radius_px=float(self.cr),
            arena_radius_mm=self.arena_mm,
            proj_to_cam=self.maps[self.method],
            method=self.method,
            flatfield_gain=uni.correction if uni is not None else None,
            flatfield_response=uni.lut if uni is not None else None,
            coating_center_px=None if self.coating is None else np.asarray(self.coating[0], float),
            coating_radius_px=None if self.coating is None else float(self.coating[1]),
        )
        attrs = {
            "camera_offset_x": int(self.cam_cfg.get("offset_x", 0)),
            "camera_offset_y": int(self.cam_cfg.get("offset_y", 0)),
            "calibration_exposure_us": float(self.calibration_exposure_us or self.rig.exposure_us),
            "experiment_exposure_us": float(self.experiment_exposure_us),
            "projector_frame_us": float(self.frame_us),
            "projector_arena_center": np.asarray(self.pc),
            "projector_arena_radius": float(self.pr),
            "camera_arena_center": np.asarray(self.cc),
            "camera_arena_radius": float(self.cr),
            "arena_definition": "machined rim (marker lines)" if self.machined is not None else "coating edge (machined rim not measured)",
            "detail": self.detail,
            "chessboard_squares": self.n_squares,
            "H0_apriltag": self.H0,
            "H_refined": self.H_refined,
            "H_projector_distortion_corrected": self.H_pdc,
            "created": stamp,
            "simulated": simulated,
            "notes": notes,
            "quality": str(self.quality),
            "verification": str(self.verification),
            "report": str(self.report),
        }
        if self.uniformity is not None:
            attrs["uniformity_before"] = str(self.uniformity.metrics_before)
            attrs["uniformity_after"] = str(self.uniformity.metrics_after)
            attrs["uniformity_response"] = str(self.uniformity.response)
            attrs["uniformity_levels"] = np.asarray(self.uniformity.levels, np.float64)
            attrs["uniformity_method"] = str(getattr(self.uniformity, "method", ""))
            attrs["uniformity_verification"] = str(getattr(self.uniformity, "verdict", ""))
            attrs["uniformity_per_level"] = str(getattr(self.uniformity, "metrics_levels", ""))
            attrs["uniformity_gradient"] = str(getattr(self.uniformity, "metrics_gradient", ""))
            attrs["uniformity_separability"] = str(getattr(self.uniformity, "separability", ""))
        attrs = {k: v for k, v in attrs.items() if v is not None}  # e.g. legacy H_pdc when the legacy maps were not built
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        save_calibration(out, cal, attrs)
        with h5py.File(out, "a") as f:
            if self.cam_markers is not None:  # legacy 18 markers: only when that comparison was run
                f["camera_markers"] = self.cam_markers
            if self.proj_markers is not None:
                f["projector_markers"] = self.proj_markers
            if self.dense is not None:
                f["dense_projector_dots"], f["dense_camera_dots"] = self.dense
            if self.machined_points is not None:
                f["machined_edge_points"] = np.asarray(self.machined_points, float)
            if hasattr(self, "interp"):
                f["interpolated_camera_markers"], f["interpolated_projector_markers"], f["observed_markers"] = self.interp
            for m, p2c in self.maps.items():
                f.create_dataset(f"proj_to_cam_{m}", data=p2c, compression="gzip", compression_opts=4)
            if self.uniformity is not None:
                f.create_dataset("uniformity_profile", data=self.uniformity.profile.astype(np.float32), compression="gzip", compression_opts=4)
                if getattr(self.uniformity, "glare", None) is not None:
                    f.create_dataset("uniformity_glare_mask", data=self.uniformity.glare.astype(np.uint8), compression="gzip", compression_opts=4)
        if activate and not simulated:
            self.log(f"camera ROI {self.cam_cfg.get('width')}x{self.cam_cfg.get('height')}+{self.cam_cfg.get('offset_x')}+{self.cam_cfg.get('offset_y')}, "
                     f"experiment exposure {int(round(self.experiment_exposure_us))} us: stored with the calibration (runs take them from it)")
        return self._store_result(out, "full", activate, notes=notes, simulated=simulated)

    def save_edges(self, src: str, out: Optional[str] = None, activate: bool = False, root: str = ".", note: str = "",
                   force_activate: bool = False, simulated: bool = False) -> str:
        """Edges-only update of an existing calibration: copy ``src`` and replace its arena
        circle by the measured machined rim and its mask/arena-check circle by the coating
        edge. The maps are untouched (they do not depend on either circle)."""
        if self.coating is None:
            raise RuntimeError("coating edge not measured")
        with h5py.File(src, "r") as f0:
            oc, orr = np.asarray(f0.attrs["arena_center_px"]), float(f0.attrs["arena_radius_px"])
            ocoat = (np.asarray(f0.attrs["coating_center_px"]), float(f0.attrs["coating_radius_px"])) if "coating_radius_px" in f0.attrs else (oc, orr)
            roi_ok = ("camera_offset_x" not in f0.attrs) or (int(f0.attrs["camera_offset_x"]), int(f0.attrs["camera_offset_y"])) == (
                int(self.cam_cfg.get("offset_x", 0)), int(self.cam_cfg.get("offset_y", 0)))
        mmpp0 = self.arena_mm / orr
        moved = max(np.hypot(*(np.asarray(self.coating[0]) - ocoat[0])) * mmpp0, abs(self.coating[1] - ocoat[1]) * mmpp0)
        if activate and not force_activate and (not roi_ok or moved > 1.0):
            raise RuntimeError(f"not activated: {'camera ROI differs from the calibration; ' if not roi_ok else ''}"
                               f"coating edge moved {moved:.2f} mm vs the calibration (> 1 mm: re-run the full calibration)")
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        base = os.path.splitext(os.path.basename(src))[0]
        out = self._out_path(out, f"{base}_edges_{stamp}.h5", root, simulated)
        shutil.copyfile(src, out)  # not copy(): a stored source is read-only
        with h5py.File(out, "a") as f:
            old = (np.asarray(f.attrs["arena_center_px"]).round(1).tolist(), round(float(f.attrs["arena_radius_px"]), 1))
            for k in ("arena_center_px", "camera_arena_center"):
                f.attrs[k] = np.asarray(self.cc, float)
            for k in ("arena_radius_px", "camera_arena_radius"):
                f.attrs[k] = float(self.cr)
            f.attrs["arena_radius_mm"] = float(self.arena_mm)
            f.attrs["coating_center_px"] = np.asarray(self.coating[0], float)
            f.attrs["coating_radius_px"] = float(self.coating[1])
            f.attrs["arena_definition"] = "machined rim (marker lines)" if self.machined is not None else "coating edge (machined rim not measured)"
            if "machined_edge_points" in f:
                del f["machined_edge_points"]
            if self.machined_points is not None:
                f["machined_edge_points"] = np.asarray(self.machined_points, float)
            try:
                pc, pr = self.projector_circle_from_camera()
                f.attrs["projector_arena_center"], f.attrs["projector_arena_radius"] = np.asarray(pc, float), float(pr)
            except Exception:
                pass
            f.attrs["edges_update"] = (f"{stamp}: arena {old} -> machined {np.round(self.cc, 1).tolist()}, r {self.cr:.1f}; coating "
                                       f"{np.round(self.coating[0], 1).tolist()}, r {self.coating[1]:.1f}. {self.report.get('machined_edge', '')} {note}")
            f.attrs["source_file"] = src
        return self._store_result(out, "edges", activate, notes=note, parent_src=src, simulated=simulated)

    def save_uniformity(self, src: str, out: Optional[str] = None, activate: bool = False, root: str = ".", simulated: bool = False) -> str:
        """Uniformity-only update of an existing calibration: copy ``src`` with the newly measured
        flat-field (correction, gamma, profile, glare mask). Maps and edges are unchanged."""
        u = self.uniformity
        if u is None:
            raise RuntimeError("measure uniformity first")
        if not u.metrics_after:
            raise RuntimeError("verify the correction first")
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        base = os.path.splitext(os.path.basename(src))[0]
        out = self._out_path(out, f"{base}_ff_{stamp}.h5", root, simulated)
        shutil.copyfile(src, out)  # not copy(): a stored source is read-only
        with h5py.File(out, "a") as f:
            for k in ("flatfield", "flatfield_gain", "flatfield_response", "uniformity_profile", "uniformity_glare_mask"):
                if k in f:
                    del f[k]
            if "flatfield_gamma" in f.attrs:  # old power-law model: replaced
                del f.attrs["flatfield_gamma"]
            f.create_dataset("flatfield_gain", data=u.correction.astype(np.float32), compression="gzip", compression_opts=4)
            f.create_dataset("flatfield_response", data=np.asarray(u.lut, np.float32))
            f.create_dataset("uniformity_profile", data=u.profile.astype(np.float32), compression="gzip", compression_opts=4)
            if getattr(u, "glare", None) is not None:
                f.create_dataset("uniformity_glare_mask", data=u.glare.astype(np.uint8), compression="gzip", compression_opts=4)
            f.attrs["uniformity_before"] = str(u.metrics_before)
            f.attrs["uniformity_after"] = str(u.metrics_after)
            f.attrs["uniformity_response"] = str(u.response)
            f.attrs["uniformity_levels"] = np.asarray(u.levels, np.float64)
            f.attrs["uniformity_verification"] = str(getattr(u, "verdict", ""))
            f.attrs["uniformity_per_level"] = str(getattr(u, "metrics_levels", ""))
            f.attrs["uniformity_gradient"] = str(getattr(u, "metrics_gradient", ""))
            f.attrs["uniformity_separability"] = str(getattr(u, "separability", ""))
            f.attrs["uniformity_method"] = str(getattr(u, "method", ""))
            f.attrs["uniformity_refine"] = str(self.report.get("uniformity_refine", ""))
            f.attrs["flatfield_note"] = f"{stamp}: flat-field re-measured (uniformity-only update)"
            f.attrs["source_file"] = src
        return self._store_result(out, "ff", activate, notes="flat-field re-measured (uniformity-only update)", parent_src=src, simulated=simulated)

    # ------------------------------------------------------------------ reuse
    def load_previous(self, path: str) -> dict:
        """Arena circles and legacy markers of an earlier calibration file (reads only).

        :returns: any of ``projector`` and ``camera`` (``(center, radius)`` in projector / camera
            px) and ``markers`` (camera px), as present in the file.
        """
        got = {}
        with h5py.File(path, "r") as f:
            if "projector_arena_center" in f.attrs:
                got["projector"] = (np.asarray(f.attrs["projector_arena_center"]), float(f.attrs["projector_arena_radius"]))
            if "camera_arena_center" in f.attrs:
                got["camera"] = (np.asarray(f.attrs["camera_arena_center"]), float(f.attrs["camera_arena_radius"]))
            if "camera_markers" in f:
                got["markers"] = f["camera_markers"][()]
        return got
