"""Rig geometry: camera pixels <-> arena millimetres <-> projector pixels.

World frame ("arena mm"): origin at the arena centre, x/y axes parallel to the camera
image axes (x right, y down), units mm. Experiments work exclusively in this frame.

Projection uses a single dense *backward* map ``proj_to_cam`` (projector h×w×2,
float32): for every projector pixel, the camera-pixel coordinate whose content it
should show. It is the composition of the legacy two-stage chain
``remap(remap(cam_img, H_refined_map), <correction>_map)``, i.e.
``C(q) = H_refined_map(correction_map(q))``, computed once at load. Invalid pixels
(outside the calibrated region) hold -1.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import h5py
import numpy as np

INVALID = -1.0


@dataclass
class Calibration:
    """Camera px <-> arena mm conversion and the projector warp of one calibration.

    Camera px are pixels of the tracked camera frame (the sensor ROI recorded in
    ``camera_offset``), not full-sensor px. Arena mm have their origin at
    ``arena_center_px`` (the machined rim) with axes parallel to the camera image; the
    scale is ``arena_radius_mm / arena_radius_px``. ``proj_to_cam`` maps each projector px
    to the camera px it should show (-1 = invalid). Only this class converts between
    camera px and mm. Loaded by :func:`load_calibration`, written by
    :func:`save_calibration`.
    """

    camera_size: Tuple[int, int]  # (width, height) of the tracked camera frame
    projector_size: Tuple[int, int]  # (width, height)
    arena_center_px: np.ndarray  # camera px
    arena_radius_px: float
    arena_radius_mm: float
    proj_to_cam: np.ndarray  # (proj_h, proj_w, 2) float32 backward map
    source: str = ""
    sha1: str = ""
    method: str = ""
    camera_offset: Optional[Tuple[int, int]] = None  # sensor ROI offset the calibration was made with
    # Uniformity (flat-field) correction, see calibration/uniformity.py. Current model ("lut",
    # correct at every drive level): linear-light gain + measured response table per channel.
    flatfield_gain: Optional[np.ndarray] = None  # (proj_h, proj_w, 3) linear-light gain in (0, 1]
    flatfield_response: Optional[np.ndarray] = None  # (3, N) response R(i/(N-1)), R(0)=0, R(1)=1
    # Old model ("powerlaw", files before 2026-11-30; exact at full drive only):
    flatfield: Optional[np.ndarray] = None  # (proj_h, proj_w, 3) per-pixel full-drive level ** gamma
    flatfield_gamma: Optional[np.ndarray] = None  # (3,) power-law exponent per channel
    # The arena circle above is the MACHINED rim (defines arena_radius_mm, centre, tracking area).
    # The sprayed coating (the only surface the projection is calibrated on, and the edge the IR
    # backlight shows) is slightly smaller: stimuli are clipped to it and the in-run arena check
    # compares the IR edge with it. None = same as the arena circle (older calibrations).
    coating_center_px: Optional[np.ndarray] = None
    coating_radius_px: Optional[float] = None

    @property
    def flatfield_mode(self) -> Optional[str]:
        """"lut" (all drive levels), "powerlaw" (old files: full drive only) or None."""
        if self.flatfield_gain is not None and self.flatfield_response is not None:
            return "lut"
        if self.flatfield is not None and self.flatfield_gamma is not None:
            return "powerlaw"
        return None

    @property
    def mask_center_px(self) -> np.ndarray:
        """Centre (camera px) of the stimulus mask: the coating edge, else the arena circle."""
        return self.arena_center_px if self.coating_center_px is None else np.asarray(self.coating_center_px, np.float64)

    @property
    def mask_radius_px(self) -> float:
        """Radius (camera px) of the stimulus mask: the coating edge, else the arena circle.

        The renderer clips stimuli to this circle; the arena checks compare the IR edge with it.
        """
        return self.arena_radius_px if self.coating_radius_px is None else float(self.coating_radius_px)

    def check_camera_roi(self, cam_cfg: dict) -> None:
        """Raise if the configured camera ROI differs from the calibration's."""
        size = (int(cam_cfg.get("width", 0)), int(cam_cfg.get("height", 0)))
        if size != tuple(self.camera_size):
            raise ValueError(f"camera size {size} != calibration camera size {tuple(self.camera_size)}")
        if self.camera_offset is not None:
            off = (int(cam_cfg.get("offset_x", 0)), int(cam_cfg.get("offset_y", 0)))
            if off != tuple(self.camera_offset):
                raise ValueError(
                    f"camera ROI offset {off} != calibration offset {tuple(self.camera_offset)}; "
                    "for a calibration in the store the ROI comes from it (check --set camera.offset_*); for a file outside "
                    "the store fix config.yaml camera.offset_x/offset_y; or recalibrate"
                )

    # ------------------------------------------------------------- unit helpers
    @property
    def mm_per_px(self) -> float:
        """Arena mm per camera px (``arena_radius_mm / arena_radius_px``)."""
        return self.arena_radius_mm / self.arena_radius_px

    @property
    def px_per_mm(self) -> float:
        """Camera px per arena mm (inverse of :attr:`mm_per_px`)."""
        return self.arena_radius_px / self.arena_radius_mm

    def px_to_mm(self, xy_px) -> np.ndarray:
        """Camera px (ROI frame) to arena mm; ``xy_px`` is ``(..., 2)`` (x, y)."""
        return (np.asarray(xy_px, dtype=np.float64) - self.arena_center_px) * self.mm_per_px

    def mm_to_px(self, xy_mm) -> np.ndarray:
        """Arena mm to camera px (ROI frame); ``xy_mm`` is ``(..., 2)`` (x, y)."""
        return np.asarray(xy_mm, dtype=np.float64) * self.px_per_mm + self.arena_center_px

    def scaled(self, factor: float) -> "Calibration":
        """Calibration for camera frames downscaled by ``factor`` (e.g. 2 -> 1024²)."""
        return Calibration(
            camera_size=(int(self.camera_size[0] / factor), int(self.camera_size[1] / factor)),
            projector_size=self.projector_size,
            arena_center_px=self.arena_center_px / factor,
            arena_radius_px=self.arena_radius_px / factor,
            arena_radius_mm=self.arena_radius_mm,
            proj_to_cam=np.where(self.proj_to_cam >= 0, self.proj_to_cam / factor, INVALID).astype(np.float32),
            source=self.source,
            sha1=self.sha1,
            method=self.method,
            coating_center_px=None if self.coating_center_px is None else np.asarray(self.coating_center_px) / factor,
            coating_radius_px=None if self.coating_radius_px is None else self.coating_radius_px / factor,
        )

    def summary(self) -> dict:
        """JSON-ready description of the calibration (geometry, source, sha1, flat-field mode).

        Stored under ``calibration`` in ``session.json``. Excludes the maps themselves;
        ``valid_projector_fraction`` is the share of projector px with a valid ``proj_to_cam``.
        """
        return {
            "source": self.source,
            "sha1": self.sha1,
            "method": self.method,
            "camera_size": list(self.camera_size),
            "projector_size": list(self.projector_size),
            "arena_center_px": self.arena_center_px.tolist(),
            "arena_radius_px": self.arena_radius_px,
            "arena_radius_mm": self.arena_radius_mm,
            "mm_per_px": self.mm_per_px,
            "camera_offset": list(self.camera_offset) if self.camera_offset else None,
            "valid_projector_fraction": float((self.proj_to_cam[..., 0] >= 0).mean()),
            "coating_center_px": None if self.coating_center_px is None else np.asarray(self.coating_center_px).tolist(),
            "coating_radius_px": self.coating_radius_px,
            "flatfield": self.flatfield_mode is not None,
            "flatfield_mode": self.flatfield_mode,
            "flatfield_gamma": None if self.flatfield_gamma is None else list(map(float, self.flatfield_gamma)),
        }


def _clean(a: np.ndarray) -> np.ndarray:
    return np.nan_to_num(np.asarray(a, dtype=np.float32), nan=-1e4, posinf=-1e4, neginf=-1e4)


def compose_maps(m1x, m1y, m2x, m2y) -> np.ndarray:
    """C(q) = M1(M2(q)) for cv2.remap-style backward maps (NaN = invalid)."""
    m1x, m1y, m2x, m2y = map(_clean, (m1x, m1y, m2x, m2y))
    cx = cv2.remap(m1x, m2x, m2y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=-1e4)
    cy = cv2.remap(m1y, m2x, m2y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=-1e4)
    out = np.stack([cx, cy], axis=-1)
    bad = (cx < 0) | (cy < 0) | (m2x < 0) | (m2y < 0)
    out[bad] = INVALID
    return out.astype(np.float32)


def _sha1(path: str) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_run_calibration(cfg: dict) -> Calibration:
    """The run's calibration in a stage process. Refuses a file that differs from the one the
    supervisor loaded (``cfg["_calibration_sha1"]``): e.g. the wizard activated a new
    calibration while a run was starting, so stages would disagree on geometry."""
    cal = load_calibration(cfg["rig"]["calibration"], method=cfg["rig"].get("calibration_method"))
    want = cfg.get("_calibration_sha1")
    if want and cal.sha1 != want:
        raise RuntimeError(f"calibration {cfg['rig']['calibration']} changed since the run was prepared "
                           f"(sha1 {cal.sha1[:12]} != {want[:12]}); not starting")
    return cal


def load_calibration(path: str, method: Optional[str] = None, camera_size=(2048, 2048)) -> Calibration:
    """Load a calibration file.

    Supports the native format (``proj_to_cam`` dataset, written by
    :func:`save_calibration`) and the legacy FlyProjection conversion (``calib.h5`` with
    ``H_refined_mapx`` + ``H_projector_distortion_corrected_<method>_map*``).
    """
    with h5py.File(path, "r") as f:
        if "proj_to_cam" in f:
            p2c = f["proj_to_cam"][()].astype(np.float32)
            return Calibration(
                camera_size=tuple(int(v) for v in f.attrs["camera_size"]),
                projector_size=(p2c.shape[1], p2c.shape[0]),
                arena_center_px=np.asarray(f.attrs["arena_center_px"], dtype=np.float64),
                arena_radius_px=float(f.attrs["arena_radius_px"]),
                arena_radius_mm=float(f.attrs["arena_radius_mm"]),
                proj_to_cam=p2c,
                source=path,
                sha1=_sha1(path),
                method=str(f.attrs.get("method", "native")),
                camera_offset=(
                    (int(f.attrs["camera_offset_x"]), int(f.attrs["camera_offset_y"]))
                    if "camera_offset_x" in f.attrs
                    else None
                ),
                flatfield=f["flatfield"][()].astype(np.float32) if "flatfield" in f else None,
                flatfield_gamma=np.asarray(f.attrs["flatfield_gamma"], dtype=np.float64) if "flatfield_gamma" in f.attrs else None,
                flatfield_gain=f["flatfield_gain"][()].astype(np.float32) if "flatfield_gain" in f else None,
                flatfield_response=f["flatfield_response"][()].astype(np.float32) if "flatfield_response" in f else None,
                coating_center_px=np.asarray(f.attrs["coating_center_px"], dtype=np.float64) if "coating_center_px" in f.attrs else None,
                coating_radius_px=float(f.attrs["coating_radius_px"]) if "coating_radius_px" in f.attrs else None,
            )

        def s(key):
            """Read scalar dataset ``key`` from the file, decoding bytes to str."""
            v = f[key][()]
            return v.decode() if isinstance(v, bytes) else v

        method = method or (s("projector_correction_method") if "projector_correction_method" in f else "distortion")
        m1x, m1y = f["H_refined_mapx"][()], f["H_refined_mapy"][()]
        prefix = f"H_projector_distortion_corrected_{method}"
        if method == "none":
            p2c = compose_maps(m1x, m1y, *np.meshgrid(np.arange(m1x.shape[1]), np.arange(m1x.shape[0])))
        else:
            p2c = compose_maps(m1x, m1y, f[prefix + "_mapx"][()], f[prefix + "_mapy"][()])
        return Calibration(
            camera_size=tuple(camera_size),
            projector_size=(m1x.shape[1], m1x.shape[0]),
            arena_center_px=np.asarray(f["camera_space_arena_center"][()], dtype=np.float64),
            arena_radius_px=float(f["camera_space_arena_radius"][()]),
            arena_radius_mm=float(f["physical_arena_radius"][()]),
            proj_to_cam=p2c,
            source=path,
            sha1=_sha1(path),
            method=f"legacy-{method}",
        )


def save_calibration(path: str, cal: Calibration, extra_attrs: Optional[dict] = None) -> None:
    """Write ``cal`` to ``path`` in the native HDF5 format (overwrites the file).

    Writes ``proj_to_cam`` (gzip), the arena and coating circles as attributes and, if
    present, the flat-field datasets of either model. ``camera_offset`` is not written from
    ``cal``: callers pass it as ``camera_offset_x``/``camera_offset_y`` in ``extra_attrs``,
    which are stored as file attributes verbatim.
    """
    with h5py.File(path, "w") as f:
        f.create_dataset("proj_to_cam", data=cal.proj_to_cam.astype(np.float32), compression="gzip", compression_opts=4)
        f.attrs["camera_size"] = list(cal.camera_size)
        f.attrs["arena_center_px"] = cal.arena_center_px
        f.attrs["arena_radius_px"] = cal.arena_radius_px
        f.attrs["arena_radius_mm"] = cal.arena_radius_mm
        f.attrs["method"] = cal.method or "native"
        if cal.coating_radius_px is not None:
            f.attrs["coating_center_px"] = np.asarray(cal.coating_center_px, dtype=np.float64)
            f.attrs["coating_radius_px"] = float(cal.coating_radius_px)
        if cal.flatfield_gain is not None:
            f.create_dataset("flatfield_gain", data=cal.flatfield_gain.astype(np.float32), compression="gzip", compression_opts=4)
            f.create_dataset("flatfield_response", data=np.asarray(cal.flatfield_response, np.float32))
        if cal.flatfield is not None:
            f.create_dataset("flatfield", data=cal.flatfield.astype(np.float32), compression="gzip", compression_opts=4)
            f.attrs["flatfield_gamma"] = np.asarray(cal.flatfield_gamma, dtype=np.float64)
        for k, v in (extra_attrs or {}).items():
            f.attrs[k] = v
