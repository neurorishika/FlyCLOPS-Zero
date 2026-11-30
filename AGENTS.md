# FlyCLOPS-Zero

Closed-loop projection rig for *Drosophila* behaviour:
- A Basler camera (IR backlight) tracks flies in a 75 mm-radius arena.
- An experiment decides what to draw, in arena millimetres.
- A projector (1280x800 at 59.81 Hz) shows the stimulus, warped through a camera↔projector calibration.

This repo replaces the legacy rig code at `/mnt/sda1/Rishika/FlyProjection` (read-only reference, still used for
production until the switch; described in [docs/legacy-flyprojection.md](docs/legacy-flyprojection.md)). Goal: full
feature parity with legacy, but faster, reliable, measured and maintainable. Until a better calibration pipeline
exists, calibration uses the **legacy methodology**.

## Environment

- Conda env `flyclops-zero` (Python 3.9): `~/mambaforge/envs/flyclops-zero/bin/python`. The package is installed
  editable from `src/`. Scripts `chdir` to the repo root themselves.
- Branch `flyclops-v1`; `main` is the base for pull requests.
- Run data is outside the repo (`/mnt/sda1/FlyCLOPS-data/`), calibrations too (`/mnt/sda1/FlyCLOPS-rig/calibrations/`).

```bash
python scripts/run_experiment.py                                   # run console (GUI)
python scripts/run_experiment.py <exp> --camera synthetic --headless --duration 30   # no hardware
python scripts/simulate_experiment.py <exp> --no-ui                # design check with model flies
python scripts/calibrate.py --simulate                             # calibration wizard on a simulated rig
python -m pytest -q tests -m "not slow"                            # quick loop (~1.5 min)
python -m pytest -q tests                                          # full hardware-free suite (~4.5 min)
```

All commands: [docs/agent/commands.md](docs/agent/commands.md).

## Rules

- **Never modify `/mnt/sda1/Rishika/FlyProjection`.**
- **Never delete a stored calibration**: mark it `rejected` (`scripts/calibrations.py status ID rejected`). Stored
  `calibration.h5` files are never modified; updates are new store entries with a parent.
- Hot-path changes must report before/after numbers from `summary.json` (latency percentiles, skipped and lost frames,
  missed vblanks). Baselines: [docs/agent/performance.md](docs/agent/performance.md).
- Coordinates and units: experiments work in mm, rad, mm/s and seconds; tracker outputs are camera px; **only
  `Calibration`** converts between them.
- Membership tests ("fly on stimulus") are computed from geometry. Never read pixels back from the projector image.
- Data: never drop frames silently (count them and log them); every log row carries `frame_id` and monotonic ns
  timestamps; wall clock = `session.json:wall_ns_at_monotonic0` + monotonic. Finished sessions are read-only (except
  `metadata.json`).
- Parameters go in YAML. Experiment configs are deep-merged over `config.yaml`; `--set key.path[i]=value` overrides
  either. Keys are validated (`utils/config_schema.py`): a new option is added to the schema, or
  `tests/test_config.py` fails. Experiment YAML may only hold `experiment:` (and `legacy:`).
- Each experiment is written out in full in `experiments/<family>/<name>/experiment.py`; YAML holds numbers only.
  Anything behaviourally different is a separate experiment.
- Keep `tests/` hardware-free (synthetic camera, simulated calibration rig). Run `pytest` before finishing.
- Commit only when asked.
- New facts and measurements go in the matching file under `docs/agent/` (with an absolute date), not here.
  Screenshots and figures in docs use real rig footage, not synthetic.

## Architecture in one picture

```
camera ──shm ring (every frame)──► tracker ──ZMQ latest──► experiment ──ZMQ latest (scene)──► renderer ──► projector
   │                                  │ rows                    │ rows                            │ rows, 512² thumbnails (shm ring)
   └──► recorder_camera (every frame, NVENC)          logger (PUSH/PULL → data.h5)   recorder_stimulus ◄┘
```

`run/session.py` is the supervisor (one process per stage, `processes/`); `run/console.py` the run console. Package
map: [docs/development/index.md](docs/development/index.md).

## Agent notes (`docs/agent/`)

Read the file for the area you touch before changing it. Index: [docs/agent/README.md](docs/agent/README.md).

| file | covers |
|---|---|
| [commands.md](docs/agent/commands.md) | every script and CLI flag |
| [architecture.md](docs/agent/architecture.md) | supervisor, shutdown, fault matrix, shm ring, ZMQ bus, each stage |
| [datasets.md](docs/agent/datasets.md) | datasets/groups, data layout, session folder, `data.h5` tables, run console, test-run pruning |
| [experiments.md](docs/agent/experiments.md) | experiment framework and config rules (detail: `experiments/README.md`) |
| [simulator.md](docs/agent/simulator.md) | experiment simulator and fly model |
| [calibration.md](docs/agent/calibration.md) | filters, wizard steps, `--verify`, arena circles, dense map, exposures, calibration store |
| [uniformity.md](docs/agent/uniformity.md) | flat-field model, measurement, shader, glare, stray light |
| [rig-state.md](docs/agent/rig-state.md) | active calibration (`20261130-115414-ff`) and history, paths, hardware |
| [performance.md](docs/agent/performance.md) | measured latency, CPU layout, background load |
| [legacy-parity.md](docs/agent/legacy-parity.md) | parity evidence, tracker parity, unported pieces |
| [open-items.md](docs/agent/open-items.md) | known gaps and next steps |
