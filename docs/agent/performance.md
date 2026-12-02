# Performance

Hot-path changes must report before/after numbers from `summary.json` (latency percentiles, skipped and lost frames,
missed vblanks), compared against the figures here. Human version:
[docs/technical/performance.md](../technical/performance.md). Per-stage costs: [architecture.md](architecture.md).

## Measured performance (real rig, 2026-11-27 unless stated)

| metric | FlyCLOPS-Zero | before |
|---|---|---|
| camera | 108.2 fps, 0 upstream gaps | |
| tracking | 0 frames skipped, 5.0 ms p50 | |
| frame available → **vblank** (`glFinish` after flip; 2026-11-28, empty arena, 2 × 60 s) | **16.4 ms p50, 20.8 p95, 22.2 p99**; 0–1 missed vblanks/min | old FlyCLOPS-Zero: 5–40 s and growing. Until 2026-11-28 this row read 10.4 / 16 ms, but that was measured to the swap *submit*, ~4.7 ms before the vblank. Legacy: a ~50 ms loop (20 fps); its latency was never measured. |
| exposure start → frame on host (camera `TimestampLatch` clock sync, ±0.6 ms) | **18.2 ms** p50 (18.4 p99) | |
| exposure start → flip (sum of the two rows above) | ≈ 35 ms | |
| **flip (vblank) → light in the arena** (2026-12-01, `scripts/projector_latency.py`, windowed renderer) | **48.2 ms** (white; sd 0.24 ms, range 47.7–48.6); red +1.8, blue +3.0, green −0.2 | constant: 0 of 4523 refreshes off by a frame |
| **exposure start → light in the arena** (2026-12-01, `diagnostics/latency_flash`, real pipeline, 337 switches) | **87.0 ms p50**, p5–p95 78.6–93.7 (exposure midpoint: 83.0) | the spread is the wait for the next vblank (0–16.7 ms) |
| display | 0 missed vblanks | |
| camera.mp4 | every frame at full resolution, 0 lost | |
| memory | flat: 10-min soak, 64,914 frames, 0 lost | |
| all 28 legacy-equivalent experiments on the real rig (`--fit-duration 30`) | exit 0, 0 frames lost, 10.1–10.6 ms p50 / ≤ 22 ms p99, all segments shown | |
| missed vblanks | ~0.05–0.15 % (≈ 1 per 1–2 min) under background load; 0 on an idle machine | |
| legacy replay, 108 fps, 2026-11-28 (2 runs each): small debug image | skipped 1 % (was 10 %), frame→tracked p95 10.5 ms (was 19.8), frame→flip p50/p95/p99 13.9/18.5/21.8 ms | 15.6/29.8/33.8 ms |

## Photon latency (2026-12-01)

Measured with the camera instead of a photodiode: camera and projector filters on the polarisers, IR backlight off,
so the camera sees the projected light. Data: `/mnt/sda1/FlyCLOPS-rig/latency/` (one folder per run; plots
`waveforms.png`, `within_frame.png`, `latency_hist.png`, `results.json`).

- **Projector test** (`scripts/projector_latency.py`): full-screen colour changes with random 2–5 refresh holds,
  timed like the renderer (vsync on DP-1, `glFinish` after the swap, late latch 5 ms). A 2048×32 camera strip at
  1250 fps, 0.5 ms exposure, gain 12 dB, clock-synced (rtt ≤ 1.4 ms, drift ~8 ppm). Light is locked to the true
  vblank. The flip timestamp (`glFinish` return) jitters ±1–2 ms around it, so latency is reported against a
  regular grid fitted to the flips.
- **Windowed renderer (`display.fullscreen: false`, the config default): deterministic.** vblank → first light
  white 48.2 ms (sd 0.24), green 48.0, red 50.0, blue 51.1, grey(128) 49.8. The old frame goes dark 48.5 ms after
  the next vblank. 500 transitions; every refresh checked at the measured lag: 0 of 4523 mismatched (a ±1 refresh lag would give
  ~1600). 299/299 single-refresh white frames shown, each 16.8 ms long. Same at late latch 10 ms (48.4); late latch
  14 ms gives 50 missed vblanks.
- **Fullscreen (`display.fullscreen: true`): NOT deterministic.** At the same submit phase, each frame lands at
  ~14 or ~31 ms after the vblank grid, about 50/50, frame by frame (with late latch 5 or 14 ms; also with no late
  latch). One run showed nothing at all on the projector. Cause (likely): DP-1 and DP-4 share one X screen, so a
  fullscreen window gets no true page flip on DP-1. It is blitted and races the vblank. Do not use fullscreen.
- What the ~48 ms is: ≈ 1 refresh in the projector/link (the fullscreen "short" case, ~14 ms) plus ≈ 2 refreshes
  in the X/mutter compositing path. A projector output without the compositor (separate X screen or DRM lease for
  DP-1) should save ~33 ms. Not tried, needs an OS change ([open-items.md](open-items.md)).
- **Inside a refresh** (LightCrafter 4500, video mode): green → red → blue fields repeated 4× per refresh
  (~4.2 ms cycle; on-times roughly green 1.7, red 1.3, blue 0.7 ms). Drive 128 grey is uneven bit-plane bursts
  repeating twice per refresh. Mean light per refresh is steady.
- **End to end, real pipeline** (`diagnostics/latency_flash`, 60 s, normal exposure 8091 µs, session
  `_unassigned/20261201_231658_diagnostics-latency_flash_latency_e2e_windowed`): exposure start → host 17.8,
  → experiment update 5.5, → submit 8.7 (0.4–17, the late-latch wait), → flip 4.8, → light 49.7 (sd 0.6; agrees with
  the projector test) = **87.0 ms p50** (78.6–93.7 p5–p95). Analysis:
  `scripts/projector_latency.py --session DIR` (output `latency/e2e_<session>/`).

Other measured trade-offs: late-latch 5/3/2 ms and `glFinish` after flip ([architecture.md](architecture.md),
renderer); `LatestReader` poll interval (architecture.md, frames); flat-field shader cost
([uniformity.md](uniformity.md)).

## CPU layout (on since 2026-11-30)

`realtime.cpu_affinity`, `sched_fifo`. The host is an i9-14900K: CPUs 0–15 are 8 P-cores, 16–31 are 16 E-cores, and
the desktop (gnome-shell and every app it starts) is restricted to 0–15. Tracker (12–13) and renderer (14–15) each
get a whole P-core under SCHED_FIFO; their later threads (ZMQ I/O, GL driver) inherit it and OpenCV runs
single-threaded there. The other stages use the E-cores. Nothing is reserved outside a run, so other users keep the
machine.

- Replay A/B, frame → flip p50/p95, with 14 CPU+memory hogs on 0–15: default 139/301 ms (102 missed vblanks);
  main-thread-only FIFO 29–34/86–121 ms (the ZMQ thread queued behind the load); this layout 24/36 ms (0–1 missed).
  Idle: 13.9/23.9 ms. All E-cores: 23/32 loaded but 18/26 idle (E-core tracker 8.1 vs 5.0 ms). Reserving 12–15 from
  the desktop (needs an OS change): 16/24 loaded, 11.5/16 idle.
- Under load the tracker's work still rises 5.3 → 9.2 ms (shared L3/memory bandwidth and the HT sibling); scheduling
  cannot remove that.
- FIFO is refused for a stage pinned to one CPU (2026-11-28: it starved the stage's own ZMQ thread, p99 1.2 s). Needs
  `ulimit -r` ≥ 50.
- Real camera on the E-cores (camera 20–23), empty arena, 3 × 60 s (2026-11-30): 109.3 fps, 0 upstream gaps, 0 lost,
  exposure → host 17.7 ms; frame → flip p50 15.4–15.5 ms vs 15.2 with the layout off (same within noise). Missed
  vblanks varied with background load (RustDesk session active): on 17 and 1, off 9.

## Background load

The VS Code unittest-discovery processes (about 60 % CPU each since October) are the likely cause of the residual
missed vblanks; kill them on the rig PC.
