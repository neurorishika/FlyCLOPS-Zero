# Python API

!!! user "In plain words"
    These pages are generated from the comments written inside the program code. You do not need them to run
    experiments. They are for someone who is changing the code, writing a new experiment or analysing data with
    Python. If you only want to *use* the rig, start at the [Technician guide](../../user-guide/index.md).

!!! tech "How these pages are made"
    Each package page has a hand-written overview, then one `::: module` block per module, rendered by
    [mkdocstrings-python](https://mkdocstrings.github.io/python/) (griffe, static analysis: nothing is imported, so
    no hardware library is loaded). Docstrings use the Sphinx style (`:param x:`, `:returns:`), set in
    `mkdocs.yml` (`docstring_style: sphinx`). Private names (`_name`) are hidden; members without a docstring are
    still listed with their signature and source (`show_if_no_docstring: true`), so every public class, function
    and method appears; an entry with no text under it is an undocumented item (add a docstring in the code).
    Search paths: `src` (the `flyclopszero` package), `.` and `processes` (the stage entry points).

## Package map

The installed package is `flyclopszero` (editable install from `src/`). The pipeline stages live outside it in
`processes/`, and the experiments themselves in `experiments/` (documented in [Experiments](../../experiments/index.md)).

```mermaid
flowchart LR
  subgraph run["run (supervisor, console)"]
  end
  run --> processes
  processes --> core
  processes --> camera
  processes --> behavior
  processes --> experiments
  processes --> projection
  experiments --> stimulus
  projection --> calibration
  run --> datasets
  run --> io
  run --> analysis
  sim --> experiments
  sim --> stimulus
  calibration --> camera
  core --> utils
```

<div class="grid cards" markdown>

- **[core](core.md)**: shared-memory frame ring, ZMQ bus, HDF5 tables, stage plumbing.
- **[camera](camera.md)**: Basler, synthetic and replay frame sources.
- **[behavior](behavior.md)**: the multi-fly tracker.
- **[experiments](experiments.md)**: the experiment API (`Experiment`, `Fly`, `Schedule`), ordering, registry.
- **[stimulus](stimulus.md)**: scenes in arena mm, geometry tests, CPU rasteriser.
- **[projection](projection.md)**: the OpenGL renderer.
- **[calibration](calibration.md)**: the `Calibration` model, wizard engine, rigs, uniformity.
- **[datasets](datasets.md)**: run metadata schema, datasets on disk, forms, autofill.
- **[run](run.md)**: the session supervisor and the run console.
- **[sim](sim.md)**: the experiment simulator and its fly model.
- **[analysis](analysis.md)**: summary, legacy export, overlay video.
- **[io](io.md)**: IR backlight plug and LED panel.
- **[utils](utils.md)**: config loading and validation, GUI theme.
- **[processes](processes.md)**: the pipeline stage entry points (six modules, seven processes).

</div>

## Using the package from your own scripts

The conda env has the package installed, so any script run with
`~/mambaforge/envs/flyclops-zero/bin/python` can import it:

```python title="Convert a fly position from camera px to arena mm"
from flyclopszero.calibration.model import load_calibration
from flyclopszero.utils.config_loader import load_rig_config

cal = load_calibration(load_rig_config()["rig"]["calibration"])   # the active file
print(round(cal.mm_per_px, 4))                           # 0.0775
print(cal.px_to_mm([[1024, 1024], [1500, 900]]).round(2))  # [[0.33 -0.06] [37.21 -9.66]] (depends on the calibration)
```

For reading session data, use plain `h5py`/`pandas` as shown in [Data files & tables](../data-files.md); you do not
need the package for that.

## See also

- [Architecture](../../technical/architecture.md): how the packages fit together at run time.
- [Data files & tables](../data-files.md), [Configuration keys](../configuration.md), [Command line](../cli.md).
- [Building these docs](../../development/docs.md): docstring conventions and how this section is generated.
