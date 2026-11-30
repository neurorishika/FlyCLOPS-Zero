"""Rig calibration (legacy FlyProjection methodology) with numeric verification.

    python scripts/run_calibration.py                 # interactive, real rig
    python scripts/run_calibration.py --auto-markers  # detect the 18 projected dots instead of clicking
    python scripts/run_calibration.py --simulate      # full dry run on a synthetic rig (no hardware)

Before starting: switch the camera's IR filter OFF (the camera must see the projected
light; the script checks this and refuses to continue otherwise), and switch it back ON
afterwards. The IR backlight is switched off during calibration and restored at the end.

Steps (as in legacy scripts/rig_configuration.py; see docs/legacy-flyprojection.md §3):
  1. Projector arena: move the mouse on the projector and click points on the edge of the
     lit arena (>=5; right click undoes; Enter finishes).
  2. Camera arena: the fitted circle is projected; click its edge in the camera image
     (>=4; 'q' finishes).
  3. Detail markers: numbered dots are projected; click them in the camera image in order
     (or --auto-markers).
  4. AprilTag -> coarse homography; chessboard -> H_refined (camera -> projector).
  5. Residual correction maps (homography and distortion) -> composite projector->camera map.
  6. Verification (new): a chessboard is drawn in *camera* space, projected through each
     candidate calibration and detected by the camera; the error is reported in px and mm.
     The method with the lower error is selected (override with --method).

Output: a new entry in the calibration store (or --out; simulated: a temp folder).
``--activate`` makes it the active calibration in the store (config.yaml is not edited). Previous values (arena circles, markers)
can be reused with --reuse-from <calibration.h5> (asked interactively otherwise).
"""

from __future__ import annotations

import argparse
import datetime
import os
import sys
import time

import cv2
import h5py
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from flyclopszero.calibration import legacy_method as L  # noqa: E402
from flyclopszero.calibration.model import Calibration, save_calibration  # noqa: E402
from flyclopszero.utils.config_loader import load_rig_config  # noqa: E402


def ask(q: str, default: bool = True) -> bool:
    """Ask a yes/no question on the terminal; an empty answer gives ``default``."""
    s = input(f"{q} [{'Y/n' if default else 'y/N'}] ").strip().lower()
    return default if not s else s.startswith("y")


# =========================================================================== display
class ProjectorDisplay:
    """Plain pygame window on the projector (software blits are fine for calibration)."""

    def __init__(self, size, position=(0, 0)):
        os.environ["SDL_VIDEO_WINDOW_POS"] = f"{position[0]},{position[1]}"
        os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
        import pygame

        self.pg = pygame
        pygame.init()
        self.size = tuple(size)
        self.screen = pygame.display.set_mode(self.size, pygame.NOFRAME)
        self.font = pygame.font.Font(None, 20)
        self.current = np.zeros((self.size[1], self.size[0], 3), np.uint8)

    def show(self, img: np.ndarray) -> None:
        """Show ``img`` (grey or RGB, projector size) full-window on the projector."""
        if img.ndim == 2:
            img = np.repeat(img[..., None], 3, axis=2)
        self.current = img
        surf = self.pg.surfarray.make_surface(np.ascontiguousarray(img.swapaxes(0, 1)))
        self.screen.blit(surf, (0, 0))
        self.pg.display.flip()
        self.pump()

    def pump(self):
        """Process pygame events; closing the window raises ``KeyboardInterrupt``."""
        for ev in self.pg.event.get():
            if ev.type == self.pg.QUIT:
                raise KeyboardInterrupt

    def click_circle(self) -> tuple:
        """Legacy step 1: operator clicks the edge of the lit arena on the projector."""
        pg = self.pg
        pts = []
        pg.mouse.set_visible(False)
        clock = pg.time.Clock()
        while True:
            for ev in pg.event.get():
                if ev.type == pg.QUIT:
                    raise KeyboardInterrupt
                if ev.type == pg.MOUSEBUTTONDOWN and ev.button == 1:
                    pts.append(pg.mouse.get_pos())
                elif ev.type == pg.MOUSEBUTTONDOWN and ev.button == 3 and pts:
                    pts.pop()
                elif ev.type == pg.KEYDOWN and ev.key in (pg.K_RETURN, pg.K_KP_ENTER) and len(pts) >= 5:
                    pg.mouse.set_visible(True)
                    return L.fit_circle(pts)
            mx, my = pg.mouse.get_pos()
            self.screen.fill((0, 0, 0))
            for p in pts:
                pg.draw.line(self.screen, (255, 255, 255), (p[0] - 5, p[1]), (p[0] + 5, p[1]), 2)
                pg.draw.line(self.screen, (255, 255, 255), (p[0], p[1] - 5), (p[0], p[1] + 5), 2)
            if len(pts) >= 3:
                c, r = L.fit_circle(pts)
                pg.draw.circle(self.screen, (255, 255, 255), c.astype(int), int(r), 2)
            pg.draw.line(self.screen, (255, 255, 255), (mx - 6, my), (mx + 6, my), 2)
            pg.draw.line(self.screen, (255, 255, 255), (mx, my - 6), (mx, my + 6), 2)
            self.screen.blit(self.font.render(f"({mx},{my}) points={len(pts)}  Enter=done  right-click=undo", True, (255, 255, 255)), (mx + 10, my))
            pg.display.flip()
            clock.tick(30)

    def close(self):
        """Close the pygame window."""
        self.pg.quit()


def click_points(img: np.ndarray, title: str, n_exact: int = None, n_min: int = 1, circle: bool = False) -> np.ndarray:
    """Click points in a (camera) image. Coordinates are in image pixels."""
    pts = []
    win = title

    def cb(ev, x, y, *_):
        """Mouse callback: left click adds a point, right click removes the last one."""
        if ev == cv2.EVENT_LBUTTONDOWN:
            pts.append((x, y))
        elif ev == cv2.EVENT_RBUTTONDOWN and pts:
            pts.pop()

    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(win, 1100, 1100)
    cv2.setMouseCallback(win, cb)
    base = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR) if img.ndim == 2 else img.copy()
    while True:
        vis = base.copy()
        for i, p in enumerate(pts):
            cv2.drawMarker(vis, p, (0, 255, 0), cv2.MARKER_CROSS, 40, 4)
            cv2.putText(vis, str(i), (p[0] + 12, p[1] - 12), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 0), 3)
        if circle and len(pts) >= 3:
            c, r = L.fit_circle(pts)
            cv2.circle(vis, tuple(int(v) for v in c), int(r), (0, 255, 255), 3)
        msg = f"{title}: {len(pts)}" + (f"/{n_exact}" if n_exact else "") + "  left=add right=undo  q=done"
        cv2.putText(vis, msg, (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 255, 255), 3)
        cv2.imshow(win, vis)
        k = cv2.waitKey(20) & 0xFF
        if n_exact and len(pts) == n_exact:
            cv2.imshow(win, vis)
            cv2.waitKey(400)
            break
        if k == ord("q") and len(pts) >= n_min and not n_exact:
            break
    cv2.destroyWindow(win)
    return np.array(pts, dtype=float)


def show(img, title, wait_ms=1500):
    """Show ``img`` in an OpenCV window for ``wait_ms`` ms, then close it."""
    cv2.namedWindow(title, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(title, 900, 900)
    cv2.imshow(title, img)
    cv2.waitKey(wait_ms)
    cv2.destroyWindow(title)


# =========================================================================== rig I/O
class RealRig:
    """The real rig for this CLI: opens the Basler camera at the calibration exposure
    and a pygame window on the projector, and switches the IR backlight plug off (if enabled),
    remembering whether it was on."""
    def __init__(self, cfg, exposure_us):
        from flyclopszero.camera.basler import BaslerCamera

        cam_cfg = dict(cfg["camera"])
        cam_cfg["exposure_us"] = exposure_us
        cam_cfg["fps"] = 0
        self.cam = BaslerCamera(cam_cfg)
        self.cam.open()
        d = cfg.get("display", {})
        self.display = ProjectorDisplay(cfg["_projector_size"], d.get("position", [0, 0]))
        self.ir = None
        ir = cfg.get("hardware", {}).get("ir_backlight", {})
        if ir.get("enabled"):
            from flyclopszero.io.power import KasaPlug

            self.ir = KasaPlug(ir["host"])
            self.ir_was_on = self.ir.state()
            print("IR backlight off for calibration:", "ok" if self.ir.set(False) else "FAILED")

    def capture(self, settle=1.0):
        """Process projector-window events, wait ``settle`` s, and return one camera snapshot."""
        self.display.pump()
        time.sleep(settle)
        return self.cam.snapshot()

    def close(self):
        """Close the camera and projector window; switch the IR backlight back on if it was on."""
        self.cam.close()
        self.display.close()
        if self.ir is not None and self.ir_was_on:
            print("IR backlight restored:", "ok" if self.ir.set(True) else "FAILED")


class SimulatedRig:
    """Ground-truth rig: camera sees the projector through H_true^-1 plus a smooth radial
    distortion. Used to test the whole procedure (and as a regression test)."""

    def __init__(self, cfg):
        self.proj_size = tuple(cfg["_projector_size"])
        self.cam_size = (int(cfg["camera"]["width"]), int(cfg["camera"]["height"]))
        # camera -> projector truth: scale ~0.37, rotation, offset; + radial term in projector space
        a = np.deg2rad(3.0)
        s = 0.37
        self.H_true = np.array([[s * np.cos(a), -s * np.sin(a), 140.0], [s * np.sin(a), s * np.cos(a), 25.0], [1e-6, -2e-6, 1.0]])
        self.k = 6e-7  # radial distortion of the projection around the projector centre
        self.display = None
        self.current = np.zeros((self.proj_size[1], self.proj_size[0], 3), np.uint8)
        self._build()

    def _distort(self, q):
        """drawn projector px -> where the light really lands (projector-equivalent px)."""
        c = np.array(self.proj_size) / 2
        d = q - c
        r2 = (d**2).sum(-1, keepdims=True)
        return c + d * (1 + self.k * r2)

    def _build(self):
        cw, ch = self.cam_size
        yy, xx = np.mgrid[0:ch, 0:cw].astype(np.float64)
        landed = L.apply_h(self.H_true, np.c_[xx.ravel(), yy.ravel()])  # camera px -> landed projector px
        # invert distortion numerically: find drawn q with distort(q) = landed
        q = landed.copy()
        for _ in range(8):
            q = q - (self._distort(q) - landed)
        self.map = q.reshape(ch, cw, 2).astype(np.float32)

    def show(self, img):
        """Set the simulated projector image (grey or RGB)."""
        if img.ndim == 2:
            img = np.repeat(img[..., None], 3, axis=2)
        self.current = img

    def capture(self, settle=0.0):
        """Simulated camera image of the current projector image (ground-truth warp, offset, gain and noise)."""
        g = cv2.cvtColor(self.current, cv2.COLOR_RGB2GRAY)
        cam = cv2.remap(g, self.map[..., 0], self.map[..., 1], cv2.INTER_LINEAR)
        cam = (40 + cam.astype(np.float32) * 0.6 + np.random.default_rng(0).normal(0, 2, cam.shape)).clip(0, 255).astype(np.uint8)
        return cam

    def cam_of_projector_point(self, q):
        """True camera px where drawn projector point(s) ``q`` land (distortion, then ``H_true`` inverse)."""
        landed = self._distort(np.asarray(q, float))
        return L.apply_h(np.linalg.inv(self.H_true), landed)

    def close(self):
        """Nothing to release."""
        pass


# =========================================================================== main
def main() -> int:
    """Run the legacy-method calibration (a projector-visibility check, then steps 1-6 of the module
    docstring) on the real rig or ``--simulate`` and write the ``.h5`` (``--out`` or a staging file).
    Real rig with a calibration store: also stored as a ``full`` entry (simulated: temp folder only).
    Real rig: Basler camera, projector window, IR backlight plug (off, restored at the end)."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--simulate", action="store_true")
    ap.add_argument("--auto-markers", action="store_true", help="detect projected dots instead of clicking them")
    ap.add_argument("--detail", type=int, default=6)
    ap.add_argument("--squares", type=int, default=20, help="chessboard squares per side (legacy 20)")
    ap.add_argument("--exposure-us", type=float, default=None, help="calibration exposure (legacy 40000)")
    ap.add_argument("--interpolation", default="cubic", choices=["cubic", "linear"])
    ap.add_argument("--ransac", action="store_true", help="robust H_refined fit (legacy: plain least squares)")
    ap.add_argument("--method", choices=["auto", "distortion", "homography"], default="auto")
    ap.add_argument("--reuse-from", default=None, help="calibration .h5 to offer previous arena circles / markers from")
    ap.add_argument("--activate", action="store_true", help="make the result the active calibration (calibration store)")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    os.chdir(ROOT)
    cfg = load_rig_config()
    cfg["_projector_size"] = (int(cfg.get("display", {}).get("projector_width", 1280)), int(cfg.get("display", {}).get("projector_height", 800)))
    cam_size = (int(cfg["camera"]["width"]), int(cfg["camera"]["height"]))
    exposure = args.exposure_us or float(cfg.get("calibration", {}).get("exposure_us", 40000))
    arena_mm = float(cfg.get("rig", {}).get("arena_radius_mm", 75.0))
    sim = args.simulate
    rig = SimulatedRig(cfg) if sim else RealRig(cfg, exposure)
    disp = rig if sim else rig.display
    P = cfg["_projector_size"]
    prev = {}
    reuse = args.reuse_from or (None if sim else cfg["rig"]["calibration"])
    if reuse and os.path.exists(reuse):
        with h5py.File(reuse, "r") as f:
            for k in ("projector_arena_center", "projector_arena_radius", "camera_arena_center", "camera_arena_radius", "camera_markers", "projector_markers"):
                if k in f.attrs:
                    prev[k] = np.asarray(f.attrs[k])
                elif k in f:
                    prev[k] = f[k][()]
    report = {}
    try:
        # ---------------- step 0: the camera must see visible light (IR filter OFF)
        if not sim:
            input("Switch the camera IR filter OFF (calibration needs to see the projector), then press Enter... ")
            while True:
                disp.show(np.zeros((P[1], P[0], 3), np.uint8))
                dark = rig.capture(1.0).astype(np.float32)
                disp.show(np.full((P[1], P[0], 3), 255, np.uint8))
                bright = rig.capture(1.0).astype(np.float32)
                contrast = float(np.percentile(bright - dark, 90))
                print(f"projector visibility check: 90th-percentile white-black difference = {contrast:.1f} grey levels")
                if contrast >= 20:
                    break
                if not ask("The camera barely sees the projector (IR filter still on? exposure too short?). Check and retry?"):
                    raise RuntimeError("camera cannot see the projector; aborting calibration")
            report["visibility_contrast"] = contrast

        # ---------------- step 1: projector arena
        if "projector_arena_center" in prev and not sim and ask(f"Reuse projector arena circle {prev['projector_arena_center'].round(1)}, r={float(prev['projector_arena_radius']):.1f}?"):
            pc, pr = prev["projector_arena_center"], float(prev["projector_arena_radius"])
        elif sim:
            pc, pr = np.array([P[0] / 2 - 120, P[1] / 2]), 350.0
        else:
            print("Step 1: click the edge of the lit arena on the projector (>=5 points, Enter to finish)")
            disp.show(np.full((P[1], P[0], 3), 255, np.uint8))
            pc, pr = rig.display.click_circle()
        print(f"projector arena: center {pc.round(2)}, radius {pr:.2f}")

        # ---------------- step 2: camera arena
        ring = np.zeros((P[1], P[0], 3), np.uint8)
        cv2.circle(ring, tuple(int(v) for v in pc), int(pr), (255, 255, 255), 2)
        if "camera_arena_center" in prev and not sim and ask(f"Reuse camera arena circle {prev['camera_arena_center'].round(1)}, r={float(prev['camera_arena_radius']):.1f}?"):
            cc, cr = prev["camera_arena_center"], float(prev["camera_arena_radius"])
        else:
            disp.show(ring)
            img = rig.capture(2.0)
            if sim:
                t = np.linspace(0, 2 * np.pi, 12, endpoint=False)
                pts = rig.cam_of_projector_point(np.c_[pc[0] + pr * np.cos(t), pc[1] + pr * np.sin(t)])
            else:
                print("Step 2: click points on the arena edge in the camera image (>=4, q to finish)")
                pts = click_points(img, "Camera arena edge", n_min=4, circle=True)
            cc, cr = L.fit_circle(pts)
        print(f"camera arena: center {cc.round(2)}, radius {cr:.2f} -> {arena_mm / cr:.5f} mm/px")

        # ---------------- step 3: detail markers
        d = args.detail
        proj_m = L.detail_markers(pc, pr, d)
        n_m = len(proj_m)
        if "camera_markers" in prev and not sim and len(prev["camera_markers"]) == n_m and ask("Reuse previously clicked camera markers?", default=False):
            cam_m = prev["camera_markers"]
        else:
            dots = np.zeros((P[1], P[0], 3), np.uint8)
            for i, m in enumerate(proj_m):
                cv2.circle(dots, tuple(int(v) for v in m), 3 if args.auto_markers else 2, (255, 255, 255), -1)
                if not args.auto_markers:
                    cv2.putText(dots, str(i), (int(m[0]) + 5, int(m[1]) + 15), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
            disp.show(dots)
            img = rig.capture(2.0)
            if sim:
                cam_m = rig.cam_of_projector_point(proj_m) + np.random.default_rng(1).normal(0, 0.5, (n_m, 2))
            elif args.auto_markers:
                cam_m = None  # resolved after the AprilTag step (needs the coarse homography)
                marker_img = img
            else:
                print(f"Step 3: click the {n_m} projected dots in index order (0 first)")
                cam_m = click_points(img, "Detail markers in order", n_exact=n_m)

        # ---------------- step 4a: AprilTag coarse homography
        tag = cv2.imread(os.path.join(ROOT, "assets", "apriltag.png"), cv2.IMREAD_GRAYSCALE)
        half = pr / np.sqrt(2)
        tag = cv2.resize(tag, (int(2 * half), int(2 * half)), interpolation=cv2.INTER_NEAREST)
        tag_screen = np.zeros((P[1], P[0]), np.uint8)
        x0, y0 = int(pc[0] - half), int(pc[1] - half)
        tag_screen[y0 : y0 + tag.shape[0], x0 : x0 + tag.shape[1]] = tag
        disp.show(tag_screen)
        proj_tag = L.detect_apriltag(tag_screen)
        cam_tag = None
        for attempt in range(20):
            img = rig.capture(0.3 if attempt else 1.5)
            cam_tag = L.detect_apriltag(L.preprocess(img))
            if cam_tag is not None:
                break
            print(f"  AprilTag not found in camera image (attempt {attempt + 1}/20)")
        if cam_tag is None or proj_tag is None:
            raise RuntimeError("AprilTag detection failed; check exposure / focus / IR off")
        H0, _ = L.homography(cam_tag, proj_tag)

        if cam_m is None:  # auto markers: predict with H0 and snap to detected dots
            th = L.preprocess(marker_img)
            n, lab, stats, cents = cv2.connectedComponentsWithStats(th)
            blobs = cents[1:][(stats[1:, cv2.CC_STAT_AREA] > 3) & (stats[1:, cv2.CC_STAT_AREA] < 2000)]
            pred = L.apply_h(np.linalg.inv(H0), proj_m)
            cam_m = np.empty_like(pred)
            for i, p in enumerate(pred):
                j = np.argmin(np.linalg.norm(blobs - p, axis=1))
                if np.linalg.norm(blobs[j] - p) > 40:
                    raise RuntimeError(f"marker {i}: no projected dot near the predicted position; use manual clicking")
                cam_m[i] = blobs[j]
            print(f"auto-detected {n_m} markers (mean snap distance {np.mean(np.linalg.norm(cam_m - pred, axis=1)):.1f} px)")

        # ---------------- step 4b: chessboard -> H_refined
        n = args.squares
        board, _ = L.chessboard_image(P, pc, pr, n)
        disp.show(board)
        proj_corners = L.find_chessboard(board, n)
        cam_corners = None
        for attempt in range(20):
            img = rig.capture(0.3 if attempt else 1.0)
            warped = cv2.warpPerspective(L.preprocess(img), H0, P)
            found = L.find_chessboard(warped, n)
            if found is not None:
                found = L.align_corner_order(proj_corners, found, n)
                cam_corners = L.apply_h(np.linalg.inv(H0), found)
                break
            print(f"  chessboard not found (attempt {attempt + 1}/20)")
        if cam_corners is None or proj_corners is None:
            raise RuntimeError("chessboard detection failed")
        H_refined, rms_h = L.homography(cam_corners, proj_corners, ransac=args.ransac)
        report["H_refined_rms_proj_px"] = rms_h
        print(f"H_refined: chessboard reprojection RMS {rms_h:.3f} projector px")

        # ---------------- step 5: residual correction + maps
        icam = L.interpolate_rings(cam_m, d)
        iproj = L.interpolate_rings(proj_m, d)
        observed = L.apply_h(H_refined, icam)
        H_pdc, rms_pdc = L.homography(observed, iproj)
        report["marker_residual_rms_proj_px"] = float(np.sqrt(np.mean(np.sum((observed - iproj) ** 2, axis=1))))
        maps = {
            "distortion": L.build_proj_to_cam(H_refined, P, cam_size, "distortion", iproj, observed, interpolation=args.interpolation),
            "homography": L.build_proj_to_cam(H_refined, P, cam_size, "homography", H_pdc=H_pdc),
        }

        # ---------------- step 6: verification
        cam_board, expect = L.camera_space_chessboard(cam_size, cc, cr, 12)
        errors = {}
        for method, p2c in maps.items():
            disp.show(L.warp_to_projector(cam_board, p2c))
            img = rig.capture(1.0)
            found = L.find_chessboard(L.preprocess(img), 12)
            if found is None:
                errors[method] = None
                print(f"verification [{method}]: chessboard not detected")
                continue
            found = L.align_corner_order(expect, found, 12)
            err = np.linalg.norm(found - expect, axis=1)
            errors[method] = {"rms_px": float(np.sqrt(np.mean(err**2))), "max_px": float(err.max()), "rms_mm": float(np.sqrt(np.mean(err**2)) * arena_mm / cr)}
            print(f"verification [{method}]: RMS {errors[method]['rms_px']:.2f} px ({errors[method]['rms_mm']:.3f} mm), max {errors[method]['max_px']:.2f} px")
            if sim:
                truth = rig.cam_of_projector_point  # noqa: F841 (kept for debugging)
        report["verification"] = errors
        ok_methods = {m: e["rms_px"] for m, e in errors.items() if e}
        method = args.method if args.method != "auto" else (min(ok_methods, key=ok_methods.get) if ok_methods else "distortion")
        print(f"selected method: {method}")

        # ---------------- save
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        if args.out:
            out = args.out
        else:  # staged: moved into the calibration store below; simulated ones to a temp folder
            import tempfile

            from flyclopszero.calibration.store import store_from_config as _sfc

            _st = _sfc(cfg)
            stage = (os.path.join(tempfile.gettempdir(), "flyclops-calibrations-sim") if sim else
                     os.path.join(_st.root, ".incoming") if _st is not None and _st.exists() else "calibrations")
            os.makedirs(stage, exist_ok=True)
            out = os.path.join(stage, f"calibration_{stamp}{'_sim' if sim else ''}.h5")
        cal = Calibration(camera_size=cam_size, projector_size=P, arena_center_px=np.asarray(cc), arena_radius_px=float(cr), arena_radius_mm=arena_mm, proj_to_cam=maps[method], method=method)
        attrs = {
            "camera_offset_x": int(cfg["camera"].get("offset_x", 0)),
            "camera_offset_y": int(cfg["camera"].get("offset_y", 0)),
            "calibration_exposure_us": exposure,
            "projector_arena_center": np.asarray(pc),
            "projector_arena_radius": float(pr),
            "camera_arena_center": np.asarray(cc),
            "camera_arena_radius": float(cr),
            "detail": d,
            "chessboard_squares": n,
            "H0_apriltag": H0,
            "H_refined": H_refined,
            "H_projector_distortion_corrected": H_pdc,
            "created": stamp,
            "simulated": sim,
            "report": str(report),
        }
        save_calibration(out, cal, attrs)
        with h5py.File(out, "a") as f:
            f["camera_markers"] = cam_m
            f["projector_markers"] = proj_m
            f["interpolated_camera_markers"] = icam
            f["interpolated_projector_markers"] = iproj
            f["observed_markers"] = observed
            for m, p2c in maps.items():
                f.create_dataset(f"proj_to_cam_{m}", data=p2c, compression="gzip", compression_opts=4)
        print(f"saved {out}")
        from flyclopszero.calibration.store import store_from_config

        store = store_from_config(cfg)
        if not sim and store is not None and store.exists():
            cid = store.add(out, "full", status="active" if args.activate else "candidate", notes="scripts/run_calibration.py (older CLI)",
                            move=not args.out)  # the default output is only staging; --out keeps its file
            print(f"stored as {cid}" + (" (ACTIVE)" if args.activate else " (candidate)"))
        elif args.activate and not sim:
            print("no calibration store (rig.state_dir): not activated")
        return 0
    finally:
        rig.close()
        if not sim:
            cv2.destroyAllWindows()
            print("\n>>> Remember to switch the camera IR filter back ON before running experiments. <<<")


if __name__ == "__main__":
    sys.exit(main())
