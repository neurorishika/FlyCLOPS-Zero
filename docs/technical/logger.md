# Logger & HDF5 tables

!!! user "In plain words"
    Every stage sends its numbers (fly positions, what was drawn when, events) to one **logger** program, which
    writes them all into a single file, `data.h5`. This page lists every table and column.

- **Safe on a crash:** it saves to disk every second, so a crash loses at most about a second of data.
- **Complete:** it is the **last** program to stop, so the file always contains everything the others sent.
- **Layout:** `data.h5` is organised as **tables** (like spreadsheet sheets): one row per fly per frame, one
  row per projector refresh, one row per event, and so on.

!!! tech "Under the hood — at a glance"
    - **Source:** `processes/logger_process.py`, `src/flyclopszero/core/tables.py`, `src/flyclopszero/analysis/summary.py`
    - **API reference:** [processes](../reference/api/processes.md), [core](../reference/api/core.md), [analysis](../reference/api/analysis.md)
    - **Config sections:** `logging:`, `realtime:` (CPU pinning) — see [Configuration keys](../reference/configuration.md)
    - The sections below give the algorithms, parameters, failure modes and measured numbers.

Source: `processes/logger_process.py`, `src/flyclopszero/core/tables.py` (`TableFile`, `Table`),
`src/flyclopszero/analysis/summary.py` (`repair_h5`). API: [core](../reference/api/core.md).

## Responsibilities

In short: one program collects every data row from every stage and is the only one that writes `data.h5`, so nothing else can corrupt it.

- Bind the `log` PULL socket and receive `(topic, row)` messages from every stage
  ([stream channels](frames-and-messages.md#stream-channels-pushpull)).
- Append each row to the table named by its topic; flush every second.
- Store `session.json` as the file attribute `session`.
- Run until the supervisor sets `logger_stop` (after every producer has exited), drain until 0.5 s of silence, close.

The logger is started **first** and stopped **last** ([Supervisor](supervisor.md#ordered-shutdown-finish)), so no early
or late row is lost. Its status line is the row count per table (`events=21 experiment=2448 …`), also logged every
5 s and at close (`data.h5 closed; rows: {...}`).

## How rows become tables (`core/tables.py`)

How incoming rows are grouped, typed and saved. It matters because it is why `data.h5` never silently loses or rounds a value.

### Buffering

Rows are collected in memory and saved in batches, at least once a second. A crash therefore costs at most the last second of data.

Each table buffers rows in memory and writes a **block** when it reaches 512 rows; `maybe_flush` writes every table's
buffer and calls `h5py.File.flush()` every `flush_interval` (1 s). Each table is a 1-D resizable structured dataset
(chunks of ≥ 512 rows).

### dtype inference and widening

Each column's type (whole number, decimal, text) is chosen from the first rows it sees, picking the type that fits all of them.

The dtype is inferred from the **first block** (everything buffered when the table is first written), taking the
**widest type per field**:

- `bool < int < float` (`int64`, `float64`); `0` then `0.75` gives a float column.
- Strings are variable-length UTF-8 (never truncated). Number vs string: the first concrete kind wins; misfits are
  quarantined (below).
- Small fixed-shape arrays become array columns (`(k, dt, shape)`).
- `None` gives no information: a table with a field seen only as `None` waits up to `UNTYPED_WAIT_S` (5 s) for a typed
  value; after that, the field becomes float64.

Before this (first row fixed the dtype), `0` then `0.75` was stored as `0`, and `None` then a string killed the logger.

### Rows are never dropped: `_rejected`

If a value does not fit its column, the row is still saved and the odd value is kept in a side table, `_rejected`. Seeing `rows_rejected` in the summary means an experiment logged inconsistent values and should be fixed.

A value that does not fit its column (a float like 0.75 in an int column, a wrong array shape, a type change, a
string in a numeric column), or a **key first seen after the table was created**, is handled per value:

- the row is still written, with that column's **fill value** (`NaN` for float, `-1` for int, `False` for bool, `""`
  for string);
- the original value, plus the row's key fields (`frame_id`, `seq`, `id`, `t_ns`, `event`, `render_idx`,
  `video_index`, when present), go to the `_rejected` table as JSON;
- the first 5 per table are logged as warnings (`table X: values kept in _rejected (...)`).

At close, the counts per table are stored in the file attribute `rows_rejected` (JSON), and `summary.json` reports
`rows_rejected` (also printed as `!! rows that did not fit their table`). Values are never rounded or truncated to fit.

```python
import h5py, json
with h5py.File("data.h5") as f:
    if "_rejected" in f:
        for t, why, js in f["_rejected"][()]:
            print(t.decode(), why.decode(), json.loads(js))
```

### Compression

`data.h5` is compressed losslessly, about five times smaller, and any HDF5 tool can still read it.

gzip level 1 + shuffle on every table (`_rejected` is uncompressed): 16.4 → 3.1 MB per minute of a 3-fly run, for
~72 ms of logger CPU per minute. gzip is readable by any HDF5 tool (h5py, MATLAB, `h5dump`, pandas via h5py).

### Crash safety and repair

If the logger is killed, `data.h5` still opens and holds everything up to the last save. Older files left locked by a crash are unlocked automatically when the summary is written.

The file is created with `libver=("earliest", "v108")` (**HDF5 1.8 file format**). With `libver="latest"`, a
SIGKILLed logger left the file unopenable (a stale "open for write" superblock flag; 16/16 trials); with v108, 0/20.
Data written up to the last flush (≤ 1 s) is kept.

For files from before this change, `analysis/summary.py:repair_h5` detects the error `already open for write` and runs
`h5clear -s data.h5` (from `PATH`, the Python env's `bin/`, or `~/mambaforge/bin`), then reports
`"data_h5_repaired": "h5clear -s"` in `summary.json` and prints
`!! data.h5 was left open for write by a crashed logger; repaired (h5clear -s)`.

If the supervisor dies, the logger's [parent watch](supervisor.md#when-the-supervisor-itself-dies-the-parent-watch)
waits 10 s for the producers to drain, then closes `data.h5` normally.

## data.h5 tables

The reference list of what is inside `data.h5`: one section per table, one row per column. Use it when you analyse a run.

All tables below were checked on a real file (synthetic run of `strip/gradient_motion`, 2026-11-30). Times are
host `CLOCK_MONOTONIC` ns unless noted (`t_cam_ns`: camera clock; see
[Architecture › timestamps](architecture.md#timestamps-and-clocks)). Missing values: `-1` for ints/timestamps, `NaN`
for floats.

### `tracking`: per fly per tracked frame

Where each fly was in each camera picture: position, body angle, heading and speed, in pixels and millimetres.

Written by the tracker, once tracking is initialised. Join key `(frame_id, id)`.

| column | type | unit | meaning |
|---|---|---|---|
| `frame_id` | int64 | | camera frame |
| `id` | int64 | | fly track id 0 … n−1 |
| `detected` | bool | | matched in this frame |
| `frames_missing` | int64 | frames | consecutive misses |
| `x_px`, `y_px` | float64 | camera px | position (NaN if missed) |
| `angle`, `angle_smooth` | float64 | rad [0, π) | body axis |
| `heading` | float64 | rad (−π, π] | head direction |
| `velocity`, `direction` | float64 | px/s, rad | raw speed, direction |
| `velocity_smooth`, `direction_smooth` | float64 | px/s, rad | smoothed |
| `angular_velocity_smooth` | float64 | rad/s | axis turn rate |
| `future_x_px`, `future_y_px` | float64 | px | predicted `prediction_lead_s` ahead |
| `x_mm`, `y_mm`, `future_x_mm`, `future_y_mm` | float64 | mm | arena-centred |
| `velocity_mm_s`, `velocity_smooth_mm_s` | float64 | mm/s | speeds in mm/s |

Details: [Tracker › output columns](tracker.md#output-columns).

### `tracker_frames`: per tracked frame

One row per camera picture the tracker processed: when it was taken, when it was tracked, and how many flies were found.

| column | type | meaning |
|---|---|---|
| `frame_id` | int64 | camera frame |
| `t_cam_ns` | int64 | exposure start, camera clock (−1 for replay) |
| `t_host_ns` | int64 | frame available on host |
| `t_track_ns` | int64 | tracking result ready |
| `n_detected` | int64 | blobs detected |
| `initialized` | bool | tracking initialised |
| `used_split` | bool | the erosion split pass was used |
| `skipped_total` | int64 | frames skipped by `LatestReader` so far (cumulative) |

### `experiment_frames`: per experiment update

One row each time the experiment decided what to draw: its clock time, the current segment or condition, and which camera picture it used.

Written by the experiment stage on every update (each tracking result, or the ≥ 60 Hz fallback timer). Join key `seq`.

| column | type | meaning |
|---|---|---|
| `seq` | int64 | update counter (the renderer's `scene_seq`) |
| `frame_id` | int64 | camera frame of the tracking used (−1 if none yet) |
| `fresh` | bool | `True` = new tracking result; `False` = fallback tick with the same tracking as before |
| `t` | float64 | experiment clock, s (0 when tracking initialised) |
| `t_logic_ns` | int64 | scene computed |
| `n_vertices` | int64 | triangle vertices in the scene |
| `t_cam_ns`, `t_host_ns` | int64 | of the frame used (for `fly_state_age_ms`) |
| *`frame_record(t)`* | | experiment-specific; the default is `segment_index` (int64), `segment` (string) |

Example (`strip/gradient_motion`) adds `condition` (string) and `stimulus_mode` (int64).

### `experiment`: per fly per experiment update

What the experiment computed for each fly at each update (for example, whether the fly was on the stimulus). The columns depend on the experiment.

| column | type | meaning |
|---|---|---|
| `seq`, `frame_id`, `fresh`, `t` | | as in `experiment_frames` |
| `id` | int64 | fly id |
| *`fly_record(fly)`* | | experiment-specific per-fly fields |

Example (`strip/gradient_motion`): `distance_from_centerline` (float64, mm), `on_strip` (bool), `red_at_position`,
`green_at_position`, `blue_at_position` (float64). Columns for each experiment: see the
[Experiments](../experiments/index.md) catalogue and [Experiment stage](experiment-stage.md).

### `render`: per projector flip

One row per picture the projector actually showed, with the full timing chain back to the camera picture it was based on.

| column | type | meaning |
|---|---|---|
| `render_idx` | int64 | flip counter |
| `scene_seq` | int64 | `seq` of the scene shown |
| `frame_id` | int64 | camera frame the scene was computed from (−1 before the experiment started) |
| `t_cam_ns`, `t_host_ns`, `t_track_ns`, `t_logic_ns` | int64 | timestamp chain of that scene |
| `t_submit_ns` | int64 | draw submitted |
| `t_flip_ns` | int64 | flip done (real vblank with `finish_after_flip`) |
| `stale` | bool | scene older than `display.stale_scene_ms` |

### `video_camera`, `video_stimulus`: per written video frame

Links each frame of `camera.mp4` and `stimulus.mp4` to its camera frame number and timestamps, so video and data line up exactly.

| column | type | meaning |
|---|---|---|
| `video_index` | int64 | frame index in the mp4 |
| `ring_index` | int64 | global ring index |
| `frame_id` | int64 | camera `frame_id` / `render_idx` (stimulus) |
| `t_cam_ns`, `t_host_ns` | int64 | camera: exposure / host arrival; stimulus: camera time of the scene's frame / `t_flip_ns` |
| `torn` | bool | always `False` (torn frames are not written) |

### `events`

A time-stamped diary of the run: tracking started, segments changed, problems detected, recordings finished.

| column | type | meaning |
|---|---|---|
| `t_ns` | int64 | host monotonic |
| `source` | string | stage (`camera`, `tracker`, `experiment`, `renderer`, `recorder_camera`, `recorder_stimulus`) |
| `event` | string | event name |
| `data` | string | JSON (or plain text for `tracking_initialized`, `camera_stopped`, `recording_done`, `scene_fresh`) |

Events emitted by the runtime pipeline: `upstream_gap`, `camera_stopped` (camera); `tracking_initialized`,
`track_reacquired`, `arena_check` (tracker); `segment_order`, `experiment_setup`, `experiment_started`, `segment`,
`experiment_finished`, `tracking_init_timeout` (experiment); `scene_stale`, `scene_fresh` (renderer);
`recording_done` (recorders). Experiments can log their own through `ctx.log_event`. Each event's fields:
[Events reference](../reference/events.md).

### `_rejected`

Values that did not fit their table, kept rather than thrown away. Normally this table does not exist.

| column | type | meaning |
|---|---|---|
| `table` | string | table the row belonged to |
| `reason` | string | `field: why; …` |
| `values_json` | string | key fields + the rejected values |

Only present if something was rejected.

### File attributes

Run-level information stored on the file itself, such as the full settings used for the run.

| attribute | content |
|---|---|
| `session` | `session.json` as JSON (config snapshot, git, calibration, `wall_ns_at_monotonic0`) |
| `rows_rejected` | JSON counts per table (only if any) |

## Reading data.h5

A minimal Python example for loading tables into pandas, and which columns join tables together.

```python
import h5py, pandas as pd, json
with h5py.File("data.h5", "r") as f:
    print(list(f))                                   # table names
    trk = pd.DataFrame(f["tracking"][()])
    ev = pd.DataFrame(f["events"][()])
    session = json.loads(f.attrs["session"])
for c in ("source", "event", "data"):                # variable-length strings come back as bytes
    ev[c] = ev[c].str.decode("utf-8")
fly0 = trk[trk.id == 0][["frame_id", "x_mm", "y_mm", "detected"]]
```

Join `tracking` with `tracker_frames` on `frame_id` for per-frame times, with `video_camera` on `frame_id` for the
video frame, and `experiment` with `experiment_frames` on `seq` for segments. `data_legacy.h5` (post-processing) has
the legacy FlyProjection layout for `observer.ipynb`; see [Data files](../reference/data-files.md).

## Configuration

There is nothing to tune for the data file itself; it is written the same way in every run.

The logger has no configuration keys of its own; block size (512), flush interval (1 s) and compression (gzip 1 +
shuffle) are constructor defaults of `TableFile`. `logging.level` sets the text log level of every stage.

## Failure modes

What can go wrong with the data file, where you would see it, and what it means.

| symptom | where | meaning |
|---|---|---|
| `log_rows_dropped` non-empty in `summary.json` | summary, `!! log rows dropped` | a stage's send queue (200 000 rows) was full; the logger fell behind (disk, CPU) |
| `rows_rejected` | summary, `_rejected` | an experiment logged inconsistent types; fix its `fly_record` / `frame_record` |
| `data_h5_repaired` | summary | old-format file from a killed logger; repaired |
| logger exits non-zero | `logs/logger.log` | disk full, permission; the run is failed |

## Measured numbers

How big the file gets and how much data a crash could cost.

| metric | value |
|---|---|
| file size | ~3.1 MB per minute, 3-fly run (16.4 MB uncompressed) |
| logger CPU for compression | ~72 ms per minute |
| data at risk on a crash | ≤ 1 s (flush interval) |
| SIGKILLed logger, v108 format | 0/20 unopenable files (latest format: 16/16) |

## See also

- [Frames & messages › stream channels](frames-and-messages.md#stream-channels-pushpull)
- [Data files & tables](../reference/data-files.md), [Events](../reference/events.md)
- [Your data files](../user-guide/data-outputs.md)
- [Performance › summary.json](performance.md#reading-summaryjson)
- API: [core](../reference/api/core.md), [analysis](../reference/api/analysis.md)
