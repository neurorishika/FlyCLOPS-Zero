# Daily checklist

!!! user "In plain words"
    Print this page (++ctrl+p++ in the browser) and tick the boxes as you go. Each item links to
    the page that explains it. If something on the list is not as described, look it up in
    [Troubleshooting](troubleshooting.md) before carrying on.

## Start of day

- [ ] PC on and logged in; operator monitor and **projector** both on (the projector is the PC's
      second screen).
- [ ] No heavy programs open on the rig PC. In particular, **close VS Code**: its
      test-discovery processes use a lot of CPU and cause missed projector frames.
- [ ] **Camera filter on IR.** **Projector filter on red** (red-only stimulation) or **none**,
      as your experiment requires. (After a calibration, both are on polariser: switch them
      back!) See [filter positions](rig.md#filter-positions).
- [ ] Arena clean (no dust, hairs, food or dead flies) and seated in its usual position.
- [ ] IR backlight plug has power (the run switches it on by itself).
- [ ] Nobody has moved the camera, projector or arena since the last calibration. If they have,
      or if the last run showed an **arena warning**, do the
      [arena check](focus-live-view.md#arena-check) before the first run.
- [ ] Open the run console (desktop icon **FlyCLOPS Experiments**). Check the **data folder**
      and its free space on the setup page: grey is fine, **amber** means less than 100 GB,
      **red** less than 20 GB. A run records roughly 65–100 MB of camera video per minute.
- [ ] Glance at the **Calibration** line under the data folder
      ([what it means](run-console.md#the-calibration-line)). Green is fine. **Orange** (never
      verified, or verification due) or **red** (last verification failed): run
      [`scripts/calibrate.py --verify`](verify-calibration.md) before the day's runs if you can
      (about 5 minutes, empty arena), or tell the maintainer. It does not block Start.
- [ ] Runs from yesterday marked "awaiting review"? Review them now:
      `python scripts/datasets.py review NAME` (see [Reviewing a run](review.md)).
- [ ] **Last night's backup worked:** in a terminal in the repo folder,
      `python scripts/backup_data.py status`. The `last success:` line shows last night's date
      and `ok`. If it says `never`, shows an older date, or `last attempt:` says `FAILED`, see
      [Troubleshooting → Backup](troubleshooting.md#backup) (runs can still go ahead).

??? tech "Under the hood: what the start of the day touches"
    - The desktop icon runs `run_experiments.sh`. It refuses with `The camera is in use…` if a Python process
      runs `scripts/calibrate.py` or `scripts/run_experiment.py` on the real camera (`pgrep`; runs with
      `--camera synthetic|replay`, `--replay`, `--autotest`, `--simulate` or `--smoke` don't count), then starts
      `scripts/run_experiment.py` (the run console).
    - IR backlight: `setup_hardware()` (`src/flyclopszero/run/session.py`) switches the smart plug
      `hardware.ir_backlight.host` on and checks it, for the Basler camera only. With `required: true` a failure
      stops the run; `off_at_end: true` switches it off when the run ends.
    - The LED panel (`hardware.led_panel`) is best effort: `LEDClient.py` is started over ssh if needed
      (`autostart`) and sent `color` `[0, 0, 0]`; a failure is only a warning.
    - "Awaiting review" is `run_state()` (`datasets/store.py`) for a run without `post.decision` in its
      `metadata.json`; `scripts/datasets.py review NAME` opens exactly those (`--all` for every run).

## Before each run

- [ ] Flies prepared: right genotype and batch, **counted**, sexes as planned, starvation time
      noted (hours; 0 = fed).
- [ ] The **dataset** in the console is the one for this experiment. (One dataset = one
      experiment.)
- [ ] Form filled in: **sex and count**, **fly batch**, genotype, manipulation (e.g. ATR),
      **age in days**, **starvation (h)**, experimenter, temperature and humidity.
- [ ] No problems listed in colour under **Next run**; the run tag looks right.
- [ ] If the console says **new group for this dataset**, you really meant a new genotype ×
      manipulation (otherwise fix the genotype/manipulation spelling).
- [ ] Previous run's post-processing finished (the setup page is no longer blocked by
      `previous run: writing legacy export / overlay video…`).
- [ ] Simulator windows closed (the console closes them when you start, as they use CPU).
- [ ] Flies loaded into the arena **before** pressing Start (lab procedure; the clock waits for all N flies, max 5 min).
- [ ] Press **Start run**.

??? tech "Under the hood"
    The problems under **Next run** are `SetupPanel.problems_list()` (`datasets/form.py`):
    `schema.validate_pre()` errors plus the post-processing `blocked` text; Start is enabled only when
    the list is empty. The new-group check and the **Add group to dataset** dialog are `GroupDialog` →
    `Dataset.add_group()`. `Console.start_run()` closes open simulator windows before `prepare_run()`.
    The clock waits in `processes/experiment_process.py` until tracking has initialised with all
    `n_targets` flies.

## During a run

Watch the run page for the first minute, then check back regularly.

- [ ] **flies detected** reaches **N / N** (green) and the clock starts within a minute or two.
      If it stays amber (e.g. `4 / 5`), look at the live view: is a fly hidden, stuck or
      missing? After 5 minutes without the right count the run fails by itself
      (`init_timeout`).
- [ ] All **Pipeline** dots green. Amber = a stage stalled; red = it exited (the run will end).
- [ ] Camera row shows about **108 fps** and `upstream gaps 0` (an occasional gap is fine).
- [ ] The clock advances and the cursor moves along the segment timeline.
- [ ] Live view: one outline and id per fly, following the flies.
- [ ] No `WARNING arena centre off by … mm` in the tracker row (see
      [arena check](focus-live-view.md#arena-check)).
- [ ] Don't use the PC for other heavy work. Don't press ++esc++ on the stimulus window (it stops
      the run).
- [ ] To stop early, press **Stop run** and confirm; the data recorded so far is kept, and the
      run is marked "stopped".

??? tech "Under the hood"
    Pipeline dots: `RunSession.stage_health()` (`run/session.py`): `starting` until the stage reports
    ready, `stalled` when its heartbeat is older than 3 s, `exited` when the process died (colours in
    `HEALTH_COLOURS`, `run/console.py`). The 5-minute limit is `experiment.init_timeout_s` (default 300 s,
    `processes/experiment_process.py`; reason `init_timeout`, event `tracking_init_timeout`). ++esc++ on
    the pygame stimulus window sets the stop event in `processes/renderer_process.py`.

## After each run

- [ ] Wait for `Finalising data…` to finish (videos are being flushed). Don't close the console
      or the terminal meanwhile.
- [ ] On the review page, read the **outcome** (`completed`, `truncated`, `stopped` or
      `failed`), tracking frames skipped and missed vblanks.
- [ ] Correct anything in the form that was wrong (corrections are recorded).
- [ ] Tick **Metadata above checked**, then **Include** or **Reject** (category + reason), and
      **Save review**. Or **Review later** if you need to check something first.
- [ ] Remove the flies from the arena; clean if needed.
- [ ] Before the next run: wait for post-processing to finish (setup page unblocked; status bar
      `ready`).

??? tech "Under the hood"
    Post-processing is `RunSession.postprocess()` (`run/session.py`), run by the console in a worker
    thread: `data_legacy.h5` (`postprocess.legacy_export`), `overlay_x20.mp4`
    (`postprocess.overlay_speedup: 20`, `overlay_size: 1024`), then `lock_session()` makes the recorded
    files read-only. While it runs, the console's `busy` text blocks a new run and closing the window.

## End of day

- [ ] Every run reviewed (or deliberately left for "Review later", noted in the lab book).
- [ ] Free space still comfortable. You don't copy data by hand: the rig backs up finished runs
      by itself at 02:30 ([Backing up](data-outputs.md#backing-up)). Before a long weekend you can
      start an extra backup now, once no run is in progress: `python scripts/backup_data.py now`.
- [ ] Close the run console (it refuses while a run is finishing; wait for it).
- [ ] Arena cleaned. Projector off or on standby per lab practice.
- [ ] Anything unusual (warnings, failed runs, stalled stages) written down for the maintainer,
      with the session folder name.

??? tech "Under the hood: closing and the nightly backup"
    - `Console.closeEvent()` (`run/console.py`): during a run it offers to stop it; while `busy` (finalising,
      post-processing) it shows the busy text and stays open.
    - `scripts/backup_data.py now` does not wait for a run: if one is in progress (a `/dev/shm` camera ring owned
      by a live process, `datasets/backup.py: active_runs()`) it records a failed attempt and exits with code 3
      (`--during-run` forces it). The nightly job waits up to `backup.wait_for_run_min` (180 min), checking every
      5 min.
    - Only finished sessions are copied (`session_finished()`: `summary.json`, locked, a final `run.status`, or
      untouched for `backup.stale_after_h` = 12 h); the others wait for the next night.
    - The copy is `rsync` at idle priority (`ionice -c3`, `nice -n 19`), never deletes at the destination and
      leaves the copies read-only; one backup at a time (`flock` on `<rig.state_dir>/backup/lock`).

## When to check or recalibrate

| Situation | Do this |
|---|---|
| Camera, projector or arena moved or bumped; arena re-seated | [`check_arena.py`](focus-live-view.md#arena-check) (reports the offset in mm) |
| A run showed `WARNING arena centre off by X mm vs calibration - recalibrate` | [`check_arena.py`](focus-live-view.md#arena-check); if it still says `WARNING`, recalibrate |
| You want to confirm the calibration is still accurate (projection and uniformity) | [`calibrate.py --verify`](verify-calibration.md) |
| `--verify` fails, or the arena is off by more than 1 mm | full [calibration wizard](calibration-wizard.md) |
| Projector or camera focus changed (someone turned a lens) | [focus](focus-live-view.md#camera-and-projector-focus), then [`--verify`](verify-calibration.md) |
| Camera position changed (ROI no longer fits) | full [calibration wizard](calibration-wizard.md): it sets the ROI and stores it with the new calibration (runs take it from there; `config.yaml` is not edited) |
| You want to know which calibration is in use, or go back to an older one | [Managing calibrations](calibrations.md) (`scripts/calibrations.py list`); the Calibration line on the setup page names the one the next run uses |

!!! safety "Safety"
    Calibration needs the **polarisers** in both filter wheels and the IR backlight off. Always
    switch the camera back to **IR** and the projector back to **red/none** before experiments:
    with the camera on the polariser, tracking will not work properly.

??? tech "Under the hood"
    The free-space chip is `SetupPanel._show_free` in `src/flyclopszero/datasets/form.py`
    (`shutil.disk_usage` of the data folder; red < 20 GB, amber < 100 GB). Size estimate from
    real-rig sessions of 2026-11-28 (~65–100 MB per minute of 2048² NVENC video at `qp: 20`, empty
    arena; 724 MB for an 11-minute run). The arena check threshold is 1 mm (`processes/tracker_process.py`,
    `scripts/check_arena.py`).
    The Calibration line is `SetupPanel.update_calibration()` → `calibration/store.py:
    calibration_status()` (green: last `--verify` passed within `VERIFY_MAX_AGE_DAYS` = 14 days).
    The backup check reads `<rig.state_dir>/backup/last.json` and `last_ok.json`, written by
    `scripts/backup_data.py` (`datasets/backup.py: record`); the nightly job is the systemd user
    timer `flyclops-backup.timer` ([Backups](../technical/datasets.md#backups)).

## See also

- [Run console](run-console.md)
- [Reviewing a run](review.md)
- [Focus, live view & arena check](focus-live-view.md)
- [Troubleshooting](troubleshooting.md)
- [FAQ](faq.md)
- [Managing calibrations](calibrations.md)
- [Your data files → Backing up](data-outputs.md#backing-up)
