# processes

!!! user "In plain words"
    During a run, the rig is seven small programs working side by side: one reads the camera, one finds the flies,
    one runs the experiment, one draws on the projector, two record videos, and one writes the data file. These are
    their entry points. The supervisor starts them; you never start them by hand.

!!! tech "Under the hood"
    - `processes/` is not part of the `flyclopszero` package; it is on the docs search path, so modules are
      referenced as `camera_process` etc.
    - Each module exposes `main(ctx)` (recorders: `main_camera`, `main_stimulus`), started as a
      `multiprocessing.Process` by `run.session.build_stages`.
    - Every stage calls `core.runtime.init_stage` first (logging to `logs/<stage>.log`, heartbeat, parent watch,
      fault injection via `FCZ_FAULT`), sets its `ready[n]` event, and exits when `ctx.stop` is set (the logger
      waits for `ctx.logger_stop`, set after all producers exit).

| Module | Stage | In plain words | Reads | Writes |
|---|---|---|---|---|
| `camera_process` | camera | Reads every picture from the camera. | Basler / synthetic / replay | camera `FrameRing` (every frame); `upstream_gap`, `camera_stopped` events; `logs/camera_info.json`, `logs/camera_clock.json` |
| `tracker_process` | tracker | Finds the flies in the newest picture. | camera ring (`LatestReader`) | ZMQ *latest* fly estimates; `tracking`, `tracker_frames` rows; `tracking_initialized`, `arena_check`, `track_reacquired` events; debug image |
| `experiment_process` | experiment | Runs the experiment: decides what to show. | fly estimates (≥ 60 Hz fallback timer) | ZMQ *latest* scene; `experiment`, `experiment_frames`, `events` rows; `experiment_result.json` |
| `renderer_process` | renderer | Draws that picture on the projector. | newest scene | projector flip; `render` rows; `scene_stale` / `scene_fresh` events; stimulus ring (512² thumbnails) |
| `recorder_process` | recorder_camera, recorder_stimulus | Records the camera video and the stimulus video. | a ring (`SequentialReader`) | `camera.mp4` / `stimulus.mp4`; `video_*` rows; `recording_done` event (each recorder is skipped when `recording.<name>.enabled: false`) |
| `logger_process` | logger | Writes all measurements into `data.h5`. | all *stream* rows | `data.h5` |

Stage behaviour, timing and failure modes are described in the Technical guide:
[camera](../../technical/camera.md), [tracker](../../technical/tracker.md),
[experiment stage](../../technical/experiment-stage.md), [renderer](../../technical/renderer.md),
[recorder](../../technical/recorder.md), [logger](../../technical/logger.md), and
[supervisor & shutdown](../../technical/supervisor.md).

::: camera_process

::: tracker_process

::: experiment_process

::: renderer_process

::: recorder_process

::: logger_process

## See also

- [run](run.md): `RunSession`, which starts and supervises these stages.
- [core](core.md): the ring, bus and runtime helpers every stage uses.
- [Events](../events.md): what each stage writes to the `events` table.
