"""Check that the physical arena matches the active calibration (IR backlight on, camera IR filter).

    python scripts/check_arena.py [--frames 30] [--image path.png]

Grabs frames, takes their per-pixel max (removes flies), detects the arena edge and reports the
offset of its centre / radius from the calibration in mm. Also run automatically by every
experiment (tracker stage, event ``arena_check`` in data.h5).
"""

import argparse
import os
import sys

import cv2
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from flyclopszero.calibration.legacy_method import detect_arena_edge  # noqa: E402
from flyclopszero.calibration.model import load_calibration  # noqa: E402
from flyclopszero.utils.config_loader import load_rig_config  # noqa: E402


def main():
    """Grab ``--frames`` camera frames (or read ``--image``), take their max, detect the arena edge
    and print its offset from the calibration's coating edge; ``--save`` writes an overlay image.
    Opens the Basler camera unless ``--image`` is given. Returns 0, 1 (no image/edge) or 2 (> 1 mm off)."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--frames", type=int, default=30)
    ap.add_argument("--image", help="use an image file instead of the camera")
    ap.add_argument("--save", help="write an overlay image here")
    a = ap.parse_args()
    os.chdir(ROOT)
    cfg = load_rig_config()
    cal = load_calibration(cfg["rig"]["calibration"], method=cfg["rig"].get("calibration_method"))
    if a.image:
        img = cv2.imread(a.image, cv2.IMREAD_GRAYSCALE)
    else:
        from flyclopszero.camera.basler import BaslerCamera

        cam = BaslerCamera(dict(cfg["camera"], fps=0))
        cam.open()
        img = None
        try:
            for _ in range(a.frames):
                g = cam.grab(2.0)
                if g is None:
                    continue
                img = g.frame.copy() if img is None else np.maximum(img, g.frame)
                cam.release()
        finally:
            cam.close()
    if img is None or img.ndim != 2 or min(img.shape) < 100:
        print("no usable image")
        return 1
    res = detect_arena_edge(img, guess_center=cal.mask_center_px, polarity=+1, r_expect=cal.mask_radius_px, window_px=40.0)
    if res is None:
        print("arena edge not found")
        return 1
    c, r, pts = res
    off = np.hypot(*(c - cal.mask_center_px)) * cal.mm_per_px
    print(f"calibration : coating edge center {np.round(cal.mask_center_px, 1)}, r {cal.mask_radius_px:.1f} px (machined rim r {cal.arena_radius_px:.1f})")
    print(f"detected    : center {c.round(1)}, r {r:.1f} px ({len(pts)} edge points)")
    print(f"offset      : {off:.2f} mm (dx {(c[0] - cal.mask_center_px[0]) * cal.mm_per_px:+.2f}, dy {(c[1] - cal.mask_center_px[1]) * cal.mm_per_px:+.2f}), radius {(r - cal.mask_radius_px) * cal.mm_per_px:+.2f} mm")
    dr = abs(r - cal.mask_radius_px) * cal.mm_per_px
    print("OK" if off <= 1.0 and dr <= 1.0 else "WARNING: arena does not match the calibration (moved arena / camera ROI / stale calibration) -> recalibrate")
    if a.save:
        v = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        cv2.circle(v, tuple(int(x) for x in cal.mask_center_px), int(cal.mask_radius_px), (0, 0, 255), 3)
        cv2.circle(v, tuple(int(x) for x in c), int(r), (0, 255, 0), 3)
        cv2.imwrite(a.save, v)
    return 0 if off <= 1.0 else 2


if __name__ == "__main__":
    sys.exit(main())
