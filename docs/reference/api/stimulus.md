# stimulus

!!! user "In plain words"
    How an experiment describes a picture. Shapes (rings, strips, gradients, trails) are given in millimetres on the
    arena, with the arena centre at (0, 0). The package turns them into small triangles that the projector program
    can draw quickly, and it answers questions like "is this fly on the strip?" by geometry, never by looking at the
    projected image.

## Overview

- **`stimulus.scene`**: How an experiment describes the picture to show: shapes and colours placed in arena millimetres. `Scene`: a builder of primitives in arena mm, tessellated in numpy on the experiment side into one float32 vertex buffer `(n, 6) = [x_mm, y_mm, r, g, b, a]`, drawn as a triangle list in painter's order. Exact geometry: a stroked circle of width `w` covers radii `r ± w/2`; a filled shape covers exactly its outline. `pack()` / `unpack()` serialise for the ZMQ *latest* channel (single-part).

    *Key names:* `Scene` (`disk`, `ring`, `circle`, `sector`, `arc`, `ellipse`, `rect`, `centered_rect`, `gradient_rect`, `polygon`, `polyline`, `line`, `background`, `extend`, `vertices`, `pack`)

- **`stimulus.geometry`**: Answers questions such as "is this fly on the stimulus?" or "how far is it from the trail?" from the shapes themselves. Membership and distance tests in arena mm (no one-frame lag, unlike legacy pixel read-back).

    *Key names:* `on_ring`, `ring_distance`, `on_strip`, `strip_distance`, `point_to_polyline_distance`, `segments_intersect`, `paths_intersect`, `cartesian_to_polar`, `polar_to_cartesian`, `resample_path`, `wrap_pi`

- **`stimulus.raster`**: Draws a scene as an ordinary image on the processor, for previews and the simulator (never for the projector). CPU rasteriser (2× supersampled, clipped to the arena disk) for previews and the simulator; not used on the projector path.

    *Key names:* `rasterize`, `draw_flies`, `mm_to_img`

Colours are drive levels 0–1 per channel (legacy meaning); the renderer's flat-field makes them spatially
uniform ([Illumination uniformity](../../technical/uniformity.md)). Scene size in practice: at most 163 kB
(closed-loop trail, thick variant), packed in ≤ 0.12 ms.

## Example: build, pack and preview a scene

```python title="scene_demo.py"
import cv2
from flyclopszero.stimulus.scene import Scene
from flyclopszero.stimulus.raster import rasterize

s = (Scene()
     .background((0, 0, 0))
     .ring((0, 0), 40.0, 5.0, (1, 0, 0))                  # red ring, radius 40 mm, 5 mm wide
     .centered_rect((0, 0), 150.0, 10.0, (0, 0.5, 0)))   # green strip at half drive
print(s.vertices().shape, len(s.pack()), "bytes")        # (402, 6) 9648 bytes
img = rasterize(s.vertices(), size=512)                  # uint8 RGB, clipped to the arena
cv2.imwrite("scene_demo.png", img[:, :, ::-1])
```

<figure markdown="span">
  ![Rasterised demo scene](../../assets/screenshots/api/scene_demo.png){ loading=lazy width="300" }
  <figcaption>The demo scene from `rasterize()`: the dark grey outside is the area beyond the arena disk.</figcaption>
</figure>

::: flyclopszero.stimulus.scene

::: flyclopszero.stimulus.geometry

::: flyclopszero.stimulus.raster

## See also

- [experiments](experiments.md): `Experiment.update` returns a `Scene`.
- [projection](projection.md): how the vertex buffer reaches the projector.
- [Renderer stage](../../technical/renderer.md).
