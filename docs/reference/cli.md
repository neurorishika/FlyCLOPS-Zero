# Command line

!!! user "In plain words"
    Everything FlyCLOPS-Zero does starts from a small program in the `scripts/` folder. Most days
    you only need the **desktop icon** (it opens the run console) and, now and then, the
    **calibration wizard**.

This page lists every program, what it is for, when you would use it, every option it accepts, and real
examples you can copy. Programs marked **drives hardware** switch on the camera, projector, IR backlight or
LED panel: only run those on the rig PC, with the rig set up, and never two of them at once.

??? tech "Under the hood"
    All Python scripts live in `scripts/` (plus `scripts/compatibility/` and the module
    `experiments/trail/legacy_parity.py`). Each one inserts `src/` into `sys.path`, `chdir`s to the
    repo root and loads `config.yaml` through `flyclopszero.utils.config_loader.load_rig_config`,
    so they can be started from any directory. Argument parsing happens inside `main()`; nothing
    touches hardware at import time, so `--help` is always safe. The help texts below are the
    real output of `--help` (captured 2026-11-30 on the rig PC, Python 3.9, conda env
    `flyclops-zero`).

## Before you start

Every command on this page is run **from the repository folder** with the project's Python:

```bash title="Open a terminal in the repo and use the flyclops-zero Python"
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
# or call ~/mambaforge/envs/flyclops-zero/bin/python directly
conda activate flyclops-zero
python scripts/run_experiment.py --help
```

!!! safety "Safety: one camera program at a time"
    Only one program can own the Basler camera. The launchers `run_experiments.sh` and
    `calibrate.sh` refuse to start when a calibration or experiment is already running. When you
    start scripts by hand, check first that no other FlyCLOPS-Zero window is open. Programs that
    use the synthetic camera, a replayed video, `--simulate` or `--autotest` do not use the camera
    and are always safe.

### At a glance

| Program | What it is for | Drives hardware? | Who uses it |
|---|---|---|---|
| [`install_shortcuts.sh`](#install_shortcutssh) | Put the four FlyCLOPS icons on the desktop and in the menu | no | technician, once |
| [`run_experiments.sh`](#run_experimentssh-and-the-desktop-icon) / desktop icon | Open the run console | yes | technician, daily |
| [`simulate.sh`](#simulatesh) / desktop icon | Open the experiment simulator launcher | no | technician, developer |
| [`scripts/run_experiment.py`](#run_experimentpy) | Run console, scripted runs, test runs | yes (Basler); no with synthetic/replay | technician, developer |
| [`scripts/datasets.py`](#datasetspy) | List, create, show, review, archive datasets | no | technician |
| [`scripts/backup_data.py`](#backup_datapy) | Nightly backup of runs and calibrations; check it, run it now, leave a dataset out | no | technician (check), maintainer (setup) |
| [`scripts/simulate_experiment.py`](#simulate_experimentpy) | Check an experiment's design with model flies | no | technician, developer |
| [`calibrate.sh`](#calibratesh) / [`scripts/calibrate.py`](#calibratepy) | Calibration wizard and verification | yes (unless `--simulate`/`--autotest`) | technician, with care |
| [`scripts/check_arena.py`](#check_arenapy) | Has the arena moved relative to the calibration? | yes (camera) | technician |
| [`scripts/run_focus.py`](#run_focuspy) | Focus aid: projector grid + camera sharpness | yes | technician |
| [`scripts/view_live.py`](#view_livepy) | Watch the tracking of a running session | no (read-only) | technician |
| [`scripts/stability_test.py`](#stability_testpy) | Projector drift over time | yes | developer |
| [`scripts/run_calibration.py`](#run_calibrationpy) | Older CLI calibration (legacy clicks) | yes (unless `--simulate`) | developer |
| [`scripts/calibrations.py`](#calibrationspy) | The calibration store: list, show, activate, reject calibrations | no | technician, developer |
| [`scripts/convert_flatfield.py`](#convert_flatfieldpy) | Convert an old flat-field to the response-table model | no | developer |
| [`scripts/compatibility/import_legacy_calibration.py`](#import_legacy_calibrationpy) | Import a legacy `rig_config.json` | no | developer |
| [`scripts/bake_fly_model.py`](#bake_fly_modelpy) | Re-fit the simulator's fly model | no | developer |
| [`scripts/fault_matrix.py`](#fault_matrixpy) | Fault-injection test of the whole pipeline | no (synthetic) | developer |
| [`scripts/tracker_parity.py`](#tracker_paritypy) | Tracker vs legacy positions on recorded video | no | developer |
| [`python -m experiments.trail.legacy_parity`](#experimentstraillegacy_parity) | Trail task logic vs legacy recordings | no | developer |

---

## Launchers (desktop)

### `install_shortcuts.sh`

!!! user "In plain words"
    Run it once on the rig PC. It puts four icons on the desktop and in the application menu:
    **FlyCLOPS Experiments**, **FlyCLOPS Calibration**, **FlyCLOPS Verify** and **FlyCLOPS Simulator**.
    Pictures and which icon to use when: [Desktop shortcuts](../getting-started/installation.md#desktop-shortcuts).

| Option | Meaning |
|---|---|
| *(none)* | Install desktop icons and application-menu entries (replaces existing ones of the same name). |
| `--menu-only` | Only the application menu entries. |
| `--desktop-only` | Only the desktop icons. |
| `--dry-run` | Print the entries it would write; change nothing. |
| `--uninstall` | Remove the four shortcuts (only files that mention FlyCLOPS). |
| `-h`, `--help` | Show the usage. |

| Shortcut file | Exec | Icon |
|---|---|---|
| `FlyCLOPS-Experiments.desktop` | `run_experiments.sh` | `assets/icons/experiments.png` |
| `FlyCLOPS-Calibration.desktop` | `calibrate.sh` | `assets/icons/calibration.png` |
| `FlyCLOPS-Verify.desktop` | `calibrate.sh --verify` | `assets/icons/verify.png` |
| `FlyCLOPS-Simulator.desktop` | `simulate.sh` | `assets/icons/simulator.png` |

```ini title="One installed entry (~/Desktop/FlyCLOPS-Verify.desktop)"
[Desktop Entry]
Type=Application
Version=1.0
Name=FlyCLOPS Verify
Comment=Check the active calibration against the rig (calibrate.sh --verify)
Exec=gnome-terminal --title="FlyCLOPS verify calibration" -- /mnt/sda1/Rishika/FlyCLOPS-Zero/calibrate.sh --verify
Path=/mnt/sda1/Rishika/FlyCLOPS-Zero
Icon=/mnt/sda1/Rishika/FlyCLOPS-Zero/assets/icons/verify.png
Terminal=false
Categories=Science;
StartupNotify=true
```

| Exit status | Meaning |
|---|---|
| 0 | Done |
| 1 | A launcher script is missing or not executable (the others are still installed) |
| 2 | Unknown option |

??? tech "Under the hood"
    Destinations: `xdg-user-dir DESKTOP` (fallback `~/Desktop`) and `${XDG_DATA_HOME:-~/.local/share}/applications`,
    overridable with `FLYCLOPS_DESKTOP_DIR` / `FLYCLOPS_APPS_DIR`. Terminal: `gnome-terminal`, else
    `x-terminal-emulator`, else `xterm`, else `Terminal=true`; `FLYCLOPS_TERMINAL` overrides it (`%TITLE%` is
    replaced by the window title). Desktop copies are `chmod +x` and `gio set … metadata::trusted true`;
    `update-desktop-database` refreshes the menu. Tested by `tests/test_simulator.py::test_install_shortcuts`.

### `run_experiments.sh` and the desktop icon

!!! user "In plain words"
    This is how a normal experiment day starts. Double-click **FlyCLOPS Experiments** on the
    desktop (or run `./run_experiments.sh` in a terminal). A terminal opens and shows the log, and
    the run console window appears. Keep the terminal open; close the console window when you
    are done for the day. See [Run console](../user-guide/run-console.md).

**What it does**, step by step (from `run_experiments.sh`):

1. Finds the Python of the `flyclops-zero` env (`$HOME/mambaforge/envs/flyclops-zero/bin/python`,
   or the path in the environment variable `FLYCLOPS_PYTHON`). If it is missing it prints
   `Python not found at …` and exits with status 1.
2. Sets `DISPLAY=:0` if no display is set.
3. Checks that no other `scripts/calibrate.py` or `scripts/run_experiment.py` is running on the
   camera (synthetic, replay, `--autotest`, `--simulate`, `--smoke` and `--help` runs are ignored).
   If one is, it prints `The camera is in use (a calibration or experiment is already running):`
   with the process list and exits with status 1.
4. Prints `FlyCLOPS-Zero experiments (<date>); data: <data_dir>/<dataset>/<group>/<run>/ (or the console's Data folder)`,
   with `data_dir` read from `config.yaml` (`/mnt/sda1/FlyCLOPS-data` on this rig).
5. Runs `scripts/run_experiment.py` with **all the arguments you gave it** (so
   `./run_experiments.sh --dataset OrcoCsChr_trail` preselects a dataset).
6. If the console exits with an error, it prints the status and waits for ++enter++ so you can
   read the message before the terminal closes.

```bash title="Examples"
# run console (normal use)
./run_experiments.sh
# console with a dataset preselected
./run_experiments.sh --dataset OrcoCsChr_trail
# rehearse the console without hardware
./run_experiments.sh --console --camera synthetic --headless
```

The desktop icon is installed by [`install_shortcuts.sh`](#install_shortcutssh).

| Exit status | Meaning |
|---|---|
| 0 | Console closed normally |
| 1 | Python not found, or the camera is already in use |
| other | The status of `run_experiment.py` (see [exit codes](#run_experimentpy-exit-codes)) |

!!! safety "Safety"
    Drives hardware: the camera, projector, IR backlight (Kasa plug) and LED panel are used for
    every real run. Unless you add `--camera synthetic` or `--replay`, flies in the arena will be
    stimulated as soon as you press **Start** in the console.

### `calibrate.sh`

!!! user "In plain words"
    The one-click launcher for the calibration wizard. Use it after the projector, camera or arena
    has been moved, or when the arena check warns. Follow the
    [Calibration wizard](../user-guide/calibration-wizard.md) guide.

It works exactly like `run_experiments.sh` (same Python lookup, same "camera in use" check, same
pause on error) but runs `scripts/calibrate.py` with your arguments and prints
`FlyCLOPS-Zero calibration (<date>); session logs: the calibration store's logs/ (python scripts/calibrations.py path -> its folder)`.
Real-rig wizard sessions log to `/mnt/sda1/FlyCLOPS-rig/calibrations/logs/` (the log's first line names the
file); simulated sessions (`--simulate`, `--autotest`) log to `/tmp/flyclops-calibration-logs/`.

```bash title="Examples"
./calibrate.sh             # full calibration
./calibrate.sh --verify    # check the active calibration against the rig
./calibrate.sh --edges     # re-measure only the arena edges
```

!!! safety "Safety"
    Drives hardware (camera, projector, IR backlight). The wizard tells you when to change the
    filters. Remove the flies before calibrating: the projector shows bright white fields.

### `simulate.sh`

!!! user "In plain words"
    Opens the experiment simulator: pick any experiment, look at its plan, and watch it with
    computer flies. Desktop icon **FlyCLOPS Simulator**. Nothing is recorded and the rig is not
    used. Guide: [Experiment simulator](../user-guide/simulator.md).

It works like `run_experiments.sh` (same Python lookup, same pause on error) **without** the
"camera in use" check, and runs `scripts/simulate_experiment.py` with your arguments. With no
arguments that is the simulator launcher; with an experiment name, that experiment's simulator
window (all options: [`simulate_experiment.py`](#simulate_experimentpy)).

```bash title="Examples"
./simulate.sh                                   # launcher: pick an experiment
./simulate.sh strip/gradient_motion             # one experiment's window
./simulate.sh trail/surround_trail --n-flies 4 --no-ui   # to the end, summary in the terminal
```

| Exit status | Meaning |
|---|---|
| 0 | Window closed normally (or `--no-ui` run finished without an experiment error) |
| 1 | Python not found, or the experiment code raised (`--no-ui`) |
| 2 | Bad options |

---

## Running experiments

### `run_experiment.py`

!!! user "In plain words"
    The main program. With no options it opens the **run console** (the same as the desktop icon).
    With options you can also: start one dataset run without the console (`--metadata`), or make a
    **test run** that goes to `<data folder>/_unassigned/` and never into a dataset (synthetic camera,
    replayed video, shortened schedule).

??? tech "Under the hood"
    `main()` decides between three modes:

    - **Test run** if `--no-metadata`, or (without `--console`, `--autotest` or `--metadata`) the
      camera is not `basler`, `--fit-duration` is given or `--headless` is set. Needs the
      positional `experiment`. Session folder `<data_dir>/_unassigned/<stamp>_<experiment>[_<name>]/`.
    - **Scripted dataset run** with `--metadata FILE`: `pre_from_file` autofills missing fields
      (`datasets.autofill.suggest_pre`), runs `schema.validate_pre` and checks the group.
    - Otherwise the **run console** (`flyclopszero.run.console.main`).

    Every mode goes through `run.session.prepare_run` → `RunSession.start / poll / finish /
    postprocess` (see [Supervisor & shutdown](../technical/supervisor.md)). In terminal mode,
    ++ctrl+c++ once requests an ordered stop; twice kills the stages. SIGTERM and SIGHUP act like the
    first ++ctrl+c++; after SIGHUP the messages go to `logs/supervisor.log`.

    Command-line overrides are applied by `run.session.apply_overrides`:
    `--camera` → `camera.type`; `--replay` → `camera.type=replay`, `camera.path`;
    `--preview` → `display.preview`; `--headless` → `display.headless`;
    `--no-record` → `recording.camera.enabled` and `recording.stimulus.enabled` = false;
    `--duration` → `experiment.max_duration_s`; `--fit-duration` → `experiment.fit_duration_s`;
    `--n-targets` → `experiment.n_targets`; each `--set` → `utils.config_loader.set_dotted`.

??? example "Full `--help` output"

    ```text title="python scripts/run_experiment.py --help"
    usage: run_experiment.py [-h] [--dataset DATASET] [--metadata JSON]
                             [--add-group] [--console] [--no-metadata]
                             [--set KEY=VALUE]
                             [--camera {basler,synthetic,replay}] [--replay VIDEO]
                             [--preview] [--headless] [--no-record]
                             [--duration DURATION] [--fit-duration FIT_DURATION]
                             [--name NAME] [--n-targets N_TARGETS]
                             [--data-dir DATA_DIR] [--autotest DIR]
                             [--autotest-genotype AUTOTEST_GENOTYPE]
                             [experiment]

    Run FlyCLOPS-Zero experiments.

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

    positional arguments:
      experiment            test runs: experiment id or legacy name (dataset runs
                            use the dataset's experiment)

    optional arguments:
      -h, --help            show this help message and exit
      --dataset DATASET     dataset to preselect (console) or record into
                            (--metadata)
      --metadata JSON       dataset run without UI: pre-run metadata from a file
                            (missing fields autofilled)
      --add-group, --add-genotype
                            with --metadata: confirm adding a genotype x
                            manipulation group new to the dataset
      --console             open the run console even for a simulated camera
                            (rehearsal)
      --no-metadata         test run outside any dataset (<data_dir>/_unassigned)
      --set KEY=VALUE       override config, e.g. --set experiment.stim_s=960
      --camera {basler,synthetic,replay}
                            override camera.type
      --replay VIDEO        replay a recorded video as the camera
      --preview             render in a small window on the operator screen
                            instead of the projector
      --headless            render offscreen (no window)
      --no-record           disable video recording
      --duration DURATION   hard cap on experiment duration (s)
      --fit-duration FIT_DURATION
                            testing: compress the whole schedule into this many
                            seconds
      --name NAME           test runs: suffix for the session folder in
                            _unassigned
      --n-targets N_TARGETS
                            test runs: number of flies
      --data-dir DATA_DIR   data root (default: the console's data folder, else
                            config.yaml data_dir)
      --autotest DIR        (tests) drive one console run automatically;
                            screenshots into DIR
      --autotest-genotype AUTOTEST_GENOTYPE
    ```

#### Options

| Option | Plain meaning | Technical detail |
|---|---|---|
| `experiment` | Which experiment to run, for test runs only. | Experiment id (`strip/gradient_motion`, `trail/closed_loop_trail/<variant>`) or a legacy name (`closed_loop_trail_blueback`), resolved by `experiments.registry.resolve`. Dataset runs take the dataset's experiment; naming a different one is an error. See [Experiments](../experiments/index.md). |
| `--dataset NAME` | Preselect this dataset in the console, or record into it with `--metadata`. | Overrides the `dataset` field of the metadata file. |
| `--metadata JSON` | Start one dataset run with no window, using fly details from a file. | Missing fields are autofilled as in the console; the review is automatic (included if completed). Validation errors stop with `metadata file: …`. |
| `--add-group` (`--add-genotype`) | Yes, add this genotype/manipulation group to the dataset. | Without it a new group stops the run: `group '…' … is not part of dataset …; add --add-group to add it, or use another dataset`. |
| `--console` | Open the console even with a simulated camera. | For rehearsals; such runs are still recorded into the chosen dataset (a banner says so). |
| `--no-metadata` | Make a test run, even on the real camera. | Session goes to `_unassigned/`, no forms, no counterbalancing record. |
| `--set KEY=VALUE` | Change one setting for this run only. | Repeatable. Dotted path with optional list indices, value parsed as YAML. Unknown keys are refused with the nearest valid name. See [Configuration keys](configuration.md). |
| `--camera {basler,synthetic,replay}` | Which camera to use. | `synthetic` draws moving model flies; no IR backlight or LED panel is switched for a non-`basler` camera. |
| `--replay VIDEO` | Use a recorded `camera.mp4` as the camera. | Sets `camera.type=replay` and `camera.path`. |
| `--preview` | Show the stimulus in a small window on your screen instead of the projector. | `display.preview: true`. |
| `--headless` | Draw the stimulus off-screen (nothing is shown). | `display.headless: true`; on its own makes the run a test run. |
| `--no-record` | Do not write `camera.mp4` / `stimulus.mp4`. | Tables in `data.h5` are still written. |
| `--duration S` | Stop the experiment after S seconds at the latest. | `experiment.max_duration_s`; the run ends as `truncated`. |
| `--fit-duration S` | Squeeze the whole schedule into S seconds. | `experiment.fit_duration_s`; used for hardware checks of every segment. Makes the run a test run. |
| `--name NAME` | Extra word in the test-run folder name. | Test runs only (error otherwise). |
| `--n-targets N` | Number of flies for a test run. | Test runs only; dataset runs take the counts from the metadata. |
| `--data-dir DIR` | Where datasets (and test runs) are stored. | Default: the folder remembered by the console (QSettings `FlyCLOPS-Zero/run-console`; not for `--metadata`/`--autotest`), then `data_dir` in `config.yaml` (`/mnt/sda1/FlyCLOPS-data`). |
| `--autotest DIR` | (Developers) drive one console run automatically and save screenshots. | Creates the dataset `autotest` (or `--dataset`) if needed; default experiment `closed_loop_trail_blueback`. Used by the GUI test and to [regenerate screenshots](../development/docs.md). |
| `--autotest-genotype G` | Genotype typed by the autotest. | Default `AUTOTEST`. |

#### Examples

=== "Normal day"

    ```bash
    # same as the desktop icon
    python scripts/run_experiment.py
    # dataset preselected
    python scripts/run_experiment.py --dataset OrcoCsChr_trail
    ```

=== "Test run, no hardware"

    ```bash
    python scripts/run_experiment.py strip/gradient_motion --camera synthetic --headless \
        --fit-duration 8 --no-record --data-dir /tmp/fcz_test
    ```

    Real output (2026-11-30, shortened; progress lines removed):

    ```text
    FlyCLOPS-Zero | test run | strip/gradient_motion | session /tmp/fcz_test/_unassigned/20261130_114908_strip-gradient_motion
    shutting down...
      camera exited (0)
      experiment exited (0)
      tracker exited (0)
      renderer exited (0)
      logger exited (0)
    ========================================================================
    camera fps (device clock): 78.09
    tracker: 536 frames, skipped 117 | frame->tracked ms: p50=21.4 p95=29.9 p99=33.8 max=57.3
    render: 464 flips, missed vblanks 0 | flip interval ms: p50=17.5 p95=19.5 p99=21.2 max=22.5
    latency frame-available->flip ms: p50=31.8 p95=48.3 p99=79.1 max=125.4
    video: camera 0 frames (missing ids n/a), stimulus 0 frames
      event tracker:track_reacquired {"frame_id": 64, "id": 1, "missing_s": 0.386, "dist_px": 330.22, ...}
      event experiment:segment {"index": 2, "name": "grating", "params": {}}
      event tracker:arena_check {"detected_center_px": [1027.2, 1021.5], ..., "center_offset_mm": 0.45, ...}
      event experiment:experiment_finished {"t": 8.012374808, "reason": "schedule_complete"}
      event camera:camera_stopped frames=654 gaps=0
    ========================================================================
    run completed (schedule_complete)
    legacy-format data: /tmp/fcz_test/_unassigned/20261130_114908_strip-gradient_motion/data_legacy.h5
    session saved to /tmp/fcz_test/_unassigned/20261130_114908_strip-gradient_motion
    ```

    The synthetic camera renders frames on the CPU, so its latency figures are much worse than
    the real rig's (see [Performance](../technical/performance.md)). The events are listed in
    [Events](events.md).

=== "Scripted dataset run"

    ```json title="pre.json"
    {"dataset": "Demo_strip", "experimenter": "RU0", "sex": "male", "num_males": 3, "num_females": 0,
     "genotype_male": "OrcoCsChr", "dob_male": "20261125", "starvation_h": 0}
    ```

    ```bash
    python scripts/run_experiment.py --metadata pre.json
    # refused if OrcoCsChr is a new group:
    # group 'OrcoCsChr' (genotype x manipulation) is not part of dataset Demo_strip (groups: none yet);
    # add --add-group to add it, or use another dataset
    python scripts/run_experiment.py --metadata pre.json --add-group
    # added group OrcoCsChr to dataset Demo_strip
    # FlyCLOPS-Zero | dataset Demo_strip | strip/gradient_motion | session /mnt/sda1/FlyCLOPS-data/Demo_strip/OrcoCsChr/20261130_RU0_bh_ol_r01_fcz1_3m_0f
    # flies: 3 m / 0 f, group OrcoCsChr | balancing cell has 0 earlier runs
    ```

    The required fields are listed in [Data files](data-files.md) (`metadata.json`, `pre`).
    Date, time, run number, rig id and the experiment are always filled in by the program.

=== "Replay, overrides, hardware check"

    ```bash
    # replay a recorded video and watch the stimulus in a window on the operator screen
    python scripts/run_experiment.py strip/gradient_motion --replay /mnt/sda1/FlyCLOPS-data/<dataset>/<group>/<run>/camera.mp4 --preview

    # change settings for one run (list index and dotted keys)
    python scripts/run_experiment.py strip/gradient_motion --camera synthetic --headless --duration 30 \
        --set experiment.color[0]=0.5 --set display.late_latch_ms=4

    # hardware check on the real rig: every segment of the schedule in 30 s (goes to _unassigned)
    python scripts/run_experiment.py strip/gradient_motion --fit-duration 30
    ```

    A mistyped key fails before anything starts, with exit status 2:
    `config error: --set display.late_lach_ms: unknown config key 'late_lach_ms' (did you mean 'late_latch_ms'?)`

#### Outputs { #run_experimentpy-outputs }

- A session folder with `metadata.json` (dataset runs), `data.h5`, `camera.mp4`, `stimulus.mp4`,
  `data_legacy.h5`, `overlay_x20.mp4`, `session.json`, `summary.json`, `calibration.h5` (the calibration used), `logs/` and more. Every file is
  described in [Data files & tables](data-files.md).
- Dataset runs update the dataset's `runs.csv`.
- The terminal prints a latency/drop summary and the run's events at the end.

#### Exit codes { #run_experimentpy-exit-codes }

| Code | Meaning |
|---|---|
| 0 | The run ended normally: `completed`, `truncated` (hit `--duration`) or `stopped` by the operator. The console returns 0 when its window is closed. |
| 1 | The run **failed**: a stage crashed or stalled, tracking never initialised (`init_timeout`), the hardware setup failed, or a `--metadata` file was refused (the message is printed). |
| 2 | Usage error: unknown config key, unknown experiment, a test run without an experiment, or `--n-targets`/`--name` on a dataset run. |

!!! safety "Safety"
    - **Drives hardware** when the camera is `basler` (the default in `config.yaml`): the IR
      backlight and LED panel are switched, and the projector shows the stimulus. This includes
      `--fit-duration` and `--no-metadata` runs on the real camera.
    - With `--camera synthetic` or `--replay`, the IR backlight and LED panel are **not** touched.
      Without `--headless` or `--preview`, the renderer still opens its window on the projector
      output.
    - Press ++ctrl+c++ **once** to stop: the data is finalised. A second ++ctrl+c++ kills the
      stages and can leave the last second of video incomplete.

### `datasets.py`

!!! user "In plain words"
    Manages **datasets** (one experiment plus its fly groups) from the terminal. The run console does
    most of this itself; use this program for "review later" runs and for a quick overview.
    See [Datasets & groups](../user-guide/datasets.md) and [Reviewing a run](../user-guide/review.md).

What it can do: list datasets, create a new one, see all runs and how many runs each counterbalancing cell
has, review runs you left for later, hide old datasets (archive), and free disk space taken by old test runs.

??? example "Full `--help` output"

    ```text title="python scripts/datasets.py --help"
    usage: datasets.py [-h] [--data-dir DATA_DIR]
                       {list,create,show,archive,unarchive,reindex,lock,unlock,prune-unassigned,review}
                       ...

    Manage datasets (projects) and review runs.

        python scripts/datasets.py list [--all]
        python scripts/datasets.py create NAME --experiment EXP [--description TEXT] [--experimenter ID] [--room ROOM]
        python scripts/datasets.py show NAME              # runs + counterbalancing cells
        python scripts/datasets.py review NAME [SESSION]  # post-run form for runs awaiting review (or one run)
        python scripts/datasets.py archive NAME | unarchive NAME
        python scripts/datasets.py reindex NAME           # rebuild runs.csv from the sessions' metadata.json
        python scripts/datasets.py unlock SESSION_DIR     # make a finished session writable (deliberate re-processing)
        python scripts/datasets.py lock SESSION_DIR       # make it read-only again (done automatically after a run)
        python scripts/datasets.py prune-unassigned [--days N] [--dry-run]   # old test runs: drop data.h5 / videos, keep summaries

    A dataset is ``<data_dir>/<NAME>/``: ONE experiment, its genotype x manipulation groups,
    ``dataset.yaml``, ``runs.csv`` and ``<group>/<run_tag>/`` session folders. Archived datasets are hidden
    from the run console but kept on disk. The data root is ``config.yaml: data_dir`` (outside the repo;
    this rig: /mnt/sda1/FlyCLOPS-data), or ``--data-dir``.

    positional arguments:
      {list,create,show,archive,unarchive,reindex,lock,unlock,prune-unassigned,review}
        prune-unassigned    test runs older than --days: remove data.h5 / videos /
                            calibration copy

    optional arguments:
      -h, --help            show this help message and exit
      --data-dir DATA_DIR
    ```

`--data-dir` goes **before** the subcommand (`python scripts/datasets.py --data-dir /path list`).
Default: `data_dir` from `config.yaml` (`/mnt/sda1/FlyCLOPS-data`). Note that, unlike the console, this
program does not use the console's remembered data folder.

| Subcommand | Arguments | What it does |
|---|---|---|
| `list` | `[--all]` | One line per dataset: name, experiment, runs, included, rejected, awaiting review, description. `--all` includes archived datasets. |
| `create` | `NAME --experiment EXP [--description TEXT] [--experimenter ID] [--room ROOM]` | Creates `<data_dir>/NAME/` with `dataset.yaml`. The experiment (id or legacy name) is **fixed** for the dataset. `--experimenter`/`--room` become the dataset's defaults. |
| `show` | `NAME` | All runs (run tag, experiment, group, sex, run status, review state, rejection reason, segment order) and the counterbalancing cells (experiment × group × sex) with counts per state. |
| `review` | `NAME [SESSION] [--all]` | Opens the post-run review form for each run awaiting review, or for one run (`SESSION` = run tag, the folder name), or every run with `--all`. Rewrites `runs.csv` afterwards. Prints `reviewed n/m`. |
| `archive` / `unarchive` | `NAME` | Hides the dataset from the run console (or shows it again). Nothing is deleted. |
| `reindex` | `NAME` | Rebuilds `runs.csv` from every session's `metadata.json`. Use it after copying or moving session folders by hand. |
| `unlock` | `SESSION_DIR` | Makes a finished (locked) session's files writable again, for a deliberate re-processing (e.g. re-running the legacy export, which otherwise fails with `PermissionError`). Prints `unlocked N files in …`. |
| `lock` | `SESSION_DIR` | Makes the session's files read-only again, except `metadata.json` (done automatically at the end of every run's post-processing). Prints `locked N files in … (metadata.json stays writable)`. See [Locked sessions](../user-guide/data-outputs.md#locked-sessions). |
| `prune-unassigned` | `[--days N] [--dry-run]` | Frees disk space taken by old **test runs** (only `<data_dir>/_unassigned/`; dataset runs are never touched). For each finished, unnamed test run whose `summary.json` is older than `N` days (default `unassigned_keep_days` from `config.yaml`, 14; `0` = never) it removes `data.h5`, `data_legacy.h5`, `calibration.h5` and every `*.mp4`, and writes `PRUNED.json` listing what was removed. Test runs started with `--name`, unfinished runs and already pruned runs are kept. `--dry-run` only prints what would go. Prints one line per run, then the total freed and how many were kept. The same pruning runs automatically at the start of every `run_experiment.py` start (except `--autotest`). |

??? example "Subcommand help (real output)"

    ```text title="Subcommand help (real output)"
    usage: datasets.py create [-h] --experiment EXPERIMENT
                              [--description DESCRIPTION]
                              [--experimenter EXPERIMENTER] [--room ROOM]
                              name
      --experiment EXPERIMENT
                            the dataset's experiment (id or legacy name); fixed
                            for the dataset

    usage: datasets.py review [-h] [--all] name [session]
      session     run tag (folder name); default: all runs awaiting review
      --all       review every run, not only those awaiting review

    usage: datasets.py list [-h] [--all]
      --all       include archived datasets
    ```

**Examples** (real output, scratch data folder):

```console
$ python scripts/datasets.py create Demo_strip --experiment strip/gradient_motion --description "CLI doc demo" --experimenter RU0
created /…/Demo_strip

$ python scripts/datasets.py list
Demo_strip                       strip/gradient_motion                           1 runs     1 included    0 rejected  | CLI doc demo

$ python scripts/datasets.py show Demo_strip
Demo_strip: strip/gradient_motion
CLI doc demo
/…/Demo_strip
groups: OrcoCsChr

  20261130_RU0_bh_ol_r01_fcz1_3m_0f                       strip/gradient_motion                              OrcoCsChr            male   completed included  [grating burn_in gradient]

cells (experiment x group x sex):
  strip/gradient_motion                              OrcoCsChr            male   included 1

$ python scripts/datasets.py review Demo_strip              # nothing left to review
nothing to review
```

| Exit code | Meaning |
|---|---|
| 0 | Done (also "nothing to review") |
| 2 | `review NAME SESSION`: no such run in the dataset |
| non-zero with a traceback | Unknown dataset name, or a dataset that already exists on `create` |

??? tech "Under the hood"
    Backed by `flyclopszero.datasets.store.DataRoot` (`datasets`, `create`, `dataset`) and
    `Dataset` (`summary`, `runs`, `awaiting_review`, `set_archived`, `write_index`); the review
    form is `datasets.form.review_runs`, the same widget the console uses. Counterbalancing cells
    come from `datasets.schema.balance_cell`. See
    [Datasets & metadata internals](../technical/datasets.md).

!!! safety "Safety"
    No hardware. `review` changes `metadata.json` (the post-run decision; corrections are
    recorded, not overwritten silently). Archiving never deletes data.

### `backup_data.py`

!!! user "In plain words"
    Copies your finished runs and the calibration store from the rig to the lab's backup share
    (`/mnt/hermes/FlyCLOPS-Zero/` on this rig). It runs **by itself every night at 02:30**. See also
    [Backing up](../user-guide/data-outputs.md#backing-up).

You only use it by hand to:

- **check that last night's backup worked** (`status`);
- make an extra backup now (`now`, for example before a long weekend);
- leave a practice dataset out (`exclude`).

The copy is one way: nothing on the rig is changed, nothing in the backup is ever deleted, and the backed-up
files are read-only. It never copies while a run is in progress, so it cannot disturb an experiment.

??? example "Full `--help` output"

    ```text title="python scripts/backup_data.py --help"
    usage: backup_data.py [-h] [--data-dir DATA_DIR] [--set backup.KEY=VALUE]
                          {status,now,nightly,exclude,include,install,uninstall}
                          ...

    Back up run data and calibrations (one-way rsync, nothing deleted, copies read-only).

        python scripts/backup_data.py status                 # settings, timer, last backup, per-dataset on/off, pending
        python scripts/backup_data.py now [--dry-run] [--dataset NAME ...] [--include-unassigned] [--no-calibrations]
        python scripts/backup_data.py exclude NAME           # dataset.yaml: backup: false (left out of every backup)
        python scripts/backup_data.py include NAME           # back in
        python scripts/backup_data.py install                # systemd user timer, nightly at backup.time
        python scripts/backup_data.py uninstall              # remove the timer (backups already made stay)
        python scripts/backup_data.py nightly                # what the timer runs: honours backup.enabled, waits out a run

    Settings: ``config.yaml: backup`` (dest, time, calibrations, include_archived, include_unassigned,
    bwlimit_mbps, wait_for_run_min, stale_after_h); ``--set backup.key=value`` overrides one for this call.
    Destination layout: ``<dest>/data/<dataset>/...`` and ``<dest>/calibrations/...``. History:
    ``<rig.state_dir>/backup/history.jsonl``. Detail: docs/agent/datasets.md.

    positional arguments:
      {status,now,nightly,exclude,include,install,uninstall}
        now                 back up now (ignores backup.enabled; does not wait for
                            a run to end)
        nightly             the timer's job: skipped if backup.enabled is false;
                            waits while a run is in progress

    optional arguments:
      -h, --help            show this help message and exit
      --data-dir DATA_DIR   data root (default: config.yaml data_dir)
      --set backup.KEY=VALUE
                            override a backup setting
    ```

??? example "`now --help` output"

    ```text title="python scripts/backup_data.py now --help"
    usage: backup_data.py now [-h] [--dry-run] [--dataset NAME]
                              [--include-unassigned] [--no-calibrations]
                              [--dest DEST] [--during-run]

    optional arguments:
      -h, --help            show this help message and exit
      --dry-run
      --dataset NAME        only this dataset (repeatable; _unassigned allowed)
      --include-unassigned
      --no-calibrations
      --dest DEST           another destination for this call
      --during-run          copy even while a run is in progress
    ```

`--data-dir` and `--set` go **before** the subcommand
(`python scripts/backup_data.py --set backup.bwlimit_mbps=200 now`).

#### Subcommands

| Subcommand | Arguments | What it does |
|---|---|---|
| `status` | — | Prints the backup state ([what it shows](#backup_datapy-status)). Copies nothing. |
| `now` | `[--dry-run] [--dataset NAME …] [--include-unassigned] [--no-calibrations] [--dest DEST] [--during-run]` | Backs up immediately, even if `backup.enabled` is false. If a run is in progress it does **not** wait: it stops with exit code 3, unless `--during-run` (or `--dry-run`) is given. |
| `nightly` | — | What the timer runs. Does nothing if `backup.enabled` is false. If a run is in progress it checks again every 5 minutes for up to `backup.wait_for_run_min` (180) minutes, then skips the night. |
| `exclude` | `NAME` | Writes `backup: false` into the dataset's `dataset.yaml`: the dataset is left out of every backup from now on (copies already made stay). Prints `NAME: backup off (dataset.yaml)`. |
| `include` | `NAME` | Removes that line again. Prints `NAME: backup on (dataset.yaml)`. |
| `install` | — | Writes the systemd user units `~/.config/systemd/user/flyclops-backup.service` and `.timer` for `backup.time`, runs `systemctl --user daemon-reload` and `enable --now flyclops-backup.timer`, then prints the timer. **Run it again after changing `backup.time`.** |
| `uninstall` | — | Disables the timer and deletes the two unit files. Backups already made are untouched. |

What `status` prints:
{: #backup_datapy-status }

- the destination (with `(NOT AVAILABLE)` if the folder is not there);
- whether the nightly job is on and at what time, and the main settings;
- whether the timer is installed (with its next/last run from `systemctl --user list-timers`);
- the **last attempt** and **last success** (time, `ok` or `FAILED: …`, files, seconds);
- one line per dataset: `backed up` (with the number of unfinished sessions that wait) or `left out` (with the reason).

#### Options of `now`

| Option | Default | Meaning |
|---|---|---|
| `--dry-run` | off | List what would be copied (`would be copied`); write nothing at the destination. Recorded in `history.jsonl` only, not in `last.json`. |
| `--dataset NAME` | all datasets | Only this dataset; repeat for several. `_unassigned` is allowed. Details [below](#backup_datapy-dataset). |
| `--include-unassigned` | off (`backup.include_unassigned`) | Also copy test runs from `_unassigned/`. |
| `--no-calibrations` | off (`backup.calibrations: true`) | Skip the calibration store. |
| `--dest DEST` | `backup.dest` | Another destination folder for this call. It must already exist. |
| `--during-run` | off | Copy even while a run is in progress (the copy still runs at idle priority). |

`--dataset` in detail:
{: #backup_datapy-dataset }

- calibrations are **not** copied;
- archived datasets are copied even when `include_archived` is false;
- a dataset with `backup: false` is still left out;
- an unknown name is reported as `no such dataset`.

Global options: `--data-dir DIR` (default `config.yaml: data_dir`; the run console's remembered data
folder is **not** used) and `--set backup.KEY=VALUE` (repeatable; the value is parsed as YAML; only
`backup.*` keys are accepted, anything else is an error).

#### What is copied where

| Source (on the rig) | Destination | Rule |
|---|---|---|
| `<data_dir>/<dataset>/` (`/mnt/sda1/FlyCLOPS-data/…`) | `<dest>/data/<dataset>/` | Every dataset with a `dataset.yaml`, archived ones too (`include_archived`), except `backup: false`. Same tree: `dataset.yaml`, `runs.csv`, group folders, session folders. |
| a session folder still being recorded | — (next night) | Only **finished** sessions are copied: one with `summary.json`, a locked `data.h5`, or a final `run.status` in `metadata.json`. A session untouched for `stale_after_h` (12 h, e.g. a crashed run) counts as finished. |
| `<data_dir>/_unassigned/` | `<dest>/data/_unassigned/` | Only with `include_unassigned`, `--include-unassigned` or `--dataset _unassigned`. |
| `<data_dir>/_attic/` and other folders starting with `_` or `.` | — | Never. |
| `<rig.state_dir>/calibrations/` (`/mnt/sda1/FlyCLOPS-rig/calibrations/`) | `<dest>/calibrations/` | Unless `calibrations: false`, `--no-calibrations` or `--dataset`. |

A file that changes on the rig after it was backed up (for example `metadata.json` after a late
review, or `runs.csv`) is copied again and replaces the older copy. A file deleted or pruned on the
rig stays in the backup.

#### How it is scheduled

Not cron: a **systemd user timer**, `flyclops-backup.timer`, installed by `install`. On the rig PC it
is installed (2026-11-30) and "linger" is on for the rig user, so it also runs when nobody is logged in.

```console title="Is the timer installed? (real output, 2026-11-30)"
$ systemctl --user list-timers flyclops-backup.timer --no-pager
NEXT                        LEFT     LAST PASSED UNIT                  ACTIVATES
Tue 2026-12-01 02:31:46 EST 11h left n/a  n/a    flyclops-backup.timer flyclops-backup.service
```

The printed time is 02:30 plus a random delay of up to 5 minutes (`RandomizedDelaySec=5min`). The
job's output goes to the user journal: `journalctl --user -u flyclops-backup`.

#### Examples

```bash
# did last night's backup work?
python scripts/backup_data.py status
# what would be copied (writes nothing)
python scripts/backup_data.py now --dry-run
# extra backup now (no run in progress)
python scripts/backup_data.py now
# one dataset only (no calibrations)
python scripts/backup_data.py now --dataset OrcoCsChr_gradient
# test runs, once
python scripts/backup_data.py now --dataset _unassigned
# never back up this dataset
python scripts/backup_data.py exclude Practice_strip
# back up again
python scripts/backup_data.py include Practice_strip
# cap the copy at 200 Mbit/s this time
python scripts/backup_data.py --set backup.bwlimit_mbps=200 now
# (re)install the nightly timer
python scripts/backup_data.py install
```

Each message of `now` / `nightly` starts with the time, e.g. `[02:31:50] calibrations: 0 file(s) copied -> /mnt/hermes/FlyCLOPS-Zero/calibrations`,
and the last line is the summary: `backup ok: N file(s) in S s, U unfinished session(s) left for later`
(or `backup FAILED…`). The real record of the rig's first backup (`/mnt/sda1/FlyCLOPS-rig/backup/last.json`, 2026-11-30):

```json title="/mnt/sda1/FlyCLOPS-rig/backup/last.json"
{
 "started": "2026-11-30T14:50:33",
 "dest": "/mnt/hermes/FlyCLOPS-Zero",
 "data_dir": "/mnt/sda1/FlyCLOPS-data",
 "dry_run": false,
 "jobs": [
  {
   "name": "calibrations",
   "src": "/mnt/sda1/FlyCLOPS-rig/calibrations",
   "dest": "/mnt/hermes/FlyCLOPS-Zero/calibrations",
   "files": 0,
   "excluded": 0,
   "rc": 0,
   "not_finished": 0
  }
 ],
 "ok": true,
 "skipped_datasets": [],
 "unfinished": [],
 "seconds": 0.1
}
```

`files: 0` means nothing had changed since the previous copy.

#### Exit codes { #backup_datapy-exit-codes }

| Exit code | Meaning |
|---|---|
| 0 | Backup (or dry run) succeeded; `nightly` with `backup.enabled: false`; `status`, `exclude`, `include`, `install`, `uninstall` done |
| 1 | `another backup is running` (a second copy was started while one holds the lock); nothing recorded |
| 2 | Backup failed: no destination set, destination folder missing (`share not mounted?`), `rsync not installed`, an rsync job failed, or copied files could not be made read-only. Also argparse errors (bad option, `--set` on a non-`backup.` key) |
| 3 | A run was in progress: `now` (without `--during-run`) refuses at once, `nightly` gives up after `wait_for_run_min`. Recorded as a failed attempt |
| other | `install`: the exit code of a failing `systemctl --user` call |

!!! safety "Safety"
    - No rig hardware. It only **reads** the data folder and the calibration store; it writes only
      under `backup.dest` and `<rig.state_dir>/backup/` (and, for `exclude`/`include`, one
      `dataset.yaml`; for `install`/`uninstall`, `~/.config/systemd/user/`).
    - It never deletes anything at the destination, and never creates a destination that is not
      there: if the share is not mounted, the backup fails instead of filling a local folder.
    - Don't use `--during-run` while an experiment is recording unless you must: the copy runs at
      idle priority, but the disk and network are shared with the recorders.
    - The backup holds the **latest** version of each file, not a history of versions: a file
      changed by mistake on the rig is copied over its backup the next night. Files deleted on the
      rig are kept.

??? tech "Under the hood"
    `scripts/backup_data.py` → `flyclopszero.datasets.backup` (`plan`, `run_backup`, `wait_for_idle`,
    `BackupLock`, `record`, `unit_files`). Settings: `backup.settings(rig)` = `config.yaml: backup` over
    `backup.DEFAULTS` (keys set to `null` fall back to the default). One `rsync -rt --inplace
    --chmod=Du+rwx,Fu+rw --modify-window=2 --timeout=600 --exclude=.*.tmp` per job (no `--delete`),
    prefixed with `ionice -c3` and `nice -n 19` when available; unfinished sessions are passed as
    `--exclude=/<group>/<run>/`; `bwlimit_mbps` becomes `--bwlimit` in KB/s. The units:
    `Type=oneshot`, `ExecStart=<python> <repo>/scripts/backup_data.py nightly`, `Nice=19`,
    `IOSchedulingClass=idle`, `After=network-online.target`; timer `OnCalendar=*-*-* HH:MM:00`,
    `Persistent=true` (a night missed while the PC was off runs at the next start),
    `RandomizedDelaySec=5min`. One backup at a time: `flock` on `<rig.state_dir>/backup/lock`.
    Every attempt is appended to `<rig.state_dir>/backup/history.jsonl`; real attempts also replace
    `last.json`, successful ones `last_ok.json`. Design and SMB details:
    [Datasets internals → Backups](../technical/datasets.md#backups).

### `simulate_experiment.py`

!!! user "In plain words"
    Plays an experiment with **model flies** on the screen, much faster than real time, to check the
    design before a real run. See [Experiment simulator](../user-guide/simulator.md).

- It shows that segments come in the right order, stimuli are drawn where you expect and nothing crashes.
- The model flies walk like real flies in darkness; they do **not** react to the stimulus, so this checks the
  design, not the result.

??? example "Full `--help` output"

    ```text title="python scripts/simulate_experiment.py --help"
    usage: simulate_experiment.py [-h] [--dataset DATASET] [--data-dir DATA_DIR]
                                  [--n-flies N_FLIES] [--seed SEED]
                                  [--model MODEL] [--set KEY=VALUE] [--no-ui]
                                  [--autotest PNG] [--autotest-s AUTOTEST_S]
                                  [experiment]

    Simulate an experiment with model flies before running it (no hardware).

        python scripts/simulate_experiment.py                                       # launcher: pick an experiment (= simulate.sh)
        python scripts/simulate_experiment.py closed_loop_trail_blueback            # window: arena, clock, speed, timeline
        python scripts/simulate_experiment.py --dataset OrcoCsChr_trail             # the dataset's experiment
        python scripts/simulate_experiment.py strip/gradient_motion --n-flies 3 --no-ui   # headless: per-segment summary

    Model flies (assets/fly_models/darkness_baseline.json, baked by scripts/bake_fly_model.py)
    reproduce baseline locomotion and social spacing, not stimulus responses: use this to
    check timing, drawing, ordering and task logic. Exit code 1 if the experiment code raises.

    positional arguments:
      experiment            experiment id or legacy name

    optional arguments:
      -h, --help            show this help message and exit
      --dataset DATASET     simulate this dataset's experiment
      --data-dir DATA_DIR
      --n-flies N_FLIES     default: the experiment's n_targets
      --seed SEED
      --model MODEL         baked fly model (JSON)
      --set KEY=VALUE       config override, as for run_experiment.py
      --no-ui               run to the end as fast as possible and print the
                            summary
      --autotest PNG        (tests) play at max speed for --autotest-s seconds,
                            save a screenshot, exit
      --autotest-s AUTOTEST_S
    ```

| Option | Plain meaning | Technical detail |
|---|---|---|
| `experiment` | Experiment to simulate. Leave it out (and `--dataset`) to open the **simulator launcher**. | Id or legacy name. Without it and without `--dataset`, opens `sim.launcher.SimLauncher` (`--no-ui` then needs one of them). |
| `--dataset NAME` | Simulate the experiment of this dataset. | Looked up under `--data-dir` (default `data_dir` from `config.yaml`, `/mnt/sda1/FlyCLOPS-data`). |
| `--n-flies N` | How many model flies. | Default: the experiment's `experiment.n_targets`. |
| `--seed N` | Change it to get a different random walk. | Default 0; same seed = same result. |
| `--model FILE` | Which fly model to use. | Default `assets/fly_models/darkness_baseline.json`. Make your own with [`bake_fly_model.py`](#bake_fly_modelpy). |
| `--set KEY=VALUE` | Change a setting, as for `run_experiment.py`. | Passed to `sim.engine.SimRun` as `overrides`, in the window (`SimWindow(overrides=…)`) and with `--no-ui`. |
| `--no-ui` | No window: run to the end and print a per-segment summary. | Advances in 30 s steps as fast as possible. |
| `--autotest PNG`, `--autotest-s S` | (Developers) play at max speed for S seconds (default 4), save a screenshot, exit. | Used by tests and the docs screenshots. |

```console title="Example: headless summary (real output, 2026-11-30)"
$ python scripts/simulate_experiment.py strip/gradient_motion --n-flies 3 --no-ui
strip/gradient_motion: simulated 1260 / 1260 s with 3 model flies (darkness baseline (legacy recordings))
  grating              600 s  distance_from_centerline 28.13, on_strip 0.24, red_at_position 0.50, green_at_position 0.00, blue_at_position 0.00
  gradient             600 s  distance_from_centerline 34.17, on_strip 0.12, red_at_position 0.13, green_at_position 0.00, blue_at_position 0.00
  burn_in               60 s  distance_from_centerline 35.73, on_strip 0.15, red_at_position 0.00, green_at_position 0.00, blue_at_position 0.00
  events: segment_order x1, segment x3, experiment_finished x1
(19.9 s wall, x63)
```

Booleans (`on_strip`) are the fraction of fly-time, numbers are means over the segment.

```bash title="More examples"
# window
python scripts/simulate_experiment.py closed_loop_trail_blueback
# the dataset's experiment, 5 flies
python scripts/simulate_experiment.py --dataset OrcoCsChr_trail --n-flies 5
python scripts/simulate_experiment.py strip/gradient_motion --no-ui --set experiment.burn_in_s=10
```

**Exit codes:** 0 = the experiment ran to the end; 1 = the experiment code raised an error (the
time and traceback are printed). In window mode the exit code is that of the window.

??? tech "Under the hood"
    `sim.engine.SimRun` runs the experiment's own class with `sim.flymodel.FlySim` flies and
    tallies `fly_record` per segment; `sim.viewer.SimWindow` is the window. The calibration in
    `config.yaml` is only read for `arena_radius_mm`. See
    [Simulator internals](../technical/simulator.md).

!!! safety "Safety"
    No hardware. Safe to run while an experiment is running (it uses CPU, so avoid `max` speed
    during a real run if the machine is busy).

### `view_live.py`

!!! user "In plain words"
    Shows what the tracker sees in a running session (flies outlined, ids, headings), in a window
    you can put on any screen. The run console already shows this view; use this script to watch
    a run started from the terminal (`--metadata` or a test run). Press ++q++ or ++esc++ to close.
    It never slows the experiment down.

??? example "Full `--help` output"

    ```text title="python scripts/view_live.py --help"
    usage: view_live.py [-h] [--session SESSION] [--data-dir DATA_DIR]
                        [--size SIZE]

    Live tracking view of a running session (legacy ``--display``).

    The run console (scripts/run_experiment.py) shows this view built in; this script is for
    attaching from another screen or to a --metadata / test run.

        python scripts/view_live.py              # attach to the newest running session
        python scripts/view_live.py --session <data_dir>/<dataset>/<group>/<run_tag>

    Shows the tracker debug image (foreground mask in red, fly ids and headings) published
    every ``tracker.debug_every`` frames. Read-only: it never slows the pipeline down.

    optional arguments:
      -h, --help           show this help message and exit
      --session SESSION
      --data-dir DATA_DIR  default: config.yaml data_dir
      --size SIZE
    ```

| Option | Meaning |
|---|---|
| `--session DIR` | Session folder (or its `logs/addresses.json`) to attach to. Default: the session under `--data-dir` (searched 1–3 folders deep) whose `logs/addresses.json` is newest. |
| `--data-dir DIR` | Where to look for sessions. Default: `data_dir` from `config.yaml` (`/mnt/sda1/FlyCLOPS-data`). For a test run in another folder, pass that folder (its `_unassigned/` is searched). |
| `--size PX` | Window size in pixels (default 900). |

```bash title="Examples"
# newest session under the data folder
python scripts/view_live.py
python scripts/view_live.py --session /mnt/sda1/FlyCLOPS-data/_unassigned/20261130_114908_strip-gradient_motion
```

Exit codes: 0 when closed with ++q++/++esc++; 1 with `no session found`.

??? tech "Under the hood"
    Reads the tracker's debug address from `logs/addresses.json` and subscribes with
    `core.bus.LatestSubscriber` (PUB/SUB with `CONFLATE`), so it only ever gets the newest JPEG.
    The image is built every `tracker.debug_every` frames at `tracker.debug_size`; with
    `debug_every: 0` there is nothing to show. See [Tracker stage](../technical/tracker.md).

!!! safety "Safety"
    Read-only, no hardware.

---

## Calibration and rig checks

### `calibrate.py`

!!! user "In plain words"
    The **calibration wizard**: a window that walks you through camera position, focus, filters,
    arena edges, registration, map checks, illumination uniformity and saving. With `--verify`
    it checks whether the current calibration still fits the rig, without changing anything.
    With `--simulate` you can practise the whole procedure on a pretend rig.
    See [Calibration wizard](../user-guide/calibration-wizard.md) and
    [Verifying a calibration](../user-guide/verify-calibration.md).

??? example "Full `--help` output"

    ```text title="python scripts/calibrate.py --help"
    usage: calibrate.py [-h] [--simulate] [--previous PREVIOUS] [--out OUT]
                        [--exposure-us EXPOSURE_US] [--autotest DIR] [--verify]
                        [--manual-arena] [--uniformity] [--edges]
                        [--calibration CALIBRATION] [--smoke DIR]

    Calibration wizard (GUI).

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

    optional arguments:
      -h, --help            show this help message and exit
      --simulate
      --previous PREVIOUS   calibration .h5 offering starting values (default:
                            active calibration)
      --out OUT
      --exposure-us EXPOSURE_US
                            initial camera exposure (default: the experiment
                            exposure from config.yaml)
      --autotest DIR        drive every step automatically (simulated rig) and
                            save screenshots
      --verify              verification mode: check the active calibration
                            against the rig as it is now
      --manual-arena        include the manual projector-arena page (fallback if
                            the AprilTag fails)
      --uniformity          uniformity only: re-measure the flat-field of the
                            active calibration (maps and edges unchanged)
      --edges               edges only: re-measure the machined rim + coating edge
                            of the active calibration (maps unchanged)
      --calibration CALIBRATION
                            calibration to verify / update: store id or file
                            (default: the active one)
      --smoke DIR           real rig: open camera + projector window, screenshot
                            the filter page and visibility check, quit
    ```

!!! note "The step list in the help text is short"
    The docstring's step list is a summary. The wizard's real pages (numbered automatically from
    `CALIBRATION_PAGES` in `src/flyclopszero/calibration/gui.py`) are: setup, camera position & ROI,
    camera focus, filters & glare, projector focus, arena edges, registration, maps & verification,
    uniformity, save/activate, back to experiment mode. See the
    [wizard guide](../user-guide/calibration-wizard.md).

| Option | Plain meaning | Technical detail |
|---|---|---|
| *(none)* | Full calibration on the real rig. | The projector window opens on the screen named `display.sync_display` (default `DP-1`); if that screen is missing: `projector screen DP-1 not found; screens: […]`, exit 1. |
| `--simulate` | Practise on a simulated rig. | `calibration.rig.SimulatedRig` (glare, defocus, off-axis fall-off, gamma). No hardware. |
| `--previous ID\|FILE` | Offer starting values from this calibration (store id, unique prefix, or file). | Default: the active calibration; none with `--simulate`. |
| `--out FILE` | Write the new calibration file here first. | Real rig: the file is then stored in the calibration store as usual. Without `--out`: staged in the store's `.incoming/` and moved into its entry. Simulated: `/tmp/flyclops-calibrations-sim/` (never stored). |
| `--exposure-us US` | Starting camera exposure. | Default `camera.exposure_us` (the active calibration's experiment exposure). |
| `--verify` | Check the active calibration against the rig as it is now. | Pages `VERIFY_PAGES`; **Save report** writes `<store>/<id>/verify/verify_<YYYYmmdd_HHMMSS>.json` and records it in the registry (simulated: a temp folder, `_sim` appended). |
| `--calibration ID\|FILE` | Calibration to check with `--verify` or to update with `--edges`/`--uniformity`. | Default: the active calibration. Old paths such as `calibrations/legacy_20260204.h5` still resolve (by original file name). |
| `--edges` | Re-measure only the two arena circles (machined rim and coating edge). | `EDGE_PAGES`; stores a new `edges` entry (parent = the source), maps unchanged. |
| `--uniformity` | Re-measure only the illumination flat-field. | `UNIFORMITY_PAGES`; stores a new `ff` entry (parent = the source); maps and edges unchanged. |
| `--manual-arena` | Add the manual projector-arena page. | Fallback when the AprilTag is not found; inserted before the edges page. |
| `--autotest DIR` | (Developers) drive every page automatically on a simulated rig and save screenshots. | Implies the simulated rig; with `--verify` it prints `overall_pass: …`. |
| `--smoke DIR` | (Developers) real rig: open camera and projector, screenshot the filter page and the visibility check, quit. | **Drives hardware.** |

```bash title="Examples"
# full calibration (real rig)
python scripts/calibrate.py
# is the active calibration still valid?
python scripts/calibrate.py --verify
# practice, no hardware
python scripts/calibrate.py --simulate
# offscreen self-test
python scripts/calibrate.py --autotest /tmp/cal_shots --out /tmp/cal/cal.h5
```

**Outputs:** a new entry in the [calibration store](../user-guide/calibrations.md)
(`<YYYYMMDD-HHMMSS>-full|edges|ff/calibration.h5` + `wizard.log`), `active` with **Activate**, else
`candidate`; the camera ROI and experiment exposure are stored with it (`config.yaml` is never edited);
a session log `calibration_<YYYYmmdd_HHMMSS>[_sim].log` in the store's `logs/`; verification reports in
`<id>/verify/`. Simulated calibrations never enter the store. Exit code: 0 when the window is closed normally, 1 if the
projector screen is not found.

!!! safety "Safety"
    - **Drives hardware** (camera, projector, IR backlight) unless `--simulate` or `--autotest`.
      Every projector measurement switches the IR backlight off; the last page switches back to
      experiment mode.
    - The filters are turned **by hand**: both polarisers for calibration; camera IR and projector
      red/none for experiments. A run with the camera still on the polariser will not track.
    - Calibrations are never deleted or modified: every save is a new store entry, and old ones stay
      in the store (`superseded`, or `rejected` when marked bad).

??? tech "Under the hood"
    UI: `calibration/gui.py` (`CalibrationWindow`, page classes); engine: `calibration/procedure.py`
    (`CalibrationEngine`); rigs: `calibration/rig.py` (`RealRig`, `SimulatedRig`). See
    [Calibration internals](../technical/calibration.md) and
    [Illumination uniformity](../technical/uniformity.md).

### `check_arena.py`

!!! user "In plain words"
    A 10-second check that the arena has not moved relative to the calibration. Turn the IR
    backlight on and put the camera on its IR filter, then run it. It prints `OK`, or a warning
    telling you to recalibrate. Every experiment does the same check automatically
    (the `arena_check` event). See [Focus, live view & arena check](../user-guide/focus-live-view.md).

??? example "Full `--help` output"

    ```text title="python scripts/check_arena.py --help"
    usage: check_arena.py [-h] [--frames FRAMES] [--image IMAGE] [--save SAVE]

    Check that the physical arena matches the active calibration (IR backlight on, camera IR filter).

        python scripts/check_arena.py [--frames 30] [--image path.png]

    Grabs frames, takes their per-pixel max (removes flies), detects the arena edge and reports the
    offset of its centre / radius from the calibration in mm. Also run automatically by every
    experiment (tracker stage, event ``arena_check`` in data.h5).

    optional arguments:
      -h, --help       show this help message and exit
      --frames FRAMES
      --image IMAGE    use an image file instead of the camera
      --save SAVE      write an overlay image here
    ```

| Option | Meaning |
|---|---|
| `--frames N` | Frames to grab and combine (default 30). More frames remove walking flies better. |
| `--image FILE` | Use a saved greyscale image instead of the camera (no hardware). |
| `--save FILE` | Write an overlay: calibration coating edge in red, detected edge in green. |

The output has four lines: `calibration :` (stored coating edge and machined rim radius),
`detected    :`, `offset      :` (centre offset in mm with dx/dy, and radius difference), then
`OK` or `WARNING: arena does not match the calibration (moved arena / camera ROI / stale calibration) -> recalibrate`.

```bash title="Examples"
# real camera, 30 frames
python scripts/check_arena.py
# also save an overlay to look at
python scripts/check_arena.py --save /tmp/arena_overlay.png
# check a saved image
python scripts/check_arena.py --image background.png
```

| Exit code | Meaning |
|---|---|
| 0 | Centre offset ≤ 1 mm (the printed `OK` also needs the radius within 1 mm) |
| 1 | No usable image, or arena edge not found |
| 2 | Centre offset > 1 mm: recalibrate |

!!! safety "Safety"
    Opens the **camera** (not the backlight: switch the IR backlight on yourself). Do not run it
    during an experiment or calibration.

??? tech "Under the hood"
    `calibration.legacy_method.detect_arena_edge` on the per-pixel max of the frames, compared with
    `Calibration.mask_center_px` / `mask_radius_px` (the coating edge = IR edge). See
    [Calibration internals](../technical/calibration.md).

### `run_focus.py`

!!! user "In plain words"
    A focus aid. The projector shows a white grid; a camera window shows a **sharpness** number.
    Turn the camera lens until the number is as high as it goes (the bar fills up to the best value
    seen so far).

Keys: ++q++ or ++esc++ quit, ++g++ grid on/off, ++plus++ / ++minus++ change exposure. The calibration wizard has
better focus pages; this is the quick stand-alone version.

??? example "Full `--help` output"

    ```text title="python scripts/run_focus.py --help"
    usage: run_focus.py [-h] [--no-camera] [--step STEP]

    Focus aid for the projector and the camera.

        python scripts/run_focus.py               # projector grid + live camera with sharpness score
        python scripts/run_focus.py --no-camera   # projector grid only (legacy scripts/focus.py)

    Projector: a 50-px white grid on black (legacy pattern) at the configured projector
    position/size. Camera: live view (experiment exposure, IR backlight on) with the variance
    of the Laplacian inside the arena as a sharpness score — turn the lens to maximise it.
    Keys: q/Esc quit, g toggle grid, +/- change exposure.

    optional arguments:
      -h, --help   show this help message and exit
      --no-camera
      --step STEP
    ```

| Option | Meaning |
|---|---|
| `--no-camera` | Projector grid only, no camera (for focusing the projector by eye). |
| `--step PX` | Grid spacing in projector pixels (default 50). |

```bash title="Examples"
python scripts/run_focus.py                 # grid + camera sharpness
python scripts/run_focus.py --no-camera --step 25
```

!!! safety "Safety"
    **Drives hardware**: projector window (at `display.position`, size `display.projector_width` ×
    `projector_height`), camera, and the IR backlight is switched **on** if
    `hardware.ir_backlight.enabled`. It is switched off at the end only if
    `hardware.ir_backlight.off_at_end` (default true).

### `stability_test.py`

!!! user "In plain words"
    A long test (default 20 minutes) that measures whether the projected image slowly moves, for
    example as the projector warms up. Leave the rig alone while it runs. It is a developer tool;
    you do not need it for normal experiments.

??? example "Full `--help` output"

    ```text title="python scripts/stability_test.py --help"
    usage: stability_test.py [-h] [--minutes MINUTES] [--interval INTERVAL]
                             [--load LOAD] [--sequence SEQUENCE]
                             [--calibration CALIBRATION]

    Projection stability test against the ACTIVE calibration (no wizard needed).

        python scripts/stability_test.py [--minutes 20] [--interval 30] [--load white|dark] [--calibration F]

    Rig state: camera and projector polarisers in (the camera must see the projector), IR
    backlight is switched off automatically. Keeps the calibration's map fixed and re-measures the
    held-out dot lattice every ``--interval`` seconds; each check is split into shift / scale /
    rotation (projector drift: heat, focus, bumps) and remainder (map error). Between checks the
    projector shows full white (``--load white``, the heat load of calibration) or black.

    Writes stability_<time>.csv (calibration store logs/) and a plot next to it (.png). Ctrl+C stops early
    and keeps what was measured.

    optional arguments:
      -h, --help            show this help message and exit
      --minutes MINUTES
      --interval INTERVAL   seconds between checks
      --load LOAD           dark | white | white50 | blue | red | magenta ...
                            (shown between checks)
      --sequence SEQUENCE   load sweep, e.g. "dark:300,white25:300,white50:300,whi
                            te:300,blue:300,dark:300" (load:seconds); overrides
                            --minutes/--load
      --calibration CALIBRATION
                            store id or file (default: the active calibration)
    ```

| Option | Default | Meaning |
|---|---|---|
| `--minutes` | 20 | Test length. |
| `--interval` | 30 | Seconds between lattice measurements. |
| `--load` | `white` | What the projector shows between checks. |
| `--sequence` | — | `load:seconds` list; replaces `--minutes`/`--load`. |
| `--calibration` | the active calibration | Calibration whose map is held fixed: store id or file. The camera ROI must match it (`check_camera_roi`). |

```bash title="Examples"
python scripts/stability_test.py --minutes 30 --interval 60
python scripts/stability_test.py --sequence "dark:300,white50:300,white:300,dark:300"
```

**Outputs:** `stability_<YYYYmmdd_HHMMSS>.csv`, `.png` plot and `.log` in the calibration store's `logs/`
(`/mnt/sda1/FlyCLOPS-rig/calibrations/logs/`; `calibrations/logs/` without a store); the last
lines give the held-out RMS (first/last/min/max) and the settled shift, scale at the rim and
held-out error per load. Exit code 0 (also after ++ctrl+c++), 1 if the projector screen
`display.sync_display` is missing.

!!! safety "Safety"
    **Drives hardware**: camera, projector (bright white for a long time), IR backlight off.
    Remove flies first.

### `run_calibration.py`

!!! user "In plain words"
    The **older** calibration program, kept from the legacy procedure: you click points in
    windows and answer questions in the terminal. Use the [wizard](#calibratepy) instead unless
    a developer asks for this one.

??? example "Full `--help` output"

    ```text title="python scripts/run_calibration.py --help"
    usage: run_calibration.py [-h] [--simulate] [--auto-markers] [--detail DETAIL]
                              [--squares SQUARES] [--exposure-us EXPOSURE_US]
                              [--interpolation {cubic,linear}] [--ransac]
                              [--method {auto,distortion,homography}]
                              [--reuse-from REUSE_FROM] [--activate] [--out OUT]

    Rig calibration (legacy FlyProjection methodology) with numeric verification.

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

    optional arguments:
      -h, --help            show this help message and exit
      --simulate
      --auto-markers        detect projected dots instead of clicking them
      --detail DETAIL
      --squares SQUARES     chessboard squares per side (legacy 20)
      --exposure-us EXPOSURE_US
                            calibration exposure (legacy 40000)
      --interpolation {cubic,linear}
      --ransac              robust H_refined fit (legacy: plain least squares)
      --method {auto,distortion,homography}
      --reuse-from REUSE_FROM
                            calibration .h5 to offer previous arena circles /
                            markers from
      --activate            make the result the active calibration (calibration
                            store)
      --out OUT
    ```

| Option | Default | Meaning |
|---|---|---|
| `--simulate` | off | Dry run on a synthetic rig (no hardware). |
| `--auto-markers` | off | Detect the projected marker dots instead of clicking them. |
| `--detail` | 6 | Legacy marker detail level (6 → 18 markers). |
| `--squares` | 20 | Chessboard squares per side. |
| `--exposure-us` | — | Calibration exposure (legacy used 40000 µs). |
| `--interpolation` | `cubic` | Interpolation of the legacy residual maps. |
| `--ransac` | off | Robust `H_refined` fit. |
| `--method` | `auto` | Which map to keep: `auto` picks the lower chessboard error. |
| `--reuse-from FILE` | the active calibration | Offer arena circles and markers from an older calibration (a file path; for a stored one use `scripts/calibrations.py path ID`). |
| `--activate` | off | Make the result the **active** calibration in the store (otherwise `candidate`); not in `--simulate`. `config.yaml` is not edited. |
| `--out FILE` | staging in the store's `.incoming/` | Without `--out` the file is staged in `.incoming/` and **moved** into the store (simulated: `/tmp/flyclops-calibrations-sim/`, never stored; no store: `calibrations/` as a fallback). With `--out` the file stays there and a copy is stored. |

```bash title="Examples"
# dry run, no hardware
python scripts/run_calibration.py --simulate
# --reuse-from takes a file path
python scripts/run_calibration.py --auto-markers --reuse-from "$(python scripts/calibrations.py path 20260204-000000-imported)"
```

Exit code 0 on success. On the real rig the output is stored in the calibration store as a `full`
entry (`stored as <id> (ACTIVE)` or `(candidate)`); no history copy. Without a store it stays where it
was written (`no calibration store (rig.state_dir): not activated` with `--activate`).

!!! safety "Safety"
    **Drives hardware** unless `--simulate`. Remember the closing message:
    `Remember to switch the camera IR filter back ON before running experiments.`
    This tool builds only the legacy maps (no dense map, no uniformity); see
    [Legacy FlyProjection](../legacy-flyprojection.md).

---

## Calibration file tools (no hardware)

### `calibrations.py`

!!! user "In plain words"
    Shows and manages the **calibration store** (`/mnt/sda1/FlyCLOPS-rig/calibrations/`): which
    calibration is active, older ones, their notes and verifications. `activate` switches runs to
    another calibration from the next run; `status … rejected` marks a bad one. Nothing here deletes a
    calibration. Guide: [Managing calibrations](../user-guide/calibrations.md).

??? example "Full `--help` output"

    ```text title="python scripts/calibrations.py --help"
    usage: calibrations.py [-h]
                           {list,show,activate,status,note,path,add,migrate} ...

    The calibration store (``<rig.state_dir>/calibrations``; see calibration/store.py).

        python scripts/calibrations.py list [--all]          # newest first; rejected/superseded only with --all
        python scripts/calibrations.py show [ID]             # default: the active one
        python scripts/calibrations.py activate ID           # experiments use it from the next run
        python scripts/calibrations.py status ID rejected|candidate|superseded [--reason TEXT]
        python scripts/calibrations.py note ID "text"
        python scripts/calibrations.py path [ID]             # print the file path (for scripts)
        python scripts/calibrations.py add FILE --kind imported [--parent ID] [--notes TEXT] [--activate]
        python scripts/calibrations.py migrate [--from calibrations] [--dry-run]   # one-off: repo folder -> store

    IDs can be shortened to any unique prefix. Nothing here deletes a calibration: rejected ones stay
    in the store, and the migration sets simulated / test files aside in ``_attic/`` for you to delete.

    positional arguments:
      {list,show,activate,status,note,path,add,migrate}

    optional arguments:
      -h, --help            show this help message and exit
    ```

| Command | Meaning |
|---|---|
| `list [--all]` | Newest first; `*` marks the active one. Per row: id, status, created, flat-field mode (`lut` / `powerlaw` / `-`), parent, last verification (`never verified` / `verified <date>: PASS|FAIL`), then the first line of the notes. Without `--all` only `active` and `candidate` are listed, with a count of the rest. |
| `show [ID]` | The registry entry as JSON (default: the active one), then its file, age, last verification and folder contents. |
| `activate ID` | Make `ID` the active calibration (the previous one becomes `superseded`). Prints `active: <id> (ROI […], experiment exposure … us); used from the next run`. A `rejected` one is refused (`… is rejected; set it to candidate first`). `config.yaml` is not edited. |
| `status ID rejected\|candidate\|superseded [--reason TEXT]` | Change the status; the reason goes into the entry's `history`. The active one is refused (`… is active; activate another calibration first`). |
| `note ID TEXT` | Append a line to the notes. |
| `path [ID]` | Print the `calibration.h5` path (default: the active one), for scripts. |
| `add FILE --kind K [--parent ID] [--notes TEXT] [--activate]` | Store an existing file as a new entry (`K`: `full`, `edges`, `ff`, `converted`, `imported`), e.g. after `import_legacy_calibration.py`. Status `candidate`, or `active` with `--activate`. |
| `migrate [--from calibrations] [--dry-run]` | One-off move of the repository's old `calibrations/*.h5` into the store; simulated files, test leftovers and identical `history/` copies go to `_attic/`; logs to `logs/`; verify reports to the checked calibration's `verify/`. **Done on 2026-11-30** (12 files stored). |

IDs can be shortened to any unique prefix (`20261130-1154`). Without a store every command stops with
`no calibration store at … (run: scripts/calibrations.py migrate)`; without `rig.state_dir`:
`config.yaml has no rig.state_dir`.

```bash title="Examples"
python scripts/calibrations.py list
python scripts/calibrations.py show 20261130-115414
python scripts/calibrations.py activate 20261130-111311-full
python scripts/calibrations.py status 20250909-135711-imported rejected --reason "stale (Sep 2025)"
# /mnt/sda1/FlyCLOPS-rig/calibrations/20261130-115414-ff/calibration.h5
python scripts/calibrations.py path
```

!!! safety "Safety"
    No hardware. `activate` changes what the **next** run uses; a run in progress keeps its own copy.
    Run `scripts/calibrate.py --verify` after activating an older calibration.

### `convert_flatfield.py`

!!! user "In plain words"
    Older calibration files correct the projector's brightness only at full power. This program
    makes a **new calibration** from such a file whose correction also works at lower brightness
    levels, and stores it in the calibration store. The original is never changed. Re-measuring uniformity in the wizard is still better.

??? example "Full `--help` output"

    ```text title="python scripts/convert_flatfield.py --help"
    usage: convert_flatfield.py [-h] [--out OUT] [--activate] calibration

    Convert a calibration's old power-law flat-field (before 2026-11-30: exact at full drive
    only) to the response-table model the renderer now uses (all drive levels).

        python scripts/convert_flatfield.py <store id | file> [--out F] [--activate]

    Stores a NEW calibration (kind ``converted``, parent = the source; the source is never
    modified), or writes ``--out``, with
    ``flatfield_gain`` + ``flatfield_response`` built from the source's own measurement: the
    arena-median response at the measured levels (``uniformity_response``) and the per-pixel
    full-drive levels of the old flat-field. Exact at full drive (that is what the old one was
    verified at), model-based below: the response was measured only from 25 % drive, so the
    table is extrapolated as a power law below that. Re-measure uniformity in the wizard for a
    measured table and a verification at every level.

    positional arguments:
      calibration  store id or file

    optional arguments:
      -h, --help   show this help message and exit
      --out OUT    write a file here instead of storing a new calibration
      --activate   make the converted calibration the active one
    ```

| Option | Meaning |
|---|---|
| `calibration` | Source with an old power-law flat-field: store id (or unique prefix) or file. |
| *(default)* | Store a **new** entry of kind `converted`, parent = the source, status `candidate`. Needs the calibration store (`no calibration store (rig.state_dir): give --out`). |
| `--out FILE` | Write a file here instead of storing it. If it exists the script stops: `… exists; not overwriting`. |
| `--activate` | Make the converted calibration the active one. |

```bash title="Example"
python scripts/convert_flatfield.py 20261128-142447-full --activate
#   min gain (r, g, b): [...]
#   response at <level> drive (r, g, b): [...]
# stored as <YYYYMMDD-HHMMSS>-converted (ACTIVE)
```

Without `--activate` the last line reads `stored as <id> (candidate; scripts/calibrations.py activate <id>)`.
Exit code 0. See
[Illumination uniformity](../technical/uniformity.md).

### `import_legacy_calibration.py`

!!! user "In plain words"
    Turns the old FlyProjection calibration (`rig_config.json`) into a FlyCLOPS-Zero calibration
    file. It was used once to bring the February 2026 calibration across (`legacy_20260204.h5`,
    now `20260204-000000-imported` in the calibration store). You should not need it day to day.

The script lives in `scripts/compatibility/` (its own help text still says
`scripts/import_legacy_calibration.py`).

??? example "Full `--help` output"

    ```text title="python scripts/compatibility/import_legacy_calibration.py --help"
    usage: import_legacy_calibration.py [-h] [--method METHOD] rig_config output

    Convert the legacy FlyProjection rig_config.json into a native FlyCLOPS-Zero calibration.

        python scripts/import_legacy_calibration.py         /mnt/sda1/Rishika/FlyProjection/configs/rig_config.json         legacy_<date>.h5 [--method distortion|homography|none]

    Then store it: python scripts/calibrations.py add legacy_<date>.h5 --kind imported [--activate]

    The output (~a few MB) holds the composed projector->camera backward map plus arena
    geometry and the camera ROI/exposure the calibration was made with. The runtime
    checks the ROI against config.yaml and refuses to run on a mismatch.

    positional arguments:
      rig_config
      output

    optional arguments:
      -h, --help       show this help message and exit
      --method METHOD  projector correction (default: the one chosen in the legacy
                       file)
    ```

| Option | Meaning |
|---|---|
| `rig_config` | Legacy `rig_config.json` (read only). |
| `output` | New `.h5` calibration (then add it to the store, below). |
| `--method` | `distortion`, `homography` or `none`; default the `projector_correction_method` stored in the legacy file. |

```bash title="Example"
python scripts/compatibility/import_legacy_calibration.py \
    /mnt/sda1/Rishika/FlyProjection/configs/rig_config.json legacy_20260204.h5
# loading … ; wrote legacy_20260204.h5 (… MB): method=distortion arena r=…px (… mm/px) roi offset=(268,12) valid projector px=…
python scripts/calibrations.py add legacy_20260204.h5 --kind imported --notes "legacy rig_config.json" [--activate]
```

!!! safety "Safety"
    No hardware. It only **reads** the legacy repo; never write into `/mnt/sda1/Rishika/FlyProjection`.
    It does not store or activate the result: do that with
    [`calibrations.py add … --kind imported [--activate]`](#calibrationspy). Once stored, runs take
    the camera ROI and exposure from the file (`camera_offset_x/y` are stored in it), so
    `config.yaml` needs no edit.

---

## Developer tools

### `bake_fly_model.py`

!!! user "In plain words"
    Builds the "model fly" used by the [simulator](#simulate_experimentpy) from real recordings.
    The default model was made from 16 legacy darkness sessions. Only a developer needs to
    re-run this.

??? example "Full `--help` output"

    ```text title="python scripts/bake_fly_model.py --help"
    usage: bake_fly_model.py [-h] [--name NAME] [--out OUT] [--iters ITERS]
                             [sessions ...]

    Bake a fly-behaviour model for the experiment simulator from recorded tracking.

        python scripts/bake_fly_model.py                                   # default: legacy darkness sessions
        python scripts/bake_fly_model.py /mnt/sda1/FlyCLOPS-data/<dataset>/<group>/*/ --name "OrcoCsChr baseline" --out assets/fly_models/orco.json

    Inputs are session folders (or data.h5 files): FlyCLOPS-Zero sessions or legacy
    FlyProjection sessions. Prefer stimulus-free recordings (darkness) for a baseline: the
    model reproduces locomotion and social spacing, not stimulus responses.

    positional arguments:
      sessions       session folders / data.h5 files (default:
                     /home/rutalab/chidera/*/*darkness*/data.h5)

    optional arguments:
      -h, --help     show this help message and exit
      --name NAME
      --out OUT
      --iters ITERS  tuning iterations (walking fraction + social terms)
    ```

| Option | Default | Meaning |
|---|---|---|
| `sessions` | `/home/rutalab/chidera/*/*darkness*/data.h5` | Session folders or `data.h5` files; glob patterns are expanded. |
| `--name` | `darkness baseline (legacy recordings)` | Name stored in the model (shown in the simulator summary). |
| `--out` | `assets/fly_models/darkness_baseline.json` | Output JSON. **The default overwrites the shipped model**; pass `--out` for a new one. |
| `--iters` | 15 | Tuning iterations (walking fraction and social terms, fitted by simulation). |

Prints the model description, a JSON fit report and `saved <path>`; exit code 0. Use the result
with `simulate_experiment.py --model <file>`. See [Simulator internals](../technical/simulator.md).

### `fault_matrix.py`

!!! user "In plain words"
    A robustness test for developers: it deliberately crashes, freezes or kills each part of the
    pipeline in turn during a synthetic run, and checks that the run always ends cleanly with its
    data readable. Takes several minutes. No hardware.

??? example "Full `--help` output"

    ```text title="python scripts/fault_matrix.py --help"
    usage: fault_matrix.py [-h] [--stages STAGES] [--faults FAULTS] [--at AT]
                           [--json JSON] [--keep]

    optional arguments:
      -h, --help       show this help message and exit
      --stages STAGES
      --faults FAULTS
      --at AT
      --json JSON
      --keep           keep session folders of clean cells too
    ```

| Option | Default | Meaning |
|---|---|---|
| `--stages` | `camera,tracker,experiment,renderer,recorder_camera,recorder_stimulus,logger` | Comma-separated stages to test. |
| `--faults` | `raise,stop,kill` | `raise` = exception in the stage loop; `stop` = SIGSTOP (stall); `kill` = SIGKILL. |
| `--at` | 6.0 | Seconds after stage start at which the fault fires. |
| `--json FILE` | — | Write all cell results as JSON. |
| `--keep` | off | Keep the session folders of clean cells too (problem cells are always kept). |

Each cell runs `run_experiment.py strip/gradient_motion --camera synthetic --headless --duration 60`
in a temporary folder with `FCZ_FAULT=<stage>:<fault>:<at>` and checks: non-zero exit, `run failed`
reported and the stage named, no stage process left, no `/dev/shm/fcz_<pid>_*` ring left,
`data.h5` opens without repair, and both mp4s decode. One line per cell, then `n/m cells clean`.

```bash title="Examples"
# full matrix, 21 cells (~6 min)
python scripts/fault_matrix.py
python scripts/fault_matrix.py --stages tracker,logger --faults kill --json /tmp/fm.json
```

Exit code: 0 if every cell is clean, 1 otherwise. Last full result: 21/21 clean (2026-11-30).
See [Testing & fault matrix](../technical/testing.md).

### `tracker_parity.py`

!!! user "In plain words"
    Runs the FlyCLOPS-Zero tracker over a video recorded by the old system and compares the fly
    positions with what the old system logged. Developers run it before and after every change
    to the tracker.

??? example "Full `--help` output"

    ```text title="python scripts/tracker_parity.py --help"
    usage: tracker_parity.py [-h] [--n-targets N_TARGETS]
                             [--calibration CALIBRATION] [--max-frames MAX_FRAMES]
                             [--set SET] [--json JSON]
                             session

    positional arguments:
      session

    optional arguments:
      -h, --help            show this help message and exit
      --n-targets N_TARGETS
      --calibration CALIBRATION
                            store id or file (default: the imported legacy
                            calibration in the store)
      --max-frames MAX_FRAMES
      --set SET             tracker.<key>=value overrides
      --json JSON
    ```

| Option | Default | Meaning |
|---|---|---|
| `session` | — | Legacy session folder with `data.h5` and `camera.mp4`. |
| `--n-targets` | from the legacy data | Number of flies. |
| `--calibration` | `legacy_20260204.h5`, resolved in the calibration store (`20260204-000000-imported`) | Calibration for the arena circle: store id or file. |
| `--max-frames` | 0 (all) | Stop after this many frames. |
| `--set tracker.KEY=VALUE` | — | Tracker parameter overrides (value parsed as JSON); repeatable. |
| `--json FILE` | — | Also write the result JSON. |

Prints a JSON result: `frames`, `legacy_rows_compared`, `err_px` (p50/p95/p99/p999),
`frac_within_1px`, `frac_far_gt10px`, `missing_fly_rows`, `lost_gt100_frames_rows`, `id_swaps`,
`swap_frames`, `reacquisitions`, `reacquisitions_ambiguous`, `swaps_within_1s_of_reacquisition`,
`velocity_corr`, `work_ms` (p50/p99), `wall_s`. Exit code 0.

```bash title="Example"
python scripts/tracker_parity.py /home/rutalab/chidera/20260212/<session> --n-targets 3 --json /tmp/parity.json
python scripts/tracker_parity.py /home/rutalab/chidera/20260212/<session> --set tracker.reacquire_speed_px_s=600
```

Reference figures (Feb-12 session, 19,262 frames) are in [Legacy parity](../technical/legacy-parity.md).
Check the exact `tracker.*` key names in [Configuration keys](configuration.md) before using `--set`
(unlike `run_experiment.py`, this script does not validate the key).

### `experiments.trail.legacy_parity`

!!! user "In plain words"
    Replays recorded legacy *trail* sessions through the new trail-task code and reports how
    often the new code makes the same decisions (lasso shapes, "in task", "engaged"). Developers
    use it after changing `experiments/trail/task.py`.

??? example "Full `--help` output"

    ```text title="python -m experiments.trail.legacy_parity --help"
    usage: legacy_parity.py [-h] [--calibration CALIBRATION]
                            [--max-frames MAX_FRAMES]
                            sessions [sessions ...]

    Replay recorded legacy FlyProjection trail sessions through the FlyCLOPS-Zero paradigm code.

        python -m experiments.trail.legacy_parity <legacy_session_dir> [--calibration ID|FILE]

    Checks (legacy logged everything needed except the encounter timers, which are rebuilt from
    the logged state sequence with the legacy rules):

    A. Lasso generation: at every frame where legacy created a lasso, ``make_lasso`` fed the
       logged estimate must produce the same path (legacy stored it as uint16 camera px).
    B. One-step state prediction: from the logged state at frame i-1 (+ rebuilt timer) and the
       inputs at frame i, ``TrailTask.step`` must reproduce the logged ``intask``/``engagement``.
       The legacy "red under the fly" pixel value is injected, so this tests the logic.
    C. Geometry vs pixel readback: how often FlyCLOPS-Zero's geometric on-stimulus test agrees
       with legacy's previous-frame pixel readback (differences = one-frame lag + edges).

    positional arguments:
      sessions

    optional arguments:
      -h, --help            show this help message and exit
      --calibration CALIBRATION
                            store id, original file name, or file (default: the
                            imported legacy calibration)
      --max-frames MAX_FRAMES
    ```

Run it **from the repo root** (it is a module of the `experiments` package). Options:
`sessions` (one or more legacy session folders), `--calibration` (default `legacy_20260204.h5`, the
imported legacy calibration found in the calibration store by its original file name; also accepts a store
id or a file; resolved by `calibration.store.resolve_calibration`), `--max-frames` (default all). For each session it prints one
dict with `lasso_created`, `lasso_reproduced_within_1px`, `onestep_intask_agree`,
`onestep_engagement_agree`, `geometry_vs_pixel_agree` and more, followed by up to five example
mismatches. The same checks run in `tests/test_legacy_parity.py`.

```bash title="Example"
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
python -m experiments.trail.legacy_parity /home/rutalab/chidera/<date>/<trail_session> /home/rutalab/chidera/<date>/<other_session>
```

---

## Tests

The test suite checks the whole software (camera to data files) on a synthetic camera and a simulated rig, so it needs no
hardware; a developer runs it after every code change. It is not a script but is part
of the daily developer loop:

```bash
python -m pytest -q tests                  # everything, hardware-free (~4.5 min)
python -m pytest -q tests -m "not slow"    # quick loop (~1.5 min)
```

See [Testing & fault matrix](../technical/testing.md) and [Development](../development/index.md).

## See also

- [Run console](../user-guide/run-console.md), [Calibration wizard](../user-guide/calibration-wizard.md), [Managing calibrations](../user-guide/calibrations.md),
  [Experiment simulator](../user-guide/simulator.md), [Datasets & groups](../user-guide/datasets.md)
- [Configuration keys](configuration.md): everything `--set` can change
- [Data files & tables](data-files.md): what a run writes
- [Events](events.md): the event lines printed at the end of a run
- [Supervisor & shutdown](../technical/supervisor.md): what happens on ++ctrl+c++, SIGTERM and failures
- [Troubleshooting](../user-guide/troubleshooting.md)
