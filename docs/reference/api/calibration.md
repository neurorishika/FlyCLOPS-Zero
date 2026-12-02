# calibration

!!! user "In plain words"
    Calibration tells the rig how camera pixels, arena millimetres and projector pixels relate to each other, and how
    to make the projector equally bright everywhere. To *do* a calibration, follow the
    [Calibration wizard](../../user-guide/calibration-wizard.md) guide.

This package holds the saved calibration (an `.h5` file in the calibration store,
`/mnt/sda1/FlyCLOPS-rig/calibrations/`), the store itself, the calibration wizard you click through, and the
measuring code behind it.

## Overview

- **`calibration.model`**: The saved calibration, and the conversions between camera pixels, arena millimetres and projector pixels that every part of a run uses. The `Calibration` object: px ↔ mm (origin at the arena centre, axes parallel to the camera), the composite backward map `proj_to_cam` (projector px → camera px, −1 = invalid), the two arena circles (machined rim `arena_*`, coating edge `coating_*` used as `mask_*`), flat-field fields, `camera_offset`. Load/save `.h5`; `load_run_calibration(cfg)` is what stages call (sha1-checked against the supervisor). `check_camera_roi` refuses a mismatched camera ROI.

    *Key names:* `Calibration`, `load_calibration`, `load_run_calibration`, `save_calibration`, `compose_maps`

- **`calibration.procedure`**: The measuring steps of the calibration wizard, without the windows, so they also run in tests and on a simulated rig. The UI-independent engine: every wizard step is a method on `CalibrationEngine` operating on a rig.
    - exposures: `estimate_experiment_exposure`, `use_calibration_exposure`, `frame_locked`;
    - ROI: `apply_roi`, `restore_roi`, `require_roi`; focus scores;
    - arena edges: `ir_coating_edge`, `rim_mosaic`, `find_rim_marks`, `set_machined_edge`;
    - registration: `bootstrap_projector_circle`, `register`, `run_dense_dots`, `fit_dense`, `build_maps`;
    - verification: `verify_all` (`heldout_check`, `radial_grid_check`, `multiboard_check`); `check_roi`, `check_arena`, `check_projection`, `check_uniformity` for `--verify`;
    - uniformity: `measure_uniformity`, `verify_uniformity`, `refine_uniformity`; and `stability_test`.

    *Key names:* `CalibrationEngine`

- **`calibration.rig`**: The hardware the wizard talks to: the real projector, camera and backlight, or a simulated rig for tests and practice. Hardware abstraction: a projector you can `show()` images on and a camera with `latest()` (live) and `capture()` (fresh, averaged frames exposed after the last change). `RealRig` = Basler with a background grab thread + injected projector display + backlight plug. `SimulatedRig` = known geometry, radial distortion, off-axis fall-off, measured projector response shape, polarisation-dependent glare; for tests and `--simulate`.

    *Key names:* `BaseRig`, `RealRig`, `SimulatedRig`

- **`calibration.uniformity`**: Measures how unevenly the projector lights the arena and computes the correction that makes it even. Illumination model `L(q, d) = s(q) · R(d)` per channel; measurement sweeps (`FieldCapture`, `measure`), glare rejection (`reject_glare`), the correction (`FlatField`, the CPU reference of the shader), verification at 100/75/50/25/10 % and on gradients (`verify`, `assess`), refinement (`refine_gain`).

    *Key names:* `FlatField`, `UniformityResult`, `FieldCapture`, `measure`, `verify`, `reject_glare`, `response_table`

- **`calibration.legacy_method`**: The old FlyProjection calibration recipe, re-implemented step for step so its results can be reproduced and compared. The legacy FlyProjection algorithm step for step (circle fits, 18 detail markers on ellipses, AprilTag, chessboard, homography, the two remap maps), validated to < 0.01 px against stored legacy results.

    *Key names:* `fit_circle`, `detail_markers`, `detect_apriltag`, `find_chessboard`, `homography`, `build_proj_to_cam`, `detect_arena_edge`

- **`calibration.store`**: Keeps every calibration ever made and records which one is active; nothing is ever deleted. The calibration store outside the repository (`<rig.state_dir>/calibrations/`): `registry.json` + one read-only folder per calibration, exactly one active, new entries with a `parent` for updates; config glue that resolves `rig.calibration` and takes the camera ROI / experiment exposure from the calibration; the run console's status line. See [Managing calibrations](../../user-guide/calibrations.md).

    *Key names:* `CalibrationStore` (`add`, `activate`, `set_status`, `note`, `resolve`, `path`, `add_verification`), `store_from_config`, `apply_to_config`, `calibration_status`, `summarize`, `sha1_of`

- **`calibration.gui`**: The calibration wizard window you click through (`calibrate.sh`). The PySide2 wizard (`scripts/calibrate.py`): one `Page` subclass per step, a frameless `ProjectorWindow`, a `Worker` thread for heavy steps, and the verification pages (`V*Page`).

    *Key names:* `CalibrationWindow`, `Page` subclasses

Deep dive: [Calibration internals](../../technical/calibration.md) and
[Illumination uniformity](../../technical/uniformity.md).

!!! safety "Safety"
    `RealRig` and `calibration.gui` drive the real camera, projector and IR backlight plug. Use `SimulatedRig`
    (`python scripts/calibrate.py --simulate`) for anything exploratory. Stored calibrations are never deleted or
    modified: updates are new store entries, and bad ones are marked `rejected`.

## Example: inspect the active calibration

```python title="What is in the active calibration? (run from the repo root)"
from flyclopszero.calibration.model import load_calibration
from flyclopszero.utils.config_loader import load_rig_config

cfg = load_rig_config()                  # resolves rig.calibration (default: the store's active entry)
print(cfg["rig"]["calibration_id"])      # 20261130-115414-ff
cal = load_calibration(cfg["rig"]["calibration"])
for k, v in cal.summary().items():
    print(f"{k:22s} {v}")
```

Output on 2026-11-30 (the active file changes with every recalibration):

```text
source                 /mnt/sda1/FlyCLOPS-rig/calibrations/20261130-115414-ff/calibration.h5
sha1                   1e624a006ae6e1dcee8d71a13270004e7ce14f90
method                 dense
camera_size            [2048, 2048]
projector_size         [1280, 800]
arena_center_px        [1019.7523184503607, 1024.729681771627]
arena_radius_px        968.1021772995665
arena_radius_mm        75.0
mm_per_px              0.07747116136976959
camera_offset          [260, 8]
valid_projector_fraction 0.5564248046875
coating_center_px      [1022.1338176694393, 1024.4328977579169]
coating_radius_px      937.076992059785
flatfield              True
flatfield_mode         lut
flatfield_gamma        None
```

`flatfield_mode` is `lut` for current files (gain + measured response table) and `powerlaw` for older ones, which
are uniform at full drive only (convert them with [`convert_flatfield.py`](../cli.md#convert_flatfieldpy)).

## Example: the simulated rig

```python title="A capture on the simulated rig (no hardware)"
from flyclopszero.calibration.rig import SimulatedRig

rig = SimulatedRig(seed=0)
print(rig.sensor_size(), rig.roi())      # (2472, 2064) (2048, 2048, 212, 8)
frame = rig.capture()
print(frame.shape, frame.dtype)          # (2048, 2048) float32
```

::: flyclopszero.calibration.model

::: flyclopszero.calibration.procedure

::: flyclopszero.calibration.rig

::: flyclopszero.calibration.uniformity

::: flyclopszero.calibration.legacy_method

::: flyclopszero.calibration.store

::: flyclopszero.calibration.gui
    options:
      show_source: false

## See also

- [Calibration wizard](../../user-guide/calibration-wizard.md), [Verifying a calibration](../../user-guide/verify-calibration.md), [Managing calibrations](../../user-guide/calibrations.md).
- [Command line: `calibrate.py`](../cli.md#calibratepy), [`calibrations.py`](../cli.md#calibrationspy), [`convert_flatfield.py`](../cli.md#convert_flatfieldpy),
  [`import_legacy_calibration.py`](../cli.md#import_legacy_calibrationpy).
- [projection](projection.md): how the map and flat-field are applied.
