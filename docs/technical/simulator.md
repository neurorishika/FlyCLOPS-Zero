# Simulator internals

!!! user "In plain words"
    The experiment simulator runs an experiment on the computer with **model flies** instead of real ones, faster
    than real time and without the camera or projector. It checks the **design** of an experiment (timing,
    drawing, order, task logic), never its results.

- It uses the experiment's own code and settings, so you see exactly what would be drawn, in which order, and
  what the experiment would log.
- The model flies walk, stop, turn, follow the wall and react to each other like real flies in darkness.
- They do **not** react to light; that is why it checks design, not results.

For how to use the window, see [Experiment simulator (GUI)](../user-guide/simulator.md).

| file | role |
|---|---|
| `src/flyclopszero/sim/engine.py` | `SimRun`: drives an experiment with model flies, tallies records per segment, catches errors |
| `src/flyclopszero/sim/flymodel.py` | `FlyModel` (the baked JSON) and `FlySim` (vectorised N-fly simulator); `measure`, `simulate_frames` |
| `src/flyclopszero/sim/bake.py` | `bake()`: fits a `FlyModel` from recorded tracking |
| `src/flyclopszero/sim/viewer.py` | `SimWindow` (PySide2) and `open_window` |
| `src/flyclopszero/stimulus/raster.py` | CPU rasteriser for scenes (`rasterize`, `draw_flies`) |
| `scripts/simulate_experiment.py` | command line: window, or `--no-ui` summary |
| `scripts/bake_fly_model.py` | command line: bake a model |
| `assets/fly_models/darkness_baseline.json` | the default model |

---

## How a simulated run works

!!! user "In plain words"
    The simulator moves the model flies a small step (0.02 s), hands them to the experiment
    exactly as the tracker would, and asks the experiment what to draw. It repeats this until the
    schedule ends. Along the way it adds up, per segment, what the flies experienced (for example
    the fraction of time they were on the stimulus).

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}}}%%
flowchart TB
    M[FlyModel JSON] --> S[FlySim.step dt]
    S -->|list of Fly, mm/rad/mm/s| U["experiment.update(t, flies)"]
    U -->|Scene| R[raster.rasterize → window]
    U --> FR["fly_record(f) per fly"] --> T[per-segment tallies]
    U -. exception .-> E[SimRun.error + traceback]
```

**Under the hood.**

**Construction** `SimRun(exp_id, model, n_flies=None, seed=0, dt=0.02, arena_radius_mm=75.0,
metadata=None, order_history=None, overrides=None)`:

1. `load_config(exp_id)`: the same merged config as a real run (`config.yaml` + experiment YAML).
   `overrides` are `"key.path=value"` strings applied with `set_dotted` (as `--set`).
2. `n_targets` is set to `n_flies` (default: the experiment's `n_targets`).
3. An `ExperimentContext` like `experiment_process` builds it: the `experiment:` section, full
   config, arena radius, fly count, seed, a temp output dir (`fcz_sim_*`), an event logger that
   appends to `SimRun.events`, `metadata` and `order_history` (so `ctx.balanced_order` behaves as
   in the dataset's balancing cell).
4. `load_experiment_class(exp_id)` → `cls(ctx)` → `setup()`. The class is **not modified**.
   A failure here sets `error = "setup failed:\n<traceback>"` and the run is finished at once.
5. **`fit_duration_s`**: if `experiment.fit_duration_s` is set, every segment is scaled by
   `fit / schedule.total` and the schedule is replaced, as `experiment_process` does for
   `--fit-duration`.
6. `total` = schedule total, capped by `experiment.max_duration_s` (600 s if there is no schedule
   and no cap).

**Step** (`SimRun.step`):

1. `FlySim.step(dt)` (skipped with 0 flies);
2. `scene = exp.update(t, flies)`;
3. segment = the schedule entry containing `t`; `seg_time[seg] += dt`;
4. for each fly, each item of `exp.fly_record(fly)`: booleans add `float(v)` and a count
   (→ fraction of fly-time true); finite numbers add `v` and a count (→ mean); other types
   (strings, arrays, NaN) are ignored;
5. `t += dt`; finished when `exp.is_finished(t)` or `t >= total` (`experiment_finished` event).

Any exception in steps 1–4 sets
`error = "t=<t> s (<segment>): experiment code raised\n<traceback>"` and stops the run.

`advance_to(t_target, budget_s=None)` steps until the clock reaches `t_target`, or until the
wall-clock budget is spent (the window uses 25–80 ms budgets to stay responsive).

**Views:** `summary()` → `{segment: {"time_s": ..., field: mean}}` in schedule order;
`summary_text()` → printable table plus event counts; `fly_rows()` → per-fly scalar records
and speed; `frame_info()` → scalar items of `exp.frame_record(t)`.

### Differences from a real run

The simulator is simpler than a real run: tracking is perfect, updates come at a fixed rate and the flies ignore the stimulus. Keep this in mind when reading its numbers.

!!! tech "Under the hood"
    | aspect | real run | simulator |
    |---|---|---|
    | clock start | when tracking initialises | `t = 0` |
    | update rate | every tracking result (~108 Hz) + ≥ 60 Hz fallback timer | fixed `dt` (0.02 s = 50 Hz by default) |
    | fly state | tracker (Kalman, misses flagged, `frames_missing`) | always `detected=True`, `frames_missing=0`, exact positions |
    | heading fields | `heading`, `direction`, `angle` from the tracker | all set from the model heading; `angle = heading mod π` |
    | `future_x/y` | Kalman prediction | current position |
    | `speed_smooth`, `angular_velocity_smooth` | tracker EMA | first-order filter, τ = 0.15 s |
    | output | `data.h5`, videos | `events`, per-segment tallies, rasterised scene |
    | stimulus responses | real flies | **none** (baseline model) |

---

## The window and the rasteriser

!!! user "In plain words"
    The window shows the arena as the flies would see it, with numbered model flies, a clock,
    speed buttons (1× to Max), a timeline you can click to jump, and tabs for per-fly values, a
    per-segment summary and the event log.

<figure markdown="span">
  ![Simulator window](../assets/screenshots/sim/sim_trail.png){ loading=lazy width="900" }
  <figcaption>The simulator on trail/closed_loop_trail/blueback. ① rasterised scene with five model flies ② clock and achieved speed ③ speed buttons ④ clickable segment timeline ⑤ current segment and its parameters ⑥ Flies / Summary / Events tabs ⑦ the model's limitation note.</figcaption>
</figure>

1. The scene the experiment returned, rasterised and clipped to the arena; flies with ids, heading ticks and halos.
2. "3:57 / 16:00", "running at ×25", Pause / Restart, flies and seed spin boxes.
3. 1×, 10×, 60×, 300×, Max.
4. Segments as coloured blocks; click to jump (backwards restarts and fast-forwards).
5. "segment **stim** · 2:57 / 15:00" and the segment's parameters.
6. Summary tab: booleans as fraction of fly-time, numbers as means, per segment.
7. "Model flies reproduce baseline locomotion and spacing, not stimulus responses…".

!!! tech "Under the hood"
    `viewer.SimWindow` ticks on a Qt timer. Playing: `advance_to(t + speed × wall_dt)` with a
    25 ms budget (`max` = as far as the budget allows); seeking: `advance_to(seek_to)` with an
    80 ms budget and no drawing until reached. `SPEEDS = {"1×", "10×", "60×", "300×", "max"}`; the
    window opens at 60×. Panels refresh at most every 0.2 s.

    `stimulus/raster.rasterize(vertices, size, radius_mm, margin_mm=2.0, outside=(25,25,25),
    mask_arena=True)`: input is `Scene.vertices()` (rows of x, y, r, g, b, a; three per triangle).
    It draws at 2× supersampling (flat triangles via `cv2.fillConvexPoly` with 4 subpixel bits,
    per-vertex-colour triangles shaded barycentrically in `_shade`), area-downsamples, then clips
    to the arena disk like the renderer's mask. `draw_flies` overlays a ~2.6 × 1 mm body ellipse,
    a heading tick, a halo and the id. It is used for previews and the simulator only, never on
    the projector path (see [Renderer stage](renderer.md)).

    **Opening it:** `python scripts/simulate_experiment.py <exp>` or `--dataset NAME`; or
    **Simulate…** on the run console's setup page, which calls `open_window` with the form's fly
    count, `metadata` and the balancing cell's `order_history`, and the calibration's arena radius.

### The launcher

!!! user "In plain words"
    The **FlyCLOPS Simulator** desktop icon opens a launcher first: a list of all experiments with
    their plan, where you choose flies, seed and setting changes, then open the window above or run
    a quick check to the end. Guide: [Experiment simulator](../user-guide/simulator.md#opening-the-simulator).

`src/flyclopszero/sim/launcher.py` (`SimLauncher`) is opened by `scripts/simulate_experiment.py` when neither an
experiment nor `--dataset` is given (`simulate.sh` with no arguments).

| Part | Implementation |
|---|---|
| Experiment tree and filter | `registry.discover()`, grouped by `registry.family()`; the filter matches every word against the id and `registry.legacy_names()` |
| Details pane | `registry.describe()` (dry `setup()` with `n_targets` flies, empty balancing history), cached per id; `setup_error` shown in red |
| Dataset picker | `DataRoot(data_dir).datasets()` → `Dataset.experiment`; no balancing history (as `--dataset` on the command line) |
| Open simulator | `SimWindow(exp_id, model, n_flies or None, seed, arena_radius_mm, overrides=…)`; windows kept in `SimLauncher.windows`, closed with the launcher |
| Quick check | `_QuickCheck(QThread)`: `SimRun(**kw)`, `advance_to(t + 30)` until `finished`; emits `summary_text()`, `error`, wall time. One at a time; `closeEvent` waits for it |
| Overrides | `parse_overrides()`: lines or `;`-separated `key.path=value`, `#` comments; passed as `SimRun(overrides=…)` |

??? tech "Under the hood: threads and the model"
    - The fly model (`FlyModel.load`, default `DEFAULT_MODEL`) is loaded once and shared by every window and quick
      check; `SimRun` builds its own `FlySim` from it, so runs do not share state.
    - The quick-check thread only touches its own `SimRun`; results come back through a Qt signal, so the GUI
      thread never blocks. Measured on the rig PC (2026-12-01, `--no-ui`, same loop): `strip/gradient_motion` (21 min, 3 flies) 13.9 s (×91), `trail/closed_loop_trail/blueback` 22.9 s (×42).
    - Arena radius: the active calibration's `arena_radius_mm` (75 mm), as for the window.

### Performance

A simulation runs tens of times faster than real time, so a 16–21 minute schedule takes well under a minute without the window.

!!! tech "Under the hood"
    - docs/agent/simulator.md, this machine, window at "max": trail experiments ≈ ×40, strip ≈ ×90.
    - Headless (`--no-ui`, no rasterising), measured 2026-11-30 while writing this page:
      `strip/gradient_motion`, 3 flies, 1260 s in 21.1 s (×60);
      `trail/closed_loop_trail/blueback`, 5 flies, 960 s in 34.8 s (×28).
    - The cost is in the experiment's own `update` (trail: lasso ODE, scene tessellation) and
      `fly_record` calls per step; `FlySim.step` is vectorised NumPy and small next to it.
    - Speed-up options: larger `dt` (`SimRun(dt=0.05)`, as the tests use), fewer flies, or
      `experiment.fit_duration_s` to compress the schedule.

---

## Running it from Python

!!! user "In plain words"
    You can also run a simulation in a script, for example to check a new experiment in a loop.
    This example runs in about 1.5 s.

```python title="sim_example.py (run from the repo root with the flyclops-zero env)"
from flyclopszero.sim.engine import DEFAULT_MODEL, SimRun
from flyclopszero.sim.flymodel import FlyModel

model = FlyModel.load(DEFAULT_MODEL)
print(model.describe())

run = SimRun("strip/gradient_motion", model, n_flies=3, seed=0,
             overrides=["experiment.fit_duration_s=60"])   # compress the 21-min schedule to 60 s
while not run.finished:
    run.advance_to(run.t + 10.0)

print(run.summary_text())
print(run.summary()["gradient"])
assert run.error is None, run.error
```

Real output (2026-11-30):

```text
darkness baseline (legacy recordings): 16 sessions, 11.9 fly-hours; walking 66 % of the time, median speed 12.1 mm/s
strip/gradient_motion: simulated 60 / 60 s with 3 model flies (darkness baseline (legacy recordings))
  grating               29 s  distance_from_centerline 34.84, on_strip 0.10, red_at_position 0.48, green_at_position 0.00, blue_at_position 0.00
  gradient              29 s  distance_from_centerline 44.89, on_strip 0.07, red_at_position 0.10, green_at_position 0.00, blue_at_position 0.00
  burn_in                3 s  distance_from_centerline 38.32, on_strip 0.10, red_at_position 0.00, green_at_position 0.00, blue_at_position 0.00
  events: segment_order x1, segment x3, experiment_finished x1
{'time_s': 28.57999999999948, 'distance_from_centerline': 44.893604339428734, 'on_strip': 0.07161184977839981, 'red_at_position': 0.10496738721648409, 'green_at_position': 0.0, 'blue_at_position': 0.0}
```

The order (`grating`, `gradient`, `burn_in`) is the counterbalanced order chosen with an empty
history and seed 0. Pass `order_history=[[...], ...]` to see what a dataset's next run would get.

The same, from the command line:

```bash
python scripts/simulate_experiment.py strip/gradient_motion --n-flies 3 --no-ui
python scripts/simulate_experiment.py trail/closed_loop_trail/blueback --set experiment.stim_s=960 --no-ui
```

`--no-ui` exits with code 1 if the experiment raised. Other options: `--seed`, `--model FILE`,
`--dataset NAME` (the dataset's experiment), `--data-dir`.

---

## The fly model

!!! user "In plain words"
    The model flies' behaviour is stored in one JSON file, measured from real recordings of flies
    in darkness: how long they walk and stop, how fast they walk, how sharply they turn, how much
    time they spend near the wall, and how they react to a nearby fly.

### `FlySim` dynamics

How each model fly decides to walk or stop, how fast it walks and turns, how it reacts to a nearby fly and how it follows the wall.

**Under the hood.**

`FlySim(model, n, R, seed=None, wall_margin=1.2)`; all arrays have one entry per fly.

- **Start:** radius drawn from the measured radial occupancy (`radius_frac_q`, scaled to
  `R − 1.2 mm`), uniform angle and heading; walking with probability `walk_fraction`; the first
  bout is a random fraction of a drawn bout.
- **Walk/stop bouts:** each bout's duration is drawn by inverse-CDF sampling of the stored
  quantiles (`walk_bout_q` × `walk_bout_scale`, `stop_bout_q`). When it runs out, the state flips.
- **Speed and turn rate** (walking only; 0 when stopped): each is a latent standard-normal
  Ornstein–Uhlenbeck process `z ← a·z + √(1−a²)·ε`, `a = exp(−dt/τ)` (τ = `speed_tau_s`,
  `omega_tau_s`), mapped through the normal CDF Φ and the measured quantile function
  (`speed_q`, `omega_q`). This **Gaussian copula** keeps the measured marginals exactly
  (heavy-tailed turns included) and the measured correlation time.
- **Neighbour interaction:** for each fly, the nearest other fly's distance `d` selects a bin of
  `social.bin_edges_mm` (0, 3, 6, 10, 15, 25, 40, 1000 mm). Heading bias
  `ω += g(d)·sin(bearing − heading)` (`heading_gain`: > 0 pull, < 0 repulsion) and a stop/start
  hazard `h(d)` (`stop_hazard`): a walking fly stops with extra rate `max(h, 0)`, a stopped fly
  starts with extra rate `max(−h, 0)`.
- **Wall following:** a step that would leave radius `R − 1.2 mm` is put on that circle and the
  heading set to the tangent closest to the current heading, so flies slide along the edge.
- **Output:** the same `Fly` objects as the tracker (`experiments/base.Fly`): `x`, `y` (mm),
  `heading`, `direction`, `direction_smooth`, `angle`, `angle_smooth`, `speed`, `speed_smooth`,
  `angular_velocity_smooth`, `future_x/y`, `detected`, `frames_missing`.

### `darkness_baseline.json` structure

The fields of the stored model file; you only need this to inspect or compare models.

!!! tech "Under the hood"
    | key | type | meaning |
    |---|---|---|
    | `name` | str | `darkness baseline (legacy recordings)` |
    | `kind`, `version` | str, int | `flyclops-zero fly model`, 1 |
    | `fitted` | str | ISO time of the bake (`2026-11-27T22:23:40`) |
    | `source` | dict | `n_sessions` (16), `fly_hours` (11.89), `frame_dt_s` (0.0447), `arena_radius_mm` (70.4, median 99.5th-percentile radius), `sessions` (list of `path`, `kind`, `frames`, `flies`, `duration_s`) |
    | `walk_bout_q`, `stop_bout_q` | 101 floats | bout-duration quantiles, s (0–99.5 %) |
    | `speed_q` | 101 floats | walking-speed quantiles, mm/s |
    | `omega_q` | 101 floats | turn-rate quantiles, rad/s (0.5–99.5 %, measured over 0.2 s) |
    | `speed_tau_s`, `omega_tau_s` | float | 1/e autocorrelation times (3.49 s, 0.1 s) |
    | `turn_lag_s` | float | 0.2 s window for the turn rate |
    | `walk_bout_scale` | float | tuned multiplier on walk-bout durations (0.476) |
    | `walk_fraction` | float | measured fraction of fly-time walking (0.661) |
    | `radius_frac_q` | 101 floats | radial occupancy quantiles, fraction of R |
    | `social` | dict | `bin_edges_mm` (8), `heading_gain` (7), `stop_hazard` (7), `data_approach`, `data_stop_fraction`, `data_n` (per-bin data and sample counts) |
    | `report` | dict | data vs model: `walk_fraction`, `median_walk_speed_mm_s`, `near_wall_fraction_3mm`, `approach_by_bin`, `stop_fraction_by_bin` |

    `FlyModel.load(path)`, `.save(path)`, `.name`, `.describe()`, `.params` (the dict above).

### Fit quality

How closely the model flies match the real recordings: well for walking time and spacing, but they spend somewhat less time near the wall than real flies.

!!! tech "Under the hood"
    From the `report` of the shipped model:

    | statistic | data | model |
    |---|---|---|
    | walking fraction | 0.661 | 0.677 |
    | median walking speed | 12.1 mm/s | (marginal reproduced by construction) |
    | fraction within 3 mm of the wall | 0.137 | 0.108 |

    Per neighbour-distance bin (0–3, 3–6, 6–10, 10–15, 15–25, 25–40, > 40 mm):

    | | 0–3 | 3–6 | 6–10 | 10–15 | 15–25 | 25–40 | > 40 |
    |---|---|---|---|---|---|---|---|
    | approach, data | 0.028 | −0.007 | −0.007 | −0.004 | −0.005 | −0.001 | 0.000 |
    | approach, model | 0.019 | 0.006 | −0.011 | 0.000 | 0.001 | 0.000 | 0.006 |
    | stopped, data | 0.543 | 0.753 | 0.499 | 0.348 | 0.288 | 0.269 | 0.255 |
    | stopped, model | 0.517 | 0.602 | 0.536 | 0.386 | 0.298 | 0.294 | 0.283 |

    Approach (mean cos of bearing-to-neighbour minus heading, walking flies) agrees within 0.02 per
    bin; the stopped fraction within ~0.04 except at 3–6 mm (0.60 vs 0.75).
    `tests/test_simulator.py::test_baked_model_is_sane` guards the walking fraction (< 0.05) and the
    approach curve (< 0.06 per bin).

---

## Baking a model

!!! user "In plain words"
    "Baking" measures a set of recordings and writes a new model file. The shipped model was
    baked from 16 legacy darkness recordings (11.9 fly-hours). Use recordings **without** a
    stimulus; the model is meant to be baseline behaviour.

```bash
python scripts/bake_fly_model.py                                     # default: legacy darkness sessions
python scripts/bake_fly_model.py /mnt/sda1/FlyCLOPS-data/<dataset>/<group>/*/ --name "OrcoCsChr baseline" \
    --out assets/fly_models/orco.json [--iters 15]
python scripts/simulate_experiment.py <exp> --model assets/fly_models/orco.json
```

Default input glob: `/home/rutalab/chidera/*/*darkness*/data.h5`. Default output:
`assets/fly_models/darkness_baseline.json` (overwritten).

**Under the hood.**

`sim/bake.py: bake(paths, name, max_speed=60.0, calib_iters=15, seed=0, tune_sim_s=3600.0,
report_sim_s=1800.0)`

1. **Load** (`load_session`): FlyCLOPS-Zero sessions (`data.h5:/tracking` `x_mm/y_mm` of detected
   rows, timed by `/tracker_frames` `t_cam_ns` or a host timestamp) or legacy sessions
   (`/data` `position_x/y` px × `LEGACY_MM_PER_PX`, centre = middle of the position range,
   `/metadata` `timestamp`). A legacy session with < 1000 valid positions, or whose
   99.5th-percentile radius is outside 800–950 px (a tracking failure), is skipped.
2. **Per fly:** central-difference velocity; samples faster than `max_speed` (60 mm/s, jumps
   and identity swaps) or after a time gap > 5 frames are excluded. Walking = hysteresis on a
   3-frame-smoothed speed: on above 2.5 mm/s, off below 1.0 mm/s.
3. **Bouts:** durations of complete walk and stop runs inside clean stretches; the first and
   last (censored) bouts are dropped.
4. **Marginals:** walking speeds and turn rates. The turn rate is the heading change over
   `TURN_LAG_S` = 0.2 s, because frame-to-frame headings are dominated by jitter.
   Stored as 101 quantiles (bouts and speed clipped at 99.5 %, turns at 0.5–99.5 %).
5. **Correlation times:** 1/e crossing of the autocorrelation pooled over walking segments
   > 10 frames (max lag 5 s; turn τ floored at 0.1 s).
6. **Occupancy and social data:** radial occupancy (radius / session R); every 2nd frame with
   ≥ 2 flies feeds `measure()`: per neighbour-distance bin, approach of walking flies and
   stopped fraction.
7. **Tuning by simulation** (`calib_iters` = 15): simulate the median fly count in the median
   arena for `tune_sim_s` (1 h, dt 0.05 s), measure, then damped updates:
   `walk_bout_scale ×= clip((odds(data walking)/odds(sim walking))^0.7, 0.7, 1.4)`;
   `heading_gain += 3.0 × approach error` (clipped ±6);
   `stop_hazard += 0.4 × stopped-fraction error` (clipped ±2). Bins with ≤ 300 data samples stay 0.
   The final values are the mean over the last third of iterations.
8. **Report:** a 30-minute simulation vs the data → `params["report"]`.

The script prints one line per session, one per tuning iteration, `describe()`, the report,
and the saved path.

---

## Limitations

!!! warning "What the simulator cannot tell you"
    - **No stimulus responses.** Model flies ignore light, colours and the task. Fractions like
      `on_stimulus` or `in_task` show what a fly walking at random would experience; they are a
      floor for chance, not a prediction.
    - One pooled baseline from legacy darkness recordings (WT, GMR-hid, OrcoChr and their
      crosses; 3 or 5 flies per arena; March–May 2026); not a per-genotype model.
    - No tracking errors: no misses, identity swaps or merged flies. Experiment code paths for
      `detected == False` are not exercised (the tracker-based tests in `tests/test_experiments.py`
      and the synthetic camera do that).
    - No hardware timing: the clock is ideal; latency, missed vblanks and the 60 Hz fallback timer
      are not modelled.
    - Near-wall occupancy is a little low (0.108 vs 0.137 within 3 mm).

## Extending the model

Two ways to change the model: re-bake it from new recordings (no code change), or add a new behaviour term (a code change).

!!! tech "Under the hood"
    - **New data, same model:** bake from other sessions (`scripts/bake_fly_model.py <sessions>
      --out ...`) and pass `--model` / `FlyModel.load(path)`. FlyCLOPS-Zero sessions work directly.
    - **New behaviour term:** add a parameter to the JSON in `bake.py` (measure it in the per-fly
      loop and, if it interacts with others, add it to the tuning loop with a damped update), read
      it in `FlySim.__init__` with a default (`p.get(...)`) so older model files still load, apply
      it in `FlySim.step`, and add the data-vs-model comparison to `report`. Keep everything
      vectorised over flies.
    - **Stimulus responses** would need per-fly access to the scene or the experiment's
      `fly_record` inside `FlySim.step` (it currently sees only positions); `SimRun.step` is the
      place to pass them.
    - **Tests:** `tests/test_simulator.py` — `test_baked_model_is_sane`, `test_flysim_stays_in_arena_and_moves`,
      `test_bake_round_trip` (simulated tracks written as a FlyCLOPS-Zero session and re-baked; slow),
      `test_every_experiment_simulates` (all 28 experiments with `fit_duration_s=40`),
      `test_engine_reports_experiment_errors`, `test_rasterize_disk_and_gradient`,
      `test_simulator_window_autotest` (offscreen window, `--autotest`). Run them after any change.

## See also

- [Experiment simulator (GUI)](../user-guide/simulator.md): using the window
- [API: sim](../reference/api/sim.md)
- [Writing a new experiment](../experiments/writing.md): `update`, `fly_record`, `frame_record`, schedules
- [Experiment stage](experiment-stage.md): how the real run drives the same class
- [Datasets & metadata internals](datasets.md): balancing history passed by **Simulate…**
- [Testing & fault matrix](testing.md)
- [Development](../development/index.md)
