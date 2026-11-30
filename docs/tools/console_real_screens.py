"""Run-console screenshots on a REAL recording (replayed), for the docs.

Drives one console run (setup -> run -> review -> next) offscreen, like `run_experiment.py --autotest`, but with the
fly count of the recording and timed shots during the run.

Usage (repo root):
  QT_QPA_PLATFORM=offscreen python docs/tools/console_real_screens.py OUTDIR N_FLIES T1,T2,... -- \
      trail/closed_loop_trail/blueback --autotest OUTDIR --dataset OrcoCsChr_trail --data-dir <scratch dir> \
      --replay <real camera.mp4> --headless --fit-duration 60 --set camera.fps=20 \
      --set rig.calibration=20260204-000000-imported   (store id; the ROI comes from the calibration)
Use the calibration the recording was made with (store id or file). Always pass a scratch --data-dir (never the real data folder).
"""
import os, sys, time
if __name__ == '__main__':
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "scripts"))
    out, nflies, times = sys.argv[1], int(sys.argv[2]), [float(x) for x in sys.argv[3].split(",")]
    sys.argv = ["run_experiment.py"] + sys.argv[sys.argv.index("--") + 1:]
    from PySide2 import QtCore
    from flyclopszero.run import console as C
    
    def _autotest(win, app, spec):
        os.makedirs(out, exist_ok=True)
        st = {"phase": "setup", "t": time.monotonic(), "shots": set()}
        def shot(n):
            if n not in st["shots"]:
                st["shots"].add(n); app.processEvents(); win.grab().save(os.path.join(out, f"{n}.png")); print("shot", n, flush=True)
        def step():
            ph, s = st["phase"], win.setup
            if ph == "setup":
                f = s.fields
                f.sex.set_value("female"); f.n_single.setValue(nflies); f.genotype.set_value("OrcoCsChr")
                f.age.setValue(5); f.starvation.setText("24"); f.experimenter.set_value("RU0")
                s.refresh(); shot("1_setup")
                ds = s.dataset(); ds.add_group("OrcoCsChr")
                pre = f.collect(); pre.update(dataset=ds.name, experiment=ds.experiment)
                win.start_run(pre); st["phase"] = "running"; st["t"] = time.monotonic()
            elif ph == "running":
                if win.run is not None and win.run.progress().get("t") is not None:
                    if "t0" not in st: st["t0"] = time.monotonic()
                    el = time.monotonic() - st["t0"]
                    for i, tt in enumerate(times):
                        if el > tt: shot(f"2_running_{i+1}")
                if win.stack.currentIndex() == 2:
                    shot("3_review")
                    rv = win.review; rv.verified.setChecked(True); rv.reviewer.set_value("RU0"); rv.refresh()
                    shot("3b_review_checked")
                    rv._save(); st["phase"] = "post"
            elif ph == "post":
                if not win.busy:
                    shot("4_next"); app.exit(0); return
            if time.monotonic() - st["t"] > 900:
                print("timeout", ph); app.exit(4); return
            QtCore.QTimer.singleShot(200, step)
        QtCore.QTimer.singleShot(1500, step)
    C._autotest = _autotest
    import run_experiment
    sys.exit(run_experiment.main())
