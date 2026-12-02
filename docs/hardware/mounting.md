# Cage & mounting

!!! user "In plain words"
    Everything is built on one **aluminium breadboard** (a flat plate with a grid of threaded holes, 457 mm square).
    Once the rig is calibrated, none of the parts below should be loosened or moved.

- **Arena Cage:** four 914 mm **rails** stand up from the breadboard's corners, joined at the top by four shorter
  rails and four corner **cubes**.
- **Camera mount:** the camera hangs from a second, lighter frame of **34 mm dovetail rails** that sits near the top
  of the cage on four **mounting bases**.
- **Projector:** stands on two **posts** bolted to the breadboard.

<div class="grid" markdown>

<figure markdown="span">
  ![Arena Cage, isometric](../assets/hardware/arena_cage_iso.png){ loading=lazy width="300" }
  <figcaption>The Arena Cage: ① MB18 breadboard; ② four XE25L36 uprights; ③ four top rails (XE25L36 cut to 406 mm); ④ RM1G cubes at the top corners.</figcaption>
</figure>

<figure markdown="span">
  ![34mm Mount (BA2R), isometric](../assets/hardware/mount_34mm_iso.png){ loading=lazy width="300" }
  <figcaption>One "34mm Mount", a Thorlabs BA2R base (four of them carry the camera mount).</figcaption>
</figure>

</div>

## Top view

!!! user "In plain words"
    Seen from above, the camera hangs over the middle of the arena and the projector stands off to one side.
    "Up" on the live view is not a fixed direction in the room: it is whatever the camera's image calls up.

<figure markdown="span">
  ![Whole rig from above](../assets/hardware/rig_top.png){ loading=lazy width="700" }
  <figcaption>The rig from above (CAD). ① cage top rails; ② camera mount cross rail with ③ the camera, heat sink and the
  toothed camera filter wheel; ④ arena and LED ring below; ⑤ projector posts on the Adapter plate. In the CAD the
  projector body (with its board and fan) lies under the camera wheel, inside the arena's footprint.</figcaption>
</figure>

??? tech "Under the hood: the layout as the software sees it"
    - The arena mm frame has its origin at the machined-rim centre with x and y parallel to the camera image (y down);
      experiments' "top", "left" and strip axes refer to that image, not to the cage.
    - The camera ROI (2048², offset now (260, 8)) is centred on the arena by moving the camera mount; the projector
      is off-axis, and its image lands turned by about 180° relative to the camera. The calibration's
      `proj_to_cam` map absorbs both, so nothing assumes the two share axes.
    - In projector space the arena is centred at (528.7, 404.0) px with r 344.6 px (active calibration), so it does
      not fill the 1280 × 800 frame.
    - The arena's four #8-32 screws sit on a 9" × 7" pattern on the breadboard's 1" grid of 1/4"-20 holes.
    - The CAD's projector position is probably not the built one (in the CAD it would intrude into the camera's
      view); on the rig it is set by eye ([Clearance](projector.md#clearance-from-the-cameras-view)).

## Parts

| Part: what it does | Qty | Vendor / part number | Size / where (CAD) | Price paid (historical) |
|---|---|---|---|---|
| **MB18 aluminium breadboard**: base of the whole rig | 1 | Thorlabs [MB18](https://www.thorlabs.com/thorproduct.cfm?partnumber=MB18) | 457.2 × 457.2 × 12.7 mm, 1/4"-20 holes on a 1" grid; 6.9 kg (Onshape, aluminium) | lab stock (list $333.95) |
| **XE25L36 25 mm rail, 36"**: cage corners | 4 | Thorlabs [XE25L36](https://www.thorlabs.com/thorproduct.cfm?partnumber=XE25L36) | uprights, 914 mm | $49.90 |
| **XE25L36, cut**: cage top | 4 | Thorlabs XE25L36 (CAD body `3161-E0W_CUT`) | top frame, 406 mm pieces | (from the same rails, see note) |
| **RM1G construction cube**: join uprights and top rails | 4 | Thorlabs [RM1G](https://www.thorlabs.com/thorproduct.cfm?partnumber=RM1G) | 25 mm cubes, top corners | $20.43 |
| **SH6M10LP M6 low-profile channel screws (100)**: fix the BA2R bases in the upright rails' channels | 1 pack | Thorlabs [SH6M10LP](https://www.thorlabs.com/thorproduct.cfm?partnumber=SH6M10LP) | not in CAD | $27.56 |
| **BA2R mounting base ("34mm Mount")**: hold the camera mount on the cage uprights | 4 | Thorlabs [BA2R](https://www.thorlabs.com/thorproduct.cfm?partnumber=BA2R) | at the ends of the camera side rails, z 729–805 mm | $21.86 |
| **XT34RL2, XT34RA2, XT34C2, XT34RD, XT34DP-500, XT34HP**: FreeTranslate3D Camera Mount | see [Camera](camera.md#parts) | Thorlabs | camera mount, z 680–934 mm | see Camera |
| **TR12, TR3, RA90, Adapter plate**: Projector Assembly | see [Projector](projector.md#parts) | Thorlabs / custom | projector stand, z 5–393 mm | lab stock |

!!! note "Rails, fixings and where the rig stands"
    - **Rails:** 4 full-length XE25L36 uprights plus two more XE25L36 cut in-house into the four ≈ 406 mm top rails;
      the cut ends were **tapped 1/4"-20** for the cube screws (or order Thorlabs XE25-CUSTRAIL cut-to-length rails).
    - **Uprights → breadboard:** Thorlabs [XE25T1](https://www.thorlabs.com/thorproduct.cfm?partnumber=XE25T1)
      drop-in T-nuts with 1/4"-20 screws of the right length.
    - **Where it stands:** the breadboard sits directly (no feet) on the lowest rack of an insect incubator that
      controls temperature and humidity. Any incubator with room for the 18" × 18" breadboard and ≈ 0.95 m of
      height works.
    - Screws and the remaining fixings: [Bill of materials → Cage](bom.md#cage).

## How to adjust / maintain

1. **Do not loosen** cage screws, mounting bases or post clamps between calibration and experiments. Any shift of the
   camera, projector or arena relative to each other invalidates the calibration.
2. **After a bump** (someone leaned on the cage, a base slipped): run `python scripts/calibrate.py --verify` and look at
   the arena check of the next run ([Arena check](../user-guide/focus-live-view.md#arena-check)). Recalibrate if it
   fails ([When to calibrate](../user-guide/calibration-wizard.md#when-to-calibrate-and-when-a-check-is-enough)).
3. **Moving the camera** for centring or height uses the camera mount's clamps only ([Camera](camera.md#how-to-adjust-maintain)).
4. **No rubber anti-vibration pads** under the rig: they were tried and removed because they released odours.

??? tech "Under the hood: why a small shift matters"
    The calibration maps camera pixels to projector pixels and both to arena millimetres, at ≈ 0.0775 mm per camera
    pixel. A camera that moves by 0.1 mm at the arena already shifts every tracked position by more than one pixel,
    and a projector that tilts moves the stimulus relative to the flies. `calibrate.py --verify` re-measures the
    arena circles and the projector lattice against the stored calibration and reports the error in mm; the arena
    check at the start of each run compares the arena edge with the calibration
    ([Calibration internals](../technical/calibration.md)).

## See also

- [Hardware overview](index.md) · [Camera](camera.md) · [Projector](projector.md) · [Arena](arena.md)
- [The rig, part by part](../user-guide/rig.md)
- [Daily checklist: when to check or recalibrate](../user-guide/daily-checklist.md#when-to-check-or-recalibrate)
