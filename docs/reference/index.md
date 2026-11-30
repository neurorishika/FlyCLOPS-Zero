# Reference

!!! user "In plain words"
    Look-up pages: every command you can type, every setting in `config.yaml`, every file a run writes, every event
    in the log, and the program code itself. You do not read these from start to end; you come here when you need
    to know exactly what one thing means. For step-by-step instructions, use the
    [Technician guide](../user-guide/index.md) instead.

<div class="grid cards" markdown>

-   :material-console: **[Command line](cli.md)**

    ---

    Every script and launcher: `run_experiment.py`, `calibrate.py`, `datasets.py`, `simulate_experiment.py`, the
    rig checks and developer tools. Real `--help` output, options, examples, exit codes, and which ones drive
    hardware.

-   :material-cog-outline: **[Configuration keys](configuration.md)**

    ---

    Every key in `config.yaml` and the experiment YAML, with default, unit and where it is read. Merge order,
    validation, `--set` syntax, adding a key.

-   :material-folder-table-outline: **[Data files & tables](data-files.md)**

    ---

    What is in a session folder and a dataset folder: `metadata.json`, `session.json`, `summary.json`, every
    `data.h5` table and column, `data_legacy.h5`, and pandas recipes to join tables and read videos.

-   :material-bell-outline: **[Events](events.md)**

    ---

    Every event written to the `events` table: who writes it, its fields, what it means, and what to do.

-   :material-language-python: **[Python API](api/index.md)**

    ---

    Generated from the code: one page per package (`core`, `camera`, `behavior`, `experiments`, `stimulus`,
    `projection`, `calibration`, `datasets`, `run`, `sim`, `analysis`, `io`, `utils`, `processes`), each with a
    plain-words introduction, an overview of its modules and tested examples.

</div>

!!! tech "How these pages relate to the rest"
    The [Technical guide](../technical/index.md) explains *how and why* each subsystem works; the reference lists
    *what exists*, exhaustively. Both are checked against the code on branch `flyclops-v1`; when a page and the code
    disagree, the code wins (and the page should be fixed: see [Building these docs](../development/docs.md)).

## Quick answers

| Question | Where |
|---|---|
| How do I start a test run without the rig? | [Command line → `run_experiment.py`](cli.md#run_experimentpy) |
| What does `display.late_latch_ms` do? | [Configuration keys → `display`](configuration.md#display) |
| How do I change one setting for one run? | [Configuration keys → `--set` syntax](configuration.md#-set-syntax) |
| Which column has the fly position in mm? | [Data files → `tracking`](data-files.md#tracking) |
| How do I find the camera frame that matches an experiment row? | [Data files → Recipes](data-files.md#recipes-python-pandas) |
| What does `arena_check` / `scene_stale` / `upstream_gap` mean? | [Events](events.md) |
| What does a class or function do? | [Python API](api/index.md) |

## See also

- [Technical guide](../technical/index.md), [Technician guide](../user-guide/index.md).
- [Development](../development/index.md).
