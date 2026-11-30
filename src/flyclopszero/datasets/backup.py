"""Copy run data and calibrations to a backup folder (``config.yaml: backup``).

One-way, additive copy with ``rsync``: the source is only read, nothing at the destination is ever
deleted (a file removed or pruned at the source stays in the backup), and copied files are made
read-only. Run nightly by a systemd user timer (``scripts/backup_data.py install``) or by hand
(``scripts/backup_data.py now``).

What is copied:

- every dataset under ``data_dir`` -> ``<dest>/data/<dataset>/``, except datasets whose
  ``dataset.yaml`` says ``backup: false`` (``scripts/backup_data.py exclude NAME``) and, with
  ``backup.include_archived: false``, archived ones;
- only **finished** sessions: a session still being written is left for the next night;
- ``_unassigned`` test runs only with ``backup.include_unassigned: true`` (off by default);
  other ``_``/``.`` folders (``_attic``) never;
- the calibration store ``<rig.state_dir>/calibrations`` -> ``<dest>/calibrations/``
  (``backup.calibrations``).

The copy runs at idle I/O priority and ``nice 19``, and by default waits while a run is in
progress (a camera ring ``/dev/shm/fcz_<pid>_*_cam`` of a live process), so it cannot cost the
rig frames. Every attempt is appended to ``<rig.state_dir>/backup/history.jsonl``.
"""

from __future__ import annotations

import datetime as _dt
import fcntl
import json
import os
import re
import shutil
import subprocess
import time
from typing import Any, Callable, Dict, List, Optional

from .store import DATASET_FILE, META_FILE, UNASSIGNED, Dataset, DataRoot, session_locked

#: Defaults of the ``backup:`` section of ``config.yaml``.
DEFAULTS: Dict[str, Any] = {
    "enabled": True,  # false: the nightly job does nothing (``now`` still works)
    "dest": None,  # backup root; must already exist (a share that is not mounted is never written to)
    "time": "02:30",  # nightly start (systemd OnCalendar time)
    "calibrations": True,  # also copy <rig.state_dir>/calibrations
    "include_archived": True,
    "include_unassigned": False,
    "bwlimit_mbps": 0,  # 0 = no limit
    "wait_for_run_min": 180,  # a run in progress: retry every 5 min for this long, then skip the night
    "stale_after_h": 12,  # an unfinished session untouched this long (crashed run) is copied anyway
}

_RING_RE = re.compile(r"^fcz_(\d+)_\d+_cam$")


def settings(rig: Dict[str, Any]) -> Dict[str, Any]:
    """``config.yaml: backup`` over :data:`DEFAULTS`."""
    out = dict(DEFAULTS)
    out.update({k: v for k, v in (rig.get("backup") or {}).items() if v is not None})
    return out


def state_dir(rig: Dict[str, Any]) -> str:
    """``<rig.state_dir>/backup``: lock file, ``last.json`` and ``history.jsonl``."""
    return os.path.join((rig.get("rig") or {}).get("state_dir") or ".", "backup")


# ---------------------------------------------------------------------- what is safe to copy
def active_runs(shm_dir: str = "/dev/shm") -> List[int]:
    """PIDs of live supervisors that own a camera ring (a run is in progress)."""
    out = []
    try:
        names = os.listdir(shm_dir)
    except OSError:
        return out
    for n in names:
        m = _RING_RE.match(n)
        if m and os.path.exists(f"/proc/{m.group(1)}"):
            out.append(int(m.group(1)))
    return sorted(set(out))


def _newest_mtime(d: str) -> float:
    t = os.path.getmtime(d)
    for root, _dirs, files in os.walk(d):
        for f in files:
            try:
                t = max(t, os.path.getmtime(os.path.join(root, f)))
            except OSError:
                pass
    return t


def session_finished(session_dir: str, stale_after_h: float = 12.0, now: Optional[float] = None) -> bool:
    """True if nothing will write the session's raw files any more: it has ``summary.json``, is
    locked, has a final run status, or (a crashed run) nothing in it changed for ``stale_after_h``."""
    if os.path.exists(os.path.join(session_dir, "summary.json")) or session_locked(session_dir):
        return True
    try:
        with open(os.path.join(session_dir, META_FILE)) as f:
            if ((json.load(f).get("run") or {}).get("status") or "running") != "running":
                return True
    except (OSError, ValueError):
        pass
    now = time.time() if now is None else now
    return stale_after_h > 0 and now - _newest_mtime(session_dir) > stale_after_h * 3600


def dataset_wanted(ds: Dataset) -> bool:
    """``dataset.yaml: backup`` (default true)."""
    return ds.info.get("backup", True) is not False


def set_dataset_backup(ds: Dataset, on: bool) -> None:
    """Opt a dataset in (``on``) or out of the backup; written to ``dataset.yaml: backup``."""
    if on:
        ds.info.pop("backup", None)
    else:
        ds.info["backup"] = False
    ds.save_info()


def _unassigned_sessions(path: str) -> List[str]:
    if not os.path.isdir(path):
        return []
    return [os.path.join(path, d) for d in sorted(os.listdir(path))
            if os.path.isfile(os.path.join(path, d, "session.json")) or os.path.isfile(os.path.join(path, d, META_FILE))]


def _datasets(data_dir: str) -> List[Dataset]:
    """Every dataset folder by name; unlike ``DataRoot.datasets`` no run metadata is parsed, so one
    damaged ``metadata.json`` cannot stop the backup. Folders starting with ``_`` or ``.`` are not datasets."""
    if not os.path.isdir(data_dir):
        return []
    return [Dataset(os.path.join(data_dir, d)) for d in sorted(os.listdir(data_dir))
            if d[:1] not in ("_", ".") and os.path.isfile(os.path.join(data_dir, d, DATASET_FILE))]


def plan(data_dir: str, cfg: Dict[str, Any], calibrations_dir: Optional[str] = None,
         only: Optional[List[str]] = None, now: Optional[float] = None) -> Dict[str, Any]:
    """What a backup would copy: ``jobs`` (source, dest sub-path, excluded relative paths) and
    what is left out and why (``skipped_datasets``, ``unfinished``)."""
    root = DataRoot(data_dir)
    jobs: List[Dict[str, Any]] = []
    skipped: List[Dict[str, str]] = []
    unfinished: List[str] = []
    stale = float(cfg.get("stale_after_h") or 0)

    def excludes(top: str, sessions: List[str]) -> List[str]:
        ex = []
        for s in sessions:
            if not session_finished(s, stale, now):
                rel = os.path.relpath(s, top)
                ex.append(f"/{rel}/")
                unfinished.append(os.path.relpath(s, root.path))
        return ex

    names = set(only or [])
    for ds in _datasets(root.path):
        if names and ds.name not in names:
            continue
        why = None
        if not dataset_wanted(ds):
            why = "dataset.yaml: backup: false"
        elif ds.archived and not cfg.get("include_archived", True) and not names:
            why = "archived"
        if why:
            skipped.append({"dataset": ds.name, "reason": why})
            continue
        jobs.append({"name": ds.name, "src": ds.path, "dest": os.path.join("data", ds.name),
                     "exclude": excludes(ds.path, ds.session_dirs())})
    missing = names - {j["name"] for j in jobs} - {s["dataset"] for s in skipped}
    for n in sorted(missing - {UNASSIGNED}):
        skipped.append({"dataset": n, "reason": "no such dataset"})
    if (cfg.get("include_unassigned") and not names) or UNASSIGNED in names:
        u = root.unassigned_dir
        if os.path.isdir(u):
            jobs.append({"name": UNASSIGNED, "src": u, "dest": os.path.join("data", UNASSIGNED),
                         "exclude": excludes(u, _unassigned_sessions(u))})
    if calibrations_dir and cfg.get("calibrations", True) and not names and os.path.isdir(calibrations_dir):
        jobs.append({"name": "calibrations", "src": calibrations_dir, "dest": "calibrations", "exclude": []})
    return {"jobs": jobs, "skipped_datasets": skipped, "unfinished": unfinished}


# ---------------------------------------------------------------------- copying
def rsync_command(src: str, dest: str, exclude: List[str], bwlimit_mbps: float = 0, dry_run: bool = False) -> List[str]:
    """The rsync call for one job: recursive, times kept, no deletion, files read-only at the
    destination (see :func:`finish_copies`), idle I/O priority. ``exclude`` paths are relative to ``src`` (``/group/run/``)."""
    # --inplace: on the SMB share (hermes) a file written to a temp name and renamed loses the mtime
    # rsync set, so every file looked changed and was copied again on every run (measured 2026-11-30).
    # Copies land writable (``Fu+rw``); :func:`finish_copies` re-stamps and locks them after the copy, and
    # :func:`run_backup` unlocks an existing copy just before it is updated.
    cmd = ["rsync", "-rt", "--inplace", "--chmod=Du+rwx,Fu+rw", "--modify-window=2", "--timeout=600",
           "--exclude=.*.tmp", "--out-format=%i %n"]
    if bwlimit_mbps and float(bwlimit_mbps) > 0:
        cmd.append(f"--bwlimit={int(float(bwlimit_mbps) * 1000 / 8)}")  # Mbit/s -> KB/s
    if dry_run:
        cmd.append("--dry-run")
    cmd += [f"--exclude={e}" for e in exclude]
    cmd += [src.rstrip("/") + "/", dest.rstrip("/") + "/"]
    prefix = []
    if shutil.which("ionice"):
        prefix += ["ionice", "-c3"]
    if shutil.which("nice"):
        prefix += ["nice", "-n", "19"]
    return prefix + cmd


def _sent_files(out: str) -> List[str]:
    """Relative paths of the files rsync sent (``--out-format=%i %n``: ``>f`` lines)."""
    return [ln[12:] for ln in out.splitlines() if ln[:2] == ">f" and len(ln) > 12]


def finish_copies(src: str, dest: str, rel_paths: List[str], settle_s: float = 2.0) -> int:
    """After rsync: give each copied file the source's mtime again, then make it read-only (on an SMB
    share: the read-only attribute). Returns how many could not be finished.

    On the SMB share the client keeps a closed file's handle open for ``closetimeo`` (1 s on hermes)
    and the server stamps the current time when it really closes, undoing the mtime rsync set; so
    wait ``settle_s`` first (measured 2026-11-30: without this, every file was re-sent each run)."""
    if not rel_paths:
        return 0
    if settle_s > 0:
        time.sleep(settle_s)
    bad = 0
    for rel in rel_paths:
        s, d = os.path.join(src, rel), os.path.join(dest, rel)
        try:
            st = os.stat(s)
            os.utime(d, ns=(st.st_atime_ns, st.st_mtime_ns))
            os.chmod(d, os.stat(d).st_mode & ~0o222)
        except OSError:
            bad += 1
    return bad


def run_backup(data_dir: str, dest: str, cfg: Dict[str, Any], calibrations_dir: Optional[str] = None,
               only: Optional[List[str]] = None, dry_run: bool = False,
               say: Callable[[str], None] = print, settle_s: float = 2.0) -> Dict[str, Any]:
    """Copy everything :func:`plan` lists to ``dest``. ``dest`` must already exist (an unmounted
    share is never written to); its ``data/`` and ``calibrations/`` sub-folders are created.
    Returns a report (``ok``, per-job files copied / rsync exit code / error, skipped, unfinished)."""
    t0 = time.time()
    rep: Dict[str, Any] = {"started": _dt.datetime.now().isoformat(timespec="seconds"), "dest": dest,
                           "data_dir": os.path.abspath(data_dir), "dry_run": dry_run, "jobs": [], "ok": False}
    if not dest:
        rep["error"] = "no destination (config.yaml: backup.dest)"
        return rep
    if not os.path.isdir(dest):
        rep["error"] = f"destination {dest} does not exist (share not mounted?)"
        return rep
    if shutil.which("rsync") is None:
        rep["error"] = "rsync not installed"
        return rep
    p = plan(data_dir, cfg, calibrations_dir, only)
    rep["skipped_datasets"], rep["unfinished"] = p["skipped_datasets"], p["unfinished"]
    for s in p["skipped_datasets"]:
        say(f"skip dataset {s['dataset']}: {s['reason']}")
    for u in p["unfinished"]:
        say(f"not yet (unfinished session): {u}")
    ok = True
    for job in p["jobs"]:
        target = os.path.join(dest, job["dest"])
        if not dry_run:
            os.makedirs(target, exist_ok=True)
        bw = cfg.get("bwlimit_mbps") or 0
        if not dry_run:  # existing read-only copies that will be updated in place: make them writable first
            pre = subprocess.run(rsync_command(job["src"], target, job["exclude"], bw, True),
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
            for rel in _sent_files(pre.stdout):
                q = os.path.join(target, rel)
                try:  # unconditionally: on the share a just-locked file can still stat as writable (actimeo)
                    os.chmod(q, os.stat(q).st_mode | 0o200)
                except OSError:
                    pass  # new file
        r = subprocess.run(rsync_command(job["src"], target, job["exclude"], bw, dry_run),
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True)
        sent = _sent_files(r.stdout)
        n = len(sent)
        res = {"name": job["name"], "src": job["src"], "dest": target, "files": n, "excluded": len(job["exclude"]), "rc": r.returncode}
        if not dry_run:
            res["not_finished"] = finish_copies(job["src"], target, sent, settle_s)
            if res["not_finished"]:
                ok = False
                say(f"{job['name']}: {res['not_finished']} copied file(s) could not be re-stamped / made read-only")
        if r.returncode != 0:
            ok = False
            res["error"] = r.stderr.strip()[-2000:]
            say(f"{job['name']}: rsync failed (exit {r.returncode}): {res['error'].splitlines()[-1] if res['error'] else ''}")
        else:
            say(f"{job['name']}: {n} file(s) {'would be ' if dry_run else ''}copied -> {target}")
        rep["jobs"].append(res)
    rep["ok"] = ok
    rep["seconds"] = round(time.time() - t0, 1)
    return rep


class BackupLock:
    """One backup at a time (``flock`` on ``<state>/lock``); ``acquired`` is False if another holds it."""

    def __init__(self, state: str):
        os.makedirs(state, exist_ok=True)
        self._f = open(os.path.join(state, "lock"), "w")
        try:
            fcntl.flock(self._f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.acquired = True
        except OSError:
            self.acquired = False

    def __enter__(self) -> "BackupLock":
        return self

    def __exit__(self, *exc: Any) -> None:
        self._f.close()


def wait_for_idle(max_min: float, say: Callable[[str], None] = print, poll_s: float = 300.0,
                  shm_dir: str = "/dev/shm") -> bool:
    """Wait while a run is in progress, up to ``max_min`` minutes. True when the rig is idle."""
    deadline = time.time() + max_min * 60
    while True:
        pids = active_runs(shm_dir)
        if not pids:
            return True
        if time.time() >= deadline:
            return False
        say(f"run in progress (pid {', '.join(map(str, pids))}); checking again in {poll_s / 60:.0f} min")
        time.sleep(poll_s)


def record(state: str, rep: Dict[str, Any]) -> None:
    """Append the report to ``history.jsonl``; a real (not dry-run) attempt also becomes ``last.json``,
    and a successful one ``last_ok.json``."""
    os.makedirs(state, exist_ok=True)
    with open(os.path.join(state, "history.jsonl"), "a") as f:
        f.write(json.dumps(rep) + "\n")
    if rep.get("dry_run"):
        return
    for name, cond in (("last.json", True), ("last_ok.json", rep.get("ok"))):
        if cond:
            tmp = os.path.join(state, name + ".tmp")
            with open(tmp, "w") as f:
                json.dump(rep, f, indent=1)
            os.replace(tmp, os.path.join(state, name))


def load_json(path: str) -> Optional[Dict[str, Any]]:
    """The JSON object in ``path``, or None if missing or unreadable."""
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------------- systemd user timer
UNIT = "flyclops-backup"


def unit_files(python: str, script: str, repo: str, at: str) -> Dict[str, str]:
    """Contents of ``flyclops-backup.service`` / ``.timer`` (systemd user units)."""
    if not re.match(r"^\d{1,2}:\d{2}$", str(at)):
        raise ValueError(f"backup.time must be HH:MM, not {at!r}")
    service = (
        "[Unit]\nDescription=FlyCLOPS-Zero nightly data backup (scripts/backup_data.py)\n"
        "After=network-online.target\n\n"
        "[Service]\nType=oneshot\n"
        f"WorkingDirectory={repo}\n"
        f"ExecStart={python} {script} nightly\n"
        "Nice=19\nIOSchedulingClass=idle\n"
    )
    timer = (
        "[Unit]\nDescription=FlyCLOPS-Zero nightly data backup\n\n"
        f"[Timer]\nOnCalendar=*-*-* {at}:00\nPersistent=true\nRandomizedDelaySec=5min\n\n"
        "[Install]\nWantedBy=timers.target\n"
    )
    return {f"{UNIT}.service": service, f"{UNIT}.timer": timer}


def systemd_user_dir() -> str:
    """``~/.config/systemd/user`` (or ``$XDG_CONFIG_HOME/systemd/user``)."""
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "systemd", "user")

