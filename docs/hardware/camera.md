# Camera

!!! user "In plain words"
    The camera is a **Basler ace 2** industrial camera with a **25 mm Kowa lens**, hanging at the top of the cage and
    looking straight down at the arena, about 65 cm below. A finned **heat sink** keeps it cool. It sits on a rail
    mount (the "FreeTranslate3D Camera Mount") that lets you slide it left/right, forward/back and up/down so the
    arena is centred in the picture. Under the lens is the **camera filter wheel** (IR for experiments, polariser for
    calibration, see [Filters](filters.md)).

<figure markdown="span">
  ![Camera with lens, front view](../assets/hardware/camera_front.png){ loading=lazy width="300" }
  ![Camera mount, isometric](../assets/hardware/camera_mount_iso.png){ loading=lazy width="560" }
  <figcaption>Left: ① Kowa LM25SC lens (top of the picture points down at the arena on the rig) on ② the Basler ace 2
  body. Right: the FreeTranslate3D Camera Mount: ③ two side rails ending in magnetic bases (BA2R) that hold onto the cage;
  ④ cross rail joined to them by dovetail clamps and right-angle brackets; ⑤ heat sink; ⑥ vertical dovetail rail that
  carries the camera.</figcaption>
</figure>

<figure markdown="span">
  ![Camera mount, top view](../assets/hardware/camera_mount_top.png){ loading=lazy width="440" }
  ![Camera mount, front view](../assets/hardware/camera_mount_front.png){ loading=lazy width="440" }
  <figcaption>The camera mount from above (left) and from the front (right).</figcaption>
</figure>

## Parts

| Part | Qty | Vendor / part number | What it does | Price paid (historical) |
|---|---|---|---|---|
| Basler ace 2 a2A2448-105g5m, mono, 5GigE (CAD "Basler ace 2 GigE") | 1 | Edmund Optics [#28-599](https://www.edmundoptics.com/p/basler-ac2-a2a2448-105g5mbas-monochrome-5gige-camera/51956/) | the camera | $1,179.00 |
| Kowa LM25SC 25 mm lens (CAD "lm25sc") | 1 | Machine Vision Store [LSKA322](https://machinevisionstore.com/catalog/details/1245) | lens; focus and aperture rings | $607.00 |
| Basler heat sink for ace 2 (CAD "Basler ace2 heat sink v01", body `105055`) | 1 (3 bought) | Basler 2200000998 ([Basler shop](https://www.baslerweb.com/en-us/shop/heat-sink-for-ace-2/)) | cools the camera | $12.50 |
| ace 2 GigE power supply, M8 6-pin | 1 | Edmund Optics [#16-644](https://www.edmundoptics.com/p/ace2-gige-power-supply-m8-6pin/44090/) | camera power (not in CAD) | $59.00 |
| GigE Cat6 SSTP cable, 20 m | 1 | Edmund Optics [#68-472](https://www.edmundoptics.com/p/cable-gige-cat-6-sstp-20m/23103/) | camera → PC (not in CAD) | $29.00 |
| ace 2 1/4-20 tripod mount adapter | bought, not in CAD | Edmund Optics [#16-641](https://www.edmundoptics.com/p/ace2-14-tripod-mount-adapter/44087/) | role on the rig not documented | $29.00 |
| XT34HP dovetail mounting clamp ("Camera Dovetail Clamp") | 1 | Thorlabs [XT34HP](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34HP) | clamps the camera to the vertical rail | $62.67 |
| XT34DP-500 double dovetail rail, cut to 254 mm | 1 | Thorlabs [XT34DP-500](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34DP-500) | vertical rail: camera height | $52.56 |
| XT34RD double dovetail rotation clamp ("Dovetail Rotation") | 1 | Thorlabs [XT34RD](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34RD) | joins the vertical rail to the cross rail | $155.62 |
| XT34RL2 34 mm rail, cut to 3 × 387 mm | 1 | Thorlabs [XT34RL2](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34RL2) | two side rails + one cross rail | $70.09 |
| XT34C2 double dovetail clamp ("Dovetail Clamp") | 4 (6 bought) | Thorlabs [XT34C2](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34C2) | join the cross rail to the side rails | $22.93 |
| XT34RA2 right-angle bracket | 2 | Thorlabs [XT34RA2](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34RA2) | brace the cross-rail joints | $30.60 |
| BA2R magnetic base, in "34mm Mount" | 4 | Thorlabs [BA2R](https://www.thorlabs.com/thorproduct.cfm?partnumber=BA2R) | rail-end feet that hold the mount on the cage | $21.86 |

Subtotal (price paid): camera electronics **$1,886.50** (camera, lens, one heat sink, power supply, cable); rail mount
**$581.30**. See [Bill of materials](index.md#bill-of-materials).

??? tech "Under the hood: what the software assumes about the camera"
    - Model and sensor: a2A2448-105g5m, full sensor 2472 × 2064 px, 2048 × 2048 ROI (`camera.width/height`), offset
      from the calibration (currently (260, 8)); only ±8 px of vertical play. Frame rate ~108 fps with
      `camera.max_exposure_us: 9200`; experiment exposure from the calibration (8091 µs now).
    - Grabbing: `src/flyclopszero/camera/basler.py`, `GrabStrategy_OneByOne`, zero-copy; `frame_id` is the unwrapped
      16-bit GigE BlockID. Exposure start → frame on host ≈ 18.2 ms on this rig
      ([Camera stage](../technical/camera.md)).
    - Scale at the arena: 0.0775 mm per camera px (75 mm / 968.1 px). With the 25 mm lens and the ≈ 646 mm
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

## How to adjust / maintain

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
    Tighten the magnetic bases and dovetail clamps before letting go of the camera: it hangs about 65 cm above the
    arena and the glass.

??? tech "Under the hood: CAD ids and dimensions"
    - Assemblies: **Camera** `7fbee013fcca841e6e754642` (camera STEP `IP02765201`, 28 bodies, part studio
      `4d216bbd5ae897a148af27f7`; lens `lm25sc`, 23 bodies, `ea38744f142e34d5aada0a98`), **FreeTranslate3D Camera Mount**
      `d078bce784f33bf8edc4bd91`, **Camera Dovetail Clamp** `0c1ca47aa6ef07b5a1fc8f5a` (XT34HP), **Dovetail Rotation**
      `6f24830a04d5bb45a5cc4ae1` (XT34RD), **Dovetail Clamp** `c16b83e7493ad11d34633f9f` (XT34C2), **34mm Mount**
      `993ea911feabf8a91eb0ccd1` (BA2R).
    - Heights in the Rig frame (breadboard top z = 5 mm): lens 697–790 mm, camera body 786–848 mm, heat sink
      791–843 mm, camera rails 750–784 mm, vertical rail 644–898 mm. Camera axis at (x, y) ≈ (−2.5, 8) mm, the
      arena centre.
    - Cut rail lengths: side and cross rails 387 mm (`8623-E0W-CUT1/2/3`), vertical rail 254 mm (`6721-E0W-CUT1`).
    - Workspace microversion `d809141324229e388a81b106` (2026-04-28). Regenerate with `docs/tools/onshape_export.py`.

## See also

- [Filters](filters.md) — the camera filter wheel
- [Mounting](mounting.md) — the cage the mount hangs on
- [The rig, part by part: Camera](../user-guide/rig.md#camera)
- [Camera stage](../technical/camera.md) · [Calibration wizard](../user-guide/calibration-wizard.md)
