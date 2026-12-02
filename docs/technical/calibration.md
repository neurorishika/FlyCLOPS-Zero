# Calibration internals

<span class="lvl lvl-tech">TECHNICAL</span>

!!! user "In plain words"
    A calibration file tells the running rig where the arena is, which camera point each projector pixel lights,
    and how to make the light even. The wizard measures all three by projecting patterns and looking at them with
    the camera, then checks the result with patterns it never used for fitting.

The three questions a calibration file answers:

| question | why the rig needs it |
|---|---|
| *Where is the arena in the camera image, and how big is a millimetre?* | so the tracker can report flies in mm |
| *Which camera point does each projector pixel light up?* | so the renderer can put a stimulus exactly under a fly |
| *How much must each projector pixel be dimmed so the light is even?* (the flat-field) | so a drive level gives the same light everywhere |

This page explains how. The operator procedure is in [Calibration wizard](../user-guide/calibration-wizard.md).

!!! tech "Under the hood — at a glance"
    - **Source:** `scripts/calibrate.py`, `scripts/calibrations.py`, `scripts/compatibility/import_legacy_calibration.py`
    - **Config sections:** `rig:`, `camera:`, `display:` (`refresh_hz`), `hardware:` — see [Configuration keys](../reference/configuration.md)
    - The sections below give the algorithms, parameters, failure modes and measured numbers.

Source: `src/flyclopszero/calibration/` (`model.py`, `procedure.py`, `rig.py`, `legacy_method.py`,
`uniformity.py`, `gui.py`, `store.py`), `scripts/calibrate.py`, `scripts/calibrations.py`. API: [calibration](../reference/api/calibration.md).

## Coordinate frames

The rig uses three kinds of position: camera pixels, arena millimetres and projector pixels. Experiments only ever use millimetres; the calibration is the one place that converts between them.

A drawn version of these frames with this rig's numbers (sensor, ROI, arena mm, projector px and `proj_to_cam`) is in
[Hardware → Projector](../hardware/projector.md#specifications) (`docs/assets/hardware/schematics/coordinate_frames.svg`).

| Frame | Units | Origin / axes | Used by |
|---|---|---|---|
| Camera px | px of the 2048² ROI | OpenCV pixel centres (pixel *i* centred at *i*), x right, y down | tracker, calibration |
| Arena mm | mm | arena (machined rim) centre, axes parallel to the camera | experiments |
| Projector px | px, 1280 × 800 | top-left, x right, y down | renderer output |

Only `Calibration` converts between them (project rule: experiments never see px).

\[
\mathbf{x}_{\mathrm{mm}} = (\mathbf{p}_{\mathrm{cam}} - \mathbf{c}_{\mathrm{arena}})\cdot s,
\qquad s = \frac{R_{\mathrm{mm}}}{R_{\mathrm{px}}} = \mathtt{mm\_per\_px}
\]

with \(R_{\mathrm{mm}}\) = `arena_radius_mm` (75 mm: `CalibrationEngine(arena_mm=75.0)`, editable on the
Arena edges page; not a config key) and \(R_{\mathrm{px}}\),
\(\mathbf{c}_{\mathrm{arena}}\) = the **machined rim** circle in camera px. Real rig 2026-11-30:
\(R_{\mathrm{px}}\) = 968.1, \(s\) = 0.07747 mm/px.

## The `Calibration` object

What a loaded calibration file holds in memory during a run. Every stage that needs geometry (tracker, experiment, renderer) reads the same object.

`calibration/model.py`, a dataclass:

| Field | Meaning |
|---|---|
| `camera_size`, `projector_size` | (w, h) |
| `arena_center_px`, `arena_radius_px`, `arena_radius_mm` | machined rim: scale, centre, tracking area |
| `coating_center_px`, `coating_radius_px` | coating edge; `None` in older files |
| `proj_to_cam` | (800, 1280, 2) float32 backward map, −1 = invalid |
| `camera_offset` | sensor ROI offset the calibration was made with |
| `flatfield_gain`, `flatfield_response` | flat-field, table model (`flatfield_mode == "lut"`) |
| `flatfield`, `flatfield_gamma` | old power-law flat-field (`"powerlaw"`) |
| `source`, `sha1`, `method` | file path, SHA-1 of the file, map method (`dense`, `legacy-distortion`, …) |

Properties and methods:

- `mm_per_px`, `px_per_mm`, `px_to_mm()`, `mm_to_px()`;
- `mask_center_px` / `mask_radius_px`: the **coating** circle, falling back to the arena circle for old
  files. The renderer's stimulus mask (`use_mask`, `mask_center_px`, `mask_radius_px` in the warp shader),
  the run-time arena check, `check_arena.py` and `--verify` all use it;
- `flatfield_mode`: `"lut"`, `"powerlaw"` or `None`;
- `check_camera_roi(cam_cfg)`: raises `ValueError` if `camera.width/height` differ from `camera_size`
  or `camera.offset_x/offset_y` from `camera_offset`
  (`camera ROI offset (…) != calibration offset (…); for a calibration in the store the ROI comes from it (check --set camera.offset_*); for a file outside the store fix config.yaml camera.offset_x/offset_y; or recalibrate`);
- `scaled(factor)`: the same calibration for camera frames downscaled by `factor` (e.g. 2 → 1024²);
- `summary()`: dict for `session.json`, including `valid_projector_fraction`.

Loading: `load_calibration(path, method=None)` reads the native format (dataset `proj_to_cam`) or a
legacy FlyProjection `calib.h5` (`H_refined_mapx/y` + `H_projector_distortion_corrected_<method>_map*`,
composed with `compose_maps`). `load_run_calibration(cfg)` is what every stage process calls: it refuses
a file whose SHA-1 differs from `cfg["_calibration_sha1"]` (the supervisor's). Since 2026-11-30
`cfg["rig"]["calibration"]` points at the session's own copy (`<session>/calibration.h5`, made by
`prepare_run`), so activating another calibration while a run starts no longer affects it.

### The backward map `proj_to_cam`

A lookup table that tells each projector pixel which point of the arena (as the camera sees it) it lights. It is what puts a stimulus exactly where the experiment asked for it.

For every projector pixel \(q\), the camera coordinate whose content it must show. The renderer draws
the scene in camera space and samples it through this map (see [Renderer](renderer.md)). For the
`dense` method:

\[
C(q) = H_{\mathrm{refined}}^{-1}\big(q + f(q)\big)
\]

where \(H_{\mathrm{refined}}\) is the chessboard homography (camera → projector) and \(f\) the
thin-plate-spline residual field fitted to the dense dots (below). Pixels whose \(C(q)\) falls outside
the camera image hold −1. Legacy's two-stage `remap(remap(img, H_refined_map), correction_map)` is the
same composition, computed once at load (`compose_maps`) instead of per frame.

### Renderer pixel convention

A half-pixel bookkeeping rule between the calibration and the renderer. Getting it wrong shifts every stimulus by a fraction of a pixel, so it is fixed by a test.

Scene vertices go to the MSAA canvas at \((\mathbf{p} + 0.5)\,k\) (canvas scale \(k\)) and the warp shader
samples the canvas at \((C(q) + 0.5)/W\), because `proj_to_cam` holds OpenCV pixel-centre coordinates and
the canvas uses edge coordinates. Before 2026-11-27 the +0.5 was missing on one side, shifting every
stimulus by −0.5/\(k\) camera px (−1 px in x and y at `canvas_scale` 0.5).
`tests/test_core.py::test_gl_renderer_matches_cpu_reference` guards it.

## The two arena circles

A to-scale top view of both circles on the camera sensor and ROI is in [Hardware → Arena](../hardware/arena.md#the-two-arena-circles);
the physical arena (a 2.5 mm deep dish, Ø 150 mm at the rim, in the CAD) is described there too.

!!! user "In plain words"
    The arena has a machined edge (75 mm, marked with dots) and a sprayed coating that ends ~2.4 mm
    inside it. The machined edge sets the millimetre scale; the coating edge is where stimuli are
    allowed and what the IR camera sees as "the edge".

![Machined rim and coating edge](../assets/figures/arena_two_circles.png){ width="689" loading=lazy }
![Real rim and coating circles](../assets/real/real_arena_two_circles.png){ loading=lazy }

*Real rig, 2026-11-30: rim fit through 10 marker points (cyan) r 968.1 px; coating edge r 937.1 px (72.6 mm), centres 0.19 mm apart.* ([open full size](../assets/real/real_arena_two_circles.png))

| | machined rim | coating edge |
|---|---|---|
| file attrs | `arena_center_px`, `arena_radius_px` (= `camera_arena_*`) | `coating_center_px`, `coating_radius_px` |
| measured by | `capture_rim_image` (projector white, backlight off) + `find_rim_marks` + `set_machined_edge` | `ir_coating_edge` (IR backlight, max of 12 frames) |
| defines | `arena_radius_mm`, mm origin, tracking area | stimulus mask, arena check, pattern placement in registration/verification, uniformity region |
| real rig 2026-11-30 | r 968.1 px, 10 marks, fit RMS 0.232 mm | r 937.1 px = 72.60 mm, centre 0.19 mm off |

Using the IR edge as 75 mm gives a ~3 % scale error (75 / 72.6; the 2026-11-27 calibration `_184613` had 3.3 %;
legacy's clicked circle was r 940, close to the IR edge). `arena_definition` records which circle the
arena is: `machined rim (marker lines)` or `coating edge (machined rim not measured)`.

**Edge detection** (`legacy_method.detect_arena_edge`): Gaussian blur σ = 4, 720 radial rays, strongest
radial gradient of the requested polarity per ray (+1 dark→bright outward for IR; −1 for the projector-lit
coating), the weakest 30 % rejected, RANSAC circle (500 trials, 3 px inliers), re-centred once. With
`r_expect` it searches only ± `window_px` around a known radius, so the outer edge of the clear band (~31 px
further out on this rig) cannot capture the fit. `ir_coating_edge` also fits an ellipse and warns below an
axis ratio of 0.995 (camera tilt), and `capture_rim_image` re-detects the coating edge in the
projector-lit image and logs the shift between filter configurations (warning above 0.1 mm).

**Rim marks** (`find_rim_marks`): in the annulus −12…+80 px around the coating edge, background = per-radius
median × a smooth per-angle gain (36 bins, circular smoothing; corrects the off-axis fall-off), "dark" =
background − image above max(15, 12 % of the background), morphological closing (35 px) to merge dot
fragments, darkness-weighted centroids, components with weight < 600 dropped, points > 1.2 mm off the
best-fit circle dropped one at a time. `set_machined_edge` requires ≥ 4 points with no angular gap > 200°
and fits an algebraic least-squares circle (`fit_circle`, as legacy `skg.nsphere_fit`).

## Pipeline

The order in which the wizard measures things, with the step numbers shown in the wizard. Each step builds on the previous one; re-running registration or the map fit discards earlier verification results, so a calibration is never saved next to checks made on older data.

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}}}%%
flowchart TD
    A["2 · full_sensor, estimate_experiment_exposure<br/>apply_roi → ROI + provisional circle"] --> B["4 · auto_exposure<br/>(calibration exposure, whole frames)"]
    B --> C["6 · ir_coating_edge + capture_rim_image<br/>find_rim_marks → set_machined_edge"]
    C --> D["7 · register()<br/>wait_for_cool_projector"]
    D --> E["bootstrap_projector_circle<br/>(AprilTag → H0, coating edge → projector circle)"]
    E --> F["run_chessboard → H_refined"]
    F --> G["run_dense_dots → ~650 measured dots<br/>(edge-coverage gate)"]
    G --> H["8 · build_maps → fit_dense (TPS, 5-fold CV)<br/>map 'dense'"]
    H --> I["verify (centred chessboard)<br/>verify_all: held-out, radial, multiboard"]
    I --> J["adopt_derived_projector_circle"]
    J --> K["9 · measure_uniformity → verify_uniformity → refine_uniformity"]
    K --> L["10 · save() → calibration store<br/>(new entry, active or candidate)"]
```

`CalibrationEngine` (`procedure.py`) holds all state, so steps can be revisited; the GUI
(`gui.py`, one `Page` subclass per step, heavy work in a `Worker` QThread behind `BusyOverlay`), the old CLI
and the tests drive the same engine. `register()` and `build_maps()` call `_invalidate_maps()` so a
verification result can never sit next to data it was not computed from.

### Rigs

The wizard can run against the real rig or against a simulated one (`calibrate.py --simulate`). The simulated rig lets you practise and lets the tests check the whole procedure without hardware.

`rig.py` defines the interface `show(img)`, `latest()`, `capture(settle, n)`, `set_exposure(us)`,
`set_backlight(on)`, plus ROI methods.

- **`RealRig`**: Basler camera in free-run with a background grab thread (ring of the last 64 frames),
  projector via an injected display callback (the GUI's full-screen `ProjectorWindow`), backlight via the
  Kasa plug (`hardware.ir_backlight`; state cached, 0.3 s settle after switching).
  `capture()` returns the mean of `n` frames **exposed entirely after** the last image or exposure change
  + `settle`: it requires frames arriving after `t_change + settle + (longest exposure that may have been
  in flight + this exposure) + 30 ms`. Before this fix an in-flight 0.5 s exposure leaked into the next
  field (`tests/test_calibration.py::test_real_rig_capture_skips_frames_in_flight`).
- **`SimulatedRig`**: 2472 × 2064 sensor with the arena off-centre, a homography + radial distortion
  (\(k = 6\cdot10^{-7}\)) to a 1280 × 800 projector, off-axis fall-off per channel, the **real projector's
  measured response** (`response_model="rig"`, `RIG_LEVELS`/`RIG_LIGHT` from 2026-11-28; `"power"` for
  \(d^\gamma\)), per-channel camera sensitivity, polariser-angle-dependent glare
  (\(\propto \sin^2\theta\)), camera/projector defocus, surface texture, a machined rim 17 px outside the
  coating with six marker dots, a fly-sized focus object, 8-bit integer noise, optional `nonsep` and
  `stray`. No heat (`cooldown_s` = 0). Noise-free renders are cached per state.

## Two exposures

The camera uses one exposure time for experiments (IR backlight, flies) and a different one for measuring the projector. Both are stored in the calibration, so you never set them by hand.

| | experiment exposure | calibration exposure |
|---|---|---|
| set on | step 2 (`estimate_experiment_exposure`) | step 4 (`auto_exposure`) |
| scene | IR backlight, camera IR filter | projected white, polarisers, backlight off |
| target | median of the lit 80 % = `camera.ir_target_level` (143) | median lit level 180, predicted median after snapping ≤ 225 |
| limit | ≤ `camera.max_exposure_us` (9200 µs, keeps ~108 fps) | **whole number of projector frames** |
| used for | position, ROI, camera focus, IR edge, finish page; written to `camera.exposure_us` | every projector measurement (`projector_mode()`) |
| stored | attr `experiment_exposure_us` | attr `calibration_exposure_us` (reused by `--verify`) |
| real rig 2026-11-30 | 8091 µs | 16 720 µs (1 frame) |

**Why whole frames.** The camera free-runs and is not synchronised to the projector. An exposure of
\(T\) integrates the projector's output over a window whose phase relative to the 59.81 Hz refresh
(\(T_f\) = 16.72 ms) drifts from frame to frame. If \(T = nT_f\) every exposure integrates exactly \(n\)
refreshes whatever the phase, so there is no beat flicker and temporal dithering averages out; otherwise
the captured brightness oscillates at the beat frequency. `frame_locked()` / `auto_exposure` round to
\(n = \mathrm{round}(T/T_f) \ge 1\), reducing \(n\) while the predicted median exceeds 225. If even one
frame would saturate (predicted > 240) it keeps the free exposure and warns (real rig 2026-11-30:
`one projector frame (16720 us) over-exposes (predicted median 450); using 6428 us` before the polariser
was rotated). Uniformity captures go further (see [Illumination uniformity](uniformity.md#measurement)).

## ROI guard

The ROI (the part of the camera sensor that is read out) must stay the same from calibration to experiment. The wizard refuses to measure or save with a different ROI and tells you to go back to step 2.

`apply_roi` stores the chosen ROI in `report["roi"]` and in `cam_cfg`. `CameraPositionPage.leave()` calls
`restore_roi()` on every exit. `require_roi(what)` is called by `ir_coating_edge`, `capture_rim_image`,
`detect_*`, `run_apriltag`, `run_dense_dots` and `save`; it raises
`camera ROI is WxH+X+Y but the calibration ROI is …: <what> needs the calibration ROI (go back to step 2 and press 'Set ROI on arena')`.
`save()` also rejects an arena centre farther than 0.25 × image size from the image centre.

## Projector heat and the cool-state wait

A projector that has shown bright images warms up and its picture moves slightly. Before registration the wizard therefore shows black for up to 4 minutes, so the geometry is measured in the same cool state experiments run in.

Bright full fields grow the projected image ~0.08 mm at the rim within 30 s and shift it ~0.1 mm over
~3 min (real rig, 2026-11-27); black, blue and ≤ 50 % grey stay within ~0.01 mm of the cool state, which
is what experiments use. The engine wraps `rig.show` and records the time of the last image with mean
drive ≥ `bright_threshold` (0.6). `wait_for_cool_projector()` (start of `register()`) shows black until
`cooldown_s` (240 s) has passed since then, reporting a countdown to the busy dialog and the log; the wait
is stored as `report["cooldown_waited_s"]` (real rig 2026-11-30: 226 s).
`tests/test_calibration.py::test_registration_waits_for_cool_projector`.

## Registration

Registration finds out which projector pixel lands where in the arena, from coarse (one AprilTag) to fine (about 650 small dots).

### AprilTag → H₀ and the projector arena

A first, rough match between projector and camera from one projected AprilTag marker, used to place the finer patterns.

`tag_image()` places `assets/apriltag.png` inscribed in the current projector circle;
`run_apriltag()` detects it in the camera (CLAHE + Otsu `preprocess`, `apriltag.Detector`, exactly one
detection, up to 10 attempts) and fits the camera→projector homography \(H_0\) from its four corners.
`bootstrap_projector_circle()` (every registration unless the operator set the circle on the
`--manual-arena` page) starts from a centred circle of radius 0.3 × min(projector size), runs the tag,
maps 120 points of the **coating** circle through \(H_0\) and fits the projector circle. It sets
`marker_frac` = 0.92 so the optional legacy markers stay on the dish.

After the maps exist, `adopt_derived_projector_circle()` replaces it with the coating circle mapped
through the chosen map (nearest valid projector pixel via a KD-tree on `proj_to_cam`, 180 points, circle
fit), only if that map's centred-chessboard RMS ≤ 0.5 mm. The machined rim is mapped too and stored as
`report["projector_rim_circle"]`. `projector_circle_from_camera()` is also used by `save_edges`.

### Chessboard → `H_refined`

A projected chessboard refines the rough match to a single straight-line (homography) mapping for the whole arena.

`chessboard_image()` (legacy): a 20 × 20 board inscribed in the projector circle with a white border
×1.2. The camera image is warped into projector space with \(H_0\), the board found there
(`find_chessboard`, 19 × 19 inner corners), its corner order aligned to the drawn board
(`align_corner_order`, the board is symmetric), mapped back to camera px, and \(H_{\mathrm{refined}}\) fitted by
least squares (`--ransac` in the old CLI). The fit RMS is logged in projector px (real rig 0.35 px).
\(H_{\mathrm{refined}}\) is only used to **predict** dot positions and as the base of the map.

### Dense dots

Hundreds of small dots spread over the arena measure where the projector's picture bends away from the straight-line mapping (lens distortion). The wizard refuses to build a map if dots are missing near the edge.

`dense_dot_targets(spacing_mm=5)`: the coating centre plus concentric rings every 5 mm, ~5 mm between
neighbours on each ring, alternate rings rotated half a step, out to the coating radius − 2.5 mm. They
are placed in camera space, mapped into the projector with \(H_{\mathrm{refined}}\) and drawn as
anti-aliased 3 px discs (sub-pixel, 4-bit fixed point). One dark and one lit capture (4 frames each),
difference blurred σ = 1. Each dot is located by an iterated (3×) intensity-weighted centroid
(weights = patch − 0.3 × max) in a ± 1.25 mm window, accepted within 1.5 mm of its prediction.

Detection **grows outward**: after each pass a thin-plate-spline RBF (smoothing = number of found dots)
of the prediction errors corrects the predictions of the remaining dots (the homography alone drifts by
more than 1 mm near the edge); up to 6 passes. Real rig and simulator: 661/661.

**Edge-coverage gate.** Beyond the outermost dots the spline extrapolates (losing the outer 10 mm costs
~0.15 mm at the rim). Among dots within 4 mm of the coating edge, any angular gap wider than
`max_edge_gap_deg` (10°) raises
`dense dots missing near the coating edge (beyond … mm): gaps [start, width] deg …` and **no map is
built** from that registration. Fewer than 80 % found logs a warning.

<figure markdown="span">
  ![Real dense dots](../assets/real/real_dense_dots.png){ loading=lazy width="900" }
  <figcaption markdown="span">Real dense registration (2026-11-30): `dense_camera_dots` on a real IR frame and `dense_projector_dots` in projector px ([open full size](../assets/real/real_dense_dots.png)).</figcaption>
</figure>

<figure markdown="span">
  ![Real proj_to_cam](../assets/real/real_projector_grid_in_camera.png){ loading=lazy width="600" }
  <figcaption>The real <code>proj_to_cam</code> map: projector rows/columns every 40 px, drawn in camera space.</figcaption>
</figure>

### TPS map with cross-validated smoothing

A smooth correction surface is fitted through the measured dots. Part of the dots is held back to test it, so the reported error is an honest estimate of how far a stimulus can be off.

`fit_dense()`: residuals \(r_i = H_{\mathrm{refined}}(\mathbf{c}_i) - \mathbf{q}_i\) (where the dot actually
landed vs where it was drawn, projector px). For each smoothing in
\(\{0, 0.3, 1, 3, 10, 30, 100, 300, 1000\}\) a 5-fold cross-validation (seeded folds) fits
`RBFInterpolator(kernel="thin_plate_spline")` on 4/5 of the dots and measures, in **camera mm**, the error
of the held-out fifth. The smoothing with the lowest CV RMS wins. Dots whose held-out residual exceeds
max(median + 5 robust σ, 0.05 mm) are rejected once (`report["dense_outliers"]`; a mis-centred dot from
glare, dust or a fly) and the fit repeated. The final spline is evaluated on a 4 px projector grid,
bilinearly upsampled, and composed with \(H_{\mathrm{refined}}^{-1}\) (`build_proj_to_cam(method="field")`).

Real rig 2026-11-30: 4 outliers rejected (up to 0.079 mm), smoothing 300, CV error 0.016 mm. TPS solves
run with BLAS capped at `TPS_BLAS_THREADS` = 4 (`threadpoolctl`): on a loaded machine OpenBLAS's default
16 threads oversubscribe (12.8 vs 3.7 ms per solve; measured 2026-11-30).

### Legacy method (comparison and parity)

The old FlyProjection calibration method, kept so results can be compared with the old rig. New calibrations use the dense method above, which is more accurate.

`legacy_method.py` reproduces FlyProjection's `rig_configuration.py` (markers < 0.01 px, map median
0.06 px vs the stored legacy results; `test_reproduces_legacy_calibration`):

1. 18 detail markers (`detail` = 6: 3 rings × 6 angles, no centre) on the projector circle, detected in
   the camera (`detect_markers_auto`: progressive ring-by-ring homography matching + Hungarian
   assignment + weighted centroids) or clicked (old CLI).
2. Each ring fitted with a Halir–Flusser ellipse and subdivided 10× along the ellipse parameter → 198 points.
3. `distortion` map: `griddata` (cubic) from drawn to observed interpolated markers; `homography` map:
   \(H_{\mathrm{pdc}}\) = homography(observed, drawn).

Built by `build_maps(legacy=True)` (wizard checkbox) or when no dense dots exist; dense is always the
calibration when it exists. On the simulated rig vs true geometry: dense 0.016 mm RMS (0.024 mm in the outer
10 %), legacy distortion 0.37 / 0.48 mm; on the real rig the legacy maps are 2–4× less accurate and cover
only ~30 % of projector pixels.

## Verification suite

After fitting, the wizard projects new patterns it did not use for fitting and measures where they land. These numbers decide whether a calibration passes.

All patterns are drawn **in camera space** and shown through the map with `warp_to_projector`
(`cv2.remap`, the renderer's path), captured dark-subtracted, so the check measures exactly what a
stimulus experiences. `verify_all()` returns `pass` = held-out **and** radial.

| Check | Pass | Simulator floor (true map error 0.012 mm) |
|---|---|---|
| **Held-out lattice** (`heldout_check`) | RMS ≤ 0.1 mm, p95 ≤ 0.2 mm, missing + (> 0.3 mm) ≤ max(1, 1 %) of targets | 0.023 mm, tracks the true error centre to edge |
| **Radial grid** (`radial_grid_check`) | overall RMS ≤ 0.15 mm, p95 ≤ 0.3 mm, edge ring \|mean\| ≤ 0.15 mm with ≥ 30 samples | 0.036 mm |
| **Multi-scale chessboards** (`multiboard_check`) | advisory: RMS ≤ 0.15 mm, worst per-board median ≤ 0.3 mm, ≥ 18 boards | 0.059 mm |
| **Centred chessboard** (`verify` (`camera_space_chessboard`)) | `--verify`: RMS ≤ 0.15 mm, max ≤ 0.3 mm | 0.065 mm |

Patterns:

- **Held-out lattice:** dots of radius 0.6 mm, rings every 5 mm offset by half a spacing, angular phase chosen farthest from the fitted dots, only targets ≥ 1.5 mm from every fitted dot, out to the coating edge − 1 mm − dot radius.
- **Radial grid:** rings every 5 mm about the arena centre, a ring 1 mm inside the coating edge (measured: an outward error on the edge itself would leave the coating and vanish), the machined rim (drawn, not measured), spokes every 30°.
- **Multi-scale chessboards:** 19 anti-aliased boards: centre 6 × 6 at 5 mm, 6 at 42 mm (3 mm squares), 12 at edge − 9.5 mm (2 mm squares), each detected in its own crop.
- **Centred chessboard:** 12 × 12 AA board inscribed in 0.9 × the arena circle.

Details:

- **Held-out decomposition.** A similarity fit (shift, scale, rotation about the coating centre) of the
  error vectors, plus the remainder: projector drift (heat, focus) shows up as shift/scale/rotation, a
  bad map as a large remainder. Scale and rotation are reported at a 72 mm radius. Also `rms_by_radius_mm`
  (10 mm bands), `worst_at_mm`, `over_max_at_mm`.
- **Radial.** Ring errors along rays every 2° (rays within 4° of a spoke skipped; windows never reach a
  neighbouring drawn ring), spoke tangential errors on circles between the rings; ~2000 samples.
  Also captures the IR-backlit arena for the legacy-tester-style overlay (`radial_grid_image`).
- **Why the AA board.** The legacy integer-drawn chessboard biased corners by up to ~1.5 px, a ~0.15 mm
  floor, so it could not rank maps. `aa_chessboard` rasterises at 8× with exact float corners.
  Small 2 mm boards pick up a few 0.1 mm of defocus bias in corner detection, which is why multiboard
  only warns (`WARNING multi-scale chessboards outside tolerance (map passed): check projector focus`).
- **Stability test.** `stability_test(duration_s, interval_s=30, load)` repeats `heldout_check` with the
  map fixed, showing `load` (`white`, `dark`, `white25`, `blue50`, … or a sequence) in between; rows to
  `stability_<stamp>.csv` in the calibration store's `logs/` (`calibrations/logs/` without a store).

`--verify` (`VERIFY_PAGES`) reuses these on the active calibration (`load_for_verification` sets
`maps = {"active": proj_to_cam}`, the coating circle from `mask_*`, the stored calibration exposure) plus
`check_roi`, `check_arena` (IR max of 10 frames vs `mask_*`, ±1 mm) and `check_uniformity`. The report
treats `multiboard` as advisory (`pass: null`, `advisory_pass`). **Save report** finds the checked
calibration in the store by SHA-1 (`find_sha1`), writes `<store>/<id>/verify/verify_<time>.json` and calls
`CalibrationStore.add_verification` (time from the file name, `overall_pass`, pass per check, the uniformity
message); the report also carries `calibration_id`. A file outside the store: `calibrations/verification/`;
simulated: a temp folder. See [Verifying a calibration](../user-guide/verify-calibration.md).

## File format

What is inside a `calibration.h5` file. Useful when you need to check a value by hand or load a calibration in your own analysis.

HDF5, written by `save_calibration` + `CalibrationEngine.save`. Listing of a file saved by the wizard
(the real active calibration, 2026-11-30; a simulated one has the same layout with `simulated = True`):

| Dataset | Shape, dtype | Content |
|---|---|---|
| `proj_to_cam` | (800, 1280, 2) float32, gzip | **the** map used at run time |
| `proj_to_cam_<method>` | same | every map built (`dense`; `distortion`, `homography` with the legacy checkbox) |
| `dense_projector_dots`, `dense_camera_dots` | (N, 2) float64 | dots used in the fit (657 after 4 outliers) |
| `machined_edge_points` | (n, 2) | rim marks used for the fit |
| `flatfield_gain` | (800, 1280, 3) float32, gzip | linear-light gain |
| `flatfield_response` | (3, 256) float32 | response table per channel |
| `uniformity_profile` | (800, 1280, 3) float32 | measured full-drive brightness (median 1) |
| `uniformity_glare_mask` | (800, 1280) uint8 | glare region excluded |
| `camera_markers`, `projector_markers`, `interpolated_*`, `observed_markers` | | legacy markers (only if that comparison ran, or imported) |

| Attribute | Example (real) |
|---|---|
| `camera_size`, `arena_center_px`, `arena_radius_px`, `arena_radius_mm`, `method` | [2048 2048], [1019.75 1024.73], 968.10, 75.0, `dense` |
| `coating_center_px`, `coating_radius_px` | [1022.13 1024.43], 937.08 |
| `camera_offset_x`, `camera_offset_y` | 260, 8 |
| `experiment_exposure_us`, `calibration_exposure_us`, `projector_frame_us` | 8090.6, 16719.6, 16719.6 |
| `projector_arena_center`, `projector_arena_radius` | [528.7 404.0], 344.6 |
| `camera_arena_center`, `camera_arena_radius` | = arena circle (names used by `--previous` / `--reuse-from`) |
| `arena_definition` | `machined rim (marker lines)` |
| `H0_apriltag`, `H_refined` (`H_projector_distortion_corrected` with legacy maps) | 3 × 3 |
| `detail`, `chessboard_squares` | 6, 20 |
| `created`, `simulated`, `notes` | `20261130_111311`, False, … |
| `quality`, `verification`, `report` | Python-literal strings: focus/exposure records, per-map checks, full report (ROI, edges, dense fit, suite) |
| `uniformity_*` | `before`, `after`, `response`, `levels`, `method`, `verification`, `per_level`, `gradient`, `separability` (`refine` in `--uniformity` copies) |
| `source_file`, `flatfield_note` / `edges_update` | on partial-update copies |

```python title="Inspect a calibration"
import h5py
from flyclopszero.calibration.model import load_calibration

from flyclopszero.calibration.store import CalibrationStore

st = CalibrationStore("/mnt/sda1/FlyCLOPS-rig/calibrations")
cal = load_calibration(st.path("20261130-115414-ff"))   # or st.path() for the active one
print(cal.summary())               # method, mm_per_px, ROI offset, flat-field mode, ...
with h5py.File(cal.source) as f:
    print(f.attrs["arena_definition"], f.attrs["calibration_exposure_us"])
```

Partial updates: `save_edges` (copy + new arena/coating circles, re-derived projector circle,
`edges_update`; activation refused if the ROI differs or the coating edge moved > 1 mm) and
`save_uniformity` (copy + new flat-field datasets and `uniformity_*` attrs; requires a verified result).
Both copy with `shutil.copyfile` (a stored source is read-only) and store the copy as a new entry
(`edges` / `ff`) whose parent is found by the source's SHA-1.
Legacy import: `scripts/compatibility/import_legacy_calibration.py` (see
[Verifying a calibration](../user-guide/verify-calibration.md#importing-a-legacy-calibration)).

## Calibration store { #calibration-store }

<a id="saving-activation-and-storage"></a>

!!! user "In plain words"
    Every calibration ever saved on this rig is kept in one folder outside the code,
    `/mnt/sda1/FlyCLOPS-rig/calibrations/`, with a list (`registry.json`) that says which one is in use
    (*active*), which ones were replaced, and which ones are bad.

- A stored calibration is never changed: re-measuring the edges or the brightness correction makes a **new**
  entry that remembers its parent.
- Switching calibrations never edits `config.yaml`, and every run keeps its own copy.

Calibrations are rig state, not code: since 2026-11-30 they live in the **calibration store**
(`calibration/store.py`, `CalibrationStore`), `<rig.state_dir>/calibrations/` =
`/mnt/sda1/FlyCLOPS-rig/calibrations/`. Operator view: [Managing calibrations](../user-guide/calibrations.md);
registry fields: [Data files → Calibration store](../reference/data-files.md#calibration-store);
command line: [`calibrations.py`](../reference/cli.md#calibrationspy).

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}}}%%
stateDiagram-v2
    direction TB
    [*] --> candidate: save
    [*] --> active: save + activate
    candidate --> active: activate()
    active --> superseded: other activated
    superseded --> active: activate()
    candidate --> rejected: set_status()
    superseded --> rejected: set_status()
    rejected --> candidate: set_status()
    candidate --> superseded: set_status()
    superseded --> candidate: set_status()
```

- **save**: `add()` / wizard Save without Activate.
- **save + activate**: `add(status="active")` / wizard Save with Activate.
- **other activated**: another entry was activated.

Exactly one entry is `active` (`registry["active"]`). `set_status` cannot touch the active entry
(`… is active; activate another calibration first`) and cannot set `active` (use `activate`);
`activate` refuses a `rejected` entry (`… is rejected; set it to candidate first`). Nothing is ever
deleted; every transition is appended to the entry's `history`.

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}}}%%
flowchart LR
    F["20261130-111311-full<br/>(wizard: geometry)"] --> A["20261130-113202-ff<br/>(--uniformity)"]
    F --> B["20261130-115414-ff<br/>(--uniformity, active)"]
```

Lineage example from the real store: both flat-field updates are new entries whose `parent` is the
geometry run; the parent file itself is unchanged.

- **Layout.** `registry.json` (`{"active": id, "entries": {id: entry}}`, written atomically via a temp
  file + `os.replace`), one folder per id with `calibration.h5` (chmod read-only), `wizard.log`, `verify/`;
  `logs/` (all wizard and stability logs, `logs_dir()`), `_attic/` (migration leftovers), `.incoming/`
  (staging).
- **Ids** `<YYYYMMDD-HHMMSS>-<kind>`, kinds `full`, `edges`, `ff`, `converted`, `imported`. `get()` accepts a
  unique prefix; `resolve(ref)` accepts `active`/`None`, an id or prefix, an existing file path, or an old
  `calibrations/<name>.h5` path whose file moved into the store (matched on `source_name`).
- **`add(h5, kind, parent, notes, log, status, move)`** summarises the file's attributes (`summarize`: ROI
  offset, camera size, both exposures, method, flat-field mode, radii, `simulated`), refuses simulated
  files and files already stored (same SHA-1), copies or moves the file in, makes it read-only, copies
  the log as `wizard.log` and records `sha1`, `source_name`, git `commit` and a `history` event.
- **Statuses** `active` (exactly one; `_activate` supersedes the previous), `candidate`, `superseded`,
  `rejected`. `set_status` refuses the active entry; `activate` refuses a rejected one.
- **Saving from the wizard.** `CalibrationEngine._out_path` writes to `--out`, else to the store's
  `.incoming/`, or for the simulated rig to `/tmp/flyclops-calibrations-sim/` (never stored).
  `_store_result` then calls `store.add(..., status="active" if activate else "candidate", move=staged)`
  and logs `stored as <id> (ACTIVE: experiments use it now)`. `save(activate=True)` is refused unless the
  suite passed or `force_activate`; it logs
  `camera ROI …, experiment exposure … us: stored with the calibration (runs take them from it)`.
  Without a store the file stays where it was written (`WARNING: no calibration store (rig.state_dir): saved, NOT activated`).
- **No `config.yaml` edits.** `config.yaml` says `rig.calibration: active`. `load_rig_config` →
  `apply_to_config(cfg)` resolves it to the file path, sets `rig.calibration_id`, and overwrites
  `camera.offset_x/offset_y`, `camera.width/height` and `camera.exposure_us` with the values the
  calibration records (the registry entry for a stored one, `summarize(file)` for a file outside the
  store); `config.yaml`'s values remain only for files that do not record them. `apply_overrides` resolves
  a `--set rig.calibration=<id|file>` the same way first, then applies the other `--set` overrides, so
  they still win. `resolve_calibration(ref)` gives the file for an id, original file name or path (used
  by `legacy_parity`). No store at
  `rig.state_dir` → `rig.calibration_error`, and `prepare_run` raises
  `calibration: no calibration store at '…' (rig.state_dir)`.
- **Session copy.** `prepare_run` copies the file to `<session>/calibration.h5`, checks the SHA-1, sets
  `rig.calibration_original` (the store path) and points `rig.calibration` at the copy; `session.json`
  `calibration` gains `id` and `original`.
- **Other writers.** `convert_flatfield.py` (new `converted` entry, parent = source), `run_calibration.py`
  (`full`, candidate or `--activate`), `calibrations.py add` (any kind). `calibrations.py migrate` moved the
  repo's `calibrations/*.h5` into the store on 2026-11-30 (12 files); the repo folder now holds only a
  README.
- **Simulated sessions** (`--simulate`, `--autotest`, including `--verify` / `--edges` / `--uniformity`
  rehearsals) never touch the store or the repository: logs go to `/tmp/flyclops-calibration-logs/`,
  `save`, `save_edges` and `save_uniformity` write to `/tmp/flyclops-calibrations-sim/` (or `--out`) and never
  activate (`simulated rig: saved, never activated`), and the Activate boxes of the three save pages are
  disabled. `test_gui_autotest` asserts that nothing new appears in the repository's `calibrations/`.
- **Run console.** `calibration_status(repo_root, ref=None)` gives the setup page's Calibration line (`ref`:
  the console's `--set rig.calibration=<id|file>`, shown with ` · --set override (<status>, not the active one)`
  when it is not the active one): `good` (last
  verification passed within `VERIFY_MAX_AGE_DAYS` = 14), `warn` (never verified, due, or a file outside
  the store), `bad` (last verification failed, `rejected`, or `calibration_error`).

## Real-rig calibrations

The calibrations made on this rig and their measured quality, for comparison when you make a new one.

**Active at the time of writing:** `20261130-115414-ff` (was `calibration_20261130_111311_ff_20261130_115414.h5`),
the flat-field-only update (`--uniformity`, 11:54) of the full wizard run `20261130-111311-full`. The
geometry below is that run's (wizard log `calibration_20261130_105147.log`); the 11:36 `--verify` row
checked the earlier uniformity update `20261130-113202-ff` (same geometry). The active entry was verified
at 14:00 (uniformity FAIL: blue gradient 1.63 % > 1.5 %) and 14:42 (PASS, with blue's gradient limit
relaxed to 2 %, `TOL_GRADIENT_CV_CHANNEL`). Its flat-field: corrected CV ≤ 0.54 % at every level and colour;
gradients red 0.96 %, green 0.94 %, blue 1.62 % (over the 1.5 % limit, accepted by the operator for now);
stray light 2.4–2.8 %.

| Quantity | Value |
|---|---|
| ROI, experiment exposure, calibration exposure | (260, 8); 8091 µs (median 144, target 143); 16 720 µs (1 frame) |
| Machined rim | 10 marks, r 968.1 px (0.07747 mm/px), fit RMS 0.232 mm |
| Coating edge | r 937.1 px = 72.60 mm, centre 0.19 mm from the rim's; projector-lit vs IR shift 0.025 mm |
| Cooling wait | 226 s |
| Registration | H_refined RMS 0.35 projector px; dense 661/661 dots out to 70.3 mm |
| Dense map | 4 outliers, smoothing 300, CV error 0.016 mm |
| Centred chessboard | RMS 0.056 mm, max 0.134 mm |
| Held-out lattice | 708/708, RMS 0.022 mm, p95 0.035, max 0.212 mm |
| Radial grid | RMS 0.034 mm (rings 0.035, spokes 0.020), p95 0.067, edge ring −0.005 mm |
| Multi-scale chessboards | 19/19, RMS 0.067 mm, p95 0.121 |
| `--verify` 11:36 | geometry PASS (held-out 0.035 mm, radial 0.034 mm, arena 0.01 mm); uniformity FAIL (blue 75 % CV 1.21 %, blue gradient 1.72 %) |

Previous: `20261128-142447-full` (`calibration_20261128_142447.h5`; ROI (260, 8), 8713 µs; rim r 968.3 px,
coating 72.61 mm; dense CV 0.016 mm; held-out 708/708 RMS 0.023 mm; radial 0.037 mm; multiboard 19/19 RMS
0.063 mm), `20261127-193719-ff`, and the import `20260204-000000-imported` (`legacy_20260204.h5`, Feb 2026,
ROI (268, 12)). `python scripts/calibrations.py list --all` lists them all.

## Tests

The automated checks that the calibration code still works, run without the rig.

`tests/test_calibration.py` (hardware-free): `test_reproduces_legacy_calibration`,
`test_simulated_calibration_end_to_end`, `test_engine_simulated_end_to_end`, `test_gui_autotest`
(drives every wizard page offscreen), `test_camera_position_and_roi`, `test_focus_scores_monotonic`,
`test_dense_registration_and_verification_suite`, `test_uniformity_correct_at_every_drive_level`,
`test_old_powerlaw_flatfield_is_caught_and_converted`, `test_uniformity_flags_a_level_dependent_pattern`,
`test_registration_waits_for_cool_projector`, `test_real_rig_capture_skips_frames_in_flight`.
Several are marked `slow` (`pytest -m "not slow"` skips them).

`tests/test_calibration_store.py`: `test_store_lifecycle` (ids, read-only files, parents, activation
supersedes, prefix / old-path / SHA-1 lookups, refusals), `test_config_uses_the_active_calibration_with_its_roi_and_exposure`,
`test_engine_saves_into_the_store` (staged file moved in with the session log; simulated saves never stored),
`test_console_calibration_status`.

## See also

- [Calibration wizard (GUI)](../user-guide/calibration-wizard.md) · [Verifying a calibration](../user-guide/verify-calibration.md) · [Managing calibrations](../user-guide/calibrations.md)
- [Illumination uniformity](uniformity.md)
- [Renderer stage](renderer.md) (warp shader, mask, flat-field at run time)
- [Tracker stage](tracker.md) (px → mm, arena check)
- [Legacy FlyProjection](../legacy-flyprojection.md) · [Legacy parity](legacy-parity.md)
- [Configuration keys](../reference/configuration.md) · [Command line](../reference/cli.md)
- API: [calibration](../reference/api/calibration.md)
