"""Process plumbing shared by every pipeline stage.

The supervisor (``scripts/run_experiment.py``) creates one :class:`ProcessContext`
and passes it to every child. Coordination uses multiprocessing primitives rather
than ZMQ so there are no slow-joiner races:

* ``stop``      – set once; producers stop producing, consumers drain then exit.
* ``ready[n]``  – each stage sets its own when initialised; the camera waits for all
                  before it starts streaming, so no stage misses the first frames.
* ``heartbeat`` – shared array of monotonic timestamps; the supervisor flags a stage
                  that stops beating or exits unexpectedly.
"""

from __future__ import annotations

import faulthandler
import logging
import os
import signal
import sys
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List

now_ns = time.monotonic_ns  # CLOCK_MONOTONIC: shared by all processes on this machine


@dataclass
class ProcessContext:
    """Everything a stage process gets from the supervisor (picklable; passed to each child).

    Holds the session folder, merged config, ZMQ addresses, ring specs and the shared
    multiprocessing primitives (stop / ready / logger_stop events, heartbeat, status and
    progress arrays) described in the module docstring.
    """

    session_dir: str
    config: Dict[str, Any]
    stage_names: List[str]
    stop: Any  # multiprocessing.Event
    ready: Dict[str, Any]  # name -> multiprocessing.Event
    heartbeat: Any  # multiprocessing.Array('d'), indexed like stage_names
    addresses: Dict[str, str]
    rings: Dict[str, Any] = field(default_factory=dict)  # name -> RingSpec
    logger_stop: Any = None  # multiprocessing.Event: set by the supervisor after all producers exit
    status: Dict[str, Any] = field(default_factory=dict)  # name -> multiprocessing.Array('c')
    #: multiprocessing.Array('d', 3): experiment clock (s), flies detected, clock started (0/1).
    #: Written by the experiment stage, read by the supervisor / run console.
    progress: Any = None

    # ---------------------------------------------------------------- helpers
    def beat(self, name: str) -> None:
        """Record a heartbeat for stage ``name`` (monotonic seconds); call it every loop iteration.

        Also the trigger point for ``FCZ_FAULT`` fault injection in tests.
        """
        self.heartbeat[self.stage_names.index(name)] = time.monotonic()
        if _FAULT is not None and _FAULT[0] == name and time.monotonic() >= _FAULT[1]:
            _inject_fault(name)

    def set_status(self, name: str, text: str) -> None:
        """Publish a one-line status for stage ``name`` (shown by the supervisor and run console).

        The text is truncated to fit the shared buffer; a no-op if the stage has none.
        """
        arr = self.status.get(name)
        if arr is None:
            return
        b = text.encode()[: len(arr) - 1]
        arr.value = b

    def get_status(self, name: str) -> str:
        """Return stage ``name``'s latest status line ("" if it has no status buffer)."""
        arr = self.status.get(name)
        return arr.value.decode(errors="replace") if arr is not None else ""

    def set_ready(self, name: str) -> None:
        """Mark stage ``name`` initialised (beats first, then sets its ready event)."""
        self.beat(name)
        self.ready[name].set()

    def wait_all_ready(self, timeout: float = 60.0, exclude: tuple = ()) -> bool:
        """True once every stage (except ``exclude``) is ready; False on timeout or as soon as
        ``stop`` is set (a stage that died before ready must not leave the others waiting)."""
        deadline = time.monotonic() + timeout
        for n, ev in self.ready.items():
            if n in exclude:
                continue
            while not ev.wait(min(0.1, max(0.0, deadline - time.monotonic()))):
                if self.stop.is_set() or time.monotonic() >= deadline:
                    return False
        return True

    @property
    def log_dir(self) -> str:
        """The session's ``logs/`` folder (per-stage logs, crash dumps, camera info)."""
        return os.path.join(self.session_dir, "logs")


class _StreamToLogger:
    def __init__(self, logger: logging.Logger, level: int):
        self.logger = logger
        self.level = level

    def write(self, buf: str) -> None:
        """Log each non-empty line of ``buf`` at this stream's level (stdout/stderr redirected into the stage log)."""
        for line in buf.rstrip().splitlines():
            if line.strip():
                self.logger.log(self.level, line.rstrip())

    def flush(self) -> None:
        """No-op (the logger handlers flush themselves); present for the file-like interface."""
        pass

    def isatty(self) -> bool:
        """Always False: not a terminal (stops libraries from emitting colour codes or progress bars)."""
        return False


# Fault injection for tests (scripts/fault_matrix.py): FCZ_FAULT="<stage>:<raise|stop|kill>:<seconds>"
# makes that stage raise / SIGSTOP / SIGKILL itself that long after it started. Inert otherwise.
_FAULT = None


def _arm_fault(name: str) -> None:
    global _FAULT
    spec = os.environ.get("FCZ_FAULT", "")
    parts = spec.split(":")
    if len(parts) == 3 and parts[0] == name:
        _FAULT = (name, time.monotonic() + float(parts[2]), parts[1])


def _inject_fault(name: str) -> None:
    global _FAULT
    kind = _FAULT[2]
    _FAULT = None
    logging.getLogger(name).error("FCZ_FAULT: injecting %s", kind)
    if kind == "raise":
        raise RuntimeError(f"FCZ_FAULT injected exception in {name}")
    os.kill(os.getpid(), signal.SIGSTOP if kind == "stop" else signal.SIGKILL)


def init_stage(ctx: ProcessContext, name: str) -> logging.Logger:
    """Per-process setup: log file, crash dumps, ignore SIGINT (supervisor owns Ctrl+C)."""
    os.makedirs(ctx.log_dir, exist_ok=True)
    log_path = os.path.join(ctx.log_dir, f"{name}.log")
    root = logging.getLogger()
    for h in root.handlers[:]:
        root.removeHandler(h)
    level = getattr(logging, str(ctx.config.get("logging", {}).get("level", "INFO")).upper(), logging.INFO)
    root.setLevel(level)
    fh = logging.FileHandler(log_path)
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
    root.addHandler(fh)
    logger = logging.getLogger(name)

    # Hard crashes (segfaults in native libs) still leave a trace.
    crash_file = open(os.path.join(ctx.log_dir, f"{name}.crash"), "w")
    faulthandler.enable(crash_file)

    sys.stdout = _StreamToLogger(logging.getLogger(f"{name}.stdout"), logging.INFO)  # type: ignore[assignment]
    sys.stderr = _StreamToLogger(logging.getLogger(f"{name}.stderr"), logging.ERROR)  # type: ignore[assignment]

    def _excepthook(exc_type, exc, tb):
        logger.critical("Uncaught exception", exc_info=(exc_type, exc, tb))

    sys.excepthook = _excepthook
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGTERM, lambda *_: ctx.stop.set())
    logger.info("stage %s started (pid %d)", name, os.getpid())
    rt = ctx.config.get("realtime", {})
    cpus = (rt.get("cpu_affinity") or {}).get(name)
    if cpus:
        try:
            os.sched_setaffinity(0, set(int(c) for c in cpus))
            logger.info("pinned to CPUs %s", sorted(os.sched_getaffinity(0)))
        except Exception as e:  # pragma: no cover - platform dependent
            logger.warning("could not set CPU affinity %s: %s", cpus, e)
    nice = (rt.get("nice") or {}).get(name)
    if nice is not None:
        try:
            os.nice(int(nice))
        except Exception as e:  # negative nice needs privileges; harmless if refused
            logger.info("nice %s not applied: %s", nice, e)
    prio = (rt.get("sched_fifo") or {}).get(name)
    if prio and cpus and len(cpus) == 1:
        # Measured 2026-11-28 (replay, 108 fps): FIFO main thread + its own ZMQ I/O / OpenCV
        # threads on the same single CPU -> the I/O thread starves until RT throttling, and
        # track->logic latency reached p99 1.2 s. Refuse that combination.
        logger.warning("SCHED_FIFO not applied: %s is pinned to a single CPU %s (priority inversion with its helper threads)", name, cpus)
        prio = None
    if prio:
        # Threads started later (ZMQ I/O, GL driver) inherit FIFO: with only the main thread FIFO,
        # the ZMQ I/O thread queued behind desktop load on the stage's CPUs and the tracker ->
        # experiment hop reached p95 86-121 ms (replay A/B 2026-11-30). OpenCV runs single-threaded
        # here (no RT worker pool; measured: no speed difference, 5.3 ms either way). The stage
        # has >= 2 CPUs (checked above), so its own threads cannot starve each other on one CPU.
        # Needs RLIMIT_RTPRIO >= prio (ulimit -r).
        try:
            try:
                import cv2

                cv2.setNumThreads(1)
            except ImportError:
                pass
            os.sched_setscheduler(0, os.SCHED_FIFO, os.sched_param(int(prio)))
            logger.info("SCHED_FIFO priority %d (stage threads; OpenCV single-threaded)", int(prio))
        except Exception as e:  # pragma: no cover - platform / limits dependent
            logger.warning("SCHED_FIFO %s not applied: %s", prio, e)
    _start_parent_watch(ctx, name, logger)
    _arm_fault(name)
    return logger


def _start_parent_watch(ctx: ProcessContext, name: str, logger: logging.Logger, grace_s: float = 10.0) -> None:
    """Stop this stage if the supervisor dies (SIGKILL, crash): stages are not daemonic, so
    without this they run on forever, holding the camera ring and the logger's data.h5.
    The logger waits ``grace_s`` for the producers to drain, then closes data.h5 normally."""
    ppid = os.getppid()

    def watch() -> None:
        """Wait until the parent process is gone, then stop the stage (the logger after ``grace_s``)."""
        while os.getppid() == ppid:
            time.sleep(1.0)
        logger.error("supervisor (pid %d) is gone; stopping this stage", ppid)
        ctx.stop.set()
        if ctx.logger_stop is not None and name == "logger":
            time.sleep(grace_s)
            ctx.logger_stop.set()

    threading.Thread(target=watch, name="parent-watch", daemon=True).start()


class RateLimiter:
    """``if limiter.ok(): log(...)`` – at most one event per ``interval`` seconds."""

    def __init__(self, interval: float):
        self.interval = interval
        self._last = 0.0

    def ok(self) -> bool:
        """True (and restart the interval) if ``interval`` seconds have passed since the last True."""
        t = time.monotonic()
        if t - self._last >= self.interval:
            self._last = t
            return True
        return False


class StageStats:
    """Cheap rolling timing stats, logged periodically by each stage."""

    def __init__(self, logger: logging.Logger, name: str, interval: float = 5.0):
        self.logger = logger
        self.name = name
        self.limiter = RateLimiter(interval)
        self.reset()

    def reset(self) -> None:
        """Start a new measurement window (count, sum and max cleared)."""
        self.n = 0
        self.sum_ms = 0.0
        self.max_ms = 0.0
        self.t0 = time.monotonic()
        self.extra: Dict[str, Any] = {}

    def add(self, dt_ms: float) -> None:
        """Add one work duration in milliseconds."""
        self.n += 1
        self.sum_ms += dt_ms
        self.max_ms = max(self.max_ms, dt_ms)

    def maybe_log(self, force: bool = False, **extra: Any) -> None:
        """Log rate (Hz), mean and max work time since the last log, then reset.

        Logs only when the limiter allows it, unless ``force``; ``extra`` items are appended
        as ``key=value``.
        """
        if not force and not self.limiter.ok():
            return
        el = time.monotonic() - self.t0
        rate = self.n / el if el > 0 else 0.0
        avg = self.sum_ms / self.n if self.n else 0.0
        parts = " ".join(f"{k}={v}" for k, v in extra.items())
        self.logger.info("[%s] rate=%.1fHz work=%.2fms max=%.2fms %s", self.name, rate, avg, self.max_ms, parts)
        self.reset()
