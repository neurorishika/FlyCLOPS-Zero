# Chord family

!!! user "In plain words"
    In the **chord** experiment, a fly that walks **towards the centre** of the arena makes a straight
    **red line** appear: the line goes through the arena centre, parallel to the direction the fly is walking,
    and disappears after 3 s.

It is a closed-loop stimulus that is always "ahead" of the fly. It comes from the legacy script
`closed_loop_chord_blueback` and is used with a single fly.

## Closed-loop chord

<div class="exp-facts" markdown>

<span class="exp-tag exp-closed">closed loop</span> <span class="exp-tag">1 min</span>

| experiment id | legacy name | length |
|---|---|---|
| `chord/closed_loop_chord_blueback` | `closed_loop_chord_blueback` | 1 min |

</div>

=== "Simulator preview"

    <figure markdown="span">
      ![closed_loop_chord_blueback preview](../assets/experiments/chord__closed_loop_chord_blueback.png){ loading=lazy width="320" }
      <figcaption><code>chord/closed_loop_chord_blueback</code> in the simulator: a red chord (100 mm long, 8 mm wide) through the centre, parallel to the heading of the model fly that triggered it.</figcaption>
    </figure>

```text
                 .-------------.
               /        |        \        the chord: a line of length 2 x 50 mm
              |         |         |       through the centre (+), parallel to
              |         +         |       the fly's direction of motion
              |         |         |
               \        |  ^     /        fly walking towards the centre
                 '------|--o----'         (within 15 degrees)
```

!!! user "In plain words"
    The arena is **blue** for the whole minute. A fly walking towards the centre makes a red line appear
    through the centre for 3 s.

- A fly counts as **in the task** while its direction of motion points at the arena centre to within **15°**.
- When a fly is in the task, walking at least about **12 mm/s** and turning less than **45°/s**, a red
  line of **100 mm** (50 mm each side of the centre) and **8 mm** width appears through the centre,
  parallel to the fly's direction.
- The line stays **3 s**, then disappears. Only then can the same fly trigger a new one.

**Schedule:** one segment, `stim` 60 s. Segments come from the YAML list `segments` (each `{name, duration_s, params}`);
a segment with `params: {show: false}` runs with the arena blue and the task paused.

??? abstract "Parameters"
    | key | default | unit | meaning |
    |---|---|---|---|
    | `n_targets` | 1 | flies | number of flies |
    | `background` | `[0, 0, 1]` | RGB drive 0–1 | arena colour |
    | `chord_color` | `[1, 0, 0]` | RGB | line colour |
    | `segments` | `[{name: stim, duration_s: 60}]` | list | schedule; optional `params.show` (default true) |
    | `chord.half_length` | 50.0 | mm | half the line length (legacy "imaginary engagement circle" radius) |
    | `chord.width` | 7.98 | mm | line width (legacy 100 px) |
    | `chord.max_engagement_angle_deg` | 15 | degrees | maximum angle between the direction of motion and the direction to the centre |
    | `chord.min_speed_mm_s` | 11.96 | mm/s | minimum raw speed (legacy 150 px/s) |
    | `chord.timeout_s` | 3.0 | s | how long a line stays |

Not in the YAML (code defaults of `ChordParams`): `max_angular_velocity` π/4 rad/s, `path_steps` 30.

### What is logged

For every fly at every update: whether it is heading for the centre, whether a line is shown for it, its angle
to the centre, its distance from the centre and the line's points.

**Per fly** (`experiment` table, `ChordTask.record`):

| field | type | meaning |
|---|---|---|
| `in_task` | bool | heading towards the centre within `max_engagement_angle` |
| `engaged` | bool | a chord is shown for this fly |
| `angle_to_center` | rad | angle between the direction of motion and the direction to the centre (NaN if unknown) |
| `distance_from_center` | mm | distance of the fly from the arena centre |
| `engagement_path` | 30 × 2 mm | the chord's points, NaN when none |

**Per update** (`experiment_frames`): `segment_index`, `segment` (the default `frame_record`), plus the framework
columns. This experiment does not call `entered()`, so no `segment` events are logged.

### How to run

=== "Run console"

    Create a dataset for `chord/closed_loop_chord_blueback` (**New…** in the dataset list), set **one** fly,
    press **Start run**. See [Run console](../user-guide/run-console.md).

=== "Command line"

    ```bash
    python scripts/datasets.py create CS_chord --experiment closed_loop_chord_blueback
    # test run (the synthetic camera has 4 flies)
    python scripts/run_experiment.py chord/closed_loop_chord_blueback --camera synthetic --headless --n-targets 4
    ```

=== "Simulator"

    ```bash
    python scripts/simulate_experiment.py chord/closed_loop_chord_blueback
    python scripts/simulate_experiment.py closed_loop_chord_blueback --no-ui
    ```

??? tech "Under the hood: `ChordTask` (`experiments/chord/task.py`)"
    `ChordTask(p: ChordParams, color=(1, 0, 0))`. Each `step(t, flies)`, per fly:

    1. If the fly is not valid or its `direction` is not finite: `in_task = False`, `angle_diff = NaN`.
       Otherwise `desired = atan2(−y, −x)` (towards the centre), `angle_diff = |wrap_pi(direction − desired)|`,
       `in_task = angle_diff < max_engagement_angle`.
    2. If `in_task and not engaged` and `speed ≥ min_speed_mm_s` and `|angular_velocity_smooth| ≤ max_angular_velocity`:
       the path is `linspace(+half_length·v, −half_length·v, path_steps)` with `v = (cos direction, sin direction)`;
       `engaged = True`, `timer = 0`.
    3. Otherwise (`not in_task` or already engaged) the timer runs; above `timeout_s` the chord is removed.
       Legacy quirk preserved: the timer also runs while the fly is not in the task.

    `draw(scene)` adds a `Scene.polyline` of `width` for every engaged fly. The experiment builds `ChordParams`
    from the `chord:` keys that match its fields, then converts `max_engagement_angle_deg` to radians.

    ```python title="experiments/chord/closed_loop_chord_blueback/experiment.py (update)"
    def update(self, t, flies):
        seg = self.schedule.at(t)
        s = Scene().disk((0, 0), self.R, self.bg)
        if seg.params.get("show", True):
            self.task.step(t, flies)
            self.task.draw(s)
        return s
    ```

## See also

- [Experiments overview and catalogue](index.md)
- [Trail family](trail.md) · [Strip family](strip.md) · [Static & example](static.md)
- [Writing a new experiment](writing.md)
- [Run console](../user-guide/run-console.md) · [Experiment simulator](../user-guide/simulator.md) · [Datasets & groups](../user-guide/datasets.md)
- [Experiment stage](../technical/experiment-stage.md)
- API: [experiments](../reference/api/experiments.md) · [stimulus](../reference/api/stimulus.md)
