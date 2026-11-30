"""Convert the legacy FlyProjection rig_config.json into a native FlyCLOPS-Zero calibration.

    python scripts/import_legacy_calibration.py \
        /mnt/sda1/Rishika/FlyProjection/configs/rig_config.json \
        legacy_<date>.h5 [--method distortion|homography|none]

Then store it: python scripts/calibrations.py add legacy_<date>.h5 --kind imported [--activate]

The output (~a few MB) holds the composed projector->camera backward map plus arena
geometry and the camera ROI/exposure the calibration was made with. The runtime
checks the ROI against config.yaml and refuses to run on a mismatch.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from flyclopszero.calibration.model import Calibration, compose_maps, save_calibration  # noqa: E402


def main() -> None:
    """Read the legacy ``rig_config.json``, compose its maps (``--method``) into one projector->camera
    map, and write a calibration ``.h5`` to ``output`` with the arena geometry, ROI, exposures and
    legacy markers. Does not add it to the calibration store; no hardware."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rig_config")
    ap.add_argument("output")
    ap.add_argument("--method", default=None, help="projector correction (default: the one chosen in the legacy file)")
    args = ap.parse_args()

    print(f"loading {args.rig_config} ...")
    d = json.load(open(args.rig_config))
    method = args.method or d.get("projector_correction_method", "distortion")
    m1x, m1y = np.asarray(d["H_refined_mapx"]), np.asarray(d["H_refined_mapy"])
    if method == "none":
        yy, xx = np.mgrid[0 : m1x.shape[0], 0 : m1x.shape[1]].astype(np.float32)
        p2c = compose_maps(m1x, m1y, xx, yy)
    else:
        pre = f"H_projector_distortion_corrected_{method}"
        p2c = compose_maps(m1x, m1y, np.asarray(d[pre + "_mapx"]), np.asarray(d[pre + "_mapy"]))

    cal = Calibration(
        camera_size=(int(d["camera_width"]), int(d["camera_height"])),
        projector_size=(int(d["projector_width"]), int(d["projector_height"])),
        arena_center_px=np.asarray(d["camera_space_arena_center"], dtype=np.float64),
        arena_radius_px=float(d["camera_space_arena_radius"]),
        arena_radius_mm=float(d["physical_arena_radius"]),
        proj_to_cam=p2c,
        method=f"legacy-{method}",
    )
    extra = {
        "camera_offset_x": int(d["camera_offset_x"]),
        "camera_offset_y": int(d["camera_offset_y"]),
        "calibration_exposure_us": int(d["calibration_exposure_time"]),
        "experiment_exposure_us": int(d["experiment_exposure_time"]),
        "projector_space_arena_center": np.asarray(d["projector_space_arena_center"], dtype=np.float64),
        "projector_space_arena_radius": float(d["projector_space_arena_radius"]),
        "H_refined": np.asarray(d["H_refined"], dtype=np.float64),
        "H_projector_distortion_corrected": np.asarray(d["H_projector_distortion_corrected"], dtype=np.float64),
        # names used by scripts/run_calibration.py (--reuse-from)
        "projector_arena_center": np.asarray(d["projector_space_arena_center"], dtype=np.float64),
        "projector_arena_radius": float(d["projector_space_arena_radius"]),
        "camera_arena_center": np.asarray(d["camera_space_arena_center"], dtype=np.float64),
        "camera_arena_radius": float(d["camera_space_arena_radius"]),
        "detail": int(d.get("calibration_detail", 6)),
        "source_file": os.path.abspath(args.rig_config),
        "source_mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(os.path.getmtime(args.rig_config))),
        "imported_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    save_calibration(args.output, cal, extra)
    import h5py

    with h5py.File(args.output, "a") as f:
        f["camera_markers"] = np.asarray(d["projection_space_detail_markers"], dtype=np.float64)
        f["projector_markers"] = np.asarray(d["projector_space_detail_markers"], dtype=np.float64)
        f["interpolated_camera_markers"] = np.asarray(d["interpolated_projection_space_detail_markers"], dtype=np.float64)
        f["interpolated_projector_markers"] = np.asarray(d["interpolated_projector_space_detail_markers"], dtype=np.float64)
    valid = (p2c[..., 0] >= 0).mean()
    print(
        f"wrote {args.output} ({os.path.getsize(args.output)/1e6:.1f} MB): method={method} "
        f"arena r={cal.arena_radius_px:.1f}px ({cal.mm_per_px:.5f} mm/px) roi offset="
        f"({extra['camera_offset_x']},{extra['camera_offset_y']}) valid projector px={valid:.1%}"
    )


if __name__ == "__main__":
    main()
