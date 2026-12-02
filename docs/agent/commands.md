# Commands

Conda env `flyclops-zero` (Python 3.9, `~/mambaforge/envs/flyclops-zero/bin/python`). The package is installed
editable from `src/`. Scripts `chdir` to the repo root themselves. Full CLI reference for humans:
[docs/reference/cli.md](../reference/cli.md).

## Running experiments

```bash
./install_shortcuts.sh [--uninstall|--dry-run|--menu-only|--desktop-only]   # desktop + menu shortcuts (Experiments, Calibration, Verify, Simulator)
./run_experiments.sh                                               # quick start: run console (desktop icon "FlyCLOPS Experiments")
./simulate.sh [exp]                                                # simulator launcher (no exp) or one experiment's window
python scripts/run_experiment.py                                   # RUN CONSOLE: dataset -> flies -> live run -> review -> next
python scripts/run_experiment.py --dataset OrcoCsChr_trail         # console with a dataset preselected
python scripts/run_experiment.py --metadata pre.json [--add-group]   # one dataset run, no UI (autofill, auto review)
python scripts/run_experiment.py <exp> --console --camera synthetic --headless   # rehearse the console without hardware
python scripts/run_experiment.py <exp> --camera synthetic --headless --duration 30   # no hardware (test run -> <data_dir>/_unassigned)
python scripts/run_experiment.py <exp> --replay path/to/camera.mp4 --preview         # replay recorded video
python scripts/run_experiment.py <exp> --set experiment.stim_s=960    # any config override
python scripts/run_experiment.py <exp> --fit-duration 30   # compress a whole schedule (hardware checks)
python scripts/view_live.py                    # live tracking view from another screen (built into the console)
```

## Datasets

```bash
python scripts/datasets.py list | create NAME --experiment EXP | show NAME | review NAME | archive NAME
python scripts/datasets.py unlock SESSION_DIR | lock SESSION_DIR     # deliberate re-processing of a finished session
python scripts/datasets.py prune-unassigned [--days N] [--dry-run]   # prune old test runs by hand
python scripts/backup_data.py status                                # backup settings, timer, last result, what is left out
python scripts/backup_data.py now [--dry-run] [--dataset NAME ...] [--include-unassigned] [--no-calibrations] [--dest DIR] [--during-run]
python scripts/backup_data.py exclude NAME | include NAME            # dataset.yaml: backup: false / back in
python scripts/backup_data.py install | uninstall                    # nightly systemd user timer (flyclops-backup.timer)
python scripts/backup_data.py --set backup.bwlimit_mbps=200 now      # any backup.* setting for one call
```

## Simulator

```bash
python scripts/simulate_experiment.py [<exp>|--dataset NAME] [--n-flies N] [--set k=v] [--no-ui]   # design check with model flies; no exp = launcher
python scripts/bake_fly_model.py [sessions...]                     # re-fit the simulator's fly model (default: legacy darkness)
```

## Calibration and rig checks

```bash
python scripts/run_focus.py                    # projector grid + camera sharpness score
python scripts/calibrate.py                    # calibration wizard (GUI): geometry + verification + uniformity
python scripts/calibrate.py --simulate         # rehearse the wizard on a simulated rig
python scripts/calibrate.py --verify [--calibration F]   # check the active calibration is still valid (report JSON)
python scripts/calibrate.py --edges            # re-measure both arena circles for the active calibration
python scripts/calibrate.py --autotest DIR     # drive every page offscreen with screenshots
python scripts/run_calibration.py              # older CLI calibration (legacy prompts/clicks)
python scripts/calibrations.py list [--all] | show [ID] | activate ID | status ID rejected | note ID TEXT | path [ID] | add FILE --kind K
python scripts/import_legacy_calibration.py <rig_config.json> legacy_<date>.h5   # then: calibrations.py add ... --kind imported
python scripts/convert_flatfield.py <cal.h5>   # power-law flat-field -> response-table (new _lut.h5 file)
python scripts/check_arena.py                  # physical arena edge vs active calibration (mm offset)
python scripts/projector_latency.py [--fullscreen on|off] [--late-latch-ms MS]   # flip -> light (polarisers on, ~2 min)
python scripts/projector_latency.py --analyze <rig.state_dir>/latency/<ts>        # re-analyse a projector test
python scripts/run_experiment.py diagnostics/latency_flash --no-metadata --set hardware.ir_backlight.enabled=false
python scripts/projector_latency.py --session <session dir>                       # end-to-end latency of that run
```

## Parity, faults, tests

```bash
python -m experiments.trail.legacy_parity <legacy_session_dir>   # replay a legacy session through trail/task.py
python scripts/tracker_parity.py               # tracker on legacy video: run before/after any tracker change
python scripts/fault_matrix.py                 # ~6 min, synthetic: every stage x {raise, stop, kill}
python -m pytest -q tests                      # hardware-free tests incl. GUI autotest + legacy replays (~4.5 min)
python -m pytest -q tests -m "not slow"        # quick loop (~1.5 min): skips the 5 long calibration/simulator tests (tests/conftest.py)
```

## Docs site

```bash
mkdocs serve        # see docs/development/docs.md (published by .github/workflows/docs.yml to GitHub Pages)
```
