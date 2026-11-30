# Hardware

!!! user "In plain words"
    The rig is a tall aluminium cage (about 46 × 46 cm and 95 cm high) on an optical breadboard. At the bottom sits
    the **arena** where the flies walk, with an **IR backlight** under it and a ring of LEDs around it. Above the
    arena, on two metal posts, the **projector** points down and draws the stimulus on the arena floor. At the top,
    on a sliding rail mount, the **camera** looks straight down at the arena. Under the camera lens and under the
    projector lens there is a **filter wheel** that you turn by hand. These pages show every part from the lab's
    CAD model, say what each part does, and what you may adjust.

<figure markdown="span">
  ![The whole rig, isometric view from the Onshape CAD](../assets/hardware/rig_iso.png){ loading=lazy width="640" }
  <figcaption>The whole rig (Onshape assembly "Rig"). From bottom to top: breadboard and arena; projector on two posts;
  camera filter wheel (toothed disc); camera on a rail mount at the top of the cage.</figcaption>
</figure>

## The light paths

Two light paths share the arena: the camera's (infrared, from below) and the projector's (visible, from above).

```mermaid
flowchart TB
    IR["IR backlight<br/>(under the arena,<br/>switched by Kasa plug)"] -- "infrared light" --> AR
    PJ["Projector<br/>TI DLP LightCrafter 4500"] --> W25["Projector filter wheel<br/>RotaryFilter25mm<br/>none / polariser / red"]
    W25 -- "stimulus light" --> AR["Arena<br/>Ø 150 mm, flies"]
    AR -- "image of the arena" --> W50["Camera filter wheel<br/>RotaryFilter50mm<br/>none / polariser / IR"]
    W50 --> L["Kowa LM25SC<br/>25 mm lens"] --> CAM["Basler ace 2<br/>a2A2448-105g5m"]
```

<figure markdown="span">
  ![Side view schematic with light paths and heights](../assets/hardware/schematics/side_view.svg){ loading=lazy width="900" }
  <figcaption>Side view, drawn to scale from the CAD. Purple: the camera's view of the arena (rim, r 75 mm). Red: the
  projector's light, which the software clips to the coating edge (r ≈ 72.6 mm). The arena floor is ≈ 646 mm below the
  camera lens and ≈ 217 mm below the projector filter wheel.</figcaption>
</figure>

??? tech "Under the hood: where the numbers in the side view come from"
    Every height is a CAD bounding box in the Rig assembly frame (z up, breadboard top at z = 5 mm), exported by
    `docs/tools/onshape_export.py` into `docs/assets/hardware/geometry.json` (`items[].low_mm/high_mm`). The arena
    floor (z ≈ 51.2 mm) is the bottom of the hidden "Arena Cutout" body in the Arena Parts part studio (z 36.7–43.2 mm in
    the part studio, +14.5 mm in the Rig). The arena centre in the Rig frame is (x, y) ≈ (−2.6, 8.0) mm; the camera
    and lens bounding boxes are centred on the same (x, y), so the camera axis passes through the arena centre in the
    CAD. Cone half-widths are the arena rim (75 mm) and coating edge (72.6 mm, from the active calibration); the cone
    apexes are the lens front and the projector filter wheel. The SVG source
    (`docs/assets/hardware/schematics/side_view.svg`) is the editable original.

## Subsystems

<div class="grid cards" markdown>

-   :material-circle-double:{ .lg .middle } **Arena**

    ---

    Machined arena plate with a Ø 150 mm pocket, a borosilicate glass square, the arena body, LED ring.

    [:octicons-arrow-right-24: Arena](arena.md)

-   :material-camera-outline:{ .lg .middle } **Camera**

    ---

    Basler ace 2 5GigE camera, Kowa 25 mm lens, heat sink, and the FreeTranslate3D rail mount.

    [:octicons-arrow-right-24: Camera](camera.md)

-   :material-projector:{ .lg .middle } **Projector**

    ---

    TI DLP LightCrafter 4500 on two posts with right-angle clamps.

    [:octicons-arrow-right-24: Projector](projector.md)

-   :material-filter-variant:{ .lg .middle } **Filter wheels**

    ---

    The two hand-turned rotary filter mounts and which position to use when.

    [:octicons-arrow-right-24: Filters](filters.md)

-   :material-cube-outline:{ .lg .middle } **Cage & mounting**

    ---

    Breadboard, 25 mm rail cage, 34 mm dovetail rails, magnetic bases, posts.

    [:octicons-arrow-right-24: Mounting](mounting.md)

-   :material-lan:{ .lg .middle } **Connections**

    ---

    Which device is connected to the PC and how (below).

    [:octicons-arrow-right-24: Connections](#connections)

</div>

<figure markdown="span">
  ![Rig, front view](../assets/hardware/rig_front.png){ loading=lazy width="420" }
  ![Rig, side view](../assets/hardware/rig_right.png){ loading=lazy width="420" }
  <figcaption>Front (left) and side (right) views of the CAD. In the side view the projector sits to one side of the camera
  axis: its image is thrown off-axis (see <a href="projector.md">Projector</a>).</figcaption>
</figure>

## Connections

<figure markdown="span">
  ![Connection schematic](../assets/hardware/schematics/connections.svg){ loading=lazy width="900" }
  <figcaption>What is connected to the rig PC. Solid lines: direct cables; purple dashed: over the network;
  orange: mains power through the smart plug.</figcaption>
</figure>

??? tech "Under the hood: where each link comes from"
    | Link | Source |
    |---|---|
    | Camera → PC, GigE | `src/flyclopszero/camera/basler.py` (pypylon); cable from the lab purchase record (EO #68-472) |
    | PC → projector, DP-1 | `config.yaml` `display.sync_display: DP-1`, `display.position: [0, 0]`, `display.refresh_hz: 59.81` |
    | PC → Kasa plug | `config.yaml` `hardware.ir_backlight.host: 192.168.0.1`; `src/flyclopszero/io/power.py` (`KasaPlug`, python-kasa) |
    | PC → Raspberry Pi | `config.yaml` `hardware.led_panel` (host `flyprojection-server`, port 65432, `ssh_user`, `client_dir`); `src/flyclopszero/io/led.py` |
    | PC → backup share | `config.yaml` `backup.dest: /mnt/hermes/FlyCLOPS-Zero`, `backup.time: "02:30"`; `scripts/backup_data.py` |
    | PC model | [The rig, part by part](../user-guide/rig.md#the-pc) and `config.yaml` `realtime:` comments (i9-14900K) |

    Nothing in `src/` or `scripts/` talks to the projector over USB or uses its pattern mode or triggers
    (`grep -riE "lightcrafter|dlp|usb" src scripts` finds nothing relevant): the projector is driven as a plain display.

## Bill of materials

!!! user "In plain words"
    This is every physical item in the CAD, plus items the lab bought for the rig that the CAD does not draw (power
    supplies, cables, the Raspberry Pi). "Price paid" is what the lab paid at the time; it is **not a quote**. Items
    marked **probable** come from purchase records whose match to the rig has not been confirmed yet.

| Subsystem | Item | Qty in rig | Vendor / part number | What it does | Price paid (historical) |
|---|---|---|---|---|---|
| Camera | Basler ace 2 a2A2448-105g5m, mono, 5GigE | 1 | Edmund Optics [#28-599](https://www.edmundoptics.com/p/basler-ac2-a2a2448-105g5mbas-monochrome-5gige-camera/51956/) | films the arena (IR) | $1,179.00 |
| Camera | Kowa LM25SC 25 mm lens | 1 | Machine Vision Store [LSKA322](https://machinevisionstore.com/catalog/details/1245) | camera lens (CAD "lm25sc") | $607.00 |
| Camera | Basler heat sink for ace 2 | 1 (3 bought) | Basler 2200000998 ([Basler shop](https://www.baslerweb.com/en-us/shop/heat-sink-for-ace-2/)) | cools the camera | $12.50 |
| Camera | ace 2 GigE power supply, M8 6-pin | 1 | Edmund Optics [#16-644](https://www.edmundoptics.com/p/ace2-gige-power-supply-m8-6pin/44090/) | camera power (not in CAD) | $59.00 |
| Camera | GigE Cat6 SSTP cable, 20 m | 1 | Edmund Optics [#68-472](https://www.edmundoptics.com/p/cable-gige-cat-6-sstp-20m/23103/) | camera → PC (not in CAD) | $29.00 |
| Camera | ace 2 1/4-20 tripod mount adapter | bought, not in CAD | Edmund Optics [#16-641](https://www.edmundoptics.com/p/ace2-14-tripod-mount-adapter/44087/) | role in the rig not documented | $29.00 |
| Projector | TI DLP LightCrafter 4500 evaluation module | 1 | EKB Technologies, DLPCR4500EVM ([EKB](https://www.ekbtechnologies.com/e-store/dlp-lightcrafter-4500?options=poi-5cb86ca0420bb%2Cpoi-5cb86ca026051%2Cpoi-66584500d8858); [TI](https://www.ti.com/tool/DLPLCR4500EVM)) | draws the stimulus | $1,143.90 |
| Projector | AC adapter | 1 | EKB Technologies AC-12V5AINTL | the LightCrafter 4500's AC adapter | $34.90 |
| Projector | fan control module | 1 | EKB Technologies (bought with the projector; part number not recorded) | projector fan control | — |
| Projector | USB cable | 1 | EKB Technologies, part number recorded as CAB-USBm-… (confirm full number) | for TI's configuration GUI/API; not used by FlyCLOPS-Zero | $10.00 |
| Projector | Ø 1/2" post, 12" (TR12) | 2 | Thorlabs [TR12](https://www.thorlabs.com/thorproduct.cfm?partnumber=TR12) | vertical projector posts | no record |
| Projector | Ø 1/2" post, 3" (TR3) | 6 | Thorlabs [TR3](https://www.thorlabs.com/thorproduct.cfm?partnumber=TR3) | short cross posts holding the projector plate | no record |
| Projector | right-angle post clamp (RA90) | 4 | Thorlabs [RA90](https://www.thorlabs.com/thorproduct.cfm?partnumber=RA90) | join the posts ("90deg Adaptor") | no record |
| Projector | Adapter plate (custom, 254 × 25 mm) | 1 | made in-house / not recorded | holds the two posts on the breadboard | — |
| Filters | RotaryFilter50mm wheel (4 parts; 2 printed in PLA) | 1 | custom (CAD) | camera filter wheel | — |
| Filters | RotaryFilter25mm wheel (4 parts; 2 printed in PLA) | 1 | custom (CAD) | projector filter wheel | — |
| Filters | Hoya IR76N 760 nm longpass, Ø 50 mm | 1 | Edmund Optics [#66-103](https://www.edmundoptics.com/p/ir-76-760nm-50mm-dia-longpass-filter/20635/) | camera IR filter | $88.00 |
| Filters | 640 nm CWL, 10 nm FWHM bandpass, Ø 25 mm mounted | 1 | Edmund Optics [#65-713](https://www.edmundoptics.com/p/640nm-cwl-10nm-fwhm-25mm-mounted-diameter/20231/) | projector "red" filter | $165.00 |
| Filters | 150 × 150 mm linear polariser sheet XP42-100, laser-cut to Ø 50 mm and Ø 25 mm | 1 sheet | Edmund Optics [#19-956](https://www.edmundoptics.com/p/150-x-150mm-Linear-Polarizer-XP42-100/47345) | polariser position in both wheels | $65.00 |
| Filters | polarisers (camera and projector) | 2 | no record | glare control during calibration | — |
| Arena | Machined arena — Xometry, details pending | 1 | Xometry (order details pending) | the arena plate with the Ø 150 mm pocket | — |
| Arena | Borosilicate glass square 7" × 7" × 1/8" | 1 | McMaster-Carr [8476K17](https://www.mcmaster.com/8476K17/) | glass square over the arena (CAD "Glass") | $24.99 each |
| Arena | Body, LED Base, LED Array Support, Led Array Cap | 1 each | custom (CAD; Body and Support PLA, LED Base acrylic) | arena housing and LED ring holder | — |
| Arena | 8×32 WS2812B LED matrix — **probable** | 2 | Amazon [B07P5TSKX8](https://www.amazon.com/WESIRI-WS2812B-Flexible-Individually-Addressable/dp/B07P5TSKX8) | LED ring around the arena (CAD "LED Array 1/2"), kept black | $31.98 |
| Arena | 3-pin JST SM connectors — **probable** | 1 pack | Amazon [B0BW777LBK](https://www.amazon.com/WESIRI-3pin-JST-SM-Connectors/dp/B0BW777LBK) | LED wiring | $6.99 |
| Arena | IR backlight | 1 | no record, not in CAD | lights the arena from below | — |
| Electronics | Raspberry Pi 4 case — **probable** | 1 | Amazon [B0C1NJP77D](https://www.amazon.com/Raspberry-Miuzei-Heatsink-Passive-Cooling/dp/B0C1NJP77D) | case for `flyprojection-server` | $9.99 |
| Electronics | CanaKit 3.5 A Raspberry Pi 4 power supply — **probable** | 1 (2 bought) | Amazon [B07TYQRXTK](https://www.amazon.com/CanaKit-Raspberry-Power-Supply-USB-C/dp/B07TYQRXTK) | Pi power | $9.99 |
| Electronics | Kasa smart plug (TP-Link) | 1 | Amazon [B079B7SHD8](https://www.amazon.com/Kasa-Smart-Wi-Fi-Plug-TP-Link/dp/B079B7SHD8) | switches the IR backlight | $15.50 |
| Mounting | MB18 aluminium breadboard 457 × 457 × 12.7 mm | 1 | Thorlabs [MB18](https://www.thorlabs.com/thorproduct.cfm?partnumber=MB18) | base of the rig | no record |
| Mounting | XE25L36 25 mm rail, 36" | 4 + 4 cut | Thorlabs [XE25L36](https://www.thorlabs.com/thorproduct.cfm?partnumber=XE25L36) | cage uprights (914 mm) and top frame (406 mm pieces) | $49.90 |
| Mounting | RM1G construction cube | 4 | Thorlabs [RM1G](https://www.thorlabs.com/thorproduct.cfm?partnumber=RM1G) | top corners of the cage | $20.43 |
| Mounting | SH6M10LP M6 low-profile channel screws (pack of 100) | 1 pack | Thorlabs [SH6M10LP](https://www.thorlabs.com/thorproduct.cfm?partnumber=SH6M10LP) | rail fasteners (not in CAD) | $27.56 |
| Mounting | BA2R magnetic mounting base | 4 | Thorlabs [BA2R](https://www.thorlabs.com/thorproduct.cfm?partnumber=BA2R) | the four "34mm Mount" feet of the camera mount | $21.86 |
| Mounting | XT34RL2 34 mm rail, 2 m (cut to 3 × 387 mm) | 1 | Thorlabs [XT34RL2](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34RL2) | camera mount rails | $70.09 |
| Mounting | XT34RA2 right-angle bracket | 2 | Thorlabs [XT34RA2](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34RA2) | joins cross rail to side rails | $30.60 |
| Mounting | XT34C2 double dovetail clamp | 4 (6 bought) | Thorlabs [XT34C2](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34C2) | "Dovetail Clamp" sliders | $22.93 |
| Mounting | XT34RD double dovetail rotation clamp | 1 | Thorlabs [XT34RD](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34RD) | "Dovetail Rotation": vertical rail to cross rail | $155.62 |
| Mounting | XT34DP-500 double dovetail rail (cut to 254 mm) | 1 | Thorlabs [XT34DP-500](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34DP-500) | vertical camera rail (height) | $52.56 |
| Mounting | XT34HP dovetail mounting clamp | 1 | Thorlabs [XT34HP](https://www.thorlabs.com/thorproduct.cfm?partnumber=XT34HP) | "Camera Dovetail Clamp": camera to vertical rail | $62.67 |

??? tech "Under the hood: how this table was made"
    - **CAD rows**: `docs/assets/hardware/bom_purchased.csv`, a roll-up of the Rig's multi-level BOM
      (`GET /assemblies/.../bom?indented=true&multiLevel=true`, raw rows in `bom_rig.json`). A vendor STEP import shows
      up as many bodies of one name under one parent (the camera STEP has 28 bodies, the lens 23, the projector 41); the
      roll-up counts those as **one** item and multiplies by the parent quantities (e.g. 4 × "34mm Mount" → 4 BA2R).
    - **Vendor part numbers**: the CAD's part-number and vendor fields are empty. The numbers come from the vendor STEP
      file names (`XT34RD-Step`, `RA90-Step`, …; body names like `6723-E0W` are Thorlabs' internal item numbers) and from
      the lab's purchase records. Links to Thorlabs use `thorproduct.cfm?partnumber=<PN>`.
    - **Prices** are unit prices from the purchase records (historical, not quotes; currency USD).
    - **Probable** = a purchase record whose role in this rig the operator has not yet confirmed.

**Known-item subtotals** (price paid, only where every item of the group has a price):

| Group | Items | Subtotal |
|---|---|---|
| Camera electronics | camera, lens, heat sink (1), power supply, 20 m cable | $1,886.50 |
| Camera rail mount | BA2R × 4, XT34RL2, XT34RA2 × 2, XT34C2 × 4, XT34RD, XT34DP-500, XT34HP | $581.30 |
| Projector + EKB accessories | LightCrafter 4500, AC adapter, USB cable (posts and clamps have no record) | $1,188.80 (incomplete) |

The cage (MB18 has no record), the filters (polarisers have no record) and the arena (Xometry order pending) have no
complete subtotal.

!!! tip "Re-ordering"
    Prices above are what the lab paid at the time; check the vendor page for the current price and availability.
    Thorlabs, Edmund Optics and McMaster-Carr part numbers are stable; Amazon listings (ASINs) change often, so
    re-check the specification (e.g. WS2812B, 8 × 32, 5 V) rather than the listing. The camera, lens and projector
    must be the **same models**: the calibration, exposure limits (`camera.max_exposure_us`) and display settings
    (`display.refresh_hz`) assume them.

## Open questions for the lab

!!! question "Please confirm (operator)"
    - **Which opening holds which filter** in each wheel (not recorded in CAD).
    - **LED ring**: are the two 8 × 32 WS2812B matrices, JST connectors, Pi 4 case and CanaKit supply the LED panel and
      `flyprojection-server`? *(probable)*
    - **IR backlight panel**: make, model and where exactly it sits (not in CAD, no purchase record).
    - **Arena coating**: the sprayed coating on the arena floor (product, how applied) is not recorded.
    - **Machined arena**: Xometry order details (drawing, price) for the record. Material confirmed: **white Delrin**.
    - **Projector USB cable**: full EKB part number (recorded as `CAB-USBm-…`).
    - **Projector video cable**: how DP-1 reaches the projector's Mini HDMI input (cable or adapter).
    - **Tripod mount adapter** (EO #16-641): is it used on the rig? It is not in the CAD.
    - **Projector clearance**: on the real rig the camera's view *just misses* the projector body (operator); the CAD
      places it partly inside the view, so the CAD height/offset is probably off. Measure the projector's lowest
      inner edge (height above the arena floor and horizontal distance from the camera axis) and compare with the
      [field-of-view check](projector.md#clearance-from-the-cameras-view).

## How the CAD was exported

??? tech "Under the hood: CAD source and how to regenerate"
    - Onshape document **FlyCLOPS** (`did a6e12e30899b591128fba797`), default workspace **Main**
      (`wid da58a65acfeee9fbd8c68898`), **workspace microversion `d809141324229e388a81b106`**, last modified
      **2026-04-28 17:21 UTC**. These pages show this workspace state, not a named version (the latest named version,
      "V2-SimpleArenaPlate", is from 2025-02-13).
    - The document has **no drawing elements**; all figures are shaded views rendered by Onshape.
    - Top assembly "Rig" (`aee9eb1a9e2853c944b3c872`) contains 7 sub-assemblies: Arena, Arena Cage, Camera,
      FreeTranslate3D Camera Mount, Projector Assembly, RotaryFilter50mm, RotaryFilter25mm.
    - Overall bounding box: 508 × 457 × 953 mm (x × y × z).
    - Regenerate everything (read-only GET requests; keys from `~/.bashrc`):

        ```bash
        bash -ic 'source ~/.bashrc >/dev/null 2>&1; ~/mambaforge/envs/flyclops-zero/bin/python docs/tools/onshape_export.py'
        ```

        It writes the PNGs, `bom_*.json/csv`, `bom_purchased.csv`, `geometry.json` and `manifest.json` (ids,
        microversion, dates) to `docs/assets/hardware/`. See [Building these docs](../development/docs.md#onshape-cad-export).
    - The schematics in `docs/assets/hardware/schematics/*.svg` are hand-made SVGs (editable originals); their numbers
      come from `geometry.json`, `config.yaml` and the active calibration (`scripts/calibrations.py show`).

## See also

- [Arena](arena.md) · [Camera](camera.md) · [Projector](projector.md) · [Filters](filters.md) · [Mounting](mounting.md)
- [The rig, part by part](../user-guide/rig.md) — the same parts from the software's point of view
- [Calibration wizard](../user-guide/calibration-wizard.md)
- [Calibration internals](../technical/calibration.md)
