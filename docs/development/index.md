# Development

!!! user "In plain words"
    This section is for whoever changes the rig's software. If you only run experiments, you do not need it.

It explains where things are in the code, the rules the project follows (for example: never touch the old
FlyProjection folder, never delete a calibration file), how to run the automatic tests, and how to add a setting or
a new experiment.

## Repository layout

Where each part of the software lives in the project folder. Run data and calibrations are deliberately kept
**outside** it, so updating the code can never touch them.

```text
FlyCLOPS-Zero/
├── config.yaml              rig configuration (camera, tracker, display, recording, hardware, ...)
├── run_experiments.sh       launcher: run console
├── calibrate.sh             launcher: calibration wizard (--verify: calibration check)
├── simulate.sh              launcher: experiment simulator (model flies, no hardware)
├── install_shortcuts.sh     installs the four desktop/menu shortcuts (icons in assets/icons/)
├── src/flyclopszero/        the Python package (installed editable)
│   ├── core/                shared-memory ring, ZMQ bus, HDF5 tables, stage runtime
│   ├── camera/  behavior/   frame sources; the tracker
│   ├── experiments/         experiment API, ordering, registry (no paradigm code)
│   ├── stimulus/            Scene, geometry, CPU rasteriser
│   ├── projection/          OpenGL renderer
│   ├── calibration/         Calibration model, engine, rigs, uniformity, wizard GUI
│   ├── datasets/  run/      metadata, datasets, forms; supervisor and run console
│   ├── sim/                 experiment simulator and fly model
│   ├── analysis/  io/       summary, legacy export, overlay; Kasa plug, LED panel
│   └── utils/               config loading and schema, GUI theme
├── processes/               one module per pipeline stage (camera, tracker, experiment, renderer, recorder, logger)
├── experiments/<family>/    the experiments themselves (experiment.py + YAML), family building blocks
├── scripts/                 command-line tools (see Reference → Command line)
├── calibrations/            README only (calibrations live in <rig.state_dir>/calibrations/, the calibration store)
├── assets/                  apriltag.png, fly_models/*.json
├── data/                    README only (run data: config.yaml data_dir = /mnt/sda1/FlyCLOPS-data)
├── tests/                   hardware-free pytest suite
├── docs/  mkdocs.yml        this documentation
├── AGENTS.md  CLAUDE.md     short instructions for coding agents (CLAUDE.md imports AGENTS.md)
└── docs/agent/              dense, up-to-date engineering notes, one topic per file
```

Package-by-package description: [Python API](../reference/api/index.md). Run-time picture:
[Architecture](../technical/architecture.md).

## Environment and branch

Which Python installation and which version of the code (git branch) the rig uses.

- Conda env `flyclops-zero` (Python 3.9): `~/mambaforge/envs/flyclops-zero/bin/python`. The package is installed
  editable from `src/`, so code changes take effect on the next run. Scripts `chdir` to the repo root themselves.
  Setup from scratch: [Installation](../getting-started/installation.md).
- Work happens on branch **`flyclops-v1`**; `main` is the base for pull requests. Commit only when the change is
  ready and tested.
- The legacy rig code at `/mnt/sda1/Rishika/FlyProjection` is **read-only reference** and still used in production
  until the switch. Never modify it. Its description: [Legacy FlyProjection](../legacy-flyprojection.md).

## Conventions and rules

The ground rules every change must keep, so that measurements stay correct and comparable and no data is lost
without anyone noticing.

!!! tech "The rules (from `AGENTS.md`, *Rules*)"
    **Units and coordinates**

    - Experiments work in mm, rad, mm/s and seconds; tracker outputs are camera px; **only `Calibration`** converts
      between them.
    - Membership tests ("fly on stimulus") are computed from geometry (`stimulus/geometry.py`). Never read pixels
      back from the projector image.

    **Data**

    - Never drop frames silently: count them and log them.
    - Every log row carries `frame_id` and monotonic ns timestamps.
    - Wall clock = `session.json: wall_ns_at_monotonic0` + monotonic.

    **Parameters**

    - Parameters go in YAML. Experiment configs are deep-merged over `config.yaml`; `--set key.path[i]=value`
      overrides either.
    - Keys are validated (`utils/config_schema.py`): an unknown key is an error with the nearest valid name;
      experiment YAML may only hold `experiment:` (and `legacy:`); `--set` cannot create keys.

    **Tests**

    - Keep `tests/` hardware-free. Use the synthetic camera, replay, and the simulated calibration rig.
    - Run `pytest` before finishing a change.

    **Hot path**

    - Changes to the hot path (camera → tracker → experiment → renderer, the rings and the bus) must report
      before/after numbers from `summary.json`: latency percentiles, skipped and lost frames, missed vblanks.

## Running the tests

The automatic tests check the whole software on a synthetic camera and a simulated rig, so they need no hardware
and never switch the camera, projector or lights. Run them after every code change.

```bash title="From the repo root"
# everything (~4.5 min)
~/mambaforge/envs/flyclops-zero/bin/python -m pytest -q tests
# quick loop (~1.5 min)
~/mambaforge/envs/flyclops-zero/bin/python -m pytest -q tests -m "not slow"
# one file
~/mambaforge/envs/flyclops-zero/bin/python -m pytest -q tests/test_config.py
```

| File | Covers |
|---|---|
| `tests/test_core.py` | rings (latest/sequential, overwrite), scene tessellation and geometry, `Schedule`, tracker accuracy on synthetic frames, `TableFile`, `set_dotted`, GL renderer vs CPU reference, flat-field shader vs CPU (all 256 codes) |
| `tests/test_calibration.py` | calibration engine on the simulated rig (end to end, dense registration, verification suite), uniformity at every drive level, power-law file conversion, wizard and verify GUI autotests |
| `tests/test_calibration_store.py` | calibration store: immutable entries, one active, lineage, lookups; runs use the active calibration with its ROI and exposure; the engine saves into the store; the console's calibration status line |
| `tests/test_config.py` | config schema, experiment YAML validation, strict `--set`, every key the code reads is listed |
| `tests/test_datasets.py` | run tag, dataset store and balancing, autofill, `prepare_run` dataset rules, forms offscreen, a `--metadata` run, run console autotest |
| `tests/test_experiments.py` | every experiment runs its schedule, trail lasso and task state machine, layout and names, balanced orders, source snapshot |
| `tests/test_legacy_parity.py` | replays of recorded legacy sessions (trail, strip/surround) through the new paradigm code; skipped when the recordings are not on this machine |
| `tests/test_run_robustness.py` | init timeout, stage exception, recorder drain, SIGTERM, killed supervisor, dropped rows, table type promotion, BlockID unwrap, tracker re-acquisition, every experiment's dry setup |
| `tests/test_simulator.py` | baked fly model, `FlySim`, bake round trip, every experiment simulates, error reporting, rasteriser, simulator window autotest |
| `tests/test_led.py` | LED panel autostart and failure reporting against a local fake `LEDClient` (no SSH, no Pi) |
| `tests/test_backup.py` | nightly backup with the real `rsync` into a temporary destination: layout, read-only copies, nothing re-sent or deleted, unfinished sessions wait, opt-out / archived / `_unassigned` rules, missing destination never created, live-run detection, systemd unit text; skipped when `rsync` is not installed |

The `slow` marker is applied by name in `tests/conftest.py` (`SLOW`: the GUI autotest, uniformity and power-law
conversion tests, the simulated end-to-end calibration, dense registration and the fly-model bake round trip). If one
of these tests is renamed, `conftest.py` warns on a full collection; update the list. `conftest.py` also caps
`OPENBLAS_NUM_THREADS` / `MKL_NUM_THREADS` at 4 (the thin-plate-spline solves are ~3× slower at one thread per CPU).

Longer, separate checks (not part of pytest):

- **Fault matrix**: `python scripts/fault_matrix.py` (~6 min, synthetic): each stage × {raise, SIGSTOP, SIGKILL}.
  Every cell must end failed, name the stage, leave no process or `/dev/shm` ring, and leave `data.h5` and both mp4s
  readable. Run it after any change to the supervisor, a stage's shutdown or the recorders.
  [Testing & fault matrix](../technical/testing.md).
- **Tracker parity**: `python scripts/tracker_parity.py` before and after any tracker change.
- **Legacy paradigm parity**: `python -m experiments.trail.legacy_parity <legacy_session_dir>`.

See [Command line](../reference/cli.md) for their options.

## Reporting hot-path changes

The "hot path" is the chain that turns a camera picture into a projector picture; its speed decides how quickly
the stimulus follows a fly. Any change to it must show, with numbers, that it did not make the rig slower or
less reliable.

1. Before the change, run the same workload twice and keep the session folders. A replay is the most
   repeatable load; on a quiet machine, for example:

    ```bash
    python scripts/run_experiment.py closed_loop_trail_blueback --replay <legacy session>/camera.mp4 \
        --headless --duration 60 --n-targets 3 --set camera.fps=108 --name before
    ```

2. Make the change, repeat with `--name after`.
3. Compare `summary.json` of the runs: `frame_to_flip_ms` (p50/p95/p99), `tracking_ms`, `tracker_skipped`,
   `missed_vblanks`, video `lost` frames, `log_rows_dropped`. Field meanings:
   [Data files: summary.json](../reference/data-files.md#summaryjson).
4. Put the before/after numbers in the commit message (and in `docs/agent/performance.md` if they change a stated figure).

!!! warning "Background load"
    Other processes on the rig PC (for example VS Code test discovery) cause missed vblanks and latency tails. Compare
    runs made under the same conditions, and say what the conditions were.

## Adding a configuration key

How to add a new setting so that it is checked for typos like every other setting.

1. Read the key in code with a default, e.g. `cfg.get("display", {}).get("my_key", 1.0)`.
2. Add it to `schema()` in `src/flyclopszero/utils/config_schema.py` (tracker keys: add a field to
   `TrackerParams`, the schema picks it up; experiment framework keys: `EXPERIMENT_FRAMEWORK_KEYS`).
3. Optionally add it with a comment to `config.yaml`.
4. Run `python -m pytest -q tests/test_config.py`: it fails if code reads a key the schema does not list, if
   `config.yaml` has an unlisted key, or if an experiment YAML has a key no code reads.
5. Document it in [Configuration keys](../reference/configuration.md).

Full rules and `--set` syntax: [Configuration keys → Adding a new configuration key](../reference/configuration.md#adding-a-new-configuration-key).

## Adding an experiment

Where a new experiment's code and numbers go, and the checks to run before it is used with flies.

Each experiment is written out in full in `experiments/<family>/<name>/experiment.py` (one `Experiment` subclass)
with its numbers in `config.yaml` (or several `<variant>.yaml`) next to it. Shared building blocks live in the family
folder (`trail/task.py`, `strip/conditions.py`, `chord/task.py`). There is no runner base class and no behaviour flags
in config: anything behaviourally different is a separate experiment.

Step by step, with a template: [Writing a new experiment](../experiments/writing.md). Before using it on flies:

1. `python -m pytest -q tests/test_experiments.py tests/test_config.py`.
2. Check the design in the simulator: `python scripts/simulate_experiment.py <family>/<name>`.
3. A hardware-free run: `python scripts/run_experiment.py <family>/<name> --camera synthetic --headless --fit-duration 30`.
4. On the rig, `--fit-duration 30` compresses the whole schedule for a quick hardware check.

## Calibration files

Calibrations are measurements of the rig that cannot be recreated later, so the software keeps every one of them
and never changes a stored file.

!!! safety "Never delete calibration files"
    - Calibrations live outside the repository, in the **calibration store** `<rig.state_dir>/calibrations/`
      (`/mnt/sda1/FlyCLOPS-rig/calibrations/`; `calibration/store.py`, CLI `scripts/calibrations.py`). The store is
      the only copy on the rig (apart from each session's own `calibration.h5`). It is copied nightly to
      `<backup.dest>/calibrations/` with the data ([Backups](../technical/datasets.md#backups)).
    - Stored files are read-only and never modified; updates are new entries with a `parent`. Never delete one:
      mark it `rejected` (`scripts/calibrations.py status ID rejected --reason …`).
    - The active one is the store's `active` entry (`config.yaml: rig.calibration: active`). Change it with the
      wizard's *Activate* box or `scripts/calibrations.py activate ID`; neither edits `config.yaml`. The camera
      ROI and experiment exposure come from the calibration.
    - Every run copies the calibration into its session folder (sha1 checked) and every stage loads that copy; a
      Basler run refuses a camera ROI that does not match the calibration.
    - Simulated calibrations (`--simulate`, `--autotest`) are never activated and never enter the store (they go to
      `/tmp/flyclops-calibrations-sim/` or `--out`; their logs to `/tmp/flyclops-calibration-logs/`). Tests use
      temporary stores, and `test_gui_autotest` checks that nothing new appears in the repository's `calibrations/`.
    - The migration of 2026-11-30 set simulated files and test leftovers aside in the store's `_attic/`; that folder
      has since been deleted. See [Managing calibrations](../user-guide/calibrations.md).

How calibration works: [Calibration internals](../technical/calibration.md). How to do one:
[Calibration wizard](../user-guide/calibration-wizard.md).

## See also

- [Building these docs](docs.md).
- [Python API](../reference/api/index.md), [Command line](../reference/cli.md), [Configuration keys](../reference/configuration.md).
- [Testing & fault matrix](../technical/testing.md), [Performance & latency](../technical/performance.md).
