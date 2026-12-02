# experiments

!!! user "In plain words"
    The rules every experiment follows. An experiment is a small Python file that, many times a second, is told
    where the flies are and answers with what to draw.

This package defines that contract, picks a balanced order of conditions from earlier runs, and finds experiments by
name (for example `trail/closed_loop_trail/blueback`). The experiments themselves live in the `experiments/` folder
and are described in the [Experiments](../../experiments/index.md) section.

## Overview

- **`experiments.base`**: The building blocks every experiment is written with: the experiment class, the flies it is given and its timed segments. The experiment API. The framework calls `Experiment.update(t, flies) -> Scene` for every tracking result (and on a ≥ 60 Hz fallback timer), with `t` in seconds since tracking initialised and flies in arena mm. Optional hooks: `setup`, `fly_record`, `frame_record`, `is_finished`, `status`, `teardown`; `entered(seg)` is true once when a segment starts. `Schedule` / `Segment` describe timed segments (`Schedule.alternating`, `Schedule.shuffled`). `ExperimentContext` carries config, run metadata, an RNG and `balanced_order(conditions, scheme)`.

    *Key names:* `Fly`, `ExperimentContext`, `Experiment`, `Segment`, `Schedule`

- **`experiments.ordering`**: Chooses each run's segment order so that the orders stay balanced across runs. Counterbalanced segment orders (legacy `select_balanced_order`): candidates are all permutations or Williams-square rows; the least-used candidate in the balancing cell's history wins (random tie-break).

    *Key names:* `williams_square`, `candidate_orders`, `count_orders`, `select_balanced_order`

- **`experiments.registry`**: Finds experiments in the `experiments/` folder by name, and saves a copy of the one that ran. Discovery and loading under `<repo>/experiments`: one `config.yaml` → id = folder path; several `<variant>.yaml` → id `<folder>/<variant>`. Also resolves `legacy:` names and snapshots the experiment and its family's shared files into `experiment_source/` with a `MANIFEST.json`.

    *Key names:* `discover`, `resolve`, `load_experiment_class`, `describe`, `legacy_names`, `snapshot`

Rules (from the codebase conventions): each experiment is written out in full in
`experiments/<family>/<name>/experiment.py`; config YAML holds numbers only; anything behaviourally different is a
separate experiment. Step-by-step guide: [Writing a new experiment](../../experiments/writing.md).
Runtime behaviour: [Experiment stage](../../technical/experiment-stage.md).

## Example: list and describe experiments

```python title="Which experiments exist?"
from flyclopszero.experiments import registry

ids = registry.discover()
print(len(ids), ids[:3])
print(registry.resolve("strip/gradient_motion"))
```

```text
28 ['chord/closed_loop_chord_blueback', 'examples/sample', 'static/darkness_no_stimulus']
strip/gradient_motion
```

`resolve()` accepts a full id, a unique last component (`gradient_motion`) or a `legacy:` name from an experiment YAML, and raises `KeyError` (listing the candidates) when the name is unknown or ambiguous.

## Example: a balanced order

```python title="Least-used order given earlier runs"
from flyclopszero.experiments.ordering import candidate_orders, select_balanced_order
import numpy as np

conds = ["grating", "gradient"]
history = [["grating", "gradient"]]           # one earlier included run
print(candidate_orders(conds, "permutations"))
print(select_balanced_order(conds, history, np.random.default_rng(0)))
```

```text
[('grating', 'gradient'), ('gradient', 'grating')]
{'order': ['gradient', 'grating'], 'scheme': 'permutations', 'n_candidates': 2, 'n_history': 1,
 'n_history_matching': 1, 'min_count': 0, 'pool_size': 1}
```

In a run, the history is the orders of earlier *completed, included* runs in the same dataset × group × sex
(`Dataset.order_history`, [datasets](datasets.md)); the chosen order is recorded in `metadata.json: balance` ([Data files](../data-files.md)).

::: flyclopszero.experiments.base

::: flyclopszero.experiments.ordering

::: flyclopszero.experiments.registry

## See also

- [Experiments catalogue](../../experiments/index.md), [Writing a new experiment](../../experiments/writing.md).
- [stimulus](stimulus.md): the `Scene` an experiment returns.
- [sim](sim.md): run an experiment with model flies to check its design.
