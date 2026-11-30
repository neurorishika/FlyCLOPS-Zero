"""Manage datasets (projects) and review runs.

    python scripts/datasets.py list [--all]
    python scripts/datasets.py create NAME --experiment EXP [--description TEXT] [--experimenter ID] [--room ROOM]
    python scripts/datasets.py show NAME              # runs + counterbalancing cells
    python scripts/datasets.py review NAME [SESSION]  # post-run form for runs awaiting review (or one run)
    python scripts/datasets.py archive NAME | unarchive NAME
    python scripts/datasets.py reindex NAME           # rebuild runs.csv from the sessions' metadata.json
    python scripts/datasets.py unlock SESSION_DIR     # make a finished session writable (deliberate re-processing)
    python scripts/datasets.py lock SESSION_DIR       # make it read-only again (done automatically after a run)
    python scripts/datasets.py prune-unassigned [--days N] [--dry-run]   # old test runs: drop data.h5 / videos, keep summaries

A dataset is ``<data_dir>/<NAME>/``: ONE experiment, its genotype x manipulation groups,
``dataset.yaml``, ``runs.csv`` and ``<group>/<run_tag>/`` session folders. Archived datasets are hidden
from the run console but kept on disk. The data root is ``config.yaml: data_dir`` (outside the repo;
this rig: /mnt/sda1/FlyCLOPS-data), or ``--data-dir``.
"""

from __future__ import annotations

import argparse
import collections
import os
import sys

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, os.path.join(PROJECT_ROOT, "src"))

from flyclopszero.datasets import schema as S  # noqa: E402
from flyclopszero.datasets.store import DataRoot, run_state  # noqa: E402
from flyclopszero.utils.config_loader import load_rig_config  # noqa: E402


def main() -> int:
    """Parse the sub-command and run it on the data root (``--data-dir`` or ``config.yaml: data_dir``).
    Writes only under the data root (``dataset.yaml``, ``runs.csv``, session files and permissions);
    ``review`` opens the post-run form (Qt). No hardware."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list")
    p.add_argument("--all", action="store_true", help="include archived datasets")
    p = sub.add_parser("create")
    p.add_argument("name")
    p.add_argument("--experiment", required=True, help="the dataset's experiment (id or legacy name); fixed for the dataset")
    p.add_argument("--description", default="")
    p.add_argument("--experimenter", default="")
    p.add_argument("--room", default="")
    for c in ("show", "archive", "unarchive", "reindex"):
        sub.add_parser(c).add_argument("name")
    for c in ("lock", "unlock"):
        sub.add_parser(c).add_argument("session_dir")
    p = sub.add_parser("prune-unassigned", help="test runs older than --days: remove data.h5 / videos / calibration copy")
    p.add_argument("--days", type=float, default=None, help="default: config unassigned_keep_days (14)")
    p.add_argument("--dry-run", action="store_true")
    p = sub.add_parser("review")
    p.add_argument("name")
    p.add_argument("session", nargs="?", help="run tag (folder name); default: all runs awaiting review")
    p.add_argument("--all", action="store_true", help="review every run, not only those awaiting review")
    args = ap.parse_args()
    if getattr(args, "session_dir", None):
        args.session_dir = os.path.abspath(args.session_dir)  # before the chdir below

    os.chdir(PROJECT_ROOT)
    rig = load_rig_config()
    root = DataRoot(args.data_dir or rig.get("data_dir", "data"))

    if args.cmd in ("lock", "unlock"):
        from flyclopszero.datasets.store import lock_session, unlock_session

        n = (lock_session if args.cmd == "lock" else unlock_session)(args.session_dir)
        print(f"{args.cmd}ed {n} files in {args.session_dir}" + (" (metadata.json stays writable)" if args.cmd == "lock" else ""))
        return 0
    if args.cmd == "prune-unassigned":
        from flyclopszero.datasets.store import prune_unassigned

        days = args.days if args.days is not None else float(rig.get("unassigned_keep_days", 14) or 0)
        rep = prune_unassigned(root.unassigned_dir, days, dry_run=args.dry_run)
        for r in rep["pruned"]:
            print(f"{'would prune' if args.dry_run else 'pruned'} {r['session']}: {', '.join(r['files'])} ({r['bytes'] / 1e6:.0f} MB)")
        print(f"{len(rep['pruned'])} run(s), {rep['freed_bytes'] / 1e9:.2f} GB{' (dry run)' if args.dry_run else ''}; kept: "
              f"{rep['kept_named']} named, {rep['kept_recent']} newer than {days:g} d, {rep['skipped_unfinished']} unfinished")
        return 0
    if args.cmd == "list":
        dss = root.datasets(include_archived=args.all)
        if not dss:
            print(f"no datasets in {root.path}")
        for ds in dss:
            s = ds.summary()
            print(f"{ds.name:32s} {ds.experiment:44s} {'[archived] ' if ds.archived else ''}{s['runs']:4d} runs  {s['included']:4d} included  {s['rejected']:3d} rejected"
                  + (f"  {s['awaiting_review']} awaiting review" if s["awaiting_review"] else "") + (f"  | {ds.description}" if ds.description else ""))
        return 0
    if args.cmd == "create":
        from flyclopszero.experiments.registry import resolve

        ds = root.create(args.name, resolve(args.experiment, PROJECT_ROOT), args.description,
                         {"experimenter": args.experimenter, "room": args.room}, created_by=args.experimenter)
        print(f"created {ds.path}")
        return 0

    ds = root.dataset(args.name)
    if args.cmd in ("archive", "unarchive"):
        ds.set_archived(args.cmd == "archive")
        print(f"{ds.name}: {ds.info['status']}")
    elif args.cmd == "reindex":
        print(ds.write_index())
    elif args.cmd == "show":
        runs = ds.runs()
        print(f"{ds.name}: {ds.experiment}\n{ds.description}\n{ds.path}\ngroups: {', '.join(ds.groups) or 'none'}\n")
        for m in runs:
            p, post = m["pre"], m.get("post") or {}
            st = run_state(m)
            order = " ".join(((m.get("balance") or {}).get("order") or {}).get("order") or [])
            why = f" ({post.get('rejection_category')}: {post.get('rejection_reason')})" if st == "rejected" else ""
            print(f"  {p.get('run_tag', os.path.basename(m['_session_dir'])):55s} {m['experiment']:50s} {S.group_label(p):20s} {p.get('sex'):6s} "
                  f"{(m.get('run') or {}).get('status', ''):9s} {st}{why}" + (f"  [{order}]" if order else ""))
        cells = collections.defaultdict(lambda: collections.Counter())
        for m in runs:
            c = S.balance_cell(m["pre"], m["experiment"])
            cells[(c["experiment"], c["genotype"], c["sex"])][run_state(m)] += 1
        print("\ncells (experiment x group x sex):")
        for (e, g, sx), cnt in sorted(cells.items()):
            print(f"  {e:50s} {g:20s} {sx:6s} " + ", ".join(f"{k} {v}" for k, v in sorted(cnt.items())))
    elif args.cmd == "review":
        from flyclopszero.calibration.model import load_calibration
        from flyclopszero.datasets import form as F

        runs = ds.runs()
        if args.session:
            todo = [m for m in runs if os.path.basename(m["_session_dir"]) == os.path.basename(args.session.rstrip("/"))]
            if not todo:
                print(f"no run {args.session} in {ds.name}")
                return 2
        else:
            todo = runs if args.all else ds.awaiting_review(runs)
        if not todo:
            print("nothing to review")
            return 0
        cal = load_calibration(rig["rig"]["calibration"], method=rig["rig"].get("calibration_method"))
        F.app()
        n = F.review_runs(root, todo, 2 * cal.arena_radius_mm, rig.get("metadata"))
        ds.write_index()
        print(f"reviewed {n}/{len(todo)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
