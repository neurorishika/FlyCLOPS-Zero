# Static experiments and the example

!!! user "In plain words"
    The **static** experiments show a picture that never changes and never reacts to the flies:
    a **black** arena (baseline behaviour in darkness) or four **coloured quadrants** (colour or place
    preference). The flies are still tracked and recorded the whole time.

The **example** (`examples/sample`) is not a real assay. It is the smallest complete experiment and the
starting point for programmers who want to [write a new one](writing.md).

## Darkness, no stimulus

!!! user "In plain words"
    The projector shows **black** for 10 min. Only tracking and recording run. It measures how flies behave
    with no visual stimulus, under the IR backlight that they cannot see. It is the baseline for the other
    experiments, and the 16 legacy darkness sessions were used to build the simulator's model flies.

<div class="exp-facts" markdown>

<span class="exp-tag exp-open">open loop</span> <span class="exp-tag">10 min</span>

| experiment id | legacy name | length |
|---|---|---|
| `static/darkness_no_stimulus` | `darkness_no_stimulus` | 10 min |

</div>

=== "On the real rig"

    <figure markdown="span">
      ![static/darkness_no_stimulus on the real rig](../assets/experiments/real/static__darkness_no_stimulus.png){ loading=lazy width="900" }
      <figcaption><b>On the real rig:</b> <code>static/darkness_no_stimulus</code> in a real session recorded on 2026-05-07 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
    </figure>

=== "Simulator preview"

    <figure markdown="span">
      ![darkness_no_stimulus preview](../assets/experiments/static__darkness_no_stimulus.png){ loading=lazy width="320" }
      <figcaption><code>static/darkness_no_stimulus</code>: the projector is black; only the flies (white circles, model flies in the simulator) move.</figcaption>
    </figure>

**Schedule:** one segment, `darkness`, `duration_s` (600 s).

??? abstract "Parameters"
    | key | default | unit | meaning |
    |---|---|---|---|
    | `n_targets` | 5 | flies | number of flies |
    | `duration_s` | 600 | s | run length |
    | `background` | `[0, 0, 0]` (code default, not in the YAML) | RGB drive 0–1 | arena colour |

**Logged:** no per-fly fields beyond the framework columns (`seq`, `frame_id`, `fresh`, `t`, `id`); per update
`segment_index`, `segment`. The tracking itself is in the `tracking` table of `data.h5`.

??? tech "Under the hood: darkness (`experiments/static/darkness_no_stimulus/experiment.py`)"
    - `LOOP = "open"`, `ASSAY = "darkness"`. The scene is a single `Scene.disk` of radius `R` (arena radius from the
      calibration) in `background`, so the renderer and `stimulus.mp4` run exactly as in any other run.
    - `fly_record` is not overridden (the base returns `{}`), so the `experiment` table holds only the framework
      columns; positions, speeds and headings are in `tracking`.
    - The clock starts once the tracker has initialised on `n_targets` (5) flies (`start_on: tracking`); with the
      wrong number of flies the run fails after `init_timeout_s` (300 s).
    - The IR backlight is switched on as in every real run (`hardware.ir_backlight`), and the camera's IR longpass
      filter blocks the projector, so tracking is the same whatever is projected ([Filters](../hardware/filters.md)).
    - The simulator's model flies come from 16 legacy sessions of this paradigm: `scripts/bake_fly_model.py` →
      `assets/fly_models/darkness_baseline.json` ([Experiment simulator](../user-guide/simulator.md)).

## Thermal quadrants

!!! user "In plain words"
    Four static **quadrants** of colour for one hour. It records which quadrant each fly is in, so you can
    measure a preference. "Top" and "bottom" are as on the **camera image** (live view).

<div class="exp-facts" markdown>

<span class="exp-tag exp-open">open loop</span> <span class="exp-tag">60 min</span>

| experiment id | legacy name | length |
|---|---|---|
| `static/thermal_quadrants` | `thermal_quadrants` | 60 min |

</div>

=== "On the real rig"

    <figure markdown="span">
      ![static/thermal_quadrants on the real rig](../assets/experiments/real/static__thermal_quadrants.png){ loading=lazy width="900" }
      <figcaption><b>On the real rig:</b> <code>static/thermal_quadrants</code> in a real session recorded on 2026-04-17 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
    </figure>

=== "Simulator preview"

    <figure markdown="span">
      ![thermal_quadrants preview](../assets/experiments/static__thermal_quadrants.png){ loading=lazy width="320" }
      <figcaption><code>static/thermal_quadrants</code> with the default colours: top-right blue, top-left red, bottom-left magenta, bottom-right black (as on the camera image).</figcaption>
    </figure>

The legacy script asked for the colours in pop-up dialogs; here they are in the config file, and tracking
is now logged (legacy did not track or save anything).

**Schedule:** one segment, `quadrants`, `duration_s` (3600 s).

??? abstract "Parameters"
    | key | default | unit | meaning |
    |---|---|---|---|
    | `n_targets` | 1 | flies | number of flies |
    | `duration_s` | 3600 | s | run length |
    | `colors.top_right` | `[0, 0, 1]` | RGB | blue |
    | `colors.top_left` | `[1, 0, 0]` | RGB | red |
    | `colors.bottom_left` | `[1, 0, 1]` | RGB | magenta |
    | `colors.bottom_right` | `[0, 0, 0]` | RGB | black |
    | `rotation_deg` | 0 (code default, not in the YAML) | degrees | rotate all quadrants (positive = clockwise on the image, since y points down) |

**Logged per fly:** `quadrant` (`top_right`, `top_left`, `bottom_left`, `bottom_right`, or `""` when the fly is not tracked).

```python title="experiments/static/thermal_quadrants/experiment.py (quadrant test)"
# sector angle ranges in the y-down image frame
SECTORS = {"bottom_right": (0, 0.5 * np.pi), "bottom_left": (0.5 * np.pi, np.pi), "top_left": (np.pi, 1.5 * np.pi), "top_right": (1.5 * np.pi, 2 * np.pi)}
...
a = (np.arctan2(fly.y, fly.x) - self.rot) % (2 * np.pi)
```

!!! tip "Changing a default that is not in the YAML"
    `--set` can only change keys that exist in the experiment's YAML (or the framework keys such as
    `seed`), so `--set experiment.rotation_deg=45` is refused. To use a rotation or another darkness
    colour, add the key to the YAML, preferably as a new variant file (a changed file changes the run's
    `code_hash`).

??? tech "Under the hood: quadrant drawing and test (`experiments/static/thermal_quadrants/experiment.py`)"
    - `update` draws four `Scene.sector((0, 0), R, a0 + rot, a1 + rot, colour)` from `SECTORS`. Angles are in the
      y-down arena frame (0 = +x, positive towards +y), so `bottom_right` is 0 → π/2.
    - `fly_record`: `a = (atan2(y, x) − rot) mod 2π`, then the first sector with `a0 ≤ a < a1` (a fly exactly on a
      boundary belongs to the sector that starts there). A fly without a position logs `""`.
    - Membership is computed from geometry only; the projector image is never read back.
    - The arena mm axes are parallel to the camera image ([Coordinate frames](../technical/calibration.md#coordinate-frames)),
      so "top" is the top of the camera image, not a fixed direction on the rig.
    - Colours are drive levels per channel, made uniform across the arena by the flat-field (`display.flatfield: true`);
      `[0, 0, 0]` is no light.

## Sample (example for programmers) { #sample }

!!! user "In plain words"
    A tiny demonstration: 6 s of blue, then a magenta ring (radius 50 mm, 5 mm wide) for 2 minutes, then 6 s
    of blue. It records whether each fly is on the ring. Use it to try the software (simulator, test runs),
    not for data.

<div class="exp-facts" markdown>

<span class="exp-tag exp-open">open loop</span> <span class="exp-tag">2 min 12 s</span>

| experiment id | legacy name | length |
|---|---|---|
| `examples/sample` | none | 2 min 12 s |

</div>

=== "Simulator preview"

    <figure markdown="span">
      ![sample preview](../assets/experiments/examples__sample.png){ loading=lazy width="900" }
      <figcaption><code>examples/sample</code>: 6 s blue, 2 min magenta ring on blue, 6 s blue.</figcaption>
    </figure>

**Schedule:** `pre` 6 s → `stim` 120 s → `post` 6 s.

??? abstract "Parameters"
    | key | default | unit | meaning |
    |---|---|---|---|
    | `n_targets` | 4 | flies | number of flies (matches the synthetic camera) |
    | `duration_pre_s` / `duration_stim_s` / `duration_post_s` | 6 / 120 / 6 | s | segment durations |
    | `trail_radius_mm` / `trail_width_mm` | 50 / 5 | mm | ring |
    | `colors.background` / `colors.stimulus` | `[0, 0, 1]` / `[1, 0, 1]` | RGB | blue / magenta |

**Logged per fly:** `on_trail` (bool: within `trail_width_mm/2` of the ring, in **every** segment, not only `stim`)
and `dist_trail_mm` (mm). Per update: `segment_index`, `segment`.

The whole experiment, line by line, is the worked example in [Writing a new experiment](writing.md).

```bash
python scripts/simulate_experiment.py examples/sample --no-ui
```

```text title="output"
examples/sample: simulated 132 / 132 s with 4 model flies (darkness baseline (legacy recordings))
  pre                    6 s  on_trail 0.00, dist_trail_mm 21.80
  stim                 120 s  on_trail 0.08, dist_trail_mm 16.79
  post                   6 s  on_trail 0.04, dist_trail_mm 13.90
  events: experiment_finished x1
(2.0 s wall, x67)
```

??? tech "Under the hood: `SampleExperiment` (`experiments/examples/sample/experiment.py`)"
    - `setup` reads every YAML key with `c["..."]` (no code defaults), so a missing key fails at setup.
    - `update` stores `geo.on_ring(f.pos, r, w)` (`ring_distance < w/2`, strict) in `f.state["on_trail"]` for every
      valid fly in every segment; `fly_record` returns it (`False` before a fly's first update) and
      `geo.ring_distance(fly.pos, r)`, which is NaN for a fly without a position.
    - It never calls `self.entered(seg)`, so there are no `segment` events; segment changes are still in
      `experiment_frames` (`segment_index`, `segment` from the default `frame_record`).
    - `n_targets: 4` equals the synthetic camera's default `camera.n_flies` (4), so synthetic runs need no `--n-targets`.
    - `registry.describe("examples/sample")` gives `loop: open`, `assay: sample`, `duration_s: 132.0`,
      `balanced: False`; it is one of the 28 ids that `tests/test_experiments.py` runs through the whole schedule.

## Latency flash (rig check) { #latency-flash }

!!! user "In plain words"
    Not an experiment with flies: a **check of the rig's timing**. The whole arena switches between black and white
    every 0.1–0.25 s, and each switch is triggered by a camera frame. The camera films the arena through the
    polariser (IR backlight off), so it sees when the light really changed. The result is the full delay from "the
    camera saw something" to "the fly sees the new picture". Measured 2026-12-01: **87 ms** median.
    See [Performance](../technical/performance.md).

<div class="exp-facts" markdown>

<span class="exp-tag exp-closed">closed loop</span> <span class="exp-tag">1 min</span>

| experiment id | legacy name | length |
|---|---|---|
| `diagnostics/latency_flash` | — | 1 min |

</div>

<figure markdown="span">
  ![diagnostics/latency_flash on the real rig](../assets/experiments/real/diagnostics__latency_flash.png){ loading=lazy width="900" }
  <figcaption><b>On the real rig</b> (2026-12-01): camera frames of <code>diagnostics/latency_flash</code>, filmed through the polariser with the IR backlight off, so the camera sees the projected light.</figcaption>
</figure>

**Schedule:** one segment, `flash`, `duration_s` (60 s).

??? abstract "Parameters"
    | key | default | unit | meaning |
    |---|---|---|---|
    | `n_targets` | 0 | flies | empty arena |
    | `start_on` | `immediate` | | no tracking needed |
    | `duration_s` | 60 | s | run length |
    | `hold_min_s`, `hold_max_s` | 0.1, 0.25 | s | random time between switches |
    | `color` | `[1, 1, 1]` | RGB drive 0–1 | the "on" colour |

**Logged:** per update `lit` (0/1), with the framework's `frame_id` and `t_cam_ns` of the camera frame that caused it.

??? tech "Under the hood: latency flash (`experiments/diagnostics/latency_flash/experiment.py`)"
    - Run (camera and projector filters on the polarisers):
      `python scripts/run_experiment.py diagnostics/latency_flash --no-metadata --set hardware.ir_backlight.enabled=false`
    - Analyse: `python scripts/projector_latency.py --session <session folder>`. For each switch, it takes the
      trigger frame's exposure start (camera clock, synced) and finds the first camera frame that shows the new light.
      The brightness of that partly lit frame places the change inside its exposure. Results go to
      `<rig.state_dir>/latency/e2e_<session>/`, because finished sessions are read-only.
    - The projector part alone (flip → light, at ~1.25 kHz): `python scripts/projector_latency.py`.

## How to run

=== "Run console"

    Create a dataset for `static/darkness_no_stimulus` or `static/thermal_quadrants` (**New…** in the dataset
    list), fill in the flies and press **Start run**. See [Run console](../user-guide/run-console.md).

=== "Command line"

    ```bash
    python scripts/datasets.py create CS_darkness --experiment darkness_no_stimulus
    python scripts/run_experiment.py examples/sample --camera synthetic --headless          # 4 flies, 2 min 12 s
    python scripts/run_experiment.py static/thermal_quadrants --camera synthetic --headless --n-targets 4 --fit-duration 20
    ```

=== "Simulator"

    ```bash
    python scripts/simulate_experiment.py static/thermal_quadrants --no-ui
    ```

??? tech "Under the hood"
    Both static experiments are a few lines each and use no family building blocks:

    ```python title="experiments/static/darkness_no_stimulus/experiment.py"
    class DarknessNoStimulus(Experiment):
        LOOP = "open"
        ASSAY = "darkness"

        def setup(self):
            self.schedule = Schedule([("darkness", float(self.cfg.get("duration_s", 600)))])
            self.color = self.cfg.get("background", [0, 0, 0])

        def update(self, t, flies):
            return Scene().disk((0, 0), self.R, self.color)
    ```

    `ThermalQuadrants.update` draws four `Scene.sector`s of radius `R` (the arena radius from the calibration).
    `ASSAY` (`darkness`, `quadrants`, `sample`) overrides the family name as the assay label in the run metadata.
    None of these call `entered()`, so they log no `segment` events.

## See also

- [Experiments overview and catalogue](index.md)
- [Trail family](trail.md) · [Strip family](strip.md) · [Chord family](chord.md)
- [Writing a new experiment](writing.md)
- [Run console](../user-guide/run-console.md) · [Experiment simulator](../user-guide/simulator.md) · [Datasets & groups](../user-guide/datasets.md)
- [Experiment stage](../technical/experiment-stage.md)
- API: [experiments](../reference/api/experiments.md) · [stimulus](../reference/api/stimulus.md)
