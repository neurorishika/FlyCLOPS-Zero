"""Calibration-wizard screenshots of the CAMERA steps on a real IR frame (docs/assets/screenshots/calib_real/).

The camera steps (1 Setup, 2 Camera position & ROI, 3 Camera focus) only look at the IR-backlit arena, so they can be
shown on a real recording: this wraps ``SimulatedRig`` so its IR view is a real camera frame (with real flies),
placed on the 2472x2064 sensor at the ROI it was recorded with. Projector steps have no real equivalent offline.

Usage (repo root):
  QT_QPA_PLATFORM=offscreen python docs/tools/calib_real_screens.py REAL_CAMERA.mp4 FRAME OFFSET_X OFFSET_Y OUTDIR
e.g. ... /home/rutalab/chidera/20260212/Orco_Gal4_CsChr_s28_trail_2026-02-12_15-45/camera.mp4 3000 268 12 /tmp/cshots
Writes only screenshots + a scratch calibration in OUTDIR (never calibrations/, never config.yaml).
"""
import os, shutil, subprocess, sys

if __name__ == "__main__":
    video, frame, ox, oy, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
    os.makedirs(out, exist_ok=True)
    root = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    boot = os.path.join(out, "_boot.py")
    with open(boot, "w") as f:
        f.write(f'''
import sys, cv2, numpy as np, runpy
sys.argv = ["calibrate.py", "--autotest", {os.path.join(out, "shots")!r}, "--out", {os.path.join(out, "scratch_cal.h5")!r}]
import flyclopszero.calibration.rig as R
cap = cv2.VideoCapture({video!r}); cap.set(cv2.CAP_PROP_POS_FRAMES, {frame}); ok, im = cap.read(); assert ok
g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)
class RecordedRig(R.SimulatedRig):
    def _build(self):
        super()._build()
        sw, sh = self.SENSOR
        ir = np.full((sh, sw), 25.0, np.float32)            # outside the recorded ROI: dark lens surround
        h, w = g.shape; ir[{oy}:{oy}+h, {ox}:{ox}+w] = g      # the real frame at its real ROI
        self.ir_scene = ir * (9000.0 / 8091.0)              # rig model: IR level scales with exposure / 9000 us
        bg = cv2.GaussianBlur(g, (0, 0), 25); d = np.clip(bg - g, 0, 255).astype(np.uint8)
        _, th = cv2.threshold(d, 25, 255, cv2.THRESH_BINARY); n, lab, st, cen = cv2.connectedComponentsWithStats(th)
        c = [i for i in range(1, n) if 60 < st[i, 4] < 3000 and np.hypot(*(cen[i] - np.array([w, h]) / 2)) < 0.47 * w]
        i = max(c, key=lambda i: st[i, 4]); self.focus_object = np.array([cen[i][0] + {ox}, cen[i][1] + {oy}])
R.SimulatedRig = RecordedRig
runpy.run_path({os.path.join(root, "scripts", "calibrate.py")!r}, run_name="__main__")
''')
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    p = subprocess.Popen([sys.executable, boot], cwd=root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    shots = os.path.join(out, "shots")
    import time
    t0 = time.time()
    while p.poll() is None and time.time() - t0 < 300:   # the camera steps are done long before the projector steps
        if os.path.exists(os.path.join(shots, "03_camera_focus.png")):
            time.sleep(1.0); p.kill(); break
        time.sleep(0.5)
    print(p.stdout.read()[-1500:] if p.stdout else "")
    print("shots:", sorted(os.listdir(shots)) if os.path.isdir(shots) else None)
