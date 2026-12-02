# Troubleshooting

!!! user "In plain words"
    Find the symptom you see in the left column, then do the fix on the right. Messages in
    `code font` are copied from the software, so you can search this page for the exact words you
    see (++ctrl+f++).

If nothing here helps, keep the session folder as it is (don't delete anything) and ask the person
who maintains the rig; the files in its `logs/` folder tell them what happened.

**Where to look for messages**

1. The **Log** box on the run console's run page, and the **terminal window** that opened with
   the console. The supervisor writes lines such as `!! stage tracker failed …` there.
2. The **Pipeline** box on the run page: one coloured dot per stage. Green = ok, blue =
   starting, amber = **stalled** (no heartbeat for 3 s), red = **exited**, grey = done.
3. The session folder's `logs/<stage>.log` (one per stage: `camera`, `tracker`, `experiment`,
   `renderer`, `recorder_camera`, `recorder_stimulus`, `logger`).
4. `summary.json` and the `events` table in `data.h5` (see [Your data files](data-outputs.md)).

??? tech "Under the hood"
    Health comes from `RunSession.stage_health()` (`src/flyclopszero/run/session.py`): `stalled`
    = heartbeat older than 3 s in the console; the supervisor ends the run as failed if a ready
    stage has no heartbeat for 10 s (`stage <n> stopped responding`) or a stage process dies
    (`stage <n> exited unexpectedly (code …); see logs/<n>.log`). All event names are in
    [Events](../reference/events.md).

## The program won't start

| Symptom / message | Cause | Fix |
|---|---|---|
| Terminal: `The camera is in use (a calibration or experiment is already running):` followed by a process line | Another FlyCLOPS program (run console or calibration wizard) has the camera. Only one can use it. | Close the other window (it may be behind others, or on the projector screen). If the listed process is stuck, ask the maintainer to stop it. |
| Terminal: `Python not found at … (conda env 'flyclops-zero')` | The conda environment is missing or moved. | See [Installation](../getting-started/installation.md). |
| Dialog **Cannot start**: `calibration: no calibration store at '/mnt/sda1/FlyCLOPS-rig' (rig.state_dir)` | The calibration store is not there: the disk `/mnt/sda1` is not mounted, or `rig.state_dir` in `config.yaml` is wrong. Runs refuse to start without a calibration. | Check the disk is mounted and `/mnt/sda1/FlyCLOPS-rig/calibrations/registry.json` exists. Do not copy calibrations around by hand; tell the maintainer. See [Managing calibrations](calibrations.md). |
| Dialog **Cannot start**: `calibration: … not in the store` (possibly with `(matches: […])`), or `calibration file … not found (not in the store either)` | `rig.calibration` (or `--set rig.calibration=…`) names an id that does not exist, a prefix that matches several, or a missing file. | Use `rig.calibration: active` (the default), or a full id from `python scripts/calibrations.py list --all`. |
| Dialog **Cannot start**: `camera ROI offset (x, y) != calibration offset (x, y); …` (full text below the table) | The ROI is taken from the calibration whenever it records one, so this only happens with a `--set camera.offset_…` override, or a calibration file that does not record its ROI (then `config.yaml`'s values are used and differ). | Drop the override, or fix `config.yaml camera.offset_x/offset_y` for such a file. If the camera was moved on purpose, re-run the [calibration wizard](calibration-wizard.md). |
| Dialog **Cannot start**: `camera size (…) != calibration camera size (…)` | Same, for the ROI size. | Same as above. |
| Dialog **Cannot start**: `group '…' (genotype x manipulation) is not part of dataset …; add it first (confirmed by the operator)` | A genotype/manipulation new to this dataset was not confirmed. | Start again and click **Add group to dataset** when asked, or pick another dataset. See [Datasets & groups](datasets.md). |
| Dialog **Start failed**: `IR backlight unavailable (…); set hardware.ir_backlight.required=false to run anyway` or `IR backlight did not switch on` | The Kasa plug (192.168.0.1) did not answer. | Check the plug has power and its light is on, and that the PC's network is up. Then retry. Do **not** run without the backlight: the camera would see nothing. |
| Log: `!! stage <name> failed (exit code 1); see …/logs/<name>.log` right at the start, camera log says `No Basler cameras detected` | The camera is off, unplugged, or held by another program. | Check the camera's power and network cable; close other programs (pylon Viewer). |
| `logs/<stage>.log`: `calibration … changed since the run was prepared (sha1 … != …); not starting` (the console Log shows `!! stage <stage> exited unexpectedly …`) | The session's own copy of the calibration (`calibration.h5` in the session folder) was changed after the run was prepared. Every stage loads that copy, so activating another calibration meanwhile does **not** cause this; something wrote into the session folder. | Start the run again; if it repeats, tell the maintainer. |
| Terminal: `config error: … unknown config key '…' (did you mean '…'?)` | A typo in `config.yaml` or in a `--set` option. | Fix the key name as suggested. |
| Terminal: `error: --n-targets / --name are for test runs; in a dataset the flies come from the metadata` | These options are only for test runs. | Enter the flies in the run console form instead. |
| Start stays disabled; problems listed in red on the setup page | A required field is missing (e.g. `starvation (h) is required: 0 if fed`, age not set). | Fix each listed problem. See [Run console](run-console.md). |

The full ROI message reads:

```text
camera ROI offset (x, y) != calibration offset (x, y); for a calibration in the store the ROI comes from it (check --set camera.offset_*); for a file outside the store fix config.yaml camera.offset_x/offset_y; or recalibrate
```

??? tech "Under the hood"
    **Cannot start** is any exception from `prepare_run()` (`run/session.py`): `rig.calibration_error`
    from `calibration/store.py: apply_to_config()`, `Calibration.check_camera_roi()` (Basler only), or
    the dataset/group checks. **Start failed** is an exception from `RunSession.start()`, e.g.
    `setup_hardware()` when the plug does not switch on and `hardware.ir_backlight.required` is true. The
    `config error` lines come from `utils/config_schema.py: validate()` (with a "did you mean"
    suggestion). The calibration sha1 check is done by each stage against `cfg["_calibration_sha1"]`.

## Flies not detected / the clock never starts

The experiment clock starts only when the tracker has found **exactly** the number of flies you
entered. Until then the run page shows `waiting to start` and **flies detected** in amber, e.g.
`4 / 5`.

| Symptom / message | Cause | Fix |
|---|---|---|
| Clock at `0:00`, **flies detected** stuck at a lower number than expected | A fly is hiding at the wall, is dead/stuck, or two flies touch. Or the count in the form is wrong. | Look at the live view. Count the flies in the arena. A sleeping fly still counts once it moves. |
| Run ends as **failed**: `tracking did not initialise in 300 s: 4 of 5 flies detected (check the fly count / n_targets and the arena)` | 5 minutes passed without the right count (`init_timeout`). | Check the real number of flies. If it differs from the form, the run is not usable: reject it (category "wrong number of flies") and start again with the correct count. |
| More flies (or moving dark specks) in the arena than the count on the form | The tracker keeps only the N largest blobs, so **flies detected** never shows more than N (`5 / 5`) and the clock starts anyway, following only N objects. | Count the flies before Start. If the count was wrong, stop the run and reject it (`wrong number of flies`). Keep the arena clean; check the camera filter is on **IR** and the backlight is on. |
| Run with 0 flies never starts | With 0 flies, the clock waits for an **empty** arena. | Remove everything from the arena. |
| Flies very faint or invisible in the live view | Camera filter not on IR; backlight off; lens out of focus. | Set the filter to IR. Check the plug. Use [run_focus.py](focus-live-view.md#camera-and-projector-focus). |

??? tech "Under the hood"
    `processes/experiment_process.py`: while `waited > experiment.init_timeout_s` (default 300;
    0 = wait forever) and tracking is not initialised, it sets `reason = "init_timeout"`, logs the
    error and the event `tracking_init_timeout` (`n_detected`, `n_targets`, `waited_s`).
    `RunSession.record_outcome` then marks the run `failed`. Real output (synthetic camera with 4
    flies, experiment expecting 5, 2026-11-30):

    ```text
    event experiment:tracking_init_timeout {"n_detected": 4, "n_targets": 5, "waited_s": 300.0}
    run failed (init_timeout; tracking did not initialise in 300 s: 4 of 5 flies detected (check the fly count / n_targets and the arena))
    ```

    Detection thresholds: `tracker.threshold_value` (50), `min_contour_area` (50 px²),
    `max_contour_area` (500 px²). See [Tracker stage](../technical/tracker.md).

## Wrong fly count during the run / identities swap

| Symptom | Cause | Fix |
|---|---|---|
| **flies detected** drops briefly (e.g. `4 / 5`) then recovers | Two flies touching, or a fly on the wall. The tracker keeps each fly's track and re-finds it. | Nothing; normal. Each re-find is logged (`track_reacquired` event). |
| Count stays low for a long time | A fly escaped, died, or is stuck out of view. | Let the run finish or stop it, then reject with the right category. |

??? tech "Under the hood"
    `src/flyclopszero/behavior/tracker.py`: `detect_blobs()` keeps at most `n_targets` contours, largest
    first, within the area limits; each fly has its own Kalman filter and track id, and assignment is
    Hungarian. A track that loses its fly is re-acquired within a gate that grows with time
    (`reacquire_speed_px_s`, capped at `reacquire_max_px`); each re-find is a `track_reacquired` event
    (`processes/tracker_process.py`) with the time the fly was missing. Rows for frames where a fly was
    not seen have `detected = false`. See [Tracker stage](../technical/tracker.md).

## Stimulus frozen or missing

| Symptom / message | Cause | Fix |
|---|---|---|
| Stimulus stops following the flies; renderer log `scene stale: last scene … ms old (seq …); policy freeze`; event `scene_stale` | The experiment stage sent no new picture for 250 ms (it is busy, stuck or crashed). The projector keeps the last picture (`freeze`). | If it recovers (`scene fresh again`, event `scene_fresh`), note it at review. If the experiment stage turns red, the run fails; send the `logs/experiment.log` to the maintainer. |
| Projector shows nothing at all | Projector off / on standby; wrong input; the renderer ran with `--headless` or `--preview`; projector filter blocking. | Check the projector is on and on the PC input. Don't use `--headless`/`--preview` for real runs. |
| Stimulus appears on the **operator monitor** instead of the projector | Display arrangement changed (the projector is no longer at position 0,0 or no longer `DP-1`). | Ask the maintainer to restore the display layout (`display.position`, `display.sync_display`). |
| Run stops by itself; renderer log `ESC pressed on stimulus window: stopping` | Someone pressed ++esc++ while the stimulus window had focus. | Don't type while the stimulus window is focused. |
| Renderer log: `flat-field correction: OLD power-law model - uniform at full drive only…` | The active calibration has an old-style uniformity correction. | Tell the maintainer: re-measure uniformity (`calibrate.py --uniformity`) or convert with `scripts/convert_flatfield.py`. |
| Renderer log: `flat-field correction: off - the calibration has none (illumination is not uniform)` | The calibration has no uniformity measurement. | Run the uniformity step of the [calibration wizard](calibration-wizard.md). |

??? tech "Under the hood"
    Stale-scene watchdog: `display.stale_scene_ms` (250), `display.stale_scene_policy`
    (`freeze` | `blank`). Render rows are flagged `stale` meanwhile. See
    [Renderer stage](../technical/renderer.md).

## Camera problems

| Symptom / message | Cause | Fix |
|---|---|---|
| Camera log `upstream gap #N: K frames missing before frame F (… ms)`; event `upstream_gap` | Frames were lost between the camera and the PC (network or CPU load). | One short gap per run is normal on this rig (measured: one 100 ms gap in 11 min). Many gaps: close other programs; check the network cable. |
| Camera log `grab timeout` repeatedly; camera dot amber/red | Camera stopped sending frames (cable, power). | Stop the run; check cable and power; restart the console. |
| Camera fps on the run page well below ~108 | Exposure too long, or `camera.fps` set. | The wizard caps the experiment exposure at `camera.max_exposure_us` (9200 µs) to keep ~108 fps. |

??? tech "Under the hood"
    `processes/camera_process.py`: every jump in the camera's (unwrapped) BlockID is counted as an
    `upstream_gap` event with the number of missing frames, and a grab that returns nothing logs
    `grab timeout`. The status line `N frames, upstream gaps G` is what the Camera row shows. Camera
    settings: `camera.exposure_us`, `camera.fps` (0 = free run). See [Camera stage](../technical/camera.md).

## Missed vblanks (projector frames)

The **review** page shows **missed vblanks**: projector refreshes where no new picture was ready.

| Symptom | Cause | Fix |
|---|---|---|
| A few missed vblanks per run (about 1 per 1–2 minutes) | Background CPU load. | Acceptable. |
| Many missed vblanks; summary line `render: … missed vblanks N` large | Heavy background programs. The usual culprit is **VS Code's unittest-discovery** processes (about 60 % CPU each). | Close VS Code (or kill those processes) on the rig PC before runs. Close the simulator and anything else heavy. Don't run tests during a run. |

??? tech "Under the hood"
    `missed_vblanks` = flip intervals > 1.5 × the median (`analysis/summary.py`). Measured on an
    idle machine: 0; under background load: ~0.05–0.15 %. `display.late_latch_ms` (5.0) trades
    latency for misses: 3 ms gave 1–5/min, 2 ms 6–7/min. See
    [Performance & latency](../technical/performance.md).

## Arena / calibration warnings

| Symptom / message | Cause | Fix |
|---|---|---|
| Tracker status `WARNING arena centre off by X mm vs calibration - recalibrate`; tracker log `arena check vs calibration: {…}` at WARNING level | The arena edge the camera sees is more than **1 mm** away from where the calibration expects it (arena or camera moved, wrong ROI, stale calibration). | Run [`check_arena.py`](focus-live-view.md#arena-check) between runs to confirm. If it really moved: put the arena back, or recalibrate. Note it at review: stimuli may have landed up to that far off. |
| Tracker log `arena check: edge not found` | Backlight off, wrong filter, or something covering the edge. | Check the IR backlight and camera filter. |
| `scripts/calibrate.py --verify` fails | The calibration no longer matches the rig. | See [Verifying a calibration](verify-calibration.md). |
| Run console setup page: **Calibration** line **orange**, `not verified yet (./calibrate.sh --verify)` or `verified <date> (<n> d ago): due` | The active calibration was never checked with `--verify`, or its last passing check is more than 14 days old. Information only: Start still works. | Run `scripts/calibrate.py --verify` when the rig is free (about 5 minutes, no flies). See [Run console → the Calibration line](run-console.md#the-calibration-line). |
| Run console setup page: **Calibration** line **red**, `last verification <date>: FAILED (uniformity)` (or other check names) | The last `--verify` of the active calibration failed those checks. | See [Verifying a calibration → What to do when it fails](verify-calibration.md#what-to-do-when-it-fails). Tell the maintainer before important runs. |
| Calibration line **red** with `no calibration store at … (rig.state_dir)` or another `calibration…` message | No usable calibration: runs cannot start. The line is also red when `rig.calibration` names a calibration marked `rejected`. | See the `no calibration store` row in [The program won't start](#the-program-wont-start); [Managing calibrations](calibrations.md). |

??? tech "Under the hood"
    `processes/tracker_process.py:_check_arena` runs once after `tracker.arena_check_frames`
    (300) frames, on the per-pixel max of raw frames (so flies vanish), with
    `detect_arena_edge` against the **coating** circle; event `arena_check` with
    `center_offset_mm`, `radius_diff_mm`, `edge_points`. Warning if either exceeds 1 mm; the
    console status is set only for the centre offset. Disable with `tracker.arena_check: false`.

## Disk space and data files

| Symptom / message | Cause | Fix |
|---|---|---|
| Setup page: free space chip **amber** (< 100 GB) or **red** (< 20 GB) | The data folder's disk is filling up. Each run writes the full camera video (roughly 65–100 MB per minute of recording, measured 2026-11-28). | Ask the maintainer to free space (only data that `python scripts/backup_data.py status` shows as backed up). Do not start a long run with a red chip. |
| Setup page: data folder `not reachable` | External drive unplugged, or the folder was deleted/renamed. | Reconnect the drive, or choose another folder with the data-folder selector. |
| `PermissionError: [Errno 13] Permission denied` when a script writes into a session folder (e.g. re-running the legacy export, `summarize_session`, overwriting the overlay) | The session is **locked**: after post-processing every file except `metadata.json` is read-only, so finished data cannot be overwritten by mistake. New files can still be added. | For a deliberate re-processing: `python scripts/datasets.py unlock SESSION_DIR`, re-process, then `python scripts/datasets.py lock SESSION_DIR`. See [Locked sessions](data-outputs.md#locked-sessions). |
| `data.h5` won't open: `already open for write` | A crash left the file marked "open". | The summary step repairs this automatically with `h5clear -s`. To do it by hand: `~/mambaforge/bin/h5clear -s data.h5` (make a copy first). |
| Recorder log `ffmpeg exited unexpectedly (see ffmpeg_<name>.log)` | The video encoder crashed (GPU problem, disk full). | Check disk space. The video is still playable up to the crash (fragmented mp4). |
| `(legacy export skipped: …)` at the end of a run | Usually the run ended before the experiment started (e.g. `init_timeout`), so there is nothing to export. | Nothing to do if so; otherwise tell the maintainer (the main data is safe). |

??? tech "Under the hood"
    Free space: `SetupPanel._show_free` (`datasets/form.py`). The `h5clear -s` repair is in
    `analysis/summary.py` (it looks for `h5clear` on `PATH`, next to the Python, or in `~/mambaforge/bin`).
    The videos are fragmented MP4 (`recording.<name>.fragmented`, default on; `processes/recorder_process.py`),
    which is why a crashed encoder still leaves a playable file. Locking: `datasets/store.py:
    lock_session` / `unlock_session`.

!!! safety "Data safety"
    Never delete a session folder to "make room" during a working day without checking it was
    reviewed and backed up ([Backup](#backup)). Never delete calibrations from the calibration store
    (`/mnt/sda1/FlyCLOPS-rig/calibrations/`): mark a bad one `rejected`
    ([Managing calibrations](calibrations.md)). Each session folder also keeps its own `calibration.h5`.

## Backup

Check with `python scripts/backup_data.py status` (in a terminal in the repo folder). It prints the
`last attempt:` and `last success:` lines; a failure shows `FAILED:` and the reason. The same
messages, with times, are in the job's log: `journalctl --user -u flyclops-backup`.

| What you see | Cause | Fix |
|---|---|---|
| `destination: /mnt/hermes/FlyCLOPS-Zero  (NOT AVAILABLE)`, or `FAILED: destination … does not exist (share not mounted?)` | The backup share (hermes) is not reachable: network down, server off, or the share not mounted. The backup never writes anywhere else. | Tell the maintainer. Once the share is back, start a backup by hand: `python scripts/backup_data.py now` (not during a run). Nothing is lost meanwhile: the next backup copies everything that is missing. |
| `FAILED: a run is in progress for over 180 min: backup skipped (--during-run to force)` | An experiment (or a left-open console run) was still running 3 hours after 02:30. | Run `python scripts/backup_data.py now` when no run is in progress, or simply wait for the next night. |
| `now` prints `a run is in progress: backup skipped (--during-run to force)` | `now` never waits for a run. | Start it again after the run. Use `--during-run` only if the maintainer agrees. |
| `another backup is running` | A backup (perhaps the nightly one) is already copying. | Wait for it to finish, then check `status`. |
| `FAILED: calibrations` (or a dataset name); the log says `rsync failed (exit N): …` | Copying that part failed (often a network drop). The other parts were still copied. | Run `python scripts/backup_data.py now` once; if it fails again, give the maintainer the message from `journalctl --user -u flyclops-backup`. |
| `… copied file(s) could not be re-stamped / made read-only` | Files were copied but could not be locked on the share. | Run `now` again; if it repeats, tell the maintainer. |
| `last success: never`, or a date older than last night | The backup has not succeeded since then. | Look at `last attempt:` for the reason (rows above). |
| `timer: not installed (scripts/backup_data.py install)` | The nightly timer is not set up on this PC. | Tell the maintainer; they run `python scripts/backup_data.py install`. |
| `nightly: OFF (backup.enabled)` | The nightly backup was switched off in `config.yaml`. | Ask the maintainer whether that is intended. `now` still works. |
| A dataset shows `left out:  NAME  (dataset.yaml: backup: false)` | Someone excluded it (e.g. a practice dataset). | If it holds real data: `python scripts/backup_data.py include NAME`. |
| `backed up: NAME  (1 unfinished session(s) wait)` | A run that is still being written (or crashed less than 12 h ago) is left for the next night. | Nothing, unless it stays there for days: then tell the maintainer. |

!!! safety "Data safety"
    The backup never deletes anything, on the rig or on the share. Don't delete files from the
    share by hand, and don't delete runs from the rig before `status` shows they were backed up.

??? tech "Under the hood"
    Messages come from `scripts/backup_data.py` and `src/flyclopszero/datasets/backup.py`
    (`run_backup`, `wait_for_idle`, `BackupLock`). Exit codes: 0 ok, 1 another backup running,
    2 failed, 3 run in progress. Every attempt is a line in
    `/mnt/sda1/FlyCLOPS-rig/backup/history.jsonl`. See
    [Datasets internals → Backups](../technical/datasets.md#backups) and
    [Command line: `backup_data.py`](../reference/cli.md#backup_datapy).

## LED panel

| Symptom / message | Cause | Fix |
|---|---|---|
| Log: `warning: LED panel unavailable: could not start the client (…) (continuing, as legacy did)` | The PC could not log in to `flyprojection-server` over SSH, or `sudo` asked for a password. | The run **continues** normally (the panel is kept dark anyway). Tell the maintainer; check the Pi has power and network. |
| Log: `… client started but not listening after 15 s (see ~/LEDClient.log on flyprojection-server)` | The program on the Pi started but crashed. | Same: run continues. The maintainer can read `~/LEDClient.log` on the Pi. |
| Log: `LED panel: client not running; starting LEDClient.py on flyprojection-server over ssh` | Normal: first run after the Pi rebooted. | Nothing. |

??? tech "Under the hood"
    `LEDPanel.connect_or_start()` (`src/flyclopszero/io/led.py`) returns `connected`, `started` or
    `unavailable: <reason>`; with `hardware.led_panel.autostart` it runs `start_remote_client()` (ssh
    `BatchMode=yes`, `sudo -n python3 -u LEDClient.py` detached, output to `~/LEDClient.log`) and waits up
    to 15 s for the port. `setup_hardware()` (`run/session.py`) only logs a warning for `unavailable`.

## After the run

| Symptom | Cause | Fix |
|---|---|---|
| Start button blocked; message `previous run: writing legacy export / overlay video…` | Post-processing of the previous run (legacy `data_legacy.h5` and `overlay_x20.mp4`) is still running. | Wait; it takes a few minutes. You can fill in the form meanwhile. |
| Closing the console shows **Please wait** `finalising data (videos are being flushed)…` | The videos and `data.h5` are being finished. | Wait. Do not kill the terminal: the last part of the data would be lost. |
| Closing the console asks `A run is in progress. Stop it and finalise the data?` | A run is still going. | Answer **No** unless you really want to stop it. |
| Log: `(overlay skipped: …)` or `!! post-processing failed:` | The legacy export or overlay failed. The main data (`data.h5`, videos) is safe. | Tell the maintainer. |
| You chose **Review later** and forgot | The run is waiting for review and is not counted for counterbalancing until included. | `python scripts/datasets.py review NAME` opens the review form for every run awaiting review. See [Reviewing a run](review.md). |

??? tech "Under the hood"
    Shutdown order and timeouts: `RunSession.finish` (recorders join up to 300/120 s while they
    still send heartbeats; a stage with no heartbeat for 15 s, `SHUTDOWN_STALL_S`, is terminated,
    then killed, and the run is failed with `stages killed at shutdown: …`). Post-processing
    runs `RunSession.postprocess` in a worker thread; the console's `busy` text blocks a new run.
    See [Supervisor & shutdown](../technical/supervisor.md).

## See also

- [FAQ](faq.md)
- [Daily checklist](daily-checklist.md)
- [Your data files → Backing up](data-outputs.md#backing-up)
- [Run console](run-console.md)
- [Events](../reference/events.md)
- [Supervisor & shutdown](../technical/supervisor.md)
- [Testing & fault matrix](../technical/testing.md)
