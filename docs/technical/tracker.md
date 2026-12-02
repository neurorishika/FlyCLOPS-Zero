# Tracker stage

!!! user "In plain words"
    The tracker looks at the newest camera picture, finds the dark flies on the bright infrared background, and
    keeps each fly's identity (fly 0, fly 1, …) from one picture to the next.

- **What it reports**, for every fly: position, body angle, which end is the head, and speed, both in camera
  pixels and in millimetres.
- **When tracking starts:** once it has seen exactly the expected number of flies for 10 pictures in a row;
  the experiment clock starts then.
- **Missing flies:** a fly not found in a picture is marked *missing* rather than given an old position, and
  the tracker picks it up again when it reappears.

!!! tech "Under the hood — at a glance"
    - **Source:** `src/flyclopszero/behavior/tracker.py`, `processes/tracker_process.py`, `scripts/view_live.py`, `scripts/check_arena.py`, `scripts/tracker_parity.py`
    - **API reference:** [behavior](../reference/api/behavior.md), [processes](../reference/api/processes.md)
    - **Config sections:** `experiment:`, `rig:` (`rig.calibration`), `tracker:`, `realtime:` (CPU pinning, SCHED_FIFO) — see [Configuration keys](../reference/configuration.md)
    - The sections below give the algorithms, parameters, failure modes and measured numbers.

Source: `src/flyclopszero/behavior/tracker.py` (`FlyTracker`, `TrackerParams`), `processes/tracker_process.py`.
API: [behavior](../reference/api/behavior.md).

## Responsibilities

In short: find the flies in the newest camera picture, keep their identities, and pass positions to the experiment within a few milliseconds.

- Read the **newest** camera frame (`LatestReader`, skipping any backlog) and track it in ~5 ms.
- Publish the estimates on the `estimates` latest channel (to the experiment stage).
- Log `tracking` (per fly per frame) and `tracker_frames` (per frame) rows.
- Every `debug_every` frames, publish a JPEG live-view image on the `debug` channel.
- Once, after `arena_check_frames`, compare the physical arena edge with the calibration (`arena_check`).
- Emit `tracking_initialized` and `track_reacquired` events.

## Inputs and outputs

What the tracker reads (camera pictures, calibration) and what it produces (fly positions for the experiment, data rows, the live view).

| | what |
|---|---|
| in | camera ring (newest frame), calibration (`load_run_calibration`: arena centre, `mm_per_px`, coating circle) |
| out | `estimates` channel; `debug` channel; tables `tracking`, `tracker_frames`; events `tracking_initialized`, `track_reacquired`, `arena_check`; status `det k/n init=… skipped=…` |

Timing used for the filter: `t = t_cam_ns` (camera clock) when available, else `t_host_ns`.

<figure markdown="span">
  ![Real flies under IR](../assets/real/real_flies_ir.png){ loading=lazy width="900" }
  <figcaption>Input to the detector on the real rig: dark flies on the IR-backlit arena (real 2026-02-12 recording, ROI 268,12, 0.0775 mm/px). Crops are 80×80 px at true grey levels.</figcaption>
</figure>

## Detection (legacy algorithm)

Flies are found as dark blobs that differ from the empty-arena background, using the same method as the old FlyProjection system so results stay comparable.

The detection is the legacy FlyProjection `FastTracker` pipeline, so results stay comparable:

1. Optional downscale by `process_scale` (`INTER_AREA`).
2. Crop to the **arena ROI**: the bounding box of the arena circle (`arena_center_px`, `arena_radius_px +
   arena_mask_margin_mm`) when `mask_arena` is on, else the full frame.
3. **Background** = uint8 per-pixel **running maximum** (`cv2.max`; identical to legacy's float max). Flies are dark,
   so the max over time is the empty arena. `background_decay > 0` subtracts 1 grey level every `1/decay` frames so
   the background can slowly forget (default 0 = pure running max).
4. `absdiff(bg, frame)` → `threshold(threshold_value)` → AND with the circular arena mask → morphological
   **open** then **close** with an elliptical kernel (`morph_kernel_size`).
5. External contours (`findContours`, `RETR_EXTERNAL`); keep those with ≥ 5 points and area in
   [`min_contour_area`, `max_contour_area`] px² (full-resolution px²); `fitEllipse` → centre, **axis angle** in
   [0, π) (major axis), area. Largest first, at most `n_targets`.
6. **Split pass**: once initialised, if fewer than `n_targets` blobs were found, erode the mask twice and detect
   again; used if it finds more (`used_split` in `tracker_frames`).

Cost: 4–5 ms per 2048² frame, restricted to the arena ROI and mask.

## Initialisation

Tracking starts only once the expected number of flies has been seen reliably. Until then the experiment waits; if it never happens, the run ends as failed.

Tracking is **not initialised** until exactly `n_targets` blobs have been seen in `min_detection_counts` (10)
consecutive frames; then each track is initialised on one blob and `tracking_initialized` (data: `frame_id`) is
logged. Until then, the `tracking` table has no rows and the experiment clock does not run (see
[Experiment stage](experiment-stage.md)). `n_targets` comes from `experiment.n_targets` (the run form's fly count).
With `n_targets: 0` the tracker is initialised at once, and the experiment waits for zero detections (empty-arena
controls).

!!! tip "Waiting for tracking"
    The run console shows "flies detected k/N". If k never equals N for 10 frames, the run ends after
    `experiment.init_timeout_s` (300 s) as **failed** (`init_timeout`, "k of n flies detected"). Common causes: wrong
    fly count, a fly on the wall outside the mask, a fly stuck to the lid, debris counted as a fly, backlight off.

## Kalman filter

A standard motion predictor that estimates where each fly will be in the next picture, used to keep identities and to predict ahead.

One OpenCV `KalmanFilter(4, 2)` per fly, state `[x, y, vx, vy]` in px and px/s, measurement `[x, y]`:

- **Real dt**: predicted exactly once per frame with dt from the camera timestamps (`max(1e-4, t − t_prev)`;
  1/100 s for the first frame).
- **White-noise-acceleration model**: \( F = \begin{bmatrix} I & dt\,I \\ 0 & I \end{bmatrix} \),
  \( Q = \sigma_a^2 \begin{bmatrix} \tfrac{dt^4}{4} I & \tfrac{dt^3}{2} I \\ \tfrac{dt^3}{2} I & dt^2 I \end{bmatrix} \)
  with \( \sigma_a \) = `accel_noise_px_s2` (3000 px/s²); measurement noise \( \sigma \) = `measurement_noise_px` (1 px).
- Initial covariance: 1 px² on position, (300 px/s)² on velocity (unknown).

The body angle is not in the filter: the axis is smoothed separately (below).

## Assignment (Hungarian)

Each picture, every found blob is matched to the fly track it most likely belongs to, based on distance and body angle.

Each frame, cost(track *i*, detection *j*) = ‖prediction_i − detection_j‖ (px) + `angle_cost_weight` ×
axis difference (rad, period π). `scipy.optimize.linear_sum_assignment` solves it; pairs with cost ≤
`max_assignment_cost` (25) are accepted (legacy's `max_distance_threshold`).

## Re-acquisition

When a fly is lost for a moment (for example two flies touching), the tracker picks it up again when it reappears. Each such pick-up is logged so you can check for identity swaps.

Until 2026-11-28, a fly missed for a few frames drifted out of the fixed 25 px gate and was **lost for the rest of
the run** (on the 2026-02-12 legacy video, 2 of 3 flies were lost within 6 s: 98.7 % of fly-rows missing). Now, when
the gated pass leaves tracks unmatched, `_reacquire` runs a second pass:

- Candidates: leftover detections, **excluding fragments**: blobs within 2 × `max_assignment_cost` (50 px) of a
  detection a live track just took (wings spread, edge mask).
- Cost: distance from the track's **last measured position** (not the drifting prediction).
- Gate: `max_assignment_cost + reacquire_speed_px_s × time missing`, capped at `reacquire_max_px` (600 px, ~46 mm);
  it grows by 800 px/s.
- **Ambiguity**: if a runner-up (another lost track for the same detection, or another detection for this track) is
  within `reacquire_ambiguity_ratio` (1.5×), the track waits (stays missing) for up to `reacquire_max_wait_s`
  (1 s), then is assigned anyway and flagged `ambiguous: true`.
- On re-acquisition the filter is restarted at the detection, smoothed velocity and direction are reset (pre-loss
  motion must not pick head/tail), and a `track_reacquired` event is logged:

```json title="events: track_reacquired (data)"
{"frame_id": 708, "id": 1, "missing_s": 0.1166, "dist_px": 18.04, "runner_up_px": null, "ambiguous": false}
```

Each re-acquisition is a possible identity swap and is auditable from these events. `reacquire_speed_px_s: 0`
restores the old behaviour. Cost: +0.11 ms/frame.

## Smoothing, velocity, head/tail

How speed, walking direction and which end is the head are computed from the raw positions.

For each matched track:

- **Position** = the measurement (not the filtered state). Missed → `NaN` (or the Kalman prediction if
  `fallback_to_prediction`), `detected = False`, `frames_missing += 1`.
- **Raw velocity** = displacement over at least `velocity_window_s` (0.05 s; legacy: one ~50 ms loop step), from a
  short history of measurements.
- **Smoothed velocity**: EMA with weight \( a = 1 - e^{-dt/\tau} \), \( \tau \) = `smoothing_tau_s` (0.5 s ≙ legacy
  α = 0.1 at ~20 fps). `smoothing_alpha` (legacy fixed per-frame weight) overrides it if set.
- **Direction** (`direction_smooth`) = angle of the smoothed velocity, updated only above `moving_threshold` (5 px/s),
  held otherwise.
- **Axis** (`angle`, [0, π)) from `fitEllipse`; `angle_smooth` = EMA on the doubled angle (so 179° and 1° average
  correctly); `angular_velocity_smooth` from its change.
- **Heading** ((−π, π]): of the two axis ends, the one closest to `direction_smooth` (or to the previous heading when
  stationary), so it stays continuous while the fly stands still.
- `future_x/y` = Kalman position + velocity × `prediction_lead_s` (0.03 s in `config.yaml`: approximate
  capture → photon latency, for latency compensation).

## Output columns

The per-fly values the tracker saves and passes to the experiment.

Per fly per frame (`tracking` table, and the `flies` list of the `estimates` message):

| column | unit | meaning |
|---|---|---|
| `frame_id` | | camera frame |
| `id` | | track id 0 … n−1 |
| `detected` | bool | matched in this frame |
| `frames_missing` | frames | consecutive frames unmatched |
| `x_px`, `y_px` | camera px | measured position (NaN when missed, unless `fallback_to_prediction`) |
| `x_mm`, `y_mm` | mm | same, arena-centred: `(px − arena_center_px) × mm_per_px` |
| `angle`, `angle_smooth` | rad, [0, π) | body axis, raw and smoothed |
| `heading` | rad, (−π, π] | head direction |
| `velocity`, `direction` | px/s, rad | raw speed and direction |
| `velocity_smooth`, `direction_smooth` | px/s, rad | smoothed |
| `velocity_mm_s`, `velocity_smooth_mm_s` | mm/s | same speeds in mm/s |
| `angular_velocity_smooth` | rad/s | axis turn rate |
| `future_x_px`, `future_y_px`, `future_x_mm`, `future_y_mm` | px, mm | predicted position `prediction_lead_s` ahead |

The experiment stage maps these to `Fly` fields (`x`, `y`, `speed`, `speed_smooth`, `future_x`, …); see
[Experiment stage](experiment-stage.md). Per-frame `tracker_frames` columns are listed in
[Logger › tables](logger.md#datah5-tables).

## Live-view debug image

The live picture with coloured fly markers you see in the run console. It is made small so it does not slow tracking.

Every `debug_every` frames (10 in `config.yaml`; 0 = off) the tracker builds an image (foreground tinted red, a green
circle, yellow heading line and the id per fly), JPEG-encodes it (quality 70) and publishes it on the `debug`
channel. The run console and `scripts/view_live.py` show it. It is built directly at `debug_size` (1024 px longest
side): **2.1 ms**. At full 2048² it cost ~18 ms per image and caused ~10 % skipped frames (legacy replay at
108 fps: skipped 10 % → 1 %, frame → tracked p95 19.8 → 10.5 ms).

## Arena check

At the start of a run the tracker checks that the arena is where the calibration says. A warning means the camera or arena has moved and the rig should be recalibrated.

During the first `arena_check_frames` (300) frames, the tracker keeps a running max of every 10th raw frame (walking
flies vanish), then runs `calibration.legacy_method.detect_arena_edge` around the **coating circle**
(`mask_center_px`, `mask_radius_px`; the IR backlight shows the coating edge) and logs an `arena_check` event:

```json title="events: arena_check (data, synthetic run)"
{"detected_center_px": [1027.2, 1021.5], "detected_radius_px": 948.4,
 "center_offset_mm": 0.45, "radius_diff_mm": 0.88, "edge_points": 73}
```

Above 1 mm (centre offset or radius difference) it logs a warning; a centre offset above 1 mm also sets the status
line to `WARNING arena centre off by X mm vs calibration - recalibrate`. Disable with `tracker.arena_check: false`.
`scripts/check_arena.py` runs the same comparison on demand.

## Configuration keys

Tracking settings (`tracker:` in `config.yaml`). The defaults are tuned for this rig; change them only for a specific reason.

From `config.yaml` (`tracker:`) and `TrackerParams` defaults (`config_schema.py` accepts every `TrackerParams` field):

| key | `config.yaml` | code default | meaning |
|---|---|---|---|
| `threshold_value` | 50 | 50 | grey-level difference from background |
| `morph_kernel_size` | 5 | 5 | open/close kernel (px) |
| `min_contour_area`, `max_contour_area` | 50, 500 | 50, 500 | blob area range (full-res px²) |
| `min_detection_counts` | 10 | 10 | consecutive frames with n blobs to initialise |
| `max_assignment_cost` | 25 | 25.0 | gate (px + rad); alias `max_distance_threshold` |
| `angle_cost_weight` | | 1.0 | weight of the axis difference in the cost |
| `smoothing_tau_s` / `smoothing_alpha` | 0.5 / | 0.5 / None | EMA time constant / fixed weight |
| `velocity_window_s` | 0.05 | 0.05 | raw-velocity window |
| `moving_threshold` | 5 | 5.0 | px/s for updating direction |
| `accel_noise_px_s2`, `measurement_noise_px` | | 3000, 1.0 | Kalman noise |
| `fallback_to_prediction` | false | False | report the prediction for missed flies (alias `fallback_to_last_position`) |
| `process_scale` | 1 | 1.0 | 2 = track on 1024² |
| `background_decay` | | 0.0 | background forgetting rate |
| `prediction_lead_s` | 0.03 | 0.0 | lead for `future_*` |
| `reacquire_speed_px_s`, `reacquire_ambiguity_ratio`, `reacquire_max_px`, `reacquire_max_wait_s` | | 800, 1.5, 600, 1.0 | re-acquisition |
| `mask_arena`, `arena_mask_margin_mm` | true, 2.0 | true, 2.0 | ROI crop + circular mask, margin beyond the rim |
| `debug_every`, `debug_size` | 10, 1024 | 0, 1024 | live-view image |
| `arena_check`, `arena_check_frames` | | true, 300 | arena edge check |

`n_targets` is taken from `experiment.n_targets`. Full list: [Configuration keys](../reference/configuration.md).

## Failure modes

What can go wrong with tracking, where you would see it, and the likely cause.

| symptom | where | likely cause |
|---|---|---|
| "flies detected" stays below N; run fails `init_timeout` | console, `experiment_result.json` | fly count wrong, fly outside the mask, backlight off, threshold too high |
| more blobs than flies before init | console | debris, condensation, fly parts; clean the arena |
| many `track_reacquired` events, some `ambiguous: true` | `events` | flies touching often; check identities around those frames |
| `tracker_skipped` high in `summary.json` | summary | tracker slower than the camera (CPU load, `debug_size: 0`) |
| `arena_check` warning / status "recalibrate" | events, console | camera or arena moved; run `scripts/check_arena.py`, recalibrate |

## Tracker parity

A check that the tracker still gives the same positions as the old system on a recorded session. Run it after any tracker change.

`scripts/tracker_parity.py` runs `FlyTracker` over a recorded legacy session's video and compares with legacy's
stored positions (position-error percentiles, missing/lost tracks, identity swaps, velocity correlation). Run it
before and after any tracker change (hot path):

```bash
python scripts/tracker_parity.py /home/rutalab/chidera/20260212/<session> [--n-targets 3] [--set tracker.<key>=value] [--json out.json]
```

On the 2026-02-12 session (19,262 frames at 20 fps, 3 flies): 13 of 57,756 fly-rows missing, 0 long losses, error
p50/p99/p99.9 0.21/0.78/1.16 px, 142 re-acquisitions (0 ambiguous), 2 identity-swap events in 16 min. See
[Legacy parity](legacy-parity.md).

## Measured numbers

Measured tracking speed on the real rig.

| metric | value |
|---|---|
| tracking work per 2048² frame | 4–5 ms (5.0 ms p50 on the real rig, 2026-11-27, 0 frames skipped) |
| debug image at 1024 px | 2.1 ms (vs ~18 ms at 2048²) |
| re-acquisition overhead | +0.11 ms/frame |
| ring pick-up (`LatestReader`) | p50 0.18 ms, p95 0.27 ms |

## See also

- [Camera](camera.md), [Experiment stage](experiment-stage.md), [Frames & messages](frames-and-messages.md)
- [Logger › tables](logger.md#datah5-tables), [Events](../reference/events.md)
- [Focus, live view & arena check](../user-guide/focus-live-view.md), [Troubleshooting](../user-guide/troubleshooting.md)
- [Legacy parity](legacy-parity.md)
- API: [behavior](../reference/api/behavior.md)
