# Experiment stage

!!! user "In plain words"
    The **experiment stage** is the process that runs the experiment's script during a run. It receives the
    newest fly positions from the tracker, asks the experiment what to draw, sends that picture to the projector
    stage, and writes down what the experiment decided.

It also:

- starts the experiment's clock only once all flies are found;
- ends the run when the schedule is over;
- gives up with a clear message if the flies are never all found.

`processes/experiment_process.py` · one process per run, started by the supervisor (`run/session.py`).

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}}}%%
flowchart LR
    TR[tracker stage] -- "estimates" --> EX[experiment stage<br/>Experiment.update]
    EX -- "scene" --> RE[renderer stage]
    EX -- "log rows" --> LO[logger → data.h5]
    EX -- "setup / result" --> SD[(session folder)]
    EX -- "progress" --> SV[supervisor / run console]
```

| arrow | carries |
|---|---|
| estimates | ZMQ latest (CONFLATE) |
| scene | ZMQ latest: packed vertices + timestamps |
| log rows | `experiment`, `experiment_frames`, `events` (PUSH) |
| setup / result | `experiment_setup.json`, `experiment_result.json` |
| progress | `t`, `n_detected`, `started` |

## Loading the experiment

!!! user "In plain words"
    Before the run starts, the stage loads the experiment chosen for the dataset, prepares it (builds the
    schedule, picks the counterbalanced order, warms up the lasso maths), writes down the plan in
    `experiment_setup.json`, and only then tells the supervisor it is ready.

!!! tech "Under the hood"
    1. `init_stage(ctx, "experiment")` (logging to `logs/experiment.log`, CPU affinity / nice / SCHED_FIFO from `realtime:`, parent watch, fault injection).
    2. ZMQ sockets: `LatestSubscriber(estimates)`, `LatestPublisher(scene)`, `StreamSender(log)`.
    3. `load_run_calibration(cfg)`: the session's copy of the calibration (`calibration.h5`, sha1 checked); only
       `cal.arena_radius_mm` is used here.
    4. `ExperimentContext(config=cfg["experiment"], full_config=cfg, arena_radius_mm, n_targets=experiment.n_targets (default 1),
       seed=experiment.seed (default int(time.time())), session_dir, log_event, metadata=cfg["_metadata"],
       order_history=cfg["_balance"]["history"])`. `_metadata` and `_balance` are runtime keys added by
       `prepare_run` for dataset runs (pre-run metadata; balancing cell and history); test runs get `{}` / `[]`.
    5. `registry.load_experiment_class(cfg["_experiment_id"])` imports `experiments.<family>.<name>.experiment`
       (repo root on `sys.path`) and returns its single `Experiment` subclass; it refuses a module with zero or
       several subclasses, or a class without `LOOP ∈ {closed, open, mixed}`.
    6. `exp = cls(ectx); exp.setup()`. Everything slow belongs here: e.g. `TrailTask.__init__` calls
       `warm_up_lasso()`, loading the numba lasso kernel (~0.1 s even from the on-disk cache) so it does not
       land on the first engagement mid-run.
    7. `experiment.fit_duration_s` (from `--fit-duration`): every segment is scaled by
       `k = fit / schedule.total` (a warning is logged: `schedule compressed x… to … s`).
    8. `experiment_setup.json` is written and logged as an `experiment_setup` event; then `ctx.set_ready("experiment")`.

    A crash in `setup()` happens before ready, so the supervisor never starts the run.

### `experiment_setup.json`

The plan of the run, written before the clock starts (real file from a test run):

```json title="experiment_setup.json"
{
  "experiment": "trail/closed_loop_trail/blueback",
  "class": "ClosedLoopTrail",
  "loop": "closed",
  "seed": 1795896308,
  "schedule": [
    {"index": 0, "name": "burn_in", "start": 0.0, "duration": 60.0, "params": {}},
    {"index": 1, "name": "stim", "start": 60.0, "duration": 900.0, "params": {}}
  ],
  "duration_s": 960.0
}
```

A counterbalanced experiment adds `order`: the dict from `balanced_order` (`order`, `scheme`,
`n_candidates`, `n_history`, `n_history_matching`, `min_count`, `pool_size`). After the run,
`RunSession.record_outcome` copies it to `metadata.json: balance.order`, which is what later runs'
`order_history` reads. See [Counterbalancing](../experiments/concepts.md#counterbalancing).

## The experiment clock and the init timeout

!!! user "In plain words"
    The run's clock (the time shown in the console and used by the schedule) does **not** start when you press
    Start. It starts when the tracker has found **exactly the number of flies you entered**.

1. Until then the projector shows nothing and the console says "waiting for tracking (k/n detected, …s)".
2. If the flies are not all found within **5 minutes**, the run stops and is marked **failed** with the
   message "tracking did not initialise in 300 s: k of n flies detected".

Usual causes: the fly count on the form is wrong, a fly is hiding at the edge, or the arena is not lit.

For an **empty-arena control** (`n_targets: 0`) the clock starts once the tracker sees **no** flies.

!!! tech "Under the hood"
    While `t0_ns is None`, each loop iteration:

    - `tracking_ready = last_msg["initialized"]`; with `n_targets == 0` also `last_msg["n_detected"] == 0`
      (legacy empty-arena controls). The tracker sets `initialized` once it has seen exactly `n_targets` blobs
      for its `min_detection_counts` frames.
    - `experiment.start_on: immediate` skips the wait (default `tracking`).
    - Not ready: an empty scene is published (`started: False`, `frame_id: -1`), `progress[1]` = detected count,
      status `waiting for tracking (nd/n detected, Ns)` once a second.
    - `experiment.init_timeout_s` (default 300; 0 or null = wait forever) exceeded:
      `result.reason = "init_timeout"`, `result.error` = the message above, a `tracking_init_timeout` event
      (`n_detected`, `n_targets`, `waited_s`), `ctx.stop.set()`. The supervisor marks the run failed.
      Before this existed, a wrong fly count waited forever.
    - Ready: `t0_ns = now_ns()`, event `experiment_started` (`frame_id`). From then on `t = (now − t0)/1e9`.

    The simulator (`sim/engine.py`) starts its clock at 0 instead of at tracking initialisation.

## The update loop

!!! user "In plain words"
    Every time the tracker finishes a camera frame (about 108 times a second on the rig), the experiment gets
    the new fly positions and draws a new picture. If tracking ever stalls, the experiment still updates at
    least 60 times a second with the last known positions, so the stimulus never freezes (moving gratings keep
    moving, timers keep running).

!!! tech "Under the hood"
    ```text
    while not stop:
        msg = sub.poll(timeout_ms = 1000 / min_update_hz)     # newest estimate, or None after ~16 ms
        beat()                                                # heartbeat for the supervisor
        fresh = msg is not None
        ... clock start / init timeout (above) ...
        if fresh: copy estimate fields into the persistent Fly objects
        scene = exp.update(t, flies sorted by id)
        publish scene; log experiment_frames row; log one experiment row per fly
        if exp.is_finished(t) or t >= max_duration_s: finish
    ```

    - **Latest-only input.** `estimates` is a PUB/SUB channel with `CONFLATE`: if the experiment is slower
      than the tracker for a moment, stale results are dropped and it always acts on the newest.
    - **Fallback timer.** `experiment.min_update_hz` (default 60): with no new message the poll times out and
      `update` runs anyway on the previous fly state (`fresh = False` in the logged rows).
    - **Fly objects** persist per tracker id (`Fly.state` survives across updates). The estimate fields are
      mapped as `x_mm→x`, `y_mm→y`, `velocity_mm_s→speed`, `velocity_smooth_mm_s→speed_smooth`,
      `future_x_mm→future_x`, `future_y_mm→future_y`, and `detected`, `frames_missing`, `heading`, `angle`,
      `angle_smooth`, `direction`, `direction_smooth`, `angular_velocity_smooth` unchanged. Pixel fields are not
      passed: experiments work in mm only.
    - **Progress** for the console: `ctx.progress = [t, n_detected, started]`.
    - **Status line** once a second from `exp.status(t, flies)` (stage log and console), and `StageStats` every 5 s:
      `[experiment] rate=109.3Hz work=0.31ms max=0.99ms seq=5498` (real rig, empty arena, 2026-11-28).

## The scene message

What the experiment sends to the renderer on every update: the shapes and colours to draw, in arena millimetres, tagged with the camera frame and timestamps they were computed from. The renderer always draws the newest one.

!!! tech "Under the hood"
    One single-part message per update on the `scene` channel (PUB/SUB, `CONFLATE`; multipart would break with
    CONFLATE):

    | key | meaning |
    |---|---|
    | `seq` | update counter of this stage |
    | `frame_id` | camera frame the fly positions came from (−1 before tracking) |
    | `t_cam_ns`, `t_host_ns`, `t_track_ns` | that frame's exposure (camera clock), arrival on the host and tracking timestamps |
    | `t_logic_ns` | when `update` returned |
    | `started` | false while waiting for tracking |
    | `verts` | `Scene.pack()`: float32 `(n, 6)` = `[x_mm, y_mm, r, g, b, a]`, triangle list |

    Scenes are small: at most **163 kB** (closed-loop trail, thick variant), packed in **≤ 0.12 ms**. The
    renderer carries `seq`/`frame_id`/timestamps into every `render` row, so each flip can be traced back to
    the camera frame and update that produced it. If no new scene arrives for `display.stale_scene_ms` (250 ms),
    the renderer logs `scene_stale` (see [Renderer](renderer.md)).

## What is logged { #what-is-logged }

!!! user "In plain words"
    Two tables in `data.h5` come from this stage: **`experiment`** has one row per fly per update (what the
    experiment computed for that fly), **`experiment_frames`** has one row per update (which segment was on and
    with which settings). Both carry the camera `frame_id`, so they can be joined with the tracking and the
    videos.

**Under the hood.**

**`experiment_frames`** (one row per update):

| column | meaning |
|---|---|
| `seq` | update counter |
| `frame_id` | camera frame the update used (−1 if none yet) |
| `fresh` | true if this update was triggered by a new tracking result; false for a fallback-timer tick |
| `t` | experiment time (s since the clock started) |
| `t_logic_ns` | monotonic ns when `update` returned |
| `n_vertices` | vertices in the scene |
| `t_cam_ns`, `t_host_ns` | exposure start (camera clock) and host arrival of the frame used |
| … | `exp.frame_record(t)`: by default `segment_index`, `segment`; experiments add more (trail: `show`, `radius`, `n_rings`, `width`, `mode`, `lasso`, `background_r/g/b`; strip: `condition`, `stimulus_mode`) |

**`experiment`** (one row per fly per update): `seq`, `frame_id`, `fresh`, `t`, `id`, then `exp.fly_record(fly)`.

**`events`** from this stage (`source = experiment`): `experiment_setup`, `segment_order` (counterbalanced
experiments), `experiment_started`, `segment` (from `Experiment.entered`), `tracking_init_timeout`,
`experiment_finished` (`t`, `reason`), plus anything the experiment logs with `ctx.log_event`.

Real excerpt (synthetic test run of `trail/closed_loop_trail/blueback`, `--fit-duration 20`, 4 flies):

```text
experiment_frames  {'seq': 1019, 'frame_id': 1026, 'fresh': True, 't': 9.952, 't_logic_ns': 3892654066192704,
                    'n_vertices': 2307, 't_cam_ns': 3892654060136194, 't_host_ns': 3892654060156725,
                    'segment_index': 1, 'segment': 'stim', 'show': True, 'radius': 50.0, 'n_rings': 1,
                    'width': 5.0, 'mode': 'visible', 'lasso': True, 'background_r': 0.0, 'background_g': 0.0,
                    'background_b': 1.0}
experiment         {'seq': 1019, 'frame_id': 1026, 'fresh': True, 't': 9.952, 'id': 2, 'in_task': False,
                    'engaged': False, 'on_stimulus': False, 'distance_from_trail': 5.73,
                    'time_since_last_encounter': 4.37, 'red_at_position': 0.0, 'green_at_position': 0.0,
                    'blue_at_position': 1.0, 'engagement_path': <30 × 2 array>}
```

2011 update rows in 20 s (100.5 Hz with the synthetic camera at 100 fps), 99.75 % of them `fresh`.

Column types are fixed by the logger from the first rows (widest type per field; see
[Logger & HDF5 tables](logger.md)). Rows are sent with `NOBLOCK`: if the logger falls behind and the
200 000-row send queue is full, rows are **dropped and counted** per topic; the stage logs
`log rows dropped: N {topic: n}` at exit, and the summary lists them in `summary.json: log_rows_dropped`
(empty `{}` on a normal run).

## Fly-state age { #fly-state-age }

!!! user "In plain words"
    `fly_state_age_ms` in `summary.json` says how old the fly positions were (counted from the moment the
    camera started exposing the frame) when the experiment decided what to draw. Smaller is better; it is part
    of the total delay between a fly moving and the stimulus reacting.

!!! tech "Under the hood"
    `analysis/summary.py` uses the `t_cam_ns` of every `experiment_frames` row, converts it to the host clock
    with the camera clock sync (`logs/camera_clock.json`, `TimestampLatch` at start and end), and reports
    percentiles of `t_logic_ns − exposure_start_host`. It needs the Basler camera's clock sync, so it is
    absent for synthetic and replay runs. Exposure start → frame on host is 18.2 ms p50 on the real rig;
    tracking adds ~5 ms. See [Performance & latency](performance.md).

## Ending the run and `experiment_result.json`

!!! user "In plain words"
    When the schedule is over, the experiment stage asks everything to stop. It writes a small file,
    `experiment_result.json`, saying how the experiment ended. The supervisor uses it to decide whether the
    run **completed**, was **stopped**, **truncated** or **failed**.

!!! tech "Under the hood"
    | `reason` | when | run status (`RunSession.record_outcome`) |
    |---|---|---|
    | `schedule_complete` | `exp.is_finished(t)` | `completed` (unless a stage failed or the operator stopped) |
    | `max_duration` | `t ≥ experiment.max_duration_s` (`--duration`) | `truncated` |
    | `stopped` | the stop event was set by someone else (Stop button, Ctrl+C, another stage failing) | `stopped` (or `failed` if a stage failed) |
    | `init_timeout` | tracking never initialised | `failed` |
    | `error` | `update`/`frame_record`/`fly_record` raised (`error` = repr) | `failed`; the exception is re-raised so the stage exits non-zero |

    The file also has `t_end_s` (null if the clock never started), `schedule_total_s` and `started`.
    It is written in a `finally:` block; then `exp.teardown()` runs (errors logged, not raised) and the sockets close.

    ```json title="experiment_result.json (synthetic test run)"
    {
      "reason": "schedule_complete",
      "t_end_s": 20.00229122,
      "schedule_total_s": 20.0,
      "started": true
    }
    ```

## Code snapshot: `experiment_source/` and `MANIFEST.json`

!!! user "In plain words"
    Before the run starts, a copy of the experiment's code and settings is saved in the session folder. Months
    later you can still see exactly what ran. The short fingerprint `code_hash` (12 characters, in
    `metadata.json` and the dataset's `runs.csv`) changes whenever that code changes.

!!! tech "Under the hood"
    `prepare_run` calls `registry.snapshot(exp_id, <session>/experiment_source, REPO_ROOT)` before any stage
    starts. It copies the leaf folder (all variant files, no `__pycache__`), every `.py`/`.yaml`/`.md` file of
    each family folder above it, and `experiments/__init__.py`, keeping paths, then writes `MANIFEST.json`:

    ```json title="experiment_source/MANIFEST.json (excerpt)"
    {
      "experiment": "trail/closed_loop_trail/blueback",
      "config": "trail/closed_loop_trail/blueback.yaml",
      "files": {
        "__init__.py": "eaf143e6…",
        "trail/__init__.py": "b8287100…",
        "trail/legacy_parity.py": "95ea3dd6…",
        "trail/task.py": "86502861…",
        "trail/closed_loop_trail/blueback.yaml": "bb2c4752…",
        "…": "…"
      }
    }
    ```

    `code_hash = sha256(json.dumps(files, sort_keys=True))[:12]` (`run/session.py: manifest_hash`), stored in
    `metadata.json` for dataset runs. The framework code (`src/flyclopszero`) is covered by `session.json: git`
    (commit, branch, dirty flag, diff hash and files) and `source_diff.patch` / `source_untracked.tar.gz`.

## Configuration keys

The few `experiment.*` settings every experiment shares: how many flies to wait for, the random seed, and time limits. Everything else under `experiment:` belongs to the individual experiment.

| key | default | meaning |
|---|---|---|
| `experiment.n_targets` | 1 | flies the tracker must find before the clock starts; 0 = wait for an empty arena |
| `experiment.seed` | `int(time.time())` | `ctx.rng` seed; recorded in `experiment_setup.json` |
| `experiment.start_on` | `tracking` | `immediate`: start the clock without waiting for tracking |
| `experiment.min_update_hz` | 60 | fallback update rate |
| `experiment.max_duration_s` | — | hard cap (`--duration`) |
| `experiment.init_timeout_s` | 300 | seconds to wait for tracking initialisation; 0 = forever |
| `experiment.fit_duration_s` | — | compress the schedule (`--fit-duration`) |

These are `EXPERIMENT_FRAMEWORK_KEYS` in `src/flyclopszero/utils/config_schema.py`: `--set` accepts them even
when the experiment's YAML does not list them. All other `experiment.*` keys belong to the experiment
([Writing a new experiment](../experiments/writing.md#step-3-the-config)).

## Failure modes

What you see when the experiment stage goes wrong, and what happens to the run.

| symptom | cause | what happens |
|---|---|---|
| console stuck at "waiting for tracking (k/n detected)" | fly count on the form ≠ flies in the arena; fly at the edge or on the lid; IR backlight off | after `init_timeout_s` the run fails with `init_timeout` |
| run fails immediately at start | exception in `setup()` (bad config value, missing key) | stage never ready; traceback in `logs/experiment.log` |
| run fails mid-way with reason `error` | exception in `update` / `fly_record` / `frame_record` | stop for all stages; `experiment_result.json: error`; traceback in the log. Test it in the [simulator](../user-guide/simulator.md) first |
| `scene_stale` events | the experiment stage stalled or died (no scene for 250 ms) | renderer freezes or blanks per `display.stale_scene_policy` |
| `log_rows_dropped` non-empty | logger could not keep up | rows counted, not silently lost |
| stage stopped/killed | (fault matrix: `FCZ_FAULT=experiment:<raise|stop|kill>:<s>`) | supervisor detects the missing heartbeat / exit, ends the run as failed and names the stage |

## See also

- [Experiments overview](../experiments/index.md) · [Writing a new experiment](../experiments/writing.md)
- [Architecture](architecture.md) · [Frames & messages](frames-and-messages.md) · [Tracker stage](tracker.md) · [Renderer stage](renderer.md) · [Logger & HDF5 tables](logger.md)
- [Supervisor & shutdown](supervisor.md) · [Performance & latency](performance.md) · [Testing & fault matrix](testing.md)
- [Run console](../user-guide/run-console.md) · [Experiment simulator](../user-guide/simulator.md) · [Datasets & groups](../user-guide/datasets.md)
- API: [experiments](../reference/api/experiments.md) · [stimulus](../reference/api/stimulus.md) · [processes](../reference/api/processes.md)
