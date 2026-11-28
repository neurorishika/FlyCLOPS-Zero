"""Overlay video: camera frames with the stimulus that was *on the projector* at that time.

Legacy produced overlay_output.mp4 / speedup.mp4 by blending the two videos frame-by-
frame, which is only correct if both ran at the same nominal rate. Here each camera frame
is paired with the last stimulus frame flipped before the camera frame arrived, using the
timestamps in data.h5 (video_camera / video_stimulus).

    python -m flyclopszero.analysis.overlay <session_dir> [--speedup 20] [--size 1024]
"""

from __future__ import annotations

import argparse
import os
import subprocess

import cv2
import h5py
import numpy as np


def make_overlay(session_dir: str, speedup: int = 1, size: int = 1024, alpha: float = 0.45, out: str = None, codec: str = "h264_nvenc") -> str:
    with h5py.File(os.path.join(session_dir, "data.h5"), "r") as f:
        vc = f["video_camera"][()]
        vs = f["video_stimulus"][()] if "video_stimulus" in f else None
    cam_t = vc["t_host_ns"]
    fps = 1e9 / np.median(np.diff(cam_t)) if len(cam_t) > 1 else 100.0
    out = out or os.path.join(session_dir, "overlay.mp4" if speedup == 1 else f"overlay_x{speedup}.mp4")
    cam = cv2.VideoCapture(os.path.join(session_dir, "camera.mp4"))
    stim = cv2.VideoCapture(os.path.join(session_dir, "stimulus.mp4")) if vs is not None else None
    stim_t = vs["t_host_ns"] if vs is not None else None
    out_fps = fps  # every speedup-th frame at the camera rate => speedup x faster
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{size}x{size}", "-framerate", f"{out_fps:.4f}", "-i", "pipe:0", "-c:v", codec, "-pix_fmt", "yuv420p", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    stim_idx, stim_img = -1, None
    for i in range(len(vc)):
        ok, frame = cam.read()
        if not ok:
            break
        if i % speedup:
            continue
        g = cv2.resize(frame, (size, size), interpolation=cv2.INTER_AREA)
        if stim is not None:
            want = int(np.searchsorted(stim_t, cam_t[i], side="right")) - 1
            while stim_idx < want:
                ok, s = stim.read()
                if not ok:
                    break
                stim_idx += 1
                stim_img = s
            if stim_img is not None and want >= 0:
                s = cv2.resize(stim_img, (size, size), interpolation=cv2.INTER_LINEAR)
                mask = s.max(axis=2, keepdims=True) > 8
                g = np.where(mask, (g * (1 - alpha) + s * alpha).astype(np.uint8), g)
        cv2.putText(g, f"t={(cam_t[i] - cam_t[0]) / 1e9:8.2f}s  frame {vc['frame_id'][i]}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
        p.stdin.write(g.tobytes())
    p.stdin.close()
    p.wait()
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("session_dir")
    ap.add_argument("--speedup", type=int, default=1)
    ap.add_argument("--size", type=int, default=1024)
    a = ap.parse_args()
    print(make_overlay(a.session_dir, a.speedup, a.size))
