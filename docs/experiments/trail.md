# Trail family

!!! user "In plain words"
    In a **trail** experiment the flies see a **ring of light** (the "trail") on a dark or blue background.
    The question is whether flies find, follow and stay on such a trail.

Versions differ in how they help the flies:

- **Lasso:** when a fly walks towards the ring, a curved path of the same colour (a **lasso**) appears in
  front of it and leads onto the ring.
- **Surround:** the ring is hidden, and only a small disk around a fly is lit while it stands where the
  ring would be.

For each fly and each moment the experiment records:

- whether it is **in the task** (on or near the trail);
- whether a lasso is shown for it (**engaged**);
- its distance from the ring and the colour under it.

All trail experiments share the building blocks in `experiments/trail/task.py` (see [Under the hood](#shared-building-blocks)).

| experiment | loop | lassos | ring visible | in-task rule |
|---|---|---|---|---|
| [closed-loop trail](#closed-loop-trail) (4 variants) | closed | yes | yes | closed-loop |
| [surround trail with lassos](#surround-trail-with-lassos) | closed | yes, invisible | no (surround disk) | closed-loop |
| [surround trail](#surround-trail) | closed | no | no (surround disk) | timer |
| [static trail](#static-trail) (3 variants) | open | no | yes | timer |
| [expanding trail](#expanding-trail) (4 variants) | open | no | yes, growing | closed-loop or timer (logging only) |
| [background alternation](#background-alternation) | open | no | yes | closed-loop (logging only) |
| [blindness alternation](#blindness-alternation) | closed | yes | yes | closed-loop |
| [trail–surround alternation](#trail-surround-alternation) (2 variants) | mixed | no | first yes, then surround | timer |

## The trail, the lasso and the task

<figure markdown="span">
  ![Trail geometry](../assets/diagrams/trail-geometry.svg){ width="900" }
  <figcaption>Trail geometry, to scale for <code>closed_loop_trail/blueback</code>: a ring of radius r = 50 mm and width w = 5 mm on a blue arena of radius 75 mm. Dashed: the task boundary, w/2 + 5 mm on either side of the ring (42.5 and 57.5 mm). The lasso leaves the fly in its direction of motion, curves onto the ring and then runs along it for roughly a third of the circle; drawn in the ring's colour, that part merges into the ring (dotted: the lasso's centre-line). The fly is drawn about twice life size.</figcaption>
</figure>

!!! user "In plain words"
    **On the trail** means the fly's centre is within half the ring width of the ring's middle line (for a
    5 mm ring: within 2.5 mm). **In the task** and **lasso** are defined below.

- **In the task**: a fly enters the task when it steps onto the trail. How it **leaves** depends on the rule:
    - **closed-loop rule** (lasso experiments): it leaves when it goes farther than 5 mm beyond the trail's
      edge, or when it has been off the trail for more than 10 s.
    - **timer rule** (no-lasso experiments): it leaves only after **10 s continuously off** the trail.
- **Lasso**: a curved path in the trail colour, drawn from the fly onto the ring. The fly is then **engaged**.
    - **When:** a fly that is *not* in the task walks **towards** the ring, fast and fairly straight (at
      least about 12 mm/s, turning less than 45°/s), and is more than 5 mm beyond the ring's edge.
    - **Until:** the fly reaches the ring, or has been off it for more than 3 s.
    - A new lasso is not drawn if it would overlap another fly's lasso.

### The closed-loop rule step by step

```mermaid
stateDiagram-v2
    [*] --> Free
    Free --> InTask: on the trail, or on a lasso
    Free --> Engaged: walking towards the ring fast and straight, more than w/2 + 5 mm away, lasso drawn
    Engaged --> InTask: reaches the trail (lasso removed)
    Engaged --> Free: off its lasso > 3 s (lasso removed)
    InTask --> Free: more than w/2 + 5 mm from the ring, or 10 s off the trail
    InTask --> Engaged: leaves the task and a lasso can be drawn at once
```

??? tech "Under the hood: `TrailTask.step` with `task_rule="closed_loop"`"
    Per fly (in a random order each update, as legacy, so no fly always gets priority for lassos), with
    `d` = distance to the nearest ring and `w2 = width/2`:

    - **on red** (`on_stimulus`): `d < w2`, or (visible mode) within `w2` of **any** fly's lasso polyline, or
      (surround mode) within `w2` of the fly's **own** lasso. Computed from geometry (continuous
      point-to-polyline distance), not from projector pixels.
    - not in task and `d < w2` → `in_task`, `n_task_entries += 1`, lasso cleared.
    - `time_since_last_encounter`: while in task, time since last `d < w2`; while not in task, time since last on red.
    - not engaged, in task: if `time_since_last_encounter > max_time_outside_intask` (10 s) or
      `d > w2 + task_boundary_mm` (5 mm) → leave the task and immediately try a lasso.
    - not engaged, not in task: on red → enter the task; else try a lasso.
    - engaged: `time_since_last_encounter > max_time_outside_pretask` (3 s) → disengage, lasso removed.

    The timer rule (`task_rule="timer"`): enter on `d < w2`; leave after `time_since_last_encounter > 10 s`
    continuously off the trail; no lassos. In surround mode with the timer rule, the disk is lit only while
    `d < w2`. Timers use the real time between updates (legacy counted frames).

    These rules were checked against recorded legacy sessions: one-step in-task agreement 100 %, engagement
    99.98–100 %, lassos reproduced to 0 px (848/848). See [Legacy parity](../technical/legacy-parity.md).

## Closed-loop trail

!!! user "In plain words"
    After **1 min of black**, a ring appears and stays for **15 min**. When a fly walks towards the ring, a
    lasso is drawn in front of it and leads it onto the ring. This tests whether flies **follow a visual trail**
    and whether a guide path helps them find it.

<div class="exp-facts" markdown>

<span class="exp-tag exp-closed">closed loop</span> <span class="exp-tag">16 min</span>

| experiment id | legacy name | length |
|---|---|---|
| `trail/closed_loop_trail/blueback` | `closed_loop_trail_blueback` | 16 min |
| `trail/closed_loop_trail/noblueback` | `closed_loop_trail_noblueback` | 16 min |
| `trail/closed_loop_trail/thick_blueback` | `closed_loop_thick_trail_blueback` | 16 min |
| `trail/closed_loop_trail/thin_blueback` | `closed_loop_thin_trail_blueback` | 16 min |

</div>

=== "On the rig: blueback"

    <figure markdown="span">
      ![trail/closed_loop_trail/blueback on the real rig](../assets/experiments/real/trail__closed_loop_trail__blueback.png){ loading=lazy width="900" }
      <figcaption><b>On the real rig:</b> <code>trail/closed_loop_trail/blueback</code> in a real session recorded on 2026-02-04 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
    </figure>

=== "On the rig: thin_blueback"

    <figure markdown="span">
      ![trail/closed_loop_trail/thin_blueback on the real rig](../assets/experiments/real/trail__closed_loop_trail__thin_blueback.png){ loading=lazy width="900" }
      <figcaption><b>On the real rig:</b> <code>trail/closed_loop_trail/thin_blueback</code> in a real session recorded on 2026-01-30 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
    </figure>

=== "On the rig: thick_blueback"

    <figure markdown="span">
      ![trail/closed_loop_trail/thick_blueback on the real rig](../assets/experiments/real/trail__closed_loop_trail__thick_blueback.png){ loading=lazy width="900" }
      <figcaption><b>On the real rig:</b> <code>trail/closed_loop_trail/thick_blueback</code> in a real session recorded on 2026-01-30 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
    </figure>

=== "On the rig: noblueback"

    <figure markdown="span">
      ![trail/closed_loop_trail/noblueback on the real rig](../assets/experiments/real/trail__closed_loop_trail__noblueback.png){ loading=lazy width="900" }
      <figcaption><b>On the real rig:</b> <code>trail/closed_loop_trail/noblueback</code> in a real session recorded on 2026-01-30 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
    </figure>

=== "Simulator: blueback"

    <figure markdown="span">
      ![closed_loop_trail/blueback preview](../assets/experiments/trail__closed_loop_trail__blueback.png){ loading=lazy width="620" }
      <figcaption><code>trail/closed_loop_trail/blueback</code> in the simulator: black burn-in, then the magenta ring on blue with a lasso leading one fly onto it. White circles are model flies.</figcaption>
    </figure>

| variant | ring radius | ring width | colours |
|---|---|---|---|
| `blueback` | 50 mm | 5 mm | magenta `[1, 0, 1]` on blue `[0, 0, 1]` |
| `noblueback` | 50 mm | 5 mm | red `[1, 0, 0]` on black |
| `thick_blueback` | 40 mm | 20 mm | magenta on blue |
| `thin_blueback` | 40 mm | 1.5 mm | magenta on blue |

**Schedule:** `burn_in` 60 s (black `[0, 0, 0]`, no task; distances still logged) → `stim` 900 s. No counterbalancing.

??? abstract "Parameters"
    `blueback.yaml`; the other variants differ only as in the table above.

    | key | default | unit | meaning |
    |---|---|---|---|
    | `n_targets` | 5 | flies | number of flies (dataset runs: taken from the fly counts on the form) |
    | `burn_in_s` | 60 | s | blank lead-in |
    | `burn_in_background` | `[0, 0, 0]` | RGB drive 0–1 | arena colour during burn-in |
    | `stim_s` | 900 | s | ring duration. Legacy ran **960 s** (burn-in double-count bug): `--set experiment.stim_s=960` to match old sessions |
    | `radius` | 50 | mm | ring centre-line radius |
    | `width` | 5 | mm | ring width (also the lasso width and the "on trail" tolerance ± w/2) |
    | `background` | `[0, 0, 1]` | RGB | arena colour during `stim` |
    | `trail_color` | `[1, 0, 1]` | RGB | ring and lasso colour |

Fixed in code: closed-loop rule, task boundary 5 mm, in-task timeout 10 s, lasso timeout 3 s, lasso
parameters `LassoParams()` defaults (see [Lasso](#lasso-ode)).

!!! tip "Empty-arena control"
    The `noblueback.yaml` comment notes it: with `n_targets: 0` the experiment waits for an **empty arena** before its clock starts.

??? tech "Under the hood: `ClosedLoopTrail` (`experiments/trail/closed_loop_trail/experiment.py`)"
    One class serves all four variant YAMLs (`LOOP = "closed"`). `setup()` builds
    `Schedule([("burn_in", burn_in_s), ("stim", stim_s)])` and
    `TrailTask(radius, width, trail_color, background, lasso=True, lasso_params=LassoParams.from_config(cfg.get("lasso_params")), task_rule="closed_loop", task_boundary_mm=5.0, rng=ctx.rng)`.
    In `burn_in`, `update` calls `task.pause` and returns only a `burn_in_background` disk; in `stim` it calls
    `task.step` and `task.draw` on a `background` disk. `frame_record` adds `TrailTask.frame_record(shown=seg.name == "stim")`;
    `fly_record` is `TrailTask.record`.

## Surround trail with lassos

!!! user "In plain words"
    Same task as the closed-loop trail, but the ring and the lassos are **invisible**: the fly only sees the
    trail colour "under its feet". This separates following a *seen* trail from staying on a *felt* (locally
    lit) one.

<div class="exp-facts" markdown>

<span class="exp-tag exp-closed">closed loop</span> <span class="exp-tag">16 min</span>

| experiment id | legacy name | length |
|---|---|---|
| `trail/surround_trail_lasso` | `closed_loop_trail_surround` | 16 min |

</div>

=== "On the real rig"

    <figure markdown="span">
      ![trail/surround_trail_lasso on the real rig](../assets/experiments/real/trail__surround_trail_lasso.png){ loading=lazy width="900" }
      <figcaption><b>On the real rig:</b> <code>trail/surround_trail_lasso</code> in a real session recorded on 2026-02-04 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
    </figure>

=== "Simulator preview"

    <figure markdown="span">
      ![surround_trail_lasso preview](../assets/experiments/trail__surround_trail_lasso.png){ loading=lazy width="620" }
      <figcaption><code>trail/surround_trail_lasso</code>: nothing but a disk of 10 mm radius around each fly; magenta while the fly is on the invisible ring or its own invisible lasso, blue otherwise.</figcaption>
    </figure>

Each fly carries a disk of light of 10 mm radius:

- **magenta** while the fly is on the hidden ring or on its own hidden lasso;
- **blue** (same as the background) otherwise.

**Schedule:** `burn_in` 60 s black → `stim` 900 s.

??? abstract "Parameters"
    | key | default | unit | meaning |
    |---|---|---|---|
    | `n_targets` | 5 | flies | number of flies |
    | `burn_in_s` / `burn_in_background` | 60 / `[0, 0, 0]` | s / RGB | blank lead-in |
    | `stim_s` | 900 | s | stimulus duration |
    | `radius` / `width` | 50 / 5 | mm | invisible ring |
    | `surround_radius` | 10 | mm | radius of the disk drawn around each fly |
    | `background` / `trail_color` | `[0, 0, 1]` / `[1, 0, 1]` | RGB | disk colour off / on the trail |

Differences from legacy: "on the lasso" uses the continuous distance to the path (legacy tested 30 discrete points).

??? tech "Under the hood: `SurroundTrailLasso` (`experiments/trail/surround_trail_lasso/experiment.py`)"
    Same schedule and update loop as `ClosedLoopTrail`, but the task is built with `mode="surround"` and
    `surround_radius`: `TrailTask(..., lasso=True, mode="surround", surround_radius=cfg["surround_radius"], task_rule="closed_loop", task_boundary_mm=5.0)`.
    In surround mode `TrailTask.draw` draws neither the ring nor the lassos, only one disk per tracked fly, in
    `trail_color` while that fly is on red (ring or its **own** lasso) and in the background colour otherwise.

## Surround trail

!!! user "In plain words"
    An **invisible ring**; a disk of 10 mm radius around each fly lights up **magenta only while the fly is on the ring**.
    No lassos. In-task uses the **timer rule** (enter on the ring, leave after 10 s continuously off it).

<div class="exp-facts" markdown>

<span class="exp-tag exp-closed">closed loop</span> <span class="exp-tag">16 min</span>

| experiment id | legacy name | length |
|---|---|---|
| `trail/surround_trail` | `closed_loop_trail_surround_nolasso` | 16 min |

</div>

=== "On the real rig"

    <figure markdown="span">
      ![trail/surround_trail on the real rig](../assets/experiments/real/trail__surround_trail.png){ loading=lazy width="900" }
      <figcaption><b>On the real rig:</b> <code>trail/surround_trail</code> in a real session recorded on 2026-04-08 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
    </figure>

=== "Simulator preview"

    <figure markdown="span">
      ![surround_trail preview](../assets/experiments/trail__surround_trail.png){ loading=lazy width="620" }
      <figcaption><code>trail/surround_trail</code>: as above without lassos; the disk is magenta only on the invisible ring.</figcaption>
    </figure>

Same schedule and keys as [surround trail with lassos](#surround-trail-with-lassos) (`burn_in_s` 60,
`stim_s` 900, `radius` 50, `width` 5, `surround_radius` 10, blue / magenta).

??? tech "Under the hood: `SurroundTrail` (`experiments/trail/surround_trail/experiment.py`)"
    `TrailTask(..., lasso=False, mode="surround", surround_radius=cfg["surround_radius"], task_rule="timer")`,
    `LOOP = "closed"` (the disk follows the fly). Schedule and `update` are the same as in `SurroundTrailLasso`;
    with the timer rule the disk is lit only while `d < width/2`.

## Static trail

!!! user "In plain words"
    A ring that **does not react** to the flies (no lassos). It is the open-loop control for the trail
    experiments: do flies stay on a trail without any guidance? The experiment still records, with the timer
    rule, whether each fly is "in the task".

<div class="exp-facts" markdown>

<span class="exp-tag exp-open">open loop</span> <span class="exp-tag">16 min – 60 min</span>

| experiment id | legacy name | length |
|---|---|---|
| `trail/static_trail/blueback` | `open_loop_trail_nolasso`, `trail_blueback_nolasso` | 16 min |
| `trail/static_trail/noblueback` | `open_loop_trail_noblue_nolasso` | 16 min |
| `trail/static_trail/long_blueback` | `open_loop_trail_blueback` | 60 min |

</div>

=== "On the rig: noblueback"

    <figure markdown="span">
      ![trail/static_trail/noblueback on the real rig](../assets/experiments/real/trail__static_trail__noblueback.png){ loading=lazy width="900" }
      <figcaption><b>On the real rig:</b> <code>trail/static_trail/noblueback</code> in a real session recorded on 2026-04-23 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
    </figure>

=== "On the rig: blueback"

    <figure markdown="span">
      ![trail/static_trail/blueback on the real rig](../assets/experiments/real/trail__static_trail__blueback.png){ loading=lazy width="900" }
      <figcaption><b>On the real rig:</b> <code>trail/static_trail/blueback</code> in a real session recorded on 2026-04-17 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
    </figure>

=== "Simulator: long_blueback"

    <figure markdown="span">
      ![static_trail/long_blueback preview](../assets/experiments/trail__static_trail__long_blueback.png){ loading=lazy width="620" }
      <figcaption><code>trail/static_trail/long_blueback</code>: 15 min blue, 30 min magenta ring (r 42.5 mm) on blue, 15 min blue.</figcaption>
    </figure>

| variant | schedule | ring | colours |
|---|---|---|---|
| `blueback` | `pre` 60 s black → `stim` 900 s (16 min) | r 50, w 5 mm | magenta on blue |
| `noblueback` | `pre` 60 s black → `stim` 900 s (16 min) | r 50, w 5 mm | red on black |
| `long_blueback` | `pre` 900 s **blue** → `stim` 1800 s → `post` 900 s blue (60 min) | r 42.5, w 5 mm | magenta on blue |

??? abstract "Parameters"
    | key | default (`blueback`) | unit | meaning |
    |---|---|---|---|
    | `n_targets` | 5 | flies | number of flies |
    | `pre_s` / `pre_background` | 60 / `[0, 0, 0]` | s / RGB | blank lead-in (called `pre`, not `burn_in`, as before) |
    | `stim_s` | 900 | s | ring duration |
    | `post_s` / `post_background` | — (`long_blueback`: 900 / `[0, 0, 1]`) | s / RGB | optional blank tail; omitted = no `post` segment |
    | `radius` / `width` | 50 / 5 | mm | ring |
    | `background` / `trail_color` | `[0, 0, 1]` / `[1, 0, 1]` | RGB | colours during `stim` |

??? tech "Under the hood: `StaticTrail` (`experiments/trail/static_trail/experiment.py`)"
    `TrailTask(..., lasso=False, task_rule="timer")`, `LOOP = "open"`. The schedule is `pre`, `stim` and, only if
    `post_s` is set and non-zero, `post`. In every segment other than `stim`, `update` calls `task.pause` and draws
    a disk of `pre_background` (in `pre`) or `post_background` (in `post`). `frame_record` passes
    `shown=seg.name == "stim"`.

## Expanding trail

!!! user "In plain words"
    A ring that **grows** from the centre outwards, then starts again. It never reacts to the flies (no
    lassos), even though two legacy script names say "closed_loop". It tests how flies respond to a moving trail.

<div class="exp-facts" markdown>

<span class="exp-tag exp-open">open loop</span> <span class="exp-tag">4 min 1 s – 16 min</span>

| experiment id | legacy name | length |
|---|---|---|
| `trail/expanding_trail/blueback_slow` | `closed_loop_trail_blueback_nolasso_dynamic` | 16 min |
| `trail/expanding_trail/noblueback_slow` | `closed_loop_trail_noblueback_nolasso_dynamic` | 16 min |
| `trail/expanding_trail/fast` | `open_loop_trail_nolasso_dynamic` | 16 min |
| `trail/expanding_trail/fast_multi` | `open_loop_trail_nolasso_dynamic_mult` | 4 min 1 s |

</div>

=== "On the rig: fast_multi"

    <figure markdown="span">
      ![trail/expanding_trail/fast_multi on the real rig](../assets/experiments/real/trail__expanding_trail__fast_multi.png){ loading=lazy width="900" }
      <figcaption><b>On the real rig:</b> <code>trail/expanding_trail/fast_multi</code> in a real session recorded on 2026-03-11 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
    </figure>

=== "On the rig: fast"

    <figure markdown="span">
      ![trail/expanding_trail/fast on the real rig](../assets/experiments/real/trail__expanding_trail__fast.png){ loading=lazy width="900" }
      <figcaption><b>On the real rig:</b> <code>trail/expanding_trail/fast</code> in a real session recorded on 2026-02-09 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
    </figure>

=== "Simulator: fast_multi"

    <figure markdown="span">
      ![expanding_trail/fast_multi preview](../assets/experiments/trail__expanding_trail__fast_multi.png){ loading=lazy width="900" }
      <figcaption><code>trail/expanding_trail/fast_multi</code>: the 1 s burn-in, then three snapshots 2.5–3 s apart. A ring is born at 5 mm about every 6 s and vanishes when it reaches the arena edge, so one or two rings are visible.</figcaption>
    </figure>

| variant | growth | cycle | colours | in-task logging rule |
|---|---|---|---|---|
| `blueback_slow` | 5 → 60 mm over 600 s, hold 30 s | 630 s (the second cycle reaches ~30 mm when the run ends) | magenta on blue | closed-loop |
| `noblueback_slow` | 5 → 60 mm over 600 s, hold 1 s | 601 s | red on black | closed-loop |
| `fast` | 5 → 75 mm over 10 s, no hold | 10 s | magenta on blue | timer |
| `fast_multi` | 5 → 75 mm over 10 s; a new ring starts when the newest reaches 60 % (47 mm), so every ~6 s; a ring vanishes at 75 mm | 1–2 rings at a time | magenta on blue | timer |

**Schedule:** `burn_in` 60 s black → `stim` 900 s (16 min); `fast_multi`: `burn_in` **1 s** → `stim` 240 s (4 min 1 s).
The rings restart at the start of each segment.

??? abstract "Parameters"
    | key | default (`fast`) | unit | meaning |
    |---|---|---|---|
    | `n_targets` | 5 | flies | number of flies |
    | `burn_in_s` / `burn_in_background` | 60 / `[0, 0, 0]` | s / RGB | blank lead-in |
    | `stim_s` | 900 | s | stimulus duration |
    | `rings.start` / `rings.end` | 5 / 75 | mm | radius at the start / end of the growth |
    | `rings.expansion_s` | 10 | s | time to grow from start to end |
    | `rings.hold_s` | 0 | s | time held at `end` before restarting (single-ring variants) |
    | `rings.spawn_fraction` | — (`fast_multi`: 0.6) | 0–1 | if set: start a new ring when the newest has covered this fraction of its growth |
    | `width` | 5 | mm | ring width |
    | `background` / `trail_color` | `[0, 0, 1]` / `[1, 0, 1]` | RGB | colours |
    | `in_task_rule` | `timer` | `closed_loop` \| `timer` | only how in-task is **logged** |

`distance_from_trail` is the distance to the **nearest** ring; `frame_record` logs `radius` (the oldest ring) and `n_rings`.

??? tech "Under the hood: `ExpandingTrail` (`experiments/trail/expanding_trail/experiment.py`)"
    `TrailTask(radius=rings.start, ..., lasso=False, task_rule=cfg["in_task_rule"], task_boundary_mm=5.0)`,
    `LOOP = "open"`. On the first update of each segment (`if self.entered(seg)`) it creates a new
    [`ExpandingRings`](#shared-building-blocks) from the `rings:` keys; every update then calls
    `task.set_radii(rings.radii(seg.t))`, also during `burn_in`, so the burn-in distances are to the (undrawn) rings.
    The rest is the same as `ClosedLoopTrail` without lassos.

## Background alternation

!!! user "In plain words"
    A static ring (no lassos) shown first as **red on black (3 mm)** for 10 min, then as **magenta on blue
    (5 mm)** for 10 min, with 1 min of black before and after. It compares the two colour schemes in the same
    flies.

<div class="exp-facts" markdown>

<span class="exp-tag exp-open">open loop</span> <span class="exp-tag">22 min</span>

| experiment id | legacy name | length |
|---|---|---|
| `trail/background_alternation` | `closed_loop_trail_alternation_nolasso` | 22 min |

</div>

=== "On the real rig"

    <figure markdown="span">
      ![trail/background_alternation on the real rig](../assets/experiments/real/trail__background_alternation.png){ loading=lazy width="900" }
      <figcaption><b>On the real rig:</b> <code>trail/background_alternation</code> in a real session recorded on 2026-05-07 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
    </figure>

=== "Simulator preview"

    <figure markdown="span">
      ![background_alternation preview](../assets/experiments/trail__background_alternation.png){ loading=lazy width="620" }
      <figcaption><code>trail/background_alternation</code>: black pre, red 3 mm ring on black, magenta 5 mm ring on blue, black post.</figcaption>
    </figure>

**Schedule:** `pre` 60 s → `noblueback` 600 s → `blueback` 600 s → `post` 60 s (the blocks repeat `n_repeats` times).

??? abstract "Parameters"
    | key | default | unit | meaning |
    |---|---|---|---|
    | `n_targets` | 5 | flies | number of flies |
    | `pre_s` / `post_s` | 60 / 60 | s | blank periods |
    | `blank_background` | `[0, 0, 0]` | RGB | colour of `pre` and `post` |
    | `block_s` | 600 | s | duration of each block |
    | `n_repeats` | 1 | — | how many times the block sequence is repeated |
    | `blocks` | `noblueback`: black / red / 3 mm; `blueback`: blue / magenta / 5 mm | list | each `{name, background, trail_color, width}` |
    | `radius` | 50 | mm | ring radius |

In-task is logged with the closed-loop rule and carries over between blocks. The in-task test uses the
width actually drawn (legacy always used 3 mm). The first block's width is logged during `pre`.

??? tech "Under the hood: `BackgroundAlternation` (`experiments/trail/background_alternation/experiment.py`)"
    Schedule: `pre`, then the `blocks` names (each `block_s`) repeated `n_repeats` times, then `post`. The task is
    built from the **first** block: `TrailTask(radius, width=blocks[0].width, ..., lasso=False, task_rule="closed_loop", task_boundary_mm=5.0)`.
    In each block `update` calls `task.configure(background=, trail_color=, width=)` from that block (task state is
    kept); in `pre` / `post` it calls `task.pause` on a `blank_background` disk. `frame_record` passes
    `shown=seg.name in blocks`.

## Blindness alternation

!!! user "In plain words"
    A short check that flies **can see** the stimulus: the closed-loop ring with lassos, switching every
    minute between **magenta on blue** and **red on black**. Blind flies (or flies that cannot see red) should
    not react differently between the two.

<div class="exp-facts" markdown>

<span class="exp-tag exp-closed">closed loop</span> <span class="exp-tag">6 min</span>

| experiment id | legacy name | length |
|---|---|---|
| `trail/blindness_alternation` | `blindness_trail_alternation` | 6 min |

</div>

=== "Simulator preview"

    <figure markdown="span">
      ![blindness_alternation preview](../assets/experiments/trail__blindness_alternation.png){ loading=lazy width="900" }
      <figcaption><code>trail/blindness_alternation</code>: black pre, magenta-on-blue and red-on-black blocks with lassos, black post.</figcaption>
    </figure>

**Schedule:** `pre` 60 s → `blueback` 60 s → `noblueback` 60 s → `blueback` 60 s → `noblueback` 60 s → `post` 60 s.

??? abstract "Parameters"
    | key | default | unit | meaning |
    |---|---|---|---|
    | `n_targets` | 5 | flies | number of flies |
    | `pre_s` / `post_s` / `blank_background` | 60 / 60 / `[0, 0, 0]` | s / RGB | blank periods |
    | `block_s` | 60 | s | block duration |
    | `n_repeats` | 2 | — | repeats of the block sequence |
    | `blocks` | `blueback`: blue / magenta; `noblueback`: black / red | list | `{name, background, trail_color}` |
    | `radius` / `width` | 50 / 3 | mm | ring |

Lassos and in-task state carry over from block to block.

??? tech "Under the hood: `BlindnessAlternation` (`experiments/trail/blindness_alternation/experiment.py`)"
    Same schedule shape as `BackgroundAlternation`, but with lassos and one fixed `width`:
    `TrailTask(radius, width, ..., lasso=True, lasso_params=LassoParams.from_config(cfg.get("lasso_params")), task_rule="closed_loop", task_boundary_mm=5.0)`,
    `LOOP = "closed"`. Each block calls `task.configure(background=, trail_color=)`; `pre` / `post` pause the task.

## Trail–surround alternation { #trail-surround-alternation }

!!! user "In plain words"
    After 2 min of black, the ring is **visible** for 10 min (open loop), then **hidden** for 10 min while a
    disk of 10 mm radius around each fly lights up in the trail colour whenever the fly is on the ring (closed loop).
    No lassos.

<div class="exp-facts" markdown>

<span class="exp-tag exp-mixed">mixed loop</span> <span class="exp-tag">22 min</span>

| experiment id | legacy name | length |
|---|---|---|
| `trail/trail_surround_alternation/blueback` | `trail_alternation_surround_blueback` | 22 min |
| `trail/trail_surround_alternation/noblueback` | `trail_alternation_surround_noblueback` | 22 min |

</div>

=== "On the rig: blueback"

    <figure markdown="span">
      ![trail/trail_surround_alternation/blueback on the real rig](../assets/experiments/real/trail__trail_surround_alternation__blueback.png){ loading=lazy width="900" }
      <figcaption><b>On the real rig:</b> <code>trail/trail_surround_alternation/blueback</code> in a real session recorded on 2026-05-19 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
    </figure>

=== "On the rig: noblueback"

    <figure markdown="span">
      ![trail/trail_surround_alternation/noblueback on the real rig](../assets/experiments/real/trail__trail_surround_alternation__noblueback.png){ loading=lazy width="900" }
      <figcaption><b>On the real rig:</b> <code>trail/trail_surround_alternation/noblueback</code> in a real session recorded on 2026-05-19 with the legacy system (same paradigm; camera image with the projected stimulus blended on top, frames at 15/40/65/90 % of the run). Dark specks are the flies.</figcaption>
    </figure>

=== "Simulator: blueback"

    <figure markdown="span">
      ![trail_surround_alternation/blueback preview](../assets/experiments/trail__trail_surround_alternation__blueback.png){ loading=lazy width="900" }
      <figcaption><code>trail/trail_surround_alternation/blueback</code>: black burn-in, visible ring, then surround disks.</figcaption>
    </figure>

**Schedule:** `burn_in` 120 s → `trail` 600 s → `surround` 600 s.

??? abstract "Parameters"
    | key | default (`blueback`) | unit | meaning |
    |---|---|---|---|
    | `n_targets` | 5 | flies | number of flies |
    | `burn_in_s` / `burn_in_background` | 120 / `[0, 0, 0]` | s / RGB | blank lead-in |
    | `trail_s` / `surround_s` | 600 / 600 | s | segment durations |
    | `radius` / `width` | 50 / 5 | mm | ring |
    | `surround_radius` | 10 | mm | disk around each fly in `surround` |
    | `background` / `trail_color` | `[0, 0, 1]` / `[1, 0, 1]` (`noblueback`: `[0, 0, 0]` / `[1, 0, 0]`) | RGB | colours |

In-task uses the timer rule and carries over from `trail` to `surround`.

??? tech "Under the hood: `TrailSurroundAlternation` (`experiments/trail/trail_surround_alternation/experiment.py`)"
    `TrailTask(..., lasso=False, surround_radius=cfg["surround_radius"], task_rule="timer")`, `LOOP = "mixed"`.
    Schedule `burn_in` → `trail` → `surround`. After the burn-in, `update` calls
    `task.configure(background=, mode="surround" if seg.name == "surround" else "visible")`, so the same task
    object (and its in-task state) switches from drawing the ring to drawing per-fly disks. `frame_record` passes
    `shown=seg.name != "burn_in"`.

## What is logged

!!! user "In plain words"
    For every fly, at every update (about 100 times a second), the file `data.h5` gets a row in the
    `experiment` table with the fields below. Another table, `experiment_frames`, gets one row per update
    with what was on screen (segment, ring radius and width, colours).

**Per fly** (`experiment` table, from `TrailTask.record`):

| field | type | meaning |
|---|---|---|
| `in_task` | bool | the fly is in the task (rules above) |
| `engaged` | bool | a lasso is currently shown (or, in surround mode, held invisibly) for this fly |
| `on_stimulus` | bool | the trail colour is under the fly (on the ring, or on a lasso; surround: the disk is lit) |
| `distance_from_trail` | mm | distance from the nearest ring's centre line (`inf` if the fly is not tracked) |
| `time_since_last_encounter` | s | in task: time since last on the trail; otherwise: time since last on red |
| `red_at_position`, `green_at_position`, `blue_at_position` | 0–1 | colour shown at the fly (trail colour or background), in the correct channels (legacy stored green under `blue_at_position`) |
| `engagement_path` | 30 × 2 mm | the lasso polyline, NaN when there is none |

Plus the framework columns `seq`, `frame_id`, `fresh`, `t`, `id`.

**Per update** (`experiment_frames`): `segment_index`, `segment`, and from `TrailTask.frame_record`: `show`
(stimulus segment, not a blank one), `radius` (first ring), `n_rings`, `width`, `mode` (`visible` / `surround`),
`lasso`, `background_r`, `background_g`, `background_b`. Plus `seq`, `frame_id`, `fresh`, `t`, `t_logic_ns`,
`n_vertices`, `t_cam_ns`, `t_host_ns` (see [Experiment stage](../technical/experiment-stage.md#what-is-logged)).

During blank segments (`burn_in`, `pre`, `post`) the task is **paused**: distances are logged, `on_stimulus`
is false, no task time accumulates and no lasso is drawn.

??? tech "Under the hood: how the trail rows are written"
    - `TrailTask.record(fly)` builds the per-fly dict; `engagement_path` is always a fixed `(path_steps, 2)` array
      (`LassoParams.path_steps = 30`), filled with NaN when there is no lasso, so the HDF5 column keeps one shape.
    - Column dtypes are fixed by the logger from the first rows (widest of bool < int < float); a value that does
      not fit becomes the fill value and goes to `_rejected` as JSON ([Logger & HDF5 tables](../technical/logger.md)).
    - With `postprocess.legacy_export: true`, `data_legacy.h5` gives the legacy layout: `engaged` → `engagement`,
      `in_task` → `intask`, `distance_from_trail` and `engagement_path` in camera px (path as `uint16`), colours
      0–255 in their correct channels (`export_legacy(..., legacy_color_bug=True)` reproduces the old swap).
    - One legacy row per `fresh` update; flies without a row at that frame keep zeros.

## How to run

!!! user "In plain words"
    Real runs start from the run console, inside a dataset. Before using flies, check the experiment in the
    simulator or as a short test run with the synthetic camera. Remember that most trail experiments expect
    5 flies and the synthetic camera shows 4.

=== "Run console"

    Create a dataset whose experiment is the trail variant you want (**New…** next to the dataset list,
    choose e.g. `trail/closed_loop_trail/blueback   (closed_loop_trail_blueback)`), then fill in the flies and
    press **Start run**. See [Run console](../user-guide/run-console.md).

=== "Command line"

    ```bash
    # create the dataset (legacy names work)
    python scripts/datasets.py create OrcoCsChr_trail --experiment closed_loop_trail_blueback

    # rehearsal without hardware: synthetic camera (4 flies), offscreen, whole schedule in 30 s
    python scripts/run_experiment.py trail/closed_loop_trail/blueback --camera synthetic --headless --n-targets 4 --fit-duration 30

    # match old 960 s sessions
    python scripts/run_experiment.py trail/closed_loop_trail/blueback --set experiment.stim_s=960 ...
    ```

=== "Simulator"

    ```bash
    python scripts/simulate_experiment.py trail/closed_loop_trail/blueback          # window
    python scripts/simulate_experiment.py trail/surround_trail_lasso --no-ui        # per-segment summary
    ```

    Model flies do not respond to the stimulus: use it to check timing, drawing and lasso logic, not results.

!!! warning "Synthetic camera fly count"
    The synthetic camera simulates 4 flies (`camera.n_flies`). Most trail experiments expect 5
    (`n_targets: 5`), so without `--n-targets 4` the run waits for tracking and fails after
    `experiment.init_timeout_s` (300 s) with "tracking did not initialise".

??? tech "Under the hood: overrides and the clock"
    - `--set key=value` parses the value as YAML and only changes known keys: schema keys for the rig sections,
      and under `experiment` the keys of the YAML or framework keys such as `seed`. A typo is refused with the
      nearest valid name (`utils/config_schema.py`).
    - `--n-targets` → `experiment.n_targets`, `--fit-duration` → `experiment.fit_duration_s` (each segment's
      duration scaled by the same factor after `setup()`, logged as `schedule compressed`), `--headless` →
      `display.headless`.
    - The clock starts when the tracker has initialised on `n_targets` flies (`start_on: tracking`); with
      `n_targets: 0` (empty-arena control) it waits until no blob is detected.
    - Synthetic and replay runs skip the IR plug and the LED panel and go to `<data_dir>/_unassigned/`
      ([Test runs](../user-guide/datasets.md#test-runs-data_unassigned)).

## Shared building blocks

??? tech "Under the hood: `TrailTask` (`experiments/trail/task.py`)"
    `TrailTask(radius, width, trail_color, background_color, lasso=True, lasso_params=None, mode="visible",
    surround_radius=10.0, max_time_outside_pretask=3.0, max_time_outside_intask=10.0, task_boundary_mm=None,
    rng=None, task_rule="closed_loop")`

    | method | what it does |
    |---|---|
    | `step(t, flies, on_red_override=None, shuffle=True)` | advance the task one update (rules above). `on_red_override` replaces the geometric on-red test; used to replay legacy sessions, which logged the projector pixel under the fly |
    | `pause(t, flies)` / `measure_only(flies)` | blank segment: log distances only, accumulate no time |
    | `draw(scene, flies)` | visible: every ring (`Scene.ring`) and every lasso (`Scene.polyline`, width = ring width, round joins); surround: a disk per tracked fly in trail or background colour. Sets each fly's `shown_color` |
    | `configure(width=, trail_color=, background=, lasso=, mode=, surround_radius=)` | change settings between segments; task state is kept |
    | `set_radii(radii)` / `set_width` / `set_colors` / `reset` | dynamic rings; colours; clear state |
    | `record(fly)` / `frame_record(shown)` | the logged fields above |

    Per-fly state is a `TrailFlyState` (`in_task`, `engaged`, `path`, `time_since_last_encounter`,
    `distance_from_trail`, `on_stimulus`, `shown_color`, `n_engagements`, `n_task_entries`).
    The lasso always targets the first ring (`lasso_radius_index = 0`).

<span id="lasso-ode"></span>

??? tech "Under the hood: the lasso ODE (numba)"
    `make_lasso(fly, radius, width, p: LassoParams, other_paths)` is legacy `attempt_engagement`.

    **Gating** (returns `None` if any fails): finite `x, y, direction, speed, angular_velocity_smooth`;
    `speed ≥ min_speed_mm_s`; `|angular_velocity_smooth| ≤ max_angular_velocity`; `|radius − r| ≥ width/2 + task_boundary_mm`;
    heading towards the ring (`r < radius` and `ṙ ≥ 0`, or `r > radius` and `ṙ ≤ 0`); no conflict with other lassos.

    **Initial state** in polar coordinates: the velocity vector has magnitude `|radius − r|` along the fly's
    direction of motion, giving `ṙ₀ = (x vₓ + y v_y)/r` and `θ̇₀ = (x v_y − y vₓ)/r²`.

    **ODE** (explicit Euler, identical to legacy `integrate_with_stopping`):

    \[ \ddot r = -c_r\,\dot r - k_r\,(r - r_0), \qquad \ddot\theta = -c_\theta\,(\dot\theta - \omega), \qquad \omega = w\cdot\operatorname{sign}(\dot\theta_0) \]

    integrated with step `dt` until `|r − r₀| < epsilon_mm` or `t_max/dt` steps. The radial part is a
    critically damped spring onto the ring (`c_r = 2√k_r` by default); the angular part relaxes to a constant
    angular speed `w`, so the path spirals onto the ring in the direction the fly was already turning.
    The kernel `_lasso_integrate` is `@njit(cache=True)`; `_lasso` casts every argument to one signature
    (11 × float64 + int64) so the warm-up loads exactly the specialisation the run uses.

    **Resampling** to `path_steps` points: with `legacy_resample` (default) by arc length in the 4-D state
    (x, y, ẋ, ẏ), as legacy did, so points are denser where the path accelerates; otherwise by plain arc length.

    **Intersection rule:** `legacy_bbox` (default) refuses a lasso whose bounding box overlaps another fly's
    lasso's bounding box (legacy `paths_intersect` is effectively this; matched 1500/1500 random cases);
    `exact` refuses only true crossings (`geometry.paths_intersect`).

    **Warm-up:** `TrailTask.__init__` calls `warm_up_lasso()` when `lasso=True`, i.e. in `setup()`, before
    the stage reports ready. The first call costs ~0.1 s even from numba's on-disk cache and used to land on
    the first engagement.

    | `LassoParams` field | default | unit | meaning |
    |---|---|---|---|
    | `k_r` | 1.0 | 1/s² | radial spring constant |
    | `c_r` | `None` → 2√k_r | 1/s | radial damping (critical) |
    | `w` | 0.2 | rad/s | target angular speed |
    | `c_theta` | 1.0 | 1/s | angular relaxation |
    | `epsilon_mm` | 0.0008 (legacy 0.01 px) | mm | stop when this close to the ring |
    | `t_max`, `dt` | 1000, 0.05 | s | integration limit and step |
    | `path_steps` | 30 | points | drawn / logged lasso points |
    | `min_speed_mm_s` | 11.96 (legacy 150 px/s) | mm/s | minimum raw speed |
    | `max_angular_velocity` | π/4 | rad/s | maximum smoothed turn rate |
    | `task_boundary_mm` | 5.0 | mm | minimum distance beyond the ring edge |
    | `avoid_intersections` | true | — | check other lassos |
    | `legacy_resample` | true | — | 4-D arc-length resampling |
    | `intersection_rule` | `legacy_bbox` | `legacy_bbox` \| `exact` | see above |

    Lasso experiments read `experiment.lasso_params` (`LassoParams.from_config`), but no shipped YAML sets
    it, so `--set experiment.lasso_params.…` is refused ("this experiment has no key 'lasso_params'"). To
    change them, add a `lasso_params:` block to a **new variant** YAML.

??? tech "Under the hood: `ExpandingRings`"
    `ExpandingRings(start, end, expansion_s, hold_s=0.0, spawn_fraction=None)`; `radii(t)` returns the ring
    radii at segment time `t`.

    - `spawn_fraction=None`: one ring, `r = start + min(1, (t mod cycle)/expansion_s)·(end − start)`,
      `cycle = expansion_s + hold_s`.
    - `spawn_fraction=f`: rings are born when the newest reaches `start + f·(end − start)`; a ring is dropped
      once it reaches `end`. Stateful (keeps birth times), so call it once per update with increasing `t`.

    `ExpandingTrail.update` re-creates it on `entered(seg)`, so rings restart at every segment, and passes
    the radii to `TrailTask.set_radii`.

??? tech "Under the hood: legacy replay (`experiments/trail/legacy_parity.py`)"
    `python -m experiments.trail.legacy_parity <legacy_session_dir>` replays a legacy session's logged tracking
    through `TrailTask.step` (with `on_red_override` from the logged pixel) and compares in-task, engagement and
    lasso paths. The same check runs in `tests/test_legacy_parity.py`. See [Legacy parity](../technical/legacy-parity.md).

## See also

- [Experiments overview and catalogue](index.md)
- [Strip family](strip.md) · [Chord family](chord.md) · [Static & example](static.md)
- [Writing a new experiment](writing.md)
- [Run console](../user-guide/run-console.md) · [Experiment simulator](../user-guide/simulator.md) · [Datasets & groups](../user-guide/datasets.md)
- [Experiment stage](../technical/experiment-stage.md) · [Legacy parity](../technical/legacy-parity.md)
- API: [experiments](../reference/api/experiments.md) · [stimulus](../reference/api/stimulus.md)
