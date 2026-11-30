"""Calibration wizard (GUI).

    python scripts/calibrate.py                    # real rig: camera + projector on display.sync_display
    python scripts/calibrate.py --simulate         # rehearse on a simulated rig (no hardware)
    python scripts/calibrate.py --previous 20260204-000000-imported   # starting values: a store id or a file
    python scripts/calibrate.py --verify [--calibration ID|FILE]         # check the active (or another) calibration

Saved calibrations go into the calibration store (<rig.state_dir>/calibrations, see
scripts/calibrations.py); simulated ones to a temp folder (or --out), never into the store.

Steps: setup -> filters & glare (polarisers on camera and projector) -> projector arena ->
camera arena -> pattern registration (AprilTag, markers, chessboard) -> maps & measured
verification -> illumination uniformity -> save/activate -> back to experiment mode
(camera IR filter, projector red/none, IR backlight on).
"""

from __future__ import annotations

import argparse
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))


def main() -> int:
    """Open the calibration wizard window (full calibration, ``--verify``, ``--edges`` or
    ``--uniformity`` pages) on the real rig or a simulated one; ``--smoke`` and ``--autotest``
    drive it automatically and save screenshots. Real rig: Basler camera, projector window on
    ``display.sync_display`` and the IR backlight plug. Returns the Qt exit code (1: no projector screen)."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--simulate", action="store_true")
    ap.add_argument("--previous", default=None, help="calibration .h5 offering starting values (default: active calibration)")
    ap.add_argument("--out", default=None)
    ap.add_argument("--exposure-us", type=float, default=None, help="initial camera exposure (default: the experiment exposure from config.yaml)")
    ap.add_argument("--autotest", metavar="DIR", help="drive every step automatically (simulated rig) and save screenshots")
    ap.add_argument("--verify", action="store_true", help="verification mode: check the active calibration against the rig as it is now")
    ap.add_argument("--manual-arena", action="store_true", help="include the manual projector-arena page (fallback if the AprilTag fails)")
    ap.add_argument("--uniformity", action="store_true", help="uniformity only: re-measure the flat-field of the active calibration (maps and edges unchanged)")
    ap.add_argument("--edges", action="store_true", help="edges only: re-measure the machined rim + coating edge of the active calibration (maps unchanged)")
    ap.add_argument("--calibration", default=None, help="calibration to verify / update: store id or file (default: the active one)")
    ap.add_argument("--smoke", metavar="DIR", help="real rig: open camera + projector window, screenshot the filter page and visibility check, quit")
    args = ap.parse_args()
    os.chdir(ROOT)

    import numpy as np
    from PySide2 import QtCore

    from flyclopszero.calibration.gui import CALIBRATION_PAGES, EDGE_PAGES, UNIFORMITY_PAGES, VERIFY_PAGES, CalibrationWindow, EdgesPage, ProjectorArenaPage
    from flyclopszero.calibration.model import load_calibration
    from flyclopszero.calibration.procedure import CalibrationEngine
    from flyclopszero.calibration.rig import RealRig, SimulatedRig
    from flyclopszero.utils import theme
    from flyclopszero.utils.config_loader import load_rig_config

    cfg = load_rig_config()
    cam_cfg = dict(cfg["camera"])
    dcfg = cfg.get("display", {})
    proj_size = (int(dcfg.get("projector_width", 1280)), int(dcfg.get("projector_height", 800)))
    sim = args.simulate or bool(args.autotest)
    app = theme.app(sys.argv)  # same dark theme as the run console
    screen = None
    if not sim:
        want = dcfg.get("sync_display", "DP-1")
        screen = next((s for s in app.screens() if s.name() == want), None)
        if screen is None:
            print(f"projector screen {want} not found; screens: {[s.name() for s in app.screens()]}")
            return 1

    def engine_factory(display, log):
        """Build the ``CalibrationEngine`` on a ``SimulatedRig`` or on the ``RealRig`` (camera, projector
        window ``display``, IR backlight plug if enabled); called by the window."""
        if sim:
            rig = SimulatedRig(projector_size=proj_size, glare_angle=35.0)
            rig.cam_defocus = 2.5  # start out of focus so the focus step has something to do
            if args.verify and args.calibration:
                import h5py

                with h5py.File(args.calibration) as f:
                    if "camera_offset_x" in f.attrs:
                        rig.set_roi(2048, 2048, int(f.attrs["camera_offset_x"]), int(f.attrs["camera_offset_y"]))
                        cam_cfg.update(width=2048, height=2048, offset_x=int(f.attrs["camera_offset_x"]), offset_y=int(f.attrs["camera_offset_y"]))
                rig.cam_defocus = 0.0
        else:
            plug = None
            ir = cfg.get("hardware", {}).get("ir_backlight", {})
            if ir.get("enabled"):
                from flyclopszero.io.power import KasaPlug

                plug = KasaPlug(ir["host"])
            rig = RealRig(cam_cfg, proj_size, display, backlight=plug,
                          exposure_us=args.exposure_us or float(cam_cfg.get("exposure_us", 9000)))
        return CalibrationEngine(rig, cam_cfg, arena_mm=float(cfg.get("rig", {}).get("arena_radius_mm", 75.0)), log=log,
                                 projector_hz=float(dcfg.get("refresh_hz", 59.81)))

    from flyclopszero.calibration.store import store_from_config

    store = store_from_config(cfg)
    if store is not None and not store.exists():
        store = None

    def resolve(ref):  # store id / "active" / file path
        """Calibration file for a store id, ``"active"`` or a path (without a store: the path or config.yaml's)."""
        if store is not None:
            return store.resolve(ref)
        if ref is None and cfg["rig"].get("calibration_error"):
            raise SystemExit(f"calibration: {cfg['rig']['calibration_error']}")
        return ref or cfg["rig"]["calibration"]

    previous = resolve(args.previous) if args.previous else (None if sim or cfg["rig"].get("calibration_error") else cfg["rig"]["calibration"])
    active = None
    if args.verify or args.edges or args.uniformity:
        active = load_calibration(resolve(args.calibration), method=cfg["rig"].get("calibration_method"))
        if active.camera_offset is not None:  # verify with the camera configured as in config.yaml
            cam_cfg.setdefault("offset_x", active.camera_offset[0])
    win = CalibrationWindow(
        engine_factory, screen, simulated=sim, previous=previous, out=args.out, root=ROOT,
        experiment_exposure_us=float(cam_cfg.get("exposure_us", 9000)),
        pages=VERIFY_PAGES if args.verify else (EDGE_PAGES if args.edges else UNIFORMITY_PAGES if args.uniformity else (
            tuple(p for c in CALIBRATION_PAGES for p in ((ProjectorArenaPage, c) if c is EdgesPage else (c,))) if args.manual_arena else None)),
        title="FlyCLOPS-Zero calibration check" if args.verify else ("FlyCLOPS-Zero arena edges" if args.edges else
                                                                     "FlyCLOPS-Zero flat-field" if args.uniformity else None), active_cal=active,
        store=store,
    )
    if win.projector is not None:
        win.projector.show()
    win.show()
    app.aboutToQuit.connect(win.shutdown)
    win.log(f"log file: {win.logfile_path}")

    if args.smoke:
        os.makedirs(args.smoke, exist_ok=True)

        def snap(name):
            """Save a screenshot of the wizard window to ``<--smoke>/<name>.png``."""
            app.processEvents()
            win.grab().save(os.path.join(args.smoke, f"{name}.png"))

        def smoke_end():
            """Smoke test end: screenshot, projector to black, quit."""
            snap("2_after_visibility")
            win.E.show_white(0)
            app.quit()

        def smoke_vis():
            """Smoke test: screenshot the filter page, run the projector visibility check, end 6 s later."""
            snap("1_filters")
            win.pages[FILTER].vis()
            QtCore.QTimer.singleShot(6000, smoke_end)

        from flyclopszero.calibration.gui import FilterPage

        FILTER = next(i for i, pg in enumerate(win.pages) if isinstance(pg, FilterPage))
        QtCore.QTimer.singleShot(800, lambda: (win.goto(FILTER), QtCore.QTimer.singleShot(4000, smoke_vis)))

    if args.autotest:
        os.makedirs(args.autotest, exist_ok=True)
        E = win.E
        steps = []

        def shot(name):
            """Save a screenshot of the wizard window to ``<--autotest>/<name>.png``."""
            app.processEvents()
            win.grab().save(os.path.join(args.autotest, f"{name}.png"))

        def wait_worker(then):
            """Call ``then`` once the window's background worker has finished (polled every 100 ms)."""
            def poll():
                """Re-check every 100 ms until the worker is idle, then schedule ``then``."""
                if win.worker is not None and win.worker.isRunning():
                    QtCore.QTimer.singleShot(100, poll)
                else:
                    QtCore.QTimer.singleShot(300, then)

            QtCore.QTimer.singleShot(100, poll)

        def step(i=0):
            """Run autotest step ``i``, chaining to the next; quit after the last."""
            if i >= len(steps):
                print("autotest done; saved:", win.saved)
                app.quit()
                return
            steps[i](lambda: step(i + 1))

        from flyclopszero.calibration import gui as G

        def idx(cls):
            """Index of the wizard page of class ``cls``."""
            return next(i for i, p in enumerate(win.pages) if isinstance(p, cls))

        def page(cls):
            """The wizard page of class ``cls``."""
            return win.pages[idx(cls)]

        def s_setup(nxt):
            """Autotest: setup page screenshot."""
            win.goto(idx(G.SetupPage))
            shot("01_setup")
            nxt()

        def s_position(nxt):
            """Autotest: camera position page; estimate the experiment exposure, set the ROI, screenshots."""
            win.goto(idx(G.CameraPositionPage))
            wait_worker(lambda: (win.run(E.estimate_experiment_exposure), wait_worker(lambda: QtCore.QTimer.singleShot(1200, lambda: (shot("02a_position"), page(G.CameraPositionPage).set_roi(), wait_worker(lambda: (shot("02b_roi_set"), nxt())))))))

        def s_focus(nxt):
            """Autotest: camera focus page; click the simulated focus object and bring the simulated camera into focus."""
            win.goto(idx(G.CameraFocusPage))
            oc = E.rig.focus_object - np.array(E.rig.roi_offset)
            page(G.CameraFocusPage).click(oc[0], oc[1], 1)

            def improve(k=0):
                """Lower the simulated camera defocus in steps, then screenshot and continue."""
                E.rig.cam_defocus = max(0.0, 2.5 - k * 0.5)
                if k < 6:
                    QtCore.QTimer.singleShot(250, lambda: improve(k + 1))
                else:
                    QtCore.QTimer.singleShot(300, lambda: (shot("03_camera_focus"), nxt()))

            improve()

        def s_filters(nxt):
            """Autotest: filters & glare page; remove the simulated glare, auto exposure, screenshots."""
            win.goto(idx(G.FilterPage))
            QtCore.QTimer.singleShot(300, lambda: (shot("04a_glare"), setattr(E.rig, "glare_angle", 0.0), page(G.FilterPage).auto(), wait_worker(lambda: (shot("04b_exposed"), nxt()))))

        def s_pfocus(nxt):
            """Autotest: projector focus page; defocus then refocus the simulated projector, screenshot."""
            win.goto(idx(G.ProjectorFocusPage))
            E.rig.proj_defocus = 2.0
            QtCore.QTimer.singleShot(400, lambda: (setattr(E.rig, "proj_defocus", 0.0), QtCore.QTimer.singleShot(400, lambda: (shot("05_projector_focus"), nxt()))))

        def s_edges(nxt):
            """Autotest: arena edges page; find the rim marks automatically and fit the machined rim."""
            win.goto(idx(G.EdgesPage))  # coating (IR, automatic) + machined rim (Find marks)

            def clicks():
                """Use the found rim marks as the operator's clicks, fit, screenshot, continue."""
                pg = page(G.EdgesPage)
                pg.pts = list(E.find_rim_marks())
                pg.fit()
                QtCore.QTimer.singleShot(300, lambda: (shot("06_arena_edges"), nxt()))

            wait_worker(clicks)

        def s_reg(nxt):
            """Autotest: registration page; run the whole registration, screenshot."""
            win.goto(idx(G.RegistrationPage))
            page(G.RegistrationPage).run_all()
            wait_worker(lambda: (shot("07_registration"), nxt()))

        def s_ver(nxt):
            """Autotest: maps & verification page; run the verification suite, screenshot held-out / radial / chessboards."""
            win.goto(idx(G.VerifyPage))
            page(G.VerifyPage).run_()
            pg = page(G.VerifyPage)
            wait_worker(lambda: (shot("08a_verification_heldout"), pg.show("radial_grid_image", "radial"), shot("08b_radial"),
                                 pg.show("multiboard_image", "chessboards"), shot("08c_chessboards"), nxt()))

        def s_uni(nxt):
            """Autotest: uniformity page; a shortened measurement (8 levels, 3 frames), verify, screenshot."""
            pg = page(G.UniformityPage)
            win.goto(idx(G.UniformityPage))
            pg.frames.setValue(3)
            pg.levels = (0.1, 0.25, 0.5, 0.75, 0.85, 0.9, 0.95, 1.0)  # fewer than a real sweep (time)
            pg.measure()
            wait_worker(lambda: (pg.verify(), wait_worker(lambda: (shot("09_uniformity"), nxt()))))

        def s_save(nxt):
            """Autotest: save page; save the simulated calibration (never into the store), screenshot."""
            win.goto(idx(G.SavePage))
            page(G.SavePage).save()
            shot("10_save")
            nxt()

        def s_finish(nxt):
            """Autotest: finish page screenshot."""
            win.goto(idx(G.FinishPage))
            shot("11_finish")
            nxt()

        steps = [s_setup, s_position, s_focus, s_filters, s_pfocus, s_edges, s_reg, s_ver, s_uni, s_save, s_finish]
        if args.verify:
            def v_setup(nxt):
                """Verify autotest: setup page screenshot."""
                win.goto(0)
                shot("v1_setup")
                nxt()

            def v_arena(nxt):
                """Verify autotest: arena page; auto exposure, arena check, screenshot."""
                win.goto(1)
                wait_worker(lambda: (win.run(E.auto_exposure_scene), wait_worker(lambda: (win.pages[1].run_(), wait_worker(lambda: (shot("v2_arena"), nxt()))))))

            def v_filters(nxt):
                """Verify autotest: filters page; remove the simulated glare, auto exposure."""
                win.goto(2)
                E.rig.glare_angle = 0.0
                win.pages[2].auto()
                wait_worker(nxt)

            def v_proj(nxt):
                """Verify autotest: projection checks, screenshot."""
                win.goto(3)
                win.pages[3].run_()
                wait_worker(lambda: (shot("v4_projection"), nxt()))

            def v_uni(nxt):
                """Verify autotest: uniformity checks, screenshot."""
                win.goto(4)
                win.pages[4].run_()
                wait_worker(lambda: (shot("v5_uniformity"), nxt()))

            def v_report(nxt):
                """Verify autotest: save the verification report (JSON), screenshot, print ``overall_pass``."""
                win.goto(5)
                win.pages[5].save()
                shot("v6_report")
                print("overall_pass:", win.vreport.get("overall_pass"))
                nxt()

            steps = [v_setup, v_arena, v_filters, v_proj, v_uni, v_report]
        QtCore.QTimer.singleShot(500, step)
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
