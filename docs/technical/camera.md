# Camera stage

!!! user "In plain words"
    The camera stage takes every picture the Basler camera makes (about 108 per second, 2048 × 2048 pixels) and
    puts it into shared memory, where the tracker and the video recorder pick it up.

It also:

- notes when pictures went missing on the way from the camera (an *upstream gap*);
- measures how the camera's own clock relates to the PC's clock, so we know exactly when each picture was taken;
- for tests without the rig, can instead play a recorded video or draw fake flies.

!!! tech "Under the hood — at a glance"
    - **Source:** `processes/camera_process.py`, `src/flyclopszero/camera/base.py`
    - **API reference:** [processes](../reference/api/processes.md), [camera](../reference/api/camera.md)
    - **Config sections:** `camera:`, `rig:` — see [Configuration keys](../reference/configuration.md)
    - The sections below give the algorithms, parameters, failure modes and measured numbers.

Source: `processes/camera_process.py`, `src/flyclopszero/camera/base.py`, `basler.py`, `replay.py`,
`synthetic.py`. API: [camera](../reference/api/camera.md).

## Responsibilities

Everything the camera stage does in a run, from opening the camera to closing it.

- Open the configured camera (`camera.type`: `basler` | `synthetic` | `replay`) via `camera.base.make_camera`.
- Write `logs/camera_info.json` (type, shape, fps; Basler adds model, serial, exposure, gain, offset, driver drops).
- Wait for every other stage at the [ready barrier](supervisor.md#the-ready-barrier), then synchronise the camera
  clock.
- For each grab: write the frame and its `frame_id`, `t_cam_ns`, `t_host_ns` into the camera ring
  (`FrameRing.write`, ~0.5 ms for 2048²), release the driver buffer, detect `frame_id` gaps.
- At the end: close the ring stream, synchronise the clock again, write `logs/camera_clock.json`, close the camera.

## Inputs and outputs

What goes into the camera stage and what comes out. It writes no data table of its own; its timing shows up in the tracker and video tables.

| | what |
|---|---|
| in | camera driver (pypylon) / video file / synthetic generator |
| out | camera ring (every frame); `events`: `upstream_gap`, `camera_stopped`; `logs/camera_info.json`, `logs/camera_clock.json`; status line `N frames, upstream gaps G` |

The camera stage writes no table of its own; per-frame camera timing is in `tracker_frames` (frames the tracker
processed) and `video_camera` (every recorded frame). See [Logger](logger.md#datah5-tables).

## Camera sources

The camera stage can read from the real Basler camera, from a recorded video (replay) or from a generator of fake flies (synthetic). Replay and synthetic let you test experiments without the rig.

All implement `AbstractCamera` (`open`, `grab(timeout_s) -> Grab | None`, `release`, `close`, `info`).
`Grab` = `frame` (H×W uint8, possibly a view valid until the next grab), `frame_id`, `t_cam_ns` (−1 if none).
`grab` returns `None` on timeout (the stage logs `grab timeout` and continues) and raises `StopIteration` at the end
of a stream (the stage sets `stop`).

=== "Basler (`basler.py`)"

    - Selects the device by `camera.serial`, else `camera.index`.
    - Sets `ExposureAuto=Off`, `ExposureTime=camera.exposure_us`, `GainAuto=Off`, `Gain=camera.gain`,
      `PixelFormat=camera.pixel_format` (default `Mono8`); resets offsets, sets `Width`/`Height`, then
      `OffsetX`/`OffsetY` (the **ROI**).
    - `camera.fps > 0` enables `AcquisitionFrameRate`; `0` = free run (~108 fps at ~9 ms exposure).
    - Reads `GevTimestampTickFrequency` (default 1 GHz) and `ResultingFrameRate` (stored as the camera's fps, used
      by the recorder for the container rate).
    - `MaxNumBuffer = camera.driver_buffers` (32), then `StartGrabbing(GrabStrategy_OneByOne)`: every frame is
      delivered in order, none overwritten in the driver.
    - `grab` uses `RetrieveResult(..., TimeoutHandling_Return)` and the **zero-copy context manager** of pypylon ≥ 2
      (`GetArrayZeroCopy()` entered, exited in `release()`), so the only copy is the one into the ring.
    - A failed grab (`GrabSucceeded()` false) is logged `grab failed: …` and returns `None`; a `pylon.RuntimeException`
      (camera unplugged) becomes `RuntimeError("camera grab failed: …")`, which fails the stage.
    - Also used by the calibration wizard: `snapshot`, `set_exposure`, `sensor_size`, `roi`, `set_roi`.

=== "Synthetic (`synthetic.py`)"

    Dark ellipses ("flies") random-walking on a bright disc, deterministic (`camera.seed`), with ground truth in
    `.truth`. Keys: `n_flies` (4), `speed_px_s` (150), `fly_length_px` (30), `noise` (4 grey levels),
    `arena_center_px`, `arena_radius_px` (default 0.45 × size), `realtime` (true: paced at `fps`/`nominal_fps`).
    `frame_id` counts from 0; `t_cam_ns` is host `CLOCK_MONOTONIC` at grab, so latency figures still work (there is
    no camera clock to sync). Hardware setup (backlight, LED) is skipped for every non-Basler camera.

    ```bash
    python scripts/run_experiment.py strip/gradient_motion --camera synthetic --headless --duration 30
    ```

=== "Replay (`replay.py`)"

    Plays a video file through OpenCV as if it were the camera (`--replay path/to/camera.mp4` sets
    `camera.type=replay` and `camera.path`). Converts to grey, resizes to the ROI shape if needed, paces at `fps` or
    `nominal_fps` when `realtime` (default true; a decoder that falls > 0.5 s behind resets the pace instead of
    accumulating debt). `loop` (default true) restarts at `start_frame`; with `loop: false` the end of the file
    stops the run. `t_cam_ns = -1`, so latency is measured from `t_host_ns`.

    ```bash
    python scripts/run_experiment.py trail/closed_loop_trail --replay /path/to/camera.mp4 --preview
    ```

## Frame ids: `BlockIdUnwrapper`

Every camera picture gets a number, `frame_id`, that links all data tables together. The camera's own counter starts again from 1 after 65535 pictures (about every 10 minutes), so the software turns it into a number that only ever increases.

The GigE Vision BlockID is **16-bit**: 1 … 65535, then 1 again (0 is reserved). At 108 fps it wraps after
**10.1 minutes**, which was seen on the real rig on 2026-11-28. Because every table joins on `frame_id`, a 16-min
run would have had duplicate keys.

`BlockIdUnwrapper` (in `basler.py`) turns the raw id into a monotonic one, working in deltas from the previous raw id:

| raw step | interpretation | delta |
|---|---|---|
| `raw > prev` | normal (gaps included) | `raw − prev` |
| `prev` in the top 4096 ids and `raw` in the bottom 4096 | 16-bit wrap (may lose up to 4096 frames, ~38 s) | `(65535 − prev) + raw` (a camera that emits 0 gives +1 per step: 65535 → 0 → 1) |
| any other step back | acquisition restarted or duplicate | `+1`, counted in `restarts` |

Ids never repeat or go backwards. 64-bit extended ids pass through unchanged. `frame_id` on the Basler is therefore
not 0-based: it starts at the first BlockID seen.

## Upstream gaps

Sometimes a picture is lost between the camera and the PC. These losses are counted and logged, never hidden, so you can check afterwards whether a run had any.

When `frame_id > last_id + 1`, the frames in between never reached the host (lost in the camera or the 5GigE link).
For every gap the stage:

- adds the count to `gaps` (status line, `camera_stopped` event);
- sends an `upstream_gap` event with `data = {"after": last_id, "before": frame_id, "missing": n, "dt_ms": Δt_cam}`;
- logs a warning for the first 20 gaps and then every 100th (`upstream gap #k: n frames missing before frame F (x ms)`).

Real rig: one 10-frame (100 ms) gap in 11 min, coinciding with other CPU load; the 2026-11-27 measurement table
shows 0 gaps at 108.2 fps. The Basler class also keeps its own `dropped` count (logged at close and in
`camera_info.json` as `camera_dropped`).

## Camera clock sync

Measures the difference between the camera's clock and the PC's clock at the start and end of the run. This is what lets the analysis say exactly when each picture was exposed.

`BaslerCamera.clock_sync(n=15)` executes the camera's `TimestampLatch` command (falls back to
`GevTimestampControlLatch`) `n` times, each between two host `time.monotonic_ns()` reads, and keeps the tightest
bracket:

- `offset_ns = (t_a + t_b)/2 − camera_ns` (host − camera);
- `rtt_ns = t_b − t_a` (the error is within ±rtt/2);
- `t_host_ns`, `node` (which command worked).

It runs once after the ready barrier (`start`) and once in `finally` (`end`), and both go to `logs/camera_clock.json`.
`analysis/summary.py` interpolates the offset between them (drift ~10 ppm) to put `t_cam_ns` on the host clock. Real
rig: round trip ~1.1 ms. With that, **exposure start → frame on host = 18.2 ms p50 (18.4 p99)**: 8.7 ms exposure +
~9.5 ms sensor readout and 5GigE transfer. Synthetic and replay cameras have no `clock_sync`, so no
`camera_clock.json` is written and these summary fields are absent.

## Exposure and ROI

How long each picture is exposed and which part of the sensor is used (the ROI, region of interest). Both come from the active calibration; a run refuses to start if the ROI does not match it, because every mm measurement depends on it.

| key | default (`config.yaml`) | meaning |
|---|---|---|
| `camera.exposure_us` | from the calibration in use (e.g. 8091) | **experiment** exposure (IR backlight), measured by the wizard and recorded in the calibration; `config.yaml`'s value is only a fallback for a file that does not record it |
| `camera.ir_target_level` | 143 | wizard: arena median grey level the experiment exposure aims for |
| `camera.max_exposure_us` | 9200 | wizard cap, keeps ~108 fps |
| `camera.width`, `camera.height` | 2048, 2048 (from the calibration in use) | ROI size |
| `camera.offset_x`, `camera.offset_y` | from the calibration in use (e.g. 260, 8) | ROI position on the 2472 × 2064 sensor; **must match the calibration** (taken from it when it records it) |
| `camera.gain` | 0.0 | analogue gain |
| `camera.fps` | 0 | 0 = free run; > 0 caps the rate |
| `camera.nominal_fps` | 100 | container rate fallback when the device rate is unknown |
| `camera.driver_buffers` | 32 | pylon `MaxNumBuffer` |
| `camera.ring_slots` | 128 | camera ring depth (128 × 4 MB = 512 MB) |
| `camera.pixel_format` | `Mono8` | |
| `camera.serial` / `camera.index` | null / 0 | device selection |

There are two exposures (as in legacy): the experiment exposure above, and a calibration exposure used only by the
wizard for projector measurements. See [Calibration internals](calibration.md).

**ROI check.** `prepare_run` calls `Calibration.check_camera_roi(cfg["camera"])` for Basler runs and refuses to
start if the ROI differs from the one the calibration was made with, because every pixel → mm conversion depends on
it.

- **Where the ROI comes from:** since 2026-11-30 the wizard stores the ROI and experiment exposure **with the
  calibration** in the calibration store, and `load_rig_config` (`calibration/store.py: apply_to_config`) puts them
  into `cfg["camera"]` for every run. `config.yaml` is not edited.
- **When the check can fail:** only with a `--set camera.offset_…` override, or a calibration file that does not
  record its ROI (then `config.yaml`'s values are used).
- **Files outside the store** get their ROI and exposure from their own attributes.

See [Calibration internals → Saving, activation and storage](calibration.md#saving-activation-and-storage).

Full key list: [Configuration › camera](../reference/configuration.md).

## Failure modes

What you see when the camera stage has a problem, and what to do about it.

| symptom | log / event | cause, what to do |
|---|---|---|
| run fails at start: `No Basler cameras detected` / `Camera serial … not found` | `logs/camera.log` | camera off, cable, another program (pylon Viewer, wizard) holds it |
| ROI refused before start | terminal: `camera ROI offset (x, y) != calibration offset (x, y); …` or `camera size … != calibration camera size …` (full message below) | a `--set camera.offset_…` override, or a calibration file without a recorded ROI whose `config.yaml` fallback differs; drop the override / fix `config.yaml`, or recalibrate |
| `grab timeout` warnings | `logs/camera.log` | no trigger / camera stalled; repeated timeouts with no frames means the tracker never initialises |
| `upstream_gap` events | `events`, `logs/camera.log` | network or CPU load; check other load on the PC |
| `camera grab failed: …` | stage exits 1 → run `failed` | camera disconnected mid-run |
| `not all stages became ready; aborting` | `logs/camera.log` | another stage failed to start; see its log |

The full ROI message: `camera ROI offset (x, y) != calibration offset (x, y); for a calibration in the store the ROI
comes from it (check --set camera.offset_*); for a file outside the store fix config.yaml camera.offset_x/offset_y;
or recalibrate`.

## Measured numbers (real rig)

Numbers measured on the real rig, to compare a new run against.

| metric | value |
|---|---|
| frame rate | 108.2 fps, 0 upstream gaps (2026-11-27) |
| exposure start → frame on host | 18.2 ms p50, 18.4 ms p99 (±0.6 ms clock-sync error) |
| clock sync round trip / drift | ~1.1 ms / ~10 ppm |
| ring write (2048²) | ~0.5 ms |

## See also

- [Frames & messages](frames-and-messages.md), [Tracker](tracker.md), [Recorder](recorder.md)
- [Performance & latency](performance.md)
- [Calibration internals](calibration.md) (ROI and exposures), [Focus, live view & arena check](../user-guide/focus-live-view.md)
- [Configuration keys](../reference/configuration.md), [Events](../reference/events.md)
- API: [camera](../reference/api/camera.md)
