# Cage & mounting

!!! user "In plain words"
    Everything is built on one **aluminium breadboard** (a flat plate with a grid of threaded holes, 457 mm square).
    Four 914 mm **rails** stand up from its corners and are joined at the top by four shorter rails and four corner
    **cubes**: this is the "Arena Cage". The camera hangs from a second, lighter frame of **34 mm dovetail rails**
    that sits near the top of the cage on four **magnetic bases**. The projector stands on two **posts** bolted to the
    breadboard. Once the rig is calibrated, none of these should be loosened or moved.

<figure markdown="span">
  ![Arena Cage, isometric](../assets/hardware/arena_cage_iso.png){ loading=lazy width="300" }
  ![34mm Mount (BA2R), isometric](../assets/hardware/mount_34mm_iso.png){ loading=lazy width="300" }
  <figcaption>Left: the Arena Cage: ① MB18 breadboard; ② four XE25L36 uprights; ③ four top rails (XE25L36 cut to
  406 mm); ④ RM1G cubes at the top corners. Right: one "34mm Mount", a Thorlabs BA2R base (four of them carry the camera
  mount).</figcaption>
</figure>

## Top view

<figure markdown="span">
  ![Whole rig from above](../assets/hardware/rig_top.png){ loading=lazy width="700" }
  <figcaption>The rig from above (CAD). ① cage top rails; ② camera mount cross rail with ③ the camera, heat sink and the
  toothed camera filter wheel; ④ arena and LED ring below; ⑤ projector posts on the Adapter plate. In the CAD the
  projector body (with its board and fan) lies under the camera wheel, inside the arena's footprint.</figcaption>
</figure>

## Parts

| Part | Qty | Vendor / part number | Size / where (CAD) | What it does | Price paid (historical) |
|---|---|---|---|---|---|
| MB18 aluminium breadboard | 1 | Thorlabs [MB18](https://www.thorlabs.com/thorproduct.cfm?partnumber=MB18) | 457.2 × 457.2 × 12.7 mm (CAD body name); 6.9 kg (Onshape, aluminium) | base of the whole rig | no record |
| XE25L36 25 mm rail, 36" | 4 | Thorlabs [XE25L36](https://www.thorlabs.com/thorproduct.cfm?partnumber=XE25L36) | uprights, 914 mm | cage corners | $49.90 |
| XE25L36, cut | 4 | Thorlabs XE25L36 (CAD body `3161-E0W_CUT`) | top frame, 406 mm pieces | cage top | (from the same rails, see note) |
| RM1G construction cube | 4 | Thorlabs [RM1G](https://www.thorlabs.com/thorproduct.cfm?partnumber=RM1G) | 25 mm cubes, top corners | join uprights and top rails | $20.43 |
| SH6M10LP M6 low-profile channel screws (100) | 1 pack | Thorlabs [SH6M10LP](https://www.thorlabs.com/thorproduct.cfm?partnumber=SH6M10LP) | not in CAD | rail fasteners | $27.56 |
| BA2R magnetic mounting base ("34mm Mount") | 4 | Thorlabs [BA2R](https://www.thorlabs.com/thorproduct.cfm?partnumber=BA2R) | at the ends of the camera side rails, z 729–805 mm | hold the camera mount on the cage | $21.86 |
| XT34RL2, XT34RA2, XT34C2, XT34RD, XT34DP-500, XT34HP | see [Camera](camera.md#parts) | Thorlabs | camera mount, z 644–898 mm | FreeTranslate3D Camera Mount | see Camera |
| TR12, TR3, RA90, Adapter plate | see [Projector](projector.md#parts) | Thorlabs / custom | projector stand, z 5–393 mm | Projector Assembly | no record |

!!! note "Rail count"
    The CAD has 8 XE25L36 pieces (4 full-length uprights + 4 cut top rails); the purchase records show 4 XE25L36
    bought. Either the top rails were cut from other stock or more were bought than recorded; the operator can confirm.

??? tech "Under the hood: CAD ids and dimensions"
    - **Arena Cage** `d13438687a1c68fc2e826f42`: MB18 (part studio `daa9f7a9418bc21b7b4b3b94`), XE25L36
      (`8eaeb40a6ca587c483a7daa0`, bodies `3161-E0W` and `3161-E0W_CUT`), RM1G (`bcd37dac3609e68d1d31e507`,
      body `6573-E0W`). Sizes from per-part bounding boxes in the Rig frame (`geometry.json`).
    - **34mm Mount** `993ea911feabf8a91eb0ccd1`: BA2R (`d44d3d05341fa3834a46824d`, 3 bodies `TTN007220-E0W`).
    - Rig overall: 508 × 457 × 953 mm; the breadboard top is z = 5 mm; the cage top is z = 945 mm.
    - The MB18 mass (15.24 lb = 6.9 kg) is Onshape's, from the CAD material; the CAD's total rig mass (8.6 kg) only
      counts the parts that have a material, so it is **not** the real weight of the rig.
    - Workspace microversion `d809141324229e388a81b106` (2026-04-28). Regenerate with `docs/tools/onshape_export.py`.

## How to adjust / maintain

1. **Do not loosen** cage screws, magnetic bases or post clamps between calibration and experiments. Any shift of the
   camera, projector or arena relative to each other invalidates the calibration.
2. **After a bump** (someone leaned on the cage, a base slipped): run `python scripts/calibrate.py --verify` and look at
   the arena check of the next run ([Arena check](../user-guide/focus-live-view.md#arena-check)). Recalibrate if it
   fails ([When to calibrate](../user-guide/calibration-wizard.md#when-to-calibrate-and-when-a-check-is-enough)).
3. **Moving the camera** for centring or height uses the camera mount's clamps only ([Camera](camera.md#how-to-adjust-maintain)).
4. **No rubber anti-vibration pads** under the rig: they were tried and removed because they released odours.

## See also

- [Hardware overview](index.md) · [Camera](camera.md) · [Projector](projector.md) · [Arena](arena.md)
- [The rig, part by part](../user-guide/rig.md)
- [Daily checklist: when to check or recalibrate](../user-guide/daily-checklist.md#when-to-check-or-recalibrate)
