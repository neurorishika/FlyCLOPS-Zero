# Datasets, sessions and the run console

Code: `flyclopszero/datasets/`, `run/console.py`. Human version: [docs/user-guide/datasets.md](../user-guide/datasets.md),
[docs/technical/datasets.md](../technical/datasets.md), [docs/reference/data-files.md](../reference/data-files.md).

## Datasets and groups

- **A dataset = ONE experiment** (variant), fixed at creation, plus any number of **groups**. Another experiment
  means another dataset.
- **A group is genotype × manipulation**, one item (`schema.group_label`: `OrcoCsChr`, `OrcoCsChr [ATR]`,
  `M:<g> | F:<g>` when the sexes differ).
  - Groups are explicit (`dataset.yaml: groups`). A run with a group new to the dataset must be confirmed: "add to
    this dataset, or choose another dataset". On the command line that is `--add-group` (alias `--add-genotype`).
  - Counterbalancing, session folders and the review lock all use the group.
- **Counterbalancing:** per dataset × group (genotype × manipulation) × sex (the experiment is the dataset's). It
  counts only runs that completed and were included; a new dataset starts clean. The legacy `data/order_history/`
  CSVs are no longer read.

## Where run data lives

- Outside the repo, in `config.yaml: data_dir` = `/mnt/sda1/FlyCLOPS-data/` (moved 2026-11-30; the repo's `data/` is
  a placeholder; the 2025 folders and legacy `order_history/` are in `<data_dir>/_attic/` to be deleted by hand).
  The console's Data folder overrides it, then `--data-dir`.
- Kept apart from the calibration store (`/mnt/sda1/FlyCLOPS-rig/`). Both are on one disk: back them up.
- **Layout:** `<data_dir>/<dataset>/` holds `dataset.yaml` (experiment, groups, description, defaults,
  active/archived), `runs.csv` (lab template columns + ours, rebuilt from the sessions) and one folder per group:
  `<data_dir>/<dataset>/<group>/<run_tag>/` (`OrcoCsChr [ATR]` → `OrcoCsChr__ATR/`).
- Run tag: `{YYYYMMDD}_{experimenter}_bh_{co|ol|mixed}_r{NN}_{rig.id}_{M}m_{F}f`.
- **Finished sessions are locked:** at the end of `postprocess()` every file becomes read-only except
  `metadata.json` (review / corrections still work; folders stay writable for new analysis outputs).
  `scripts/datasets.py unlock SESSION_DIR` for a deliberate re-processing (`lock` to redo it).
- Folder names are not metadata; `metadata.json` is.
- Each run records `code_hash`, the hash of the experiment snapshot.

## Test runs (`_unassigned`)

- Test runs (synthetic / replay / headless / `--fit-duration` / `--no-metadata`) go to
  `<data_dir>/_unassigned/<stamp>_<experiment>[_<name>]/` with no forms. `--n-targets` and `--name` exist only for
  these.
- Test runs older than `unassigned_keep_days` (14; 0 = never) lose `data.h5`, videos and the calibration copy at the
  start of the next run; `summary.json`, `session.json`, logs and the experiment snapshot stay (`PRUNED.json`). Runs
  given `--name` are kept whole; dataset runs are never pruned. By hand:
  `scripts/datasets.py prune-unassigned [--days N] [--dry-run]`.

## Run console (`run/console.py`)

PySide2, dark theme, one persistent window.

- **Setup:**
  - Prefilled: fly batch and sex from the dataset's last run, temperature and humidity from today's last run on this
    rig, run number per rig per day.
  - Main inputs: sex and counts, **fly batch** (pick a previous batch: genotype, manipulation, DOB, details; or
    "+ New fly batch…"), genotype, manipulation (default none), **age in days** (the DOB is derived and shown),
    **starvation in hours** (required; 0 = fed), experimenter, T/RH.
  - Default: one sex, no strain marker, no manipulation. Mixed sexes, "females differ" and Details (species, strain,
    housing, food, room, arena) are toggles.
  - Problems are listed inline and keep Start disabled.
  - A new vocabulary value needs confirmation. A new fly batch's age must be set.
  - **Data folder** selector: recent folders and free space. The choice is remembered on this machine (QSettings
    `FlyCLOPS-Zero/run-console`); `--data-dir` overrides it.
  - Shows the calibration the next run uses: id, age and last `--verify` (green: passed within 14 days; orange: never
    verified or due; red: last check failed or rejected). Information only; it does not block Start.
  - **Simulate…** opens the experiment simulator for the dataset's experiment, with the form's flies.
- **Run:**
  - Clock / remaining, progress bar, segment timeline with cursor, flies detected n/N.
  - Pipeline health per stage, log, Stop.
  - Live view: tracker debug image plus stimulus inset.
- **Review:**
  - Outcome, and the same fields to correct (corrections recorded). Genotype and manipulation are locked (the run is
    filed under its group).
  - A "checked" tick, then include or reject (category + reason). "Review later" leaves the run awaiting review
    (`scripts/datasets.py review`).
- Shutdown and post-processing (legacy export, overlay) run in worker threads. The next run is blocked until they
  finish.

## Session folder

| file | contents |
|---|---|
| `metadata.json` | pre (template fields), balance (cell, order), run (status, summary), post (decision, reason, corrections) |
| `data.h5` | all tables (below) |
| `camera.mp4` | full-res NVENC, every frame |
| `stimulus.mp4` | 512² camera-space stimulus at the display rate |
| `data_legacy.h5` | legacy layout, for `observer.ipynb` |
| `overlay_x20.mp4` | camera + stimulus overlay at 20× speed |
| `session.json` | config snapshot, git commit, calibration (store id, hash, original path), wall-clock anchor |
| `calibration.h5` | the calibration the run used (copied at start, same sha1; every stage loads this copy) |
| `summary.json` | latency and drop statistics |
| `experiment_setup.json`, `experiment_result.json` | schedule/order chosen; how the experiment ended |
| `experiment_source/` | the experiment folder + its family's shared files, `MANIFEST.json` with hashes |
| `logs/<stage>.log` | per-stage logs |

## `data.h5` tables

- `tracking`: per fly per frame, px and mm
- `tracker_frames`
- `experiment`: per fly per update
- `experiment_frames`: segment, parameters
- `render`: every flip, with the full timestamp chain
- `video_camera`, `video_stimulus`: video index → frame id and timestamps
- `events`
- `_rejected`: values that did not fit a column's dtype, as JSON (see [architecture.md](architecture.md), logger)
