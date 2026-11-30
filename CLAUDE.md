# FlyCLOPS-Zero

Closed-loop projection rig for *Drosophila* behaviour. The setup:
- A Basler camera (IR backlight) tracks flies in a 75 mm-radius arena.
- An experiment decides what to draw, in arena millimetres.
- A projector (1280x800 at 59.81 Hz) shows the stimulus, warped through a camera↔projector calibration.

This repo replaces the legacy rig code at `/mnt/sda1/Rishika/FlyProjection`. That repo is **read-only reference** and is still used for production until the switch. Its full description is in [docs/legacy-flyprojection.md](docs/legacy-flyprojection.md).

Goal: full feature parity with legacy, but faster, reliable, measured and maintainable. Until a better calibration pipeline exists, calibration uses the **legacy methodology**.

## Running

Use the conda env `flyclops-zero` (Python 3.9, `~/mambaforge/envs/flyclops-zero/bin/python`). The package is installed editable from `src/`. Scripts `chdir` to the repo root themselves.

```bash
./run_experiments.sh                                               # quick start: run console (also FlyCLOPS-Zero.desktop / Desktop icon)
python scripts/run_experiment.py                                   # RUN CONSOLE: dataset -> flies -> live run -> review -> next
python scripts/run_experiment.py --dataset OrcoCsChr_trail         # console with a dataset preselected
python scripts/run_experiment.py --metadata pre.json [--add-group]   # one dataset run, no UI (autofill, auto review)
python scripts/run_experiment.py <exp> --console --camera synthetic --headless   # rehearse the console without hardware
python scripts/simulate_experiment.py <exp|--dataset NAME> [--n-flies N] [--no-ui]   # design check with model flies, sped up
python scripts/bake_fly_model.py [sessions...]                     # re-fit the simulator's fly model (default: legacy darkness)
python scripts/run_experiment.py <exp> --camera synthetic --headless --duration 30   # no hardware (test run -> <data_dir>/_unassigned)
python scripts/run_experiment.py <exp> --replay path/to/camera.mp4 --preview         # replay recorded video
python scripts/run_experiment.py <exp> --set experiment.stim_s=960    # any config override
python scripts/datasets.py list | create NAME --experiment EXP | show NAME | review NAME | archive NAME
python scripts/view_live.py                    # live tracking view from another screen (built into the console)
python scripts/run_focus.py                    # projector grid + camera sharpness score
python scripts/calibrate.py                    # calibration wizard (GUI): geometry + verification + uniformity
python scripts/calibrate.py --simulate         # rehearse the wizard on a simulated rig
python scripts/calibrate.py --verify           # check the active calibration is still valid (report JSON)
python scripts/run_calibration.py              # older CLI calibration (legacy prompts/clicks)
python scripts/run_experiment.py <exp> --fit-duration 30   # compress a whole schedule (hardware checks)
python scripts/calibrations.py list [--all] | show [ID] | activate ID | status ID rejected | note ID TEXT | path [ID] | add FILE --kind K
python scripts/import_legacy_calibration.py <rig_config.json> legacy_<date>.h5   # then: calibrations.py add ... --kind imported
python scripts/check_arena.py                  # physical arena edge vs active calibration (mm offset)
python -m experiments.trail.legacy_parity <legacy_session_dir>   # replay a legacy session through trail/task.py
python -m pytest -q tests                      # hardware-free tests incl. GUI autotest + legacy replays (~4.5 min)
python -m pytest -q tests -m "not slow"        # quick loop (~1.5 min): skips the 5 long calibration/simulator tests (tests/conftest.py)
```

**Datasets and sessions** (`flyclopszero/datasets/`):
- **A dataset = ONE experiment** (variant), fixed at creation, plus any number of **groups**. Another experiment means another dataset.
- **A group is genotype × manipulation**, one item (`schema.group_label`: `OrcoCsChr`, `OrcoCsChr [ATR]`, `M:<g> | F:<g>` when the sexes differ).
  - Groups are explicit (`dataset.yaml: groups`). A run with a group new to the dataset must be confirmed: "add to this dataset, or choose another dataset". On the command line that is `--add-group` (alias `--add-genotype`).
  - Counterbalancing, session folders and the review lock all use the group.
- **Location:** run data is outside the repo, in `config.yaml: data_dir` = `/mnt/sda1/FlyCLOPS-data/` (moved 2026-11-30; the repo's `data/` is a placeholder; the 2025 folders and legacy `order_history/` are in `<data_dir>/_attic/` to be deleted by hand). The console's Data folder overrides it, then `--data-dir`. Kept apart from the calibration store (`/mnt/sda1/FlyCLOPS-rig/`). Both are on one disk: back them up.
- **Layout:** `<data_dir>/<dataset>/` holds `dataset.yaml` (experiment, groups, description, defaults, active/archived), `runs.csv` (lab template columns + ours, rebuilt from the sessions) and one folder per group: `<data_dir>/<dataset>/<group>/<run_tag>/` (`OrcoCsChr [ATR]` → `OrcoCsChr__ATR/`).
  - Run tag: `{YYYYMMDD}_{experimenter}_bh_{co|ol|mixed}_r{NN}_{rig.id}_{M}m_{F}f`.
  - **Finished sessions are locked:** at the end of `postprocess()` every file becomes read-only except `metadata.json` (review / corrections still work; folders stay writable for new analysis outputs). `scripts/datasets.py unlock SESSION_DIR` for a deliberate re-processing (`lock` to redo it).
  - Folder names are not metadata; `metadata.json` is.
  - Each run records `code_hash`, the hash of the experiment snapshot.
- **Run console** (`run/console.py`; PySide2, dark theme, one persistent window):
  - **Setup:**
    - Prefilled: fly batch and sex from the dataset's last run, temperature and humidity from today's last run on this rig, run number per rig per day.
    - Main inputs: sex and counts, **fly batch** (pick a previous batch: genotype, manipulation, DOB, details; or "+ New fly batch…"), genotype, manipulation (default none), **age in days** (the DOB is derived and shown), **starvation in hours** (required; 0 = fed), experimenter, T/RH.
    - Default: one sex, no strain marker, no manipulation. Mixed sexes, "females differ" and Details (species, strain, housing, food, room, arena) are toggles.
    - Problems are listed inline and keep Start disabled.
    - A new vocabulary value needs confirmation. A new fly batch's age must be set.
  - **Run:**
    - Clock / remaining, progress bar, segment timeline with cursor, flies detected n/N.
    - Pipeline health per stage, log, Stop.
    - Live view: tracker debug image plus stimulus inset.
  - **Review:**
    - Outcome, and the same fields to correct (corrections recorded). Genotype and manipulation are locked (the run is filed under its group).
    - A "checked" tick, then include or reject (category + reason). "Review later" leaves the run awaiting review (`scripts/datasets.py review`).
  - Shutdown and post-processing (legacy export, overlay) run in worker threads. The next run is blocked until they finish.
  - **Data folder** selector (setup page): recent folders and free space. The choice is remembered on this machine (QSettings `FlyCLOPS-Zero/run-console`); `--data-dir` overrides it.
  - **Simulate…** opens the experiment simulator for the dataset's experiment, with the form's flies.

**Experiment simulator** (`sim/`):
- **Purpose:** check an experiment's design before a run.
- **Engine:** `engine.SimRun` runs the experiment's own class and config with model flies (`flymodel.FlySim`, same `Fly` fields as the tracker), at any speed and without hardware.
  - It tallies `fly_record` per segment: booleans as the fraction of fly-time, numbers as means.
  - Errors in the experiment code stop it and are reported with the time and traceback.
  - It honours `fit_duration_s`.
- **Window** (`viewer.py`): the rasterised scene (`stimulus/raster.py`, clipped to the arena) with the flies; clock; speed 1×/10×/60×/300×/max; a clickable timeline (jump); segment and frame record; per-fly records; events; per-segment summary.
- **Fly model** `assets/fly_models/darkness_baseline.json`, baked by `scripts/bake_fly_model.py` from 16 legacy darkness sessions (11.9 fly-hours):
  - walk/stop bouts with measured duration distributions;
  - walking speed and turn rate as Gaussian-copula OU processes (measured marginals and correlation times; turn rate measured over 0.2 s, since frame-to-frame headings are jitter);
  - wall following;
  - per-neighbour-distance heading pull/repulsion and a stop/start hazard, tuned by simulation to the data.
  - Fit: walking 67.7 % vs 66.1 %; approach within 0.02 per bin; stopped fraction within ~0.04 except 3–6 mm (0.60 vs 0.75).
  - It models baseline behaviour, **not stimulus responses**: it checks design (timing, drawing, order, task logic), not results.
- On this machine the window runs the trail experiments at ×40 at "max" and strips at ×90.
- **Counterbalancing:** per dataset × group (genotype × manipulation) × sex (the experiment is the dataset's). It counts only runs that completed and were included; a new dataset starts clean. The legacy `data/order_history/` CSVs are no longer read.
- Test runs older than `unassigned_keep_days` (14; 0 = never) lose `data.h5`, videos and the calibration copy at the start of the next run; `summary.json`, `session.json`, logs and the experiment snapshot stay (`PRUNED.json`). Runs given `--name` are kept whole; dataset runs are never pruned. By hand: `scripts/datasets.py prune-unassigned [--days N] [--dry-run]`.
- Test runs (synthetic / replay / headless / `--fit-duration` / `--no-metadata`) go to `<data_dir>/_unassigned/<stamp>_<experiment>[_<name>]/` with no forms. `--n-targets` and `--name` exist only for these.

Each session folder contains:

| file | contents |
|---|---|
| `metadata.json` | pre (template fields), balance (cell, order), run (status, summary), post (decision, reason, corrections) |
| `data.h5` | all tables (below) |
| `camera.mp4` | full-res NVENC, every frame |
| `stimulus.mp4` | 512² camera-space stimulus at the display rate |
| `data_legacy.h5` | legacy layout, for `observer.ipynb` |
| `overlay_x20.mp4` | camera + stimulus overlay at 20× speed |
| `session.json` | config snapshot, git commit, calibration (store id, hash, original path), wall-clock anchor |
| `calibration.h5` | the calibration the run used (copied at start, same sha1; every stage loads this copy) |
| `summary.json` | latency and drop statistics |
| `experiment_setup.json`, `experiment_result.json` | schedule/order chosen; how the experiment ended |
| `experiment_source/` | the experiment folder + its family's shared files, `MANIFEST.json` with hashes |
| `logs/<stage>.log` | per-stage logs |

`data.h5` tables:
- `tracking`: per fly per frame, px and mm
- `tracker_frames`
- `experiment`: per fly per update
- `experiment_frames`: segment, parameters
- `render`: every flip, with the full timestamp chain
- `video_camera`, `video_stimulus`: video index → frame id and timestamps
- `events`

## Architecture

`run/session.py` (`prepare_run` → `RunSession.start / poll / finish / postprocess`) is the supervisor; `scripts/run_experiment.py` drives it from the terminal or from the run console. It:
- spawns one process per stage;
- coordinates them with multiprocessing Events (ready barrier, stop, logger drain) and heartbeats;
- switches the IR backlight (Kasa plug) and LED panel;
- shuts down in order (Ctrl+C, SIGTERM and SIGHUP all take this path; after SIGHUP its messages go to `logs/supervisor.log`);
- if the supervisor itself dies (SIGKILL, crash), each stage's parent watch stops it and the logger closes `data.h5` after a 10 s grace, so nothing is orphaned and the camera ring leaves `/dev/shm`;
- at shutdown, a stage that still sends heartbeats gets its full join timeout (recorders: 300/120 s), and one with no heartbeat for 15 s (`SHUTDOWN_STALL_S`) is terminated, then killed. Exit codes are re-checked after the joins, so a stage that raised always fails the run, even if it was still cleaning up when shutdown began;
- refuses to start a stage that loaded a different calibration file than the supervisor (`load_run_calibration`, sha1 check);
- **fault matrix** (`scripts/fault_matrix.py`, ~6 min, synthetic): each stage × {exception in loop, SIGSTOP, SIGKILL} mid-run (`FCZ_FAULT=<stage>:<raise|stop|kill>:<s>`, `core/runtime.py`). Each cell must end failed, name the stage, leave no process or `/dev/shm` ring, and leave `data.h5` and both mp4s readable. 21/21 clean (2026-11-30). Before that: a stopped or killed camera kept its recorder alive forever (it waited for a stream close that never came) and orphaned it with ffmpeg after the supervisor died; an exception in tracker, renderer, recorders or logger ended the run as exit 0;
- prints a latency/drop summary.

```
camera ──shm ring (every frame)──► tracker ──ZMQ latest──► experiment ──ZMQ latest (scene)──► renderer ──► projector
   │                                  │ rows                    │ rows                            │ rows, 512² thumbnails (shm ring)
   └──► recorder_camera (every frame, NVENC)          logger (PUSH/PULL → data.h5)   recorder_stimulus ◄┘
```

Frames go through `core/shm.py` and small messages through `core/bus.py`.

**Frames: `core/shm.py`, `FrameRing`**
- A fixed-size shared-memory ring (default 128 × 4 MB). Each slot has a seqlock carrying `frame_id`, `t_cam_ns` and `t_host_ns`.
- `LatestReader` (control path) always takes the newest frame and counts the frames it skips. It polls every 100 µs (`POLL_S`): pick-up delay p50/p95 0.18/0.27 ms, vs 0.39/0.65 ms at 500 µs. Legacy replay at 108 fps, quiet machine, 2 runs each: frame → flip p50 12.0–12.2 → 11.8–11.9 ms, p95 16.2–16.3 → 15.9–16.2 ms; skipped frames (25–26) and missed vblanks unchanged.
- `SequentialReader` (recorders) takes every frame and counts any lost to overwrite.
- Memory is bounded by construction. This is what fixed the old "memory overflow".

**Messages: `core/bus.py`**
- *Latest* channels are PUB/SUB with `CONFLATE`. Every sockopt is set **before** connect, and messages are **single-part** (CONFLATE breaks multipart messages; this was tested).
- *Stream* channels are PUSH/PULL and carry log rows; the sender never blocks.

**Stages** (`processes/`)
- **`camera_process`**
  - `camera/basler.py`: `GrabStrategy_OneByOne` with a zero-copy context manager (pypylon ≥2). Keeps the device timestamp and BlockID, and counts gaps.
  - **`frame_id` is the unwrapped BlockID** (`BlockIdUnwrapper`). The GigE BlockID is 16-bit and wrapped 65535 → 1 after 10.1 min on the real rig (2026-11-28), which would have duplicated the join key of every table in a 16-min run. It also handles a camera that emits 0, and acquisition restarts (ids never repeat).
  - Each gap is an `upstream_gap` event (`after`, `before`, `missing`, `dt_ms`). Real rig: one 10-frame (100 ms) gap in 11 min, coinciding with other CPU load.
  - Camera clock sync: `TimestampLatch` at start and end → `logs/camera_clock.json` (round trip ~1.1 ms, drift ~10 ppm). The summary then reports **exposure start → frame on host: 18.2 ms** (8.7 ms exposure + ~9.5 ms readout and 5GigE transfer).
  - Also `camera/replay.py` and `camera/synthetic.py`.
- **`tracker_process`** (`behavior/tracker.py`)
  - Detection is the legacy algorithm: uint8 running-max background, threshold, open/close, contours, `fitEllipse`.
  - Restricted to the arena ROI and mask; 4–5 ms per 2048² frame.
  - A Kalman filter per fly with a white-noise-acceleration model and real dt (camera clock), plus Hungarian assignment.
  - Head/tail are resolved from motion. Misses are flagged rather than given stale values.
  - Outputs: `x/y_px`, `x/y_mm`, speeds in px/s and mm/s, `future_*`.
  - Live-view debug image every `debug_every` frames, built at `debug_size` (1024 px): 2.1 ms. At full 2048² it cost ~18 ms per image and caused ~10 % skipped frames.
- **`experiment_process`**
  - Loads the experiment through `experiments/registry.py` and calls `update(t, flies) -> Scene`. Passes run metadata and the balancing history in `ExperimentContext`, and writes `experiment_result.json`.
  - Runs on every tracking result, with a ≥60 Hz fallback timer, so the stimulus never freezes.
  - `experiment_frames` rows carry `t_cam_ns`/`t_host_ns` of the frame used. The summary reports `fly_state_age_ms`: the age of the fly positions (since exposure start) when the experiment acted on them.
  - Scenes are small: at most 163 kB (closed-loop trail, thick variant), packed in ≤ 0.12 ms.
  - The clock starts when tracking initialises. With `n_targets: 0` it waits for an empty arena.
  - If tracking has not initialised after `experiment.init_timeout_s` (default 300 s; 0 = wait forever), the run ends as **failed** (`init_timeout`, "k of n flies detected"). Before this, a wrong fly count waited forever.
  - The lasso kernel (numba) is warmed up in `TrailTask.__init__`, before ready. Its first call costs ~0.1 s even from the cache, and used to land on the first engagement.
  - Log rows a stage could not queue are counted per topic, logged at exit and listed in `summary.json: log_rows_dropped`.
- **`renderer_process`** (`projection/gl_renderer.py`, moderngl)
  1. Scene triangles are drawn into an MSAA camera-space canvas.
  2. A full-screen shader samples the canvas through the `proj_to_cam` map texture, applying the arena mask and gain.
  3. A 512² thumbnail is written to the stimulus ring.
  - Late-latching (`display.late_latch_ms`), vsync, and `__GL_SYNC_DISPLAY_DEVICE=DP-1`.
  - Stale-scene watchdog: no new scene for `display.stale_scene_ms` (250) → `scene_stale` event, render rows flagged `stale`, and the last scene kept (`stale_scene_policy: freeze`) or the projector blanked (`blank`). Then `scene_fresh` when scenes resume.
  - `display.finish_after_flip` (on): `glFinish` after the swap, so `t_flip` is the real vblank. Without it, flip "returned" 0.03 ms after submit; the vblank comes 4.74 ms later (p5–p99 4.47–5.19). The latency figures before 2026-11-28 were therefore ~4.5 ms too low.
  - Late-latch trade-off measured on the real rig: 5 ms → p50 16.4 ms, 0–1 missed vblanks/min; 3 ms → 14.5 ms, 1–5/min; 2 ms → 13.5 ms, 6–7/min. Kept at 5.
  - `display.preview` puts a window on the operator screen; `display.headless` renders offscreen.
- **`recorder_process`**
  - Raw frames are piped to ffmpeg `h264_nvenc` (constqp).
  - ffmpeg starts on the first frame, with the device-reported fps.
  - Each frame is copied out of the ring and its slot re-checked before it goes to ffmpeg. A frame overwritten during the copy is not written (counted in `lost`). Before, torn pixels could reach the video.
  - After stop, a producer that writes nothing for 3 s (`DRAIN_IDLE_S`) is taken as gone. The backlog is still drained first.
  - Fragmented mp4 (`recording.<name>.fragmented`, keyframe every ~1 s): a killed ffmpeg still leaves a playable file. A plain mp4 without its moov atom was unreadable. cv2 frame count and seeking are exact on a cleanly closed file.
- **`logger_process`**
  - `core/tables.py` provides the HDF5 tables: buffered writes, flush every 1 s.
    - The dtype comes from the first block, using the widest type per field (bool < int < float; `None` waits ≤ 5 s for a type); strings are variable-length.
    - A value that doesn't fit (or a key added later) is written as the fill value, and its original goes to the `_rejected` table as JSON. Rows are never dropped. `summary.json: rows_rejected`.
    - Before: the first row fixed the dtype. 0 then 0.75 was stored as 0, and None then a string killed the logger.
    - gzip level 1 + shuffle: 16.4 → 3.1 MB per minute of a 3-fly run, for ~72 ms of logger CPU per minute.
    - HDF5 1.8 (v108) file format. With `libver="latest"`, a SIGKILLed logger left the file unopenable (stale "open for write" flag; 16/16 trials); with v108, 0/20. The summary repairs such a file with `h5clear -s`.

**Experiments** (details: [experiments/README.md](experiments/README.md))
- Framework (`src/flyclopszero/experiments/`) knows no paradigm:
  - `base.py`: `Experiment`, `Fly`, `Schedule`, `ExperimentContext` (`balanced_order`, `metadata`), `entered(seg)`;
  - `ordering.py`: permutations and Williams orders;
  - `registry.py`: discovery, ids, legacy names, snapshot.
- Each experiment is **written out in full** in `experiments/<family>/<name>/experiment.py`: schedule, drawing, logging and `LOOP`. There is no runner base class and no behaviour flags in config.
- Config YAML holds numbers only. Several `<variant>.yaml` in one folder means the same procedure with different numbers (id `<family>/<name>/<variant>`). Anything behaviourally different is a separate experiment.
- Family folders hold building blocks: `trail/task.py` (`TrailTask` with the lasso ODE in numba, `ExpandingRings`), `strip/conditions.py`, `chord/task.py`.
- 28 experiments cover all legacy scripts; `legacy:` names in the YAML still resolve. They were checked step for step against the previous config-driven version.
- Geometry: `stimulus/geometry.py`. Scene tessellation: `stimulus/scene.py`.

**Calibration**

Rig filters are turned by hand:

| device | filter positions |
|---|---|
| camera | none / **polariser** / **IR** |
| projector | none / **polariser** / **red** |

- **Calibration:** both on polariser. Rotate them until there is no glare (no saturated hotspot). The camera must see the projected light.
- **Experiments:** camera on IR. Projector on red (red-only stimulation) or none.

Tools:
- **`scripts/calibrate.py`**: the GUI wizard (PySide2). Each session writes a log to the store's `logs/` (and the calibration it saves gets a copy).
  - **Camera setup** (IR backlight and camera IR filter):
    1. setup
    2. camera position & ROI: full-sensor live view, physical arena edge, offset in mm and arrows; "Set ROI on arena" picks a 2048² ROI. The sensor is 2472×2064, so only ±8 px of vertical freedom.
    3. camera focus: click a fly-sized object; zoomed inset and sharpness meter
  - **Projector steps** (polarisers on camera and projector, backlight off; every projector measurement forces the backlight off):
    4. filters & glare
    5. projector focus: grid sharpness through the camera (1 s median)
    6. arena edges: the coating edge (IR, automatic) and the machined rim (Find marks on the unwrapped rim, then Fit)
    7. registration (one button, `register()`):
       - automatic projector arena (AprilTag + coating edge);
       - 20×20 chessboard → H_refined (only used to predict dot positions);
       - ~650 dense dots, with an edge-coverage gate (dots within 4 mm of the coating edge in every 30° sector).
       - Legacy 18 markers: optional checkbox, comparison only.
    8. map & verification:
       - **dense** thin-plate-spline map (CV-chosen smoothing, sigma-clipped outliers) is the only map; legacy maps only via a checkbox;
       - then the suite `verify_all`. **Held-out lattice** (pass/fail, RMS ≤ 0.1 mm and p95 ≤ 0.2 mm), **radial grid** and **multi-scale chessboards**, all drawn in camera space through the map like the renderer;
       - the projector arena is re-derived from the coating edge.
    9. uniformity (**projector filter none**, as in experiments; camera on the polariser): an optional two-angle glare map (A/B captures with the camera polariser rotated ~20–30°), then measure, verify at every level, refine.
  - **Finishing:**
    10. save/activate: stores the calibration as a new store entry (`full`), active or candidate; its camera ROI and experiment exposure travel with it (config.yaml is not edited)
    11. back to experiment mode
  - Steps are numbered automatically (`CALIBRATION_PAGES`). There is no separate projector-arena step; `--manual-arena` adds the manual page as a fallback.
- **`scripts/calibrate.py --verify [--calibration F]`**: verification mode. It checks the active calibration against the rig as it is now and stores `verify_<ts>.json` in the checked calibration's store folder (`<id>/verify/`, recorded in the registry). The checks:
  1. ROI matches;
  2. coating edge (IR) within 1 mm;
  3. projection: centred AA chessboard (RMS ≤ 0.15 mm, max ≤ 0.3 mm), held-out lattice, radial grid, multi-scale chessboards;
  4. corrected uniformity at 100/75/50/25/10 % drive and on gradients, as the renderer shows them (CV ≤ 1 % from 25 %, ≤ 2 % at 10 %; gradients: same drive → same light within bands of drive, ≤ 1.5 % from 50 % drive; blue ≤ 2 % for now, `TOL_GRADIENT_CV_CHANNEL`). An old power-law flat-field fails here at mid levels.
- **Verification floors** (simulator, true map error 0.012 mm):
  - held-out lattice 0.023 mm, tracking the true error from centre to edge;
  - radial grid 0.036 mm;
  - multi-scale chessboards 0.059 mm;
  - centred AA chessboard 0.065 mm. The legacy integer-drawn board had a 0.15 mm floor, so it could not rank maps.
- **Renderer convention** (fixed 2026-11-27): scene vertices go to the canvas at `(p + 0.5)·s` and the warp samples `(cam + 0.5)/W`. The old code shifted every stimulus by −0.5/s camera px (−1 px x and y at `canvas_scale` 0.5). `test_gl_renderer_matches_cpu_reference` guards it.
- **Exposures (two, as in legacy):**
  - **experiment**: estimated on the camera-position page, with the IR backlight on, to bring the arena to `camera.ir_target_level`. It is capped at `camera.max_exposure_us` to keep ~108 fps, used for position, ROI, camera focus and the finish page, and written to `camera.exposure_us` on activate.
  - **calibration**: a bright projected white field (median ~180) snapped to a **whole number of projector frames** (16.72 ms at 59.81 Hz), so projector/camera beat flicker cancels. It is used for every projector measurement and never for experiments.
  - **uniformity**: an exposure sweep (`uniformity.FieldCapture`). Each field gets the longest whole-frame exposure (1–8 frames) that keeps the arena p99.9 ≤ 225, with a dark frame per exposure; results are normalised by exposure time.
- **Specular glare in uniformity:** a mirror reflection of the projector lens, seen only by the camera (bottom-centre of projector space on this rig; strongest in green/blue).
  - `uniformity.reject_glare` finds compact spots above the 12 mm trend on the lightly smoothed profile, fills them from the trend with a soft edge, and only then smooths. Otherwise the halo leaves a ring.
  - Every projector measurement forces the IR backlight off (`projector_mode`). `RealRig.set_backlight` caches the plug state.
- **Focus meters** show a rolling median (projector: ~1 s) and a flicker/steadiness readout.
- **Radial grid check** (`radial_grid_check`; legacy `tester.py`, now measured):
  - It projects rings every 5 mm out to the boundary and spokes every 30° through the maps, and overlays them on the IR arena.
  - It measures ring radial errors along rays every 2° and spoke tangential errors, about 2000 samples. The outer ring gives the projected-vs-physical boundary mismatch.
  - Pass: RMS ≤ 0.3 mm and p95 ≤ 0.5 mm.
  - It is on the maps page and in `--verify`.
- **Two arena circles** (the operator confirmed this on 2026-11-27). The arena is machined acrylic with a sprayed, non-diffuse coating that is a little smaller than the machined edge.
  - **Machined rim:** marked with the operator's marker lines, which are visible **with the projector lit and the backlight off**. It **is** `arena_radius_mm` (the typed diameter), and it sets the scale, the centre and the tracking area. It is stored as `arena_center_px` / `arena_radius_px`.
  - **Coating edge:** identical to the IR-backlight edge. The projection is calibrated only on it, so stimuli are clipped to it: the renderer mask uses `Calibration.mask_*`. The in-run, `check_arena.py` and `--verify` arena checks compare the IR edge against it. It is stored as `coating_center_px` / `coating_radius_px`; older files without it fall back to the arena circle.
  - **Both are measured at every calibration** in step 7, "Arena edges":
    - `ir_coating_edge` takes the max of frames under IR, the same as the runtime check.
    - The operator clicks each marker (a few marks at irregular angles) on an **unwrapped view of the whole rim** (`rim_mosaic`: 4 strips of 90°, radius ×2.5) of a projector-lit image (`capture_rim_image`). `set_machined_edge` fits the circle: ≥ 4 points, largest angular gap ≤ 200°.
  - Real rig, from the by-eye ring: the coating sits at about 73.7 mm with the rim at 75 mm. Using the IR edge as 75 mm therefore gives a 1.8 % scale error (legacy's clicked circle was r 940, close to the IR edge).
  - `python scripts/calibrate.py --edges` re-measures both circles for the active calibration and writes `<name>_edges_<ts>.h5` (maps unchanged; `save_edges`).
- **Automatic projector arena** (`bootstrap_projector_circle`, step 6 "Auto"):
  - An AprilTag gives a coarse homography, which maps the physical edge from step 2 into projector px. The operator checks the projected ring on the dish rim **by eye**; the manual circle remains as a fallback.
  - After the maps are built, `adopt_derived_projector_circle` re-derives it through the chosen map (only if that map passed verification).
  - With an auto circle the legacy 18 markers use 0.92 × radius, so the outer ring stays on the dish.
- **Dense registration** (`run_dense_dots` + `fit_dense`, the `dense` map):
  - About 650 dots every 5 mm out to 2.5 mm from the edge, each measured. Legacy measured 18 and interpolated 198 along ellipses.
  - Detection grows outward with a thin-plate-spline correction of the H_refined prediction.
  - The map is a thin-plate spline residual over H_refined, with smoothing chosen by 5-fold cross-validation; the held-out error is reported.
  - The legacy `distortion` and `homography` maps are still built, and the chessboard picks the best.
  - Simulated rig, error vs true geometry: dense 0.016 mm RMS / 0.024 mm at the outer 10 %; legacy distortion 0.37 / 0.48 mm. Radial check 0.034 mm vs 0.256 mm.
- **ROI guard:** leaving step 2 restores the chosen ROI. Geometry steps and save refuse to run if the camera is not on it. (Real run 2026-11-27: going Back to step 2 had silently left the camera on the full sensor.)
- **Testing:** `--simulate` rehearses on a synthetic rig, and `--autotest DIR` drives every page offscreen with screenshots. Both the calibrate and verify autotests run in pytest.
- The engine is UI-independent: `calibration/procedure.py` (`CalibrationEngine`), plus `calibration/rig.py` (`RealRig` with a background grab thread and fresh averaged captures; `SimulatedRig` with ground truth, glare, off-axis fall-off and gamma).
- `scripts/run_calibration.py`: the older CLI with legacy prompts and clicks.

**Illumination uniformity** (`calibration/uniformity.py`). The strip, surround, gradient and grating tasks (the main experiments) use intermediate drive levels, so the correction must be right at **every** level (operator, 2026-11-30). Intensity values in experiments are **drive levels** (legacy meaning), made spatially uniform.
- The off-axis projector lights one side of the arena more.
- **Model:** light `L(q, d) = s(q) · R(d)` per channel: a spatial pattern times one measured response curve `R` (`R(0)=0`, `R(1)=1`). The real projector is **not** a power law: red gains only +9.5 % light from 90 → 100 % drive.
- **Measurement:** full fields per channel at 17 drive levels, 4–100 % (`SWEEP_LEVELS`), dark-subtracted, resampled into projector px and low-passed (3 mm). Dim levels get long whole-frame exposures (up to 32 frames, fewer frames averaged); a field too bright for one frame (projector filter off) gets a sub-frame exposure with 4× the frames. A level counts for `R` only with ≥ 3 grey levels of accumulated signal. `R` → a 256-entry table (log-log interpolation; power law below the lowest reliable level). `s` from the full-drive field, glare filled. **Separability check:** the pattern at every level must match `s` (≤ 1 %), else one table cannot correct every level (warning).
- **Correction:** linear-light gain `g = target / s` (target = 2nd percentile; attenuation only).
- **Storage:** `flatfield_gain` (h × w × 3) + `flatfield_response` (3 × 256); `Calibration.flatfield_mode = "lut"`. Old files (`flatfield` + `flatfield_gamma`, mode `"powerlaw"`) still load; the renderer warns that they are uniform at full drive only. `scripts/convert_flatfield.py <cal.h5>` converts one (new `_lut.h5` file; exact at full drive, model below 25 %).
- **Rendering:** the shader outputs `R⁻¹(g · R(in))` (table lookup + binary-search inverse), then a 4×4 ordered dither to 8 bits (`display.dither`). Cost of the warp pass (1280×800, RTX 6000 Ada, offscreen, 2026-11-30): p50 0.024 ms vs 0.015 ms power-law vs 0.013 ms off (p99 0.033 / 0.018 / 0.026 ms); not yet confirmed in a real-rig `summary.json`. `uniformity.FlatField` is the CPU reference; `test_flatfield_shader_matches_cpu` checks all 256 codes (≤ 1 code, > 99.9 % exact). `display.flatfield: false` disables it.
- **Verification** (wizard and `--verify`): corrected fields at 100/75/50/25/10 % and x/y gradients 10–100 % across the arena, generated by `FlatField` exactly as rendered. Gradients are judged within bands of equal drive from 50 % (`GRADIENT_MIN_DRIVE`).
- **Stray light** (projector flare, scatter in the arena, camera flare) adds ~2.5 % of full-drive light everywhere a pattern is bright somewhere (real rig, 2026-11-30: red 2.5, green 2.4, blue 2.8 %). It is reported (`metrics_gradient[c]["stray"]`), not corrected: it lowers the contrast of dark parts of a pattern, and below ~50 % drive it dominates a gradient's unevenness. A uniform field hides it. Captures use only frames exposed entirely after the last image/exposure change (`RealRig.capture`); before that fix, an in-flight 0.5 s exposure leaked into the next field. `refine_uniformity` divides the gain by the residual (pooled over levels ≥ 25 %) until it passes.
- **Simulator:** `SimulatedRig` uses the real projector's measured response shape by default (`response_model="rig"`), integer camera grey levels, and `nonsep` for a level-dependent pattern. With the old power-law correction it gave CV 0.1 % at 100 % but 11–13 % at ≤ 75 % (twice the uncorrected 5–6 %).
- **Caveat:** camera vignetting is included in the measurement; check the result with a photometer.

- `calibration/model.py`: the `Calibration` object.
  - px ↔ mm (origin at the arena centre, axes parallel to the camera).
  - `proj_to_cam` is a single composite backward map (projector px → camera px, −1 = invalid).
  - `check_camera_roi` refuses a camera ROI that doesn't match the calibration.
- `calibration/legacy_method.py`: the legacy algorithm, validated to reproduce the stored legacy results to <0.01 px.
- `scripts/run_calibration.py`: the interactive procedure, plus the new numeric verification. It projects a chessboard *through* each candidate map and reports the RMS error in mm, then picks the better method.
- **The camera's IR filter must be switched OFF for calibration**, and back ON afterwards. The script prompts for this and checks that the projector is visible.
- **Active calibration: `20261130-115414-ff`** (store id; was `calibration_20261130_111311_ff_20261130_115414.h5`, 2026-11-30). Geometry from the wizard run `20261130-111311-full` (ROI 260, 8; experiment exposure 8091 µs; map `dense`; held-out lattice RMS 0.022 mm, radial grid 0.034 mm; `--verify` 11:36: held-out 0.035 mm, radial 0.034 mm, arena 0.01 mm). Flat-field: response-table model, measured with the projector filter **none**, camera on the polariser, 19 levels 4–100 %.
  - Corrected CV at 100/75/50/25/10 %: red 0.34/0.54/0.53/0.32/0.53 %, green 0.29/0.27/0.33/0.38/0.48 %, blue 0.32/0.36/0.52/0.41/0.45 % (uncorrected 2.4 / 1.9 / 1.6 %). Gradients (same drive → same light, bands ≥ 50 %): red 0.96 %, green 0.94 %, **blue 1.62 % (limit 1.5 %: accepted by the operator for now)**. Stray light 2.4–2.8 % of full drive.
  - Blue's pattern changes with drive level (separability 1.06 % at 60 %, in all three measurements; red 0.26 %, green 0.14 %): one gain map cannot be exact at every blue level, and refining traded blue levels against each other (75 %: 0.36 → 1.21 %). See Open items.
- Superseded 2026-11-30: `20261128-142447-full` (`calibration_20261128_142447.h5`; real-rig wizard run, 2026-11-28 14:24; old power-law flat-field, measured through the projector polariser). ROI (260, 8), experiment exposure 8713 µs, calibration exposure 16 720 µs (one projector frame), map `dense`.
  - Arena = machined rim, 10 marker points (fit 0.24 mm RMS): r 968.3 px (0.0775 mm/px). Coating edge r 937.4 px = 72.61 mm, 0.15 mm off the rim centre.
  - Dense: 661/661 dots, CV error 0.016 mm. Held-out lattice 708/708: RMS 0.023 mm, p95 0.037, max 0.184. Radial grid RMS 0.037 mm (p95 0.070), ring inside the coating −0.023 mm. Multi-scale chessboards 19/19: RMS 0.063 mm, p95 0.117. All pass.
  - Uniformity CV before → after correction: red 3.06 → 0.29 %, green 1.90 → 0.26 %, blue 1.43 → 0.25 % (wizard measurement; a real-rig `--verify` and the photometer check are still open).
- Superseded 2026-11-28: `calibration_20261127_193719_ff.h5` (ROI 256, 8; 9200 µs; notes below), `_213028`, `_215457`.
- Previous active (2026-11-27 19:37): `calibrations/calibration_20261127_193719_ff.h5`. ROI (256, 8), experiment exposure 9200 µs, map `dense`.
  - Arena = machined rim from 10 auto-found dots: r 969.1 px (0.0774 mm/px), dot scatter 0.25 mm RMS. Coating edge r 937.6 px = 72.57 mm (stimulus mask, arena check).
  - Dense: 661/661 dots, held-out error 0.017 mm. Chessboard check: dense 0.11–0.13 mm, homography 0.18, legacy distortion 0.23. Radial grid: dense 0.043–0.057 mm RMS (p95 ≤ 0.11), coating ring −0.08 mm vs IR edge; the other maps 0.09–0.13.
  - `_ff` = the saved file with its flat-field rebuilt from `uniformity_profile`. The operator had set 0.5 mm smoothing (now min 2 mm), and specular glare had been "corrected" (green/blue dimmed to 0.72–0.75 in one spot). The rebuilt correction is 3 mm, with glare rejected before smoothing and blended softly; min gain red 0.89, green 0.93, blue 0.95. Uniformity before: CV red 3.1 %, green 1.9 %, blue 1.5 % (corrected fields not yet re-measured: run `--verify`).
- Superseded today: `calibration_20261127_184613[_edge].h5`. Its arena was the coating edge, i.e. 3.3 % scale error.
- `20260204-000000-imported` (`legacy_20260204.h5`) was imported from the legacy `rig_config.json` (Feb 2026, ROI 268, 12); the legacy-parity tests use it. `20250909-135711-imported` (old `calib.h5`, Sep 2025) is rejected (stale).
- **Calibration store** (`calibration/store.py`, since 2026-11-30): calibrations are rig state, not code, so they live outside the repo in `<rig.state_dir>/calibrations/` (`/mnt/sda1/FlyCLOPS-rig/calibrations/`):
  - `registry.json`: every calibration with kind (`full` / `edges` / `ff` / `converted` / `imported`), `parent`, status (`active` / `candidate` / `superseded` / `rejected`), notes, sha1, git commit, ROI / exposure / flat-field mode, and its verifications. One folder per id: `calibration.h5` (read-only, never modified), `wizard.log`, `verify/`.
  - `rig.calibration: active` in config.yaml (or an id / a file). `load_rig_config` resolves it and takes the **camera ROI offset / size and experiment exposure from the calibration in use** (registry, or the file's own attributes; config.yaml's values only for files that do not record them); `--set rig.calibration=<id|file>` re-resolves all of it, also on a machine without a store. Activating (wizard or `calibrations.py activate`) never edits config.yaml.
  - Updates (edges, flat-field, conversion) are new entries with a parent. Simulated calibrations never enter the store (temp folder or `--out`). Never delete a stored calibration: mark it `rejected`.
  - Every run copies its calibration into the session folder (`calibration.h5`); old `calibrations/<name>.h5` paths still resolve (`source_name`).
  - The run console's setup page shows the calibration the next run uses: id, age and last `--verify` (green: passed within 14 days; orange: never verified or due; red: last check failed or rejected). Information only; it does not block Start.
  - Migrated 2026-11-30 from the repo's `calibrations/` (12 files). Simulated files, test leftovers in `history/`, the identical history copies, simulated logs and reports are in `_attic/`, to be deleted by hand.

## Measured performance (real rig, 2026-11-27)

| metric | FlyCLOPS-Zero | before |
|---|---|---|
| camera | 108.2 fps, 0 upstream gaps | |
| tracking | 0 frames skipped, 5.0 ms p50 | |
| frame available → **vblank** (`glFinish` after flip; 2026-11-28, empty arena, 2 × 60 s) | **16.4 ms p50, 20.8 p95, 22.2 p99**; 0–1 missed vblanks/min | old FlyCLOPS-Zero: 5–40 s and growing. Until 2026-11-28 this row read 10.4 / 16 ms, but that was measured to the swap *submit*, ~4.7 ms before the vblank. Legacy: a ~50 ms loop (20 fps); its latency was never measured. |
| exposure start → frame on host (camera `TimestampLatch` clock sync, ±0.6 ms) | **18.2 ms** p50 (18.4 p99) | |
| **exposure start → projection** (sum of the two rows above) | **≈ 35 ms** + the projector's own latency (exposure midpoint: ≈ 30 ms) | |
| display | 0 missed vblanks | |
| camera.mp4 | every frame at full resolution, 0 lost | |
| memory | flat: 10-min soak, 64,914 frames, 0 lost | |
| all 28 legacy-equivalent experiments on the real rig (`--fit-duration 30`) | exit 0, 0 frames lost, 10.1–10.6 ms p50 / ≤ 22 ms p99, all segments shown | |
| missed vblanks | ~0.05–0.15 % (≈ 1 per 1–2 min) under background load; 0 on an idle machine | |
| legacy replay, 108 fps, 2026-11-28 (2 runs each): small debug image | skipped 1 % (was 10 %), frame→tracked p95 10.5 ms (was 19.8), frame→flip p50/p95/p99 13.9/18.5/21.8 ms | 15.6/29.8/33.8 ms |

True photon latency needs a photodiode, because the camera is IR-filtered and can't see the stimulus. The table adds the projector's own latency on top.

## Legacy parity evidence

- **Recorded legacy sessions** (`/home/rutalab/chidera/...`, Feb–May 2026) replay through the new paradigm code. Details are in `experiments/README.md` and `tests/test_legacy_parity.py`:
  - lassos reproduced to 0 px (848/848);
  - one-step in-task and engagement agreement ≥ 99.98 %;
  - strip/surround logic 100 %.
- **Tracker on legacy video** (`scripts/tracker_parity.py`, Feb-12 session, 19,262 frames at 20 fps, 3 flies; run it before/after any tracker change):
  - Until 2026-11-28 the tracker **lost 2 of 3 flies within 6 s for good**: 56,994 of 57,756 fly-rows (98.7 %) missing. A missed frame let the Kalman prediction drift out of the fixed 25 px gate. The old "within 0.4 px" figure counted detected rows only.
  - With re-acquisition (`reacquire_*`): 13 of 57,756 rows missing, 0 long losses, error p50/p99/p99.9 0.21/0.78/1.16 px (was 0.23/0.68/4.0 on the one tracked fly). 142 re-acquisitions, 0 ambiguous; 2 identity-swap events in 16 min (2 before, one right after initialisation), each next to an auditable `track_reacquired` event.
  - Re-acquisition: tracks the gated pass left unmatched get leftover detections, measured from the last measured position. The gate is 25 px + 800 px/s × time missing, capped at 600 px. Blobs within 50 px of a detection a live track just took are treated as fragments. An ambiguous match (runner-up within 1.5×) waits up to 1 s, then is assigned and flagged. Cost: +0.11 ms/frame, from tracking all the flies.
- **Legacy calibration math reproduced:** markers < 0.01 px, map median 0.06 px.
- **Arena check:** every run compares the physical arena edge (from the fly-free background) with the calibration and logs `arena_check` (warning above 1 mm).
  - **2026-11-27, real rig:** a first check gave 8.3 mm off (full-sensor x = 1189). The camera was then adjusted, and by the wizard session (17:48) and `check_arena.py` (18:4x) the arena was back at x ≈ 1283 (legacy recordings: ≈ 1278).
  - It is now **1.0 mm** off the Feb calibration, and the ROI (268, 12) contains the whole arena.
  - Recalibrate with the wizard (proposed ROI 260, 8).

## Conventions and rules

- Never modify `/mnt/sda1/Rishika/FlyProjection`.
- Hot-path changes must report before/after numbers from `summary.json` (latency percentiles, skipped and lost frames, missed vblanks).
- Coordinates and units:
  - experiments work in mm, rad, mm/s and seconds;
  - tracker outputs are camera px;
  - only `Calibration` converts between them.
- Membership tests ("fly on stimulus") are computed from geometry. Never read pixels back from the projector image.
- Data rules:
  - never drop frames silently; count them and log them;
  - every log row carries `frame_id` and monotonic ns timestamps;
  - wall clock = `session.json:wall_ns_at_monotonic0` + monotonic.
- Parameters go in YAML. Experiment configs are deep-merged over `config.yaml`, and `--set key.path[i]=value` overrides either.
  - Keys are validated (`utils/config_schema.py`): an unknown key in `config.yaml` or `--set` is an error with the nearest valid name. Experiment YAML may only hold `experiment:` (and `legacy:`), so it cannot change the rig. `--set` cannot create keys.
  - A new config option is added to `config_schema.py`; `tests/test_config.py` fails if code reads a key the schema doesn't list, or an experiment YAML has a key no code reads.
- Keep `tests/` hardware-free. The synthetic camera and simulated calibration rig exist for that. Run `pytest` before finishing.
- Commit only when asked. Work happens on branch `flyclops-v1`.

## Open items

- **Blue flat-field at mid drive** (accepted for now, 2026-11-30; blue's gradient limit relaxed to 2 % in `uniformity.TOL_GRADIENT_CV_CHANNEL`: put it back to 1.5 % when fixed): the blue gradient misses 1.5 % by a little (1.62 %, 50–75 % band 1.9 %) because blue's brightness pattern changes with drive level (~1 % at 60 %). Matters for magenta/blue gradients and gratings. In order:
  1. Projector menu: turn off BrilliantColor, Dynamic Black / dynamic contrast, eco / dynamic lamp or LED modes and colour enhancement, then re-measure uniformity; check that blue's separability drops below 1 %.
  2. If it stays: a drive-dependent correction, i.e. gain maps at ~6 drive levels per channel (the sweep already measures them, `small[c][lv]` in `uniformity.measure`), interpolated in drive in the shader (3D texture) and in `FlatField`, verified like now.
- **Photometer check of the flat-field** (operator, later): camera vignetting is part of the camera's measurement.
- **Real-rig calibration wizard:** done 2026-11-30 (see Active calibration).
- **More calibration automation (secondary goal):**
  - Done: physical arena edge detection, ROI selection, focus metrics, and the projector circle derived from the camera circle (`projector_circle_from_camera`).
  - Done since: automatic projector arena, dense dot registration, the measured radial-grid check, and frame-locked exposures. **Not yet run on the real rig.**
  - Possible next: structured light (Gray code + phase shift) for per-pixel correspondences, if the real-rig radial check shows residual structure.
- **CPU layout (on since 2026-11-30)** (`realtime.cpu_affinity`, `sched_fifo`). The host is an i9-14900K: CPUs 0–15 are 8 P-cores, 16–31 are 16 E-cores, and the desktop (gnome-shell and every app it starts) is restricted to 0–15. Tracker (12–13) and renderer (14–15) each get a whole P-core under SCHED_FIFO; their later threads (ZMQ I/O, GL driver) inherit it and OpenCV runs single-threaded there. The other stages use the E-cores. Nothing is reserved outside a run, so other users keep the machine.
  - Replay A/B, frame → flip p50/p95, with 14 CPU+memory hogs on 0–15: default 139/301 ms (102 missed vblanks); main-thread-only FIFO 29–34/86–121 ms (the ZMQ thread queued behind the load); this layout 24/36 ms (0–1 missed). Idle: 13.9/23.9 ms. All E-cores: 23/32 loaded but 18/26 idle (E-core tracker 8.1 vs 5.0 ms). Reserving 12–15 from the desktop (needs an OS change): 16/24 loaded, 11.5/16 idle.
  - Under load the tracker's work still rises 5.3 → 9.2 ms (shared L3/memory bandwidth and the HT sibling); scheduling cannot remove that.
  - FIFO is refused for a stage pinned to one CPU (2026-11-28: it starved the stage's own ZMQ thread, p99 1.2 s). Needs `ulimit -r` ≥ 50.
  - Real camera on the E-cores (camera 20–23), empty arena, 3 × 60 s (2026-11-30): 109.3 fps, 0 upstream gaps, 0 lost, exposure → host 17.7 ms; frame → flip p50 15.4–15.5 ms vs 15.2 with the layout off (same within noise). Missed vblanks varied with background load (RustDesk session active): on 17 and 1, off 9.
- **Background CPU load:** the VS Code unittest-discovery processes (about 60 % CPU each since October) are the likely cause of the residual missed vblanks; kill them on the rig PC.
- **Photodiode latency test.** Measure true capture→photon latency.
- **Hardware camera trigger.** Not implemented in either system.
- **LED panel.** Driven by `LEDClient.py` on flyprojection-server (Raspberry Pi), a persistent server that blanks the panel when a connection closes. If it isn't running, each run starts it over SSH (`hardware.led_panel.autostart`: key login, `sudo -n`, detached; log `~/LEDClient.log` on the Pi) and leaves it running. Real rig 2026-11-30: start + connect + blank in 1.5 s. If the start fails, the run continues with a warning, as legacy did.
- **Unported legacy pieces:**
  - `tests/tracking_tests/full_tracker*.py`: experimental trackers.
  - The Flask/redis web viewer, which was unused; it is replaced by `view_live.py`.
  - `rdp_client.py`: data transfer, not part of the runtime.
