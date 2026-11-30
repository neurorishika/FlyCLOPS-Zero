"""Replay recorded legacy sessions through the FlyCLOPS-Zero paradigms (skipped if the data is absent)."""

import os

import pytest

import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from experiments.trail.legacy_parity import run  # noqa: E402



def _legacy_cal():
    """The imported legacy calibration (Feb 2026) from the calibration store (None if absent)."""
    sys.path.insert(0, os.path.join(ROOT, "src"))
    from flyclopszero.calibration.store import store_from_config
    from flyclopszero.utils.config_loader import load_rig_config

    st = store_from_config(load_rig_config(ROOT))
    if st is None or not st.exists():
        return None
    e = st.find_source("legacy_20260204.h5")
    return os.path.join(st.root, e["id"], "calibration.h5") if e else None


CAL = _legacy_cal() or os.path.join(ROOT, "calibrations", "legacy_20260204.h5")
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
    import h5py
    import numpy as np

    from flyclopszero.calibration.model import load_calibration
    from flyclopszero.experiments.base import ExperimentContext, Fly
    from flyclopszero.utils.config_loader import load_config

    if not (os.path.exists(os.path.join(STRIP, "data.h5")) and os.path.exists(CAL)):
        pytest.skip("legacy strip session not available")
    from flyclopszero.experiments.registry import load_experiment_class

    cal = load_calibration(CAL)
    c, mm = cal.arena_center_px, cal.mm_per_px
    d = h5py.File(os.path.join(STRIP, "data.h5"))["data"][()]
    cwd = os.getcwd()
    os.chdir(ROOT)
    cfg = load_config("strip_alternation_surround_noblueback")
    os.chdir(cwd)
    exp = load_experiment_class("strip/strip_surround_alternation")(ExperimentContext(cfg["experiment"], cfg, 75.0, 3, 0, "/tmp", lambda ev, **k: None))
    exp.setup()
    n = ok = 0
    for i in range(0, len(d), 25):
        cond = {0: "burn_in", 1: "strip", 2: "surround"}.get(int(d["stimulus_mode"][i, 0]))
        if cond is None:
            continue
        seg = [s for s in exp.schedule.segments if s.name == cond][0]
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
