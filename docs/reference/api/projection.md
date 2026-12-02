# projection

!!! user "In plain words"
    The program that puts the experiment's picture on the projector, so that every shape lands exactly where the
    experiment asked and has the same brightness everywhere in the arena.

1. It draws the shapes as the camera should see them.
2. It bends the picture through the calibration so that, once projected onto the arena, every shape lands where
   the experiment asked.
3. It evens out the brightness (the flat-field correction) so that the same colour value gives the same light
   everywhere in the arena.

## Overview

One module, `projection.gl_renderer` (moderngl):

1. **Pass 1**: scene triangles (arena mm) → multisampled camera-space canvas (`canvas_scale`, `msaa`), resolved to
   a texture. Vertices go to the canvas at `(p + 0.5)·s` (fixed 2026-11-27; guarded by
   `test_gl_renderer_matches_cpu_reference`).
2. **Pass 2**: full-screen pass on the projector: each projector pixel samples the canvas at
   `(proj_to_cam(q) + 0.5)/W` (nearest-neighbour map texture), applies the arena mask
   (`Calibration.mask_center_px` / `mask_radius_px`, the coating edge, plus `mask_margin_mm`), per-channel gain and
   the flat-field: output drive = `R⁻¹(g(q) · R(in))` with the measured response table `R` and linear-light gain
   `g`, then a 4×4 ordered dither to 8 bits (`dither`). CPU reference: `calibration.uniformity.FlatField`
   (`test_flatfield_shader_matches_cpu`).
3. **Thumbnail**: a 512² camera-space image for `stimulus.mp4` (`read_thumbnail`).

`configure_nvidia_env(sync_display)` sets `__GL_SYNC_DISPLAY_DEVICE` (e.g. `DP-1`) before the GL context exists;
`offscreen_projector` / `read_fbo` support headless rendering and tests.
Late-latching, vsync, `glFinish` after the flip and the stale-scene watchdog live in the stage
(`processes/renderer_process.py`, [processes](processes.md#renderer_process)). Keys: `display:` in
[Configuration keys](../configuration.md). Measured latency: [Renderer stage](../../technical/renderer.md).

## Example: render offscreen with a calibration

```python title="Draw a scene into an offscreen projector buffer (needs a GPU / GL driver, no projector)"
import moderngl
from flyclopszero.calibration.model import load_calibration
from flyclopszero.utils.config_loader import load_rig_config
from flyclopszero.projection.gl_renderer import GLRenderer, offscreen_projector, read_fbo
from flyclopszero.stimulus.scene import Scene

cal = load_calibration(load_rig_config()["rig"]["calibration"])   # the active file
ctx = moderngl.create_standalone_context()
r = GLRenderer(ctx, cal, canvas_scale=0.5)
fbo = offscreen_projector(ctx, cal.projector_size)
r.set_vertices(Scene().ring((0, 0), 40.0, 5.0, (1, 0, 0)).vertices())
r.render_canvas()
r.render_projector(fbo)
img = read_fbo(fbo, cal.projector_size)
print(img.shape, img.max())   # (800, 1280, 3) 245: red ring, flat-field gain < 1
```

The ring is projector-space, i.e. pre-warped: it only looks round once projected onto the arena.

::: flyclopszero.projection.gl_renderer

## See also

- [Renderer stage](../../technical/renderer.md), [Illumination uniformity](../../technical/uniformity.md).
- [calibration](calibration.md): `Calibration.proj_to_cam`, flat-field fields.
- [stimulus](stimulus.md): the vertex format.
