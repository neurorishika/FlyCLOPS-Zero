#!/usr/bin/env python
"""The calibration store (``<rig.state_dir>/calibrations``; see calibration/store.py).

    python scripts/calibrations.py list [--all]          # newest first; rejected/superseded only with --all
    python scripts/calibrations.py show [ID]             # default: the active one
    python scripts/calibrations.py activate ID           # experiments use it from the next run
    python scripts/calibrations.py status ID rejected|candidate|superseded [--reason TEXT]
    python scripts/calibrations.py note ID "text"
    python scripts/calibrations.py path [ID]             # print the file path (for scripts)
    python scripts/calibrations.py add FILE --kind imported [--parent ID] [--notes TEXT] [--activate]
    python scripts/calibrations.py migrate [--from calibrations] [--dry-run]   # one-off: repo folder -> store

IDs can be shortened to any unique prefix. Nothing here deletes a calibration: rejected ones stay
in the store, and the migration sets simulated / test files aside in ``_attic/`` for you to delete.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from flyclopszero.calibration.store import CalibrationStore, sha1_of, store_from_config  # noqa: E402
from flyclopszero.utils.config_loader import load_rig_config  # noqa: E402


def _store(create: bool = False) -> CalibrationStore:
    cfg = load_rig_config(ROOT)
    st = store_from_config(cfg)
    if st is None:
        raise SystemExit("config.yaml has no rig.state_dir")
    if not st.exists() and not create:
        raise SystemExit(f"no calibration store at {st.root} (run: scripts/calibrations.py migrate)")
    return st


def _age(created: str) -> str:
    import datetime as dt

    d = (dt.datetime.now() - dt.datetime.fromisoformat(created)).days
    return "today" if d == 0 else f"{d} d ago"


def _last_verify(e) -> str:
    v = (e.get("verifications") or [])[-1:] or None
    if not v:
        return "never verified"
    v = v[0]
    return f"verified {v['time'][:10]}: {'PASS' if v.get('overall_pass') else 'FAIL'}"


def cmd_list(st: CalibrationStore, args) -> None:
    """``list``: print the store's entries newest first (active and candidate only unless ``--all``),
    marking the active one with ``*`` and showing the last verification."""
    active = st.active_id()
    rows = [e for e in reversed(st.entries()) if args.all or e["status"] in ("active", "candidate")]
    if not rows:
        print("(no calibrations" + ("" if args.all else " active or candidate; --all shows the rest") + ")")
    for e in rows:
        mark = "*" if e["id"] == active else " "
        ff = e.get("flatfield") or "-"
        print(f"{mark} {e['id']:28s} {e['status']:10s} {e['created'][:16]}  ff={ff:8s} parent={e.get('parent') or '-':24s} {_last_verify(e)}")
        if e.get("notes"):
            print(f"    {e['notes'].splitlines()[0][:110]}")
    if not args.all:
        n = len(st.entries()) - len(rows)
        if n:
            print(f"({n} superseded / rejected: --all)")


def cmd_show(st: CalibrationStore, args) -> None:
    """``show``: print one entry (default: the active one) as JSON, its file path and its folder contents."""
    e = st.get(args.id or "active")
    print(json.dumps(e, indent=1))
    print(f"\nfile: {st.path(e['id'])}  ({_age(e['created'])}; {_last_verify(e)})")
    d = os.path.join(st.root, e["id"])
    extra = sorted(os.listdir(d))
    print("folder:", ", ".join(extra))


def cmd_activate(st: CalibrationStore, args) -> None:
    """``activate``: make the entry the active calibration in the store (the previous one becomes
    ``superseded``); experiments use it from the next run. ``config.yaml`` is not edited."""
    cid = st.activate(args.id)
    e = st.get(cid)
    print(f"active: {cid} (ROI {e.get('roi_offset')}, experiment exposure {e.get('experiment_exposure_us')} us); used from the next run")


# ---------------------------------------------------------------------- migration
NAME = re.compile(r"^calibration_(\d{8})_(\d{6})(?:_(ff|edges|edge)(?:_(\d{8})_(\d{6}))?)?(_sim)?\.h5$")
# what is known about the old files (from docs/agent/rig-state.md, 2026-11-27..30)
NOTES = {
    "calib.h5": ("imported", "rejected", "legacy calib.h5 (Sep 2025): stale, do not use"),
    "legacy_20260204.h5": ("imported", "superseded", "imported from the legacy rig_config.json (Feb 2026, ROI 268, 12); used by the legacy-parity tests"),
    "calibration_20261127_184613.h5": ("full", "rejected", "arena = coating edge: 3.3 % scale error"),
    "calibration_20261127_184613_edge.h5": ("edges", "rejected", "edges update of 20261127-184613; arena still the coating edge (scale error)"),
    "calibration_20261127_193719.h5": ("full", "superseded", "first wizard run with the machined rim; ROI 256, 8; 9200 us"),
    "calibration_20261127_193719_ff.h5": ("ff", "superseded", "flat-field rebuilt from uniformity_profile (3 mm, glare rejected); power-law model"),
    "calibration_20261127_213028.h5": ("full", "superseded", ""),
    "calibration_20261127_215457.h5": ("full", "superseded", ""),
    "calibration_20261128_142447.h5": ("full", "superseded", "real-rig wizard 2026-11-28; old power-law flat-field through the projector polariser"),
    "calibration_20261130_111311.h5": ("full", "superseded", "real-rig wizard 2026-11-30 (geometry); saved without a flat-field"),
    "calibration_20261130_111311_ff_20261130_113202.h5": ("ff", "superseded", "flat-field after 3 refine rounds: blue 75 % CV 1.21 % (refine kept the last round)"),
    "calibration_20261130_111311_ff_20261130_115414.h5": ("ff", "active", "flat-field, all levels <= 0.54 % CV; blue gradient 1.62 % (> 1.5 %) accepted for now"),
}


def _created(name: str, path: str) -> str:
    import datetime as dt

    m = NAME.match(name)
    if m:
        d, t = (m.group(4), m.group(5)) if m.group(4) else (m.group(1), m.group(2))
        return dt.datetime.strptime(d + t, "%Y%m%d%H%M%S").isoformat()
    m = re.match(r"^legacy_(\d{8})\.h5$", name)  # imported legacy calibration: the date it was made
    if m:
        return dt.datetime.strptime(m.group(1), "%Y%m%d").isoformat()
    return dt.datetime.fromtimestamp(os.path.getmtime(path)).isoformat(timespec="seconds")


def _parent_name(name: str):
    m = NAME.match(name)
    if m and m.group(3):
        return f"calibration_{m.group(1)}_{m.group(2)}.h5"
    return None


def cmd_migrate(st: CalibrationStore, args) -> None:
    """``migrate``: one-off move of the repo's ``calibrations/`` folder into the store. Real ``.h5`` files are
    stored (status from ``NOTES``, parents first) with their wizard logs and verification reports;
    simulated files, ``history/`` copies and unmatched reports are moved to ``_attic/``. ``--dry-run``
    only prints the plan."""
    src = os.path.join(ROOT, args.src) if not os.path.isabs(args.src) else args.src
    dry = args.dry_run
    attic = os.path.join(st.root, "_attic")
    plan = []  # (action, src, detail)
    files = sorted(f for f in os.listdir(src) if f.endswith(".h5"))
    real = [f for f in files if not f.endswith("_sim.h5")]
    # parents first, in time order
    real.sort(key=lambda f: (_parent_name(f) is not None, _created(f, os.path.join(src, f))))
    for f in files:
        if f not in real:
            plan.append(("attic", f, "simulated"))
    for f in real:
        kind, status, note = NOTES.get(f, ("full", "superseded", ""))
        plan.append(("store", f, f"{kind} {status} parent={_parent_name(f) or '-'}"))
    hist = os.path.join(src, "history")
    if os.path.isdir(hist):
        for f in sorted(os.listdir(hist)):
            if not f.endswith(".h5"):
                continue
            o = os.path.join(src, f)
            same = os.path.exists(o) and sha1_of(o) == sha1_of(os.path.join(hist, f))
            plan.append(("attic", f"history/{f}", "identical copy of the stored file" if same else
                         ("DIFFERS from the top-level file" if os.path.exists(o) else "no top-level file (test leftover?)")))
    logs = os.path.join(src, "logs")
    nlogs = len(os.listdir(logs)) if os.path.isdir(logs) else 0
    ver = os.path.join(src, "verification")
    nver = len(os.listdir(ver)) if os.path.isdir(ver) else 0
    for a, f, d in plan:
        print(f"{a:6s} {f:58s} {d}")
    print(f"logs   {nlogs} files -> {st.root}/logs (real) / _attic/logs-sim (simulated); each calibration's wizard log also into its folder")
    print(f"verify {nver} reports -> the checked calibration's verify/ (real) / _attic/verification-sim (simulated)")
    if dry:
        print("\n(dry run: nothing moved)")
        return
    os.makedirs(st.root, exist_ok=True)
    os.makedirs(attic, exist_ok=True)
    # wizard logs that saved each file
    saved_by = {}
    if os.path.isdir(logs):
        for lf in sorted(os.listdir(logs)):
            try:
                txt = open(os.path.join(logs, lf), errors="replace").read()
            except Exception:
                continue
            for m in re.finditer(r"saved (\S+\.h5)", txt):
                saved_by[os.path.basename(m.group(1))] = os.path.join(logs, lf)
    ids = {}
    for a, f, d in plan:
        p = os.path.join(src, f)
        if a == "attic":
            dst = os.path.join(attic, f)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(p, dst)
            continue
        kind, status, note = NOTES.get(f, ("full", "superseded", ""))
        parent = ids.get(_parent_name(f)) if _parent_name(f) else None
        cid = st.add(p, kind, parent=parent, notes=note, log=saved_by.get(f), created=_created(f, p), source_name=f,
                     status="active" if status == "active" else "candidate", move=True)
        if status in ("superseded", "rejected"):
            st.set_status(cid, status, reason="migration (2026-11-30)")
        ids[f] = cid
        print(f"stored {f} -> {cid}")
    # logs
    if os.path.isdir(logs):
        for lf in os.listdir(logs):
            dst = os.path.join(attic, "logs-sim", lf) if "_sim" in lf else os.path.join(st.logs_dir(), lf)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(os.path.join(logs, lf), dst)
    # verification reports
    if os.path.isdir(ver):
        for vf in sorted(os.listdir(ver)):
            p = os.path.join(ver, vf)
            target = None
            if "_sim" not in vf:
                try:
                    target = ids.get(os.path.basename(json.load(open(p)).get("calibration", "")))
                except Exception:
                    target = None
            if target:
                st.add_verification(target, p)
                os.remove(p)  # copied into the entry (add_verification)
                print(f"verify {vf} -> {target}")
            else:
                dst = os.path.join(attic, "verification-sim" if "_sim" in vf else "verification-unmatched", vf)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.move(p, dst)
    print(f"\ndone. active: {st.active_id()}. Set aside for you to delete: {attic}")


def main() -> int:
    """Parse the sub-command and run it on the calibration store from ``config.yaml`` (``rig.state_dir``).
    Only reads and writes the store; no hardware."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list")
    p.add_argument("--all", action="store_true")
    p = sub.add_parser("show")
    p.add_argument("id", nargs="?")
    p = sub.add_parser("activate")
    p.add_argument("id")
    p = sub.add_parser("status")
    p.add_argument("id")
    p.add_argument("status", choices=["rejected", "candidate", "superseded"])
    p.add_argument("--reason", default="")
    p = sub.add_parser("note")
    p.add_argument("id")
    p.add_argument("text")
    p = sub.add_parser("path")
    p.add_argument("id", nargs="?")
    p = sub.add_parser("add")
    p.add_argument("file")
    p.add_argument("--kind", required=True, choices=["full", "edges", "ff", "converted", "imported"])
    p.add_argument("--parent", default=None)
    p.add_argument("--notes", default="")
    p.add_argument("--activate", action="store_true")
    p = sub.add_parser("migrate")
    p.add_argument("--from", dest="src", default="calibrations")
    p.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    st = _store(create=args.cmd in ("migrate", "add"))
    if args.cmd == "list":
        cmd_list(st, args)
    elif args.cmd == "show":
        cmd_show(st, args)
    elif args.cmd == "activate":
        cmd_activate(st, args)
    elif args.cmd == "status":
        st.set_status(args.id, args.status, args.reason)
        print(f"{st.get(args.id)['id']}: {args.status}")
    elif args.cmd == "note":
        st.note(args.id, args.text)
    elif args.cmd == "path":
        print(st.path(args.id or "active"))
    elif args.cmd == "add":
        parent = st.get(args.parent)["id"] if args.parent else None
        cid = st.add(args.file, args.kind, parent=parent, notes=args.notes, status="active" if args.activate else "candidate")
        print(f"stored as {cid}" + (" (ACTIVE)" if args.activate else " (candidate)"))
    elif args.cmd == "migrate":
        cmd_migrate(st, args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
