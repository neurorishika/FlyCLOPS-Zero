# Writing a new experiment

!!! user "In plain words"
    A new experiment is **one folder** with two small files: `experiment.py` (what to draw, and what to write
    down) and `config.yaml` (the numbers: durations, sizes, colours). The rig handles the camera, tracker,
    projector and data files for you.

The rig calls your code about 100 times a second with the fly positions in millimetres, and records
everything.

This page:

1. walks through the shipped example `examples/sample` line by line;
2. builds a slightly bigger experiment, `tutorial/ring_choice`, that has a closed-loop part and a
   counterbalanced order;
3. shows how to check it with the simulator and the synthetic camera before anyone puts flies in the arena.

!!! safety "Before real flies"
    Always run a new experiment in the [simulator](../user-guide/simulator.md) and as a synthetic test run
    first (step 6). An exception in `update()` stops the run: the experiment stage fails, the supervisor
    shuts everything down and the run is marked **failed**.

## The contract in one picture

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}, "sequence": {"actorFontSize": 16, "messageFontSize": 16, "noteFontSize": 15}}}%%
sequenceDiagram
    participant T as tracker stage
    participant E as your Experiment
    participant R as renderer / projector
    participant L as logger (data.h5)
    Note over E: __init__(ctx), setup(): schedule, order, building blocks
    loop every tracking result (≈100 Hz), or ≥ 60 Hz timer
        T->>E: flies (mm, rad, mm/s)
        E->>E: update(t, flies) → Scene
        E->>R: Scene (triangles in arena mm)
        E->>L: frame_record(t) → experiment_frames
        E->>L: fly_record(fly) per fly → experiment
    end
    Note over E: is_finished(t) → run ends, then teardown()
```

??? tech "Under the hood"
    The [experiment stage](../technical/experiment-stage.md) (`processes/experiment_process.py`) imports your
    class through `registry.load_experiment_class`, constructs it with an `ExperimentContext`, calls
    `setup()` once (before the stage reports ready), then calls `update(t, flies)` on every tracking result
    and on a fallback timer (`experiment.min_update_hz`, default 60). `t` is seconds since tracking
    initialised. Every update writes one `experiment_frames` row (framework columns + `frame_record(t)`) and
    one `experiment` row per fly (framework columns + `fly_record(fly)`). The run ends when
    `is_finished(t)` returns true (default: `t >= schedule.total`).

## Step 1: the folder { #step-1-the-folder }

!!! user "In plain words"
    Make one folder per experiment inside a family folder. The folder's path becomes the experiment's name;
    the rig finds it by itself, with nothing to register.

```text
experiments/
  examples/                 family folder (building blocks shared by the family; may be just __init__.py)
    __init__.py
    sample/                 the experiment
      experiment.py         exactly one Experiment subclass
      config.yaml           numbers only, under experiment:
```

- Put the experiment in an existing family if it shares that family's mechanism (`trail/`, `strip/`,
  `chord/`, `static/`), otherwise make a new family folder with an `__init__.py` (one docstring line is enough).
- The id is the folder path: `examples/sample`. With several `<variant>.yaml` files instead of `config.yaml`
  you get one id per variant (`trail/closed_loop_trail/blueback`). See [Variants](concepts.md#variants).
- Folders starting with `.` or `_` are ignored.

??? tech "Under the hood: discovery and names (`src/flyclopszero/experiments/registry.py`)"
    - `discover()` walks `experiments/` (sorted, skipping `.`/`_` folders); every folder with an `experiment.py`
      and at least one `.yaml` is an experiment. `config.yaml` together with variant files is a `RuntimeError`.
    - `resolve(name)` accepts the full id, a unique last path component or a name listed under `legacy:`; an
      ambiguous name (e.g. `blueback`) or an unknown one raises `KeyError` with the candidates.
    - `load_experiment_class` imports `experiments.<family>.<name>.experiment` (the repo root goes on `sys.path`,
      family folders are packages) and refuses a module with not exactly one subclass or without a valid `LOOP`.
    - `tests/test_experiments.py::test_layout_and_names` checks that every id lies in a family folder and that
      every legacy name resolves.

## Step 2: `experiment.py` { #step-2-experimentpy }

This is the whole of `experiments/examples/sample/experiment.py`:

```python title="experiments/examples/sample/experiment.py"
"""Minimal example: pre / stim / post with a static ring trail (open loop) and per-fly in-trail logging."""  # (1)!

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus.scene import Scene
from flyclopszero.stimulus import geometry as geo


class SampleExperiment(Experiment):  # (2)!
    LOOP = "open"  # (3)!
    ASSAY = "sample"

    def setup(self):  # (4)!
        c = self.cfg
        self.schedule = Schedule([("pre", c["duration_pre_s"]), ("stim", c["duration_stim_s"]), ("post", c["duration_post_s"])])
        self.bg = c["colors"]["background"]
        self.fg = c["colors"]["stimulus"]
        self.r, self.w = c["trail_radius_mm"], c["trail_width_mm"]

    def update(self, t, flies):  # (5)!
        seg = self.schedule.at(t)
        s = Scene().disk((0, 0), self.R, self.bg)
        if seg.name == "stim":
            s.ring((0, 0), self.r, self.w, self.fg)
        for f in flies:
            f.state["on_trail"] = f.valid and geo.on_ring(f.pos, self.r, self.w)  # (6)!
        return s

    def fly_record(self, fly):  # (7)!
        return {"on_trail": fly.state.get("on_trail", False), "dist_trail_mm": geo.ring_distance(fly.pos, self.r)}
```

1. The **first paragraph of the module docstring** is the experiment's description: it is shown in the run
   console's **New dataset** dialog (and kept with every run in the code snapshot, `experiment_source/`).
   Say what the flies see and why.
2. Exactly **one** `Experiment` subclass per `experiment.py` (imported classes don't count).
3. `LOOP` is required: `"closed"`, `"open"` or `"mixed"`. It goes into the run tag (`co` / `ol` / `mixed`).
   `ASSAY` is the assay label (default: the family folder name).
4. `setup()` runs once, before the run starts. `self.cfg` is the `experiment:` section of the YAML;
   `self.R` is the arena radius in mm (from the calibration); `self.ctx` is the [context](#the-context).
   Setting `self.schedule` gives you automatic segment logging and the automatic end of the run.
5. `update(t, flies)` must return a `Scene`. `t` is seconds since the experiment clock started; `flies`
   is the list of `Fly` objects, sorted by id. Keep it fast: it runs ~100 times a second.
6. `Fly.state` is a dict that belongs to your experiment and persists from update to update (the same
   `Fly` object is passed every time). `f.valid` is false while the tracker has no position.
7. `fly_record(fly)` returns the extra per-fly columns of the `experiment` table.

??? tech "Under the hood: the hooks of `Experiment` (`src/flyclopszero/experiments/base.py`)"
    | hook | default | called |
    |---|---|---|
    | `setup()` | nothing | once, after `__init__`, before ready |
    | `update(t, flies) -> Scene` | **required** | every update |
    | `fly_record(fly) -> dict` | `{}` | every update, per fly |
    | `frame_record(t) -> dict` | `{"segment_index", "segment"}` if a schedule is set | every update |
    | `is_finished(t) -> bool` | `schedule is not None and t >= schedule.total` | every update |
    | `status(t, flies) -> str` | `t`, segment `[t/duration]`, total, flies detected | once a second (stage log, console) |
    | `teardown()` | nothing | at the end, also after an error |
    | `entered(seg) -> bool` | helper | true on the first update of a new segment; logs a `segment` event |

    **`Fly` fields** (all in arena units; NaN when unknown): `id`, `x`, `y` (mm), `detected`, `frames_missing`,
    `heading` (head direction, rad, resolved from motion), `angle` (body axis, [0, π)), `angle_smooth`,
    `speed`, `speed_smooth` (mm/s), `direction`, `direction_smooth` (direction of motion, rad),
    `angular_velocity_smooth` (rad/s), `future_x`, `future_y` (mm, predicted), `state` (your dict).
    Properties: `pos` (array `[x, y]`), `valid`, `r` (distance from centre), `theta` (polar angle).

## Step 3: the config { #step-3-the-config }

!!! user "In plain words"
    `config.yaml` holds only the experiment's numbers. The keys are checked: a misspelt key on the command line
    is refused, and a key in the file that no code reads makes the tests fail, so a typo is not silently ignored.

The YAML file holds the experiment's numbers, so a duration or a colour can be changed without touching the
code. It cannot change anything about the rig itself.

```yaml title="experiments/examples/sample/config.yaml"
experiment:
  n_targets: 4
  duration_pre_s: 6
  duration_stim_s: 120
  duration_post_s: 6
  trail_radius_mm: 50
  trail_width_mm: 5
  colors:
    background: [0, 0, 1]
    stimulus: [1, 0, 1]
```

Rules (enforced by `src/flyclopszero/utils/config_schema.py` and the tests):

- The file may contain **only** `experiment:` and, for a ported script, `legacy:` (a name or a list of
  legacy script names). Anything else is an error, so an experiment can never change the rig (camera,
  display, calibration…).
- Under `experiment:` put **numbers, colours and durations**, not behaviour switches. If a setting changes
  *what happens* (lassos on/off, surround vs visible, a different schedule shape), write a separate experiment.
- Every key must be **read by some code**: `tests/test_config.py::test_every_experiment_key_is_read_by_some_code`
  fails on a key that no code in the experiment, its family folders or `src/flyclopszero` mentions.
- `n_targets` is the default number of flies (dataset runs take it from the fly counts on the form).
- The experiment YAML is deep-merged over the rig's `config.yaml`; `--set experiment.<key>=<value>`
  overrides any key that **exists** in the YAML (typos and new keys are refused, with a suggestion).

Framework keys you may also set under `experiment:` (with code defaults, so `--set` accepts them even when
the YAML doesn't list them):

| key | default | meaning |
|---|---|---|
| `n_targets` | 1 | number of flies the tracker must find before the clock starts (`0` = wait for an empty arena) |
| `seed` | current time | seed of `ctx.rng` (counterbalancing tie-breaks, lasso shuffling) |
| `start_on` | `tracking` | `immediate` starts the clock without waiting for tracking |
| `min_update_hz` | 60 | fallback timer rate when no tracking result arrives |
| `max_duration_s` | — | hard cap (`--duration`) |
| `init_timeout_s` | 300 | fail the run if tracking has not initialised by then (0 = wait forever) |
| `fit_duration_s` | — | compress the whole schedule into this many seconds (`--fit-duration`) |

??? tech "Under the hood: loading and validation (`utils/config_loader.py`, `utils/config_schema.py`)"
    - `load_config(exp)` resolves the id, loads the rig `config.yaml`, checks the experiment file with
      `validate_experiment_file` (only `experiment:` / `legacy:`), drops `legacy:` and deep-merges the rest over the rig config.
    - `experiment:` is an open section in the schema; `--set experiment.<key>` goes through `validate_override`,
      which accepts keys present in the merged section or listed in `EXPERIMENT_FRAMEWORK_KEYS`, and suggests the
      nearest name (`difflib`, cutoff 0.6) otherwise. Values are parsed as YAML; list items as `key[i]`.
    - `tests/test_config.py::test_every_experiment_key_is_read_by_some_code` searches each YAML key as a whole word
      in `src/flyclopszero` plus the `.py` files of the experiment folder and its family folders.
    - `test_every_key_the_code_reads_is_in_the_schema` fails if `processes/` or `run/session.py` read an `ecfg`
      key that is not in `EXPERIMENT_FRAMEWORK_KEYS`.

## Step 4: schedules, segments, `entered` { #step-4-schedules }

!!! user "In plain words"
    A schedule is the run's timetable, e.g. "1 min dark, then 15 min stimulus". The run ends by itself when the
    timetable is over, and every block is recorded, so the analysis knows what was on at each moment.

The schedule is the run's timetable: a list of named blocks of time. Your code asks it which block is on now
and how far into it the run is.

```python
self.schedule = Schedule([("burn_in", 60), ("stim", 900)])                  # (name, seconds)
self.schedule = Schedule([("stim", 60, {"show": True})])                    # optional params dict
seg = self.schedule.at(t)      # Segment: index, name, start, duration, params, t (= time within the segment)
seg.name, seg.t, seg["show"], seg.get("show", True)
if self.entered(seg):          # first update of this segment: logs a 'segment' event
    ...                        # e.g. reset a per-segment animation
```

- Names may repeat; `seg.index` is unique. Blank segments (burn-in, pre, post) are recorded like any other.
- `Schedule.alternating(a, b, n_repeats, pre=None, post=None, start_with_b=False)` and
  `Schedule.shuffled(segments, rng, pre=None, post=None)` build common shapes.
- Call `self.entered(seg)` in every `update`, even if you don't need the return value: the `segment`
  events are what the analysis uses to find segment starts. (`examples/sample` is minimal and skips it.)

??? tech "Under the hood: `Schedule` and `Segment` (`src/flyclopszero/experiments/base.py`)"
    - `Schedule(segments)` stores each segment's `index`, `start` (cumulative) and `duration`; `total` is the sum.
    - `at(t)` finds the segment by `bisect` on the start times. Before 0 it returns the first segment, after the
      end the last one, with `Segment.t` clamped to `[0, duration]`. Each call returns a new `Segment`.
    - `describe()` (index, name, start, duration, params) is written to `experiment_setup.json` after `setup()`.
      With `fit_duration_s` the stage first rebuilds the schedule with every duration × `fit / total`, params unchanged.
    - `entered(seg)` remembers the last index in `self._seg_index` and logs `segment` (`index`, `name`, `params`).
    - The default `is_finished(t)` is `t >= schedule.total`; the run then ends with reason `schedule_complete`.

## Step 5: a bigger example with closed loop and counterbalancing { #step-5-ring-choice }

!!! user "In plain words"
    This example shows two things: a stimulus that **follows the flies** (closed loop) and conditions whose
    **order is balanced** across the runs of a dataset, so no condition is always first.

`tutorial/ring_choice`: after 60 s of blue, a **visible ring** (open loop) and a **surround** condition
(a disk lights up around each fly while it is on the invisible ring: closed loop), 5 min each, in a
counterbalanced order. This experiment is not in the repository; the code below was run through the same
checks as `tests/test_experiments.py` (whole schedule with moving test flies, balanced orders, `describe()`).

<figure markdown="span">
  ![ring_choice preview](../assets/experiments/tutorial__ring_choice.png){ loading=lazy width="900" }
  <figcaption><code>tutorial/ring_choice</code> rasterised with four test flies: blank <code>pre</code>, the <code>ring</code> condition, and the <code>surround</code> condition where the two flies on the invisible ring get a magenta disk.</figcaption>
</figure>

```python title="experiments/tutorial/ring_choice/experiment.py"
"""Ring or surround: a visible ring, or a disk that lights up around each fly while it is on the
(invisible) ring, in counterbalanced order after a blank pre period.

``ring`` draws the ring (open loop); ``surround`` draws nothing but a disk of
``surround_radius`` around every fly that is on the ring (closed loop). The order of the
two is the least-used one among this dataset's earlier included runs of the same group and sex.
"""

import numpy as np

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.stimulus import geometry as geo
from flyclopszero.stimulus.scene import Scene


class RingChoice(Experiment):
    LOOP = "mixed"  # "ring" is open loop, "surround" closed loop
    ASSAY = "tutorial"

    def setup(self):
        c = self.cfg
        order = self.ctx.balanced_order(["ring", "surround"], "permutations")  # (1)!
        self.schedule = Schedule([("pre", c["pre_s"])] + [(name, c["condition_s"]) for name in order])

    def update(self, t, flies):
        c = self.cfg
        seg = self.schedule.at(t)
        self.entered(seg)  # logs a 'segment' event on the first update of each segment
        for f in flies:
            f.state["on_ring"] = f.valid and geo.on_ring(f.pos, c["radius"], c["width"])  # (2)!
        s = Scene().disk((0, 0), self.R, c["background"])  # (3)!
        if seg.name == "ring":
            s.ring((0, 0), c["radius"], c["width"], c["color"])
        elif seg.name == "surround":
            for f in flies:
                if f.state["on_ring"]:
                    s.disk((f.x, f.y), c["surround_radius"], c["color"])  # (4)!
        return s

    def fly_record(self, fly):
        d = geo.ring_distance(fly.pos, self.cfg["radius"]) if fly.valid else np.nan
        return {"on_ring": bool(fly.state.get("on_ring", False)), "distance_from_ring": float(d)}  # (5)!

    def frame_record(self, t):
        seg = self.schedule.at(t)
        return {**super().frame_record(t), "ring_visible": seg.name == "ring"}  # (6)!
```

1. Counterbalancing: called once in `setup()`. With an empty history the order is drawn at random; with
   history `[["ring", "surround"]]` it returns `["surround", "ring"]` (the least-used). The choice is logged
   (`segment_order` event), written to `experiment_setup.json` and `metadata.json: balance.order`.
2. Membership is computed **from geometry** (`geometry.on_ring`: distance to the centre line < width/2),
   never by reading projector pixels.
3. Painter's order: later primitives are drawn on top. Start with the background disk of radius `self.R`.
4. The closed-loop part: the scene depends on where the flies are.
5. Keep the **same type** for a field in every row (here `bool` and `float`, NaN when unknown). The HDF5
   column type is fixed from the first rows; a value that doesn't fit is stored as the fill value and its
   original goes to the `_rejected` table.
6. Extend the default frame record (`segment_index`, `segment`) with your own per-update fields.

```yaml title="experiments/tutorial/ring_choice/config.yaml"
# 60 s blue, then a magenta ring (r 50 mm, 5 mm) and the surround condition, 5 min each, counterbalanced.
experiment:
  n_targets: 4
  pre_s: 60
  condition_s: 300
  radius: 50
  width: 5
  surround_radius: 10
  background: [0, 0, 1]
  color: [1, 0, 1]
```

What `registry.describe("tutorial/ring_choice")` reports (this is what the New dataset dialog shows):

```text
{'id': 'tutorial/ring_choice', 'loop': 'mixed', 'assay': 'tutorial', 'duration_s': 660.0, 'balanced': True,
 'summary': 'Ring or surround: a visible ring, or a disk that lights up around each fly while it is on the (invisible) ring, in counterbalanced order after a blank pre period.'}
```

### The context { #the-context }

The context is what the rig tells your experiment about this particular run: the arena size, how many flies,
the random seed, the fly metadata and the orders used by earlier runs.

`self.ctx` is an `ExperimentContext` (`src/flyclopszero/experiments/base.py`):

| attribute | meaning |
|---|---|
| `config` | the `experiment:` section (same as `self.cfg`) |
| `full_config` | the whole merged config (read-only use) |
| `arena_radius_mm` | arena radius from the calibration (same as `self.R`) |
| `n_targets` | number of flies |
| `seed`, `rng` | seed and a `numpy.random.Generator` seeded with it; use it for any randomness so runs are reproducible from `experiment_setup.json: seed` |
| `session_dir` | the session folder (for an extra output file, if really needed) |
| `log_event(event, **data)` | write a row to the `events` table (`source` = `experiment`) |
| `metadata` | this run's pre-run metadata (dataset runs): e.g. `sex`, `num_males`, `num_females`, `n_targets`, `genotype_male`, `starvation_h`; `{}` for test runs |
| `order_history` | orders of earlier included, completed runs in this balancing cell |
| `balanced_order(conditions, scheme)` | `"permutations"` or `"williams"` (even number of conditions); see [Counterbalancing](concepts.md#counterbalancing) |
| `chosen_order` | set by `balanced_order` |

??? tech "Under the hood: counterbalancing and the catalogue entry"
    - `balanced_order` calls `ordering.select_balanced_order(conditions, order_history, rng, scheme)`: candidates are
      all permutations or the rows of a Williams square (`ValueError` for an odd count); the least-used candidate in
      the history wins, ties broken with `ctx.rng`.
    - `order_history` holds the orders of earlier included, completed runs of the same dataset × experiment ×
      genotype × sex; a run rejected in review frees its slot. It is empty outside a dataset.
    - `ctx.chosen_order` goes into `experiment_setup.json` (`order`); the stage reads it right after `setup()`.
    - `registry.describe` builds the catalogue entry with a dry setup (R = 75 mm, seed 0, no flies); `balanced` is
      true when the module source contains `balanced_order(`. `LOOP = "mixed"` makes the run tag `mixed`.

## Drawing: the Scene API { #scene-api }

!!! user "In plain words"
    You describe the picture with shapes in millimetres (disks, rings, rectangles, lines) and colours
    `[r, g, b]` from 0 to 1. Shapes added later are drawn on top. Anything outside the arena is masked by
    the projector, so you can draw shapes larger than the arena.

`from flyclopszero.stimulus.scene import Scene`; every method returns the scene, so calls can be chained.

| method | draws |
|---|---|
| `disk(center, radius, color)` | filled circle |
| `ring(center, radius, width, color)` | annulus covering radii `radius ± width/2` |
| `circle(center, radius, color, line_width=0, fill=False)` | legacy-style: disk if `fill`, else a ring of `line_width` |
| `sector(center, radius, start, end, color)` | pie slice, angles in rad (0 = +x, positive towards +y = down) |
| `arc(center, radius, start, end, width, color)` | part of a ring |
| `ellipse(center, rx, ry, color, rotation=0)` | filled ellipse |
| `rect(top_left, width, height, color, rotation=0, fill=True, line_width=0)` | rectangle (rotated about its centre) |
| `centered_rect(center, width, height, color, rotation=0)` | rectangle by its centre |
| `gradient_rect(top_left, width, height, color_a, color_b, axis="x")` | linear colour ramp (in drive level) |
| `polygon(points, color)` | filled simple polygon (ear clipping; concave allowed, no self-intersections) |
| `polyline(points, width, color, closed=False, round_joins=True)` | thick path with round joins and caps (lassos, chords) |
| `line(start, end, width, color)` | one thick segment |
| `background(color, radius=1000)` | fill everything |
| `extend(other)` | append another scene |
| `triangles(xy, color, per_vertex=False)` | raw triangles (advanced) |

Colours are RGB or RGBA in 0–1, **drive levels** made spatially uniform by the flat-field correction (see
[Colours and intensities](concepts.md#colours-and-intensities)).

??? tech "Under the hood: tessellation"
    `Scene` tessellates in numpy on the experiment side: curves get enough segments for a chord error ≤ 0.05 mm
    (16–720 segments). `vertices()` returns an `(n, 6)` float32 array `[x_mm, y_mm, r, g, b, a]` drawn as a
    triangle list in painter's order; `pack()` gives the bytes sent to the renderer. Geometry is exact
    (a ring of width w covers `r ± w/2`); legacy filled *and* stroked shapes, growing them by `line_width/2`,
    which is not reproduced. Scenes are small: at most 163 kB (closed-loop trail, thick variant), packed in
    ≤ 0.12 ms. `stimulus/raster.py: rasterize(vertices)` draws a scene on the CPU (simulator and the previews
    on these pages).

## Geometry helpers { #geometry-helpers }

!!! user "In plain words"
    Whether a fly is "on" the stimulus is worked out from its position and the shapes' sizes in millimetres,
    never by looking at the projected picture. These helpers do that sum the same way in every experiment.

Ready-made tests such as "is this fly on the ring?" or "how far is it from the stripe?", so every experiment
measures them the same way.

`from flyclopszero.stimulus import geometry as geo` (all in mm):

| function | returns |
|---|---|
| `ring_distance(p, radius, center=(0, 0))` | unsigned distance from `p` to the circle |
| `on_ring(p, radius, width, center=(0, 0))` | `ring_distance < width/2` |
| `on_strip(p, width, axis="vertical", offset=0)` | inside the band `|x − offset| < w/2` (or `|y|` for horizontal) |
| `strip_distance(p, axis="vertical", offset=0)` | distance from the centreline |
| `point_to_polyline_distance(p, pts)` | continuous distance to a path |
| `segments_intersect(p1, p2, q1, q2)`, `paths_intersect(a, b)` | true crossing tests |
| `bboxes_overlap(a, b)` | bounding boxes overlap (= legacy `paths_intersect`) |
| `cartesian_to_polar(p)`, `polar_to_cartesian(rt)` | `[r, θ]` ↔ `[x, y]` |
| `resample_path(pts, n)` | `n` points evenly spaced in arc length |
| `wrap_pi(a)` | angle wrapped to [−π, π) |
| `LEGACY_MM_PER_PX` | 0.0798 mm/px, to convert legacy pixel parameters |

??? tech "Under the hood: edge cases (`src/flyclopszero/stimulus/geometry.py`)"
    - The membership tests are strict: `on_ring` is `ring_distance < width/2`, `on_strip` is `d < width/2`. A fly
      exactly on the boundary is outside.
    - Positions are not checked: a NaN position gives NaN distances and `False` memberships, so test `fly.valid`
      when the logged value matters (the strip conditions log `inf` instead).
    - `point_to_polyline_distance` drops non-finite vertices first (NaN-padded lassos work) and returns `inf` for
      an empty path; it measures to the segments, not only the vertices.
    - `segments_intersect` / `paths_intersect` use orientation signs (collinear overlap counts as no crossing);
      `bboxes_overlap` reproduces legacy `paths_intersect`, which only compared bounding boxes.
    - `LEGACY_MM_PER_PX` is exactly 0.0797585862287513.

## Units and coordinates { #units }

!!! user "In plain words"
    Millimetres from the arena centre; **x to the right, y downwards, as on the camera image**; seconds;
    angles in radians. Never use camera or projector pixels in an experiment.

??? tech "Under the hood"
    Origin at the arena centre, x right, y down (camera image axes); angles 0 = +x, positive towards +y.
    The tracker outputs camera px; the tracker stage converts to mm with the run's `Calibration`, and the
    renderer warps the mm scene to the projector through the calibration map. Only `Calibration` converts
    between them. Experiments must compute "fly on stimulus" from geometry.

## Step 6: test it { #step-6-test }

!!! user "In plain words"
    Three checks, from quickest to most complete: the automatic tests, the simulator with model flies, and a
    full test run of the rig software with a synthetic camera. None of them needs the projector or flies.

1. **Automatic tests.** Every experiment found by the registry is run through its whole schedule with
   moving test flies, and its config keys are checked:

    ```bash
    python -m pytest -q tests/test_experiments.py tests/test_config.py
    ```

2. **Simulator** (model flies with realistic walking, no stimulus responses): check timing, drawing, order
   and task logic. See [Experiment simulator](../user-guide/simulator.md).

    ```bash
    python scripts/simulate_experiment.py tutorial/ring_choice              # window: arena, clock, timeline
    python scripts/simulate_experiment.py tutorial/ring_choice --no-ui      # per-segment summary
    ```

    `--no-ui` prints, per segment, the fraction of fly-time each boolean field was true and the mean of each
    number, e.g. for `examples/sample`:

    ```text
    examples/sample: simulated 132 / 132 s with 4 model flies (darkness baseline (legacy recordings))
      pre                    6 s  on_trail 0.00, dist_trail_mm 21.80
      stim                 120 s  on_trail 0.08, dist_trail_mm 16.79
      post                   6 s  on_trail 0.04, dist_trail_mm 13.90
      events: experiment_finished x1
    (2.0 s wall, x67)
    ```

    If your code raises, the simulator stops and prints the time, the segment and the traceback (exit code 1).

3. **Synthetic test run** (all stages, real renderer offscreen, data written to `<data folder>/_unassigned/`, i.e. `/mnt/sda1/FlyCLOPS-data/_unassigned/` on the rig):

    ```bash
    python scripts/run_experiment.py tutorial/ring_choice --camera synthetic --headless --fit-duration 20
    ```

    The synthetic camera shows 4 flies (`camera.n_flies`); for an experiment with another `n_targets` add
    `--n-targets 4`, or the run waits for tracking and fails after `init_timeout_s`. Then open the session's
    `data.h5` and check your columns in `experiment` and `experiment_frames`.

4. On the rig, a first run with `--fit-duration 30` checks the whole schedule on the projector in 30 s.

??? tech "Under the hood: what each check exercises"
    - `test_experiment_runs` is parametrised over `discover()`. It builds an `ExperimentContext` with R = 75 mm, seed 1
      and `n_targets` from the YAML (3 if unset), then steps `Walker` flies (persistent random walks at 15 mm/s)
      with `dt = max(0.05, total/400)` until `is_finished`. Every `update` must return a `Scene` with finite
      vertices, `fly_record` must return a dict, and at least one scene must draw something.
    - The simulator (`sim/engine.py`, `SimRun`) runs the same class with model flies, honours `fit_duration_s`, and
      tallies `fly_record` per segment (booleans as fraction of fly-time, numbers as means).
    - The synthetic run goes through all stages: `--camera synthetic` sets `camera.type`, `--headless` sets
      `display.headless`, `--fit-duration` sets `experiment.fit_duration_s`; the IR plug and LED panel are skipped.

## Step 7: what gets recorded about your code { #step-7-snapshot }

!!! user "In plain words"
    Every run keeps a **copy of the experiment's code and config** in the session folder
    (`experiment_source/`), and a short fingerprint of it (`code_hash`) in `metadata.json` and `runs.csv`.
    If you change the experiment later, old runs still say exactly what they ran, and you can see in the
    dataset which runs used which version.

??? tech "Under the hood"
    `registry.snapshot(exp_id, <session>/experiment_source)` copies the experiment folder (all its variant
    files), the `.py`/`.yaml`/`.md` files of every family folder above it, and `experiments/__init__.py`,
    preserving paths, and writes `MANIFEST.json` (`experiment`, `config`, `files`: sha256 per file).
    `run/session.py: manifest_hash` = first 12 hex digits of the sha256 of the sorted `files` map; it is the
    run's `code_hash`. Editing any file in the folder or its family (even another variant's YAML) changes it.
    `session.json` additionally records the git commit; uncommitted changes to the code are saved as
    `source_diff.patch` in the session folder (its sha256 in `session.json`).

## Checklist

!!! user "In plain words"
    Tick these off before the first run with real flies. Most of them are also checked automatically by the
    tests or when the experiment is loaded.

- [ ] Folder `experiments/<family>/<name>/` with `experiment.py` and `config.yaml` (or variant YAMLs)
- [ ] Module docstring: first paragraph says what the flies see and why
- [ ] Exactly one `Experiment` subclass, `LOOP` set, `ASSAY` if the family name is not the assay
- [ ] `setup()` builds `self.schedule`; counterbalanced orders via `self.ctx.balanced_order`
- [ ] `update()` calls `self.entered(seg)`, returns a `Scene`, computes membership from geometry
- [ ] `fly_record` / `frame_record` return scalars (or small fixed-size arrays) with a stable type
- [ ] YAML: only `experiment:` (+ `legacy:`), numbers only, every key used
- [ ] `pytest tests/test_experiments.py tests/test_config.py` passes
- [ ] Simulator and a synthetic `--fit-duration` run look right
- [ ] Docs: an entry in `docs/assets/experiments/catalogue.yaml` (what the flies see, family-page section), a section
      on the family page, then `python docs/tools/experiment_catalogue.py` to add its catalogue card

??? tech "Under the hood: which items are enforced, and where"
    - One subclass and a valid `LOOP`: `registry.load_experiment_class` raises `RuntimeError` otherwise.
    - YAML top-level keys: `config_schema.validate_experiment_file` on every load (`ConfigError`).
    - Every YAML key read by code: `tests/test_config.py::test_every_experiment_key_is_read_by_some_code`.
    - Whole schedule runs, scenes are finite: `tests/test_experiments.py::test_experiment_runs`.
    - Stable record types are not enforced: a value that does not fit the column's dtype is stored as the fill value
      and logged in `_rejected` (`summary.json: rows_rejected`).
    - Calling `entered()` and computing membership from geometry are conventions; review them by hand.
    - A catalogue entry and card for every experiment: `tests/test_experiments.py::test_docs_catalogue_covers_every_experiment`.

## See also

- [Experiments overview and catalogue](index.md) · [Trail](trail.md) · [Strip](strip.md) · [Chord](chord.md) · [Static & example](static.md)
- [Experiment stage (technical)](../technical/experiment-stage.md)
- [Experiment simulator](../user-guide/simulator.md) · [Run console](../user-guide/run-console.md) · [Datasets & groups](../user-guide/datasets.md)
- API: [experiments](../reference/api/experiments.md) · [stimulus](../reference/api/stimulus.md)
