# Getting started

Welcome! This site explains how to run behaviour experiments on the **FlyCLOPS-Zero** rig, and
how the rig works inside. You do not need to be a programmer to use it: most of what you will do
day to day happens in two windows, the **run console** (for experiments) and the **calibration
wizard** (for setting up the camera and projector).

!!! user "In plain words"
    FlyCLOPS-Zero films flies walking in a round arena, works out where every fly is many times a
    second, and uses a projector to draw light patterns (stimuli) on the arena floor that can follow
    or react to the flies. Everything it sees and shows is saved, so you can analyse it later.

## How to read these docs

Every page is written for two kinds of reader at once. You can always tell which part is for whom
by the colour of the box.

=== "Green box: for everyone"

    !!! user "In plain words"
        A short explanation in everyday language. If you are a technician, you can read **only the
        green boxes and the numbered steps** and still do your job well.

=== "Indigo box: for maintainers"

    ??? tech "Under the hood"
        Module paths (`src/flyclopszero/run/session.py`), config keys (`display.late_latch_ms`),
        algorithms and measured numbers. On technician pages these boxes start **collapsed**: click
        the title to open one. You can safely skip them.

=== "Orange box: safety"

    !!! safety "Safety"
        Something that can harm the flies, damage hardware or lose data. Always read these.

Other boxes you will meet:

!!! tip
    A shortcut or a good habit.

!!! warning
    Something that commonly goes wrong.

The site's main tabs (besides Home):

| Tab | For | What is in it |
|---|---|---|
| **Getting started** | everyone, first day | this page, [key concepts](concepts.md), [installation](installation.md), [a first run without hardware](first-run.md) |
| **Technician guide** | daily operators | [the rig](../user-guide/rig.md), [daily checklist](../user-guide/daily-checklist.md), [run console](../user-guide/run-console.md), [calibration](../user-guide/calibration-wizard.md), [troubleshooting](../user-guide/troubleshooting.md), [FAQ](../user-guide/faq.md) |
| **Experiments** | operators and scientists | what each experiment shows the flies, and [how to write a new one](../experiments/writing.md) |
| **Technical guide** / **Reference** / **Development** | maintainers | how the code works, every config key, every file and table, how to change the code and these docs |

## I want to…

| I want to… | Go to |
|---|---|
| learn the words people use around the rig | [Key concepts & glossary](concepts.md) |
| try the software safely, without the rig | [Your first run (no hardware)](first-run.md) |
| **run an experiment** | [Run console (GUI)](../user-guide/run-console.md) |
| check a run after it finished (include / reject) | [Reviewing a run](../user-guide/review.md) |
| create a dataset or add a genotype | [Datasets & groups](../user-guide/datasets.md) |
| **calibrate** the camera and projector | [Calibration wizard (GUI)](../user-guide/calibration-wizard.md) |
| check that the calibration is still good | [Verifying a calibration](../user-guide/verify-calibration.md) |
| see which calibration is active, go back to an older one | [Managing calibrations](../user-guide/calibrations.md) |
| focus the camera or projector, or check the arena position | [Focus, live view & arena check](../user-guide/focus-live-view.md) |
| know what to do at the start and end of the day | [Daily checklist](../user-guide/daily-checklist.md) |
| fix **something that went wrong** | [Troubleshooting](../user-guide/troubleshooting.md) and the [FAQ](../user-guide/faq.md) |
| find my data and know what each file is | [Your data files](../user-guide/data-outputs.md) |
| check an experiment design before using flies | [Experiment simulator](../user-guide/simulator.md) |
| **write a new experiment** | [Writing a new experiment](../experiments/writing.md) |
| **understand the code** | [Technical guide](../technical/index.md) |
| look up a command-line flag or config key | [Command line](../reference/cli.md), [Configuration keys](../reference/configuration.md) |

## The short version

If you only have five minutes:

1. Double-click **FlyCLOPS Experiments** on the desktop. The run console opens. (No icons yet? Run
   `./install_shortcuts.sh` once: [Desktop shortcuts](installation.md#desktop-shortcuts).)
2. Pick the **dataset** you are collecting for, fill in the flies, press **Start**.
3. Watch that "flies detected" shows the right number, and wait for the run to finish.
4. **Review** the run: tick "checked", then include or reject it.
5. Wait for "ready" before starting the next run.

Each of these steps is explained in detail in the [Technician guide](../user-guide/index.md).

??? tech "Under the hood"
    The desktop icon runs `run_experiments.sh`, which runs `scripts/run_experiment.py` with the
    `flyclops-zero` conda Python. With no experiment argument and a real camera this opens the
    run console (`src/flyclopszero/run/console.py`). Each run is supervised by
    `RunSession` in `src/flyclopszero/run/session.py`, which starts one process per pipeline
    stage. See [Architecture](../technical/architecture.md).

## See also

- [Key concepts & glossary](concepts.md)
- [Installation](installation.md)
- [Your first run (no hardware)](first-run.md)
- [Technician guide](../user-guide/index.md)
- [Technical guide](../technical/index.md)
