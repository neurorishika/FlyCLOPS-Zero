"""Run metadata schema: the lab behavioural template plus FlyCLOPS-Zero fields.

One run = one ``metadata.json`` in its session folder::

    {
      "schema": "flyclopszero.run_metadata", "schema_version": 1,
      "dataset": "...", "experiment": "trail/closed_loop_trail_blueback",
      "pre":     {template fields + sex, females_differ, loop, ...},   # before the run
      "balance": {"cell": {...}, "n_history": n, "order": {...}},     # counterbalancing
      "run":     {"status": "running|completed|truncated|stopped|failed", ...},
      "post":    {"decision": "include|reject", "rejection_category", "rejection_reason",
                  "verified", "notes", "reviewed_at", "reviewed_by"}
    }

Units and formats: date / dob ``YYYYMMDD``, time ISO ``HH:MM:SS`` (run start, local),
temperature degrees C, humidity %, arena = diameter in mm, ages in days (entered as age;
DOB derived), starvation in hours (0 = fed). A run's *group* is genotype x manipulation.
"""

from __future__ import annotations

import datetime as _dt
import re
from typing import Any, Dict, Optional

SCHEMA = "flyclopszero.run_metadata"
SCHEMA_VERSION = 1

#: Column order of the lab behavioural template (behavioral-template.csv).
TEMPLATE_COLUMNS = [
    "run_tag", "date", "run_number", "experimenter", "time", "assay_type", "num_males", "num_females",
    "room", "rig_id", "humidity", "temperature", "arena", "num_arenas",
    "species_male", "strain_male", "genotype_male", "manipulation_male", "dob_male", "age_male", "housing_male", "food_male",
    "species_female", "strain_female", "genotype_female", "manipulation_female", "dob_female", "age_female", "housing_female", "food_female",
    "notes",
]
#: Per-sex cohort fields (``<field>_male`` / ``<field>_female``).
COHORT_FIELDS = ["species", "strain", "genotype", "manipulation", "dob", "housing", "food"]
#: Fields whose values form controlled vocabularies (grown from history, new terms confirmed).
VOCAB_FIELDS = ["experimenter", "room", "assay_type", "species", "strain", "genotype", "manipulation", "housing", "food"]
SEXES = ("male", "female", "mixed")
LOOP_CODES = {"closed": "co", "open": "ol", "mixed": "mixed"}
STATUSES = ("running", "completed", "truncated", "stopped", "failed")

DEFAULTS: Dict[str, Any] = {
    "species": "Drosophila melanogaster",
    "strain": "",  # no special strain marker
    "manipulation": "none",
    "housing": "",
    "food": "",
    "room": "",
    "num_arenas": 1,
}
REJECTION_CATEGORIES = [
    "run did not complete",
    "fly died or injured",
    "wrong number of flies",
    "tracking problem",
    "stimulus / projector problem",
    "wrong genotype or fly batch",
    "protocol deviation",
    "other",
]


def today() -> str:
    """Today's local date as ``YYYYMMDD``."""
    return _dt.date.today().strftime("%Y%m%d")


def now_time() -> str:
    """The current local time as ``HH:MM:SS``."""
    return _dt.datetime.now().strftime("%H:%M:%S")


def parse_date(s: str) -> Optional[_dt.date]:
    """Parse a ``YYYYMMDD`` date; ``None`` if ``s`` is empty or not a valid date."""
    try:
        return _dt.datetime.strptime(str(s), "%Y%m%d").date()
    except (TypeError, ValueError):
        return None


def age_days(dob: str, on: str) -> Optional[int]:
    """Age in whole days on date ``on`` of flies born on ``dob`` (both ``YYYYMMDD``); ``None`` if either is invalid."""
    a, b = parse_date(dob), parse_date(on)
    return (b - a).days if a and b else None


def _token(s: Any) -> str:
    """Safe file-name token: spaces and separators become '-'."""
    return re.sub(r"[^A-Za-z0-9.+-]+", "-", str(s).strip()).strip("-") or "NA"


def run_tag(pre: Dict[str, Any]) -> str:
    """``{date}_{experimenter}_bh_{co|ol|mixed}_r{run_number}_{rig_id}_{m}m_{f}f``."""
    return (
        f"{pre['date']}_{_token(pre['experimenter'])}_bh_{LOOP_CODES[pre['loop']]}_r{int(pre['run_number']):02d}"
        f"_{_token(pre['rig_id'])}_{int(pre['num_males'])}m_{int(pre['num_females'])}f"
    )


def sexes_present(pre: Dict[str, Any]) -> list:
    """The sexes in the run: ``["male"]``, ``["female"]`` or ``["male", "female"]`` (``pre["sex"] == "mixed"``).

    :raises KeyError: if ``pre["sex"]`` is missing or not one of ``SEXES``.
    """
    return {"male": ["male"], "female": ["female"], "mixed": ["male", "female"]}[pre["sex"]]


def _group_one(pre: Dict[str, Any], sx: str) -> str:
    g = str(pre.get(f"genotype_{sx}", "") or "").strip()
    m = str(pre.get(f"manipulation_{sx}", "") or "").strip()
    return g + (f" [{m}]" if m and m.lower() != "none" else "")


def group_label(pre: Dict[str, Any]) -> str:
    """The run's group = genotype x manipulation, as one string: ``OrcoCsChr``,
    ``OrcoCsChr [ATR]``, or ``M:<group> | F:<group>`` when the sexes differ.
    A dataset's groups are explicit; balancing and session folders use this label."""
    s = pre["sex"]
    if s in ("male", "female"):
        return _group_one(pre, s)
    gm, gf = _group_one(pre, "male"), _group_one(pre, "female")
    return gm if gm == gf else f"M:{gm} | F:{gf}"


def group_folder(label: str) -> str:
    """Folder for a group inside a dataset: ``OrcoCsChr [ATR]`` -> ``OrcoCsChr__ATR``,
    ``M:a | F:b`` -> ``M-a_F-b``."""
    if not label:
        return "no-genotype"
    s = str(label).replace(" [", "__").replace("]", "").replace(" | ", "_").replace(":", "-")
    return re.sub(r"[^A-Za-z0-9._+-]+", "-", s).strip("-") or "no-genotype"


def dob_from_age(age_days: int, on: str) -> str:
    """DOB (YYYYMMDD) of flies ``age_days`` old on date ``on``."""
    d = parse_date(on)
    return (d - _dt.timedelta(days=int(age_days))).strftime("%Y%m%d") if d is not None else ""


def balance_cell(pre: Dict[str, Any], experiment: str) -> Dict[str, str]:
    """Counterbalancing cell (within a dataset): experiment x group (genotype x manipulation) x sex."""
    return {"experiment": experiment, "genotype": group_label(pre), "sex": pre["sex"]}


def normalise_pre(pre: Dict[str, Any]) -> Dict[str, Any]:
    """Fill derived fields and blank the fields of absent sexes (single-sex runs)."""
    p = dict(pre)
    s = p["sex"]
    if s not in SEXES:
        raise ValueError(f"sex must be one of {SEXES}")
    if s == "male":
        p["num_females"] = 0
    elif s == "female":
        p["num_males"] = 0
    if s == "mixed" and not p.get("females_differ"):
        for f in COHORT_FIELDS:
            p[f"{f}_female"] = p.get(f"{f}_male", "")
    present = sexes_present(p)
    for sx in ("male", "female"):
        if sx not in present:
            for f in COHORT_FIELDS + ["age"]:
                p[f"{f}_{sx}"] = ""
        else:
            a = age_days(p.get(f"dob_{sx}", ""), p["date"])
            p[f"age_{sx}"] = "" if a is None else a
    p["females_differ"] = bool(p.get("females_differ")) and s == "mixed"
    p["n_targets"] = int(p.get("num_males") or 0) + int(p.get("num_females") or 0)
    if p.get("loop") in LOOP_CODES and all(k in p for k in ("date", "experimenter", "run_number", "rig_id")):
        p["run_tag"] = run_tag(p)
    return p


def validate_pre(pre: Dict[str, Any]) -> list:
    """Problems that block starting the run (empty list = OK)."""
    errs = []
    for k in ("dataset", "experiment", "experimenter", "date", "rig_id", "loop"):
        if not str(pre.get(k, "")).strip():
            errs.append(f"{k} is required")
    if pre.get("sex") not in SEXES:
        errs.append("sex must be male, female or mixed")
        return errs
    if pre.get("sex") == "mixed" and (int(pre.get("num_males") or 0) < 1 or int(pre.get("num_females") or 0) < 1):
        errs.append("a mixed run needs at least one male and one female")
    if int(pre.get("num_males") or 0) < 0 or int(pre.get("num_females") or 0) < 0:
        errs.append("fly counts cannot be negative")
    n = int(pre.get("num_males") or 0) + int(pre.get("num_females") or 0)
    if n > 0:
        for sx in sexes_present(pre):
            if not str(pre.get(f"genotype_{sx}", "")).strip():
                errs.append(f"genotype ({sx}) is required")
            dob = pre.get(f"dob_{sx}", "")
            if not parse_date(dob):
                errs.append(f"date of birth ({sx}) is required (YYYYMMDD)")
            elif parse_date(dob) > parse_date(pre["date"]):
                errs.append(f"date of birth ({sx}) is after the experiment date")
    v = pre.get("starvation_h", "")
    if v in ("", None):
        errs.append("starvation (h) is required: 0 if fed")
    else:
        try:
            if not 0 <= float(v) <= 240:
                errs.append(f"starvation {v} h outside 0-240")
        except ValueError:
            errs.append("starvation must be a number of hours")
    for k, lo, hi in (("temperature", -10, 60), ("humidity", 0, 100)):
        v = pre.get(k, "")
        if v not in ("", None):
            try:
                if not lo <= float(v) <= hi:
                    errs.append(f"{k} {v} outside {lo}-{hi}")
            except ValueError:
                errs.append(f"{k} must be a number")
    return errs


def cohort_of(pre: Dict[str, Any]) -> Dict[str, Any]:
    """The cohort part of a run (what "same flies as before" copies)."""
    c = {"sex": pre.get("sex", "male"), "females_differ": bool(pre.get("females_differ"))}
    for sx in ("male", "female"):
        for f in COHORT_FIELDS:
            c[f"{f}_{sx}"] = pre.get(f"{f}_{sx}", "")
    return c


def cohort_label(c: Dict[str, Any], on: Optional[str] = None) -> str:
    """One-line description of a cohort (fly batch) for the form, e.g. ``OrcoCsChr [ATR], DOB 20261120 (10 d)``.

    Strain and a manipulation other than ``none`` go in brackets. Mixed runs whose females differ
    show ``M ... / F ...``; otherwise only one sex is described.

    :param c: a cohort dict (:func:`cohort_of`).
    :param on: date (``YYYYMMDD``) for the age; default today.
    """
    def one(sx):
        """Label of one sex ``sx``: genotype, strain/manipulation, DOB and age."""
        g = c.get(f"genotype_{sx}") or "?"
        d = c.get(f"dob_{sx}") or ""
        a = age_days(d, on or today()) if d else None
        extra = [x for x in (c.get(f"strain_{sx}"), c.get(f"manipulation_{sx}") if c.get(f"manipulation_{sx}") not in ("", "none") else "") if x]
        return f"{g}" + (f" [{', '.join(extra)}]" if extra else "") + (f", DOB {d}" if d else "") + (f" ({a} d)" if a is not None else "")

    s = c.get("sex", "male")
    if s == "mixed" and c.get("females_differ"):
        return f"M {one('male')} / F {one('female')}"
    return one("female" if s == "female" else "male")
