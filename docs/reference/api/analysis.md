# analysis

!!! user "In plain words"
    What happens after a run: the short timing report printed at the end (and saved as `summary.json`), the copy of
    the data in the old FlyProjection format (`data_legacy.h5`, so the lab's existing notebooks keep working), and
    the sped-up video that shows the camera image with the stimulus on top (`overlay_x20.mp4`).

## Overview

- **`analysis.summary`**: Makes the end-of-run health report (timing, skipped and lost frames) printed in the terminal and saved as `summary.json`. Post-run summary from `data.h5` and `logs/`: camera fps (device clock), tracker skipped frames and frame → tracked latency, flips and missed vblanks, frame-available → flip latency, video completeness, log rows dropped, events; exposure → host latency when `logs/camera_clock.json` exists. `repair_h5` runs `h5clear -s` on a file left "open for write" by a killed logger.

    *Key names:* `summarize_session`, `repair_h5`

- **`analysis.export_legacy`**: Writes a copy of the run's data in the old format, so the lab's existing notebooks still work. Writes `data_legacy.h5` in the legacy FlyProjection layout (`/data` per frame × target, `/metadata` timestamps and frame numbers) for `observer.ipynb`. Controlled by `postprocess.legacy_export`.

    *Key names:* `export_legacy`

- **`analysis.overlay`**: Makes the fast-forward video with the stimulus drawn over the camera image, for a quick visual check of a run. Overlay video: each camera frame paired with the last stimulus frame *flipped* before that camera frame arrived, using `video_camera` / `video_stimulus` timestamps (not a nominal frame rate). Controlled by `postprocess.overlay_speedup` / `overlay_size`. Also a CLI.

    *Key names:* `make_overlay`

All three run from `RunSession.finish()` / `postprocess()` ([run](run.md)). Column-level description of the
inputs and outputs: [Data files & tables](../data-files.md).

## Examples

Finished sessions are **locked** (read-only files except `metadata.json`), and both functions below rewrite
files in the session (`summary.json`, `data_legacy.h5`), so unlock it first for a deliberate re-processing:
`python scripts/datasets.py unlock <session>` (and `lock` afterwards). Otherwise they fail with `PermissionError`.

```python title="Re-make the summary and the legacy file of a session"
from flyclopszero.analysis.summary import summarize_session
from flyclopszero.analysis.export_legacy import export_legacy

session = "/mnt/sda1/FlyCLOPS-data/_unassigned/20261130_120735_strip-gradient_motion"   # any session folder (unlocked)
s = summarize_session(session)
print(sorted(s))
print(s["text"])                     # the report printed at the end of a run
print(export_legacy(session))        # -> path of data_legacy.h5
```

`summarize_session` returns a dict with keys `camera_fps`, `events`, `flip_interval_ms`, `frame_to_flip_ms`,
`log_rows_dropped`, `logic_to_flip_ms`, `missed_vblanks`, `render_frames`, `rows`, `text`, `tracker_frames`,
`tracker_skipped`, `tracking_ms` (plus camera-clock keys on the real camera); latency entries are
`{"p50", "p95", "p99", "max"}` in ms.

```bash title="Overlay video for a session (uses NVENC)"
python -m flyclopszero.analysis.overlay /mnt/sda1/FlyCLOPS-data/OrcoCsChr_trail/OrcoCsChr/<run_tag> --speedup 20 --size 1024
```

```text title="python -m flyclopszero.analysis.overlay --help (description trimmed)"
usage: overlay.py [-h] [--speedup SPEEDUP] [--size SIZE] session_dir

positional arguments:
  session_dir

optional arguments:
  -h, --help         show this help message and exit
  --speedup SPEEDUP
  --size SIZE
```

::: flyclopszero.analysis.summary

::: flyclopszero.analysis.export_legacy

::: flyclopszero.analysis.overlay

## See also

- [Data files & tables](../data-files.md): `summary.json`, `data_legacy.h5`, `overlay_x20.mp4`.
- [Performance & latency](../../technical/performance.md): what the numbers mean.
- [Your data files](../../user-guide/data-outputs.md).
