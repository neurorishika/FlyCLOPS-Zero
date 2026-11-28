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
    log = init_stage(ctx, NAME)
    import zmq

    zctx = zmq.Context()
    stream = StreamSender(zctx, ctx.addresses["log"])
    ring = FrameRing(ctx.rings["camera"])
    cam = make_camera(ctx.config["camera"])
    stats = StageStats(log, NAME)
    n = 0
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
        last_id = None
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
                gaps += g.frame_id - last_id - 1
            last_id = g.frame_id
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
        try:
            cam.close()
        except Exception:
            log.exception("camera close failed")
        log.info("camera stage exit after %d frames", n)
        ring.close()
        stream.close()
        zctx.term()
