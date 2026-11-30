# Focus, live view & arena check

!!! user "In plain words"
    Three small helper programs, each started from a terminal:

    - **`run_focus.py`** shows a white grid on the projector and a live camera picture with a
      **sharpness score**, so you can focus both lenses.
    - **`view_live.py`** shows the tracking picture of a run that is already going, in its own
      window (for example on another screen).
    - **`check_arena.py`** checks that the arena is still exactly where the calibration expects
      it, and tells you the difference in millimetres.

All commands below are run from the repository folder:

```bash
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
```

!!! safety "One program at a time"
    `run_focus.py` and `check_arena.py` open the **real camera**. Don't run them while the run
    console has a run going or while the calibration wizard is open: only one program can use
    the camera. `view_live.py` does not use the camera and is always safe.

## Camera and projector focus

```bash
~/mambaforge/envs/flyclops-zero/bin/python scripts/run_focus.py               # grid + camera
~/mambaforge/envs/flyclops-zero/bin/python scripts/run_focus.py --no-camera   # grid only
```

What happens:

1. The **projector** shows a white grid of lines every 50 projector pixels on black (the same
   pattern as the old `focus.py`). Change the spacing with `--step`, e.g. `--step 25`.
2. Unless you gave `--no-camera`, the program **switches the IR backlight on**, opens the camera
   at the experiment exposure, and opens a window called **camera focus** on your monitor.
3. The camera window shows the live image with a green text line:
   `sharpness 1234.5  (best 1500.2)  exposure 8091us` and a green bar. The bar is the current
   score as a fraction of the best score seen so far.

**Focusing the camera**

1. Put the camera filter on **IR** (backlight picture). Put something with fine detail in the
   arena, for example a fly-sized object or a printed pattern.
2. Turn the camera's focus ring slowly. Watch the **sharpness** number: it is highest when the
   image is sharpest. Go past the peak, then come back to where the bar is fullest (the score
   is close to **best**).

**Focusing the projector**

1. Look at the grid on the arena floor (by eye). Turn the projector's focus until the lines are
   thin and crisp across the whole arena.

**Keys** (in the camera focus window):

| Key | Action |
|---|---|
| ++q++ or ++esc++ | quit |
| ++g++ | grid on / off on the projector (black when off) |
| ++plus++ (or ++equal++) | exposure × 1.25 (brighter) |
| ++minus++ | exposure ÷ 1.25 (darker) |

When you quit, the backlight is switched off again (`hardware.ir_backlight.off_at_end`). The
exposure change is **not saved**; it is only for looking.

!!! tip "The calibration wizard has better focus pages"
    The wizard's **camera focus** and **projector focus** steps show a zoomed inset, a rolling
    median score and a steadiness readout, and measure the projector grid through the camera.
    Use them when you calibrate; `run_focus.py` is the quick check. See
    [Calibration wizard](calibration-wizard.md).

??? tech "Under the hood"
    `scripts/run_focus.py`: pygame `NOFRAME` window of `display.projector_width` ×
    `display.projector_height` (default 1280 × 800) at `display.position` via
    `SDL_VIDEO_WINDOW_POS`. Camera: `BaslerCamera(cfg["camera"])` with `camera.exposure_us`.
    Score = variance of `cv2.Laplacian` inside a centred circle of radius 0.45 × the image
    size (approximately the arena). The plug is switched with `io/power.py: KasaPlug` if
    `hardware.ir_backlight.enabled`. Projector focus by camera feedback (1 s median) lives in the
    wizard (`calibration/gui.py`).

## Live view from another screen

The run console already shows the live tracking view. Use `view_live.py` to watch a run from a
second window, or a run started from the terminal (`--metadata` or test runs).

```bash
~/mambaforge/envs/flyclops-zero/bin/python scripts/view_live.py                     # newest running session
~/mambaforge/envs/flyclops-zero/bin/python scripts/view_live.py --session /mnt/sda1/FlyCLOPS-data/<dataset>/<group>/<run_tag>
~/mambaforge/envs/flyclops-zero/bin/python scripts/view_live.py --data-dir /path/to/data/folder
```

It prints `attaching to <session folder>` and opens a window **FlyCLOPS-Zero tracking**
(900 × 900 by default, `--size` to change). The picture is the tracker's debug image:

- the camera image, with the detected **fly shapes in red** (the foreground mask);
- each fly's **id** and **heading**;
- `frame <frame_id>` in yellow at the top left.

It updates about 10 times a second (every 10th camera frame). Press ++q++ or ++esc++ to close
it. Closing it does **not** affect the run.

!!! note
    By default it looks for runs in `config.yaml`'s `data_dir` (`/mnt/sda1/FlyCLOPS-data` on this
    rig). If the run console uses another data folder, pass it with `--data-dir`. If it prints `no session found`, no run has
    been started in that folder.

??? tech "Under the hood"
    It finds the newest `logs/addresses.json` at depth 1–3 under the data folder (by
    modification time), subscribes to the `debug` address with a CONFLATE
    `LatestSubscriber` (`core/bus.py`) and decodes the JPEG. Read-only: it never slows the
    pipeline. Rate and size: `tracker.debug_every` (10 frames) and `tracker.debug_size`
    (1024 px; 0 = full 2048², which costs ~18 ms of tracker time per image instead of ~2). Note
    that after a run ends the newest `addresses.json` still exists, so it attaches to the old
    session and shows nothing.

## Arena check

Every run checks the arena by itself after about 3 seconds (300 frames). `check_arena.py` does
the same check **between runs**, so you can find out before you load flies.

**Before you start:** the camera filter must be on **IR** and the **IR backlight must be on**.
`check_arena.py` does not switch the backlight. To switch it on and off by hand:

```bash
~/mambaforge/envs/flyclops-zero/bin/kasa --host 192.168.0.1 on
~/mambaforge/envs/flyclops-zero/bin/kasa --host 192.168.0.1 off   # afterwards
```

Then:

```bash
~/mambaforge/envs/flyclops-zero/bin/python scripts/check_arena.py
~/mambaforge/envs/flyclops-zero/bin/python scripts/check_arena.py --save arena_check.png   # also save a picture
```

| Option | Meaning |
|---|---|
| `--frames N` | grab N frames (default 30) and combine them; flies disappear from the combined image |
| `--save FILE` | write a picture: **red** circle = where the calibration expects the coating edge, **green** = where it was found |
| `--image FILE` | check a saved image instead of the camera (no hardware) |

**Reading the output.** Example (from a test image, 2026-11-30):

```text
calibration : coating edge center [1022.1 1024.4], r 937.1 px (machined rim r 968.1)
detected    : center [1022.7 1019.7], r 955.4 px (73 edge points)
offset      : 0.37 mm (dx +0.04, dy -0.37), radius +1.42 mm
WARNING: arena does not match the calibration (moved arena / camera ROI / stale calibration) -> recalibrate
```

| Line | Meaning |
|---|---|
| `calibration` | where the calibration says the coating edge is (centre and radius in camera pixels), and the machined rim radius |
| `detected` | the edge found now, and how many edge points support it (more is better) |
| `offset` | how far the **centre** has moved, in mm, with the x and y parts; and how much the **radius** differs, in mm |
| last line | `OK` if both the centre offset and the radius difference are **≤ 1 mm**; otherwise `WARNING: …` |

What to do:

- **`OK`**: carry on.
- **`WARNING`** with a large **centre offset**: the arena or the camera has moved. Re-seat the
  arena in its usual position and check again. If it is still off, recalibrate
  ([calibration wizard](calibration-wizard.md)).
- **`WARNING`** with only a **radius** difference: often the backlight or the filter is wrong
  (the edge looks different), or something lies on the edge. Check those first, then ask the
  maintainer.
- `arena edge not found` or `no usable image`: the backlight is off, the filter is wrong, or the
  camera saw nothing.

!!! warning "Why 1 mm matters"
    The stimulus is placed using the calibration. If the arena is 1 mm off, every stimulus lands
    1 mm off relative to the flies, and stimuli near the wall may be cut off.

??? tech "Under the hood"
    `scripts/check_arena.py` grabs `--frames` frames (`BaslerCamera(..., fps=0)`), takes their
    per-pixel max (flies are dark, so they vanish), then `detect_arena_edge` (radial intensity
    steps on 720 rays, RANSAC circle fit; `calibration/legacy_method.py`) with
    `polarity=+1`, expected radius = the **coating** circle (`Calibration.mask_radius_px`),
    `window_px=40`. mm via `Calibration.mm_per_px` (machined rim). Exit codes: 0 when the centre
    offset ≤ 1 mm (even if the radius line warns), 2 when the centre offset > 1 mm, 1 for no
    image / edge not found. The in-run version is `_check_arena` in
    `processes/tracker_process.py` after `tracker.arena_check_frames` (300) frames; it logs the
    event `arena_check` (`center_offset_mm`, `radius_diff_mm`, `edge_points`) and sets the
    tracker status `WARNING arena centre off by X mm vs calibration - recalibrate` when the
    centre is > 1 mm off. History: on 2026-11-27 a first check showed the arena 8.3 mm off
    after the camera had been moved.

## See also

- [The rig, part by part](rig.md)
- [Calibration wizard](calibration-wizard.md)
- [Verifying a calibration](verify-calibration.md)
- [Troubleshooting](troubleshooting.md#arena-calibration-warnings)
- [Tracker stage](../technical/tracker.md)
- [Command line](../reference/cli.md)
