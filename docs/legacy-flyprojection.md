# Legacy FlyProjection reference

!!! user "In plain words"
    FlyProjection is the **old** rig software that FlyCLOPS-Zero replaces. It is still kept (read-only) as a reference and
    was used for the real sessions shown as "On the real rig" frames in the experiment pages. You do not need it to run
    experiments; read this page only if you work with old data or compare old and new behaviour.

??? tech "Under the hood"
    Repository `/mnt/sda1/Rishika/FlyProjection` (never modified). How FlyCLOPS-Zero reproduces it, and what is
    intentionally different, is in [Legacy parity](technical/legacy-parity.md). Each FlyCLOPS-Zero session can also be
    exported in the old data layout, `data_legacy.h5`, so the old analysis notebook still works
    ([data files](reference/data-files.md#data_legacyh5)).

What the production rig at `/mnt/sda1/Rishika/FlyProjection` does, and how. FlyCLOPS-Zero must reproduce its science and fix its engineering. Paths are relative to that repo. Line numbers were checked against the tree as of 2026-11-27; re-check before you rely on one. Treat that repo as **read-only**.

Contents:

1. Overall shape
2. Hardware
3. Calibration (`scripts/rig_configuration.py`)
4. Artist (`flyprojection/projection/artist.py`)
5. Tracker (`flyprojection/behavior/tracker.py`)
6. Camera (`flyprojection/controllers/basler_camera.py`)
7. Logging and session output
8. Experiment paradigms
9. Experiment file catalog
10. Experiment-level bugs (don't port these)

## 1. Overall shape

Each experiment is one single-threaded script. Every frame runs these steps in order:

1. Blocking `camera.get_array`, called through `tracker.process_next_frame`.
2. Tracking.
3. Python drawing, then the Cairo render of the camera-sized canvas.
4. Two CPU `cv2.remap`s.
5. pygame `flip`, then `clock.tick(200)`.
6. Queue the h5 row and the two video frames to background threads.

Measured rate is about **18–20 fps**: session `data/ssgg_test_2026-10-02_11-57` ran at about 18.5 fps. There is no camera→photon latency measurement anywhere. The only timing record is loop dt in `times.txt`/`times.png`, and in some scripts even that is broken.

## 2. Hardware

The same physical rig as today, as the old software configured and drove it. Today's hardware is described in
[Hardware](hardware/index.md).

**Camera**

- Basler a2A2448-105g5m: GigE, about 106 fps max, Mono8, ROI 2048² at offset ≈ (224–268, 0–12).
- Exposure is 40 ms for calibration and 9–10 ms for experiments; gain 0.
- USB cameras are refused. A FLIR/Spinnaker twin driver (`controllers/spinnaker_camera.py`) uses the same design.

**Projector**

- 1280x800, a frameless pygame window at screen position 0,0.
- In projector space the arena is centred at about (521, 403) with radius about 348 px.

**Arena**

- 75 mm radius.
- In camera space it is centred at about (1025, 1028) with radius about 938–940 px, so about 0.080 mm/px (12.5 px/mm).

**IR backlight**

- A Kasa smart plug at `192.168.0.1`, switched with `os.system("kasa --host … on/off")` (`controllers/led_server.py:182-217`).
- It turns on at entry and off at exit. Failures go unnoticed.

**WS2812B LED "compass" ring/matrix** (`controllers/led_server.py`)

- Reached over TCP at `flyprojection-server:65432`. The client is started over ssh (`controllers/start_LED_client.sh`, running `sudo python3 LEDClient.py`).
- Protocol:
    - setup: `!III(0, rows, cols)`
    - image: `!II(1, len)` followed by RGB uint8 bytes
    - test pattern: `!II(2, code)`
- Pattern generators are pure-Python loops. The horizontal-stripes branch is dead code: lines 89 and 93 both test `"vertical"`.
- Experiments create it as `(32,3)` and send all-black (LEDs off).

**Other components**

- `app/webapp.py`: Flask plus redis viewer of a `latest_image` key. Only a test writes that key; it is effectively unused.
- `utils/rdp_client.py`: offline encrypt/zip/split for moving data off the rig.
- `scripts/focus.py`: a static 50-px white grid hardcoded at 1200x800, for focusing the projector by eye. It has no camera feedback.

## 3. Calibration (`scripts/rig_configuration.py`, "RC")

How the old software learned which projector pixel lands on which camera pixel: mostly by the operator clicking
points, with no numeric check of the result. FlyCLOPS-Zero's calibration: [Calibration internals](technical/calibration.md).

### Operator workflow

**Prerequisite:** the camera's IR filter must be switched **off** during calibration; with
it on, the camera cannot see projected light (verified 2026-11-27: a projected white screen
reached 149/255 only at one specular spot, a projected AprilTag 8/255). The IR backlight is
also switched off (legacy `KasaPowerController(default_state="off")`). Switch the filter
back on for experiments.

The workflow is interactive and takes several minutes of clicking. After that, dense map building takes minutes or longer.

1. **Y/n terminal prompts** for hardware values (RC:118-251).
2. **Projector arena** (RC:334-450). The operator moves a crosshair to the edge of the projected light and clicks points (at least 5). An algebraic circle is fitted with `skg.nsphere_fit`.
3. **Camera arena** (RC:472-543). The operator clicks the arena edge in one camera frame (at least 4 points), and a circle is fitted. Then `camera_to_physical_scaling = 75 mm / r_cam` (RC:550). The typed radius is the only physical reference, and there is **no lens-distortion model**.
4. **Detail markers** (RC:579-650).
    - `radial = linspace(0,1,detail//3+2)[1:]`, `angular = linspace(0,2π,detail+1)[:-1]`.
    - With detail=6 that gives 3 rings × 6 angles = **18 dots, ring-major order, no centre dot**.
    - The operator **clicks each projected dot in the camera image, in index order**. The click order is the only correspondence.
5. **Spoke line fit** (RC:671-698). Saved as `fitted_*`, but **never used**.
6. **18 → 198 points** (RC:711-738). Per ring, an ellipse is fitted to its 6 points (Halir–Flusser, `utils/geometry.py:659`). `subdivide_on_ellipse(..., 10)` (`geometry.py:771`) then adds points uniformly in ellipse parameter t, separately in each space. No new information is added: the extra points rest on an equal-t assumption.
7. **AprilTag coarse homography** (RC:758-882).
    - `assets/apriltag.png` is projected in the square inscribed in the arena.
    - Detection: CLAHE + Otsu, then `apriltag.Detector`.
    - `findHomography` on the 4 corners, run ×10 and averaged. The runs are deterministic, so the average is meaningless.
    - Detection is retried forever.
8. **Chessboard refinement** (RC:885-1070).
    - A 20×20 board (19×19 inner corners) is projected.
    - Projector corners come from the rendered surface.
    - Camera corners: the frame is warped by the coarse H, corners are found there, then mapped back.
    - `H_refined = findHomography(camera_corners, projector_corners)` maps camera px → projector px, with plain least squares and **no RANSAC**.
    - The 19×19 board is symmetric, so corner ordering can come back rotated.
9. **Residual "distortion" model** (RC:1073-1076).
    - The 198 camera markers are pushed through `H_refined`.
    - `H_projector_distortion_corrected = findHomography(observed, drawn)`.
    - The "distortion" method is `scipy.griddata` (cubic Clough–Tocher by default) over those 198 pairs. There is no smoothing, and the result is NaN outside the convex hull.
10. **Dense maps** (`utils/transforms.py:63 generate_grid_map`). Each map is a scattered `griddata` evaluated at every output pixel, then clipped to the input bounds. `H_refined_map` is built by griddata over all 4.2 M camera pixels, even though H⁻¹ would give it analytically.
11. **Visual review only**: difference images and overlays. The operator picks a method by eye:
    - projector: 1 = homography, 2 = distortion;
    - camera: 1, 2 or 3.

    **No numeric error is ever computed.**

### Map conventions

The lookup tables the old calibration produced, and which way each one maps.

All maps are stored float64. "Backward map" means the map you pass to `cv2.remap`: for each output pixel it gives the input coordinate. "LUT" means a direct coordinate lookup table.

| key | shape | meaning |
|---|---|---|
| `H_refined_mapx/y` | proj (800,1280) | For each projector px, the camera coordinate. Backward map, camera image → projector image. |
| `H_refined_inv_mapx/y` | cam (2048,2048) | For each camera px, the projector coordinate. LUT used to transform points. |
| `H_projector_distortion_corrected_homography_mapx/y` | proj | Pre-warp by the residual homography. Equivalent to `warpPerspective(img, Hpdc)`. |
| `..._homography_inv_mapx/y` | proj | Intended point → point to draw. LUT. |
| `..._distortion_mapx/y` | proj | f(q): drawn px → observed px. Backward map that pre-distorts the image. |
| `..._distortion_inv_mapx/y` | proj | f⁻¹: intended → point to draw. LUT. |

Runtime chain (`artist.py:545-606`):

- Images: `remap(H_refined_map)` → `remap(<method>_map)`. Each `remap` resamples bilinearly, so applying two blurs the image twice.
- Points: integer lookup through the two inv LUTs (`transforms.py:118-137`). This raises IndexError on NaN or out-of-bounds values.

### Storage

Where the old calibration was saved: one very large JSON file, with a full copy archived each time.

- `configs/rig_config.json` is **about 503 MB**: indented JSON holding every map as nested lists. It is rewritten after each step ("conservative saving").
- Each run archives a full copy to `configs/archived_configs/rig_config_until_<ts>.json`. There are 42 of them, about 21 GB in total.
- `configs/rig_config.h5` and FlyCLOPS-Zero's old `calibrations/calib.h5` (now `20250909-135711-imported` in the calibration store, rejected) are an **external conversion holding a subset of the data**. They have the maps, Hpdc, markers, arena geometry, scalings and methods. They **lack `H_refined`** and the projector/camera size keys. No legacy code writes the h5.
- `gpu_mode` (torch/kornia) is broken: `H_inv_tensor` is undefined (RC:1007), and `utils/utils.py` never imports torch.
- `rig_configuration-test.py` is the same algorithm with every save commented out (a dry run).

### Other calibration bugs

- `np.mgrid[0:w, 0:h]` has its axes swapped (RC:1093); it works only because the camera image is square.
- uint8 `abs(a-b)` wraps around in the difference images.
- The chessboard retry loop re-grabs the frame without re-applying CLAHE.
- The answer to "overlap correct?" is ignored.
- RC:1473 checks the wrong method variable.

## 4. Artist (`flyprojection/projection/artist.py`)

The old drawing and display code: each frame was drawn on the CPU in camera pixels, then warped for the projector.
FlyCLOPS-Zero's counterpart: [Renderer](technical/renderer.md).

### Rendering and display

- Cairo on the CPU draws onto a **camera-pixel-space** ARGB32 surface of 2048².
- Per frame (`draw_geometry`, line 183):
    1. clear;
    2. `drawing_function(ctx)`;
    3. BGRA→RGB view;
    4. warp, using `method="map"` (all experiments) or `"classic"`;
    5. `make_surface`, `blit`, `flip`;
    6. pump events, where QUIT calls `sys.exit`;
    7. `clock.tick(200)`.
- `"classic"` uses `griddata` on every frame and takes seconds. `"kornia"` is broken.
- Display flags: `NOFRAME|HWSURFACE|DOUBLEBUF` at `SDL_VIDEO_WINDOW_POS=0,0`. It is not true fullscreen, no screen is selected, and **no vsync** is requested.
- Hotspots:
    - one or two new 16 MB Cairo surfaces allocated per frame (lines 1048, 1057);
    - the two remaps;
    - the `make_surface` allocation;
    - `add_image` re-reads its PNG from disk on every draw (line 856).

### Drawing API

The shapes an old experiment script could draw.

Experiments rebuild a `Drawing()` every frame. Colours are RGB in the 0–1 range. Every primitive takes `rotation`.

| method | notes |
|---|---|
| `add_circle(center, radius, color, line_width, fill)` | |
| `add_ellipse(center, rx, ry, …)` | |
| `add_line(start, end, …)` | |
| `add_rectangle(top_left, w, h, …)` | |
| `add_polygon(points, center, …)` | |
| `add_arc(center, r, start, end, …, fill)` | `fill` draws a filled sector |
| `add_path(points, center, …, close, fill)` | |
| `add_bezier_curve(points[4], …)` | |
| `add_text(...)` | defined twice (lines 758 and 932) |
| `add_image(png, position, rotation, scale)` | |
| `add_surface(...)` | |
| `create_sprite(...)` / `add_sprite(...)` | |
| `add_mask(Drawing)` | alpha mask |
| `get_drawing_function()` | |

- **Filled shapes are filled and then stroked in the same colour**, so they extend line_width/2 beyond their nominal size.

### Artist API

- `Artist(camera, rig_config, method, fps)`.
- `draw_geometry(fn, debug, return_camera_image, return_projector_image)`.
- `update_display()` and `keep_last_image()`.
- `get_values_at_camera_coords(coords)` returns the **previously displayed** projector pixel under a camera coordinate, as RGBA **0–255**. Experiments use `red > 0` from it as the "fly is on stimulus" test, so that test lags by one frame. A rewrite should compute membership from geometry, not by reading pixels back from the projector image.

## 5. Tracker (`flyprojection/behavior/tracker.py`)

How the old software found the flies in each camera frame and kept their identities from frame to frame.
FlyCLOPS-Zero's counterpart: [Tracker](technical/tracker.md).

### Detection

- Background: a running per-pixel **max** that never decays.
- `absdiff`, then threshold at 50, then 5×5 elliptical open and close.
- External contours with area between 50 and 500.
- `fitEllipse` gives (x, y, θ) per blob. If there are more than n blobs, keep the n largest. If there are fewer than n, retry on a mask eroded twice.

### Initialisation and the Kalman filter

- Initialises after 10 consecutive frames with exactly n blobs. `detection_initialized` is never reset.
- One `cv2.KalmanFilter(5,3)` per fly:
    - state [x, y, θ, vx, vy];
    - dt = 1 frame;
    - random initial state.
- `predict()` runs **twice per frame** (lines 296 and 413), so the filter advances two steps each frame.

### Matching and IDs

- Hungarian assignment on cost = Euclidean distance + angle difference.
- The angle difference wraps at 2π, but θ ∈ [0, π), so 179° vs 1° counts as a large difference.
- Once stabilised, a match costing more than 25 is rejected and stabilisation is reset.
- IDs are the filter index; there is no re-identification.
- **No head/tail resolution.**

### Output per fly

`id`, `position`, `velocity`, `velocity_smooth`, `angle`, `angle_smooth`, `direction`, `direction_smooth`, `angular_velocity_smooth`, `time_since_start`, `future_position`, `future_angle`. Also `tracker.last_detected_count`, used for the empty-arena wait.

- Speeds are px/s from host `time.time()`, smoothed by an EMA. Experiments use α = 0.1.
- `direction_smooth` holds its last value while speed is below 5.

### Missed blobs

- A fly with no match gets **no new entry**, so its last position is repeated with no flag.
- If there are zero blobs, nothing updates at all.
- A match rejected for cost gets a NaN entry.

## 6. Camera (`flyprojection/controllers/basler_camera.py`)

How the old software read frames from the Basler camera. FlyCLOPS-Zero's counterpart:
[Camera stage](technical/camera.md).

- pypylon, `GrabStrategy_LatestImageOnly`, MaxNumBuffer 1000.
- Continuous mode with **no frame-rate set**, so it free-runs. Software trigger is supported; hardware trigger raises NotImplemented.
- Grabbing is synchronous in the caller's thread. Every frame is copied with `np.array`, and grab results are never `Release()`d.
- Timestamps:
    - host `time.time()` taken after retrieval;
    - camera tick `TimeStamp / GevTimestampTickFrequency`.

    Both are stored **only when `record_video`** is on, and experiments pass False. So **camera hardware timestamps are never saved.**
- Bugs:
    - `signal.signal(SIGINT, self.stop)` has the wrong handler signature, so it raises TypeError.
    - A failed grab crashes on `None.Array`.
    - Masking without `crop_bounds` raises NameError (line 342).
    - The `lossless` flag is ignored, and skvideo falls back to libx264 at 25 fps.

## 7. Logging and session output

What the old software saved for each session, and in which files. FlyCLOPS-Zero can export a session in this
layout as `data_legacy.h5` ([data files](reference/data-files.md#data_legacyh5)).

### Session directory

`<save_dir>/<name>_%Y-%m-%d_%H-%M/` contains:

| file | contents |
|---|---|
| `data.h5` | per-frame tracking and stimulus data (layout below) |
| `camera.mp4` / `camera.log` | NVENC h264, gray, 2048², nominal 20 fps, lossy yuv420p |
| `stimulus.mp4` / `stimulus.log` | rgb; the **camera-space** stimulus image, not the projector image |
| `terminal.log` | |
| `times.txt` / `times.png` | loop dt |
| copy of the script | |
| `overlay_output.mp4`, `speedup.mp4` | made afterwards by ffmpeg via `os.system` |

### data.h5 layout (`utils/logging.py`)

- **`data`**: shape (N_frames, n_targets), structured per-fly dtype.
    - All scripts: id, position, velocities, angles, colour at position.
    - Trail scripts add: `engagement`, `intask`, `distance_from_trail`, `engagement_path` (30, 2) uint16.
    - Strip/surround scripts add: `stimulus_mode`, `segment_index`, `surround_color_*`.
- **`metadata`**: shape (N,), fields `timestamp` f8 and `frame_number` i4.
- **File attrs**: global metadata, JSON-encoded.
- Storage: 1-frame chunks, resized on every frame, no compression.
- Absent flies leave zero rows, which look the same as fly id 0.
- Rows align to the videos only by frame index, and the video time base is fake (fixed fps).

### Analysis

`analysis/observer.ipynb` reads `data`/`metadata` and uses:

- `intask`;
- `red_at_position > 0` as "odor";
- `position_x/y`, `angular_velocity_smooth`, `timestamp`.

Other notebooks (`process_bands`, `process_thin_trails`, `process_ying-yang-oc`) belong to an older JSON/CSV pipeline.

### Logging implementation

- Thread-based `AsyncLogger` and `AsyncHDF5Saver`, fed by unbounded queues.
- `utils/logging_multiprocessing.py` is an alternative that pickles frames across processes. Its workers **busy-spin**.

## 8. Experiment paradigms

The stimuli the old scripts drew, and the rules for when a fly counts as on the stimulus or in the task.
The FlyCLOPS-Zero versions are on the [experiment pages](experiments/index.md).

**Inference:** red light presumably drives CsChrimson in Orco neurons, which makes the red channel **fictive odor**. Colour schemes:

- **blueback:** blue (0,0,1) arena with a magenta (1,0,1) stimulus. The stimulus differs from the background only in red, which controls for visual cues.
- **noblueback:** black background with a red (1,0,0) stimulus.

Throughout this section, `t` = trail thickness, `r` = radius, `p` = fly position and `c` = arena centre.

### Trail

- An annulus centred on the arena, drawn as `add_circle(fill=False, line_width=t)`.
- Default r = 50 mm, t = 5 mm. Variants:

    | variant | r | t |
    |---|---|---|
    | thin | 40 mm | 1.5 mm |
    | thick | 40 mm | 20 mm |
    | alternation | — | 3 vs 5 mm |
    | open-loop | 42.5 mm | — |

- A fly is on the trail when `| |p−c| − r | < t/2`.

### Lasso (`attempt_engagement`, `closed_loop_trail_blueback.py:82-170`)

The lasso is a guide curve drawn from the fly onto the trail.

**Path generation**

- A polar ODE integrated from the fly position, with dt 0.05, stopping when |r−r0| < 0.01 or after 20 000 steps.
    - r: a critically damped spring toward r0 (k_r = 1, c_r = 2).
    - θ̇ relaxes toward ±w = 0.2 (c_theta = 1).
    - Initial velocity = |r0−r| × heading.
- The result is resampled to 30 points and drawn with `add_path` in the trail colour and width.

**Gating** — a lasso is attempted only if all of these hold:

- the fly is not already engaged, and its values aren't NaN;
- velocity ≥ 150 px/s and |angular_velocity_smooth| ≤ π/4;
- the fly is at least t/2 + 5 mm from the trail;
- it is heading toward the trail;
- the path doesn't intersect any other fly's lasso.

Estimates are shuffled each frame so that no fly always gets priority.

### Per-fly state machine

State: `in_task`, `engagement`, `time_since_last_encounter`. Code: `closed_loop_trail_blueback.py:529-648`.

- **On trail:** `in_task` = True and the lasso is cleared.
- **In task:**
    - The timer resets while the fly is on the trail.
    - If it moves farther than t/2 + boundary, or the timer exceeds 10 s, it leaves the task and a lasso is attempted at once.
- **Not in task and not engaged:**
    - If the red pixel under the fly (from the previous frame) is > 0, it enters the task. A lasso counts as red too.
    - Otherwise a lasso is attempted.
- **Engaged:**
    - Any red resets the timer.
    - After more than 3 s off red the fly disengages; otherwise the lasso is redrawn.

### Loop types

- **closed loop:** the image depends on fly state: position, heading/speed for lasso and chord, and in-task detection.
- **open loop:** fixed or scheduled stimulus; `intask` is only logged.
- **nolasso:** closed-loop scripts with the engagement block removed. The image is effectively open loop, except in the surround variants.

### Surround

- A filled disk centred on the fly, in the stimulus colour, drawn only while the fly is on the (now invisible) trail or strip.
- Disk radius is 10 mm in the trail scripts and 5 mm in the strip scripts.
- `closed_loop_trail_surround.py` adds "virtual lassos": the disk also lights when the fly is near one of the 30 lasso points. The points are discrete, so the virtual path has gaps.

### Strip

- A full-height band through the centre: vertical (|x−cx|) or horizontal (|y−cy|). Typical width is 20 mm, or 5/10 mm in older scripts.
- A fly is on the strip when `dist < w/2`.

### Gradient

- Strip edges ramp linearly from red to background, drawn as 200 rectangles (`randomized_strip_surround_gradient_grating.py:512-544`).
- `gradient_width_variation.py` uses 5 ramp widths (0.25–4×) in a Williams-design order.

### Grating

- Red bars, 5 mm wide with 5 mm gaps, mirrored about the centreline.
- They move outward or inward at 15 mm/s (lines 546-576).

### Chord

- When the fly's heading is within 15° of pointing at the centre, a red line 100 px wide is drawn through the centre, parallel to the heading, on the blue background.
- It times out after 3 s.

### Alternation

- Black/red-3 mm and blue/magenta-5 mm segments alternate, with pre and post periods.
- The trail_/strip_alternation_surround scripts alternate trail (or strip) with surround.
- No per-frame column records which segment was active.

### Dynamic and mult

- **dynamic:** the ring radius grows linearly from a start to an end radius (e.g. 5→60 mm over 600 s), holds, then repeats.
- **mult:** a new ring spawns when the previous one reaches 60 % of its expansion; distance is the minimum over active rings.

### Other paradigms

- **Randomized:** `gradient_motion` and the `strip_task/*` scripts shuffle their segments. The chosen order is appended to a CSV inside the source tree.
- **thermal_quadrants:** four filled sectors in colours chosen at a Qt prompt, held static. No tracking or saving.
- **darkness_no_stimulus:** nothing is projected.
- **blindness_verification/:** alternation scripts with short segments.
- **circle.py:** a white-disk preview.
- **tester.py:** a grid tester for the projection calibration.

## 9. Experiment file catalog

Every old experiment script. The [catalogue](experiments/index.md#catalogue) lists the FlyCLOPS-Zero experiment for
each legacy name.

Colours are background/stimulus. The default `n_targets` is 5 unless a row says otherwise.

| file | paradigm | loop | key params |
|---|---|---|---|
| `skeleton.py` | template | open | pre15/stim30/post15 min; ring r42.5, t5 |
| `closed_loop_trail_blueback.py` | ring + lasso | closed | 60 s burn-in; about 16 min; r50, t5 |
| `closed_loop_thin_trail_blueback.py` / `closed_loop_thick_trail_blueback.py` | same | closed | r40; t1.5 / t20 |
| `closed_loop_trail_noblueback.py` | ring + lasso, black/red | closed | empty-arena wait (`last_detected_count`) |
| `closed_loop_trail_blueback_nolasso_dynamic.py`, `closed_loop_trail_noblueback_nolasso_dynamic.py` | expanding ring | open | 5→60 mm over 600 s |
| `closed_loop_chord_blueback.py` | chord | closed (heading) | n=1; 15°; 3 s timeout |
| `closed_loop_trail_alternation_nolasso.py` | background alternation | open | pre 60 s, 2×600 s, post 60 s |
| `closed_loop_trail_surround.py` | virtual ring + lasso, disk | closed | disk 10 mm |
| `closed_loop_trail_surround_nolasso.py` | ring, disk | closed (position) | |
| `closed_loop_trail_strip_blueback.py` / `closed_loop_trail_strip_noblueback.py` | vertical strip | open | 5↔10 mm; `--start_thin` |
| `open_loop_trail_*`, `trail_blueback_nolasso.py` | static ring | open | |
| `open_loop_trail_nolasso_dynamic*.py`, `open_loop_trail_nolasso_dynamic_mult.py` | expanding / multiple rings | open | |
| `trail_alternation_surround_{blue,noblue}back.py` | trail ↔ surround | mixed | 2×10 min |
| `strip_alternation_surround_noblueback.py` | horizontal strip ↔ surround | mixed | 20 mm strip, 5 mm disk |
| `gradient_motion.py` | gradient / grating, randomized | open | n=3 |
| `strip_task/randomized_strip_surround_gradient_grating.py` | 5 modes, shuffled | open + surround | 30 min; n=3 |
| `strip_task/randomized_strip_surround_smooth.py` | horizontal strip / gradient / surround | open + surround | |
| `strip_task/gradient_width_variation.py` | dark + 5 ramp widths | open | 6×5 min |
| `darkness_no_stimulus.py`, `thermal_quadrants.py`, `circle.py`, `tester.py` | utilities / controls | — | |

**Duplicates**

- `trail_surround_altnernation_blueback.py` is the same as `trail_alternation_surround_blueback.py`.
- `open_loop_trail_nolasso_dynamic copy.py` is the same as its original.
- The lasso block is copy-pasted in about 8 files.

### Boilerplate every script repeats

A framework should absorb all of this:

- CLI `--repo_dir` and `--display`. These are `type=bool`, so any string counts as True.
- Load `rig_config.json` and convert mm to px.
- Qt prompts for save dir, name, n_targets and start.
- Create the session dir and copy the script into it.
- Build the h5 dtype and the global metadata.
- Nested context managers: camera → LED → IR plug → logger → h5 saver → tracker → artist.
- Main loop.
- Teardown and post-hoc ffmpeg.
- The clock starts at the first frame where camera, stimulus and estimates are all valid.

## 10. Experiment-level bugs (don't port these)

Mistakes in the old experiment scripts that FlyCLOPS-Zero deliberately does not copy.

- **Duration double-counts burn-in.** `max_time = burn_in + 15 min`, but the loop ends at `max_time + burn_in` (`closed_loop_trail_blueback.py:180, 700, 716`; the same in the surround and strip scripts).
- **Burn-in frames are lost.** The burn-in `continue` skips drawing and saving, so the projector stays black and those frames are missing from the h5 and the videos (`closed_loop_trail_blueback.py:479`).
- **Colour columns mislabelled.** The dtype order is red, blue, green, but values are written R, G, B, so `blue_at_position` actually holds green (`closed_loop_trail_blueback.py:353-355` vs 670-672).
- **NaN written into a uint16 field** for empty `engagement_path` rows, which stores garbage.
- **`closed_loop_trail_strip_blueback.py:320-330`** strokes a rectangle outline with line width t. The visible band is about 2t wide, but the detector uses t/2.
- **`closed_loop_trail_strip_noblueback.py:294-299`** calls `add_rectangle` without `height`, which raises TypeError.
- **Alternation thickness mismatch.** The in-task test uses 3 mm even when the 5 mm trail is drawn.
- **Broken or missing timing logs.**
    - `skeleton.py:300` records `times` as always 0.
    - `open_loop_trail_blueback.py` and the chord script never append to `times` at all.
- **`stimulus_mode` int encoding is inconsistent** across scripts.
- **Stimulus area not clipped.** Strip and grating rectangles span the 2R bounding square instead of being clipped to the arena circle.
