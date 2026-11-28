# Experiments

Run any of these with:

```bash
python scripts/run_experiment.py <name> [--name <genotype_or_condition>] [--n-targets N] [--prompt]
```

## How experiments are built

There are two kinds of directory under `experiments/`:

- **Code directories** contain an `experiment.py` with one `Experiment` subclass. They are `trail`, `strip`, `chord`, `quadrants`, `darkness` and `sample`.
- **Config-only directories** contain just a `config.yaml` whose `experiment.base` names one of the code directories.

Every legacy script is now one config-only directory. To make a variant, copy a directory and edit its YAML; no code is needed.

Units and conventions:
- All geometry is in **arena millimetres**: origin at the arena centre, x right, y down (camera axes).
- Durations are in **seconds**.
- Colours are RGB in 0–1.

Anything can be overridden from the command line, for example:

```bash
python scripts/run_experiment.py closed_loop_trail_blueback --set experiment.trail.radius=45 --set experiment.segments[0].duration_s=960
```

## Legacy script → FlyCLOPS-Zero experiment

Abbreviations in the table:
- **blue/mag** = blue background, magenta stimulus. **black/red** = black background, red stimulus.
- **BI** = burn-in: a black arena while the clock runs. Legacy skipped these frames; they are now **recorded**.
- **r**, **w** = ring radius and width (mm).

| legacy script | experiment | notes |
|---|---|---|
| closed_loop_trail_blueback.py | `closed_loop_trail_blueback` | ring r50 w5 + lasso, blue/mag, 60 s BI + 900 s |
| closed_loop_thin_trail_blueback.py | `closed_loop_thin_trail_blueback` | r40 w1.5 |
| closed_loop_thick_trail_blueback.py | `closed_loop_thick_trail_blueback` | r40 w20 |
| closed_loop_trail_noblueback.py | `closed_loop_trail_noblueback` | black/red. `--n-targets 0` waits for an empty arena |
| closed_loop_trail_surround.py | `closed_loop_trail_surround` | invisible ring + lassos; 10 mm disk around each fly |
| closed_loop_trail_surround_nolasso.py | `closed_loop_trail_surround_nolasso` | |
| trail_blueback_nolasso.py, open_loop_trail_nolasso.py | `trail_blueback_nolasso`, `open_loop_trail_nolasso` | static ring; in-task logged only |
| open_loop_trail_noblue_nolasso.py | `open_loop_trail_noblue_nolasso` | |
| open_loop_trail_blueback.py, skeleton.py | `open_loop_trail_blueback` | 15 min pre / 30 min ring r42.5 / 15 min post |
| closed_loop_trail_{blue,noblue}back_nolasso_dynamic.py | same names | ring 5→60 mm over 600 s, hold 30 s / 1 s |
| open_loop_trail_nolasso_dynamic.py (+ " copy") | `open_loop_trail_nolasso_dynamic` | 5→75 mm every 10 s |
| open_loop_trail_nolasso_dynamic_mult.py | `open_loop_trail_nolasso_dynamic_mult` | new ring at 60 % expansion |
| closed_loop_trail_alternation_nolasso.py | `closed_loop_trail_alternation_nolasso` | black/red 3 mm ↔ blue/mag 5 mm, 600 s each |
| blindness_verification/closed_loop_trail_alternation*.py | `blindness_trail_alternation` | 60 s segments × 2, with lasso |
| trail_alternation_surround_{blue,noblue}back.py, trail_surround_altnernation_blueback.py | `trail_alternation_surround_{blue,noblue}back` | 2 min BI, ring ↔ surround, 10 min each |
| closed_loop_chord_blueback.py | `closed_loop_chord_blueback` | n=1, 60 s |
| closed_loop_trail_strip_blueback.py | `closed_loop_trail_strip_blueback` | **10 mm** band: that is what legacy actually drew (see below) |
| closed_loop_trail_strip_noblueback.py | `closed_loop_trail_strip_noblueback` | thin 5 / thick 10 mm (the legacy script crashed) |
| strip_alternation_surround_noblueback.py | `strip_alternation_surround_noblueback` | horizontal strip ↔ surround |
| strip_task/randomized_strip_surround_gradient_grating.py | `randomized_strip_surround_gradient_grating` | counterbalanced 5-condition order |
| strip_task/randomized_strip_surround_smooth.py | `randomized_strip_surround_smooth` | counterbalanced |
| gradient_motion.py | `gradient_motion` | counterbalanced, burn-in included in the order |
| strip_task/gradient_width_variation.py | `gradient_width_variation` | Williams-square order |
| thermal_quadrants.py | `thermal_quadrants` | colours in config, not Qt prompts; tracking is now logged |
| darkness_no_stimulus.py | `darkness_no_stimulus` | |
| circle.py, tester.py, scripts/focus.py | `scripts/run_focus.py`, calibration verification | |

### Counterbalanced orders

These experiments use `order: balanced`. Each run picks the least-used order among previous **completed** runs. The order history is kept in `data/order_history/<order_key>.csv`; legacy kept it inside the source tree.

The legacy history CSVs are read too, via `legacy_history`, so counterbalancing continues seamlessly across the switch.

### Verified against recorded legacy sessions

`python -m flyclopszero.analysis.legacy_parity <session_dir>` replays a legacy session's logged tracking through these paradigms. The same check runs in `tests/test_legacy_parity.py`. Results for full February 2026 sessions recorded with the same calibration:

| legacy script | lassos reproduced exactly | one-step in-task | one-step engagement |
|---|---|---|---|
| closed_loop_trail_blueback (3 sessions) | 400/400 (0 px) | 100 % | 99.99–100 % |
| closed_loop_trail_surround (2 sessions) | 448/448 | 100 % | 99.98–99.99 % |
| open_loop_trail_nolasso, closed_loop_trail_surround_nolasso | — | 100 % | — |
| strip_alternation_surround_noblueback (Mar 2026) | — | on-strip, distance, surround colour all 100 % | — |

Geometric "on stimulus" agrees with legacy's previous-frame pixel readback 95–98 % of the time. The differences are the one-frame lag and pixel edges.

Legacy quirks that the replay uncovered. They are reproduced by default because they shape what flies experienced:
- **Lasso point spacing.** Legacy resampled the lasso along a 4-D (x, y, ẋ, ẏ) arc length, so points are denser where the path accelerates. Option: `lasso_params.legacy_resample: true`.
- **Lasso intersection rule.** Legacy's `paths_intersect` is effectively a **bounding-box overlap** test (matched 1500/1500 random cases). A new lasso was refused whenever another fly's lasso was nearby, even if the paths didn't cross. Option: `lasso_params.intersection_rule: legacy_bbox`; use `exact` for true crossings.
- **Two in-task rules.**
  - `task_rule: closed_loop`: the lasso scripts. Leave beyond w/2 + 5 mm or after 10 s.
  - `task_rule: timer`: open-loop, `*_surround_nolasso` and alternation-surround scripts. Leave only after 10 s continuously off the trail.

  The configs use whichever the original script used.

### Behavioural differences from legacy (all deliberate)

**On-stimulus detection**
- "Fly is on the red stimulus" is computed from the drawn geometry. Legacy read back the previous frame's projector pixel, which lagged one frame.
- In surround mode, a fly counts as on its lasso by *continuous* distance to the path. Legacy checked distance to 30 discrete points.

**Timing and durations**
- Timers use real elapsed time.
- Durations are the intended ones. Legacy trail scripts ran burn-in + **960 s**, not 900 s, because of a burn-in double-count bug. Set `segments[0].duration_s: 960` to match old data exactly.
- Burn-in frames are recorded and logged. Legacy dropped them.

**Logged values**
- Colour columns are logged in the correct channels. Legacy stored green under `blue_at_position`; `export_legacy --legacy-color-bug` reproduces the swap for comparisons.
- Every update logs the segment/condition in effect. Legacy had no per-frame segment record.

**Drawing**
- The alternation in-task test uses the width that is actually drawn. Legacy always used 3 mm.
- Strip/grating shapes are clipped to the arena by the projector mask (`display.mask_arena`). Legacy lit the bounding square.
- Gradients are exact linear ramps, not 200 stepped rectangles.

## Writing a new paradigm

```python
from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus.scene import Scene
from flyclopszero.stimulus import geometry as geo


class MyExperiment(Experiment):
    def setup(self):
        self.schedule = Schedule([("burn_in", 60), ("stim", 600, {"radius": 40})])

    def update(self, t, flies):            # flies: list of Fly (mm, rad, mm/s)
        seg = self.schedule.at(t)
        s = Scene().disk((0, 0), self.R, (0, 0, 1))
        if seg.name == "stim":
            s.ring((0, 0), seg["radius"], 5, (1, 0, 1))
        for f in flies:
            f.state["on"] = f.valid and geo.on_ring(f.pos, seg.get("radius", 40), 5)
        return s

    def fly_record(self, fly):             # logged to data.h5:/experiment every update
        return {"on_ring": fly.state.get("on", False)}
```

Reusable building blocks in `flyclopszero.stimulus.paradigms`:
- `TrailTask`: ring, lasso, surround, state machine
- `make_lasso`
- `ChordTask`
- `ExpandingRings`
- strip / gradient / grating helpers

Scene primitives:
- `disk`, `ring`, `arc`, `sector`, `ellipse`
- `rect`, `gradient_rect`, `polygon`
- `polyline`, `line`
