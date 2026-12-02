# Calibration

Until a better pipeline exists, calibration uses the **legacy methodology** (plus the dense map and the measured
checks below). Flat-field: [uniformity.md](uniformity.md). Which calibration is active and its numbers:
[rig-state.md](rig-state.md). Human version: [docs/user-guide/calibration-wizard.md](../user-guide/calibration-wizard.md),
[verify-calibration.md](../user-guide/verify-calibration.md), [calibrations.md](../user-guide/calibrations.md),
[docs/technical/calibration.md](../technical/calibration.md).

## Filters (turned by hand)

| device | filter positions |
|---|---|
| camera | none / **polariser** / **IR** |
| projector | none / **polariser** / **red** |

- **Calibration:** both on polariser. Rotate them until there is no glare (no saturated hotspot). The camera must see
  the projected light.
- **Uniformity:** projector filter **none** (as in experiments), camera on the polariser.
- **Experiments:** camera on IR. Projector on red (red-only stimulation) or none.

## Code

- The engine is UI-independent: `calibration/procedure.py` (`CalibrationEngine`), plus `calibration/rig.py`
  (`RealRig` with a background grab thread and fresh averaged captures; `SimulatedRig` with ground truth, glare,
  off-axis fall-off and gamma).
- `calibration/model.py`: the `Calibration` object.
  - px ↔ mm (origin at the arena centre, axes parallel to the camera).
  - `proj_to_cam` is a single composite backward map (projector px → camera px, −1 = invalid).
  - `check_camera_roi` refuses a camera ROI that doesn't match the calibration.
- `calibration/legacy_method.py`: the legacy algorithm, validated to reproduce the stored legacy results to
  < 0.01 px.
- `calibration/store.py`: the calibration store (below).

## Wizard (`scripts/calibrate.py`, PySide2)

Each session writes a log to the store's `logs/` (and the calibration it saves gets a copy). Steps are numbered
automatically (`CALIBRATION_PAGES`). There is no separate projector-arena step; `--manual-arena` adds the manual
page as a fallback.

**Camera setup** (IR backlight and camera IR filter):

1. setup
2. camera position & ROI: full-sensor live view, physical arena edge, offset in mm and arrows; "Set ROI on arena"
   picks a 2048² ROI. The sensor is 2472×2064, so only ±8 px of vertical freedom.
3. camera focus: click a fly-sized object; zoomed inset and sharpness meter

**Projector steps** (polarisers on camera and projector, backlight off; every projector measurement forces the
backlight off):

4. filters & glare
5. projector focus: grid sharpness through the camera (1 s median)
6. arena edges: the coating edge (IR, automatic) and the machined rim (Find marks on the unwrapped rim, then Fit)
7. registration (one button, `register()`):
   - automatic projector arena (AprilTag + coating edge);
   - 20×20 chessboard → H_refined (only used to predict dot positions);
   - ~650 dense dots, with an edge-coverage gate: among the dots within 4 mm of the coating edge, no angular gap wider than 10° (`max_edge_gap_deg`; the GUI text still says "every 30° sector").
   - Legacy 18 markers: optional checkbox, comparison only.
8. map & verification:
   - **dense** thin-plate-spline map (CV-chosen smoothing, sigma-clipped outliers) is the only map; legacy maps only
     via a checkbox;
   - then the suite `verify_all`. **Held-out lattice** (pass/fail, RMS ≤ 0.1 mm and p95 ≤ 0.2 mm), **radial grid**
     and **multi-scale chessboards**, all drawn in camera space through the map like the renderer;
   - the projector arena is re-derived from the coating edge.
9. uniformity (**projector filter none**, camera on the polariser): an optional two-angle glare map (A/B captures
   with the camera polariser rotated ~20–30°), then measure, verify at every level, refine.

**Finishing:**

10. save/activate: stores the calibration as a new store entry (`full`), active or candidate; its camera ROI and
    experiment exposure travel with it (config.yaml is not edited)
11. back to experiment mode

- **ROI guard:** leaving step 2 restores the chosen ROI. Geometry steps and save refuse to run if the camera is not on
  it. (Real run 2026-11-27: going Back to step 2 had silently left the camera on the full sensor.)
- **Focus meters** show a rolling median (projector: ~1 s) and a flicker/steadiness readout.
- **Testing:** `--simulate` rehearses on a synthetic rig, and `--autotest DIR` drives every page offscreen with
  screenshots. Both the calibrate and verify autotests run in pytest. Simulated calibrations never enter the store.

## Verification (`scripts/calibrate.py --verify [--calibration F]`)

Checks the active calibration against the rig as it is now and stores `verify_<ts>.json` in the checked
calibration's store folder (`<id>/verify/`, recorded in the registry). The checks:

1. ROI matches;
2. coating edge (IR) within 1 mm;
3. projection: centred AA chessboard (RMS ≤ 0.15 mm, max ≤ 0.3 mm), held-out lattice, radial grid, multi-scale
   chessboards;
4. corrected uniformity at 100/75/50/25/10 % drive and on gradients, as the renderer shows them (CV ≤ 1 % from 25 %,
   ≤ 2 % at 10 %; gradients: same drive → same light within bands of drive, ≤ 1.5 % from 50 % drive; blue ≤ 2 % for
   now, `TOL_GRADIENT_CV_CHANNEL`). An old power-law flat-field fails here at mid levels.

**Verification floors** (simulator, true map error 0.012 mm):

- held-out lattice 0.023 mm, tracking the true error from centre to edge;
- radial grid 0.036 mm;
- multi-scale chessboards 0.059 mm;
- centred AA chessboard 0.065 mm. The legacy integer-drawn board had a 0.15 mm floor, so it could not rank maps.

**Radial grid check** (`radial_grid_check`; legacy `tester.py`, now measured):

- It projects rings every 5 mm out to the boundary and spokes every 30° through the maps, and overlays them on the IR
  arena.
- It measures ring radial errors along rays every 2° and spoke tangential errors, about 2000 samples. The outer ring
  gives the projected-vs-physical boundary mismatch.
- Pass: RMS ≤ 0.15 mm and p95 ≤ 0.3 mm, and the ring 1 mm inside the coating edge within ±0.15 mm (≥ 30 samples) (`radial_grid_check` defaults). It is on the maps page and in `--verify`.

## Exposures (two, as in legacy)

- **experiment**: estimated on the camera-position page, with the IR backlight on, to bring the arena to
  `camera.ir_target_level`. It is capped at `camera.max_exposure_us` to keep ~108 fps, used for position, ROI, camera
  focus and the finish page, and travels with the calibration (resolved by `load_rig_config`, see store below).
- **calibration**: a bright projected white field (median ~180) snapped to a **whole number of projector frames**
  (16.72 ms at 59.81 Hz), so projector/camera beat flicker cancels. It is used for every projector measurement and
  never for experiments.
- **uniformity**: an exposure sweep (`uniformity.FieldCapture`), see [uniformity.md](uniformity.md).

## Two arena circles

Confirmed by the operator on 2026-11-27. The arena is machined acrylic with a sprayed, non-diffuse coating that is a
little smaller than the machined edge.

- **Machined rim:** marked with the operator's marker lines, which are visible **with the projector lit and the
  backlight off**. It **is** `arena_radius_mm` (the typed diameter), and it sets the scale, the centre and the
  tracking area. Stored as `arena_center_px` / `arena_radius_px`.
- **Coating edge:** identical to the IR-backlight edge. The projection is calibrated only on it, so stimuli are
  clipped to it: the renderer mask uses `Calibration.mask_*`. The in-run, `check_arena.py` and `--verify` arena checks
  compare the IR edge against it. Stored as `coating_center_px` / `coating_radius_px`; older files without it fall
  back to the arena circle.
- **Both are measured at every calibration** in the Arena edges step:
  - `ir_coating_edge` takes the max of frames under IR, the same as the runtime check.
  - The operator clicks each marker (a few marks at irregular angles) on an **unwrapped view of the whole rim**
    (`rim_mosaic`: 4 strips of 90°, radius ×2.5) of a projector-lit image (`capture_rim_image`). `set_machined_edge`
    fits the circle: ≥ 4 points, largest angular gap ≤ 200°.
- Real rig, measured (calibrations of 2026-11-27/28/30): the coating edge is at ≈ 72.6 mm with the rim at 75 mm (an
  earlier by-eye estimate said 73.7 mm). Using the IR edge as 75 mm therefore gives a ≈ 3.3 % scale error (legacy's
  clicked circle was r 940 px, close to the IR edge). Corrected 2026-12-01.
- `python scripts/calibrate.py --edges` re-measures both circles for the active calibration and writes
  `<name>_edges_<ts>.h5` (maps unchanged; `save_edges`).

**Arena check at run time:** every run compares the physical arena edge (from the fly-free background) with the
calibration and logs `arena_check` (warning above 1 mm). History: [rig-state.md](rig-state.md).

## Automatic projector arena (`bootstrap_projector_circle`)

- An AprilTag gives a coarse homography, which maps the physical edge from step 2 into projector px. The operator
  checks the projected ring on the dish rim **by eye**; the manual circle remains as a fallback.
- After the maps are built, `adopt_derived_projector_circle` re-derives it through the chosen map (only if that map
  passed verification).
- With an auto circle the legacy 18 markers use 0.92 × radius, so the outer ring stays on the dish.
- Also: `projector_circle_from_camera` (projector circle derived from the camera circle).

## Dense registration (`run_dense_dots` + `fit_dense`, the `dense` map)

- About 650 dots every 5 mm out to 2.5 mm from the edge, each measured. Legacy measured 18 and interpolated 198 along
  ellipses.
- Detection grows outward with a thin-plate-spline correction of the H_refined prediction.
- The map is a thin-plate spline residual over H_refined, with smoothing chosen by 5-fold cross-validation; the
  held-out error is reported.
- The legacy `distortion` and `homography` maps are still built, and the chessboard picks the best.
- Simulated rig, error vs true geometry: dense 0.016 mm RMS / 0.024 mm at the outer 10 %; legacy distortion
  0.37 / 0.48 mm. Radial check 0.034 mm vs 0.256 mm.

## Older CLI (`scripts/run_calibration.py`)

The interactive procedure with legacy prompts and clicks, plus the new numeric verification: it projects a chessboard
*through* each candidate map, reports the RMS error in mm, then picks the better method. It asks for the camera's IR
filter to be switched **off** for calibration and back **on** afterwards, and checks that the projector is visible.

## Calibration store (`calibration/store.py`, since 2026-11-30)

Calibrations are rig state, not code, so they live outside the repo in `<rig.state_dir>/calibrations/`
(`/mnt/sda1/FlyCLOPS-rig/calibrations/`).

- `registry.json`: every calibration with kind (`full` / `edges` / `ff` / `converted` / `imported`), `parent`, status
  (`active` / `candidate` / `superseded` / `rejected`), notes, sha1, git commit, ROI / exposure / flat-field mode, and
  its verifications. One folder per id: `calibration.h5` (read-only, never modified), `wizard.log`, `verify/`.
- `rig.calibration: active` in config.yaml (or an id / a file). `load_rig_config` resolves it and takes the **camera
  ROI offset / size and experiment exposure from the calibration in use** (registry, or the file's own attributes;
  config.yaml's values only for files that do not record them); `--set rig.calibration=<id|file>` re-resolves all of
  it, also on a machine without a store. Activating (wizard or `calibrations.py activate`) never edits config.yaml.
- Updates (edges, flat-field, conversion) are new entries with a parent. Simulated calibrations never enter the store
  (temp folder or `--out`). **Never delete a stored calibration: mark it `rejected`.**
- Every run copies its calibration into the session folder (`calibration.h5`); old `calibrations/<name>.h5` paths
  still resolve (`source_name`).
- Migrated 2026-11-30 from the repo's `calibrations/` (12 files). Simulated files, test leftovers in `history/`, the
  identical history copies, simulated logs and reports are in `_attic/`, to be deleted by hand.
- Legacy import: `scripts/import_legacy_calibration.py <rig_config.json> legacy_<date>.h5`, then
  `calibrations.py add ... --kind imported`.
