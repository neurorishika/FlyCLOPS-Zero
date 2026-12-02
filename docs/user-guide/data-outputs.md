# Your data files <span class="lvl lvl-user">TECHNICIAN</span>

Every run writes one **session folder** holding everything about that run: the fly details,
all tracking and stimulus data, both videos, the settings used and the logs. This page says
what each file is, which one to open for what, how to check a run went well, and how much
disk space runs take.

!!! user "In plain words"
    - One run = one folder: `/mnt/sda1/FlyCLOPS-data/<dataset>/<group>/<run tag>/`.
    - The most important files are **`metadata.json`** (what was run, and your review),
      **`data.h5`** (all the numbers) and **`camera.mp4`** (the full video).
    - Never edit, rename or delete files inside a session folder.

More in short:

- When the run is finished, its files are **locked** (read-only), except `metadata.json`.
- To *see* a run quickly, watch **`overlay_x20.mp4`**.
- To *check* a run, look at the Review page or at **`summary.json`**.

---

## Where the folder is

```text
<data folder>/<dataset>/<group>/<run tag>/
/mnt/sda1/FlyCLOPS-data/OrcoCsChr_gradient/OrcoCsChr/20261130_RU12_bh_ol_r01_fcz1_0m_4f/
```

- The **data folder** is shown on the console's Setup page (normally
  `/mnt/sda1/FlyCLOPS-data`, `data_dir` in `config.yaml`; outside the code folder since 2026-11-30).
  It is separate from the calibration store `/mnt/sda1/FlyCLOPS-rig/` on purpose: data is experiment
  output (bigger, backed up differently), the store is rig state.
- The full path is printed in the console's log at the start (`session /…`) and at the end
  (`session saved to /…`). After the run, the status bar shows `ready · last session /…`.
- Test runs go to `<data folder>/_unassigned/<YYYYMMDD_HHMMSS>_<experiment>[_<name>]/`
  (see [Datasets & groups](datasets.md#test-runs-data_unassigned)).

??? tech "Under the hood"
    The data root is, in order: `--data-dir`, the folder the console remembers (Qt `QSettings`
    `FlyCLOPS-Zero/run-console`, key `data_dir`, plus up to 8 recent folders), else `data_dir` in
    `config.yaml` (`scripts/run_experiment.py`, `run/console.py`). The group folder comes from
    `schema.group_label()` / `group_folder()` and the run tag from `schema.run_tag()`
    (`src/flyclopszero/datasets/schema.py`); if that folder already exists, the run number is raised until
    the name is free (`prepare_run` in `run/session.py`).

---

## What is in a session folder

A real session folder after a run (synthetic-camera rehearsal of `strip/gradient_motion`):

```console
$ ls -l 20261130_RU0_bh_ol_r01_fcz1_4m_0f/
calibration.h5           15 MB    ← copy of the calibration the run used (since 2026-11-30)
camera.mp4               35 MB    ← every camera frame
data.h5                 851 kB    ← all the tables
data_legacy.h5          610 kB    ← old FlyProjection layout (written after the review)
experiment_result.json  109 B
experiment_setup.json   813 B
experiment_source/                ← copy of the experiment code that ran
logs/                             ← one log per stage
metadata.json           2.4 kB    ← fly details, outcome, review
overlay_x20.mp4         163 kB    ← camera + stimulus at 20× (written after the review)
session.json            7.5 kB    ← all settings, code version, calibration
source_diff.patch        88 kB    ← only when the code had uncommitted changes
source_untracked.tar.gz 3.4 kB    ← only when the code had uncommitted changes
stimulus.mp4            545 kB    ← what the projector showed
summary.json            2.8 kB    ← latency and dropped-frame statistics
```

| File | What it is | Open it to… (with) |
|---|---|---|
| **`metadata.json`** | The run's record: fly details (`pre`), counterbalancing (`balance`), outcome (`run`), review (`post`). | check what was run and how it was judged (any text editor; [example below](#metadatajson)) |
| **`data.h5`** | All tables: tracking per fly per frame (px and mm), experiment values per fly, the stimulus parameters, every projector frame with timestamps, video indexes, events. | analyse behaviour (Python (`h5py`, `pandas`), HDFView. Full column list: [Data files & tables](../reference/data-files.md)) |
| **`camera.mp4`** | Every camera frame, full resolution (2048 × 2048), at the camera rate (~108 fps). The original recording. | re-track, check what really happened (VLC, any video player (large)) |
| **`stimulus.mp4`** | What the projector drew, as 512 × 512 images in camera coordinates, at the projector rate (59.81 Hz). | see exactly what the flies were shown (any video player) |
| **`overlay_x20.mp4`** | Camera image (1024 px) with the stimulus blended on top, 20× faster than real time. Made after the review. | **look at a run quickly** (any video player) |
| **`data_legacy.h5`** | The same data in the old FlyProjection layout. Made after the review. | use the old `observer.ipynb` analysis (Python) |
| **`summary.json`** | Statistics: camera fps, skipped/lost frames, missed projector frames, latencies, events. | **check the run was technically OK** (text editor; [how to read it](#checking-a-run-with-summaryjson)) |
| **`session.json`** | Everything needed to reproduce the run: full configuration, code version (git commit), calibration (store id, original file, checksum), start time, command line. | answer "which settings/calibration was this?" (text editor) |
| **`calibration.h5`** | A copy of the calibration the run used (px ↔ mm, projection map, flat-field), checked against the original by SHA-1. Every stage of the run loaded this copy, so the session stays self-contained whatever later happens to the calibration store. | re-compute mm from px, or check the calibration of an old run (Python (`flyclopszero.calibration.model.load_calibration`); [Managing calibrations](calibrations.md)) |
| **`experiment_setup.json`** | The schedule the experiment chose (segment names, start times, durations) and the counterbalanced order. | check the segment order and timing (text editor) |
| **`experiment_result.json`** | How the experiment ended: `reason` (`schedule_complete`, `max_duration`, `stopped`, `init_timeout`, `error`), end time, planned total. | see why a run ended (text editor) |
| **`experiment_source/`** | A copy of the experiment's code and settings as they ran, with `MANIFEST.json` (file checksums). | know exactly which experiment version ran (file browser) |
| **`source_diff.patch`**, **`source_untracked.tar.gz`** | Only present if the software had changes not yet committed to git: the exact changes. | (for the maintainer) |
| **`logs/`** | One log per stage, the video encoders' logs, and others (all listed below). | find out why a run failed (text editor) |

**Inside `logs/`**:

- one log per stage: `camera.log`, `tracker.log`, `experiment.log`, `renderer.log`,
  `recorder_camera.log`, `recorder_stimulus.log`, `logger.log`;
- the video encoders' logs: `ffmpeg_camera.log`, `ffmpeg_stimulus.log`;

and besides those:

- `<stage>.crash`: **normally empty (0 bytes)**. If a stage crashed hard, its last trace is here.
- `camera_info.json`: the camera model, image size and frame rate.
- `camera_clock.json`: the camera clock sync (real camera only).
- `addresses.json`: internal message addresses (ignore).
- `supervisor.log`: only if the terminal was closed during a run. The run's messages
  continue here.

!!! safety "Don't change session folders"
    - Do not edit, rename, move or delete anything inside a session folder, and do not
      rename the group or dataset folders. To fix fly details, review the run again
      ([Reviewing later](review.md#reviewing-later-scriptsdatasetspy-review)).
    - `metadata.json` may be readable only by your user account (permissions `-rw-------`).
      That is normal.
    - Do not open `data.h5` while a run is still writing it.

??? tech "Under the hood: where the extra files come from"
    - `calibration.h5`: `prepare_run()` (`run/session.py`) copies the resolved calibration and refuses to start
      if the copy's SHA-1 differs; every stage checks it loaded that SHA-1 (`_calibration_sha1`).
    - `experiment_source/`: `experiments/registry.py: snapshot()` copies the experiment folder plus the files of
      each family folder above it, with `MANIFEST.json` (SHA-256 per file); `metadata.json: code_hash` is
      computed from it.
    - `source_diff.patch` / `source_untracked.tar.gz`: `git_info()` (`run/session.py`) on a dirty tree:
      `git diff HEAD --binary` over `src`, `processes`, `experiments`, `scripts`, `config.yaml`, and untracked
      `.py`/`.yaml`/`.json` files under 1 MB; names and hashes are in `session.json: git`.
    - `logs/<stage>.log`: each stage process (`core/runtime.py`) logs there, including its stdout/stderr;
      `<stage>.crash` is its `faulthandler` file, written only on a hard crash (e.g. a segfault in a native library).
    - `logs/camera_info.json` and `logs/camera_clock.json` come from `processes/camera_process.py`;
      `logs/supervisor.log` from `scripts/run_experiment.py` after a SIGHUP (terminal closed).

---

## Which file for what

| I want to… | Use |
|---|---|
| see quickly whether the flies behaved and the stimulus was right | `overlay_x20.mp4` |
| check the run was technically fine | the Review page, or `summary.json` |
| know which flies, age, starvation, who ran it, and the decision | `metadata.json`, or the dataset's `runs.csv` (all runs in one table) |
| know the order of conditions | `metadata.json → balance.order`, `experiment_setup.json`, or the `order` column of `runs.csv` |
| analyse fly positions, speeds, on-stimulus | `data.h5` (tables `tracking`, `experiment`) |
| use the old analysis notebook | `data_legacy.h5` |
| look at a single frame in full detail | `camera.mp4` |
| find out why a run failed | the Review page's reason, then `logs/<stage>.log` named in it |

??? tech "Under the hood: reading the files"
    - Each `data.h5` table is a 1-D structured HDF5 dataset (`core/tables.py`):
      `pd.DataFrame(h5py.File(p, "r")["tracking"][()])` loads one; string columns come back as bytes.
    - Joins: `tracking` with `tracker_frames` and `video_camera` on `frame_id`; `experiment` with
      `experiment_frames` on `seq`. `video_camera.video_index` is the frame number in `camera.mp4`.
    - Columns ending in `_ns` are monotonic nanoseconds; wall clock = `session.json: wall_ns_at_monotonic0` + value.
    - `runs.csv` is rebuilt by `Dataset.write_index()` (`datasets/store.py`) from every session's `metadata.json`
      (lab template columns, then status, decision, rejection category and reason, `order`, `session` …), so edit
      the review, not the CSV.
    - `data_legacy.h5` is written by `analysis/export_legacy.py: export_legacy` (`postprocess.legacy_export`).
    - Recipes and every column: [Data files & tables](../reference/data-files.md#recipes-python-pandas).

---

## `metadata.json`

The record of the run. Excerpt from a real (rehearsal) run, reviewed and included:

```json title="metadata.json (excerpt)"
{
  "schema": "flyclopszero.run_metadata",
  "schema_version": 1,
  "dataset": "autotest",
  "experiment": "strip/gradient_motion",
  "pre": {
    "date": "20261130", "time": "11:44:54", "run_number": 1, "rig_id": "fcz1",
    "experimenter": "RU0", "assay_type": "strip", "loop": "open",
    "arena": 150.0, "num_arenas": 1, "temperature": "", "humidity": "",
    "starvation_h": 0.0, "sex": "male", "females_differ": false,
    "num_males": 4, "num_females": 0,
    "genotype_male": "AUTOTEST", "manipulation_male": "none",
    "dob_male": "20261126", "age_male": 4,
    "species_male": "Drosophila melanogaster", "strain_male": "",
    "n_targets": 4,
    "run_tag": "20261130_RU0_bh_ol_r01_fcz1_4m_0f"
  },
  "balance": {
    "cell": {"experiment": "strip/gradient_motion", "genotype": "AUTOTEST", "sex": "male"},
    "n_history": 0,
    "order": {"order": ["burn_in", "gradient", "grating"], "scheme": "permutations",
              "n_candidates": 6, "n_history": 0, "n_history_matching": 0,
              "min_count": 0, "pool_size": 6}
  },
  "run": {
    "status": "completed",
    "reason": "schedule_complete",
    "exit_code": 0,
    "duration_s": 12.008681901,
    "schedule_s": 12.0,
    "ended_at": "2026-11-30T11:45:07",
    "summary": {
      "camera_fps": 100.00053000280901, "tracker_frames": 1226, "tracker_skipped": 12,
      "missed_vblanks": 0, "render_frames": 686,
      "frame_to_flip_ms": {"p50": 12.77, "p95": 18.41, "p99": 21.33, "max": 76.64}
    }
  },
  "post": {
    "verified": true, "decision": "include", "rejection_category": "", "rejection_reason": "",
    "notes": "", "reviewed_by": "RU0", "reviewed_at": "2026-11-30T11:45:07", "corrections": {}
  },
  "code_hash": "cbb7dac3df8b"
}
```

In plain words:

- **`pre`**: everything on the Setup form, plus derived fields (age, run tag, number of
  flies `n_targets`). Fields of an absent sex are empty.
- **`balance`**: the counterbalancing cell (dataset × group × sex), how many earlier
  counted runs it had (`n_history`), and the order chosen.
- **`run`**: `status` (`completed` / `truncated` / `stopped` / `failed`), the `reason`, how
  long it ran vs the plan (`duration_s` / `schedule_s`, seconds), and key numbers from
  `summary.json`. While a run is in progress, `status` is `running`. A folder still showing
  `running` after the run means the run was interrupted badly (power cut, crash of the
  console itself).
- **`post`**: your review. Empty `{}` = awaiting review. `reviewed_by: "auto"` = automatic.
- **`code_hash`**: a short fingerprint of the experiment code that ran. Runs with the same
  hash ran identical experiment code.

??? tech "Under the hood: when each part is written"
    | When | What is written |
    |---|---|
    | Start pressed (`prepare_run`) | session folder, `logs/`, `experiment_source/` (+ `MANIFEST.json`), `metadata.json` with `pre`, `balance.cell`, `balance.n_history`, `code_hash`, `run.status = "running"`; `runs.csv` rebuilt |
    | Stages starting (`RunSession.start`) | `session.json` (written twice: before and after the hardware is switched on, adding `hardware`), `source_diff.patch` / `source_untracked.tar.gz` if the git tree is dirty, `logs/addresses.json` |
    | Experiment setup | `experiment_setup.json` (schedule and order) |
    | During the run | `data.h5` (flushed every 1 s), `camera.mp4`, `stimulus.mp4` (fragmented MP4: playable even after a crash), `logs/*.log` |
    | Run end (`finish`) | `experiment_result.json`, `summary.json`, `metadata.json: run` + `balance.order`; `runs.csv` |
    | Review saved | `metadata.json: pre` (corrected) + `post`; `runs.csv` |
    | Post-processing | `data_legacy.h5`, `overlay_x20.mp4` |

    Schema details: [Datasets & metadata internals](../technical/datasets.md); tables:
    [Logger & HDF5 tables](../technical/logger.md) and [Data files & tables](../reference/data-files.md).

---

## Checking a run with `summary.json`

The Review page shows the main numbers. `summary.json` has all of them. Excerpt from a real
(synthetic-camera) run:

```json title="summary.json (excerpt)"
{
  "rows": {"events": 12, "experiment": 5072, "experiment_frames": 1268, "render": 807,
           "tracker_frames": 1257, "tracking": 4972, "video_camera": 1425, "video_stimulus": 807},
  "tracking_ms": {"p50": 16.25, "p95": 22.96, "p99": 25.75, "max": 35.12},
  "tracker_frames": 1257,
  "tracker_skipped": 167,
  "camera_fps": 98.22,
  "frame_to_flip_ms": {"p50": 23.55, "p95": 35.24, "p99": 46.31, "max": 105.59},
  "flip_interval_ms": {"p50": 17.41, "p95": 18.28, "p99": 20.13, "max": 51.53},
  "missed_vblanks": 1,
  "render_frames": 807,
  "camera_video_frames": 1425,
  "camera_video_missing_ids": 0,
  "stimulus_video_frames": 807,
  "log_rows_dropped": {},
  "events": ["…", "recorder_camera:recording_done written=1425 lost=0 (of which torn=0) rc=0"]
}
```

(The synthetic camera on a busy PC is slower than the real rig, so its latencies are higher
than the real-rig values below.)

| Key | Plain meaning | Healthy on the real rig | Act when |
|---|---|---|---|
| `camera_fps` | camera frames per second (camera's own clock) | ≈ 108 | well below 100 |
| `tracker_skipped` | frames the tracker skipped to stay current | 0 (a few is OK) | more than ~1 % of `tracker_frames` |
| `tracking_ms.p50` | time from frame available to fly positions | ≈ 5 ms | above ~15 ms |
| `frame_to_flip_ms.p50` / `.p95` | time from camera frame to the projector frame showing the result | ≈ 12–16 / ≈ 17–21 ms | p50 above ~25 ms |
| `flip_interval_ms.p50` | time between projector frames | 16.7 ms (59.81 Hz) | far from 16.7 |
| `missed_vblanks` | projector frames that came late (the previous image stayed one frame longer) | 0–1 per minute | many per minute |
| `camera_video_missing_ids` | camera frames missing from `camera.mp4` | **0** | any value above 0 |
| `camera_video_frames` / `stimulus_video_frames` | frames in each video | ≈ run length × 108 / × 59.8 | 0 (no video was recorded) |
| `log_rows_dropped` | data rows a stage could not hand to the logger | **`{}`** (empty) | not empty |
| `rows_rejected` | rows that did not fit their table (kept in `data.h5/_rejected`) | absent | present |
| `data_h5_repaired` | `data.h5` had to be repaired after a crash | absent | present: tell the maintainer |
| `events` | the run's events, e.g. `tracker:arena_check {… "center_offset_mm": 0.45 …}`, `recording_done written=… lost=0` | `lost=0`, arena offset < 1 mm | `lost` > 0, arena offset > 1 mm |

!!! tip "Quick check from a terminal"
    ```bash
    python -c "import json,sys; s=json.load(open(sys.argv[1])); print({k: s.get(k) for k in ('camera_fps','tracker_skipped','missed_vblanks','camera_video_missing_ids','log_rows_dropped')})" summary.json
    ```

??? tech "Under the hood"
    `summary.json` is written by `src/flyclopszero/analysis/summary.py: summarize_session` at
    the end of `RunSession.finish()`. It reads `data.h5` (and repairs a file left "open for
    write" with `h5clear -s`), `logs/camera_clock.json` (adds `exposure_start_to_host_ms`,
    `fly_state_age_ms`, `camera_clock` on the real camera), and scans the stage logs for
    `log rows dropped`. `missed_vblanks` counts flip intervals above 1.5 × the median.
    Real-rig reference values: [Performance & latency](../technical/performance.md).

---

<figure markdown="span">
  [![camera.mp4 vs stimulus.mp4](../assets/real/real_camera_vs_stimulus.png){ loading=lazy width="900" }](../assets/real/real_camera_vs_stimulus.png)
  <figcaption>The two videos of the same moment from a run on real fly footage: <code>camera.mp4</code> (left) and <code>stimulus.mp4</code> (right, the stimulus in camera coordinates, so it lines up pixel for pixel after scaling). <i>Click the image to enlarge.</i></figcaption>
</figure>

## The overlay video

`overlay_x20.mp4` shows each camera frame with the stimulus that was **actually on the
projector at that moment** blended on top (at 45 % opacity), shrunk to 1024 × 1024 and sped
up 20×. A 21-minute run gives a video of about 1 minute.

To watch it, double-click it in the file manager, or:

```bash
xdg-open /mnt/sda1/FlyCLOPS-data/OrcoCsChr_gradient/OrcoCsChr/20261130_RU12_bh_ol_r01_fcz1_0m_4f/overlay_x20.mp4
```

What to look for:

- the stimulus sits where it should in the arena (strip through the centre, trail
  behind the flies, rings centred);
- the stimulus changes at the segment boundaries, in the order on the Review page;
- flies are alive and moving at the end.

If the overlay is missing (post-processing failed, or the console was closed early), make it
again from a terminal. Choose a quiet moment, not during a run:

```bash
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
python -m flyclopszero.analysis.overlay <session folder> --speedup 20 --size 1024
python -m flyclopszero.analysis.export_legacy <session folder>      # data_legacy.h5
```

(`--speedup 1`, the default, writes `overlay.mp4` at real speed.) A missing file can be written into a
[locked session](#locked-sessions) (the folder stays writable), but replacing an existing
`overlay_x20.mp4` or `data_legacy.h5` needs `python scripts/datasets.py unlock <session folder>` first.

??? tech "Under the hood"
    `make_overlay()` in `src/flyclopszero/analysis/overlay.py`. Each camera frame is paired with the last
    stimulus frame flipped before it arrived, using the host timestamps of the `video_camera` and
    `video_stimulus` tables in `data.h5` (not by frame count, so the two rates need not match). Every
    `speedup`-th camera frame is kept and written at the camera rate; stimulus pixels brighter than 8 are
    blended with `alpha = 0.45`; each frame is labelled with time and `frame_id`. Encoded by piping raw
    frames to `ffmpeg` (`h264_nvenc`). Settings for the automatic one: `postprocess.overlay_speedup`
    (20, 0 = off) and `postprocess.overlay_size` (1024).

---

<figure markdown="span">
  ![overlay_x20.mp4 frame](../assets/real/real_overlay_frame.png){ loading=lazy width="600" }
  <figcaption>A frame of <code>overlay_x20.mp4</code> from the same run: camera image with the stimulus blended on top, time and frame id in yellow. Here one fly (top) is walking on the magenta trail the experiment drew from its own path; the blue is the blue background.</figcaption>
</figure>

## Locked sessions

When a run is completely finished (after the review and post-processing, i.e. when the console shows
`ready`), every file in its session folder becomes **read-only**, except `metadata.json`. The log then
shows `session locked (N files read-only; metadata.json stays writable)`. Since 2026-11-30; older runs
are not locked.

- `data.h5`, the videos, `calibration.h5`, `session.json`, `summary.json`, `logs/`, `data_legacy.h5` and
  the overlay cannot be overwritten by mistake, e.g. by an analysis script.
- `metadata.json` stays writable, so reviewing later (`python scripts/datasets.py review NAME`) and
  corrections keep working.
- The folders stay writable: you **can add** new files (your analysis results) next to the raw files.
- Writing into a locked file fails with `PermissionError: [Errno 13] Permission denied`. For a deliberate
  re-processing (e.g. re-running the legacy export), unlock the session first and lock it again after:

    ```bash
    python scripts/datasets.py unlock /mnt/sda1/FlyCLOPS-data/<dataset>/<group>/<run tag>
    # … re-process …
    python scripts/datasets.py lock /mnt/sda1/FlyCLOPS-data/<dataset>/<group>/<run tag>
    ```

??? tech "Under the hood"
    The last step of `RunSession.postprocess()` (after the console review; after `auto_review` for
    headless / `--metadata` runs; also for test runs) calls `datasets.store.lock_session`, which removes the
    owner/group/other write bits of every file except the top-level `metadata.json` (symlinks are skipped).
    `unlock_session` adds the owner write bit back; `session_locked` checks `data.h5`. Test:
    `tests/test_datasets.py::test_finished_session_is_locked`.

---

## Disk space

A run's size is almost all `camera.mp4`. Measured on the real rig (2026-11-28, closed-loop
trail test runs):

| File | Size |
|---|---|
| `camera.mp4` | about 65–100 MB per minute of recording (724 MB for an 11-minute run) |
| `data.h5` | about 2–3 MB per minute |
| `stimulus.mp4` | about 0.3 MB per minute |
| `overlay_x20.mp4` | a few MB |
| everything else | under 1 MB |

So plan for **about 1.5–2.5 GB per 21-minute run**, i.e. 15–25 GB for ten runs. The console's
Setup page shows the free space next to the data folder. It turns orange below 100 GB and
red below 20 GB. **Do not start a run when it is red.**

!!! note
    The camera video size depends on what the camera sees, so real runs with flies may
    differ a little from these numbers. Check with
    `du -sh /mnt/sda1/FlyCLOPS-data/<dataset>/*/*/` after your first runs.

??? tech "Under the hood"
    The camera video is NVENC H.264 at constant quantiser (`recording.camera`: `codec: h264_nvenc`,
    `preset: p4`, `qp: 20`, `scale: 1`; `scale: 2` records 1024 × 1024); the stimulus video uses `qp: 23`
    (`recording.stimulus`). The free-space chip is `SetupPanel._show_free` in
    `src/flyclopszero/datasets/form.py` (`shutil.disk_usage`; amber < 100 GB, red < 20 GB).

---

## Backing up

The rig disk is a working disk, not an archive. The data folder (`/mnt/sda1/FlyCLOPS-data`) and the
calibration store (`/mnt/sda1/FlyCLOPS-rig`) are on the **same disk** (`/mnt/sda1`): a disk failure
would lose both. So the rig **backs both up by itself every night at 02:30** to the lab's backup
share, `/mnt/hermes/FlyCLOPS-Zero/`. You don't have to copy anything by hand; you only check now and
then that it worked.

!!! user "In plain words"
    Every finished run in every dataset, plus the calibration store, is copied to
    `/mnt/hermes/FlyCLOPS-Zero/` every night. Nothing is ever deleted, on the rig or in the backup.
    Only the configured data folder is backed up.

The details:

- **What:** every finished run in every dataset (the whole dataset folder: `dataset.yaml`,
  `runs.csv`, group and session folders), plus the calibration store. Test runs in
  `_unassigned/` are **not** backed up.
- **Where:** `/mnt/hermes/FlyCLOPS-Zero/data/<dataset>/…` (the same folders as on the rig) and
  `/mnt/hermes/FlyCLOPS-Zero/calibrations/…`.
- **One way:** nothing on the rig is changed or deleted. Nothing in the backup is ever deleted
  either, even if it is deleted on the rig. The backed-up files are read-only.
- **Never during a run:** if an experiment is running at 02:30, the backup waits for it to end
  (up to 3 hours). A run that is still being recorded is copied the next night.
- **Only the configured data folder:** if you chose another folder in the console's **Data
  folder** selector, that folder is **not** backed up. Tell the maintainer.

### Check that it worked

```bash
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
python scripts/backup_data.py status
```

Look at two lines:

- `last success:` should show **last night's date** (usually a time just after 02:30) and `ok`. The
  line looks like `last success: 2026-11-30T14:50:33  ok  (0 files, 0.1 s)` (that one was a
  backup started by hand; `0 files` just means nothing had changed since the previous copy).
- `last attempt:` should say `ok`. If it says `FAILED: …`, see [Troubleshooting → Backup](troubleshooting.md#backup).

`status` also shows `destination: … (NOT AVAILABLE)` when the share is not reachable, whether the
`timer` is installed, and one line per dataset: `backed up` (with any unfinished sessions that
wait) or `left out` (and why).

### Extra backup, one dataset, leaving a dataset out

```bash
python scripts/backup_data.py now                               # back up now, e.g. before a long weekend (not during a run)
python scripts/backup_data.py now --dataset OrcoCsChr_gradient  # just one dataset
python scripts/backup_data.py now --dry-run                     # only list what would be copied
python scripts/backup_data.py exclude Practice_strip            # never back up this dataset (e.g. a practice dataset)
python scripts/backup_data.py include Practice_strip            # back it up again
```

All options: [Command line: `backup_data.py`](../reference/cli.md#backup_datapy).

!!! warning "Deleting from the rig"
    Delete data from the rig only with the maintainer's agreement, never a dataset that is still
    being collected, and only after `status` shows a recent `last success` (and the dataset is
    not `left out`). Copy or move whole session folders only: a session without its
    `metadata.json` is not usable data, and `runs.csv` can only be rebuilt from the
    `metadata.json` files.

??? tech "Under the hood"
    `scripts/backup_data.py nightly`, started by the systemd user timer `flyclops-backup.timer`,
    runs `flyclopszero.datasets.backup.run_backup`: one `rsync -rt --inplace` per dataset and
    one for the calibration store, without `--delete`, at `ionice -c3` / `nice 19`. A session is
    copied once it has `summary.json`, is locked, or has a final `run.status` (or nothing in it
    changed for 12 h). Changed files (e.g. `metadata.json` after a late review) replace their copy.
    The destination must already exist; an unmounted share is never written to. Every attempt is
    logged in `/mnt/sda1/FlyCLOPS-rig/backup/history.jsonl` (`last.json`, `last_ok.json`). Settings:
    [`config.yaml: backup`](../reference/configuration.md#backup); design and failure handling:
    [Datasets internals → Backups](../technical/datasets.md#backups).

---

## See also

- [Run console (GUI)](run-console.md) · [Reviewing a run](review.md) · [Datasets & groups](datasets.md)
- [Troubleshooting](troubleshooting.md)
- Reference: [Data files & tables](../reference/data-files.md) (every table and column), [Events](../reference/events.md),
  [Configuration keys](../reference/configuration.md) (`recording`, `postprocess`, `backup`),
  [Command line: `backup_data.py`](../reference/cli.md#backup_datapy)
- Technical: [Logger & HDF5 tables](../technical/logger.md), [Recorder stage](../technical/recorder.md),
  [Datasets & metadata internals](../technical/datasets.md), [Performance & latency](../technical/performance.md)
- Source: `src/flyclopszero/run/session.py`, `src/flyclopszero/analysis/summary.py`,
  `src/flyclopszero/analysis/overlay.py`, `src/flyclopszero/analysis/export_legacy.py`
