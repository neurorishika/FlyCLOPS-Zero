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

Below: the four **families**, then **every experiment** as a card with a picture from the real rig (or, for the
few without a real recording, from the simulator). The words used on these pages (open / closed loop, segments,
counterbalancing …) are explained in [Key ideas](concepts.md).

## Families

<!-- FAMILIES -->
<div class="grid cards exp-cards exp-families" markdown>

-   [![Trail family](../assets/experiments/thumbs/trail__closed_loop_trail__blueback.jpg){ .exp-thumb loading=lazy }](trail.md)

    [**Trail family**](trail.md){ .exp-name }

    <span class="exp-tag">17 experiments</span>

    Rings ("trails") of light the flies can follow. Lassos guide a fly onto the ring; some versions only light up a disk around a fly while it is on an invisible ring.

-   [![Strip family](../assets/experiments/thumbs/strip__gradient_motion.jpg){ .exp-thumb loading=lazy }](strip.md)

    [**Strip family**](strip.md){ .exp-name }

    <span class="exp-tag">7 experiments</span>

    Straight bands, gradients and moving gratings through the arena centre, often in a counterbalanced order.

-   [![Chord family](../assets/experiments/thumbs/chord__closed_loop_chord_blueback.jpg){ .exp-thumb loading=lazy }](chord.md)

    [**Chord family**](chord.md){ .exp-name }

    <span class="exp-tag">1 experiment</span>

    A line through the arena centre that appears, parallel to the fly's heading, when the fly walks inward.

-   [![Static & example](../assets/experiments/thumbs/static__thermal_quadrants.jpg){ .exp-thumb loading=lazy }](static.md)

    [**Static & example**](static.md){ .exp-name }

    <span class="exp-tag">4 experiments</span>

    Controls (darkness, fixed colour quadrants) and the short example experiment for programmers.

</div>
<!-- /FAMILIES -->

## All experiments { #catalogue }

!!! user "In plain words"
    One card per experiment. The **badges** say whether the picture reacts to the flies (**closed loop**), is
    fixed (**open loop**) or both in turn (**mixed**), how long a run takes (blank parts included), and whether
    the order of conditions changes from run to run (**counterbalanced**). Click a card for the details,
    parameters and pictures.

??? info "About the pictures"
    Most thumbnails are a frame from a **real recorded session** on the rig (camera image with the projected
    stimulus blended on top, about 40 % into the run). Those sessions were run with the legacy system using the same
    paradigm; the stimulus geometry and timing are the same in FlyCLOPS-Zero ([legacy parity](../technical/legacy-parity.md)).
    Experiments that have no real recording show the **simulator preview** instead (model flies as white circles).
    The family pages show every segment.

<!-- CATALOGUE -->
### Trail family { #cat-trail }

Rings ("trails") of light the flies can follow. Lassos guide a fly onto the ring; some versions only light up a disk around a fly while it is on an invisible ring. Details, parameters and pictures: [Trail family](trail.md).

<div class="grid cards exp-cards" markdown>

-   [![trail/closed_loop_trail/blueback: frame from a real rig session](../assets/experiments/thumbs/trail__closed_loop_trail__blueback.jpg){ .exp-thumb loading=lazy }](trail.md#closed-loop-trail)

    [**closed_loop_trail/blueback**](trail.md#closed-loop-trail){ .exp-name }

    <span class="exp-tag exp-closed">closed loop</span> <span class="exp-tag">16 min</span>

    Magenta ring r 50 mm, 5 mm wide, on blue; lassos guide flies onto it

    <span class="exp-legacy">legacy: <code>closed_<wbr>loop_<wbr>trail_<wbr>blueback</code></span>

-   [![trail/closed_loop_trail/noblueback: frame from a real rig session](../assets/experiments/thumbs/trail__closed_loop_trail__noblueback.jpg){ .exp-thumb loading=lazy }](trail.md#closed-loop-trail)

    [**closed_loop_trail/noblueback**](trail.md#closed-loop-trail){ .exp-name }

    <span class="exp-tag exp-closed">closed loop</span> <span class="exp-tag">16 min</span>

    Red ring r 50 mm, 5 mm wide, on black; lassos guide flies onto it

    <span class="exp-legacy">legacy: <code>closed_<wbr>loop_<wbr>trail_<wbr>noblueback</code></span>

-   [![trail/closed_loop_trail/thick_blueback: frame from a real rig session](../assets/experiments/thumbs/trail__closed_loop_trail__thick_blueback.jpg){ .exp-thumb loading=lazy }](trail.md#closed-loop-trail)

    [**closed_loop_trail/thick_blueback**](trail.md#closed-loop-trail){ .exp-name }

    <span class="exp-tag exp-closed">closed loop</span> <span class="exp-tag">16 min</span>

    Magenta ring r 40 mm, 20 mm wide, on blue, with lassos

    <span class="exp-legacy">legacy: <code>closed_<wbr>loop_<wbr>thick_<wbr>trail_<wbr>blueback</code></span>

-   [![trail/closed_loop_trail/thin_blueback: frame from a real rig session](../assets/experiments/thumbs/trail__closed_loop_trail__thin_blueback.jpg){ .exp-thumb loading=lazy }](trail.md#closed-loop-trail)

    [**closed_loop_trail/thin_blueback**](trail.md#closed-loop-trail){ .exp-name }

    <span class="exp-tag exp-closed">closed loop</span> <span class="exp-tag">16 min</span>

    Magenta ring r 40 mm, 1.5 mm wide, on blue, with lassos

    <span class="exp-legacy">legacy: <code>closed_<wbr>loop_<wbr>thin_<wbr>trail_<wbr>blueback</code></span>

-   [![trail/surround_trail_lasso: frame from a real rig session](../assets/experiments/thumbs/trail__surround_trail_lasso.jpg){ .exp-thumb loading=lazy }](trail.md#surround-trail-with-lassos)

    [**surround_trail_lasso**](trail.md#surround-trail-with-lassos){ .exp-name }

    <span class="exp-tag exp-closed">closed loop</span> <span class="exp-tag">16 min</span>

    Invisible ring and lassos; a disk of 10 mm radius around each fly turns magenta while it is on them

    <span class="exp-legacy">legacy: <code>closed_<wbr>loop_<wbr>trail_<wbr>surround</code></span>

-   [![trail/surround_trail: frame from a real rig session](../assets/experiments/thumbs/trail__surround_trail.jpg){ .exp-thumb loading=lazy }](trail.md#surround-trail)

    [**surround_trail**](trail.md#surround-trail){ .exp-name }

    <span class="exp-tag exp-closed">closed loop</span> <span class="exp-tag">16 min</span>

    Invisible ring; a disk of 10 mm radius around each fly turns magenta while it is on the ring

    <span class="exp-legacy">legacy: <code>closed_<wbr>loop_<wbr>trail_<wbr>surround_<wbr>nolasso</code></span>

-   [![trail/static_trail/blueback: frame from a real rig session](../assets/experiments/thumbs/trail__static_trail__blueback.jpg){ .exp-thumb loading=lazy }](trail.md#static-trail)

    [**static_trail/blueback**](trail.md#static-trail){ .exp-name }

    <span class="exp-tag exp-open">open loop</span> <span class="exp-tag">16 min</span>

    Static magenta ring r 50 mm on blue, no lassos

    <span class="exp-legacy">legacy: <code>open_<wbr>loop_<wbr>trail_<wbr>nolasso</code>, <code>trail_<wbr>blueback_<wbr>nolasso</code></span>

-   [![trail/static_trail/noblueback: frame from a real rig session](../assets/experiments/thumbs/trail__static_trail__noblueback.jpg){ .exp-thumb loading=lazy }](trail.md#static-trail)

    [**static_trail/noblueback**](trail.md#static-trail){ .exp-name }

    <span class="exp-tag exp-open">open loop</span> <span class="exp-tag">16 min</span>

    Static red ring r 50 mm on black

    <span class="exp-legacy">legacy: <code>open_<wbr>loop_<wbr>trail_<wbr>noblue_<wbr>nolasso</code></span>

-   [![trail/static_trail/long_blueback: simulator preview](../assets/experiments/thumbs/trail__static_trail__long_blueback.jpg){ .exp-thumb loading=lazy }](trail.md#static-trail)

    [**static_trail/long_blueback**](trail.md#static-trail){ .exp-name }

    <span class="exp-tag exp-open">open loop</span> <span class="exp-tag">60 min</span>

    15 min blue, 30 min magenta ring r 42.5 mm on blue, 15 min blue

    <span class="exp-legacy">legacy: <code>open_<wbr>loop_<wbr>trail_<wbr>blueback</code></span>

-   [![trail/expanding_trail/blueback_slow: simulator preview](../assets/experiments/thumbs/trail__expanding_trail__blueback_slow.jpg){ .exp-thumb loading=lazy }](trail.md#expanding-trail)

    [**expanding_trail/blueback_slow**](trail.md#expanding-trail){ .exp-name }

    <span class="exp-tag exp-open">open loop</span> <span class="exp-tag">16 min</span>

    Magenta ring on blue growing 5 → 60 mm over 10 min

    <span class="exp-legacy">legacy: <code>closed_<wbr>loop_<wbr>trail_<wbr>blueback_<wbr>nolasso_<wbr>dynamic</code></span>

-   [![trail/expanding_trail/noblueback_slow: simulator preview](../assets/experiments/thumbs/trail__expanding_trail__noblueback_slow.jpg){ .exp-thumb loading=lazy }](trail.md#expanding-trail)

    [**expanding_trail/noblueback_slow**](trail.md#expanding-trail){ .exp-name }

    <span class="exp-tag exp-open">open loop</span> <span class="exp-tag">16 min</span>

    Red ring on black growing 5 → 60 mm over 10 min

    <span class="exp-legacy">legacy: <code>closed_<wbr>loop_<wbr>trail_<wbr>noblueback_<wbr>nolasso_<wbr>dynamic</code></span>

-   [![trail/expanding_trail/fast: frame from a real rig session](../assets/experiments/thumbs/trail__expanding_trail__fast.jpg){ .exp-thumb loading=lazy }](trail.md#expanding-trail)

    [**expanding_trail/fast**](trail.md#expanding-trail){ .exp-name }

    <span class="exp-tag exp-open">open loop</span> <span class="exp-tag">16 min</span>

    Magenta ring on blue growing 5 → 75 mm every 10 s

    <span class="exp-legacy">legacy: <code>open_<wbr>loop_<wbr>trail_<wbr>nolasso_<wbr>dynamic</code></span>

-   [![trail/expanding_trail/fast_multi: frame from a real rig session](../assets/experiments/thumbs/trail__expanding_trail__fast_multi.jpg){ .exp-thumb loading=lazy }](trail.md#expanding-trail)

    [**expanding_trail/fast_multi**](trail.md#expanding-trail){ .exp-name }

    <span class="exp-tag exp-open">open loop</span> <span class="exp-tag">4 min 1 s</span>

    Overlapping expanding magenta rings on blue

    <span class="exp-legacy">legacy: <code>open_<wbr>loop_<wbr>trail_<wbr>nolasso_<wbr>dynamic_<wbr>mult</code></span>

-   [![trail/background_alternation: frame from a real rig session](../assets/experiments/thumbs/trail__background_alternation.jpg){ .exp-thumb loading=lazy }](trail.md#background-alternation)

    [**background_alternation**](trail.md#background-alternation){ .exp-name }

    <span class="exp-tag exp-open">open loop</span> <span class="exp-tag">22 min</span>

    10 min red 3 mm ring on black, then 10 min magenta 5 mm ring on blue

    <span class="exp-legacy">legacy: <code>closed_<wbr>loop_<wbr>trail_<wbr>alternation_<wbr>nolasso</code></span>

-   [![trail/blindness_alternation: simulator preview](../assets/experiments/thumbs/trail__blindness_alternation.jpg){ .exp-thumb loading=lazy }](trail.md#blindness-alternation)

    [**blindness_alternation**](trail.md#blindness-alternation){ .exp-name }

    <span class="exp-tag exp-closed">closed loop</span> <span class="exp-tag">6 min</span>

    Ring with lassos, magenta-on-blue and red-on-black blocks of 60 s, twice

    <span class="exp-legacy">legacy: <code>blindness_<wbr>trail_<wbr>alternation</code></span>

-   [![trail/trail_surround_alternation/blueback: frame from a real rig session](../assets/experiments/thumbs/trail__trail_surround_alternation__blueback.jpg){ .exp-thumb loading=lazy }](trail.md#trail-surround-alternation)

    [**trail_surround_alternation/blueback**](trail.md#trail-surround-alternation){ .exp-name }

    <span class="exp-tag exp-mixed">mixed loop</span> <span class="exp-tag">22 min</span>

    10 min visible magenta ring on blue, then 10 min surround disk

    <span class="exp-legacy">legacy: <code>trail_<wbr>alternation_<wbr>surround_<wbr>blueback</code></span>

-   [![trail/trail_surround_alternation/noblueback: frame from a real rig session](../assets/experiments/thumbs/trail__trail_surround_alternation__noblueback.jpg){ .exp-thumb loading=lazy }](trail.md#trail-surround-alternation)

    [**trail_surround_alternation/noblueback**](trail.md#trail-surround-alternation){ .exp-name }

    <span class="exp-tag exp-mixed">mixed loop</span> <span class="exp-tag">22 min</span>

    10 min visible red ring on black, then 10 min surround disk

    <span class="exp-legacy">legacy: <code>trail_<wbr>alternation_<wbr>surround_<wbr>noblueback</code></span>

</div>

### Strip family { #cat-strip }

Straight bands, gradients and moving gratings through the arena centre, often in a counterbalanced order. Details, parameters and pictures: [Strip family](strip.md).

<div class="grid cards exp-cards" markdown>

-   [![strip/strip_sequence/blueback: frame from a real rig session](../assets/experiments/thumbs/strip__strip_sequence__blueback.jpg){ .exp-thumb loading=lazy }](strip.md#strip-sequence)

    [**strip_sequence/blueback**](strip.md#strip-sequence){ .exp-name }

    <span class="exp-tag exp-open">open loop</span> <span class="exp-tag">11 min</span>

    One vertical 10 mm magenta strip on blue

    <span class="exp-legacy">legacy: <code>closed_<wbr>loop_<wbr>trail_<wbr>strip_<wbr>blueback</code></span>

-   [![strip/strip_sequence/noblueback: simulator preview](../assets/experiments/thumbs/strip__strip_sequence__noblueback.jpg){ .exp-thumb loading=lazy }](strip.md#strip-sequence)

    [**strip_sequence/noblueback**](strip.md#strip-sequence){ .exp-name }

    <span class="exp-tag exp-open">open loop</span> <span class="exp-tag">21 min</span>

    Vertical red strip on black, 5 mm then 10 mm

    <span class="exp-legacy">legacy: <code>closed_<wbr>loop_<wbr>trail_<wbr>strip_<wbr>noblueback</code></span>

-   [![strip/strip_surround_alternation: frame from a real rig session](../assets/experiments/thumbs/strip__strip_surround_alternation.jpg){ .exp-thumb loading=lazy }](strip.md#strip-surround-alternation)

    [**strip_surround_alternation**](strip.md#strip-surround-alternation){ .exp-name }

    <span class="exp-tag exp-mixed">mixed loop</span> <span class="exp-tag">30 min</span>

    Horizontal 20 mm red strip, then a disk of 5 mm radius around each fly inside the (invisible) strip

    <span class="exp-legacy">legacy: <code>strip_<wbr>alternation_<wbr>surround_<wbr>noblueback</code></span>

-   [![strip/randomized_strip_surround_smooth: frame from a real rig session](../assets/experiments/thumbs/strip__randomized_strip_surround_smooth.jpg){ .exp-thumb loading=lazy }](strip.md#randomized-strip-surround-smooth)

    [**randomized_strip_surround_smooth**](strip.md#randomized-strip-surround-smooth){ .exp-name }

    <span class="exp-tag exp-mixed">mixed loop</span> <span class="exp-tag">30 min</span> <span class="exp-tag exp-bal">counterbalanced</span>

    Horizontal strip, strip-surround and smooth gradient

    <span class="exp-legacy">legacy: <code>randomized_<wbr>strip_<wbr>surround_<wbr>smooth</code></span>

-   [![strip/randomized_strip_surround_gradient_grating: frame from a real rig session](../assets/experiments/thumbs/strip__randomized_strip_surround_gradient_grating.jpg){ .exp-thumb loading=lazy }](strip.md#randomized-strip-surround-gradient-grating)

    [**randomized_strip_surround_gradient_grating**](strip.md#randomized-strip-surround-gradient-grating){ .exp-name }

    <span class="exp-tag exp-mixed">mixed loop</span> <span class="exp-tag">30 min</span> <span class="exp-tag exp-bal">counterbalanced</span>

    Blank, strip, strip-surround, gradient, moving grating (vertical)

    <span class="exp-legacy">legacy: <code>randomized_<wbr>strip_<wbr>surround_<wbr>gradient_<wbr>grating</code></span>

-   [![strip/gradient_motion: frame from a real rig session](../assets/experiments/thumbs/strip__gradient_motion.jpg){ .exp-thumb loading=lazy }](strip.md#gradient-motion)

    [**gradient_motion**](strip.md#gradient-motion){ .exp-name }

    <span class="exp-tag exp-open">open loop</span> <span class="exp-tag">21 min</span> <span class="exp-tag exp-bal">counterbalanced</span>

    Blank, static gradient, moving grating

    <span class="exp-legacy">legacy: <code>gradient_<wbr>motion</code></span>

-   [![strip/gradient_width_variation: frame from a real rig session](../assets/experiments/thumbs/strip__gradient_width_variation.jpg){ .exp-thumb loading=lazy }](strip.md#gradient-width-variation)

    [**gradient_width_variation**](strip.md#gradient-width-variation){ .exp-name }

    <span class="exp-tag exp-open">open loop</span> <span class="exp-tag">30 min</span> <span class="exp-tag exp-bal">counterbalanced</span>

    Darkness and five gradient widths

    <span class="exp-legacy">legacy: <code>gradient_<wbr>width_<wbr>variation</code></span>

</div>

### Chord family { #cat-chord }

A line through the arena centre that appears, parallel to the fly's heading, when the fly walks inward. Details, parameters and pictures: [Chord family](chord.md).

<div class="grid cards exp-cards" markdown>

-   [![chord/closed_loop_chord_blueback: simulator preview](../assets/experiments/thumbs/chord__closed_loop_chord_blueback.jpg){ .exp-thumb loading=lazy }](chord.md#closed-loop-chord)

    [**closed_loop_chord_blueback**](chord.md#closed-loop-chord){ .exp-name }

    <span class="exp-tag exp-closed">closed loop</span> <span class="exp-tag">1 min</span>

    A red line through the centre, parallel to the fly's heading, when the fly walks towards the centre

    <span class="exp-legacy">legacy: <code>closed_<wbr>loop_<wbr>chord_<wbr>blueback</code></span>

</div>

### Static & example { #cat-static }

Controls (darkness, fixed colour quadrants) and the short example experiment for programmers. Details, parameters and pictures: [Static & example](static.md).

<div class="grid cards exp-cards" markdown>

-   [![static/darkness_no_stimulus: frame from a real rig session](../assets/experiments/thumbs/static__darkness_no_stimulus.jpg){ .exp-thumb loading=lazy }](static.md#darkness-no-stimulus)

    [**darkness_no_stimulus**](static.md#darkness-no-stimulus){ .exp-name }

    <span class="exp-tag exp-open">open loop</span> <span class="exp-tag">10 min</span>

    Nothing (projector black); tracking and recording only

    <span class="exp-legacy">legacy: <code>darkness_<wbr>no_<wbr>stimulus</code></span>

-   [![static/thermal_quadrants: frame from a real rig session](../assets/experiments/thumbs/static__thermal_quadrants.jpg){ .exp-thumb loading=lazy }](static.md#thermal-quadrants)

    [**thermal_quadrants**](static.md#thermal-quadrants){ .exp-name }

    <span class="exp-tag exp-open">open loop</span> <span class="exp-tag">60 min</span>

    Four coloured quadrants (blue, red, magenta, black)

    <span class="exp-legacy">legacy: <code>thermal_<wbr>quadrants</code></span>

-   [![diagnostics/latency_flash: frame from a real rig session](../assets/experiments/thumbs/diagnostics__latency_flash.jpg){ .exp-thumb loading=lazy }](static.md#latency-flash)

    [**latency_flash**](static.md#latency-flash){ .exp-name }

    <span class="exp-tag exp-closed">closed loop</span> <span class="exp-tag">1 min</span>

    Rig check, no flies: whole arena black <-> white every 0.1-0.25 s; camera filmed through the polariser

-   [![examples/sample: simulator preview](../assets/experiments/thumbs/examples__sample.jpg){ .exp-thumb loading=lazy }](static.md#sample)

    [**sample**](static.md#sample){ .exp-name }

    <span class="exp-tag exp-open">open loop</span> <span class="exp-tag">2 min 12 s</span>

    Example for programmers: 6 s blue, 2 min magenta ring, 6 s blue

</div>
<!-- /CATALOGUE -->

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

- [Key ideas](concepts.md): loop types, segments, counterbalancing, variants, names, colours, units
- [Trail family](trail.md), [Strip family](strip.md), [Chord family](chord.md), [Static & example](static.md)
- [Writing a new experiment](writing.md)
- [Experiment stage (technical)](../technical/experiment-stage.md)
- [Run console](../user-guide/run-console.md) · [Datasets & groups](../user-guide/datasets.md) · [Experiment simulator](../user-guide/simulator.md)
- API: [experiments](../reference/api/experiments.md) · [stimulus](../reference/api/stimulus.md)
- [Legacy FlyProjection](../legacy-flyprojection.md)
