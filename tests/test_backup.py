"""Backup (datasets/backup.py): finished sessions only, opt-out datasets, no deletion, read-only copies."""

from __future__ import annotations

import json
import os
import shutil
import stat
import time

import pytest

from flyclopszero.datasets import backup as B
from flyclopszero.datasets.store import DataRoot

pytestmark = pytest.mark.skipif(shutil.which("rsync") is None, reason="rsync not installed")


def _session(ds_path, group, tag, status="completed", summary=True):
    d = os.path.join(ds_path, group, tag)
    os.makedirs(d)
    with open(os.path.join(d, "metadata.json"), "w") as f:
        json.dump({"pre": {}, "run": {"status": status}}, f)
    with open(os.path.join(d, "data.h5"), "wb") as f:
        f.write(b"x" * 100)
    if summary:
        with open(os.path.join(d, "summary.json"), "w") as f:
            f.write("{}")
    return d


@pytest.fixture
def rig(tmp_path):
    data = tmp_path / "data"
    root = DataRoot(str(data))
    a = root.create("dsA", "trail/x")
    b = root.create("dsB", "trail/x")
    _session(a.path, "G1", "run1")
    running = _session(a.path, "G1", "run2", status="running", summary=False)
    _session(b.path, "G1", "run1")
    u = os.path.join(root.unassigned_dir, "20261130_000000_exp")
    os.makedirs(u)
    open(os.path.join(u, "session.json"), "w").write("{}")
    open(os.path.join(u, "summary.json"), "w").write("{}")
    os.makedirs(data / "_attic" / "old")
    cal = tmp_path / "calibrations"
    os.makedirs(cal / "c1")
    (cal / "c1" / "calibration.h5").write_bytes(b"c")
    dest = tmp_path / "dest"
    os.makedirs(dest)
    return {"data": str(data), "root": root, "a": a, "b": b, "running": running, "cal": str(cal), "dest": str(dest)}


def _run(r, **kw):
    cfg = dict(B.DEFAULTS)
    cfg.update(kw.pop("cfg", {}))
    return B.run_backup(r["data"], r["dest"], cfg, r["cal"], say=lambda m: None, settle_s=0, **kw)


def test_backup_layout_and_rules(rig):
    rep = _run(rig)
    assert rep["ok"], rep
    d = rig["dest"]
    copied = os.path.join(d, "data", "dsA", "G1", "run1", "data.h5")
    assert os.path.exists(copied)
    assert not os.stat(copied).st_mode & 0o222  # read-only copy
    src = os.path.join(rig["a"].path, "G1", "run1", "data.h5")
    assert os.stat(copied).st_mtime_ns == os.stat(src).st_mtime_ns
    assert sum(j["files"] for j in _run(rig)["jobs"]) == 0  # nothing changed: nothing re-sent
    assert os.path.exists(os.path.join(d, "data", "dsA", "dataset.yaml"))
    assert os.path.exists(os.path.join(d, "data", "dsB", "G1", "run1", "data.h5"))
    assert not os.path.exists(os.path.join(d, "data", "dsA", "G1", "run2"))  # still running
    assert rep["unfinished"] == [os.path.join("dsA", "G1", "run2")]
    assert not os.path.exists(os.path.join(d, "data", "_unassigned"))
    assert not os.path.exists(os.path.join(d, "data", "_attic"))
    assert os.path.exists(os.path.join(d, "calibrations", "c1", "calibration.h5"))
    # source untouched (still writable where it was)
    assert os.stat(os.path.join(rig["running"], "data.h5")).st_mode & stat.S_IWUSR


def test_nothing_deleted_and_updates_overwrite(rig):
    assert _run(rig)["ok"]
    src = os.path.join(rig["a"].path, "G1", "run1")
    os.remove(os.path.join(src, "data.h5"))  # e.g. pruned at the source
    with open(os.path.join(src, "metadata.json"), "w") as f:
        json.dump({"pre": {}, "run": {"status": "completed"}, "post": {"decision": "include"}}, f)
    os.utime(os.path.join(src, "metadata.json"), (time.time() + 5, time.time() + 5))
    assert _run(rig)["ok"]
    out = os.path.join(rig["dest"], "data", "dsA", "G1", "run1")
    assert os.path.exists(os.path.join(out, "data.h5"))  # kept in the backup
    assert json.load(open(os.path.join(out, "metadata.json")))["post"]["decision"] == "include"  # read-only copy replaced


def test_opt_out_archived_unassigned_and_only(rig):
    B.set_dataset_backup(rig["b"], False)
    rig["a"].set_archived(True)
    rep = _run(rig, cfg={"include_archived": False, "include_unassigned": True, "calibrations": False})
    names = [j["name"] for j in rep["jobs"]]
    assert names == ["_unassigned"]
    assert {s["dataset"] for s in rep["skipped_datasets"]} == {"dsA", "dsB"}
    B.set_dataset_backup(rig["root"].dataset("dsB"), True)
    rep = _run(rig, only=["dsB"])
    assert [j["name"] for j in rep["jobs"]] == ["dsB"]  # no calibrations / others with --dataset


def test_dry_run_writes_nothing(rig):
    rep = _run(rig, dry_run=True)
    assert rep["ok"] and sum(j["files"] for j in rep["jobs"]) > 0
    assert os.listdir(rig["dest"]) == []


def test_missing_destination_is_never_created(rig, tmp_path):
    cfg = dict(B.DEFAULTS)
    rep = B.run_backup(rig["data"], str(tmp_path / "not_mounted"), cfg, rig["cal"], say=lambda m: None)
    assert not rep["ok"] and "does not exist" in rep["error"]
    assert not os.path.exists(tmp_path / "not_mounted")


def test_stale_unfinished_session_is_copied(rig):
    old = time.time() - 13 * 3600
    for f in os.listdir(rig["running"]):
        os.utime(os.path.join(rig["running"], f), (old, old))
    os.utime(rig["running"], (old, old))
    assert B.session_finished(rig["running"], 12)
    assert not B.session_finished(rig["running"], 0)


def test_active_run_detection(tmp_path):
    shm = tmp_path / "shm"
    os.makedirs(shm)
    (shm / f"fcz_{os.getpid()}_123_cam").write_bytes(b"")
    (shm / "fcz_999999999_1_cam").write_bytes(b"")  # dead pid: stale ring
    assert B.active_runs(str(shm)) == [os.getpid()]
    assert not B.wait_for_idle(0, say=lambda m: None, shm_dir=str(shm))
    os.remove(shm / f"fcz_{os.getpid()}_123_cam")
    assert B.wait_for_idle(0, say=lambda m: None, shm_dir=str(shm))


def test_unit_files():
    u = B.unit_files("/py", "/repo/scripts/backup_data.py", "/repo", "02:30")
    assert "OnCalendar=*-*-* 02:30:00" in u["flyclops-backup.timer"]
    assert "ExecStart=/py /repo/scripts/backup_data.py nightly" in u["flyclops-backup.service"]
    with pytest.raises(ValueError):
        B.unit_files("/py", "/s", "/r", "2am")
