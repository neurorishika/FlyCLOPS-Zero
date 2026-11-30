"""One experiment run: session folder, stage processes, supervision, shutdown.

Used by ``scripts/run_experiment.py`` both in the terminal (a polling loop) and in the
run console (a Qt timer)::

    run = prepare_run(exp_id, overrides, root, pre=pre)   # session folder + metadata, nothing started
    run.start()                                           # rings, hardware, stage processes
    while run.poll(): ...                                 # supervision; False once stopping
    run.finish()                                          # ordered shutdown, summary, run status
    run.postprocess()                                     # legacy export, overlay video

Stages are separate processes (camera, tracker, experiment, renderer, recorders, logger)
coordinated with multiprocessing Events; shutdown is ordered so data.h5 and the videos
are always valid. The supervisor only reads shared status; it adds no work to any stage.
"""

from __future__ import annotations

import datetime
import json
import multiprocessing as mp
import os
import platform
import shutil
import subprocess
import sys
import time
from typing import Any, Callable, Dict, List, Optional

from ..calibration.model import load_calibration
from ..calibration.store import sha1_of as sha1_file
from ..core.runtime import ProcessContext
from ..core.shm import FrameRing, RingSpec
from ..datasets import schema as S
from ..datasets.store import DataRoot, Dataset, load_meta, new_meta, save_meta
from ..experiments.registry import REPO_ROOT, snapshot
from ..utils.config_loader import load_config, set_dotted

STAGE_ORDER = ["camera", "experiment", "tracker", "renderer", "recorder_stimulus", "recorder_camera"]
JOIN_TIMEOUT = {"recorder_camera": 300, "recorder_stimulus": 120}
# At shutdown a stage still beating (draining, flushing ffmpeg) gets its full JOIN_TIMEOUT; one
# whose heartbeat is this stale is stuck (stopped, deadlocked) and is reaped without waiting it out.
SHUTDOWN_STALL_S = 15.0


CODE_PATHS = ("src", "processes", "experiments", "scripts", "config.yaml")


def git_info(save_dir: Optional[str] = None) -> dict:
    """Commit, branch, dirty flag. With ``save_dir`` and a dirty tree, the exact code that ran
    is kept: ``git diff HEAD`` of the code paths -> ``source_diff.patch``, and untracked code
    files (.py/.yaml/.json, <1 MB) -> ``source_untracked.tar.gz`` (hashes in the result)."""
    def run(*a, strip=True):
        """Run a git command in the repo; its output, or None on error."""
        try:
            out = subprocess.check_output(["git", *a], cwd=REPO_ROOT, stderr=subprocess.DEVNULL).decode(errors="replace")
            return out.strip() if strip else out
        except Exception:
            return None

    info = {"commit": run("rev-parse", "HEAD"), "branch": run("rev-parse", "--abbrev-ref", "HEAD"), "dirty": bool(run("status", "--porcelain"))}
    if save_dir and info["dirty"]:
        import hashlib
        import tarfile

        try:
            diff = run("diff", "HEAD", "--binary", "--", *CODE_PATHS, strip=False) or ""
            if diff:
                with open(os.path.join(save_dir, "source_diff.patch"), "w") as f:
                    f.write(diff)
                info["diff_sha256"] = hashlib.sha256(diff.encode()).hexdigest()
                info["diff_files"] = [x for x in (run("diff", "HEAD", "--name-only", "-z", "--", *CODE_PATHS, strip=False) or "").split("\0") if x]
            untracked = []
            for u in (run("ls-files", "--others", "--exclude-standard", "-z", "--", *CODE_PATHS, strip=False) or "").split("\0"):
                path = os.path.join(REPO_ROOT, u)
                if u.endswith((".py", ".yaml", ".yml", ".json")) and os.path.isfile(path) and os.path.getsize(path) < 1_000_000:
                    untracked.append(u)
            if untracked:
                tar_path = os.path.join(save_dir, "source_untracked.tar.gz")
                with tarfile.open(tar_path, "w:gz") as t:
                    for u in untracked:
                        t.add(os.path.join(REPO_ROOT, u), arcname=u)
                info["untracked"] = untracked
        except Exception as e:  # provenance must never stop a run
            info["provenance_error"] = repr(e)
    return info


def setup_hardware(cfg: dict, session: dict, say: Callable[[str], None] = print) -> dict:
    """IR backlight on (verified) and LED panel image; skipped for simulated cameras."""
    hw = {"ir": None, "led": None}
    hcfg = cfg.get("hardware", {})
    simulated = cfg["camera"].get("type", "basler") != "basler"
    info = session.setdefault("hardware", {})
    ir = hcfg.get("ir_backlight", {})
    if ir.get("enabled") and not simulated:
        from ..io.power import KasaPlug

        plug = KasaPlug(ir["host"])
        try:
            ok = plug.set(True)
            info["ir_backlight"] = "on" if ok else "FAILED to switch on"
            say(f"IR backlight ({ir['host']}): {'on' if ok else 'FAILED to switch on'}")
            hw["ir"] = (plug, ir.get("off_at_end", True))
            if not ok and ir.get("required", True):
                raise RuntimeError("IR backlight did not switch on")
        except Exception as e:
            info["ir_backlight"] = f"error: {e}"
            if ir.get("required", True):
                raise RuntimeError(f"IR backlight unavailable ({e}); set hardware.ir_backlight.required=false to run anyway") from e
            say(f"warning: IR backlight unavailable: {e}")
    led = hcfg.get("led_panel", {})
    if led.get("enabled") and not simulated:
        from ..io.led import LEDPanel

        host = led.get("host", "flyprojection-server")
        panel = LEDPanel(host, int(led.get("port", 65432)), int(led.get("rows", 64)), int(led.get("cols", 8)))
        start = None
        if led.get("autostart", True):  # start LEDClient.py over SSH if it is not running
            from ..io.led import start_remote_client

            def start():
                """Start LEDClient.py on the LED panel host over SSH."""
                say(f"LED panel: client not running; starting LEDClient.py on {host} over ssh")
                return start_remote_client(host, led.get("ssh_user", "flyprojection"), led.get("client_dir", "ws2812b_controller"))
        status = panel.connect_or_start(start)
        if status in ("connected", "started"):
            panel.fill(led.get("color", [0, 0, 0]))
            hw["led"] = panel
            info["led_panel"] = f"{status}, color {led.get('color', [0, 0, 0])}"
            if status == "started":
                say("LED panel: client started and connected")
        else:
            info["led_panel"] = status
            say(f"warning: LED panel {status} (continuing, as legacy did)")
    return hw


def teardown_hardware(hw: dict, say: Callable[[str], None] = print) -> None:
    """Undo :func:`setup_hardware`: close the LED panel connection and switch the IR backlight off
    (only if ``hardware.ir_backlight.off_at_end``). Errors are reported through ``say``, never raised.
    """
    if hw.get("led") is not None:
        try:
            hw["led"].close()
        except Exception:
            pass
    if hw.get("ir") is not None:
        plug, off = hw["ir"]
        if off:
            try:
                say(f"IR backlight off: {'ok' if plug.set(False) else 'FAILED'}")
            except Exception as e:
                say(f"warning: could not switch IR backlight off: {e}")


def build_stages(cfg: dict) -> Dict[str, Callable]:
    """The stage entry points to spawn, by name: logger, camera, tracker, experiment, renderer, then
    ``recorder_camera`` / ``recorder_stimulus`` unless disabled in ``recording``.

    Imports the ``processes`` package from the repo root (added to ``sys.path`` if needed). The
    dict order is the start order (logger first).
    """
    if REPO_ROOT not in sys.path:
        sys.path.insert(0, REPO_ROOT)
    from processes import camera_process, experiment_process, logger_process, recorder_process, renderer_process, tracker_process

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


def apply_overrides(cfg: dict, o: Dict[str, Any]) -> dict:
    """Command-line style overrides: camera, replay, preview, headless, no_record,
    duration, fit_duration, n_targets, set (list of KEY=VALUE)."""
    if o.get("camera"):
        cfg["camera"]["type"] = o["camera"]
    if o.get("replay"):
        cfg["camera"]["type"] = "replay"
        cfg["camera"]["path"] = os.path.abspath(o["replay"])
    if o.get("preview"):
        cfg.setdefault("display", {})["preview"] = True
    if o.get("headless"):
        cfg.setdefault("display", {})["headless"] = True
    if o.get("no_record"):
        cfg.setdefault("recording", {}).setdefault("camera", {})["enabled"] = False
        cfg["recording"].setdefault("stimulus", {})["enabled"] = False
    if o.get("duration") is not None:
        cfg["experiment"]["max_duration_s"] = o["duration"]
    if o.get("fit_duration") is not None:
        cfg["experiment"]["fit_duration_s"] = o["fit_duration"]
    if o.get("n_targets") is not None:
        cfg["experiment"]["n_targets"] = o["n_targets"]
    sets = [kv.split("=", 1) for kv in o.get("set") or []]
    for k, v in sets:  # another calibration: resolve it (and its ROI / exposure) before the other overrides
        if k.strip() == "rig.calibration":
            from ..calibration.store import apply_to_config

            set_dotted(cfg, k, v)
            apply_to_config(cfg)
    for k, v in sets:
        if k.strip() != "rig.calibration":
            set_dotted(cfg, k, v)
    return cfg


def prepare_run(exp_id: str, overrides: Dict[str, Any], root: DataRoot, pre: Optional[Dict[str, Any]] = None, name: str = "",
                say: Callable[[str], None] = print) -> "RunSession":
    """Config, calibration check and session folder (with metadata.json for dataset runs).
    Nothing is started. ``pre`` = pre-run metadata (dataset run) or None (test run)."""
    cfg = apply_overrides(load_config(exp_id, REPO_ROOT), overrides)
    cfg["_experiment_id"] = exp_id
    if cfg["rig"].get("calibration_error"):
        raise RuntimeError(f"calibration: {cfg['rig']['calibration_error']}")
    cal = load_calibration(os.path.join(REPO_ROOT, cfg["rig"]["calibration"]) if not os.path.isabs(cfg["rig"]["calibration"]) else cfg["rig"]["calibration"],
                           method=cfg["rig"].get("calibration_method"))
    if cfg["camera"].get("type", "basler") == "basler":
        cal.check_camera_roi(cfg["camera"])
    cfg["_calibration_sha1"] = cal.sha1  # every stage checks it loaded this exact file
    ds = None
    if pre is not None:
        ds = root.dataset(pre["dataset"])
        if ds.experiment != exp_id:
            raise ValueError(f"dataset {ds.name} is for {ds.experiment}, not {exp_id}")
        pre = dict(pre)
        pre["date"], pre["time"] = S.today(), S.now_time()
        pre["run_number"] = root.next_run_number(pre["date"], pre["rig_id"])
        pre = S.normalise_pre(pre)
        gdir = ds.group_dir(S.group_label(pre))
        while os.path.exists(os.path.join(gdir, pre["run_tag"])):
            pre["run_number"] += 1
            pre = S.normalise_pre(pre)
        pre.pop("_env_from", None)
        if S.group_label(pre) not in ds.groups:
            raise ValueError(f"group {S.group_label(pre)!r} (genotype x manipulation) is not part of dataset {ds.name}; add it first (confirmed by the operator)")
        session_dir = os.path.join(gdir, pre["run_tag"])
        cfg["experiment"]["n_targets"] = pre["n_targets"]
        cell = S.balance_cell(pre, exp_id)
        history = ds.order_history(cell)
        cfg["_metadata"] = pre
        cfg["_balance"] = {"cell": cell, "history": history}
        os.makedirs(os.path.join(session_dir, "logs"))
    else:
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        session_dir = os.path.join(root.unassigned_dir, f"{stamp}_{exp_id.replace('/', '-')}" + (f"_{name}" if name else ""))
        os.makedirs(os.path.join(session_dir, "logs"), exist_ok=True)
    session_dir = os.path.abspath(session_dir)
    # The session keeps its own copy of the calibration (px <-> mm, projection map, flat-field):
    # self-contained whatever later happens to the store. Every stage loads this copy (same sha1).
    cal_copy = os.path.join(session_dir, "calibration.h5")
    shutil.copy2(cal.source, cal_copy)
    if sha1_file(cal_copy) != cal.sha1:
        raise RuntimeError(f"calibration copy in {session_dir} differs from {cal.source}")
    cfg["rig"]["calibration_original"] = cal.source
    cfg["rig"]["calibration"] = cal.source = cal_copy
    manifest = snapshot(exp_id, os.path.join(session_dir, "experiment_source"), REPO_ROOT)
    if ds is not None:
        meta = new_meta(ds.name, exp_id, pre)
        meta["code_hash"] = manifest_hash(manifest)
        meta["balance"] = {"cell": cfg["_balance"]["cell"], "n_history": len(cfg["_balance"]["history"])}
        save_meta(session_dir, meta)
        ds.write_index()
    return RunSession(cfg, exp_id, session_dir, cal, ds, pre, say)


def manifest_hash(manifest: dict) -> str:
    """``code_hash`` of a run: the first 12 hex digits of the SHA-256 of the experiment snapshot's
    per-file hashes (``manifest["files"]`` from ``registry.snapshot``).
    """
    import hashlib

    h = hashlib.sha256(json.dumps(manifest["files"], sort_keys=True).encode()).hexdigest()
    return h[:12]


class RunSession:
    """One prepared run (made by :func:`prepare_run`): starts, supervises and shuts down the stages.

    ``status`` goes ``prepared`` -> ``running`` (:meth:`start`) -> ``stopping`` (:meth:`poll` saw
    stop set) -> ``finished`` (:meth:`finish`, or a failed hardware setup in :meth:`start`).
    ``exit_code`` is 1 as soon as a stage fails, and ``failure`` describes the first failure.
    After :meth:`finish`, ``summary`` holds ``summary.json``'s content, ``run_record`` the
    ``metadata.json: run`` entry and ``order`` the segment order chosen by the experiment.

    ``ds`` and ``pre`` are ``None`` for test runs (``_unassigned``): no ``metadata.json`` is written.
    """
    def __init__(self, cfg, exp_id, session_dir, cal, ds: Optional[Dataset], pre, say):
        self.cfg, self.exp_id, self.session_dir, self.cal, self.ds, self.pre, self.say = cfg, exp_id, session_dir, cal, ds, pre, say
        self.procs: Dict[str, Any] = {}
        self.ctx: Optional[ProcessContext] = None
        self.owners: Dict[str, FrameRing] = {}
        self.hw: dict = {}
        self.exit_code = 0
        self.interrupted = False
        self.failure = ""
        self.killed: List[str] = []  # stages that had to be SIGKILLed at shutdown
        self.summary: dict = {}
        self.status = "prepared"  # prepared | running | stopping | finished
        self.t_start = None

    # ------------------------------------------------------------------ start
    def start(self) -> None:
        """Create the shared-memory rings, write ``session.json``, switch the hardware on and spawn the stages.

        Rings: the camera ring (``camera.ring_slots`` frames) and, if the stimulus recorder is
        enabled, a 120-slot stimulus thumbnail ring. ``session.json`` holds the config, git state
        (see :func:`git_info`), calibration summary and the wall-clock anchor
        ``wall_ns_at_monotonic0``; it is rewritten after :func:`setup_hardware` with the hardware state.
        ``logs/addresses.json`` gets the ZMQ addresses. Stages are spawned (``spawn`` context) in
        :func:`build_stages` order; this blocks up to 10 s for the logger to be ready, but not for the
        other stages. Sets ``status`` to ``running``.

        :raises RuntimeError: if a required IR backlight cannot be switched on. Any exception from
            :func:`setup_hardware` closes the rings, sets ``status`` ``finished`` and ``exit_code`` 1,
            and propagates before any stage is started.
        """
        cfg = self.cfg
        cam_cfg = cfg["camera"]
        cam_shape = (int(cam_cfg.get("height", 2048)), int(cam_cfg.get("width", 2048)))
        tag = f"fcz_{os.getpid()}_{int(time.time() * 1000) % 100000}"
        rings = {"camera": RingSpec(f"{tag}_cam", cam_shape, "uint8", int(cam_cfg.get("ring_slots", 128)))}
        thumb = cfg.get("display", {}).get("thumb_size", [512, 512])
        if cfg.get("recording", {}).get("stimulus", {}).get("enabled", True):
            rings["stimulus"] = RingSpec(f"{tag}_stim", (int(thumb[1]), int(thumb[0]), 3), "uint8", 120)
        self.owners = {k: FrameRing(s, create=True) for k, s in rings.items()}
        cam_fps = float(cam_cfg.get("fps") or cam_cfg.get("nominal_fps", 100))
        cfg["_measured_fps"] = {"camera": cam_fps, "stimulus": float(cfg.get("display", {}).get("refresh_hz", 59.81))}
        session = {
            "experiment": self.exp_id,
            "dataset": self.ds.name if self.ds is not None else None,
            "run_tag": self.pre["run_tag"] if self.pre is not None else None,
            "session_dir": self.session_dir,
            "started": datetime.datetime.now().isoformat(),
            "wall_ns_at_monotonic0": time.time_ns() - time.monotonic_ns(),
            "host": platform.node(),
            "python": sys.version,
            "git": git_info(self.session_dir),
            "calibration": {**self.cal.summary(), "id": cfg["rig"].get("calibration_id"), "original": cfg["rig"].get("calibration_original")},
            "argv": sys.argv,
            "config": cfg,
        }
        self._write_session(session)
        try:
            self.hw = setup_hardware(cfg, session, self.say)
        except Exception:
            for r in self.owners.values():
                r.close()
            self.owners = {}
            self.status = "finished"
            self.exit_code = 1
            raise
        self._write_session(session)

        stages = build_stages(cfg)
        names = list(stages)
        mpc = mp.get_context("spawn")
        sock = f"/tmp/{tag}"
        self.ctx = ctx = ProcessContext(
            session_dir=self.session_dir,
            config=cfg,
            stage_names=names,
            stop=mpc.Event(),
            ready={n: mpc.Event() for n in names},
            heartbeat=mpc.Array("d", len(names), lock=False),
            addresses={"estimates": f"ipc://{sock}_estimates", "scene": f"ipc://{sock}_scene", "log": f"ipc://{sock}_log", "debug": f"ipc://{sock}_debug"},
            rings=rings,
            logger_stop=mpc.Event(),
            status={n: mpc.Array("c", 160, lock=False) for n in names},
            progress=mpc.Array("d", [-1.0, 0.0, 0.0], lock=False),
        )
        with open(os.path.join(self.session_dir, "logs", "addresses.json"), "w") as f:
            json.dump(ctx.addresses, f)
        for n in names:  # logger first so no early rows are lost
            p = mpc.Process(target=stages[n], args=(ctx,), name=n, daemon=False)
            p.start()
            self.procs[n] = p
            if n == "logger":
                ctx.ready["logger"].wait(10)
        self.status = "running"
        self.t_start = time.monotonic()

    def _write_session(self, session: dict) -> None:
        with open(os.path.join(self.session_dir, "session.json"), "w") as f:
            json.dump(session, f, indent=2, default=str)

    # ------------------------------------------------------------------ supervision
    def poll(self) -> bool:
        """Check the stages; returns False once the run is stopping (finished or failed)."""
        ctx = self.ctx
        if ctx is None or self.status != "running":
            return False
        if ctx.stop.is_set():
            self.status = "stopping"
            return False
        now = time.monotonic()
        for i, n in enumerate(ctx.stage_names):
            if ctx.stop.is_set():  # normal completion raced with this check
                break
            p = self.procs[n]
            if not p.is_alive():
                self.failure = f"stage {n} exited unexpectedly (code {p.exitcode}); see logs/{n}.log"
                self.exit_code = 1
                ctx.stop.set()
                break
            hb = ctx.heartbeat[i]
            if ctx.ready[n].is_set() and hb > 0 and now - hb > 10:
                self.failure = f"stage {n} stopped responding ({now - hb:.0f}s)"
                self.exit_code = 1
                ctx.stop.set()
                break
        if ctx.stop.is_set():
            self.status = "stopping"
            if self.failure:
                self.say("!! " + self.failure)
            return False
        return True

    def request_stop(self) -> None:
        """Operator stop (Ctrl+C / Stop button): stages drain and the data is finalised."""
        self.interrupted = True
        if self.ctx is not None:
            self.ctx.stop.set()

    def kill(self) -> None:
        """SIGKILL every stage process still alive (second Ctrl+C in the terminal).

        Returns at once: nothing is joined or finalised, so ``data.h5`` and the videos may be
        incomplete.
        """
        for p in self.procs.values():
            if p.is_alive():
                p.kill()

    def stage_status(self) -> Dict[str, str]:
        """The latest one-line status each stage published (``ProcessContext.set_status``), by stage
        name; empty before :meth:`start`.
        """
        if self.ctx is None:
            return {}
        return {n: self.ctx.get_status(n) for n in self.ctx.stage_names}

    def stage_health(self) -> Dict[str, str]:
        """ok | starting | stalled | exited, per stage."""
        out = {}
        if self.ctx is None:
            return out
        now = time.monotonic()
        for i, n in enumerate(self.ctx.stage_names):
            p = self.procs.get(n)
            hb = self.ctx.heartbeat[i]
            if p is None or not p.is_alive():
                out[n] = "done" if p is not None and p.exitcode == 0 and self.status != "running" else "exited"
            elif not self.ctx.ready[n].is_set():
                out[n] = "starting"
            else:
                out[n] = "stalled" if hb > 0 and now - hb > 3 else "ok"
        return out

    def progress(self) -> Dict[str, Any]:
        """Experiment clock (s, None before tracking starts), flies detected / expected,
        and the schedule (once the experiment stage has written it)."""
        out: Dict[str, Any] = {"t": None, "n_detected": 0, "n_targets": int(self.cfg["experiment"].get("n_targets", 1)), "schedule": None,
                               "elapsed_wall": (time.monotonic() - self.t_start) if self.t_start else 0.0}
        if self.ctx is not None and self.ctx.progress is not None:
            t, nd, started = self.ctx.progress[0], self.ctx.progress[1], self.ctx.progress[2]
            out["t"] = t if started > 0 else None
            out["n_detected"] = int(nd)
        if not hasattr(self, "_schedule"):
            try:
                with open(os.path.join(self.session_dir, "experiment_setup.json")) as f:
                    self._schedule = json.load(f)
            except (OSError, ValueError):
                pass
        if hasattr(self, "_schedule"):
            out["schedule"] = self._schedule.get("schedule")
            out["order"] = (self._schedule.get("order") or {}).get("order")
            if self.cfg["experiment"].get("max_duration_s"):
                out["cap_s"] = float(self.cfg["experiment"]["max_duration_s"])
        return out

    # ------------------------------------------------------------------ shutdown
    def _reap(self, n: str, p) -> None:
        """A stage that ignored stop: SIGTERM (its handler only sets stop again), then SIGKILL
        (stuck in a C call). Recorded in the run outcome."""
        if not p.is_alive():
            return
        self.say(f"  {n} did not exit; terminating")
        p.terminate()
        p.join(5)
        if p.is_alive():
            self.say(f"!! {n} still alive; killing")
            p.kill()
            p.join(5)
            self.killed.append(n)

    def _join(self, n: str, p, timeout: float) -> None:
        """Wait for stage ``n`` up to ``timeout`` s, or until its heartbeat is SHUTDOWN_STALL_S stale."""
        ctx = self.ctx
        i = ctx.stage_names.index(n) if n in ctx.stage_names else None
        t_end = time.monotonic() + timeout
        while p.is_alive() and time.monotonic() < t_end:
            p.join(0.5)
            hb = ctx.heartbeat[i] if i is not None else 0.0
            if p.is_alive() and hb > 0 and time.monotonic() - hb > SHUTDOWN_STALL_S:
                self.say(f"  {n}: no heartbeat for {time.monotonic() - hb:.0f}s")
                break

    def finish(self) -> Dict[str, Any]:
        """Ordered shutdown, hardware off, summary, run status in metadata.json.
        Blocks (recorders may need minutes to flush); call from a worker thread in a UI."""
        ctx = self.ctx
        if ctx is not None:
            stopped_by = [n for n in ctx.stage_names if not self.procs.get(n) or self.procs[n].exitcode not in (None, 0)]
            ctx.stop.set()
            self.say("shutting down...")
            for n in stopped_by:
                if n in self.procs:
                    self.exit_code = 1
                    self.say(f"!! stage {n} failed (exit code {self.procs[n].exitcode}); see {self.session_dir}/logs/{n}.log")
            for n in STAGE_ORDER:
                p = self.procs.get(n)
                if p is None:
                    continue
                self._join(n, p, JOIN_TIMEOUT.get(n, 15))
                self._reap(n, p)
                self.say(f"  {n} exited ({p.exitcode})")
            ctx.logger_stop.set()
            if "logger" in self.procs:
                self._join("logger", self.procs["logger"], 60)
                self._reap("logger", self.procs["logger"])
                self.say(f"  logger exited ({self.procs['logger'].exitcode})")
            # A stage that raised sets stop itself and is still in its cleanup when the list above is
            # taken (it exits 1 only later): re-check every exit code once all have been joined.
            terminated = [n for n in ctx.stage_names if n in self.procs and n not in stopped_by and n not in self.killed
                          and self.procs[n].exitcode not in (None, 0)]
            for n in terminated:
                self.exit_code = 1
                self.say(f"!! stage {n} failed (exit code {self.procs[n].exitcode}); see {self.session_dir}/logs/{n}.log")
            failed = [n for n in stopped_by + terminated if n in self.procs]
            if failed and not self.failure:
                self.failure = f"stage {failed[0]} failed (exit code {self.procs[failed[0]].exitcode}); see logs/{failed[0]}.log"
            if self.killed:
                self.exit_code = 1
                msg = f"stages killed at shutdown: {', '.join(self.killed)}"
                self.failure = f"{self.failure}; {msg}" if self.failure else msg
            for a in ctx.addresses.values():
                path = a.replace("ipc://", "")
                if os.path.exists(path):
                    os.unlink(path)
        teardown_hardware(self.hw, self.say)
        for r in self.owners.values():
            r.close()
        self.owners = {}
        try:
            from ..analysis.summary import summarize_session

            self.summary = summarize_session(self.session_dir)
            self.say(self.summary["text"])
        except Exception as e:  # never lose the session because the summary failed
            self.say(f"(summary failed: {e})")
        self.status = "finished"
        return self.record_outcome()

    def record_outcome(self) -> Dict[str, Any]:
        """How the run ended -> metadata.json ``run`` + ``balance.order`` (dataset runs)."""
        res, setup = {}, {}
        for name, dst in (("experiment_result.json", res), ("experiment_setup.json", setup)):
            try:
                with open(os.path.join(self.session_dir, name)) as f:
                    dst.update(json.load(f))
            except (OSError, ValueError):
                pass
        reason = res.get("reason", "no result")
        if reason == "init_timeout" and not self.failure:
            self.failure = res.get("error", "tracking did not initialise")
            self.exit_code = 1
        if self.exit_code != 0 or reason in ("error", "init_timeout"):
            status = "failed"
        elif reason == "schedule_complete":
            status = "completed"
        elif reason == "max_duration":
            status = "truncated"
        else:
            status = "stopped"
        if self.interrupted and status == "completed":
            status = "stopped"
        keep = ("camera_fps", "tracker_frames", "tracker_skipped", "missed_vblanks", "render_frames", "camera_video_missing_ids", "frame_to_flip_ms")
        run = {
            "status": status,
            "reason": reason + (" (operator stop)" if self.interrupted else "") + (f"; {self.failure}" if self.failure else ""),
            "exit_code": self.exit_code,
            "duration_s": res.get("t_end_s"),
            "schedule_s": res.get("schedule_total_s"),
            "ended_at": datetime.datetime.now().isoformat(timespec="seconds"),
            "summary": {k: self.summary[k] for k in keep if k in self.summary},
        }
        self.run_record = run
        self.order = setup.get("order")
        if self.ds is not None:
            meta = load_meta(self.session_dir)
            meta["run"] = run
            if self.order:
                meta["balance"]["order"] = self.order
            save_meta(self.session_dir, meta)
            self.ds.write_index()
        self.say(f"run {status} ({run['reason']})")
        return run

    def auto_review(self) -> None:
        """Non-interactive runs: include if completed, else reject (marked as automatic)."""
        if self.ds is None:
            return
        meta = load_meta(self.session_dir)
        ok = meta["run"]["status"] == "completed"
        meta["post"] = {
            "verified": False,
            "decision": "include" if ok else "reject",
            "rejection_category": "" if ok else "run did not complete",
            "rejection_reason": "" if ok else f"automatic: run {meta['run']['status']}",
            "notes": "",
            "reviewed_by": "auto",
            "reviewed_at": datetime.datetime.now().isoformat(timespec="seconds"),
        }
        save_meta(self.session_dir, meta)
        self.ds.write_index()

    def postprocess(self) -> List[str]:
        """Legacy-format export and overlay video (slow; after the review in the console), then
        lock the session (recorded files read-only)."""
        out = []
        post = self.cfg.get("postprocess", {})
        if post.get("legacy_export", True):
            try:
                from ..analysis.export_legacy import export_legacy

                out.append(f"legacy-format data: {export_legacy(self.session_dir)}")
            except Exception as e:
                out.append(f"(legacy export skipped: {e})")
        if post.get("overlay_speedup") and os.path.exists(os.path.join(self.session_dir, "camera.mp4")):
            try:
                from ..analysis.overlay import make_overlay

                out.append(f"overlay video: {make_overlay(self.session_dir, speedup=int(post['overlay_speedup']), size=int(post.get('overlay_size', 1024)))}")
            except Exception as e:
                out.append(f"(overlay skipped: {e})")
        try:  # finished: the recorded files become read-only (metadata.json stays writable for review)
            from ..datasets.store import lock_session

            out.append(f"session locked ({lock_session(self.session_dir)} files read-only; metadata.json stays writable)")
        except Exception as e:
            out.append(f"(session lock skipped: {e})")
        for line in out:
            self.say(line)
        self.say(f"session saved to {self.session_dir}")
        return out
