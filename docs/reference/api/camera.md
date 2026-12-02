# camera

!!! user "In plain words"
    Where the images come from. On the rig it is the Basler camera. For testing without the rig, the same program
    can instead read a recorded video (*replay*) or draw fake flies (*synthetic*). You choose with
    `--camera synthetic` or `--replay video.mp4` on the [command line](../cli.md#run_experimentpy); everything
    downstream works the same way.

## Overview

- **`camera.base`**: The common shape every camera source follows, and the switch that picks the real, synthetic or replay camera from the settings. The frame-source interface and factory. A `Grab` is `(frame, frame_id, t_cam_ns)`; `frame` may be a view valid only until the next `grab()`. `make_camera(cfg)` picks the class from `camera.type` (`basler`, `replay`, `synthetic`).

    *Key names:* `Grab`, `AbstractCamera`, `make_camera`

- **`camera.basler`**: Talks to the real Basler camera and numbers every frame, so a lost frame is always noticed and counted. pypylon source: `GrabStrategy_OneByOne` with a zero-copy context manager, device `TimeStamp` and `BlockID` kept, gaps counted. `BlockIdUnwrapper` turns the 16-bit GigE BlockID (wraps 65535 → 1 after ~10 min at 108 fps) into a monotonically increasing `frame_id`, also across acquisition restarts.

    *Key names:* `BlockIdUnwrapper`, `BaslerCamera`

- **`camera.replay`**: Plays a recorded video (e.g. a run's `camera.mp4`) back as if it were the live camera, for test runs without flies. A recorded video played back as a live camera, paced at its fps.

    *Key names:* `ReplayCamera`

- **`camera.synthetic`**: Draws made-up flies, so the whole software can be tested without the rig. Seeded synthetic arena with dark moving "flies" on a bright backlight; exposes ground truth for end-to-end tests.

    *Key names:* `SyntheticCamera`

Configuration: the `camera:` section ([Configuration keys](../configuration.md)). Stage behaviour, clock sync
(`TimestampLatch`, `logs/camera_clock.json`) and measured numbers: [Camera stage](../../technical/camera.md).

!!! safety "Safety"
    `BaslerCamera` opens the real camera. Only one program can hold it: close the run console, calibration wizard or
    `run_focus.py` before starting another. Tests and examples should use `synthetic` or `replay`.

## Example: a synthetic camera without the pipeline

```python title="Grab three synthetic frames"
from flyclopszero.camera.base import make_camera

with make_camera({"type": "synthetic"}) as cam:   # (1)!
    for _ in range(3):
        g = cam.grab()
        print(g.frame_id, g.frame.shape, g.frame.dtype)
```

1. Every other `camera:` key falls back to the class default; in a real run the merged `camera:` section is passed.

::: flyclopszero.camera.base

::: flyclopszero.camera.basler

::: flyclopszero.camera.replay

::: flyclopszero.camera.synthetic

## See also

- [Camera stage](../../technical/camera.md), [processes](processes.md#camera_process).
- [Command line: `run_experiment.py`](../cli.md) (`--camera`, `--replay`).
