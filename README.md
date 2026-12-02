<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/brand/flyclops_logo_on_dark.png">
    <img src="docs/assets/brand/flyclops_logo_on_light.png" alt="FlyCLOPS: Closed Loop Optogenetic Projection System" width="640">
  </picture>
</p>

# FlyCLOPS-Zero

[![Python](https://img.shields.io/badge/python-3.9-blue.svg)](https://www.python.org/downloads/)
[![License](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Docs](https://img.shields.io/badge/docs-online-d7382f)](https://neurorishika.github.io/FlyCLOPS-Zero/)
[![Tests](https://img.shields.io/badge/tests-hardware--free-brightgreen)](tests/)

**Real-time closed-loop projection rig for freely walking *Drosophila*.**

📚 [Documentation](#-documentation) • 🚀 [Quick start](#-quick-start) • 🔧 [Installation](#-installation) • 📊 [Data](#-data)

---

## 🧪 Overview

A camera tracks every fly in a 75 mm arena, an experiment decides what light to draw where, and a projector draws it
on the arena floor about 35 ms after the camera saw the flies.

- 🎯 **Closed loop at camera rate**: 108 fps tracking, frame → projector vblank 16 ms (p50)
- 📐 **Measured calibration**: dense camera↔projector map (0.02 mm held-out error), flat-field correct at every drive level
- 🧾 **Nothing lost silently**: every camera frame recorded, every stimulus frame and decision timestamped
- 🧪 **28 experiments** (trail, strip, chord, static), legacy-equivalent, counterbalanced per dataset
- 🖥️ **Operator GUIs**: run console, calibration wizard, experiment simulator
- ✅ **Hardware-free tests**: synthetic camera, simulated rig, legacy-session replays, fault matrix

```text
camera ─► tracker ─► experiment ─► renderer ─► projector
  │           │           │            │
  └─ camera.mp4     data.h5 (every row, frame-id keyed)     stimulus.mp4
```

## 🚀 Quick start

```bash
./install_shortcuts.sh        # once: desktop icons for Experiments, Calibration, Verify, Simulator
./run_experiments.sh          # run console: dataset → flies → live run → review
./calibrate.sh                # calibration wizard (--verify: check the active calibration)
./simulate.sh                 # experiment simulator: pick any experiment, model flies, no hardware
```

No hardware? Rehearse with a synthetic camera or model flies:

```bash
python scripts/run_experiment.py strip/gradient_motion --camera synthetic --headless --n-targets 4 --duration 30
python scripts/simulate_experiment.py strip/gradient_motion
```

## 🔧 Installation

Requires Ubuntu 22.04, an NVIDIA GPU with an NVENC-enabled ffmpeg, and Basler pylon (pypylon ≥ 2).

```bash
conda create -n flyclops-zero python=3.9
conda activate flyclops-zero
pip install -e .                 # src/flyclopszero
pip install pyside2 pytest       # GUIs and tests
python -m pytest -q tests -m "not slow"   # ~1.5 min, no hardware needed
```

Rig state lives outside the repository: run data in `config.yaml: data_dir`, calibrations in the calibration store
`<rig.state_dir>/calibrations/` (`python scripts/calibrations.py list`).

## 📊 Data

Each run is one folder, `<data_dir>/<dataset>/<group>/<run_tag>/`:

| file | contents |
| --- | --- |
| `data.h5` | tracking (px and mm), experiment state per fly, render timestamps, events |
| `camera.mp4` / `stimulus.mp4` | every camera frame (full resolution) / the stimulus in camera space |
| `metadata.json` | flies, conditions, review decision |
| `session.json`, `summary.json`, `calibration.h5` | config and provenance, latency/drop summary, the calibration used |

Finished runs are read-only; data and calibrations are backed up nightly
([details](docs/user-guide/data-outputs.md)).

## 📚 Documentation

**Online: <https://neurorishika.github.io/FlyCLOPS-Zero/>**. A full MkDocs Material site with an operator guide (screenshots of every GUI page), the experiment catalogue, a
technical guide, CLI/config/data references and the Python API:

```bash
mkdocs serve      # http://127.0.0.1:8000
```

- 👩‍🔬 [Technician guide](docs/user-guide/index.md): [run console](docs/user-guide/run-console.md),
  [calibration wizard](docs/user-guide/calibration-wizard.md), [troubleshooting](docs/user-guide/troubleshooting.md)
- 🧪 [Experiments](docs/experiments/index.md) and [writing a new one](docs/experiments/writing.md)
- ⚙️ [Technical guide](docs/technical/index.md) and [reference](docs/reference/index.md)
- 🤖 Notes for coding agents and developers: [AGENTS.md](AGENTS.md), [docs/agent/](docs/agent/README.md)

## 🤝 Contributing

Work on branch `flyclops-v1`. Keep `tests/` hardware-free, run `pytest` before finishing, and report before/after
latency numbers for hot-path changes ([development guide](docs/development/index.md)).

## 📄 License

MIT. See [LICENSE](LICENSE).
