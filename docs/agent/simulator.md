# Experiment simulator (`sim/`)

Human version: [docs/user-guide/simulator.md](../user-guide/simulator.md),
[docs/technical/simulator.md](../technical/simulator.md).

- **Purpose:** check an experiment's design before a run.
- **Engine:** `engine.SimRun` runs the experiment's own class and config with model flies (`flymodel.FlySim`, same
  `Fly` fields as the tracker), at any speed and without hardware.
  - It tallies `fly_record` per segment: booleans as the fraction of fly-time, numbers as means.
  - Errors in the experiment code stop it and are reported with the time and traceback.
  - It honours `fit_duration_s`.
- **Window** (`viewer.py`): the rasterised scene (`stimulus/raster.py`, clipped to the arena) with the flies; clock;
  speed 1×/10×/60×/300×/max; a clickable timeline (jump); segment and frame record; per-fly records; events;
  per-segment summary.
- On this machine the window runs the trail experiments at ×40 at "max" and strips at ×90.
- Opened from the run console with **Simulate…** (dataset's experiment, the form's flies), or
  `scripts/simulate_experiment.py`.
- **Launcher** (`launcher.py: SimLauncher`, 2026-12-01): `simulate_experiment.py` with no experiment/`--dataset`
  (= `simulate.sh`, desktop "FlyCLOPS Simulator"). Experiment tree (`registry.discover`), details from
  `registry.describe` (cached), dataset picker, flies/seed/overrides, Open simulator (`SimWindow`), Quick check
  (`SimRun` to the end in a `QThread`). `SimWindow` takes `overrides=` now; before, `--set` was ignored in window
  mode. Tests: `test_launcher_quick_check_and_overrides`, `test_simulator_launcher_autotest`,
  `test_install_shortcuts` (tests/test_simulator.py).

## Fly model

`assets/fly_models/darkness_baseline.json`, baked by `scripts/bake_fly_model.py` from 16 legacy darkness sessions
(11.9 fly-hours):

- walk/stop bouts with measured duration distributions;
- walking speed and turn rate as Gaussian-copula OU processes (measured marginals and correlation times; turn rate
  measured over 0.2 s, since frame-to-frame headings are jitter);
- wall following;
- per-neighbour-distance heading pull/repulsion and a stop/start hazard, tuned by simulation to the data.
- Fit: walking 67.7 % vs 66.1 %; approach within 0.02 per bin; stopped fraction within ~0.04 except 3–6 mm
  (0.60 vs 0.75).
- It models baseline behaviour, **not stimulus responses**: it checks design (timing, drawing, order, task logic),
  not results.
