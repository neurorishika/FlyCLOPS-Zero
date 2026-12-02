# Events

!!! user "In plain words"
    While a run is going, the stages write short notes about anything noteworthy: these are the **events**.
    Most are normal bookkeeping. The few that tell you to check something are marked **Action** below.

- Examples: "tracking started", "a new segment began", "the camera skipped 3 frames", "the arena moved 1.2 mm".
- They are saved in the `events` table of `data.h5`, copied into `summary.json`, and the last few are printed
  at the end of every run.

!!! tech "Under the hood"
    - Every event is one row sent on the `events` stream topic (`core/bus.py`, PUSH/PULL) to the logger, which
      writes it to `data.h5:/events`.
    - Experiment-side events go through `log_event(event, **data)` in `processes/experiment_process.py` (also
      exposed to experiments as `ExperimentContext.log_event`); the other stages call
      `stream.send("events", {...})` directly.
    - `analysis/summary.py` lists every event in `summary.json: events` as `"source:event data"` strings and
      prints the last 8.

## Table layout

| column | type | meaning |
|---|---|---|
| `t_ns` | int64, ns | Monotonic host time of the event (`time.monotonic_ns`). Wall clock = `session.json: wall_ns_at_monotonic0` + `t_ns`. |
| `source` | string | Stage that wrote it: `camera`, `tracker`, `experiment`, `renderer`, `recorder_camera`, `recorder_stimulus`. |
| `event` | string | Event name (below). |
| `data` | string | Details. **JSON** for most events; a plain number or `key=value` text for `tracking_initialized`, `scene_fresh`, `camera_stopped`, `recording_done`. |

A real `events` table from a 60 s synthetic test run (`trail/closed_loop_trail/blueback`):

```text
experiment  experiment_setup      {"experiment": "trail/closed_loop_trail/blueback", "class": "ClosedLoopTrail", "loop": "closed", "seed": 1795896308, "schedule": [{"index": 0, "name": "burn_in", "start": 0.0, "duration": 60.0, "params": {}}, {"index": 1, "name": "stim", "start": 60.0, "duration": 900.0, "params": {}}], "duration_s": 960.0}
tracker     tracking_initialized  1
experiment  experiment_started    {"frame_id": 1}
experiment  segment               {"index": 0, "name": "burn_in", "params": {}}
tracker     arena_check           {"detected_center_px": [1022.8, 1024.0], "detected_radius_px": 938.2, "center_offset_mm": 0.08, "radius_diff_mm": 0.06, "edge_points": 485}
experiment  segment               {"index": 1, "name": "stim", "params": {}}
experiment  experiment_finished   {"t": 60.001720141, "reason": "max_duration"}
camera      camera_stopped        frames=6569 gaps=0
recorder_stimulus  recording_done  written=3607 lost=0 torn=0 rc=0
recorder_camera    recording_done  written=6569 lost=0 torn=0 rc=0
```

(That file predates the current `recording_done` text, which now reads `lost=0 (of which torn=0)`.)

```python title="Read the events of a session"
import json, h5py, pandas as pd

with h5py.File("data.h5", "r") as f:
    ev = pd.DataFrame(f["events"][()])
for c in ("source", "event", "data"):
    ev[c] = ev[c].map(lambda v: v.decode() if isinstance(v, bytes) else v)

def parse(d):
    try:
        return json.loads(d)
    except ValueError:
        return d  # plain-text events

ev["info"] = ev["data"].map(parse)
print(ev.loc[ev["event"] == "arena_check", "info"].iloc[0]["center_offset_mm"])
```

See [Data files](data-files.md) for joining events with the other tables, and
[Logger & HDF5 tables](../technical/logger.md) for how they are written.

## Summary

| event | source | data | normal? |
|---|---|---|---|
| [`experiment_setup`](#experiment_setup) | experiment | JSON | yes, once |
| [`segment_order`](#segment_order) | experiment | JSON | yes, counterbalanced experiments |
| [`tracking_initialized`](#tracking_initialized) | tracker | frame id | yes, once |
| [`experiment_started`](#experiment_started) | experiment | JSON | yes, once |
| [`segment`](#segment) | experiment | JSON | yes, per segment |
| [`arena_check`](#arena_check) | tracker | JSON | yes, once; **Action** if > 1 mm |
| [`track_reacquired`](#track_reacquired) | tracker | JSON | occasional; **Action** if many or `ambiguous` |
| [`upstream_gap`](#upstream_gap) | camera | JSON | rare; **Action** if frequent |
| [`scene_stale`](#scene_stale) / [`scene_fresh`](#scene_fresh) | renderer | JSON / seq | **Action**: should never happen |
| [`tracking_init_timeout`](#tracking_init_timeout) | experiment | JSON | **Action**: run failed |
| [`experiment_finished`](#experiment_finished) | experiment | JSON | yes, once |
| [`camera_stopped`](#camera_stopped) | camera | text | yes, once |
| [`recording_done`](#recording_done) | recorder_camera / recorder_stimulus | text | yes, once each; **Action** if `lost` > 0 or `rc` ≠ 0 |

## Run lifecycle

### `experiment_setup`

- **Source:** experiment (`processes/experiment_process.py`), after the experiment's `setup()`.
- **Data:** `experiment` (id), `class`, `loop` (`closed`/`open`/`mixed`), `seed`, and if present `order`
  (the counterbalancing choice), `schedule` (list of segments: `index`, `name`, `start`, `duration`, `params`),
  `duration_s`. The same content is written to `experiment_setup.json`.
- **Meaning:** what this run is going to do. With `--fit-duration` the schedule here is already compressed.
- **Action:** none.

### `segment_order`

- **Source:** experiment, from `ExperimentContext.balanced_order()` (`src/flyclopszero/experiments/base.py`),
  for experiments that counterbalance their conditions.
- **Data:** `order` (chosen condition order), `scheme` (`permutations` or `williams`), `n_candidates`,
  `n_history` (earlier runs in this balancing cell), `n_history_matching`, `min_count`, `pool_size`
  (`experiments/ordering.py: select_balanced_order`).
- **Meaning:** the least-used order for this dataset × group × sex was picked (random tie-break among
  `pool_size` equally used orders).
- **Action:** none. See [Datasets & groups](../user-guide/datasets.md) for counterbalancing.

### `tracking_initialized`

- **Source:** tracker (`processes/tracker_process.py`).
- **Data:** the `frame_id` at which tracking started (plain number).
- **Meaning:** the tracker saw exactly `n_targets` flies for `tracker.min_detection_counts` frames in a row and
  gave each an identity.
- **Action:** none. If it never appears, see [`tracking_init_timeout`](#tracking_init_timeout).

### `experiment_started`

- **Source:** experiment.
- **Data:** `frame_id` of the tracking result in hand (−1 if none, e.g. `start_on: immediate`).
- **Meaning:** the experiment clock `t = 0`. All `t` values in the `experiment` tables count from here.
  With `n_targets: 0` it waits for an empty arena.
- **Action:** none.

### `segment`

- **Source:** experiment, from `Experiment.entered(seg)` (`experiments/base.py`) on the first update of a new
  schedule segment.
- **Data:** `index`, `name`, `params`.
- **Meaning:** a new phase began (e.g. `burn_in` → `stim`). Experiments that do not call `entered()` do not emit it;
  `experiment_frames.segment` / `segment_index` are always there.
- **Action:** none.

### `experiment_finished`

- **Source:** experiment.
- **Data:** `t` (s since `experiment_started`), `reason`: `schedule_complete` (normal end) or `max_duration`
  (`--duration` / `experiment.max_duration_s`).
- **Meaning:** the experiment ended by itself and asked all stages to stop. A run stopped by the operator, or
  failed, has no `experiment_finished` row; look at `experiment_result.json: reason` (`stopped`, `init_timeout`,
  `error`).
- **Action:** none.

### `camera_stopped`

- **Source:** camera (`processes/camera_process.py`), at the end of acquisition.
- **Data:** text `frames=<N> gaps=<G>`: frames written to the ring and total missing frames.
- **Meaning:** the camera stage shut down cleanly. A missing row means the camera stage died (see
  `logs/camera.log`).
- **Action:** if `gaps` is more than a handful, see [`upstream_gap`](#upstream_gap).

### `recording_done`

- **Source:** `recorder_camera` and `recorder_stimulus` (`processes/recorder_process.py`).
- **Data:** text `written=<N> lost=<L> (of which torn=<T>) rc=<ffmpeg return code>`.
- **Meaning:** the video file is closed. `lost` = frames overwritten in the ring before the recorder could copy
  them; `torn` = frames overwritten *during* the copy (not written). `rc=0` = ffmpeg finished normally.
- **Action:** for `camera`, `written` should equal `camera_stopped: frames`. `lost` > 0 means the disk or encoder
  could not keep up: check free space, GPU load, `logs/ffmpeg_camera.log`. `rc` ≠ 0: check the same log; the
  fragmented mp4 is still playable up to the last fragment. See [Recorder stage](../technical/recorder.md).

## Warnings and faults

### `arena_check`

- **Source:** tracker, once, after `tracker.arena_check_frames` frames (default 300; off with
  `tracker.arena_check: false`).
- **Data:** `detected_center_px` [x, y], `detected_radius_px`, `center_offset_mm` (distance between the detected
  IR edge centre and the calibration's coating circle), `radius_diff_mm`, `edge_points`.
- **Meaning:** the IR-lit edge of the arena coating is found in the max of every 10th frame (walking flies vanish)
  and compared with the calibration. If the camera or arena has moved, stimuli land in the wrong place.
- **Action:** if `center_offset_mm` > 1 mm the stage log has a warning and the run console shows "WARNING arena
  centre off by … mm vs calibration - recalibrate". Check the arena is seated, run `scripts/check_arena.py`, and
  recalibrate if confirmed (see [Focus, live view & arena check](../user-guide/focus-live-view.md) and
  [Calibration wizard](../user-guide/calibration-wizard.md)). `radius_diff_mm` > 1 mm is logged as a warning too.
  If no edge is found, there is no event, only "arena check: edge not found" in `logs/tracker.log`.

### `track_reacquired`

- **Source:** tracker, when a fly that had been missed is matched again (`FlyTracker.reacq_events`).
- **Data:** `frame_id`, `id` (fly id), `missing_s` (how long it was missing), `dist_px` (distance from its last
  measured position), `runner_up_px` (next-best candidate, or null), `ambiguous` (bool).
- **Meaning:** normal when flies touch or climb on the wall. On the 16-min legacy parity video there were 142
  re-acquisitions, 0 ambiguous. `ambiguous: true` means two candidates were within
  `tracker.reacquire_ambiguity_ratio` and the tracker waited `reacquire_max_wait_s` before choosing: identities
  may have swapped here.
- **Action:** when analysing per-fly data, check flies around `ambiguous` rows. Many events in a short time point to
  a tracking problem (lighting, threshold, a fly hiding at the edge): look at `camera.mp4` at that `frame_id`.
  See [Tracker stage](../technical/tracker.md).

### `upstream_gap`

- **Source:** camera, whenever `frame_id` jumps (frames lost between camera and host).
- **Data:** `after` and `before` (frame ids around the gap), `missing` (count), `dt_ms` (camera-clock time across
  the gap). Every gap gets a row; the log is rate-limited.
- **Meaning:** the camera produced frames the computer never received (network/driver/CPU load). Real rig: one
  10-frame gap in 11 min, together with other CPU load.
- **Action:** occasional single gaps are harmless (they are counted, nothing is silent). Repeated gaps: close other
  programs (the VS Code test-discovery processes are known offenders), check the GigE cable, and see
  [Camera stage](../technical/camera.md).

### `scene_stale`

- **Source:** renderer (`processes/renderer_process.py`), when no new scene has arrived for
  `display.stale_scene_ms` (250 ms).
- **Data:** `seq` (last scene received), `age_ms`, `policy` (`freeze` = keep showing the last picture, `blank` =
  black, from `display.stale_scene_policy`).
- **Meaning:** the experiment stage stopped publishing (it updates at ≥ 60 Hz normally): it has hung or crashed.
  Render rows are flagged `stale` until [`scene_fresh`](#scene_fresh).
- **Action:** the stimulus was wrong during this time. Note the run in review; check `logs/experiment.log`. If it
  repeats, report it with the session folder.

### `scene_fresh`

- **Source:** renderer.
- **Data:** the `seq` of the scene that ended the stale period (plain number).
- **Meaning:** scenes are arriving again after a `scene_stale`. The time between the two rows is the affected span.
- **Action:** as for `scene_stale`.

### `tracking_init_timeout`

- **Source:** experiment, when tracking has not initialised after `experiment.init_timeout_s` (default 300 s).
- **Data:** `n_detected`, `n_targets`, `waited_s`.
- **Meaning:** the tracker never saw exactly the expected number of flies. The run ends as **failed**
  (`experiment_result.json: reason = init_timeout`, "k of n flies detected").
- **Action:** count the flies in the arena and compare with the number entered in the form; check a fly is not
  hiding under the rim, dead or stuck together with another; check the IR backlight is on. Then start a new run.
  See [Troubleshooting](../user-guide/troubleshooting.md).

## Events in the simulator

The experiment simulator (`src/flyclopszero/sim/engine.py`) runs the same experiment code, so `segment`,
`segment_order` and `experiment_finished` appear in its **events** list too; nothing is written to `data.h5`.
See [Experiment simulator](../user-guide/simulator.md).

## Adding an event

From experiment code call `self.ctx.log_event("my_event", key=value, ...)` (keyword arguments become the JSON
`data`). From a stage, send `{"t_ns": now_ns(), "source": NAME, "event": "...", "data": json.dumps(...)}` on the
`events` stream. Document it on this page.

## See also

- [Data files](data-files.md): the `events` table among the other `data.h5` tables, `summary.json`.
- [Configuration keys](configuration.md): `tracker.arena_check*`, `tracker.reacquire_*`, `display.stale_scene_*`,
  `experiment.init_timeout_s`.
- [Supervisor & shutdown](../technical/supervisor.md), [Testing & fault matrix](../technical/testing.md).
- [Troubleshooting](../user-guide/troubleshooting.md).
