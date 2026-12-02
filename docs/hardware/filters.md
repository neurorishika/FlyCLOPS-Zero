# Filter wheels

!!! user "In plain words"
    There are two hand-turned filter wheels, one under the camera lens and one under the projector lens. The
    software cannot see which position a wheel is in, so you set them by hand. Forgetting a filter is the most
    common mistake.

| Wheel | Positions | Experiments | Calibration |
|---|---|---|---|
| **Camera** (big, toothed) | none, polariser, IR | **IR** | **polariser** |
| **Projector** (small) | none, polariser, red | **red** (or none) | **polariser** (**none** for the uniformity step) |

<figure markdown="span">
  ![Filter wheel positions and when to use them](../assets/hardware/schematics/filter_wheels.svg){ loading=lazy width="900" }
  <figcaption markdown="span">The two wheels (schematic, not to scale) and the position for each phase of work. ([open full size](../assets/hardware/schematics/filter_wheels.svg))</figcaption>
</figure>

<div class="grid" markdown>

<figure markdown="span">
  ![Camera filter wheel, CAD front view](../assets/hardware/rotary_filter_50mm_front.png){ loading=lazy width="300" }
  <figcaption>Camera wheel (RotaryFilter50mm), front: ① toothed rotor, Ø 128 mm, with three openings; ② holder plate at the bottom of the vertical camera rail, over the opening in use.</figcaption>
</figure>

<figure markdown="span">
  ![Camera filter wheel, CAD isometric](../assets/hardware/rotary_filter_50mm_iso.png){ loading=lazy width="300" }
  <figcaption>Camera wheel, isometric: ③ the two filter discs (grey in the CAD), one opening left empty.</figcaption>
</figure>

<figure markdown="span">
  ![Projector filter wheel, CAD top view](../assets/hardware/rotary_filter_25mm_top.png){ loading=lazy width="300" }
  <figcaption>Projector wheel (RotaryFilter25mm): one red disc, one grey disc and one open hole.</figcaption>
</figure>

</div>

## Which position when

!!! user "In plain words"
    For experiments the camera looks through the **IR** filter, so it sees only the flies, never the stimulus.
    For calibration it must see the projected light, so both wheels go to the **polariser**. The wizard tells you
    on each page.

| Phase | Camera wheel | Projector wheel | IR backlight |
|---|---|---|---|
| Experiments | **IR** | **red** (red-only stimulation) or **none** | on (the run switches it) |
| Calibration steps 1–3 (camera position, ROI, focus) | **IR** | any (projector black) | on (wizard) |
| Calibration steps 4–8 (glare, projector focus, edges, registration, verification) | **polariser** | **polariser** | off (wizard) |
| Calibration step 9 (uniformity) | **polariser** | **none** | off (wizard) |

With the camera on **IR** it sees only the backlight (flies are dark shapes) and cannot see the stimulus at all. For
calibration the camera must see the projected light, so the IR filter comes out and both polarisers go in; rotate them
until there is no saturated glare spot ([Step 4. Filters & glare](../user-guide/calibration-wizard.md#step-4-filters-glare)).

??? tech "Under the hood: how the software relies on these positions"
    - Nothing reports a wheel's position: there is no sensor and no config key. A wrong filter shows only in the
      images (and in the checks that use them).
    - The experiment exposure is measured through the IR filter with the backlight on (target median
      `camera.ir_target_level` 143, cap `camera.max_exposure_us` 9200 µs) and travels with the calibration.
    - Every projector measurement switches the IR backlight off and uses the calibration exposure: a whole number of
      projector frames (16.72 ms at 59.81 Hz), so projector/camera flicker cancels.
    - The flat-field is measured with the projector filter on **none**, as experiments run; the optional two-angle
      glare map rotates the camera polariser by ~20–30° between two captures.

## Parts

| Part: what it does | Qty | Vendor / part number | Price paid (historical) |
|---|---|---|---|
| **RotaryFilter50mm: Part 1 (toothed rotor, Ø 128 mm, PLA), Part 2 (holder, PLA), Parts 3–4 (the Ø 50 mm filter discs)**: camera filter wheel | 1 set | 3D-printed in the lab (CAD part studio Rotary_Filter_Mount_50mm) | — |
| **RotaryFilter25mm: Part 2 (rotor, Ø 62 mm, PLA), Part 1 (holder, PLA), Parts 3–4 (the Ø 25 mm filter discs)**: projector filter wheel | 1 set | 3D-printed in the lab (CAD part studio Rotary_Filter_Mount_25mm) | — |
| **Hoya IR76N 760 nm colored-glass longpass, Ø 50 mm, 2.5 mm**: camera **IR** filter | 1 | Edmund Optics [#66-103](https://www.edmundoptics.com/p/ir-76-760nm-50mm-dia-longpass-filter/20635/) | $88.00 |
| **640 nm CWL, 10 nm FWHM bandpass, Ø 25 mm mounted**: projector **red** filter | 1 | Edmund Optics [#65-713](https://www.edmundoptics.com/p/640nm-cwl-10nm-fwhm-25mm-mounted-diameter/20231/) | $165.00 |
| **150 × 150 mm linear polariser sheet (XP42-100), laser-cut to the filter sizes**: both **polariser** positions: a Ø 50 mm disc for the camera wheel and a Ø 25 mm disc for the projector wheel (glare control for calibration) | 1 sheet | Edmund Optics [#19-956](https://www.edmundoptics.com/p/150-x-150mm-Linear-Polarizer-XP42-100/47345) | $65.00 |

!!! info "Filter identities (operator-confirmed 2026-11-30)"
    Camera wheel: open, polariser (cut from the XP42-100 sheet), Hoya IR76N. Projector wheel: open, polariser (cut from
    the same sheet), 640 nm bandpass. The CAD does not label which opening holds which filter, so **check by eye**
    before each phase: the IR filter looks dark red/black, the polariser grey, the bandpass filter red.

**How the filters are held:** everything is a **clamp fit**, with no screws or glue. Each filter is pressed into its
pocket in the printed rotor, and the wheel parts clamp together. The camera rotor's three pockets are Ø 50.9 mm and
about 4.5 mm deep, centred 35 mm from the wheel's axis, each with a 1 mm ledge at the bottom (clear opening
Ø 46.9 mm). That is sized for the Ø 50 mm Hoya IR76N (2.5 mm thick) and the Ø 50 mm polariser disc, with about
0.9 mm of total clearance. A replacement filter must be Ø 50 mm (camera) or Ø 25 mm (projector).

??? tech "Under the hood: why these filters"
    - **IR76N, 760 nm longpass** on the camera: passes the IR backlight, blocks the projected visible stimulus, so the
      tracker sees only flies on the backlit floor whatever is projected.
    - **640 nm / 10 nm bandpass** on the projector: narrows the projector's red LED to a 10 nm band for red-only
      (e.g. CsChrimson) stimulation; it is the `red` position in the filter table.
    - **Linear polariser** (XP42-100) in both wheels for calibration: crossing/rotating the two suppresses the specular
      reflection of the projector lens that the camera would otherwise see (the glare step).

## How to adjust / maintain

!!! user "In plain words"
    Turning a wheel is safe at any time and needs no recalibration. What matters is that each wheel is in the
    right position for what you are about to do, and that the filters stay clean.

1. **Before every run**: camera wheel on **IR**, projector wheel on **red** (or none, as the experiment needs).
   The [Daily checklist](../user-guide/daily-checklist.md) includes this.
2. **Before calibration**: follow the wizard; it tells you the filter positions on each page.
3. **Polariser angle**: rotate the polarisers until the glare readout is green (hotspot ratio ≈ 1, ~0 % saturated).
4. **Clean** filters only with lens tissue; a smudge on the IR filter lowers the backlit image level (the wizard's
   experiment exposure would rise to its cap, `camera.max_exposure_us`).
5. **After turning a wheel**, nothing needs recalibrating: the wheels are in the light path but do not move the camera
   or projector. Do not push on the camera or projector while turning them.

??? tech "Under the hood: glare, residual reflections and the wheel hardware"
    - The glare readout in Step 4 is a hotspot ratio and a saturated fraction; aim for ratio ≈ 1 and ~0 % saturated.
    - Glare that survives the polarisers (a mirror reflection of the projector lens, strongest in green/blue) is
      removed from the flat-field measurement by `uniformity.reject_glare`, which fills compact spots above the 12 mm
      trend before smoothing.
    - Stray light (≈ 2.5 % of full drive everywhere a pattern is bright, real rig 2026-11-30) is reported by the
      uniformity step, not corrected.
    - The wheels are printed in PLA; their axle and fixing screws are not yet recorded (see the
      [Bill of materials](bom.md#filters)).

## See also

- [Calibration wizard: the filters](../user-guide/calibration-wizard.md#the-filters-which-position-when)
- [Camera](camera.md) · [Projector](projector.md) · [Hardware overview](index.md)
- [Illumination uniformity](../technical/uniformity.md) (why step 9 uses the projector on none)
