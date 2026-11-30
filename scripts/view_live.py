"""Live tracking view of a running session (legacy ``--display``).

The run console (scripts/run_experiment.py) shows this view built in; this script is for
attaching from another screen or to a --metadata / test run.

    python scripts/view_live.py              # attach to the newest running session
    python scripts/view_live.py --session <data_dir>/<dataset>/<group>/<run_tag>

Shows the tracker debug image (foreground mask in red, fly ids and headings) published
every ``tracker.debug_every`` frames. Read-only: it never slows the pipeline down.
"""

import argparse
import glob
import json
import os
import sys

import cv2
import numpy as np
import zmq

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
from flyclopszero.core.bus import LatestSubscriber  # noqa: E402


def main():
    """Attach to the newest (or ``--session``) running session via its ``logs/addresses.json`` and
    show its tracker debug image in an OpenCV window until q / Esc. Touches no hardware."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--session", default=None)
    ap.add_argument("--data-dir", default=None, help="default: config.yaml data_dir")
    ap.add_argument("--size", type=int, default=900)
    args = ap.parse_args()
    if args.data_dir is None:
        sys.path.insert(0, os.path.join(ROOT, "src"))
        from flyclopszero.utils.config_loader import load_rig_config

        dd = load_rig_config(ROOT).get("data_dir", "data")
        args.data_dir = dd if os.path.isabs(dd) else os.path.join(ROOT, dd)
    session = args.session or max([p for depth in (1, 2, 3) for p in glob.glob(os.path.join(args.data_dir, *["*"] * depth, "logs", "addresses.json"))], key=os.path.getmtime, default=None)
    if session is None:
        print("no session found")
        return 1
    addr_file = session if session.endswith(".json") else os.path.join(session, "logs", "addresses.json")
    addresses = json.load(open(addr_file))
    print(f"attaching to {os.path.dirname(os.path.dirname(addr_file))}")
    sub = LatestSubscriber(zmq.Context(), addresses["debug"])
    cv2.namedWindow("FlyCLOPS-Zero tracking", cv2.WINDOW_NORMAL)
    cv2.resizeWindow("FlyCLOPS-Zero tracking", args.size, args.size)
    while True:
        msg = sub.poll(500)
        if msg is not None:
            img = cv2.imdecode(np.frombuffer(msg["jpeg"], np.uint8), cv2.IMREAD_COLOR)
            cv2.putText(img, f"frame {msg['frame_id']}", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 255, 255), 2)
            cv2.imshow("FlyCLOPS-Zero tracking", img)
        if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
            break
    return 0


if __name__ == "__main__":
    sys.exit(main())
