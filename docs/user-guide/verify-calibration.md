# Verifying a calibration

<span class="lvl lvl-user">TECHNICIAN</span>

!!! user "In plain words"
    A calibration can go stale: someone bumps the camera, refocuses the projector, or the projector
    ages. **Verification** checks the calibration that experiments currently use against the rig as it
    is *now*, without changing anything.

It takes about 5 minutes and ends with either **CALIBRATION VALID** or **RECALIBRATION NEEDED**, plus
a report file. If it fails, the report says which part failed, and that tells you whether you need a
full recalibration or just one part of it.

```bash title="Check the active calibration"
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
~/mambaforge/envs/flyclops-zero/bin/python scripts/calibrate.py --verify
```

```bash title="Check another calibration (store id, unique prefix, or a file)"
python scripts/calibrate.py --verify --calibration 20261130-111311
```

Without `--calibration`, the active calibration is checked (the one runs use; see
[Managing calibrations](calibrations.md)). The same wizard window opens (see
[The window](calibration-wizard.md#the-window)), with six pages. Nothing is ever written to the
calibration or to `config.yaml`; the only outputs are a report JSON, stored with the calibration it
checked, and the usual log in the store's `logs/`.

!!! tip "When to verify"
    The [run console](run-console.md#the-calibration-line) shows the last verification of the active
    calibration on its setup page. **Orange** (never verified, or the last passing check is more than
    14 days old) or **red** (the last check failed): run `--verify`.

## The six pages

| Page | Physical state | Check | Pass |
|---|---|---|---|
| 1. Verify: setup | – | ROI in `config.yaml` = ROI of the calibration | identical width, height, offset |
| 2. Verify: arena position | camera **IR**, backlight **on** (wizard) | IR arena edge vs the calibration's coating edge | centre and radius within **1 mm** |
| 3. Filters & glare | camera and projector **polariser**, backlight off | (setup only: exposure, glare) | – |
| 4. Verify: projection accuracy | both **polariser** | centred chessboard, held-out lattice, radial grid, multi-scale chessboards | see [thresholds](#what-each-check-means) |
| 5. Verify: uniformity | projector **none**, camera polariser | corrected fields at 100/75/50/25/10 % and gradients | CV ≤ 1 % from 25 %, ≤ 2 % at 10 %, gradients ≤ 1.5 % from 50 % drive (blue ≤ 2 % for now) |
| 6. Verify: report | – | summary, **Save report** | – |

### 1. Verify: setup

<figure markdown="span">
  [![Verify setup page](../assets/screenshots/verify/v1_setup_ann.png){ loading=lazy width="800" }](../assets/screenshots/verify/v1_setup_ann.png)
  <figcaption>① the calibration being checked and its map method ② ROI verdict. <i>Click the image to enlarge.</i></figcaption>
</figure>

**What to do:** read the two lines and press **Next**.

- The first line names the calibration: its store id and status, e.g. `20261130-115414-ff (active)`
  (a file outside the store shows its file name).
- `ROI: PASS — ROI matches calibration` is good.

The camera ROI is taken from the calibration itself whenever it records one, so a **FAIL** is rare. It
means a `--set camera.…` override, or a file that does not record its ROI, e.g.:

```text
camera ROI offset (256, 8) != calibration offset (260, 8); for a calibration in the store the ROI comes from it (check --set camera.offset_*); for a file outside the store fix config.yaml camera.offset_x/offset_y; or recalibrate
```

If the camera was moved and the ROI changed on purpose, recalibrate.

### 2. Verify: arena position

<figure markdown="span">
  [![Verify arena page](../assets/screenshots/verify/v2_arena_ann.png){ loading=lazy width="800" }](../assets/screenshots/verify/v2_arena_ann.png)
  <figcaption>① Auto exposure (IR) ② Check arena ③ verdict ④ red: the calibration's machined rim (arena circle) ⑤ green: the edge detected now (the coating edge, slightly smaller). <i>Click the image to enlarge.</i></figcaption>
</figure>

**What to do**

1. Turn the camera filter to **IR** (the wizard switches the backlight on).
2. Press **Auto exposure (IR)**, then **Check arena**.
3. Good: `PASS — arena centre 0.01 mm from calibration, radius +0.00 mm` (real rig, 2026-11-30).

The detection takes the per-pixel maximum of 10 frames, so a walking fly does not disturb it.
**If it fails** (`FAIL`, centre or radius more than 1 mm off, or `arena edge not found`): the arena, camera
or ROI moved. Run [`check_arena.py`](#check_arenapy-in-brief) to see by how much; recalibrate.

### 3. Filters & glare

Same page as [wizard step 4](calibration-wizard.md#step-4-filters-glare). Turn **both** filters to
**polariser**, press **Auto exposure**, check glare is gone, **Check projector visibility**, **Next**.
In verify mode the page starts with the **calibration exposure stored in the calibration file**
(log `calibration exposure from the calibration file: 16720 us (1.00 projector frames)`).

### 4. Verify: projection accuracy

<figure markdown="span">
  [![Verify projection page](../assets/screenshots/verify/v4_projection_ann.png){ loading=lazy width="800" }](../assets/screenshots/verify/v4_projection_ann.png)
  <figcaption>① Check projection ② show held-out / radial / chessboards ③ centred chessboard ④ held-out lattice ⑤ radial grid ⑥ multi-scale chessboards. Right: held-out lattice errors × 50. <i>Click the image to enlarge.</i></figcaption>
</figure>

**What to do:** press **Check projection** (about 15 s) and read the four lines. All patterns are drawn
in camera space and projected through the calibration exactly as experiments are.

### 5. Verify: uniformity

<figure markdown="span">
  [![Verify uniformity page](../assets/screenshots/verify/v5_uniformity_ann.png){ loading=lazy width="800" }](../assets/screenshots/verify/v5_uniformity_ann.png)
  <figcaption>① Check uniformity ② verdict with the corrected CV per colour and level. <i>Click the image to enlarge.</i></figcaption>
</figure>

**What to do:** projector filter → **none** (camera stays on polariser), press **Check uniformity**
(about 2–3 minutes). A calibration without a flat-field gives `n/a — calibration has no flat-field correction`,
which does not fail the report. An old power-law flat-field is checked the same way and its message
starts with `[powerlaw]`; it usually fails at mid levels ([convert or re-measure it](#old-power-law-flat-fields)).
You can skip this page (press **Next**); uniformity then simply does not appear in the report.

### 6. Verify: report

<figure markdown="span">
  [![Verify report page](../assets/screenshots/verify/v6_report_ann.png){ loading=lazy width="800" }](../assets/screenshots/verify/v6_report_ann.png)
  <figcaption>① overall verdict ② one row per check ③ <code>multiboard: n/a</code> (advisory, never fails) ④ Save report ⑤ Close. <i>Click the image to enlarge.</i></figcaption>
</figure>

**CALIBRATION VALID** needs: `roi`, `arena`, `projection` and `heldout` were all run, and **no check
failed** (radial and uniformity count when run; multiboard is advisory). Otherwise **RECALIBRATION
NEEDED** (and the log names any required check that was not run: `verification incomplete: [...] not run`).

Press **Save report**: `<id>/verify/verify_<YYYYMMDD_HHMMSS>.json` in the calibration store, recorded in
the registry for that calibration (log `verification recorded for <id>`; the run console's Calibration
line shows it from then on). On the simulated rig the report goes to a temp folder
(`/tmp/flyclops-verification/`, `_sim` appended). Then **Close**. Put the filters back for experiments (camera IR, projector red/none).

??? tech "Under the hood: the pages"
    `VERIFY_PAGES` in `src/flyclopszero/calibration/gui.py`: `VSetupPage`, `VArenaPage` (backlight on,
    projector black, experiment exposure), the wizard's `FilterPage`, `VProjectionPage`,
    `VUniformityPage`, `VReportPage`. Each page writes its result into the window's `vreport` dict under
    its report key. `VReportPage.enter()` sets `overall_pass = not missing and no "pass": false`, where
    `missing` are the required keys `roi`, `arena`, `projection`, `heldout` with no verdict (an advisory
    `pass: null` never fails it). **Save report** finds the checked file in the store by its sha1, writes
    `<id>/verify/verify_<time>.json` and calls `CalibrationStore.add_verification()`; a file not in the
    store gets its report in `calibrations/verification/` under the repository.

## What each check means

| Report key | Check | Pass when | Typical good value (real rig 2026-11-30) |
|---|---|---|---|
| `roi` | camera ROI in use vs calibration (taken from it when it records one) | identical | `ROI matches calibration` |
| `arena` | IR edge (max of 10 frames) vs the calibration's coating circle | centre offset ≤ 1 mm and \|radius difference\| ≤ 1 mm | 0.01 mm, +0.00 mm |
| `projection` | centred anti-aliased 12 × 12 chessboard, corners vs where they were drawn | RMS ≤ 0.15 mm and max ≤ 0.3 mm | RMS 0.055, max 0.107 mm |
| `heldout` | dot lattice between the fitted dots, to 1 mm inside the coating edge | RMS ≤ 0.1 mm, p95 ≤ 0.2 mm, missing + over-0.3 mm dots ≤ max(1, 1 %) | RMS 0.035, p95 0.056, 708/708 dots |
| `radial` | rings every 5 mm + spokes every 30°, ~2000 samples | RMS ≤ 0.15 mm, p95 ≤ 0.3 mm, ring 1 mm inside the coating edge within ±0.15 mm (≥ 30 samples) | RMS 0.034, p95 0.067, edge ring +0.020 mm |
| `multiboard` | 19 chessboards, centre to edge | **advisory** (`pass: null`; `advisory_pass` = RMS ≤ 0.15 mm, worst board median ≤ 0.3 mm, ≥ 18/19 boards) | 19/19, RMS 0.076 mm |
| `uniformity` | corrected fields at 5 levels + x/y gradients, per colour | CV ≤ 1 % (≥ 25 %), ≤ 2 % (10 %), gradient CV ≤ 1.5 % (bands ≥ 50 % drive; blue ≤ 2 % for now, see [the blue note](../technical/uniformity.md#verification)) | see below |

The held-out line also splits the error into **shift**, **scale at the rim**, **rotation at the rim** and
**remainder**. Large shift/scale/rotation with a small remainder means the projector image moved as a
whole (heat, bumped focus ring, moved mirror); a large remainder means the map itself is wrong.

??? tech "Under the hood: which code runs each check"
    Verify mode is the wizard window built with verification pages only (`scripts/calibrate.py --verify`,
    pages in `src/flyclopszero/calibration/gui.py`), driving the same `CalibrationEngine`
    (`src/flyclopszero/calibration/procedure.py`) on the **saved** calibration instead of a new one:

    | Report key | Engine method | Notes |
    |---|---|---|
    | `roi` | `CalibrationEngine.check_roi(cal, cam_cfg)` | same rule as `Calibration.check_camera_roi`, which also guards every run |
    | `arena` | `check_arena(cal, n_frames=10, tol_mm=1.0)` → `ir_coating_edge()` | max-of-frames IR edge fit, the same detector as the in-run `arena_check` |
    | `projection` | `check_projection(tol_rms_mm=0.15, tol_max_mm=0.3)` | anti-aliased board drawn in camera space through `proj_to_cam`, like the renderer |
    | `heldout`, `radial`, `multiboard` | `heldout_check()`, `radial_grid_check()`, `multiboard_check()` (bundled by `verify_all()`) | `verify_all()["pass"]` = held-out **and** radial; multi-scale boards only warn |
    | `uniformity` | `verify_uniformity()` → `uniformity.verify()` | fields generated by `uniformity.FlatField` exactly as the shader renders them |

    Thresholds, simulator floors and the maths are in
    [Calibration internals → Verification suite](../technical/calibration.md#verification-suite) and
    [Illumination uniformity](../technical/uniformity.md).

## Reading the report JSON

Real report from the rig, `20261130-113202-ff/verify/verify_20261130_113648.json` in the store (excerpt;
long lists shortened with `…`). It checked `20261130-113202-ff`, the uniformity update that was replaced
by today's active `20261130-115414-ff`. (The report predates the calibration store, so its `"calibration"`
field still shows the old repository path; the migration moved it into the store entry it checked. A report
saved now names the store file, `…/<id>/calibration.h5`, and also carries `"calibration_id"`.)

```json title="verify_20261130_113648.json (excerpt)"
{
  "calibration": "calibrations/calibration_20261130_111311_ff_20261130_113202.h5",
  "roi": { "pass": true, "message": "ROI matches calibration" },
  "arena": {
    "pass": true,
    "center_offset_mm": 0.008880897602851942,
    "radius_diff_mm": 0.0034687499230143287,
    "detected_center": [1022.1393853701933, 1024.318398162479],
    "detected_radius": 937.1217667844913,
    "message": "arena centre 0.01 mm from calibration, radius +0.00 mm"
  },
  "projection": {
    "pass": true, "rms_px": 0.7045577463371836, "max_px": 1.3752926777309038,
    "rms_mm": 0.05458290686080914, "max_mm": 0.10654552096715336,
    "message": "projection error RMS 0.055 mm, max 0.107 mm"
  },
  "heldout": {
    "method": "active", "n": 708, "n_targets": 708, "n_missing": 0,
    "rms_mm": 0.03523270559332447,
    "decomposition": { "shift_mm": [0.0001, -0.0053], "scale_ppm": 539.8, "rotation_mrad": -0.007,
                       "scale_at_rim_mm": 0.0389, "rotation_at_rim_mm": -0.0005, "residual_rms_mm": 0.0202 },
    "worst_at_mm": [-25.2, -27.8],
    "p95_mm": 0.05607228307097024, "max_mm": 0.1909288427907079,
    "outer_radius_mm": 70.99644286776191,
    "rms_by_radius_mm": { "0-10": 0.016, "10-20": 0.0194, "20-30": 0.0217, "30-40": 0.0368,
                          "40-50": 0.0302, "50-60": 0.0388, "60-70": 0.0397, "70-80": 0.0399 },
    "n_over_max": 0, "pass": true,
    "message": "held-out lattice: RMS 0.035 mm, p95 0.056, max 0.191 mm at (-25.2, -27.8) mm (708/708 dots, 0 missing, out to 71.0 mm); of which shift [0.0001, -0.0053] mm, scale +0.039 mm at the rim, rotation -0.001 mm at the rim, remainder 0.020 mm"
  },
  "radial": {
    "n_ring_samples": 1918, "n_spoke_samples": 144,
    "radial_rms_mm": 0.0353, "tangential_rms_mm": 0.0198,
    "p95_mm": 0.0670, "max_mm": 0.1756,
    "boundary_mean_mm": 0.0200, "edge_ring_ok": true,
    "per_ring_rms_mm": { "5": 0.0286, "10": 0.0279, "…": "…", "65": 0.0440, "edge-1mm": 0.0520 },
    "rms_mm": 0.0345, "pass": true,
    "message": "radial grid: RMS 0.034 mm (rings 0.035, spokes 0.020), p95 0.067 mm, ring 1 mm inside the coating edge +0.020 mm (n=137); 2062 samples"
  },
  "multiboard": {
    "boards_found": 19, "rms_mm": 0.0759, "worst_board_median_mm": 0.1298,
    "pass": null, "advisory_pass": true,
    "message": "multi-scale chessboards: 19/19 boards, 283 corners, RMS 0.076 mm, p95 0.143, max 0.240 mm"
  },
  "uniformity": {
    "pass": false,
    "mode": "lut",
    "gradient": { "blue": { "cv": 0.017156136701954497, "cv_x": 0.0161, "cv_y": 0.0172,
                            "cv_by_drive": { "0.1-0.25": 0.05956, "0.25-0.5": 0.01966, "0.5-0.75": 0.01825, "0.75-1": 0.00654 },
                            "stray": 0.027714151791528918 }, "…": "…" },
    "per_level": { "blue": { "0.75": { "cv": 0.012101889587938786, "rel": 0.6764, "rel_expected": 0.6682, "…": "…" }, "…": "…" } },
    "message": "FAIL: blue 75% CV 1.21% > 1%; blue gradient CV 1.72% > 1.5% | corrected CV red: 100% 0.42%, 75% 0.15%, 50% 0.19%, 25% 0.11%, 10% 0.37%, gradient 1.40% | green: 100% 0.26%, 75% 0.38%, 50% 0.12%, 25% 0.15%, 10% 0.30%, gradient 1.36% | blue: 100% 0.30%, 75% 1.21%, 50% 0.58%, 25% 0.19%, 10% 0.35%, gradient 1.72%"
  },
  "overall_pass": false
}
```

How to read it:

- `calibration`: the file that was checked. Reports saved since the store exists (2026-11-30) also have
  `calibration_id`, the store id (this one predates it, so it names the old repository path).

- Start with **`overall_pass`**, then find the key with `"pass": false`. Here geometry is excellent
  (held-out 0.035 mm, radial 0.034 mm) and only **uniformity** failed: blue at 75 % drive (CV 1.21 % > 1 %)
  and the blue gradient (1.72 % > 1.5 %).
- `per_level.<colour>.<level>`: `cv` (spread across the arena, 0.012 = 1.2 %), `min_over_max`, `p1`/`p99`,
  `rel` (light at that level relative to 100 %, measured) next to `rel_expected` (what the stored
  response table predicts). Close numbers mean the response table is right.
- `gradient.<colour>`: `cv` = worse of `cv_x` and `cv_y` (bands of equal drive from 50 % up);
  `cv_by_drive` per band (the dim bands are reported, not judged); `stray` = stray light as a fraction of
  full-drive light (here 2.8 %), which no flat-field can remove.
- `heldout.rms_by_radius_mm`: where in the arena the error is (centre vs edge).
- Distances are in mm unless the key says px, ppm or mrad; `cv`, `rel`, `stray` and the `p1`/`p99` levels are fractions (0.01 = 1 %).

```bash title="Quick look at the latest report (any calibration in the store)"
python - <<'EOF'
import glob, json, os
p = max(glob.glob("/mnt/sda1/FlyCLOPS-rig/calibrations/*/verify/verify_*.json"), key=os.path.basename)
d = json.load(open(p))
print(p, "overall_pass:", d.get("overall_pass"))
for k, v in d.items():
    if isinstance(v, dict) and "message" in v:
        print(f"  {k:11s} {str(v.get('pass')):5s} {v['message'][:110]}")
EOF
```

`python scripts/calibrations.py show [ID]` lists a calibration's recorded verifications (time,
`overall_pass`, pass/fail per check, the uniformity message) without opening the reports.

??? tech "Under the hood: how the report is made and stored"
    - `VReportPage.enter()` (`calibration/gui.py`) sets `overall_pass`: true only if `roi`, `arena`, `projection`
      and `heldout` all ran and no check has `"pass": false`. `"pass": null` (always `multiboard`, whose result
      moves to `advisory_pass`) does not count.
    - **Save report** writes `verify_<YYYYmmdd_HHMMSS>.json` into `<id>/verify/` of the store entry whose SHA-1
      matches the checked file (`find_sha1`); a file outside the store goes to `calibrations/verification/`, a
      simulated one to `<tmp>/flyclops-verification/`.
    - `CalibrationStore.add_verification()` then appends a summary to `registry.json` (time, file,
      `overall_pass`, each check's `pass`, the first 300 characters of the uniformity message).
    - The run console's Calibration line reads only the last of these (`calibration_status()`): red if
      `overall_pass` is false, orange if older than 14 days.

## What to do when it fails

| Failed check | Likely cause | Action |
|---|---|---|
| `roi` | a `--set camera.…` override, a file without a recorded ROI whose `config.yaml` fallback differs, or camera moved and ROI re-chosen | Drop the override / fix `config.yaml`, or full [calibration](calibration-wizard.md) |
| `arena` | Arena, camera or mirror moved | Full calibration |
| `projection` / `heldout` / `radial`, with large **shift/scale/rotation** | Projector image moved (bumped, focus ring turned, heat right after bright use) | Wait 5 min with the projector dark and re-run `--verify`; if still failing, full calibration |
| `projection` / `heldout` / `radial`, large **remainder** or one bad region | Map no longer fits; dirt or a fly on a dot | Clean the arena, re-run; then full calibration |
| `… not visible (filters / exposure?)` | Filters not on polariser, glare | Fix filters (page 3) and re-run the page |
| `uniformity` only | Projector light pattern changed (lamp ageing, picture mode) | `python scripts/calibrate.py --uniformity` ([details](calibration-wizard.md#re-measuring-only-part-of-a-calibration)), then `--verify` again |
| `uniformity`, message starts with `[powerlaw]` | Old flat-field model | [Convert or re-measure](#old-power-law-flat-fields) |
| `multiboard` advisory false | Small boards are sensitive to projector defocus | Check projector focus; not a failure on its own |

More symptoms: [Troubleshooting](troubleshooting.md).

??? tech "Under the hood: re-measuring after a failure"
    - `--uniformity` and `--edges` open only those pages for the active calibration (or `--calibration ID`). The
      result is a **new** store entry (`ff` / `edges`) whose parent is the checked one
      (`CalibrationEngine._store_result`); the maps are unchanged.
    - Projector heat: bright full fields grow the image ~0.08 mm at the rim within 30 s and shift it ~0.1 mm over
      ~3 min (real rig, 2026-11-27). The engine records when it last showed one (mean drive > 0.6) and
      `wait_for_cool_projector()` keeps the projector black for up to 240 s before registration.
    - A failing `roi` uses the same rule as `Calibration.check_camera_roi`, which also refuses every Basler run
      with that mismatch.
    - Details: [Calibration internals → Projector heat](../technical/calibration.md#projector-heat-and-the-cool-state-wait).

## `check_arena.py` in brief

A 10-second camera-only check of the arena position, with the camera on **IR** and the backlight on:

```bash
python scripts/check_arena.py [--frames 30] [--image path.png] [--save overlay.png]
```

It prints the calibration's coating edge, the detected edge and the offset in mm, then `OK` or
`WARNING: arena does not match the calibration (moved arena / camera ROI / stale calibration) -> recalibrate`
(tolerance 1 mm; exit code 2 if the centre is more than 1 mm off). The same check runs automatically at
the start of every experiment (`arena_check` event). Full description:
[Focus, live view & arena check](focus-live-view.md).

??? tech "Under the hood"
    `scripts/check_arena.py`: per-pixel max of `--frames` frames, then `detect_arena_edge()`
    (`calibration/legacy_method.py`) against the calibration's coating circle. Exit codes 0, 2 (centre
    more than 1 mm off) and 1 (no image or edge). Details:
    [Focus, live view & arena check → Arena check](focus-live-view.md#arena-check).

## The older command-line calibration: `scripts/run_calibration.py`

The pre-wizard procedure, a step-for-step port of the legacy FlyProjection calibration with terminal
prompts and OpenCV click windows. It is kept for parity checks and as a fallback; **use the wizard for
real calibrations.** It builds only the legacy maps (18 markers, `distortion` / `homography`), not the
dense map, and has no uniformity step.

```bash
python scripts/run_calibration.py                 # interactive, real rig
python scripts/run_calibration.py --auto-markers  # detect the 18 projected dots instead of clicking
python scripts/run_calibration.py --simulate      # full dry run on a synthetic rig
```

Steps:

1. Click ≥ 5 points on the lit projector arena edge (right click undoes, Enter finishes).
2. Click the projected circle's edge in the camera image (≥ 4, `q` finishes).
3. Click the numbered marker dots in order (or `--auto-markers`).
4. AprilTag + chessboard → `H_refined`.
5. Legacy maps.
6. A camera-space chessboard projected through each map, error in px and mm; the better map is chosen.

It asks you to switch the camera IR filter **off** first and refuses to continue if the camera cannot see
the projector.

Options: `--detail` (6), `--squares` (20), `--exposure-us` (legacy 40000; config key
`calibration.exposure_us`), `--interpolation cubic|linear`, `--ransac`, `--method auto|distortion|homography`,
`--reuse-from F`, `--activate`, `--out F`.

Where the result goes:

- Into the [calibration store](calibrations.md) as a `full` entry: `candidate`, or `active` with `--activate`.
- Without `--out` the file is staged in the store's `.incoming/` and **moved** into the store
  (simulated: `/tmp/flyclops-calibrations-sim/`, never stored).
- With `--out` the file stays there and a copy is stored.
- Nothing is written into the repository's `calibrations/` (only on a machine without a store, as a
  fallback). It does not edit `config.yaml`.

??? tech "Under the hood"
    `scripts/run_calibration.py` drives `src/flyclopszero/calibration/legacy_method.py` (`L`): circle
    fits, AprilTag and chessboard homographies, and the legacy residual maps, composed into one
    projector→camera map. It writes the file with `calibration/model.py: save_calibration()` and stores it
    with `CalibrationStore.add(out, "full", status="active" | "candidate")`.

## Importing a legacy calibration

To use the old FlyProjection rig's calibration (its `rig_config.json`) in FlyCLOPS-Zero:

```bash
python scripts/compatibility/import_legacy_calibration.py \
    /mnt/sda1/Rishika/FlyProjection/configs/rig_config.json \
    legacy_<date>.h5 [--method distortion|homography|none]
python scripts/calibrations.py add legacy_<date>.h5 --kind imported [--activate]
```

It reads the legacy file only (never modifies it) and writes a native calibration: the composed
projector→camera map, arena circle, the camera ROI offset and both exposures, and the legacy markers.
It has **no coating edge and no flat-field**, so stimuli are masked to the legacy arena circle and are not
brightness-corrected. `legacy_20260204.h5` was made this way (Feb 2026, ROI 268, 12); it is stored as
`20260204-000000-imported`. The import itself only writes the file; `calibrations.py add` puts it in the
store (with `--activate`, runs use it, with its own camera ROI and exposure). Then run `--verify`.

??? tech "Under the hood"
    `scripts/compatibility/import_legacy_calibration.py` reads `rig_config.json`, composes the chosen
    legacy maps (`--method`) into one projector→camera backward map with
    `calibration/model.py: compose_maps()`, and writes a `Calibration` with `save_calibration()`.
    Without `coating_*` attrs, `Calibration.mask_*` falls back to the arena circle.

## Old power-law flat-fields

Calibrations from before 2026-11-30 store the flat-field as a per-pixel power law (`flatfield` +
`flatfield_gamma`). That model is exact only at **full** drive; the renderer still loads it but logs a
warning that it is uniform at full drive only, and `--verify` usually fails it at mid levels.

Best: re-measure with `python scripts/calibrate.py --uniformity`. Quick conversion without the rig:

```bash
python scripts/convert_flatfield.py 20261128-142447-full [--out F] [--activate]   # store id or file
```

This stores a **new** calibration of kind `converted` whose parent is the source (the source is never
modified), or writes `--out` instead, with the response-table model built from the file's own stored
measurement. It is exact at full drive and
model-based below (the old files measured the response only from 25 % drive). It prints the minimum gain
per colour and the response at 10/25/50/75 %. `--activate` makes the converted calibration the active one.
It refuses files that already have the new model, have no flat-field, or lack `uniformity_response`.

??? tech "Under the hood: the two flat-field models"
    - `Calibration.flatfield_mode` (`calibration/model.py`): `lut` when the file has the `flatfield_gain` and
      `flatfield_response` datasets, `powerlaw` when it has `flatfield` plus the `flatfield_gamma` attribute.
    - The renderer loads either (`projection/gl_renderer.py`, shader `use_flat` 1 = power law, 2 = table);
      `processes/renderer_process.py` logs `flat-field correction: OLD power-law model - uniform at full drive only…`.
    - `scripts/convert_flatfield.py` builds the table with `uniformity.FlatField.from_powerlaw()` from the file's
      `uniformity_response` (at `uniformity_levels`, or the old wizard levels 0.25–1.0), renames the old dataset
      to `flatfield_powerlaw_old`, and stores the copy with `CalibrationStore.add(…, "converted", parent=…)`.
    - It exits with `already has the response-table flat-field`, `has no flat-field to convert`,
      `has no measured response (uniformity_response)`, or when `--out` already exists.

## Calibration files

Calibrations live in the **calibration store**, `/mnt/sda1/FlyCLOPS-rig/calibrations/`, not in the
repository: one folder per calibration (`calibration.h5`, `wizard.log`, `verify/`), a `registry.json`
with status, parent, notes and verifications, and exactly one **active** calibration, which runs use.
The full description (ids, kinds, statuses, the `scripts/calibrations.py` command line, the 2026-11-30
migration and `_attic/`) is on [Managing calibrations](calibrations.md). In short:

- Every save is a **new** entry (`full`, `edges`, `ff`, `converted`, `imported`); stored files are never
  modified. Activating never edits `config.yaml`.
- Every run copies its calibration into the session folder (`calibration.h5`, SHA-1 checked) and records
  its id in `session.json`; every stage loads that copy.
- **Never delete** a stored calibration (old data was recorded with it): mark it `rejected`.
- The old `calib.h5` (Sep 2025) is stored as `20250909-135711-imported`, status `rejected`.

??? tech "Under the hood: inside `calibration.h5`"
    - Written by `calibration/model.py: save_calibration()`, read by `load_calibration()`; `Calibration.sha1` is
      the SHA-1 of the file's bytes.
    - Datasets: `proj_to_cam` (projector height × width × 2, float32, the backward map into camera px) and the
      flat-field (`flatfield_gain` + `flatfield_response`, or the old `flatfield`).
    - Attributes: `camera_size`, `arena_center_px` / `arena_radius_px` / `arena_radius_mm` (machined rim),
      `coating_center_px` / `coating_radius_px` (sprayed coating; stimuli are clipped to it), `method`,
      `camera_offset_x/y`, `experiment_exposure_us`, `calibration_exposure_us`.
    - A legacy `calib.h5` (no `proj_to_cam`) is converted on load: `H_refined_mapx/y` composed with
      `H_projector_distortion_corrected_<method>_map*` (`rig.calibration_method`).
    - Full layout: [Calibration internals → File format](../technical/calibration.md#file-format).

## See also

- [Calibration wizard (GUI)](calibration-wizard.md) · [Managing calibrations](calibrations.md)
- [Focus, live view & arena check](focus-live-view.md)
- [Calibration internals](../technical/calibration.md) and [Illumination uniformity](../technical/uniformity.md)
- [Renderer stage](../technical/renderer.md) (how a calibration is loaded and applied)
- [Configuration keys](../reference/configuration.md) · [Command line](../reference/cli.md)
- [Troubleshooting](troubleshooting.md)
