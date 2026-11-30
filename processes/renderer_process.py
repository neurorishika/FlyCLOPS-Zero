"""Renderer stage: newest scene -> GPU -> projector, once per display refresh.

Late latching: after a flip returns (vblank), we sleep until ``late_latch_ms`` before
the next predicted vblank, *then* take the newest scene and render it. This shaves up
to one refresh period off the scene->photon latency compared to rendering right after
the flip. Rendering itself takes well under 1 ms on the GPU.

Modes (``display:`` config):
  * default   – frameless window on the projector at ``position``; vsync to ``sync_display``.
  * preview   – small window on the operator screen (development without the projector).
  * headless  – offscreen framebuffer paced by a timer (tests, CI).
"""

from __future__ import annotations

import gc
import json
import os
import time

import numpy as np

from flyclopszero.calibration.model import load_run_calibration
from flyclopszero.core.bus import LatestSubscriber, StreamSender
from flyclopszero.core.runtime import ProcessContext, StageStats, init_stage, now_ns
from flyclopszero.core.shm import FrameRing
from flyclopszero.stimulus.scene import Scene

NAME = "renderer"


def main(ctx: ProcessContext) -> None:
    """Run the renderer stage: draw the newest scene through the calibration once per refresh.

    Logs a ``render`` row per flip and writes a thumbnail to the stimulus ring when there is
    one. A scene older than ``display.stale_scene_ms`` raises ``scene_stale`` (and blanks
    the projector under the ``blank`` policy); ESC on the stimulus window stops the run.
    """
    log = init_stage(ctx, NAME)
    import zmq

    cfg = ctx.config
    dcfg = cfg.get("display", {})
    cal = load_run_calibration(cfg)
    headless = bool(dcfg.get("headless", False))
    preview = bool(dcfg.get("preview", False))
    pw, ph = cal.projector_size

    from flyclopszero.projection.gl_renderer import GLRenderer, configure_nvidia_env, offscreen_projector

    configure_nvidia_env(dcfg.get("sync_display"))
    import moderngl

    pygame = None
    if headless:
        gl = moderngl.create_standalone_context(require=330)
    else:
        os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
        pos = dcfg.get("preview_position", [1400, 100]) if preview else dcfg.get("position", [0, 0])
        os.environ["SDL_VIDEO_WINDOW_POS"] = f"{int(pos[0])},{int(pos[1])}"
        import pygame as _pg

        pygame = _pg
        pygame.display.init()
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
        pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
        pygame.display.gl_set_attribute(pygame.GL_DOUBLEBUFFER, 1)
        flags = pygame.OPENGL | pygame.DOUBLEBUF | pygame.NOFRAME
        display_index = 0
        if dcfg.get("fullscreen", False) and not preview:
            # true fullscreen on the projector output: the compositor unredirects it (direct flips)
            sizes = pygame.display.get_desktop_sizes()
            display_index = next((i for i, sz in enumerate(sizes) if tuple(sz) == (pw, ph)), 0)
            flags = pygame.OPENGL | pygame.DOUBLEBUF | pygame.FULLSCREEN
            log.info("fullscreen on display %d of %s", display_index, sizes)
        pygame.display.set_mode((pw, ph), flags, vsync=1, display=display_index)
        pygame.display.set_caption("FlyCLOPS-Zero stimulus")
        pygame.mouse.set_visible(False)
        gl = moderngl.create_context()
    log.info("GL: %s | %s", gl.info["GL_RENDERER"], gl.info["GL_VERSION"])

    thumb = tuple(dcfg.get("thumb_size", [512, 512]))
    rend = GLRenderer(
        gl,
        cal,
        canvas_scale=float(dcfg.get("canvas_scale", 0.5)),
        msaa=int(dcfg.get("msaa", 4)),
        thumb_size=thumb,
        mask_arena=bool(dcfg.get("mask_arena", True)),
        mask_margin_mm=float(dcfg.get("mask_margin_mm", 0.0)),
        gain=dcfg.get("gain", [1.0, 1.0, 1.0]),
        flatfield=bool(dcfg.get("flatfield", True)),
        dither=bool(dcfg.get("dither", True)),
    )
    if rend.flat_mode == "lut":
        log.info("flat-field correction: on (response table, all drive levels; dither %s)", "on" if dcfg.get("dither", True) else "off")
    elif rend.flat_mode == "powerlaw":
        log.warning("flat-field correction: OLD power-law model - uniform at full drive only, NOT at intermediate levels "
                    "(gradients, gratings, anti-aliased edges). Re-measure uniformity or convert: scripts/convert_flatfield.py")
    elif not dcfg.get("flatfield", True):
        log.warning("flat-field correction: off (display.flatfield: false)")
    else:
        log.warning("flat-field correction: off - the calibration has none (illumination is not uniform)")
    target = offscreen_projector(gl, (pw, ph)) if headless else None

    zctx = zmq.Context()
    sub = LatestSubscriber(zctx, ctx.addresses["scene"])
    stream = StreamSender(zctx, ctx.addresses["log"])
    stim_ring = FrameRing(ctx.rings["stimulus"]) if "stimulus" in ctx.rings else None

    refresh_hz = float(dcfg.get("refresh_hz", 59.81))
    period = 1.0 / refresh_hz
    late_latch = float(dcfg.get("late_latch_ms", 5.0)) / 1000.0
    # glFinish after the swap: returns once the flip has happened, so t_flip is the
    # vblank rather than the moment the swap was queued (and late latch keys off it).
    finish_after_flip = bool(dcfg.get("finish_after_flip", True))
    # Stale-scene watchdog: the experiment publishes >= 60 Hz, so an older scene means it has
    # stalled. Event scene_stale / scene_fresh; policy "freeze" (keep showing, legacy-like) or
    # "blank" (draw nothing until fresh scenes arrive).
    stale_ns = int(float(dcfg.get("stale_scene_ms", 250)) * 1e6)
    stale_policy = str(dcfg.get("stale_scene_policy", "freeze"))
    stale = False
    blank_verts = Scene().pack()
    stats = StageStats(log, NAME)
    scene_meta = {"seq": -1, "frame_id": -1, "t_cam_ns": -1, "t_host_ns": -1, "t_track_ns": -1, "t_logic_ns": -1}
    render_idx = 0
    last_flip = time.monotonic()
    flip_intervals = []
    ctx.set_ready(NAME)
    gc.collect()
    gc.disable()  # a GC pause inside the late-latch window would miss a vblank
    try:
        while not ctx.stop.is_set():
            # ---- late latch: wait until shortly before the predicted next vblank
            if late_latch > 0 and not headless:
                wake = last_flip + period - late_latch
                dt = wake - time.monotonic()
                if 0 < dt < period:
                    if dt > 0.0015:
                        time.sleep(dt - 0.001)  # coarse sleep, then spin for a precise wake-up
                    while time.monotonic() < wake:
                        pass
            elif headless:
                dt = last_flip + period - time.monotonic()
                if dt > 0:
                    time.sleep(dt)
            msg = sub.poll(0)
            if msg is not None:
                rend.set_vertices(Scene.unpack(msg["verts"]))
                scene_meta = msg
                if stale:
                    stale = False
                    log.warning("scene fresh again (seq %d)", msg["seq"])
                    stream.send("events", {"t_ns": now_ns(), "source": NAME, "event": "scene_fresh", "data": str(msg["seq"])})
            elif not stale and scene_meta.get("t_logic_ns", -1) > 0 and now_ns() - scene_meta["t_logic_ns"] > stale_ns:
                stale = True
                age_ms = (now_ns() - scene_meta["t_logic_ns"]) / 1e6
                log.error("scene stale: last scene %.0f ms old (seq %d); policy %s", age_ms, scene_meta["seq"], stale_policy)
                stream.send("events", {"t_ns": now_ns(), "source": NAME, "event": "scene_stale",
                                       "data": json.dumps({"seq": scene_meta["seq"], "age_ms": round(age_ms, 1), "policy": stale_policy})})
                if stale_policy == "blank":
                    rend.set_vertices(Scene.unpack(blank_verts))
            tic = time.perf_counter()
            rend.render_canvas()
            rend.render_projector(target)
            t_submit = now_ns()
            if pygame is not None:
                pygame.display.flip()
                if finish_after_flip:
                    gl.finish()
                for ev in pygame.event.get():
                    if ev.type == pygame.KEYDOWN and ev.key == pygame.K_ESCAPE:
                        log.warning("ESC pressed on stimulus window: stopping")
                        ctx.stop.set()
            else:
                gl.finish()
            t_flip = now_ns()
            now = time.monotonic()
            if render_idx % 30 == 0:
                # automatic GC is off; collect right after a flip (slack time): young objects
                # every 0.5 s, generation 1 every 5 s (cycles that survived gen 0 were never freed)
                gc.collect(1 if render_idx % 300 == 0 else 0)
            flip_intervals.append(now - last_flip)
            last_flip = now
            ctx.beat(NAME)
            stream.send(
                "render",
                {
                    "render_idx": render_idx,
                    "scene_seq": scene_meta["seq"],
                    "frame_id": scene_meta["frame_id"],
                    "t_cam_ns": scene_meta.get("t_cam_ns", -1),
                    "t_host_ns": scene_meta.get("t_host_ns", -1),
                    "t_track_ns": scene_meta.get("t_track_ns", -1),
                    "t_logic_ns": scene_meta.get("t_logic_ns", -1),
                    "t_submit_ns": t_submit,
                    "t_flip_ns": t_flip,
                    "stale": stale,
                },
            )
            if stim_ring is not None:
                img = rend.read_thumbnail()
                # frame_id = render_idx (links to the render table, which has the scene frame_id);
                # t_cam_ns = camera time of the frame the shown scene was computed from.
                stim_ring.write(img, frame_id=render_idx, t_cam_ns=int(scene_meta.get("t_cam_ns", -1)), t_host_ns=t_flip)
            render_idx += 1
            stats.add((time.perf_counter() - tic) * 1e3)
            if stats.limiter.ok():
                fi = np.array(flip_intervals[-300:]) * 1e3
                flip_intervals = flip_intervals[-300:]
                lat = (t_flip - scene_meta["t_host_ns"]) / 1e6 if scene_meta.get("t_host_ns", -1) > 0 else float("nan")
                ctx.set_status(NAME, f"flip {np.median(fi):.2f}ms (max {fi.max():.1f}) frame->flip {lat:.1f}ms")
                stats.maybe_log(force=True, flip_med_ms=f"{np.median(fi):.2f}", flip_max_ms=f"{fi.max():.2f}", frame_to_flip_ms=f"{lat:.1f}")
    except Exception:
        log.exception("renderer stage failed")
        ctx.stop.set()
        raise
    finally:
        if stim_ring is not None:
            stim_ring.close_stream()
            stim_ring.close()
        log.info("renderer exit after %d frames", render_idx)
        sub.close()
        stream.close()
        zctx.term()
        if pygame is not None:
            pygame.quit()
