"""Replay recorded legacy sessions through the FlyCLOPS-Zero paradigms (skipped if the data is absent)."""

import os

import pytest

from flyclopszero.analysis.legacy_parity import run

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CAL = os.path.join(ROOT, "calibrations", "legacy_20260204.h5")
SESSIONS = {
    "trail_lasso": "/home/rutalab/chidera/20260204/Orco_Gal4_CsChr_s24_blueback_2026-02-04_10-40",
    "surround_lasso": "/home/rutalab/chidera/20260204/Orco_Gal4_CsChr_s24_surround_2026-02-04_11-07",
    "trail_nolasso": "/home/rutalab/chidera/20260205/Orco_Gal4_CsChr_s24_nolasso_2026-02-05_14-06",
    "surround_nolasso": "/home/rutalab/chidera/20260212/Orco_Gal4_CsChr_s28_surround_2026-02-12_15-01",
}


@pytest.mark.parametrize("kind", sorted(SESSIONS))
def test_legacy_session_replay(kind):
    path = SESSIONS[kind]
    if not (os.path.exists(os.path.join(path, "data.h5")) and os.path.exists(CAL)):
        pytest.skip("legacy session or calibration not available")
    r = run(path, CAL, max_frames=2500)
    assert r["onestep_intask_agree"] >= 0.999, r
    assert r["onestep_engagement_agree"] >= 0.998, r
    if r["lasso_created"]:
        assert r["lasso_reproduced_within_1px"] == r["lasso_created"], r


STRIP = "/home/rutalab/chidera/052826/OrcoGal4UASChrGMRhid_strip_surround_alt_2026-05-28_14-41"


def test_legacy_strip_surround_replay():
    import sys

    import h5py
    import numpy as np

    from flyclopszero.calibration.model import load_calibration
    from flyclopszero.experiments.base import ExperimentContext, Fly
    from flyclopszero.utils.config_loader import load_config

    if not (os.path.exists(os.path.join(STRIP, "data.h5")) and os.path.exists(CAL)):
        pytest.skip("legacy strip session not available")
    sys.path.insert(0, ROOT)
    from processes.experiment_process import load_experiment_class

    cal = load_calibration(CAL)
    c, mm = cal.arena_center_px, cal.mm_per_px
    d = h5py.File(os.path.join(STRIP, "data.h5"))["data"][()]
    cwd = os.getcwd()
    os.chdir(ROOT)
    cfg = load_config("strip_alternation_surround_noblueback")
    os.chdir(cwd)
    exp = load_experiment_class(os.path.join(ROOT, "experiments", "strip"))(ExperimentContext(cfg["experiment"], cfg, 75.0, 3, 0, "/tmp", lambda ev, **k: None))
    exp.setup()
    n = ok = 0
    for i in range(0, len(d), 25):
        cond = {0: "burn_in", 1: "strip", 2: "surround"}.get(int(d["stimulus_mode"][i, 0]))
        if cond is None:
            continue
        seg = [s for s in exp.schedule.segments if s.params["condition"] == cond][0]
        flies = [Fly(id=k, x=(d[i, k]["position_x"] - c[0]) * mm, y=(d[i, k]["position_y"] - c[1]) * mm, detected=True) for k in range(d.shape[1])]
        exp.update(seg.start + 1.0, flies)
        for k, f in enumerate(flies):
            r = d[i, k]
            if not np.isfinite(r["position_x"]):
                continue
            rec = exp.fly_record(f)
            n += 1
            same_colour = (rec["red_at_position"] > 0) == (r["surround_color_r"] > 0) if cond == "surround" else True
            ok += rec["on_strip"] == bool(r["on_strip"]) and abs(rec["distance_from_centerline"] - r["distance_from_strip"] * mm) < 0.01 and same_colour
    assert n > 1000 and ok / n > 0.999
