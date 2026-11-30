"""Back up run data and calibrations (one-way rsync, nothing deleted, copies read-only).

    python scripts/backup_data.py status                 # settings, timer, last backup, per-dataset on/off, pending
    python scripts/backup_data.py now [--dry-run] [--dataset NAME ...] [--include-unassigned] [--no-calibrations]
    python scripts/backup_data.py exclude NAME           # dataset.yaml: backup: false (left out of every backup)
    python scripts/backup_data.py include NAME           # back in
    python scripts/backup_data.py install                # systemd user timer, nightly at backup.time
    python scripts/backup_data.py uninstall              # remove the timer (backups already made stay)
    python scripts/backup_data.py nightly                # what the timer runs: honours backup.enabled, waits out a run

Settings: ``config.yaml: backup`` (dest, time, calibrations, include_archived, include_unassigned,
bwlimit_mbps, wait_for_run_min, stale_after_h); ``--set backup.key=value`` overrides one for this call.
Destination layout: ``<dest>/data/<dataset>/...`` and ``<dest>/calibrations/...``. History:
``<rig.state_dir>/backup/history.jsonl``. Detail: docs/agent/datasets.md.
"""

from __future__ import annotations

import argparse
import datetime as _dt
import os
import subprocess
import sys

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, PROJECT_ROOT)
sys.path.insert(0, os.path.join(PROJECT_ROOT, "src"))

from flyclopszero.datasets import backup as B  # noqa: E402
from flyclopszero.datasets.store import DataRoot  # noqa: E402
from flyclopszero.utils.config_loader import load_rig_config, set_dotted  # noqa: E402


def _say(msg: str) -> None:
    print(f"[{_dt.datetime.now():%H:%M:%S}] {msg}", flush=True)


def _systemctl(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["systemctl", "--user", *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)


def main() -> int:
    """Parse the sub-command and run it. ``now`` / ``nightly`` write only under ``backup.dest`` and
    ``<rig.state_dir>/backup``; ``exclude`` / ``include`` edit one ``dataset.yaml``; ``install`` /
    ``uninstall`` write ``~/.config/systemd/user/flyclops-backup.{service,timer}``. No rig hardware."""
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", default=None, help="data root (default: config.yaml data_dir)")
    ap.add_argument("--set", action="append", default=[], metavar="backup.KEY=VALUE", help="override a backup setting")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    p = sub.add_parser("now", help="back up now (ignores backup.enabled; does not wait for a run to end)")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--dataset", action="append", default=None, metavar="NAME", help="only this dataset (repeatable; _unassigned allowed)")
    p.add_argument("--include-unassigned", action="store_true")
    p.add_argument("--no-calibrations", action="store_true")
    p.add_argument("--dest", default=None, help="another destination for this call")
    p.add_argument("--during-run", action="store_true", help="copy even while a run is in progress")
    sub.add_parser("nightly", help="the timer's job: skipped if backup.enabled is false; waits while a run is in progress")
    for c in ("exclude", "include"):
        sub.add_parser(c).add_argument("name")
    sub.add_parser("install")
    sub.add_parser("uninstall")
    args = ap.parse_args()

    os.chdir(PROJECT_ROOT)
    rig = load_rig_config()
    for item in args.set:
        key, _, val = item.partition("=")
        if not key.startswith("backup."):
            ap.error(f"--set {key}: only backup.* settings here")
        set_dotted(rig, key, val)
    cfg = B.settings(rig)
    data_dir = args.data_dir or rig.get("data_dir", "data")
    state = B.state_dir(rig)
    cal_dir = os.path.join(rig["rig"]["state_dir"], "calibrations") if (rig.get("rig") or {}).get("state_dir") else None

    if args.cmd in ("exclude", "include"):
        ds = DataRoot(data_dir).dataset(args.name)
        B.set_dataset_backup(ds, args.cmd == "include")
        print(f"{ds.name}: backup {'on' if args.cmd == 'include' else 'off'} (dataset.yaml)")
        return 0

    if args.cmd == "install":
        files = B.unit_files(sys.executable, os.path.join(PROJECT_ROOT, "scripts", "backup_data.py"), PROJECT_ROOT, cfg["time"])
        d = B.systemd_user_dir()
        os.makedirs(d, exist_ok=True)
        for name, text in files.items():
            with open(os.path.join(d, name), "w") as f:
                f.write(text)
        for a in (("daemon-reload",), ("enable", "--now", f"{B.UNIT}.timer")):
            r = _systemctl(*a)
            if r.returncode:
                print(r.stdout)
                return r.returncode
        print(f"installed {d}/{B.UNIT}.timer: nightly at {cfg['time']} -> {cfg['dest']}")
        print(_systemctl("list-timers", f"{B.UNIT}.timer", "--no-pager").stdout.strip())
        return 0
    if args.cmd == "uninstall":
        _systemctl("disable", "--now", f"{B.UNIT}.timer")
        d = B.systemd_user_dir()
        for name in (f"{B.UNIT}.service", f"{B.UNIT}.timer"):
            if os.path.exists(os.path.join(d, name)):
                os.remove(os.path.join(d, name))
        _systemctl("daemon-reload")
        print("timer removed (existing backups untouched)")
        return 0

    if args.cmd == "status":
        print(f"destination: {cfg['dest']}" + ("" if cfg["dest"] and os.path.isdir(cfg["dest"]) else "  (NOT AVAILABLE)"))
        print(f"nightly: {'on' if cfg['enabled'] else 'OFF (backup.enabled)'} at {cfg['time']}; calibrations {cfg['calibrations']}, "
              f"archived {cfg['include_archived']}, _unassigned {cfg['include_unassigned']}, bwlimit {cfg['bwlimit_mbps'] or 'none'} Mbit/s")
        t = _systemctl("list-timers", f"{B.UNIT}.timer", "--no-pager")
        print("timer: " + ("installed\n" + t.stdout.strip() if f"{B.UNIT}.timer" in t.stdout else "not installed (scripts/backup_data.py install)"))
        for label, name in (("last attempt", "last.json"), ("last success", "last_ok.json")):
            r = B.load_json(os.path.join(state, name))
            if r:
                files = sum(j.get("files", 0) for j in r.get("jobs", []))
                print(f"{label}: {r['started']}  {'ok' if r.get('ok') else 'FAILED: ' + (r.get('error') or ', '.join(j['name'] for j in r.get('jobs', []) if j.get('rc')))}"
                      f"  ({files} files, {r.get('seconds', 0)} s)")
            else:
                print(f"{label}: never")
        p = B.plan(data_dir, cfg, cal_dir)
        for j in p["jobs"]:
            print(f"  backed up: {j['name']}" + (f"  ({len(j['exclude'])} unfinished session(s) wait)" if j["exclude"] else ""))
        for s in p["skipped_datasets"]:
            print(f"  left out:  {s['dataset']}  ({s['reason']})")
        return 0

    # now / nightly
    if args.cmd == "nightly" and not cfg["enabled"]:
        _say("backup.enabled is false: nothing to do")
        return 0
    only = None
    dry = False
    dest = cfg["dest"]
    if args.cmd == "now":
        only, dry = args.dataset, args.dry_run
        dest = args.dest or dest
        if args.include_unassigned:
            cfg["include_unassigned"] = True
        if args.no_calibrations:
            cfg["calibrations"] = False
    with B.BackupLock(state) as lock:
        if not lock.acquired:
            _say("another backup is running")
            return 1
        if not (args.cmd == "now" and (args.during_run or dry)):
            wait = float(cfg["wait_for_run_min"]) if args.cmd == "nightly" else 0.0
            if not B.wait_for_idle(wait, _say):
                msg = "a run is in progress" + (f" for over {wait:g} min" if wait else "") + ": backup skipped (--during-run to force)"
                _say(msg)
                B.record(state, {"started": _dt.datetime.now().isoformat(timespec="seconds"), "dest": dest, "ok": False, "error": msg, "jobs": []})
                return 3
        rep = B.run_backup(data_dir, dest, cfg, cal_dir, only, dry, _say)
        B.record(state, rep)
    if rep.get("error"):
        _say(f"backup FAILED: {rep['error']}")
        return 2
    files = sum(j["files"] for j in rep["jobs"])
    _say(f"backup {'ok' if rep['ok'] else 'FAILED'}{' (dry run)' if dry else ''}: {files} file(s) in {rep.get('seconds', 0)} s, "
         f"{len(rep['unfinished'])} unfinished session(s) left for later")
    return 0 if rep["ok"] else 2


if __name__ == "__main__":
    sys.exit(main())
