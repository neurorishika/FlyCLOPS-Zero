# Architecture

Human version: [docs/technical/architecture.md](../technical/architecture.md) and the per-stage pages next to it.
Measured numbers: [performance.md](performance.md).

```
camera ──shm ring (every frame)──► tracker ──ZMQ latest──► experiment ──ZMQ latest (scene)──► renderer ──► projector
   │                                  │ rows                    │ rows                            │ rows, 512² thumbnails (shm ring)
   └──► recorder_camera (every frame, NVENC)          logger (PUSH/PULL → data.h5)   recorder_stimulus ◄┘
```

Frames go through `core/shm.py` and small messages through `core/bus.py`.

## Supervisor (`run/session.py`)

`prepare_run` → `RunSession.start / poll / finish / postprocess`. `scripts/run_experiment.py` drives it from the
terminal or from the run console. It:

- spawns one process per stage;
- coordinates them with multiprocessing Events (ready barrier, stop, logger drain) and heartbeats;
- switches the IR backlight (Kasa plug) and LED panel;
- shuts down in order (Ctrl+C, SIGTERM and SIGHUP all take this path; after SIGHUP its messages go to
  `logs/supervisor.log`);
- if the supervisor itself dies (SIGKILL, crash), each stage's parent watch stops it and the logger closes `data.h5`
  after a 10 s grace, so nothing is orphaned and the camera ring leaves `/dev/shm`;
- at shutdown, a stage that still sends heartbeats gets its full join timeout (recorders: 300/120 s), and one with no
  heartbeat for 15 s (`SHUTDOWN_STALL_S`) is terminated, then killed. Exit codes are re-checked after the joins, so a
  stage that raised always fails the run, even if it was still cleaning up when shutdown began;
- refuses to start a stage that loaded a different calibration file than the supervisor (`load_run_calibration`,
  sha1 check);
- prints a latency/drop summary.

**Fault matrix** (`scripts/fault_matrix.py`, ~6 min, synthetic): each stage × {exception in loop, SIGSTOP, SIGKILL}
mid-run (`FCZ_FAULT=<stage>:<raise|stop|kill>:<s>`, `core/runtime.py`). Each cell must end failed, name the stage,
leave no process or `/dev/shm` ring, and leave `data.h5` and both mp4s readable. 21/21 clean (2026-11-30). Before
that: a stopped or killed camera kept its recorder alive forever (it waited for a stream close that never came) and
orphaned it with ffmpeg after the supervisor died; an exception in tracker, renderer, recorders or logger ended the
run as exit 0.

## Frames: `core/shm.py`, `FrameRing`

- A fixed-size shared-memory ring (default 128 × 4 MB). Each slot has a seqlock carrying `frame_id`, `t_cam_ns` and
  `t_host_ns`.
- `LatestReader` (control path) always takes the newest frame and counts the frames it skips. It polls every 100 µs
  (`POLL_S`): pick-up delay p50/p95 0.18/0.27 ms, vs 0.39/0.65 ms at 500 µs. Legacy replay at 108 fps, quiet
  machine, 2 runs each: frame → flip p50 12.0–12.2 → 11.8–11.9 ms, p95 16.2–16.3 → 15.9–16.2 ms; skipped frames
  (25–26) and missed vblanks unchanged.
- `SequentialReader` (recorders) takes every frame and counts any lost to overwrite.
- Memory is bounded by construction. This is what fixed the old "memory overflow".

## Messages: `core/bus.py`

- *Latest* channels are PUB/SUB with `CONFLATE`. Every sockopt is set **before** connect, and messages are
  **single-part** (CONFLATE breaks multipart messages; this was tested).
- *Stream* channels are PUSH/PULL and carry log rows; the sender never blocks.

## Stages (`processes/`)

### `camera_process`

- `camera/basler.py`: `GrabStrategy_OneByOne` with a zero-copy context manager (pypylon ≥2). Keeps the device
  timestamp and BlockID, and counts gaps.
- **`frame_id` is the unwrapped BlockID** (`BlockIdUnwrapper`). The GigE BlockID is 16-bit and wrapped 65535 → 1
  after 10.1 min on the real rig (2026-11-28), which would have duplicated the join key of every table in a 16-min
  run. It also handles a camera that emits 0, and acquisition restarts (ids never repeat).
- Each gap is an `upstream_gap` event (`after`, `before`, `missing`, `dt_ms`). Real rig: one 10-frame (100 ms) gap
  in 11 min, coinciding with other CPU load.
- Camera clock sync: `TimestampLatch` at start and end → `logs/camera_clock.json` (round trip ~1.1 ms, drift
  ~10 ppm). The summary then reports **exposure start → frame on host: 18.2 ms** (8.7 ms exposure + ~9.5 ms readout
  and 5GigE transfer).
- Also `camera/replay.py` and `camera/synthetic.py`.

### `tracker_process` (`behavior/tracker.py`)

- Detection is the legacy algorithm: uint8 running-max background, threshold, open/close, contours, `fitEllipse`.
- Restricted to the arena ROI and mask; 4–5 ms per 2048² frame.
- A Kalman filter per fly with a white-noise-acceleration model and real dt (camera clock), plus Hungarian
  assignment.
- Head/tail are resolved from motion. Misses are flagged rather than given stale values.
- Re-acquisition of lost tracks (`reacquire_*`): see [legacy-parity.md](legacy-parity.md).
- Outputs: `x/y_px`, `x/y_mm`, speeds in px/s and mm/s, `future_*`.
- Live-view debug image every `debug_every` frames, built at `debug_size` (1024 px): 2.1 ms. At full 2048² it cost
  ~18 ms per image and caused ~10 % skipped frames.

### `experiment_process`

- Loads the experiment through `experiments/registry.py` and calls `update(t, flies) -> Scene`. Passes run metadata
  and the balancing history in `ExperimentContext`, and writes `experiment_result.json`.
- Runs on every tracking result, with a ≥60 Hz fallback timer, so the stimulus never freezes.
- `experiment_frames` rows carry `t_cam_ns`/`t_host_ns` of the frame used. The summary reports `fly_state_age_ms`:
  the age of the fly positions (since exposure start) when the experiment acted on them.
- Scenes are small: at most 163 kB (closed-loop trail, thick variant), packed in ≤ 0.12 ms.
- The clock starts when tracking initialises. With `n_targets: 0` it waits for an empty arena.
- If tracking has not initialised after `experiment.init_timeout_s` (default 300 s; 0 = wait forever), the run ends
  as **failed** (`init_timeout`, "k of n flies detected"). Before this, a wrong fly count waited forever.
- The lasso kernel (numba) is warmed up in `TrailTask.__init__`, before ready. Its first call costs ~0.1 s even from
  the cache, and used to land on the first engagement.
- Log rows a stage could not queue are counted per topic, logged at exit and listed in
  `summary.json: log_rows_dropped`.

### `renderer_process` (`projection/gl_renderer.py`, moderngl)

1. Scene triangles are drawn into an MSAA camera-space canvas.
2. A full-screen shader samples the canvas through the `proj_to_cam` map texture, applying the arena mask and gain
   (flat-field: [uniformity.md](uniformity.md)).
3. A 512² thumbnail is written to the stimulus ring.

- Late-latching (`display.late_latch_ms`), vsync, and `__GL_SYNC_DISPLAY_DEVICE=DP-1`.
- Stale-scene watchdog: no new scene for `display.stale_scene_ms` (250) → `scene_stale` event, render rows flagged
  `stale`, and the last scene kept (`stale_scene_policy: freeze`) or the projector blanked (`blank`). Then
  `scene_fresh` when scenes resume.
- `display.finish_after_flip` (on): `glFinish` after the swap, so `t_flip` is the real vblank. Without it, flip
  "returned" 0.03 ms after submit; the vblank comes 4.74 ms later (p5–p99 4.47–5.19). The latency figures before
  2026-11-28 were therefore ~4.5 ms too low.
- Late-latch trade-off measured on the real rig: 5 ms → p50 16.4 ms, 0–1 missed vblanks/min; 3 ms → 14.5 ms,
  1–5/min; 2 ms → 13.5 ms, 6–7/min. Kept at 5.
- `display.preview` puts a window on the operator screen; `display.headless` renders offscreen.
- **Renderer convention** (fixed 2026-11-27): scene vertices go to the canvas at `(p + 0.5)·s` and the warp samples
  `(cam + 0.5)/W`. The old code shifted every stimulus by −0.5/s camera px (−1 px x and y at `canvas_scale` 0.5).
  `test_gl_renderer_matches_cpu_reference` guards it.

### `recorder_process`

- Raw frames are piped to ffmpeg `h264_nvenc` (constqp).
- ffmpeg starts on the first frame, with the device-reported fps.
- Each frame is copied out of the ring and its slot re-checked before it goes to ffmpeg. A frame overwritten during
  the copy is not written (counted in `lost`). Before, torn pixels could reach the video.
- After stop, a producer that writes nothing for 3 s (`DRAIN_IDLE_S`) is taken as gone. The backlog is still drained
  first.
- Fragmented mp4 (`recording.<name>.fragmented`, keyframe every ~1 s): a killed ffmpeg still leaves a playable file.
  A plain mp4 without its moov atom was unreadable. cv2 frame count and seeking are exact on a cleanly closed file.

### `logger_process`

`core/tables.py` provides the HDF5 tables: buffered writes, flush every 1 s.

- The dtype comes from the first block, using the widest type per field (bool < int < float; `None` waits ≤ 5 s for
  a type); strings are variable-length.
- A value that doesn't fit (or a key added later) is written as the fill value, and its original goes to the
  `_rejected` table as JSON. Rows are never dropped. `summary.json: rows_rejected`.
- Before: the first row fixed the dtype. 0 then 0.75 was stored as 0, and None then a string killed the logger.
- gzip level 1 + shuffle: 16.4 → 3.1 MB per minute of a 3-fly run, for ~72 ms of logger CPU per minute.
- HDF5 1.8 (v108) file format. With `libver="latest"`, a SIGKILLed logger left the file unopenable (stale "open for
  write" flag; 16/16 trials); with v108, 0/20. The summary repairs such a file with `h5clear -s`.

## Hardware I/O

- **IR backlight:** Kasa plug (`io/`). `RealRig.set_backlight` caches the plug state.
- **LED panel:** driven by `LEDClient.py` on flyprojection-server (Raspberry Pi), a persistent server that blanks the
  panel when a connection closes. If it isn't running, each run starts it over SSH (`hardware.led_panel.autostart`:
  key login, `sudo -n`, detached; log `~/LEDClient.log` on the Pi) and leaves it running. Real rig 2026-11-30:
  start + connect + blank in 1.5 s. If the start fails, the run continues with a warning, as legacy did.
- **Hardware camera trigger:** not implemented in either system.
