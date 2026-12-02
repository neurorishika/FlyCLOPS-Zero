# Testing & fault matrix

!!! user "In plain words"
    FlyCLOPS-Zero has an automatic test suite that checks the software **without any hardware**. Run the tests
    after every code change; you do not need to run them before a normal experiment.

- A fake camera with moving dots stands in for the Basler camera, and a simulated rig stands in for the
  projector during calibration.
- Running all tests takes about 4.5 minutes; a quick run that skips the slowest ones takes about 1.5 minutes.
- A separate "fault matrix" breaks each part of a run on purpose to prove the data is always saved.

---

## How to run

Run these commands from the repository folder with the `flyclops-zero` Python. Use the quick loop while working on a change and the full suite before you finish it.

```bash
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
~/mambaforge/envs/flyclops-zero/bin/python -m pytest -q tests                  # everything, ~4.5 min
~/mambaforge/envs/flyclops-zero/bin/python -m pytest -q tests -m "not slow"   # quick loop, ~1.5 min
~/mambaforge/envs/flyclops-zero/bin/python -m pytest -q tests/test_datasets.py # one file
~/mambaforge/envs/flyclops-zero/bin/python -m pytest -q tests -k balanced      # by name
~/mambaforge/envs/flyclops-zero/bin/python -m pytest --collect-only -q tests   # list the 146 tests
```

Example (real output, 2026-11-30):

```text
$ python -m pytest -q tests/test_config.py tests/test_datasets.py::test_run_tag_and_normalise
........                                                                 [100%]
8 passed in 4.08s

$ python -m pytest -q tests -m "not slow" --collect-only | tail -1
140/146 tests collected (6 deselected) in 0.22s
```

!!! tip "Good result"
    Every line ends in dots, and the summary says `N passed` (legacy replays may say `skipped`
    on a machine without the recorded legacy data). Any `F` or `E` is a failure: read the
    traceback above the summary.

---

## Markers, BLAS threads and `conftest.py`

!!! user "In plain words"
    Six tests take most of the time. They are labelled `slow` so you can skip them with
    `-m "not slow"` during development. Always run the full suite before finishing a change.

!!! tech "Under the hood"
    `tests/conftest.py`:

    - **`slow` marker**, assigned by name from one list (`SLOW`), measured 2026-11-30 (these took
      ~185 s of ~270 s):

        | test | time |
        |---|---|
        | `test_calibration.py::test_gui_autotest` | 66 s (every wizard page offscreen) |
        | `test_calibration.py::test_uniformity_correct_at_every_drive_level` | 52 s |
        | `test_calibration.py::test_old_powerlaw_flatfield_is_caught_and_converted` | 49 s |
        | `test_calibration.py::test_engine_simulated_end_to_end` | 27 s |
        | `test_simulator.py::test_bake_round_trip` | 26 s |
        | `test_calibration.py::test_dense_registration_and_verification_suite` | 25 s |

        On a full collection, a name in `SLOW` that no longer matches a test raises a warning, so a
        renamed test cannot silently lose its marker.
    - **BLAS thread cap:** `OPENBLAS_NUM_THREADS` and `MKL_NUM_THREADS` default to 4 (set before
      NumPy is imported; subprocesses inherit it). With one thread per CPU, the thin-plate-spline
      solves (~530 points) took 12.8 ms vs 3.7 ms at 4 threads. OpenMP (OpenCV, numba) is untouched.

---

## The hardware-free rule

!!! user "In plain words"
    Tests must never need the camera, projector, IR plug, LED panel or network. Anything that
    would talk to hardware is replaced by a stand-in.

!!! tech "Under the hood"
    | real part | stand-in used by tests |
    |---|---|
    | Basler camera | `camera/synthetic.py` (moving fly-like blobs; `--camera synthetic`), or `camera/replay.py` |
    | projector window | `display.headless` (offscreen moderngl context, `offscreen_projector`) |
    | calibration rig | `calibration/rig.py: SimulatedRig` (ground-truth geometry, glare, fall-off, gamma, measured response) and `run_calibration.py --simulate` |
    | GUI | `QT_QPA_PLATFORM=offscreen` and `--autotest DIR` modes that drive the window and save screenshots |
    | LED panel Pi | a local fake `LEDClient` (`tests/test_led.py`) |
    | real flies | the synthetic camera, or model flies (`sim/`) |

    Recorded legacy data (`/home/rutalab/chidera/...`) is optional: those tests `pytest.skip` when it
    is absent. Test runs write to `tmp_path`, never to the data folder (`data_dir`).

---

## Test files

!!! user "In plain words"
    One file per area of the program. The list says what each checks.

- **`test_core.py`**: building blocks: shared-memory ring, scene geometry, schedule, tracker accuracy, HDF5 tables, config overrides, **GPU renderer vs CPU reference**, flat-field shader.
    - Tests: `test_ring_latest_and_sequential`, `test_ring_overwrite_detected`, `test_scene_geometry`, `test_polygon_ear_clip_concave`, `test_geometry_helpers`, `test_schedule`, `test_axis_diff_wraps_at_pi`, `test_tracker_synthetic_accuracy`, `test_tablefile`, `test_set_dotted`, `test_gl_renderer_matches_cpu_reference`, `test_flatfield_shader_matches_cpu`.
- **`test_config.py`**: config validation and code ↔ schema drift (below).
    - Tests: `test_rig_config_and_every_experiment_validate`, `test_unknown_rig_key_rejected_with_suggestion`, `test_experiment_file_cannot_change_the_rig`, `test_set_dotted_strict`, `test_every_key_the_code_reads_is_in_the_schema`, `test_every_experiment_key_is_read_by_some_code`, `test_schema_nodes_well_formed`.
- **`test_experiments.py`**: every experiment loads and runs its whole schedule with simulated flies; trail task logic; registry layout and names; balancing; source snapshot.
    - Tests: `test_experiment_runs` (×28), `test_lasso_engages_and_reaches_ring`, `test_trail_task_state_machine`, `test_layout_and_names`, `test_balanced_order_uses_cell_history`, `test_snapshot_contains_family_code`.
- **`test_run_robustness.py`**: supervisor failure modes on the synthetic camera: init timeout, stage exception, recorder after a killed producer, SIGTERM, SIGKILLed supervisor, dropped rows, debug image size, table dtype promotion, BlockID unwrap, tracker re-acquisition, dry `setup()` of every experiment.
    - Tests: `test_init_timeout_ends_run`, `test_stage_exception_fails_run`, `test_recorder_finishes_when_producer_gone`, `test_sigterm_finalises`, `test_supervisor_killed_stages_exit`, `test_dropped_rows_reported`, `test_debug_image_size` (×3), `test_tables_promote_and_quarantine`, `test_tables_wait_for_untyped_field`, `test_block_id_unwrap`, `test_tracker_reacquires_after_occlusion` (×2), `test_tracker_reacquire_ignores_fragments`, `test_every_experiment_dry_setup_succeeds`.
- **`test_calibration.py`**: circle fit, legacy ring interpolation and calibration reproduction, simulated end to end (CLI and engine), the wizard GUI and `--verify` autotests, ROI, focus scores, dense registration and verification suite, uniformity at every drive level, old power-law flat-fields, level-dependent patterns, projector warm-up, frames in flight.
    - Tests: `test_fit_circle`, `test_ring_interpolation_count`, `test_reproduces_legacy_calibration`, `test_simulated_calibration_end_to_end`, `test_engine_simulated_end_to_end`, `test_gui_autotest`, `test_camera_position_and_roi`, `test_focus_scores_monotonic`, `test_dense_registration_and_verification_suite`, `test_uniformity_correct_at_every_drive_level`, `test_old_powerlaw_flatfield_is_caught_and_converted`, `test_uniformity_flags_a_level_dependent_pattern`, `test_registration_waits_for_cool_projector`, `test_real_rig_capture_skips_frames_in_flight`.
- **`test_calibration_store.py`**: the calibration store (`calibration/store.py`): immutable read-only entries, one active, parents, statuses and refusals, lookups by id / prefix / file / old repo path / sha1; the config glue (runs use the active calibration with its own ROI and exposure); the wizard engine saving into the store (staged file moved in with its log; simulated saves never stored); the run console's Calibration line (good / warn / bad).
    - Tests: `test_store_lifecycle`, `test_config_uses_the_active_calibration_with_its_roi_and_exposure`, `test_engine_saves_into_the_store`, `test_console_calibration_status`.
- **`test_datasets.py`**: run tag, `normalise_pre`, dataset store, balancing history, autofill, `prepare_run` enforcing the dataset and group (and making the session's own `calibration.h5` copy, sha1 checked, that every stage loads), panels offscreen, `--metadata` run, **run console end to end**, review lock on finished sessions, pruning old test runs in `_unassigned/`.
    - Tests: `test_run_tag_and_normalise`, `test_dataset_store_and_balancing`, `test_counts_for_balancing`, `test_autofill`, `test_prepare_run_enforces_dataset`, `test_panels_offscreen`, `test_metadata_run_into_dataset`, `test_run_console_autotest`, `test_finished_session_is_locked`, `test_prune_unassigned_test_runs`.
- **`test_simulator.py`**: baked model sanity, `FlySim`, bake round trip, every experiment in `SimRun`, error capture, rasteriser, simulator window.
    - Tests: `test_baked_model_is_sane`, `test_flysim_stays_in_arena_and_moves`, `test_bake_round_trip`, `test_every_experiment_simulates` (×28), `test_engine_reports_experiment_errors`, `test_rasterize_disk_and_gradient`, `test_simulator_window_autotest`.
- **`test_legacy_parity.py`**: recorded legacy sessions replayed through the new paradigm code (see [Legacy parity](legacy-parity.md)).
    - Tests: `test_legacy_session_replay` (×4), `test_legacy_strip_surround_replay`.
- **`test_led.py`**: LED panel client start-up over SSH, with a local fake client.
    - Tests: `test_starts_client_when_not_running`, `test_running_client_is_not_restarted_and_failures_are_reported`, `test_remote_command_is_detached_and_non_interactive`.
- **`test_backup.py`**: the nightly backup (`datasets/backup.py`) with the real `rsync` into a temporary destination (skipped if rsync is missing): layout `<dest>/data/<dataset>/` and `<dest>/calibrations/`, copies read-only with the source mtime, a second run re-sends nothing, unfinished sessions wait, `_unassigned` and `_attic` left out, nothing deleted at the destination, changed files replace their copy, `backup: false` / archived / `--dataset` rules, dry run writes nothing, a missing destination is never created, stale crashed sessions, live-run detection from `/dev/shm` rings, the systemd unit text.
    - Tests: `test_backup_layout_and_rules`, `test_nothing_deleted_and_updates_overwrite`, `test_opt_out_archived_unassigned_and_only`, `test_dry_run_writes_nothing`, `test_missing_destination_is_never_created`, `test_stale_unfinished_session_is_copied`, `test_active_run_detection`, `test_unit_files`.

Total: 146 tests (parametrised cases counted individually).

```text title="tests/test_backup.py (real output, 2026-11-30)"
$ python -m pytest -q tests/test_backup.py
........                                                                 [100%]
8 passed, 1 warning in 1.38s
```

### GUI autotests

The calibration wizard, the run console and the simulator window are tested too: the tests open them without a screen, step through them automatically and save screenshots.

!!! tech "Under the hood"
    The windows have an `--autotest` mode that drives them without a person and saves
    screenshots; the tests run them in a subprocess with `QT_QPA_PLATFORM=offscreen`:

    | test | command it runs |
    |---|---|
    | `test_calibration.py::test_gui_autotest` | `scripts/calibrate.py --autotest DIR --out cal.h5` (every wizard page on `SimulatedRig`), then `scripts/calibrate.py --verify --calibration cal.h5 --autotest DIR`; asserts that nothing new appears in the repository's `calibrations/` (simulated sessions log to `/tmp/flyclops-calibration-logs/`) |
    | `test_datasets.py::test_run_console_autotest` | `scripts/run_experiment.py --autotest DIR` on the synthetic camera: setup → live run → review → next run, into a dataset |
    | `test_simulator.py::test_simulator_window_autotest` | `scripts/simulate_experiment.py strip/gradient_motion --autotest sim.png --autotest-s 3` (plays at max, screenshot, exit code 1 if the experiment raised) |

    `test_datasets.py::test_panels_offscreen` builds the setup and review panels in-process.
    The screenshots used in these docs come from the same autotest modes.

### Legacy replays

These tests check that the new experiments make the same decisions as the old system on recorded sessions. They need the recorded legacy data, so on a machine without it they are skipped, not failed.

`tests/test_legacy_parity.py` replays four February 2026 trail sessions (first 2500 frames
each) and one strip-surround session through `experiments/trail/legacy_parity.py` and
`strip/strip_surround_alternation`. They need `/home/rutalab/chidera/...` and the imported legacy
calibration, found in the calibration store by its original name `legacy_20260204.h5`
(`20260204-000000-imported`; falls back to `calibrations/legacy_20260204.h5`), and skip otherwise. Details: [Legacy parity](legacy-parity.md).

### Config key coverage (`tests/test_config.py`)

!!! user "In plain words"
    Every setting name must be known. A typo in `config.yaml` or `--set` is an error that names
    the closest valid key, and tests make sure the list of valid keys and the code never drift
    apart.

!!! tech "Under the hood"
    - `test_every_key_the_code_reads_is_in_the_schema`: scans `processes/*.py` and
      `run/session.py` for `<var>.get("key")` on known section variables (`dcfg` → `display`,
      `tcfg` → `tracker`, `rcfg` → `recording`/`camera`, `cam_cfg` → `camera`, `ir` →
      `hardware.ir_backlight`, `led` → `hardware.led_panel`) and `ecfg.get(...)` (must be in
      `EXPERIMENT_FRAMEWORK_KEYS`), plus `cfg.get(...)` in `camera/*.py`. Any key missing from
      `utils/config_schema.py` fails.
    - `test_every_experiment_key_is_read_by_some_code`: every key under `experiment:` in every
      experiment YAML must appear as a word in the framework code or in that experiment's folder
      and its parent family folders. A key nobody reads is a typo or dead parameter.
    - `test_unknown_rig_key_rejected_with_suggestion`: e.g. `display.late_latch_m` →
      error mentioning `late_latch_ms`.
    - `test_experiment_file_cannot_change_the_rig`: an experiment YAML may hold only
      `experiment:` and `legacy:`.
    - `test_set_dotted_strict`: `--set` cannot create keys (`experiment.stim_seconds` → hint
      `stim_s`; `display.gain[7]` → index error; `_metadata.x` refused).

    So a **new config option** means: add it to `config_schema.py`, then read it in code.

---

## Fault matrix (`scripts/fault_matrix.py`)

!!! user "In plain words"
    The fault matrix runs a short synthetic session 21 times, each time deliberately making one part of the
    program crash, freeze or get killed. It takes about 6 minutes and needs no hardware.

Each time it checks that:

- the run is reported as failed and names the broken part;
- nothing is left running;
- the data file and both videos still open.

The latest result was 21/21 clean (2026-11-30).

```bash
python scripts/fault_matrix.py                                   # 7 stages × 3 faults, ~6 min
python scripts/fault_matrix.py --stages tracker,logger --faults kill --at 6 --json out.json
python scripts/fault_matrix.py --keep                            # keep session folders of clean cells too
```

**Under the hood.**

**Fault injection** (`src/flyclopszero/core/runtime.py`): the environment variable
`FCZ_FAULT=<stage>:<raise|stop|kill>:<seconds>` arms the named stage at start-up; that many
seconds later, inside its loop, it logs `FCZ_FAULT: injecting <kind>` and

- `raise`: raises `RuntimeError` (exception in the loop);
- `stop`: sends itself `SIGSTOP` (a stall: no heartbeat → terminated after `SHUTDOWN_STALL_S`, then killed);
- `kill`: sends itself `SIGKILL`.

It is inert when the variable is unset or names another stage.

**Each cell** runs `scripts/run_experiment.py strip/gradient_motion --camera synthetic
--headless --duration 60 --data-dir <tmp> --set postprocess.overlay_speedup=0` in its own
process group (240 s timeout), with stages `camera, tracker, experiment, renderer,
recorder_camera, recorder_stimulus, logger` × faults `raise, stop, kill` at `--at` 6 s.
A cell is **clean** only if all hold:

1. the supervisor exits non-zero and prints `run failed`;
2. the failing stage is named in the `!!` failure line;
3. no stage process is alive afterwards (pids from `logs/<stage>.log`);
4. no `/dev/shm/fcz_<pid>_*` ring is left;
5. `data.h5` opens with h5py and did not need repair;
6. `camera.mp4` and `stimulus.mp4` decode (a file with 0 frames fails if its index table has > 200 rows);
7. the supervisor did not time out.

Output: one line per cell (`rc`, wall time, decoded frames, OK or the problems, failure line,
stale/gap/re-acquisition events), then `N/21 cells clean`; exit code 1 if any cell failed.
Folders of failed cells are kept and printed.

**History:** 21/21 clean on 2026-11-30. Before the fixes it drove: a stopped or killed camera
kept its recorder waiting forever for a stream close (and orphaned it with ffmpeg after the
supervisor died); an exception in tracker, renderer, recorders or logger ended the run with
exit code 0. See [Supervisor & shutdown](supervisor.md).

`tests/test_run_robustness.py` keeps the cheapest of these cases in the regular suite
(`test_stage_exception_fails_run`, `test_recorder_finishes_when_producer_gone`,
`test_sigterm_finalises`, `test_supervisor_killed_stages_exit`).

---

## Other test scripts

### `scripts/tracker_parity.py`

!!! user "In plain words"
    Runs the new tracker over a recorded legacy video and compares every position with what
    the old system recorded. Run it before and after any change to the tracker.

```bash
python scripts/tracker_parity.py /home/rutalab/chidera/20260212/<session> [--n-targets 3] \
    [--calibration ID|FILE] [--max-frames N] [--set tracker.<key>=value] [--json out.json]
```

!!! tech "Under the hood"
    Hardware-free. `--calibration` defaults to the imported legacy calibration in the calibration store
    (`legacy_20260204.h5`). Runs `FlyTracker` over every frame of the session's `camera.mp4` and, at each
    frame legacy tracked, matches our flies to legacy's `position_x/y` (Hungarian). Prints JSON:
    `err_px` (p50/p95/p99/p999), `frac_within_1px`, `frac_far_gt10px`, `missing_fly_rows`,
    `lost_gt100_frames_rows`, `id_swaps`, `swap_frames`, `reacquisitions`,
    `reacquisitions_ambiguous`, `swaps_within_1s_of_reacquisition`, `velocity_corr`, `work_ms`,
    `wall_s`. Current numbers: [Legacy parity](legacy-parity.md#tracker-parity).

### `scripts/stability_test.py`

Measures how far the projected image drifts over time with a fixed calibration, for example while the projector warms up under a bright pattern.

!!! safety "Needs the real rig"
    Unlike everything else on this page, this script uses the camera and projector. Run it only
    on the rig, with both polarisers in (the camera must see the projector).

```bash
python scripts/stability_test.py [--minutes 20] [--interval 30] [--load white|dark|white50|blue|...] \
    [--sequence "dark:300,white:300"] [--calibration ID|FILE]
```

!!! tech "Under the hood"
    Keeps the active calibration's map fixed and re-measures the held-out dot lattice every
    `--interval` s; each check is split into shift / scale / rotation (projector drift: heat,
    focus, bumps) and a remainder (map error). Between checks the projector shows the `--load`
    pattern. Writes `stability_<time>.csv` and a `.png` plot to the calibration store's `logs/`; logs held-out RMS
    first/last/min/max and, per load, the settled shift, scale at the rim and held-out RMS.
    Ctrl+C stops early and keeps what was measured.

---

## The hot-path rule

!!! user "In plain words"
    Any change to the parts that run during every frame (camera, tracker, experiment, renderer,
    recorders, logger) must come with numbers from a run before and after the change, so that a
    speed-up or slow-down is measured, not guessed.

!!! tech "Under the hood"
    From the project rules: hot-path changes report before/after numbers from `summary.json`:

    - latency percentiles (`frame_to_flip_ms`, `logic_to_flip_ms`, `tracking_ms`);
    - skipped and lost frames (`tracker_skipped`, camera video missing ids);
    - missed vblanks (`missed_vblanks`), and `log_rows_dropped`.

    A reproducible A/B without the rig: replay a recorded video at full rate, two runs each,
    on a quiet machine:

    ```bash
    python scripts/run_experiment.py <exp> --replay path/to/camera.mp4 --headless --duration 60
    ```

    For tracker changes add `scripts/tracker_parity.py` before/after. See
    [Performance & latency](performance.md) for the reference numbers.

---

## Checklist before finishing a change

- [ ] `python -m pytest -q tests` passes (full suite, not only `-m "not slow"`).
- [ ] A new config key is in `utils/config_schema.py` (or `test_config.py` fails).
- [ ] Hot-path change: before/after `summary.json` numbers in the commit or PR.
- [ ] Tracker change: `scripts/tracker_parity.py` before/after.
- [ ] Supervisor/stage lifecycle change: `scripts/fault_matrix.py` is 21/21 clean.
- [ ] New experiment: it appears in `test_experiment_runs` and `test_every_experiment_simulates` automatically; both pass.

## See also

- [Development](../development/index.md)
- [Legacy parity](legacy-parity.md)
- [Supervisor & shutdown](supervisor.md)
- [Performance & latency](performance.md)
- [Simulator internals](simulator.md)
- [Datasets & metadata internals](datasets.md)
- [Configuration keys](../reference/configuration.md)
