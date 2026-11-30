"""Calibration store: the rig's calibrations, outside the code repository.

Layout (``<rig.state_dir>/calibrations/``)::

    registry.json                  every calibration: kind, parent, status, notes, checks
    20261130-111311-full/
        calibration.h5             read-only once stored; never modified
        wizard.log                 the wizard session that made it (if any)
        verify/verify_<time>.json  verification reports run against it
    20261130-115414-ff/            a uniformity update of 20261130-111311-full (parent)
    logs/                          all wizard / stability logs (also copied into the entries)
    _attic/                        set aside by the migration (simulated, test leftovers): delete by hand

* **One active calibration** (``registry["active"]``). Runs use it unless ``rig.calibration``
  names another (id or path). Activating never edits ``config.yaml``; the camera ROI and the
  experiment exposure come from the calibration (they must match it anyway).
* **Immutable entries.** An edges / uniformity update or a conversion is a NEW entry with
  ``parent`` set. Statuses: ``active``, ``candidate`` (stored, not active), ``superseded``
  (was active), ``rejected`` (do not use; kept).
* **Ids** ``<YYYYMMDD-HHMMSS>-<kind>`` (kinds: ``full``, ``edges``, ``ff`` (uniformity),
  ``converted``, ``imported``). Simulated calibrations never enter the store.
* Every run copies the calibration it used into its session folder (``calibration.h5``),
  so sessions stay self-contained whatever happens to the store.

CLI: ``scripts/calibrations.py``.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
from typing import Any, Dict, List, Optional

KINDS = ("full", "edges", "ff", "converted", "imported")
STATUSES = ("active", "candidate", "superseded", "rejected")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


def sha1_of(path: str) -> str:
    """SHA-1 hex digest of a file's bytes (read in 1 MiB chunks)."""
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _git_commit() -> Optional[str]:
    try:
        return subprocess.run(["git", "-C", REPO_ROOT, "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=5).stdout.strip() or None
    except Exception:
        return None


def _now() -> str:
    return _dt.datetime.now().isoformat(timespec="seconds")


def summarize(path: str) -> Dict[str, Any]:
    """Key facts of a calibration file for the registry (cheap: attributes only)."""
    import h5py

    out: Dict[str, Any] = {}
    with h5py.File(path, "r") as f:
        a = f.attrs
        if "camera_offset_x" in a:
            out["roi_offset"] = [int(a["camera_offset_x"]), int(a["camera_offset_y"])]
        if "camera_size" in a:
            out["camera_size"] = [int(v) for v in a["camera_size"]]
        for k in ("experiment_exposure_us", "calibration_exposure_us"):
            if k in a:
                out[k] = float(a[k])
        out["method"] = str(a.get("method", ""))
        out["flatfield"] = "lut" if "flatfield_gain" in f else ("powerlaw" if "flatfield" in f else None)
        if "arena_radius_px" in a:
            out["arena_radius_px"] = round(float(a["arena_radius_px"]), 2)
        if "coating_radius_px" in a:
            out["coating_radius_px"] = round(float(a["coating_radius_px"]), 2)
        out["simulated"] = bool(a.get("simulated", False))
    return out


class CalibrationStore:
    """The calibration store rooted at ``root`` (``<rig.state_dir>/calibrations``).

    Every write rewrites ``registry.json`` atomically. Methods that take a ``cid`` accept a
    full id, a unique id prefix, or ``"active"`` (see :meth:`get`).
    """

    def __init__(self, root: str):
        self.root = os.path.abspath(root)
        self.registry_path = os.path.join(self.root, "registry.json")

    # ------------------------------------------------------------------ registry
    def exists(self) -> bool:
        """True if ``registry.json`` exists under the root."""
        return os.path.exists(self.registry_path)

    def load(self) -> Dict[str, Any]:
        """The registry as a dict (``active``, ``entries``); empty if there is no registry yet."""
        if not self.exists():
            return {"active": None, "entries": {}}
        with open(self.registry_path) as f:
            return json.load(f)

    def _save(self, reg: Dict[str, Any]) -> None:
        os.makedirs(self.root, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.root, prefix=".registry.", suffix=".json")
        with os.fdopen(fd, "w") as f:
            json.dump(reg, f, indent=1, sort_keys=False)
        os.replace(tmp, self.registry_path)  # atomic: a crash never leaves a half-written registry

    def entries(self) -> List[Dict[str, Any]]:
        """All registry entries, oldest ``created`` first."""
        return sorted(self.load()["entries"].values(), key=lambda e: e["created"])

    def get(self, cid: str) -> Dict[str, Any]:
        """Registry entry for ``cid``: an exact id, ``"active"``, or a prefix matching one id.

        :raises KeyError: no active calibration, or no / several entries match.
        """
        reg = self.load()
        if cid == "active":
            cid = reg.get("active")
            if not cid:
                raise KeyError("no active calibration in the store")
        if cid not in reg["entries"]:
            near = [k for k in reg["entries"] if k.startswith(cid)]
            if len(near) == 1:
                return reg["entries"][near[0]]
            raise KeyError(f"calibration {cid!r} not in the store" + (f" (matches: {near})" if near else ""))
        return reg["entries"][cid]

    def path(self, cid: str = "active") -> str:
        """Path of the entry's ``calibration.h5`` (``cid`` as in :meth:`get`)."""
        return os.path.join(self.root, self.get(cid)["id"], "calibration.h5")

    def active_id(self) -> Optional[str]:
        """Id of the active calibration, or None."""
        return self.load().get("active")

    def find_sha1(self, sha1: str) -> Optional[Dict[str, Any]]:
        """Entry whose stored file has this SHA-1, or None."""
        return next((e for e in self.load()["entries"].values() if e.get("sha1") == sha1), None)

    def find_source(self, name: str) -> Optional[Dict[str, Any]]:
        """Entry migrated from a file of this name (old ``calibrations/<name>`` paths)."""
        base = os.path.basename(name)
        return next((e for e in self.load()["entries"].values() if os.path.basename(e.get("source_name") or "") == base), None)

    def resolve(self, ref: Optional[str]) -> str:
        """Path of a calibration given ``active``/None, a store id (or unique prefix), a file path,
        or an old ``calibrations/<name>.h5`` path whose file has moved into the store."""
        if not ref or ref == "active":
            return self.path("active")
        if os.path.exists(ref):
            return os.path.abspath(ref)
        if os.path.exists(os.path.join(REPO_ROOT, ref)):
            return os.path.join(REPO_ROOT, ref)
        if ref.endswith(".h5"):
            e = self.find_source(ref)
            if e is not None:
                return os.path.join(self.root, e["id"], "calibration.h5")
            raise FileNotFoundError(f"calibration file {ref} not found (not in the store either)")
        return self.path(ref)

    # ------------------------------------------------------------------ adding
    def add(self, h5_path: str, kind: str, parent: Optional[str] = None, notes: str = "", log: Optional[str] = None,
            created: Optional[str] = None, source_name: Optional[str] = None, status: str = "candidate",
            move: bool = False, extra: Optional[Dict[str, Any]] = None) -> str:
        """Store a calibration file as a new entry (copied, or moved with ``move``) and return its
        id. The stored file is made read-only. Simulated calibrations are refused."""
        if kind not in KINDS:
            raise ValueError(f"kind {kind!r} not in {KINDS}")
        info = summarize(h5_path)
        if info.get("simulated"):
            raise ValueError("simulated calibrations are not stored (save them with --out / to a scratch folder)")
        sha1 = sha1_of(h5_path)
        dup = self.find_sha1(sha1)
        if dup is not None:
            raise ValueError(f"this file is already stored as {dup['id']}")
        if created:
            when = created
        elif move:  # migrating an existing file: its own time
            when = _dt.datetime.fromtimestamp(os.path.getmtime(h5_path)).isoformat(timespec="seconds")
        else:
            when = _now()
        stamp = _dt.datetime.fromisoformat(when).strftime("%Y%m%d-%H%M%S")
        cid = f"{stamp}-{kind}"
        reg = self.load()
        if parent is not None and parent not in reg["entries"]:
            raise KeyError(f"parent {parent!r} not in the store")
        n = 2
        while cid in reg["entries"]:
            cid = f"{stamp}-{kind}{n}"
            n += 1
        d = os.path.join(self.root, cid)
        os.makedirs(os.path.join(d, "verify"), exist_ok=True)
        dst = os.path.join(d, "calibration.h5")
        (shutil.move if move else shutil.copy2)(h5_path, dst)
        os.chmod(dst, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
        if log and os.path.exists(log):
            shutil.copy2(log, os.path.join(d, "wizard.log"))
        entry = {"id": cid, "kind": kind, "parent": parent, "created": when, "status": status, "notes": notes,
                 "sha1": sha1, "source_name": source_name or os.path.basename(h5_path), "commit": _git_commit(),
                 **info, "verifications": [], "history": [{"time": _now(), "event": "stored", "status": status}]}
        if extra:
            entry.update(extra)
        reg["entries"][cid] = entry
        if status == "active":
            self._activate(reg, cid)
        self._save(reg)
        return cid

    # ------------------------------------------------------------------ status
    def _activate(self, reg: Dict[str, Any], cid: str) -> None:
        old = reg.get("active")
        if old and old != cid and old in reg["entries"]:
            reg["entries"][old]["status"] = "superseded"
            reg["entries"][old]["history"].append({"time": _now(), "event": "superseded", "by": cid})
        reg["active"] = cid
        reg["entries"][cid]["status"] = "active"
        reg["entries"][cid]["history"].append({"time": _now(), "event": "activated"})

    def activate(self, cid: str) -> str:
        """Make ``cid`` the active calibration and return its full id.

        The previous active entry becomes ``superseded``; both get a history event.
        ``config.yaml`` is not edited.

        :raises ValueError: the entry is ``rejected``.
        """
        reg = self.load()
        e = self.get(cid)
        if e["status"] == "rejected":
            raise ValueError(f"{e['id']} is rejected; set it to candidate first (scripts/calibrations.py status)")
        self._activate(reg, e["id"])
        self._save(reg)
        return e["id"]

    def set_status(self, cid: str, status: str, reason: str = "") -> None:
        """Set a non-active status (``candidate``, ``superseded``, ``rejected``) with a reason in the history.

        :raises ValueError: ``status`` is ``active`` or unknown, or the entry is the active one.
        """
        if status not in STATUSES or status == "active":
            raise ValueError(f"status must be one of {[s for s in STATUSES if s != 'active']} (use activate)")
        reg = self.load()
        e = reg["entries"][self.get(cid)["id"]]
        if reg.get("active") == e["id"]:
            raise ValueError(f"{e['id']} is active; activate another calibration first")
        e["status"] = status
        e["history"].append({"time": _now(), "event": status, "reason": reason})
        self._save(reg)

    def note(self, cid: str, text: str) -> None:
        """Append a line of text to the entry's ``notes``."""
        reg = self.load()
        e = reg["entries"][self.get(cid)["id"]]
        e["notes"] = (e["notes"] + "\n" if e["notes"] else "") + text
        self._save(reg)

    def add_verification(self, cid: str, report_path: str) -> str:
        """Copy a verification report into the entry and record its outcome."""
        reg = self.load()
        e = reg["entries"][self.get(cid)["id"]]
        d = os.path.join(self.root, e["id"], "verify")
        os.makedirs(d, exist_ok=True)
        dst = os.path.join(d, os.path.basename(report_path))
        if os.path.abspath(report_path) != os.path.abspath(dst):
            shutil.copy2(report_path, dst)
        try:
            rep = json.load(open(dst))
        except Exception:
            rep = {}
        uni = rep.get("uniformity") or {}
        m = re.search(r"verify_(\d{8})_(\d{6})", os.path.basename(dst))  # when it ran (the report's name)
        when = _dt.datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S").isoformat() if m else _now()
        e["verifications"].append({"time": when, "file": os.path.relpath(dst, self.root), "overall_pass": rep.get("overall_pass"),
                                   "summary": {k: (v.get("pass") if isinstance(v, dict) else None) for k, v in rep.items() if isinstance(v, dict)},
                                   "uniformity": str(uni.get("message", ""))[:300]})
        self._save(reg)
        return dst

    def logs_dir(self) -> str:
        """The store's ``logs/`` folder (created if missing)."""
        d = os.path.join(self.root, "logs")
        os.makedirs(d, exist_ok=True)
        return d


# ---------------------------------------------------------------------- config glue
def store_from_config(cfg: Dict[str, Any]) -> Optional[CalibrationStore]:
    """Store at ``<rig.state_dir>/calibrations``, or None if ``rig.state_dir`` is not set.

    The registry need not exist yet; check :meth:`CalibrationStore.exists`.
    """
    sd = (cfg.get("rig") or {}).get("state_dir")
    return CalibrationStore(os.path.join(os.path.expanduser(sd), "calibrations")) if sd else None


def apply_to_config(cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Resolve ``rig.calibration`` (``active``, an id, or a path) to an absolute file path and
    record ``rig.calibration_id``. The camera ROI offset / size and the experiment exposure come
    from the calibration (``config.yaml``'s values only for a file that does not record them).
    Unresolvable (no store on this machine): left as is; loading the calibration then fails
    with a clear message."""
    rig = cfg.setdefault("rig", {})
    ref = rig.get("calibration") or "active"
    st = store_from_config(cfg)
    if st is not None and not st.exists():
        st = None
    if st is None:  # no store on this machine: only a calibration file can be used
        cand = [ref, os.path.join(REPO_ROOT, ref)] if ref != "active" else []
        path = next((os.path.abspath(c) for c in cand if os.path.isfile(c)), None)
        if path is None:
            rig["calibration_error"] = (f"no calibration store at {rig.get('state_dir')!r} (rig.state_dir)" if ref == "active" or not ref.endswith(".h5")
                                        else f"calibration file {ref} not found (and no calibration store at {rig.get('state_dir')!r})")
            return cfg
    else:
        try:
            path = st.resolve(ref)
        except (KeyError, FileNotFoundError) as e:
            rig["calibration_error"] = str(e)
            return cfg
    rig["calibration"] = path
    rig.pop("calibration_error", None)
    e = None
    if st is not None and path.startswith(st.root + os.sep):
        e = st.get(os.path.basename(os.path.dirname(path)))
    rig["calibration_id"] = e["id"] if e else None
    # the camera ROI / size / experiment exposure the calibration was made with (from the
    # registry, or the file's own attributes for a file outside the store); config.yaml's
    # values stay only for files that do not record them (e.g. imported legacy files)
    info = e if e is not None else summarize(path)
    cam = cfg.setdefault("camera", {})
    if info.get("roi_offset"):
        cam["offset_x"], cam["offset_y"] = info["roi_offset"]
    if info.get("camera_size"):
        cam["width"], cam["height"] = info["camera_size"]
    if info.get("experiment_exposure_us"):
        cam["exposure_us"] = int(round(info["experiment_exposure_us"]))
    return cfg


VERIFY_MAX_AGE_DAYS = 14  # an older passing verification is shown as due


def calibration_status(repo_root: str = REPO_ROOT, ref: Optional[str] = None) -> Dict[str, Any]:
    """What the run console shows: the calibration runs will use (``rig.calibration``), its age
    and its last verification (``calibrate.py --verify``). ``level``: ``good`` (verified, passed,
    within VERIFY_MAX_AGE_DAYS), ``warn`` (never verified / verification due / not in the store),
    ``bad`` (last verification failed, rejected, or no calibration). ``ref``: a
    ``--set rig.calibration=<id|file>`` override (the run will use that one)."""
    from ..utils.config_loader import load_rig_config

    try:
        cfg = load_rig_config(repo_root)
        if ref:
            cfg["rig"]["calibration"] = ref
            apply_to_config(cfg)
    except Exception as e:  # noqa: BLE001
        return {"level": "bad", "text": f"config: {e}"}
    rig = cfg.get("rig", {})
    if rig.get("calibration_error"):
        return {"level": "bad", "text": rig["calibration_error"]}
    cid = rig.get("calibration_id")
    if not cid:
        return {"level": "warn", "id": None, "text": f"file outside the store: {os.path.basename(str(rig.get('calibration')))} (no history)"}
    e = store_from_config(cfg).get(cid)
    now = _dt.datetime.now()
    age = (now - _dt.datetime.fromisoformat(e["created"])).days
    out: Dict[str, Any] = {"id": cid, "status": e["status"], "age_days": age, "flatfield": e.get("flatfield"), "verify": None}
    v = (e.get("verifications") or [])[-1:]
    if v:
        v = v[0]
        vage = (now - _dt.datetime.fromisoformat(v["time"])).days
        failed = [k for k, ok in (v.get("summary") or {}).items() if ok is False]
        out["verify"] = {"time": v["time"], "age_days": vage, "pass": bool(v.get("overall_pass")), "failed": failed}
        if not v.get("overall_pass"):
            level, vt = "bad", f"last verification {v['time'][:10]}: FAILED ({', '.join(failed) or 'see report'})"
        elif vage > VERIFY_MAX_AGE_DAYS:
            level, vt = "warn", f"verified {v['time'][:10]} ({vage} d ago): due"
        else:
            level, vt = "good", f"verified {v['time'][:10]}: passed"
    else:
        level, vt = "warn", "not verified yet (./calibrate.sh --verify)"
    if e["status"] == "rejected":
        level = "bad"
    out["level"] = level
    note = "" if not ref or e["status"] == "active" else f" · --set override ({e['status']}, not the active one)"
    out["text"] = f"{cid} · {'today' if age == 0 else f'{age} d old'} · {vt}{note}"
    return out


def resolve_calibration(ref: Optional[str] = None, repo_root: str = REPO_ROOT) -> str:
    """File path for a calibration reference: ``None``/``active``, a store id (or prefix), an
    original file name (``legacy_20260204.h5``, old ``calibrations/<name>.h5`` paths) or a file.
    Without a store on this machine, ``ref`` is returned as given."""
    from ..utils.config_loader import load_rig_config

    st = store_from_config(load_rig_config(repo_root))
    if st is not None and st.exists():
        return st.resolve(ref)
    if not ref or ref == "active":
        raise FileNotFoundError("no calibration store on this machine (rig.state_dir): give a calibration file")
    return ref
