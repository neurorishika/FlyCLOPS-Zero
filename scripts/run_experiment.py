"""Run a FlyCLOPS-Zero experiment.

    python scripts/run_experiment.py <experiment_name> [options]

Starts one process per stage (camera, tracker, experiment, renderer, recorders,
logger), supervises them (heartbeats, unexpected exits), and shuts down in order on
completion, Ctrl+C or failure so that data.h5 and the videos are always valid.
Writes ``data/<timestamp>_<experiment>/`` and prints a latency/drop summary.
"""

from __future__ import annotations

import argparse
import datetime
import json
import multiprocessing as mp
import os
import platform
import shutil
import signal
import subprocess
import sys
import time

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, os.path.join(PROJECT_ROOT, "src"))

from flyclopszero.calibration.model import load_calibration  # noqa: E402
from flyclopszero.core.runtime import ProcessContext  # noqa: E402
from flyclopszero.core.shm import FrameRing, RingSpec  # noqa: E402
from flyclopszero.utils.config_loader import load_config, set_dotted  # noqa: E402


def _git_info() -> dict:
    def run(*a):
        try:
            return subprocess.check_output(["git", *a], cwd=PROJECT_ROOT, stderr=subprocess.DEVNULL).decode().strip()
        except Exception:
            return None

    return {"commit": run("rev-parse", "HEAD"), "branch": run("rev-parse", "--abbrev-ref", "HEAD"), "dirty": bool(run("status", "--porcelain"))}


def setup_hardware(cfg: dict, session: dict) -> dict:
    """IR backlight on (verified) and LED panel image; skipped for simulated cameras."""
    hw = {"ir": None, "led": None}
    hcfg = cfg.get("hardware", {})
    simulated = cfg["camera"].get("type", "basler") != "basler"
    info = session.setdefault("hardware", {})
    ir = hcfg.get("ir_backlight", {})
    if ir.get("enabled") and not simulated:
        from flyclopszero.io.power import KasaPlug

        plug = KasaPlug(ir["host"])
        try:
            ok = plug.set(True)
            info["ir_backlight"] = "on" if ok else "FAILED to switch on"
            print(f"IR backlight ({ir['host']}): {'on' if ok else 'FAILED to switch on'}")
            hw["ir"] = (plug, ir.get("off_at_end", True))
            if not ok and ir.get("required", True):
                raise RuntimeError("IR backlight did not switch on")
        except Exception as e:
            info["ir_backlight"] = f"error: {e}"
            if ir.get("required", True):
                raise RuntimeError(f"IR backlight unavailable ({e}); set hardware.ir_backlight.required=false to run anyway") from e
            print(f"warning: IR backlight unavailable: {e}")
    led = hcfg.get("led_panel", {})
    if led.get("enabled") and not simulated:
        from flyclopszero.io.led import LEDPanel

        panel = LEDPanel(led.get("host", "flyprojection-server"), int(led.get("port", 65432)), int(led.get("rows", 64)), int(led.get("cols", 8)))
        if panel.connect():
            panel.fill(led.get("color", [0, 0, 0]))
            hw["led"] = panel
            info["led_panel"] = f"connected, color {led.get('color', [0, 0, 0])}"
        else:
            info["led_panel"] = "unavailable"
            print("warning: LED panel client unavailable (continuing, as legacy did)")
    return hw


def teardown_hardware(hw: dict) -> None:
    if hw.get("led") is not None:
        try:
            hw["led"].close()
        except Exception:
            pass
    if hw.get("ir") is not None:
        plug, off = hw["ir"]
        if off:
            try:
                print(f"IR backlight off: {'ok' if plug.set(False) else 'FAILED'}")
            except Exception as e:
                print(f"warning: could not switch IR backlight off: {e}")


def build_stages(cfg: dict):
    from processes import (
        camera_process,
        experiment_process,
        logger_process,
        recorder_process,
        renderer_process,
        tracker_process,
    )

    stages = {
        "logger": logger_process.main,
        "camera": camera_process.main,
        "tracker": tracker_process.main,
        "experiment": experiment_process.main,
        "renderer": renderer_process.main,
    }
    rec = cfg.get("recording", {})
    if rec.get("camera", {}).get("enabled", True):
        stages["recorder_camera"] = recorder_process.main_camera
    if rec.get("stimulus", {}).get("enabled", True):
        stages["recorder_stimulus"] = recorder_process.main_stimulus
    return stages


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("experiment", help="directory name under experiments/")
    ap.add_argument("--set", action="append", default=[], metavar="KEY=VALUE", help="override config, e.g. --set experiment.n_targets=3")
    ap.add_argument("--camera", choices=["basler", "synthetic", "replay"], help="override camera.type")
    ap.add_argument("--replay", metavar="VIDEO", help="replay a recorded video as the camera")
    ap.add_argument("--preview", action="store_true", help="render in a small window on the operator screen instead of the projector")
    ap.add_argument("--headless", action="store_true", help="render offscreen (no window)")
    ap.add_argument("--no-record", action="store_true", help="disable video recording")
    ap.add_argument("--duration", type=float, help="hard cap on experiment duration (s)")
    ap.add_argument("--fit-duration", type=float, help="testing: compress the whole schedule into this many seconds")
    ap.add_argument("--name", default="", help="suffix for the session directory (e.g. genotype / condition)")
    ap.add_argument("--n-targets", type=int, help="number of flies (0 = empty-arena control)")
    ap.add_argument("--prompt", action="store_true", help="ask for name / number of flies and confirm before starting (legacy Qt prompts)")
    ap.add_argument("--data-dir", default=None, help="where sessions are written (default: config data_dir or ./data)")
    args = ap.parse_args()

    os.chdir(PROJECT_ROOT)
    exp_dir = os.path.join(PROJECT_ROOT, "experiments", args.experiment)
    if not os.path.isdir(exp_dir):
        print(f"error: experiment directory {exp_dir} not found")
        return 2
    cfg = load_config(args.experiment)
    # An experiment directory may contain only config.yaml and reuse another
    # experiment's code via ``experiment.base: <dir>``.
    code_dir = exp_dir
    if not os.path.isfile(os.path.join(exp_dir, "experiment.py")):
        base = cfg["experiment"].get("base")
        if not base:
            print(f"error: {exp_dir} has no experiment.py and no experiment.base")
            return 2
        code_dir = os.path.join(PROJECT_ROOT, "experiments", base)
    if args.camera:
        cfg["camera"]["type"] = args.camera
    if args.replay:
        cfg["camera"]["type"] = "replay"
        cfg["camera"]["path"] = os.path.abspath(args.replay)
    if args.preview:
        cfg.setdefault("display", {})["preview"] = True
    if args.headless:
        cfg.setdefault("display", {})["headless"] = True
    if args.no_record:
        cfg.setdefault("recording", {}).setdefault("camera", {})["enabled"] = False
        cfg["recording"].setdefault("stimulus", {})["enabled"] = False
    if args.duration is not None:
        cfg["experiment"]["max_duration_s"] = args.duration
    if args.fit_duration is not None:
        cfg["experiment"]["fit_duration_s"] = args.fit_duration
    if args.prompt:
        args.name = input(f"Experiment name [{args.name or args.experiment}]: ").strip() or args.name
        nt = input(f"Number of flies [{cfg['experiment'].get('n_targets', 1)}]: ").strip()
        if nt:
            args.n_targets = int(nt)
    if args.n_targets is not None:
        cfg["experiment"]["n_targets"] = args.n_targets
    for kv in args.set:
        k, v = kv.split("=", 1)
        set_dotted(cfg, k, v)
    cfg["_experiment_dir"] = code_dir

    if args.prompt:
        dur = cfg["experiment"].get("max_duration_s")
        print(f"About to run '{args.experiment}' with {cfg['experiment'].get('n_targets')} flies" + (f", capped at {dur}s" if dur else ""))
        if input("Start experiment? [Y/n] ").strip().lower().startswith("n"):
            return 0

    # ---- calibration sanity
    cal = load_calibration(cfg["rig"]["calibration"], method=cfg["rig"].get("calibration_method"))
    if cfg["camera"].get("type", "basler") == "basler":
        cal.check_camera_roi(cfg["camera"])

    # ---- session directory
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    sess_name = f"{stamp}_{args.experiment}" + (f"_{args.name}" if args.name else "")
    data_dir = args.data_dir or cfg.get("data_dir", "data")
    session_dir = os.path.abspath(os.path.join(data_dir, sess_name))
    os.makedirs(os.path.join(session_dir, "logs"), exist_ok=True)
    shutil.copytree(exp_dir, os.path.join(session_dir, "experiment_source"), ignore=shutil.ignore_patterns("__pycache__"))
    if code_dir != exp_dir:
        shutil.copy(os.path.join(code_dir, "experiment.py"), os.path.join(session_dir, "experiment_source", "experiment.py"))

    # ---- shared memory rings
    cam_cfg = cfg["camera"]
    cam_shape = (int(cam_cfg.get("height", 2048)), int(cam_cfg.get("width", 2048)))
    tag = f"fcz_{os.getpid()}"
    rings = {"camera": RingSpec(f"{tag}_cam", cam_shape, "uint8", int(cam_cfg.get("ring_slots", 128)))}
    thumb = cfg.get("display", {}).get("thumb_size", [512, 512])
    if cfg.get("recording", {}).get("stimulus", {}).get("enabled", True):
        rings["stimulus"] = RingSpec(f"{tag}_stim", (int(thumb[1]), int(thumb[0]), 3), "uint8", 120)
    owners = {k: FrameRing(s, create=True) for k, s in rings.items()}

    # nominal fps for video containers (true timing is in data.h5)
    cam_fps = float(cam_cfg.get("fps") or cam_cfg.get("nominal_fps", 100))
    cfg["_measured_fps"] = {"camera": cam_fps, "stimulus": float(cfg.get("display", {}).get("refresh_hz", 59.81))}

    session = {
        "experiment": args.experiment,
        "session_dir": session_dir,
        "started": datetime.datetime.now().isoformat(),
        "wall_ns_at_monotonic0": time.time_ns() - time.monotonic_ns(),
        "host": platform.node(),
        "python": sys.version,
        "git": _git_info(),
        "calibration": cal.summary(),
        "argv": sys.argv,
        "config": cfg,
    }
    with open(os.path.join(session_dir, "session.json"), "w") as f:
        json.dump(session, f, indent=2, default=str)

    try:
        hw = setup_hardware(cfg, session)
    except Exception as e:
        print(f"error: hardware setup failed: {e}")
        for r in owners.values():
            r.close()
        return 1
    with open(os.path.join(session_dir, "session.json"), "w") as f:
        json.dump(session, f, indent=2, default=str)

    stages = build_stages(cfg)
    names = list(stages)
    mpc = mp.get_context("spawn")
    sock = f"/tmp/fcz_{os.getpid()}"
    ctx = ProcessContext(
        session_dir=session_dir,
        config=cfg,
        stage_names=names,
        stop=mpc.Event(),
        ready={n: mpc.Event() for n in names},
        heartbeat=mpc.Array("d", len(names), lock=False),
        addresses={
            "estimates": f"ipc://{sock}_estimates",
            "scene": f"ipc://{sock}_scene",
            "log": f"ipc://{sock}_log",
            "debug": f"ipc://{sock}_debug",
        },
        rings=rings,
        logger_stop=mpc.Event(),
        status={n: mpc.Array("c", 160, lock=False) for n in names},
    )
    with open(os.path.join(session_dir, "logs", "addresses.json"), "w") as f:
        json.dump(ctx.addresses, f)

    print(f"FlyCLOPS-Zero | experiment {args.experiment} | session {session_dir}")
    print(f"calibration {cal.source} ({cal.method}, {cal.mm_per_px:.5f} mm/px) | camera {cam_cfg.get('type')}")

    procs = {}
    interrupted = {"n": 0}

    def on_sigint(*_):
        interrupted["n"] += 1
        if interrupted["n"] == 1:
            print("\nCtrl+C: stopping (data is being finalised; press again to force)")
            ctx.stop.set()
        else:
            print("\nforcing exit")
            for p in procs.values():
                if p.is_alive():
                    p.kill()

    signal.signal(signal.SIGINT, on_sigint)
    exit_code = 0
    try:
        # logger first so no early rows are lost
        for n in names:
            p = mpc.Process(target=stages[n], args=(ctx,), name=n, daemon=False)
            p.start()
            procs[n] = p
            if n == "logger":
                ctx.ready["logger"].wait(10)

        last_print = 0.0
        while not ctx.stop.is_set():
            time.sleep(0.2)
            now = time.monotonic()
            for i, n in enumerate(names):
                if ctx.stop.is_set():  # normal completion raced with this check
                    break
                p = procs[n]
                if not p.is_alive():
                    print(f"\n!! stage {n} exited unexpectedly (code {p.exitcode}); see {session_dir}/logs/{n}.log")
                    exit_code = 1
                    ctx.stop.set()
                    break
                hb = ctx.heartbeat[i]
                if ctx.ready[n].is_set() and hb > 0 and now - hb > 10:
                    print(f"\n!! stage {n} stopped responding ({now - hb:.0f}s); stopping")
                    exit_code = 1
                    ctx.stop.set()
                    break
            if now - last_print > 2.0:
                last_print = now
                line = " | ".join(f"{n}: {ctx.get_status(n)}" for n in ("experiment", "tracker", "renderer", "recorder_camera") if n in procs and ctx.get_status(n))
                print("\r" + line[:240].ljust(240), end="", flush=True)
    finally:
        stopped_by = [n for n in names if not procs.get(n) or procs[n].exitcode not in (None, 0)] if procs else []
        ctx.stop.set()
        print("\nshutting down...")
        for n in stopped_by:
            if n in procs:
                exit_code = 1
                print(f"!! stage {n} failed (exit code {procs[n].exitcode}); see {session_dir}/logs/{n}.log")
        order = ["camera", "experiment", "tracker", "renderer", "recorder_stimulus", "recorder_camera"]
        timeouts = {"recorder_camera": 300, "recorder_stimulus": 120}
        for n in order:
            p = procs.get(n)
            if p is None:
                continue
            p.join(timeouts.get(n, 15))
            if p.is_alive():
                print(f"  {n} did not exit; terminating")
                p.terminate()
                p.join(5)
            print(f"  {n} exited ({p.exitcode})")
        ctx.logger_stop.set()
        if "logger" in procs:
            procs["logger"].join(60)
            print(f"  logger exited ({procs['logger'].exitcode})")
        teardown_hardware(hw)
        for r in owners.values():
            r.close()
        for a in ctx.addresses.values():
            path = a.replace("ipc://", "")
            if os.path.exists(path):
                os.unlink(path)

    try:
        from flyclopszero.analysis.summary import summarize_session

        summary = summarize_session(session_dir)
        print(summary["text"])
    except Exception as e:  # never lose the session because the summary failed
        print(f"(summary failed: {e})")
    post = cfg.get("postprocess", {})
    if post.get("legacy_export", True):
        try:
            from flyclopszero.analysis.export_legacy import export_legacy

            print(f"legacy-format data: {export_legacy(session_dir)}")
        except Exception as e:
            print(f"(legacy export skipped: {e})")
    if post.get("overlay_speedup") and os.path.exists(os.path.join(session_dir, "camera.mp4")):
        try:
            from flyclopszero.analysis.overlay import make_overlay

            print(f"overlay video: {make_overlay(session_dir, speedup=int(post['overlay_speedup']), size=int(post.get('overlay_size', 1024)))}")
        except Exception as e:
            print(f"(overlay skipped: {e})")
    print(f"session saved to {session_dir}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
