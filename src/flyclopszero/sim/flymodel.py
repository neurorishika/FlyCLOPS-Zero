"""Baked fly-behaviour model and a vectorised simulator of N flies in a circular arena.

The model is fitted from real tracking (``sim/bake.py``) and stored as JSON
(``assets/fly_models/*.json``). Each simulated fly:

* alternates **walk / stop bouts** whose durations are drawn from the measured
  distributions (inverse CDF of stored quantiles) — the start/stop structure;
* while walking, has a **speed** and an **angular velocity** that are each a latent
  Ornstein-Uhlenbeck process (measured autocorrelation time) mapped through the
  measured marginal distribution (a Gaussian copula: heavy-tailed turns are kept);
* **follows the wall** when it reaches the arena edge (as flies do);
* feels its **nearest neighbour**: a heading bias ``g(d)·sin(bearing − heading)``
  (``g > 0`` pull, ``g < 0`` repulsion) and a stop/start hazard ``h(d)`` (``h > 0``: extra
  stops while walking; ``h < 0``: stops end sooner), both per
  neighbour-distance bin and tuned at bake time until the simulated approach and stop
  statistics match the data.

The simulator fills the same :class:`~flyclopszero.experiments.base.Fly` fields that
the tracker provides (mm, rad, mm/s), so experiments run unchanged on it.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from ..experiments.base import Fly

SQRT2 = math.sqrt(2.0)


try:
    from scipy.special import ndtr as _phi  # standard normal CDF
except ImportError:  # pragma: no cover
    _erf = np.vectorize(math.erf)

    def _phi(z):
        return 0.5 * (1.0 + _erf(np.asarray(z) / SQRT2))


def _quantile_fn(q: Sequence[float]):
    """Inverse CDF from equally spaced quantiles q[0..K] (probabilities 0..1)."""
    q = np.asarray(q, float)
    p = np.linspace(0.0, 1.0, len(q))

    def f(u):
        """Inverse CDF: interpolate the quantile table at ``u``."""
        return np.interp(u, p, q)

    return f


@dataclass
class FlyModel:
    """A baked fly-behaviour model: the parameter dict as stored in its JSON file.

    Keys used by :class:`FlySim`: bout-duration, speed, angular-velocity and radial-position
    quantiles (``walk_bout_q``, ``stop_bout_q``, ``speed_q``, ``omega_q``, ``radius_frac_q``),
    OU correlation times (``speed_tau_s``, ``omega_tau_s``), ``walk_fraction``, optional
    ``walk_bout_scale``, and ``social`` (``bin_edges_mm``, ``heading_gain``, ``stop_hazard``).
    ``name`` and ``source`` are descriptive.
    """
    params: Dict[str, Any]

    # ------------------------------------------------------------------ io
    @classmethod
    def load(cls, path: str) -> "FlyModel":
        """Read a model from its JSON file."""
        with open(path) as f:
            return cls(json.load(f))

    def save(self, path: str) -> None:
        """Write :attr:`params` to ``path`` as JSON."""
        with open(path, "w") as f:
            json.dump(self.params, f, indent=1)

    @property
    def name(self) -> str:
        """The model's ``name`` (default ``"fly model"``)."""
        return self.params.get("name", "fly model")

    def describe(self) -> str:
        """One line: name, source sessions and fly-hours, walking fraction and median walking speed (mm/s)."""
        p = self.params
        src = p.get("source", {})
        return (f"{self.name}: {src.get('n_sessions', '?')} sessions, {src.get('fly_hours', 0):.1f} fly-hours; "
                f"walking {100 * p['walk_fraction']:.0f} % of the time, median speed {np.median(p['speed_q']):.1f} mm/s")

    def social_bins(self) -> np.ndarray:
        """Edges (mm) of the neighbour-distance bins of the social terms."""
        return np.asarray(self.params["social"]["bin_edges_mm"], float)


class FlySim:
    """N model flies in an arena of radius ``R`` mm. ``step(dt)`` advances them;
    ``flies`` is the list of Fly objects handed to the experiment."""

    def __init__(self, model: FlyModel, n: int, R: float, seed: Optional[int] = None, wall_margin: float = 1.2):
        self.m, self.n, self.R = model, int(n), float(R)
        self.rng = np.random.default_rng(seed)
        p = model.params
        ws = float(p.get("walk_bout_scale", 1.0))
        qw = _quantile_fn(p["walk_bout_q"])
        self.q_walk = lambda u: ws * qw(u)
        self.q_stop = _quantile_fn(p["stop_bout_q"])
        self.q_speed = _quantile_fn(p["speed_q"])
        self.q_omega = _quantile_fn(p["omega_q"])
        self.tau_s, self.tau_w = float(p["speed_tau_s"]), float(p["omega_tau_s"])
        soc = p["social"]
        self.edges = np.asarray(soc["bin_edges_mm"], float)
        self.gain = np.asarray(soc["heading_gain"], float)
        self.hazard = np.asarray(soc["stop_hazard"], float)
        self.r_max = self.R - wall_margin
        n = self.n
        # start positions: radial occupancy of the data (scaled to this arena), uniform angle
        rq = _quantile_fn(p["radius_frac_q"])
        r = rq(self.rng.uniform(0, 1, n)) * self.r_max
        a = self.rng.uniform(0, 2 * np.pi, n)
        self.pos = np.c_[r * np.cos(a), r * np.sin(a)]
        self.heading = self.rng.uniform(-np.pi, np.pi, n)
        self.walking = self.rng.uniform(0, 1, n) < p["walk_fraction"]
        self.bout_left = np.where(self.walking, self.q_walk(self.rng.uniform(0, 1, n)), self.q_stop(self.rng.uniform(0, 1, n))) * self.rng.uniform(0, 1, n)
        self.z_s = self.rng.normal(size=n)
        self.z_w = self.rng.normal(size=n)
        self.speed = np.zeros(n)
        self.omega = np.zeros(n)
        self.speed_s = np.zeros(n)
        self.omega_s = np.zeros(n)
        self.t = 0.0
        self.flies = [Fly(id=i) for i in range(n)]
        self.nn_dist = np.full(n, np.inf)
        self.nn_bearing = np.zeros(n)
        self._update_flies()

    # ------------------------------------------------------------------ dynamics
    def _neighbours(self) -> None:
        if self.n < 2:
            self.nn_dist[:] = np.inf
            return
        d = self.pos[:, None, :] - self.pos[None, :, :]
        dist = np.hypot(d[..., 0], d[..., 1])
        np.fill_diagonal(dist, np.inf)
        j = np.argmin(dist, axis=1)
        self.nn_dist = dist[np.arange(self.n), j]
        v = self.pos[j] - self.pos
        self.nn_bearing = np.arctan2(v[:, 1], v[:, 0])

    def step(self, dt: float) -> None:
        """Advance all flies by ``dt`` seconds and update :attr:`flies`.

        Order: nearest neighbours, bout switches (durations plus the social stop hazard), the OU
        processes mapped to speed and angular velocity (plus the social heading bias), the move, and
        wall following at ``R - wall_margin``. ``speed_smooth`` and ``angular_velocity_smooth`` are
        exponentially smoothed (0.15 s), like the tracker's.
        """
        n, rng = self.n, self.rng
        self._neighbours()
        k = np.clip(np.searchsorted(self.edges, self.nn_dist, side="right") - 1, 0, len(self.gain) - 1)
        near = np.isfinite(self.nn_dist)
        # bouts: duration-driven switches + social stop hazard
        self.bout_left -= dt
        h = np.where(near, self.hazard[k], 0.0)
        u = rng.uniform(0, 1, n)
        extra = (self.walking & (u < np.clip(h, 0, None) * dt)) | (~self.walking & (u < np.clip(-h, 0, None) * dt))
        switch = (self.bout_left <= 0) | extra
        if switch.any():
            self.walking[switch] = ~self.walking[switch]
            u = rng.uniform(0, 1, switch.sum())
            self.bout_left[switch] = np.where(self.walking[switch], self.q_walk(u), self.q_stop(u))
        # latent OU processes -> speed / angular velocity through the measured marginals
        for z, tau in ((self.z_s, self.tau_s), (self.z_w, self.tau_w)):
            a = math.exp(-dt / max(tau, 1e-3))
            z *= a
            z += math.sqrt(1 - a * a) * rng.normal(size=n)
        u_s = np.clip(_phi(self.z_s), 1e-4, 1 - 1e-4)
        u_w = np.clip(_phi(self.z_w), 1e-4, 1 - 1e-4)
        social = np.where(near, self.gain[k] * np.sin(self.nn_bearing - self.heading), 0.0)
        self.speed = np.where(self.walking, self.q_speed(u_s), 0.0)
        self.omega = np.where(self.walking, self.q_omega(u_w) + social, 0.0)
        self.heading = (self.heading + self.omega * dt + np.pi) % (2 * np.pi) - np.pi
        new = self.pos + (self.speed * dt)[:, None] * np.c_[np.cos(self.heading), np.sin(self.heading)]
        r = np.hypot(new[:, 0], new[:, 1])
        out = r > self.r_max
        if out.any():  # wall following: slide along the edge, heading tangent (closest to current)
            th = np.arctan2(new[out, 1], new[out, 0])
            new[out] = self.r_max * np.c_[np.cos(th), np.sin(th)]
            t1, t2 = th + np.pi / 2, th - np.pi / 2
            h = self.heading[out]
            d1 = np.abs((t1 - h + np.pi) % (2 * np.pi) - np.pi)
            d2 = np.abs((t2 - h + np.pi) % (2 * np.pi) - np.pi)
            self.heading[out] = np.where(d1 < d2, t1, t2)
        self.pos = new
        a = 1 - math.exp(-dt / 0.15)  # tracker-like smoothing
        self.speed_s += a * (self.speed - self.speed_s)
        self.omega_s += a * (self.omega - self.omega_s)
        self.t += dt
        self._update_flies()

    def _update_flies(self) -> None:
        for i, f in enumerate(self.flies):
            f.x, f.y = float(self.pos[i, 0]), float(self.pos[i, 1])
            f.detected = True
            f.frames_missing = 0
            h = float(self.heading[i])
            f.heading = f.direction = f.direction_smooth = h
            f.angle = f.angle_smooth = h % np.pi
            f.speed = float(self.speed[i])
            f.speed_smooth = float(self.speed_s[i])
            f.angular_velocity_smooth = float(self.omega_s[i])
            f.future_x, f.future_y = f.x, f.y


def measure(sim_or_tracks, edges: np.ndarray) -> Dict[str, np.ndarray]:
    """Social statistics per neighbour-distance bin from a list of frames
    ``(pos[n,2], heading[n], walking[n])``: mean cos(bearing - heading) of walking
    flies (approach) and the stopped fraction."""
    nb = len(edges) - 1
    cos_sum, cos_n, stop_sum, stop_n = np.zeros(nb), np.zeros(nb), np.zeros(nb), np.zeros(nb)
    for pos, heading, walking in sim_or_tracks:
        n = len(pos)
        if n < 2:
            continue
        d = pos[:, None, :] - pos[None, :, :]
        dist = np.hypot(d[..., 0], d[..., 1])
        np.fill_diagonal(dist, np.inf)
        j = np.argmin(dist, axis=1)
        dd = dist[np.arange(n), j]
        ok = np.isfinite(dd)
        v = pos[j] - pos
        bearing = np.arctan2(v[:, 1], v[:, 0])
        k = np.clip(np.searchsorted(edges, dd, side="right") - 1, 0, nb - 1)
        c = np.cos(bearing - heading)
        w = ok & walking & np.isfinite(heading)
        np.add.at(cos_sum, k[w], c[w])
        np.add.at(cos_n, k[w], 1)
        np.add.at(stop_sum, k[ok], (~walking[ok]).astype(float))
        np.add.at(stop_n, k[ok], 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return {"approach": cos_sum / cos_n, "stop_fraction": stop_sum / stop_n, "n": cos_n}


def simulate_frames(model: FlyModel, n: int, R: float, duration_s: float, dt: float = 0.05, seed: int = 0) -> List[tuple]:
    """Simulate ``n`` flies for ``duration_s`` seconds and return the frames ``(pos[n, 2] mm,
    heading[n] rad, walking[n] bool)``, one per ``dt``, in the format :func:`measure` takes.
    """
    sim = FlySim(model, n, R, seed=seed)
    out = []
    for _ in range(int(duration_s / dt)):
        sim.step(dt)
        out.append((sim.pos.copy(), sim.heading.copy(), sim.walking.copy()))
    return out
