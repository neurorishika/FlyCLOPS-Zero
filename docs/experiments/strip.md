# Strip family

!!! user "In plain words"
    In a **strip** experiment the flies see a **straight band of light** through the middle of the arena, or a
    pattern built around such a band: a **gradient** (bright in the middle, fading to dark), a **grating**
    (bars moving outwards), or a **surround** (the band is invisible, but a small disk of light follows each
    fly while it is inside the band). The question is whether flies prefer or avoid the lit band, and how the
    shape of the light (sharp edge, smooth fade, motion) changes that.

    Most strip experiments show several of these **conditions** one after the other. In the randomised ones
    the order is **counterbalanced** across runs (see [Counterbalancing](index.md#counterbalancing)).

All strip experiments are built from the conditions in `experiments/strip/conditions.py` (see [Under the hood](#shared-building-blocks)).

## Geometry

```text
   axis: vertical                         axis: horizontal
   band |x| < w/2                         band |y| < w/2

        .--+=====+--.                          .-----------.
      /    |=====|    \                       /             \
     |     |=====|     |                     |===============|
     |     |==+==|     |  -> x               |=======+=======|  centreline y = 0
     |     |=====|     |                     |===============|
      \    |=====|    /                       \             /
        '--+=====+--'                          '-----------'
           |<-w->|                            (y down, as on the camera image)
        centreline x = 0
```

!!! user "In plain words"
    - **Vertical** means the band runs up–down **on the camera image** (the live view); **horizontal** means
      left–right on the image. The centreline always goes through the arena centre.
    - A fly is **on the strip** when its centre is within half the band width of the centreline (for a 20 mm
      band: within 10 mm).
    - Everything outside the arena is clipped by the projector mask: only the arena is lit.

**Gradient profile** (`Gradient.legacy`, `width` 20 mm, `gradient_width` 20 mm, multiplier *m*): full drive at the
centreline, falling **linearly in drive level** to the background at 20·*m* mm from it.

```text
 drive
  1.0 |*
      |  *  .                  m = 1   : ramp ends at 20 mm
      |    *    .              m = 2   : ramp ends at 40 mm  (.)
  0.5 |      *      .
      |        *        .
  0.0 +----------*----------.---------->  distance from centreline (mm)
      0         20         40
```

!!! note "Drive, not light"
    The ramp is linear in **drive level**. The projector's light output is not linear in drive (see
    [Colours and intensities](index.md#colours-and-intensities)), so the light profile is not a straight line.
    The flat-field correction makes a given drive level equally bright everywhere in the arena.

## Strip sequence

`strip/strip_sequence/{blueback, noblueback}` · **open loop** · legacy `closed_loop_trail_strip_blueback`, `closed_loop_trail_strip_noblueback`

<figure markdown="span">
  ![strip_sequence/noblueback preview](../assets/experiments/strip__strip_sequence__noblueback.png){ loading=lazy width="900" }
  <figcaption><code>strip/strip_sequence/noblueback</code>: black burn-in, a 5 mm red strip, then a 10 mm red strip.</figcaption>
</figure>

<figure markdown="span">
  ![strip/strip_sequence/blueback on the real rig](../assets/experiments/real/strip__strip_sequence__blueback.png){ loading=lazy width="900" }
  <figcaption><b>On the real rig:</b> <code>strip/strip_sequence/blueback</code> in a real session recorded on 2026-05-19 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
</figure>

!!! user "In plain words"
    After 1 min of black, one or more **static vertical strips** are shown, 10 min each. The strip does not
    react to the flies (open loop, despite the legacy names).

| variant | schedule | strips | colours |
|---|---|---|---|
| `blueback` | `burn_in` 60 s → `strip` 600 s (11 min) | one 10 mm strip | magenta on blue |
| `noblueback` | `burn_in` 60 s → `thin` 600 s → `thick` 600 s (21 min) | 5 mm, then 10 mm | red on black |

| key | default (`noblueback`) | unit | meaning |
|---|---|---|---|
| `n_targets` | 5 | flies | number of flies |
| `burn_in_s` / `burn_in_background` | 60 / `[0, 0, 0]` | s / RGB | blank lead-in |
| `strip_s` | 600 | s | duration of each strip |
| `strips` | `[{name: thin, width: 5}, {name: thick, width: 10}]` | list | segment name and band width (mm), in order |
| `color` / `background` | `[1, 0, 0]` / `[0, 0, 0]` | RGB | strip / arena colour |

!!! info "Legacy differences"
    - `blueback`: legacy stroked a 5 mm rectangle with a 5 mm line, so the flies saw a **~10 mm** band
      (while its detector used 5 mm). The width here is the visible 10 mm.
    - `noblueback`: the legacy script crashed before drawing; there are no reference sessions.

## Strip–surround alternation { #strip-surround-alternation }

`strip/strip_surround_alternation` · **mixed** · 30 min · legacy `strip_alternation_surround_noblueback`

<figure markdown="span">
  ![strip_surround_alternation preview](../assets/experiments/strip__strip_surround_alternation.png){ loading=lazy width="900" }
  <figcaption><code>strip/strip_surround_alternation</code>: black burn-in, a horizontal 20 mm red strip, then the surround condition (a red disk around each fly inside the invisible band).</figcaption>
</figure>

<figure markdown="span">
  ![strip/strip_surround_alternation on the real rig](../assets/experiments/real/strip__strip_surround_alternation.png){ loading=lazy width="900" }
  <figcaption><b>On the real rig:</b> <code>strip/strip_surround_alternation</code> in a real session recorded on 2026-05-29 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
</figure>

!!! user "In plain words"
    10 min of black, then 10 min of a **horizontal red strip** (open loop), then 10 min where the strip is
    **invisible** and a red disk of 5 mm radius lights up around each fly **while it is inside the band**
    (closed loop). Like the trail surround, it asks whether flies stay in a place because they *see* it
    from afar or because it is lit *where they are*.

**Schedule:** `burn_in` 600 s → `strip` 600 s → `surround` 600 s (fixed order).

| key | default | unit | meaning |
|---|---|---|---|
| `n_targets` | 5 | flies | number of flies |
| `burn_in_s` | 600 | s | blank lead-in (background colour) |
| `condition_s` | 600 | s | duration of `strip` and of `surround` |
| `width` | 20 | mm | band width |
| `surround_radius` | 5 | mm | disk around each fly in the band |
| `color` / `background` | `[1, 0, 0]` / `[0, 0, 0]` | RGB | red on black |

Checked against a recorded legacy session (March 2026): on-strip, distance and surround colour agree 100 %.

## Randomized strip / surround / smooth

`strip/randomized_strip_surround_smooth` · **mixed** · 30 min · **counterbalanced (6 orders)** · legacy `randomized_strip_surround_smooth`

<figure markdown="span">
  ![randomized_strip_surround_smooth preview](../assets/experiments/strip__randomized_strip_surround_smooth.png){ loading=lazy width="900" }
  <figcaption><code>strip/randomized_strip_surround_smooth</code>: burn-in, then strip, surround and gradient in a counterbalanced order (this simulation's order shown).</figcaption>
</figure>

<figure markdown="span">
  ![strip/randomized_strip_surround_smooth on the real rig](../assets/experiments/real/strip__randomized_strip_surround_smooth.png){ loading=lazy width="900" }
  <figcaption><b>On the real rig:</b> <code>strip/randomized_strip_surround_smooth</code> in a real session recorded on 2026-08-14 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
</figure>

!!! user "In plain words"
    7.5 min of black, then three **horizontal** red-on-black conditions, 7.5 min each, in an order chosen to
    balance the dataset: a sharp **strip**, the **surround** disk, and a smooth **gradient**.

**Schedule:** `burn_in` 450 s first, then `strip`, `surround`, `gradient` (450 s each) in the least-used of
the 6 permutations for this dataset × group × sex.

| key | default | unit | meaning |
|---|---|---|---|
| `n_targets` | 5 | flies | number of flies |
| `burn_in_s` / `condition_s` | 450 / 450 | s | durations |
| `width` | 20 | mm | band width (strip, surround band, gradient's legacy `width`) |
| `surround_radius` | 5 | mm | surround disk radius |
| `gradient_width` | 20 | mm | gradient ramp: full drive at the centreline → background at 20 mm |
| `color` / `background` | `[1, 0, 0]` / `[0, 0, 0]` | RGB | red on black |

## Randomized strip / surround / gradient / grating

`strip/randomized_strip_surround_gradient_grating` · **mixed** · 30 min · **counterbalanced (120 orders)** · legacy `randomized_strip_surround_gradient_grating`

<figure markdown="span">
  ![randomized_strip_surround_gradient_grating preview](../assets/experiments/strip__randomized_strip_surround_gradient_grating.png){ loading=lazy width="900" }
  <figcaption><code>strip/randomized_strip_surround_gradient_grating</code>: the five conditions in one counterbalanced order. In the surround panel, the one fly inside the (invisible) band carries a red disk.</figcaption>
</figure>

<figure markdown="span">
  ![strip/randomized_strip_surround_gradient_grating on the real rig](../assets/experiments/real/strip__randomized_strip_surround_gradient_grating.png){ loading=lazy width="900" }
  <figcaption><b>On the real rig:</b> <code>strip/randomized_strip_surround_gradient_grating</code> in a real session recorded on 2026-11-25 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
</figure>

!!! user "In plain words"
    Five **vertical** red-on-black conditions in a balanced order: **blank** (1 min), **strip**, **surround**,
    **gradient** and a **grating** of bars moving outwards from the centreline (7 min 15 s each). The blank
    is one of the shuffled conditions, as in the legacy script, so it is not always first.

**Schedule:** `burn_in` 60 s and `strip`, `surround`, `gradient`, `grating` 435 s each, in the least-used of all 120 permutations.

| key | default | unit | meaning |
|---|---|---|---|
| `n_targets` | 3 | flies | number of flies |
| `burn_in_s` / `condition_s` | 60 / 435 | s | durations |
| `width` | 20 | mm | band width |
| `surround_radius` | 5 | mm | surround disk radius |
| `gradient_width` | 20 | mm | gradient ramp width |
| `grating.bar_width` / `grating.gap_width` | 5 / 5 | mm | bar and gap (period 10 mm) |
| `grating.speed` | 15 | mm/s | bar speed (1.5 bars/s pass a point) |
| `grating.direction` | `outward` | `outward` \| `inward` | bars move away from / towards the centreline |
| `color` / `background` | `[1, 0, 0]` / `[0, 0, 0]` | RGB | red on black |

## Gradient motion

`strip/gradient_motion` · **open loop** · 21 min · **counterbalanced (6 orders)** · legacy `gradient_motion`

<figure markdown="span">
  ![gradient_motion preview](../assets/experiments/strip__gradient_motion.png){ loading=lazy width="900" }
  <figcaption><code>strip/gradient_motion</code>: moving grating, static gradient and blank, in one counterbalanced order.</figcaption>
</figure>

<figure markdown="span">
  ![strip/gradient_motion on the real rig](../assets/experiments/real/strip__gradient_motion.png){ loading=lazy width="900" }
  <figcaption><b>On the real rig:</b> <code>strip/gradient_motion</code> in a real session recorded on 2026-08-14 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
</figure>

!!! user "In plain words"
    A **blank** minute, a **static gradient** (10 min) and a **moving grating** (10 min), vertical, red on
    black, in a balanced order. It compares a smooth static stimulus with a moving one.

**Schedule:** `burn_in` 60 s, `gradient` 600 s, `grating` 600 s in the least-used of the 6 permutations (the blank is included in the order).

| key | default | unit | meaning |
|---|---|---|---|
| `n_targets` | 3 | flies | number of flies |
| `burn_in_s` / `condition_s` | 60 / 600 | s | durations |
| `width` | 20 | mm | band width (`on_strip` tolerance; gradient's legacy `width`) |
| `gradient_width` | 20 | mm | gradient ramp width |
| `grating` | `{bar_width: 5, gap_width: 5, speed: 15, direction: outward}` | mm, mm/s | as above |
| `color` / `background` | `[1, 0, 0]` / `[0, 0, 0]` | RGB | red on black |

## Gradient width variation

`strip/gradient_width_variation` · **open loop** · 30 min · **counterbalanced (Williams square, 6 orders)** · legacy `gradient_width_variation`

<figure markdown="span">
  ![gradient_width_variation preview](../assets/experiments/strip__gradient_width_variation.png){ loading=lazy width="900" }
  <figcaption><code>strip/gradient_width_variation</code>: darkness and the five gradient widths, in one Williams-square order.</figcaption>
</figure>

<figure markdown="span">
  ![strip/gradient_width_variation on the real rig](../assets/experiments/real/strip__gradient_width_variation.png){ loading=lazy width="900" }
  <figcaption><b>On the real rig:</b> <code>strip/gradient_width_variation</code> in a real session recorded on 2026-11-20 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
</figure>

!!! user "In plain words"
    **Darkness** and **five gradients** of different steepness, 5 min each, vertical, red on black. The
    ramp ends at 5, 10, 20, 40 or 80 mm from the centreline (the 80 mm one still leaves about 6 % drive at
    the arena edge). The order follows a **Williams square**, so over 6 runs each condition appears once in
    every position and every condition follows every other exactly once.

**Schedule:** `dark`, `grad_0.25x`, `grad_0.5x`, `grad_1x`, `grad_2x`, `grad_4x` (300 s each), in the least-used row of a 6 × 6 Williams square.

| key | default | unit | meaning |
|---|---|---|---|
| `n_targets` | 5 | flies | number of flies |
| `condition_s` | 300 | s | duration of each condition |
| `width` | 20 | mm | legacy band width (`on_strip` = within 10 mm of the centreline, for every multiplier) |
| `gradient_width` | 20 | mm | ramp width before scaling |
| `multipliers` | `[0.25, 0.5, 1, 2, 4]` | — | one gradient per multiplier, named `grad_<m>x` |
| `color` / `background` | `[1, 0, 0]` / `[0, 0, 0]` | RGB | red on black |

## What is logged

!!! user "In plain words"
    For every fly at every update: how far it is from the centreline, whether it is inside the band, and the
    colour under it. For every update: which condition was on.

**Per fly** (`experiment` table, `conditions.record`):

| field | type | meaning |
|---|---|---|
| `distance_from_centerline` | mm | distance from the centreline (`inf` if not tracked) |
| `on_strip` | bool | inside the band (`distance < width/2`), in every condition, blank included |
| `red_at_position`, `green_at_position`, `blue_at_position` | 0–1 | drive shown at the fly's position (gradient: the ramp value; grating: bar or gap at that moment; surround: the colour while in the band) |

**Per update** (`experiment_frames`): `segment_index`, `segment`, `condition` (= segment name) and
`stimulus_mode` in the legacy numbering: `0` blank, `1` strip, `2` surround, `3` gradient, `4` grating.
Plus the framework columns (see [Experiment stage](../technical/experiment-stage.md#what-is-logged)).
The chosen order is in `experiment_setup.json` (`order`), the `segment_order` event, and `metadata.json: balance.order`.

## How to run

=== "Run console"

    Create a dataset for the strip experiment (**New…**, then choose e.g. `strip/gradient_motion`), fill in the
    flies, press **Start run**. The order is chosen when the run starts and shown in the review. See
    [Run console](../user-guide/run-console.md) and [Datasets & groups](../user-guide/datasets.md).

=== "Command line"

    ```bash
    python scripts/datasets.py create CS_gradients --experiment gradient_width_variation
    # test run without hardware (3 flies; the synthetic camera has 4, so set --n-targets 4)
    python scripts/run_experiment.py strip/gradient_motion --camera synthetic --headless --n-targets 4 --fit-duration 20
    ```

=== "Simulator"

    ```bash
    python scripts/simulate_experiment.py strip/gradient_motion --n-flies 3 --no-ui
    python scripts/simulate_experiment.py --dataset CS_gradients      # the dataset's experiment (empty balancing history)
    ```

## Shared building blocks

??? tech "Under the hood: conditions (`experiments/strip/conditions.py`)"
    Each condition draws one full-arena stimulus around the centreline through the arena centre and fills
    a per-fly state dict. `Condition(background=BLACK, width=20.0, axis="vertical", color=RED)`.

    | class | `KIND`, `CODE` | draws | colour at the fly |
    |---|---|---|---|
    | `Blank` | `blank`, 0 | nothing (background disk) | background |
    | `Strip` | `strip`, 1 | `draw_strip`: a rectangle `|x| < w/2` (or `|y|`), 2·(R+1) mm long | `color` if on the strip |
    | `SurroundOnStrip(radius=5.0)` | `surround`, 2 | a disk of `radius` around each **valid fly inside the band** (`per_fly`) | `color` if on the strip |
    | `Gradient(ramp_start, ramp_end)` | `gradient`, 3 | a solid band to `ramp_start`, then two `Scene.gradient_rect` linear ramps to the background at `ramp_end` | `color·(1−a) + background·a`, `a` = linear position in the ramp |
    | `Grating(bar_width=5, gap_width=5, speed=15, direction="outward")` | `grating`, 4 | mirrored bars from `grating_bars` | `color` if the distance falls in a bar |

    `Gradient.legacy(width, gradient_width, multiplier)` reproduces the legacy 5-mode definition:
    `ramp_start = max(w/2 − gw/2, 0)·m`, `ramp_end = (w/2 + gw/2)·m`. With the shipped `20/20` this is
    `0 → 20·m` mm. Legacy drew 200 stepped rectangles; here the ramp is exact (per-vertex colours).

    `condition.render(t, R, flies, states)` (t = time within the segment) returns the `Scene` (background
    disk of radius R, then the pattern drawn to `R + 1` mm; the renderer's arena mask clips it) and updates
    `states[fly.id]` with `dist`, `on_strip`, `color`. Strip and grating shapes are clipped to the arena by
    the projector mask (`display.mask_arena`); legacy lit the bounding square.

??? tech "Under the hood: drawing helpers (`experiments/strip/drawing.py`)"
    - `StripSpec(width=20.0, axis="vertical", offset=0.0)`; `draw_strip(scene, spec, color, extent)`.
    - `grating_bars(t, bar_width, gap_width, speed, extent, direction)`: `period = bar + gap`,
      `phase = (speed·t) mod period` (`inward`: `period − phase`); returns intervals `[d0, d1)` of distance from
      the centreline, starting at `phase − period`, clipped to `[0, extent]`.
    - `draw_grating(scene, bars, axis, color, extent)` draws each interval on both sides (mirrored).

??? tech "Under the hood: counterbalancing in the experiments"
    ```python title="experiments/strip/gradient_width_variation/experiment.py (setup)"
    self.conditions = {"dark": Blank(**band)}
    for m in c["multipliers"]:
        self.conditions[f"grad_{m:g}x"] = Gradient.legacy(gradient_width=c["gradient_width"], multiplier=m, **band)
    order = self.ctx.balanced_order(list(self.conditions), "williams")
    self.schedule = Schedule([(n, c["condition_s"]) for n in order])
    ```

    `balanced_order` is called in `setup()`, so the order is fixed before the stage reports ready. A Williams
    square needs an even number of conditions (`ValueError` otherwise). See
    [Counterbalancing](index.md#counterbalancing).

## See also

- [Experiments overview and catalogue](index.md)
- [Trail family](trail.md) · [Chord family](chord.md) · [Static & example](static.md)
- [Writing a new experiment](writing.md)
- [Run console](../user-guide/run-console.md) · [Experiment simulator](../user-guide/simulator.md) · [Datasets & groups](../user-guide/datasets.md)
- [Experiment stage](../technical/experiment-stage.md) · [Illumination uniformity](../technical/uniformity.md)
- API: [experiments](../reference/api/experiments.md) · [stimulus](../reference/api/stimulus.md)
