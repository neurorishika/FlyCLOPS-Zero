# Architecture

!!! user "In plain words"
    During an experiment, FlyCLOPS-Zero is not one program but **eight cooperating programs** ("processes"): one
    supervisor that starts and stops everything, and seven *stages*, each with one job. They run side by side on
    the rig PC and hand data to each other many times per second.

The stages' jobs: grab camera pictures, find the flies, decide what to draw, draw it on the projector, record
the two videos, and write the data file.

Why separate programs:

- a slow video encoder can never delay the stimulus;
- if one stage crashes, the others still close their files properly.

## The process diagram

Who hands what to whom during a run. Use it to work out which stage to look at when something goes wrong: no
flies found is the tracker, no picture on the projector is the renderer, a missing video is a recorder.

**Data path** (the live loop and the two videos). Each box is one process; the entry points are in the table below.

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}}}%%
flowchart TB
    CAM[["Basler camera<br/>~108 fps, 2048²"]] --> C["camera"]
    C == "camera ring (shm)<br/>every frame" ==> T["tracker"]
    C == "camera ring (shm)<br/>every frame" ==> RC["recorder_camera"]
    RC --> MP4C[("camera.mp4")]
    T -- "estimates<br/>ZMQ latest" --> E["experiment"]
    T -. "debug<br/>ZMQ latest (JPEG)" .-> LV["live view<br/>console / view_live.py"]
    E -- "scene<br/>ZMQ latest" --> R["renderer"]
    R --> PROJ[["Projector<br/>1280×800 @ 59.81 Hz"]]
    R == "stimulus ring (shm)<br/>512² thumbnails" ==> RS["recorder_stimulus"]
    RS --> MP4S[("stimulus.mp4")]
```

**Logging and supervision.** Every stage sends its rows to the logger; the supervisor (`run/session.py`) spawns,
watches and stops every stage.

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}}}%%
flowchart TB
    SUP(["Supervisor<br/>run/session.py"]) -. "spawn, stop,<br/>heartbeats" .-> ST["camera, tracker,<br/>experiment, renderer,<br/>both recorders"]
    SUP -. "spawn, stop,<br/>heartbeats" .-> L["logger"]
    ST -. "rows<br/>PUSH/PULL" .-> L
    L --> H5[("data.h5")]
```

Thick arrows are shared-memory frame rings, solid arrows are ZMQ "latest" channels, dotted arrows to the logger are
PUSH/PULL log streams. The [supervisor](supervisor.md) spawns every stage, watches heartbeats and exit codes, and
shuts the stages down in order.

| stage: job (entry point) | reads | writes |
|---|---|---|
| **`camera`**: grab every frame<br>`processes/camera_process.py:main` | camera driver | camera ring, `events` |
| **`tracker`**: find and follow the flies<br>`processes/tracker_process.py:main` | camera ring (newest frame) | `estimates` channel, `debug` channel, `tracking`, `tracker_frames`, `events` |
| **`experiment`**: run the experiment's `update(t, flies)`<br>`processes/experiment_process.py:main` | `estimates` | `scene` channel, `experiment`, `experiment_frames`, `events`, `experiment_setup.json`, `experiment_result.json` |
| **`renderer`**: draw the scene through the calibration, flip on vsync<br>`processes/renderer_process.py:main` | `scene` | projector, stimulus ring, `render`, `events` |
| **`recorder_camera`**: encode every camera frame<br>`processes/recorder_process.py:main_camera` | camera ring (sequential) | `camera.mp4`, `video_camera`, `events` |
| **`recorder_stimulus`**: encode every stimulus thumbnail<br>`processes/recorder_process.py:main_stimulus` | stimulus ring (sequential) | `stimulus.mp4`, `video_stimulus`, `events` |
| **`logger`**: write all rows to HDF5<br>`processes/logger_process.py:main` | `log` stream | `data.h5` |

The recorders are optional (`recording.camera.enabled`, `recording.stimulus.enabled`, or `--no-record`); the other
five stages always run. Stage pages: [camera](camera.md), [tracker](tracker.md),
[experiment](experiment-stage.md), [renderer](renderer.md), [recorder](recorder.md), [logger](logger.md).

!!! tech "Why processes, not threads"
    Python threads share one interpreter lock, so a heavy encoder or a garbage-collection pause in one part would
    stall the others. Separate processes (`multiprocessing` with the `spawn` context) give each stage its own
    interpreter and its own CPU time, and they let the supervisor kill one stage without corrupting another's files.
    The cost is that data must cross process boundaries explicitly, which is what the two transport layers below are for.

## Data paths

!!! user "In plain words"
    Three kinds of "pipe" connect the stages. Big pictures go through a **shared memory ring** (a fixed-size
    parking lot for images that several programs can read). Small "what is the newest state?" messages go through
    a **latest** channel that only ever keeps the newest message. Data rows for the file go through a **stream**
    that keeps every row in order.

- **Frame ring**, used for: camera frames (128 × 4 MB), stimulus thumbnails (120 × 768 kB).
    - **Implementation:** `core/shm.py` `FrameRing` in `/dev/shm`.
    - **Semantics:** one writer, many readers; `LatestReader` takes the newest, `SequentialReader` takes every frame.
    - **On overload:** memory is fixed; a lagging sequential reader *counts* lost frames.
- **Latest channel**, used for: tracking estimates, scenes, debug JPEGs.
    - **Implementation:** `core/bus.py` `LatestPublisher` / `LatestSubscriber` (ZMQ PUB/SUB + `CONFLATE`).
    - **Semantics:** the subscriber holds only the newest message.
    - **On overload:** older messages are discarded by design.
- **Stream channel**, used for: every log row → logger.
    - **Implementation:** `core/bus.py` `StreamSender` / `StreamReceiver` (ZMQ PUSH/PULL).
    - **Semantics:** ordered, lossless while under the high-water mark (200 000 messages).
    - **On overload:** the sender never blocks; it counts drops per topic (`log_rows_dropped` in `summary.json`).

The rule: **large arrays never travel over ZMQ**, and **the control path never waits for anything that records**.
Details, including the seqlock and the CONFLATE caveats: [Frames & messages](frames-and-messages.md).

Coordination (start, ready, stop, health) does *not* use ZMQ at all; it uses `multiprocessing` Events and shared
arrays held in one `ProcessContext` (`core/runtime.py`), so there are no "slow joiner" races. See
[Supervisor](supervisor.md#the-processcontext).

The ZMQ endpoints are IPC sockets under `/tmp` named after the supervisor's PID; they are written to
`logs/addresses.json` in the session folder so that `scripts/view_live.py` can attach to a running session.

```json title="logs/addresses.json (example)"
{"estimates": "ipc:///tmp/fcz_123456_48809_estimates",
 "scene": "ipc:///tmp/fcz_123456_48809_scene",
 "log": "ipc:///tmp/fcz_123456_48809_log",
 "debug": "ipc:///tmp/fcz_123456_48809_debug"}
```

## Timestamps and clocks

!!! user "In plain words"
    Every row in the data file carries a frame number and one or more timestamps, so any measurement can be traced
    back to the exact camera picture it came from.

- All timestamps use one shared stopwatch on the PC (the "monotonic clock"), which never jumps when the
  computer's date and time change.
- To turn them into a real date and time, add one number stored in `session.json`.

### The identifiers

Counters that number frames, experiment updates, projector flips and video frames. To line up rows from different
tables (for example a fly position with the stimulus that was on screen), you match these numbers.

`frame_id`
:   The camera's frame number. On the Basler it is the **unwrapped GigE BlockID** (see
    [Camera › BlockIdUnwrapper](camera.md#frame-ids-blockidunwrapper)); on the synthetic and replay cameras it counts
    from 0. It is the join key between `tracking`, `tracker_frames`, `experiment`, `experiment_frames`, `render`
    and `video_camera`. Gaps in `frame_id` mean frames lost upstream (in the camera or network), and each gap is an
    `upstream_gap` event.

`seq`
:   The experiment update counter (`experiment`, `experiment_frames`); the renderer logs it as `scene_seq`.

`render_idx`
:   The renderer's flip counter (`render`); the stimulus recorder stores it as its `frame_id` in `video_stimulus`.

`video_index`
:   The frame's position in the mp4 (`video_camera`, `video_stimulus`).

### The timestamp chain

Each stage stamps the time it finished its part of the work on a frame. Together these times show how long it took
from the camera picture to the projector image (the closed-loop latency).

All `*_ns` values except `t_cam_ns` are host `CLOCK_MONOTONIC` nanoseconds (`time.monotonic_ns()`, exported as
`core.runtime.now_ns`), shared by every process on the machine.

| field | clock | set by | meaning |
|---|---|---|---|
| `t_cam_ns` | camera device clock (Basler: `TimeStamp` × 1e9 / tick rate); synthetic: host monotonic; replay: `-1` | camera | start of exposure, in the camera's own clock |
| `t_host_ns` | host monotonic | camera stage | frame written into the ring (frame available on the host) |
| `t_track_ns` | host monotonic | tracker | tracking result ready |
| `t_logic_ns` | host monotonic | experiment | scene computed |
| `t_submit_ns` | host monotonic | renderer | draw calls submitted |
| `t_flip_ns` | host monotonic | renderer | flip complete (with `display.finish_after_flip`, the real vblank) |
| `t_ns` | host monotonic | any | time of an event (`events` table) |

Each stage forwards the timestamps of the frame it acted on, so a single `render` row holds the full chain from
`t_cam_ns` to `t_flip_ns`. That is how `summary.json` computes `frame_to_flip_ms` without joining tables (see
[Performance](performance.md#how-latency-is-decomposed)).

### Camera clock → host clock

The camera has its own clock, which is not the PC's clock. The run measures the difference at the start and at the
end, so camera times can be converted to PC times afterwards.

`t_cam_ns` is in the camera's clock, which has an unknown offset and a small drift (~10 ppm) relative to the host.
On the Basler, the camera stage latches the device timestamp 15 times between two host clock reads at the start and
the end of the run (`BaslerCamera.clock_sync`) and keeps the tightest bracket; the result is
`logs/camera_clock.json`:

```json title="logs/camera_clock.json (shape)"
{"start": {"offset_ns": ..., "rtt_ns": ..., "t_host_ns": ..., "node": "TimestampLatch"},
 "end":   {"offset_ns": ..., "rtt_ns": ..., "t_host_ns": ..., "node": "TimestampLatch"}}
```

`analysis/summary.py` interpolates the offset linearly between the two syncs to report
`exposure_start_to_host_ms` and `fly_state_age_ms`. The round trip is ~1.1 ms on the real rig, so these are
accurate to about ±0.6 ms. Details: [Camera › Camera clock sync](camera.md#camera-clock-sync).

### Wall clock

How to turn a timestamp from the data file into a real date and time of day, for example to match a run to a lab
notebook entry.

The supervisor stores `wall_ns_at_monotonic0 = time.time_ns() - time.monotonic_ns()` in `session.json` at start.
Wall-clock time of any monotonic timestamp:

```python
import json, datetime
s = json.load(open("session.json"))
wall = datetime.datetime.fromtimestamp((s["wall_ns_at_monotonic0"] + t_ns) / 1e9)
```

!!! warning "Never compare `t_cam_ns` with host timestamps directly"
    On the Basler, `t_cam_ns` counts from the camera's power-on. Subtracting it from `t_host_ns` gives a large,
    meaningless number unless you first apply the offset from `camera_clock.json`.

## Coordinate conventions

!!! user "In plain words"
    Experiments think in **millimetres** in the arena, with (0, 0) at the arena centre. The camera thinks in
    **pixels**. Only one piece of code, the calibration, converts between the two, so nobody can mix them up.

| quantity | unit | origin and axes | where |
|---|---|---|---|
| tracker output (`x_px`, `y_px`, `future_*_px`) | camera pixels (full-resolution ROI) | top-left of the 2048² ROI; x right, y down; OpenCV convention: pixel *i* is centred at *i* | `tracking` table |
| experiment input/output (`x_mm`, `y_mm`, scene vertices) | mm, rad, mm/s, s | arena centre (`arena_center_px`); axes **parallel to the camera** (x right, y down in the image) | `Fly`, `Scene` |
| projector pixels | projector px (1280×800) | top-left of the projector frame | `Calibration.proj_to_cam` |

- `Calibration.px_to_mm(p) = (p - arena_center_px) * mm_per_px` and `mm_to_px` is its inverse
  (`src/flyclopszero/calibration/model.py`). The tracker stage applies the same formula to produce the `*_mm`
  columns. `mm_per_px` comes from the **machined rim** (`arena_radius_mm` / `arena_radius_px`), not the coating
  edge (see [Calibration internals](calibration.md)).
- Angles (`angle`, `heading`, `direction`) are in radians in image axes (x right, y down), so a positive angle turns
  clockwise *as seen in the camera image*. `angle` is a body axis in [0, π); `heading` is head-resolved in (−π, π].
- Membership tests ("is the fly on the stimulus?") are computed **from geometry in mm**, never by reading back
  projector pixels.
- The renderer's pixel convention (`(p + 0.5)·s` for scene vertices, `(cam + 0.5)/W` for sampling) is described in
  [Renderer › Pixel convention](renderer.md#pixel-convention).

## Session folder

Each run produces one folder with everything about that run: data, videos, logs and the exact code and settings used.
The table says which program wrote which file, so you know where to look if a file is missing.

Every run writes one folder; the full list of files is in [Data files](../reference/data-files.md). The ones the
runtime pipeline produces:

| file | written by |
|---|---|
| `session.json` | supervisor (config snapshot, git info, calibration summary, `wall_ns_at_monotonic0`, hardware state) |
| `data.h5` | logger ([tables](logger.md#datah5-tables)) |
| `camera.mp4`, `stimulus.mp4` | recorders |
| `experiment_setup.json`, `experiment_result.json` | experiment stage |
| `summary.json` | supervisor, after shutdown (`analysis/summary.py`) |
| `experiment_source/` | supervisor (`experiments/registry.py:snapshot`) |
| `source_diff.patch`, `source_untracked.tar.gz` | supervisor, only when the git tree is dirty (`run/session.py:git_info`) |
| `logs/<stage>.log`, `logs/<stage>.crash` | each stage (`core/runtime.py:init_stage`; `.crash` holds native crash tracebacks from `faulthandler`) |
| `logs/camera_info.json`, `logs/camera_clock.json` | camera stage |
| `logs/ffmpeg_<name>.log` | recorders |
| `logs/addresses.json` | supervisor |
| `data_legacy.h5`, `overlay_x20.mp4` | post-processing (`analysis/export_legacy.py`, `analysis/overlay.py`) |

## Repository layout

Where things live in the code folder. As an operator you mostly need `config.yaml` (rig settings), `experiments/`
(the experiments and their YAML numbers) and `scripts/` (the commands you run).

```text
FlyCLOPS-Zero/
├── config.yaml                 # rig configuration (validated against utils/config_schema.py)
├── run_experiments.sh          # quick start: the run console
├── src/flyclopszero/           # the installable package (editable install)
│   ├── core/                   # runtime.py (ProcessContext, init_stage, FCZ_FAULT), shm.py, bus.py, tables.py
│   ├── camera/                 # base.py (AbstractCamera, make_camera), basler.py, replay.py, synthetic.py
│   ├── behavior/               # tracker.py (FlyTracker, TrackerParams)
│   ├── experiments/            # framework only: base.py, ordering.py, registry.py
│   ├── stimulus/               # geometry.py, scene.py (Scene -> packed float32 triangles), raster.py
│   ├── projection/             # gl_renderer.py (moderngl)
│   ├── calibration/            # model.py (Calibration), store.py (calibration store), procedure.py, rig.py, gui.py, uniformity.py, legacy_method.py
│   ├── run/                    # session.py (supervisor), console.py (run console GUI)
│   ├── datasets/               # schema.py, store.py, form.py, autofill.py
│   ├── sim/                    # experiment simulator: engine.py, flymodel.py, viewer.py, bake.py
│   ├── analysis/               # summary.py, export_legacy.py, overlay.py
│   ├── io/                     # power.py (Kasa plug), led.py (LED panel)
│   └── utils/                  # config_loader.py, config_schema.py, theme.py
├── processes/                  # one module per stage: camera, tracker, experiment, renderer, recorder, logger
├── experiments/                # the experiments themselves: <family>/<name>/experiment.py + <variant>.yaml
│   ├── trail/  strip/  chord/  static/  examples/
├── scripts/                    # entry points: run_experiment.py, calibrate.py, datasets.py, view_live.py,
│                               # simulate_experiment.py, fault_matrix.py, tracker_parity.py, check_arena.py, ...
├── calibrations/               # README only: calibrations live in the calibration store (<rig.state_dir>/calibrations/)
├── assets/                     # apriltag.png, fly_models/
├── data/                       # README only: run data lives in data_dir (/mnt/sda1/FlyCLOPS-data)
├── tests/                      # hardware-free pytest suite
└── docs/                       # this site (mkdocs.yml at the repo root)
```

- **Framework vs experiments.** `src/flyclopszero/experiments/` knows no paradigm; every experiment is written out in
  full under `experiments/`. See [Writing a new experiment](../experiments/writing.md) and
  [Experiment stage](experiment-stage.md).
- **Configuration.** `config.yaml` is the rig; experiment YAML may only hold `experiment:` (and `legacy:`), is deep-merged
  over it, and `--set key.path=value` overrides either. Unknown keys are errors. See
  [Configuration keys](../reference/configuration.md).
- **Calibrations** are rig state, not code: they live in the calibration store `<rig.state_dir>/calibrations/`
  (`/mnt/sda1/FlyCLOPS-rig/calibrations/`, `calibration/store.py`), with a registry and exactly one active entry;
  `rig.calibration: active` in `config.yaml` selects it, and every run copies it into its session folder. Never
  delete one (mark it `rejected`). See [Managing calibrations](../user-guide/calibrations.md).
- **Data** lives under `data_dir` (`/mnt/sda1/FlyCLOPS-data` on the rig, outside the repository; code default
  `data`), or wherever the run console's *Data folder* selector or `--data-dir` points: datasets in
  `<data_dir>/<dataset>/<group>/<run_tag>/`, test runs in `<data_dir>/_unassigned/`. Finished sessions are locked
  (read-only except `metadata.json`).

## See also

- [Supervisor & shutdown](supervisor.md), [Frames & messages](frames-and-messages.md)
- [Performance & latency](performance.md)
- [Data files & tables](../reference/data-files.md), [Events](../reference/events.md), [Configuration keys](../reference/configuration.md)
- API: [core](../reference/api/core.md), [run](../reference/api/run.md), [processes](../reference/api/processes.md)
- [Legacy FlyProjection](../legacy-flyprojection.md): what this architecture replaced
