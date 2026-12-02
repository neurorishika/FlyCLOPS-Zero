# Camera

!!! user "In plain words"
    The camera is a **Basler ace 2** industrial camera with a **25 mm Kowa lens**, hanging at the top of the cage and
    looking straight down at the arena, about 65 cm below.

- A finned **heat sink** keeps it cool.
- It sits on a rail mount (the "FreeTranslate3D Camera Mount") that lets you slide it left/right, forward/back and
  up/down so the arena is centred in the picture.
- Under the lens is the **camera filter wheel**: IR for experiments, polariser for calibration (see
  [Filters](filters.md)).

<div class="grid" markdown>

<figure markdown="span">
  ![Camera with lens, front view](../assets/hardware/camera_front.png){ loading=lazy width="300" }
  <figcaption>① Kowa LM25SC lens (top of the picture points down at the arena on the rig) on ② the Basler ace 2 body.</figcaption>
</figure>

<figure markdown="span">
  ![Camera mount, isometric](../assets/hardware/camera_mount_iso.png){ loading=lazy width="560" }
  <figcaption>The FreeTranslate3D Camera Mount: ③ two side rails ending in mounting bases (BA2R) that hold onto the cage; ④ cross rail joined to them by dovetail clamps and right-angle brackets; ⑤ heat sink; ⑥ vertical dovetail rail that carries the camera.</figcaption>
</figure>

</div>

<div class="grid" markdown>

<figure markdown="span">
  ![Camera mount, top view](../assets/hardware/camera_mount_top.png){ loading=lazy width="440" }
  <figcaption>The camera mount from above.</figcaption>
</figure>

<figure markdown="span">
  ![Camera mount, front view](../assets/hardware/camera_mount_front.png){ loading=lazy width="440" }
  <figcaption>The camera mount from the front.</figcaption>
</figure>

</div>

## Parts

| Part: what it does | Qty | Vendor / part number | Price paid (historical) |
|---|---|---|---|
| **Basler ace 2 a2A2448-105g5m, mono, 5GigE (CAD "Basler ace 2 GigE")**: the camera | 1 | Edmund Optics [#28-599](https://www.edmundoptics.com/p/basler-ac2-a2a2448-105g5mbas-monochrome-5gige-camera/51956/) | $1,179.00 |
| **Kowa LM25SC 25 mm lens (CAD "lm25sc")**: lens; focus and aperture rings | 1 | Machine Vision Store [LSKA322](https://machinevisionstore.com/catalog/details/1245) | $607.00 |
| **Basler heat sink for ace 2 (CAD "Basler ace2 heat sink v01", body `105055`)**: cools the camera | 1 (3 bought) | Basler 2200000998 ([Basler shop](https://www.baslerweb.com/en-us/shop/heat-sink-for-ace-2/)) | $12.50 |
| **ace 2 GigE power supply, M8 6-pin**: camera power (not in CAD) | 1 | Edmund Optics [#16-644](https://www.edmundoptics.com/p/ace2-gige-power-supply-m8-6pin/44090/) | $59.00 |
| **GigE Cat6 SSTP cable, 20 m**: camera → PC (not in CAD) | 1 | Edmund Optics [#68-472](https://www.edmundoptics.com/p/cable-gige-cat-6-sstp-20m/23103/) | $29.00 |
| **XT34HP dovetail mounting clamp ("Camera Dovetail Clamp")**: clamps the camera to the vertical rail | 1 | Thorlabs [XT34HP](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34HP) | $62.67 |
| **XT34DP-500 double dovetail rail, cut to 254 mm**: vertical rail: camera height | 1 | Thorlabs [XT34DP-500](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34DP-500) | $52.56 |
| **XT34RD double dovetail rotation clamp ("Dovetail Rotation")**: joins the vertical rail to the cross rail | 1 | Thorlabs [XT34RD](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34RD) | $155.62 |
| **XT34RL2 34 mm rail, cut to 3 × 387 mm**: two side rails + one cross rail | 1 | Thorlabs [XT34RL2](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34RL2) | $70.09 |
| **XT34C2 double dovetail clamp ("Dovetail Clamp")**: join the cross rail to the side rails | 4 (6 bought) | Thorlabs [XT34C2](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34C2) | $22.93 |
| **XT34RA2 right-angle bracket**: brace the cross-rail joints | 2 | Thorlabs [XT34RA2](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34RA2) | $30.60 |
| **BA2R mounting base, in "34mm Mount"**: rail-end feet that hold the mount on the cage uprights | 4 | Thorlabs [BA2R](https://www.thorlabs.com/thorproduct.cfm?partnumber=BA2R) | $21.86 |

The heat sink is also the camera's mounting point on the XT34HP clamp; the ace 2 tripod adapter (EO #16-641) that
was bought is not used. A 1/4"-20 screw holds the heat sink on the clamp, and the camera side rails (XT34RL2) are
fixed to their BA2R mounting bases with M3 screws into tapped holes. Screws and current prices: [Bill of materials → Camera](bom.md#camera).

Subtotals (price paid):

- camera electronics (camera, lens, one heat sink, power supply, cable): **\$1,886.50**
- rail mount: **\$581.30**

??? tech "Under the hood: what the software assumes about the camera"
    - Model and sensor: a2A2448-105g5m, full sensor 2472 × 2064 px, 2048 × 2048 ROI (`camera.width/height`), offset
      from the calibration (currently (260, 8)); only ±8 px of vertical play. Frame rate ~108 fps with
      `camera.max_exposure_us: 9200`; experiment exposure from the calibration (8091 µs now).
    - Grabbing: `src/flyclopszero/camera/basler.py`, `GrabStrategy_OneByOne`, zero-copy; `frame_id` is the unwrapped
      16-bit GigE BlockID. Exposure start → frame on host ≈ 18.2 ms on this rig
      ([Camera stage](../technical/camera.md)).
    - Scale at the arena: 0.0775 mm per camera px (75 mm / 968.1 px). With the 25 mm lens and the ≈ 685 mm
      lens-to-floor distance in the CAD (see the [side view](index.md#the-light-paths)), this is the expected order of
      magnitude; the calibration, not the CAD, sets the scale.

## How the camera mount moves

!!! user "In plain words"
    Three adjustments, each with its own clamp: slide the **cross rail** along the side rails (one direction), slide
    the **vertical rail** along the cross rail (the other direction), and slide the **camera** up or down the vertical
    rail. Loosen one clamp, move, re-tighten.

The three axes are inferred from the CAD geometry and the assembly name ("FreeTranslate3D"); the CAD has no mates
that document travel limits. The XT34RD clamp is a *rotation* clamp, so the vertical rail can also be turned about
its joint; keep the camera looking straight down.

??? tech "Under the hood: what each axis does to the software"
    - **Horizontal (cross rail, vertical rail along it):** the sensor is 2472 × 2064 px and the ROI 2048 × 2048, so
      the ROI offset can range over 0–424 px in x (≈ 33 mm at the arena; now 260) but only 0–16 px in y (now 8).
      Beyond that the camera itself must move.
    - **Height (camera on its rail):** changes the scale (now 0.0775 mm/px) and the focus, so every map is stale.
    - **Rotation (XT34RD):** the arena mm axes are parallel to the camera image, so turning the camera turns
      "up", "left" and every strip axis or quadrant with it after the next calibration.
    - The ROI offset is stored with the calibration; `Calibration.check_camera_roi` refuses a run whose camera ROI
      differs from it.

## How to adjust / maintain

!!! user "In plain words"
    Normally you only touch the camera to centre the arena or sharpen the focus, both during a calibration. Any
    move or bump afterwards means the calibration has to be checked.

1. **Centre the arena (camera position & ROI).** Run the wizard's
   [Step 2. Camera position & ROI](../user-guide/calibration-wizard.md#step-2-camera-position-roi): it shows the arena
   offset in mm and an arrow. Move the camera with the mount until the readout is green, then **Set ROI on arena**.
   Vertically there are only ±8 px (≈ 0.6 mm) of ROI play, so get the vertical position right with the mount.
2. **Focus.** Turn the lens focus ring in [Step 3. Camera focus](../user-guide/calibration-wizard.md#step-3-camera-focus)
   (click a fly-sized object; maximise the sharpness meter). The same meter is in
   [Focus, live view & arena check](../user-guide/focus-live-view.md#camera-and-projector-focus).
3. **After any camera move or bump**: the calibration no longer fits. Run `python scripts/calibrate.py --verify`;
   if the ROI or arena check fails, recalibrate.
4. **Heat sink**: keep its fins clear; spare heat sinks were bought (3 in total).
5. **Cable**: the 20 m GigE cable carries all frames; a loose connector shows up as `upstream_gap` events and
   dropped frames in the run summary.

!!! safety "Safety"
    Tighten the mounting bases and dovetail clamps before letting go of the camera: it hangs about 70 cm above the
    arena and the glass.

??? tech "Under the hood: what the checks compare"
    - `calibrate.py --verify` first checks that the camera ROI matches the calibration and that the IR coating edge
      lies within 1 mm of the stored one; then it re-measures the projection (chessboard, held-out lattice, radial grid).
    - Every run also compares the arena edge with the calibration after 300 frames (`tracker.arena_check_frames`)
      and warns above 1 mm (`arena_check` event).
    - The experiment exposure (8091 µs now) and the ROI offset come from the calibration in use, not from
      `config.yaml`; the wizard targets an arena median of `camera.ir_target_level` (143) and caps the exposure at
      `camera.max_exposure_us` (9200 µs) to keep ~108 fps.
    - Frame gaps on the GigE link are counted, never hidden: each gap is an `upstream_gap` event with the missing
      frame count.

## See also

- [Filters](filters.md) — the camera filter wheel
- [Mounting](mounting.md) — the cage the mount hangs on
- [The rig, part by part: Camera](../user-guide/rig.md#camera)
- [Camera stage](../technical/camera.md) · [Calibration wizard](../user-guide/calibration-wizard.md)
