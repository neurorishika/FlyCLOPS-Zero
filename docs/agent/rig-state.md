# Rig state

Facts about the physical rig that change over time. Update this file when the rig changes (new calibration, camera
moved, data moved).

## Hardware

- Basler camera (5GigE, IR backlight on a Kasa plug), sensor 2472×2064, 2048² ROI, ~108 fps.
- Arena (operator, 2026-12-01): the **V2 simple plate**, machined white Delrin 150 (Xometry), 207.8 × 177.8 ×
  7.58 mm, a 2.5 mm deep dish (rim r 75 mm, flat floor r 55 mm), 5.08 mm sheet; glass lid McMaster 8476K17;
  floor coated with white Plasti Dip (coating edge ≈ r 72.6 mm; two circles: [calibration.md](calibration.md)).
  Plate + glass slide into the printed Body from its open side.
- CAD of the rig as built = Onshape document FlyCLOPS, **named version `V2-SimpleArenaPlate`** (2025-02-13). The
  live "Main" workspace has the V3 deep-dish agar arena (not in use) and a camera ≈ 44 mm lower; the docs export
  the version (`docs/tools/onshape_export.py`, `fabrication_files.py`). Hardware docs: `docs/hardware/`, BOM master
  `docs/assets/hardware/bom/rig_bom.csv`.
- IR backlight (operator, 2026-12-01): Waveform Lighting 850 nm strip 7041.850.5M (12 V, 14 W/m) stuck on the
  laser-cut white acrylic LED Base under the Body, Maxmoral 12/24 V dimmer, switched by the Kasa plug.
  Layout: 16 strips × 175 mm (7 × 25 mm cut segments) along the long edge, 0.5 mm gaps, first strip ≈ 1 cm from
  the edge = 2.8 m, ≈ 3.3 A at 12 V; fed by a lab 12 V 5 A adapter. The dimmer's listing says 2 A max.
- Mechanical (operator, 2026-12-01): arena = 4 × #8-32 screws through Body, LED Base and breadboard, fender washer +
  nut underneath; glass Ø 3 mm hole drilled in-house; cage uprights fixed with XE25T1 T-nuts + 1/4"-20 screws, cut
  top rails tapped 1/4"-20; camera heat sink → XT34HP 1/4"-20, XT34RL2 → BA2R M3; LightCrafter → TR3 1/4"-20 into its
  baseplate; Adapter bar aluminium with M4 screws + nuts. The breadboard stands on the lowest rack of an insect
  incubator. Projector position is set by eye (whole arena in view and covered), not measured.
  Filter wheels: clamp fit, no screws; camera rotor Ø 128 mm (same part in V2 and Main) with 3 × Ø 50.9 mm pockets
  for the Ø 50 mm filters.
- Projector: TI DLP LightCrafter 4500 (EKB DLPCR4500EVM), 1280×800 at 59.81 Hz on DP-1 via a DP → HDMI adapter
  and a Mini-HDMI cable.
- LED panel: two WS2812B 8 × 32 matrices (the LED ring) via `LEDClient.py` on flyprojection-server (Raspberry Pi 4,
  8 GB, headless, 64 GB card; 2 GB is enough). LEDs on a lab 5 V 4 A adapter (rating assumed, see the BOM).
- Host: i9-14900K (CPU layout: [performance.md](performance.md)), RTX 6000 Ada.

## Paths

| what | where |
|---|---|
| run data | `/mnt/sda1/FlyCLOPS-data/` (`config.yaml: data_dir`; moved 2026-11-30) |
| calibration store | `/mnt/sda1/FlyCLOPS-rig/calibrations/` (`<rig.state_dir>/calibrations/`) |
| legacy rig code (read-only) | `/mnt/sda1/Rishika/FlyProjection` |
| recorded legacy sessions | `/home/rutalab/chidera/...` (Feb–May 2026) |

Run data and the calibration store are on one disk: back them up. To delete by hand: `<data_dir>/_attic/` (2025
folders, legacy `order_history/`) and the store's `_attic/`.

## Active calibration: `20261130-115414-ff`

Store id; was `calibration_20261130_111311_ff_20261130_115414.h5`, 2026-11-30.

- Geometry from the wizard run `20261130-111311-full`: ROI (260, 8); experiment exposure 8091 µs; map `dense`;
  held-out lattice RMS 0.022 mm, radial grid 0.034 mm. `--verify` 11:36: held-out 0.035 mm, radial 0.034 mm, arena
  0.01 mm.
- Flat-field: response-table model, measured with the projector filter **none**, camera on the polariser, 19 levels
  4–100 %.
  - Corrected CV at 100/75/50/25/10 %: red 0.34/0.54/0.53/0.32/0.53 %, green 0.29/0.27/0.33/0.38/0.48 %, blue
    0.32/0.36/0.52/0.41/0.45 % (uncorrected 2.4 / 1.9 / 1.6 %).
  - Gradients (same drive → same light, bands ≥ 50 %): red 0.96 %, green 0.94 %, **blue 1.62 % (limit 1.5 %: accepted
    by the operator for now)**. Stray light 2.4–2.8 % of full drive.
  - Blue's pattern changes with drive level (separability 1.06 % at 60 %, in all three measurements; red 0.26 %,
    green 0.14 %): one gain map cannot be exact at every blue level, and refining traded blue levels against each
    other (75 %: 0.36 → 1.21 %). See [open-items.md](open-items.md).

## Calibration history

- **Superseded 2026-11-30: `20261128-142447-full`** (`calibration_20261128_142447.h5`; real-rig wizard run,
  2026-11-28 14:24; old power-law flat-field, measured through the projector polariser). ROI (260, 8), experiment
  exposure 8713 µs, calibration exposure 16 720 µs (one projector frame), map `dense`.
  - Arena = machined rim, 10 marker points (fit 0.24 mm RMS): r 968.3 px (0.0775 mm/px). Coating edge r 937.4 px =
    72.61 mm, 0.15 mm off the rim centre.
  - Dense: 661/661 dots, CV error 0.016 mm. Held-out lattice 708/708: RMS 0.023 mm, p95 0.037, max 0.184. Radial
    grid RMS 0.037 mm (p95 0.070), ring inside the coating −0.023 mm. Multi-scale chessboards 19/19: RMS 0.063 mm,
    p95 0.117. All pass.
  - Uniformity CV before → after correction: red 3.06 → 0.29 %, green 1.90 → 0.26 %, blue 1.43 → 0.25 % (wizard
    measurement; a real-rig `--verify` and the photometer check were never done).
- **Superseded 2026-11-28:** `calibration_20261127_193719_ff.h5` (ROI 256, 8; 9200 µs), `_213028`, `_215457`.
  - `_193719_ff` (active from 2026-11-27 19:37): map `dense`. Arena = machined rim from 10 auto-found dots: r 969.1 px
    (0.0774 mm/px), dot scatter 0.25 mm RMS. Coating edge r 937.6 px = 72.57 mm (stimulus mask, arena check).
  - Dense: 661/661 dots, held-out error 0.017 mm. Chessboard check: dense 0.11–0.13 mm, homography 0.18, legacy
    distortion 0.23. Radial grid: dense 0.043–0.057 mm RMS (p95 ≤ 0.11), coating ring −0.08 mm vs IR edge; the other
    maps 0.09–0.13.
  - `_ff` = the saved file with its flat-field rebuilt from `uniformity_profile`. The operator had set 0.5 mm
    smoothing (now min 2 mm), and specular glare had been "corrected" (green/blue dimmed to 0.72–0.75 in one spot).
    The rebuilt correction is 3 mm, with glare rejected before smoothing and blended softly; min gain red 0.89, green
    0.93, blue 0.95. Uniformity before: CV red 3.1 %, green 1.9 %, blue 1.5 %.
- **Superseded 2026-11-27:** `calibration_20261127_184613[_edge].h5`. Its arena was the coating edge, i.e. 3.3 %
  scale error.
- **`20260204-000000-imported`** (`legacy_20260204.h5`): imported from the legacy `rig_config.json` (Feb 2026, ROI
  268, 12); the legacy-parity tests use it.
- **`20250909-135711-imported`** (old `calib.h5`, Sep 2025): rejected (stale).

## Arena position history

- 2026-11-27, real rig: a first check gave 8.3 mm off (full-sensor x = 1189). The camera was then adjusted, and by the
  wizard session (17:48) and `check_arena.py` (18:4x) the arena was back at x ≈ 1283 (legacy recordings: ≈ 1278).
  It was then 1.0 mm off the Feb calibration, with the ROI (268, 12) containing the whole arena; the wizard proposed
  ROI (260, 8), which the current calibrations use.
