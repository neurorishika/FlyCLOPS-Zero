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
import numpy as np

from flyclopszero.core.bus import StreamSender
from flyclopszero.core.runtime import ProcessContext, StageStats, init_stage, now_ns
from flyclopszero.core.shm import FrameRing, SequentialReader

# After stop, a producer that writes nothing for this long is taken as gone (killed / stalled:
# it will never close its stream). Pending frames read immediately, so the backlog still drains.
# Without this a recorder whose camera died waited for the supervisor's 300 s join, and after a
# dead supervisor it ran forever (fault matrix, camera:stop).
DRAIN_IDLE_S = 3.0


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
    if rcfg.get("fragmented", True) and out_path.endswith(".mp4"):
        # Fragmented mp4: if ffmpeg or the machine dies, everything up to the last fragment
        # stays playable (a plain mp4 without its moov atom is unreadable). Keyframe (and so
        # fragment) every ~1 s bounds that loss; a clean close reads exactly like a plain mp4.
        cmd += ["-g", str(int(rcfg.get("gop", max(1, round(fps))))), "-movflags", "+frag_keyframe+empty_moov+default_base_moof"]
    cmd += ["-pix_fmt", rcfg.get("out_pix_fmt", "yuv420p"), out_path]
    return cmd


def run(ctx: ProcessContext, name: str) -> None:
    """Record every frame of ring ``name`` to ``<session>/<name>.mp4`` via ffmpeg.

    ffmpeg starts on the first frame. Each verified frame copy is piped to it and logged as a
    ``video_<name>`` row; frames overwritten before or during the copy are counted in
    ``lost``, never written. After ``ctx.stop`` the backlog is drained until the producer
    closes its stream or is idle for ``DRAIN_IDLE_S``; ffmpeg then gets up to 120 s to finish.
    """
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
        """Start ffmpeg for this stream at the configured, device-reported or measured fps."""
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
    torn = 0
    buf = None
    stage = f"recorder_{name}"
    ctx.set_ready(stage)
    t_last_frame = time.monotonic()
    try:
        while True:
            if ctx.stop.is_set() and reader.backlog() <= 0:
                if ring.stream_closed:
                    break
                if time.monotonic() - t_last_frame > DRAIN_IDLE_S:
                    log.warning("producer wrote nothing for %.0f s after stop and never closed its stream; finishing", DRAIN_IDLE_S)
                    break
            view, meta = reader.next_view(timeout=0.2)
            ctx.beat(stage)
            if view is None:
                continue
            t_last_frame = time.monotonic()
            tic = time.perf_counter()
            if proc is None:
                proc = start_ffmpeg()
            # Copy out of the ring, then check the slot was not overwritten meanwhile (seqlock):
            # only a verified copy goes to ffmpeg. Piping the view itself let the producer lap
            # the slot mid-write and put torn pixels into the video.
            if scale == 1.0:
                if buf is None:
                    buf = np.empty_like(view)
                np.copyto(buf, view)
                frame = buf
            else:
                frame = cv2.resize(view, (ow, oh), interpolation=cv2.INTER_AREA)
            if not reader.commit(meta):
                torn += 1
                if torn <= 5 or torn % 100 == 0:
                    log.warning("frame %d overwritten while copying; not written (torn=%d)", meta.frame_id, torn)
                continue
            try:
                proc.stdin.write(memoryview(frame).cast("B"))
            except BrokenPipeError:
                log.error("ffmpeg exited unexpectedly (see ffmpeg_%s.log)", name)
                ctx.stop.set()
                break
            stream.send(
                f"video_{name}",
                {
                    "video_index": written,
                    "ring_index": meta.index,
                    "frame_id": meta.frame_id,
                    "t_cam_ns": meta.t_cam_ns,
                    "t_host_ns": meta.t_host_ns,
                    "torn": False,  # torn frames are no longer written (counted in recording_done)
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
            t_end = time.monotonic() + 120
            while rc is None and time.monotonic() < t_end:  # keep beating: flushing is not a stall
                try:
                    rc = proc.wait(timeout=0.5)
                except subprocess.TimeoutExpired:
                    ctx.beat(stage)
            if rc is None:
                log.error("ffmpeg did not finish in 120 s; killing")
                proc.kill()
        errlog.close()
        stream.send("events", {"t_ns": now_ns(), "source": stage, "event": "recording_done", "data": f"written={written} lost={reader.lost} (of which torn={torn}) rc={rc}"})
        log.info("recorder %s done: written=%d lost=%d torn=%d ffmpeg rc=%s", name, written, reader.lost, torn, rc)
        stream.close()
        ring.close()
        zctx.term()


def main_camera(ctx: ProcessContext) -> None:
    """Stage entry point: record the camera ring to ``camera.mp4``."""
    run(ctx, "camera")


def main_stimulus(ctx: ProcessContext) -> None:
    """Stage entry point: record the renderer's stimulus thumbnails to ``stimulus.mp4``."""
    run(ctx, "stimulus")
