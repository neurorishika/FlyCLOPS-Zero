# Docs tooling: how the site's figures, numbers and files are made

Moved off the published site on 2026-12-01 (operator: the user-facing pages should not explain how the docs
themselves were computed). Each section names the page it belongs to. Links are relative to this folder.

## hardware/index.md: where the numbers in the side view come from

Every height is a CAD bounding box in the Rig assembly frame (z up, breadboard top at z = 5 mm), exported by
`docs/tools/onshape_export.py` into `docs/assets/hardware/geometry.json` (`items[].low_mm/high_mm`). The arena
floor (z ≈ 55.2 mm) is the bottom of the hidden "Arena Cutout" body (the 2.5 mm dish) in the Arena Parts part
studio (z 40.7–43.2 mm in the part studio, +14.5 mm in the Rig). The arena centre in the Rig frame is
(x, y) ≈ (−5.2, 8.0) mm; the camera and lens bounding boxes are centred within ≈ 2 mm of the same (x, y), so the
camera axis passes through the arena centre in the CAD. Cone half-widths are the arena rim (75 mm) and coating edge (72.6 mm, from the active calibration); the cone
apexes are the lens front and the projector filter wheel. The SVG source
(`docs/assets/hardware/schematics/side_view.svg`) is the editable original.

## hardware/arena.md: where the numbers come from

- Dish: CAD body "Arena Cutout" in Arena Parts (version V2-SimpleArenaPlate): 150.0 × 150.0 × 2.5 mm. The rim
  radius is exactly 75.0 mm, the flat floor radius 55.0 mm (`docs/tools/fabrication_files.py` measures both from
  the mesh). This is the physical basis of `arena_radius_mm: 75`.
- Circles: active calibration `20261130-115414-ff` (`scripts/calibrations.py show`; h5 attributes
  `arena_center_px`, `arena_radius_px`, `coating_center_px`, `coating_radius_px`). 75 / 968.1 = 0.0775 mm/px.
- The coating is not in the CAD.
- Sensor 2472 × 2064 px: `SimulatedRig.SENSOR` in `src/flyclopszero/calibration/rig.py` and the camera model;
  ROI offset (260, 8) from the calibration (`roi_offset`).
- In the Rig assembly frame (V2): arena centre (x, y) ≈ (−5.2, 8.0) mm, dish floor z ≈ 55.2 mm, rim z 57.7 mm
  (breadboard top z ≈ 5.4 mm; the CAD sets the LED Base 0.9 mm into the breadboard, so the floor is ≈ 50 mm
  above the breadboard surface).

## hardware/arena.md: how the files are made

`docs/tools/fabrication_files.py` downloads the parts of version V2-SimpleArenaPlate from Onshape as STL meshes
(read-only GET requests; keys from `~/.bashrc`) and slices them:

- **LED Base:** written as exact lines, arcs and circles (lug radius 7.5 mm and hole radius 2.083 mm read from the
  CAD's cylinder faces). Every vertex of the CAD section is checked to lie within 0.05 mm of that outline
  (measured: 0.0004 mm); the script stops otherwise. The outline is one closed path. The `.ai` file is a
  PDF-based Illustrator file: it opens in Illustrator as an RGB document with editable paths.
- **Plate drawing and section:** the mesh sections themselves (the dish wall is a spline surface).

```bash
bash -ic 'source ~/.bashrc >/dev/null 2>&1; ~/mambaforge/envs/flyclops-zero/bin/python docs/tools/fabrication_files.py'
```

## hardware/arena.md: CAD ids

- Assembly **Arena** `c6ca69ac5eab7f5ce4b7aec6`; part studio **Arena Parts** `b6551c951d725b57cc7e6cbc`
  (part ids: Arena Plate `J1D`, Body `JHD`, Glass `J9D`, LED Base `JWD`, Led Array Support `JdD`, Led Array Cap
  `JrD`, LED Array 1 `RJBD`, LED Array 2 `RJBH`, Arena Cutout `JyD` (the dish volume, hidden), Wiring gaps `JnD`
  (hidden)).
- Masses (Onshape, from the CAD material and volume): Body 0.429 kg, Led Array Support 0.395 kg, Glass 0.281 kg,
  Arena Plate 0.255 kg, LED Base 0.241 kg; the arrays and the cap have no material, so no mass.
- Version **V2-SimpleArenaPlate** (`e30305e1c2f2d07c8c4dd15a`, 2025-02-13). Regenerate the images with
  `docs/tools/onshape_export.py` and the drawings with `docs/tools/fabrication_files.py` (see
  [Hardware](../hardware/index.md#how-the-cad-was-exported)).

## hardware/camera.md: CAD ids and dimensions

- Assemblies: **Camera** `7fbee013fcca841e6e754642` (camera STEP `IP02765201`, 28 bodies, part studio
  `4d216bbd5ae897a148af27f7`; lens `lm25sc`, 23 bodies, `ea38744f142e34d5aada0a98`), **FreeTranslate3D Camera Mount**
  `d078bce784f33bf8edc4bd91`, **Camera Dovetail Clamp** `0c1ca47aa6ef07b5a1fc8f5a` (XT34HP), **Dovetail Rotation**
  `6f24830a04d5bb45a5cc4ae1` (XT34RD), **Dovetail Clamp** `c16b83e7493ad11d34633f9f` (XT34C2), **34mm Mount**
  `993ea911feabf8a91eb0ccd1` (BA2R).
- Heights in the Rig frame (breadboard top z ≈ 5 mm; version V2-SimpleArenaPlate): lens 741–834 mm, camera body
  830–892 mm, heat sink 834–887 mm, camera rails 750–784 mm, vertical rail 680–934 mm. Camera axis at
  (x, y) ≈ (−5.3, 5.8) mm, within ≈ 2 mm of the arena centre (−5.2, 8.0). The later workspace places the camera
  ≈ 44 mm lower; the rig measurement (lens front to floor) decides which is right.
- Cut rail lengths: side and cross rails 387 mm (`8623-E0W-CUT1/2/3`), vertical rail 254 mm (`6721-E0W-CUT1`).
- Onshape version V2-SimpleArenaPlate (2025-02-13). Regenerate with `docs/tools/onshape_export.py`.

## hardware/projector.md: numbers in the coordinate-frames schematic

Sensor 2472 × 2064 (`calibration/rig.py`), ROI offset (260, 8), rim centre (1019.8, 1024.7) r 968.1 px, coating
r 937.1 px, projector arena (528.7, 404.0) r 344.6 px, `H_refined` diagonal −0.364 / −0.368: all from the active
calibration `20261130-115414-ff` (h5 attributes). Arena mm frame: `Calibration.px_to_mm` =
(p − arena_center_px) × mm_per_px, x right, y down (`src/flyclopszero/calibration/model.py`). Canvas 1024² from
`display.canvas_scale: 0.5`.

## hardware/projector.md: CAD ids and dimensions

- Assemblies: **Projector Assembly** `704828cfbdd05689c72fae67`, **Projector** `6422645d80ee1c7ccfa8699d`
  (part studio "E4500MKI RGBIRUVBGOX424-101-150" `5859b2e24af451bde495d3cc`, 41 bodies named `424-101-150`),
  **90deg Adaptor** `6b3678481431c376eb1d21e3` (RA90), part studio **Adapter** `1695ee76d313d69ccaf59bad`.
- Rig frame (breadboard top z ≈ 5 mm; version V2-SimpleArenaPlate): projector 282–396 mm, at y −81…−18 mm while
  the arena centre is at y = 8 mm (the off-axis placement); TR12 posts 12–317 mm; filter wheel 268–287 mm.
- In the CAD the projector body sits partly inside the camera's view of the arena (see the
  [top view](../hardware/mounting.md#top-view)); on the real rig it does not (see the clearance section below).
- Onshape version V2-SimpleArenaPlate (2025-02-13). Regenerate with `docs/tools/onshape_export.py`.

## hardware/mounting.md: CAD ids and dimensions

- **Arena Cage** `d13438687a1c68fc2e826f42`: MB18 (part studio `daa9f7a9418bc21b7b4b3b94`), XE25L36
  (`8eaeb40a6ca587c483a7daa0`, bodies `3161-E0W` and `3161-E0W_CUT`), RM1G (`bcd37dac3609e68d1d31e507`,
  body `6573-E0W`). Sizes from per-part bounding boxes in the Rig frame (`geometry.json`).
- **34mm Mount** `993ea911feabf8a91eb0ccd1`: BA2R (`d44d3d05341fa3834a46824d`, 3 bodies `TTN007220-E0W`).
- Rig overall: 508 × 457 × 953 mm; the breadboard top is z = 5 mm; the cage top is z = 945 mm.
- The MB18 mass (15.24 lb = 6.9 kg) is Onshape's, from the CAD material; the CAD's total rig mass (8.6 kg) only
  counts the parts that have a material, so it is **not** the real weight of the rig.
- Onshape version V2-SimpleArenaPlate (2025-02-13). Regenerate with `docs/tools/onshape_export.py`.

## hardware/filters.md: CAD geometry

- **RotaryFilter50mm** `4872213e3d39d7638ba58964` (part studio `df1b6478a264f047706ccd6a`; also the source
  `Rotary_Filter_Mount_50mm.ipt` and `Rotor_50mm.stl` blobs in the document). In the Rig frame (version
  V2-SimpleArenaPlate) it sits at z 722–737 mm, just under the lens (741 mm), centred on the camera axis.
  Part 1 (rotor) Ø 128 × 6 mm, Part 2 (holder) 60 × 89 × 15 mm, discs Ø 50 × 3 mm. Main uses the same part
  studio (same Ø 128 rotor, instances JFD/JFH/JID/JJD), placed lower (z 653–669 mm) with the lower camera; an earlier
  "Ø 174 mm rotor" note was a misread bounding box (corrected 2026-12-01). Rotor pockets measured from the mesh
  (slices every 0.5 mm): 3 × Ø 50.9 mm, ≈ 4.5 mm deep, 35.0 mm from the axis, 1 mm ledge with Ø 46.9 clear opening;
  centre bore Ø 10 / Ø 13 mm.
- **RotaryFilter25mm** `c8ec38b3ab270b34183cdf1a` (part studio `623e9a248379ffb54314ff67`): z 268–287 mm, under
  the projector body (282 mm). Part 2 (rotor) Ø 62 × 7 mm, Part 1 (holder) 38 × 34 × 12 mm, discs Ø 25 × 3 mm.
- Disc colours (red / grey) are CAD appearances only; the CAD gives no material for the discs.
- The filter table itself is the software's contract: `docs/agent/calibration.md` ("Filters"), the
  [calibration wizard page](../user-guide/calibration-wizard.md#the-filters-which-position-when) and
  [The rig, part by part](../user-guide/rig.md#filter-positions).
- Onshape version V2-SimpleArenaPlate (2025-02-13). Regenerate with `docs/tools/onshape_export.py`. Screws and
  pivots of the wheels: [Bill of materials → Filters](../hardware/bom.md#filters).

## hardware/bom.md: how the BOM is built

- **Source of truth:** `docs/assets/hardware/bom/rig_bom.csv`, edited by hand (or in a spreadsheet). Columns:
  `subsystem, item, role, qty, unit, vendor, part_number, url, unit_price_usd, price_basis, status, notes`.
- **Generated:** `docs/tools/build_bom.py` writes `bom_<subsystem>.csv` and `bom_full.csv` (with
  `extended_usd` and subtotal rows) and replaces the tables between the `<!-- BOM:… -->` markers on this page.
  Run it after every edit of the master list:

    ```bash
    ~/mambaforge/envs/flyclops-zero/bin/python docs/tools/build_bom.py
    ```

- **Where each entry comes from:** the CAD (Onshape version `V2-SimpleArenaPlate`, roll-up in
  `docs/assets/hardware/bom_purchased.csv`), the lab's purchase records (*paid* prices), the operator, and vendor
  pages checked on 2026-12-01 (*list* prices). Thorlabs pages were read through search-engine copies; check the
  price in a browser before ordering.
- **Fasteners** are not modelled in the CAD. The rows marked *inferred* follow from the hole sizes in the CAD
  (e.g. the LED Base and Body holes are Ø 4.166 mm = 0.164", the #8 screw size; the Adapter bar has four
  1/4"-20 counterbored holes) and from how the Thorlabs parts are normally joined.
- The fabrication files are generated by `docs/tools/fabrication_files.py` from the Onshape meshes (see
  [Arena → Fabrication](../hardware/arena.md#fabrication-files)).

## hardware/index.md: How the CAD was exported

The pictures and sizes on these pages come from the lab's 3D model of the rig in Onshape, exported by a script
so they can be regenerated rather than redrawn by hand.

??? tech "Under the hood: CAD source and how to regenerate"
    - Onshape document **FlyCLOPS** (`did a6e12e30899b591128fba797`), named version **V2-SimpleArenaPlate**
      (`e30305e1c2f2d07c8c4dd15a`, created 2025-02-13, microversion `e699b0ff9cb8c2d1a815d2dc`): the rig as it is
      built and used. Named versions do not change, so a re-export gives the same result.
    - The live workspace ("Main") is later: it has the V3 deep-dish agar arena (not in use) and puts the camera
      ≈ 44 mm lower. These pages do not use it (`onshape_export.py --workspace` exports it if ever needed).
    - The document has **no drawing elements**; the CAD figures are shaded views rendered by Onshape, and the arena
      drawings and cut files are generated from the meshes by `docs/tools/fabrication_files.py`.
    - Top assembly "Rig" (`aee9eb1a9e2853c944b3c872`) contains 7 sub-assemblies: Arena, Arena Cage, Camera,
      FreeTranslate3D Camera Mount, Projector Assembly, RotaryFilter50mm, RotaryFilter25mm.
    - Overall bounding box: 508 × 457 × 953 mm (x × y × z).
    - Regenerate everything (read-only GET requests; keys from `~/.bashrc`):

        ```bash
        bash -ic 'source ~/.bashrc >/dev/null 2>&1; ~/mambaforge/envs/flyclops-zero/bin/python docs/tools/onshape_export.py'
        bash -ic 'source ~/.bashrc >/dev/null 2>&1; ~/mambaforge/envs/flyclops-zero/bin/python docs/tools/fabrication_files.py'
        ~/mambaforge/envs/flyclops-zero/bin/python docs/tools/build_bom.py
        ```

        The first writes the PNGs, `bom_*.json/csv` (the CAD's own BOM), `bom_purchased.csv`, `geometry.json` and
        `manifest.json` to `docs/assets/hardware/`; the second the arena drawings and cut files to
        `docs/assets/hardware/fabrication/`; the third the [Bill of materials](../hardware/bom.md) tables and downloads. See
        [Building these docs](../development/docs.md#onshape-cad-export).
    - The schematics in `docs/assets/hardware/schematics/*.svg` are hand-made SVGs (editable originals); their numbers
      come from `geometry.json`, `config.yaml` and the active calibration (`scripts/calibrations.py show`).

## development/docs.md: Regenerating screenshots

After a change to a program window, these commands re-make its screenshots automatically, without the rig.

All of these run offscreen (`QT_QPA_PLATFORM=offscreen`) with simulated hardware: no camera, projector, plug or
LED panel is touched. Run them from the repo root; `<tmp>` is any scratch folder.

```bash title="Run console: 1_setup, 2_running, 3_review, 4_next"
QT_QPA_PLATFORM=offscreen python scripts/run_experiment.py strip/gradient_motion \
    --autotest docs/assets/screenshots/console --data-dir <tmp> \
    --camera synthetic --headless --fit-duration 12 --no-record
```

The console autotest creates a dataset `autotest` with group `AUTOTEST` in `<tmp>`, makes one run, reviews it
(*include*) and returns to setup. Never point `--data-dir` at the real data folder.

```bash title="Experiment simulator window (one PNG)"
QT_QPA_PLATFORM=offscreen python scripts/simulate_experiment.py strip/gradient_motion \
    --autotest docs/assets/screenshots/sim/sim_strip.png --autotest-s 5
```

`--autotest-s` is how long (wall-clock seconds) it plays at maximum speed before the screenshot.

```bash title="Calibration wizard on the simulated rig: 01_setup ... 11_finish"
QT_QPA_PLATFORM=offscreen python scripts/calibrate.py \
    --autotest docs/assets/screenshots/calib --out <tmp>/cal.h5
```

```bash title="Verification mode against that simulated calibration: v1_setup, v2_arena, v4_projection, v5_uniformity, v6_report"
QT_QPA_PLATFORM=offscreen python scripts/calibrate.py --verify --calibration <tmp>/cal.h5 \
    --autotest docs/assets/screenshots/verify
```

!!! warning "Keep `--out` in a scratch folder"
    `--autotest` implies the simulated rig: nothing is activated and nothing enters the calibration store. Without
    `--out` the simulated calibration goes to `/tmp/flyclops-calibrations-sim/calibration_<stamp>_sim.h5`; pass
    `--out <tmp>/cal.h5` so the verify command below can find it.

The existing calibration images live in `docs/assets/screenshots/calib/` (the folder the guide pages link to); the
autotest writes `01_setup.png`, `02a_position.png`, `02b_roi_set.png`, `03_camera_focus.png`, `04a_glare.png`,
`04b_exposed.png`, `05_projector_focus.png`, ... `10_save.png`, `11_finish.png`.

Not every image comes from these commands: annotated copies (`*_ann.png`, `*_annotated.png`), dialogs, extra states
(for example `setup_problems.png`, `05b_projector_focus_past_best.png`) and the real-rig images in
`screenshots/console_real/` were made separately. After a GUI change, check that they still match and re-make them
if not.

### Real-footage screenshots and figures

!!! user "In plain words"
    Pictures labelled **"On the real rig"** and the run-console screenshots with real flies are made from real recordings
    and the real calibration, not from the simulator. The scripts in `docs/tools/` remake them; most only **read**
    recordings and calibration files, but `calib_rig_screens.py` and `calib_rig_uniformity_screens.py` drive the real rig.

| Script | Makes | Inputs |
|---|---|---|
| `docs/tools/console_real_screens.py` | `assets/screenshots/console_real/*.png` (setup → run → review → next) | a real `camera.mp4` with flies, replayed with `--replay`, plus the calibration and ROI it was recorded with |
| `docs/tools/real_figures.py` | `assets/real/*.png` (two arena circles, dense dots, projector grid, flies under IR, camera vs stimulus, overlay) | a real calibration `.h5`, a real IR `camera.mp4` with the **same ROI**, a real `camera.mp4` with flies, and a session folder with videos |
| `docs/tools/calib_rig_screens.py` | `assets/screenshots/calib_rig/*.png` (wizard steps 1, 2, 4–8, 10, 11 on the **real rig**) | the rig itself (camera, projector on DP-1, IR plug), filters on calibration positions, empty arena; ~5–10 min; never presses Save |
| `docs/tools/calib_rig_uniformity_screens.py` | `assets/screenshots/calib_rig/*.png` (the `calibrate.py --uniformity` pages on the **real rig**) | the rig itself, as above |
| `docs/tools/calib_real_screens.py` | `assets/screenshots/calib_real/*.png` (wizard steps 1–3 on a real IR frame) | a real `camera.mp4` with flies, a frame number and the ROI offset it was recorded with |
| `docs/tools/real_experiment_frames.py` | `assets/experiments/real/<family>__<name>[__<variant>].png` | the legacy session root (`<day>/<session>/` folders holding `<legacy_name>.py` + `overlay_output.mp4`) |
| `docs/tools/onshape_export.py` | `assets/hardware/*.png` (CAD shaded views), `bom_*.json/csv`, `bom_purchased.csv`, `geometry.json`, `manifest.json` for the [Hardware](../hardware/index.md) pages | the lab's Onshape document "FlyCLOPS" (read-only API keys from `~/.bashrc`); see [Onshape CAD export](#onshape-cad-export) |

```bash title="Commands used for the current images (repo root)"
# 1. run console on a real recording (3 OrcoCsChr females, 2026-02-12), into a scratch data folder
QT_QPA_PLATFORM=offscreen python docs/tools/console_real_screens.py /tmp/shots 3 8,25,45,58 -- \
    trail/closed_loop_trail/blueback --autotest /tmp/shots --dataset OrcoCsChr_trail --data-dir /tmp/fcz_docs \
    --replay /home/rutalab/chidera/20260212/Orco_Gal4_CsChr_s28_trail_2026-02-12_15-45/camera.mp4 \
    --headless --fit-duration 60 --set camera.fps=20 \
    --set rig.calibration=20260204-000000-imported
cp /tmp/shots/*.png docs/assets/screenshots/console_real/

# 2. calibration / data figures
python docs/tools/real_figures.py "$(python scripts/calibrations.py path)" \
    /mnt/sda1/FlyCLOPS-data/_unassigned/<a real run with the same ROI>/camera.mp4 \
    /home/rutalab/chidera/20260212/Orco_Gal4_CsChr_s28_trail_2026-02-12_15-45/camera.mp4 \
    /tmp/fcz_docs/OrcoCsChr_trail/OrcoCsChr/<run tag>

# 3. one real strip per experiment from the legacy sessions
python docs/tools/real_experiment_frames.py /home/rutalab/chidera
```

!!! tech "Under the hood"
    - `console_real_screens.py` replaces `run.console._autotest` with a version that sets the recording's fly count,
      takes timed shots and then calls `scripts/run_experiment.py:main()`. Its body is under `if __name__ == "__main__":`
      because the stage processes are started with *spawn* and re-import the main module.
    - The callout numbers on `console_real/running_annotated.png` and `review_annotated.png` use the same positions as the
      synthetic versions (same window size, 1440 × 900), so the numbered explanations in the run-console page apply to both.
    - Legacy overlay videos store the square camera image anamorphically (640 × 480); `real_experiment_frames.py` resizes the
      whole frame back to square.
    - Replayed runs show the recording's frame rate (20 fps) and offscreen-display timing in the Pipeline panel; captions say
      so. Do not quote those numbers as rig performance.
    - `calib_real_screens.py` wraps `SimulatedRig` so its IR view is the real frame; only steps 1–3 are kept (later steps need
      projector light, which has no offline equivalent). It deletes nothing itself: remove the `_sim` session log it leaves in
      `/tmp/flyclops-calibration-logs/` (simulated wizard sessions never log into the repository or the calibration store).
    - **The projector steps of the wizard cannot be captured with real images offscreen.** To replace the rehearsal-mode
      screenshots in `assets/screenshots/calib/`, take screenshots of each page during a real calibration and save them under
      the same file names.

### Onshape CAD export

!!! user "In plain words"
    The pictures and part lists on the [Hardware](../hardware/index.md) pages come from the lab's 3D model of the rig in
    Onshape (an online CAD program). One script downloads them again whenever the model changes. It only **reads** the
    model; it cannot change it.

```bash title="Re-export the CAD figures, drawings and BOM (repo root)"
bash -ic 'source ~/.bashrc >/dev/null 2>&1; ~/mambaforge/envs/flyclops-zero/bin/python docs/tools/onshape_export.py'
# options: --version NAME (default V2-SimpleArenaPlate), --workspace, --out DIR,
#          --views-only, --bom-only, --manifest-only, --size 1200x900
bash -ic 'source ~/.bashrc >/dev/null 2>&1; ~/mambaforge/envs/flyclops-zero/bin/python docs/tools/fabrication_files.py'
~/mambaforge/envs/flyclops-zero/bin/python docs/tools/build_bom.py   # after editing docs/assets/hardware/bom/rig_bom.csv
```

!!! tech "Under the hood"
    - **Credentials**: the environment variables `ONSHAPE_ACCESS_KEY` and `ONSHAPE_SECRET_KEY` (exported in `~/.bashrc`
      on the rig PC; `bash -ic` loads them). The script never prints, logs or writes them. Never paste them into docs,
      commits or issues.
    - **Read-only**: every request is an HTTP GET to `https://cad.onshape.com/api/v6` (enforced in `_get` and
      `get_raw`). It exports the named **version** `V2-SimpleArenaPlate` of document `a6e12e30899b591128fba797` (the
      rig as built; versions never change), or the live workspace with `--workspace`, and records the version (or
      workspace microversion) in `docs/assets/hardware/manifest.json`. Versions made before an assembly had a BOM
      table answer 404 to the BOM call; the script then cuts that assembly's rows out of the Rig's multi-level BOM.
    - **Arena drawings and cut files**: `docs/tools/fabrication_files.py` downloads the arena parts as STL
      (`partstudios/.../stl`, GET, cached in `~/.cache/flyclops-cad/`), slices them and writes
      `docs/assets/hardware/fabrication/` (LED Base laser-cut .ai/.pdf/.svg/.dxf, plate drawing, stack section). It
      checks the LED Base outline against the mesh to 0.05 mm.
    - **Bill of materials**: `docs/assets/hardware/bom/rig_bom.csv` is edited by hand; `docs/tools/build_bom.py`
      writes the per-subsystem CSVs and the tables on [Bill of materials](../hardware/bom.md).
    - **What it calls**: `documents/.../currentmicroversion` and `elements`; `assemblies/.../shadedviews` and
      `partstudios/.../shadedviews` (PNG, flattened onto white so black parts stay visible in the dark theme);
      `assemblies/.../bom?indented=true&multiLevel=true`; the Rig assembly definition plus
      `parts/.../boundingboxes?includeHidden=true` (per-part bounding boxes, transformed into the Rig frame);
      `parts/.../massproperties` for Arena Parts. Onshape rate-limits bursts (HTTP 429); the script waits and retries.
    - **Outputs**: `<slug>_<view>.png` (iso/front/top/right as listed in `ELEMENTS`), `bom_<slug>.json/.csv`,
      `bom_purchased.csv` (STEP bodies merged into physical items, Thorlabs part numbers from the `<PN>-Step` element
      names), `geometry.json`, `manifest.json`.
    - The **schematics** in `docs/assets/hardware/schematics/*.svg` are hand-made SVGs (the editable originals), not
      exported; check them with `inkscape X.svg --export-type=png --export-filename=/tmp/X.png` after editing.
    - Purchase-record fields on the Hardware pages (vendor links, historical prices) are typed into the Markdown; there
      is no script for them.

## user-guide/run-console.md: screenshot notes

- The Setup page's Dataset box screenshot was taken on the rig PC on 2026-11-30 with `QT_QPA_PLATFORM=offscreen`,
  using a scratch data folder.
- The three calibration-line colours were rendered by the console's own code: orange = the real store, not verified;
  green = a scratch copy of the store with a passing verification; red = the same copy with a failed uniformity check.

## Simulator launcher screenshots and shortcut icons

- `docs/tools/sim_launcher_screens.py` (`QT_QPA_PLATFORM=offscreen`, no hardware) writes
  `docs/assets/screenshots/sim/launcher.png`, `launcher_annotated.png` (callouts ①–⑨ placed from widget geometry;
  `strip/gradient_motion`, quick check finished) and `docs/assets/screenshots/shortcuts_icons.png`.
- `assets/icons/{experiments,calibration,verify,simulator}.png` (256 px) were made on 2026-12-01 from
  `docs/assets/brand/flyclops_mark.png` (the lens mark cut from the user's logo) with a coloured corner badge
  (green ▶, amber crosshair, blue ✓, purple "SIM", PIL shapes, DejaVu Sans Bold).

## experiments/trail.md: trail geometry figure

`docs/tools/trail_geometry_figure.py` writes `docs/assets/diagrams/trail-geometry.svg` from the code (2026-12-01;
replaced a hand-drawn SVG the operator flagged as wrong: lasso crossing the ring and ending inside it, fly outside the
arena, arena-edge pointer in empty space). The stimulus is a `Scene` (blue disk, `ring(50, 5)`, the lasso polyline,
width 5) rasterised by `stimulus.raster.rasterize`; the lasso is `make_lasso` with default `LassoParams` for a fly
at r 70 mm, 45°, direction 45° + 180° − 0.4 rad, 15 mm/s (passes every gate; asserts that the path ends on
r = 50 mm). Real lassos are ~100–125 mm long and sweep ~105–130° along the ring, which is why the dotted
centre-line is overlaid. `PREVIEW=1` writes a PNG next to it instead.

## experiments/index.md: catalogue cards

`docs/tools/experiment_catalogue.py` (2026-12-01) writes the family cards and one card per experiment between the
`<!-- FAMILIES -->` / `<!-- CATALOGUE -->` markers of `docs/experiments/index.md`, and square thumbnails in
`docs/assets/experiments/thumbs/`: the second frame (40 % of the run, label bar cropped) of the real-rig strip, or
the first non-blank panel of the simulator preview for the 7 experiments without a real recording. Loop, length,
counterbalancing and legacy names come from `registry.describe`; "what the flies see" and the family-page anchor
from `docs/assets/experiments/catalogue.yaml` (curated order). `--check` exits 1 when index.md is stale;
`tests/test_experiments.py::test_docs_catalogue_covers_every_experiment` fails when an experiment has no entry.
The family pages' fact panels and picture tabs were produced once by a restyle script (registry facts at the time);
edit them by hand from now on.

## Branding (2026-12-02)

- Originals (not published): `assets/brand/flyclops_logo_source_black.png` (white lettering on black, the source of
  everything below) and `flyclops_logo_source_white.png` (the user's light version, kept for reference).
- `docs/tools/brand_assets.py` writes `docs/assets/brand/flyclops_logo_on_dark.png`, `flyclops_logo_on_light.png`
  (transparent backgrounds; light version: neutral lettering and the lens's outer ring turned #212121, the P set to
  the logo red #d7382f) and `flyclops_wordmark.png` (header: no tagline). Black is removed by colour-to-alpha; the
  lens disk (found as the most disk-like bright component, the P outline is the runner-up) stays opaque; the glow
  behind the P is dropped (pixels with alpha < 0.5 more than 3 px from solid) because off pure black it shows as a
  grey square.
- Site: black header (`primary: custom` / `accent: custom`, colours in `extra.css`), the wordmark as `theme.logo`
  with a CSS "Zero" tag, the site-name topic hidden (the wordmark names the system), links and accent in the logo
  red (#b8302a light, #ff7a6e dark). The landing page H1 is visually hidden (`.brand-title`) under the logo.
- GUIs: `utils/theme.app()` sets `flyclops_mark.png` as the window icon. `favicon.png` and `flyclops_mark.png` are
  the lens mark (2026-12-01). The old purple/amber `docs/assets/favicon.svg` was removed.
