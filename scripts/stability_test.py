"""Projection stability test against the ACTIVE calibration (no wizard needed).

    python scripts/stability_test.py [--minutes 20] [--interval 30] [--load white|dark] [--calibration F]

Rig state: camera and projector polarisers in (the camera must see the projector), IR
backlight is switched off automatically. Keeps the calibration's map fixed and re-measures the
held-out dot lattice every ``--interval`` seconds; each check is split into shift / scale /
rotation (projector drift: heat, focus, bumps) and remainder (map error). Between checks the
projector shows full white (``--load white``, the heat load of calibration) or black.

Writes stability_<time>.csv (calibration store logs/) and a plot next to it (.png). Ctrl+C stops early
and keeps what was measured.
"""

import argparse
import os
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))


def main() -> int:
    """Run ``CalibrationEngine.stability_test`` on the real rig: projector window on the
    ``display.sync_display`` screen, Basler camera, IR backlight switched off. Writes
    ``stability_<time>.log``, ``.csv`` and ``.png`` into the calibration store's ``logs/``
    (``calibrations/logs`` without a store)."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--minutes", type=float, default=20.0)
    ap.add_argument("--interval", type=float, default=30.0, help="seconds between checks")
    ap.add_argument("--load", default="white", help="dark | white | white50 | blue | red | magenta ... (shown between checks)")
    ap.add_argument("--sequence", default=None,
                    help='load sweep, e.g. "dark:300,white25:300,white50:300,white:300,blue:300,dark:300" (load:seconds); overrides --minutes/--load')
    ap.add_argument("--calibration", default=None, help="store id or file (default: the active calibration)")
    args = ap.parse_args()
    os.chdir(ROOT)

    import cv2
    import numpy as np
    from PySide2 import QtWidgets

    from flyclopszero.calibration.gui import ProjectorWindow, stability_plot
    from flyclopszero.calibration.model import load_calibration
    from flyclopszero.calibration.procedure import CalibrationEngine
    from flyclopszero.calibration.rig import RealRig
    from flyclopszero.utils.config_loader import load_rig_config

    cfg = load_rig_config()
    cam_cfg = dict(cfg["camera"])
    dcfg = cfg.get("display", {})
    proj_size = (int(dcfg.get("projector_width", 1280)), int(dcfg.get("projector_height", 800)))
    from flyclopszero.calibration.store import store_from_config

    store = store_from_config(cfg)
    store = store if store is not None and store.exists() else None
    cal_path = store.resolve(args.calibration) if store is not None else (args.calibration or cfg["rig"]["calibration"])
    logs_dir = store.logs_dir() if store is not None else os.path.join("calibrations", "logs")
    cal = load_calibration(cal_path)
    cal.check_camera_roi(cam_cfg)

    app = QtWidgets.QApplication(sys.argv)
    want = dcfg.get("sync_display", "DP-1")
    screen = next((s for s in app.screens() if s.name() == want), None)
    if screen is None:
        print(f"projector screen {want} not found")
        return 1
    win = ProjectorWindow(screen, proj_size)
    win.show()

    def display(img):
        """Show ``img`` on the projector window and process Qt events."""
        win.show_image(img)
        app.processEvents()

    plug = None
    ir = cfg.get("hardware", {}).get("ir_backlight", {})
    if ir.get("enabled"):
        from flyclopszero.io.power import KasaPlug

        plug = KasaPlug(ir["host"])
    stamp = time.strftime("%Y%m%d_%H%M%S")
    log_path = os.path.join(logs_dir, f"stability_{stamp}.log")
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    logf = open(log_path, "a")

    def log(msg):
        """Print a timestamped line and append it to ``stability_<time>.log``."""
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        print(line, flush=True)
        logf.write(line + "\n")
        logf.flush()

    rig = RealRig(cam_cfg, proj_size, display, backlight=plug, exposure_us=float(cam_cfg.get("exposure_us", 9000)))
    E = CalibrationEngine(rig, cam_cfg, arena_mm=float(cal.arena_radius_mm), log=log, projector_hz=float(dcfg.get("refresh_hz", 59.81)))
    E.load_for_verification(cal)
    log(f"stability test on {cal_path}: " + (f"sequence {args.sequence}" if args.sequence else f"{args.minutes:g} min, {args.load} between checks")
        + f", every {args.interval:g} s")
    csv_path = os.path.join(logs_dir, f"stability_{stamp}.csv")
    stop = {"flag": False}
    rows = []
    try:
        E.projector_mode()  # IR backlight off + the calibration's own exposure (auto only if none saved)
        load = [(p.split(":")[0], float(p.split(":")[1])) for p in args.sequence.split(",")] if args.sequence else args.load
        rows = E.stability_test(60 * args.minutes, args.interval, load, stop=lambda: stop["flag"], out_csv=csv_path)
    except KeyboardInterrupt:
        log("stopped by user")
        rows = getattr(E, "stability", rows)
    finally:
        try:
            E.show_white(0)
            rig.close()
        except Exception:
            pass
    if rows:
        img = stability_plot(rows)
        cv2.imwrite(csv_path[:-4] + ".png", img[..., ::-1])
        r = np.array([x["rms_mm"] for x in rows], float)
        log(f"held-out RMS: first {r[0]:.3f} mm, last {r[-1]:.3f} mm, min {r.min():.3f}, max {r.max():.3f}; plot {csv_path[:-4]}.png")
        loads = [x["load"] for x in rows]
        for ld in dict.fromkeys(loads):  # settled values per load segment (last 3 checks of each)
            seg = [x for x in rows if x["load"] == ld][-3:]
            log(f"  {ld:8s} settled: shift ({np.mean([x['shift_x_mm'] for x in seg]):+.3f}, {np.mean([x['shift_y_mm'] for x in seg]):+.3f}) mm, "
                f"scale {np.mean([x['scale_at_rim_mm'] for x in seg]):+.3f} mm at rim, held-out {np.mean([x['rms_mm'] for x in seg]):.3f} mm")
    return 0


if __name__ == "__main__":
    sys.exit(main())
