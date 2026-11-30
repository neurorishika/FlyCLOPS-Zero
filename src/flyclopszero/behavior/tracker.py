"""Multi-fly tracker (dark flies on a bright IR backlight).

Detection is the legacy FlyProjection ``FastTracker`` pipeline, so behaviour is
comparable: running per-pixel max background -> absdiff -> threshold -> open/close
-> external contours filtered by area -> ``fitEllipse``. If fewer than ``n_targets``
blobs are found a second pass on an eroded mask tries to split touching flies.
Tracking starts after ``min_detection_counts`` consecutive frames with exactly
``n_targets`` blobs.

Fixes relative to legacy / the first FlyCLOPS-Zero port:

* Kalman filter uses the real inter-frame dt (camera timestamps) and is predicted
  exactly once per frame.
* Body-axis angle lives in [0, pi); assignment cost, smoothing and angular velocity
  respect that period. A head/tail-resolved ``heading`` in (-pi, pi] is derived from
  motion and kept continuous while the fly is stationary.
* Missed flies are flagged (``detected=False``, ``frames_missing``) instead of
  silently repeating stale data; their position is the Kalman prediction when
  ``fallback_to_prediction`` else NaN.
* Constant memory (no unbounded trajectory lists).
* Optional ``process_scale`` (e.g. 2: track on a 1024² image) and arena mask.

Coordinates in the output are always full-resolution camera pixels.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Dict, List, Optional

import cv2
import numpy as np
from scipy.optimize import linear_sum_assignment

TWO_PI = 2 * np.pi


def wrap_pi(a):
    """Wrap to (-pi, pi]."""
    return (np.asarray(a) + np.pi) % TWO_PI - np.pi


def axis_diff(a, b):
    """Smallest difference between two axis angles with period pi, in [0, pi/2]."""
    d = np.abs(np.asarray(a) - np.asarray(b)) % np.pi
    return np.minimum(d, np.pi - d)


@dataclass
class TrackerParams:
    """Tracker settings (the ``tracker:`` config section). Distances and areas are in
    full-resolution camera px, times in seconds."""

    n_targets: int = 1
    threshold_value: int = 50
    morph_kernel_size: int = 5
    min_contour_area: float = 50
    max_contour_area: float = 500
    min_detection_counts: int = 10
    max_assignment_cost: float = 25.0  # px (full-res) + rad, like legacy max_distance_threshold
    angle_cost_weight: float = 1.0
    smoothing_alpha: Optional[float] = None  # per-frame EMA weight (legacy). Prefer smoothing_tau_s.
    smoothing_tau_s: float = 0.5  # EMA time constant; 0.5 s == legacy alpha=0.1 at its ~20 fps loop
    velocity_window_s: float = 0.05  # raw velocity = displacement over this window (legacy: one ~50 ms frame)
    moving_threshold: float = 5.0  # px/s; below this direction_smooth is held
    accel_noise_px_s2: float = 3000.0  # sigma of fly acceleration (white-noise-acceleration Kalman model)
    measurement_noise_px: float = 1.0  # sigma of centroid measurement
    fallback_to_prediction: bool = False
    process_scale: float = 1.0  # >1 tracks on a downscaled image; areas given at full res
    background_decay: float = 0.0  # 0 = legacy pure running max; >0 slowly forgets (per frame)
    prediction_lead_s: float = 0.0  # extra lead for future_x/future_y (latency compensation)
    # Re-acquisition: a track left unmatched by the gated assignment may take a leftover
    # detection within max_assignment_cost + this speed x time since its last measurement,
    # measured from that last position (not the drifting prediction). 0 = off (old behaviour:
    # a fly missed for a few frames was lost for the rest of the run).
    reacquire_speed_px_s: float = 800.0
    # Ambiguous re-acquisition (another lost track's cost for the same detection, or this
    # track's cost for another detection, within this ratio): wait rather than guess, for up
    # to reacquire_max_wait_s, then assign and flag it (event "ambiguous": true) for audit.
    reacquire_ambiguity_ratio: float = 1.5
    reacquire_max_px: float = 600.0  # cap on the growing gate (~46 mm): never jump across the arena
    reacquire_max_wait_s: float = 1.0

    @classmethod
    def from_config(cls, cfg: dict) -> "TrackerParams":
        """Build from a config dict: unknown keys are ignored and legacy names
        (``max_distance_threshold``, ``fallback_to_last_position``) are mapped."""
        known = {k: v for k, v in cfg.items() if k in cls.__dataclass_fields__}
        # accept legacy key names
        if "max_distance_threshold" in cfg and "max_assignment_cost" not in cfg:
            known["max_assignment_cost"] = cfg["max_distance_threshold"]
        for legacy_key in ("kalman_noise_covariance", "kalman_measurement_noise_covariance", "process_noise", "measurement_noise"):
            known.pop(legacy_key, None)
        if "fallback_to_last_position" in cfg and "fallback_to_prediction" not in cfg:
            known["fallback_to_prediction"] = cfg["fallback_to_last_position"]
        return cls(**known)


def detect_blobs(mask: np.ndarray, min_area: float, max_area: float, max_n: int) -> np.ndarray:
    """Return (N, 4) array of [x, y, axis_angle_rad, area] for valid contours (largest first).

    Contours need >= 5 points and an area in [``min_area``, ``max_area``] (px² of ``mask``);
    the angle is the ellipse's major axis in [0, pi). At most ``max_n`` rows (all if <= 0).
    """
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in contours:
        if len(c) < 5:
            continue
        area = cv2.contourArea(c)
        if area < min_area or area > max_area:
            continue
        (x, y), (w, h), ang = cv2.fitEllipse(c)
        # cv2 angle is of the first axis (w); make it the major axis, then wrap to [0, pi)
        theta = np.deg2rad(ang) if w >= h else np.deg2rad(ang + 90)
        out.append((x, y, theta % np.pi, area))
    if not out:
        return np.zeros((0, 4))
    arr = np.array(out, dtype=np.float64)
    arr = arr[np.argsort(-arr[:, 3])]
    return arr[:max_n] if max_n > 0 else arr


class _Track:
    def __init__(self, idx: int, p: TrackerParams):
        self.id = idx
        kf = cv2.KalmanFilter(4, 2)  # [x, y, vx, vy] in px, px/s; angle handled separately
        kf.measurementMatrix = np.array([[1, 0, 0, 0], [0, 1, 0, 0]], np.float32)
        kf.measurementNoiseCov = np.eye(2, dtype=np.float32) * p.measurement_noise_px**2
        kf.errorCovPost = np.eye(4, dtype=np.float32)
        self.sigma_a2 = float(p.accel_noise_px_s2) ** 2
        self.kf = kf
        self.initialized = False
        self.axis = np.nan  # [0, pi)
        self.axis_smooth = np.nan
        self.heading = np.nan  # (-pi, pi]
        self.v_raw = np.array([np.nan, np.nan])
        self.v_smooth = np.array([np.nan, np.nan])
        self.direction_smooth = np.nan
        self.ang_vel_smooth = np.nan
        self.last_meas = None  # (t, x, y)
        self.hist = deque(maxlen=256)  # recent (t, x, y) measurements for windowed velocity
        self.pos = np.array([np.nan, np.nan])
        self.detected = False
        self.frames_missing = 0
        self.reacquired = 0

    def init_at(self, m: np.ndarray, t: float) -> None:
        """(Re)start the track at measurement ``m`` = (x, y, axis angle) in px at time ``t`` (s): zero velocity
        with a large velocity variance, prior reset too, measurement history cleared."""
        self.kf.statePost = np.array([[m[0]], [m[1]], [0], [0]], np.float32)
        self.kf.errorCovPost = np.diag([1.0, 1.0, 300.0**2, 300.0**2]).astype(np.float32)  # unknown initial velocity
        # also the prior: a correct() in the same frame (re-acquisition) must not blend with
        # the prediction made before the reset
        self.kf.statePre = self.kf.statePost.copy()
        self.kf.errorCovPre = self.kf.errorCovPost.copy()
        self.initialized = True
        self.axis = self.axis_smooth = float(m[2])
        self.heading = float(m[2])
        self.last_meas = (t, float(m[0]), float(m[1]))
        self.hist.clear()
        self.hist.append(self.last_meas)
        self.pos = m[:2].copy()

    def predict(self, dt: float) -> np.ndarray:
        """Kalman predict over the real interval ``dt`` (s), constant-velocity model with continuous white-noise
        acceleration; returns the predicted position (x, y) in px."""
        F = np.eye(4, dtype=np.float32)
        F[0, 2] = F[1, 3] = dt
        self.kf.transitionMatrix = F
        # continuous white-noise acceleration: Q = sigma_a^2 * G G^T, G = [dt^2/2, dt] per axis
        q11, q12, q22 = dt**4 / 4, dt**3 / 2, dt**2
        Q = (np.array([[q11, 0, q12, 0], [0, q11, 0, q12], [q12, 0, q22, 0], [0, q12, 0, q22]]) * self.sigma_a2).astype(np.float32)
        self.kf.processNoiseCov = Q
        return self.kf.predict()[:2, 0].astype(np.float64)


class FlyTracker:
    """Tracks ``params.n_targets`` flies across frames: legacy detection, then a Kalman filter
    and Hungarian assignment per fly (see the module docstring).

    ``arena_center_px`` / ``arena_radius_px`` (full-res px) restrict detection to the arena.
    Feed frames in order to :meth:`process`; ``initialized``, ``n_detected`` and
    ``reacq_events`` (drained by the caller) describe the state.
    """

    def __init__(self, params: TrackerParams, frame_shape, arena_center_px=None, arena_radius_px=None):
        self.p = params
        self.full_shape = tuple(frame_shape)
        s = max(1.0, float(params.process_scale))
        self.scale = s
        self.proc_shape = (int(round(frame_shape[0] / s)), int(round(frame_shape[1] / s)))
        k = max(3, int(round(params.morph_kernel_size / s)) | 1)
        self.kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
        self.min_area = params.min_contour_area / s**2
        self.max_area = params.max_contour_area / s**2
        self.mask = None
        # Region of interest (processing-scale px): the arena bounding box, or the whole frame.
        self.roi = (0, 0, self.proc_shape[1], self.proc_shape[0])  # x0, y0, x1, y1
        if arena_center_px is not None and arena_radius_px is not None:
            c = np.asarray(arena_center_px, dtype=float) / s
            r = float(arena_radius_px) / s
            x0, y0 = max(0, int(c[0] - r) - 2), max(0, int(c[1] - r) - 2)
            x1, y1 = min(self.proc_shape[1], int(c[0] + r) + 3), min(self.proc_shape[0], int(c[1] + r) + 3)
            self.roi = (x0, y0, x1, y1)
            m = np.zeros((y1 - y0, x1 - x0), np.uint8)
            cv2.circle(m, (int(round(c[0] - x0)), int(round(c[1] - y0))), int(round(r)), 255, -1)
            self.mask = m
        self.bg: Optional[np.ndarray] = None  # uint8 running max (identical to legacy float max)
        self._decay_every = int(round(1.0 / params.background_decay)) if params.background_decay > 0 else 0
        self.tracks = [_Track(i, params) for i in range(params.n_targets)]
        self.reacq_events: List[dict] = []  # drained by the tracker stage into the events table
        self.detection_counts = 0
        self.initialized = params.n_targets == 0
        self.last_t: Optional[float] = None
        self.n_detected = 0
        self.used_split = False
        self.frame_count = 0

    # ---------------------------------------------------------------- pipeline
    def _foreground(self, gray: np.ndarray) -> np.ndarray:
        if self.scale > 1:
            gray = cv2.resize(gray, (self.proc_shape[1], self.proc_shape[0]), interpolation=cv2.INTER_AREA)
        x0, y0, x1, y1 = self.roi
        g = gray[y0:y1, x0:x1]
        if self.bg is None:
            self.bg = g.copy()
        else:
            if self._decay_every and self.frame_count % self._decay_every == 0:
                cv2.subtract(self.bg, 1, dst=self.bg)
            cv2.max(self.bg, g, dst=self.bg)
        diff = cv2.absdiff(self.bg, g)
        _, fg = cv2.threshold(diff, self.p.threshold_value, 255, cv2.THRESH_BINARY)
        if self.mask is not None:
            cv2.bitwise_and(fg, self.mask, dst=fg)
        fg = cv2.morphologyEx(fg, cv2.MORPH_OPEN, self.kernel)
        fg = cv2.morphologyEx(fg, cv2.MORPH_CLOSE, self.kernel)
        return fg

    def _detect(self, fg: np.ndarray) -> np.ndarray:
        n = self.p.n_targets
        meas = detect_blobs(fg, self.min_area, self.max_area, max_n=n if n > 0 else 0)
        self.used_split = False
        if self.initialized and n > 0 and len(meas) < n:
            split = cv2.erode(fg, self.kernel, iterations=2)
            meas2 = detect_blobs(split, self.min_area, self.max_area, max_n=n)
            if len(meas2) > len(meas):
                meas, self.used_split = meas2, True
        if len(meas):
            meas[:, 0] += self.roi[0]
            meas[:, 1] += self.roi[1]
            meas[:, :2] *= self.scale
            meas[:, 3] *= self.scale**2
        return meas

    def process(self, gray: np.ndarray, t: float, return_debug: bool = False, debug_size: int = 0):
        """Track one frame. ``t`` is the capture time in seconds (camera clock preferred).
        ``debug_size`` > 0 renders the debug image with that longest side (live view)."""
        fg = self._foreground(gray)
        meas = self._detect(fg)
        self.n_detected = len(meas)
        dt = 1.0 / 100 if self.last_t is None else max(1e-4, t - self.last_t)
        self.last_t = t
        self.frame_count += 1
        n = self.p.n_targets

        if not self.initialized:
            self.detection_counts = self.detection_counts + 1 if len(meas) == n else 0
            if self.detection_counts >= self.p.min_detection_counts:
                for trk, m in zip(self.tracks, meas):
                    trk.init_at(m, t)
                self.initialized = True
        elif n > 0:
            self._update_tracks(meas, t, dt)

        debug = self._debug_image(gray, fg, debug_size) if return_debug else None
        return self._estimates(), debug

    def _reacquire(self, meas: np.ndarray, t: float, assigned: dict) -> None:
        """Second pass for tracks the gated pass left unmatched: leftover detections, cost =
        distance to the track's last measured position, gate growing with time missing."""
        un_t = [i for i in range(len(self.tracks)) if i not in assigned and self.tracks[i].last_meas is not None]
        used = set(assigned.values())
        # a leftover detection right next to one a live track just took is most likely a
        # fragment of that fly (wings spread, edge mask): not a lost fly
        taken = meas[list(used), :2] if used else np.empty((0, 2))
        un_m = [j for j in range(len(meas)) if j not in used
                and not (len(taken) and np.min(np.linalg.norm(taken - meas[j, :2], axis=1)) <= 2 * self.p.max_assignment_cost)]
        if not un_t or not un_m:
            return
        last = np.array([self.tracks[i].last_meas[1:] for i in un_t])
        age = np.array([max(0.0, t - self.tracks[i].last_meas[0]) for i in un_t])
        d = np.linalg.norm(last[:, None, :] - meas[un_m][None, :, :2], axis=2)
        gate = np.minimum(self.p.max_assignment_cost + self.p.reacquire_speed_px_s * age,
                          max(self.p.reacquire_max_px, self.p.max_assignment_cost))
        cost = np.where(d <= gate[:, None], d, 1e9)
        rows, cols = linear_sum_assignment(cost)
        ratio = self.p.reacquire_ambiguity_ratio
        for r, c in zip(rows, cols):
            if cost[r, c] < 1e9:
                i, j = un_t[r], un_m[c]
                best = d[r, c]
                alt = [cost[rr, c] for rr in range(len(un_t)) if rr != r] + [cost[r, cc] for cc in range(len(un_m)) if cc != c]
                runner = min(alt) if alt else np.inf
                ambiguous = bool(runner < 1e9 and runner < ratio * max(best, self.p.max_assignment_cost))
                if ambiguous and age[r] < self.p.reacquire_max_wait_s:
                    continue  # a gap is better than a guess; flies usually separate within a second
                trk = self.tracks[i]
                self.reacq_events.append({"id": trk.id, "missing_s": round(float(age[r]), 4), "dist_px": round(float(best), 2),
                                          "runner_up_px": round(float(runner), 2) if np.isfinite(runner) and runner < 1e9 else None,
                                          "ambiguous": ambiguous})
                trk.init_at(meas[j], t)  # restart the filter here: the old velocity is meaningless
                trk.v_smooth = np.array([np.nan, np.nan])
                trk.direction_smooth = np.nan  # pre-loss motion must not pick head/tail now
                trk.reacquired += 1
                assigned[i] = j

    def _update_tracks(self, meas: np.ndarray, t: float, dt: float) -> None:
        preds = np.array([trk.predict(dt) for trk in self.tracks])
        for trk in self.tracks:
            trk.detected = False
        assigned = {}
        if len(meas):
            pos_cost = np.linalg.norm(preds[:, None, :] - meas[None, :, :2], axis=2)
            axes = np.array([trk.axis for trk in self.tracks])
            ang_cost = axis_diff(axes[:, None], meas[None, :, 2])
            cost = pos_cost + self.p.angle_cost_weight * np.nan_to_num(ang_cost)
            rows, cols = linear_sum_assignment(cost)
            for r, c in zip(rows, cols):
                if cost[r, c] <= self.p.max_assignment_cost:
                    assigned[r] = c
            if self.p.reacquire_speed_px_s > 0 and len(assigned) < min(len(self.tracks), len(meas)):
                self._reacquire(meas, t, assigned)
        if self.p.smoothing_alpha is not None:
            a = float(self.p.smoothing_alpha)
        else:
            a = float(1.0 - np.exp(-dt / max(self.p.smoothing_tau_s, 1e-6)))
        win = self.p.velocity_window_s
        for i, trk in enumerate(self.tracks):
            if i not in assigned:
                trk.frames_missing += 1
                trk.hist.clear()
                trk.pos = preds[i] if self.p.fallback_to_prediction else np.array([np.nan, np.nan])
                trk.v_raw = np.array([np.nan, np.nan])
                continue
            m = meas[assigned[i]]
            trk.kf.correct(np.array([[m[0]], [m[1]]], np.float32))
            trk.detected = True
            trk.frames_missing = 0
            trk.pos = m[:2].copy()
            # raw velocity: displacement over >= velocity_window_s (legacy: one ~50 ms loop step)
            trk.hist.append((t, float(m[0]), float(m[1])))
            ref = trk.hist[0]
            for h in reversed(trk.hist):
                if t - h[0] >= win:
                    ref = h
                    break
            t0, x0, y0 = ref
            mdt = t - t0
            v = np.array([(m[0] - x0) / mdt, (m[1] - y0) / mdt]) if mdt > 0 else np.array([np.nan, np.nan])
            trk.last_meas = (t, float(m[0]), float(m[1]))
            trk.v_raw = v
            if np.all(np.isfinite(v)):
                trk.v_smooth = v if not np.all(np.isfinite(trk.v_smooth)) else (1 - a) * trk.v_smooth + a * v
            speed_s = float(np.hypot(*trk.v_smooth)) if np.all(np.isfinite(trk.v_smooth)) else np.nan
            if speed_s > self.p.moving_threshold:
                trk.direction_smooth = float(np.arctan2(trk.v_smooth[1], trk.v_smooth[0]))
            # axis angle: EMA on the doubled angle so 179deg and 1deg average correctly
            prev_axis_s = trk.axis_smooth
            trk.axis = float(m[2])
            if np.isfinite(prev_axis_s):
                z = (1 - a) * np.exp(2j * prev_axis_s) + a * np.exp(2j * trk.axis)
                trk.axis_smooth = float((np.angle(z) / 2) % np.pi)
                d = ((trk.axis_smooth - prev_axis_s + np.pi / 2) % np.pi) - np.pi / 2
                trk.ang_vel_smooth = d / dt
            else:
                trk.axis_smooth = trk.axis
            # heading: pick the axis end closest to motion direction (or to previous heading)
            ref = trk.direction_smooth if np.isfinite(trk.direction_smooth) else trk.heading
            if np.isfinite(ref):
                cand = np.array([trk.axis, trk.axis + np.pi])
                trk.heading = float(wrap_pi(cand[np.argmin(np.abs(wrap_pi(cand - ref)))]))
            else:
                trk.heading = float(wrap_pi(trk.axis))

    def _estimates(self) -> List[Dict]:
        if not self.initialized:
            return []
        out = []
        lead = self.p.prediction_lead_s
        for trk in self.tracks:
            vs = trk.v_smooth
            vr = trk.v_raw
            st = trk.kf.statePost[:, 0]
            out.append(
                {
                    "id": trk.id,
                    "detected": trk.detected,
                    "frames_missing": trk.frames_missing,
                    "x_px": float(trk.pos[0]),
                    "y_px": float(trk.pos[1]),
                    "angle": trk.axis,
                    "angle_smooth": trk.axis_smooth,
                    "heading": trk.heading,
                    "velocity": float(np.hypot(*vr)),
                    "direction": float(np.arctan2(vr[1], vr[0])) if np.all(np.isfinite(vr)) else np.nan,
                    "velocity_smooth": float(np.hypot(*vs)),
                    "direction_smooth": trk.direction_smooth,
                    "angular_velocity_smooth": trk.ang_vel_smooth,
                    "future_x_px": float(st[0] + st[2] * lead),
                    "future_y_px": float(st[1] + st[3] * lead),
                }
            )
        return out

    def _debug_image(self, gray, fg, size: int = 0):
        """Frame with the foreground tinted red and the tracks drawn. With ``size`` > 0 it is
        built directly at that longest side (the live views show it small; building and
        JPEG-encoding the full 2048² frame cost ~18 ms of tracker time per debug frame)."""
        ph, pw = self.proc_shape
        f = 1.0 if size <= 0 or max(ph, pw) <= size else size / max(ph, pw)
        oh, ow = max(1, round(ph * f)), max(1, round(pw * f))
        if (oh, ow) == gray.shape[:2]:
            g = gray
        else:
            g = cv2.resize(gray, (ow, oh), interpolation=cv2.INTER_AREA if f < 1 or self.scale > 1 else cv2.INTER_LINEAR)
        x0, y0, x1, y1 = self.roi
        ox0, oy0 = int(round(x0 * f)), int(round(y0 * f))
        ox1, oy1 = max(ox0 + 1, int(round(x1 * f))), max(oy0 + 1, int(round(y1 * f)))
        m = fg if f == 1.0 else cv2.resize(fg, (ox1 - ox0, oy1 - oy0), interpolation=cv2.INTER_NEAREST)
        # Foreground tinted red: B = G = g/2, R = g/2 + 127 (integer ops on one channel, then merge)
        sub = g[oy0:oy1, ox0:ox1]
        half = sub >> 1
        on = m > 0
        bg_ch = g.copy()
        np.copyto(bg_ch[oy0:oy1, ox0:ox1], half, where=on)
        r_ch = g.copy()
        np.copyto(r_ch[oy0:oy1, ox0:ox1], half + 127, where=on)
        img = cv2.merge((bg_ch, bg_ch, r_ch))
        k = f / self.scale  # full-res px -> debug image px
        lw = 1 if k < 0.6 else 2
        for trk in self.tracks:
            if not np.all(np.isfinite(trk.pos)):
                continue
            x, y = trk.pos * k
            cv2.circle(img, (int(x), int(y)), max(4, int(20 * k)), (0, 255, 0), lw)
            if np.isfinite(trk.heading):
                L = max(8.0, 40 * k)
                cv2.line(img, (int(x), int(y)), (int(x + L * np.cos(trk.heading)), int(y + L * np.sin(trk.heading))), (0, 255, 255), lw)
            cv2.putText(img, str(trk.id), (int(x) + 8, int(y) - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.8 if k >= 0.6 else 0.5, (255, 255, 0), lw)
        return img
