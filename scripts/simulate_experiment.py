"""Simulate an experiment with model flies before running it (no hardware).

    python scripts/simulate_experiment.py                                       # launcher: pick an experiment (= simulate.sh)
    python scripts/simulate_experiment.py closed_loop_trail_blueback            # window: arena, clock, speed, timeline
    python scripts/simulate_experiment.py --dataset OrcoCsChr_trail             # the dataset's experiment
    python scripts/simulate_experiment.py strip/gradient_motion --n-flies 3 --no-ui   # headless: per-segment summary

Model flies (assets/fly_models/darkness_baseline.json, baked by scripts/bake_fly_model.py)
reproduce baseline locomotion and social spacing, not stimulus responses: use this to
check timing, drawing, ordering and task logic. Exit code 1 if the experiment code raises.
"""

import argparse
import os
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "src"))

from flyclopszero.calibration.model import load_calibration  # noqa: E402
from flyclopszero.experiments.registry import resolve  # noqa: E402
from flyclopszero.sim.engine import DEFAULT_MODEL, SimRun  # noqa: E402
from flyclopszero.sim.flymodel import FlyModel  # noqa: E402
from flyclopszero.utils.config_loader import load_rig_config  # noqa: E402


def main() -> int:
    """Run the experiment (or the ``--dataset``'s) with model flies: headless to the end with a
    printed summary (``--no-ui``), or in the ``SimWindow`` viewer. No hardware."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("experiment", nargs="?", help="experiment id or legacy name")
    ap.add_argument("--dataset", help="simulate this dataset's experiment")
    ap.add_argument("--data-dir", default=None)
    ap.add_argument("--n-flies", type=int, default=None, help="default: the experiment's n_targets")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--model", default=DEFAULT_MODEL, help="baked fly model (JSON)")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="config override, as for run_experiment.py")
    ap.add_argument("--no-ui", action="store_true", help="run to the end as fast as possible and print the summary")
    ap.add_argument("--autotest", metavar="PNG", help="(tests) play at max speed for --autotest-s seconds, save a screenshot, exit")
    ap.add_argument("--autotest-s", type=float, default=4.0)
    ap.add_argument("--launcher-autotest", metavar="PNG", help=argparse.SUPPRESS)  # tests: launcher screenshot
    ap.add_argument("--launcher-select", help=argparse.SUPPRESS)
    args = ap.parse_args()

    os.chdir(ROOT)
    rig = load_rig_config()
    cal = load_calibration(rig["rig"]["calibration"], method=rig["rig"].get("calibration_method"))
    order_history = None
    if args.dataset:
        from flyclopszero.datasets.store import DataRoot

        ds = DataRoot(args.data_dir or rig.get("data_dir", "data")).dataset(args.dataset)
        exp_id = ds.experiment
    elif args.experiment:
        exp_id = resolve(args.experiment, ROOT)
    elif args.no_ui or args.autotest:
        ap.error("name an experiment or --dataset")
    else:  # no experiment named: the launcher window (pick an experiment, then simulate it)
        from flyclopszero.sim.launcher import open_launcher
        from flyclopszero.utils import theme

        app = theme.app()
        w = open_launcher(ROOT, arena_radius_mm=cal.arena_radius_mm, data_dir=args.data_dir or rig.get("data_dir"),
                          model_path=args.model)
        if args.launcher_autotest:  # (tests) select an experiment, open a window, screenshot, exit
            from PySide2 import QtCore

            def shot():
                ok = w.select(args.launcher_select or "static/darkness_no_stimulus")
                sim = w.open_simulator() if ok else None
                QtCore.QCoreApplication.processEvents()
                w.grab().save(args.launcher_autotest)
                print(f"launcher autotest: selected={ok} window={sim is not None}", flush=True)
                app.exit(0 if ok and sim is not None else 1)

            QtCore.QTimer.singleShot(1500, shot)
        return app.exec_()
    model = FlyModel.load(args.model)

    if args.no_ui:
        r = SimRun(exp_id, model, args.n_flies, args.seed, arena_radius_mm=cal.arena_radius_mm, order_history=order_history, overrides=args.set)
        t0 = time.perf_counter()
        while not r.finished:
            r.advance_to(r.t + 30.0)
        print(r.summary_text())
        print(f"({time.perf_counter() - t0:.1f} s wall, x{r.t / max(time.perf_counter() - t0, 1e-6):.0f})")
        return 1 if r.error else 0

    from flyclopszero.datasets import form as F
    from flyclopszero.sim.viewer import SimWindow
    from PySide2 import QtCore

    app = F.app()
    w = SimWindow(exp_id, model, args.n_flies, args.seed, arena_radius_mm=cal.arena_radius_mm, order_history=order_history,
                  overrides=args.set)
    w.show()
    if args.autotest:
        w.speed.set_value("max")
        w.toggle()

        def done():
            """Autotest end: show the summary tab, save a screenshot to ``--autotest``, exit."""
            w.tabs.setCurrentIndex(1)
            w._update_panels(force=True)
            w.grab().save(args.autotest)
            print(f"autotest: t={w.run.t:.1f} error={bool(w.run.error)}", flush=True)
            app.exit(1 if w.run.error else 0)

        QtCore.QTimer.singleShot(int(args.autotest_s * 1000), done)
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())
