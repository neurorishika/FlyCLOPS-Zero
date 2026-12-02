# Projector

!!! user "In plain words"
    The projector is a **Texas Instruments DLP LightCrafter 4500** evaluation module: a small board-level projector
    with red, green and blue LEDs. It is held on two metal posts above the arena, pointing down. To the PC it is
    simply a **second screen**.

- The software draws a 1280 × 800 picture 59.81 times a second and sends it out of the PC's **DP-1** output to the
  projector's video input.
- Inside, the projector rescales that picture onto its own mirror chip (912 × 1140 mirrors).
- The projector throws its image **off to one side** of its lens rather than straight ahead. That is why it sits
  beside the camera axis, and why one side of the arena is lit a little more (the software evens this out).

<div class="grid" markdown>

<figure markdown="span">
  ![Projector Assembly, isometric](../assets/hardware/projector_assembly_iso.png){ loading=lazy width="300" }
  <figcaption>The Projector Assembly, isometric: ① Adapter plate on the breadboard; ② two TR12 posts (305 mm); ③ four RA90 right-angle clamps ("90deg Adaptor") holding ④ six TR3 short posts; ⑤ the LightCrafter 4500 (CAD "E4500MKI…"), lens facing down.</figcaption>
</figure>

<figure markdown="span">
  ![Projector Assembly, front view](../assets/hardware/projector_assembly_front.png){ loading=lazy width="300" }
  <figcaption>Front view.</figcaption>
</figure>

<figure markdown="span">
  ![Projector Assembly, side view](../assets/hardware/projector_assembly_right.png){ loading=lazy width="220" }
  <figcaption>Side view. The 25 mm filter wheel (not part of this assembly) sits under the lens.</figcaption>
</figure>

</div>

<figure markdown="span">
  ![LightCrafter 4500 CAD model](../assets/hardware/projector_iso.png){ loading=lazy width="420" }
  <figcaption>The vendor CAD model of the LightCrafter 4500 (assembly "Projector", 41 bodies from the STEP file
  "E4500MKI RGBIRUVBGOX424-101-150").</figcaption>
</figure>

## Specifications

What the projector can do, and which of those features the rig actually uses: only its plain video input.

Quoted from the vendor (EKB Technologies product page, DLP LightCrafter 4500); the TI tool page
([DLPLCR4500EVM](https://www.ti.com/tool/DLPLCR4500EVM)) gives the same native resolution, WXGA video limit,
pattern rates and interfaces.

| Item | Vendor figure | How FlyCLOPS-Zero uses it |
|---|---|---|
| Chipset | TI DLP LightCrafter 4500, 0.45" WXGA chipset (DLP4500 DMD) | — |
| Light engine | RGB LED, ~150 lm; onboard 0–6 A LED driver; simultaneous RGB LED operation | stimulus colours are drive levels per channel, made uniform by the flat-field ([Illumination uniformity](../technical/uniformity.md)) |
| Native DMD resolution | 912 × 1140 | the projector rescales the video input onto it |
| Video display | up to WXGA 1280 × 800 | the software sends 1280 × 800 at 59.81 Hz (`display.refresh_hz`) on DP-1 (`display.sync_display`) |
| Pattern rates | up to 120 Hz 8-bit grayscale, up to 4225 Hz binary (pattern mode) | **not used**: video mode only |
| Optics | throw ratio 1.2, 100 % off-axis offset | the image lands beside the lens axis, so the projector sits beside the camera axis; the off-axis geometry gives the fall-off the flat-field corrects |
| Triggers | two configurable I/O triggers | **not used** (no hardware camera trigger in either system; see open items) |
| Memory | 32 MB flash | — |
| Interfaces | USB, Mini HDMI, UART, FPD-Link; USB API + host GUI | video in; USB only for TI's GUI/API, not used by FlyCLOPS-Zero |
| Size | 122 × 115 × 48 mm | CAD bounding box 150 × 63 × 114 mm in the rig (includes the board, fan and connectors) |
| Vendor STEP model | "E4500MKII" | the CAD part studio "E4500MKI RGBIRUVBGOX424-101-150" |

??? tech "Under the hood: display configuration and checks"
    ```yaml
    display:
      position: [0, 0]      # projector top-left in the X screen
      sync_display: DP-1    # vsync to the projector output (__GL_SYNC_DISPLAY_DEVICE)
      refresh_hz: 59.81
    ```

    - The projector resolution 1280 × 800 is the `Calibration.projector_size` used by `proj_to_cam`
      ([Calibration internals](../technical/calibration.md#the-backward-map-proj_to_cam)).
    - No code talks to the LightCrafter itself: `grep -riE "lightcrafter|dlp|usb" src scripts` finds nothing that
      controls it. It runs in video mode; pattern mode, triggers and the USB API are unused.
    - Off-axis: on this rig the arena in projector space is centred at (528.7, 404.0) px with r 344.6 px (active
      calibration), i.e. the arena does not fill the 1280 × 800 frame. The renderer blacks out everything outside the
      coating edge (`display.mask_arena`).
    - The real projector's response is not a power law (red gains only +9.5 % light from 90 → 100 % drive), which is
      why the flat-field uses a measured response table.

<figure markdown="span">
  ![Coordinate frames and the proj_to_cam map](../assets/hardware/schematics/coordinate_frames.svg){ loading=lazy width="900" }
  <figcaption markdown="span">How projector pixels relate to the camera and to arena millimetres. The software never assumes the
  projector shares axes with the camera: on this rig its image lands turned by about 180°. The calibration's
  <code>proj_to_cam</code> map gives, for every projector pixel, the camera pixel it lights. ([open full size](../assets/hardware/schematics/coordinate_frames.svg))</figcaption>
</figure>

## Parts

| Part: what it does | Qty | Vendor / part number | Price paid (historical) |
|---|---|---|---|
| **DLP LightCrafter 4500 evaluation module**: the projector | 1 | EKB Technologies, DLPCR4500EVM ([EKB](https://www.ekbtechnologies.com/e-store/dlp-lightcrafter-4500?options=poi-5cb86ca0420bb%2Cpoi-5cb86ca026051%2Cpoi-66584500d8858)); TI [DLPLCR4500EVM](https://www.ti.com/tool/DLPLCR4500EVM) | $1,143.90 |
| **AC adapter**: the LightCrafter 4500's AC adapter | 1 | EKB Technologies AC-12V5AINTL | $34.90 |
| **Fan control module**: projector fan control | 1 | EKB Technologies (bought with the projector) | in the EKB order |
| **USB cable**: TI's configuration GUI/API (not used by FlyCLOPS-Zero) | 1 | EKB Technologies, CAB-USBm- (as recorded by EKB) | $10.00 |
| **DisplayPort → HDMI adapter (male → female)**: PC DP-1 output → HDMI | 1 (4 bought) | Benfei, Amazon [B017Q8ZVWK](https://www.amazon.com/dp/B017Q8ZVWK) | $6.78 |
| **Mini-HDMI → HDMI cable, 6 ft**: HDMI → the projector's Mini HDMI input | 1 (3 bought) | Amazon Basics [B014I8UEGY](https://www.amazon.com/dp/B014I8UEGY) | $8.79 |
| **TR12 Ø 1/2" post, 12"**: vertical posts (305 mm) | 2 | Thorlabs [TR12](https://www.thorlabs.com/thorproduct.cfm?partnumber=TR12) | lab stock ($13.70 list) |
| **TR3 Ø 1/2" post, 3"**: short posts (76 mm) carrying the projector | 6 | Thorlabs [TR3](https://www.thorlabs.com/thorproduct.cfm?partnumber=TR3) | lab stock ($6.58 list) |
| **RA90 right-angle post clamp ("90deg Adaptor")**: join short posts to the vertical posts | 4 | Thorlabs [RA90](https://www.thorlabs.com/thorproduct.cfm?partnumber=RA90) | lab stock ($11.58 list) |
| **Adapter (custom aluminium bar, 10" × 1" × 1/4" = 254 × 25.4 × 6.4 mm)**: bolts the two posts to the breadboard (four counterbored holes, M4 screws with a matching nut in each hole) | 1 | made in-house | — |

The LightCrafter is held on the TR3 posts by 1/4"-20 screws into its own baseplate. Screws and current prices:
[Bill of materials → Projector](bom.md#projector).

The "90deg Adaptor" is a post clamp, **not** an optical part: there is no mirror in the CAD. The projector shines
straight down through its filter wheel.

## How to adjust / maintain

!!! user "In plain words"
    Leave the projector where it is once the rig is calibrated. You only touch it to focus it during a
    calibration. If it is bumped, check the calibration before the next run.

1. **Focus**: turn the projector's focus while the wizard shows the grid in
   [Step 5. Projector focus](../user-guide/calibration-wizard.md#step-5-projector-focus) (camera on the polariser;
   sharpness measured through the camera). `python scripts/run_focus.py` shows the same grid and score
   ([Focus, live view & arena check](../user-guide/focus-live-view.md#camera-and-projector-focus)).
2. **Do not move the projector** after calibration: a shift moves every stimulus. After a bump, run
   `python scripts/calibrate.py --verify` (projection checks: chessboard, held-out lattice, radial grid); recalibrate
   if they fail.
3. **Height and tilt** are set by where the RA90 clamps sit on the TR12 posts. The CAD records one position (projector
   body 282–396 mm above the breadboard top); travel limits are not documented.
4. **Heat**: bright full fields make the projected image grow slightly (~0.1 mm at the rim). Before registration the
   wizard shows black until the projector is back in its cool state (up to 240 s)
   ([Projector heat and the cool-state wait](../technical/calibration.md#projector-heat-and-the-cool-state-wait)).
5. **Display layout**: if the stimulus appears on the operator monitor, the projector is no longer `DP-1` at position
   (0, 0) ([Troubleshooting](../user-guide/troubleshooting.md)).

??? tech "Under the hood: what a moved or warm projector breaks"
    - The dense `proj_to_cam` map and the projector arena circle are measured in projector px, so any shift or tilt
      moves every stimulus relative to the flies; the flat-field gain is also stored per projector pixel.
    - `--verify` pass limits: centred chessboard RMS ≤ 0.15 mm (max ≤ 0.3 mm), held-out lattice RMS ≤ 0.1 mm and
      p95 ≤ 0.2 mm, radial grid RMS ≤ 0.15 mm and p95 ≤ 0.3 mm.
    - Cool-state wait: the wizard records the last image with mean drive ≥ 0.6 and shows black until 240 s have
      passed before registration ([Projector heat](../technical/calibration.md#projector-heat-and-the-cool-state-wait)).
    - The radial grid also checks the projected edge: the ring 1 mm inside the coating edge must land within
      ±0.15 mm of its intended radius, which catches a projected boundary that no longer matches the arena.

## Clearance from the camera's view { #clearance-from-the-cameras-view }

!!! user "In plain words"
    The projector hangs between the camera and the arena, off to one side. It must stay **just outside** what the
    camera sees, or it would hide part of the arena. On the real rig it does (the camera's view barely misses it).

If the projector or the camera is ever moved, check this again:

1. Open the live view in the run console with an empty, backlit arena.
2. **The whole arena circle must be visible with no dark corner or edge intruding.**

??? tech "Under the hood: field-of-view geometry"
    The camera's view is a pyramid from the lens to the arena floor. Its footprint on the floor is known exactly from
    the active calibration: 0.07747 mm/px × 2472 × 2064 px (full sensor) = **191.5 × 159.9 mm**, or 158.7 × 158.7 mm for
    the 2048² ROI used in runs. At a height *h* above the floor, the half-width of the view shrinks linearly:

    \[ w(h) = \frac{W}{2}\,\frac{D - h}{D} \]

    where *W* is the footprint width on the floor and *D* the distance from the lens's entrance pupil to the floor.
    Example with the CAD distances (version V2-SimpleArenaPlate: *D* ≈ 685 mm from the lens front to the dish floor,
    slightly less than to the pupil; projector underside at *h* ≈ 227 mm): *w* ≈ 79.3 mm × 0.67 ≈ 53 mm for the
    ROI. The CAD places the projector's nearest edge ≈ 24 mm from the camera axis, i.e. inside the view; the built
    rig does not, so the CAD's projector position is probably off.

    **On the rig, set up by eye, not by numbers:** the CAD distances are only a starting point. Move the projector
    (and, if needed, the camera on its rails) until the live view shows the **whole arena** with nothing intruding,
    and the projected image covers the whole arena (the calibration wizard's projector steps show this). The formula
    above explains *why* a projector too close to the camera axis or too low appears in the view: it is clear of
    the ROI when its horizontal distance *d* from the camera axis is larger than *w(h)*.

## See also

- [Filters](filters.md) — the projector filter wheel
- [The rig, part by part: Projector](../user-guide/rig.md#projector)
- [Renderer stage](../technical/renderer.md) · [Illumination uniformity](../technical/uniformity.md)
- [Calibration internals](../technical/calibration.md)
