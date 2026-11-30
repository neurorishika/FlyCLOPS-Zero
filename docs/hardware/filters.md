# Filter wheels

!!! user "In plain words"
    There are two hand-turned filter wheels. The big toothed one under the **camera** lens has three positions:
    **none**, **polariser** and **IR**. The small one under the **projector** lens has **none**, **polariser** and
    **red**. The software cannot see which position a wheel is in, so you set them by hand: **experiments** need
    camera **IR** and projector **red** (or none); **calibration** needs both on **polariser** (and the projector on
    **none** for the uniformity step). Forgetting a filter is the most common mistake.

<figure markdown="span">
  ![Filter wheel positions and when to use them](../assets/hardware/schematics/filter_wheels.svg){ loading=lazy width="900" }
  <figcaption>The two wheels (schematic, not to scale) and the position for each phase of work.</figcaption>
</figure>

<figure markdown="span">
  ![Camera filter wheel, CAD front view](../assets/hardware/rotary_filter_50mm_front.png){ loading=lazy width="300" }
  ![Camera filter wheel, CAD isometric](../assets/hardware/rotary_filter_50mm_iso.png){ loading=lazy width="300" }
  ![Projector filter wheel, CAD top view](../assets/hardware/rotary_filter_25mm_top.png){ loading=lazy width="300" }
  <figcaption>CAD views. Left and centre: the camera wheel (RotaryFilter50mm): ① toothed rotor, Ø 174 mm, with three
  openings; ② holder plate at the bottom of the vertical camera rail, over the opening in use; ③ the two filter discs (grey in
  the CAD), one opening left empty. Right: the projector wheel (RotaryFilter25mm): one red disc, one grey disc and one
  open hole.</figcaption>
</figure>

## Which position when

| Phase | Camera wheel | Projector wheel | IR backlight |
|---|---|---|---|
| Experiments | **IR** | **red** (red-only stimulation) or **none** | on (the run switches it) |
| Calibration steps 1–3 (camera position, ROI, focus) | **IR** | any (projector black) | on (wizard) |
| Calibration steps 4–8 (glare, projector focus, edges, registration, verification) | **polariser** | **polariser** | off (wizard) |
| Calibration step 9 (uniformity) | **polariser** | **none** | off (wizard) |

With the camera on **IR** it sees only the backlight (flies are dark shapes) and cannot see the stimulus at all. For
calibration the camera must see the projected light, so the IR filter comes out and both polarisers go in; rotate them
until there is no saturated glare spot ([Step 4. Filters & glare](../user-guide/calibration-wizard.md#step-4-filters-glare)).

## Parts

| Part | Qty | Vendor / part number | What it does | Price paid (historical) |
|---|---|---|---|---|
| RotaryFilter50mm: Part 1 (toothed rotor, Ø 174 mm, PLA), Part 2 (holder, PLA), Parts 3–4 (Ø 65 mm discs) | 1 set | custom (CAD part studio Rotary_Filter_Mount_50mm; PLA, so probably 3D-printed) | camera filter wheel | — |
| RotaryFilter25mm: Part 2 (rotor, ~Ø 90 mm, PLA), Part 1 (holder, PLA), Parts 3–4 (Ø 33 mm discs) | 1 set | custom (CAD part studio Rotary_Filter_Mount_25mm) | projector filter wheel | — |
| Hoya IR76N 760 nm colored-glass longpass, Ø 50 mm, 2.5 mm | 1 | Edmund Optics [#66-103](https://www.edmundoptics.com/p/ir-76-760nm-50mm-dia-longpass-filter/20635/) | camera **IR** filter | $88.00 |
| 640 nm CWL, 10 nm FWHM bandpass, Ø 25 mm mounted | 1 | Edmund Optics [#65-713](https://www.edmundoptics.com/p/640nm-cwl-10nm-fwhm-25mm-mounted-diameter/20231/) | projector **red** filter | $165.00 |
| 150 × 150 mm linear polariser sheet (XP42-100), laser-cut to the filter sizes | 1 sheet | Edmund Optics [#19-956](https://www.edmundoptics.com/p/150-x-150mm-Linear-Polarizer-XP42-100/47345) | both **polariser** positions: a Ø 50 mm disc for the camera wheel and a Ø 25 mm disc for the projector wheel (glare control for calibration) | $65.00 |

!!! info "Filter identities (operator-confirmed 2026-11-30)"
    Camera wheel: open, polariser (cut from the XP42-100 sheet), Hoya IR76N. Projector wheel: open, polariser (cut from
    the same sheet), 640 nm bandpass. The CAD does not label which opening holds which filter, so **check by eye**
    before each phase: the IR filter looks dark red/black, the polariser grey, the bandpass filter red.

??? tech "Under the hood: why these filters"
    - **IR76N, 760 nm longpass** on the camera: passes the IR backlight, blocks the projected visible stimulus, so the
      tracker sees only flies on the backlit floor whatever is projected.
    - **640 nm / 10 nm bandpass** on the projector: narrows the projector's red LED to a 10 nm band for red-only
      (e.g. CsChrimson) stimulation; it is the `red` position in the filter table.
    - **Linear polariser** (XP42-100) in both wheels for calibration: crossing/rotating the two suppresses the specular
      reflection of the projector lens that the camera would otherwise see (the glare step).

??? tech "Under the hood: CAD geometry"
    - **RotaryFilter50mm** `4872213e3d39d7638ba58964` (part studio `df1b6478a264f047706ccd6a`; also the source
      `Rotary_Filter_Mount_50mm.ipt` and `Rotor_50mm.stl` blobs in the document). In the Rig frame it sits at z
      653–669 mm, under the lens (697 mm), centred on the camera axis. Part 1 Ø 174 × 8 mm (0.072 lb), Part 2
      60 × 89 × 16 mm (0.055 lb), discs 65 × 65 × 4 mm.
    - **RotaryFilter25mm** `c8ec38b3ab270b34183cdf1a` (part studio `623e9a248379ffb54314ff67`): z 268–287 mm, under
      the projector body (282 mm). Part 2 90 × 87 × 7 mm, Part 1 39 × 34 × 12 mm, discs 33 × 33 × 3 mm.
    - Disc colours (red / grey) are CAD appearances only; the CAD gives no material for the discs.
    - The filter table itself is the software's contract: CLAUDE.md "Rig filters", the
      [calibration wizard page](../user-guide/calibration-wizard.md#the-filters-which-position-when) and
      [The rig, part by part](../user-guide/rig.md#filter-positions).
    - Workspace microversion `d809141324229e388a81b106` (2026-04-28). Regenerate with `docs/tools/onshape_export.py`.

## How to adjust / maintain

1. **Before every run**: camera wheel on **IR**, projector wheel on **red** (or none, as the experiment needs).
   The [Daily checklist](../user-guide/daily-checklist.md) includes this.
2. **Before calibration**: follow the wizard; it tells you the filter positions on each page.
3. **Polariser angle**: rotate the polarisers until the glare readout is green (hotspot ratio ≈ 1, ~0 % saturated).
4. **Clean** filters only with lens tissue; a smudge on the IR filter lowers the backlit image level (the wizard's
   experiment exposure would rise to its cap, `camera.max_exposure_us`).
5. **After turning a wheel**, nothing needs recalibrating: the wheels are in the light path but do not move the camera
   or projector. Do not push on the camera or projector while turning them.

## See also

- [Calibration wizard: the filters](../user-guide/calibration-wizard.md#the-filters-which-position-when)
- [Camera](camera.md) · [Projector](projector.md) · [Hardware overview](index.md)
- [Illumination uniformity](../technical/uniformity.md) (why step 9 uses the projector on none)
