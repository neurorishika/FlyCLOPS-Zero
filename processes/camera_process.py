"""Camera stage: grab every frame into the shared camera ring."""

from __future__ import annotations

import json
import os
import time

from flyclopszero.camera.base import make_camera
from flyclopszero.core.bus import StreamSender
from flyclopszero.core.runtime import ProcessContext, StageStats, init_stage, now_ns
from flyclopszero.core.shm import FrameRing

NAME = "camera"


def main(ctx: ProcessContext) -> None:
    """Run the camera stage: open the camera, wait for every other stage, then grab into the ring.

    Each frame is written to ``ctx.rings["camera"]`` with its ``frame_id``, camera and host
    timestamps; every BlockID gap becomes an ``upstream_gap`` event. Writes
    ``logs/camera_info.json`` and (when the camera supports it) ``logs/camera_clock.json``
    from clock syncs at start and end. Always closes the ring's stream on exit so readers
    finish; an exception sets ``ctx.stop`` and is re-raised (the run fails).
    """
    log = init_stage(ctx, NAME)
    import zmq

    zctx = zmq.Context()
    stream = StreamSender(zctx, ctx.addresses["log"])
    ring = FrameRing(ctx.rings["camera"])
    cam = make_camera(ctx.config["camera"])
    stats = StageStats(log, NAME)
    n = 0
    clock: dict = {}
    try:
        cam.open()
        with open(os.path.join(ctx.log_dir, "camera_info.json"), "w") as f:
            json.dump(cam.info(), f, indent=2, default=str)
        ctx.set_ready(NAME)
        if not ctx.wait_all_ready(timeout=120, exclude=(NAME,)):
            log.error("not all stages became ready; aborting")
            ctx.stop.set()
            return
        log.info("all stages ready; streaming")
        clock = {"start": cam.clock_sync() if hasattr(cam, "clock_sync") else None}
        if clock["start"]:
            log.info("camera clock sync: %s", clock["start"])
        last_id = None
        last_t_cam = -1
        n_gap_events = 0
        gaps = 0
        while not ctx.stop.is_set():
            try:
                g = cam.grab(timeout_s=1.0)
            except StopIteration:
                log.info("camera source exhausted")
                ctx.stop.set()
                break
            ctx.beat(NAME)
            if g is None:
                log.warning("grab timeout")
                continue
            t0 = time.perf_counter()
            t_host = now_ns()
            idx = ring.write(g.frame, g.frame_id, g.t_cam_ns, t_host)
            cam.release()
            if last_id is not None and g.frame_id > last_id + 1:
                missed = g.frame_id - last_id - 1
                gaps += missed
                dt_ms = (g.t_cam_ns - last_t_cam) / 1e6 if g.t_cam_ns >= 0 and last_t_cam >= 0 else float("nan")
                n_gap_events += 1
                if n_gap_events <= 20 or n_gap_events % 100 == 0:  # every gap is an event row; the log is rate-limited
                    log.warning("upstream gap #%d: %d frames missing before frame %d (%.1f ms)", n_gap_events, missed, g.frame_id, dt_ms)
                stream.send("events", {"t_ns": t_host, "source": NAME, "event": "upstream_gap",
                                       "data": json.dumps({"after": last_id, "before": g.frame_id, "missing": missed, "dt_ms": round(dt_ms, 2)})})
            last_id = g.frame_id
            last_t_cam = g.t_cam_ns
            n += 1
            stats.add((time.perf_counter() - t0) * 1e3)
            if stats.limiter.ok():
                ctx.set_status(NAME, f"{n} frames, upstream gaps {gaps}")
                log.info("[camera] frames=%d ring_index=%d upstream_gaps=%d", n, idx, gaps)
        stream.send("events", {"t_ns": now_ns(), "source": NAME, "event": "camera_stopped", "data": f"frames={n} gaps={gaps}"})
    except Exception:
        log.exception("camera stage failed")
        ctx.stop.set()
        raise
    finally:
        ring.close_stream()
        try:  # second sync at the end: clock drift over the run (for capture->host latency)
            if hasattr(cam, "clock_sync") and clock.get("start"):
                clock["end"] = cam.clock_sync()
                with open(os.path.join(ctx.log_dir, "camera_clock.json"), "w") as f:
                    json.dump(clock, f, indent=2)
                log.info("camera clock sync (end): %s", clock["end"])
        except Exception:
            log.exception("camera clock sync failed")
        try:
            cam.close()
        except Exception:
            log.exception("camera close failed")
        log.info("camera stage exit after %d frames", n)
        ring.close()
        stream.close()
        zctx.term()
