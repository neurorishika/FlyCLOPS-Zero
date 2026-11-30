"""Focus aid for the projector and the camera.

    python scripts/run_focus.py               # projector grid + live camera with sharpness score
    python scripts/run_focus.py --no-camera   # projector grid only (legacy scripts/focus.py)

Projector: a 50-px white grid on black (legacy pattern) at the configured projector
position/size. Camera: live view (experiment exposure, IR backlight on) with the variance
of the Laplacian inside the arena as a sharpness score — turn the lens to maximise it.
Keys: q/Esc quit, g toggle grid, +/- change exposure.
"""

import argparse
import os
import sys
import time

import cv2
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
from flyclopszero.utils.config_loader import load_rig_config  # noqa: E402


def grid(size, step=50):
    """A black RGB image of ``size`` (w, h) with white lines every ``step`` px (the legacy focus grid)."""
    w, h = size
    img = np.zeros((h, w, 3), np.uint8)
    img[:, ::step] = 255
    img[::step, :] = 255
    return img


def main():
    """Show the grid full-screen on the projector (pygame window at ``display.position``) and, unless
    ``--no-camera``, open the Basler camera, switch the IR backlight plug on (if enabled) and show
    the live view with its sharpness score. On exit closes the camera and switches the plug off
    (if ``off_at_end``). Writes no files."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-camera", action="store_true")
    ap.add_argument("--step", type=int, default=50)
    args = ap.parse_args()
    os.chdir(ROOT)
    cfg = load_rig_config()
    d = cfg.get("display", {})
    size = (int(d.get("projector_width", 1280)), int(d.get("projector_height", 800)))
    os.environ["SDL_VIDEO_WINDOW_POS"] = "{},{}".format(*d.get("position", [0, 0]))
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    import pygame

    pygame.init()
    screen = pygame.display.set_mode(size, pygame.NOFRAME)
    show_grid = True

    def blit(img):
        """Show image ``img`` full-screen on the projector window."""
        screen.blit(pygame.surfarray.make_surface(np.ascontiguousarray(img.swapaxes(0, 1))), (0, 0))
        pygame.display.flip()

    blit(grid(size, args.step))
    cam = None
    plug = None
    if not args.no_camera:
        from flyclopszero.camera.basler import BaslerCamera

        c = dict(cfg["camera"])
        cam = BaslerCamera(c)
        cam.open()
        exposure = float(c.get("exposure_us", 9000))
        ir = cfg.get("hardware", {}).get("ir_backlight", {})
        if ir.get("enabled"):
            from flyclopszero.io.power import KasaPlug

            plug = KasaPlug(ir["host"])
            plug.set(True)
        cv2.namedWindow("camera focus", cv2.WINDOW_NORMAL)
        cv2.resizeWindow("camera focus", 900, 900)
        h, w = cam.shape
        mask = np.zeros((h, w), np.uint8)
        cv2.circle(mask, (w // 2, h // 2), int(min(h, w) * 0.45), 1, -1)
        best = 0.0
    try:
        while True:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    return 0
            if cam is None:
                time.sleep(0.05)
                continue
            g = cam.grab(1.0)
            if g is None:
                continue
            img = g.frame.copy()
            cam.release()
            lap = cv2.Laplacian(img, cv2.CV_32F)
            score = float(lap[mask > 0].var())
            best = max(best, score)
            vis = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
            cv2.putText(vis, f"sharpness {score:8.1f}  (best {best:8.1f})  exposure {exposure:.0f}us", (30, 70), cv2.FONT_HERSHEY_SIMPLEX, 2, (0, 255, 0), 4)
            bar = int(min(1.0, score / max(best, 1e-6)) * (vis.shape[1] - 60))
            cv2.rectangle(vis, (30, 100), (30 + bar, 140), (0, 255, 0), -1)
            cv2.imshow("camera focus", vis)
            k = cv2.waitKey(1) & 0xFF
            if k in (ord("q"), 27):
                return 0
            if k == ord("g"):
                show_grid = not show_grid
                blit(grid(size, args.step) if show_grid else np.zeros((size[1], size[0], 3), np.uint8))
            if k in (ord("+"), ord("=")):
                exposure *= 1.25
                cam.set_exposure(exposure)
            if k == ord("-"):
                exposure /= 1.25
                cam.set_exposure(exposure)
    finally:
        if cam is not None:
            cam.close()
        if plug is not None and cfg["hardware"]["ir_backlight"].get("off_at_end", True):
            plug.set(False)
        pygame.quit()


if __name__ == "__main__":
    sys.exit(main())
