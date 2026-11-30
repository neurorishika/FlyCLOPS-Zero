"""Experiment simulator engine: an experiment's own code driven by model flies, no hardware.

    run = SimRun("trail/closed_loop_trail/blueback", FlyModel.load(path), n_flies=5)
    while not run.finished:
        run.advance_to(run.t + 10.0)          # experiment seconds
    print(run.summary_text())

Each step: the flies move (``FlySim``), then ``experiment.update(t, flies)`` exactly as in
a real run (same Experiment class and config; the clock starts at 0 instead of at
tracking initialisation). Per step and segment it tallies what flies experienced:
boolean ``fly_record`` fields as the fraction of fly-time they were true, numeric
fields as means. Exceptions in the experiment code stop the run and are reported.
"""

from __future__ import annotations

import os
import tempfile
import time
import traceback
from typing import Any, Dict, List, Optional

import numpy as np

from ..experiments.base import ExperimentContext
from ..experiments.registry import REPO_ROOT, load_experiment_class
from ..utils.config_loader import load_config
from .flymodel import FlyModel, FlySim

DEFAULT_MODEL = os.path.join(REPO_ROOT, "assets", "fly_models", "darkness_baseline.json")


class SimRun:
    """One simulated run of experiment ``exp_id`` with model flies (see the module docstring).

    The constructor loads the experiment's config (``config.yaml`` merged with the experiment YAML,
    then ``overrides``), builds the ``ExperimentContext`` with a temporary session folder
    (``fcz_sim_*`` in the system temp dir, not removed) and calls the experiment's ``setup()``. A
    failing setup is not raised: it sets ``error`` and ``finished``. ``experiment.fit_duration_s``
    compresses the schedule as in a real run; the run ends when the experiment says it is finished,
    at the end of the schedule, or at ``experiment.max_duration_s`` (600 s if there is neither).

    :param model: fitted fly behaviour (:class:`FlyModel`).
    :param n_flies: number of model flies; default ``experiment.n_targets``.
    :param seed: seeds both the fly simulation and the experiment context.
    :param dt: simulation step in experiment seconds.
    :param arena_radius_mm: arena radius in mm.
    :param metadata: run metadata passed to the experiment (``ExperimentContext.metadata``).
    :param order_history: earlier segment orders, for counterbalancing.
    :param overrides: ``key.path=value`` strings, as ``--set``.
    """
    def __init__(self, exp_id: str, model: FlyModel, n_flies: Optional[int] = None, seed: int = 0, dt: float = 0.02,
                 arena_radius_mm: float = 75.0, metadata: Optional[Dict[str, Any]] = None,
                 order_history: Optional[List[List[str]]] = None, overrides: Optional[List[str]] = None):
        self.exp_id, self.model, self.seed, self.dt, self.R = exp_id, model, seed, float(dt), float(arena_radius_mm)
        self.events: List[tuple] = []
        self.error: Optional[str] = None
        self.t = 0.0
        self.steps = 0
        self.scene = None
        self.stats: Dict[str, Dict[str, list]] = {}  # segment -> field -> [sum, count]
        self.seg_time: Dict[str, float] = {}
        self.cfg = load_config(exp_id, REPO_ROOT)
        for kv in overrides or []:
            from ..utils.config_loader import set_dotted

            k, v = kv.split("=", 1)
            set_dotted(self.cfg, k, v)
        e = self.cfg["experiment"]
        self.n = int(n_flies if n_flies is not None else e.get("n_targets", 1))
        e["n_targets"] = self.n
        self._tmp = tempfile.mkdtemp(prefix="fcz_sim_")
        self.ctx = ExperimentContext(e, self.cfg, self.R, self.n, seed, self._tmp, self._log_event,
                                     metadata=dict(metadata or {}), order_history=[list(o) for o in (order_history or [])])
        self.flysim = FlySim(model, max(self.n, 0), self.R, seed=seed)
        try:
            self.cls = load_experiment_class(exp_id, REPO_ROOT)
            self.exp = self.cls(self.ctx)
            self.exp.setup()
        except Exception:
            self.exp = None
            self.error = "setup failed:\n" + traceback.format_exc()
        sched = getattr(self.exp, "schedule", None)
        fit = e.get("fit_duration_s")
        if fit and sched is not None and sched.total > 0:  # as experiment_process: compress the whole schedule
            from ..experiments.base import Schedule

            k = float(fit) / sched.total
            sched = self.exp.schedule = Schedule([(sg.name, sg.duration * k, sg.params) for sg in sched.segments])
        self.schedule = sched.describe() if sched is not None else []
        cap = e.get("max_duration_s")
        self.total = float(sched.total) if sched is not None else float(cap or 600.0)
        if cap:
            self.total = min(self.total, float(cap))
        self.finished = self.error is not None

    # ------------------------------------------------------------------ running
    def _log_event(self, event: str, /, **data) -> None:
        self.events.append((self.t, event, data))

    def segment_name(self, t: Optional[float] = None) -> str:
        """Name of the schedule segment containing time ``t`` (s; default the current clock).

        After the end of the schedule, the last segment; ``"run"`` for an experiment without a schedule.
        """
        t = self.t if t is None else t
        for s in self.schedule:
            if s["start"] <= t < s["start"] + s["duration"]:
                return s["name"]
        return self.schedule[-1]["name"] if self.schedule else "run"

    def step(self) -> None:
        """Advance by one ``dt``: move the flies, call ``experiment.update(t, flies)`` and tally each
        fly's ``fly_record`` into the current segment's statistics.

        Non-finite numbers and non-scalar values are not tallied. An exception in the experiment code
        is caught: ``error`` gets the time, segment and traceback and the run is finished. Does nothing
        once ``finished``.
        """
        if self.finished:
            return
        try:
            if self.n:
                self.flysim.step(self.dt)
            flies = self.flysim.flies
            self.scene = self.exp.update(self.t, flies)
            seg = self.segment_name()
            self.seg_time[seg] = self.seg_time.get(seg, 0.0) + self.dt
            st = self.stats.setdefault(seg, {})
            for f in flies:
                for k, v in self.exp.fly_record(f).items():
                    if isinstance(v, (bool, np.bool_)):
                        a = st.setdefault(k, [0.0, 0])
                        a[0] += float(v)
                        a[1] += 1
                    elif isinstance(v, (int, float, np.integer, np.floating)) and np.isfinite(v):
                        a = st.setdefault(k, [0.0, 0])
                        a[0] += float(v)
                        a[1] += 1
        except Exception:
            self.error = f"t={self.t:.2f} s ({self.segment_name()}): experiment code raised\n" + traceback.format_exc()
            self.finished = True
            return
        self.t += self.dt
        self.steps += 1
        if self.exp.is_finished(self.t) or self.t >= self.total:
            self.finished = True
            self._log_event("experiment_finished", t=self.t)

    def advance_to(self, t_target: float, budget_s: Optional[float] = None) -> None:
        """Step until the clock reaches ``t_target`` (or the wall-time budget runs out)."""
        deadline = time.perf_counter() + budget_s if budget_s else None
        while not self.finished and self.t < t_target:
            self.step()
            if deadline is not None and time.perf_counter() > deadline:
                break

    # ------------------------------------------------------------------ views
    def fly_rows(self) -> List[Dict[str, Any]]:
        """One row per model fly for display: ``id``, ``speed`` (mm/s) and the scalar fields of the
        experiment's ``fly_record`` (empty if it raises). Empty if setup failed.
        """
        if self.exp is None:
            return []
        rows = []
        for f in self.flysim.flies:
            try:
                rec = self.exp.fly_record(f)
            except Exception:
                rec = {}
            rows.append({"id": f.id, "speed": f.speed, **{k: v for k, v in rec.items() if np.ndim(v) == 0}})
        return rows

    def frame_info(self) -> Dict[str, Any]:
        """Scalar fields of the experiment's ``frame_record`` at the current time; empty if setup failed
        or the call raises.
        """
        if self.exp is None:
            return {}
        try:
            return {k: v for k, v in self.exp.frame_record(self.t).items() if np.ndim(v) == 0}
        except Exception:
            return {}

    def summary(self) -> Dict[str, Any]:
        """Per-segment results so far, in schedule order (segments not reached yet are left out).

        :returns: ``{segment: {"time_s": simulated seconds, field: mean, ...}}``; boolean ``fly_record``
            fields are the fraction of fly-steps they were true, numeric fields the mean over fly-steps.
        """
        out = {}
        for seg in [s["name"] for s in self.schedule] or list(self.stats):
            if seg in out or seg not in self.stats:
                continue
            out[seg] = {"time_s": self.seg_time.get(seg, 0.0), **{k: s / c for k, (s, c) in self.stats[seg].items() if c}}
        return out

    def summary_text(self) -> str:
        """Plain-text report: progress, the error if any, one line per segment (:meth:`summary`) and event counts."""
        lines = [f"{self.exp_id}: simulated {self.t:.0f} / {self.total:.0f} s with {self.n} model flies ({self.model.name})"]
        if self.error:
            lines.append("ERROR " + self.error)
        for seg, d in self.summary().items():
            vals = ", ".join(f"{k} {v:.2f}" for k, v in d.items() if k != "time_s")
            lines.append(f"  {seg:16s} {d['time_s']:7.0f} s  {vals}")
        ev = {}
        for _, e, _ in self.events:
            ev[e] = ev.get(e, 0) + 1
        lines.append("  events: " + ", ".join(f"{k} x{v}" for k, v in ev.items()))
        return "\n".join(lines)
