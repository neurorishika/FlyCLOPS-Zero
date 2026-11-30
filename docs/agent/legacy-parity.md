# Legacy parity

The legacy rig code is at `/mnt/sda1/Rishika/FlyProjection`: **read-only reference**, still used for production until
the switch. Description: [legacy-flyprojection.md](../legacy-flyprojection.md). Goal: full feature parity, but faster,
reliable, measured and maintainable. Human version: [docs/technical/legacy-parity.md](../technical/legacy-parity.md).

## Evidence

- **Recorded legacy sessions** (`/home/rutalab/chidera/...`, Feb–May 2026) replay through the new paradigm code
  (`python -m experiments.trail.legacy_parity <session_dir>`; details in `experiments/README.md` and
  `tests/test_legacy_parity.py`):
  - lassos reproduced to 0 px (848/848);
  - one-step in-task and engagement agreement ≥ 99.98 %;
  - strip/surround logic 100 %.
- **Legacy calibration math reproduced:** markers < 0.01 px, map median 0.06 px (`calibration/legacy_method.py`).
- **28 experiments** cover all legacy scripts; `legacy:` names in the YAML still resolve.
- `data_legacy.h5` (legacy layout, for `observer.ipynb`) is written by post-processing.

## Tracker on legacy video

`scripts/tracker_parity.py`, Feb-12 session, 19,262 frames at 20 fps, 3 flies. **Run it before/after any tracker
change.**

- Until 2026-11-28 the tracker **lost 2 of 3 flies within 6 s for good**: 56,994 of 57,756 fly-rows (98.7 %) missing.
  A missed frame let the Kalman prediction drift out of the fixed 25 px gate. The old "within 0.4 px" figure counted
  detected rows only.
- With re-acquisition (`reacquire_*`): 13 of 57,756 rows missing, 0 long losses, error p50/p99/p99.9
  0.21/0.78/1.16 px (was 0.23/0.68/4.0 on the one tracked fly). 142 re-acquisitions, 0 ambiguous; 2 identity-swap
  events in 16 min (2 before, one right after initialisation), each next to an auditable `track_reacquired` event.
- Re-acquisition: tracks the gated pass left unmatched get leftover detections, measured from the last measured
  position. The gate is 25 px + 800 px/s × time missing, capped at 600 px. Blobs within 50 px of a detection a live
  track just took are treated as fragments. An ambiguous match (runner-up within 1.5×) waits up to 1 s, then is
  assigned and flagged. Cost: +0.11 ms/frame, from tracking all the flies.

## Unported legacy pieces

- `tests/tracking_tests/full_tracker*.py`: experimental trackers.
- The Flask/redis web viewer, which was unused; it is replaced by `view_live.py`.
- `rdp_client.py`: data transfer, not part of the runtime.
