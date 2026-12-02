# Legacy parity

!!! user "In plain words"
    FlyCLOPS-Zero replaces the old rig software, **FlyProjection**, which is still used for production until the
    switch. The new system must give the flies the same experiments and record the same quantities, so that new
    data can be compared with old data. This page collects the evidence.

The evidence:

1. old recordings replayed through the new experiment code;
2. the new tracker run on old videos;
3. the old calibration maths re-computed;
4. a converter that writes new sessions in the old file layout.

It also lists what was changed **on purpose** (mostly bugs in the old scripts) and how to reproduce the old
behaviour when you need to.

The old system itself is described in [Legacy FlyProjection](../legacy-flyprojection.md). The legacy
repository (`/mnt/sda1/Rishika/FlyProjection`) is read-only reference; nothing here modifies it.

Summary of the evidence:

| what | how it is checked | result |
|---|---|---|
| trail task logic (lassos, in-task, engagement) | recorded legacy sessions replayed through `experiments/trail/task.py` | lassos 848/848 reproduced to 0 px; one-step in-task 100 %, engagement ≥ 99.98 % |
| strip / surround logic | recorded strip-surround session replayed through `strip/strip_surround_alternation` | on-strip, distance, surround colour all 100 % |
| every legacy script | ported as one of 28 experiments, checked step for step against the previous config-driven version | identical vertices, records, orders (2 documented naming differences) |
| tracker | `scripts/tracker_parity.py` on a legacy video (19,262 frames, 3 flies) | 13 of 57,756 fly-rows missing; error p50/p99/p99.9 0.21/0.78/1.16 px |
| calibration maths | `calibration/legacy_method.py` vs the stored legacy results | markers < 0.01 px, map median 0.06 px |
| data layout | `data_legacy.h5` export for `observer.ipynb` | written for every run |

---

## Experiments: one per legacy script

!!! user "In plain words"
    Every legacy experiment script has a FlyCLOPS-Zero experiment. You can still use the old
    script name: `python scripts/run_experiment.py closed_loop_trail_blueback` finds
    `trail/closed_loop_trail/blueback`.

!!! tech "Under the hood"
    - The 28 experiments under `experiments/<family>/<name>/` cover all legacy scripts; the full
      mapping table is in `experiments/README.md` ("Legacy script → experiment") and the
      [Experiments](../experiments/index.md) catalogue.
    - **Legacy names in YAML:** a variant file lists its legacy script name(s) under `legacy:`
      (a string or a list), e.g. `experiments/trail/closed_loop_trail/thick_blueback.yaml` has
      `legacy: closed_loop_thick_trail_blueback`. `experiments/registry.resolve(name)` accepts a full
      id, a unique last path component (`gradient_motion`) or a legacy name; `registry.legacy_names`
      returns them, and `describe()` reports them. This works everywhere an experiment is named:
      `run_experiment.py`, `simulate_experiment.py`, `datasets.py create --experiment`.
    - **Step-for-step check.** Each hand-written `experiment.py` was compared with the previous
      config-driven version (itself validated against legacy below): all 28 legacy names replayed on
      identical simulated flies gave identical vertices, per-fly records, frame records and
      balanced orders. Two differences remain, both intended: the `static_trail` variants call
      their blank lead-in `pre` instead of `burn_in`; `background_alternation` logs the first block's
      ring width during the blank `pre` segment.
    - **`LOOP` follows what is drawn**, not the legacy file name: `background_alternation`, the two
      `expanding_trail/*_slow` variants and `strip_sequence` are `open` even though the legacy names
      say "closed_loop". This matters for the run tag (`co`/`ol`).

---

## Replaying recorded legacy sessions

!!! user "In plain words"
    The old system saved, for every frame, where each fly was and what the experiment decided
    (in task or not, engaged or not, the lasso it drew). The replay feeds those saved positions
    into the new experiment code and checks that it decides the same thing, frame by frame.

### `python -m experiments.trail.legacy_parity`

The command that replays one or more legacy session folders through the new trail code and prints how often old and new decisions agree.

```bash
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
python -m experiments.trail.legacy_parity <legacy_session_dir> [<more sessions>...] \
    [--calibration ID|FILE] [--max-frames N]
```

`--calibration` defaults to `legacy_20260204.h5`, found in the calibration store by its original file name
(`20260204-000000-imported`); it also accepts a store id or a file
(`calibration.store.resolve_calibration`).

Real output (2026-11-30, first 2500 frames of a 4 Feb 2026 blueback session, 1.8 s):

```text
$ python -m experiments.trail.legacy_parity /home/rutalab/chidera/20260204/Orco_Gal4_CsChr_s24_blueback_2026-02-04_10-40 --max-frames 2500
{'session': '/home/rutalab/chidera/20260204/Orco_Gal4_CsChr_s24_blueback_2026-02-04_10-40',
 'params': {'radius_mm': 50.0, 'width_mm': 5.0, 'surround': False, 'lasso': True, 'task_rule': 'closed_loop'},
 'frames': 2500, 'flies': 4, 'lasso_created': 17, 'lasso_reproduced_within_1px': 17, 'lasso_max_err_px_p50': 0.0,
 'onestep_total': 9993, 'onestep_intask_agree': 1.0, 'onestep_engagement_agree': 1.0, 'geometry_vs_pixel_agree': 0.9562}
```

(line breaks added). Up to five mismatches per session are printed as
`(i, fly, intask_prev, intask_legacy, intask_ours, eng_prev, eng_legacy, eng_ours, dist_mm)`.

**Under the hood.**

`experiments/trail/legacy_parity.py: run(session_dir, calibration, max_frames)`

- **Session parameters** (`session_params`) are read from the legacy script copied into the
  session folder: `actual_radius`, `actual_thickness`, lasso on if the script calls
  `path = attempt_engagement(`, surround if the file name says so, in-task rule `closed_loop`
  if the script contains `thickness / 2 + task_boundary`, else `timer`.
- **Inputs:** `data.h5:/data` (per fly per frame) and `/metadata` timestamps, converted to mm with
  the legacy calibration (`legacy_20260204.h5`, imported from legacy `rig_config.json`; in the
  calibration store as `20260204-000000-imported`). Legacy skipped saving during burn-in (one row then a ~60 s gap); gaps
  > 1 s are collapsed to one median frame interval. Legacy did not log its encounter timers;
  they are rebuilt from the logged state sequence with the legacy rules.
- **A. Lasso generation:** at every frame where legacy created a lasso (engagement false → true),
  `make_lasso` is fed the logged fly state and the other flies' lassos (previous frame, current
  frame, none, in that order) and must give the same 30-point path. Legacy stored it as uint16
  camera px, so the comparison floors ours and allows ≤ 1 px.
- **B. One-step prediction:** for every fly and frame, a fresh `TrailTask` is set to the logged
  state at frame i−1 (in task, engaged, path, rebuilt timer), other flies' current lassos are
  added, and `TrailTask.step` is run on frame i. The resulting `in_task` and `engaged` must equal
  the logged `intask` and `engagement`. Legacy's "red under the fly" (pixel readback) is injected
  via `on_red_override`, so this tests the **logic**, not the drawing. In surround mode the
  override is rebuilt as legacy decided it (on the ring, or within w/2 of one of the 30 points
  of the fly's own previous lasso).
- **C. Geometry vs pixel readback:** how often the geometric on-stimulus test (ring ± w/2, or
  within w/2 of a lasso polyline) agrees with legacy's previous-frame pixel readback. Not a
  pass/fail check: the differences are the one-frame lag and pixel edges.

### Results (full February 2026 sessions, same calibration)

On full recorded sessions the new experiments reproduce the old decisions essentially exactly: every lasso, and at least 99.98 % of the one-step in-task and engagement decisions.

| legacy script | lassos reproduced exactly | one-step in-task | one-step engagement |
|---|---|---|---|
| closed_loop_trail_blueback (3 sessions) | 400/400 (0 px) | 100 % | 99.99–100 % |
| closed_loop_trail_surround (2 sessions) | 448/448 | 100 % | 99.98–99.99 % |
| open_loop_trail_nolasso, closed_loop_trail_surround_nolasso | — | 100 % | — |
| strip_alternation_surround_noblueback (Mar 2026) | — | on-strip, distance, surround colour all 100 % | — |

Geometry vs pixel readback: 95–98 % agreement.

### `tests/test_legacy_parity.py`

The same replay as an automatic test, on shorter pieces of five sessions, so a code change that alters an experiment's decisions is caught.

!!! tech "Under the hood"
    - `test_legacy_session_replay[kind]` for four sessions (`trail_lasso`, `surround_lasso`,
      `trail_nolasso`, `surround_nolasso`; 4, 5 and 12 February 2026), first 2500 frames each:
      `onestep_intask_agree ≥ 0.999`, `onestep_engagement_agree ≥ 0.998`, and every created lasso
      reproduced within 1 px.
    - `test_legacy_strip_surround_replay`: a 28 May 2026 strip-surround session
      (`OrcoGal4UASChrGMRhid_strip_surround_alt_2026-05-28_14-41`), every 25th frame, fed through
      `strip/strip_surround_alternation` (config `strip_alternation_surround_noblueback`) at the
      logged condition; `on_strip`, `distance_from_centerline` (within 0.01 mm) and, in surround,
      the colour under the fly must match in > 99.9 % of > 1000 fly-rows.
    - All skip when `/home/rutalab/chidera/...` or the imported legacy calibration is missing (looked up
      in the calibration store by its original name `legacy_20260204.h5`; fallback
      `calibrations/legacy_20260204.h5`).

```text
$ python -m pytest -q tests/test_legacy_parity.py
5 passed, 1 warning in 4.51s
```

### Legacy quirks reproduced on purpose

Some odd behaviours of the old code changed what the flies saw, so the new experiments copy them by default to keep new data comparable with old data.

!!! tech "Under the hood"
    The replay uncovered legacy behaviours that shape what the flies experienced; they are
    the default, with an option to switch them off:

    - **Lasso point spacing:** legacy resampled the lasso along a 4-D (x, y, ẋ, ẏ) arc length, so
      points are denser where the path accelerates. `lasso_params.legacy_resample: true`.
    - **Lasso intersection rule:** legacy's `paths_intersect` is effectively a bounding-box overlap
      test (matched 1500/1500 random cases), so a new lasso was refused whenever another fly's
      lasso was nearby. `lasso_params.intersection_rule: legacy_bbox`; `exact` tests true crossings.
    - **Two in-task rules** (`TrailTask(task_rule=...)`, chosen per experiment as the original
      script did): `closed_loop` (lasso scripts: leave beyond w/2 + 5 mm or after 10 s) and `timer`
      (open-loop, surround-without-lasso, alternation-surround: leave after 10 s continuously off
      the trail).

---

## Tracker parity

!!! user "In plain words"
    The new tracker was run on an old recorded video and its fly positions compared with the
    positions the old system saved. It now follows all flies for the whole 16-minute video,
    with positions within about a fifth of a pixel of the old ones (median).

```bash
python scripts/tracker_parity.py /home/rutalab/chidera/20260212/<session> --n-targets 3 --json parity.json
```

**Under the hood.**

`scripts/tracker_parity.py` runs `FlyTracker` over every frame of the session's `camera.mp4`
(legacy camera timing where available) and matches our flies to legacy's stored positions at
every frame legacy tracked (Hungarian assignment). Hardware-free; run it before and after any
tracker change (see [Testing](testing.md#scriptstracker_paritypy)).

**Feb-12 session, 19,262 frames at 20 fps, 3 flies (57,756 fly-rows):**

| | before 2026-11-28 | now (with re-acquisition) |
|---|---|---|
| fly-rows missing | 56,994 (98.7 %): 2 of 3 flies lost within 6 s, for good | 13 |
| long losses | 2 | 0 |
| error p50 / p99 / p99.9 | 0.23 / 0.68 / 4.0 px (one tracked fly only) | 0.21 / 0.78 / 1.16 px |
| re-acquisitions | — | 142, 0 ambiguous |
| identity-swap events in 16 min | 2 | 2 (one right after initialisation), each next to a `track_reacquired` event |

The old "within 0.4 px" figure counted detected rows only and hid the losses: a missed frame
let the Kalman prediction drift out of the fixed 25 px gate and the track never came back.

**Re-acquisition** (`reacquire_*` tracker keys): tracks left unmatched by the gated pass get the
leftover detections, measured from the last measured position, with a gate of
25 px + 800 px/s × time missing (cap 600 px). Blobs within 50 px of a detection a live track just
took are treated as fragments. An ambiguous match (runner-up within 1.5×) waits up to 1 s, then
is assigned and flagged. Cost: +0.11 ms/frame. Details: [Tracker stage](tracker.md).

Detection itself is the legacy algorithm (uint8 running-max background, threshold, open/close,
contours, `fitEllipse`). The differences are in tracking: a Kalman filter with real camera
`dt`, Hungarian assignment, head/tail from motion, and misses **flagged** instead of repeating
the last position silently as legacy did.

---

## Calibration maths

!!! user "In plain words"
    Until the new calibration was ready, the rig used the old calibration method. The new code
    re-implements that method and gets the same numbers as the old program to within a hundredth
    of a pixel, so old calibrations can still be imported and used.

!!! tech "Under the hood"
    - `src/flyclopszero/calibration/legacy_method.py` reproduces legacy `scripts/rig_configuration.py`
      step for step: arena circles (algebraic fit), detail-marker rings fitted with ellipses
      (Halir–Flusser) and subdivided (10 points between neighbours), coarse AprilTag homography,
      `H_refined` from a chessboard, residual correction (`homography` or `distortion` via
      `griddata`), and the composite backward map. Legacy built the first map by `griddata` over all
      4.2 M camera pixels; here it is evaluated analytically.
    - Validated against the stored legacy results: markers < 0.01 px, map median 0.06 px.
      `tests/test_calibration.py::test_reproduces_legacy_calibration` checks the interpolated
      marker rings in both spaces against the legacy `rig_config.json` (max error < 0.05 px);
      `test_ring_interpolation_count` checks the subdivision.
    - Import an old calibration: `python scripts/compatibility/import_legacy_calibration.py <rig_config.json>
      <name>.h5`, then `python scripts/calibrations.py add <name>.h5 --kind imported` (e.g.
      `legacy_20260204.h5` = `20260204-000000-imported`, the one the replays use).
    - The wizard's dense thin-plate-spline map replaced the legacy maps for new calibrations (the
      legacy `distortion` and `homography` maps are still built and compared). Simulated rig, error
      vs true geometry: dense 0.016 mm RMS, legacy distortion 0.37 mm. See
      [Calibration internals](calibration.md).

---

## `data_legacy.h5`: the old file layout

!!! user "In plain words"
    After every run, a copy of the tracking and experiment data is written in the old file
    format, `data_legacy.h5`, so the old analysis notebook (`observer.ipynb`) keeps working on
    new data.

!!! tech "Under the hood"
    `src/flyclopszero/analysis/export_legacy.py: export_legacy(session_dir, out_path=None,
    legacy_color_bug=False)`, run by `RunSession.postprocess` when `postprocess.legacy_export: true`
    (default). By hand:

    ```bash
    python -m flyclopszero.analysis.export_legacy <session_dir> [--out F] [--legacy-color-bug]
    ```

    - `/data` (n_rows × n_targets), one row per experiment update that used a fresh tracking result
      (`experiment_frames.fresh`): `id`, `position_x/y` (camera px), `velocity`, `velocity_smooth`,
      `angle`, `angle_smooth`, `direction`, `direction_smooth`, `angular_velocity_smooth`,
      `time_since_start`, then every experiment field. Renamed: `engaged` → `engagement`,
      `in_task` → `intask`. Converted back to legacy units: distances (`distance_from_trail`,
      `distance_from_centerline`, `distance_from_center`) mm → px (∞ if not finite), `*_at_position`
      0–1 → 0–255, `engagement_path` mm → uint16 camera px (non-finite → 0).
    - `/metadata`: `timestamp` (Unix s, from `t_logic_ns` + `session.json: wall_ns_at_monotonic0`)
      and `frame_number` (row index).
    - Attributes: `experiment_name`, `experiment_dir`, `converted_from: "FlyCLOPS-Zero"`.
    - Colours are in their correct channels. `--legacy-color-bug` swaps green into
      `blue_at_position` as legacy did, for bit-compatible comparisons.

    The native `data.h5` is the primary record; see [Data files & tables](../reference/data-files.md).

---

## What is intentionally different

!!! user "In plain words"
    Some things were changed on purpose because the old behaviour was a bug or lost data. If you
    must match old data exactly (for example, the old trail runs that lasted 960 s instead of
    900 s), use the option given in the table.

| area | legacy | FlyCLOPS-Zero | why / how to match legacy |
|---|---|---|---|
| on-stimulus test | read back the previous frame's projector pixel (one frame late) | computed from the drawn geometry | rule: never read pixels back; agreement 95–98 % |
| surround lasso | distance to 30 discrete lasso points | continuous distance to the path | exact geometry |
| timers | ~50 ms loop steps | real elapsed time | |
| trail duration | burn-in + **960 s** (burn-in double-counted) | burn-in + 900 s, as intended | `--set experiment.stim_s=960` |
| burn-in frames | not drawn, not saved | recorded and logged | no data gap |
| colour columns | green stored under `blue_at_position` | correct channels | `export_legacy --legacy-color-bug` |
| per-frame segment | not logged | every update logs segment and condition | |
| alternation in-task width | always 3 mm | the width actually drawn | |
| strip/grating extent | lit the 2R bounding square | clipped to the arena by the projector mask (`display.mask_arena`) | |
| gradients | 200 stepped rectangles | exact linear ramps | |
| `closed_loop_trail_strip_blueback` | stroked outline: visible band ~2t, detector t/2 | `strip/strip_sequence/blueback` draws the **10 mm** band legacy actually showed | |
| `closed_loop_trail_strip_noblueback` | crashed (`add_rectangle` without `height`) | `strip/strip_sequence/noblueback`: thin 5 / thick 10 mm | |
| `thermal_quadrants` | colours from Qt prompts, tracking not logged | colours in config, tracking logged | |
| missed blobs | last position repeated with no flag | misses flagged (`detected`, `frames_missing`) | |
| counterbalancing history | `data/order_history/` CSVs | the dataset's own included, completed runs (per group × sex) | see [Datasets](datasets.md#counterbalancing) |
| calibration arena | clicked circle ≈ coating edge | machined rim as the scale (coating edge as stimulus mask) | ≈ 3.3 % scale error otherwise |

The legacy bugs behind most rows are listed in
[Legacy FlyProjection §10](../legacy-flyprojection.md#10-experiment-level-bugs-dont-port-these).

---

## Not ported

Legacy pieces left out on purpose because no experiment depends on them.

- `tests/tracking_tests/full_tracker*.py` (experimental trackers).
- The Flask/redis web viewer (unused); replaced by `scripts/view_live.py`.
- `rdp_client.py` (data transfer, not part of the runtime).

Legacy locations (in `/mnt/sda1/Rishika/FlyProjection`): `tests/tracking_tests/full_tracker.py`,
`full_tracker_clean.py`; `flyprojection/utils/rdp_client.py`. The replacement viewer,
`scripts/view_live.py`, attaches to the newest running session (or `--session DIR`) and shows the tracker debug
image published every `tracker.debug_every` frames; it is read-only, and the run console shows the same view
built in.

## See also

- [Legacy FlyProjection](../legacy-flyprojection.md): what the old system does, and its bugs
- [Experiments](../experiments/index.md) and `experiments/README.md`: the legacy script → experiment table
- [Tracker stage](tracker.md), [Calibration internals](calibration.md)
- [Data files & tables](../reference/data-files.md): `data.h5` and `data_legacy.h5`
- [Testing & fault matrix](testing.md)
- [Development](../development/index.md)
