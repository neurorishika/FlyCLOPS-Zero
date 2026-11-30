"""Run FlyCLOPS-Zero experiments.

    python scripts/run_experiment.py [--dataset NAME]          # run console (default on the rig)
    python scripts/run_experiment.py --metadata pre.json        # one dataset run, no UI
    python scripts/run_experiment.py <experiment> --camera synthetic --headless --duration 30   # test run

**Run console** (PySide2, one window for the whole working session): choose the dataset
(one dataset = one experiment) and confirm the flies, start; watch the live tracking view,
progress, segment timeline and pipeline health; review the run (include / reject); the
next run is prefilled. Sessions: ``<data_dir>/<dataset>/<genotype>/<run_tag>/``.

**--metadata FILE**: dataset run without UI; fields missing from the file are autofilled,
the review is automatic (include if completed). A genotype new to the dataset needs
``--add-group`` (a group = genotype x manipulation).

**Test runs** (synthetic / replay / headless / --fit-duration / --no-metadata, unless
--console): no metadata, written to ``<data_dir>/_unassigned/``.

Every run: one process per stage (camera, tracker, experiment, renderer, recorders,
logger), supervised (heartbeats, unexpected exits) and shut down in order on completion,
Stop/Ctrl+C or failure so that data.h5 and the videos are always valid.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, os.path.join(PROJECT_ROOT, "src"))

from flyclopszero.calibration.model import load_calibration  # noqa: E402
from flyclopszero.datasets import schema as S  # noqa: E402
from flyclopszero.datasets.store import DataRoot  # noqa: E402
from flyclopszero.experiments.registry import describe, discover, resolve  # noqa: E402
from flyclopszero.run.session import prepare_run  # noqa: E402
from flyclopszero.utils.config_loader import load_config, load_rig_config  # noqa: E402


def experiment_catalogue():
    """Describe every discovered experiment for the run console; an experiment that fails to load
    is skipped with a warning."""
    out = []
    for e in discover(PROJECT_ROOT):
        try:
            out.append(describe(e, PROJECT_ROOT))
        except Exception as ex:  # a broken experiment must not block the others
            print(f"warning: experiment {e} not loadable: {ex}")
    return out


def n_targets_for(exp_id: str) -> int:
    """The experiment's configured ``experiment.n_targets`` (1 if unset or the config fails to load)."""
    try:
        return int(load_config(exp_id, PROJECT_ROOT)["experiment"].get("n_targets", 1))
    except Exception:
        return 1


def pre_from_file(path: str, root: DataRoot, rig_cfg: dict, arena_mm: float, dataset: str = None, experiment: str = None, add_group: bool = False) -> dict:
    """Build the pre-run metadata for a ``--metadata`` run: autofilled suggestions overlaid with the
    JSON file, normalised and validated. A group new to the dataset is added to ``dataset.yaml``
    only with ``add_group``; otherwise (or on invalid metadata) the script exits."""
    from flyclopszero.datasets.autofill import suggest_pre

    with open(path) as f:
        given = json.load(f)
    ds = root.dataset(dataset or given.get("dataset"))
    if experiment and resolve(experiment, PROJECT_ROOT) != ds.experiment:
        raise SystemExit(f"dataset {ds.name} is for {ds.experiment}; use another dataset for {experiment}")
    info = describe(ds.experiment, PROJECT_ROOT)
    lab = rig_cfg.get("metadata") or {}
    pre = suggest_pre(root, ds, info, str(rig_cfg["rig"].get("id", "rig")), arena_mm, n_targets_for(ds.experiment), lab.get("defaults"))
    pre.pop("_env_from", None)
    pre.update({k: v for k, v in given.items() if k not in ("date", "time", "run_number", "rig_id", "loop", "run_tag", "experiment", "dataset")})
    pre.update(dataset=ds.name, experiment=ds.experiment, loop=info["loop"])
    pre = S.normalise_pre(pre)
    errs = S.validate_pre(pre)
    if errs:
        raise SystemExit("metadata file: " + "; ".join(errs))
    g = S.group_label(pre)
    if g not in ds.groups:
        if not add_group:
            raise SystemExit(f"group {g!r} (genotype x manipulation) is not part of dataset {ds.name} (groups: {ds.groups or 'none yet'}); "
                             "add --add-group to add it, or use another dataset")
        ds.add_group(g)
        print(f"added group {g} to dataset {ds.name}")
    return pre


def run_cli(run) -> int:
    """Terminal supervision loop (Ctrl+C once = stop and finalise, twice = kill)."""
    import signal

    hits = {"n": 0}

    def on_sigint(*_):
        """SIGINT: first press requests an ordered stop, the second kills the run."""
        hits["n"] += 1
        if hits["n"] == 1:
            print("\nCtrl+C: stopping (data is being finalised; press again to force)")
            run.request_stop()
        else:
            print("\nforcing exit")
            run.kill()

    def on_term(signum, _frame):
        """SIGTERM / SIGHUP: request an ordered stop (after SIGHUP, output goes to ``logs/supervisor.log``)."""
        # SIGTERM (kill, systemd, timeout) / SIGHUP (terminal closed): stop and finalise like
        # the first Ctrl+C. Without this the supervisor died at once: no ordered shutdown,
        # the IR backlight left on, orphaned stages holding the camera ring.
        if signum == signal.SIGHUP:  # the terminal is gone; keep the messages in the session
            try:
                sys.stdout = sys.stderr = open(os.path.join(run.session_dir, "logs", "supervisor.log"), "a", buffering=1)
            except OSError:
                sys.stdout = sys.stderr = open(os.devnull, "w")
        print(f"\n{signal.Signals(signum).name}: stopping (data is being finalised)")
        run.request_stop()

    signal.signal(signal.SIGINT, on_sigint)
    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGHUP, on_term)
    try:
        run.start()
    except Exception as e:
        print(f"error: {e}")
        run.finish()
        return 1
    last = 0.0
    while run.poll():
        time.sleep(0.2)
        if time.monotonic() - last > 2.0:
            last = time.monotonic()
            st = run.stage_status()
            line = " | ".join(f"{n}: {st[n]}" for n in ("experiment", "tracker", "renderer", "recorder_camera") if st.get(n))
            print("\r" + line[:240].ljust(240), end="", flush=True)
    print()
    run.finish()
    run.auto_review()
    run.postprocess()
    return run.exit_code


def main() -> int:
    """Prune old test runs in ``_unassigned/``, then start a test run, a ``--metadata`` dataset run
    (both supervised in the terminal by ``run_cli``) or the run console. With the Basler camera a
    run also switches the IR backlight plug and LED panel (skipped for synthetic / replay cameras);
    it renders to the projector unless ``--preview`` or ``--headless``."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("experiment", nargs="?", help="test runs: experiment id or legacy name (dataset runs use the dataset's experiment)")
    ap.add_argument("--dataset", help="dataset to preselect (console) or record into (--metadata)")
    ap.add_argument("--metadata", metavar="JSON", help="dataset run without UI: pre-run metadata from a file (missing fields autofilled)")
    ap.add_argument("--add-group", "--add-genotype", dest="add_group", action="store_true",
                    help="with --metadata: confirm adding a genotype x manipulation group new to the dataset")
    ap.add_argument("--console", action="store_true", help="open the run console even for a simulated camera (rehearsal)")
    ap.add_argument("--no-metadata", action="store_true", help="test run outside any dataset (<data_dir>/_unassigned)")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="override config, e.g. --set experiment.stim_s=960")
    ap.add_argument("--camera", choices=["basler", "synthetic", "replay"], help="override camera.type")
    ap.add_argument("--replay", metavar="VIDEO", help="replay a recorded video as the camera")
    ap.add_argument("--preview", action="store_true", help="render in a small window on the operator screen instead of the projector")
    ap.add_argument("--headless", action="store_true", help="render offscreen (no window)")
    ap.add_argument("--no-record", action="store_true", help="disable video recording")
    ap.add_argument("--duration", type=float, help="hard cap on experiment duration (s)")
    ap.add_argument("--fit-duration", type=float, help="testing: compress the whole schedule into this many seconds")
    ap.add_argument("--name", default="", help="test runs: suffix for the session folder in _unassigned")
    ap.add_argument("--n-targets", type=int, help="test runs: number of flies")
    ap.add_argument("--data-dir", default=None, help="data root (default: the console's data folder, else config.yaml data_dir)")
    ap.add_argument("--autotest", metavar="DIR", help="(tests) drive one console run automatically; screenshots into DIR")
    ap.add_argument("--autotest-genotype", default="AUTOTEST")
    args = ap.parse_args()

    os.chdir(PROJECT_ROOT)
    rig_cfg = load_rig_config()
    data_dir = args.data_dir
    if data_dir is None and not (args.autotest or args.metadata):
        try:  # the console remembers the operator's data folder on this machine
            from PySide2 import QtCore

            saved = QtCore.QSettings("FlyCLOPS-Zero", "run-console").value("data_dir")
            data_dir = saved if saved and os.path.isdir(saved) else None
        except Exception:
            data_dir = None
    root = DataRoot(data_dir or rig_cfg.get("data_dir", "data"))
    keep_days = float(rig_cfg.get("unassigned_keep_days", 14) or 0)
    if keep_days > 0 and not args.autotest:  # old test runs: drop data.h5 / videos, keep summary + logs
        try:
            from flyclopszero.datasets.store import prune_unassigned

            rep = prune_unassigned(root.unassigned_dir, keep_days)
            if rep["pruned"]:
                print(f"pruned {len(rep['pruned'])} test run(s) older than {keep_days:g} d in {root.unassigned_dir} "
                      f"({rep['freed_bytes'] / 1e9:.1f} GB; summaries and logs kept)")
        except Exception as e:  # never blocks a run
            print(f"(test-run pruning skipped: {e})")
    cal = load_calibration(rig_cfg["rig"]["calibration"], method=rig_cfg["rig"].get("calibration_method"))
    arena_mm = 2.0 * float(cal.arena_radius_mm)
    overrides = {k: getattr(args, k) for k in ("camera", "replay", "preview", "headless", "no_record", "duration", "fit_duration", "set")}
    cam_type = "replay" if args.replay else (args.camera or rig_cfg["camera"].get("type", "basler"))
    test_run = args.no_metadata or (not args.console and not args.autotest and not args.metadata and (cam_type != "basler" or args.fit_duration is not None or args.headless))

    if test_run:
        if not args.experiment:
            print("error: name the experiment for a test run")
            return 2
        try:
            exp_id = resolve(args.experiment, PROJECT_ROOT)
        except KeyError as e:
            print(f"error: {e.args[0]}")
            return 2
        overrides["n_targets"] = args.n_targets
        run = prepare_run(exp_id, overrides, root, pre=None, name=args.name)
        print(f"FlyCLOPS-Zero | test run | {exp_id} | session {run.session_dir}")
        return run_cli(run)

    if args.n_targets is not None or args.name:
        print("error: --n-targets / --name are for test runs; in a dataset the flies come from the metadata")
        return 2

    if args.metadata:
        pre = pre_from_file(args.metadata, root, rig_cfg, arena_mm, args.dataset, args.experiment, args.add_group)
        run = prepare_run(pre["experiment"], overrides, root, pre=pre)
        print(f"FlyCLOPS-Zero | dataset {pre['dataset']} | {pre['experiment']} | session {run.session_dir}")
        print(f"flies: {run.pre['num_males']} m / {run.pre['num_females']} f, group {S.group_label(run.pre)} | "
              f"balancing cell has {len(run.cfg['_balance']['history'])} earlier runs")
        return run_cli(run)

    from flyclopszero.run import console

    banner = "" if cam_type == "basler" else f"{cam_type.upper()} CAMERA: rehearsal; runs are still recorded into the chosen dataset"
    autotest = None
    if args.autotest:
        exp_id = resolve(args.experiment or "closed_loop_trail_blueback", PROJECT_ROOT)
        name = args.dataset or "autotest"
        if name not in [d.name for d in root.datasets(include_archived=True)]:
            root.create(name, exp_id, "console autotest", {"experimenter": "RU0"})
        args.dataset = name
        autotest = {"out": args.autotest, "genotype": args.autotest_genotype, "experimenter": "RU0"}
    return console.main(root, experiment_catalogue(), str(rig_cfg["rig"].get("id", "rig")), arena_mm, n_targets_for, overrides,
                        rig_cfg.get("metadata"), args.dataset, banner, autotest)


if __name__ == "__main__":
    from flyclopszero.utils.config_schema import ConfigError

    try:
        sys.exit(main())
    except ConfigError as e:  # unknown config key: a usage error, not a crash
        print(f"config error: {e}")
        sys.exit(2)
