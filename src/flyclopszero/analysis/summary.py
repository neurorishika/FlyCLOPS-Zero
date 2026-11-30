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


def repair_h5(path: str) -> str:
    """'' if ``path`` opens; else clear a stale "open for write" superblock flag (files from
    before the v108 format, logger SIGKILLed) with ``h5clear -s`` and say so."""
    try:
        with h5py.File(path, "r"):
            return ""
    except OSError as e:
        if "already open for write" not in str(e):
            raise
    import shutil
    import subprocess
    import sys

    exe = shutil.which("h5clear") or next((p for p in (os.path.join(os.path.dirname(sys.executable), "h5clear"),
                                                       os.path.expanduser("~/mambaforge/bin/h5clear")) if os.path.exists(p)), None)
    if exe is None:
        raise OSError(f"{path}: left open for write by a crashed writer, and h5clear is not available")
    subprocess.run([exe, "-s", path], check=True, capture_output=True)
    return "h5clear -s"


def _camera_clock(session_dir: str):
    """logs/camera_clock.json (two latch syncs) -> offsets at camera times, or None."""
    try:
        with open(os.path.join(session_dir, "logs", "camera_clock.json")) as f:
            c = json.load(f)
        pts = [c[k] for k in ("start", "end") if c.get(k)]
        if not pts:
            return None
        cam = np.array([p["t_host_ns"] - p["offset_ns"] for p in pts], np.float64)
        offs = np.array([p["offset_ns"] for p in pts], np.float64)
        if len(pts) == 2 and not cam[1] > cam[0]:  # camera clock reset between the syncs: use the start only
            cam, offs, pts = cam[:1], offs[:1], pts[:1]
        drift = float((offs[-1] - offs[0]) / (cam[-1] - cam[0]) * 1e6) if len(pts) == 2 and cam[-1] > cam[0] else 0.0
        return {"cam_ns": cam, "offset_ns": offs, "rtt_us": [p["rtt_ns"] / 1e3 for p in pts], "drift_ppm": drift}
    except (OSError, ValueError, KeyError):
        return None


def summarize_session(session_dir: str) -> Dict[str, Any]:
    """Compute a finished session's latency, drop and recording statistics and write ``summary.json``.

    Reads ``data.h5`` (repairing a stale write flag first, :func:`repair_h5`),
    ``logs/camera_clock.json`` and the ``log rows dropped`` lines of ``logs/*.log``. Times are in ms
    as ``{p50, p95, p99, max}`` dicts: frame -> tracked, frame available -> flip, logic -> flip,
    flip interval, and, with the camera clock sync, exposure start -> host and fly-state age at the
    experiment update. Counts: rows per table, rejected rows, tracker frames and skips, missed
    vblanks (flip interval > 1.5 x median), video frames and missing camera ids, events.

    :returns: the summary dict, also written to ``summary.json`` without its ``text`` entry (the
        printable report).
    """
    out: Dict[str, Any] = {}
    path = os.path.join(session_dir, "data.h5")
    lines = []
    repaired = repair_h5(path)
    if repaired:
        out["data_h5_repaired"] = repaired
        lines.append(f"!! data.h5 was left open for write by a crashed logger; repaired ({repaired})")
    with h5py.File(path, "r") as f:
        tables = {k: f[k] for k in f.keys() if isinstance(f[k], h5py.Dataset)}
        out["rows"] = {k: int(v.shape[0]) for k, v in tables.items() if not k.startswith("_")}
        if "_rejected" in tables:  # rows that did not fit their table (kept whole as JSON)
            rj = tables["_rejected"]["table"][()]
            names, counts = np.unique([t.decode() if isinstance(t, bytes) else t for t in rj], return_counts=True)
            out["rows_rejected"] = {str(n): int(c) for n, c in zip(names, counts)}
        if "tracker_frames" in tables:
            tf = tables["tracker_frames"][()]
            ok = tf["t_host_ns"] > 0
            out["tracking_ms"] = _pct((tf["t_track_ns"][ok] - tf["t_host_ns"][ok]) / 1e6)
            out["tracker_frames"] = int(len(tf))
            out["tracker_skipped"] = int(tf["skipped_total"][-1]) if len(tf) else 0
            if (tf["t_cam_ns"] > 0).sum() > 10:
                tc = tf["t_cam_ns"][tf["t_cam_ns"] > 0]
                out["camera_fps"] = float(1e9 / np.median(np.diff(tc)))
                sync = _camera_clock(session_dir)
                if sync is not None:  # exposure start (camera clock, synced) -> frame in host memory
                    okc = (tf["t_cam_ns"] > 0) & ok
                    tcam = tf["t_cam_ns"][okc].astype(np.float64)
                    off = np.interp(tcam, sync["cam_ns"], sync["offset_ns"])
                    out["exposure_start_to_host_ms"] = _pct((tf["t_host_ns"][okc] - (tcam + off)) / 1e6)
                    out["camera_clock"] = {"rtt_us": sync["rtt_us"], "drift_ppm": sync["drift_ppm"]}
                    if "experiment_frames" in tables and "t_cam_ns" in tables["experiment_frames"].dtype.names:
                        ef = tables["experiment_frames"][()]
                        okf = ef["t_cam_ns"] > 0
                        tce = ef["t_cam_ns"][okf].astype(np.float64)
                        offe = np.interp(tce, sync["cam_ns"], sync["offset_ns"])
                        # how old the fly positions were when the experiment decided (exposure start -> update)
                        out["fly_state_age_ms"] = _pct((ef["t_logic_ns"][okf] - (tce + offe)) / 1e6)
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
        """Format a dict of numbers as ``key=value`` pairs (one decimal), or ``n/a`` if empty."""
        return " ".join(f"{k}={v:.1f}" for k, v in d.items()) if d else "n/a"

    lines.append("=" * 72)
    lines.append(f"camera fps (device clock): {out.get('camera_fps', float('nan')):.2f}")
    lines.append(f"tracker: {out.get('tracker_frames', 0)} frames, skipped {out.get('tracker_skipped', 0)} | frame->tracked ms: {fmt(out.get('tracking_ms'))}")
    lines.append(f"render: {out.get('render_frames', 0)} flips, missed vblanks {out.get('missed_vblanks', 0)} | flip interval ms: {fmt(out.get('flip_interval_ms'))}")
    lines.append(f"latency frame-available->flip ms: {fmt(out.get('frame_to_flip_ms'))}")
    if out.get("fly_state_age_ms"):
        lines.append(f"fly state age at experiment update (exposure start -> update) ms: {fmt(out['fly_state_age_ms'])}")
    if out.get("exposure_start_to_host_ms"):
        lines.append(f"camera exposure start->frame available ms: {fmt(out['exposure_start_to_host_ms'])} (clock sync {out['camera_clock']})")
    lines.append(
        f"video: camera {out.get('camera_video_frames', 0)} frames (missing ids {out.get('camera_video_missing_ids', 'n/a')}), "
        f"stimulus {out.get('stimulus_video_frames', 0)} frames"
    )
    if dropped:
        lines.append(f"!! log rows dropped: {dropped}")
    if out.get("rows_rejected"):
        lines.append(f"!! rows that did not fit their table (in data.h5 _rejected): {out['rows_rejected']}")
    for e in out.get("events", [])[-8:]:
        lines.append(f"  event {e}")
    lines.append("=" * 72)
    out["text"] = "\n".join(lines)
    with open(os.path.join(session_dir, "summary.json"), "w") as f:
        json.dump({k: v for k, v in out.items() if k != "text"}, f, indent=2)
    return out
