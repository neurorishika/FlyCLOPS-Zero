# Datasets & metadata internals

!!! user "In plain words"
    Every real run is filed into a **dataset**: a folder that belongs to one experiment and holds every run of it,
    sorted by **group** (genotype × manipulation, for example `OrcoCsChr [ATR]`).

- Each run folder has a `metadata.json` that says which flies were used, how the run ended and whether it was
  included or rejected in review.
- A table of all runs, `runs.csv`, is rebuilt from those files after every change, so it is never out of date.
- The run console fills in most fields for you from earlier runs.
- The order of conditions in counterbalanced experiments is chosen from the runs already included in the same
  dataset, group and sex.

For the operator's view of the same thing, see [Datasets & groups](../user-guide/datasets.md).

This page covers `src/flyclopszero/datasets/`:

| module | role |
|---|---|
| `schema.py` | field lists, run tag, group label and folder, `normalise_pre`, `validate_pre`, balance cell |
| `store.py` | `DataRoot`, `Dataset`, `metadata.json` I/O, `runs.csv`, vocabulary, run numbers, run state |
| `autofill.py` | `suggest_pre` (the prefilled form) and `cohorts` (fly batches) |
| `form.py` | PySide2 panels: `SetupPanel`, `ReviewPanel`, `GroupDialog`, `confirm_terms`, `NewDatasetDialog` |
| `backup.py` | nightly one-way backup to `config.yaml: backup.dest` ([Backups](#backups)) |

and how `src/flyclopszero/run/session.py`, `src/flyclopszero/run/console.py`,
`scripts/run_experiment.py`, `scripts/datasets.py` and `scripts/backup_data.py` use them.

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}}}%%
flowchart TB
    A[autofill.suggest_pre] --> B[SetupPanel / pre.json]
    B -->|pre| C[session.prepare_run]
    C -->|metadata.json: pre, balance.cell, code_hash| D[(session folder)]
    C -->|cell history| E[experiment_process<br/>ctx.balanced_order]
    E -->|experiment_setup.json: order| F[RunSession.record_outcome]
    F -->|run, balance.order| D
    G[ReviewPanel / auto_review] -->|post, corrected pre| D
    D -->|every change| H[Dataset.write_index → runs.csv]
```

---

## On-disk layout

!!! user "In plain words"
    One folder per dataset, one sub-folder per group, one folder per run. Test runs go to
    `_unassigned/` and never mix with real data.

```text
<data_dir>/
  OrcoCsChr_gradient/                 dataset = ONE experiment (variant)
    dataset.yaml                      name, experiment, groups, description, status, defaults
    runs.csv                          index of all runs (rebuilt, never edited by hand)
    OrcoCsChr/                        group folder (schema.group_folder)
      20261130_RU12_bh_ol_r01_fcz1_0m_4f/   one session (run tag)
        metadata.json  data.h5  camera.mp4  ...
    OrcoCsChr__ATR/                   group "OrcoCsChr [ATR]"
      ...
  _unassigned/                        test runs (synthetic, replay, headless, --fit-duration, --no-metadata)
    20261130_114450_strip-gradient_motion[_<name>]/
  _attic/                             (this rig) set aside by the 2026-11-30 move: two 2025 folders, legacy order_history/ CSVs
```

On the rig `data_dir` is `/mnt/sda1/FlyCLOPS-data` (since 2026-11-30; before, `<repo>/data`). The 15 test
runs then in `data/_unassigned/` were moved to `/mnt/sda1/FlyCLOPS-data/_unassigned/`; the repository's
`data/` now only holds a README pointer. Data is kept apart from the calibration store
(`/mnt/sda1/FlyCLOPS-rig/`) on purpose: experiment output is bigger and backed up differently from rig state.
Both are on the same disk (`/mnt/sda1`).

`data_dir` comes from, in order: `--data-dir`; the run console's remembered folder
(QSettings `FlyCLOPS-Zero/run-console`, key `data_dir`, with up to 8 `recent_data_dirs`);
`config.yaml: data_dir` (code default `data`). The remembered folder is only used by the console
path (not with `--metadata` or `--autotest`). For the files inside a session folder, see
[Data files & tables](../reference/data-files.md).

---

## `DataRoot` and `Dataset` objects

!!! user "In plain words"
    Two Python objects wrap the folders: `DataRoot` is the whole data folder, `Dataset` is one
    dataset inside it. Everything else (the console, the scripts) goes through them.

**Under the hood.**

**`DataRoot(path)`** (`store.py`)

| member | what it does |
|---|---|
| `datasets(include_archived=False)` | every sub-folder with a `dataset.yaml`, newest activity first (`Dataset.last_activity`) |
| `dataset(name)` | one dataset; `KeyError` if missing |
| `create(name, experiment, description="", defaults=None, created_by="")` | new dataset folder + `dataset.yaml` + empty `runs.csv`. Name must match `^[A-Za-z0-9][A-Za-z0-9_.-]*$` and not start with `_`; `FileExistsError` if taken |
| `unassigned_dir` | `<root>/_unassigned` |
| `all_runs()` | metadata of every run in every dataset (archived included), sorted by date and time; each gets `_dataset` |
| `next_run_number(date, rig_id)` | 1 + highest `run_number` of that day on that rig, **across all datasets** |
| `vocabulary(field, seeds=())` | known values of a field, most recently used first (both sexes for cohort fields), plus seeds |

**`Dataset(path)`**

| member | what it does |
|---|---|
| `info` | parsed `dataset.yaml` |
| `experiment`, `groups`, `description`, `defaults`, `archived` | views of `info` |
| `add_group(label)` / `group_dir(label)` | append a group (saves `dataset.yaml`) / path of its folder |
| `set_archived(bool)`, `save_info()` | status change; atomic rewrite of `dataset.yaml` |
| `session_dirs()` | `<group>/<run_tag>/` folders that contain `metadata.json` |
| `runs()` | their metadata, oldest first (date, time, run number); each gets `_session_dir`; unreadable files are skipped |
| `order_history(cell)` | segment orders of earlier runs in `cell` that count for balancing |
| `cell_counts(cell)`, `summary()`, `awaiting_review()` | counts by run state |
| `write_index()` | rebuild `runs.csv` |

All writes (`dataset.yaml`, `runs.csv`, `metadata.json`) go through `_atomic_write`: a temp
file in the same folder, then `os.replace`. A crash mid-write leaves the old file intact.

**Session lock** (`store.py`): `lock_session(session_dir)` removes the write bits of every file in a
finished session except the top-level `metadata.json` (symlinks skipped) and returns the count;
`unlock_session` adds the owner write bit back; `session_locked` checks `data.h5`. Folders stay
writable, so `_atomic_write` of `metadata.json` (review, corrections) and new analysis files keep
working. Called at the end of `RunSession.postprocess()`; CLI `scripts/datasets.py lock|unlock
SESSION_DIR`. Runs before 2026-11-30 are not locked.

---

## `dataset.yaml`

!!! user "In plain words"
    A short text file that says which experiment the dataset is for, which groups it holds,
    and whether it is active or archived. The experiment can never change; groups are only
    added after the operator confirms.

Real file, written by a synthetic console run (`scripts/run_experiment.py --autotest`):

```yaml title="<data_dir>/autotest/dataset.yaml"
name: autotest
experiment: strip/gradient_motion
groups:
- AUTOTEST
description: console autotest
created: '2026-11-30T11:44:50'
created_by: ''
status: active
schema_version: 1
defaults:
  experimenter: RU0
```

| key | meaning |
|---|---|
| `name` | folder name |
| `experiment` | full experiment id, fixed at creation (`scripts/datasets.py create NAME --experiment EXP` resolves legacy names) |
| `groups` | list of group labels (`schema.group_label`), grown only by `add_group` |
| `description` | free text, shown in the console |
| `created`, `created_by` | ISO timestamp, experimenter id |
| `status` | `active` or `archived` (archived datasets are hidden from the console unless its "archived" box is ticked) |
| `schema_version` | `1` (`schema.SCHEMA_VERSION`) |
| `defaults` | per-dataset defaults for the form (e.g. `experimenter`, `room`); empty values are dropped at creation |
| `backup` | absent = backed up nightly; `false` = left out of every backup (`scripts/backup_data.py exclude NAME`; `include` removes the key). See [Backups](#backups) |

---

## Groups and `group_label`

!!! user "In plain words"
    A **group** is genotype plus manipulation. `OrcoCsChr` and `OrcoCsChr [ATR]` are two groups.
    The manipulation `none` is not written. When males and females differ, the group names both.
    A run for a group the dataset has not seen yet must be confirmed first.

!!! tech "Under the hood"
    `schema.group_label(pre)`:

    - single sex: `<genotype>` plus ` [<manipulation>]` unless the manipulation is empty or `none`
      (case-insensitive);
    - mixed: the same for each sex; if they are equal, that one label, else `M:<male> | F:<female>`.

    `schema.group_folder(label)` makes a folder name: ` [` → `__`, `]` removed, ` | ` → `_`,
    `:` → `-`, any other character outside `A-Za-z0-9._+-` → `-`; empty → `no-genotype`.
    Real output:

    | label | folder |
    |---|---|
    | `OrcoCsChr` | `OrcoCsChr` |
    | `OrcoCsChr [ATR]` | `OrcoCsChr__ATR` |
    | `M:OrcoCsChr \| F:CantonS` | `M-OrcoCsChr_F-CantonS` |
    | `M:a [ATR] \| F:b` | `M-a__ATR_F-b` |
    | (empty) | `no-genotype` |

    **Confirmation of a new group.** Three places enforce it:

    1. Console: `SetupPanel._start` calls `GroupDialog.ask` ("Add group to dataset" / "Choose another
       dataset" / Cancel). The dialog lists the dataset's groups, similar groups
       (`difflib.get_close_matches`, cutoff 0.6) and genotypes never used in any dataset.
    2. `--metadata`: `pre_from_file` exits with an error unless `--add-group` (alias `--add-genotype`) is given.
    3. `session.prepare_run` raises `ValueError` if the group is still not in `dataset.yaml`, so no
       caller can skip the step.

<figure markdown="span">
  ![New group dialog](../assets/screenshots/console/dialog_new_group.png){ loading=lazy width="460" }
  <figcaption>GroupDialog: ① the new group and the dataset ② existing and similar groups ③ the three choices.</figcaption>
</figure>

1. `OrcoCsChr [ATR]` is not yet part of dataset `OrcoCsChr_gradient` (`strip/gradient_motion`).
2. "Groups in this dataset" and "Similar groups" (close string matches).
3. "Add group to dataset", "Choose another dataset" (opens the dataset list), "Cancel".

---

## Run tag

!!! user "In plain words"
    Each run folder gets a name built from the date, who ran it, open or closed loop, the run
    number of the day, the rig and the number of males and females. For example
    `20261130_RU12_bh_ol_r01_fcz1_0m_4f`. The name is for people; the real information is in
    `metadata.json`.

!!! tech "Under the hood"
    `schema.run_tag(pre)`:

    ```text
    {date}_{experimenter}_bh_{co|ol|mixed}_r{run_number:02d}_{rig_id}_{num_males}m_{num_females}f
    ```

    - `loop` → code via `LOOP_CODES = {"closed": "co", "open": "ol", "mixed": "mixed"}`; the loop comes
      from the experiment class (`LOOP`), not from the operator.
    - `experimenter` and `rig_id` go through `_token`: runs of characters outside `A-Za-z0-9.+-` become `-`
      (empty → `NA`).
    - `rig_id` is `config.yaml: rig.id` (`fcz1` on this rig).
    - `run_number` is per rig per day across all datasets (`DataRoot.next_run_number`).
      `prepare_run` recomputes date, time and run number at start, and bumps the number while
      the folder already exists, so two runs never share a folder.

    Example (real output of `normalise_pre`): a mixed run with 2 OrcoCsChr [ATR] males and 2
    CantonS females, closed loop, run 3 → `20261130_RU12_bh_co_r03_fcz1_2m_2f`, group
    `M:OrcoCsChr [ATR] | F:CantonS`.

---

## `metadata.json` lifecycle

!!! user "In plain words"
    `metadata.json` is filled in four steps: **pre** (the flies and conditions, before the run),
    **balance** (which condition order was used), **run** (how the run ended) and **post** (your
    review: include or reject, plus any corrections). If you correct a field in review, the old
    and new values are both kept.

| part | written by | when | contents |
|---|---|---|---|
| top level | `store.new_meta` in `session.prepare_run` | before any stage starts | `schema` (`flyclopszero.run_metadata`), `schema_version` 1, `dataset`, `experiment`, `code_hash` |
| `pre` | `prepare_run` (from the form or `pre.json`, after `normalise_pre`) | before start | template fields + `sex`, `females_differ`, `loop`, `starvation_h`, `n_targets`, `run_tag` |
| `balance` | `prepare_run`: `cell`, `n_history`; `RunSession.record_outcome`: `order` | before start / after shutdown | balancing cell, history size, chosen order (from `experiment_setup.json`) |
| `run` | `prepare_run`: `{"status": "running"}`; `record_outcome` | before start / after shutdown | `status`, `reason`, `exit_code`, `duration_s`, `schedule_s`, `ended_at`, `summary` |
| `post` | `ReviewPanel` → `form.apply_review`, or `RunSession.auto_review` | after the run | `verified`, `decision`, `rejection_category`, `rejection_reason`, `notes`, `reviewed_by`, `reviewed_at`, `corrections` |

Each write is followed by `Dataset.write_index()`, so `runs.csv` always matches.

??? example "Real `metadata.json` (synthetic console autotest, 2026-11-30)"
    ```json
    {
      "schema": "flyclopszero.run_metadata",
      "schema_version": 1,
      "dataset": "autotest",
      "experiment": "strip/gradient_motion",
      "pre": {
        "dataset": "autotest",
        "experiment": "strip/gradient_motion",
        "loop": "open",
        "date": "20261130",
        "time": "11:44:54",
        "run_number": 1,
        "rig_id": "fcz1",
        "experimenter": "RU0",
        "assay_type": "strip",
        "room": "",
        "arena": 150.0,
        "num_arenas": 1,
        "temperature": "",
        "humidity": "",
        "notes": "",
        "starvation_h": 0.0,
        "sex": "male",
        "females_differ": false,
        "num_males": 4,
        "num_females": 0,
        "genotype_male": "AUTOTEST",
        "manipulation_male": "none",
        "dob_male": "20261126",
        "species_male": "Drosophila melanogaster",
        "strain_male": "",
        "housing_male": "",
        "food_male": "",
        "age_male": 4,
        "species_female": "",
        "strain_female": "",
        "genotype_female": "",
        "manipulation_female": "",
        "dob_female": "",
        "housing_female": "",
        "food_female": "",
        "age_female": "",
        "n_targets": 4,
        "run_tag": "20261130_RU0_bh_ol_r01_fcz1_4m_0f"
      },
      "balance": {
        "cell": {"experiment": "strip/gradient_motion", "genotype": "AUTOTEST", "sex": "male"},
        "n_history": 0,
        "order": {
          "order": ["burn_in", "gradient", "grating"],
          "scheme": "permutations",
          "n_candidates": 6,
          "n_history": 0,
          "n_history_matching": 0,
          "min_count": 0,
          "pool_size": 6
        }
      },
      "run": {
        "status": "completed",
        "reason": "schedule_complete",
        "exit_code": 0,
        "duration_s": 12.008681901,
        "schedule_s": 12.0,
        "ended_at": "2026-11-30T11:45:07",
        "summary": {
          "camera_fps": 100.00053000280901,
          "tracker_frames": 1226,
          "tracker_skipped": 12,
          "missed_vblanks": 0,
          "render_frames": 686,
          "frame_to_flip_ms": {"p50": 12.77, "p95": 18.41, "p99": 21.33, "max": 76.64}
        }
      },
      "post": {
        "verified": true,
        "decision": "include",
        "rejection_category": "",
        "rejection_reason": "",
        "notes": "",
        "reviewed_by": "RU0",
        "reviewed_at": "2026-11-30T11:45:07",
        "corrections": {}
      },
      "code_hash": "cbb7dac3df8b"
    }
    ```
    (`frame_to_flip_ms` values rounded here.)

### `pre`: field conventions

The units and formats of the setup-form fields (dates, ages, temperature, fly batches), so that values from different runs and operators can be compared.

!!! tech "Under the hood"
    - Dates and DOB: `YYYYMMDD`; `time`: local `HH:MM:SS` at run start; temperature °C; humidity %;
      `arena`: diameter in mm (from the calibration: `2 × arena_radius_mm`); ages in days;
      `starvation_h` in hours (0 = fed).
    - Cohort fields exist per sex: `species`, `strain`, `genotype`, `manipulation`, `dob`, `housing`,
      `food` (`schema.COHORT_FIELDS`) as `<field>_male` / `<field>_female`, plus `age_<sex>`.
    - `normalise_pre`: zeroes the other sex's count for single-sex runs; for mixed runs without
      `females_differ` copies the male cohort to the female fields; blanks the fields of absent
      sexes; derives `age_<sex>` from DOB and date; sets `n_targets = num_males + num_females`
      and `run_tag`.
    - The form takes **age in days** and derives the DOB (`schema.dob_from_age`); a file passed to
      `--metadata` gives `dob_<sex>` directly.

### `run.status` values

The outcome of the run as the software saw it, written automatically when the run ends. It is separate from your review decision (include or reject).

| status | when (`RunSession.record_outcome`) |
|---|---|
| `running` | set by `prepare_run`; left as is if the supervisor died before finishing |
| `completed` | `experiment_result.json: reason == "schedule_complete"`, exit code 0, no operator stop |
| `truncated` | `reason == "max_duration"` (`--duration` cap) |
| `stopped` | operator stop (Stop button, Ctrl+C, SIGTERM) or any other reason, exit code 0 |
| `failed` | non-zero exit code, `reason` `error` or `init_timeout` |

`run.summary` keeps `camera_fps`, `tracker_frames`, `tracker_skipped`, `missed_vblanks`,
`render_frames`, `camera_video_missing_ids` and `frame_to_flip_ms` from `summary.json`.

### `post` and recorded corrections

What the review after each run stores: your include/reject decision, the reviewer, and any metadata you corrected, with both the old and the new value kept.

!!! tech "Under the hood"
    `ReviewPanel.collect` compares every `pre` field with the stored value (ignoring `time` and
    `run_tag`) and writes changed ones as `corrections: {field: [old, new]}`, merged with earlier
    corrections. `form.apply_review` then replaces `pre` with the corrected values and writes
    `post`. Review requires: the "Metadata above checked (corrected where needed)" tick, a reason
    for a rejection, a reviewer, and a valid `pre` (`validate_pre`).

    **Review lock.** If the corrected genotype or manipulation would change the group
    (`group_label(pre) != group_label(meta["pre"])`), Save is disabled with "genotype /
    manipulation cannot change in review (the run is filed under its group): reject the run
    instead". The folder, the balancing cell and the history all depend on the group, so it cannot
    move after the run.

    Rejection categories (`schema.REJECTION_CATEGORIES`): run did not complete, fly died or
    injured, wrong number of flies, tracking problem, stimulus / projector problem, wrong genotype
    or fly batch, protocol deviation, other. For a run that did not complete, the panel preselects
    "reject", "run did not complete" and a reason like `run stopped (stopped (operator stop))`.

<figure markdown="span">
  ![Review lock](../assets/screenshots/console/review_genotype_locked.png){ loading=lazy width="700" }
  <figcaption>Review of a stopped run. ① outcome and run facts ② the same fields as setup ③ decision row ④ the lock message keeps "Save review" disabled.</figcaption>
</figure>

1. Status `stopped`, the run tag, the reason, run time and the summary facts.
2. Flies and Run fields, editable for corrections.
3. "Metadata above checked" tick, Include / Reject, category, reason, notes, reviewer.
4. The red problem line, then "Review later" and the disabled "Save review".

**Automatic review** (`RunSession.auto_review`, used by the `--metadata` path): `decision`
`include` if `run.status == "completed"`, else `reject` with category "run did not complete"
and reason `automatic: run <status>`; `reviewed_by: "auto"`, `verified: false`.

**Review later**: the console leaves `post` empty; the run stays `awaiting_review` until
`python scripts/datasets.py review NAME [SESSION]` opens the same `ReviewPanel` in a dialog
(`form.review_runs`). `--all` re-reviews every run.

### Run states

One word that combines the run's outcome and your review, shown by the console and `datasets.py`. Only `included` runs count towards counterbalancing.

`store.run_state(meta)` gives one of four states, used by the console, `datasets.py list/show`
and the cell counts:

| state | rule |
|---|---|
| `rejected` | `post.decision == "reject"` |
| `included` | `post.decision == "include"` and `run.status == "completed"` |
| `incomplete` | `post.decision == "include"` but the run did not complete |
| `awaiting_review` | no decision yet |

---

## `runs.csv`

!!! user "In plain words"
    A spreadsheet of every run in the dataset, one row per run. It is regenerated from the
    `metadata.json` files after every change; never edit it, edit (review) the run instead.
    `python scripts/datasets.py reindex NAME` rebuilds it by hand.

!!! tech "Under the hood"
    `Dataset.write_index()`: columns = `schema.TEMPLATE_COLUMNS` (the lab behavioural template,
    in its order) + `store.EXTRA_COLUMNS`.

    **Lab template** (31): `run_tag, date, run_number, experimenter, time, assay_type, num_males,
    num_females, room, rig_id, humidity, temperature, arena, num_arenas, species_male, strain_male,
    genotype_male, manipulation_male, dob_male, age_male, housing_male, food_male, species_female,
    strain_female, genotype_female, manipulation_female, dob_female, age_female, housing_female,
    food_female, notes`.

    **FlyCLOPS-Zero** (15): `dataset, experiment, code_hash, starvation_h, sex, females_differ,
    loop, group, status, decision, rejection_category, rejection_reason, reviewed_by, order,
    session` (`order` = segment names joined by spaces; `session` = path relative to the dataset).

Real file (same autotest run):

```csv title="<data_dir>/autotest/runs.csv"
run_tag,date,run_number,experimenter,time,assay_type,num_males,num_females,room,rig_id,humidity,temperature,arena,num_arenas,species_male,strain_male,genotype_male,manipulation_male,dob_male,age_male,housing_male,food_male,species_female,strain_female,genotype_female,manipulation_female,dob_female,age_female,housing_female,food_female,notes,dataset,experiment,code_hash,starvation_h,sex,females_differ,loop,group,status,decision,rejection_category,rejection_reason,reviewed_by,order,session
20261130_RU0_bh_ol_r01_fcz1_4m_0f,20261130,1,RU0,11:44:54,strip,4,0,,fcz1,,,150.0,1,Drosophila melanogaster,,AUTOTEST,none,20261126,4,,,,,,,,,,,,autotest,strip/gradient_motion,cbb7dac3df8b,0.0,male,False,open,AUTOTEST,completed,include,,,RU0,burn_in gradient grating,AUTOTEST/20261130_RU0_bh_ol_r01_fcz1_4m_0f
```

---

## Vocabulary and new terms

!!! user "In plain words"
    Fields like genotype, experimenter or room offer the values used before, most recent first.
    If you type something never used before, the console asks you to confirm it, and shows
    similar existing values, so typos like `OrcoCsCHr` don't create a new genotype by accident.

!!! tech "Under the hood"
    - Vocabulary fields (`schema.VOCAB_FIELDS`): `experimenter, room, assay_type, species, strain,
      genotype, manipulation, housing, food`.
    - Values come from `DataRoot.vocabulary(field, seeds, runs)` over **all** runs of all datasets,
      plus seeds: `config.yaml: metadata.vocab.<field>` and the default from `schema.DEFAULTS`. For
      `assay_type`, the assays of all experiments are seeds too (system-derived, never "new").
    - Widgets are `form.VocabCombo` (editable, case-insensitive "contains" completer).
      `VocabCombo.is_new()` = non-empty and not in the list.
    - At Start (and Save review), `MetadataFields.new_terms()` collects new values and
      `form.confirm_terms` asks "Not used before: … Use them?", with close matches
      (`difflib`, cutoff 0.6). Genotype and manipulation are excluded there because `GroupDialog`
      already covers them.

---

## Fly batches (cohorts)

!!! user "In plain words"
    A **fly batch** is a set of flies with the same genotype, manipulation, birth date and
    details. Pick an earlier batch from the list and all its fields are filled in. Choose
    "+ New fly batch…" for new flies: genotype and age must then be entered.

!!! tech "Under the hood"
    - `schema.cohort_of(pre)` takes `sex`, `females_differ` and all `<cohort field>_<sex>` values.
    - `autofill.cohorts(runs)` returns the distinct cohorts of the **selected dataset's** runs,
      most recently used first, each with `_last` (date and time). Cohorts with no genotype are
      skipped; `sex` is not part of the identity.
    - The combo shows `schema.cohort_label`, e.g. `OrcoCsChr [ATR], DOB 20261126 (4 d)   · last 20261130 11:44:54`.
    - "+ New fly batch…" clears genotype(s), sets manipulation to `none` and age to −1 ("— set —"),
      which blocks Start until an age is set.

---

## Autofill rules

!!! user "In plain words"
    The setup form is filled in for you; usually you only check it. Flies come from the
    dataset's last run, temperature and humidity from today's last run on this rig, and the
    date, run number, rig and arena from the system.

`autofill.suggest_pre(root, dataset, exp_info, rig_id, arena_mm, n_targets, lab_defaults)`:

| field(s) | source (first that applies) |
|---|---|
| `date`, `time` | system clock (re-set again by `prepare_run` at start) |
| `run_number` | `DataRoot.next_run_number(date, rig_id)`: per rig per day, across all datasets |
| `rig_id` | `config.yaml: rig.id` |
| `arena` | the active calibration: `2 × arena_radius_mm`, rounded to 0.1 mm |
| `loop`, `assay_type` | the experiment (`registry.describe`: `LOOP` and assay) |
| `experimenter` | this dataset's last run → dataset `defaults` → lab defaults |
| `room` | this dataset's last run (if set) → dataset `defaults` → lab defaults |
| `sex`, `females_differ`, `num_males`, `num_females`, `starvation_h`, cohort fields | this dataset's last run **of the same experiment** (else its last run) |
| `num_males` with no earlier run | the experiment's `n_targets`; sex `male` |
| `species`, `strain`, `manipulation`, `housing`, `food` with no earlier run | dataset `defaults`, else `config.yaml: metadata.defaults`, else `schema.DEFAULTS` |
| `temperature`, `humidity` | **today's** last run on this rig, any dataset (never from another day); the form shows "from today's run N at HH:MM:SS: update if changed" |
| `num_arenas` | defaults (1) |
| `notes` | empty |

`schema.DEFAULTS`: species `Drosophila melanogaster`, strain empty (no marker), manipulation
`none`, housing, food and room empty, `num_arenas` 1.

Problems (`schema.validate_pre` plus "choose or create a dataset", a missing experiment, or
"previous run still finalising") are shown inline and keep Start disabled. Checks include:
experimenter, date, rig and loop present; sex valid; a mixed run with at least one of each sex;
non-negative counts; for each present sex a genotype and a DOB not after the run date;
`starvation_h` required, 0–240 h; temperature −10–60 °C and humidity 0–100 % when given.

---

## Counterbalancing

!!! user "In plain words"
    Some experiments show their conditions in a varying order. The program picks the order used
    least often so far, counting only runs that **completed and were included** in review, in
    the **same dataset, group and sex**. A rejected run frees its slot. A new dataset starts from
    zero. The old legacy order-history CSVs are no longer read.

!!! tech "Under the hood"
    1. **Cell.** `schema.balance_cell(pre, experiment)` →
       `{"experiment": ..., "genotype": group_label(pre), "sex": pre["sex"]}`. The key is called
       `genotype` but holds the full group label (genotype × manipulation). The experiment is
       always the dataset's.
    2. **History.** `prepare_run` calls `Dataset.order_history(cell)`: for every run of the dataset
       with `store.counts_for_balancing(meta)` (`run.status == "completed"` and
       `post.decision == "include"`) and the same cell, take `balance.order.order`. The list goes
       into `cfg["_balance"] = {"cell", "history"}`; `metadata.json: balance.n_history` records its
       length.
    3. **Choice.** `processes/experiment_process.py` builds `ExperimentContext(order_history=...)`.
       An experiment calls `self.ctx.balanced_order(conditions, scheme)`;
       `experiments/ordering.select_balanced_order` counts how often each candidate order
       appears in the history and picks uniformly at random among the least used. The result is
       logged as a `segment_order` event, stored in `ctx.chosen_order`, written to
       `experiment_setup.json` and copied to `metadata.json: balance.order` by `record_outcome`.
    4. **Schemes** (`experiments/ordering.py`):
        - `permutations`: all `n!` orders (`itertools.permutations`).
        - `williams`: rows of a Williams square (even `n` only; each condition once per position,
          each ordered pair adjacent once). For 4 conditions:
          `[[0,1,3,2], [1,2,0,3], [2,3,1,0], [3,0,2,1]]`.

    Experiments that call it today: `strip/gradient_motion`, `strip/randomized_strip_surround_smooth`,
    `strip/randomized_strip_surround_gradient_grating` (permutations) and
    `strip/gradient_width_variation` (Williams).

    The setup page shows the cell and its count ("`<group>` × `<sex>`: N included runs · segment
    order counterbalanced"), and **Simulate…** passes the same history to the simulator.

---

## `code_hash`

A short fingerprint of the exact experiment code and config a run used. Runs with the same `code_hash` ran identical experiment code; check it before pooling runs from before and after a change.

!!! tech "Under the hood"
    `prepare_run` snapshots the experiment folder plus its family's shared files into
    `experiment_source/` (`registry.snapshot`), with `MANIFEST.json` mapping each file to its
    SHA-256. `session.manifest_hash(manifest)` = first 12 hex characters of the SHA-256 of
    `json.dumps(manifest["files"], sort_keys=True)`. It is stored as `metadata.json: code_hash` and
    the `code_hash` column of `runs.csv`. Two runs with the same `code_hash` ran byte-identical
    experiment code and config; filter on it before pooling runs from before and after a change.

---

## Test runs: `_unassigned/`

!!! user "In plain words"
    Practice and hardware-check runs never go into a dataset. They are written to
    `<data folder>/_unassigned/` (`/mnt/sda1/FlyCLOPS-data/_unassigned/` on the rig) with a
    time-stamped folder name and no forms.

!!! tech "Under the hood"
    `scripts/run_experiment.py` treats a run as a test run when `--no-metadata` is given, or when
    none of `--console`, `--autotest`, `--metadata` is given **and** the camera is not `basler`
    (synthetic or `--replay`), or `--fit-duration` or `--headless` is set. Then `prepare_run(...,
    pre=None, name=args.name)` creates
    `<data_dir>/_unassigned/<YYYYMMDD_HHMMSS>_<experiment with / → ->[_<name>]/` with no
    `metadata.json`. `--n-targets` and `--name` are accepted only for test runs. `--console` with a
    synthetic camera is a rehearsal that **does** record into the chosen dataset (the console
    shows a banner).

    Pruning: at each start (not `--autotest`), `scripts/run_experiment.py` calls
    `store.prune_unassigned` on `_unassigned/`: finished, unnamed test runs older than
    `config.yaml: unassigned_keep_days` (14) lose `data.h5`, `data_legacy.h5`, the
    `calibration.h5` copy and the videos; summary, `session.json`, logs and the snapshot stay, and
    `PRUNED.json` lists what was removed. Runs given `--name` are kept whole. By hand:
    `scripts/datasets.py prune-unassigned [--days D] [--dry-run]`.

---

## `--metadata pre.json`: dataset run without UI

!!! user "In plain words"
    For scripted runs, put the fly details in a small JSON file. Everything you leave out is
    filled in as in the console. A group new to the dataset needs `--add-group`. The run is
    reviewed automatically: included if it completed, rejected otherwise.

```json title="pre.json"
{
  "dataset": "OrcoCsChr_gradient",
  "experimenter": "RU12",
  "sex": "female",
  "num_females": 4,
  "genotype_female": "OrcoCsChr",
  "manipulation_female": "ATR",
  "dob_female": "20261126",
  "starvation_h": 24,
  "temperature": 23.5,
  "humidity": 48
}
```

```bash
python scripts/run_experiment.py --metadata pre.json              # error if the group is new
python scripts/run_experiment.py --metadata pre.json --add-group  # adds "OrcoCsChr [ATR]" to the dataset
```

Verified output of `pre_from_file` on a fresh dataset: without `--add-group` it exits with
`group 'OrcoCsChr [ATR]' (genotype x manipulation) is not part of dataset OrcoCsChr_gradient
(groups: none yet); add --add-group to add it, or use another dataset`; with it, it prints
`added group OrcoCsChr [ATR] to dataset OrcoCsChr_gradient` and the run tag is
`20261130_RU12_bh_ol_r01_fcz1_0m_4f`.

!!! tech "Under the hood"
    `pre_from_file(path, root, rig_cfg, arena_mm, dataset, experiment, add_group)`:

    1. Dataset: `--dataset` or the file's `dataset`. A positional experiment that does not
       resolve to the dataset's experiment is an error.
    2. `suggest_pre(...)` as in the console, then the file's values override it, except `date`,
       `time`, `run_number`, `rig_id`, `loop`, `run_tag`, `experiment`, `dataset` (always system or
       dataset values).
    3. `normalise_pre`, `validate_pre` (errors → exit), group check / `add_group`.
    4. `prepare_run` → `run_cli` (Ctrl+C once = ordered stop, twice = kill; SIGTERM and SIGHUP =
       ordered stop) → `finish` → `auto_review` → `postprocess`.

---

## The run console's use of datasets

What the run console reads and writes in the dataset at each step: setup form, start, finish, review, next run.

!!! tech "Under the hood"
    `src/flyclopszero/run/console.py` (one window: setup → run → review → next):

    - **Setup** (`form.SetupPanel`): dataset list (`DataRoot.datasets`), "New…" dataset dialog,
      prefill on dataset change (`suggest_pre`, `cohorts`), inline problems, group dialog, new-term
      confirmation, then `start_requested(pre)` → `prepare_run`.
    - **Run**: no metadata writes; `prepare_run` already wrote `pre`, `balance.cell`, `code_hash`.
    - **Finish**: `RunSession.finish` (worker thread) → `record_outcome` writes `run` and
      `balance.order`.
    - **Review** (`form.ReviewPanel`): `save_review` → `apply_review`; "Review later" leaves `post`
      empty. Either way `after_review` rewrites `runs.csv`, reloads the setup page (next run
      prefilled, run number +1) and runs `postprocess` (legacy export, overlay video) in a worker
      thread. Start stays blocked ("previous run: writing legacy export / overlay video…") until it
      finishes.
    - **Simulate…** emits the experiment, the form's fly count, the form's `pre` and the cell's
      order history to `open_simulator` (see [Simulator internals](simulator.md)).

---

## Command-line management

Dataset tasks without the console: list, create, review later, archive, rebuild `runs.csv`, lock or unlock a session folder, and slim down old test runs.

```bash
python scripts/datasets.py list [--all]                         # datasets, run counts, awaiting review
python scripts/datasets.py create NAME --experiment EXP [--description TEXT] [--experimenter ID] [--room ROOM]
python scripts/datasets.py show NAME                            # runs + counterbalancing cells
python scripts/datasets.py review NAME [SESSION] [--all]        # review dialog(s)
python scripts/datasets.py archive NAME | unarchive NAME
python scripts/datasets.py reindex NAME                         # rebuild runs.csv
python scripts/datasets.py lock SESSION_DIR | unlock SESSION_DIR  # recorded files read-only / writable again
python scripts/datasets.py prune-unassigned [--days D] [--dry-run]  # drop bulky files of old test runs
```

Backups have their own script (see [Backups](#backups)):

```bash
python scripts/backup_data.py status                            # settings, timer, last attempt / success, per dataset
python scripts/backup_data.py now [--dry-run] [--dataset NAME ...] [--include-unassigned] [--no-calibrations] [--dest DIR] [--during-run]
python scripts/backup_data.py exclude NAME | include NAME       # dataset.yaml: backup: false / back in
python scripts/backup_data.py install | uninstall               # nightly systemd user timer
```

`--experimenter` and `--room` given to `create` become the dataset's `defaults`.

---

## Backups

!!! user "In plain words"
    Every night at 02:30 the rig copies its finished runs and its calibration store to the lab's backup share,
    `/mnt/hermes/FlyCLOPS-Zero/`. The copy only adds and updates files: nothing on the rig is touched, and
    nothing in the backup is ever deleted.

- The backed-up files are read-only.
- If an experiment is running, the backup waits for it (up to 3 hours) so it can never cost the rig frames.
- A run still being recorded is picked up the next night.
- If the share is not reachable the backup fails rather than writing somewhere else;
  `scripts/backup_data.py status` shows the last attempt and the last success.

How to check it: [Daily checklist](../user-guide/daily-checklist.md#end-of-day),
[Troubleshooting → Backup](../user-guide/troubleshooting.md#backup).

Code: `src/flyclopszero/datasets/backup.py` (logic) and `scripts/backup_data.py` (CLI, timer
install). Settings: [`config.yaml: backup`](../reference/configuration.md#backup). Commands:
[`backup_data.py`](../reference/cli.md#backup_datapy). Set up on the rig PC on 2026-11-30.

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}}}%%
flowchart TB
    T[flyclops-backup.timer<br/>02:30 + ≤ 5 min] --> N[backup_data.py nightly]
    N -->|backup.enabled?| W{run in progress?<br/>/dev/shm/fcz_PID_*_cam}
    W -->|yes| Q[poll every 5 min,<br/>≤ wait_for_run_min] --> W
    W -->|still busy| S[skip: exit 3,<br/>recorded as failed]
    W -->|idle| P[plan: jobs, skipped, unfinished]
    P --> R[rsync per job<br/>ionice -c3, nice 19]
    R --> F[finish_copies:<br/>re-stamp mtime, read-only]
    F --> H[(state_dir/backup:<br/>history.jsonl, last.json, last_ok.json)]
```

### What is copied

Each dataset, the calibration store and, if enabled, the test runs are copied as separate jobs. Runs still being recorded wait for the next night, and one dataset can be left out with `backup_data.py exclude NAME`.

!!! tech "Under the hood"
    `plan(data_dir, cfg, calibrations_dir, only)` builds one job per source:

    | job | source | destination | rule |
    |---|---|---|---|
    | one per dataset | `<data_dir>/<dataset>/` | `<dest>/data/<dataset>/` | every folder with a `dataset.yaml` whose name does not start with `_` or `.` (`_datasets`; unlike `DataRoot.datasets`, no `metadata.json` is parsed, so one damaged file cannot stop the backup). Left out: `dataset.yaml: backup: false` (`dataset_wanted`), and archived ones when `include_archived` is false (unless named in `only`). |
    | `_unassigned` | `<data_dir>/_unassigned/` | `<dest>/data/_unassigned/` | only with `include_unassigned` and no `only`, or `_unassigned` in `only`. |
    | `calibrations` | `<rig.state_dir>/calibrations/` | `<dest>/calibrations/` | if `calibrations` is true, `rig.state_dir` is set, the folder exists and `only` is empty. |

    Inside a job, every **unfinished** session is excluded (`--exclude=/<group>/<run_tag>/`) and
    listed in `unfinished`. `session_finished(dir, stale_after_h)` is true if the session has
    `summary.json`, is locked (`store.session_locked`: `data.h5` has no write bit), or has a
    `metadata.json: run.status` other than `running`; otherwise only if its newest file is older
    than `stale_after_h` (12 h; 0 = never). Session folders are `Dataset.session_dirs()`; in
    `_unassigned/`, every folder with `session.json` or `metadata.json`. Dataset-level files
    (`dataset.yaml`, `runs.csv`) are always copied. Files matching `.*.tmp` are never copied.

    The per-dataset switch is `dataset.yaml: backup: false`, written by `set_dataset_backup(ds, False)`
    (`backup_data.py exclude NAME`); `include` removes the key (absent = backed up).

    Only `config.yaml: data_dir` (or `--data-dir`) is backed up. A data folder chosen in the run
    console's **Data folder** selector that differs from it is **not** included.

### How it copies

The copy uses `rsync` at the lowest priority and never deletes anything, on the rig or on the share. Copied files are made read-only.

**Under the hood.**

`run_backup` checks first: `dest` set, `os.path.isdir(dest)` (an unmounted share is never
written to and never created), `rsync` on `PATH`; each failure returns `ok: false` with an
`error`. Then, per job, `rsync_command`:

```text
ionice -c3 nice -n 19 rsync -rt --inplace --chmod=Du+rwx,Fu+rw --modify-window=2 --timeout=600
      --exclude=.*.tmp --out-format=%i %n [--bwlimit=KB/s] [--dry-run] [--exclude=/<group>/<run>/ …] SRC/ DEST/
```

- **No `--delete`:** files removed or pruned at the source (e.g. `_unassigned` pruning) stay in
  the backup. Files that changed at the source (mtime or size; `-t` with a 2 s window) are
  copied again and replace the old copy, so the backup holds the latest version, not a history.
- **Read-only copies:** a `--dry-run` pass first lists the files about to be sent and adds the
  owner write bit to existing copies (unconditionally: on the share, `actimeo` caching can show
  a just-locked file as writable). After the real pass, `finish_copies` waits `settle_s` (2 s),
  sets each sent file's atime/mtime from the source (`os.utime(ns=…)`) and clears all write
  bits (on the SMB share: the read-only attribute). Files it cannot finish are counted in
  `not_finished` and fail the job.
- **Why `--inplace` and re-stamping (measured 2026-11-30 on hermes):** on the SMB share, a file
  written to a temporary name and renamed lost the mtime rsync set; and the client keeps a closed
  handle for `closetimeo` (1 s) and the server stamps the current time when it really closes. Either
  way every file looked changed and was re-sent on every run. With both fixes a second run sends 0
  files (`test_backup_layout_and_rules` checks this locally).
- **Rig safety:** the copy runs at idle I/O class and nice 19 (also set in the service unit:
  `Nice=19`, `IOSchedulingClass=idle`); `bwlimit_mbps` can cap it. `active_runs()` finds live runs
  by their camera ring in `/dev/shm` (`fcz_<pid>_<n>_cam`, counted only if `/proc/<pid>` exists, so a
  stale ring after a crash does not block the backup). `nightly` calls `wait_for_idle(wait_for_run_min)`
  (poll every 300 s); `now` calls it with 0 (refuse at once) unless `--during-run` or `--dry-run`.
- **One at a time:** `BackupLock` takes a non-blocking `flock` on `<rig.state_dir>/backup/lock`;
  a second invocation prints `another backup is running` and exits 1.

### When it runs

A systemd timer starts the backup every night at 02:30, even when nobody is logged in. A night missed because the PC was off is caught up when the timer next starts.

!!! tech "Under the hood"
    `backup_data.py install` writes two systemd **user** units (`unit_files`) to
    `~/.config/systemd/user/` (or `$XDG_CONFIG_HOME/systemd/user/`) and enables the timer:

    ```ini title="flyclops-backup.timer (backup.time = 02:30)"
    [Unit]
    Description=FlyCLOPS-Zero nightly data backup

    [Timer]
    OnCalendar=*-*-* 02:30:00
    Persistent=true
    RandomizedDelaySec=5min

    [Install]
    WantedBy=timers.target
    ```

    ```ini title="flyclops-backup.service"
    [Unit]
    Description=FlyCLOPS-Zero nightly data backup (scripts/backup_data.py)
    After=network-online.target

    [Service]
    Type=oneshot
    WorkingDirectory=<repo>
    ExecStart=<python> <repo>/scripts/backup_data.py nightly
    Nice=19
    IOSchedulingClass=idle
    ```

    `<python>` is the interpreter that ran `install` (`sys.executable`), so install it with the
    `flyclops-zero` env's Python. `Persistent=true` runs a night that was missed (PC off) when the
    timer next starts. User lingering is on for the rig account (`loginctl show-user … -p Linger` →
    `Linger=yes`), so the user manager, and the timer, run without anyone logged in. The unit's output
    goes to the user journal (`journalctl --user -u flyclops-backup`). `backup.time` is read only by
    `install`; change it, then re-run `install`.

### Records and failure handling

Every attempt is logged, and `python scripts/backup_data.py status` shows the last attempt and the last success. A failed night is simply retried the next night.

**Under the hood.**

Every attempt (also dry runs and a run-in-progress skip) is appended as one JSON line to
`<rig.state_dir>/backup/history.jsonl` (`/mnt/sda1/FlyCLOPS-rig/backup/` on the rig). A real
attempt also atomically replaces `last.json`, a successful one `last_ok.json`; `status` reads
these two. Report fields: `started`, `dest`, `data_dir`, `dry_run`, `jobs` (per job: `name`,
`src`, `dest`, `files` sent, `excluded` sessions, rsync `rc`, `not_finished`, and `error` = the
tail of rsync's stderr), `ok`, `skipped_datasets` (`dataset`, `reason`), `unfinished`, `seconds`,
or `error` for a failure before any copy.

| failure | message | exit | recorded? |
|---|---|---|---|
| `backup.dest` unset | `no destination (config.yaml: backup.dest)` | 2 | yes |
| share not mounted / folder missing | `destination … does not exist (share not mounted?)` | 2 | yes |
| no rsync | `rsync not installed` | 2 | yes |
| an rsync job fails (network drop, permission, `--timeout=600` without I/O) | `<job>: rsync failed (exit N): …`; the other jobs still run | 2 | yes (`ok: false`, that job's `rc`, `error`) |
| copied files not re-stamped / made read-only | `<job>: N copied file(s) could not be re-stamped / made read-only` | 2 | yes |
| run in progress | `a run is in progress[ for over 180 min]: backup skipped (--during-run to force)` | 3 | yes (`error`) |
| second backup started | `another backup is running` | 1 | no |
| `nightly` with `enabled: false` | `backup.enabled is false: nothing to do` | 0 | no |

There is no retry within a night and no notification: a failed night is simply retried by the
next night's timer (the copy is incremental, so nothing is lost but time), or by
`backup_data.py now`. The operator's check is `status` (or `last.json`), see
[Troubleshooting → Backup](../user-guide/troubleshooting.md#backup).

---

## Tests

The automatic tests that cover datasets and backups; how to run them is in [Testing & fault matrix](testing.md).

`tests/test_datasets.py`: `test_run_tag_and_normalise`, `test_dataset_store_and_balancing`,
`test_counts_for_balancing`, `test_autofill`, `test_prepare_run_enforces_dataset`,
`test_panels_offscreen`, `test_metadata_run_into_dataset` (synthetic run with `--metadata`; the
group must be confirmed), `test_run_console_autotest` (the console end to end on the synthetic
camera), `test_finished_session_is_locked` and `test_prune_unassigned_test_runs`.

`tests/test_backup.py` (backups, against a temporary data folder, calibration store and destination
with the real `rsync`; skipped if rsync is not installed): `test_backup_layout_and_rules`,
`test_nothing_deleted_and_updates_overwrite`, `test_opt_out_archived_unassigned_and_only`,
`test_dry_run_writes_nothing`, `test_missing_destination_is_never_created`,
`test_stale_unfinished_session_is_copied`, `test_active_run_detection`, `test_unit_files`.
See [Testing & fault matrix](testing.md).

## See also

- [Datasets & groups](../user-guide/datasets.md): the operator's guide
- [Run console](../user-guide/run-console.md) and [Reviewing a run](../user-guide/review.md)
- [Data files & tables](../reference/data-files.md): everything in a session folder
- [API: datasets](../reference/api/datasets.md)
- [Command line: `backup_data.py`](../reference/cli.md#backup_datapy), [Configuration keys: `backup`](../reference/configuration.md#backup)
- [Experiment stage](experiment-stage.md): `ExperimentContext`, segment order logging
- [Simulator internals](simulator.md): **Simulate…** from the setup page
- [Supervisor & shutdown](supervisor.md): `prepare_run`, `finish`, run status
