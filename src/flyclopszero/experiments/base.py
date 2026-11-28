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
    """Per-fly state handed to experiments. Persistent across updates (same object per id)."""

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
        return np.array([self.x, self.y])

    @property
    def valid(self) -> bool:
        return bool(np.isfinite(self.x) and np.isfinite(self.y))

    @property
    def r(self) -> float:
        return float(np.hypot(self.x, self.y))

    @property
    def theta(self) -> float:
        return float(np.arctan2(self.y, self.x))


@dataclass
class ExperimentContext:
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
        pass

    def update(self, t: float, flies: List[Fly]) -> Scene:  # pragma: no cover - abstract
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
        return self.schedule is not None and t >= self.schedule.total

    def status(self, t: float, flies: List[Fly]) -> str:
        s = f"t={t:7.1f}s"
        if self.schedule is not None:
            seg = self.schedule.at(t)
            s += f" | {seg.name} [{seg.t:5.1f}/{seg.duration:.0f}s] | total {self.schedule.total:.0f}s"
        s += f" | flies {sum(f.detected for f in flies)}/{len(flies)}"
        return s

    def teardown(self) -> None:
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
    index: int
    name: str
    start: float
    duration: float
    params: Dict[str, Any]
    t: float = 0.0  # time within the segment

    def __getitem__(self, k: str) -> Any:
        return self.params[k]

    def get(self, k: str, default: Any = None) -> Any:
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
        i = max(0, min(len(self.segments) - 1, bisect.bisect_right(self._starts, t) - 1))
        s = self.segments[i]
        return Segment(s.index, s.name, s.start, s.duration, s.params, t=min(max(0.0, t - s.start), s.duration))

    def describe(self) -> List[Dict[str, Any]]:
        return [{"index": s.index, "name": s.name, "start": s.start, "duration": s.duration, "params": s.params} for s in self.segments]

    @staticmethod
    def alternating(a: Tuple, b: Tuple, n_repeats: int, pre: Optional[Tuple] = None, post: Optional[Tuple] = None, start_with_b: bool = False) -> "Schedule":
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
        order = rng.permutation(len(segments))
        seq = ([pre] if pre else []) + [segments[i] for i in order] + ([post] if post else [])
        return Schedule(seq)
