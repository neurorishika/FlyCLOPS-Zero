#!/usr/bin/env python
"""Convert a calibration's old power-law flat-field (before 2026-11-30: exact at full drive
only) to the response-table model the renderer now uses (all drive levels).

    python scripts/convert_flatfield.py <store id | file> [--out F] [--activate]

Stores a NEW calibration (kind ``converted``, parent = the source; the source is never
modified), or writes ``--out``, with
``flatfield_gain`` + ``flatfield_response`` built from the source's own measurement: the
arena-median response at the measured levels (``uniformity_response``) and the per-pixel
full-drive levels of the old flat-field. Exact at full drive (that is what the old one was
verified at), model-based below: the response was measured only from 25 % drive, so the
table is extrapolated as a power law below that. Re-measure uniformity in the wizard for a
measured table and a verification at every level.
"""

from __future__ import annotations

import argparse
import ast
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

# the levels the wizard measured before 2026-11-30 (not stored in those files)
OLD_LEVELS = (0.25, 0.5, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0)


def convert(src: str, out: str) -> dict:
    """Copy calibration ``src`` to ``out`` and add ``flatfield_gain`` + ``flatfield_response`` built
    from its power-law flat-field and measured response; the old flat-field is kept as
    ``flatfield_powerlaw_old``. ``src`` is not modified. Returns the levels, min gains and response
    samples for printing; exits if ``src`` has nothing to convert."""
    import h5py
    import numpy as np

    from flyclopszero.calibration import uniformity as U

    with h5py.File(src, "r") as f:
        if "flatfield_gain" in f:
            raise SystemExit(f"{src} already has the response-table flat-field")
        if "flatfield" not in f or "flatfield_gamma" not in f.attrs:
            raise SystemExit(f"{src} has no flat-field to convert")
        if "uniformity_response" not in f.attrs:
            raise SystemExit(f"{src} has no measured response (uniformity_response); re-measure uniformity instead")
        ff = f["flatfield"][()].astype(np.float32)
        gamma = np.asarray(f.attrs["flatfield_gamma"], float)
        resp = ast.literal_eval(str(f.attrs["uniformity_response"]))
        levels = tuple(np.asarray(f.attrs["uniformity_levels"], float)) if "uniformity_levels" in f.attrs else OLD_LEVELS
    light = [resp[c] for c in U.CHANNELS]
    if any(len(x) != len(levels) for x in light):
        raise SystemExit(f"response has {[len(x) for x in light]} values but {len(levels)} levels")
    flat = U.FlatField.from_powerlaw(ff, gamma, levels, light)
    shutil.copyfile(src, out)  # not copy(): a stored source is read-only
    with h5py.File(out, "a") as f:
        f.create_dataset("flatfield_gain", data=flat.gain.astype(np.float32), compression="gzip", compression_opts=4)
        f.create_dataset("flatfield_response", data=flat.response.astype(np.float32))
        # keep the old model for provenance, under names the loader does not use
        f.move("flatfield", "flatfield_powerlaw_old")
        f.attrs["flatfield_powerlaw_old_gamma"] = gamma
        del f.attrs["flatfield_gamma"]
        f.attrs["flatfield_note"] = (f"converted from the power-law flat-field of {os.path.basename(src)} by scripts/convert_flatfield.py; "
                                     f"response measured at {min(levels):g}-1.0 drive (power law below); exact at full drive, "
                                     "model-based below: re-measure uniformity for a verified table")
        f.attrs["source_file"] = src
    g = flat.gain
    return {"levels": levels, "gain_min": [float(g[..., c].min()) for c in range(3)],
            "response_at": {lv: [round(float(U.lut_eval(flat.response[c], lv)), 4) for c in range(3)] for lv in (0.1, 0.25, 0.5, 0.75)}}


def main() -> int:
    """Resolve the calibration (store id or file), convert it, and either write ``--out`` or add the
    result to the calibration store as a ``converted`` entry (active with ``--activate``). No hardware."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("calibration", help="store id or file")
    ap.add_argument("--out", default=None, help="write a file here instead of storing a new calibration")
    ap.add_argument("--activate", action="store_true", help="make the converted calibration the active one")
    args = ap.parse_args()
    os.chdir(ROOT)
    import tempfile

    from flyclopszero.calibration.store import sha1_of, store_from_config
    from flyclopszero.utils.config_loader import load_rig_config

    store = store_from_config(load_rig_config(ROOT))
    store = store if store is not None and store.exists() else None
    src = store.resolve(args.calibration) if store is not None else args.calibration
    if args.out:
        out = args.out
        if os.path.exists(out):
            raise SystemExit(f"{out} exists; not overwriting")
    else:
        if store is None:
            raise SystemExit("no calibration store (rig.state_dir): give --out")
        out = os.path.join(tempfile.mkdtemp(dir=store.root, prefix=".incoming-"), "converted.h5")
    info = convert(src, out)
    print(f"  min gain (r, g, b): {[round(x, 3) for x in info['gain_min']]}")
    for lv, v in info["response_at"].items():
        print(f"  response at {lv:g} drive (r, g, b): {v}")
    if args.out:
        print(f"wrote {out}")
        return 0
    parent = store.find_sha1(sha1_of(src))
    cid = store.add(out, "converted", parent=parent["id"] if parent else None, move=True, status="active" if args.activate else "candidate",
                    notes="power-law flat-field converted to the response-table model (scripts/convert_flatfield.py)")
    os.rmdir(os.path.dirname(out))
    print(f"stored as {cid}" + (" (ACTIVE)" if args.activate else " (candidate; scripts/calibrations.py activate " + cid + ")"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
