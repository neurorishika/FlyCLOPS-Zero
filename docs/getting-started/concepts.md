# Key concepts & glossary

This page explains the words you will hear around the rig. Each term has a plain explanation
first, and then a collapsed **Under the hood** note for people who maintain the code. Read the
plain parts once before your first real run; come back whenever a word is unclear.

!!! user "In plain words"
    The rig is a loop: a camera watches the flies, the computer finds each fly, an *experiment*
    decides what to draw, and a projector draws it on the arena floor. Then the camera sees the
    flies react, and the loop goes round again, about 108 times a second for the camera and
    60 times a second for the projector.

## The closed loop

```mermaid
flowchart TB
    A["📷 Camera<br/>~108 pictures a second"] --> B["🔍 Tracker<br/>finds every fly"]
    B --> C["🧠 Experiment<br/>decides what to draw"]
    C --> D["🎨 Renderer<br/>applies the calibration"]
    D --> E["💡 Projector<br/>lights the arena floor"]
    E -->|"the flies see it and react"| A
```

1. The **camera** takes a picture of the arena, about 108 times a second.
2. The **tracker** finds every fly: where it is, which way it faces, how fast it moves.
3. The **experiment** decides what to draw, in millimetres.
4. The **renderer** turns the drawing into a projector image, using the calibration.
5. The **projector** shows the light pattern on the arena floor. The flies see it and react,
   and the camera sees them again.

**Closed loop**
: The stimulus depends on what the flies are doing *right now*. Example: a trail of light that is
  drawn where a fly walks. The opposite is **open loop**: the stimulus follows a fixed timetable
  and ignores the flies (the flies are still tracked and recorded).

??? tech "Under the hood"
    Each box is a separate operating-system process (`processes/camera_process.py`,
    `tracker_process.py`, `experiment_process.py`, `renderer_process.py`), plus two video
    recorders and a logger. Frames travel through a shared-memory ring (`core/shm.py`); fly
    positions and scenes travel as "latest value" ZMQ messages (`core/bus.py`). Measured
    frame-available → vblank latency is 16.4 ms p50 (2026-11-28). See
    [Architecture](../technical/architecture.md).

## The rig

**Arena**
: The round dish the flies walk in, **75 mm radius** (150 mm across). It is machined white Delrin ([Hardware → Arena](../hardware/arena.md)) with
  a sprayed coating on it. There are two circles that matter:

  - the **machined rim**, the true edge of the dish. This sets the size (75 mm) and the centre that
    all fly positions are measured from;
  - the **coating edge**, a little inside the rim (about 72.6 mm on this rig). The projector is
    calibrated only up to here, so stimuli are cut off at the coating edge.

??? tech "Under the hood"
    Stored in the calibration as `arena_center_px` / `arena_radius_px` (machined rim, sets
    `mm_per_px`) and `coating_center_px` / `coating_radius_px` (renderer mask, arena check).
    Files without a coating circle fall back to the arena circle (`Calibration.mask_*` in
    `src/flyclopszero/calibration/model.py`).

**Camera and IR backlight**
: A Basler camera looks at the arena. The arena is lit from behind by **infrared (IR) light**,
  which flies cannot see, so the flies show up as dark shapes on a bright background. The IR
  backlight is plugged into a **Kasa smart plug** that the software switches on at the start of a
  run and off at the end.

??? tech "Under the hood"
    Camera settings are under `camera:` in `config.yaml` (2048×2048 ROI, `exposure_us`, free run at
    ~108 fps). The plug is `hardware.ir_backlight` (`host`, `required`, `off_at_end`). See
    [Camera stage](../technical/camera.md) and [The rig](../user-guide/rig.md).

**Projector and stimulus**
: The projector (1280×800 pixels, 59.81 frames per second) shines light patterns onto the arena.
  The pattern is called the **stimulus**: rings, strips, trails, gradients, gratings and so on.

??? tech "Under the hood"
    The renderer (`src/flyclopszero/projection/gl_renderer.py`, moderngl) draws each scene in
    camera space, then warps it to projector pixels through the calibration map, applies the
    arena mask and flat-field, and flips on vsync to display `DP-1`. See
    [Renderer stage](../technical/renderer.md).

**Filters**
: Both the camera and the projector have filter positions you turn by hand:

  | device | positions |
  |---|---|
  | camera | none / **polariser** / **IR** |
  | projector | none / **polariser** / **red** |

  For **calibration**: camera on polariser, projector on polariser (turn them until there is no
  bright glare spot). For **experiments**: camera on **IR** (so it sees only the backlight and not
  the stimulus), projector on **red** (red-only stimulation) or **none**.

??? tech "Under the hood"
    The camera cannot see the stimulus during experiments (IR filter), which is why "fly on
    stimulus" is always computed from geometry, never from pixels. See
    [Calibration wizard](../user-guide/calibration-wizard.md).

**LED panel**
: A small LED matrix driven by a Raspberry Pi called `flyprojection-server`. Current experiments
  keep it dark (all black), exactly like the old system.

??? tech "Under the hood"
    `src/flyclopszero/io/led.py` (`LEDPanel`) speaks the legacy `WS2812B_LEDController` TCP protocol to
    `LEDClient.py` on the Pi (`hardware.led_panel`: `host`, `port` 65432, 64 × 8 pixels, `color`
    `[0, 0, 0]`). If the client is not running and `autostart` is true, it is started over SSH. It is best
    effort: a failure only logs a warning. See [The rig → LED panel](../user-guide/rig.md#led-panel).

## Calibration

**Calibration**
: The camera and the projector see the arena from different angles. **Calibration** measures
  exactly which projector pixel lands on which camera pixel, so that a circle drawn "at 20 mm
  from the centre" really lands 20 mm from the centre. Each calibration is one `.h5` file in the
  **calibration store** (`/mnt/sda1/FlyCLOPS-rig/calibrations/`, outside the code folder). Exactly one
  is **active**, and every run uses it and keeps a copy in its session folder. See
  [Managing calibrations](../user-guide/calibrations.md).

??? tech "Under the hood"
    `Calibration` (`src/flyclopszero/calibration/model.py`) holds px ↔ mm (origin at the arena
    centre, axes parallel to the camera) and `proj_to_cam`, one composite backward map from
    projector px to camera px. The map is a thin-plate spline fitted to ~650 projected dots
    (`dense`). Store: `calibration/store.py` (`registry.json`, one folder per id); `config.yaml`
    `rig.calibration: active` resolves to the active entry. See
    [Calibration internals](../technical/calibration.md).

**Drive level (intensity)**
: How strongly a colour is "turned up" on the projector, from 0 (off) to 1 (full). An
  experiment that says "red at 0.5" asks for half drive. Note that half drive is **not** exactly
  half the light; the projector's response is curved.

**Flat-field (uniformity correction)**
: The projector shines from one side, so one side of the arena is a little brighter. The
  flat-field correction dims the bright parts so that the same drive level gives the same light
  everywhere in the arena, at every level.

??? tech "Under the hood"
    Model: light = s(position) × R(drive) per colour channel. The shader outputs
    `R⁻¹(g · R(in))` with gain `g = target / s`, then dithers to 8 bits. Stored as
    `flatfield_gain` + `flatfield_response` (mode `"lut"`). Switch: `display.flatfield`. See
    [Illumination uniformity](../technical/uniformity.md).

## Tracking

**Tracking / fly id**
: The tracker finds each fly in every camera image and gives it a number (**fly id**: 0, 1, 2, …)
  that stays with that fly for the whole run. For each fly it records position (in pixels and in
  mm), heading and speed.

??? tech "Under the hood"
    Legacy detection (running-max background, threshold, open/close, contours, `fitEllipse`),
    then one Kalman filter per fly and Hungarian assignment, with re-acquisition after misses.
    See [Tracker stage](../technical/tracker.md).

**Frame / frame_id**
: One camera picture is a **frame**. Every frame gets a **frame_id**, a number that only goes up.
  Every row in the data files carries the frame_id, so you can match tracking, stimulus and
  video exactly.

??? tech "Under the hood"
    `frame_id` is the camera's GigE BlockID, unwrapped from 16 bits (`BlockIdUnwrapper`), so it
    never repeats within a run. Missing ids are logged as `upstream_gap` events.

**Latency**
: The delay between something happening and the projector reacting to it. On this rig, from the
  moment the camera starts taking a picture to the moment the new stimulus is sent to the
  projector is about **35 ms** (plus the projector's own delay).

??? tech "Under the hood"
    Exposure start → frame on host 18.2 ms p50; frame available → vblank 16.4 ms p50
    (2026-11-28). True photon latency needs a photodiode test (open item). See
    [Performance & latency](../technical/performance.md).

## Experiments

**Experiment / variant**
: An **experiment** is one procedure: what is shown, when, and how it reacts to the flies, e.g.
  `trail/closed_loop_trail`. A **variant** is the same procedure with different numbers (e.g.
  `blueback` vs `noblueback`, or a thicker trail). Its full name is
  `family/experiment/variant`, e.g. `trail/closed_loop_trail/blueback`.

??? tech "Under the hood"
    Code: `experiments/<family>/<name>/experiment.py`; numbers: one `<variant>.yaml` (or
    `config.yaml`) per variant. Discovered by `src/flyclopszero/experiments/registry.py`; old
    legacy names (`closed_loop_trail_blueback`) still resolve. See
    [Experiments](../experiments/index.md).

**Segment / schedule**
: An experiment is split into time blocks called **segments**, for example "burn-in 60 s, then
  stimulus 900 s". The list of segments is the **schedule**. The run console shows it as a
  coloured timeline.

??? tech "Under the hood"
    `Schedule([("burn_in", 60), ("stim", 900, {...})])` and `Segment` (`index`, `name`, `start`,
    `duration`, `params`, `t` = time within the segment) are in `src/flyclopszero/experiments/base.py`.
    By default the run ends with `schedule_complete` when `t >= schedule.total`; `--fit-duration`
    rescales the schedule. By default each update logs `segment_index` / `segment` (table
    `experiment_frames`); the helper `entered(seg)` logs a `segment` event on a segment's first update.

**Counterbalancing**
: When an experiment shows conditions in different orders (A then B, or B then A), the software
  picks the order for each new run so that, across runs, every order is used about equally. It
  does this separately for each dataset, group and sex, and counts only runs that completed and
  were **included** at review.

??? tech "Under the hood"
    Orders come from `experiments/ordering.py` (permutations, Williams designs) via
    `ExperimentContext.balanced_order`; the history is per cell
    (`schema.balance_cell`: dataset × group × sex). The chosen order is saved in
    `experiment_setup.json` and `metadata.json: balance`.

## Data

**Dataset**
: A collection of runs for **one experiment**, for example `OrcoCsChr_trail`. You choose the
  experiment when you create the dataset and it cannot change. A different experiment needs a
  new dataset.

**Group**
: Inside a dataset, runs are grouped by **genotype × manipulation**. Examples: `OrcoCsChr`
  (no manipulation) and `OrcoCsChr [ATR]` (fed ATR). A new group must be confirmed the first
  time you use it.

**Run / session**
: One recording, start to finish, is a **run**. Its folder on disk is a **session folder**,
  named with a run tag such as `20261130_RU0_bh_co_r01_fcz1_0m_5f`.

??? tech "Under the hood"
    Layout: `<data_dir>/<dataset>/<group>/<run_tag>/` (`data_dir` = `/mnt/sda1/FlyCLOPS-data` on the rig), tag
    `{YYYYMMDD}_{experimenter}_bh_{co|ol|mixed}_r{NN}_{rig.id}_{M}m_{F}f`. Folder names are not
    metadata; `metadata.json` is. Test runs go to `<data_dir>/_unassigned/`. Finished sessions are
    read-only except `metadata.json`. See
    [Datasets & groups](../user-guide/datasets.md) and
    [Datasets internals](../technical/datasets.md).

**Review (include / reject)**
: After every run you check it and decide: **include** it in the dataset, or **reject** it with a
  category (for example "fly died or injured", "wrong number of flies", "tracking problem") and
  a reason. You can also choose **Review later**.

??? tech "Under the hood"
    Saved in `metadata.json: post` (`decision`, `rejection_category`, `rejection_reason`,
    `verified`, corrections). Categories: `REJECTION_CATEGORIES` in
    `src/flyclopszero/datasets/schema.py`. See [Reviewing a run](../user-guide/review.md).

## Flies

**Starvation**
: How many hours the flies were kept without food before the run. It is **required**: type
  **0** if they were fed.

**ATR (all-trans-retinal)**
: A food supplement that optogenetic flies (for example flies expressing CsChrimson) need so
  that light can activate their neurons. Flies raised on ATR food are a different
  **manipulation**, so they form their own group, e.g. `OrcoCsChr [ATR]`.

**Fly batch / age**
: A batch is one set of flies (genotype, manipulation, date of birth). In the form you enter
  the **age in days**; the software works out the date of birth (DOB) from it.

??? tech "Under the hood"
    `starvation_h` is validated 0–240 h; ages are entered as days and stored as `dob`
    (`YYYYMMDD`). See `src/flyclopszero/datasets/schema.py`.

## See also

- [How to use these docs](index.md)
- [The rig, part by part](../user-guide/rig.md)
- [Your first run (no hardware)](first-run.md)
- [Architecture](../technical/architecture.md)
- [Configuration keys](../reference/configuration.md)
