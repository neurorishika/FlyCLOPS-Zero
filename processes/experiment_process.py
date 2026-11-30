"""Experiment stage: fly estimates -> experiment logic -> scene (arena mm)."""

from __future__ import annotations

import json
import os
import time
from typing import Dict, List

from flyclopszero.core.bus import LatestPublisher, LatestSubscriber, StreamSender
from flyclopszero.core.runtime import ProcessContext, RateLimiter, StageStats, init_stage, now_ns
from flyclopszero.experiments.base import Experiment, ExperimentContext, Fly
from flyclopszero.experiments.registry import load_experiment_class  # noqa: F401  (re-exported)
from flyclopszero.stimulus.scene import Scene

NAME = "experiment"

_FIELD_MAP = {
    "x_mm": "x",
    "y_mm": "y",
    "detected": "detected",
    "frames_missing": "frames_missing",
    "heading": "heading",
    "angle": "angle",
    "angle_smooth": "angle_smooth",
    "velocity_mm_s": "speed",
    "velocity_smooth_mm_s": "speed_smooth",
    "direction": "direction",
    "direction_smooth": "direction_smooth",
    "angular_velocity_smooth": "angular_velocity_smooth",
    "future_x_mm": "future_x",
    "future_y_mm": "future_y",
}


def main(ctx: ProcessContext) -> None:
    """Run the experiment stage: newest fly estimates -> ``Experiment.update`` -> scene.

    Loads the experiment class and calibration, writes ``experiment_setup.json``, and
    starts the experiment clock when tracking initialises (or at once with
    ``start_on: immediate``). Updates on every tracking result and at least every
    ``1 / min_update_hz`` s; publishes the packed scene and logs ``experiment_frames`` and
    ``experiment`` rows. Ends the run (sets ``ctx.stop``) when the schedule completes,
    ``max_duration_s`` passes, tracking misses ``init_timeout_s`` or the experiment raises;
    ``experiment_result.json`` is always written.
    """
    log = init_stage(ctx, NAME)
    import zmq

    cfg = ctx.config
    ecfg = cfg["experiment"]
    zctx = zmq.Context()
    sub = LatestSubscriber(zctx, ctx.addresses["estimates"])
    scene_pub = LatestPublisher(zctx, ctx.addresses["scene"])
    stream = StreamSender(zctx, ctx.addresses["log"])

    def log_event(event: str, /, **data):
        """Send an ``events`` log row from this stage with ``data`` as JSON."""
        stream.send("events", {"t_ns": now_ns(), "source": NAME, "event": event, "data": json.dumps(data, default=str)})

    from flyclopszero.calibration.model import load_run_calibration

    cal = load_run_calibration(cfg)
    ectx = ExperimentContext(
        config=ecfg,
        full_config=cfg,
        arena_radius_mm=cal.arena_radius_mm,
        n_targets=int(ecfg.get("n_targets", 1)),
        seed=int(ecfg.get("seed", int(time.time()))),
        session_dir=ctx.session_dir,
        log_event=log_event,
        metadata=dict(cfg.get("_metadata") or {}),
        order_history=[list(o) for o in (cfg.get("_balance") or {}).get("history", [])],
    )
    cls = load_experiment_class(cfg["_experiment_id"])
    exp: Experiment = cls(ectx)
    exp.setup()
    fit = ecfg.get("fit_duration_s")
    if fit and exp.schedule is not None and exp.schedule.total > 0:
        # Hardware/smoke testing: compress the whole schedule into ``fit`` seconds.
        from flyclopszero.experiments.base import Schedule

        k = float(fit) / exp.schedule.total
        exp.schedule = Schedule([(s.name, s.duration * k, s.params) for s in exp.schedule.segments])
        log.warning("schedule compressed x%.4f to %.1f s (fit_duration_s)", k, exp.schedule.total)
    meta = {"experiment": cfg["_experiment_id"], "class": cls.__name__, "loop": cls.LOOP, "seed": ectx.seed}
    if ectx.chosen_order is not None:
        meta["order"] = ectx.chosen_order
    if exp.schedule is not None:
        meta["schedule"] = exp.schedule.describe()
        meta["duration_s"] = exp.schedule.total
    with open(os.path.join(ctx.session_dir, "experiment_setup.json"), "w") as f:
        json.dump(meta, f, indent=2, default=str)
    log_event("experiment_setup", **meta)
    log.info("loaded %s (seed=%d)", cls.__name__, ectx.seed)

    start_on = ecfg.get("start_on", "tracking")  # "tracking" | "immediate"
    max_duration = ecfg.get("max_duration_s")  # optional hard cap
    # Give up if tracking never initialises (the tracker needs exactly n_targets blobs for
    # min_detection_counts frames): a wrong fly count otherwise waits forever. 0/None = wait.
    init_timeout = float(ecfg.get("init_timeout_s", 300.0) or 0.0)
    fallback_s = 1.0 / float(ecfg.get("min_update_hz", 60))
    flies: Dict[int, Fly] = {}
    last_msg = None
    t0_ns = None
    seq = 0
    stats = StageStats(log, NAME)
    status_lim = RateLimiter(1.0)
    result = {"reason": "stopped", "t_end_s": None, "schedule_total_s": exp.schedule.total if exp.schedule is not None else None}
    t = 0.0
    prog = ctx.progress  # shared [t, n_detected, started] for the supervisor / run console
    ctx.set_ready(NAME)
    wait_since = time.monotonic()
    try:
        while not ctx.stop.is_set():
            msg = sub.poll(timeout_ms=int(fallback_s * 1000))
            ctx.beat(NAME)
            fresh = msg is not None
            if fresh:
                last_msg = msg
            t_now = now_ns()
            tic = time.perf_counter()
            if t0_ns is None:
                tracking_ready = last_msg is not None and last_msg["initialized"]
                if ectx.n_targets == 0:  # legacy: empty-arena controls start once no blobs are seen
                    tracking_ready = tracking_ready and last_msg["n_detected"] == 0
                if start_on == "immediate" or tracking_ready:
                    t0_ns = t_now
                    log.info("experiment clock started")
                    log_event("experiment_started", frame_id=last_msg["frame_id"] if last_msg else -1)
                else:
                    if prog is not None and last_msg is not None:
                        prog[1] = last_msg["n_detected"]
                    scene_pub.send({"seq": seq, "frame_id": -1, "t_logic_ns": t_now, "started": False, "verts": Scene().pack()})
                    seq += 1
                    nd = last_msg["n_detected"] if last_msg else 0
                    waited = time.monotonic() - wait_since
                    if init_timeout > 0 and waited > init_timeout:
                        result["reason"] = "init_timeout"
                        result["error"] = (f"tracking did not initialise in {init_timeout:.0f} s: {nd} of {ectx.n_targets} "
                                           f"flies detected (check the fly count / n_targets and the arena)")
                        log.error(result["error"])
                        log_event("tracking_init_timeout", n_detected=nd, n_targets=ectx.n_targets, waited_s=round(waited, 1))
                        ctx.stop.set()
                        break
                    if status_lim.ok():
                        ctx.set_status(NAME, f"waiting for tracking ({nd}/{ectx.n_targets} detected, {waited:.0f}s)")
                    continue
            t = (t_now - t0_ns) / 1e9
            if prog is not None:
                prog[0] = t
                prog[2] = 1.0
                if fresh:
                    prog[1] = last_msg["n_detected"]
            if fresh:
                for e in last_msg["flies"]:
                    fly = flies.get(e["id"])
                    if fly is None:
                        fly = flies[e["id"]] = Fly(id=e["id"])
                    for src, dst in _FIELD_MAP.items():
                        if src in e:
                            setattr(fly, dst, e[src])
            fly_list: List[Fly] = [flies[k] for k in sorted(flies)]
            scene = exp.update(t, fly_list)
            t_logic = now_ns()
            frame_id = last_msg["frame_id"] if last_msg else -1
            scene_pub.send(
                {
                    "seq": seq,
                    "frame_id": frame_id,
                    "t_cam_ns": last_msg["t_cam_ns"] if last_msg else -1,
                    "t_host_ns": last_msg["t_host_ns"] if last_msg else -1,
                    "t_track_ns": last_msg["t_track_ns"] if last_msg else -1,
                    "t_logic_ns": t_logic,
                    "started": True,
                    "verts": scene.pack(),
                }
            )
            frow = {"seq": seq, "frame_id": frame_id, "fresh": fresh, "t": t, "t_logic_ns": t_logic, "n_vertices": len(scene) * 3,
                    # the tracked frame this update used: fly-state age = t_logic - exposure (camera clock, synced in summary)
                    "t_cam_ns": last_msg["t_cam_ns"] if last_msg else -1, "t_host_ns": last_msg["t_host_ns"] if last_msg else -1}
            frow.update(exp.frame_record(t))
            stream.send("experiment_frames", frow)
            for fly in fly_list:
                row = {"seq": seq, "frame_id": frame_id, "fresh": fresh, "t": t, "id": fly.id}  # fresh=False: fallback tick, same tracking as before
                row.update(exp.fly_record(fly))
                stream.send("experiment", row)
            seq += 1
            stats.add((time.perf_counter() - tic) * 1e3)
            if status_lim.ok():
                st = exp.status(t, fly_list)
                ctx.set_status(NAME, st)
                log.info(st)
            stats.maybe_log(seq=seq)
            if exp.is_finished(t) or (max_duration is not None and t >= float(max_duration)):
                result["reason"] = "schedule_complete" if exp.is_finished(t) else "max_duration"
                log.info("experiment finished at t=%.2fs (%s)", t, result["reason"])
                log_event("experiment_finished", t=t, reason=result["reason"])
                ctx.stop.set()
    except Exception as e:
        result["reason"] = "error"
        result["error"] = repr(e)
        log.exception("experiment stage failed")
        ctx.stop.set()
        raise
    finally:
        # The supervisor reads this to decide whether the run completed (metadata.json).
        result["t_end_s"] = t if t0_ns is not None else None
        result["started"] = t0_ns is not None
        try:
            with open(os.path.join(ctx.session_dir, "experiment_result.json"), "w") as f:
                json.dump(result, f, indent=2)
        except Exception:
            log.exception("could not write experiment_result.json")
        try:
            exp.teardown()
        except Exception:
            log.exception("teardown failed")
        sub.close()
        scene_pub.close()
        stream.close()
        zctx.term()
