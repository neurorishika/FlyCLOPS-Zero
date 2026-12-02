# Open items

As of 2026-11-30. Remove an item when it is done (and record the result in the topic file it belongs to).

- **Blue flat-field at mid drive** (accepted for now, 2026-11-30; blue's gradient limit relaxed to 2 % in
  `uniformity.TOL_GRADIENT_CV_CHANNEL`: put it back to 1.5 % when fixed): the blue gradient misses 1.5 % by a little
  (1.62 %, 50–75 % band 1.9 %) because blue's brightness pattern changes with drive level (~1 % at 60 %). Matters for
  magenta/blue gradients and gratings. In order:
  1. Projector menu: turn off BrilliantColor, Dynamic Black / dynamic contrast, eco / dynamic lamp or LED modes and
     colour enhancement, then re-measure uniformity; check that blue's separability drops below 1 %.
  2. If it stays: a drive-dependent correction, i.e. gain maps at ~6 drive levels per channel (the sweep already
     measures them, `small[c][lv]` in `uniformity.measure`), interpolated in drive in the shader (3D texture) and in
     `FlatField`, verified like now.
- **Photometer check of the flat-field** (operator, later): camera vignetting is part of the camera's measurement.
- **Flat-field shader cost on the real rig:** confirm the offscreen numbers in a real-rig `summary.json`
  ([uniformity.md](uniformity.md)).
- **More calibration automation (secondary goal):**
  - Done: physical arena edge detection, ROI selection, focus metrics, the projector circle derived from the camera
    circle (`projector_circle_from_camera`), automatic projector arena, dense dot registration, the measured
    radial-grid check, frame-locked exposures, and a real-rig wizard run (2026-11-30, see
    [rig-state.md](rig-state.md)).
  - Possible next: structured light (Gray code + phase shift) for per-pixel correspondences, if the real-rig radial
    check shows residual structure.
- **Background CPU load:** kill the VS Code unittest-discovery processes on the rig PC ([performance.md](performance.md)).
- **CPU layout:** reserving CPUs 12–15 from the desktop (needs an OS change) would improve loaded latency further
  ([performance.md](performance.md)).
- **Compositor latency (2026-12-01):** the windowed renderer is deterministic but 2 refreshes (~33 ms) slower than
  needed (vblank → light 48 ms; projector/link alone ~14 ms). Fix candidates: a separate X screen for DP-1 (no
  compositor, real page flips), or a DRM lease. Both need an OS change. Fullscreen is not a fix: it is 50/50 ±1
  refresh ([performance.md](performance.md#photon-latency-2026-12-01)). Re-measure with `scripts/projector_latency.py`.
- **Hardware camera trigger:** not implemented in either system.
- **Delete by hand:** `<data_dir>/_attic/` and the calibration store's `_attic/` ([rig-state.md](rig-state.md)).
- **Unported legacy pieces:** see [legacy-parity.md](legacy-parity.md).
