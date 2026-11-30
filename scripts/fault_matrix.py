#!/usr/bin/env python
"""Fault-injection matrix on the synthetic camera (hardware-free, ~15 s per cell).

    python scripts/fault_matrix.py [--stages camera,tracker,...] [--faults raise,stop,kill] [--at 6]

For each stage x fault (FCZ_FAULT, see core/runtime.py: raise = exception in the loop,
stop = SIGSTOP (stall: heartbeat timeout, then terminate -> kill), kill = SIGKILL) it runs a
recorded synthetic session and checks: the run ends (failed) and names the stage; no stage
process survives; no /dev/shm ring is left; data.h5 opens without repair; camera.mp4 and
stimulus.mp4 decode up to about the fault. Prints one line per cell and a summary.
"""

from __future__ import annotations

import argparse
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEEP = False
STAGES = ["camera", "tracker", "experiment", "renderer", "recorder_camera", "recorder_stimulus", "logger"]


def alive(pid: int) -> bool:
    """True if process ``pid`` exists and is not a zombie (reads ``/proc/<pid>/stat``)."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split()[2] != "Z"
    except OSError:
        return False


def decode_frames(path: str) -> int:
    """Count the frames OpenCV can decode from the video at ``path``."""
    import cv2

    c = cv2.VideoCapture(path)
    n = 0
    while c.isOpened() and c.read()[0]:
        n += 1
    return n


def cell(stage: str, fault: str, at: float, base: str) -> dict:
    """Run one matrix cell: a 60 s synthetic headless ``strip/gradient_motion`` session under ``base``
    with ``FCZ_FAULT=<stage>:<fault>:<at>``, then check exit code, failure report, leftover
    processes and ``/dev/shm`` rings, ``data.h5`` and both mp4s. Returns a result dict with
    ``problems``; the session folder is deleted when the cell is clean (unless ``--keep``)."""
    d = tempfile.mkdtemp(prefix=f"{stage}_{fault}_", dir=base)
    env = dict(os.environ, FCZ_FAULT=f"{stage}:{fault}:{at}", QT_QPA_PLATFORM="offscreen")
    t0 = time.monotonic()
    # Output to a file, own process group: an orphaned stage (or its ffmpeg) holding a pipe
    # must not hang the matrix; on timeout the whole group is killed and reported.
    out_path = os.path.join(d, "supervisor.out")
    with open(out_path, "w") as fo:
        p = subprocess.Popen([sys.executable, "scripts/run_experiment.py", "strip/gradient_motion", "--camera", "synthetic", "--headless",
                              "--duration", "60", "--data-dir", d, "--set", "postprocess.overlay_speedup=0"],
                             cwd=ROOT, env=env, stdout=fo, stderr=subprocess.STDOUT, start_new_session=True)
        timed_out = False
        try:
            p.wait(timeout=240)
        except subprocess.TimeoutExpired:
            timed_out = True
            p.kill()
            p.wait()
    wall = time.monotonic() - t0
    out = open(out_path, errors="replace").read() + ("\n<<supervisor timed out>>" if timed_out else "")
    sess = (glob.glob(os.path.join(d, "_unassigned", "*")) or [None])[0]
    r = {"stage": stage, "fault": fault, "rc": p.returncode, "wall_s": round(wall, 1), "problems": []}
    if sess is None:
        r["problems"].append("no session folder")
        return r
    pids = {}
    for f in glob.glob(os.path.join(sess, "logs", "*.log")):
        m = re.search(r"stage (\w+) started \(pid (\d+)\)", open(f, errors="replace").read())
        if m:
            pids[m.group(1)] = int(m.group(2))
    if timed_out:
        r["problems"].append("supervisor timed out (240 s)")
    time.sleep(1.0)
    left = [n for n, x in pids.items() if alive(x)]
    if left:
        r["problems"].append(f"stages alive: {left}")
    try:  # never leave a cell's processes behind for the next one
        os.killpg(p.pid, 9)
    except OSError:
        pass
    if glob.glob(f"/dev/shm/fcz_{p.pid}_*"):
        r["problems"].append("shm left")
    if p.returncode == 0:
        r["problems"].append("exit code 0")
    if "run failed" not in out:
        r["problems"].append("not reported as failed")
    if stage not in "".join(l for l in out.replace("\r", "\n").splitlines() if l.strip().startswith("!!")):
        r["problems"].append("stage not named")
    try:
        import h5py

        with h5py.File(os.path.join(sess, "data.h5"), "r") as f:
            r["tracker_rows"] = int(f["tracker_frames"].shape[0]) if "tracker_frames" in f else 0
            vc = int(f["video_camera"].shape[0]) if "video_camera" in f else 0
            vs = int(f["video_stimulus"].shape[0]) if "video_stimulus" in f else 0
        if "repaired" in out:
            r["problems"].append("data.h5 needed repair")
    except Exception as e:
        r["problems"].append(f"data.h5: {e!r}"[:120])
        vc = vs = 0
    for name, rows in (("camera", vc), ("stimulus", vs)):
        path = os.path.join(sess, f"{name}.mp4")
        n = decode_frames(path) if os.path.exists(path) else 0
        r[f"{name}_mp4"] = n
        if n == 0 and rows > 200:
            r["problems"].append(f"{name}.mp4 unreadable ({rows} rows)")
    lines = out.replace("\r", "\n").splitlines()
    r["failure_line"] = next((l.strip() for l in lines if l.strip().startswith("!!")), "")[:150]
    r["events"] = [l.strip()[6:60] for l in lines if l.strip().startswith("event ") and any(k in l for k in ("stale", "gap", "reacq"))]
    if not r["problems"] and not KEEP:
        shutil.rmtree(d, ignore_errors=True)
    else:
        r["dir"] = d
    return r


def main() -> int:
    """Run every ``--stages`` x ``--faults`` cell, print one line per cell and the clean count, and
    optionally write all results to ``--json``. Returns 1 if any cell had problems."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--stages", default=",".join(STAGES))
    ap.add_argument("--faults", default="raise,stop,kill")
    ap.add_argument("--at", type=float, default=6.0)
    ap.add_argument("--json")
    ap.add_argument("--keep", action="store_true", help="keep session folders of clean cells too")
    a = ap.parse_args()
    global KEEP
    KEEP = a.keep
    base = tempfile.mkdtemp(prefix="fault_matrix_")
    rows = []
    for stage in a.stages.split(","):
        for fault in a.faults.split(","):
            r = cell(stage, fault, a.at, base)
            rows.append(r)
            print(f"{stage:18s} {fault:5s} rc={r['rc']} {r['wall_s']:6.1f}s cam.mp4={r.get('camera_mp4', '-'):>5} "
                  f"stim.mp4={r.get('stimulus_mp4', '-'):>5} {'OK' if not r['problems'] else 'PROBLEMS: ' + '; '.join(r['problems'])} | {r.get('failure_line', '')} {r.get('events', '')}",
                  flush=True)
    bad = [r for r in rows if r["problems"]]
    print(f"\n{len(rows) - len(bad)}/{len(rows)} cells clean")
    if a.json:
        with open(a.json, "w") as f:
            json.dump(rows, f, indent=1)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
