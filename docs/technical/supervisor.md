# Supervisor & shutdown

!!! user "In plain words"
    The **supervisor** is the "manager" program of a run. It starts the stage programs, keeps an eye on them, and
    shuts them down **in a fixed order** so the videos and `data.h5` are always complete and readable. You never
    start it by hand: the run console and `scripts/run_experiment.py` use it.

What it does, in order:

1. creates the session folder and switches on the IR backlight;
2. starts the seven stage programs;
3. keeps an eye on them: if one stops answering or crashes, it stops the run;
4. at the end (schedule finished, **Stop** pressed, ++ctrl+c++, or a failure) shuts the stages down in a fixed
   order;
5. switches the backlight off and writes the run's outcome.

!!! tech "Under the hood — at a glance"
    - **Source:** `scripts/run_experiment.py`, `src/flyclopszero/run/session.py`, `src/flyclopszero/core/runtime.py`, `src/flyclopszero/io/power.py`, `src/flyclopszero/io/led.py`, `scripts/fault_matrix.py`
    - **API reference:** [run](../reference/api/run.md), [core](../reference/api/core.md), [io](../reference/api/io.md)
    - **Config sections:** `experiment:`, `rig:`, `camera:`, `display:`, `hardware:`, `calibration:`, `logging:`, `realtime:` — see [Configuration keys](../reference/configuration.md)
    - The sections below give the algorithms, parameters, failure modes and measured numbers.

Source: `src/flyclopszero/run/session.py` (supervisor), `src/flyclopszero/core/runtime.py` (per-stage plumbing),
`scripts/run_experiment.py` (terminal loop and signal handlers), `src/flyclopszero/io/power.py`,
`src/flyclopszero/io/led.py`.

## Life of a run

Every run, whether started from the run console or the terminal, goes through the same five calls: prepare, start, watch, finish, post-process. Knowing them helps you read the terminal output and the stage logs when something goes wrong.

```python
from flyclopszero.run.session import prepare_run

run = prepare_run(exp_id, overrides, root, pre=pre)   # session folder + metadata; nothing started
run.start()                                           # rings, hardware, stage processes
while run.poll(): ...                                 # supervision; False once stopping
run.finish()                                          # ordered shutdown, summary, run status
run.postprocess()                                     # legacy export, overlay video, then lock the session
```

`postprocess()` ends with `datasets.store.lock_session(session_dir)`: every file in the session folder becomes
read-only (write bits removed) except the top-level `metadata.json`, and it reports
`session locked (N files read-only; metadata.json stays writable)` (or `(session lock skipped: …)`). This happens for
every run: after the console review, after `auto_review` for `--metadata` runs, and for test runs.
`python scripts/datasets.py unlock|lock SESSION_DIR` reverses or repeats it.

The terminal path (`run_cli` in `scripts/run_experiment.py`) polls every 0.2 s and prints a status line every 2 s;
the run console (`run/console.py`) calls the same methods from a Qt timer and runs `finish()` / `postprocess()` in
worker threads.

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}, "sequence": {"actorFontSize": 16, "messageFontSize": 16, "noteFontSize": 16}}}%%
sequenceDiagram
    participant S as Supervisor
    participant L as logger
    participant St as other stages
    participant C as camera
    S->>S: 1. prepare_run
    S->>S: 2. start
    S->>L: 3. spawn logger
    S->>C: 4. spawn camera
    S->>St: 5. spawn other stages
    St-->>S: 6. set_ready
    C->>C: 7. open camera, ready
    C->>C: 8. stream frames
    loop 9. poll()
        S->>S: exit codes, heartbeats
    end
    Note over St: 10. stop at schedule end
    S->>C: 11. stop, join in order
    S->>L: 12. logger_stop
    S->>S: 13. finish
```

1. `prepare_run`: config, calibration (sha1), session folder, experiment snapshot.
2. `start`: create shm rings, `session.json`, IR backlight + LED panel.
3. Spawn the logger, wait ≤ 10 s for it to be ready.
4. Spawn the camera.
5. Spawn tracker, experiment, renderer, recorders.
6. Each stage calls `set_ready`.
7. The camera opens the camera, calls `set_ready`, then `wait_all_ready` (≤ 120 s).
8. The camera does the clock sync and streams frames.
9. `poll()` loop: exit codes, heartbeats (> 10 s stale = failure).
10. The experiment sets `stop` when the schedule ends.
11. `stop` → join the stages in `STAGE_ORDER`.
12. `logger_stop` → drain, close `data.h5`.
13. Hardware off, close rings, `summary.json`, `metadata.json` run status.

### `prepare_run`

Everything that can be checked before any hardware is touched: the config, the calibration, the session folder and, for dataset runs, the metadata. A mistake found here stops the run before the backlight comes on.

- Loads the config (`config.yaml` + experiment YAML + overrides, validated) and applies command-line style
  overrides (`apply_overrides`: `camera`, `replay`, `preview`, `headless`, `no_record`, `duration` →
  `experiment.max_duration_s`, `fit_duration` → `experiment.fit_duration_s`, `n_targets`, `set`).
- Loads the calibration named by `rig.calibration` (already resolved through the calibration store by
  `load_rig_config`; normally the store's active entry, with its camera ROI and experiment exposure put into
  `cfg["camera"]`). Without a store it raises `calibration: no calibration store at '…' (rig.state_dir)`. For a Basler
  camera, `Calibration.check_camera_roi` refuses a camera ROI that does not match the calibration. Stores the
  calibration file's SHA-1 in `cfg["_calibration_sha1"]`.
- **Dataset run** (`pre` given): checks the dataset's experiment, assigns date/time/run number and the run tag, checks
  that the group is part of the dataset, loads the counterbalancing history for the balance cell, creates
  `<data_dir>/<dataset>/<group>/<run_tag>/logs/` and writes `metadata.json` (with `code_hash`). See
  [Datasets internals](datasets.md).
- **Test run** (`pre=None`): creates `<data_dir>/_unassigned/<YYYYmmdd_HHMMSS>_<experiment>[_<name>]/logs/`
  (`data_dir` = `/mnt/sda1/FlyCLOPS-data` on the rig).
- Snapshots the experiment source into `experiment_source/` with `MANIFEST.json`.
- Copies the calibration into the session folder as `calibration.h5` and checks its SHA-1
  (`calibration copy in … differs from …` otherwise); `rig.calibration_original` keeps the store path and
  `rig.calibration` now points at the copy, so every stage loads the session's own file. `session.json` records
  `calibration.id` (store id) and `calibration.original`.

Nothing runs yet; `prepare_run` returns a `RunSession`.

### `RunSession.start`

Sets up the shared memory, switches on the rig hardware and starts the stage programs, the logger first so that nothing logged early is lost.

1. Creates the shared-memory rings: `camera` (`camera.height × camera.width` uint8, `camera.ring_slots` slots,
   default 128) and, if the stimulus recorder is enabled, `stimulus` (`display.thumb_size` RGB, 120 slots). Names are
   `fcz_<pid>_<ms>_cam` / `_stim` in `/dev/shm`.
2. Writes `session.json` (experiment, dataset, run tag, start time, `wall_ns_at_monotonic0`, host, Python version,
   `git` info, calibration summary, argv, full config).
3. **Hardware** (`setup_hardware`): only when `camera.type` is `basler`; synthetic and replay runs never touch it.
   See [Hardware: IR backlight and LED panel](#hardware-ir-backlight-and-led-panel). If it raises, the rings are
   closed and the run ends with exit code 1.
4. Builds the `ProcessContext` and spawns one `spawn`-context process per stage, **logger first** (the supervisor
   waits up to 10 s for it to be ready, so no early row is lost), then camera, tracker, experiment, renderer and the
   enabled recorders.

### The `ProcessContext`

The shared "notice board" every stage can read and write: the stop flag, the ready flags, the heartbeats and the one-line status the console shows for each stage.

One picklable object (`core/runtime.py`) passed to every stage:

| field | type | purpose |
|---|---|---|
| `stop` | `mp.Event` | set once by anyone: producers stop, consumers drain and exit |
| `ready[name]` | `mp.Event` per stage | set by the stage when initialised |
| `heartbeat` | `mp.Array('d')` | per-stage `time.monotonic()` of the last `ctx.beat(name)` |
| `logger_stop` | `mp.Event` | set by the supervisor only after every producer has exited |
| `status[name]` | `mp.Array('c', 160)` | one-line human status per stage (console "pipeline health", terminal line) |
| `progress` | `mp.Array('d', 3)` | experiment clock (s), flies detected, clock started (0/1) |
| `addresses` | dict | ZMQ IPC endpoints: `estimates`, `scene`, `log`, `debug` |
| `rings` | dict | `RingSpec` of each shared-memory ring |
| `config`, `session_dir`, `stage_names` | | |

### The ready barrier

The camera waits until every other stage has finished starting before it sends the first frame. That is why a slow start never costs frames at the beginning of a run.

Every stage calls `ctx.set_ready(name)` once its sockets, calibration, GL context, experiment etc. are set up. The
**camera** opens the device, sets its own ready flag, then calls `ctx.wait_all_ready(timeout=120)` and starts
streaming only when every other stage is ready. So no stage misses the first frames, and a slow start (GL
context, numba warm-up in `TrailTask.__init__`) never shows up as dropped frames. If the barrier times out, or `stop`
is set while waiting (a stage died during start-up), the camera logs `not all stages became ready; aborting` and
sets `stop`.

### Supervision: `poll()`

While the run is going, the supervisor checks about five times a second that every stage is still alive and still answering. A stage that crashes, or goes silent for more than 10 s, ends the run as `failed` with the stage named.

Called every ~0.2 s. For each stage, in order:

- **Unexpected exit**: a process that is not alive while the run is running →
  `failure = "stage <n> exited unexpectedly (code <c>); see logs/<n>.log"`, `exit_code = 1`, `stop` set.
- **Heartbeat timeout**: a stage that is ready and whose heartbeat is more than **10 s** old →
  `failure = "stage <n> stopped responding (<s>s)"`, `exit_code = 1`, `stop` set.

Each stage beats at least once per loop iteration (the camera per grab, the tracker per frame or 0.5 s timeout,
the renderer per flip, recorders per frame or 0.2 s timeout, the logger per 50 ms receive). The run console's
health display (`stage_health()`) shows `starting` before ready, `stalled` after **3 s** without a heartbeat,
`exited` / `done` after exit.

`poll()` returns `False` as soon as `stop` is set, whether by the experiment (schedule complete, `max_duration_s`,
`init_timeout`), by a stage that failed, by the camera source running out (replay without loop), by **Esc** on the
stimulus window, or by the operator (`request_stop()`).

## Hardware: IR backlight and LED panel

!!! user "In plain words"
    Before the camera starts, the supervisor switches on the infrared backlight (through a smart plug) and checks
    that it really is on. If it cannot, the run does not start, because tracking needs that light. It also sets
    the LED panel to black. At the end it switches the backlight off again.

**IR backlight (Kasa smart plug)**

- **Module:** `io/power.py` `KasaPlug` (python-kasa, 5 s timeouts)
- **Config:** `hardware.ir_backlight.enabled` (true), `.host` (`192.168.0.1`), `.required` (true), `.off_at_end` (true)
- **Behaviour:** `set(True)` switches and **reads the state back**. Not on and `required` → `RuntimeError`, run not started. `required: false` → warning, run continues. Switched off in `teardown_hardware` when `off_at_end`.

**LED panel (WS2812B via `LEDClient.py` on the Pi)**

- **Module:** `io/led.py` `LEDPanel`
- **Config:** `hardware.led_panel.enabled` (true), `.host` (`flyprojection-server`), `.port` (65432), `.rows` (64), `.cols` (8), `.color` (`[0, 0, 0]`), `.autostart` (true), `.ssh_user` (`flyprojection`), `.client_dir` (`ws2812b_controller`)
- **Behaviour:** `connect_or_start`: connect; if refused and `autostart`, start the client over SSH (`start_remote_client`, key login, `sudo -n`, detached, log `~/LEDClient.log` on the Pi) and retry for 15 s; then `fill(color)`. Failure is a warning only (as legacy did). The socket is closed at teardown, which makes the client blank the panel.

The result is recorded in `session.json` → `hardware` (`ir_backlight`: `on` / `FAILED to switch on` /
`error: …`; `led_panel`: `connected, color [0, 0, 0]` / `started, …` / `unavailable: …`).

!!! safety "Safety"
    `hardware.ir_backlight.required: false` lets a run start in the dark: the tracker will see no flies and the run
    ends with `init_timeout` after `experiment.init_timeout_s`. Only use it when the backlight is controlled some
    other way. The calibration wizard switches the backlight itself (`RealRig.set_backlight`).

## Ordered shutdown: `finish()`

!!! user "In plain words"
    Shutting down takes a few seconds to a few minutes (the video encoder must finish). Do not close the terminal
    or kill the program while it says "shutting down…".

The order matters:

1. the camera stops making frames;
2. each stage finishes its work;
3. the data file is closed **last**, after every other stage has handed over its final rows.

1. Record which stages had **already failed** (exit code not 0) and set `stop`.
2. Join the producers in `STAGE_ORDER = [camera, experiment, tracker, renderer, recorder_stimulus, recorder_camera]`
   with `JOIN_TIMEOUT` = 300 s for `recorder_camera`, 120 s for `recorder_stimulus`, 15 s for the others.
   - `_join` waits until the process exits, the timeout expires, **or** its heartbeat is older than
     `SHUTDOWN_STALL_S = 15` s. A stage that is still beating (a recorder flushing ffmpeg) gets its full timeout; a
     stopped or deadlocked one is given up on after 15 s.
   - `_reap`: still alive → `SIGTERM` (its handler only sets `stop` again), wait 5 s; still alive → `SIGKILL`, and
     the stage is added to `killed`.
3. Set `logger_stop`; the logger drains its queue until 0.5 s of silence and closes `data.h5`. Joined with 60 s
   timeout, then reaped the same way.
4. **Re-check every exit code.** A stage that raised sets `stop` itself and may still be in its `finally` block when
   step 1 took its list; once everything is joined, any stage with a non-zero exit code (that was not in the first
   list or killed) also fails the run. Before this check, an exception in the tracker, renderer, recorders or logger
   could end a run with exit 0.
5. Any killed stage → `exit_code = 1` and `failure` gets `stages killed at shutdown: …`.
6. Remove the IPC socket files, `teardown_hardware` (LED socket closed, IR backlight off), close and unlink the shm
   rings.
7. `analysis/summary.py:summarize_session` → `summary.json` and the printed summary (repairs `data.h5` with
   `h5clear -s` first if needed; see [Logger](logger.md#crash-safety-and-repair)). A failure here is printed and
   never loses the session.
8. `record_outcome()` → run status.

Terminal output of a clean run (synthetic, 2026-11-30):

```text
shutting down...
  camera exited (0)
  experiment exited (0)
  tracker exited (0)
  renderer exited (0)
  recorder_stimulus exited (0)
  recorder_camera exited (0)
  logger exited (0)
========================================================================
camera fps (device clock): 100.00
tracker: 816 frames, skipped 35 | frame->tracked ms: p50=8.0 p95=18.4 p99=21.6 max=29.3
...
run completed (schedule_complete)
```

## Run status and exit codes

Every run ends with one status word (`completed`, `truncated`, `stopped` or `failed`), shown in the console and stored in `metadata.json`. It tells you at a glance whether the run can be used: only a `completed` run can count as an included run of a dataset.

`record_outcome()` combines `experiment_result.json` (written by the experiment stage's `finally` block) with the
supervisor's own view:

| `run.status` | when |
|---|---|
| `failed` | `exit_code != 0` (a stage failed, stalled, was killed, hardware setup failed), or `reason` is `error` or `init_timeout` |
| `completed` | `reason == "schedule_complete"` and no operator stop |
| `truncated` | `reason == "max_duration"` (`--duration` / `experiment.max_duration_s` cap reached) |
| `stopped` | anything else: operator stop, Esc, replay source exhausted, no result file |

`run.reason` is the experiment reason, plus ` (operator stop)` and `; <failure>` when relevant, e.g.
`stopped (operator stop)` or `stopped; stage tracker failed (exit code 1); see logs/tracker.log`. For dataset runs
this goes into `metadata.json` → `run` (`status`, `reason`, `exit_code`, `duration_s`, `schedule_s`, `ended_at`,
and a `summary` subset: `camera_fps`, `tracker_frames`, `tracker_skipped`, `missed_vblanks`, `render_frames`,
`camera_video_missing_ids`, `frame_to_flip_ms`), together with the counterbalancing order. Non-interactive dataset
runs (`--metadata`) are then reviewed automatically (`auto_review`: include if completed, else reject with
`reviewed_by: auto`).

**Process exit code** of `scripts/run_experiment.py`: `0` = no stage failed; `1` = failure (stage failure,
stall, kill, hardware or start-up error); `2` = usage or configuration error (unknown config key, unknown experiment, test-run-only flags in a dataset run).

## Signals

What pressing ++ctrl+c++ or closing the terminal does to a running experiment. Press ++ctrl+c++ **once** and wait while the data is finalised; a second press kills the stages and can leave files incomplete.

| signal | effect |
|---|---|
| ++ctrl+c++ (SIGINT), first | `request_stop()`: `interrupted = True`, `stop` set → normal ordered shutdown; status `stopped` |
| ++ctrl+c++, second | `kill()`: SIGKILL every live stage (data may be incomplete; see the parent watch below) |
| SIGTERM | same as the first ++ctrl+c++ |
| SIGHUP (terminal closed) | same, and stdout/stderr are redirected to `logs/supervisor.log` so the shutdown messages are kept |

Stages ignore SIGINT (`init_stage` sets `SIG_IGN`: the supervisor owns ++ctrl+c++) and treat SIGTERM as "set
`stop`". Before SIGTERM/SIGHUP were handled, a closed terminal killed the supervisor at once: no ordered shutdown,
backlight left on, orphaned stages holding the camera ring.

## When the supervisor itself dies: the parent watch

If the supervisor program is killed or crashes, every stage notices within about a second and shuts itself down, so the camera is released and `data.h5` is still closed properly.

Stages are not daemonic (they must be able to finish their files), so a SIGKILLed or crashed supervisor would leave
them running forever. Each stage therefore starts a **parent-watch thread** in `init_stage` (`_start_parent_watch`):

1. Once per second it checks `os.getppid()`.
2. When the parent is gone it logs `supervisor (pid N) is gone; stopping this stage` and sets `stop`.
3. The **logger** additionally waits a 10 s grace period for producers to drain, then sets `logger_stop` itself and
   closes `data.h5` normally.
4. The recorders stop after `DRAIN_IDLE_S` without frames (see [Recorder](recorder.md#draining-after-stop)).

No `/dev/shm` ring is left behind (the fault matrix checks this); a stale segment with the same name would in any
case be unlinked when a ring of that name is next created (`FrameRing(create=True)`).

## Calibration identity check

Every stage that needs the calibration checks that it loads exactly the file the run was prepared with, so the tracker, the experiment and the projector can never use different calibrations in one run.

`prepare_run` stores the SHA-1 of the calibration file; each stage that needs geometry (tracker, experiment,
renderer) loads it with `calibration.model.load_run_calibration(cfg)`, which raises

```text
RuntimeError: calibration <path> changed since the run was prepared (sha1 <a> != <b>); not starting
```

if the file differs. The stage fails before ready, `stop` is set and the run ends `failed`. So all stages always agree
on geometry. Since 2026-11-30 `rig.calibration` is the session's own copy (`<session>/calibration.h5`), so activating
another calibration while a run starts no longer triggers this.

## Per-stage plumbing: `init_stage`

The common start-up every stage program runs: its own log file, crash tracebacks, CPU and priority settings. When a stage fails, `logs/<stage>.log` in the session folder is the first place to look.

Every stage's `main(ctx)` starts with `log = init_stage(ctx, NAME)` (`core/runtime.py`), which:

- opens `logs/<name>.log` (level `logging.level`, default `INFO`) and redirects stdout/stderr into it;
- enables `faulthandler` into `logs/<name>.crash` (native crashes still leave a traceback; the file is usually empty);
- installs an excepthook that logs uncaught exceptions as `CRITICAL`;
- ignores SIGINT; SIGTERM sets `stop`;
- applies `realtime.cpu_affinity[name]`, `realtime.nice[name]` and `realtime.sched_fifo[name]` (see
  [Performance › Real-time scheduling](performance.md#real-time-scheduling));
- starts the parent watch and arms fault injection.

Each stage's loop is wrapped in `try: … except: log.exception(...); ctx.stop.set(); raise` and a `finally` that
closes its ring, sockets and files, so an exception both stops the run and exits with code 1.

`StageStats` logs `[<stage>] rate=…Hz work=…ms max=…ms …` every 5 s; `RateLimiter` limits repeated warnings.

## Fault injection: `FCZ_FAULT`

A developer tool that breaks one stage on purpose during a test run, to prove that the run still ends cleanly with its data saved. It does nothing unless the `FCZ_FAULT` variable is set; experiments never need it.

```bash
FCZ_FAULT=tracker:raise:6 python scripts/run_experiment.py strip/gradient_motion --camera synthetic --headless --duration 20
```

`FCZ_FAULT="<stage>:<raise|stop|kill>:<seconds>"` arms a fault in that stage (`_arm_fault`); the first
`ctx.beat()` after `<seconds>` from stage start fires it once (`_inject_fault`): `raise` = `RuntimeError` in the
loop, `stop` = SIGSTOP (a stall: heartbeat timeout, then terminate, then kill), `kill` = SIGKILL. It is inert unless
the variable is set.

`scripts/fault_matrix.py` (~6 min, synthetic, hardware-free) runs every stage × fault and checks that each run ends
`failed`, names the stage, leaves no stage process and no `/dev/shm` ring, and leaves `data.h5` (opened without
repair) and both mp4s readable. Result 2026-11-30: 21/21 clean. Before it existed, a stopped or killed camera kept
its recorder alive forever and orphaned it with ffmpeg after the supervisor died. See [Testing](testing.md).

```bash
python scripts/fault_matrix.py [--stages camera,tracker] [--faults raise,stop,kill] [--at 6] [--json out.json] [--keep]
```

## Failure modes and what the operator sees

The messages you may see when a run goes wrong, and the status the run ends with.

| what happens | console / terminal | run status |
|---|---|---|
| a stage raises | `!! stage tracker exited unexpectedly (code 1); see logs/tracker.log` | failed |
| a stage hangs > 10 s | `!! stage renderer stopped responding (11s)` | failed |
| a stage ignores stop at shutdown | `renderer: no heartbeat for 15s`, `renderer did not exit; terminating`, maybe `!! renderer still alive; killing` | failed (`stages killed at shutdown: renderer`) |
| IR backlight cannot be switched on | `error: IR backlight unavailable (...)` | failed (nothing started) |
| LED panel unreachable | `warning: LED panel unavailable: ...` | unaffected |
| calibration file changed | stage log: `calibration ... changed since the run was prepared` | failed |
| flies never detected | experiment: `tracking did not initialise in 300 s: k of n flies detected ...` | failed (`init_timeout`) |
| operator Stop / ++ctrl+c++ | `Ctrl+C: stopping (data is being finalised; press again to force)` | stopped |

## See also

- [Architecture](architecture.md), [Frames & messages](frames-and-messages.md)
- [Testing & fault matrix](testing.md)
- [Run console (GUI)](../user-guide/run-console.md), [Troubleshooting](../user-guide/troubleshooting.md)
- [Command line](../reference/cli.md), [Configuration keys](../reference/configuration.md) (`hardware.*`, `realtime.*`)
- API: [run](../reference/api/run.md), [core](../reference/api/core.md), [io](../reference/api/io.md)
