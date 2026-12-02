# Data files & tables

!!! user "In plain words"
    Every run makes one **session folder**: the videos, one big data file (`data.h5`) with every
    measurement, and a few small text files that say what was run, with which flies, and how it went.
    For a gentler tour, read [Your data files](../user-guide/data-outputs.md) first.

- Runs that belong to a **dataset** sit in `<data folder>/<dataset>/<group>/<run_tag>/`; test runs sit in
  `<data folder>/_unassigned/`.
- The data folder is `config.yaml: data_dir`, `/mnt/sda1/FlyCLOPS-data` on the rig (outside the repository).
- When a run is finished, its files are made read-only except `metadata.json`
  ([locked sessions](#locked-sessions)).
- This page lists every file and every column.

This page is the column-by-column reference. How the logger writes the tables (buffering,
types, the `_rejected` table, HDF5 format) is in [Logger & HDF5 tables](../technical/logger.md).
Event names in the `events` table are in [Events](events.md). The config keys mentioned here
are in [Configuration keys](configuration.md).

All column lists below were produced from real synthetic runs on 2026-11-30
(`strip/gradient_motion` and `trail/closed_loop_trail/blueback`, `--camera synthetic --headless`),
not copied from the code.

---

## Where things are

```text
/mnt/sda1/FlyCLOPS-data/                 data root (config data_dir, console "Data folder", or --data-dir)
├── OrcoCsChr_trail/                     a dataset = ONE experiment
│   ├── dataset.yaml                     experiment, groups, description, status, defaults
│   ├── runs.csv                         one row per run (rebuilt from the metadata.json files)
│   ├── OrcoCsChr/                       a group folder (genotype × manipulation)
│   │   └── 20261130_RU1_bh_co_r01_fcz1_0m_3f/   one session (run tag)
│   └── OrcoCsChr__ATR/                  group "OrcoCsChr [ATR]"
└── _unassigned/                         test runs, no metadata.json
    └── 20261130_115612_trail-closed_loop_trail-blueback_trail/
```

### Session folder contents

| file | made by | when | contents |
|---|---|---|---|
| `metadata.json` | supervisor, run console | dataset runs only; written before start, updated at the end and at review | who/what/when (lab template), counterbalancing, run outcome, review decision. [Schema](#metadatajson) |
| `data.h5` | logger stage | during the run | all tables. [Tables](#datah5-tables) |
| `camera.mp4` | `recorder_camera` | during the run | every camera frame, full resolution, H.264 (NVENC) |
| `stimulus.mp4` | `recorder_stimulus` | during the run | what the projector showed, 512 × 512 in camera space, one frame per flip |
| `session.json` | supervisor | at start | config snapshot, git state, calibration, wall-clock anchor. [Details](#sessionjson) |
| `calibration.h5` | supervisor (`prepare_run`) | before start | copy of the calibration the run used (SHA-1 checked against the original); every stage loads this copy. Since 2026-11-30. [Details](#calibration-store) |
| `summary.json` | supervisor | at the end | latency, drops, row counts, events. [Details](#summaryjson) |
| `experiment_setup.json` | experiment stage | at start | schedule, segment order, seed. [Details](#experiment_setupjson) |
| `experiment_result.json` | experiment stage | at the end | how the experiment ended. [Details](#experiment_resultjson) |
| `experiment_source/` | supervisor | at start | copy of the experiment code that ran + `MANIFEST.json`. [Details](#experiment_source) |
| `source_diff.patch` | supervisor | at start, only if the git tree was dirty | `git diff HEAD` of `src`, `processes`, `experiments`, `scripts`, `config.yaml` |
| `source_untracked.tar.gz` | supervisor | at start, only if untracked code files exist | untracked `.py/.yaml/.yml/.json` (< 1 MB) in the same paths |
| `data_legacy.h5` | post-processing | after the run | the legacy FlyProjection layout, for `observer.ipynb`. [Layout](#data_legacyh5) |
| `overlay_x20.mp4` | post-processing | after the run | camera + stimulus blended, 20× speed |
| `logs/` | every stage | throughout | per-stage logs and small JSON files. [Details](#logs) |

!!! safety "Safety"
    - Never edit `data.h5`, `metadata.json` or the videos by hand. Corrections go through the
      review form (they are recorded in `post.corrections`), or `python scripts/datasets.py review NAME`.
    - Do not rename session or group folders. The folder name is not metadata, but `runs.csv`
      stores the relative `session` path and is rebuilt from the folders.
    - A session folder is complete only when the console says post-processing finished
      (or the terminal printed `session saved to ...`). Do not copy or move it before that.

### Locked sessions

At the end of post-processing (`RunSession.postprocess()`: after the console review, after `auto_review`
for `--metadata` runs, and for test runs) every file of the session becomes read-only
(`datasets.store.lock_session`: owner/group/other write bits removed), **except `metadata.json`**, so review
and corrections keep working. Folders stay writable: analysis outputs can be added next to the raw files.
The log shows `session locked (N files read-only; metadata.json stays writable)`. Re-processing that rewrites a
file (legacy export, summary, overlay) needs `python scripts/datasets.py unlock SESSION_DIR` first
(`lock SESSION_DIR` afterwards); otherwise it fails with `PermissionError`. Sessions recorded before
2026-11-30 are not locked.

??? tech "Under the hood"
    Folder creation and `metadata.json`: `prepare_run()` in `src/flyclopszero/run/session.py`.
    Layout constants: `src/flyclopszero/datasets/store.py` (`DATASET_FILE`, `INDEX_FILE`,
    `META_FILE`, `UNASSIGNED`). Group folder names: `schema.group_folder()`. Run tag:
    `schema.run_tag()`. Post-processing (`RunSession.postprocess`) runs the legacy export
    (`postprocess.legacy_export`) and the overlay (`postprocess.overlay_speedup`,
    `postprocess.overlay_size`); either may be skipped with a message such as
    `(legacy export skipped: ...)` if the run had no experiment rows (e.g. `init_timeout`).

---

## Dataset-level files

### `dataset.yaml`

!!! user "In plain words"
    The "label on the box" for a dataset: which experiment it is for, which groups of flies
    are allowed in it, and whether it is still active. It is created by
    `scripts/datasets.py create` or the console's new-dataset dialog.

Real example (written by the test suite):

```yaml title="<data_dir>/ds/dataset.yaml"
name: ds
experiment: strip/gradient_motion
groups:
- OrcoCsChr
description: ''
created: '2026-11-30T11:53:01'
created_by: ''
status: active
schema_version: 1
defaults: {}
```

| key | meaning |
|---|---|
| `name` | dataset name; letters, digits, `_`, `-`, `.`; must not start with `_` or `.` |
| `experiment` | experiment id, fixed at creation (another experiment = another dataset) |
| `groups` | allowed group labels (genotype × manipulation). Grows only by confirmation (`Dataset.add_group`; `--add-group` on the command line) |
| `description` | free text |
| `created`, `created_by` | ISO timestamp, operator |
| `status` | `active` or `archived` (`scripts/datasets.py archive NAME`) |
| `schema_version` | metadata schema version (currently 1) |
| `defaults` | prefilled form values for this dataset |

### `runs.csv`

!!! user "In plain words"
    A spreadsheet with one row per run in the dataset. It is **rebuilt automatically** from the
    `metadata.json` files after every change, so never edit it — open it in Excel or pandas to
    get an overview.

Columns: the lab template columns, then FlyCLOPS-Zero columns.

| block | columns |
|---|---|
| template (`schema.TEMPLATE_COLUMNS`) | `run_tag, date, run_number, experimenter, time, assay_type, num_males, num_females, room, rig_id, humidity, temperature, arena, num_arenas, species_male, strain_male, genotype_male, manipulation_male, dob_male, age_male, housing_male, food_male, species_female, strain_female, genotype_female, manipulation_female, dob_female, age_female, housing_female, food_female, notes` |
| ours (`store.EXTRA_COLUMNS`) | `dataset, experiment, code_hash, starvation_h, sex, females_differ, loop, group, status, decision, rejection_category, rejection_reason, reviewed_by, order, session` |

`order` is the segment order joined by spaces (e.g. `burn_in grating gradient`); `session` is
the path relative to the dataset folder. Rebuild by hand with `python scripts/datasets.py reindex NAME`
(see [Command line](cli.md)).

### Group folder names

Each group of flies (genotype, plus manipulation if any) gets its own sub-folder in the dataset, so runs of
one group sit together. The folder name is made from the group label automatically:

The group label (`schema.group_label`) is turned into a folder name by `schema.group_folder`:

| group label | folder |
|---|---|
| `OrcoCsChr` | `OrcoCsChr/` |
| `OrcoCsChr [ATR]` (manipulation ATR) | `OrcoCsChr__ATR/` |
| `M:OrcoCsChr | F:CS` (sexes differ) | `M-OrcoCsChr_F-CS/` |
| empty | `no-genotype/` |

A manipulation of `none` is left out of the label.

### Run tag

Every dataset run's folder gets a unique name that you can read at a glance: date, who ran it, open or closed
loop, run of the day, rig and fly counts. It is made automatically from the run form.

```text
{YYYYMMDD}_{experimenter}_bh_{co|ol|mixed}_r{NN}_{rig.id}_{M}m_{F}f
20261130_RU1_bh_ol_r01_fcz1_0m_2f
```

| part | source |
|---|---|
| `YYYYMMDD` | run date |
| `experimenter` | form field (spaces/separators become `-`) |
| `bh` | fixed ("behaviour") |
| `co` / `ol` / `mixed` | experiment loop: closed / open / mixed |
| `rNN` | run number of the day **on this rig**, across all datasets, from 01 |
| `rig.id` | config `rig.id` (e.g. `fcz1`) |
| `Mm_Ff` | number of males and females |

If the folder already exists, the run number is increased until it is free.

Test runs use `{YYYYMMDD_HHMMSS}_{experiment with / → -}[_{--name}]` in `_unassigned/`.

---

## `metadata.json`

!!! user "In plain words"
    The record card of one run. Four parts: **pre** (what you typed before the run: flies,
    ages, temperature…), **balance** (which segment order was chosen and why), **run**
    (did it complete?) and **post** (your review: include or reject, and why).
    It exists only for dataset runs, not for test runs.

Real example (a `--metadata` run from the test suite, auto-reviewed):

```json title="metadata.json"
{
  "schema": "flyclopszero.run_metadata",
  "schema_version": 1,
  "dataset": "ds",
  "experiment": "strip/gradient_motion",
  "pre": {
    "dataset": "ds", "experiment": "strip/gradient_motion",
    "loop": "open", "assay_type": "strip",
    "date": "20261130", "time": "11:53:03", "run_number": 1, "rig_id": "fcz1",
    "arena": 150.0, "num_arenas": 1, "room": "", "experimenter": "RU1",
    "temperature": "", "humidity": "", "notes": "",
    "sex": "female", "females_differ": false, "num_males": 0, "num_females": 2,
    "starvation_h": 0,
    "species_male": "", "strain_male": "", "genotype_male": "", "manipulation_male": "",
    "dob_male": "", "housing_male": "", "food_male": "",
    "species_female": "Drosophila melanogaster", "strain_female": "",
    "genotype_female": "OrcoCsChr", "manipulation_female": "none",
    "dob_female": "20261101", "housing_female": "", "food_female": "",
    "age_male": "", "age_female": 29,
    "n_targets": 2,
    "run_tag": "20261130_RU1_bh_ol_r01_fcz1_0m_2f"
  },
  "balance": {
    "cell": {"experiment": "strip/gradient_motion", "genotype": "OrcoCsChr", "sex": "female"},
    "n_history": 0,
    "order": {
      "order": ["burn_in", "grating", "gradient"],
      "scheme": "permutations", "n_candidates": 6, "n_history": 0,
      "n_history_matching": 0, "min_count": 0, "pool_size": 6
    }
  },
  "run": {
    "status": "completed", "reason": "schedule_complete", "exit_code": 0,
    "duration_s": 3.00320019, "schedule_s": 3.0, "ended_at": "2026-11-30T11:53:08",
    "summary": {
      "camera_fps": 59.89848524517618, "tracker_frames": 158, "tracker_skipped": 57,
      "missed_vblanks": 2, "render_frames": 183,
      "frame_to_flip_ms": {"p50": 41.55, "p95": 69.66, "p99": 79.31, "max": 95.33}
    }
  },
  "post": {
    "verified": false, "decision": "include", "rejection_category": "",
    "rejection_reason": "", "notes": "", "reviewed_by": "auto",
    "reviewed_at": "2026-11-30T11:53:08"
  },
  "code_hash": "cbb7dac3df8b"
}
```

(The synthetic test camera runs at ~60 fps with many flies per CPU, so these latency
numbers are not representative of the rig.)

### `pre` — before the run

Units and formats: dates `YYYYMMDD`, `time` `HH:MM:SS` (local run start), temperature °C,
humidity %, `arena` = arena **diameter** in mm, ages in days, starvation in hours (0 = fed).

| field | meaning |
|---|---|
| `dataset`, `experiment` | where it is filed; must match `dataset.yaml` |
| `loop` | `closed`, `open` or `mixed` (from the experiment); sets `co`/`ol`/`mixed` in the run tag |
| `assay_type` | lab template assay type (vocabulary) |
| `date`, `time` | set by the supervisor when the run is prepared |
| `run_number` | run of the day on this rig (all datasets), from 1 |
| `rig_id` | config `rig.id` |
| `arena`, `num_arenas` | arena diameter (mm), number of arenas (1) |
| `room`, `experimenter`, `notes` | free / vocabulary fields |
| `temperature`, `humidity` | optional; validated −10…60 °C and 0…100 % |
| `sex` | `male`, `female` or `mixed` |
| `females_differ` | mixed runs only: the females have their own cohort fields |
| `num_males`, `num_females`, `n_targets` | fly counts; `n_targets` = sum, used as `experiment.n_targets` |
| `starvation_h` | required, 0–240 h |
| `<f>_male`, `<f>_female` for `f` in `species, strain, genotype, manipulation, dob, housing, food` | cohort fields per sex. Fields of an absent sex are blank. For a mixed run without `females_differ`, the female fields copy the male ones |
| `age_male`, `age_female` | days between DOB and date (derived; the form takes age and derives DOB) |
| `run_tag` | the folder name (derived) |

Validation (`schema.validate_pre`) blocks the start if any of `dataset, experiment,
experimenter, date, rig_id, loop` is empty, sex is invalid, a present sex has no genotype or DOB
(or a DOB after the run date), a mixed run lacks a male or a female, or starvation is missing.

### `balance` — counterbalancing

| field | meaning |
|---|---|
| `cell` | `{experiment, genotype, sex}`; `genotype` here is the **group label** (genotype × manipulation) |
| `n_history` | how many earlier counted runs in this cell were found |
| `order` | written at the end, copied from `experiment_setup.json`: the chosen `order` and how it was chosen (`scheme`, `n_candidates`, `n_history`, `n_history_matching`, `min_count`, `pool_size`) |

Only runs with `run.status == "completed"` **and** `post.decision == "include"` count as history
(`store.counts_for_balancing`). Experiments without a balanced order have no `balance.order`.

### `run` — outcome

| field | meaning |
|---|---|
| `status` | `running` (still running, or the supervisor died), `completed`, `truncated` (hit `--duration`), `stopped` (operator stop), `failed` (stage error or `init_timeout`) |
| `reason` | experiment reason (`schedule_complete`, `max_duration`, `stopped`, `error`, `init_timeout`, `no result`), plus ` (operator stop)` and `; <failure text>` when applicable |
| `exit_code` | 0 or 1 |
| `duration_s`, `schedule_s` | experiment clock at the end; planned schedule length |
| `ended_at` | ISO timestamp |
| `summary` | copy of `camera_fps, tracker_frames, tracker_skipped, missed_vblanks, render_frames, camera_video_missing_ids, frame_to_flip_ms` from `summary.json` |

### `post` — review

| field | meaning |
|---|---|
| `verified` | the "metadata checked" tick (`false` for automatic reviews) |
| `decision` | `include` or `reject`; absent = awaiting review |
| `rejection_category` | one of: run did not complete · fly died or injured · wrong number of flies · tracking problem · stimulus / projector problem · wrong genotype or fly batch · protocol deviation · other |
| `rejection_reason` | free text (required for reject) |
| `notes` | review notes |
| `reviewed_by`, `reviewed_at` | reviewer (`auto` for `--metadata` runs) and time |
| `corrections` | `{field: [old, new]}` for every `pre` field changed during review (accumulates) |

### Top level

`schema` (`flyclopszero.run_metadata`), `schema_version` (1), `dataset`, `experiment`, and
`code_hash`: the first 12 hex digits of the SHA-256 of the `experiment_source/MANIFEST.json`
file hashes. Two runs with the same `code_hash` ran the same experiment code and YAML.

??? tech "Under the hood"
    Schema and helpers: `src/flyclopszero/datasets/schema.py` (`TEMPLATE_COLUMNS`,
    `COHORT_FIELDS`, `normalise_pre`, `validate_pre`, `balance_cell`, `REJECTION_CATEGORIES`).
    Writing: `store.new_meta` / `save_meta` (atomic write via temp file + `os.replace`),
    `RunSession.record_outcome` and `auto_review` in `run/session.py`, review
    `datasets/form.py: ReviewPanel.collect` and `apply_review`. Run state for listings:
    `store.run_state` → `included | rejected | incomplete | awaiting_review`.
    More in [Datasets & metadata internals](../technical/datasets.md).

---

## `session.json`

!!! user "In plain words"
    A snapshot of **exactly how the rig was set up** for this run: every setting, the code
    version, the calibration file, and the computer clock. You rarely open it, but it is what
    makes a run reproducible.

| key | meaning |
|---|---|
| `experiment`, `dataset`, `run_tag` | ids (`dataset`/`run_tag` are `null` for test runs) |
| `session_dir` | absolute path when the run started |
| `started` | ISO local time |
| **`wall_ns_at_monotonic0`** | Unix time (ns) at monotonic 0. **wall clock = this + any `*_ns` monotonic timestamp** |
| `host`, `python` | machine name, Python version |
| `git` | `commit`, `branch`, `dirty`; when dirty also `diff_sha256`, `diff_files`, `untracked` (and `provenance_error` if collecting failed) |
| `calibration` | `source` (path: the session's own `calibration.h5` copy), `sha1`, `method`, `camera_size`, `projector_size`, `arena_center_px`, `arena_radius_px`, `arena_radius_mm`, `mm_per_px`, `camera_offset`, `valid_projector_fraction`, `coating_center_px`, `coating_radius_px`, `flatfield`, `flatfield_mode`, `flatfield_gamma`; since 2026-11-30 also **`id`** (calibration store id, `null` for a file outside the store) and **`original`** (the file it was copied from, i.e. the store path) |
| `argv` | command line |
| `config` | the full merged config used (config.yaml ← experiment YAML ← `--set`), plus internal keys `_experiment_id`, `_calibration_sha1`, `_measured_fps`, and for dataset runs `_metadata`, `_balance` |
| `hardware` | what the supervisor did with the IR backlight and LED panel (empty for simulated cameras) |

The same JSON is stored as the root attribute `session` of `data.h5`.

```python title="Which calibration and settings did a run use?"
import json
s = json.load(open(f"{session}/session.json"))
print(s["calibration"].get("id"), s["calibration"]["sha1"], s["calibration"]["mm_per_px"])
# the calibration itself: f"{session}/calibration.h5" (sessions before 2026-11-30: s["calibration"]["source"])
print(s["config"]["experiment"])
```

---

## Calibration store

!!! user "In plain words"
    Calibrations live neither in the code folder nor in the data folder, but in the
    **calibration store**, `<rig.state_dir>/calibrations/` (`/mnt/sda1/FlyCLOPS-rig/calibrations/`).
    Each run also copies the one it used into its own folder as `calibration.h5`. How to use the store:
    [Managing calibrations](../user-guide/calibrations.md).

```text
/mnt/sda1/FlyCLOPS-rig/calibrations/
├── registry.json                       {"active": "<id>", "entries": {"<id>": {...}, ...}}
├── <YYYYMMDD-HHMMSS>-<kind>/           one folder per calibration (kind: full, edges, ff, converted, imported)
│   ├── calibration.h5                  read-only; never modified
│   ├── wizard.log                      the wizard session that made it (if any)
│   └── verify/verify_<YYYYMMDD_HHMMSS>.json   calibrate.py --verify reports against it
├── logs/                               all real-rig wizard and stability-test logs
└── .incoming/                          staging while a file is being stored
```

`registry.json` is rewritten atomically (temporary file + rename). Fields of each entry:

| key | meaning |
|---|---|
| `id` | `<YYYYMMDD-HHMMSS>-<kind>` (creation time; a number is appended if taken) |
| `kind` | `full` (wizard), `edges` (`--edges`), `ff` (`--uniformity`), `converted` (`convert_flatfield.py`), `imported` (legacy) |
| `parent` | id of the calibration it was derived from, or `null` |
| `created` | ISO time the calibration was made |
| `status` | `active` (exactly one), `candidate`, `superseded`, `rejected` |
| `notes` | free text (wizard notes, `calibrations.py note`) |
| `sha1` | SHA-1 of `calibration.h5`; a file already stored is refused |
| `source_name` | the original file name (old paths such as `calibrations/legacy_20260204.h5` resolve through it) |
| `commit` | git commit of the code when it was stored |
| `roi_offset`, `camera_size` | camera ROI the calibration was made with; runs use them |
| `experiment_exposure_us`, `calibration_exposure_us` | the two exposures; runs use the experiment exposure |
| `method` | map method (`dense`, `distortion`, …) |
| `flatfield` | `lut` (response table), `powerlaw` (old model) or `null` |
| `arena_radius_px`, `coating_radius_px` | machined rim and coating edge radii |
| `simulated` | always `false` (simulated calibrations are refused) |
| `verifications` | one item per stored `--verify` report: `time`, `file` (relative to the store), `overall_pass`, `summary` (pass per check: `true`/`false`/`null`), `uniformity` (the uniformity message, ≤ 300 characters) |
| `history` | events: `stored`, `activated`, `superseded` (with `by`), status changes (with `reason`) |

---

## `summary.json`

!!! user "In plain words"
    The run's **health report**. Check: `tracker_skipped` small, `missed_vblanks` small,
    `camera_video_missing_ids` = 0, `log_rows_dropped` empty `{}`, and no `rows_rejected`.
    The same numbers are printed at the end of a terminal run and shown in the console.

Real example (trail run, synthetic camera, shortened):

```json title="summary.json"
{
  "rows": {"events": 26, "experiment": 4302, "experiment_frames": 1434, "render": 875,
           "tracker_frames": 1433, "tracking": 4257, "video_camera": 1548, "video_stimulus": 875},
  "tracking_ms": {"p50": 11.87, "p95": 21.03, "p99": 24.67, "max": 33.97},
  "tracker_frames": 1433,
  "tracker_skipped": 115,
  "camera_fps": 99.99682010112079,
  "frame_to_flip_ms": {"p50": 19.51, "p95": 33.22, "p99": 41.01, "max": 103.54},
  "logic_to_flip_ms": {"p50": 6.13, "p95": 12.48, "p99": 16.40, "max": 51.94},
  "flip_interval_ms": {"p50": 17.34, "p95": 18.03, "p99": 19.49, "max": 62.23},
  "missed_vblanks": 2,
  "render_frames": 875,
  "camera_video_frames": 1548,
  "camera_video_missing_ids": 0,
  "stimulus_video_frames": 875,
  "events": ["experiment:experiment_setup {...}", "tracker:tracking_initialized 14", "..."],
  "log_rows_dropped": {}
}
```

| key | meaning | computed from |
|---|---|---|
| `rows` | rows per table | `data.h5` |
| `rows_rejected` | only if any: values that did not fit, per table (see `_rejected`) | `_rejected` |
| `data_h5_repaired` | only if `data.h5` had to be repaired with `h5clear -s` | `repair_h5` |
| `tracking_ms` | frame on host → tracking done (p50/p95/p99/max) | `tracker_frames.t_track_ns − t_host_ns` |
| `tracker_frames`, `tracker_skipped` | frames tracked; frames skipped by the latest-frame reader | `tracker_frames` |
| `camera_fps` | from the camera's own clock | median diff of `t_cam_ns` |
| `exposure_start_to_host_ms`, `camera_clock` | real Basler only: exposure start → frame on host, and the clock sync (`rtt_us`, `drift_ppm`) | `logs/camera_clock.json` |
| `fly_state_age_ms` | real Basler only: age of the fly positions when the experiment acted | `experiment_frames.t_logic_ns − t_cam_ns` (synced) |
| `frame_to_flip_ms` | frame on host → vblank of the flip showing the result | `render.t_flip_ns − t_host_ns` |
| `logic_to_flip_ms` | experiment update → vblank | `render.t_flip_ns − t_logic_ns` |
| `flip_interval_ms` | time between flips | `diff(render.t_flip_ns)` |
| `missed_vblanks` | flip intervals > 1.5 × the median | `render` |
| `render_frames` | flips | `render` |
| `camera_video_frames`, `stimulus_video_frames` | frames in the two videos | `video_*` |
| `camera_video_missing_ids` | gaps in `frame_id` inside `camera.mp4`; must be 0 | `video_camera.frame_id` |
| `events` | every event as `source:event data` | `events` |
| `log_rows_dropped` | rows a stage could not queue to the logger, per stage; must be `{}` | `log rows dropped: N` lines in `logs/*.log` |

??? tech "Under the hood"
    `src/flyclopszero/analysis/summary.py: summarize_session()`, called by
    `RunSession.finish()`. Percentile dicts are empty `{}` when there is no data (e.g. a
    synthetic camera has no `camera_clock.json`, so the exposure/age keys are absent).
    Measured real-rig values are in [Performance & latency](../technical/performance.md).

---

## `experiment_setup.json`

The run's plan: which segments the experiment played, in which order, when each started and how long it lasted.
Open it to see the segment order a run got, or the random seed to reproduce it.

Written by the experiment stage when the experiment is loaded (also logged as the
`experiment_setup` event).

```json title="experiment_setup.json (strip/gradient_motion, --fit-duration 8)"
{
  "experiment": "strip/gradient_motion",
  "class": "GradientMotion",
  "loop": "open",
  "seed": 1796057296,
  "order": {"order": ["burn_in", "grating", "gradient"], "scheme": "permutations",
            "n_candidates": 6, "n_history": 0, "n_history_matching": 0,
            "min_count": 0, "pool_size": 6},
  "schedule": [
    {"index": 0, "name": "burn_in",  "start": 0.0,   "duration": 0.381, "params": {}},
    {"index": 1, "name": "grating",  "start": 0.381, "duration": 3.810, "params": {}},
    {"index": 2, "name": "gradient", "start": 4.190, "duration": 3.810, "params": {}}
  ],
  "duration_s": 8.0
}
```

| key | meaning |
|---|---|
| `experiment`, `class`, `loop` | id, Python class, `closed`/`open`/`mixed` |
| `seed` | random seed of this run (re-use it to reproduce random choices) |
| `order` | balanced experiments only: chosen segment order and how it was picked |
| `schedule` | segments: `index`, `name`, `start` and `duration` (s, experiment clock), `params` |
| `duration_s` | total schedule length (after `fit_duration_s` compression, if any) |

## `experiment_result.json`

One line on how the experiment ended: the whole schedule played, it was cut short, stopped by you, or the flies
were never all found. The console's run outcome comes from this file.

```json title="experiment_result.json"
{"reason": "schedule_complete", "t_end_s": 15.008684211, "schedule_total_s": 15.0, "started": true}
```

| key | meaning |
|---|---|
| `reason` | `schedule_complete`, `max_duration` (`--duration` cap), `stopped` (operator stop / another stage stopped the run), `init_timeout`, `error` |
| `error` | only for `init_timeout` / `error`: message, e.g. `tracking did not initialise in 300 s: 4 of 5 flies detected (check the fly count / n_targets and the arena)` |
| `t_end_s` | experiment clock at the end (`null` if it never started) |
| `schedule_total_s` | planned length |
| `started` | whether tracking initialised and the experiment clock started |

The supervisor turns this into `metadata.json: run.status` (see [above](#run-outcome)).

## `experiment_source/`

A frozen copy of the experiment's code and settings as they were at this run, so you can always tell exactly what
was shown even after the code is changed later.

A copy of everything the experiment ran: its folder (all variant YAMLs), the family's shared
files (e.g. `trail/task.py`), and `experiments/__init__.py`.

```json title="experiment_source/MANIFEST.json"
{
  "experiment": "trail/closed_loop_trail/blueback",
  "config": "trail/closed_loop_trail/blueback.yaml",
  "files": {
    "__init__.py": "eaf143e6…",
    "trail/__init__.py": "b8287100…",
    "trail/legacy_parity.py": "95ea3dd6…",
    "trail/task.py": "86502861…",
    "trail/closed_loop_trail/blueback.yaml": "bb2c4752…",
    "trail/closed_loop_trail/experiment.py": "53696138…",
    "…": "…"
  }
}
```

`files` maps each path to its SHA-256. `code_hash` in `metadata.json` is derived from this map
(`session.manifest_hash`). Snapshot code: `experiments/registry.py: snapshot()`.

---

## `logs/`

Text logs written by each part of the pipeline during the run, plus a few small JSON files about the camera.
You look here when a run failed or a number in `summary.json` looks wrong (see the tip below).

| file | contents |
|---|---|
| `<stage>.log` | text log of each stage: `camera`, `tracker`, `experiment`, `renderer`, `recorder_camera`, `recorder_stimulus`, `logger`. Format `2026-11-30 11:56:13,606 INFO [experiment] ...` |
| `<stage>.crash` | Python `faulthandler` output if a stage crashed in native code (segfault). Normally **empty** |
| `ffmpeg_camera.log`, `ffmpeg_stimulus.log` | ffmpeg stderr; normally empty |
| `supervisor.log` | supervisor messages after the terminal went away (SIGHUP) |
| `addresses.json` | ZMQ IPC addresses of this run (`estimates`, `scene`, `log`, `debug`); used by `scripts/view_live.py` to attach to a running session |
| `camera_info.json` | camera type, shape, fps; Basler adds `model`, `serial`, `exposure_us`, `gain`, `offset`, `camera_dropped` |
| `camera_clock.json` | Basler only: camera ↔ host clock sync at start and end |

```json title="logs/camera_clock.json (real rig, 2026-11-28)"
{
  "start": {"offset_ns": -82025956304792, "rtt_ns": 1128532, "t_host_ns": 3730836424849701, "node": "TimestampLatch"},
  "end":   {"offset_ns": -82025955647617, "rtt_ns": 1298268, "t_host_ns": 3730896562734841, "node": "TimestampLatch"}
}
```

`offset_ns` converts the camera clock to host monotonic time: `t_host = t_cam + offset_ns`,
interpolated linearly between `start` and `end` (drift ~10 ppm). `rtt_ns` is the latch round
trip (uncertainty ±rtt/2). `t_host_ns` is when the sync was taken. Written by
`processes/camera_process.py` from `BaslerCamera.clock_sync()`.

!!! tip "Where to look first when a run failed"
    1. The console / terminal line `run failed (...)` names the stage.
    2. `logs/<stage>.log`: search for `ERROR` or `Traceback`.
    3. A non-empty `logs/<stage>.crash` means a native crash.
    4. `summary.json: log_rows_dropped` and `rows_rejected`.
    See [Troubleshooting](../user-guide/troubleshooting.md).

---

## `data.h5` tables

!!! user "In plain words"
    `data.h5` is like a workbook with several sheets, linked by the **`frame_id`** column (the camera
    frame number).

| sheet (table) | what it holds |
|---|---|
| **`tracking`** | where every fly was in every camera frame |
| **`experiment`** | what the experiment decided about each fly (on the stimulus? engaged?) |
| **`render`** | every image the projector showed |

Every time column ending in `_ns` is nanoseconds on the computer's monotonic clock; add
`wall_ns_at_monotonic0` from `session.json` to get the real time of day.

Conventions for every table:

- **`frame_id`**: unwrapped camera BlockID; never repeats within a run. `-1` = "no frame yet".
- **`_ns` columns**: `int64` nanoseconds, host `CLOCK_MONOTONIC`, except `t_cam_ns`, which is
  the **camera's own clock** (device timestamp, exposure start; synthetic/replay cameras use
  their own time base). `-1` = unknown.
- **Positions**: `*_px` = camera pixels in the ROI image (x right, y down). `*_mm` = mm from
  the arena centre (`Calibration.arena_center_px`), axes parallel to the camera (so +y is
  **down** in the image).
- **Angles** in radians, image coordinates.
- Strings are variable-length (h5py returns `bytes` — decode them). Missing floats are `NaN`.
- Compression: gzip level 1 + shuffle; HDF5 1.8 (v108) format.

Overview:

| table | one row per | writer | join keys |
|---|---|---|---|
| [`tracking`](#tracking) | fly × tracked frame | tracker | `frame_id`, `id` |
| [`tracker_frames`](#tracker_frames) | tracked frame | tracker | `frame_id` |
| [`experiment`](#experiment) | fly × experiment update | experiment | `seq`, `frame_id`, `id` |
| [`experiment_frames`](#experiment_frames) | experiment update | experiment | `seq`, `frame_id` |
| [`render`](#render) | projector flip | renderer | `render_idx`, `scene_seq` (= `seq`), `frame_id` |
| [`video_camera`](#video_camera-video_stimulus) | frame in `camera.mp4` | recorder_camera | `video_index`, `frame_id` |
| [`video_stimulus`](#video_camera-video_stimulus) | frame in `stimulus.mp4` | recorder_stimulus | `video_index`, `frame_id` (= `render_idx`!) |
| [`events`](#events) | event | any stage | `t_ns` |
| [`_rejected`](#_rejected) | value that did not fit | logger | — (only if any) |

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}, "flowchart": {"rankSpacing": 25}}}%%
flowchart TB
  VC[video_camera<br/>frame_id] --- TF[tracker_frames<br/>frame_id]
  TF --- TR[tracking<br/>frame_id, id]
  TR --- EX[experiment<br/>seq, frame_id, id]
  EX --- EF[experiment_frames<br/>seq, frame_id]
  EF -- seq = scene_seq --- R[render<br/>render_idx, scene_seq, frame_id]
  R -- render_idx = frame_id --- VS[video_stimulus<br/>frame_id]
```

### `tracking`

The main behaviour table: position, speed and orientation of every fly in every analysed camera frame, in
pixels and in mm. Most analyses start here.

One row per fly per tracked frame, after tracking has initialised. Missed detections are
flagged (`detected = False`, positions `NaN`) rather than filled with stale values.

| column | type | unit | meaning |
|---|---|---|---|
| `frame_id` | int64 | | camera frame |
| `id` | int64 | | fly identity (0 … n−1), stable across the run |
| `detected` | bool | | a blob was assigned to this fly in this frame |
| `frames_missing` | int64 | frames | consecutive frames without a detection (0 when detected) |
| `x_px`, `y_px` | float64 | px | measured centroid (NaN when missed, unless `tracker.fallback_to_prediction`) |
| `angle` | float64 | rad | body-axis angle from `fitEllipse` (0…π, no head/tail) |
| `angle_smooth` | float64 | rad | axis angle, exponentially smoothed (`tracker.smoothing_tau_s`) |
| `heading` | float64 | rad | head direction (−π…π): the axis end closest to the motion direction |
| `velocity` | float64 | px/s | raw speed over ≥ `tracker.velocity_window_s` |
| `direction` | float64 | rad | raw direction of motion |
| `velocity_smooth` | float64 | px/s | smoothed speed |
| `direction_smooth` | float64 | rad | smoothed direction; updated only while speed > `tracker.moving_threshold` |
| `angular_velocity_smooth` | float64 | rad/s | rate of change of `angle_smooth` |
| `future_x_px`, `future_y_px` | float64 | px | Kalman position extrapolated `tracker.prediction_lead_s` ahead |
| `x_mm`, `y_mm` | float64 | mm | `(x_px − cx) · mm_per_px`, arena-centred |
| `future_x_mm`, `future_y_mm` | float64 | mm | same for the prediction |
| `velocity_mm_s`, `velocity_smooth_mm_s` | float64 | mm/s | speeds in mm/s |

### `tracker_frames`

Timing and detection count for each analysed camera frame. Use it to check how many flies were seen per
frame and how long tracking took.

One row per tracked frame (also before initialisation).

| column | type | meaning |
|---|---|---|
| `frame_id` | int64 | camera frame |
| `t_cam_ns` | int64 | exposure start, camera clock |
| `t_host_ns` | int64 | frame available on the host (monotonic) |
| `t_track_ns` | int64 | tracking finished |
| `n_detected` | int64 | blobs detected |
| `initialized` | bool | tracker has all `n_targets` tracks |
| `used_split` | bool | a merged blob was split this frame |
| `skipped_total` | int64 | cumulative frames the tracker skipped to stay on the newest frame |

Frames the tracker skipped have **no row** here (they are still in `camera.mp4`).

### `experiment`

What the experiment decided about each fly at each update, e.g. whether it was on the stimulus. The
experiment-specific columns are what you analyse for the task itself.

One row per fly per experiment update. Common columns, then the experiment's own
`fly_record()` columns.

| column | type | meaning |
|---|---|---|
| `seq` | int64 | update number (= `experiment_frames.seq`, = `render.scene_seq`) |
| `frame_id` | int64 | tracked frame used (−1 before the first) |
| `fresh` | bool | `True` = driven by a new tracking result; `False` = 60 Hz fallback tick reusing the previous one |
| `t` | float64 | experiment clock, s since tracking initialised |
| `id` | int64 | fly |

Experiment-specific columns seen in the reference runs:

=== "strip/* (strip/conditions.py)"

    | column | type | meaning |
    |---|---|---|
    | `distance_from_centerline` | float64 | mm from the strip centre line (`inf` if none) |
    | `on_strip` | bool | fly on the strip (geometry, not pixels) |
    | `red_at_position`, `green_at_position`, `blue_at_position` | float64 | stimulus drive (0–1) under the fly |

=== "trail/* (trail/task.py `TrailTask.record`)"

    | column | type | meaning |
    |---|---|---|
    | `in_task` | bool | fly inside the task region |
    | `engaged` | bool | fly engaged with the trail |
    | `on_stimulus` | bool | fly on the drawn trail |
    | `distance_from_trail` | float64 | mm to the trail |
    | `time_since_last_encounter` | float64 | s |
    | `red_at_position`, `green_at_position`, `blue_at_position` | float64 | drive (0–1) under the fly |
    | `engagement_path` | float64 (30, 2) | the lasso path in mm (NaN when none) |

Other experiments log other columns; check the experiment's `fly_record()` in
`experiments/<family>/<name>/experiment.py` and the [Experiments](../experiments/index.md) pages.

### `experiment_frames`

One line per stimulus update: which schedule segment was running and what the stimulus looked like overall
(not per fly). Use it to split a run into its segments.

One row per experiment update.

| column | type | meaning |
|---|---|---|
| `seq`, `frame_id`, `fresh`, `t` | | as in `experiment` |
| `t_logic_ns` | int64 | update finished (scene published) |
| `n_vertices` | int64 | triangle vertices in the scene |
| `t_cam_ns`, `t_host_ns` | int64 | timestamps of the tracked frame used |
| `segment_index`, `segment` | int64, str | current schedule segment |

Plus the experiment's `frame_record()` columns, e.g.:

=== "strip/gradient_motion"

    `condition` (str, segment name), `stimulus_mode` (int: 0 none, 1 strip, 2 surround,
    3 gradient, 4 grating — legacy numbering).

=== "trail/closed_loop_trail"

    `show` (bool, trail shown), `radius` (mm), `n_rings`, `width` (mm), `mode` (str),
    `lasso` (bool), `background_r`, `background_g`, `background_b` (drive 0–1).

### `render`

When each projector image was actually shown, and which camera frame it was based on. This is the table the
latency numbers in `summary.json` come from.

One row per projector flip — the full timestamp chain from camera to vblank.

| column | type | meaning |
|---|---|---|
| `render_idx` | int64 | flip counter (= `video_stimulus.frame_id`) |
| `scene_seq` | int64 | experiment update shown (= `experiment_frames.seq`) |
| `frame_id` | int64 | camera frame that update used |
| `t_cam_ns` | int64 | exposure start of that frame (camera clock) |
| `t_host_ns` | int64 | that frame available on host; ≤ 0 before the experiment started |
| `t_track_ns` | int64 | tracked |
| `t_logic_ns` | int64 | experiment update done |
| `t_submit_ns` | int64 | draw submitted to the GPU |
| `t_flip_ns` | int64 | vblank (after `glFinish`, `display.finish_after_flip`) |
| `stale` | bool | no new scene for `display.stale_scene_ms`; see `scene_stale` in [Events](events.md) |

### `video_camera`, `video_stimulus`

The link between the videos and the tables: which camera frame (or projector flip) sits at which frame number
in `camera.mp4` / `stimulus.mp4`. Use them to jump to the video frame of an interesting moment.

One row per frame written to the video. `video_index` is the frame number in the mp4.

| column | type | `video_camera` | `video_stimulus` |
|---|---|---|---|
| `video_index` | int64 | frame index in `camera.mp4` | frame index in `stimulus.mp4` |
| `ring_index` | int64 | shared-memory slot (diagnostic) | same |
| `frame_id` | int64 | camera frame | **`render_idx`** of the flip |
| `t_cam_ns` | int64 | exposure start | exposure start of the frame the shown scene used |
| `t_host_ns` | int64 | frame on host | **flip time** (`t_flip_ns`) |
| `torn` | bool | always `False` (torn frames are not written; counted in `recording_done`) | same |

### `events`

A time-stamped diary of notable moments in the run: segment changes, a lost fly found again, the arena check,
the end of the experiment. The same events are printed at the end of a terminal run.

| column | type | meaning |
|---|---|---|
| `t_ns` | int64 | monotonic time |
| `source` | str | stage (`camera`, `tracker`, `experiment`, `renderer`, `recorder_*`) |
| `event` | str | name, e.g. `segment`, `track_reacquired`, `arena_check` |
| `data` | str | JSON object, or a plain string for some events (`tracking_initialized`: the frame id; `camera_stopped`: `frames=… gaps=…`) |

Full list of event names: [Events](events.md).

### `_rejected`

Normally absent. If it exists, some values could not be stored in their table and were kept here instead;
report it to a developer.

Present only when a value did not fit its table's type (see
[Logger & HDF5 tables](../technical/logger.md)). Columns: `table` (str), `reason` (str),
`values_json` (str: the row's key fields plus the original values). The affected cells in the
table hold the fill value (`NaN` / `-1` / `""` / `False`).

---

## `data_legacy.h5`

!!! user "In plain words"
    The same run in the **old FlyProjection format**, so existing analysis notebooks
    (`observer.ipynb`) keep working. Positions are in pixels, colours 0–255, as before.

Written by `src/flyclopszero/analysis/export_legacy.py` (`export_legacy(session_dir)`; also
`python -m flyclopszero.analysis.export_legacy <session_dir> [--out F] [--legacy-color-bug]`).

| dataset | shape | contents |
|---|---|---|
| `/data` | (n_updates, n_targets), structured | one row per **fresh** experiment update, one column per fly |
| `/metadata` | (n_updates,) | `timestamp` (Unix s, from `t_logic_ns` + wall anchor), `frame_number` (0, 1, 2…) |
| attrs | | `experiment_name`, `experiment_dir`, `converted_from = "FlyCLOPS-Zero"` |

`/data` fields (trail run):

| field | from | conversion |
|---|---|---|
| `id` | fly id | |
| `position_x`, `position_y` | `tracking.x_px`, `y_px` | px |
| `velocity`, `velocity_smooth`, `angle`, `angle_smooth`, `direction`, `direction_smooth`, `angular_velocity_smooth` | `tracking` | as is (px/s, rad) |
| `time_since_start` | `experiment_frames.t` | s |
| `fresh` and every experiment column | `experiment` | renamed `engaged → engagement`, `in_task → intask` |
| `distance_from_trail`, `distance_from_centerline`, `distance_from_center` | | mm → **px** (`inf` when not finite) |
| `*_at_position` | | 0–1 → **0–255** |
| `engagement_path` | | mm → camera px, `uint16` (30, 2) |

Colours are written to the **correct** channels. Legacy stored green under `blue_at_position`;
`--legacy-color-bug` reproduces that swap for bit-for-bit comparisons.

---

## Recipes (Python / pandas)

These snippets were run on the synthetic reference sessions (see the top of the page) with the
`flyclops-zero` environment. Set `session` to a session folder first.

```python title="Load any table as a DataFrame"
import json
import h5py
import numpy as np
import pandas as pd

session = "/mnt/sda1/FlyCLOPS-data/_unassigned/20261130_115612_trail-closed_loop_trail-blueback_trail"

def load_table(session, name):
    """One data.h5 table as a DataFrame (strings decoded; array columns kept as arrays)."""
    with h5py.File(f"{session}/data.h5", "r") as f:
        a = f[name][()]
    cols = {}
    for n in a.dtype.names:
        col = a[n]
        if col.ndim > 1:                    # e.g. engagement_path, (30, 2) per row
            cols[n] = list(col)
        elif col.dtype.kind == "O":         # variable-length strings come back as bytes
            cols[n] = [x.decode() if isinstance(x, bytes) else x for x in col]
        else:
            cols[n] = col
    return pd.DataFrame(cols)

with h5py.File(f"{session}/data.h5", "r") as f:
    print(list(f.keys()))   # the tables in this file
```

```python title="Join tracking and experiment by frame_id, add the segment"
trk = load_table(session, "tracking")
exp = load_table(session, "experiment")
ef = load_table(session, "experiment_frames")

fresh = exp[exp["fresh"]]                     # updates driven by a new tracking result
both = (fresh.merge(trk, on=["frame_id", "id"], how="left", suffixes=("", "_trk"))
             .merge(ef[["seq", "segment"]], on="seq", how="left"))
print(both[["frame_id", "id", "t", "segment", "x_mm", "y_mm"]].head())
print(both.groupby("segment")["velocity_smooth_mm_s"].mean())
```

Output (synthetic flies):

```text
   frame_id  id         t  segment       x_mm      y_mm
0        14   0  0.000000  burn_in  13.467215 -7.627661
1        14   1  0.000000  burn_in   0.043469 -2.252423
2        14   2  0.000000  burn_in   1.995209 -0.741003
3        15   0  0.029995  burn_in  13.556640 -7.704173
4        15   1  0.029995  burn_in   0.176121 -2.236720
segment
burn_in    10.153052
stim        8.086430
Name: velocity_smooth_mm_s, dtype: float64
```

```python title="Convert monotonic timestamps to wall-clock time"
tf = load_table(session, "tracker_frames")
with open(f"{session}/session.json") as f:
    wall0 = json.load(f)["wall_ns_at_monotonic0"]
tf["wall_utc"] = pd.to_datetime(tf["t_host_ns"] + wall0, unit="ns", utc=True)
from datetime import datetime
tf["wall_local"] = tf["wall_utc"].dt.tz_convert(datetime.now().astimezone().tzinfo)  # this PC's time zone
print(tf[["frame_id", "t_host_ns", "wall_local"]].head(3))
```

!!! note
    Use the `t_host_ns` / `t_logic_ns` / `t_flip_ns` / `t_ns` columns for wall clock (they are
    host monotonic). `t_cam_ns` is on the camera clock; convert it first with
    `logs/camera_clock.json` (`t_host = t_cam + offset_ns`).

```python title="Read the camera frame for a frame_id"
import cv2

vc = load_table(session, "video_camera")
fid = 120                                                  # any frame_id
vi = int(vc.loc[vc["frame_id"] == fid, "video_index"].iloc[0])
cap = cv2.VideoCapture(f"{session}/camera.mp4")
cap.set(cv2.CAP_PROP_POS_FRAMES, vi)                       # seeking is exact on a cleanly closed file
ok, img = cap.read()                                       # (2048, 2048, 3) uint8
cap.release()
```

```python title="Read the stimulus that was on the projector when that camera frame arrived"
vs = load_table(session, "video_stimulus")                 # t_host_ns = flip time
t_frame = int(vc.loc[vc["frame_id"] == fid, "t_host_ns"].iloc[0])
k = np.searchsorted(vs["t_host_ns"].values, t_frame, side="right") - 1   # last flip before it
cap = cv2.VideoCapture(f"{session}/stimulus.mp4")
cap.set(cv2.CAP_PROP_POS_FRAMES, int(vs["video_index"].iloc[k]))
ok, stim = cap.read()                                      # (512, 512, 3), camera space
cap.release()
```

This is the same pairing `overlay_x20.mp4` uses (`analysis/overlay.py`).

```python title="Events and latency"
ev = load_table(session, "events")
reacq = ev[ev["event"] == "track_reacquired"]["data"].map(json.loads).apply(pd.Series)
print(reacq.head(3))

r = load_table(session, "render")
r = r[r["t_host_ns"] > 0]
print(((r["t_flip_ns"] - r["t_host_ns"]) / 1e6).quantile([.5, .95, .99]))   # frame -> vblank, ms
```

```python title="Legacy layout"
with h5py.File(f"{session}/data_legacy.h5", "r") as f:
    d, m = f["data"][()], f["metadata"][()]
print(d.shape)                  # (n_updates, n_flies)
print(d["position_x"][:2])      # px, one column per fly
```

---

## See also

- [Your data files](../user-guide/data-outputs.md) — technician's tour of a session folder
- [Reviewing a run](../user-guide/review.md) and [Datasets & groups](../user-guide/datasets.md)
- [Logger & HDF5 tables](../technical/logger.md) — how the tables are written
- [Datasets & metadata internals](../technical/datasets.md)
- [Events](events.md) — every event name
- [Configuration keys](configuration.md) — `tracker.*`, `display.*`, `recording.*`, `postprocess.*`
- [Recorder stage](../technical/recorder.md) — fragmented mp4, torn frames
- [Managing calibrations](../user-guide/calibrations.md) — the calibration store
- [Python API: analysis](api/analysis.md) and [datasets](api/datasets.md)
