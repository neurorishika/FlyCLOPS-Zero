# Hardware

!!! user "In plain words"
    The rig is a tall aluminium cage (about 46 × 46 cm and 95 cm high) on an optical breadboard. A camera at the top
    films the flies; a projector in the middle draws the stimulus on the arena floor. These pages show every part
    from the lab's CAD model, what it does, and what you may adjust.

From bottom to top:

1. The **arena** where the flies walk, with an **IR backlight** under it and a ring of LEDs around it.
2. The **projector**, on two metal posts above the arena, pointing down.
3. The **camera**, on a sliding rail mount at the top, looking straight down at the arena.

Under the camera lens and under the projector lens there is a **filter wheel** that you turn by hand.

<figure markdown="span">
  ![The whole rig, isometric view from the Onshape CAD](../assets/hardware/rig_iso.png){ loading=lazy width="640" }
  <figcaption>The whole rig (Onshape assembly "Rig"). From bottom to top: breadboard and arena; projector on two posts;
  camera filter wheel (toothed disc); camera on a rail mount at the top of the cage.</figcaption>
</figure>

## The light paths

!!! user "In plain words"
    Two kinds of light reach the arena: invisible infrared from below, which the camera uses to see the flies,
    and the visible stimulus from the projector above, which the flies see. During experiments the camera's
    filter blocks the stimulus, so what is projected never disturbs the tracking.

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
  <figcaption markdown="span">Side view, drawn to scale from the CAD. Purple: the camera's view of the arena (rim, r 75 mm). Red: the
  projector's light, which the software clips to the coating edge (r ≈ 72.6 mm). In the CAD the arena floor is ≈ 685 mm
  below the camera lens and ≈ 213 mm below the projector filter wheel. ([open full size](../assets/hardware/schematics/side_view.svg))</figcaption>
</figure>

??? tech "Under the hood: wavelengths, exposures and what each path is used for"
    - **Camera path:** 850 nm backlight → Hoya IR76N 760 nm longpass → camera. The projected stimulus is blocked, so
      tracking sees only the backlit floor; exposure from the calibration (8091 µs now), ~108 fps.
    - **Projector path:** RGB LEDs, 1280 × 800 at 59.81 Hz on DP-1, optionally through the 640 nm / 10 nm bandpass
      (`red`). The renderer clips the stimulus to the coating edge (`display.mask_arena`).
    - **Calibration** swaps the IR filter for polarisers and switches the backlight off, so the camera sees the
      projected light; its exposure is a whole number of projector frames (16.72 ms).
    - Because the camera never sees the stimulus during runs, "fly on stimulus" is computed from geometry in arena
      mm, never from pixels; what was shown is recorded in `experiment_frames` and `stimulus.mp4`.
    - The backlight is switched by the Kasa plug (`hardware.ir_backlight`: `required: true`, `off_at_end: true`).

## Subsystems

<div class="grid cards" markdown>

-   :material-circle-double:{ .lg .middle } **Arena**

    ---

    Machined Delrin plate with a 2.5 mm deep Ø 150 mm dish, glass lid, printed Body, IR backlight, LED ring.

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

    Breadboard, 25 mm rail cage, 34 mm dovetail rails, mounting bases, posts.

    [:octicons-arrow-right-24: Mounting](mounting.md)

-   :material-lan:{ .lg .middle } **Connections**

    ---

    Which device is connected to the PC and how (below).

    [:octicons-arrow-right-24: Connections](#connections)

-   :material-format-list-checks:{ .lg .middle } **Bill of materials**

    ---

    Every part with vendor, part number and price; downloadable per subsystem; laser-cut and drawing files.

    [:octicons-arrow-right-24: Bill of materials](bom.md)

</div>

<div class="grid" markdown>

<figure markdown="span">
  ![Rig, front view](../assets/hardware/rig_front.png){ loading=lazy width="420" }
  <figcaption>Front view of the CAD.</figcaption>
</figure>

<figure markdown="span">
  ![Rig, side view](../assets/hardware/rig_right.png){ loading=lazy width="420" }
  <figcaption markdown="span">Side view: the projector sits to one side of the camera axis; its image is thrown off-axis (see
  [Projector](projector.md)).</figcaption>
</figure>

</div>

## Connections

!!! user "In plain words"
    The camera sends its pictures to the PC over one long network cable, and the PC sends the stimulus to the
    projector as a second screen (DisplayPort out, HDMI into the projector). The IR backlight's smart plug and the
    Raspberry Pi that drives the LED ring are reached over the network.

<figure markdown="span">
  ![Connection schematic](../assets/hardware/schematics/connections.svg){ loading=lazy width="900" }
  <figcaption markdown="span">What is connected to the rig PC. Solid lines: direct cables; purple dashed: over the network;
  orange: mains power through the smart plug. ([open full size](../assets/hardware/schematics/connections.svg))</figcaption>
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

    The software never talks to the projector over USB and does not use its pattern mode or triggers: the projector
    is driven as a plain display.

## Bill of materials

!!! user "In plain words"
    The complete parts list, screws included, is on its own page, with a spreadsheet to download for the whole rig
    and for each subsystem: **[Bill of materials](bom.md)**.

| Subsystem | Main parts |
|---|---|
| [Arena](bom.md#arena) | machined Delrin plate (Xometry), glass, printed Body, laser-cut LED Base, Plasti Dip coating |
| [IR backlight](bom.md#ir-backlight) | 850 nm LED strip (Waveform Lighting), dimmer, Kasa smart plug |
| [LED ring](bom.md#led-ring) | two WS2812B 8 × 32 matrices, Raspberry Pi 4 |
| [Camera](bom.md#camera) and [mount](bom.md#camera-mount) | Basler ace 2, Kowa 25 mm lens, heat sink; Thorlabs 34 mm dovetail rails |
| [Projector](bom.md#projector) | TI DLP LightCrafter 4500 (EKB), DP → HDMI adapter + Mini-HDMI cable, Thorlabs posts |
| [Filters](bom.md#filters) | printed filter wheels, IR longpass, 640 nm bandpass, polariser sheet |
| [Cage](bom.md#cage) | MB18 breadboard, XE25 rails, RM1G cubes |

Drawings and cut files for the parts made in the lab: [Bill of materials → Fabrication files](bom.md#fabrication-files).

## Open questions for the lab

!!! question "Still to record (operator)"
    - The rating of the LED matrices' 5 V adapter (the [Bill of materials](bom.md#led-ring) assumes 5 V 4 A).

    The projector position is not measured: it is set on the rig so that the camera sees the whole arena and the
    projected image covers it ([Clearance from the camera's view](projector.md#clearance-from-the-cameras-view)).

## See also

- [Arena](arena.md) · [Camera](camera.md) · [Projector](projector.md) · [Filters](filters.md) · [Mounting](mounting.md)
- [The rig, part by part](../user-guide/rig.md) — the same parts from the software's point of view
- [Calibration wizard](../user-guide/calibration-wizard.md)
- [Calibration internals](../technical/calibration.md)
