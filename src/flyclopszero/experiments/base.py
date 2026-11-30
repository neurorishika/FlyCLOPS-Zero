"""Experiment API.

An experiment lives in ``experiments/<family>/<name>/experiment.py`` (one
:class:`Experiment` subclass) with parameters in ``config.yaml`` next to it, under
``experiment:``. Code shared by a family lives in the family folder. The experiment
class defines *behaviour* (what is drawn, the task rule, segment ordering, ``LOOP``);
the config holds only numbers (durations, sizes, colours, condition parameters).

The framework calls :meth:`Experiment.update` for every new tracking result (and on a
timer if tracking stalls), passing the elapsed time and the current flies **in arena
millimetres**. ``update`` returns a :class:`~flyclopszero.stimulus.scene.Scene`.
Everything returned by :meth:`fly_record` / :meth:`frame_record` is logged to
``data.h5`` with the camera frame id, so analysis can reconstruct exactly what was
shown and why.

Coordinates: origin at the arena centre, x right, y down (camera image axes), mm.
Angles: radians in the same frame (0 = +x, positive = towards +y).
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

from ..stimulus.scene import Scene


@dataclass
class Fly:
    """Per-fly state handed to experiments. Persistent across updates (same object per id).

    The experiment stage creates one ``Fly`` per tracker id when it first appears and
    overwrites its fields from every fresh tracking result (the simulator's model flies
    fill the same fields). :meth:`Experiment.update` gets all flies seen so far, sorted
    by ``id``. Positions are arena mm (origin at the arena centre, x right, y down);
    angles are radians in that frame (0 = +x, positive towards +y).

    * ``id``: tracker identity.
    * ``x``, ``y``: position (mm). NaN while the fly is missed (unless the tracker's
      ``fallback_to_prediction`` is on); test :attr:`valid` before using it.
    * ``detected``: matched to a detection in the latest tracked frame.
    * ``frames_missing``: consecutive tracked frames without a detection (0 when detected).
    * ``heading``: head direction (rad, wrapped to +/-pi): the body-axis end closest to
      the smoothed direction of motion (or to the previous heading).
    * ``angle``: body-axis orientation in [0, pi) from the ellipse fit (no head/tail;
      legacy ``angle``). ``angle_smooth``: its exponential moving average (tracker
      ``smoothing_tau_s``).
    * ``speed``: raw speed (mm/s), displacement over the tracker's ``velocity_window_s``
      (~50 ms, as legacy); NaN without enough history. ``speed_smooth``: EMA of the velocity.
    * ``direction``: direction of motion of the raw velocity (rad); NaN without a velocity.
      ``direction_smooth``: direction of the smoothed velocity, held while the fly is
      (nearly) still.
    * ``angular_velocity_smooth``: rate of change of ``angle_smooth`` (rad/s).
    * ``future_x``, ``future_y``: Kalman-filtered position extrapolated by the tracker's
      ``prediction_lead_s`` (mm; the filtered position at the default lead of 0).
    * ``state``: free dict for the experiment's own per-fly state; the framework never
      reads or writes it.
    """

    id: int
    x: float = np.nan  # mm
    y: float = np.nan  # mm
    detected: bool = False
    frames_missing: int = 0
    heading: float = np.nan  # head direction (-pi, pi], resolved from motion
    angle: float = np.nan  # body axis [0, pi) (legacy ``angle``)
    angle_smooth: float = np.nan
    speed: float = np.nan  # mm/s, raw
    speed_smooth: float = np.nan  # mm/s, EMA
    direction: float = np.nan  # direction of motion (raw)
    direction_smooth: float = np.nan
    angular_velocity_smooth: float = np.nan  # rad/s (body axis)
    future_x: float = np.nan
    future_y: float = np.nan
    state: Dict[str, Any] = field(default_factory=dict)  # experiment-owned per-fly state

    @property
    def pos(self) -> np.ndarray:
        """Position ``[x, y]`` (mm) as a new float array."""
        return np.array([self.x, self.y])

    @property
    def valid(self) -> bool:
        """True if ``x`` and ``y`` are finite, i.e. the fly has a usable position this update."""
        return bool(np.isfinite(self.x) and np.isfinite(self.y))

    @property
    def r(self) -> float:
        """Distance from the arena centre (mm); NaN without a valid position."""
        return float(np.hypot(self.x, self.y))

    @property
    def theta(self) -> float:
        """Polar angle of the position, ``atan2(y, x)`` (rad; 0 = +x, positive towards +y)."""
        return float(np.arctan2(self.y, self.x))


@dataclass
class ExperimentContext:
    """Run information handed to the experiment at construction (``Experiment.ctx``).

    Built by the experiment stage before :meth:`Experiment.setup` (also by the simulator
    and by the dry setup of :func:`~flyclopszero.experiments.registry.describe`).

    * ``config``: the ``experiment:`` section of the merged config (``config.yaml``, the
      experiment's YAML, ``--set`` overrides); also available as ``Experiment.cfg``.
    * ``full_config``: the whole merged config.
    * ``arena_radius_mm``: arena radius (mm) from the run's calibration (the machined
      rim); also ``Experiment.R``.
    * ``n_targets``: number of flies expected (``experiment.n_targets``, default 1;
      0 = empty-arena control).
    * ``seed``: seed of :attr:`rng` (``experiment.seed``, else the start time in s);
      recorded in ``experiment_setup.json``.
    * ``session_dir``: the session folder (a temporary folder outside real runs).
    * ``log_event``: ``log_event(event, **data)`` adds a row to the ``events`` table
      (``data`` JSON-encoded).
    * ``metadata``, ``order_history``, ``chosen_order``: see the field comments.
    """

    config: Dict[str, Any]  # the ``experiment:`` section
    full_config: Dict[str, Any]
    arena_radius_mm: float
    n_targets: int
    seed: int
    session_dir: str
    log_event: Callable[..., None]  # log_event(event: str, /, **data)
    #: Run metadata collected before the run (``pre`` section of metadata.json), {} if none.
    metadata: Dict[str, Any] = field(default_factory=dict)
    #: Segment orders of earlier *included, completed* runs in the same balancing cell
    #: (dataset x experiment x genotype x sex). Empty for runs outside a dataset.
    order_history: List[List[str]] = field(default_factory=list)
    #: Set by :meth:`balanced_order`; recorded in experiment_setup.json and metadata.json.
    chosen_order: Optional[Dict[str, Any]] = None

    @property
    def rng(self) -> np.random.Generator:
        """Run-wide ``numpy.random.Generator`` seeded with ``seed`` (created on first use, then shared)."""
        if not hasattr(self, "_rng"):
            self._rng = np.random.default_rng(self.seed)
        return self._rng

    def balanced_order(self, conditions: Sequence[str], scheme: str = "permutations") -> List[str]:
        """Least-used order of ``conditions`` within this run's balancing cell (random tie-break)."""
        from .ordering import select_balanced_order

        info = select_balanced_order(conditions, self.order_history, self.rng, scheme)
        self.chosen_order = info
        self.log_event("segment_order", **info)
        return list(info["order"])


class Experiment:
    """Subclass and implement :meth:`update`. Optionally :meth:`setup`, :meth:`fly_record`,
    :meth:`frame_record`, :meth:`is_finished`, :meth:`teardown`."""

    #: Set to a Schedule in setup() to get phase handling + automatic finish.
    schedule: Optional["Schedule"] = None
    #: Does the stimulus depend on the flies? "closed", "open" or "mixed" (segments differ).
    #: Goes into the run tag (co / ol / mixed). Every experiment must set it.
    LOOP: Optional[str] = None
    #: Assay label for the run metadata (defaults to the family folder name).
    ASSAY: Optional[str] = None

    def __init__(self, ctx: ExperimentContext):
        self.ctx = ctx
        self.cfg = ctx.config
        self.R = ctx.arena_radius_mm

    # ---------------------------------------------------------------- hooks
    def setup(self) -> None:
        """Prepare the run; called once after construction, before the stage reports ready.

        Build ``self.schedule``, pick a segment order (:meth:`ExperimentContext.balanced_order`)
        and create task objects here. The stage writes ``experiment_setup.json`` from
        ``self.schedule`` right after this returns (rescaled first when ``fit_duration_s`` is
        set). It is also called in dry setups without flies or hardware.
        """
        pass

    def update(self, t: float, flies: List[Fly]) -> Scene:  # pragma: no cover - abstract
        """Return the scene to show at elapsed time ``t``.

        Called for every fresh tracking result and, without one, at least every
        ``1 / experiment.min_update_hz`` s (default 60 Hz; ``flies`` then hold the previous
        values). ``t`` (s) counts from the experiment clock start: tracking initialised (with
        ``n_targets: 0``, an empty arena), or immediately with ``start_on: immediate``.
        ``flies`` holds every fly seen so far, sorted by id; check :attr:`Fly.valid` before
        using a position.

        :returns: the complete :class:`~flyclopszero.stimulus.scene.Scene` (arena mm); it
            replaces the previous one on the projector.
        """
        raise NotImplementedError

    def fly_record(self, fly: Fly) -> Dict[str, Any]:
        """Extra per-fly fields to log for this update (scalars or small fixed arrays)."""
        return {}

    def frame_record(self, t: float) -> Dict[str, Any]:
        """Extra per-update fields to log (phase, segment, parameters in effect...)."""
        if self.schedule is not None:
            seg = self.schedule.at(t)
            return {"segment_index": seg.index, "segment": seg.name}
        return {}

    def is_finished(self, t: float) -> bool:
        """True once the run should end; checked after every update.

        Default: ``t >= schedule.total`` when a schedule is set, otherwise never (the run then
        ends on Stop or ``experiment.max_duration_s``). The run ends with reason
        ``schedule_complete``.
        """
        return self.schedule is not None and t >= self.schedule.total

    def status(self, t: float, flies: List[Fly]) -> str:
        """One-line status for the stage log and run console (called about once per second):
        time, segment and flies detected.
        """
        s = f"t={t:7.1f}s"
        if self.schedule is not None:
            seg = self.schedule.at(t)
            s += f" | {seg.name} [{seg.t:5.1f}/{seg.duration:.0f}s] | total {self.schedule.total:.0f}s"
        s += f" | flies {sum(f.detected for f in flies)}/{len(flies)}"
        return s

    def teardown(self) -> None:
        """Called once when the experiment stage exits (after the last update, also after an
        error); exceptions are logged and ignored.
        """
        pass

    # ---------------------------------------------------------------- helpers
    def entered(self, seg: "Segment") -> bool:
        """True on the first update of a new segment (and logs a ``segment`` event)."""
        if getattr(self, "_seg_index", None) == seg.index:
            return False
        self._seg_index = seg.index
        self.ctx.log_event("segment", index=seg.index, name=seg.name, params=seg.params)
        return True


# ---------------------------------------------------------------------- schedules
@dataclass
class Segment:
    """One timed entry of a :class:`Schedule`, as returned by :meth:`Schedule.at`.

    ``index`` is its position in the schedule, ``start`` and ``duration`` are in s from the
    schedule start, ``params`` is the segment's parameter dict (also ``seg["key"]`` and
    :meth:`get`), and ``t`` is the time within the segment (s, clamped to
    ``[0, duration]``).
    """

    index: int
    name: str
    start: float
    duration: float
    params: Dict[str, Any]
    t: float = 0.0  # time within the segment

    def __getitem__(self, k: str) -> Any:
        return self.params[k]

    def get(self, k: str, default: Any = None) -> Any:
        """``params.get(k, default)``."""
        return self.params.get(k, default)


class Schedule:
    """Ordered list of timed segments: ``Schedule([("burn_in", 60), ("stim", 900, {...})])``."""

    def __init__(self, segments: Sequence[Tuple]):
        self.segments: List[Segment] = []
        t = 0.0
        for i, s in enumerate(segments):
            name, dur = s[0], float(s[1])
            params = dict(s[2]) if len(s) > 2 and s[2] else {}
            self.segments.append(Segment(i, name, t, dur, params))
            t += dur
        self.total = t
        self._starts = [s.start for s in self.segments]

    def at(self, t: float) -> Segment:
        """Segment active at time ``t`` (s), as a new :class:`Segment` with ``t`` set.

        Times before 0 give the first segment; times past the end give the last one, with
        ``Segment.t`` clamped to its duration.
        """
        i = max(0, min(len(self.segments) - 1, bisect.bisect_right(self._starts, t) - 1))
        s = self.segments[i]
        return Segment(s.index, s.name, s.start, s.duration, s.params, t=min(max(0.0, t - s.start), s.duration))

    def describe(self) -> List[Dict[str, Any]]:
        """The segments as dicts (``index``, ``name``, ``start``, ``duration``, ``params``), as
        written to ``experiment_setup.json``.
        """
        return [{"index": s.index, "name": s.name, "start": s.start, "duration": s.duration, "params": s.params} for s in self.segments]

    @staticmethod
    def alternating(a: Tuple, b: Tuple, n_repeats: int, pre: Optional[Tuple] = None, post: Optional[Tuple] = None, start_with_b: bool = False) -> "Schedule":
        """``pre``, then ``n_repeats`` times ``a, b`` (``b, a`` with ``start_with_b``), then ``post``.

        Each argument is a segment tuple ``(name, duration_s[, params])``; ``pre`` and ``post``
        are optional.
        """
        seq = []
        if pre:
            seq.append(pre)
        for _ in range(n_repeats):
            seq += [b, a] if start_with_b else [a, b]
        if post:
            seq.append(post)
        return Schedule(seq)

    @staticmethod
    def shuffled(segments: Sequence[Tuple], rng: np.random.Generator, pre: Optional[Tuple] = None, post: Optional[Tuple] = None) -> "Schedule":
        """``pre``, then ``segments`` in a random order drawn from ``rng``, then ``post``
        (segment tuples as in :class:`Schedule`).
        """
        order = rng.permutation(len(segments))
        seq = ([pre] if pre else []) + [segments[i] for i in order] + ([post] if post else [])
        return Schedule(seq)
