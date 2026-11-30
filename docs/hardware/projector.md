# Projector

!!! user "In plain words"
    The projector is a **Texas Instruments DLP LightCrafter 4500** evaluation module: a small board-level projector
    with red, green and blue LEDs. It is held on two metal posts above the arena, pointing down. To the PC it is
    simply a **second screen**: the software draws a 1280 × 800 picture 59.81 times a second and sends it out of the
    PC's **DP-1** output to the projector's video input. Inside, the projector rescales that picture onto its own
    mirror chip (912 × 1140 mirrors). The projector throws its image **off to one side** of its lens rather than
    straight ahead; that is why it sits beside the camera axis and why one side of the arena is lit a little more
    (the software evens this out).

<figure markdown="span">
  ![Projector Assembly, isometric](../assets/hardware/projector_assembly_iso.png){ loading=lazy width="300" }
  ![Projector Assembly, front view](../assets/hardware/projector_assembly_front.png){ loading=lazy width="300" }
  ![Projector Assembly, side view](../assets/hardware/projector_assembly_right.png){ loading=lazy width="220" }
  <figcaption>The Projector Assembly: ① Adapter plate on the breadboard; ② two TR12 posts (305 mm); ③ four RA90
  right-angle clamps ("90deg Adaptor") holding ④ six TR3 short posts; ⑤ the LightCrafter 4500 (CAD "E4500MKI…"),
  lens facing down. The 25 mm filter wheel (not part of this assembly) sits under the lens.</figcaption>
</figure>

<figure markdown="span">
  ![LightCrafter 4500 CAD model](../assets/hardware/projector_iso.png){ loading=lazy width="420" }
  <figcaption>The vendor CAD model of the LightCrafter 4500 (assembly "Projector", 41 bodies from the STEP file
  "E4500MKI RGBIRUVBGOX424-101-150").</figcaption>
</figure>

## Specifications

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
  <figcaption>How projector pixels relate to the camera and to arena millimetres. The software never assumes the
  projector shares axes with the camera: on this rig its image lands turned by about 180°. The calibration's
  <code>proj_to_cam</code> map gives, for every projector pixel, the camera pixel it lights.</figcaption>
</figure>

??? tech "Under the hood: numbers in the coordinate-frames schematic"
    Sensor 2472 × 2064 (`calibration/rig.py`), ROI offset (260, 8), rim centre (1019.8, 1024.7) r 968.1 px, coating
    r 937.1 px, projector arena (528.7, 404.0) r 344.6 px, `H_refined` diagonal −0.364 / −0.368: all from the active
    calibration `20261130-115414-ff` (h5 attributes). Arena mm frame: `Calibration.px_to_mm` =
    (p − arena_center_px) × mm_per_px, x right, y down (`src/flyclopszero/calibration/model.py`). Canvas 1024² from
    `display.canvas_scale: 0.5`.

## Parts

| Part | Qty | Vendor / part number | What it does | Price paid (historical) |
|---|---|---|---|---|
| DLP LightCrafter 4500 evaluation module | 1 | EKB Technologies, DLPCR4500EVM ([EKB](https://www.ekbtechnologies.com/e-store/dlp-lightcrafter-4500?options=poi-5cb86ca0420bb%2Cpoi-5cb86ca026051%2Cpoi-66584500d8858)); TI [DLPLCR4500EVM](https://www.ti.com/tool/DLPLCR4500EVM) | the projector | $1,143.90 |
| AC adapter | 1 | EKB Technologies AC-12V5AINTL | the LightCrafter 4500's AC adapter | $34.90 |
| Fan control module | 1 | EKB Technologies (bought with the projector; part number not recorded) | projector fan control | — |
| USB cable | 1 | EKB Technologies, part number recorded as CAB-USBm-… (confirm full number) | TI's configuration GUI/API (not used by FlyCLOPS-Zero) | $10.00 |
| TR12 Ø 1/2" post, 12" | 2 | Thorlabs [TR12](https://www.thorlabs.com/thorproduct.cfm?partnumber=TR12) | vertical posts (305 mm) | no record |
| TR3 Ø 1/2" post, 3" | 6 | Thorlabs [TR3](https://www.thorlabs.com/thorproduct.cfm?partnumber=TR3) | short posts (76 mm) carrying the projector | no record |
| RA90 right-angle post clamp ("90deg Adaptor") | 4 | Thorlabs [RA90](https://www.thorlabs.com/thorproduct.cfm?partnumber=RA90) | join short posts to the vertical posts | no record |
| Adapter (custom plate, 254 × 25 × 7 mm) | 1 | in-house / not recorded | bolts the two posts to the breadboard | — |

The "90deg Adaptor" is a post clamp, **not** an optical part: there is no mirror in the CAD. The projector shines
straight down through its filter wheel.

## How to adjust / maintain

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

??? tech "Under the hood: CAD ids and dimensions"
    - Assemblies: **Projector Assembly** `704828cfbdd05689c72fae67`, **Projector** `6422645d80ee1c7ccfa8699d`
      (part studio "E4500MKI RGBIRUVBGOX424-101-150" `5859b2e24af451bde495d3cc`, 41 bodies named `424-101-150`),
      **90deg Adaptor** `6b3678481431c376eb1d21e3` (RA90), part studio **Adapter** `1695ee76d313d69ccaf59bad`.
    - Rig frame (breadboard top z = 5 mm): projector 282–396 mm, at y −81…−18 mm while the arena centre is at
      y = 8 mm (the off-axis placement); TR12 posts 12–317 mm; filter wheel 268–287 mm.
    - In the CAD the projector body sits partly inside the camera's view of the arena (see the
      [top view](mounting.md#top-view)); on the real rig it does not (see the clearance section below).
    - Workspace microversion `d809141324229e388a81b106` (2026-04-28). Regenerate with `docs/tools/onshape_export.py`.


## Clearance from the camera's view { #clearance-from-the-cameras-view }

!!! user "In plain words"
    The projector hangs between the camera and the arena, off to one side. It must stay **just outside** what the
    camera sees, or it would hide part of the arena. On the real rig it does (the camera's view barely misses it).
    If the projector or the camera is ever moved, check this again: look at the live view in the run console with an
    empty, backlit arena. **The whole arena circle must be visible with no dark corner or edge intruding.**

??? tech "Under the hood: field-of-view geometry"
    The camera's view is a pyramid from the lens to the arena floor. Its footprint on the floor is known exactly from
    the active calibration: 0.07747 mm/px × 2472 × 2064 px (full sensor) = **191.5 × 159.9 mm**, or 158.7 × 158.7 mm for
    the 2048² ROI used in runs. At a height *h* above the floor, the half-width of the view shrinks linearly:

    \[ w(h) = \frac{W}{2}\,\frac{D - h}{D} \]

    where *W* is the footprint width on the floor and *D* the distance from the lens's entrance pupil to the floor.
    Example with the CAD distance (*D* ≈ 646 mm to the lens front, slightly less than to the pupil) and the CAD
    projector underside at *h* ≈ 231 mm: *w* ≈ 51 mm for the ROI (79.3 mm × 0.64). The CAD places the projector's
    nearest edge ≈ 26 mm from the camera axis, i.e. inside the view; the built rig does not, so the CAD's projector
    position is probably off.

    **To check on the rig** (or to correct the CAD): measure *D* (lens front to arena floor), the projector's lowest
    inner edge height *h* and its horizontal distance *d* from the camera axis. The projector is clear of the ROI if
    *d* > *w(h)*. Send the three numbers to the maintainer to update the CAD and this page.

## See also

- [Filters](filters.md) — the projector filter wheel
- [The rig, part by part: Projector](../user-guide/rig.md#projector)
- [Renderer stage](../technical/renderer.md) · [Illumination uniformity](../technical/uniformity.md)
- [Calibration internals](../technical/calibration.md)
