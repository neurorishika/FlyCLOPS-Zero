"""Replay recorded legacy FlyProjection trail sessions through the FlyCLOPS-Zero paradigm code.

    python -m experiments.trail.legacy_parity <legacy_session_dir> [--calibration ID|FILE]

Checks (legacy logged everything needed except the encounter timers, which are rebuilt from
the logged state sequence with the legacy rules):

A. Lasso generation: at every frame where legacy created a lasso, ``make_lasso`` fed the
   logged estimate must produce the same path (legacy stored it as uint16 camera px).
B. One-step state prediction: from the logged state at frame i-1 (+ rebuilt timer) and the
   inputs at frame i, ``TrailTask.step`` must reproduce the logged ``intask``/``engagement``.
   The legacy "red under the fly" pixel value is injected, so this tests the logic.
C. Geometry vs pixel readback: how often FlyCLOPS-Zero's geometric on-stimulus test agrees
   with legacy's previous-frame pixel readback (differences = one-frame lag + edges).
"""

from __future__ import annotations

import argparse
import glob
import os
import re
from dataclasses import dataclass

import h5py
import numpy as np

from flyclopszero.calibration.model import load_calibration
from flyclopszero.experiments.base import Fly
from experiments.trail.task import LassoParams, TrailFlyState, TrailTask, make_lasso


@dataclass
class SessionParams:
    """Trail parameters of a legacy session (:func:`session_params`): ring radius and width
    (mm), surround mode, lasso on/off and the ``TrailTask`` task rule.
    """

    radius_mm: float
    width_mm: float
    surround: bool
    lasso: bool
    task_rule: str = "closed_loop"


def session_params(session_dir: str) -> SessionParams:
    """Read the trail parameters from the legacy script saved in ``session_dir`` (first ``*.py``).

    Radius and width from ``actual_radius`` / ``actual_thickness`` (default 50 / 5), surround
    from the file name, lasso from an ``attempt_engagement`` call, and the task rule from
    the in-task leave condition.
    """
    py = glob.glob(os.path.join(session_dir, "*.py"))
    src = open(py[0]).read() if py else ""
    name = os.path.basename(py[0]) if py else ""

    def num(var, default):
        m = re.search(rf"^{var}\s*=\s*([0-9.]+)", src, re.M)
        return float(m.group(1)) if m else default

    lasso = bool(re.search(r"^\s*path = attempt_engagement\(", src, re.M))
    rule = "closed_loop" if re.search(r"thickness\s*/\s*2\s*\+\s*task_boundary", src) else "timer"
    return SessionParams(num("actual_radius", 50.0), num("actual_thickness", 5.0), "surround" in name, lasso, rule)


def load_session(session_dir: str):
    """The legacy ``data.h5`` arrays ``(data, metadata)``: frames x flies records, and per-frame metadata."""
    with h5py.File(os.path.join(session_dir, "data.h5"), "r") as f:
        return f["data"][()], f["metadata"][()]


def run(session_dir: str, calibration: str = "legacy_20260204.h5", max_frames: int = None) -> dict:
    """Run checks A-C (see the module docstring) on one legacy session.

    :param calibration: calibration (store id, original file name or file) that converts
        the legacy px to mm; default the imported Feb-2026 legacy calibration.
    :param max_frames: use only the first ``max_frames`` frames.
    :returns: session parameters, counts and agreement fractions
        (``lasso_reproduced_within_1px``, ``onestep_intask_agree``,
        ``onestep_engagement_agree``, ``geometry_vs_pixel_agree``) and up to 10
        ``examples_of_mismatch``.
    """
    from flyclopszero.calibration.store import resolve_calibration

    cal = load_calibration(resolve_calibration(calibration))  # store id, original file name, or a file
    sp = session_params(session_dir)
    data, meta = load_session(session_dir)
    if max_frames:
        data, meta = data[:max_frames], meta[:max_frames]
    names = data.dtype.names
    n_frames, n_flies = data.shape
    mmpp = cal.mm_per_px
    c = cal.arena_center_px
    t = meta["timestamp"].astype(float).copy()
    # Legacy skipped saving during burn-in (one row, then a ~60 s gap); its timers advanced in
    # ~50 ms loop steps. Collapse such gaps to one median frame interval.
    dts = np.diff(t)
    med = float(np.median(dts)) if len(dts) else 0.05
    big = np.r_[False, dts > 1.0]
    t = t - np.cumsum(np.where(big, np.r_[0.0, dts] - med, 0.0))
    lp = LassoParams()
    w2 = sp.width_mm / 2
    has_eng = "engagement" in names
    red_key = "red_at_position" if "red_at_position" in names else ("surround_color_r" if "surround_color_r" in names else None)

    def fly_at(i, k):
        r = data[i, k]
        x, y = (r["position_x"] - c[0]) * mmpp, (r["position_y"] - c[1]) * mmpp
        valid = np.isfinite(x) and not (r["position_x"] == 0 and r["position_y"] == 0)
        return Fly(id=k, x=x if valid else np.nan, y=y if valid else np.nan, detected=valid, speed=r["velocity"] * mmpp,
                   direction=r["direction"], angular_velocity_smooth=r["angular_velocity_smooth"])

    def path_mm(i, k):
        p = data[i, k]["engagement_path"].astype(float)
        return (p - c) * mmpp

    # rebuild legacy timers from the logged state sequence (legacy rules)
    timer = np.zeros((n_frames, n_flies))
    for k in range(n_flies):
        tm = 0.0
        for i in range(1, n_frames):
            r, rp = data[i, k], data[i - 1, k]
            dt = t[i] - t[i - 1]
            d = r["distance_from_trail"] * mmpp
            red = (r[red_key] > 0) if red_key else False
            if (not rp["intask"]) and d < w2:
                tm = 0.0
            if rp["intask"] or ((not rp["intask"]) and d < w2):
                tm = 0.0 if d < w2 else tm + dt
            else:
                tm = 0.0 if red else tm + dt
            if has_eng and rp["engagement"] and not r["engagement"]:
                tm = 0.0  # disengage reset
            timer[i, k] = tm

    # ---------------------------------------------------------------- A: lasso paths
    a_match, a_total, a_err = 0, 0, []
    if has_eng and sp.lasso:
        for i in range(1, n_frames):
            for k in range(n_flies):
                if data[i - 1, k]["engagement"] or not data[i, k]["engagement"]:
                    continue
                a_total += 1
                others_prev = [path_mm(i - 1, j) for j in range(n_flies) if j != k and data[i - 1, j]["engagement"]]
                others_now = [path_mm(i, j) for j in range(n_flies) if j != k and data[i, j]["engagement"]]
                ours = None
                for others in (others_prev, others_now, []):
                    ours = make_lasso(fly_at(i, k), sp.radius_mm, sp.width_mm, lp, others)
                    if ours is not None:
                        break
                if ours is None:
                    continue
                ours_px = ours / mmpp + c
                err = np.abs(np.floor(ours_px) - data[i, k]["engagement_path"].astype(float)).max()
                a_err.append(err)
                a_match += err <= 1.0

    # ---------------------------------------------------------------- B: one-step states
    b_total = b_intask_ok = b_eng_ok = 0
    mism = []
    for i in range(1, n_frames):
        for k in range(n_flies):
            rp, r = data[i - 1, k], data[i, k]
            if not (np.isfinite(r["position_x"]) and r["distance_from_trail"] != np.inf):
                continue
            task = TrailTask(sp.radius_mm, sp.width_mm, (1, 0, 1), (0, 0, 1), lasso=sp.lasso, lasso_params=lp, mode="surround" if sp.surround else "visible", task_rule=sp.task_rule)
            st = TrailFlyState(in_task=bool(rp["intask"]), engaged=bool(rp["engagement"]) if has_eng else False,
                               path=path_mm(i - 1, k) if has_eng and rp["engagement"] else None, time_since_last_encounter=timer[i - 1, k])
            task.states[k] = st
            for j in range(n_flies):  # other flies' current lassos (for the intersection rule)
                if j != k and has_eng and data[i, j]["engagement"]:
                    task.states[j] = TrailFlyState(engaged=True, path=path_mm(i, j))
            task._last_t = t[i - 1]
            if sp.surround:
                # legacy surround decided with on_trail OR within w/2 of any of the 30 points of the
                # fly's own previous lasso (the logged surround colour is computed after the decision)
                f_now = fly_at(i, k)
                on = abs(np.hypot(f_now.x, f_now.y) - sp.radius_mm) < w2
                if has_eng and rp["engagement"]:
                    on = on or bool(np.min(np.hypot(*(path_mm(i - 1, k) - f_now.pos).T)) < w2)
                red = {k: on}
            else:
                red = {k: bool(r[red_key] > 0)} if red_key else None
            task.step(t[i], [fly_at(i, k)], on_red_override=red, shuffle=False)
            b_total += 1
            ok_t = st.in_task == bool(r["intask"])
            ok_e = (st.engaged == bool(r["engagement"])) if has_eng else True
            b_intask_ok += ok_t
            b_eng_ok += ok_e
            if not (ok_t and ok_e) and len(mism) < 10:
                mism.append((i, k, bool(rp["intask"]), bool(r["intask"]), st.in_task, bool(rp["engagement"]) if has_eng else None, bool(r["engagement"]) if has_eng else None, st.engaged, float(r["distance_from_trail"] * mmpp)))

    # ---------------------------------------------------------------- C: geometry vs pixel readback
    c_total = c_agree = 0
    if red_key and not sp.surround:
        for i in range(1, n_frames):
            for k in range(n_flies):
                r = data[i, k]
                if not np.isfinite(r["position_x"]):
                    continue
                f = fly_at(i, k)
                geo_on = abs(np.hypot(f.x, f.y) - sp.radius_mm) < w2
                if has_eng:
                    from flyclopszero.stimulus.geometry import point_to_polyline_distance

                    for j in range(n_flies):
                        if data[i - 1, j]["engagement"] and point_to_polyline_distance(f.pos, path_mm(i - 1, j)) < w2:
                            geo_on = True
                c_total += 1
                c_agree += geo_on == bool(r[red_key] > 0)

    return {
        "session": session_dir,
        "params": sp.__dict__,
        "frames": int(n_frames),
        "flies": int(n_flies),
        "lasso_created": a_total,
        "lasso_reproduced_within_1px": a_match,
        "lasso_max_err_px_p50": float(np.median(a_err)) if a_err else None,
        "onestep_total": b_total,
        "onestep_intask_agree": b_intask_ok / max(b_total, 1),
        "onestep_engagement_agree": b_eng_ok / max(b_total, 1),
        "geometry_vs_pixel_agree": c_agree / c_total if c_total else None,
        "examples_of_mismatch": mism,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sessions", nargs="+")
    ap.add_argument("--calibration", default="legacy_20260204.h5", help="store id, original file name, or file (default: the imported legacy calibration)")
    ap.add_argument("--max-frames", type=int, default=None)
    a = ap.parse_args()
    for s in a.sessions:
        r = run(s, a.calibration, a.max_frames)
        ex = r.pop("examples_of_mismatch")
        print({k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()})
        for e in ex[:5]:
            print("   mismatch (i, fly, intask_prev, intask_legacy, intask_ours, eng_prev, eng_legacy, eng_ours, dist_mm):", e)
