# FlyCLOPS-Zero

Real-time closed-loop visual/optogenetic stimulation for freely walking flies.

How it works:
- A Basler camera tracks the flies.
- Experiments describe stimuli in arena millimetres.
- The GPU projects them through the rig calibration, once per display refresh.

What you get:
- Every camera frame recorded at full resolution.
- Every stimulus frame timestamped.
- Every decision logged.

It replaces the legacy [FlyProjection](/mnt/sda1/Rishika/FlyProjection) scripts and runs the same paradigms; see [experiments/README.md](experiments/README.md).

## Documentation

Full documentation (operator guide with screenshots, experiment catalogue, technical guide, CLI/config/data reference,
Python API) is an MkDocs Material site in `docs/`:

```bash
conda activate flyclops-zero
mkdocs serve          # live preview at http://127.0.0.1:8000
mkdocs build          # static site in site/
```

Start at `docs/index.md`; technicians: `docs/user-guide/run-console.md`.

## Quick start

```bash
conda activate flyclops-zero
python scripts/run_experiment.py closed_loop_trail_blueback --name <genotype> --n-targets 5
```

Ctrl+C stops cleanly; the data stays valid. Press it twice to force.

Other tools:

```bash
python scripts/view_live.py                         # live tracking view while an experiment runs
python scripts/run_focus.py                         # focus projector (grid) and camera (sharpness score)
./calibrate.sh                                      # calibration wizard (GUI; scripts/calibrate.py)
./calibrate.sh --verify                             # check the active calibration against the rig
python scripts/calibrations.py list                 # the calibration store: which one is active, older ones
python scripts/run_experiment.py <exp> --camera synthetic --headless --duration 30   # dry run, no hardware
python -m pytest -q tests                           # test suite (no hardware needed)
```

## Output

Each run creates `data/<timestamp>_<experiment>_<name>/`:

| file | contents |
|---|---|
| `data.h5` | tracking (px and mm), experiment state per fly, render timestamps, video index tables, events |
| `camera.mp4` | every camera frame, full resolution (NVENC) |
| `stimulus.mp4` | the stimulus in camera coordinates (overlays directly on `camera.mp4`) |
| `overlay_x20.mp4` | camera + stimulus at 20× speed |
| `data_legacy.h5` | legacy FlyProjection layout (`data`, `metadata`) for existing notebooks |
| `session.json`, `summary.json`, `logs/` | full config and provenance, latency/drop summary, per-process logs |
| `calibration.h5` | copy of the calibration the run used (its store id is in `session.json`) |

Calibrations are rig state, not code: they live in the calibration store `<rig.state_dir>/calibrations/`
(`/mnt/sda1/FlyCLOPS-rig/calibrations/`), one folder per calibration, exactly one active
(`config.yaml: rig.calibration: active`). Manage them with `scripts/calibrations.py`
(`list`, `show`, `activate`, `status`, `note`, `path`, `add`); never delete one, mark it `rejected`.

## Requirements

- Ubuntu 22.04
- NVIDIA GPU, with an ffmpeg build that has NVENC
- Basler pylon / pypylon ≥ 2

Python dependencies are in `pyproject.toml`:
- `moderngl` (GPU renderer)
- `pyzmq`
- `h5py`
- `opencv`
- `numba`
- `python-kasa` (IR backlight plug)
- `apriltag` (calibration)

Developer notes, architecture and measured performance are in [CLAUDE.md](CLAUDE.md).
