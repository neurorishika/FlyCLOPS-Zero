# calibrations/ (repo)

Calibrations are rig state, not code: they live in the **calibration store**,
`<rig.state_dir>/calibrations/` (this rig: `/mnt/sda1/FlyCLOPS-rig/calibrations/`), with a
registry of every calibration (kind, parent, status, notes, verifications). See
`src/flyclopszero/calibration/store.py` and:

    python scripts/calibrations.py list [--all]
    python scripts/calibrations.py show [ID]
    python scripts/calibrations.py activate ID

This folder is only a fallback for a machine without a store (`rig.state_dir` unset).
