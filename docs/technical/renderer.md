# Renderer stage

!!! user "In plain words"
    The renderer turns the experiment's drawing (shapes in arena millimetres) into the picture the projector shows,
    so that each shape lands exactly where it should in the arena. A small copy of every picture goes into
    `stimulus.mp4`.

What it does, in order:

1. draws the shapes as the **camera** should see them;
2. bends that picture through the calibration, to undo the projector's lens and angle;
3. evens out the projector's brightness across the arena and blacks out everything outside the arena;
4. shows each new picture exactly in step with the projector's refresh (about 60 times per second).

!!! tech "Under the hood — at a glance"
    - **Source:** `processes/renderer_process.py`, `src/flyclopszero/projection/gl_renderer.py`, `scripts/convert_flatfield.py`
    - **API reference:** [processes](../reference/api/processes.md), [projection](../reference/api/projection.md)
    - **Config sections:** `display:`, `camera:`, `rig:` (`rig.calibration`), `realtime:` (CPU pinning, SCHED_FIFO) — see [Configuration keys](../reference/configuration.md)
    - The sections below give the algorithms, parameters, failure modes and measured numbers.

Source: `processes/renderer_process.py`, `src/flyclopszero/projection/gl_renderer.py` (`GLRenderer`).
API: [projection](../reference/api/projection.md), [processes](../reference/api/processes.md).

## Responsibilities

In short: once per projector refresh, draw the newest stimulus, correct it for the calibration and show it, and record exactly when it was shown.

- Hold one OpenGL context (moderngl, GL 3.3 core) on the projector output, a preview window, or offscreen.
- Once per refresh: take the newest scene, draw it, warp it to projector space, flip on vsync.
- Log a `render` row for every flip, with the full timestamp chain of the scene shown.
- Write a 512² camera-space thumbnail of every flip into the stimulus ring (→ `stimulus.mp4`).
- Watch for stale scenes (`scene_stale` / `scene_fresh`).

## Inputs and outputs

What the renderer receives (the stimulus and the calibration) and what it produces (the projected image, `stimulus.mp4` frames, timing rows).

| | what |
|---|---|
| in | `scene` latest channel (`seq`, `frame_id`, timestamps, `verts`), calibration (`proj_to_cam`, arena and coating circles, flat-field) |
| out | projector image; stimulus ring; table `render`; events `scene_stale`, `scene_fresh`; status `flip X ms (max Y) frame->flip Z ms` |

## The GL pipeline

The three drawing steps on the graphics card: draw the stimulus as the camera should see it, bend it into projector pixels, and save a small copy for `stimulus.mp4`.

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}}}%%
flowchart TB
    S["Scene vertices<br/>(x_mm, y_mm, rgba)"] -->|"pass 1: SCENE_VS/FS<br/>MSAA ×4"| CV["camera-space canvas<br/>1024² (canvas_scale 0.5)"]
    CV -->|"pass 2: WARP_FS<br/>per projector pixel"| P["projector 1280×800"]
    M[("proj_to_cam<br/>RG32F map")] --> P
    FF[("flat-field gain<br/>+ response LUT")] --> P
    CV -->|"pass 3: THUMB_FS"| TH["512² RGB thumbnail<br/>→ stimulus ring"]
```

**Pass 1, canvas.** The scene is a triangle list of `(x_mm, y_mm, r, g, b, a)` float32 vertices, tessellated by the
experiment (`stimulus/scene.py`), so the renderer only uploads and draws (the VBO grows by doubling, never shrinks).
Vertices go to camera-space canvas pixels `px = x_mm · px_per_mm · s + (arena_center_px + 0.5) · s` with
`s = display.canvas_scale` (0.5 → a 1024² canvas, finer than the projector's sampling of the arena). The canvas is
multisampled (`display.msaa`, 4) with alpha blending in painter's order, then resolved into a linear-filtered texture.
This canvas is exactly what the camera *should* see.

**Pass 2, warp.** A full-screen quad on the projector framebuffer. For each projector pixel `q`, the shader
(`WARP_FS`):

1. looks up its camera coordinate `cam = proj_to_cam[q]` (nearest-texel fetch of an RG32F texture; `-1` = no camera
   pixel → `outside_color`, black);
2. applies the **arena mask** (`display.mask_arena`): `distance(cam, mask_center_px) > mask_radius_px +
   mask_margin_mm·px_per_mm` → black. The mask is the **coating edge** (`Calibration.mask_*`; the calibrated surface),
   not the machined rim; older calibrations without a coating circle fall back to the arena circle;
3. samples the canvas at `uv = (cam + 0.5) / camera_size` (bilinear) and multiplies by `display.gain` (per channel);
4. applies the **flat-field** correction and dither (below).

`proj_to_cam` is a single composite backward map (projector px → camera px) built by the calibration; see
[Calibration internals](calibration.md).

**Pass 3, thumbnail.** The canvas is drawn into a `display.thumb_size` (512²) RGB texture and read back
(`read_thumbnail`, the only CPU pixel readback). It is in **camera space**, so it overlays directly on `camera.mp4`
(as legacy's did).

### Pixel convention

A bookkeeping rule that keeps the stimulus exactly aligned with the camera image, to a fraction of a pixel.

Scene vertices go to the canvas at `(p + 0.5)·s` and the warp samples at `(cam + 0.5)/W`: OpenCV pixel centres
(pixel *i* centred at *i*) are converted to GL edge coordinates (pixel *i* spans [*i*, *i*+1)) exactly once on each
side. Fixed 2026-11-27: before, every stimulus was shifted by −0.5/s camera px (−1 px in x and y at `canvas_scale`
0.5). `test_gl_renderer_matches_cpu_reference` guards it.

### Flat-field and dither

Corrects the projector's uneven brightness so a colour looks the same everywhere in the arena, at every brightness level. Dither adds a fine pattern so dim gradients do not show steps.

With a `"lut"` calibration (`Calibration.flatfield_mode`), each channel's output drive is

\[ \text{out} = R^{-1}\big(g(q) \cdot R(\text{in})\big) \]

with the measured response table \( R \) (`flatfield_response`, 3 × 256, linear interpolation in the shader) and the
linear-light gain \( g \) (`flatfield_gain`, h × w × 3). \( R^{-1} \) is an exact binary-search inverse of the table.
Then a **4×4 ordered (Bayer) dither** to 8 bits (`display.dither`) so low levels do not band. CPU reference:
`calibration.uniformity.FlatField`; `test_flatfield_shader_matches_cpu` checks all 256 codes (≤ 1 code, > 99.9 % exact).

| `flatfield_mode` | shader | log at start |
|---|---|---|
| `lut` | `use_flat = 2` | `flat-field correction: on (response table, all drive levels; dither on)` |
| `powerlaw` (old files) | `use_flat = 1`: `pow(pow(c, γ)·g, 1/γ)` | **warning**: uniform at full drive only; convert with `scripts/convert_flatfield.py` |
| none / `display.flatfield: false` | `use_flat = 0` | warning: correction off |

The model, measurement and verification are in [Illumination uniformity](uniformity.md).

## Display modes

Where the picture goes: the projector (real runs), a small window on the operator screen (preview), or nowhere visible (headless, for tests).

| mode | how | pacing |
|---|---|---|
| projector (default) | pygame/SDL frameless OpenGL window at `display.position` (`[0, 0]`), `vsync=1`; `display.fullscreen: true` = exclusive fullscreen on the display whose size equals the projector's (bypasses the compositor) | vsync + late latch |
| preview (`--preview`, `display.preview`) | small window at `display.preview_position` on the operator screen | vsync of that screen |
| headless (`--headless`, `display.headless`) | `moderngl.create_standalone_context`, offscreen framebuffer | sleep to `1/refresh_hz` |

Before the context exists, `configure_nvidia_env` sets `__GL_SYNC_TO_VBLANK=1`, `__GL_MaxFramesAllowed=1`,
`__GL_YIELD=USLEEP`, `__GL_SYNC_DISPLAY_DEVICE=<display.sync_display>` (`DP-1`: vsync to the projector when several
monitors are attached) and `SDL_VIDEO_X11_NET_WM_BYPASS_COMPOSITOR=1`. The mouse cursor is hidden. Pressing
++esc++ on the stimulus window stops the run.

## Timing loop

What the renderer does every refresh, and how it keeps the delay between a fly moving and the stimulus changing as small as possible.

```text
loop:
    late latch: sleep until (last_flip + period − late_latch_ms), coarse sleep then spin
    msg = newest scene (non-blocking)        → upload vertices, or stale-scene check
    render_canvas(); render_projector()
    t_submit = now
    flip(); glFinish()                        (finish_after_flip)
    t_flip = now                              → render row, thumbnail → stimulus ring
```

**Late latching.** After a flip returns (the vblank), the renderer sleeps until `display.late_latch_ms` before the
*next* predicted vblank, and only then takes the newest scene. That removes up to one refresh period (16.7 ms) from
scene → photon latency compared with rendering right after the flip. Rendering itself takes well under 1 ms. The
period is `1/display.refresh_hz` (59.81 Hz). Measured trade-off on the real rig:

| `late_latch_ms` | frame → vblank p50 | missed vblanks |
|---|---|---|
| **5 (kept)** | 16.4 ms | 0–1 / min |
| 3 | 14.5 ms | 1–5 / min |
| 2 | 13.5 ms | 6–7 / min |

**`display.finish_after_flip`** (default on): `glFinish` after the swap, so `t_flip_ns` is the real vblank. Without
it, the flip "returned" 0.03 ms after submit, while the vblank came 4.74 ms later (p5–p99 4.47–5.19 ms); latency
figures before 2026-11-28 were therefore ~4.5 ms too low. Late latching keys off `t_flip`, so this also makes the
wake-up time correct.

**Garbage collection** is disabled in the renderer (a GC pause inside the late-latch window would miss a vblank) and
run by hand right after a flip: generation 0 every 30 flips (~0.5 s), generation 1 every 300 (~5 s).

## Stale-scene watchdog

If the experiment stops sending new stimuli, the renderer notices within a quarter of a second, logs it, and either keeps the last picture or goes dark.

The experiment publishes scenes at ≥ 60 Hz (on every tracking result, with a fallback timer), so an old scene means
it has stalled. When no new scene has arrived for `display.stale_scene_ms` (250 ms, measured from the last scene's
`t_logic_ns`):

- `scene_stale` event (`{"seq", "age_ms", "policy"}`) and an error in `logs/renderer.log`;
- `render` rows are flagged `stale = true`;
- policy `display.stale_scene_policy`: `freeze` (default; keep showing the last scene, like legacy) or `blank` (draw
  nothing until fresh scenes arrive).

When scenes resume: `scene_fresh` event (data: `seq`), and the flag clears. The supervisor's own 10 s heartbeat
timeout still applies to the experiment stage.

## Configuration keys

Display settings (`display:` in `config.yaml`). Most are set once for the rig; the ones you might change are the preview and stale-scene options.

| key | default | meaning |
|---|---|---|
| `display.position` | `[0, 0]` | projector window top-left in the X screen |
| `display.fullscreen` | false | exclusive fullscreen on the projector output |
| `display.sync_display` | `DP-1` | NVIDIA vsync device |
| `display.refresh_hz` | 59.81 | projector refresh (late-latch period, headless pacing) |
| `display.late_latch_ms` | 5.0 | render this long before the next vblank (0 = off) |
| `display.finish_after_flip` | true | `glFinish` after swap |
| `display.canvas_scale` | 0.5 | canvas resolution relative to the camera ROI |
| `display.msaa` | 4 | canvas multisampling |
| `display.mask_arena`, `display.mask_margin_mm` | true, 0.0 | black outside the coating circle (+ margin) |
| `display.gain` | `[1.0, 1.0, 1.0]` | per-channel gain before the flat-field |
| `display.flatfield`, `display.dither` | true, true | uniformity correction, ordered dither |
| `display.thumb_size` | `[512, 512]` | `stimulus.mp4` resolution |
| `display.stale_scene_ms`, `display.stale_scene_policy` | 250, `freeze` | watchdog |
| `display.preview`, `display.preview_position`, `display.headless` | false, `[1400, 100]`, false | modes |

Full list: [Configuration keys](../reference/configuration.md).

## The `render` row

Each picture shown on the projector is logged with its timing, so you can tell exactly when each stimulus appeared.

`render_idx`, `scene_seq`, `frame_id` (camera frame the scene was computed from; −1 before the experiment starts),
`t_cam_ns`, `t_host_ns`, `t_track_ns`, `t_logic_ns` (copied from the scene), `t_submit_ns`, `t_flip_ns`, `stale`.
The stimulus ring stores each thumbnail with `frame_id = render_idx`, `t_cam_ns` of the scene's frame and
`t_host_ns = t_flip_ns`. See [Logger › tables](logger.md#datah5-tables).

## Failure modes

What can go wrong with the projected image, where you would see it, and why.

| symptom | where | cause |
|---|---|---|
| warning "OLD power-law model" | `logs/renderer.log` | calibration with a power-law flat-field; mid-level stimuli not uniform; convert or re-measure |
| warning "flat-field correction: off" | `logs/renderer.log` | calibration has no flat-field, or `display.flatfield: false` |
| `scene_stale` events | `events` | experiment stage stalled (heavy `update`, CPU load); with `blank` the projector goes dark |
| `missed_vblanks` > 0 in the summary | `summary.json` | background CPU load (late latch too tight for the load); see [Performance](performance.md) |
| stage fails at start | `logs/renderer.log` | no GL 3.3 context, projector not connected, calibration sha1 changed |
| stimulus window on the wrong screen | | `display.position` / `fullscreen` vs the X screen layout |

## Measured numbers (real rig)

Measured timing of the display on the real rig.

| metric | value |
|---|---|
| frame available → vblank (2026-11-28, empty arena, 2 × 60 s) | **16.4 ms p50, 20.8 p95, 22.2 p99**; 0–1 missed vblanks/min |
| flip → real vblank without `glFinish` | 4.74 ms (p5–p99 4.47–5.19) |
| missed vblanks under background load | ~0.05–0.15 % (≈ 1 per 1–2 min); 0 on an idle machine |
| render work | well under 1 ms |

## See also

- [Experiment stage](experiment-stage.md) (where scenes come from), [Recorder](recorder.md) (`stimulus.mp4`)
- [Calibration internals](calibration.md), [Illumination uniformity](uniformity.md)
- [Performance & latency](performance.md)
- [Configuration keys](../reference/configuration.md), [Events](../reference/events.md)
- API: [projection](../reference/api/projection.md), [stimulus](../reference/api/stimulus.md)
