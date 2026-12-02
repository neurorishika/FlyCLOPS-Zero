# Agent notes

Engineering notes for coding agents (Claude Code, Codex, Cursor, …) and for developers who want the dense version.
The entry point is [`AGENTS.md`](../../AGENTS.md) at the repo root (`CLAUDE.md` imports it). It holds only what every
task needs: environment, the hard rules, and this map. Everything else is here, one topic per file. Read the file for
the area you are touching before changing it.

| file | read it when you touch… |
|---|---|
| [commands.md](commands.md) | any script or CLI: the full command list |
| [architecture.md](architecture.md) | the supervisor, a pipeline stage, `core/shm.py`, `core/bus.py`, shutdown, fault handling |
| [datasets.md](datasets.md) | datasets, groups, session folders, `metadata.json`, `data.h5` tables, the run console, pruning |
| [experiments.md](experiments.md) | the experiment framework, an experiment, config/schema rules for experiments |
| [simulator.md](simulator.md) | `sim/`, the fly model, `scripts/simulate_experiment.py`, `scripts/bake_fly_model.py` |
| [calibration.md](calibration.md) | `calibration/` (wizard, `--verify`, maps, arena circles, store), filters, exposures |
| [uniformity.md](uniformity.md) | the flat-field (`calibration/uniformity.py`, the shader's correction) |
| [rig-state.md](rig-state.md) | anything that depends on the real rig: active calibration and its history, data/store paths |
| [performance.md](performance.md) | the hot path: measured latency, CPU layout, before/after numbers to compare against |
| [legacy-parity.md](legacy-parity.md) | the tracker, trail/strip logic, legacy export, anything that must match legacy |
| [open-items.md](open-items.md) | planning work; known gaps and accepted deviations |
| [docs-tooling.md](docs-tooling.md) | the docs' own figures, CAD exports, cut files, BOM build, screenshot scripts (kept off the site) |

Human-facing documentation (operator guide, technical guide, reference) is the MkDocs site in `docs/`; this folder
is excluded from it (`mkdocs.yml: exclude_docs`). Experiments in detail: [`experiments/README.md`](../../experiments/README.md).
The legacy rig: [legacy-flyprojection.md](../legacy-flyprojection.md).

## Keeping these notes up to date

- Put a new fact in the topic file it belongs to, not in `AGENTS.md`/`CLAUDE.md`. Those stay short: add there only a
  new hard rule or a new file in this folder.
- Measurements carry an absolute date (`2026-11-30`) and the conditions (real rig / simulator / replay, load).
- When a figure is superseded, replace it and say what it was and why it changed (as in the tables below), rather
  than leaving two numbers.
- Code comments that point at these notes name the file, e.g. `docs/agent/open-items.md`.
