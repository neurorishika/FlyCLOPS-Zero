# Performance & latency

!!! user "In plain words"
    *Latency* is the delay between a fly moving and the fly seeing the projector react. On this rig it is about
    **87 milliseconds** (78–94 ms), from the moment the camera starts taking a picture to the moment the new image is
    lit in the arena (measured 2026-12-01). About 35 ms of that is the software. The other ~49 ms is the display
    chain after the software hands over the frame. That part is **constant** (within ±0.3 ms), not random.

After every run, FlyCLOPS-Zero writes `summary.json` with the measured delays and a count of anything lost
(camera frames, video frames, projector refreshes, data rows). If those counts are zero and the delays look
like the table below, the run was technically clean.

## Measured numbers (real rig)

The reference values for a healthy run on this rig. If your `summary.json` looks like this, the system performed as designed.

| metric | value | notes |
|---|---|---|
| camera | 108.2 fps, 0 upstream gaps | 2026-11-27 |
| tracking | 0 frames skipped, 5.0 ms p50 | |
| **frame available → vblank** | **16.4 ms p50, 20.8 p95, 22.2 p99**; 0–1 missed vblanks/min | 2026-11-28, empty arena, 2 × 60 s, `glFinish` after flip |
| exposure start → frame on host | **18.2 ms p50** (18.4 p99) | camera `TimestampLatch` clock sync, ±0.6 ms |
| exposure start → flip | ≈ 35 ms | sum of the two rows above |
| **flip (vblank) → light in the arena** | **48.2 ms**, sd 0.24 ms (white); red +1.8, blue +3.0 ms | 2026-12-01, `scripts/projector_latency.py`; every refresh shown once, at a fixed lag |
| **exposure start → light in the arena** | **87 ms p50** (78.6–93.7 p5–p95) | 2026-12-01, `diagnostics/latency_flash`, real pipeline |
| display | 0 missed vblanks (idle machine) | |
| missed vblanks under background load | ~0.05–0.15 % (≈ 1 per 1–2 min) | |
| camera.mp4 | every frame at full resolution, 0 lost | |
| memory | flat: 10-min soak, 64,914 frames, 0 lost | |
| all 28 legacy-equivalent experiments, `--fit-duration 30` | exit 0, 0 frames lost, 10.1–10.6 ms p50 / ≤ 22 ms p99, all segments shown | frame → flip; if measured before 2026-11-28 this is to the swap submit (see the warning below) |
| legacy replay, 108 fps, small debug image (2026-11-28, 2 runs) | skipped 1 % (was 10 %), frame → tracked p95 10.5 ms (was 19.8), frame → flip p50/p95/p99 13.9/18.5/21.8 ms (was 15.6/29.8/33.8) | |

Comparison: the first FlyCLOPS-Zero port reached 5–40 s latency and growing (unbounded queues). Legacy ran a ~50 ms
loop (20 fps); its latency was never measured.

!!! warning "Numbers before 2026-11-28"
    Until 2026-11-28 the frame → flip figure read 10.4 / 16 ms. That was measured to the swap **submit**: without
    `glFinish` the flip call returns ~4.7 ms before the vblank. Compare only numbers measured the same way
    (`display.finish_after_flip: true`, the default now).

### Photon latency: how it was measured

During experiments the camera is IR-filtered and cannot see the stimulus. For this test, the camera and projector
filters were turned to the polarisers and the IR backlight switched off, so the camera films the projected light.

- **Projector test** (`python scripts/projector_latency.py`, ~2 min): full-screen black ↔ colour changes with random
  holds, filmed by a 32-row camera strip at 1250 frames/s. Result: the new picture appears **48 ms after the
  vblank, every time** (spread ±0.3 ms; 0 of 4523 refreshes late or early). About one refresh of this is the projector
  and cable. About two refreshes are the desktop compositor, because the stimulus window is an ordinary window. A
  true fullscreen window was tried: it is sometimes one refresh faster and sometimes not (50/50), which is worse for
  experiments than a constant delay. So the renderer stays windowed (`display.fullscreen: false`).
- **Colours inside a refresh:** the projector (DLP) shows green, red and blue one after another, 4 times per
  refresh. Red arrives ~1.8 ms and blue ~3 ms later than green or white. Intermediate drive levels are made of short
  light bursts within the refresh.
- **End to end** (`diagnostics/latency_flash`, see [Static & example](../experiments/static.md#latency-flash)): the
  whole pipeline, from the camera frame that triggered a change to the light changing: **87 ms** median. The
  78–94 ms range is mostly the wait for the next projector refresh (one refresh = 16.7 ms).

## How latency is decomposed

The delay from fly to projector is the sum of a few steps (camera, tracking, experiment, display). This breaks it down so you can see which step is slow.

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}}}%%
flowchart TB
    A["exposure start<br/>t_cam_ns"] -->|"~8.7 ms exposure<br/>+ ~9.5 ms readout & 5GigE"| B["frame on host<br/>t_host_ns"]
    B -->|"ring pick-up 0.18 ms<br/>+ tracking ~5 ms"| C["tracked<br/>t_track_ns"]
    C -->|"ZMQ + update()"| D["scene ready<br/>t_logic_ns"]
    D -->|"wait for late latch<br/>+ render < 1 ms<br/>+ wait for vblank"| E["vblank<br/>t_flip_ns"]
    E -->|"projector<br/>(unmeasured)"| F["light"]
```

| segment | from → to | `summary.json` field | real rig |
|---|---|---|---|
| capture | exposure start → frame on host | `exposure_start_to_host_ms` | 18.2 ms p50 |
| tracking | frame on host → tracked | `tracking_ms` | ~5 ms |
| fly-state age | exposure start → experiment update | `fly_state_age_ms` | (≈ capture + tracking) |
| render | scene ready → vblank | `logic_to_flip_ms` | |
| **host pipeline** | frame on host → vblank | `frame_to_flip_ms` | 16.4 ms p50 |

Every `render` row carries the whole chain (`t_cam_ns`, `t_host_ns`, `t_track_ns`, `t_logic_ns`, `t_submit_ns`,
`t_flip_ns`) of the scene it showed, so these are computed per flip, without joins. `exposure_start_to_host_ms` and
`fly_state_age_ms` need the camera-clock offset from `logs/camera_clock.json` (Basler only; see
[Camera › clock sync](camera.md#camera-clock-sync)).

The floor of the host pipeline is set by the display: a scene can only be shown at the next vblank (period 16.72 ms
at 59.81 Hz), and late latching (`display.late_latch_ms`, 5 ms) decides how close to that vblank the newest scene is
taken. A scene computed just after a latch waits almost a whole period; one computed just before waits ~5 ms. So
`frame_to_flip_ms` spreads over roughly one refresh period, which is why p50 and p99 differ by ~6 ms.

### Late-latch trade-off (real rig)

The renderer waits until just before each projector refresh to pick up the newest stimulus. Waiting longer means less delay but more refreshes missed; 5 ms is the chosen balance.

| `display.late_latch_ms` | frame → vblank p50 | missed vblanks |
|---|---|---|
| **5 (kept)** | 16.4 ms | 0–1 / min |
| 3 | 14.5 ms | 1–5 / min |
| 2 | 13.5 ms | 6–7 / min |

Less margin means more renders that miss their vblank under load. See [Renderer › timing loop](renderer.md#timing-loop).

## Reading `summary.json`

`summary.json` is the run's health report, written and printed at the end of every run. This table explains each field and what a good value is.

Written by `analysis/summary.py:summarize_session` after shutdown (also printed at the end of every run). Latency
fields are dicts of `p50`, `p95`, `p99`, `max` in milliseconds (NaN values excluded; `{}` if no data).

| field | computed from | meaning / good value |
|---|---|---|
| `rows` | `data.h5` | rows per table (tables starting with `_` excluded) |
| `rows_rejected` | `_rejected` | rows with values that did not fit their table, per table; should be absent ([Logger](logger.md#rows-are-never-dropped-_rejected)) |
| `data_h5_repaired` | `repair_h5` | present only if `h5clear -s` had to repair the file |
| `tracking_ms` | `tracker_frames`: `t_track_ns − t_host_ns` | frame available → tracked; real rig p50 ~5 ms |
| `tracker_frames` | `tracker_frames` | frames the tracker processed |
| `tracker_skipped` | last `skipped_total` | frames the tracker skipped to stay on the newest; 0 on the real rig |
| `camera_fps` | `1e9 / median(diff(t_cam_ns))` | device frame rate; ~108 on the Basler (synthetic: 100) |
| `exposure_start_to_host_ms` | `t_host_ns − (t_cam_ns + offset)` | Basler only; ~18.2 ms |
| `camera_clock` | `camera_clock.json` | `rtt_us` (start, end; ~1100), `drift_ppm` (~10) |
| `fly_state_age_ms` | `experiment_frames`: `t_logic_ns − (t_cam_ns + offset)` | how old fly positions were when the experiment acted on them |
| `frame_to_flip_ms` | `render`: `t_flip_ns − t_host_ns` (started rows) | **the** host latency; 16.4 ms p50 |
| `logic_to_flip_ms` | `render`: `t_flip_ns − t_logic_ns` | scene ready → vblank |
| `flip_interval_ms` | `diff(render.t_flip_ns)` | should sit at 16.7 ms (59.81 Hz) |
| `missed_vblanks` | intervals > 1.5 × median | 0–1 per min under load, 0 idle |
| `render_frames` | `render` | flips |
| `camera_video_frames`, `stimulus_video_frames` | `video_*` | frames in each mp4 |
| `camera_video_missing_ids` | `video_camera.frame_id` | ids missing between first and last recorded frame (upstream gaps + recorder losses); 0 |
| `events` | `events` | every event as `source:event data` (the printed summary shows the last 8) |
| `log_rows_dropped` | `logs/*.log` lines `log rows dropped: N` | rows a stage could not queue, per stage; `{}` |

Real output (synthetic camera, headless, `--fit-duration 8`, 2026-11-30; not real-rig numbers):

```json title="summary.json (excerpt)"
{
  "rows": {"events": 21, "experiment": 2448, "experiment_frames": 816, "render": 470,
           "tracker_frames": 816, "tracking": 2406, "video_camera": 852, "video_stimulus": 470},
  "tracking_ms": {"p50": 7.95, "p95": 18.43, "p99": 21.63, "max": 29.32},
  "tracker_frames": 816,
  "tracker_skipped": 35,
  "camera_fps": 100.005,
  "frame_to_flip_ms": {"p50": 15.07, "p95": 27.44, "p99": 42.54, "max": 77.70},
  "logic_to_flip_ms": {"p50": 5.24, "p95": 10.27, "p99": 13.72, "max": 22.04},
  "flip_interval_ms": {"p50": 17.19, "p95": 17.83, "p99": 20.00, "max": 25.77},
  "missed_vblanks": 0,
  "render_frames": 470,
  "camera_video_frames": 852,
  "camera_video_missing_ids": 0,
  "stimulus_video_frames": 470,
  "events": ["...", "camera:camera_stopped frames=852 gaps=0", "..."],
  "log_rows_dropped": {}
}
```

The synthetic camera draws its frames on the CPU and the headless renderer is paced by a sleep, not a vblank, so its
latency and skip counts are worse and noisier than the real rig's. Use it to check that nothing is lost, not to
measure latency.

For dataset runs, a subset (`camera_fps`, `tracker_frames`, `tracker_skipped`, `missed_vblanks`, `render_frames`,
`camera_video_missing_ids`, `frame_to_flip_ms`) is copied into `metadata.json` → `run.summary`.

### Checklist for a clean run

Tick these after a run; if all hold, nothing was lost and timing was normal.

- [ ] `camera_video_missing_ids == 0` and no `upstream_gap` events
- [ ] `recording_done` events say `lost=0` for both recorders
- [ ] `tracker_skipped` small (0 on the real rig)
- [ ] `missed_vblanks` ≈ 0 (≤ ~1 per minute)
- [ ] `frame_to_flip_ms.p50` ≈ 16 ms, `p99` ≤ ~22 ms
- [ ] `log_rows_dropped == {}`, no `rows_rejected`, no `scene_stale` events

## Real-time scheduling

The time-critical programs (tracker, renderer) are given their own CPU cores and top priority, so other software on the PC cannot slow the stimulus down. This is set once in `config.yaml`; you normally do not touch it.

`realtime:` in `config.yaml`, applied per stage by `init_stage` ([Supervisor](supervisor.md#per-stage-plumbing-init_stage)):

| key | example | effect |
|---|---|---|
| `realtime.cpu_affinity` | `{tracker: [12, 13], renderer: [14, 15], ...}` | `os.sched_setaffinity` for that stage |
| `realtime.nice` | `{tracker: -5}` | `os.nice` (negative values need privileges; refused with an info log) |
| `realtime.sched_fifo` | `{tracker: 50, renderer: 50}` | `os.sched_setscheduler(0, SCHED_FIFO, prio)` on the stage process; threads it starts later (ZMQ I/O, GL driver) **inherit** FIFO. OpenCV is set single-threaded (`cv2.setNumThreads(1)`). Needs `ulimit -r` ≥ priority |

**Current `config.yaml` (rig PC, i9-14900K: CPUs 0–15 = 8 P-cores with HT pairs, 16–31 = 16 E-cores):**

```yaml title="config.yaml (excerpt)"
realtime:
  cpu_affinity:
    tracker: [12, 13]          # one whole P-core
    renderer: [14, 15]         # one whole P-core
    experiment: [16, 17, 18, 19]
    camera: [20, 21, 22, 23]
    recorder_camera: [24, 25, 26, 27, 28, 29, 30, 31]
    recorder_stimulus: [24, 25, 26, 27, 28, 29, 30, 31]
    logger: [16, 17, 18, 19, 20, 21, 22, 23]
  nice: {}
  sched_fifo: {tracker: 50, renderer: 50}
```

The desktop (gnome-shell and its apps) is restricted to CPUs 0–15, so the tracker and renderer pre-empt desktop work on
their 4 CPUs only while a run is active; nothing is reserved otherwise. **On another machine, remove or edit this block.**

Findings (`src/flyclopszero/core/runtime.py:init_stage` comments and `config.yaml`):

- **Replay A/B 2026-11-30**, frame → flip p50/p95 with 14 CPU + memory hogs on CPUs 0–15: default scheduling
  139/301 ms and 102 missed vblanks; this layout **24/36 ms, 0–1 missed**. Idle machine: 13.9/23.9 ms.
- With FIFO on the **main thread only**, the ZMQ I/O thread queued behind desktop load and the tracker → experiment hop
  reached p95 86–121 ms; hence FIFO now covers the whole stage.
- **2026-11-28:** pinning a stage to **one** CPU with a FIFO main thread starved that stage's own ZMQ I/O thread
  (track → logic p99 1.2 s). The code therefore refuses FIFO for a stage pinned to a single CPU
  (`SCHED_FIFO not applied: … pinned to a single CPU … (priority inversion with its helper threads)`); each FIFO stage
  needs ≥ 2 CPUs.
- OpenCV single-threaded vs its pool: no speed difference measured (5.3 ms tracking either way).

!!! tech "Checking it took effect"
    Each stage log says what it applied: `pinned to CPUs [12, 13]` and
    `SCHED_FIFO priority 50 (stage threads; OpenCV single-threaded)` in `logs/tracker.log` / `logs/renderer.log`.
    `SCHED_FIFO 50 not applied: …` means the real-time limit is too low (`ulimit -r`).

## Background load

Other busy programs on the rig PC can cause occasional missed projector refreshes. Close heavy programs before a production run.

The residual missed vblanks (≈ 1 per 1–2 min) coincide with other CPU load. The likely cause on the rig PC: VS Code
unittest-discovery processes using ~60 % CPU each. Close VS Code (or kill those processes) on the rig PC before
production runs. The one 10-frame upstream gap seen in 11 min also coincided with other load.

```bash
top -o %CPU          # look for anything busy besides the run's stages before a run
```

## Reporting a hot-path change

For developers: how to prove that a code change did not make the live loop slower or lose frames.

Any change to the camera, tracker, experiment or renderer path, the rings or the bus must report **before/after**
numbers from `summary.json` (project rule). A reproducible procedure:

1. Pick a fixed workload. Best: a **replay** of a recorded real-rig `camera.mp4` at its real rate, which exercises
   real tracking without hardware. On the rig, also an empty-arena real run.

    ```bash
    python scripts/run_experiment.py trail/closed_loop_trail --replay /path/to/camera.mp4 --preview \
        --duration 60 --name before
    ```

2. Run it **twice** before and twice after the change, on a quiet machine (same load, nothing else running).
3. From each `summary.json`, report: `frame_to_flip_ms` (p50/p95/p99), `tracking_ms` (p50/p95), `tracker_skipped`,
   `missed_vblanks` (per minute), `camera_video_missing_ids`, `recording_done` lost counts, `log_rows_dropped`.
   Basler runs also: `exposure_start_to_host_ms`, `fly_state_age_ms`.
4. For tracker changes, also run `scripts/tracker_parity.py` on the legacy session before/after
   ([Tracker › parity](tracker.md#tracker-parity)).
5. Run `python -m pytest -q tests` and, for supervisor or stage-lifecycle changes, `scripts/fault_matrix.py`
   ([Testing](testing.md)).

Example of a report (the `POLL_S` change, 2026-11-28, legacy replay at 108 fps, 2 runs each):

| | before (500 µs) | after (100 µs) |
|---|---|---|
| ring pick-up p50 / p95 | 0.39 / 0.65 ms | 0.18 / 0.27 ms |
| frame → flip p50 | 12.0–12.2 ms | 11.8–11.9 ms |
| frame → flip p95 | 16.2–16.3 ms | 15.9–16.2 ms |
| skipped frames | 25–26 | 25–26 |
| missed vblanks | unchanged | unchanged |

## See also

- [Architecture › timestamps and clocks](architecture.md#timestamps-and-clocks)
- [Camera](camera.md), [Tracker](tracker.md), [Renderer](renderer.md), [Recorder](recorder.md), [Logger](logger.md)
- [Testing & fault matrix](testing.md)
- [Data files](../reference/data-files.md), [Configuration keys](../reference/configuration.md) (`display.*`, `realtime.*`)
- API: [analysis](../reference/api/analysis.md)
