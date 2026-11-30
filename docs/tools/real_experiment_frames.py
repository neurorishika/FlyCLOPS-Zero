"""Real frames per experiment from legacy sessions (docs/assets/experiments/real/).

Usage (repo root): python docs/tools/real_experiment_frames.py LEGACY_ROOT
Finds every legacy session folder LEGACY_ROOT/<day>/<session>/ that holds the legacy script it ran (<legacy_name>.py)
and an overlay_output.mp4, resolves the legacy name to an experiment id, and for the latest such session per id writes
a 1x4 strip of overlay frames (15/40/65/90 % into the run). Read-only on the sessions. Prints a JSON index.
"""
import glob, json, os, sys
import cv2, numpy as np
sys.path.insert(0, "src")
from flyclopszero.experiments.registry import resolve

root = sys.argv[1]; out = "docs/assets/experiments/real"; os.makedirs(out, exist_ok=True)
best = {}
for d in sorted(glob.glob(os.path.join(root, "*", "*", ""))):
    if not os.path.exists(d + "overlay_output.mp4"):
        continue
    for p in glob.glob(d + "*.py"):
        try:
            i = resolve(os.path.basename(p)[:-3], ".")
        except Exception:
            continue
        best[i] = d  # sorted -> latest day wins
index = {}
font = cv2.FONT_HERSHEY_SIMPLEX
for i, d in sorted(best.items()):
    cap = cv2.VideoCapture(d + "overlay_output.mp4"); n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    tiles = []
    for f in (0.15, 0.40, 0.65, 0.90):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(n * f)); ok, im = cap.read()
        if not ok:
            continue
        # legacy overlays store the square camera image anamorphically (e.g. 640x480): resize the whole frame to square
        im = cv2.resize(im, (360, 360), interpolation=cv2.INTER_AREA)
        cv2.rectangle(im, (0, 0), (130, 24), (0, 0, 0), -1)
        cv2.putText(im, f"{int(f*100)}% of run", (6, 17), font, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        tiles.append(im)
    if len(tiles) < 2:
        continue
    gap = np.full((360, 6, 3), 255, np.uint8)
    row = tiles[0]
    for t in tiles[1:]:
        row = np.hstack([row, gap, t])
    name = i.replace("/", "__") + ".png"; cv2.imwrite(os.path.join(out, name), row)
    sess = os.path.relpath(d, root).rstrip("/")
    index[i] = {"image": name, "date": sess.split("/")[-1][-16:-6], "session": sess.split("/")[-1]}
print(json.dumps(index, indent=1))
