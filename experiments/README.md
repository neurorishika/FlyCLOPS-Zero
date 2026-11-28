# Experiments

```bash
python scripts/run_experiment.py                                  # run console: a dataset = one experiment
python scripts/datasets.py create OrcoCsChr_trail --experiment closed_loop_trail_blueback   # legacy names work
python scripts/run_experiment.py strip/gradient_motion --camera synthetic --headless --fit-duration 20   # test run
```

## How experiments are organised

Each experiment is written out in full in its own `experiment.py`. Read it top to bottom and you know what the flies see, when, and what is logged. There is no runner base class and no behaviour switched by config flags.

```text
experiments/
  trail/                        family folder: building blocks shared by trail experiments
    task.py                     TrailTask (ring, lasso, surround, in-task rules), ExpandingRings
    closed_loop_trail/          one experiment...
      experiment.py
      blueback.yaml             ...with variants: the same procedure, different numbers/colours
      noblueback.yaml
      thick_blueback.yaml
      thin_blueback.yaml
    surround_trail/
      experiment.py
      config.yaml               a single config = no variants
  strip/
    conditions.py               Blank, Strip, SurroundOnStrip, Gradient, Grating
    ...
```

The rules:

- **Experiment = folder with `experiment.py`** (one `Experiment` subclass).
  - With `config.yaml`, the id is the folder: `trail/surround_trail`.
  - With several `<variant>.yaml`, each variant is its own experiment: `trail/closed_loop_trail/blueback`. Datasets and counterbalancing treat variants as separate experiments.
- **What counts as a variant:** the same procedure with different numbers or colours. Anything that changes what happens (lassos on or off, surround vs visible, a different schedule shape, a different order rule) is a **separate experiment.py**.
- **Code vs config:**
  - **Code** (`experiment.py`) defines the behaviour: what is drawn, the task rule, the schedule shape, how segments are ordered, and `LOOP` (`closed` / `open` / `mixed`, which goes into the run tag).
  - **Config** (YAML, under `experiment:`) holds only numbers: durations, sizes, colours.
- **Family folders** hold building blocks only (`trail/task.py`, `strip/conditions.py`, `chord/task.py`). Share code there when experiments really use the same mechanism.
- **Legacy names:** `legacy:` in a YAML lists the legacy FlyProjection script name(s), and the runner accepts them. A unique last path component also works (`gradient_motion`).
- **Snapshot:** each session copies the experiment folder and its family files into `experiment_source/`, with a `MANIFEST.json` of hashes.

Units: arena **millimetres** (origin at the arena centre, x right, y down, camera axes), **seconds**, RGB colours in 0–1. Any number can be overridden: `--set experiment.stim_s=960`.

## Legacy script → experiment

Abbreviations: **blue/mag** = blue background, magenta stimulus. **black/red** = black background, red stimulus. **BI** = burn-in, a blank arena while the clock runs (legacy skipped these frames; they are now **recorded**). **r**, **w** = ring radius and width (mm).

| legacy script | experiment | notes |
|---|---|---|
| closed_loop_trail_blueback.py | `trail/closed_loop_trail/blueback` | ring r50 w5 + lasso, blue/mag, 60 s BI + 900 s |
| closed_loop_trail_noblueback.py | `trail/closed_loop_trail/noblueback` | black/red; `n_targets: 0` waits for an empty arena |
| closed_loop_thick_trail_blueback.py | `trail/closed_loop_trail/thick_blueback` | r40 w20 |
| closed_loop_thin_trail_blueback.py | `trail/closed_loop_trail/thin_blueback` | r40 w1.5 |
| closed_loop_trail_surround.py | `trail/surround_trail_lasso` | invisible ring + lassos; 10 mm disk around each fly |
| closed_loop_trail_surround_nolasso.py | `trail/surround_trail` | invisible ring, no lasso, timer rule |
| trail_blueback_nolasso.py, open_loop_trail_nolasso.py | `trail/static_trail/blueback` | identical scripts; static ring, in-task logged |
| open_loop_trail_noblue_nolasso.py | `trail/static_trail/noblueback` | |
| open_loop_trail_blueback.py, skeleton.py | `trail/static_trail/long_blueback` | 15 min pre / 30 min ring r42.5 / 15 min post |
| closed_loop_trail_{blue,noblue}back_nolasso_dynamic.py | `trail/expanding_trail/{blue,noblue}back_slow` | ring 5→60 mm over 600 s, hold 30 s / 1 s |
| open_loop_trail_nolasso_dynamic.py (+ " copy") | `trail/expanding_trail/fast` | 5→75 mm every 10 s |
| open_loop_trail_nolasso_dynamic_mult.py | `trail/expanding_trail/fast_multi` | new ring at 60 % expansion |
| closed_loop_trail_alternation_nolasso.py | `trail/background_alternation` | black/red 3 mm ↔ blue/mag 5 mm, 600 s each |
| blindness_verification/closed_loop_trail_alternation*.py | `trail/blindness_alternation` | 60 s blocks × 2, with lasso |
| trail_alternation_surround_{blue,noblue}back.py, trail_surround_altnernation_blueback.py | `trail/trail_surround_alternation/{blue,noblue}back` | 2 min BI, ring then surround, 10 min each |
| closed_loop_chord_blueback.py | `chord/closed_loop_chord_blueback` | n=1, 60 s |
| closed_loop_trail_strip_blueback.py | `strip/strip_sequence/blueback` | **10 mm** band: what legacy actually drew (see below) |
| closed_loop_trail_strip_noblueback.py | `strip/strip_sequence/noblueback` | thin 5 / thick 10 mm (the legacy script crashed) |
| strip_alternation_surround_noblueback.py | `strip/strip_surround_alternation` | horizontal strip, then surround |
| strip_task/randomized_strip_surround_gradient_grating.py | `strip/randomized_strip_surround_gradient_grating` | counterbalanced 5-condition order |
| strip_task/randomized_strip_surround_smooth.py | `strip/randomized_strip_surround_smooth` | counterbalanced |
| gradient_motion.py | `strip/gradient_motion` | counterbalanced, burn-in included in the order |
| strip_task/gradient_width_variation.py | `strip/gradient_width_variation` | Williams-square order |
| thermal_quadrants.py | `static/thermal_quadrants` | colours in config, not Qt prompts; tracking is now logged |
| darkness_no_stimulus.py | `static/darkness_no_stimulus` | |
| circle.py, tester.py, scripts/focus.py | `scripts/run_focus.py`, calibration verification | |

**`LOOP` follows what is drawn, not the legacy name.** Several legacy "closed_loop" scripts draw nothing that depends on the flies, so they are `open`:
- `background_alternation` and the two `expanding_trail/*_slow` variants (no lassos);
- `strip_sequence` (a static strip).

**Equivalence with the previous version.** Each experiment was checked against the previous config-driven version, which was itself validated against legacy below. All 28 legacy names were replayed on identical simulated flies, with identical vertices, per-fly records, frame records and balanced orders. Two differences remain:
- the `static_trail` variants call their blank lead-in `pre` instead of `burn_in`;
- `background_alternation` logs the first block's ring width during the blank `pre` segment.

### Counterbalanced orders

An experiment that calls `self.ctx.balanced_order(conditions, scheme)` gets the least-used order (all permutations, or the rows of a Williams square) among earlier runs **in the same dataset, of the same experiment, genotype and sex**:
- only completed runs that were included in the post-run review count;
- a new dataset starts clean;
- a rejected run frees its slot.

The chosen order is stored in the run's `metadata.json`. See `src/flyclopszero/datasets/`.

### Verified against recorded legacy sessions

`python -m experiments.trail.legacy_parity <session_dir>` replays a legacy session's logged tracking through `trail/task.py`. The same check runs in `tests/test_legacy_parity.py`, together with a strip-surround replay through `strip/strip_surround_alternation`. Results for full February 2026 sessions recorded with the same calibration:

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
- **Two in-task rules** (`TrailTask(task_rule=...)`, chosen in each experiment.py as the original script did):
  - `closed_loop`: the lasso scripts. Leave beyond w/2 + 5 mm or after 10 s.
  - `timer`: open-loop, surround-without-lasso and alternation-surround scripts. Leave only after 10 s continuously off the trail.

### Behavioural differences from legacy (all deliberate)

**On-stimulus detection**
- "Fly is on the red stimulus" is computed from the drawn geometry. Legacy read back the previous frame's projector pixel, which lagged one frame.
- In surround mode, a fly counts as on its lasso by *continuous* distance to the path. Legacy checked distance to 30 discrete points.

**Timing and durations**
- Timers use real elapsed time.
- Durations are the intended ones. Legacy trail scripts ran burn-in + **960 s**, not 900 s, because of a burn-in double-count bug. Use `--set experiment.stim_s=960` to match old data exactly.
- Burn-in frames are recorded and logged. Legacy dropped them.

**Logged values**
- Colour columns are logged in the correct channels. Legacy stored green under `blue_at_position`; `export_legacy --legacy-color-bug` reproduces the swap for comparisons.
- Every update logs the segment/condition in effect. Legacy had no per-frame segment record.

**Drawing**
- The alternation in-task test uses the width that is actually drawn. Legacy always used 3 mm.
- Strip/grating shapes are clipped to the arena by the projector mask (`display.mask_arena`). Legacy lit the bounding square.
- Gradients are exact linear ramps, not 200 stepped rectangles.

## Writing a new experiment

1. Make a folder: `experiments/<family>/<name>/`. Use a new family folder if nothing existing fits.
2. Write `experiment.py`. Start from the closest existing experiment and keep it explicit:

```python
"""One sentence: what the flies see and why."""

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus import geometry as geo
from flyclopszero.stimulus.scene import Scene


class MyExperiment(Experiment):
    LOOP = "open"                           # closed | open | mixed

    def setup(self):
        c = self.cfg                        # the experiment: section of the YAML
        self.schedule = Schedule([("burn_in", c["burn_in_s"]), ("stim", c["stim_s"])])

    def update(self, t, flies):             # flies: list of Fly (mm, rad, mm/s)
        seg = self.schedule.at(t)
        self.entered(seg)                   # logs a 'segment' event when a segment starts
        s = Scene().disk((0, 0), self.R, self.cfg["background"])
        if seg.name == "stim":
            s.ring((0, 0), self.cfg["radius"], self.cfg["width"], self.cfg["color"])
        for f in flies:
            f.state["on"] = f.valid and geo.on_ring(f.pos, self.cfg["radius"], self.cfg["width"])
        return s

    def fly_record(self, fly):              # logged to data.h5:/experiment every update
        return {"on_ring": fly.state.get("on", False)}
```

3. Put the numbers in `config.yaml` (or one YAML per variant) under `experiment:`. Also set `n_targets` (default flies) and, for a ported script, `legacy:`.
4. Run `python -m pytest -q tests/test_experiments.py`. Every experiment is run through its whole schedule with simulated flies.

Building blocks:
- `experiments/trail/task.py`: `TrailTask` (ring, lasso, surround, in-task rules; `step`, `draw`, `pause`, `configure`, `record`, `frame_record`), `make_lasso`, `ExpandingRings`.
- `experiments/strip/conditions.py`: `Blank`, `Strip`, `SurroundOnStrip`, `Gradient` (`Gradient.legacy`), `Grating`, `record`.
- `experiments/chord/task.py`: `ChordTask`.
- `self.ctx.balanced_order(names, "permutations" | "williams")`: per-dataset counterbalancing.
- `self.ctx.metadata`: this run's metadata (genotype, sex, counts...).

Scene primitives:
- `disk`, `ring`, `arc`, `sector`, `ellipse`
- `rect`, `gradient_rect`, `polygon`
- `polyline`, `line`
