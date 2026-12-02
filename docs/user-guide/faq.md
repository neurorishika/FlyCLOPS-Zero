# FAQ

!!! user "In plain words"
    Short answers to questions technicians ask. Each answer links to the page with the details.
    If your question is about an error message, try [Troubleshooting](troubleshooting.md) first.

## Running experiments

??? question "How do I start an experiment?"
    Double-click **FlyCLOPS Experiments** on the desktop. In the run console, choose the dataset,
    fill in the flies and press **Start run**. See [Run console](run-console.md).

??? question "Can I run two experiments (or the console and the calibration) at the same time?"
    No. Only one program can use the camera. The launchers refuse with `The camera is in use (a
    calibration or experiment is already running)`. Simulated and replay runs don't count.

??? question "Why does the clock stay at 0:00 after I press Start?"
    The experiment clock only starts when the tracker sees **exactly** the number of flies you
    entered. Check **flies detected** (e.g. `4 / 5` in amber) and the live view. After 5 minutes
    without the right count the run fails with `init_timeout`. See
    [Troubleshooting](troubleshooting.md#flies-not-detected-the-clock-never-starts).

??? question "I entered the wrong number of flies. What now?"
    If you entered **more** flies than are in the arena, the clock never starts (after 5 minutes
    the run fails with `init_timeout`); stop it and start again with the right number. If you
    entered **fewer**, the run starts anyway but follows only that many flies: let it finish or
    stop it, then **reject** it at review with the category "wrong number of flies".

??? question "How do I stop a run early? Is the data lost?"
    Press **Stop run** and confirm. The data recorded so far is kept and finalised; the run is
    marked **stopped**. In a terminal run, press ++ctrl+c++ once (twice forces).

??? question "Can I use the PC for something else during a run?"
    Light use (reading, the lab notebook) is fine. Avoid anything heavy: video, compiling, the
    test suite, the simulator, and **VS Code**, whose background test discovery causes missed
    projector frames. See [missed vblanks](troubleshooting.md#missed-vblanks-projector-frames).

??? question "Why can't I start the next run straight away?"
    After each run the console writes the legacy-format data file and a 20× overlay video. It
    shows `previous run: writing legacy export / overlay video…` and blocks Start until done.
    You can fill in the form meanwhile.

??? question "What does 'missed vblanks' mean on the review page?"
    The number of projector refreshes where a new picture was not ready in time, so the previous
    one was shown again. A handful per run is normal (about 1 every 1–2 minutes under background
    load). See [Performance & latency](../technical/performance.md).

??? question "What does 'tracking frames skipped' mean?"
    The tracker always works on the newest camera picture; if it is briefly busy, it skips older
    ones rather than falling behind. Skipped frames are still **recorded** in `camera.mp4`. A
    small number is normal.

??? question "Do I have to switch the IR backlight and LED panel on myself?"
    No. Each real run switches the IR backlight on (and off at the end) and sends a black image
    to the LED panel. If the backlight can't be switched on, the run won't start; if the LED
    panel fails, the run continues with a warning. See [The rig](rig.md).

??? tech "Under the hood: running"
    - One camera user at a time: `run_experiments.sh` and `calibrate.sh` refuse when a Python process runs
      `scripts/calibrate.py` or `scripts/run_experiment.py` without `--camera synthetic|replay`, `--replay`,
      `--autotest`, `--simulate` or `--smoke`.
    - The clock waits in `processes/experiment_process.py` until tracking has initialised all `n_targets`; after
      `experiment.init_timeout_s` (300 s) the reason is `init_timeout` and `RunSession.record_outcome()` sets
      `run.status = "failed"`.
    - Terminal run: the first ++ctrl+c++ calls `request_stop()` (ordered stop, data finalised), the second
      `kill()`; SIGTERM and SIGHUP act like the first (`scripts/run_experiment.py`).
    - `missed_vblanks` counts flip intervals longer than 1.5 × the median (`analysis/summary.py`);
      `tracker_skipped` counts ring frames the tracker jumped over to take the newest one.
    - Backlight and LED panel: `setup_hardware()` in `run/session.py` (`hardware.ir_backlight.required`,
      `hardware.led_panel`).

## Datasets, groups and review

??? question "I want to run a different experiment. Can I use the same dataset?"
    No. A dataset belongs to **one** experiment, fixed when it is created. Make a new dataset
    (**New…** in the console, or `scripts/datasets.py create NAME --experiment EXP`). See
    [Datasets & groups](datasets.md).

??? question "What is a 'group', and why does it ask me to add one?"
    A group is genotype × manipulation, e.g. `OrcoCsChr` or `OrcoCsChr [ATR]`. The first run of
    a new combination in a dataset asks you to confirm: **Add group to dataset**, or **Choose
    another dataset**. This catches typos in the genotype.

??? question "What do I enter for starvation if the flies were not starved?"
    `0`. The field is required (hours, 0–240).

??? question "Where do I enter the date of birth?"
    You enter the **age in days**; the console works out the DOB and shows it next to the
    age. For a fly batch used before, pick it from the **Fly batch** list.

??? question "What happens if I reject a run? Is it deleted?"
    No. Nothing is deleted. A rejected run stays on disk with its reason; it just doesn't count
    as included, and it is not counted for counterbalancing. See [Reviewing a run](review.md).

??? question "I clicked 'Review later'. How do I review it now?"
    Run `~/mambaforge/envs/flyclops-zero/bin/python scripts/datasets.py review NAME` from the
    repository folder (NAME = the dataset). It opens the review form for each run awaiting
    review.

??? question "Why did the condition order change from the last run?"
    Counterbalancing: the order is picked so that, per dataset × group × sex, all orders are used
    about equally. Only completed and included runs count. See
    [Key concepts](../getting-started/concepts.md#experiments).

??? tech "Under the hood: datasets, groups and review"
    - A dataset's experiment is `dataset.yaml: experiment`, set by `DataRoot.create()`; `prepare_run()` refuses
      `dataset <name> is for <exp>, not <other>`.
    - The group is `schema.group_label(pre)`; one not in `dataset.yaml: groups` makes `prepare_run()` refuse until
      `Dataset.add_group()` adds it (the console dialog, or `--add-group`). Folder: `group_folder()`
      (`OrcoCsChr [ATR]` → `OrcoCsChr__ATR`).
    - `schema.validate_pre()`: starvation required and 0–240 h; temperature −10–60 °C, humidity 0–100 %; date of
      birth `YYYYMMDD` and not after the run date. The age you type becomes `dob_<sex>` via `dob_from_age()`.
    - Rejecting writes only `metadata.json: post`; `run_state()` gives `rejected`, and `counts_for_balancing()`
      needs `run.status == "completed"` and `post.decision == "include"`.

## Data

??? question "Where is my data?"
    In the data folder shown on the setup page (normally `/mnt/sda1/FlyCLOPS-data`), as
    `<dataset>/<group>/<run_tag>/`. Test runs go to `_unassigned/`. See
    [Your data files](data-outputs.md).

??? question "Can I rename a session folder or move files around?"
    Don't rename inside a dataset: the dataset index (`runs.csv`) is rebuilt from the sessions'
    `metadata.json`, and the folder name is not the source of truth. Move whole datasets only
    when no run is in progress.

??? question "How much disk space does a run need?"
    The camera video dominates: roughly 65–100 MB per minute of recording (real rig,
    2026-11-28). The setup page shows the free space in amber below 100 GB and red below 20 GB.

??? question "Can I open the data in my old analysis notebook?"
    Yes. Each run also writes `data_legacy.h5` in the old FlyProjection layout, for
    `observer.ipynb`. See [Your data files](data-outputs.md).

??? question "Is my data backed up? How do I check?"
    Yes, every night at 02:30 the rig copies all finished runs and the calibration store to
    `/mnt/hermes/FlyCLOPS-Zero/` (test runs in `_unassigned/` are not included). Check with
    `python scripts/backup_data.py status`: `last success:` should show last night's date and `ok`.
    Nothing in the backup is ever deleted, and you never need to copy data by hand. If it failed,
    see [Troubleshooting → Backup](troubleshooting.md#backup); details in
    [Backing up](data-outputs.md#backing-up).

??? question "I deleted or changed a file on the rig. Is the backup affected?"
    A deleted file stays in the backup. A **changed** file (for example `metadata.json` after a
    review) is copied again the next night and replaces the old copy: the backup holds the latest
    version, not old versions.

??? question "`data.h5` says it is 'already open for write'. Is it broken?"
    Usually not: a crash left a flag set. The end-of-run summary repairs it automatically with
    `h5clear -s`. See [Troubleshooting](troubleshooting.md#disk-space-and-data-files).

??? tech "Under the hood: data, repair and backup"
    - `runs.csv` is `Dataset.write_index()` over all `metadata.json` files, rewritten atomically at Start, at the
      end of the run and after a review.
    - `analysis/summary.py` repairs a `data.h5` left "open for write" with `h5clear -s` and adds
      `data_h5_repaired` to `summary.json`; the file uses the HDF5 1.8 format so a killed writer leaves it readable.
    - The backup (`datasets/backup.py`) is `rsync -rt --inplace` without `--delete`; copies are re-stamped and
      made read-only (`finish_copies`). It copies `config.yaml: data_dir` (another console Data folder is not
      backed up) and `_unassigned` only with `backup.include_unassigned`.
    - `backup_data.py status` reads `<rig.state_dir>/backup/last.json` and `last_ok.json`.
    - Disk use is set by the camera encoder: `recording.camera` (`h264_nvenc`, `qp: 20`).

## Calibration and the rig

??? question "Which filter positions do I use?"
    Experiments: camera **IR**, projector **red** or **none**. Calibration: both on
    **polariser**. See [filter positions](rig.md#filter-positions).

??? question "How do I know if I need to recalibrate?"
    If the camera, projector or arena moved, or a run warned `arena centre off by … mm`. Check
    with [`check_arena.py`](focus-live-view.md#arena-check) (more than 1 mm = recalibrate) or
    [`calibrate.py --verify`](verify-calibration.md). The run console's
    [Calibration line](run-console.md#the-calibration-line) turns orange when the active calibration has
    not been verified, or its last passing check is more than 14 days old, and red when it failed.

??? question "Does a new calibration change old data?"
    No. Each session keeps a copy of the calibration it used (`calibration.h5`), records its store
    id in `session.json`, and its coordinates in mm were computed with it. Old calibrations stay in the
    calibration store (never delete them; mark bad ones `rejected`). See
    [Managing calibrations](calibrations.md).

??? question "Can I try the software without the rig?"
    Yes: see [Your first run (no hardware)](../getting-started/first-run.md). The synthetic
    camera, the experiment simulator and `calibrate.py --simulate` don't touch any hardware.

??? question "Can I see what an experiment will show before using flies?"
    Yes, with the [experiment simulator](simulator.md):
    `scripts/simulate_experiment.py <experiment>`, or **Simulate…** in the run console. Its
    model flies don't react to the stimulus, so it checks the design, not the results.

??? question "Who do I ask when something is not in these docs?"
    The rig maintainer. Bring the session folder name and the message you saw; the folder's
    `logs/` contain everything they need.

??? tech "Under the hood: where these answers come from"
    | Topic | Technical page | Code |
    |---|---|---|
    | Starting, stopping, run status | [Supervisor & shutdown](../technical/supervisor.md) | `src/flyclopszero/run/session.py`, `run/console.py` |
    | Fly detection, fly count, identities | [Tracker stage](../technical/tracker.md) | `src/flyclopszero/behavior/tracker.py` |
    | What the flies see, schedules, orders | [Experiment stage](../technical/experiment-stage.md), [Experiments](../experiments/index.md) | `experiments/<family>/<name>/experiment.py` |
    | Datasets, groups, review, counterbalancing | [Datasets & metadata internals](../technical/datasets.md) | `src/flyclopszero/datasets/` |
    | Nightly backup | [Datasets internals → Backups](../technical/datasets.md#backups) | `src/flyclopszero/datasets/backup.py`, `scripts/backup_data.py` |
    | Files, tables, columns | [Logger & HDF5 tables](../technical/logger.md), [Data files](../reference/data-files.md) | `core/tables.py`, `processes/logger_process.py` |
    | Calibration and light uniformity | [Calibration internals](../technical/calibration.md), [Uniformity](../technical/uniformity.md) | `src/flyclopszero/calibration/` |
    | Latency, dropped frames | [Performance & latency](../technical/performance.md) | `analysis/summary.py` |

## See also

- [Troubleshooting](troubleshooting.md)
- [Daily checklist](daily-checklist.md)
- [Key concepts & glossary](../getting-started/concepts.md)
