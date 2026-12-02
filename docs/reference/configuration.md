# Configuration keys

!!! user "In plain words"
    The rig's settings live in one text file, `config.yaml`; each experiment has its own small settings file
    with its numbers. You normally never edit either. To change one value for one run, use `--set` on the
    command line instead.

- **`config.yaml`** (top of the repository) says which camera to use, where the projector is, which
  calibration file is active, where data goes, and so on.
- **The experiment's settings file** holds the experiment's numbers (durations, widths, colours).
- The calibration wizard writes the camera and calibration settings for you, and the run console fills in
  everything else. For a one-off change, use `--set` (examples below) instead of editing the file.
- A misspelt setting is **refused** with a suggestion ("did you mean `late_latch_ms`?"), so a typo can never
  silently run with the wrong value.

!!! safety "Safety"
    `config.yaml` controls real hardware: the IR backlight plug, the LED panel and which calibration runs use.
    Change it only when you know why, keep a note of the old value, and never point
    `rig.calibration` at a calibration you have not verified (see [Verifying a calibration](../user-guide/verify-calibration.md)).
    Normally it stays `active`: switch calibrations with `scripts/calibrations.py activate`
    ([Managing calibrations](../user-guide/calibrations.md)). Calibrations must never be deleted.

## Where settings come from

!!! user "In plain words"
    Three layers, each overriding the one before: the rig file, then the experiment file, then anything you
    type with `--set`.

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}}}%%
flowchart TB
    A["config.yaml<br/>(rig: camera, display, hardware, ...)"] --> M((deep merge))
    B["experiments/&lt;family&gt;/&lt;name&gt;/&lt;variant&gt;.yaml<br/>(experiment: only)"] --> M
    M --> S["--set key.path=value<br/>(command line / run console)"]
    S --> R["final config<br/>(saved in session.json)"]
```

1. **`config.yaml`** (repo root) is loaded and validated by `load_rig_config()`
   (`src/flyclopszero/utils/config_loader.py`). An empty `experiment:` section is added if missing.
   `rig.calibration` is then resolved through the calibration store (`calibration/store.py:
   apply_to_config`): it becomes the absolute path of the calibration file, `rig.calibration_id` is set,
   and `camera.offset_x/offset_y`, `camera.width/height` and `camera.exposure_us` are **replaced by the values the
   calibration records**: from the registry for a stored calibration, from the file's own attributes for a file
   outside the store. The `config.yaml` values are only a fallback for files that do not record them (e.g.
   imported legacy files without those attributes).
2. **The experiment's YAML** (`experiments/<family>/<name>/config.yaml` or `<variant>.yaml`) is loaded by
   `load_config(experiment_id)`. It may contain only `experiment:` (and `legacy:`, the old script name, which is
   removed before the merge). It is **deep-merged** over the rig config with `deep_merge()`: nested mappings merge
   key by key, everything else (numbers, strings, **lists**) is replaced whole.
3. **Command-line overrides** are applied by `apply_overrides()` in `src/flyclopszero/run/session.py`, in this
   order: the shortcut flags (`--camera`, `--replay`, `--preview`, `--headless`, `--no-record`, `--duration`,
   `--fit-duration`; `--n-targets` for test runs), then `--set rig.calibration=…` if given (resolved like step 1:
   path, `rig.calibration_id`, and that calibration's ROI, size and exposure), then every other `--set KEY=VALUE`
   in the order given (so e.g. `--set camera.exposure_us=…` still wins).
4. The supervisor then adds runtime keys starting with `_` (`_experiment_id`, `_calibration_sha1`,
   `_measured_fps`, `_metadata`, `_balance`). These cannot be set by you.

The final, merged config of every run is saved in the session folder's `session.json`
(see [Data files](data-files.md)).

| Flag | Same as |
|---|---|
| `--camera synthetic` | `camera.type: synthetic` |
| `--replay VIDEO` | `camera.type: replay` and `camera.path: <absolute path of VIDEO>` |
| `--preview` | `display.preview: true` |
| `--headless` | `display.headless: true` |
| `--no-record` | `recording.camera.enabled: false` and `recording.stimulus.enabled: false` |
| `--duration S` | `experiment.max_duration_s: S` |
| `--fit-duration S` | `experiment.fit_duration_s: S` |
| `--n-targets N` (test runs only) | `experiment.n_targets: N` |
| `--data-dir DIR` | replaces `data_dir` for this run (and the console's remembered folder) |

## Validation rules

!!! user "In plain words"
    Three rules keep the settings honest: unknown names are refused, experiment files cannot touch the rig,
    and `--set` cannot invent new names.

!!! tech "Under the hood"
    `src/flyclopszero/utils/config_schema.py` lists every key the code reads. Schema nodes are `LEAF` (any value),
    `OPEN` (a mapping with free keys: `metadata`, `experiment`, `realtime.*`) or a dict of child nodes (a closed
    section). History: stages read settings with `cfg.get(key, default)`, so a typo such as
    `display.late_latch_m: 3` used to run silently with the 5 ms default.

1. **Unknown key → error with the nearest valid name.** `validate()` walks `config.yaml` and raises
   `ConfigError` listing *every* unknown key, each with a `difflib` suggestion. Top-level keys starting with `_`
   are skipped (runtime values).
2. **Experiment YAML may hold only `experiment:` (and `legacy:`).** `validate_experiment_file()` refuses anything
   else, so an experiment can never change the rig (exposure, gain, calibration, hardware).
3. **`--set` cannot create keys.** `validate_override()` checks the path before `set_dotted()` writes:
    - rig sections: every name must be in the schema; inside an `OPEN` mapping anything goes;
    - `experiment.*`: the key must already exist in this experiment's merged config, **or** be one of the framework
      keys (`n_targets`, `seed`, `start_on`, `min_update_hz`, `max_duration_s`, `init_timeout_s`, `fit_duration_s`),
      which have defaults in code;
    - list indices must exist (`display.gain[5]` on a 3-element list fails);
    - you cannot go below a plain value (`display.gain.x`), and you cannot set runtime keys (`_metadata.x`).

Real error messages (from `set_dotted()` on `strip/gradient_motion`):

```text
--set display.late_latch_m: unknown config key 'late_latch_m' (did you mean 'late_latch_ms'?)
--set camera.exposure: unknown config key 'exposure' (did you mean 'exposure_us'?)
--set display.gain[5]: index [5] does not exist
--set display.gain.x: 'x' is below a plain value
--set experiment.stim_seconds: this experiment has no key 'stim_seconds'
--set _metadata.x: runtime keys cannot be set
```

!!! warning "Replacing a whole section"
    `--set rig=x` passes validation (the key `rig` exists) and replaces the whole section with a plain value,
    which then breaks the run. Always set leaf keys (`rig.id=...`), not sections.

## `--set` syntax

```text
--set section.key=value
--set section.list_key[i]=value
--set experiment.nested.key=value
```

- The key is split on `.`; each part may end in one or more `[i]` list indices (0-based).
- Everything after the first `=` is the value, **parsed as YAML**: `960` → int, `0.9` → float, `true` → bool,
  `null` → None, `[1, 0, 0]` → list, `outward` → string. Quote the whole argument in the shell when the value has
  spaces or brackets.
- `--set` may be repeated; later ones win.

```bash title="Examples"
# experiment numbers
python scripts/run_experiment.py strip/gradient_motion --set experiment.condition_s=300
python scripts/run_experiment.py strip/gradient_motion --set experiment.grating.speed=10
python scripts/run_experiment.py strip/gradient_motion --set "experiment.color=[1, 0, 0]"
# one element of a list (second channel of the projector gain)
python scripts/run_experiment.py strip/gradient_motion --camera synthetic --headless --set "display.gain[1]=0.9"
# rig keys that are absent from config.yaml but in the schema are allowed
python scripts/run_experiment.py trail/closed_loop_trail/blueback --camera synthetic --headless \
    --set tracker.accel_noise_px_s2=2000 --set experiment.init_timeout_s=0
# open mapping: free keys
python scripts/run_experiment.py strip/gradient_motion --camera synthetic --headless --set realtime.sched_fifo.tracker=50
# a list inside an experiment's list (if the experiment has one)
python scripts/run_experiment.py <exp> --set "experiment.segments[0].duration_s=960"
```

`scripts/tracker_parity.py` has its own `--set` for `tracker.<key>=value`; `scripts/fault_matrix.py` passes
`--set postprocess.overlay_speedup=0` to its runs. See [Command line](cli.md).

## Key reference

Columns: **default** is the value in `config.yaml` today; when a key is absent from `config.yaml`, the code
default is given as *(code: …)*. "Read in" names the file that uses the key.

### Top level

!!! user "In plain words"
    The few settings that are not inside a section: where run data is saved, how long test runs keep their
    large files, and how detailed the log files are.

<div class="cfg-table" markdown>

| key, default, *type* | plain meaning | technical detail |
|---|---|---|
| `data_dir`<br>default `/mnt/sda1/FlyCLOPS-data` (code default `data`) · *path (absolute, or relative to the repo root)* | Where datasets and test runs are saved: outside the repository since 2026-11-30 (the repo's `data/` only holds a README), and separate from the calibration store (`rig.state_dir`). | below ↓ |
| `unassigned_keep_days`<br>default `14` · *days (0 = never)* | Test runs in `<data_dir>/_unassigned/` older than this lose their large files at the start of the next run (which ones: below ↓). | `scripts/run_experiment.py` (every run), `scripts/datasets.py prune-unassigned`; `datasets.store.prune_unassigned`. |
| `metadata`<br>default: see below · *open mapping* | Lab-wide defaults and word lists for the run form. | `OPEN` node: any keys. |
| `experiment`<br>default `{}` · *open mapping* | The experiment's own numbers. | Filled from the experiment YAML; see [experiment](#experiment). |
| `logging.level`<br>default `INFO` · *`DEBUG`/`INFO`/`WARNING`/`ERROR`* | How much each stage writes to `logs/<stage>.log`. | `init_stage()` in `src/flyclopszero/core/runtime.py`; unknown names fall back to INFO. |

</div>

Technical detail of the keys marked "below ↓":

- `unassigned_keep_days`: the files removed are `data.h5`, `data_legacy.h5`, the videos and the `calibration.h5`
  copy (`summary.json`, `session.json`, logs, experiment snapshot kept; `PRUNED.json` lists what went). Runs given
  `--name`, unfinished runs and dataset runs are never pruned.
- `data_dir`: Read in `scripts/run_experiment.py`, `scripts/datasets.py`, `scripts/view_live.py`, `scripts/simulate_experiment.py`. Precedence: `--data-dir` > the run console's remembered folder (QSettings `FlyCLOPS-Zero/run-console`, key `data_dir`; ignored for `--metadata` and `--autotest`) > `data_dir`. Test runs go to `<data_dir>/_unassigned/`.

### `metadata`

!!! user "In plain words"
    Pre-filled values for the run form, and the starting word lists offered in its drop-downs.

<div class="cfg-table" markdown>

| key, default, *type* | plain meaning | technical detail |
|---|---|---|
| `metadata.defaults.species`<br>default `Drosophila melanogaster` · *string* | Pre-filled species. | `suggest_pre()` in `src/flyclopszero/datasets/autofill.py` merges `schema.DEFAULTS` ← `metadata.defaults` ← the dataset's `dataset.yaml: defaults`. |
| `metadata.defaults.strain`<br>default `""` · *string* | Strain marker; blank = none. | as above |
| `metadata.defaults.manipulation`<br>default `none` · *string* | Default manipulation. | as above |
| `metadata.defaults.num_arenas`<br>default `1` · *int* | Arenas per run. | as above |
| `metadata.defaults.<field>`<br>default — · *string* | Any other form field default (`room`, `experimenter`, `housing`, `food`). | Same merge; `experimenter` is still taken from the dataset's last run first. |
| `metadata.vocab.<field>`<br>default `species: [Drosophila melanogaster]` · *list of strings* | Seed words for a drop-down. | below ↓ |

</div>

Technical detail of the keys marked "below ↓":

- `metadata.vocab.<field>`: Fields in `schema.VOCAB_FIELDS`: `experimenter`, `room`, `assay_type`, `species`, `strain`, `genotype`, `manipulation`, `housing`, `food`. Merged with values used in earlier runs (`DataRoot.vocabulary`). See [Datasets internals](../technical/datasets.md).

### `backup`

!!! user "In plain words"
    Settings of the nightly backup (`scripts/backup_data.py`): where the copies go, at what time,
    and what is included. A technician does not normally change them.

- To leave out a single dataset, don't edit this section: use `python scripts/backup_data.py exclude NAME`.
- After changing `backup.time`, run `python scripts/backup_data.py install` again, otherwise the timer keeps
  the old time.

```yaml title="config.yaml (2026-11-30)"
backup:
  enabled: true            # false: the nightly job does nothing (`backup_data.py now` still works)
  dest: /mnt/hermes/FlyCLOPS-Zero   # must already exist: an unmounted share is never written to
  time: "02:30"            # nightly start (HH:MM)
  calibrations: true       # also copy <rig.state_dir>/calibrations
  include_archived: true   # archived datasets too
  include_unassigned: false  # test runs (_unassigned) are not backed up
  bwlimit_mbps: 0          # 0 = no limit
  wait_for_run_min: 180    # a run in progress: wait up to this long (checks every 5 min), then skip the night
  stale_after_h: 12        # an unfinished session (crashed run) untouched this long is copied anyway
```

<div class="cfg-table" markdown>

| key, default, *type* | plain meaning | technical detail |
|---|---|---|
| `backup.enabled`<br>default `true` (code: `true`) · *bool* | Whether the nightly backup does anything. | below ↓ |
| `backup.dest`<br>default `/mnt/hermes/FlyCLOPS-Zero` (code: none) · *path* | The backup folder (the lab's SMB share on this rig). | below ↓ |
| `backup.time`<br>default `"02:30"` (code: `"02:30"`) · *`HH:MM` string* | When the nightly backup starts. | below ↓ |
| `backup.calibrations`<br>default `true` (code: `true`) · *bool* | Also copy the calibration store. | below ↓ |
| `backup.include_archived`<br>default `true` (code: `true`) · *bool* | Also copy archived datasets. | `false`: datasets with `status: archived` are listed as `left out … (archived)`, unless named with `now --dataset`. |
| `backup.include_unassigned`<br>default `false` (code: `false`) · *bool* | Also copy test runs (`_unassigned/`). | below ↓ |
| `backup.bwlimit_mbps`<br>default `0` (code: `0`) · *Mbit/s, 0 = no limit* | Caps the network speed of the copy. | Passed to rsync as `--bwlimit=<int(mbps × 1000 / 8)>` KB/s. |
| `backup.wait_for_run_min`<br>default `180` (code: `180`) · *minutes* | How long the nightly job waits for a running experiment to end before giving up for the night. | below ↓ |
| `backup.stale_after_h`<br>default `12` (code: `12`) · *hours, 0 = never* | When a session that never finished (crashed run) is copied anyway. | below ↓ |

</div>

Technical detail of the keys marked "below ↓":

- `backup.enabled`: Checked only by `backup_data.py nightly` (exits 0 with `backup.enabled is false: nothing to do`, nothing recorded). `now` ignores it. The timer stays installed either way (`uninstall` removes it).
- `backup.dest`: Must already exist: `run_backup` refuses (`destination … does not exist (share not mounted?)`, exit 2) and never creates it; it creates only `<dest>/data/` and `<dest>/calibrations/` inside it. Unset: `no destination (config.yaml: backup.dest)`. `now --dest DIR` overrides it for one call.
- `backup.time`: Written into the timer as `OnCalendar=*-*-* HH:MM:00` (plus `RandomizedDelaySec=5min`) by `backup_data.py install` only; `unit_files` raises `ValueError` if it is not `H:MM`/`HH:MM`. Quote it in YAML.
- `backup.calibrations`: `<rig.state_dir>/calibrations/` → `<dest>/calibrations/`. Skipped if `rig.state_dir` is unset, with `now --no-calibrations`, and whenever `now --dataset` is used.
- `backup.include_unassigned`: → `<dest>/data/_unassigned/`, finished test-run folders only (folders with `session.json` or `metadata.json` count as sessions). Also `now --include-unassigned` or `--dataset _unassigned`.
- `backup.wait_for_run_min`: `wait_for_idle` polls every 300 s for a live run (`/dev/shm/fcz_<pid>_*_cam` with a living pid). After the deadline: `a run is in progress for over 180 min: backup skipped (--during-run to force)`, recorded as a failed attempt, exit 3. Not used by `now` (no waiting).
- `backup.stale_after_h`: `session_finished`: a session is finished if it has `summary.json`, a read-only `data.h5` (locked), or a `metadata.json: run.status` other than `running`; otherwise only if nothing in it changed for `stale_after_h` hours. Unfinished sessions are passed to rsync as `--exclude` and listed as `not yet (unfinished session): …`.

Defaults live in `flyclopszero.datasets.backup.DEFAULTS`; a key set to `null` in `config.yaml` falls back to it.
`scripts/backup_data.py --set backup.KEY=VALUE` overrides a key for one call (value parsed as YAML; non-`backup`
keys are refused). The per-dataset switch is not here but in `dataset.yaml: backup: false`
(`backup_data.py exclude`/`include`). See [Command line: `backup_data.py`](cli.md#backup_datapy) and
[Datasets internals → Backups](../technical/datasets.md#backups).

### `rig`

!!! user "In plain words"
    Which rig this is (its short name appears in every run's folder name), where the rig's calibrations are kept,
    and which calibration runs use. Leave `rig.calibration` at `active` and switch calibrations with
    `scripts/calibrations.py activate`.

<div class="cfg-table" markdown>

| key, default, *type* | plain meaning | technical detail |
|---|---|---|
| `rig.id`<br>default `fcz1` · *string* | Short rig name, part of every run tag. | below ↓ |
| `rig.state_dir`<br>default `/mnt/sda1/FlyCLOPS-rig` · *path* | Where the rig's state lives, outside the repository. | below ↓ |
| `rig.calibration`<br>default `active` · *`active` \| store id (or unique prefix) \| file path* | Which calibration runs use: normally the store's active one. | below ↓ |
| `rig.calibration_method`<br>default `null` · *`distortion` \| `homography` \| `none` \| null* | Only for old legacy `calib.h5` files. | Passed as `method=` to `load_calibration()`; ignored for native files. |

</div>

Technical detail of the keys marked "below ↓":

- `rig.id`: Run tag `{YYYYMMDD}_{experimenter}_bh_{co\|ol\|mixed}_r{NN}_{rig.id}_{M}m_{F}f`; run numbers count per rig per day. Read in `scripts/run_experiment.py`.
- `rig.state_dir`: `<state_dir>/calibrations/` is the [calibration store](../user-guide/calibrations.md) (`registry.json`, one folder per calibration, `logs/`). If the store is missing, runs refuse to start: `calibration: no calibration store at '…' (rig.state_dir)`. Unset: calibrations are plain files (fallback).
- `rig.calibration`: Resolved at load time by `apply_to_config` (also old `calibrations/<name>.h5` paths, by original file name). **Never edited by the wizard** or `calibrations.py activate`; they change the store's active entry. `prepare_run` copies the file into the session folder (`calibration.h5`, sha1 checked); every stage loads that copy via `load_run_calibration()` and must match `_calibration_sha1`. `--set rig.calibration=<id\|file>` is resolved the same way (path, `rig.calibration_id`, that calibration's camera ROI, size and exposure) before the other `--set` overrides. See [Calibration internals](../technical/calibration.md#saving-activation-and-storage).

`rig.calibration_id`, `rig.calibration_error` and `rig.calibration_original` are filled in at load or
run time (store id; why no calibration could be resolved; the store path before the session copy).
They are not set in `config.yaml`; the first and last appear in `session.json`.

### `camera`

!!! user "In plain words"
    Which camera, which part of the sensor, and how long each picture is exposed. The sensor area and the
    exposure come from the **calibration in use**, because it was measured with them.

The sensor area (`width`, `height`, `offset_x`, `offset_y`) and `exposure_us` are **always taken from the
calibration in use** when it records them: from the registry for a stored calibration, from the file's own
attributes for a file outside the store. The values in `config.yaml` are only a fallback for calibration files
that do not record them (e.g. imported legacy files). `--set camera.…` overrides still win.

<div class="cfg-table" markdown>

| key, default, *type* | plain meaning | technical detail |
|---|---|---|
| `camera.type`<br>default `basler` · *`basler` \| `synthetic` \| `replay`* | Real camera, made-up flies, or a recorded video. | below ↓ |
| `camera.index`<br>default `0` · *int* | Which Basler camera if several are attached. | `camera/basler.py`, used when `serial` is null. |
| `camera.serial`<br>default `null` · *string* | Pick the camera by serial number instead. | `camera/basler.py`. |
| `camera.width`<br>default `2048` · *px* | Width of the sensor area read out (ROI). | below ↓ |
| `camera.height`<br>default `2048` · *px* | Height of the ROI. | as `camera.width` (below) |
| `camera.offset_x`<br>default `260` · *px* | ROI left edge on the sensor. | below ↓ |
| `camera.offset_y`<br>default `8` · *px* | ROI top edge on the sensor. | as `camera.offset_x` (below); only ±8 px of vertical freedom with a 2048 ROI. |
| `camera.exposure_us`<br>default `8091` · *µs* | Exposure for experiments (IR light). | below ↓ |
| `camera.ir_target_level`<br>default `143` · *grey level 0–255* | Brightness the wizard aims for when it sets the experiment exposure. | `CalibrationEngine` (`calibration/procedure.py`): auto-exposure to this arena median (code default 160). |
| `camera.max_exposure_us`<br>default `9200` · *µs* | Upper limit for that exposure. | Keeps ~108 fps (code default 9200). |
| `camera.gain`<br>default `0.0` · *dB* | Camera analogue gain. | `camera/basler.py`. |
| `camera.fps`<br>default `0` · *Hz* | Frame-rate cap; 0 = as fast as possible. | 0 = free run (~108 fps at 9 ms exposure). For synthetic/replay cameras a non-zero value is their frame rate. |
| `camera.nominal_fps`<br>default `100` · *Hz* | Frame rate written in the video file header when `fps` is 0. | True per-frame timing is always in `data.h5` (`video_camera`). Also the synthetic/replay rate when `fps` is 0. |
| `camera.driver_buffers`<br>default `32` · *count* | Camera driver buffer count. | pypylon `MaxNumBuffer`. |
| `camera.ring_slots`<br>default `128` · *count* | How many frames the shared-memory buffer holds. | `FrameRing` depth: 128 × 4 MB = 512 MB, ~1.2 s at 108 fps. See [Frames & messages](../technical/frames-and-messages.md). |
| `camera.pixel_format`<br>default *(code: `Mono8`)* · *Basler pixel format* | Image format from the camera. | Only Mono8 is used by the pipeline. |
| `camera.path`<br>default — · *path* | Video to replay. | Replay camera only; set by `--replay`. |
| `camera.loop`<br>default *(code: `true`)* · *bool* | Restart the replay video at its end. | `camera/replay.py`. |
| `camera.start_frame`<br>default *(code: `0`)* · *frame index* | Start the replay at this frame. | `camera/replay.py`. |
| `camera.n_flies`<br>default *(code: `4`)* · *count* | Number of made-up flies. | Synthetic camera (`camera/synthetic.py`). |
| `camera.realtime`<br>default *(code: `true`)* · *bool* | Replay / synthetic camera: deliver frames at the camera rate (`true`) or as fast as possible (`false`). | `camera/replay.py`, `camera/synthetic.py`; ignored for `basler`. |
| `camera.noise`<br>default *(code: `4`)* · *grey levels* | Image noise of the synthetic camera. | synthetic |
| `camera.seed`<br>default *(code: `0`)* · *int* | Random seed of the synthetic flies. | synthetic |
| `camera.speed_px_s`<br>default *(code: `150`)* · *px/s* | Synthetic fly speed. | synthetic |
| `camera.fly_length_px`<br>default *(code: `30`)* · *px* | Synthetic fly length. | synthetic |
| `camera.arena_center_px`<br>default *(code: image centre)* · *[x, y] px* | Synthetic arena centre. | synthetic |
| `camera.arena_radius_px`<br>default *(code: from image size)* · *px* | Synthetic arena radius. | synthetic |

</div>

Technical detail of the keys marked "below ↓":

- `camera.type`: `src/flyclopszero/camera/base.py`. Anything but `basler` is a simulated camera: hardware (IR plug, LED panel) is skipped and the ROI check is not done. `--camera`/`--replay` set it.
- `camera.width`: Taken from the calibration in use (`camera_size`; `config.yaml` only as a fallback). Must match the calibration's camera size (`Calibration.check_camera_roi`). Also sizes the shared-memory ring.
- `camera.offset_x`: **Taken from the calibration in use** (registry `roi_offset`, or the file's `camera_offset_x/y`); the value here is only a fallback for a file that does not record it. Must match the calibration (checked at startup for `basler`: "camera ROI offset … != calibration offset …"). Sensor 2472×2064.
- `camera.exposure_us`: **Taken from the calibration in use** (experiment exposure measured on the wizard's camera-position step, rounded to µs; registry or the file's `experiment_exposure_us`); the value here is only a fallback for a file that does not record it. Code default 9000.

### `tracker`

!!! user "In plain words"
    How flies are found in each picture and followed over time. The defaults reproduce the legacy tracker;
    change them only together with `scripts/tracker_parity.py` before/after numbers.

All keys except the last six go to `TrackerParams` (`src/flyclopszero/behavior/tracker.py`) via
`TrackerParams.from_config`. See [Tracker stage](../technical/tracker.md).

<div class="cfg-table" markdown>

| key, default, *type* | plain meaning | technical detail |
|---|---|---|
| `tracker.threshold_value`<br>default `50` · *grey levels* | How much darker than the background a pixel must be to count as fly. | Threshold on the uint8 running-max background difference. |
| `tracker.morph_kernel_size`<br>default `5` · *px* | Size of the clean-up filter. | Open/close kernel. |
| `tracker.min_contour_area`<br>default `50` · *px² (full res)* | Smallest blob counted as a fly. | Area filter in `detect_blobs`. |
| `tracker.max_contour_area`<br>default `500` · *px² (full res)* | Largest blob counted as a fly. | as above |
| `tracker.min_detection_counts`<br>default `10` · *frames* | Frames in a row with exactly the right number of flies before tracking starts. | Consecutive frames with exactly `n_targets` blobs; the experiment clock starts after it. |
| `tracker.max_assignment_cost`<br>default `25` · *px + rad* | Furthest a fly may move between frames and keep its identity. | Hungarian gate (legacy `max_distance_threshold`). |
| `tracker.angle_cost_weight`<br>default *(code: `1.0`)* | Weight of orientation in the identity match. | `cost = pos_cost + w·ang_cost`. |
| `tracker.smoothing_tau_s`<br>default `0.5` · *s* | How strongly speeds/directions are smoothed. | EMA time constant; 0.5 s = legacy alpha 0.1 at ~20 fps. |
| `tracker.smoothing_alpha`<br>default *(code: `null`)* · *0–1* | Legacy per-frame smoothing weight. | If set, overrides `smoothing_tau_s`. |
| `tracker.velocity_window_s`<br>default `0.05` · *s* | Time window for raw speed. | Legacy ~50 ms loop. |
| `tracker.moving_threshold`<br>default `5` · *px/s* | Below this speed the fly's direction is held. | Holds `direction_smooth`. |
| `tracker.accel_noise_px_s2`<br>default *(code: `3000`)* · *px/s²* | Expected fly acceleration. | Kalman white-noise-acceleration σ. |
| `tracker.measurement_noise_px`<br>default *(code: `1.0`)* · *px* | Expected position error of a detection. | Kalman measurement σ. |
| `tracker.fallback_to_prediction`<br>default `false` · *bool* | Fill a missed frame with the predicted position. | Off: misses are flagged, not filled. Legacy alias `fallback_to_last_position`. |
| `tracker.process_scale`<br>default `1` · *factor* | 2 = track on a half-size image (faster, less precise). | Areas stay in full-res px. |
| `tracker.background_decay`<br>default *(code: `0.0`)* · *per frame* | Let the background slowly forget. | 0 = legacy pure running max. |
| `tracker.prediction_lead_s`<br>default `0.03` · *s* | How far ahead `future_x/future_y` predict. | ≈ capture → photon latency. |
| `tracker.reacquire_speed_px_s`<br>default *(code: `800`)* · *px/s* | How fast the search area for a lost fly grows. | Gate = `max_assignment_cost` + speed × time missing. 0 = no re-acquisition. |
| `tracker.reacquire_max_px`<br>default *(code: `600`)* · *px* | Largest search area for a lost fly (~46 mm). | Cap on the gate. |
| `tracker.reacquire_ambiguity_ratio`<br>default *(code: `1.5`)* · *ratio* | When two matches are this close, wait. | Runner-up within ratio → wait. |
| `tracker.reacquire_max_wait_s`<br>default *(code: `1.0`)* · *s* | How long to wait before assigning an ambiguous match. | Then assigned with `ambiguous: true` in the [`track_reacquired`](events.md#track_reacquired) event. |
| `tracker.n_targets`<br>default *(code: `1`)* · *count* | Number of flies. | Overridden by `experiment.n_targets` in runs. |
| `tracker.max_distance_threshold`, `fallback_to_last_position`<br>default — | Legacy names. | Mapped to `max_assignment_cost` / `fallback_to_prediction`. |
| `tracker.kalman_noise_covariance`, `kalman_measurement_noise_covariance`, `process_noise`, `measurement_noise`<br>default — | Legacy names, accepted and ignored. | Dropped in `from_config`. |
| `tracker.mask_arena`<br>default `true` · *bool* | Only look for flies inside the arena. | `processes/tracker_process.py`. |
| `tracker.arena_mask_margin_mm`<br>default `2.0` · *mm* | Extra margin outside the arena edge that is still searched. | Added to the calibration's arena radius. |
| `tracker.debug_every`<br>default `10` · *frames* | How often to send a live-view image (0 = off). | Feeds the run console's live view and `scripts/view_live.py`. |
| `tracker.debug_size`<br>default `1024` · *px* | Size of the live-view image. | 0 = full 2048²: ~18 ms of tracker time per image instead of ~2 ms. |
| `tracker.arena_check`<br>default *(code: `true`)* · *bool* | Compare the arena edge with the calibration at each run. | Emits [`arena_check`](events.md#arena_check). |
| `tracker.arena_check_frames`<br>default *(code: `300`)* · *frames* | When the arena check runs. | Max over every 10th frame up to this frame (removes walking flies). |

</div>

### `display`

!!! user "In plain words"
    Where the projector picture goes and how it is drawn. The defaults are tuned for this rig; the most common
    temporary change is `--preview` (draw in a small window instead of the projector).

Read in `processes/renderer_process.py` unless noted. See [Renderer stage](../technical/renderer.md).

<div class="cfg-table" markdown>

| key, default, *type* | plain meaning | technical detail |
|---|---|---|
| `display.position`<br>default `[0, 0]` · *[x, y] screen px* | Projector's top-left corner on the desktop. | `SDL_VIDEO_WINDOW_POS`. Also used by `run_focus.py`, `run_calibration.py`. |
| `display.fullscreen`<br>default `false` · *bool* | Exclusive full screen on the projector. | Picks the display with the projector's size; bypasses the compositor. |
| `display.sync_display`<br>default `DP-1` · *output name* | Which monitor output to sync to. | `__GL_SYNC_DISPLAY_DEVICE` (`configure_nvidia_env`). |
| `display.refresh_hz`<br>default `59.81` · *Hz* | Projector refresh rate. | Frame period for late-latching; stimulus.mp4 rate. |
| `display.late_latch_ms`<br>default `5.0` · *ms* | How late before each projector frame to draw it. | Lower = less latency, more missed vblanks. Measured: 5 ms → p50 16.4 ms, 0–1 missed/min; 3 ms → 14.5 ms, 1–5/min; 2 ms → 13.5 ms, 6–7/min. |
| `display.finish_after_flip`<br>default *(code: `true`)* · *bool* | Wait until the frame is really shown. | `glFinish` after swap so `t_flip` is the vblank (else ~4.7 ms early). |
| `display.canvas_scale`<br>default `0.5` · *factor* | Resolution of the drawing canvas vs. the camera. | 0.5 → 1024² camera-space canvas. |
| `display.msaa`<br>default `4` · *samples* | Edge smoothing. | MSAA samples of the canvas. |
| `display.mask_arena`<br>default `true` · *bool* | Black outside the arena. | Uses the calibration's coating circle (`Calibration.mask_*`). |
| `display.mask_margin_mm`<br>default `0.0` · *mm* | Grow/shrink that mask. |  |
| `display.gain`<br>default `[1.0, 1.0, 1.0]` · *per-channel factor* | Dim red, green or blue. | Multiplies the canvas colour before the flat-field; clamped to 0–1. |
| `display.flatfield`<br>default `true` · *bool* | Make the light even across the arena. | below ↓ |
| `display.dither`<br>default `true` · *bool* | Avoid banding at dim levels. | 4×4 ordered dither to 8 bits after the flat-field. |
| `display.thumb_size`<br>default `[512, 512]` · *[w, h] px* | Size of `stimulus.mp4`. | Camera-space thumbnails into the stimulus ring. |
| `display.preview`<br>default `false` · *bool* | Draw in a small window on the operator screen. | `--preview`. Window at `preview_position`. |
| `display.preview_position`<br>default `[1400, 100]` · *[x, y] screen px* | Where that window goes. |  |
| `display.headless`<br>default `false` · *bool* | Draw without any window. | Offscreen GL context; `--headless`. |
| `display.stale_scene_ms`<br>default *(code: `250`)* · *ms* | How long without a new stimulus before warning. | Emits [`scene_stale`](events.md#scene_stale). |
| `display.stale_scene_policy`<br>default *(code: `freeze`)* · *`freeze` \| `blank`* | What to show then: last picture, or black. |  |
| `display.projector_width`<br>default *(code: `1280`)* · *px* | Projector width. | Read only by `calibrate.py`, `run_focus.py`, `run_calibration.py`, `stability_test.py`; runs take the size from the calibration. |
| `display.projector_height`<br>default *(code: `800`)* · *px* | Projector height. | as above |

</div>

Technical detail of the keys marked "below ↓":

- `display.flatfield`: Applies the calibration's uniformity correction if it has one. A renderer warning names old power-law files. See [Illumination uniformity](../technical/uniformity.md).

### `recording`

!!! user "In plain words"
    Video recording of the camera (`camera.mp4`) and of the stimulus (`stimulus.mp4`). Leave both on for real
    runs; `--no-record` turns both off for tests.

Both subsections `recording.camera` and `recording.stimulus` accept the same keys. Read in
`processes/recorder_process.py` and `run/session.py`. See [Recorder stage](../technical/recorder.md).

<div class="cfg-table" markdown>

| key, default, *type* | plain meaning | technical detail |
|---|---|---|
| `enabled`<br>default (camera / stimulus): `true` / `true` · *bool* | Record this video. | If false the recorder stage (and the stimulus ring) is not created. |
| `scale`<br>default (camera / stimulus): `1` / *(code 1)* · *factor* | 2 = half-size video. | Output size `w/scale` × `h/scale`, rounded to even. |
| `codec`<br>default (camera / stimulus): `h264_nvenc` / `h264_nvenc` · *ffmpeg codec* | Video encoder. | `*_nvenc` → constqp; other codecs → `-crf`. |
| `preset`<br>default (camera / stimulus): `p4` / `p4` · *string* | Encoder speed/quality preset. | Code default `p4` (nvenc) or `veryfast` (others). |
| `qp`<br>default (camera / stimulus): `20` / `23` · *0–51* | Quality (lower = better, bigger). | nvenc `-qp` (code default 18). |
| `crf`<br>default (camera / stimulus): *(code: 18)* · *0–51* | Quality for non-nvenc codecs. |  |
| `lossless`<br>default (camera / stimulus): `false` / — · *bool* | Lossless video. | nvenc `-tune lossless`. |
| `fps`<br>default (camera / stimulus): *(code: measured)* · *Hz* | Frame rate written in the file. | Default: camera's reported fps (`logs/camera_info.json`) or `display.refresh_hz`. |
| `out_pix_fmt`<br>default (camera / stimulus): *(code: `yuv420p`)* · *ffmpeg pix_fmt* | Output pixel format. |  |
| `fragmented`<br>default (camera / stimulus): *(code: `true`)* · *bool* | Keep the file playable if recording is killed. | Fragmented mp4, fragment per keyframe. |
| `gop`<br>default (camera / stimulus): *(code: ~1 s of frames)* · *frames* | Keyframe interval. | Bounds the loss after a crash. |

</div>

### `postprocess`

!!! user "In plain words"
    Extra files made automatically after each run has stopped: the `data_legacy.h5` copy for the old analysis
    notebook and the fast-forward overlay video `overlay_x20.mp4` for a quick visual check. Neither affects the run
    itself.

<div class="cfg-table" markdown>

| key, default, *type* | plain meaning | technical detail |
|---|---|---|
| `postprocess.legacy_export`<br>default `true` · *bool* | Also write `data_legacy.h5` for the old notebook. | `analysis/export_legacy.py`, after the run (`RunSession.postprocess`). |
| `postprocess.overlay_speedup`<br>default `20` · *factor* | Make `overlay_x20.mp4` (camera + stimulus, 20× speed); 0 = off. | `analysis/overlay.py`. |
| `postprocess.overlay_size`<br>default `1024` · *px* | Size of the overlay video. |  |

</div>

### `hardware`

!!! user "In plain words"
    The two devices the software switches for you at each real run: the IR backlight that lights the arena for the camera (through a
    smart plug) and the LED panel. Change these only if a device's network address changes or a device is
    removed from the rig.

!!! safety "Safety"
    These keys switch real devices. For simulated cameras (`synthetic`, `replay`) both devices are skipped.

Read in `setup_hardware()` / `teardown_hardware()` (`src/flyclopszero/run/session.py`), and by `calibrate.py`,
`run_focus.py`, `run_calibration.py`, `stability_test.py` for the backlight.

<div class="cfg-table" markdown>

| key, default, *type* | plain meaning | technical detail |
|---|---|---|
| `hardware.ir_backlight.enabled`<br>default `true` · *bool* | Switch the IR backlight (Kasa smart plug) on before the run. | `io/power.py: KasaPlug`, verified. |
| `hardware.ir_backlight.host`<br>default `192.168.0.1` · *IP / hostname* | Address of the plug. | Required when enabled. |
| `hardware.ir_backlight.required`<br>default `true` · *bool* | Stop the run if the backlight cannot be switched on. | Error tells you to set it false to run anyway. |
| `hardware.ir_backlight.off_at_end`<br>default `true` · *bool* | Switch the backlight off after the run. | As legacy did. |
| `hardware.led_panel.enabled`<br>default `true` · *bool* | Set the LED panel's image at the start. | Best effort: failure only warns. |
| `hardware.led_panel.host`<br>default `flyprojection-server` · *hostname* | The Raspberry Pi running `LEDClient.py`. | `io/led.py: LEDPanel`. |
| `hardware.led_panel.port`<br>default `65432` · *TCP port* | Its port. |  |
| `hardware.led_panel.rows`<br>default `64` · *count* | Panel rows. |  |
| `hardware.led_panel.cols`<br>default `8` · *count* | Panel columns. |  |
| `hardware.led_panel.color`<br>default `[0, 0, 0]` · *RGB 0–255* | Colour of the whole panel. | Legacy always sent black. |
| `hardware.led_panel.autostart`<br>default `true` · *bool* | Start `LEDClient.py` on the Pi if it is not running. | SSH key login, `sudo -n`, detached; log `~/LEDClient.log` on the Pi. |
| `hardware.led_panel.ssh_user`<br>default `flyprojection` · *user* | SSH login on the Pi. |  |
| `hardware.led_panel.client_dir`<br>default `ws2812b_controller` · *path* | Folder of `LEDClient.py` on the Pi (relative to home). |  |

</div>

### `realtime`

!!! user "In plain words"
    Advanced CPU scheduling. On this rig the tracker and renderer each get their own CPU pair with real-time
    priority; the other stages run on the idle cores. This layout fits only this PC: remove or edit it on
    another machine.

Read in `init_stage()` (`src/flyclopszero/core/runtime.py`). Each is an open mapping
`{stage name: value}`, stage names `camera`, `tracker`, `experiment`, `renderer`, `logger`,
`recorder_camera`, `recorder_stimulus`.

<div class="cfg-table" markdown>

| key, default, *type* | plain meaning | technical detail |
|---|---|---|
| `realtime.cpu_affinity`<br>default tracker `[12, 13]`, renderer `[14, 15]`, experiment `[16–19]`, camera `[20–23]`, both recorders `[24–31]`, logger `[16–23]` · *`{stage: [cpu, ...]}`* | Pin a stage to CPU cores. | below ↓ |
| `realtime.nice`<br>default `{}` · *`{stage: int}`* | Lower/raise a stage's priority. | `os.nice`; negative values need privileges (refusal logged, harmless). |
| `realtime.sched_fifo`<br>default `{tracker: 50, renderer: 50}` · *`{stage: priority}`* | Real-time scheduling for a stage. | below ↓ |

</div>

Technical detail of the keys marked "below ↓":

- `realtime.cpu_affinity`: `os.sched_setaffinity`. Host i9-14900K: 0–15 = P-cores (shared with the desktop), 16–31 = E-cores. Replay A/B 2026-11-30 with 14 CPU+memory hogs on 0–15: frame → flip p50/p95 139/301 ms (default) vs 24/36 ms with this layout.
- `realtime.sched_fifo`: `SCHED_FIFO` for the stage process; threads it starts later (ZMQ I/O, GL driver) inherit it; OpenCV is set single-threaded. Needs `ulimit -r` ≥ priority. **Refused for a stage pinned to a single CPU** (replay A/B 2026-11-28: track→logic p99 1.2 s from starving its own ZMQ thread).

### `calibration`

!!! user "In plain words"
    One setting used only by the older command-line calibration (`scripts/run_calibration.py`). The calibration
    wizard does not read it; you can ignore it.

<div class="cfg-table" markdown>

| key, default, *type* | plain meaning | technical detail |
|---|---|---|
| `calibration.exposure_us`<br>default *(code: `40000`)* · *µs* | Exposure for the **older** CLI calibration. | Only `scripts/run_calibration.py` (its `--exposure-us` wins). The wizard uses frame-locked exposures instead. |

</div>

### `experiment`

!!! user "In plain words"
    The experiment's own numbers come from its YAML file and are described on the experiment's page
    ([Experiments](../experiments/index.md)). A few general keys work for every experiment.

Framework keys (`EXPERIMENT_FRAMEWORK_KEYS`), read in `processes/experiment_process.py` and `run/session.py`.
They may be `--set` even when the experiment's YAML does not list them.

<div class="cfg-table" markdown>

| key, default, *type* | plain meaning | technical detail |
|---|---|---|
| `experiment.n_targets`<br>default *(code: `1`; most experiments set it)* · *count* | Number of flies in the arena. | Tracking waits for exactly this many blobs. 0 = empty-arena control (starts when no blobs are seen). Dataset runs take it from the metadata. |
| `experiment.seed`<br>default *(code: current time)* · *int* | Random seed. | `ExperimentContext.seed`, recorded in `experiment_setup.json`. |
| `experiment.start_on`<br>default *(code: `tracking`)* · *`tracking` \| `immediate`* | When the experiment clock starts. | `tracking` = after tracking initialises. |
| `experiment.min_update_hz`<br>default *(code: `60`)* · *Hz* | Minimum stimulus update rate when tracking is slow. | Fallback timer so the stimulus never freezes. |
| `experiment.max_duration_s`<br>default *(code: none)* · *s* | Hard stop after this time. | `--duration`. Result reason `max_duration`. |
| `experiment.init_timeout_s`<br>default *(code: `300`)* · *s* | Give up if the flies are not all found within this time. | 0 = wait forever. Ends the run failed (`init_timeout`), event [`tracking_init_timeout`](events.md#tracking_init_timeout). |
| `experiment.fit_duration_s`<br>default *(code: none)* · *s* | Squeeze the whole schedule into this time (testing). | `--fit-duration`; every segment scaled by the same factor. |

</div>

## Adding a new configuration key

1. Read it in code with a default: `cfg.get("display", {}).get("my_key", 1.0)`.
2. Add the name to `schema()` in `src/flyclopszero/utils/config_schema.py` (for the tracker: a field of
   `TrackerParams`, which the schema picks up automatically; for a new experiment framework key:
   `EXPERIMENT_FRAMEWORK_KEYS`).
3. Optionally add it, with a comment, to `config.yaml`.
4. Run `python -m pytest -q tests/test_config.py`. It fails if code reads a key with `.get("...")` that the schema
   does not list, if `config.yaml` has a key the schema does not list, or if an experiment YAML has a key no code
   reads.
5. Document it on this page.

Experiment-specific numbers do not go into the schema: put them under `experiment:` in the experiment's YAML and
read them from `self.cfg` (see [Writing a new experiment](../experiments/writing.md)).

## See also

- [Command line](cli.md): `--set` and the shortcut flags.
- [Data files](data-files.md): `session.json` holds the final merged config of every run.
- [Events](events.md): what `arena_check`, `scene_stale`, `track_reacquired` mean.
- [Supervisor & shutdown](../technical/supervisor.md), [Tracker stage](../technical/tracker.md),
  [Renderer stage](../technical/renderer.md), [Recorder stage](../technical/recorder.md).
- API: [`flyclopszero.utils`](api/utils.md).
