# The rig, part by part

!!! user "In plain words"
    The rig has six parts that work together: a **camera** that films the flies, an **IR
    backlight** that makes the flies visible to the camera, a **projector** that shows the
    stimulus, the **arena** the flies walk in, an **LED panel** (kept dark), and the **PC** that
    runs everything.

This page explains what each part does, which settings belong to it, and which filter positions
to use.

## How the parts connect

The diagram shows how the parts are **connected**, not where they physically sit on the bench.

```mermaid
flowchart TB
    IR["IR backlight<br/>(Kasa smart plug)"] -- "infrared light" --> Arena["Arena<br/>🪰 flies"]
    PC["Rig PC"] -- "network: on/off" --> IR
    Arena -- "image through filter" --> CAM["Basler camera"]
    CAM -- "Ethernet" --> PC
    PC -- "display DP-1" --> PROJ["Projector"]
    PROJ -- "stimulus light" --> Arena
    PC -- "network + SSH" --> PI["Raspberry Pi"]
    PI --> LED["LED panel<br/>(kept black)"]
    PC -- "DisplayPort / HDMI" --> MON["Operator monitor<br/>(run console)"]
```

The details behind each box:

| Part | Details |
|---|---|
| Arena | 75 mm radius |
| IR backlight | Kasa smart plug at 192.168.0.1; infrared light, which flies can't see |
| Camera | Basler, 2048×2048 at ~108 fps, 5GigE; filter IR (experiments) or polariser (calibration) |
| Rig PC | NVIDIA GPU |
| Projector | 1280×800 at 59.81 Hz on display DP-1; filter red / none / polariser |
| Raspberry Pi | `flyprojection-server` |
| LED panel | 64×8 WS2812B |

The physical parts (CAD drawings, part numbers, bill of materials) are in the [Hardware](../hardware/index.md)
section. The connection schematic below shows the same links with their software settings.

<figure markdown="span">
  [![Connection schematic](../assets/hardware/schematics/connections.svg){ loading=lazy width="900" }](../assets/hardware/schematics/connections.svg)
  <figcaption>What is connected to the rig PC, and through which setting. Solid: direct cable; purple dashed: network;
  orange: mains power through the smart plug. <i>Click the image to enlarge.</i></figcaption>
</figure>

Sources for every link: [Hardware → Connections](../hardware/index.md#connections).

??? tech "Under the hood"
    Each link is one config key and one module: camera `camera:` → `camera/basler.py` (pypylon);
    projector `display.sync_display` (`DP-1`), `display.position` → `projection/gl_renderer.py`;
    IR plug `hardware.ir_backlight.host` → `io/power.py` (`KasaPlug`, python-kasa); LED panel
    `hardware.led_panel.host` / `.port` → `io/led.py` (TCP, client started over SSH). The plug and the
    panel are set up by `setup_hardware()` in `run/session.py`, only for Basler-camera runs.

## Filter positions

Both the camera and the projector have filters that you **turn by hand**. Getting these right is
the most common thing to forget.

| | Calibration | Experiments |
|---|---|---|
| **Camera** filter | **polariser** | **IR** |
| **Projector** filter | **polariser** | **red** (red-only stimulation) or **none** |
| IR backlight | off for every projector measurement (the wizard does this) | **on** (the run switches it on) |
| Uniformity step of calibration | camera on polariser, **projector none** | |

!!! warning "Why it matters"
    - With the camera on **IR**, it sees only the backlight, so the flies are dark shapes on a
      bright background. This is what tracking needs. It cannot see the stimulus at all.
    - During **calibration** the camera must see the projected light, so the IR filter must be
      **out** of the way (polariser in). With the IR filter in, a projected white screen barely
      shows up.
    - The two polarisers are rotated until there is **no saturated glare spot** (a bright
      reflection of the projector lens).

??? tech "Under the hood"
    No filter has a sensor: the software never knows the filter positions. It only switches the IR
    backlight (runs: `setup_hardware()` in `run/session.py`; wizard: `rig.set_backlight()` per page in
    `calibration/gui.py`). A wrong filter therefore shows up indirectly: no flies detected / clock never
    starts in a run, or failed visibility and registration checks in the wizard.

## Camera

!!! user "In plain words"
    A Basler industrial camera looks at the whole arena and takes about 108 pictures a second.
    Only a 2048 × 2048 square of its sensor (the **ROI**, region of interest) is used, positioned
    over the arena. If the camera or the arena is moved, that square no longer fits the
    calibration, and the software will tell you.

- Model: Basler a2A2448-105g5m (5GigE, monochrome). The full sensor is 2472 × 2064 pixels, so
  the 2048 × 2048 ROI has only ±8 px of vertical freedom.
- Exposure for experiments ≈ 8–9 ms (measured by the calibration wizard and stored with the calibration), gain 0.
- One arena pixel is about 0.0775 mm (≈ 12.9 px per mm).
- Filter positions: none / polariser / IR.

??? tech "Under the hood"
    Config section `camera:` in `config.yaml`:

    ```yaml
    camera:
      type: basler          # basler | synthetic | replay
      width: 2048
      height: 2048
      # ROI offset/size and experiment exposure: taken from the calibration in use when it records
      # them; the values here are only a fallback for files that do not
      offset_x: 260
      offset_y: 8
      exposure_us: 8091
      ir_target_level: 143  # wizard: IR-lit arena median for the experiment exposure
      max_exposure_us: 9200 # cap that keeps ~108 fps
      gain: 0.0
      fps: 0                # 0 = free run
      ring_slots: 128       # shared-memory buffer (128 × 4 MB)
    ```

    `load_rig_config` replaces `width/height/offset_x/offset_y` and `exposure_us` with the values the
    calibration in use records (measured by the wizard's camera-position step): from the
    [calibration store](calibrations.md)'s registry, or from the file's own attributes for a file outside
    the store. `config.yaml`'s values are only a fallback for files that do not record them. `--set`
    overrides still win. `Calibration.check_camera_roi` refuses a run whose ROI differs from the
    calibration's (possible only with a `--set camera.offset_…` override, or a file without a recorded ROI). Grabbing: `src/flyclopszero/camera/basler.py`
    (`GrabStrategy_OneByOne`, zero-copy); `frame_id` is the unwrapped 16-bit BlockID. See
    [Camera stage](../technical/camera.md).

## IR backlight

!!! user "In plain words"
    A strip of infrared LEDs (850 nm) under the arena makes it glow brightly for the camera, so the
    flies appear as dark shapes. Flies cannot see infrared. A dimmer on its cable sets the
    brightness ([details](../hardware/arena.md#ir-backlight)).

It is plugged into a **Kasa smart plug**. Each run switches it on before the camera starts, and
off at the end. If the plug cannot be switched on, the run **will not start**.

??? tech "Under the hood"
    ```yaml
    hardware:
      ir_backlight:
        enabled: true
        host: 192.168.0.1
        required: true     # abort if the backlight cannot be switched on
        off_at_end: true
    ```
    `io/power.py` (`KasaPlug`). Skipped for synthetic and replay cameras. The calibration wizard
    forces it off for every projector measurement (`projector_mode`); `RealRig.set_backlight`
    caches the plug state.

## Projector

!!! user "In plain words"
    The projector shows the stimulus on the arena floor. It is the PC's second screen. The image
    is corrected using the calibration, so shapes land in the right place and with the same
    brightness everywhere.

- 1280 × 800 pixels, refreshed 59.81 times a second.
- The image is pre-distorted using the calibration, so shapes land in the right place in
  millimetres.
- It is evened out (flat-field), so the same brightness setting looks the same everywhere in
  the arena.
- Outside the arena the image is black.
- Filter positions: none / polariser / red.
- Connected as display output **DP-1**.

??? tech "Under the hood"
    ```yaml
    display:
      position: [0, 0]        # projector top-left in the X screen
      sync_display: DP-1      # vsync to the projector output (__GL_SYNC_DISPLAY_DEVICE)
      refresh_hz: 59.81
      late_latch_ms: 5.0      # render this long before the next vblank
      canvas_scale: 0.5       # 1024² camera-space canvas
      msaa: 4
      mask_arena: true
      flatfield: true
      dither: true
    ```
    See [Renderer stage](../technical/renderer.md) and
    [Illumination uniformity](../technical/uniformity.md).

## Arena

!!! user "In plain words"
    A round dish machined from white Delrin ([details](../hardware/arena.md)), **75 mm radius**, with a sprayed coating on its floor. The
    coating stops a little short of the machined edge. The **machined rim** (marked with marker
    lines) defines the size and centre of the arena; the **coating edge** is where the projector
    is calibrated and where stimuli are cut off.

| Circle | What it is | Used for | This rig |
|---|---|---|---|
| machined rim | machined edge of the dish, visible with the projector lit and the backlight off | scale (75 mm), centre, tracking area | r ≈ 968 px |
| coating edge | edge of the sprayed coating = edge seen under IR | stimulus mask, arena check | r ≈ 937 px ≈ 72.6 mm |

!!! safety "Safety"
    Do not move or bump the arena, the camera or the projector between calibration and
    experiments. A shift of more than 1 mm makes stimuli land in the wrong place; every run
    checks this and warns you (see [arena check](focus-live-view.md#arena-check)).

??? tech "Under the hood"
    `arena_center_px`/`arena_radius_px` and `coating_center_px`/`coating_radius_px` in the
    calibration file; both re-measurable with `scripts/calibrate.py --edges`. See
    [Calibration internals](../technical/calibration.md).

## LED panel

!!! user "In plain words"
    A ring of LEDs around the arena (two 8 × 32 WS2812B matrices) controlled by a Raspberry Pi
    called **flyprojection-server**. All current
    experiments keep it **black (off)**, just as the old system did. Each run connects to it and
    sends a black image; if the program on the Pi is not running, the run starts it over the
    network. If that fails, the run **continues** with a warning.

??? tech "Under the hood"
    ```yaml
    hardware:
      led_panel:
        enabled: true
        host: flyprojection-server
        port: 65432
        rows: 64
        cols: 8
        color: [0, 0, 0]
        autostart: true        # start LEDClient.py over ssh (key login, sudo -n), detached
        ssh_user: flyprojection
        client_dir: ws2812b_controller
    ```
    `io/led.py`: `LEDPanel.connect_or_start` returns `connected`, `started` or
    `unavailable: <reason>`. The server blanks the panel when a connection closes. Real rig
    2026-11-30: start + connect + blank in 1.5 s.

## The PC

!!! user "In plain words"
    One Linux PC runs everything. It has a powerful NVIDIA graphics card (for drawing the
    stimulus and writing videos), the camera on a network port, the operator monitor (where
    you see the run console) and the projector as a second screen. Keep the PC quiet during
    runs: other heavy programs can make the projector miss frames.

- Ubuntu 22.04, NVIDIA RTX 6000 Ada.
- Repository: `/mnt/sda1/Rishika/FlyCLOPS-Zero`. Data: `/mnt/sda1/FlyCLOPS-data` (`data_dir`),
  unless you choose another **data folder** in the run console. Calibrations:
  `/mnt/sda1/FlyCLOPS-rig/calibrations/`. Both are outside the repository, on the same disk.

??? tech "Under the hood"
    Each run uses 7 processes (camera, tracker, experiment, renderer, two recorders, logger) and
    a 512 MB shared-memory ring in `/dev/shm`. CPU pinning and SCHED_FIFO (`realtime:`) are on:
    tracker and renderer each get their own P-core pair (CPUs 12–13, 14–15) with SCHED_FIFO 50, the
    other stages run on the E-cores (16–31); see
    [Configuration keys](../reference/configuration.md#realtime) and
    [Performance & latency](../technical/performance.md).

## See also

- [Key concepts & glossary](../getting-started/concepts.md)
- [Daily checklist](daily-checklist.md)
- [Calibration wizard](calibration-wizard.md)
- [Focus, live view & arena check](focus-live-view.md)
- [Configuration keys](../reference/configuration.md)
- [Legacy FlyProjection](../legacy-flyprojection.md) (hardware of the old system)
