"""Smart defaults for the pre-run form: the operator should only confirm.

Sources, most specific first:

* **system**: date, time, run number of the day (per rig, across datasets), rig id,
  arena diameter (calibration), loop type and assay (the experiment class).
* **this dataset's last run**: sex, fly counts, cohort (genotype, manipulation, DOB,
  strain, housing, food), starvation, experimenter.
* **today's last run on this rig** (any dataset): temperature and humidity. They are not
  carried over from other days.
* **dataset defaults** (``dataset.yaml``), then lab defaults (``config.yaml: metadata``).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from . import schema as S
from .store import DataRoot, Dataset


def cohorts(runs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Distinct cohorts, most recently used first; each has ``_last`` (date time)."""
    out: Dict[tuple, Dict[str, Any]] = {}
    for m in runs:
        c = S.cohort_of(m["pre"])
        if not any(c.get(f"genotype_{sx}") for sx in ("male", "female")):
            continue
        key = tuple(sorted((k, str(v)) for k, v in c.items() if k != "sex"))
        c["_last"] = f"{m['pre'].get('date', '')} {m['pre'].get('time', '')}"
        out.pop(key, None)
        out[key] = c
    return list(reversed(list(out.values())))


def suggest_pre(
    root: DataRoot,
    dataset: Optional[Dataset],
    exp_info: Dict[str, Any],
    rig_id: str,
    arena_mm: float,
    n_targets: int,
    lab_defaults: Optional[Dict[str, Any]] = None,
    date: Optional[str] = None,
) -> Dict[str, Any]:
    """Prefilled ``pre`` fields for the next run (see the module docstring for the sources).

    Reads every dataset's runs (``metadata.json``) to number the run and find today's last run on
    this rig; writes nothing. Sex, fly counts, cohort and starvation come from the dataset's last
    run (of ``exp_info["id"]`` if any); with no previous run the default is ``n_targets`` males,
    no genotype or DOB, and starvation left empty. If temperature and humidity were taken from
    today's last run on this rig, ``_env_from`` says which run. The result is not normalised
    (``schema.normalise_pre``) or validated.

    :param dataset: the dataset of the run, or ``None`` (dataset left empty).
    :param exp_info: the experiment's ``id``, ``loop`` and ``assay``.
    :param arena_mm: arena diameter in mm (rounded to 0.1).
    :param n_targets: default number of flies.
    :param lab_defaults: ``config.yaml: metadata.defaults``; the dataset's defaults override them.
    :param date: ``YYYYMMDD``; default today.
    """
    date = date or S.today()
    all_runs = root.all_runs()
    ds_runs = dataset.runs() if dataset is not None else []
    same_exp = [m for m in ds_runs if m["experiment"] == exp_info["id"]]
    last = (same_exp or ds_runs or [None])[-1]
    last_any = ds_runs[-1] if ds_runs else None
    today_rig = [m for m in all_runs if m["pre"].get("date") == date and str(m["pre"].get("rig_id")) == str(rig_id)]
    d = dict(S.DEFAULTS)
    d.update(lab_defaults or {})
    if dataset is not None:
        d.update(dataset.defaults)

    pre: Dict[str, Any] = {
        "dataset": dataset.name if dataset is not None else "",
        "experiment": exp_info["id"],
        "loop": exp_info["loop"],
        "assay_type": exp_info["assay"],
        "date": date,
        "time": S.now_time(),
        "run_number": root.next_run_number(date, rig_id, all_runs),
        "rig_id": rig_id,
        "arena": round(float(arena_mm), 1),
        "num_arenas": d.get("num_arenas", 1),
        "room": d.get("room", ""),
        "experimenter": (last_any or {}).get("pre", {}).get("experimenter") or d.get("experimenter", ""),
        "temperature": "",
        "humidity": "",
        "notes": "",
        "sex": "male",
        "females_differ": False,
        "num_males": int(n_targets),
        "num_females": 0,
        "starvation_h": "",
    }
    if last_any is not None and last_any["pre"].get("room"):
        pre["room"] = last_any["pre"]["room"]
    for sx in ("male", "female"):
        for f in S.COHORT_FIELDS:
            pre[f"{f}_{sx}"] = d.get(f, "") if f != "genotype" and f != "dob" else ""
    if last is not None:
        lp = last["pre"]
        pre["sex"] = lp.get("sex", "male")
        pre["females_differ"] = bool(lp.get("females_differ"))
        pre["num_males"] = int(lp.get("num_males") or 0)
        pre["num_females"] = int(lp.get("num_females") or 0)
        pre["starvation_h"] = lp.get("starvation_h", "")
        pre.update({k: v for k, v in S.cohort_of(lp).items() if k not in ("sex", "females_differ")})
    if today_rig:
        tp = today_rig[-1]["pre"]
        pre["temperature"] = tp.get("temperature", "")
        pre["humidity"] = tp.get("humidity", "")
        pre["_env_from"] = f"run {tp.get('run_number')} at {tp.get('time')}"
    return pre
