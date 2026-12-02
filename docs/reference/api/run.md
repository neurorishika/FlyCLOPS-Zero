# run

!!! user "In plain words"
    The part that runs an experiment from start to end. The run console window you use every day is also here: a
    friendlier front end to the same code. How to use it: [Run console](../../user-guide/run-console.md).

From start to end it:

1. makes the session folder;
2. switches the IR backlight and LED panel;
3. starts the seven stage programs and watches that they stay healthy;
4. shuts them down in the right order and writes the summary.

## Overview

- **`run.session`**: Prepares, starts, watches and stops one run; both the run console and the command line use it. The supervisor. `prepare_run(exp_id, overrides, root, pre=None)` loads and overrides the config, loads the calibration (ROI check for a Basler camera, sha1 recorded in `cfg["_calibration_sha1"]`), creates the session folder (dataset run: `<dataset>/<group>/<run_tag>/` with `metadata.json` and balancing history; test run: `_unassigned/<stamp>_<experiment>[_<name>]/`) and snapshots the experiment source. Nothing is started. `RunSession.start()` creates the rings, switches hardware (`setup_hardware`) and spawns the stages (`build_stages`); `poll()` supervises (heartbeats, exits) and returns `False` once stopping; `finish()` does the ordered shutdown, summary and run status; `postprocess()` writes `data_legacy.h5` and the overlay video.

    *Key names:* `prepare_run`, `RunSession`, `apply_overrides`, `build_stages`, `setup_hardware`, `teardown_hardware`, `git_info`, `manifest_hash`

- **`run.console`**: The run console window you use every day. The run console (PySide2): `Console` main window with setup → run → review pages, `LiveView` (tracker debug image + stimulus inset), `Timeline` (segments with cursor), `RunPanel` (clock, progress, stage health, log, Stop). Shutdown and post-processing run in worker threads (`run_in_thread`). It only *reads* what the stages already share.

    *Key names:* `Console`, `LiveView`, `Timeline`, `RunPanel`, `run_in_thread`, `main`

`apply_overrides` maps the command-line options (`camera`, `replay`, `preview`, `headless`, `no_record`,
`duration`, `fit_duration`, `n_targets`, `set`) onto the config; see [Configuration keys](../configuration.md)
for the merge order. Shutdown rules (heartbeat stall `SHUTDOWN_STALL_S` = 15 s, join timeouts, exit-code
re-check), the parent watch and the fault matrix: [Supervisor & shutdown](../../technical/supervisor.md).

!!! safety "Safety"
    With `camera.type: basler` (the default), `RunSession.start()` switches the real IR backlight (Kasa plug) and LED
    panel and opens the projector. The synthetic and replay cameras skip the hardware.

## Example: drive a run from Python

This is what `scripts/run_experiment.py` does for a test run. It runs headless with the synthetic camera, so it
needs no hardware.

```python title="session_demo.py"
import time
from flyclopszero.datasets.store import DataRoot
from flyclopszero.run.session import prepare_run

def main():
    root = DataRoot("/tmp/demo_data")                       # test runs go to <root>/_unassigned/
    overrides = {"camera": "synthetic", "headless": True, "no_record": True, "fit_duration": 8}
    run = prepare_run("strip/gradient_motion", overrides, root)  # pre=None: a test run, no metadata
    run.start()                                             # rings, hardware (none here), stage processes
    while run.poll():                                       # supervision; False once stopping
        time.sleep(0.2)
    result = run.finish()                                   # ordered shutdown, summary, run status
    print(result.get("status"), run.session_dir)

if __name__ == "__main__":                                  # (1)!
    main()
```

1. Required. The stages are started as new Python processes that re-import the main module; without the guard each
   of them would start its own run.

The end of its output (the summary and events are printed by the supervisor):

```text
  event experiment:segment {"index": 2, "name": "burn_in", "params": {}}
  event experiment:experiment_finished {"t": 8.002060054, "reason": "schedule_complete"}
  event camera:camera_stopped frames=845 gaps=0
========================================================================
run completed (schedule_complete)
completed /tmp/demo_data/_unassigned/20261130_120735_strip-gradient_motion
```

::: flyclopszero.run.session

::: flyclopszero.run.console
    options:
      show_source: false

## See also

- [Command line: `run_experiment.py`](../cli.md#run_experimentpy).
- [Supervisor & shutdown](../../technical/supervisor.md), [Architecture](../../technical/architecture.md).
- [processes](processes.md), [datasets](datasets.md).
