"""Fit ("bake") a :class:`~.flymodel.FlyModel` from recorded tracking.

Sources: legacy FlyProjection sessions (``data.h5:/data`` positions in px, ~22 Hz;
converted with the legacy scale and a per-session arena centre) and FlyCLOPS-Zero
sessions (``data.h5:/tracking`` in mm, timed by ``/tracker_frames``). Sessions with
implausible geometry are skipped; frames with jumps (> ``max_speed`` mm/s, identity swaps)
are excluded.

Measured: walk/stop bout durations (hysteresis on smoothed speed), walking speed and
angular-velocity marginals and autocorrelation times, walking fraction, radial occupancy,
and per neighbour-distance bin the approach (mean cos of bearing to the nearest fly
minus heading, walking flies) and the stopped fraction. The social heading gain and stop
hazard are then tuned by simulation until the model reproduces those per-bin statistics.
"""

from __future__ import annotations

import datetime
import os
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from ..stimulus.geometry import LEGACY_MM_PER_PX
from .flymodel import FlyModel, measure, simulate_frames

WALK_ON, WALK_OFF = 2.5, 1.0  # mm/s hysteresis on smoothed speed
SOCIAL_EDGES = [0.0, 3.0, 6.0, 10.0, 15.0, 25.0, 40.0, 1000.0]
NQ = 101
TURN_LAG_S = 0.2  # turning rate is measured over this window (frame-to-frame headings are jitter-dominated)


def load_session(path: str) -> Optional[Tuple[np.ndarray, np.ndarray, str]]:
    """(t[F] s, pos[F, n, 2] mm with NaN for missing, kind) or None if unusable."""
    import h5py

    f = h5py.File(os.path.join(path, "data.h5") if os.path.isdir(path) else path, "r")
    if "tracking" in f and "tracker_frames" in f:  # FlyCLOPS-Zero
        tr, tf = f["tracking"][()], f["tracker_frames"][()]
        tname = next(n for n in ("t_cam_ns", "t_host_ns", "t_track_ns") if n in tf.dtype.names)
        t_of = dict(zip(tf["frame_id"].tolist(), (tf[tname] / 1e9).tolist()))
        frames = np.unique(tr["frame_id"])
        ids = np.unique(tr["id"])
        fi = {v: i for i, v in enumerate(frames)}
        ii = {v: i for i, v in enumerate(ids)}
        pos = np.full((len(frames), len(ids), 2), np.nan)
        ok = tr["detected"].astype(bool)
        for r in tr[ok]:
            pos[fi[r["frame_id"]], ii[r["id"]]] = (r["x_mm"], r["y_mm"])
        t = np.array([t_of.get(fr, np.nan) for fr in frames])
        return t, pos, "flyclops-zero"
    if "data" in f and "metadata" in f:  # legacy
        d, m = f["data"][()], f["metadata"][()]
        x, y = d["position_x"].astype(float), d["position_y"].astype(float)
        bad = ~np.isfinite(x) | ~np.isfinite(y) | (x <= 0) | (y <= 0)
        x[bad] = np.nan
        y[bad] = np.nan
        if np.isfinite(x).sum() < 1000:
            return None
        cx, cy = (np.nanmax(x) + np.nanmin(x)) / 2, (np.nanmax(y) + np.nanmin(y)) / 2
        r = np.hypot(x - cx, y - cy)
        rmax = np.nanpercentile(r, 99.5)
        if not 800 < rmax < 950:  # implausible arena geometry (tracking failure)
            return None
        pos = np.stack([(x - cx) * LEGACY_MM_PER_PX, (y - cy) * LEGACY_MM_PER_PX], axis=-1)
        t = m["timestamp"].astype(float)
        return t, pos, "legacy"
    return None


def _wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


def _runs(mask: np.ndarray) -> List[Tuple[int, int]]:
    """[start, end) of True runs."""
    m = np.r_[False, mask, False].astype(int)
    d = np.diff(m)
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


def _tau(segments: List[np.ndarray], dt: float, max_lag_s: float = 5.0) -> float:
    """1/e autocorrelation time of a signal pooled over segments."""
    L = int(max_lag_s / dt)
    num, den = np.zeros(L), np.zeros(L)
    allv = np.concatenate([s for s in segments if len(s)]) if segments else np.zeros(0)
    if len(allv) < 100:
        return 0.5
    mu, var = allv.mean(), allv.var()
    for s in segments:
        s = s - mu
        for lag in range(min(L, len(s))):
            num[lag] += np.dot(s[: len(s) - lag], s[lag:])
            den[lag] += len(s) - lag
    acf = num / np.maximum(den, 1) / max(var, 1e-12)
    below = np.where(acf < 1 / np.e)[0]
    return float(below[0] * dt) if len(below) else max_lag_s


def bake(paths: List[str], name: str = "fly model", max_speed: float = 60.0, calib_iters: int = 15, seed: int = 0,
         say=print, tune_sim_s: float = 3600.0, report_sim_s: float = 1800.0) -> FlyModel:
    """``tune_sim_s``: simulated time per social-tuning iteration; ``report_sim_s``: for the
    data-vs-model report. Shorter only for tests (noisier tuning, same code path)."""
    walk_b, stop_b, speeds, omegas, rfrac = [], [], [], [], []
    sp_segs, om_segs, frames_social = [], [], []
    used, fly_s, dts, n_flies, radii = [], 0.0, [], [], []
    for p in paths:
        s = load_session(p)
        if s is None:
            say(f"  skip {p}")
            continue
        t, pos, kind = s
        F, n, _ = pos.shape
        dtm = float(np.nanmedian(np.diff(t)))
        dts.append(dtm)
        n_flies.append(n)
        r_all = np.hypot(pos[..., 0], pos[..., 1])
        R = float(np.nanpercentile(r_all, 99.5))
        radii.append(R)
        used.append({"path": p, "kind": kind, "frames": int(F), "flies": int(n), "duration_s": float(t[-1] - t[0])})
        fly_s += float(t[-1] - t[0]) * n
        rf = (r_all / R).ravel()
        rfrac.append(rf[np.isfinite(rf)])
        dt_frames = np.diff(t)
        heading = np.full((F, n), np.nan)
        walking = np.zeros((F, n), bool)
        for k in range(n):
            xy = pos[:, k]
            v = np.full((F, 2), np.nan)
            v[1:-1] = (xy[2:] - xy[:-2]) / (t[2:] - t[:-2])[:, None]
            spd = np.hypot(v[:, 0], v[:, 1])
            step = np.r_[np.nan, np.hypot(*np.diff(xy, axis=0).T) / np.maximum(dt_frames, 1e-3)]
            bad = ~np.isfinite(spd) | (spd > max_speed) | (step > max_speed) | np.r_[False, dt_frames > 5 * dtm]
            spd_s = np.convolve(np.where(bad, 0, spd), np.ones(3) / 3, mode="same")
            state = np.zeros(F, bool)
            cur = spd_s[0] > (WALK_ON + WALK_OFF) / 2
            for i in range(F):
                if spd_s[i] > WALK_ON:
                    cur = True
                elif spd_s[i] < WALK_OFF:
                    cur = False
                state[i] = cur
            hd = np.arctan2(v[:, 1], v[:, 0])
            heading[:, k] = np.where(spd > WALK_OFF, hd, np.nan)
            walking[:, k] = state & ~bad
            good = ~bad
            # bouts: runs of constant state inside good stretches, censored ends dropped
            for a, b in _runs(good):
                st = state[a:b]
                if b - a < 3:
                    continue
                ch = np.where(np.diff(st.astype(int)) != 0)[0] + 1
                bounds = np.r_[0, ch, len(st)]
                for i in range(1, len(bounds) - 2):
                    dur = t[a + bounds[i + 1]] - t[a + bounds[i]]
                    (walk_b if st[bounds[i]] else stop_b).append(dur)
            w = state & good & (spd > WALK_OFF)
            speeds.append(spd[w])
            L = max(1, int(round(TURN_LAG_S / dtm)))
            om = np.full(F, np.nan)
            om[L:] = _wrap(hd[L:] - hd[:-L]) / np.maximum(t[L:] - t[:-L], 1e-3)
            wl = w.copy()
            wl[L:] &= w[:-L]
            wl[:L] = False
            wo = wl & np.isfinite(om)
            omegas.append(om[wo])
            for a, b in _runs(w):
                if b - a > 10:
                    sp_segs.append(spd[a:b])
                    seg = om[a:b]
                    seg = seg[np.isfinite(seg)]
                    if len(seg) > 10:
                        om_segs.append(seg)
        for i in range(0, F, 2):
            ok = np.isfinite(pos[i, :, 0])
            if ok.sum() >= 2:
                frames_social.append((pos[i, ok], heading[i, ok], walking[i, ok]))
        say(f"  {os.path.basename(os.path.dirname(p)) if p.endswith('.h5') else os.path.basename(p)}: {n} flies, {t[-1] - t[0]:.0f} s")
    if not used:
        raise ValueError("no usable sessions")
    dt = float(np.median(dts))
    speeds = np.concatenate(speeds)
    omegas = np.concatenate(omegas)
    qs = np.linspace(0, 1, NQ)

    def qtile(a, lo=0.0, hi=1.0):
        """Quantiles of the finite values of ``a`` at ``qs``, after clipping to its ``lo``/``hi`` quantiles."""
        a = np.asarray(a, float)
        a = a[np.isfinite(a)]
        return np.quantile(np.clip(a, np.quantile(a, lo), np.quantile(a, hi)), qs).tolist()

    walk_frac = float(np.mean(np.concatenate([w.ravel() for _, _, w in frames_social]))) if frames_social else 0.5
    edges = np.asarray(SOCIAL_EDGES)
    data_soc = measure(frames_social, edges)
    params: Dict[str, Any] = {
        "name": name,
        "kind": "flyclops-zero fly model",
        "version": 1,
        "fitted": datetime.datetime.now().isoformat(timespec="seconds"),
        "source": {"n_sessions": len(used), "fly_hours": fly_s / 3600, "frame_dt_s": dt, "sessions": used,
                   "arena_radius_mm": float(np.median(radii))},
        "walk_bout_q": qtile(walk_b, 0, 0.995),
        "stop_bout_q": qtile(stop_b, 0, 0.995),
        "speed_q": qtile(speeds, 0.0, 0.995),
        "omega_q": qtile(omegas, 0.005, 0.995),
        "speed_tau_s": _tau(sp_segs, dt),
        "omega_tau_s": max(_tau(om_segs, dt), TURN_LAG_S / 2),
        "turn_lag_s": TURN_LAG_S,
        "walk_bout_scale": 1.0,
        "walk_fraction": walk_frac,
        "radius_frac_q": qtile(np.concatenate(rfrac), 0, 1),
        "social": {"bin_edges_mm": SOCIAL_EDGES, "heading_gain": [0.0] * (len(edges) - 1), "stop_hazard": [0.0] * (len(edges) - 1),
                   "data_approach": np.nan_to_num(data_soc["approach"]).tolist(), "data_stop_fraction": np.nan_to_num(data_soc["stop_fraction"]).tolist(),
                   "data_n": data_soc["n"].tolist()},
    }
    model = FlyModel(params)
    # ---- tune the social terms by simulation
    n_sim = int(np.median(n_flies))
    R = float(np.median(radii))
    usable = data_soc["n"] > 300
    gain = np.zeros(len(edges) - 1)
    hazard = np.zeros(len(edges) - 1)
    # joint tuning of the walk-bout scale (overall walking fraction), the social heading gain
    # (approach) and the stop/start hazard (stopped fraction), per neighbour-distance bin;
    # damped updates on long simulations, final values averaged over the last iterations
    odds = lambda f: f / max(1 - f, 1e-3)  # noqa: E731
    hist = []
    for it in range(calib_iters):
        params["social"]["heading_gain"] = gain.tolist()
        params["social"]["stop_hazard"] = hazard.tolist()
        frames = simulate_frames(model, n_sim, R, tune_sim_s, dt=0.05, seed=seed + it)
        sim = measure(frames, edges)
        wf = float(np.mean(np.concatenate([w for _, _, w in frames])))
        da = np.nan_to_num(data_soc["approach"] - sim["approach"])
        ds = np.nan_to_num(data_soc["stop_fraction"] - sim["stop_fraction"])
        params["walk_bout_scale"] *= float(np.clip((odds(walk_frac) / max(odds(wf), 1e-3)) ** 0.7, 0.7, 1.4))
        gain = np.where(usable, np.clip(gain + 3.0 * da, -6, 6), 0.0)
        hazard = np.where(usable, np.clip(hazard + 0.4 * ds, -2.0, 2.0), 0.0)
        hist.append((params["walk_bout_scale"], gain.copy(), hazard.copy()))
        say(f"  fit {it + 1}/{calib_iters}: walking {wf:.3f} (data {walk_frac:.3f}), |approach err| {np.mean(np.abs(da[usable])):.3f}, "
            f"|stop err| {np.mean(np.abs(ds[usable])):.3f}")
    last = hist[-max(1, calib_iters // 3):]
    params["walk_bout_scale"] = float(np.mean([h[0] for h in last]))
    gain = np.mean([h[1] for h in last], axis=0)
    hazard = np.mean([h[2] for h in last], axis=0)
    params["social"]["heading_gain"] = gain.tolist()
    params["social"]["stop_hazard"] = hazard.tolist()
    # ---- report: data vs model
    frames = simulate_frames(model, n_sim, R, report_sim_s, dt=0.05, seed=seed + 99)
    sim = measure(frames, edges)
    pos = np.concatenate([p for p, _, _ in frames])
    walk = np.concatenate([w for _, _, w in frames])
    data_r = np.concatenate(rfrac)
    params["report"] = {
        "walk_fraction": {"data": walk_frac, "model": float(walk.mean())},
        "median_walk_speed_mm_s": {"data": float(np.median(speeds))},
        "near_wall_fraction_3mm": {"data": float(np.mean(data_r > 1 - 3 / R)), "model": float(np.mean(np.hypot(pos[:, 0], pos[:, 1]) > R - 3))},
        "approach_by_bin": {"data": np.nan_to_num(data_soc["approach"]).round(3).tolist(), "model": np.nan_to_num(sim["approach"]).round(3).tolist()},
        "stop_fraction_by_bin": {"data": np.nan_to_num(data_soc["stop_fraction"]).round(3).tolist(), "model": np.nan_to_num(sim["stop_fraction"]).round(3).tolist()},
    }
    return model
