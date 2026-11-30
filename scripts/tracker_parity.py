#!/usr/bin/env python
"""Tracker parity on a recorded legacy session: our FlyTracker vs legacy's stored positions.

    python scripts/tracker_parity.py /home/rutalab/chidera/20260212/<session> [--n-targets 3] [--json out.json]

Runs the tracker over every frame of ``camera.mp4`` (camera timing from the legacy metadata
where available) and compares, at each frame legacy tracked (``metadata.frame_number``),
our positions with legacy's ``position_x/y`` after optimal matching. Reports position error
percentiles, how often our tracks are missing / lost, identity swaps (our id <-> legacy id
mapping changes) and the smoothed-velocity correlation. Hardware-free; used before/after
any tracker change (hot path).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time

import cv2
import h5py
import numpy as np
from scipy.optimize import linear_sum_assignment

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from flyclopszero.behavior.tracker import FlyTracker, TrackerParams  # noqa: E402
from flyclopszero.calibration.model import load_calibration  # noqa: E402
from flyclopszero.utils.config_loader import load_rig_config  # noqa: E402


def main() -> int:
    """Track every frame of the session's ``camera.mp4`` with ``FlyTracker``, match our positions to
    legacy's at each legacy-tracked frame, and print the result dict as JSON (also written to
    ``--json``). Reads the session's ``data.h5``; no hardware."""
    ap = argparse.ArgumentParser()
    ap.add_argument("session")
    ap.add_argument("--n-targets", type=int, default=None)
    ap.add_argument("--calibration", default="legacy_20260204.h5", help="store id or file (default: the imported legacy calibration in the store)")
    ap.add_argument("--max-frames", type=int, default=0)
    ap.add_argument("--set", action="append", default=[], help="tracker.<key>=value overrides")
    ap.add_argument("--json")
    a = ap.parse_args()
    os.chdir(ROOT)

    with h5py.File(os.path.join(a.session, "data.h5"), "r") as f:
        leg = f["data"][()]
        meta = f["metadata"][()]
    n = a.n_targets or leg.shape[1]
    fn = meta["frame_number"].astype(np.int64)
    leg_xy = np.stack([leg["position_x"], leg["position_y"]], axis=2)  # (rows, flies, 2)
    leg_v = leg["velocity_smooth"]

    cfg = load_rig_config(ROOT)
    tcfg = dict(cfg.get("tracker", {}))
    for s in a.set:
        k, v = s.split("=", 1)
        try:
            val = json.loads(v)
        except ValueError:
            val = v
        tcfg[k.replace("tracker.", "")] = val
    tcfg["n_targets"] = n
    params = TrackerParams.from_config(tcfg)
    from flyclopszero.calibration.store import store_from_config

    st = store_from_config(cfg)
    cal = load_calibration(st.resolve(a.calibration) if st is not None and st.exists() else a.calibration)
    cap = cv2.VideoCapture(os.path.join(a.session, "camera.mp4"))
    fps = cap.get(cv2.CAP_PROP_FPS) or 100.0
    total = max(int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0), int(fn.max()) + 1 if len(fn) else 0)
    # camera time per frame: interpolate legacy timestamps over their frame numbers
    ts = np.interp(np.arange(total), fn, meta["timestamp"]) if len(fn) > 1 else np.arange(total) / fps
    tr = None
    ours = {}  # frame -> (n, 2) positions, (n,) detected, (n,) speed px/s
    t0 = time.perf_counter()
    want = set(fn.tolist())
    i = 0
    work = []
    reacq = []  # (frame, event)
    while True:
        ok, im = cap.read()
        if not ok or i >= len(ts) or (a.max_frames and i >= a.max_frames):
            break
        g = im[:, :, 0] if im.ndim == 3 else im
        if tr is None:
            tr = FlyTracker(params, g.shape, cal.arena_center_px, cal.arena_radius_px + 2 * cal.px_per_mm)
        w0 = time.perf_counter()
        est, _ = tr.process(np.ascontiguousarray(g), float(ts[i]))
        work.append(time.perf_counter() - w0)
        for ev in getattr(tr, "reacq_events", []):
            reacq.append((i, ev))
        if getattr(tr, "reacq_events", None):
            tr.reacq_events.clear()
        if i in want and tr.initialized:
            ours[i] = (np.array([[e["x_px"], e["y_px"]] for e in est]), np.array([e["detected"] for e in est]),
                       np.array([e["velocity_smooth"] for e in est]), np.array([e["frames_missing"] for e in est]))
        i += 1
    errs, missing, v_ours, v_leg, swaps, lost_long = [], 0, [], [], 0, 0
    prev_map = None
    swap_frames = []
    rows = 0
    for r, f_i in enumerate(fn):
        if f_i not in ours:
            continue
        P, det, vs, fm = ours[f_i]
        L = leg_xy[r]
        okL = np.all(np.isfinite(L), axis=1)
        if not okL.any():
            continue
        rows += 1
        cost = np.linalg.norm(P[:, None, :] - L[None, okL, :], axis=2)
        cost = np.nan_to_num(cost, nan=1e6)
        ri, ci = linear_sum_assignment(cost)
        lidx = np.flatnonzero(okL)
        m = {}
        for a_, b_ in zip(ri, ci):
            if det[a_]:
                errs.append(cost[a_, b_])
                v_ours.append(vs[a_])
                v_leg.append(leg_v[r, lidx[b_]])
                m[int(lidx[b_])] = int(a_)
            else:
                missing += 1
                if fm[a_] > 100:
                    lost_long += 1
        if prev_map is not None:
            sw = [k for k, v in m.items() if k in prev_map and prev_map[k] != v]
            swaps += len(sw)
            if sw:
                swap_frames.append(int(f_i))
        prev_map = {**(prev_map or {}), **m}
    errs = np.array(errs)
    vo, vl = np.array(v_ours), np.array(v_leg)
    ok = np.isfinite(vo) & np.isfinite(vl)
    res = {
        "frames": i, "legacy_rows_compared": rows, "init": bool(tr.initialized) if tr else False,
        "err_px": {q: float(np.percentile(errs, p)) for q, p in (("p50", 50), ("p95", 95), ("p99", 99), ("p999", 99.9))} if len(errs) else {},
        "frac_within_1px": float((errs < 1.0).mean()) if len(errs) else None,
        "frac_far_gt10px": float((errs > 10).mean()) if len(errs) else None,
        "missing_fly_rows": missing, "lost_gt100_frames_rows": lost_long, "id_swaps": swaps, "swap_frames": swap_frames,
        "reacquisitions": len(reacq), "reacquisitions_ambiguous": sum(1 for _, e in reacq if e["ambiguous"]),
        "swaps_within_1s_of_reacquisition": sum(1 for sf in swap_frames if any(0 <= sf - fr <= int(fps) for fr, _ in reacq)),
        "velocity_corr": float(np.corrcoef(vo[ok], vl[ok])[0, 1]) if ok.sum() > 10 else None,
        "work_ms": {"p50": float(np.median(work) * 1e3), "p99": float(np.percentile(work, 99) * 1e3)} if work else {},
        "wall_s": time.perf_counter() - t0,
    }
    print(json.dumps(res, indent=1))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(res, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
