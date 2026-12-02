# Experiments

!!! user "In plain words"
    An **experiment** is a short Python script that decides **what light to draw where, and when**, given
    where the flies are right now. You choose it once, when you create a **dataset**; every run in that
    dataset uses the same experiment.

How it works during a run:

1. About a hundred times a second the rig tells the script where every fly is (in millimetres).
2. The script answers with a picture: a ring, a stripe, a disk around a fly, or nothing.
3. The projector shows that picture on the arena.
4. The script also writes down, for every fly, what it saw and what state it was in (for example "on the
   trail" or "inside the stripe").

This page explains the words used on the experiment pages and lists every experiment that exists.


!!! info "Pictures on the family pages"
    Each experiment has a **preview** (one panel per segment, drawn by the simulator with model flies, so you can see every
    segment) and, for 21 of the 28 experiments, an **"On the real rig"** strip: four frames from a real recorded session
    (camera image with the projected stimulus blended on top). The real sessions were run with the legacy system using the
    same paradigm; the stimulus geometry and timing are the same in FlyCLOPS-Zero
    ([legacy parity](../technical/legacy-parity.md)).

## Closed loop and open loop

!!! user "In plain words"
    **Open loop**: the picture does **not** depend on the flies. **Closed loop**: the picture **reacts** to
    the flies. The loop type goes into the run's name (the **run tag**): `co` = closed, `ol` = open, `mixed`.

| loop | run tag | what it means | examples |
|---|---|---|---|
| **Open** | `ol` | the picture does not depend on the flies; they are still tracked and recorded | a static ring, a stripe, a moving grating |
| **Closed** | `co` | the picture reacts to the flies | a path appears in front of a fly walking towards the ring; a disk lights up around a fly while it stands on an invisible ring |
| **Mixed** | `mixed` | some parts of the run are open loop and others closed loop | 10 min of a visible ring, then 10 min of the "surround" disk |

??? tech "Under the hood"
    Every experiment class must set `LOOP = "closed" | "open" | "mixed"`; `registry.load_experiment_class`
    refuses a class without it. `LOOP` follows **what is drawn**, not the legacy script name: several
    legacy "closed_loop_…" scripts drew nothing that depends on the flies (`background_alternation`, the
    two `expanding_trail/*_slow` variants, `strip_sequence`), so they are `open` here. The run tag is
    `{YYYYMMDD}_{experimenter}_bh_{co|ol|mixed}_r{NN}_{rig.id}_{M}m_{F}f` (see
    [Datasets & groups](../user-guide/datasets.md)).

## Segments and schedules

!!! user "In plain words"
    A run is split into **segments**: named blocks of time, one after the other. The list of segments is the
    **schedule**; the run ends by itself when the last segment is over.

A typical run is

| segment | what the flies see | how long |
|---|---|---|
| `burn_in` | a black arena (the flies settle) | 60 s |
| `stim` | the stimulus | 900 s (15 min) |

- The run console shows the schedule as a coloured timeline with a cursor.
- Burn-in and other blank segments **are recorded** (camera video and tracking), unlike in the old
  FlyProjection rig.

??? tech "Under the hood"
    `flyclopszero.experiments.base.Schedule([("burn_in", 60), ("stim", 900, {...})])` builds an ordered list
    of `Segment(index, name, start, duration, params)`. `schedule.at(t)` returns the segment in effect with
    `seg.t` = time within it; `schedule.total` is the run length, and `Experiment.is_finished(t)` returns true
    once `t >= schedule.total` (the experiment stage then ends the run with reason `schedule_complete`).
    Segment names may repeat (`blindness_alternation` has `blueback, noblueback, blueback, noblueback`);
    the `index` is unique. The default `frame_record` logs `segment_index` and `segment` on every update,
    and `Experiment.entered(seg)` logs a `segment` event the first time a segment is seen. Helpers:
    `Schedule.alternating(a, b, n_repeats, pre, post, start_with_b)` and `Schedule.shuffled(segments, rng, pre, post)`.

    For hardware checks, `--fit-duration S` (config `experiment.fit_duration_s`) scales every segment so the
    whole schedule takes `S` seconds; `--duration S` (`experiment.max_duration_s`) cuts the run at `S` seconds.

## Counterbalancing

!!! user "In plain words"
    Some experiments show several **conditions** (for example a stripe, a gradient and a grating). So that a
    fly's tiredness or habituation does not mix with the effect of the condition, each new run gets the order
    that has been used **least** so far, for the same kind of flies. You don't choose the order.

- **"The same kind of flies"** means: the same **dataset**, the same **group** (genotype × manipulation,
  e.g. `OrcoCsChr [ATR]`) and the same **sex**.
- **What counts:** only runs that **completed** and that you **included** in the review. A rejected run
  frees its slot, so the next run repeats that order. A new dataset starts from zero.
- **When:** the order is picked when you press **Start run**, shown in the review, and stored in the run's
  `metadata.json`.

Two schemes are used:

| scheme | candidate orders | used by |
|---|---|---|
| `permutations` | every possible order (3 conditions: 6, 5 conditions: 120) | `strip/gradient_motion`, `strip/randomized_strip_surround_smooth`, `strip/randomized_strip_surround_gradient_grating` |
| `williams` | the rows of a **Williams square**: each condition appears once in every position, and every ordered pair of conditions is adjacent exactly once (needs an even number of conditions; 6 conditions: 6 orders) | `strip/gradient_width_variation` |

??? tech "Under the hood"
    An experiment calls `self.ctx.balanced_order(conditions, scheme)` in `setup()`
    (`ExperimentContext.balanced_order`, `src/flyclopszero/experiments/base.py`). It calls
    `ordering.select_balanced_order(conditions, ctx.order_history, ctx.rng, scheme)`:

    1. `candidate_orders` builds all permutations, or the rows of `williams_square(n)` (first row
       `0, 1, n-1, 2, n-2, …`; row `r` adds `r` mod `n`).
    2. `count_orders` counts how often each candidate occurs in the history.
    3. The pool of least-used candidates is taken and one is drawn with the run's seeded RNG.

    It returns and logs (`segment_order` event) a dict: `order`, `scheme`, `n_candidates`, `n_history`,
    `n_history_matching`, `min_count`, `pool_size`. The experiment stage writes it to
    `experiment_setup.json` (`order`), and the supervisor copies it to `metadata.json: balance.order`.

    The history comes from the supervisor (`run/session.py: prepare_run`): the balancing **cell** is
    `datasets.schema.balance_cell(pre, exp_id)` = `{experiment, genotype: group_label(pre), sex}`, and
    `Dataset.order_history(cell)` collects `balance.order.order` from earlier runs for which
    `counts_for_balancing(meta)` is true (`run.status == "completed"` and `post.decision == "include"`).
    Test runs (no dataset) get an empty history. The legacy `data/order_history/` CSVs are no longer read.
    `registry.describe()` flags an experiment as `balanced` if its source contains `balanced_order(`.

## Variants

!!! user "In plain words"
    Some experiments come in **variants**: the same procedure with different numbers or colours. For example
    the closed-loop trail exists as `blueback` (magenta ring on blue), `noblueback` (red ring on black),
    `thick_blueback` (20 mm ring) and `thin_blueback` (1.5 mm ring). Each variant is its own experiment: a
    dataset uses exactly one, and counterbalancing never mixes them.

??? tech "Under the hood"
    A folder with `experiment.py` and **one** `config.yaml` is one experiment. A folder with several
    `<variant>.yaml` files (and no `config.yaml`; having both is an error) gives one experiment per file.
    The YAML may only contain `experiment:` (numbers, colours, durations) and `legacy:` (old script names);
    anything that changes *behaviour* (lassos on/off, surround vs visible, a different schedule shape or
    ordering rule) is a separate `experiment.py`. See [Writing a new experiment](writing.md#step-3-the-config).

## Experiment ids and legacy names

!!! user "In plain words"
    Every experiment has an **id**: its folder path under `experiments/`, plus the variant name if there is
    one. Examples: `trail/surround_trail`, `trail/closed_loop_trail/blueback`. Wherever the software asks
    for an experiment you can also type the **old FlyProjection script name** (`closed_loop_trail_blueback`)
    or just the last part of the id if it is unique (`gradient_motion`).

| you type | resolves to | why |
|---|---|---|
| `trail/closed_loop_trail/blueback` | `trail/closed_loop_trail/blueback` | full id |
| `closed_loop_trail_blueback` | `trail/closed_loop_trail/blueback` | legacy name in `blueback.yaml` |
| `gradient_motion` | `strip/gradient_motion` | unique last component (and legacy name) |
| `blueback` | error: ambiguous | four variants are called `blueback` |

??? tech "Under the hood"
    `registry._scan()` walks `experiments/` (skipping folders that start with `.` or `_`). For a folder
    `rel` with `experiment.py`: `config.yaml` → id `rel`; `v.yaml` → id `rel/v`. `legacy:` may be a string
    or a list. `registry.resolve(name)` accepts a full id (optionally prefixed `experiments/`), then any id
    whose `legacy` list contains `name` or whose last component equals `name`; more than one hit raises
    `KeyError("… is ambiguous")`. `registry.family(id)` is the first path component (`trail`), used as the
    default assay label (`Experiment.ASSAY` overrides it). List everything with:

    ```bash
    python -c "from flyclopszero.experiments import registry; print('\n'.join(registry.discover()))"
    ```

## Catalogue

!!! user "In plain words"
    All 28 experiments. **Loop**: `closed` / `open` / `mixed` (see above). **Duration** is the full schedule,
    blank parts included. **Balanced** = the order of conditions is counterbalanced. Click the family to see
    the details, pictures and parameters.

### Trail family

Rings ("trails") of light the flies can follow; lassos guide a fly onto the ring. Details: [Trail family](trail.md).

| experiment and legacy name | loop, duration | what the flies see |
|---|---|---|
| [`trail/closed_loop_trail/blueback`](trail.md#closed-loop-trail)<br>legacy: `closed_loop_trail_blueback` | closed, 16 min | magenta ring r 50 mm, 5 mm wide, on blue; lassos guide flies onto it |
| [`trail/closed_loop_trail/noblueback`](trail.md#closed-loop-trail)<br>legacy: `closed_loop_trail_noblueback` | closed, 16 min | same, red ring on black |
| [`trail/closed_loop_trail/thick_blueback`](trail.md#closed-loop-trail)<br>legacy: `closed_loop_thick_trail_blueback` | closed, 16 min | magenta ring r 40 mm, 20 mm wide, on blue, with lassos |
| [`trail/closed_loop_trail/thin_blueback`](trail.md#closed-loop-trail)<br>legacy: `closed_loop_thin_trail_blueback` | closed, 16 min | magenta ring r 40 mm, 1.5 mm wide, on blue, with lassos |
| [`trail/surround_trail_lasso`](trail.md#surround-trail-with-lassos)<br>legacy: `closed_loop_trail_surround` | closed, 16 min | invisible ring and lassos; a disk of 10 mm radius around each fly turns magenta while it is on them |
| [`trail/surround_trail`](trail.md#surround-trail)<br>legacy: `closed_loop_trail_surround_nolasso` | closed, 16 min | invisible ring; a disk of 10 mm radius around each fly turns magenta while it is on the ring |
| [`trail/static_trail/blueback`](trail.md#static-trail)<br>legacy: `open_loop_trail_nolasso`, `trail_blueback_nolasso` | open, 16 min | static magenta ring r 50 mm on blue, no lassos |
| [`trail/static_trail/noblueback`](trail.md#static-trail)<br>legacy: `open_loop_trail_noblue_nolasso` | open, 16 min | static red ring r 50 mm on black |
| [`trail/static_trail/long_blueback`](trail.md#static-trail)<br>legacy: `open_loop_trail_blueback` | open, 60 min | 15 min blue, 30 min magenta ring r 42.5 mm on blue, 15 min blue |
| [`trail/expanding_trail/blueback_slow`](trail.md#expanding-trail)<br>legacy: `closed_loop_trail_blueback_nolasso_dynamic` | open, 16 min | magenta ring on blue growing 5 → 60 mm over 10 min |
| [`trail/expanding_trail/noblueback_slow`](trail.md#expanding-trail)<br>legacy: `closed_loop_trail_noblueback_nolasso_dynamic` | open, 16 min | red ring on black growing 5 → 60 mm over 10 min |
| [`trail/expanding_trail/fast`](trail.md#expanding-trail)<br>legacy: `open_loop_trail_nolasso_dynamic` | open, 16 min | magenta ring on blue growing 5 → 75 mm every 10 s |
| [`trail/expanding_trail/fast_multi`](trail.md#expanding-trail)<br>legacy: `open_loop_trail_nolasso_dynamic_mult` | open, 4 min 1 s | overlapping expanding magenta rings on blue |
| [`trail/background_alternation`](trail.md#background-alternation)<br>legacy: `closed_loop_trail_alternation_nolasso` | open, 22 min | 10 min red 3 mm ring on black, then 10 min magenta 5 mm ring on blue |
| [`trail/blindness_alternation`](trail.md#blindness-alternation)<br>legacy: `blindness_trail_alternation` | closed, 6 min | ring with lassos, magenta-on-blue and red-on-black blocks of 60 s, twice |
| [`trail/trail_surround_alternation/blueback`](trail.md#trail-surround-alternation)<br>legacy: `trail_alternation_surround_blueback` | mixed, 22 min | 10 min visible magenta ring on blue, then 10 min surround disk |
| [`trail/trail_surround_alternation/noblueback`](trail.md#trail-surround-alternation)<br>legacy: `trail_alternation_surround_noblueback` | mixed, 22 min | same, red on black |

### Strip family

Straight bands, gradients and gratings through the arena centre. Details: [Strip family](strip.md).

| experiment and legacy name | loop, duration, balanced | what the flies see |
|---|---|---|
| [`strip/strip_sequence/blueback`](strip.md#strip-sequence)<br>legacy: `closed_loop_trail_strip_blueback` | open, 11 min, balanced: no | one vertical 10 mm magenta strip on blue |
| [`strip/strip_sequence/noblueback`](strip.md#strip-sequence)<br>legacy: `closed_loop_trail_strip_noblueback` | open, 21 min, balanced: no | vertical red strip on black, 5 mm then 10 mm |
| [`strip/strip_surround_alternation`](strip.md#strip-surround-alternation)<br>legacy: `strip_alternation_surround_noblueback` | mixed, 30 min, balanced: no | horizontal 20 mm red strip, then a disk of 5 mm radius around each fly inside the (invisible) strip |
| [`strip/randomized_strip_surround_smooth`](strip.md#randomized-strip-surround-smooth)<br>legacy: `randomized_strip_surround_smooth` | mixed, 30 min, balanced: yes (6 orders) | horizontal strip, strip-surround and smooth gradient |
| [`strip/randomized_strip_surround_gradient_grating`](strip.md#randomized-strip-surround-gradient-grating)<br>legacy: `randomized_strip_surround_gradient_grating` | mixed, 30 min, balanced: yes (120 orders) | blank, strip, strip-surround, gradient, moving grating (vertical) |
| [`strip/gradient_motion`](strip.md#gradient-motion)<br>legacy: `gradient_motion` | open, 21 min, balanced: yes (6 orders) | blank, static gradient, moving grating |
| [`strip/gradient_width_variation`](strip.md#gradient-width-variation)<br>legacy: `gradient_width_variation` | open, 30 min, balanced: yes (Williams, 6 orders) | darkness and five gradient widths |

### Chord family

Details: [Chord family](chord.md).

| experiment and legacy name | loop, duration | what the flies see |
|---|---|---|
| [`chord/closed_loop_chord_blueback`](chord.md#closed-loop-chord)<br>legacy: `closed_loop_chord_blueback` | closed, 1 min | a red line through the centre, parallel to the fly's heading, when the fly walks towards the centre |

### Static family and example

Details: [Static & example](static.md).

| experiment and legacy name | loop, duration | what the flies see |
|---|---|---|
| [`static/darkness_no_stimulus`](static.md#darkness-no-stimulus)<br>legacy: `darkness_no_stimulus` | open, 10 min | nothing (projector black); tracking and recording only |
| [`static/thermal_quadrants`](static.md#thermal-quadrants)<br>legacy: `thermal_quadrants` | open, 60 min | four coloured quadrants (blue, red, magenta, black) |
| [`examples/sample`](static.md#sample)<br>legacy: — | open, 2 min 12 s | example for programmers: 6 s blue, 2 min magenta ring, 6 s blue |

??? tech "Under the hood"
    The table was produced with `registry.discover()` and `registry.describe(id)` (dry `setup()` with an empty
    balancing history, arena 75 mm). Reproduce it:

    ```python
    from flyclopszero.experiments import registry
    for i in registry.discover():
        d = registry.describe(i)
        print(i, d["legacy"], d["loop"], d["duration_s"], d["balanced"])
    ```

    `describe()` is also what fills the experiment list in the **New dataset** dialog of the run console
    (id, legacy names, the first paragraph of the module docstring, loop and duration). If the dry setup
    raises, `describe()` returns the error in `setup_error` and logs a warning (`dry setup of … failed`);
    the dialog then shows the duration as `?`.

## Colours and intensities

!!! user "In plain words"
    Colours in the experiment files are three numbers **red, green, blue**, each from 0 to 1. A number like
    `0.5` means **half the drive** of that projector channel, not half the light. The rig corrects the
    projector so a given number gives the same brightness everywhere in the arena.

| colour | meaning |
|---|---|
| `[1, 0, 0]` | full red |
| `[0, 0, 1]` | full blue |
| `[1, 0, 1]` | magenta |
| `[0, 0, 0]` | black (off) |

??? tech "Under the hood"
    Colour values are **drive levels** (the legacy meaning), made spatially uniform by the flat-field
    correction: the shader outputs `R⁻¹(g · R(in))` per channel, where `R` is the measured response curve and
    `g` the per-pixel gain (see [Illumination uniformity](../technical/uniformity.md)). Because `R` is not
    linear (red gains only +9.5 % of light from 90 → 100 % drive), a linear ramp in drive (the strip
    gradients) is **not** a linear ramp in light. In experiments, the projector filter is either red (red-only
    stimulation) or none.

## Units and coordinates

!!! user "In plain words"
    Experiments measure everything in **millimetres from the arena centre**, seconds and degrees/radians. The
    arena is 75 mm in radius. "Up" and "down" in the experiment files are as on the **camera image** (the
    live view), not as you stand at the rig.

??? tech "Under the hood"
    Origin at the arena centre, **x right, y down** (camera image axes), mm; angles in radians, 0 = +x,
    positive towards +y. Speeds in mm/s. Only `Calibration` converts between camera px, projector px and mm.
    Membership tests ("is the fly on the stimulus?") are computed from geometry, never read back from the
    projector image.

## How to run an experiment

Real runs with flies go through the **run console** and are saved in a dataset. The command-line test runs
and the simulator below are for rehearsals and checks: they are not part of any dataset.

=== "Run console (normal runs)"

    1. Start the console: double-click the **FlyCLOPS Experiments** desktop icon, or run `./run_experiments.sh`.
    2. Pick the dataset for this experiment, or press **New…** next to the dataset list, give it a name and
       choose the experiment from the **Experiment** list (it shows the description, loop type and duration).
    3. Fill in the flies and press **Start run**. See [Run console](../user-guide/run-console.md).

=== "Command line (test runs)"

    ```bash
    # no hardware: synthetic camera (4 flies), offscreen rendering, compressed to 30 s
    python scripts/run_experiment.py trail/closed_loop_trail/blueback --camera synthetic --headless --n-targets 4 --fit-duration 30

    # create a dataset for an experiment (legacy names work)
    python scripts/datasets.py create OrcoCsChr_trail --experiment closed_loop_trail_blueback
    ```

=== "Simulator (check the design)"

    ```bash
    python scripts/simulate_experiment.py strip/gradient_motion            # window
    python scripts/simulate_experiment.py strip/gradient_motion --no-ui    # per-segment summary
    ```

    See [Experiment simulator](../user-guide/simulator.md).

??? tech "Under the hood"
    `scripts/run_experiment.py` treats a run as a **test run** (no dataset, saved under `<data_dir>/_unassigned/`)
    when `--no-metadata` is given, or, outside the console, when the camera is not `basler` (e.g. `synthetic`,
    `replay`) or `--fit-duration` or `--headless` is set. `--n-targets` is accepted only for test runs; in a
    dataset run the fly count comes from the metadata. The synthetic camera draws `camera.n_flies` flies
    (default 4), so an experiment with another `n_targets` needs `--n-targets 4`, or the experiment stage stops
    after `experiment.init_timeout_s` (300 s) with "tracking did not initialise". Test runs older than
    `unassigned_keep_days` (14) lose their large files at the start of a later run.

## See also

- [Trail family](trail.md), [Strip family](strip.md), [Chord family](chord.md), [Static & example](static.md)
- [Writing a new experiment](writing.md)
- [Experiment stage (technical)](../technical/experiment-stage.md)
- [Run console](../user-guide/run-console.md) · [Datasets & groups](../user-guide/datasets.md) · [Experiment simulator](../user-guide/simulator.md)
- API: [experiments](../reference/api/experiments.md) · [stimulus](../reference/api/stimulus.md)
- [Legacy FlyProjection](../legacy-flyprojection.md)
