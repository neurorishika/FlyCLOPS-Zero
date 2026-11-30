"""Bake a fly-behaviour model for the experiment simulator from recorded tracking.

    python scripts/bake_fly_model.py                                   # default: legacy darkness sessions
    python scripts/bake_fly_model.py /mnt/sda1/FlyCLOPS-data/<dataset>/<group>/*/ --name "OrcoCsChr baseline" --out assets/fly_models/orco.json

Inputs are session folders (or data.h5 files): FlyCLOPS-Zero sessions or legacy
FlyProjection sessions. Prefer stimulus-free recordings (darkness) for a baseline: the
model reproduces locomotion and social spacing, not stimulus responses.
"""

import argparse
import glob
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from flyclopszero.sim.bake import bake  # noqa: E402

DEFAULT_SESSIONS = "/home/rutalab/chidera/*/*darkness*/data.h5"


def main() -> int:
    """Fit a fly model from the given sessions (default: the legacy darkness recordings) with
    ``flyclopszero.sim.bake.bake`` and save it as JSON to ``--out``. No hardware."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("sessions", nargs="*", help=f"session folders / data.h5 files (default: {DEFAULT_SESSIONS})")
    ap.add_argument("--name", default="darkness baseline (legacy recordings)")
    ap.add_argument("--out", default=os.path.join(ROOT, "assets", "fly_models", "darkness_baseline.json"))
    ap.add_argument("--iters", type=int, default=15, help="tuning iterations (walking fraction + social terms)")
    args = ap.parse_args()
    paths = args.sessions or sorted(glob.glob(DEFAULT_SESSIONS))
    paths = [p for pat in paths for p in (sorted(glob.glob(pat)) or [pat])]
    print(f"baking from {len(paths)} sessions")
    model = bake(paths, name=args.name, calib_iters=args.iters)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    model.save(args.out)
    print(model.describe())
    print(json.dumps(model.params["report"], indent=1))
    print(f"saved {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
