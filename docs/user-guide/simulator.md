# Experiment simulator (GUI) <span class="lvl lvl-user">TECHNICIAN</span>

The **experiment simulator** plays an experiment on the screen with **model flies**,
faster than real time, without the camera or the projector. Use it to see **what the
flies will be shown, when, and in which order**, before you spend real flies on a run.

!!! user "In plain words"
    The simulator runs the real experiment program, but the flies are computer flies that
    walk like real flies in the dark. You see the arena from above with the stimulus and
    the flies, a clock, and the list of segments. It tells you whether the experiment
    *does what you expect*: the right stimulus, the right timing, the right order.

!!! warning "It does not predict results"
    The model flies copy how real flies walk, stop and keep their distance **in darkness**.
    They **do not react to the stimulus**. A simulated fly is not attracted to a red strip
    and does not follow a trail. Numbers like *fraction on strip* only tell you that the
    measurement works, **not** what real flies will do. The window says so at the bottom:
    *Model flies reproduce baseline locomotion and spacing, not stimulus responses: use this
    to check the design (timing, drawing, order, task logic), not to predict results.*

---

## Opening the simulator

=== "Desktop icon: the simulator launcher"

    Double-click **FlyCLOPS Simulator** on the desktop (install the icons once with
    `./install_shortcuts.sh`, see [Desktop shortcuts](../getting-started/installation.md#desktop-shortcuts)),
    or run `./simulate.sh`. A terminal opens, then the **simulator launcher**: every experiment
    on the rig, ready to simulate. No dataset or run console is needed.

    <figure markdown="span">
      [![Simulator launcher with numbered callouts](../assets/screenshots/sim/launcher_annotated.png){ loading=lazy width="900" }](../assets/screenshots/sim/launcher_annotated.png)
      <figcaption>The simulator launcher with <code>strip/gradient_motion</code> selected and a quick check finished.
      <i>Click to enlarge.</i></figcaption>
    </figure>

    | # | Part | What it does |
    |---|---|---|
    | ① | **Filter** | Type part of a name (`trail`, `blueback`, a legacy name …) to shorten the list. Every word must match. |
    | ② | **Experiment list** | All experiments, grouped by family. Click one to see it; double-click to open the simulator straight away. Hover for the full id and legacy name. |
    | ③ | **Dataset** | Pick a dataset to select *its* experiment. Greyed out when the data folder has no datasets. |
    | ④ | **Details** | What the experiment is: one-line summary, open or closed loop, total duration, whether its order is counterbalanced, legacy name, and the planned **segments** (name, start, duration). A red *Setup failed* line means the experiment cannot even start. |
    | ⑤ | **Flies / Seed** | Number of model flies (*experiment default* = the experiment's own `n_targets`) and the random seed (same seed, same walk). |
    | ⑥ | **Overrides** | Optional setting changes for this simulation only, one per line, written as for `--set` (e.g. `experiment.n_targets=2`). |
    | ⑦ | **Open simulator** | Opens the [simulator window](#the-window) with these settings. You can open several, e.g. two experiments side by side. |
    | ⑧ | **Quick check** | Runs the whole experiment as fast as possible in the background and shows the result in ⑨. The window stays usable meanwhile. |
    | ⑨ | **Result** | The per-segment summary (as `--no-ui` prints it), or **EXPERIMENT ERROR** with the error message if the experiment code crashed. |

    Closing the launcher closes the simulator windows it opened.

    ??? tech "Under the hood: the launcher"
        - `src/flyclopszero/sim/launcher.py: SimLauncher`, opened by `scripts/simulate_experiment.py`
          when no experiment and no `--dataset` is given (and not `--no-ui`). The list is
          `experiments.registry.discover()`; ④ is `registry.describe()` (a dry `setup()` with
          `n_targets` flies, cached per experiment); ③ lists `DataRoot(data_dir).datasets()`.
        - ⑦ builds `sim.viewer.SimWindow(exp_id, model, n_flies, seed, arena_radius_mm, overrides=…)`; the
          arena radius comes from the active calibration, the model from `--model` (default
          `assets/fly_models/darkness_baseline.json`).
        - ⑧ runs a `SimRun` to its end in a `QThread` (`advance_to` in 30 s steps) and shows
          `summary_text()` or `SimRun.error`. Exceptions during setup (a bad override, an import error) are
          shown the same way. Only one quick check runs at a time.
        - Overrides are parsed by `parse_overrides()`: one `key.path=value` per line or separated by `;`;
          `#` lines are ignored; an entry without `=` is refused with a message.

=== "From the run console"

    On the Setup page, click **Simulate…** (under **Start run**). The simulator opens for
    **the dataset's experiment**, with **as many flies as the form says**. The subtitle says
    e.g. *4 flies as in the form*. It also gets the dataset's balancing history for that
    group × sex, so it picks the order the next real run would pick, give or take the
    random tie-break.

    The button is greyed out when no dataset is chosen. Simulator windows are **closed
    automatically when you press Start run**, because they use CPU the real run needs.

=== "From a terminal"

    ```bash
    cd /mnt/sda1/Rishika/FlyCLOPS-Zero
    python scripts/simulate_experiment.py                                  # the launcher (= ./simulate.sh)
    python scripts/simulate_experiment.py strip/gradient_motion            # by experiment id
    python scripts/simulate_experiment.py closed_loop_trail_blueback       # or legacy name
    python scripts/simulate_experiment.py --dataset OrcoCsChr_gradient     # a dataset's experiment
    python scripts/simulate_experiment.py strip/gradient_motion --n-flies 4 --seed 3
    python scripts/simulate_experiment.py strip/gradient_motion --set experiment.condition_s=120 --no-ui
    ```

    | Option | Meaning |
    |---|---|
    | `experiment` | Experiment id or legacy name (see the [catalogue](../experiments/index.md)). Leave it out to open the launcher. |
    | `--dataset NAME` | Simulate this dataset's experiment instead (data folder: `--data-dir` or `config.yaml: data_dir`). |
    | `--n-flies N` | Number of model flies. Default: the experiment's own `n_targets`. |
    | `--seed N` | Random seed (default 0). The same seed gives the same simulated flies. |
    | `--set KEY=VALUE` | Change a setting for this simulation only, as for `run_experiment.py` (window and `--no-ui`). |
    | `--model FILE` | Another fly model (default `assets/fly_models/darkness_baseline.json`). |
    | `--no-ui` | No window: run to the end as fast as possible and print a summary. |

    From a terminal, `--dataset` does not load the dataset's balancing history, so the order
    is chosen as for a first run. The **Simulate…** button does use the history.

The simulator never touches the rig, so you can use it while the console is open (but not
during a run).

??? tech "Under the hood"
    **Simulate…** → `Console.open_simulator()` (`run/console.py`) → `sim/viewer.py: open_window()` with
    the form's fly count, its `pre` metadata and `Dataset.order_history()` for the form's balancing
    cell; the windows are kept in `Console.sims` and closed by `start_run()`. From a terminal,
    `scripts/simulate_experiment.py` resolves the experiment (`experiments/registry.py: resolve`, or
    `Dataset.experiment` for `--dataset`, with no order history) and loads the active calibration only
    for the arena radius. `--set` is passed to `SimRun(overrides=…)`, in the window
    through `SimWindow(overrides=…)` (kept across Restart, fly-count and seed changes).

---

## The window

<figure markdown="span">
  [![Simulator window with numbered callouts](../assets/screenshots/sim/sim_annotated.png){ loading=lazy width="900" }](../assets/screenshots/sim/sim_annotated.png)
  <figcaption>The simulator running <code>strip/gradient_motion</code> at “Max” (3 flies). Callouts ①–⑭ are explained below. <i>Click the image to enlarge.</i></figcaption>
</figure>

**① Arena view.** The arena seen from above: the experiment's own stimulus (drawn exactly as
the experiment asks, clipped to the arena circle) and the model flies. Each fly is a
coloured outline with its id number: 0 yellow, 1 green, 2 pink, 3 cyan, 4 orange, ….

**② Title.** The experiment id, the fly model (*simulated flies: darkness baseline (legacy
recordings)*) and, from the console, *N flies as in the form*.

**③ Clock.** Experiment time / total, e.g. `4:11 / 21:00`. Unlike a real run, the clock
starts at 0 immediately (there is no wait for tracking).

**④ Speed achieved.** `running at ×47`: how much faster than real time the simulation is
actually going. On the rig PC, **Max** reaches about ×40 for trail experiments and ×90 for
strip experiments.

**⑤ ▶ Play / ⏸ Pause / ▶ Run again.** Starts and pauses. At the end it becomes **Run again**,
which starts a fresh simulation.

**⑥ ⟲ Restart.** Starts again from 0:00 (keeps playing if it was playing).

**⑦ flies N.** Number of model flies (0–50). Changing it restarts the simulation.

**⑧ seed N.** Random seed (0–9999). A different seed gives different fly paths and possibly
a different order choice. Changing it restarts.

**⑨ Speed: 1× · 10× · 60× · 300× · Max.** How fast the experiment clock runs compared with
real time. 60× is selected when the window opens.

| Speed | 21-min experiment takes | Use it to |
|---|---|---|
| **1×** | 21 min | watch a stimulus as a fly would see it (motion speed, flicker) |
| **10×** | ~2 min | follow a closed-loop task (trail, lasso) fly by fly |
| **60×** | ~21 s | check a whole schedule quickly |
| **300×** | ~4 s (if the PC keeps up) | skim |
| **Max** | as fast as the PC can | get the per-segment summary |

**⑩ Timeline.** The segments in the order this simulated run uses, as on the console's Run
page (same colours, white cursor, finished segments darker). **Click anywhere on it to jump
to that time.** Jumping forward fast-forwards the simulation to that point. Jumping backward
starts a new simulation from 0:00, fast-forwards it, and leaves it paused. The tooltip says
*click to jump to that time*.

**⑪ Segment and frame record.** Line 1: `segment grating · 4:11 / 10:00` (the current segment
and the time into it). Line 2 (grey): the experiment's **frame record**, which is what it
writes to `data.h5` for every update, e.g. `condition grating · stimulus_mode 4` or, for a
trail, `show True · radius 50 · n_rings 1 · width 5 · mode visible · lasso True · …`. Use it to
check the parameters of each segment.

**⑫ Tabs: Flies · Summary · Events.**

**⑬ The selected tab's content** (here Summary).

**⑭ Note** that the flies do not respond to stimuli. An **error line** appears just above it
in red if the experiment code fails (see [Errors](#errors-in-the-experiment-code)).

### Flies tab: per-fly records

<figure markdown="span">
  [![Flies tab](../assets/screenshots/sim/sim_flies_tab.png){ loading=lazy width="900" }](../assets/screenshots/sim/sim_flies_tab.png)
  <figcaption>Flies tab, paused at 11:40 in the gradient segment: one row per model fly. <i>Click the image to enlarge.</i></figcaption>
</figure>

One row per fly, updated live: `id`, `speed` (mm/s), then the experiment's **per-fly record**
(what a real run writes to `data.h5` for every fly at every update). For
`strip/gradient_motion` that is `distance_from_centerline` (mm), `on_strip`,
`red_at_position` (stimulus intensity at the fly, 0–1)…. Only the first 9 columns are shown
(scroll sideways if they do not fit). True values are green, False values grey.

Use it to check the task logic. For example, does `on_strip` become True when a fly
walks onto the strip? Does `red_at_position` match the colour under the fly?

### Summary tab: per segment

<figure markdown="span">
  [![Summary at the end](../assets/screenshots/sim/sim_finished_summary.png){ loading=lazy width="900" }](../assets/screenshots/sim/sim_finished_summary.png)
  <figcaption>Summary after a full simulated run: one column per segment, in the order they occurred. <i>Click the image to enlarge.</i></figcaption>
</figure>

One column per segment, in the order they occurred; one row per per-fly record field:

- `time`: how long the segment ran (check it against the design, e.g. 10:00 / 10:00 / 1:00);
- **True/False fields** (e.g. `on_strip`, `engaged`, `in_task`): the **fraction of fly-time**
  they were True, 0.00–1.00;
- **number fields** (e.g. `distance_from_centerline`, `red_at_position`): the **mean**.

Above the table: *Per segment (in order of occurrence): booleans = fraction of fly-time true,
numbers = mean. Simulated 21:00 of 21:00.*

**How to read it:** look for values that are *impossible for the design*:

- `red_at_position` 0.00 during a red segment means the measurement or drawing is wrong;
- `blue_at_position` 1.00 in a blue-background trail is correct (see the trail screenshot below);
- a segment missing, too short or in the wrong place means a schedule problem;
- `engaged` 0.00 for the whole trail stimulus segment may mean nothing triggers the task.

Values like *fraction on strip 0.19* only describe model flies that ignore the stimulus.
**Never compare them with real data.**

### Events tab

<figure markdown="span">
  [![Events tab](../assets/screenshots/sim/sim_events_tab.png){ loading=lazy width="900" }](../assets/screenshots/sim/sim_events_tab.png)
  <figcaption>Events: the order chosen and each segment start, with experiment time. <i>Click the image to enlarge.</i></figcaption>
</figure>

Every event the experiment logs, with its experiment time: `segment_order` (the order chosen
and the counterbalancing details), `segment` (each new segment), task events (e.g.
engagements in trail experiments), `experiment_finished` at the end. These are the same
events a real run writes to `data.h5` (see [Events](../reference/events.md)).

<figure markdown="span">
  [![Simulator on a closed-loop trail experiment](../assets/screenshots/sim/sim_trail.png){ loading=lazy width="900" }](../assets/screenshots/sim/sim_trail.png)
  <figcaption><code>trail/closed_loop_trail/blueback</code> with 5 flies: the magenta trail on a blue background; the summary shows engaged / in_task fractions per segment. <i>Click the image to enlarge.</i></figcaption>
</figure>

??? tech "Under the hood: the window"
    - `SimWindow` (`src/flyclopszero/sim/viewer.py`) owns one `SimRun`. The speed buttons are `SPEEDS` (1, 10,
      60, 300, unlimited), 60× preselected; the fly count (0–50) and seed (0–9999) boxes call `restart()`.
    - `running at ×N` is simulated seconds divided by wall seconds, averaged over about 1 s.
    - A timeline click calls `jump(t)`: forward, `advance_to(t, budget_s=0.08)` per tick without drawing;
      backward, `restart(keep_playing=False)` first.
    - Flies are drawn with `FLY_COLOURS` (8 colours, repeating by id) in an arena of the calibration's radius.
    - Line 2 is `SimRun.frame_info()` (scalar fields of `frame_record(t)`); Flies = `fly_rows()` (`id`, `speed`,
      scalar `fly_record` fields), first 9 columns; Events = the experiment's `ctx.log_event` calls plus
      `experiment_finished`. Panels refresh at most every 0.2 s.

---

## Errors in the experiment code

If the experiment code fails, the simulation **stops at that moment**:

- the red error line says *The experiment code raised an error (simulation stopped); see Events.*;
- the **Events** tab ends with the time, the segment and the Python traceback, e.g.
  `t=612.34 s (gradient): experiment code raised` followed by `Traceback (most recent call last): …`;
- if the experiment cannot even start, the text begins with `setup failed:`.

A failure here would also crash a real run at the same moment. **Do not run real flies
on it.** Copy the Events text and give it to whoever maintains the experiment. With
`--no-ui`, the error is printed as `ERROR …` and the command exits with code 1.

??? tech "Under the hood"
    `SimRun` (`sim/engine.py`) catches any exception from the experiment's `setup()` or `update()`,
    stores it in `SimRun.error` (time, segment, traceback) and marks the run finished; the window shows it in
    the Events tab. `scripts/simulate_experiment.py --no-ui` returns `1 if r.error else 0`.

---

## Without a window: `--no-ui`

```console
$ python scripts/simulate_experiment.py strip/gradient_motion --n-flies 4 --no-ui
strip/gradient_motion: simulated 1260 / 1260 s with 4 model flies (darkness baseline (legacy recordings))
  grating              600 s  distance_from_centerline 31.56, on_strip 0.16, red_at_position 0.50, green_at_position 0.00, blue_at_position 0.00
  gradient             600 s  distance_from_centerline 31.82, on_strip 0.19, red_at_position 0.17, green_at_position 0.00, blue_at_position 0.00
  burn_in               60 s  distance_from_centerline 28.26, on_strip 0.16, red_at_position 0.00, green_at_position 0.00, blue_at_position 0.00
  events: segment_order x1, segment x3, experiment_finished x1
(24.5 s wall, x51)
```

This is the same per-segment summary as the Summary tab, plus a count of each event type
and how long it took (here 24.5 s for 21 minutes, 51× real time). Exit code 0 = no error.

??? tech "Under the hood"
    The `--no-ui` path builds a `SimRun`, calls `advance_to(t + 30 s)` until `finished`, prints
    `SimRun.summary_text()` and the wall time with the speed-up (`t / wall`). It does not open the Qt
    viewer (`sim/viewer.py` is imported only for the window).

---

## A quick design check, step by step

1. In the console, choose the dataset and fill in the flies. Click **Simulate…**.
2. Click **▶ Play** and choose **Max**.
3. Watch the **timeline**: are the segments the ones you expect, with the right lengths?
4. When it ends (**▶ Run again** appears), open **Summary**: does every segment have the
   expected `time`? Are the colour fields non-zero where that colour is shown?
5. Click on the timeline in the middle of each segment, set speed **1×**, press **▶ Play**,
   and look at the arena: is the stimulus what the protocol describes (colour, width,
   direction, speed)?
6. Open **Flies** and check the per-fly fields change sensibly as flies move.
7. Check there is **no red error line**.
8. Close the window and go back to the console.

??? tech "Under the hood"
    - `src/flyclopszero/sim/engine.py: SimRun` loads the experiment's own class and config
      (`load_config` + `--set` overrides) and builds an `ExperimentContext` with the form's
      metadata and order history. It calls `setup()`, then every `dt` = 0.02 s moves the model
      flies (`FlySim.step`) and calls `experiment.update(t, flies)`, exactly as in a real run
      but with the clock starting at 0. `fit_duration_s` compresses the schedule as in
      `experiment_process`; `max_duration_s` caps it.
    - Per step and segment it tallies `fly_record(fly)`: booleans → fraction of fly-steps
      True; finite numbers → mean (`SimRun.summary`). Exceptions are caught and stored as
      `SimRun.error` with time, segment and traceback.
    - `sim/viewer.py: SimWindow` ticks every 33 ms, advancing `speed × wall time` within a
      25 ms budget. It rasterises the scene with `stimulus/raster.py` (`rasterize` +
      `draw_flies`). `SeekTimeline` subclasses the console's `Timeline`. The console opens
      it through `sim.viewer.open_window` with `arena_radius_mm` from the calibration.
    - **Fly model** `assets/fly_models/darkness_baseline.json`, baked by
      `scripts/bake_fly_model.py` from 16 legacy darkness sessions (11.9 fly-hours):
      walk/stop bouts with measured duration distributions; speed and turn rate as
      Gaussian-copula OU processes (turn rate measured over 0.2 s); wall following;
      distance-dependent neighbour attraction/repulsion and stop/start hazard. Fit:
      walking 67.7 % vs 66.1 % measured. To re-fit:
      `python scripts/bake_fly_model.py [sessions...]` (default: the legacy darkness sessions).
    - Details, fit quality and limitations: [Simulator internals](../technical/simulator.md).

---

## See also

- [Run console (GUI)](run-console.md): the **Simulate…** button
- [Experiment catalogue](../experiments/index.md) · [Writing a new experiment](../experiments/writing.md)
- Technical: [Simulator internals](../technical/simulator.md)
- Reference: [Command line](../reference/cli.md), [Events](../reference/events.md), [`sim` API](../reference/api/sim.md)
- Source: `scripts/simulate_experiment.py`, `src/flyclopszero/sim/viewer.py`, `src/flyclopszero/sim/engine.py`
