# Arena

!!! user "In plain words"
    The arena is where the flies walk: a round pocket, **150 mm across** (75 mm radius), machined into a flat plate,
    with a **glass square** over it. The plate sits in a black printed housing (the "Body"). Around the top of the
    housing is a ring of LEDs, and under the arena is the **IR backlight** that makes the flies visible to the camera.
    The software knows the arena by two circles: the **machined rim** (exactly 75 mm radius, sets the scale) and the
    slightly smaller **coating edge** (≈ 72.6 mm, where stimuli are cut off).

<figure markdown="span">
  ![Arena assembly, isometric](../assets/hardware/arena_iso.png){ loading=lazy width="640" }
  <figcaption>The Arena assembly. ① LED ring: the perforated cylinder is the "Led Array Support" with the two LED arrays
  wrapped around it; ② Body (PLA housing) with its wiring gaps; ③ Arena Plate with the pocket, under ④ the glass square;
  ⑤ LED Base (acrylic) at the bottom.</figcaption>
</figure>

<figure markdown="span">
  ![Arena Parts part studio, isometric](../assets/hardware/arena_parts_iso.png){ loading=lazy width="440" }
  ![Arena assembly, top view](../assets/hardware/arena_top.png){ loading=lazy width="440" }
  <figcaption>Left: the Arena Plate on its own (Arena Parts part studio); the orange ring marks the pocket edge.
  Right: the arena from above, as the camera sees it, looking through the LED ring onto the plate.</figcaption>
</figure>

## Parts

| Part (CAD name) | Qty | Material (CAD) | Size from CAD (mm) | Vendor / source | What it does |
|---|---|---|---|---|---|
| Arena Plate | 1 | Acetal (Delrin) — see note | 207.8 × 177.8 × 11.6; pocket Ø 150 × 6.5 deep | Machined arena — Xometry, details pending | holds the flies; the pocket rim is the machined rim (r 75 mm) |
| Glass | 1 | Glass | 177.8 × 177.8 × 3.5 | McMaster-Carr [8476K17](https://www.mcmaster.com/8476K17/), borosilicate 7" × 7" × 1/8" ($24.99 each, historical) | glass square resting on the plate over the pocket |
| Body | 1 | PLA | 243.6 × 192.8 × 57.1 | custom (PLA, so probably 3D-printed) | housing that holds the plate; "Wiring gaps" cut through it |
| LED Base | 1 | Acrylic | 243.6 × 192.8 × 5.0 | custom | base plate under the Body |
| Led Array Support | 1 | PLA | Ø ≈ 216, 87.6 high | custom | cylinder that carries the LED arrays around the arena |
| Led Array Cap | 1 | not set | Ø ≈ 222, 5.1 high | custom | top ring of the LED cylinder |
| LED Array 1, LED Array 2 | 2 | not set | each 80 mm high, wrapped half-way round | **probable**: 8 × 32 WS2812B matrix, Amazon [B07P5TSKX8](https://www.amazon.com/WESIRI-WS2812B-Flexible-Individually-Addressable/dp/B07P5TSKX8) ($31.98 each, historical) | LED ring; the software keeps it black |
| IR backlight | 1 | — | not modelled | no record | lights the arena from below (switched by the Kasa plug) |

Hidden bodies in the Arena Parts part studio that are **not** in the assembly: "Arena Cutout" (the pocket volume),
"Wiring gaps", "Trail Stencil", "Trail Stencil Expander" and "Part 13". Their role is not documented in the CAD; the
names suggest earlier stencil experiments.

!!! info "Material (operator-confirmed 2026-11-30)"
    The arena plate is **machined white Delrin (acetal)**, ordered from Xometry; this matches the CAD material. The
    glass square on top is borosilicate (McMaster-Carr 8476K17). Xometry order details are still to be added.

??? tech "Under the hood: the LED ring and the LED panel config"
    Each LED array in the CAD is 80 mm high (z 55.9–135.9 mm in the part studio) and covers half the circumference of a
    cylinder of about 200 mm diameter (half-circumference ≈ 320 mm) — consistent with an 8 × 32 WS2812B flexible matrix
    (8 rows of 32 LEDs) per half. Two halves give 64 × 8 LEDs, which matches `config.yaml`
    `hardware.led_panel.rows: 64`, `cols: 8`. The match to the purchased matrices is **probable**, not confirmed. The
    software sends an all-black image at every run (`hardware.led_panel.color: [0, 0, 0]`, `src/flyclopszero/io/led.py`).

## The two arena circles

<figure markdown="span">
  ![Top view: sensor, ROI, machined rim and coating edge](../assets/hardware/schematics/arena_top.svg){ loading=lazy width="900" }
  <figcaption>The arena as the camera sees it, to scale. Grey: the full camera sensor; dashed purple: the 2048 × 2048 ROI
  that is recorded; green: the machined rim (75.0 mm); orange: the coating edge (≈ 72.6 mm). The arena mm frame has its
  origin at the rim centre, x to the right and y down.</figcaption>
</figure>

| Circle | What it is physically | In the software | This rig (active calibration) |
|---|---|---|---|
| Machined rim | the edge of the pocket (Ø 150 mm in the CAD), marked with marker lines | `arena_radius_mm` = 75, sets the mm scale, centre and tracking area | r 968.1 px, centre (1019.8, 1024.7) |
| Coating edge | edge of the sprayed coating on the floor, the same edge the IR backlight shows | stimulus mask (`Calibration.mask_*`), arena check | r 937.1 px ≈ 72.6 mm, centre (1022.1, 1024.4) |

??? tech "Under the hood: where the numbers come from"
    - Pocket diameter: CAD body "Arena Cutout" in Arena Parts, 150.1 × 150.0 mm in x/y, 6.5 mm deep
      (`docs/assets/hardware/geometry.json`, `arena_parts`). This is the physical basis of `arena_radius_mm: 75`.
    - Circles: active calibration `20261130-115414-ff` (`scripts/calibrations.py show`; h5 attributes
      `arena_center_px`, `arena_radius_px`, `coating_center_px`, `coating_radius_px`). 75 / 968.1 = 0.0775 mm/px.
    - The coating is not in the CAD (no part, no material).
    - Sensor 2472 × 2064 px: `SimulatedRig.SENSOR` in `src/flyclopszero/calibration/rig.py` and the camera model;
      ROI offset (260, 8) from the calibration (`roi_offset`).
    - Arena centre in the Rig assembly frame: (−2.6, 8.0) mm; arena floor z ≈ 51.2 mm (breadboard top z = 5 mm).

## How to adjust / maintain

!!! user "In plain words"
    You normally never adjust the arena. Keep it where it is: everything else (camera ROI, projector map) was
    calibrated against its position.

1. **Do not move the arena** (or the Body it sits in) between calibration and experiments. Every run compares the
   arena edge it sees with the calibration and warns above 1 mm
   (see [Arena check](../user-guide/focus-live-view.md#arena-check)).
2. **After a bump or after taking the arena out** (cleaning, glass change): put it back, then run
   `python scripts/calibrate.py --verify` or `python scripts/check_arena.py`. If the arena check fails, recalibrate
   ([Calibration wizard](../user-guide/calibration-wizard.md)); the circles alone can be re-measured with
   `python scripts/calibrate.py --edges` ([Re-measuring only part of a calibration](../user-guide/calibration-wizard.md#re-measuring-only-part-of-a-calibration)).
3. **Keep the rim marker lines.** The wizard's "Arena edges" step finds the machined rim from them
   ([Step 6](../user-guide/calibration-wizard.md#step-6-arena-edges)). Do not wipe them off when cleaning.
4. **Glass**: a replacement is McMaster-Carr 8476K17 (borosilicate, 7" × 7" × 1/8").

!!! safety "Safety"
    Do not add rubber anti-vibration pads under the rig: they were tried and removed because they released odours.

## Arena Cage

The Arena Cage (breadboard, rails, corner cubes) is the frame the whole rig hangs in; it is described on
[Cage & mounting](mounting.md).

??? tech "Under the hood: CAD ids"
    - Assembly **Arena** `c6ca69ac5eab7f5ce4b7aec6`; part studio **Arena Parts** `b6551c951d725b57cc7e6cbc`
      (part ids: Arena Plate `J1D`, Body `JHD`, Glass `J9D`, LED Base `JWD`, Led Array Support `JdD`, Led Array Cap
      `JrD`, LED Array 1 `RJBD`, LED Array 2 `RJBH`, Arena Cutout `JyD`).
    - Masses (Onshape, from the CAD material and volume): Body 0.429 kg, Led Array Support 0.395 kg, Glass 0.281 kg,
      Arena Plate 0.255 kg, LED Base 0.241 kg; the arrays and the cap have no material, so no mass.
    - Workspace microversion `d809141324229e388a81b106` (2026-04-28). Regenerate with
      `docs/tools/onshape_export.py` (see [Hardware](index.md#how-the-cad-was-exported)).

## See also

- [Hardware overview](index.md) · [Mounting](mounting.md)
- [The rig, part by part: Arena](../user-guide/rig.md#arena)
- [Calibration internals: the two arena circles](../technical/calibration.md#the-two-arena-circles)
- [Focus, live view & arena check](../user-guide/focus-live-view.md#arena-check)
