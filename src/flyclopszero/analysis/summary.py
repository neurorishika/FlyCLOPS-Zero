"""Post-run session summary: latency percentiles, drops, recording completeness."""

from __future__ import annotations

import json
import os
import re
from typing import Any, Dict

import h5py
import numpy as np

_DROPPED = re.compile(r"log rows dropped: (\d+)")


def _pct(a: np.ndarray) -> Dict[str, float]:
    a = a[np.isfinite(a)]
    if len(a) == 0:
        return {}
    return {k: float(np.percentile(a, q)) for k, q in (("p50", 50), ("p95", 95), ("p99", 99), ("max", 100))}


def summarize_session(session_dir: str) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    path = os.path.join(session_dir, "data.h5")
    lines = []
    with h5py.File(path, "r") as f:
        tables = {k: f[k] for k in f.keys() if isinstance(f[k], h5py.Dataset)}
        out["rows"] = {k: int(v.shape[0]) for k, v in tables.items()}
        if "tracker_frames" in tables:
            tf = tables["tracker_frames"][()]
            ok = tf["t_host_ns"] > 0
            out["tracking_ms"] = _pct((tf["t_track_ns"][ok] - tf["t_host_ns"][ok]) / 1e6)
            out["tracker_frames"] = int(len(tf))
            out["tracker_skipped"] = int(tf["skipped_total"][-1]) if len(tf) else 0
            if (tf["t_cam_ns"] > 0).sum() > 10:
                tc = tf["t_cam_ns"][tf["t_cam_ns"] > 0]
                out["camera_fps"] = float(1e9 / np.median(np.diff(tc)))
        if "render" in tables:
            r = tables["render"][()]
            started = r["t_host_ns"] > 0
            out["frame_to_flip_ms"] = _pct((r["t_flip_ns"][started] - r["t_host_ns"][started]) / 1e6)
            out["logic_to_flip_ms"] = _pct((r["t_flip_ns"][started] - r["t_logic_ns"][started]) / 1e6)
            fi = np.diff(r["t_flip_ns"]) / 1e6
            out["flip_interval_ms"] = _pct(fi)
            med = np.median(fi) if len(fi) else np.nan
            out["missed_vblanks"] = int((fi > 1.5 * med).sum()) if len(fi) else 0
            out["render_frames"] = int(len(r))
        for name in ("camera", "stimulus"):
            k = f"video_{name}"
            if k in tables:
                v = tables[k][()]
                ids = v["frame_id"]
                out[f"{name}_video_frames"] = int(len(v))
                if name == "camera" and len(ids):
                    out["camera_video_missing_ids"] = int(ids[-1] - ids[0] + 1 - len(np.unique(ids)))
        if "events" in tables:
            ev = tables["events"][()]
            out["events"] = [f"{e['source'].decode()}:{e['event'].decode()} {e['data'].decode() if isinstance(e['data'], bytes) else e['data']}" for e in ev]

    # Rows a stage could not hand to the logger (StreamSender never blocks; it counts and
    # logs "log rows dropped: N {...}" at exit). Never silent: summary.json and the text.
    dropped = {}
    log_dir = os.path.join(session_dir, "logs")
    if os.path.isdir(log_dir):
        for fn in sorted(os.listdir(log_dir)):
            if fn.endswith(".log"):
                try:
                    with open(os.path.join(log_dir, fn), errors="replace") as lf:
                        for line in lf:
                            m = _DROPPED.search(line)
                            if m:
                                dropped[fn[:-4]] = dropped.get(fn[:-4], 0) + int(m.group(1))
                except OSError:
                    pass
    out["log_rows_dropped"] = dropped

    def fmt(d):
        return " ".join(f"{k}={v:.1f}" for k, v in d.items()) if d else "n/a"

    lines.append("=" * 72)
    lines.append(f"camera fps (device clock): {out.get('camera_fps', float('nan')):.2f}")
    lines.append(f"tracker: {out.get('tracker_frames', 0)} frames, skipped {out.get('tracker_skipped', 0)} | frame->tracked ms: {fmt(out.get('tracking_ms'))}")
    lines.append(f"render: {out.get('render_frames', 0)} flips, missed vblanks {out.get('missed_vblanks', 0)} | flip interval ms: {fmt(out.get('flip_interval_ms'))}")
    lines.append(f"latency frame-available->flip ms: {fmt(out.get('frame_to_flip_ms'))}")
    lines.append(
        f"video: camera {out.get('camera_video_frames', 0)} frames (missing ids {out.get('camera_video_missing_ids', 'n/a')}), "
        f"stimulus {out.get('stimulus_video_frames', 0)} frames"
    )
    if dropped:
        lines.append(f"!! log rows dropped: {dropped}")
    for e in out.get("events", [])[-8:]:
        lines.append(f"  event {e}")
    lines.append("=" * 72)
    out["text"] = "\n".join(lines)
    with open(os.path.join(session_dir, "summary.json"), "w") as f:
        json.dump({k: v for k, v in out.items() if k != "text"}, f, indent=2)
    return out
