"""Screenshots of the calibration wizard on the REAL rig (docs/assets/screenshots/calib_rig/).

Drives `scripts/calibrate.py` (real rig: camera, projector on DP-1, IR backlight plug) through steps
1, 2, 4, 5, 6, 7, 8, 10 and 11 and saves a screenshot of each. It NEVER presses Save (on the real rig
"Activate" is ticked by default and would rewrite config.yaml); it only photographs the Save page.
Step 3 (needs a fly-sized object) and step 9 (needs the projector filter set to *none* and a long sweep)
are skipped. At the end it switches the IR backlight back on (experiment mode) and closes the wizard.

Prerequisites: nobody else using the rig; filters on calibration positions (polarisers on camera and
projector); arena empty and clean. Takes ~10 min (registration waits for the projector to cool).

Usage (repo root, on the rig PC's desktop session):  python docs/tools/calib_rig_screens.py OUTDIR
"""
import os, runpy, sys, time

if __name__ == "__main__":
    out = os.path.abspath(sys.argv[1]); os.makedirs(out, exist_ok=True)
    root = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    os.chdir(root)
    from PySide2 import QtCore, QtWidgets

    orig_exec = QtWidgets.QApplication.exec_
    t_start = time.monotonic()

    def log(msg):
        print(f"[{time.monotonic() - t_start:6.1f}s] {msg}", flush=True)

    def driver(app):
        from flyclopszero.calibration import gui as G
        win = next(w for w in app.topLevelWidgets() if isinstance(w, G.CalibrationWindow))
        E = win.E

        def idx(cls):
            return next(i for i, p in enumerate(win.pages) if isinstance(p, cls))

        def page(cls):
            return win.pages[idx(cls)]

        def shot(name):
            app.processEvents()
            win.grab().save(os.path.join(out, f"{name}.png"))
            log(f"shot {name}")

        def later(ms, fn):
            QtCore.QTimer.singleShot(ms, fn)

        def wait_worker(then, poll_ms=200):
            def poll():
                if win.worker is not None and win.worker.isRunning():
                    later(poll_ms, poll)
                else:
                    later(500, then)
            later(poll_ms, poll)

        def s_setup(nxt):
            win.goto(idx(G.SetupPage)); later(2500, lambda: (shot("01_setup"), page(G.SetupPage).load_prev(), later(1500, nxt)))

        def s_position(nxt):
            win.goto(idx(G.CameraPositionPage))
            wait_worker(lambda: (win.run(E.estimate_experiment_exposure), wait_worker(lambda: later(2500, lambda: (
                shot("02a_position"), page(G.CameraPositionPage).set_roi(), wait_worker(lambda: later(2000, lambda: (shot("02b_roi_set"), nxt()))))))))

        def s_filters(nxt):
            win.goto(idx(G.FilterPage))
            later(4000, lambda: (shot("04a_glare"), page(G.FilterPage).auto(), wait_worker(lambda: later(2500, lambda: (shot("04b_exposed"), nxt())))))

        def s_pfocus(nxt):
            win.goto(idx(G.ProjectorFocusPage)); later(6000, lambda: (shot("05_projector_focus"), nxt()))

        def s_edges(nxt):
            win.goto(idx(G.EdgesPage)); pg = page(G.EdgesPage)
            wait_worker(lambda: (shot("06a_rim_unwrapped"), pg.find(), wait_worker(lambda: (
                shot("06b_rim_marks_found"), pg.fit(), later(800, lambda: (shot("06_arena_edges"), nxt()))))))

        def s_reg(nxt):
            win.goto(idx(G.RegistrationPage)); page(G.RegistrationPage).run_all()
            later(3000, lambda: shot("07a_registration_running"))
            wait_worker(lambda: (shot("07_registration"), nxt()), poll_ms=1000)

        def s_ver(nxt):
            win.goto(idx(G.VerifyPage)); pg = page(G.VerifyPage); pg.run_()
            wait_worker(lambda: (shot("08a_verification_heldout"), pg.show("radial_grid_image", "radial"), later(800, lambda: (
                shot("08b_radial"), pg.show("multiboard_image", "chessboards"), later(800, lambda: (shot("08c_chessboards"), nxt()))))), poll_ms=1000)

        def s_save(nxt):
            win.goto(idx(G.SavePage)); later(800, lambda: (shot("10_save"), nxt()))  # photograph only: NEVER press Save

        def s_finish(nxt):
            win.goto(idx(G.FinishPage))
            later(1000, lambda: (shot("11_finish"), page(G.FinishPage).ir(), later(2500, lambda: (shot("11b_finish_ir_on"), nxt()))))

        steps = [s_setup, s_position, s_filters, s_pfocus, s_edges, s_reg, s_ver, s_save, s_finish]

        def step(i=0):
            if i >= len(steps):
                log("done; closing (nothing saved)"); win.saved = None; later(500, win.close); later(3000, app.quit); return
            log(f"step {steps[i].__name__}")
            try:
                steps[i](lambda: step(i + 1))
            except Exception as e:
                log(f"ERROR in {steps[i].__name__}: {e!r}; turning backlight on and quitting")
                try:
                    E.rig.set_backlight(True)
                except Exception:
                    pass
                later(500, app.quit)

        def watchdog():
            if time.monotonic() - t_start > 40 * 60:
                log("watchdog: 40 min, quitting"); app.quit()
            else:
                later(10000, watchdog)

        watchdog(); later(3000, step)

    def exec_(*_a):
        app = QtWidgets.QApplication.instance()
        QtCore.QTimer.singleShot(0, lambda: driver(app))
        return orig_exec()

    QtWidgets.QApplication.exec_ = staticmethod(exec_)
    sys.argv = ["calibrate.py"]
    runpy.run_path(os.path.join(root, "scripts", "calibrate.py"), run_name="__main__")
