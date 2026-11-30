"""Shared pytest setup.

``slow`` marks the few tests that dominate the suite's run time (measured 2026-11-30:
these five took ~185 s of ~270 s). The default run still runs everything; for a quick loop:

    python -m pytest -q tests -m "not slow"

Marked here by test name rather than in each file, so the list is one place to keep up to date.

OpenBLAS defaults to one thread per CPU; the calibration tests' thin-plate-spline solves
(~530 points) then take 12.8 ms each vs 3.7 ms at 4 threads (measured 2026-11-30), more under
load. Set before numpy is imported; subprocess runs inherit it. OMP (OpenCV, numba) is untouched.
"""

import os

for _v in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "4")

SLOW = {
    "test_calibration.py::test_gui_autotest",  # 66 s: drives every wizard page offscreen
    "test_calibration.py::test_uniformity_correct_at_every_drive_level",  # 52 s: sweep + verify at 5 levels + gradients
    "test_calibration.py::test_old_powerlaw_flatfield_is_caught_and_converted",  # 49 s
    "test_calibration.py::test_engine_simulated_end_to_end",  # 27 s
    "test_simulator.py::test_bake_round_trip",  # 26 s: re-fits the fly model
    "test_calibration.py::test_dense_registration_and_verification_suite",  # 25 s
}


def pytest_configure(config):
    config.addinivalue_line("markers", "slow: long-running test (deselect with -m 'not slow')")


def pytest_collection_modifyitems(config, items):
    import pytest

    seen = set()
    for item in items:
        key = f"{item.path.name}::{item.originalname}"
        if key in SLOW:
            item.add_marker(pytest.mark.slow)
            seen.add(key)
    missing = SLOW - seen
    if missing and not config.getoption("-k") and not config.args[1:]:  # full collection: catch renamed tests
        import warnings

        warnings.warn(f"conftest SLOW names not found: {sorted(missing)}")
