"""Tracker stage: newest camera frame -> fly estimates (px and mm)."""

from __future__ import annotations

import json
import time

import cv2
import numpy as np

from flyclopszero.behavior.tracker import FlyTracker, TrackerParams
from flyclopszero.calibration.model import load_run_calibration
from flyclopszero.core.bus import LatestPublisher, StreamSender
from flyclopszero.core.runtime import ProcessContext, StageStats, init_stage, now_ns
from flyclopszero.core.shm import FrameRing, LatestReader

NAME = "tracker"


def _check_arena(img, cal, log, stream, ctx) -> None:
    """Compare the physical arena edge (max over raw frames, so flies vanish) with the
    calibration's arena circle; warn if they disagree (arena/camera moved, wrong ROI, stale calibration)."""
    import json

    from flyclopszero.calibration.legacy_method import detect_arena_edge

    try:
        # The IR backlight shows the edge of the sprayed coating -> compare with that circle.
        res = detect_arena_edge(img, guess_center=np.asarray(cal.mask_center_px), polarity=+1, r_expect=cal.mask_radius_px, window_px=40.0)
        if res is None:
            log.warning("arena check: edge not found")
            return
        c, r, pts = res
        off_mm = float(np.hypot(*(c - cal.mask_center_px)) * cal.mm_per_px)
        dr_mm = float((r - cal.mask_radius_px) * cal.mm_per_px)
        msg = {"detected_center_px": np.round(c, 1).tolist(), "detected_radius_px": round(float(r), 1), "center_offset_mm": round(off_mm, 2), "radius_diff_mm": round(dr_mm, 2), "edge_points": int(len(pts))}
        stream.send("events", {"t_ns": now_ns(), "source": NAME, "event": "arena_check", "data": json.dumps(msg)})
        level = log.warning if off_mm > 1.0 or abs(dr_mm) > 1.0 else log.info
        level("arena check vs calibration: %s", msg)
        if off_mm > 1.0:
            ctx.set_status(NAME, f"WARNING arena centre off by {off_mm:.1f} mm vs calibration - recalibrate")
    except Exception:
        log.exception("arena check failed")


def main(ctx: ProcessContext) -> None:
    """Run the tracker stage: newest camera frame -> fly estimates in px and arena mm.

    Takes the latest ring frame (skipping is counted), publishes one estimates message per
    frame on the ``estimates`` channel, logs ``tracking`` / ``tracker_frames`` rows and
    ``track_reacquired`` / ``tracking_initialized`` events, and optionally a JPEG debug
    image every ``debug_every`` frames. After ``arena_check_frames`` frames it compares the
    arena edge with the calibration once (``arena_check`` event). Exits when ``ctx.stop``
    is set or the camera closes its stream.
    """
    log = init_stage(ctx, NAME)
    import zmq

    cfg = ctx.config
    tcfg = dict(cfg.get("tracker", {}))
    tcfg["n_targets"] = int(cfg["experiment"].get("n_targets", tcfg.get("n_targets", 1)))
    params = TrackerParams.from_config(tcfg)
    cal = load_run_calibration(cfg)
    ring = FrameRing(ctx.rings["camera"])
    shape = ring.spec.shape
    mask_margin = float(tcfg.get("arena_mask_margin_mm", 2.0)) * cal.px_per_mm
    tracker = FlyTracker(
        params,
        shape,
        arena_center_px=cal.arena_center_px if tcfg.get("mask_arena", True) else None,
        arena_radius_px=cal.arena_radius_px + mask_margin,
    )
    log.info("tracker params: %s", params)

    zctx = zmq.Context()
    pub = LatestPublisher(zctx, ctx.addresses["estimates"])
    stream = StreamSender(zctx, ctx.addresses["log"])
    debug_every = int(tcfg.get("debug_every", 0))
    debug_size = int(tcfg.get("debug_size", 1024))  # live-view image, longest side (0 = full res)
    debug_pub = LatestPublisher(zctx, ctx.addresses["debug"]) if debug_every else None
    reader = LatestReader(ring)
    stats = StageStats(log, NAME)
    mm = cal.mm_per_px
    cx, cy = cal.arena_center_px
    ctx.set_ready(NAME)
    initialized_logged = False
    arena_checked = not bool(tcfg.get("arena_check", True))
    arena_check_frames = int(tcfg.get("arena_check_frames", 300))
    check_img = None
    try:
        while not ctx.stop.is_set():
            frame, meta = reader.next(timeout=0.5)
            ctx.beat(NAME)
            if frame is None:
                if ring.stream_closed:
                    break
                continue
            t0 = time.perf_counter()
            t_s = (meta.t_cam_ns if meta.t_cam_ns >= 0 else meta.t_host_ns) / 1e9
            want_debug = bool(debug_every) and tracker.frame_count % debug_every == 0
            ests, dbg = tracker.process(frame, t_s, return_debug=want_debug, debug_size=debug_size)
            t_track = now_ns()
            flies = []
            for e in ests:
                e["x_mm"] = (e["x_px"] - cx) * mm
                e["y_mm"] = (e["y_px"] - cy) * mm
                e["future_x_mm"] = (e["future_x_px"] - cx) * mm
                e["future_y_mm"] = (e["future_y_px"] - cy) * mm
                for k in ("velocity", "velocity_smooth"):
                    e[k + "_mm_s"] = e[k] * mm
                flies.append(e)
            msg = {
                "frame_id": meta.frame_id,
                "ring_index": meta.index,
                "t_cam_ns": meta.t_cam_ns,
                "t_host_ns": meta.t_host_ns,
                "t_track_ns": t_track,
                "initialized": tracker.initialized,
                "n_detected": tracker.n_detected,
                "flies": flies,
            }
            pub.send(msg)
            if not arena_checked:
                if tracker.frame_count % 10 == 0:  # running max of raw frames removes walking flies
                    check_img = frame.copy() if check_img is None else np.maximum(check_img, frame, out=check_img)
                if tracker.frame_count >= arena_check_frames and check_img is not None:
                    arena_checked = True
                    _check_arena(check_img, cal, log, stream, ctx)
            if tracker.reacq_events:  # re-acquired tracks: auditable (possible identity swaps)
                for ev in tracker.reacq_events:
                    stream.send("events", {"t_ns": t_track, "source": NAME, "event": "track_reacquired",
                                           "data": json.dumps({"frame_id": meta.frame_id, **ev})})
                tracker.reacq_events.clear()
            if tracker.initialized and not initialized_logged:
                log.info("tracking initialized at frame %d", meta.frame_id)
                stream.send("events", {"t_ns": t_track, "source": NAME, "event": "tracking_initialized", "data": str(meta.frame_id)})
                initialized_logged = True
            stream.send(
                "tracker_frames",
                {
                    "frame_id": meta.frame_id,
                    "t_cam_ns": meta.t_cam_ns,
                    "t_host_ns": meta.t_host_ns,
                    "t_track_ns": t_track,
                    "n_detected": tracker.n_detected,
                    "initialized": tracker.initialized,
                    "used_split": tracker.used_split,
                    "skipped_total": reader.skipped,
                },
            )
            for e in flies:
                row = {"frame_id": meta.frame_id}
                row.update({k: v for k, v in e.items()})
                stream.send("tracking", row)
            if dbg is not None and debug_pub is not None:
                ok, jpg = cv2.imencode(".jpg", dbg, [cv2.IMWRITE_JPEG_QUALITY, 70])
                if ok:
                    debug_pub.send({"frame_id": meta.frame_id, "jpeg": jpg.tobytes()})
            stats.add((time.perf_counter() - t0) * 1e3)
            if stats.limiter.ok():
                lat = (t_track - meta.t_host_ns) / 1e6
                ctx.set_status(NAME, f"det {tracker.n_detected}/{params.n_targets} init={tracker.initialized} skipped={reader.skipped}")
                stats.maybe_log(force=True, detected=tracker.n_detected, init=tracker.initialized, skipped=reader.skipped, ring_to_track_ms=f"{lat:.2f}")
    except Exception:
        log.exception("tracker stage failed")
        ctx.stop.set()
        raise
    finally:
        log.info("tracker exit: frames=%d skipped=%d", tracker.frame_count, reader.skipped)
        pub.close()
        if debug_pub:
            debug_pub.close()
        stream.close()
        ring.close()
        zctx.term()
