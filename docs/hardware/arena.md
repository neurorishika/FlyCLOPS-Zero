# Arena

!!! user "In plain words"
    The flies walk in a **shallow round dish, 150 mm across and 2.5 mm deep**, machined into a white plastic
    (Delrin) plate. A **glass square** lies on top as a lid, so the flies have 2.5 mm of headroom. Under the plate,
    an **infrared LED strip** lights the arena from below so the camera can see the flies.

- The plate and the glass slide into the black printed housing (the **Body**) like a drawer, from the side where
  the Body wall is low. The uncovered end of the plate is the grip.
- A ring of LEDs (kept dark) stands around the arena.
- The software knows the arena by two circles: the **machined rim** (exactly 75 mm radius, sets the scale) and the
  slightly smaller **coating edge** (≈ 72.6 mm, where stimuli are cut off).

<div class="grid" markdown>

<figure markdown="span">
  ![Arena assembly, isometric](../assets/hardware/arena_iso.png){ loading=lazy width="440" }
  <figcaption>The arena assembly (V2). ① LED ring: the perforated cylinder carries the two LED matrices; ② Body
  (printed housing); ③ Arena Plate with the dish, under ④ the glass; ⑤ LED Base (acrylic) with the four corner
  feet.</figcaption>
</figure>

<figure markdown="span">
  ![Arena assembly, top view](../assets/hardware/arena_top.png){ loading=lazy width="440" }
  <figcaption>From above, as the camera sees it: the dish rim (outer circle) and the edge of the flat floor (inner
  circle) through the LED ring. The small dot at the left is the Ø 3 mm hole in the glass.</figcaption>
</figure>

</div>

## Side section

!!! user "In plain words"
    From the bottom up: the acrylic base with the infrared LEDs on it, a small air gap, the black printed housing,
    the white plate with the dish, the glass lid, and the LED ring around everything. The flies walk on the dish
    floor, under the glass.

The arena cut in half through its centre, showing how the layers stack up from the breadboard to the LED ring.

<figure markdown="span">
  ![Section through the V2 arena stack](../assets/hardware/fabrication/arena_v2_section.svg){ loading=lazy width="1000" }
  <figcaption markdown="span">Section through the arena centre, to scale, cut from the CAD meshes. From the bottom: the LED Base on
  the breadboard; a 5 mm gap for the IR LED strip (the Body stands on four Ø 15 mm feet at its corners); the Body,
  open at the right so the plate and glass slide in; the dished plate; the glass; the LED ring. ([open full
  size](../assets/hardware/fabrication/arena_v2_section.svg))</figcaption>
</figure>

??? tech "Under the hood: what the stack means for imaging"
    - The 850 nm strip shines up through the white Delrin plate, which spreads the light; the camera (IR longpass
      filter) sees a bright floor with dark flies, which the tracker thresholds (`tracker.threshold_value: 50`).
    - The calibration sets the experiment exposure so that this backlit arena reaches the median
      `camera.ir_target_level` (143), capped at `camera.max_exposure_us` (9200 µs, to keep ~108 fps).
    - The calibration registers projected dots on the coated floor, so the camera ↔ projector map holds for the
      floor the flies walk on; the glass lid sits 2.5 mm above it.
    - The four #8-32 × 1-3/4" screws pass through the LED Base (5 mm), the Body and the breadboard (12.7 mm), with a
      fender washer and nut underneath, so the arena cannot shift relative to the camera and projector.

## Parts

| Part (CAD name): what it does | Qty | Material; size from CAD (mm) | Vendor / source |
|---|---|---|---|
| **Arena Plate**: holds the flies; the dish rim is the machined rim (r 75 mm) | 1 | white Delrin 150; 207.8 × 177.8 × 7.58; dish Ø 150 × 2.5 deep, flat floor Ø 110, 5.08 mm sheet | Xometry CNC machining ($130.72 each, 2 ordered); [drawing](#arena-plate-drawing) |
| **Glass**: lid over the dish, rests on the rim face | 1 | borosilicate; 177.8 × 177.8 × 3.56 (1/8"), Ø 3 mm hole 80 mm from the centre, drilled in the lab (very slowly, cooled with mineral oil) | McMaster-Carr [8476K17](https://www.mcmaster.com/8476K17/) ($24.99) |
| **Body**: housing; the plate and glass slide into a 9.9 mm slot in its side walls | 1 | PLA; 243.6 × 192.8 × 57.1, four Ø 15 × 5 mm feet | 3D-printed in the lab |
| **LED Base**: base plate on the breadboard; carries the IR strip | 1 | white cast acrylic; 243.6 × 192.8 × 5.0 | laser-cut in the lab ([cut file](#fabrication-files)) |
| **IR LED strip**: the backlight, 850 nm, on the LED Base | 1 | 12 V, 14 W/m; not in the CAD | Waveform Lighting [7041.850.5M](https://store.waveformlighting.com/products/infrared-850-nm-ir-led-strip-light?variant=13726854578278) ($139 per 5 m) |
| **Led Array Support**: cylinder that carries the LED matrices | 1 | PLA; Ø 215.9, 87.6 high | 3D-printed in the lab |
| **Led Array Cap**: top ring of the LED cylinder | 1 | not set; Ø 222.3, 5.1 high | 3D-printed in the lab |
| **LED Array 1, LED Array 2**: LED ring, kept black by the software | 2 | 80 mm high, half the circumference each | WS2812B 8 × 32 flexible matrix, Amazon [B07P5TSKX8](https://www.amazon.com/dp/B07P5TSKX8) ($31.98 each) |
| **Coating**: on the dish floor | — | Plasti Dip, white, aerosol | Amazon [B00K1LXVJK](https://www.amazon.com/dp/B00K1LXVJK) ($17.99) |

The arena is fixed with four **#8-32 × 1-3/4" screws**: down through the Body and the LED Base (on a 9" × 7"
pattern that lands on the breadboard's 1" grid), through the breadboard, and held underneath by a wide (fender)
washer and a nut. Screws, the strip's power supply and the dimmer are on the [Bill of materials](bom.md#arena) page.

!!! info "Which arena this is: V2, the simple plate"
    The rig uses the **V2 simple arena plate** (Onshape version "V2-SimpleArenaPlate", 2025-02-13). The later CAD
    (V3) has a deep-dish plate for real agar, with hidden "Trail Stencil" bodies for cutting annular trails into the
    agar for odour trail experiments. That system is **not in use**, and these pages describe V2 only.

??? tech "Under the hood: the LED ring and the LED panel config"
    Each LED array in the CAD is 80 mm high and covers half the circumference of a cylinder of about 200 mm diameter
    (half-circumference ≈ 320 mm), one 8 × 32 WS2812B matrix per half. Two halves give 64 × 8 LEDs, which matches
    `config.yaml` `hardware.led_panel.rows: 64`, `cols: 8`. The software sends an all-black image at every run
    (`hardware.led_panel.color: [0, 0, 0]`, `src/flyclopszero/io/led.py`); the panel is driven by a Raspberry Pi 4
    (`flyprojection-server`).

## IR backlight

!!! user "In plain words"
    The backlight is a strip of infrared LEDs (850 nm, invisible to the flies and to you) stuck on the acrylic base
    under the arena. A dimmer sets its brightness; a smart plug lets the software switch it on at the start of a run
    and off at the end.

- **Strip:** Waveform Lighting 850 nm IR LED strip (10 mm wide, 120 LEDs/m, 12 V, 14 W per metre, adhesive
  backed), stuck on the top face of the white acrylic LED Base, inside the 5 mm gap under the Body. The white Delrin
  plate spreads the light evenly.
- **Layout:** **16 parallel strips** running along the base's long edge, each cut at the strip's cut marks to
  **175 mm** (7 segments of 25 mm, about the width of the arena plate), with **0.5 mm gaps** between strips. The
  first strip sits ≈ 1 cm from the base's edge; 16 strips × 10 mm + 15 gaps × 0.5 mm = 167.5 mm covers the
  Ø 150 mm dish with margin. Total: 2.8 m of strip.
- **Power:** a 12 V 5 A wall adapter (one size above the load, see below).
- **Dimmer:** Maxmoral DC 12/24 V LED strip dimmer with DC jack adapters, between the power supply and the strip.
- **Switch:** the TP-Link Kasa smart plug switches the strip's power supply (`hardware.ir_backlight` in
  `config.yaml`; see [The rig, part by part](../user-guide/rig.md#ir-backlight)).

!!! warning "Do not change the dimmer between calibration and experiments"
    The calibration measures exposure and arena edges with the backlight as it is. If the dimmer is moved, run
    `python scripts/calibrate.py --verify` (the arena check will show a brightness change).

??? tech "Under the hood: power"
    - Load: 2.8 m × 14 W/m ≈ 39 W ≈ 3.3 A at 12 V at full brightness. The lab's rule for wall adapters is one
      standard size above the load, hence **12 V 5 A** (60 W).
    - The dimmer's listing gives **2 A** maximum, less than the 3.3 A the strip draws when fully up. At the usual
      partly dimmed setting it is below that; if the backlight ever runs at full, use a dimmer rated ≥ 5 A.
    - Strip pitch 10.5 mm (10 mm strip + 0.5 mm gap); the cut interval of 25 mm (3 LEDs) sets the 175 mm length.
      Parts and prices: [Bill of materials](bom.md#ir-backlight).

!!! warning "Dimmer rating"
    The listed dimmer is rated 2 A, the strip on the base can draw 3.3 A at full brightness. Do not turn the
    dimmer fully up for long; if more light is needed, fit a higher-rated dimmer first.

## The two arena circles

!!! user "In plain words"
    The camera sees two circles: the machined rim of the dish, whose size is known exactly and gives the
    millimetre scale, and the slightly smaller edge of the white coating, where the projected stimulus is cut off.

<figure markdown="span">
  ![Top view: sensor, ROI, machined rim and coating edge](../assets/hardware/schematics/arena_top.svg){ loading=lazy width="900" }
  <figcaption markdown="span">The arena as the camera sees it, to scale. Grey: the full camera sensor; dashed purple: the 2048 × 2048 ROI
  that is recorded; green: the machined rim (75.0 mm); orange: the coating edge (≈ 72.6 mm). The arena mm frame has its
  origin at the rim centre, x to the right and y down. ([open full size](../assets/hardware/schematics/arena_top.svg))</figcaption>
</figure>

| Circle | What it is physically | In the software | This rig (active calibration) |
|---|---|---|---|
| Machined rim | the top edge of the dish (Ø 150 mm), marked with marker lines | `arena_radius_mm` = 75, sets the mm scale, centre and tracking area | r 968.1 px, centre (1019.8, 1024.7) |
| Coating edge | edge of the white Plasti Dip coating on the floor, the same edge the IR backlight shows | stimulus mask (`Calibration.mask_*`), arena check | r 937.1 px ≈ 72.6 mm, centre (1022.1, 1024.4) |

??? tech "Under the hood: how each circle is measured and used"
    - **Machined rim:** in the Arena edges step the operator clicks the marker lines on an unwrapped view of the rim
      (projector lit, backlight off); `set_machined_edge` fits a circle (≥ 4 points, largest angular gap ≤ 200°).
      Stored as `arena_center_px` / `arena_radius_px`; 75 mm / 968.1 px gives 0.0775 mm per camera px.
    - The tracker ignores blobs outside the rim plus `tracker.arena_mask_margin_mm` (2.0 mm) when `tracker.mask_arena` is on.
    - **Coating edge:** `ir_coating_edge` takes the maximum of several IR frames; stored as `coating_center_px` /
      `coating_radius_px`. The renderer blacks out everything beyond it (`display.mask_arena`, `display.mask_margin_mm: 0.0`).
    - Calibration files without a coating edge fall back to the rim circle for the mask.

## How to adjust / maintain

!!! user "In plain words"
    You normally never adjust the arena. Keep it where it is: everything else (camera ROI, projector map) was
    calibrated against its position.

1. **Do not move the arena** (or the Body it sits in) between calibration and experiments. Every run compares the
   arena edge it sees with the calibration and warns above 1 mm
   (see [Arena check](../user-guide/focus-live-view.md#arena-check)).
2. **Taking the plate out** (cleaning, coating, glass change): hold the uncovered end of the plate and slide plate and
   glass out of the Body together; slide them back in fully against the closed end. Then run
   `python scripts/calibrate.py --verify` or `python scripts/check_arena.py`. If the arena check fails, recalibrate
   ([Calibration wizard](../user-guide/calibration-wizard.md)); the circles alone can be re-measured with
   `python scripts/calibrate.py --edges` ([Re-measuring only part of a calibration](../user-guide/calibration-wizard.md#re-measuring-only-part-of-a-calibration)).
3. **Keep the rim marker lines.** The wizard's "Arena edges" step finds the machined rim from them
   ([Step 6](../user-guide/calibration-wizard.md#step-6-arena-edges)). Do not wipe them off when cleaning.
4. **Re-coating:** spray white Plasti Dip on the dish floor only, in thin coats, and let it cure fully before the
   next run. The coating edge moves when you re-coat, so run `python scripts/calibrate.py --edges` afterwards.
5. **Glass**: a replacement is McMaster-Carr 8476K17 (borosilicate, 7" × 7" × 1/8").

!!! safety "Safety"
    Do not add rubber anti-vibration pads under the rig: they were tried and removed because they released odours.

??? tech "Under the hood: the checks behind these steps"
    - **In every run** the tracker compares the IR arena edge with the calibration's coating edge once, after
      `tracker.arena_check_frames` (300) frames, and logs an `arena_check` event; a shift above 1 mm is a warning
      (`tracker.arena_check: true`).
    - **`calibrate.py --verify`** checks that the camera ROI matches and that the coating edge is within 1 mm, then
      re-measures the projection ([Verify a calibration](../user-guide/verify-calibration.md)).
    - **`calibrate.py --edges`** stores a new `<YYYYMMDD-HHMMSS>-edges` entry whose parent is the active calibration
      (maps unchanged); stored files are never modified. Activation is refused if the ROI differs or the coating edge
      moved more than 1 mm: then the maps are probably stale and a full calibration is needed.
    - The experiment exposure travels with the calibration (set for the backlight as it was then), so after moving the
      dimmer the image level differs until the next calibration.

## Arena Plate drawing { #arena-plate-drawing }

!!! user "In plain words"
    This drawing is what a machine shop needs to make a new plate. The size of the dish rim matters most: the
    software uses it as its ruler (75 mm radius).

The drawing to send to a machine shop for a new Arena Plate (with the STEP file, see below).

<figure markdown="span">
  ![Arena Plate drawing: top view, section and rim detail](../assets/hardware/fabrication/arena_plate_v2_drawing.svg){ loading=lazy width="900" }
  <figcaption markdown="span">Drawing of the V2 Arena Plate, generated from the CAD: top view, section A–A through the dish centre, and a
  detail of the sloped dish wall. ([open full size](../assets/hardware/fabrication/arena_plate_v2_drawing.svg))</figcaption>
</figure>

??? tech "Under the hood: which dimensions the software depends on"
    - **Dish rim, Ø 150 mm:** the calibration takes its radius as `arena_radius_mm` = 75 and measures the rim in
      camera px, so any deviation from the nominal diameter scales every mm value. The general ±0.25 mm tolerance
      means at most 0.125 mm in radius, i.e. ≤ 0.17 % scale error.
    - **Depth 2.5 mm:** the flies' headroom under the glass lid, which rests on the rim face.
    - **Flat floor Ø 110 mm (r 55 mm) and the sloped wall** out to the rim: the white Plasti Dip coating on the floor
      ends at ≈ r 72.6 mm, and that coating edge, not the rim, bounds the projected stimulus.
    - Material: white Delrin 150, Ra 3.2 µm; it also diffuses the IR backlight.
    - A new plate moves both circles: run `calibrate.py --edges` at least, and a full calibration if the coating
      edge moved more than 1 mm.

## Fabrication files

!!! user "In plain words"
    The parts the lab does not buy: the plate is machined by an outside shop, the acrylic base is laser-cut, and
    the black housing and the LED cylinder are 3D-printed. The files for each are linked below.

The arena parts the lab does not buy are machined, laser-cut or 3D-printed from these files.

| Part | How it is made | Files |
|---|---|---|
| Arena Plate | CNC machining, white Delrin 150 (Xometry): ±0.25 mm, Ra 3.2 µm, standard finish | [drawing (SVG)](../assets/hardware/fabrication/arena_plate_v2_drawing.svg) + a STEP export of the Onshape part "Arena Plate" (version V2-SimpleArenaPlate) |
| LED Base | laser cut from 5 mm (3/16") cast acrylic | [Illustrator .ai](../assets/hardware/fabrication/led_base_lasercut.ai) · [PDF](../assets/hardware/fabrication/led_base_lasercut.pdf) · [SVG](../assets/hardware/fabrication/led_base_lasercut.svg) · [DXF](../assets/hardware/fabrication/led_base_lasercut.dxf) |
| Body, Led Array Support, Led Array Cap | 3D print, PLA | STL export from the Onshape part studio "Arena Parts" (version V2-SimpleArenaPlate) |

!!! tip "Laser-cut file settings"
    The cut file is an **RGB** document at **1:1 in millimetres**. Every line is a cut line: **100 % red
    (R 255, G 0, B 0)**, 0.025 mm (0.001") hairline, no fill and no text. The page is the part plus a 5 mm margin.
    The LED Base is 243.6 × 192.8 mm: a 217.4 × 187.8 mm rectangle with a Ø 15 mm lug at each corner, each with a
    Ø 4.17 mm screw hole on a 228.6 × 177.8 mm (9" × 7") pattern.

??? tech "Under the hood: materials, fixings and what a rebuilt part means"
    - **LED Base:** 5 mm cast acrylic; its four Ø 4.17 mm holes on the 9" × 7" pattern land on the breadboard's 1"
      grid and take #8-32 × 1-3/4" socket cap screws, with a #8 fender washer and hex nut under the breadboard.
    - **Printed parts** (Body, Led Array Support, Led Array Cap): PLA, 1.75 mm filament; with the filter wheels they
      use ≈ 0.9 kg.
    - **Arena Plate:** Delrin 150, ±0.25 mm general tolerance, Ra 3.2 µm, standard finish.
    - Any rebuilt or refitted arena part changes where the arena sits under the camera and projector: run
      `python scripts/check_arena.py` or `calibrate.py --verify`, and recalibrate if the edge moved more than 1 mm.

## Arena Cage

The Arena Cage (breadboard, rails, corner cubes) is the frame the whole rig hangs in; it is described on
[Cage & mounting](mounting.md).

## See also

- [Hardware overview](index.md) · [Bill of materials](bom.md) · [Mounting](mounting.md)
- [The rig, part by part: Arena](../user-guide/rig.md#arena)
- [Calibration internals: the two arena circles](../technical/calibration.md#the-two-arena-circles)
- [Focus, live view & arena check](../user-guide/focus-live-view.md#arena-check)
