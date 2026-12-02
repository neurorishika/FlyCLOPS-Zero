# sim

!!! user "In plain words"
    The experiment simulator: it runs an experiment's real code with pretend flies, to check an experiment *before*
    spending flies on it. It does **not** predict how flies react to a stimulus. How to use the window:
    [Experiment simulator](../../user-guide/simulator.md).

- The pretend flies walk, stop and follow the wall the way real flies did in darkness recordings.
- Questions it answers: are the segments in the right order, does the drawing look right, does the task logic fire?

## Overview

- **`sim.flymodel`**: The "model fly": how simulated flies walk, stop, turn and keep their distance, learnt from real recordings. The baked fly model (JSON in `assets/fly_models/`) and a vectorised simulator of N flies in a circular arena: walk/stop bouts from measured duration quantiles, speed and angular velocity as Gaussian-copula OU processes, wall following, neighbour-distance heading pull/repulsion and stop/start hazard. Produces the same `Fly` fields as the tracker.

    *Key names:* `FlyModel` (`load`), `FlySim`, `measure`, `simulate_frames`

- **`sim.bake`**: Learns ("bakes") that model fly from recorded runs. Fits ("bakes") a `FlyModel` from recorded tracking: legacy sessions (`data.h5:/data`, px, ~22 Hz) and FlyCLOPS-Zero sessions (`/tracking`, mm). Implausible sessions and jump frames are excluded. Driven by `scripts/bake_fly_model.py`.

    *Key names:* `load_session`, `bake`

- **`sim.engine`**: Runs an experiment with model flies instead of real ones, faster than real time, to check its design. `SimRun`: the experiment's own class and config driven by `FlySim`, no hardware, at any speed. Tallies `fly_record` per segment (booleans as fraction of fly-time, numbers as means), records events, honours `fit_duration_s`, and stops with time + traceback on an exception in experiment code.

    *Key names:* `SimRun` (`advance_to`, `finished`, `summary_text`)

- **`sim.viewer`**: The simulator window where you watch the model flies and the stimulus. The simulator window (PySide2): rasterised scene with flies, clock, speed 1×–max, clickable timeline, records, events, per-segment summary.

    *Key names:* `SimWindow`, `SeekTimeline`, `open_window`

- **`sim.launcher`**: The simulator launcher where you pick an experiment to simulate (desktop icon
  **FlyCLOPS Simulator**). Experiment tree with filter, details from `registry.describe`, dataset picker,
  flies/seed/overrides, *Open simulator* (`SimWindow`) and *Quick check* (a `SimRun` to the end in a thread).

    *Key names:* `SimLauncher`, `open_launcher`, `parse_overrides`

Model fit numbers and design: [Simulator internals](../../technical/simulator.md).

## Example: a headless simulation

```python title="Simulate strip/gradient_motion with 3 model flies"
from flyclopszero.sim.engine import SimRun
from flyclopszero.sim.flymodel import FlyModel

run = SimRun("strip/gradient_motion", FlyModel.load("assets/fly_models/darkness_baseline.json"), n_flies=3)
while not run.finished:
    run.advance_to(run.t + 60.0)          # experiment seconds
print(run.summary_text())
```

```text
strip/gradient_motion: simulated 1260 / 1260 s with 3 model flies (darkness baseline (legacy recordings))
  grating              600 s  distance_from_centerline 28.13, on_strip 0.24, red_at_position 0.50, green_at_position 0.00, blue_at_position 0.00
  gradient             600 s  distance_from_centerline 34.17, on_strip 0.12, red_at_position 0.13, green_at_position 0.00, blue_at_position 0.00
  burn_in               60 s  distance_from_centerline 35.73, on_strip 0.15, red_at_position 0.00, green_at_position 0.00, blue_at_position 0.00
  events: segment_order x1, segment x3, experiment_finished x1
```

The same, from the command line: `python scripts/simulate_experiment.py strip/gradient_motion --n-flies 3 --no-ui`
([Command line](../cli.md#simulate_experimentpy)).

::: flyclopszero.sim.flymodel

::: flyclopszero.sim.bake

::: flyclopszero.sim.engine

::: flyclopszero.sim.viewer

::: flyclopszero.sim.launcher
    options:
      show_source: false

## See also

- [Experiment simulator (GUI)](../../user-guide/simulator.md), [Simulator internals](../../technical/simulator.md).
- [experiments](experiments.md), [stimulus](stimulus.md) (`raster`).
