# datasets

!!! user "In plain words"
    How runs are filed. A *dataset* is one experiment plus the fly groups you test with it; a *group* is a genotype
    with its manipulation (for example `OrcoCsChr [ATR]`). Every run gets a `metadata.json` describing the flies, the
    conditions and your review. This package defines those fields, fills most of them in for you, stores the folders
    and draws the setup and review forms in the run console. Day-to-day use: [Datasets & groups](../../user-guide/datasets.md)
    and [Reviewing a run](../../user-guide/review.md).

!!! tech "Overview"
    | Module | Purpose | Key names |
    |---|---|---|
    | `datasets.schema` | The run metadata schema (`schema: flyclopszero.run_metadata`, `schema_version: 1`): the lab template fields plus FlyCLOPS-Zero fields, sections `pre` / `balance` / `run` / `post`. Pure functions: run tag, group label and folder, balancing cell, DOB from age, normalisation and validation of `pre`. | `run_tag`, `group_label`, `group_folder`, `balance_cell`, `normalise_pre`, `validate_pre`, `dob_from_age`, `age_days`, `cohort_of`, `cohort_label` |
    | `datasets.store` | Datasets on disk: `DataRoot` (the data folder: list, create, `_unassigned/`, run numbers per rig per day, vocabularies) and `Dataset` (`dataset.yaml`, explicit groups, `runs()`, `order_history(cell)` for counterbalancing, `awaiting_review`, `write_index` → `runs.csv`). `counts_for_balancing` = completed and included. JSON writes are atomic. | `DataRoot`, `Dataset`, `load_meta`, `save_meta`, `new_meta`, `run_state`, `counts_for_balancing` |
    | `datasets.autofill` | Smart defaults for the setup form, most specific first: system values; this dataset's last run (sex, counts, cohort, starvation, experimenter); today's last run on this rig (temperature, humidity); dataset defaults; lab defaults (`config.yaml: metadata`). | `suggest_pre`, `cohorts` |
    | `datasets.form` | PySide2 panels used by the run console and `scripts/datasets.py review`: `SetupPanel` (dataset + flies; problems listed inline keep Start disabled), `ReviewPanel` (outcome, corrections, include/reject), dialogs for new datasets and groups, vocabulary confirmation. | `SetupPanel`, `ReviewPanel`, `MetadataFields`, `GroupDialog`, `NewDatasetDialog`, `apply_review`, `review_runs` |

    File formats (`dataset.yaml`, `runs.csv`, `metadata.json`): [Data files & tables](../data-files.md).
    Design and rules (group confirmation, review lock, counterbalancing cell):
    [Datasets & metadata internals](../../technical/datasets.md).

## Example: group labels and folders

```python title="How a group name becomes a folder"
from flyclopszero.datasets import schema

pre = {"sex": "female", "genotype_female": "OrcoCsChr", "manipulation_female": "ATR"}
print(schema.group_label(pre), "->", schema.group_folder(schema.group_label(pre)))
pre = {"sex": "mixed", "genotype_male": "OrcoCsChr", "genotype_female": "CS"}
print(schema.group_label(pre), "->", schema.group_folder(schema.group_label(pre)))
```

```text
OrcoCsChr [ATR] -> OrcoCsChr__ATR
M:OrcoCsChr | F:CS -> M-OrcoCsChr_F-CS
```

## Example: a dataset in a scratch folder

```python title="Create a dataset and a group (what `datasets.py create` and the group dialog do)"
from flyclopszero.datasets.store import DataRoot

root = DataRoot("/tmp/demo_data")
ds = root.create("Demo_gradient", "strip/gradient_motion", description="API docs demo")
ds.add_group("OrcoCsChr [ATR]")
print(ds.experiment, ds.groups)
print(ds.summary())
print(root.next_run_number("20261130", "rig1"))
```

```text
strip/gradient_motion ['OrcoCsChr [ATR]']
{'runs': 0, 'included': 0, 'rejected': 0, 'incomplete': 0, 'awaiting_review': 0}
1
```

!!! warning "Use a scratch folder"
    Never point experiments like this at the real data folder: a stray dataset there shows up in the run console's
    list. Datasets are archived (`scripts/datasets.py archive NAME`), not deleted.

::: flyclopszero.datasets.schema

::: flyclopszero.datasets.store

::: flyclopszero.datasets.autofill

::: flyclopszero.datasets.form
    options:
      show_source: false

## See also

- [Datasets & groups](../../user-guide/datasets.md), [Reviewing a run](../../user-guide/review.md).
- [Command line: `datasets.py`](../cli.md#datasetspy).
- [Data files & tables](../data-files.md#metadatajson).
