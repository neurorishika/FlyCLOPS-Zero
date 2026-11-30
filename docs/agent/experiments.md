# Experiments

Full details: [`experiments/README.md`](../../experiments/README.md). Human version:
[docs/experiments/](../experiments/index.md), including [writing a new experiment](../experiments/writing.md).

- Framework (`src/flyclopszero/experiments/`) knows no paradigm:
  - `base.py`: `Experiment`, `Fly`, `Schedule`, `ExperimentContext` (`balanced_order`, `metadata`), `entered(seg)`;
  - `ordering.py`: permutations and Williams orders;
  - `registry.py`: discovery, ids, legacy names, snapshot.
- Each experiment is **written out in full** in `experiments/<family>/<name>/experiment.py`: schedule, drawing,
  logging and `LOOP`. There is no runner base class and no behaviour flags in config.
- Config YAML holds numbers only. Several `<variant>.yaml` in one folder means the same procedure with different
  numbers (id `<family>/<name>/<variant>`). Anything behaviourally different is a separate experiment.
- Family folders hold building blocks: `trail/task.py` (`TrailTask` with the lasso ODE in numba, `ExpandingRings`),
  `strip/conditions.py`, `chord/task.py`.
- 28 experiments cover all legacy scripts; `legacy:` names in the YAML still resolve. They were checked step for step
  against the previous config-driven version.
- Geometry: `stimulus/geometry.py`. Scene tessellation: `stimulus/scene.py`. CPU rasteriser (simulator, reference):
  `stimulus/raster.py`.
- Experiments work in arena mm, rad, mm/s and s. Intensities are **drive levels** (legacy meaning), made spatially
  uniform by the flat-field ([uniformity.md](uniformity.md)).
- How the stage runs them (clock start, init timeout, fallback timer): [architecture.md](architecture.md).
- Check a new or changed experiment's design with the simulator ([simulator.md](simulator.md)), then on the rig with
  `--fit-duration 30`.

## Config rules

- Experiment configs are deep-merged over `config.yaml`, and `--set key.path[i]=value` overrides either.
- Experiment YAML may only hold `experiment:` (and `legacy:`), so it cannot change the rig.
- Keys are validated (`utils/config_schema.py`): an unknown key is an error with the nearest valid name; `--set`
  cannot create keys. A new option is added to `config_schema.py`; `tests/test_config.py` fails if code reads a key
  the schema doesn't list, or an experiment YAML has a key no code reads.
