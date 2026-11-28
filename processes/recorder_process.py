"""Recorder stage: every frame of a shared ring -> ffmpeg (NVENC) -> mp4.

Consumes the ring sequentially; never blocks the producer. If encoding falls behind
by more than the ring depth, frames are lost and *counted* (``lost``), never
silently. Each written frame gets a row in ``data.h5:/video_<name>`` mapping the
video frame index to the producer frame id and timestamps, so video <-> data
alignment never relies on a nominal frame rate.
"""

from __future__ import annotations

import json
import os
import subprocess
import time

import cv2

from flyclopszero.core.bus import StreamSender
from flyclopszero.core.runtime import ProcessContext, StageStats, init_stage, now_ns
from flyclopszero.core.shm import FrameRing, SequentialReader


def _ffmpeg_cmd(out_path: str, w: int, h: int, pix_fmt: str, fps: float, rcfg: dict):
    codec = rcfg.get("codec", "h264_nvenc")
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "warning", "-y",
        "-f", "rawvideo", "-pix_fmt", pix_fmt, "-s", f"{w}x{h}", "-framerate", f"{fps:.6f}", "-i", "pipe:0",
        "-c:v", codec,
    ]
    if codec.endswith("_nvenc"):
        cmd += ["-preset", rcfg.get("preset", "p4"), "-rc", "constqp", "-qp", str(rcfg.get("qp", 18))]
        if rcfg.get("lossless"):
            cmd = cmd[: cmd.index("-preset")] + ["-tune", "lossless"]
    else:
        cmd += ["-preset", rcfg.get("preset", "veryfast"), "-crf", str(rcfg.get("crf", 18))]
    cmd += ["-pix_fmt", rcfg.get("out_pix_fmt", "yuv420p"), out_path]
    return cmd


def run(ctx: ProcessContext, name: str) -> None:
    log = init_stage(ctx, f"recorder_{name}")
    import zmq

    rcfg = dict(ctx.config.get("recording", {}).get(name, {}))
    ring = FrameRing(ctx.rings[name])
    shape = ring.spec.shape
    scale = float(rcfg.get("scale", 1.0))
    h, w = shape[0], shape[1]
    ow, oh = (int(w / scale) // 2 * 2, int(h / scale) // 2 * 2)
    pix_fmt = "gray" if len(shape) == 2 else "rgb24"
    out_path = os.path.join(ctx.session_dir, f"{name}.mp4")
    errlog = open(os.path.join(ctx.log_dir, f"ffmpeg_{name}.log"), "w")
    proc = None

    def start_ffmpeg():
        # Started on the first frame so the container rate can use the device-reported rate
        # (true per-frame timing is always in data.h5:/video_<name>).
        fps = rcfg.get("fps")
        info_path = os.path.join(ctx.log_dir, "camera_info.json")
        if not fps and name == "camera" and os.path.exists(info_path):
            fps = json.load(open(info_path)).get("fps")
        fps = float(fps or ctx.config.get("_measured_fps", {}).get(name) or 100.0)
        cmd = _ffmpeg_cmd(out_path, ow, oh, pix_fmt, fps, rcfg)
        log.info("ffmpeg: %s", " ".join(cmd))
        return subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=errlog, bufsize=0)

    zctx = zmq.Context()
    stream = StreamSender(zctx, ctx.addresses["log"])
    reader = SequentialReader(ring, start_index=0)
    stats = StageStats(log, f"recorder_{name}")
    written = 0
    stage = f"recorder_{name}"
    ctx.set_ready(stage)
    try:
        while True:
            if ctx.stop.is_set() and ring.stream_closed and reader.backlog() <= 0:
                break
            view, meta = reader.next_view(timeout=0.2)
            ctx.beat(stage)
            if view is None:
                continue
            tic = time.perf_counter()
            if proc is None:
                proc = start_ffmpeg()
            frame = view if scale == 1.0 else cv2.resize(view, (ow, oh), interpolation=cv2.INTER_AREA)
            if scale != 1.0:
                ok = reader.commit(meta)  # resized copy made; release the slot early
            try:
                proc.stdin.write(memoryview(frame).cast("B"))
            except BrokenPipeError:
                log.error("ffmpeg exited unexpectedly (see ffmpeg_%s.log)", name)
                ctx.stop.set()
                break
            if scale == 1.0:
                ok = reader.commit(meta)
            stream.send(
                f"video_{name}",
                {
                    "video_index": written,
                    "ring_index": meta.index,
                    "frame_id": meta.frame_id,
                    "t_cam_ns": meta.t_cam_ns,
                    "t_host_ns": meta.t_host_ns,
                    "torn": not ok,
                },
            )
            written += 1
            stats.add((time.perf_counter() - tic) * 1e3)
            if stats.limiter.ok():
                ctx.set_status(stage, f"written {written} lost {reader.lost} backlog {reader.backlog()}")
                stats.maybe_log(force=True, written=written, lost=reader.lost, backlog=reader.backlog())
    except Exception:
        log.exception("recorder failed")
        ctx.stop.set()
        raise
    finally:
        rc = None
        if proc is not None:
            try:
                proc.stdin.close()
            except Exception:
                pass
            try:
                rc = proc.wait(timeout=120)
            except subprocess.TimeoutExpired:
                log.error("ffmpeg did not finish in 120 s; killing")
                proc.kill()
        errlog.close()
        stream.send("events", {"t_ns": now_ns(), "source": stage, "event": "recording_done", "data": f"written={written} lost={reader.lost} rc={rc}"})
        log.info("recorder %s done: written=%d lost=%d ffmpeg rc=%s", name, written, reader.lost, rc)
        stream.close()
        ring.close()
        zctx.term()


def main_camera(ctx: ProcessContext) -> None:
    run(ctx, "camera")


def main_stimulus(ctx: ProcessContext) -> None:
    run(ctx, "stimulus")
