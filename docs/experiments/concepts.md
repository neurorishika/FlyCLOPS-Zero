# Key ideas

!!! user "In plain words"
    The words used on every experiment page: **open / closed loop**, **segments**, **counterbalancing**,
    **variants**, experiment **ids and legacy names**, **colours**, and the **units** experiments work in.
    Read this once; the [catalogue](index.md#catalogue) and the family pages use these terms without explaining them again.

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

## See also

- [Experiments catalogue](index.md) · [Writing a new experiment](writing.md)
- [Experiment stage (technical)](../technical/experiment-stage.md)
