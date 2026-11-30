"""Convert a FlyCLOPS-Zero session to the legacy FlyProjection data.h5 layout.

Legacy layout (what analysis/observer.ipynb reads):
  /data      (n_frames, n_targets) structured: id, position_x, position_y [px], velocity,
             velocity_smooth [px/s], angle, angle_smooth, direction, direction_smooth,
             angular_velocity_smooth, time_since_start, + experiment fields
             (engagement, intask, distance_from_trail [px], red/blue/green_at_position [0-255],
             engagement_path [px, uint16], ...)
  /metadata  (n_frames,): timestamp [unix s], frame_number

One legacy row = one experiment update driven by a fresh tracking result. Colour columns
are written in their *correct* channels (legacy stored green under ``blue_at_position``);
pass ``legacy_color_bug=True`` to reproduce the swap for bit-compatible comparisons.
"""

from __future__ import annotations

import json
import os
from typing import Optional

import h5py
import numpy as np

RENAME = {"engaged": "engagement", "in_task": "intask"}
PX_FIELDS = {"distance_from_trail", "distance_from_centerline", "distance_from_center"}


def export_legacy(session_dir: str, out_path: Optional[str] = None, legacy_color_bug: bool = False) -> str:
    """Write the session's tracking and experiment rows in the legacy ``data.h5`` layout (module docstring).

    Reads ``session.json`` (calibration scale and arena centre, ``n_targets``, wall-clock anchor)
    and the ``tracking``, ``experiment`` and ``experiment_frames`` tables of ``data.h5``. One row per
    experiment frame marked ``fresh``, ``n_targets`` columns; flies without a row at that frame keep
    zeros. Distances and ``engagement_path`` are converted from mm to camera px, colour fractions to
    0-255, and ``engaged`` / ``in_task`` renamed to ``engagement`` / ``intask``.

    :param out_path: output file; default ``<session_dir>/data_legacy.h5`` (overwritten).
    :param legacy_color_bug: swap the blue and green columns, as legacy stored them.
    :returns: the path written.
    :raises ValueError: if ``data.h5`` has no ``tracking`` or ``experiment`` table.
    """
    sess = json.load(open(os.path.join(session_dir, "session.json")))
    cal = sess["calibration"]
    px_per_mm = 1.0 / cal["mm_per_px"]
    n_targets = int(sess["config"]["experiment"].get("n_targets", 1))
    wall0 = sess["wall_ns_at_monotonic0"]
    with h5py.File(os.path.join(session_dir, "data.h5"), "r") as f:
        trk = f["tracking"][()] if "tracking" in f else None
        exp = f["experiment"][()] if "experiment" in f else None
        ef = f["experiment_frames"][()]
    if trk is None or exp is None:
        raise ValueError("session has no tracking/experiment rows")
    frames = ef[ef["fresh"]]
    seqs = frames["seq"]
    # index tracking by (frame_id, id)
    tkey = {(int(r["frame_id"]), int(r["id"])): r for r in trk}
    ekey = {(int(r["seq"]), int(r["id"])): r for r in exp}
    exp_fields = [n for n in exp.dtype.names if n not in ("seq", "frame_id", "t", "id")]

    fields = [
        ("id", np.int32), ("position_x", np.float64), ("position_y", np.float64), ("velocity", np.float64),
        ("velocity_smooth", np.float64), ("angle", np.float64), ("angle_smooth", np.float64), ("direction", np.float64),
        ("direction_smooth", np.float64), ("angular_velocity_smooth", np.float64), ("time_since_start", np.float64),
    ]
    extra = []
    for n in exp_fields:
        dt = exp.dtype.fields[n][0]
        name = RENAME.get(n, n)
        if n == "engagement_path":
            extra.append((name, np.uint16, dt.shape))
        elif dt.kind == "S":
            extra.append((name, dt))
        else:
            extra.append((name, dt.base if dt.subdtype else dt) + ((dt.shape,) if dt.subdtype else ()))
    dtype = np.dtype(fields + extra)
    data = np.zeros((len(frames), n_targets), dtype=dtype)
    meta = np.zeros(len(frames), dtype=[("timestamp", np.float64), ("frame_number", np.int32)])
    for i, fr in enumerate(frames):
        meta[i] = ((fr["t_logic_ns"] + wall0) / 1e9, i)
        for k in range(n_targets):
            t = tkey.get((int(fr["frame_id"]), k))
            e = ekey.get((int(fr["seq"]), k))
            row = data[i, k]
            row["id"] = k
            if t is not None:
                row["position_x"], row["position_y"] = t["x_px"], t["y_px"]
                for n in ("velocity", "velocity_smooth", "angle", "angle_smooth", "direction", "direction_smooth", "angular_velocity_smooth"):
                    row[n] = t[n]
            row["time_since_start"] = fr["t"]
            if e is None:
                continue
            for n in exp_fields:
                name = RENAME.get(n, n)
                v = e[n]
                if n == "engagement_path":
                    p = np.asarray(v, dtype=float)
                    pp = p * px_per_mm + np.asarray(cal["arena_center_px"])
                    row[name] = np.where(np.isfinite(pp), np.round(pp), 0).astype(np.uint16)
                elif n in PX_FIELDS:
                    row[name] = v * px_per_mm if np.isfinite(v) else np.inf
                elif n.endswith("_at_position"):
                    row[name] = v * 255.0
                else:
                    row[name] = v
            if legacy_color_bug and "blue_at_position" in dtype.names and "green_at_position" in dtype.names:
                row["blue_at_position"], row["green_at_position"] = row["green_at_position"], row["blue_at_position"]
    out_path = out_path or os.path.join(session_dir, "data_legacy.h5")
    with h5py.File(out_path, "w") as f:
        f.create_dataset("data", data=data)
        f.create_dataset("metadata", data=meta)
        f.attrs["experiment_name"] = sess["experiment"]
        f.attrs["experiment_dir"] = session_dir
        f.attrs["converted_from"] = "FlyCLOPS-Zero"
    return out_path


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("session_dir")
    ap.add_argument("--out")
    ap.add_argument("--legacy-color-bug", action="store_true")
    a = ap.parse_args()
    print(export_legacy(a.session_dir, a.out, a.legacy_color_bug))
