# Technician guide

!!! user "In plain words"
    This part of the site is for the people who run experiments on the rig every day. It tells you
    which buttons to press, what you should see, and what to do when you don't see it. Technical
    details are hidden in collapsed **Under the hood** boxes; you can ignore them.

New here? Read [Key concepts & glossary](../getting-started/concepts.md) first, and do
[Your first run (no hardware)](../getting-started/first-run.md) to practise safely.

## A normal day

```mermaid
flowchart TD
    A["☀️ Start of day<br/>rig on, filters set,<br/>disk space"] --> B{"Rig touched or moved,<br/>or arena warning<br/>last time?"}
    B -- "yes" --> C["Check: check_arena.py /<br/>calibrate.py --verify"]
    C -- "fails" --> D["Calibration wizard<br/>(recalibrate)"]
    C -- "passes" --> E
    D --> E
    B -- "no" --> E["🪰 Prepare flies<br/>(sex, count, starvation)"]
    E --> F["▶️ Run console<br/>dataset → flies → Start"]
    F --> G["👀 Watch the run<br/>flies detected n/N,<br/>pipeline green"]
    G --> H["✅ Review<br/>tick 'checked',<br/>include / reject"]
    H --> I{"More runs?"}
    I -- "yes (wait for 'ready')" --> E
    I -- "no" --> J["🌙 End of day<br/>reviews done,<br/>data copied"]
    H --> K[("💾 Data<br/>data / dataset / group / run")]
```

The [Daily checklist](daily-checklist.md) turns this into tick-boxes you can print.

??? tech "Under the hood: what each step leaves behind"
    - **Start:** `prepare_run()` (`run/session.py`) creates `<data_dir>/<dataset>/<group>/<run tag>/`, copies the
      calibration, snapshots the experiment and writes `metadata.json` with `run.status = "running"`.
    - **Watch:** the pipeline dots are `RunSession.stage_health()`: `starting`, `ok`, `stalled` (no heartbeat for
      3 s) or `exited`.
    - **Run end:** `record_outcome()` maps `experiment_result.json: reason` to `completed`, `truncated`,
      `stopped` or `failed`.
    - **Review:** `metadata.json: post`; `run_state()` gives `included`, `incomplete`, `rejected` or
      `awaiting_review`. Only completed + included runs count for counterbalancing.
    - **Before the next run:** `postprocess()` writes `data_legacy.h5` and `overlay_x20.mp4`, then
      `lock_session()`.
    - **Night:** the systemd user timer `flyclops-backup.timer` at `backup.time` (02:30).

## Pages in this guide

<div class="grid cards" markdown>

-   :material-microscope:{ .lg .middle } **[The rig, part by part](rig.md)**

    ---

    Camera, IR backlight, projector, arena, LED panel and PC: what each does, and the filter
    positions for calibration vs experiments.

-   :material-clipboard-check-outline:{ .lg .middle } **[Daily checklist](daily-checklist.md)**

    ---

    Printable checklists for the start of the day, each run, and the end of the day.

-   :material-play-circle-outline:{ .lg .middle } **[Run console (GUI)](run-console.md)**

    ---

    The main window: choose a dataset, enter the flies, start, watch, review, next.

-   :material-check-decagram-outline:{ .lg .middle } **[Reviewing a run](review.md)**

    ---

    After each run: check the metadata, then include or reject (with a reason).

-   :material-folder-multiple-outline:{ .lg .middle } **[Datasets & groups](datasets.md)**

    ---

    One dataset = one experiment; groups = genotype × manipulation. Creating, archiving,
    reviewing later.

-   :material-motion-play-outline:{ .lg .middle } **[Experiment simulator (GUI)](simulator.md)**

    ---

    Play an experiment with model flies, fast, to check its design before a real run.

-   :material-crosshairs-gps:{ .lg .middle } **[Calibration wizard (GUI)](calibration-wizard.md)**

    ---

    Step-by-step camera ↔ projector calibration, arena edges and brightness uniformity.

-   :material-shield-check-outline:{ .lg .middle } **[Verifying a calibration](verify-calibration.md)**

    ---

    Check that the active calibration still matches the rig, without changing it.

-   :material-folder-cog-outline:{ .lg .middle } **[Managing calibrations](calibrations.md)**

    ---

    The calibration store: which calibration is active, older ones, statuses, `scripts/calibrations.py`.

-   :material-camera-iris:{ .lg .middle } **[Focus, live view & arena check](focus-live-view.md)**

    ---

    Small tools: focus the projector and camera, watch tracking from another screen, and check
    the arena hasn't moved.

-   :material-database-outline:{ .lg .middle } **[Your data files](data-outputs.md)**

    ---

    What is in each session folder: videos, `data.h5`, metadata, logs.

-   :material-wrench-outline:{ .lg .middle } **[Troubleshooting](troubleshooting.md)**

    ---

    Symptom → cause → fix, based on the real messages the software prints.

-   :material-frequently-asked-questions:{ .lg .middle } **[FAQ](faq.md)**

    ---

    Short answers to the questions technicians ask most.

</div>

??? tech "Under the hood"
    The technician tools map to these programs: run console = `scripts/run_experiment.py`
    (`src/flyclopszero/run/console.py`), review = `src/flyclopszero/datasets/form.py`,
    datasets CLI = `scripts/datasets.py`, simulator = `scripts/simulate_experiment.py`
    (`src/flyclopszero/sim/viewer.py`), calibration = `scripts/calibrate.py`
    (`src/flyclopszero/calibration/gui.py`), focus = `scripts/run_focus.py`, live view =
    `scripts/view_live.py`, arena check = `scripts/check_arena.py`. The full command list is in
    [Command line](../reference/cli.md).

## See also

- [Getting started](../getting-started/index.md)
- [Experiments catalogue](../experiments/index.md)
- [Technical guide](../technical/index.md)
