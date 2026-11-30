# behavior

!!! user "In plain words"
    The fly tracker. It looks at each camera image, finds the dark flies against the bright IR backlight, and keeps
    each fly's number the same from frame to frame. It reports where each fly is, which way it faces and how fast it
    moves. The same detection method as the old FlyProjection rig is used, so results are comparable.

!!! tech "Overview"
    One module, `behavior.tracker`:

    - **Detection** (`detect_blobs`, `FlyTracker._detect`): the legacy `FastTracker` pipeline: uint8 running-max
      background → absdiff → threshold → open/close → external contours filtered by area → `cv2.fitEllipse`, restricted
      to the arena ROI and mask. If fewer than `n_targets` blobs are found, a second pass on an eroded mask tries to
      split touching flies. Tracking initialises after `min_detection_counts` consecutive frames with exactly
      `n_targets` blobs.
    - **Tracking** (`FlyTracker.process`): one Kalman filter per fly (white-noise-acceleration model, real dt from the
      camera clock), Hungarian assignment inside a gate, head/tail resolved from motion; misses are flagged, not filled
      with stale values.
    - **Re-acquisition**: tracks left unmatched get leftover detections within a growing gate (25 px + 800 px/s × time
      missing, capped at 600 px); ambiguous matches wait up to 1 s and are flagged (`track_reacquired` event).
    - **Parameters**: `TrackerParams.from_config(cfg["tracker"])`; keys in [Configuration keys](../configuration.md).
    - **Utilities**: `wrap_pi` (angle to (−π, π]), `axis_diff` (difference of axial angles).

    Algorithm details, parity numbers on legacy video and timing (4–5 ms per 2048² frame):
    [Tracker stage](../../technical/tracker.md). Output columns: [`tracking` table](../data-files.md).

## Example: track synthetic frames

```python title="Track three synthetic flies (about 2 s: the synthetic camera runs in real time)"
from flyclopszero.behavior.tracker import FlyTracker, TrackerParams
from flyclopszero.camera.base import make_camera
from flyclopszero.utils.config_loader import load_rig_config

tcfg = dict(load_rig_config()["tracker"], n_targets=3)      # (1)!
params = TrackerParams.from_config(tcfg)
with make_camera({"type": "synthetic", "n_flies": 3}) as cam:
    tracker = None
    for _ in range(200):
        g = cam.grab()
        if tracker is None:
            tracker = FlyTracker(params, g.frame.shape)
        flies, debug = tracker.process(g.frame, g.frame_id / cam.fps)   # (2)!
print(tracker.initialized, [(f["id"], f["detected"], round(f["x_px"]), round(f["y_px"])) for f in flies])
# True [(0, True, 1164, 1103), (1, True, 1287, 827), (2, True, 1223, 942)]
```

1. `load_rig_config()` reads only the root `config.yaml` (run from the repo root). In a run, `n_targets` comes from
   the experiment / `--n-targets`.
2. `process(gray, t)` returns `(estimates, debug)`: a list of per-fly dicts (`id`, `detected`, `frames_missing`,
   `x_px`, `y_px`, `angle`, `heading`, `velocity_smooth`, `future_x_px`, ...; NaN where a fly was missed) and the
   debug image when `return_debug=True`. The tracker stage adds the mm columns through `Calibration`.

::: flyclopszero.behavior.tracker

## See also

- [Tracker stage](../../technical/tracker.md), [processes: tracker_process](processes.md#tracker_process).
- [Command line: `tracker_parity.py`](../cli.md#tracker_paritypy): run before and after any tracker change.
