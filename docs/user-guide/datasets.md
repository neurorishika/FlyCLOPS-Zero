# Datasets & groups <span class="lvl lvl-user">TECHNICIAN</span>

Every real run is saved into a **dataset**. A dataset collects all the runs of one
experiment for one project, across all the fly groups you compare.

!!! user "In plain words"
    - A **dataset** is a project folder. It is tied to **one experiment** (e.g.
      `strip/gradient_motion`) and holds every run of that project.
    - A **group** is one kind of fly inside it: genotype plus manipulation, e.g.
      `OrcoCsChr` or `OrcoCsChr [ATR]`.
    - To test another experiment, make another dataset.
    - To add another genotype, just run it: the console asks you once to confirm the new group.

---

## Datasets

A dataset has:

| Property | Example | Can it change? |
|---|---|---|
| **Name** | `OrcoCsChr_gradient` | No (it is the folder name). Letters, digits, `_`, `-`, `.`; must start with a letter or a digit. |
| **Experiment** | `strip/gradient_motion` | **Never.** Another experiment means another dataset. |
| **Groups** | `OrcoCsChr`, `OrcoCsChr [ATR]` | Grow when you confirm a new group. |
| **Description** | `Orco>CsChrimson: gradient vs grating, starved females` | Edit `dataset.yaml` (ask the maintainer). |
| **Defaults** | experimenter `RU12`, room `B214` | Used to prefill the form. |
| **Status** | `active` or `archived` | `archive` / `unarchive` commands. |

!!! question "Why only one experiment per dataset?"
    Counterbalancing, the included-run counts per group and the dataset summary all assume every run
    in a dataset is the same procedure. Mixing experiments would mix conditions that cannot
    be compared. Variants of an experiment with different numbers (e.g.
    `trail/closed_loop_trail/blueback` and `…/noblueback`) are different experiments, so
    they need different datasets.

### Naming a dataset

Use a name that says *what* and *which experiment*, e.g. `OrcoCsChr_gradient`,
`Gr5a_trail_blueback_2027`. Avoid spaces (they cannot be typed). The experiment is stored
anyway, so the name is for people.

---

## Groups

A run's **group** is its genotype × manipulation, written as one label:

| Flies | Group label | Folder name |
|---|---|---|
| OrcoCsChr, manipulation `none` | `OrcoCsChr` | `OrcoCsChr/` |
| OrcoCsChr fed ATR | `OrcoCsChr [ATR]` | `OrcoCsChr__ATR/` |
| Mixed run, both sexes OrcoCsChr | `OrcoCsChr` | `OrcoCsChr/` |
| Mixed run, **females differ**: OrcoCsChr males, CantonS females | `M:OrcoCsChr \| F:CantonS` | `M-OrcoCsChr_F-CantonS/` |

Manipulation `none` is left out of the label. The sex is **not** part of the group:
males and females of a group share its folder, but they are counterbalanced separately
(see [below](#counterbalancing)).

**Groups are explicit.** A dataset only accepts groups that were confirmed. When you start
a run whose group is new to the dataset, the console asks:

> **OrcoCsChr [ATR]** (genotype × manipulation) is not yet part of dataset
> **OrcoCsChr_gradient** (strip/gradient_motion).
> Groups in this dataset: OrcoCsChr. Similar groups: OrcoCsChr
> Add this group to the dataset, or choose another dataset?

with **Add group to dataset**, **Choose another dataset** and **Cancel**. See
[Run console → What happens when you press Start run](run-console.md#what-happens-when-you-press-start-run).
This catches typos (`OrcoCschr` would be a new group) and runs that belong in another
project.

??? tech "Under the hood: group labels"
    `datasets/schema.py: group_label(pre)`: genotype + ` [manipulation]` unless the
    manipulation is empty or `none`. For mixed runs it is `M:<g> | F:<g>` when the two
    differ. `group_folder(label)` maps it to a folder name (` [` → `__`, `]` dropped,
    ` | ` → `_`, `:` → `-`, other unsafe characters → `-`). The dataset's groups are
    `dataset.yaml: groups`, added only by `Dataset.add_group` (console dialog or
    `--add-group`). See [Groups and `group_label`](../technical/datasets.md).

---

## Folder layout

All datasets live in the **data folder**: `data_dir` in `config.yaml`, on this rig
`/mnt/sda1/FlyCLOPS-data/`, outside the code folder (since 2026-11-30; the repository's `data/` only
holds a README pointing there). The run console can use another one, see
[Run console → Data folder](run-console.md#dataset-box).

```text
/mnt/sda1/FlyCLOPS-data/
├── OrcoCsChr_gradient/                       ← a dataset
│   ├── dataset.yaml                          ← name, experiment, groups, description, defaults, status
│   ├── runs.csv                              ← one row per run (rebuilt automatically)
│   ├── OrcoCsChr/                            ← a group
│   │   ├── 20261130_RU12_bh_ol_r01_fcz1_0m_4f/   ← a run (session folder)
│   │   │   ├── metadata.json
│   │   │   ├── data.h5
│   │   │   ├── camera.mp4  …
│   │   └── 20261130_RU12_bh_ol_r02_fcz1_0m_4f/
│   └── OrcoCsChr__ATR/                       ← group "OrcoCsChr [ATR]"
│       └── 20261201_RU12_bh_ol_r01_fcz1_0m_4f/
├── _unassigned/                              ← test runs, outside any dataset
│   └── 20261130_114809_strip-gradient_motion/
└── _attic/                                   ← set aside by the 2026-11-30 move (check, then delete by hand)
```

The files in a session folder are explained in [Your data files](data-outputs.md).

!!! warning "Folder names are not the data"
    Do not rename or move session folders by hand, and do not trust a folder name over
    `metadata.json`. The run's `metadata.json` is the record of what was run. `runs.csv`
    is rebuilt from the `metadata.json` files.

### `dataset.yaml`

A real one, as created by the `create` command below:

```yaml title="/mnt/sda1/FlyCLOPS-data/OrcoCsChr_gradient/dataset.yaml"
name: OrcoCsChr_gradient
experiment: strip/gradient_motion
groups: []
description: Orco>CsChrimson, gradient vs grating, starved females
created: '2026-11-30T11:49:56'
created_by: RU12
status: active
schema_version: 1
defaults:
  experimenter: RU12
  room: B214
```

`groups` fills in as groups are confirmed (`- OrcoCsChr`, `- OrcoCsChr [ATR]`).

### The run tag

Each run is named by its **run tag**:

```text
{YYYYMMDD}_{experimenter}_bh_{co|ol|mixed}_r{NN}_{rig id}_{M}m_{F}f
20261130_RU12_bh_ol_r03_fcz1_0m_4f
```

- `co`, `ol` or `mixed` is the experiment's loop type: closed loop (the stimulus follows the
  flies), open loop, or mixed.
- `rNN` is the run number of the day on this rig, counted across all datasets.
- `M`m `F`f are the numbers of males and females.

Unusual characters in the experimenter are replaced by `-`. If a folder with that tag
already exists, the run number is increased.

### `runs.csv`

One row per run, oldest first. It has the lab behavioural-template columns, then
FlyCLOPS-Zero's own:

| Columns | Content |
|---|---|
| `run_tag, date, run_number, experimenter, time, assay_type, num_males, num_females, room, rig_id, humidity, temperature, arena, num_arenas` | the run |
| `species_male … food_male`, `species_female … food_female` (species, strain, genotype, manipulation, dob, age, housing, food) | the flies, per sex (empty for an absent sex) |
| `notes` | your note |
| `dataset, experiment, code_hash, starvation_h, sex, females_differ, loop, group` | FlyCLOPS-Zero fields; `code_hash` identifies the exact experiment code that ran |
| `status, decision, rejection_category, rejection_reason, reviewed_by` | how it ended and the review |
| `order` | the segment order shown, e.g. `burn_in gradient grating` |
| `session` | the session folder, relative to the dataset (`OrcoCsChr/20261130_…`) |

A real row (synthetic rehearsal run):

```text
run_tag,date,run_number,experimenter,time,assay_type,num_males,num_females,…,dataset,experiment,code_hash,starvation_h,sex,females_differ,loop,group,status,decision,…,reviewed_by,order,session
20261130_RU0_bh_ol_r01_fcz1_4m_0f,20261130,1,RU0,11:44:54,strip,4,0,…,autotest,strip/gradient_motion,cbb7dac3df8b,0.0,male,False,open,AUTOTEST,completed,include,…,RU0,burn_in gradient grating,AUTOTEST/20261130_RU0_bh_ol_r01_fcz1_4m_0f
```

Open it in a spreadsheet program to see the whole project. **Do not edit it**: it is
overwritten after every run and review. To fix a run's details, review the run again.
`python scripts/datasets.py reindex NAME` rebuilds it by hand.

---

## Managing datasets: `scripts/datasets.py`

```bash
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
python scripts/datasets.py [--data-dir PATH] list [--all]
python scripts/datasets.py [--data-dir PATH] create NAME --experiment EXP [--description TEXT] [--experimenter ID] [--room ROOM]
python scripts/datasets.py [--data-dir PATH] show NAME
python scripts/datasets.py [--data-dir PATH] review NAME [SESSION] [--all]
python scripts/datasets.py [--data-dir PATH] archive NAME
python scripts/datasets.py [--data-dir PATH] unarchive NAME
python scripts/datasets.py [--data-dir PATH] reindex NAME
```

`--data-dir` goes **before** the command word. Without it, the data folder is `data_dir`
from `config.yaml` (not the folder remembered by the console).

### `create`

```console
$ python scripts/datasets.py create OrcoCsChr_gradient --experiment strip/gradient_motion \
      --description "Orco>CsChrimson, gradient vs grating, starved females" --experimenter RU12 --room B214
created /mnt/sda1/FlyCLOPS-data/OrcoCsChr_gradient
```

`--experiment` takes the experiment id (`strip/gradient_motion`) or its legacy name
(`gradient_motion`). A wrong name prints the list of valid ids, ending in
`KeyError: "no experiment 'nonexistent'; available: ['chord/closed_loop_chord_blueback', …]"`.
All experiments are described in the [experiment catalogue](../experiments/index.md).
The run console's **New…** button does the same thing.

### `list`

```console
$ python scripts/datasets.py list
OrcoCsChr_gradient               strip/gradient_motion                           2 runs     1 included    0 rejected  1 awaiting review  | Orco>CsChrimson: gradient vs grating, starved females
```

Most recently used first. `--all` includes archived datasets (marked `[archived]`). With
no datasets it prints `no datasets in <folder>`.

### `show`

```console
$ python scripts/datasets.py show OrcoCsChr_gradient
OrcoCsChr_gradient: strip/gradient_motion
Orco>CsChrimson: gradient vs grating, starved females
/mnt/sda1/FlyCLOPS-data/OrcoCsChr_gradient
groups: OrcoCsChr

  20261130_RU12_bh_ol_r01_fcz1_0m_4f   strip/gradient_motion   OrcoCsChr   female completed included  [burn_in gradient grating]
  20261130_RU12_bh_ol_r02_fcz1_0m_4f   strip/gradient_motion   OrcoCsChr   female stopped   awaiting_review

cells (experiment x group x sex):
  strip/gradient_motion                              OrcoCsChr            female awaiting_review 1, included 1
```

(The columns are spaced wider in the real output.) Each run line shows: run tag,
experiment, group, sex, run status, **review state**, and the segment order in brackets. A
rejected run also shows `(category: reason)`. The review states are:

| State | Meaning | Counts for counterbalancing |
|---|---|---|
| `included` | completed and included | **yes** |
| `rejected` | rejected in review | no |
| `incomplete` | included, but the run did not complete | no |
| `awaiting_review` | no decision yet | no |

The **cells** block counts the runs per balancing cell. Use it to see how far each group ×
sex has got, e.g. towards the planned number of included runs.

### `review`

See [Reviewing a run → Reviewing later](review.md#reviewing-later-scriptsdatasetspy-review).

### `archive` / `unarchive`

```console
$ python scripts/datasets.py archive OrcoCsChr_gradient
OrcoCsChr_gradient: archived
$ python scripts/datasets.py unarchive OrcoCsChr_gradient
OrcoCsChr_gradient: active
```

Archiving only hides a finished dataset from the console's list (unless **archived** is
ticked there) and from `list` (unless `--all`). **Nothing is deleted or moved.**

### `reindex`

```console
$ python scripts/datasets.py reindex OrcoCsChr_gradient
/mnt/sda1/FlyCLOPS-data/OrcoCsChr_gradient/runs.csv
```

It rebuilds `runs.csv` from the sessions' `metadata.json`. You rarely need it; the console
does it after every run and review.

---

## Counterbalancing

Experiments with several conditions (e.g. blank, gradient, grating) choose their order
at the start of each run, so that every order is used about equally often. The order is
balanced **per cell**:

> **cell = dataset × group × sex** (the experiment is the dataset's)

For example, `OrcoCsChr × female` and `OrcoCsChr [ATR] × female` in `OrcoCsChr_gradient`
are balanced separately. A **new dataset starts with no history**, even if the same
experiment was run in another dataset.

Only runs that **completed and were included in review** count. Rejected, unreviewed and
incomplete runs don't. That is why reviewing promptly matters
([details](review.md#how-review-affects-counterbalancing)).

The Setup page shows the cell and its count: `OrcoCsChr × female: 5 included runs ·
segment order counterbalanced`. The order chosen for a run is in its `metadata.json`
(`balance.order`), in `runs.csv` (`order`), in the console's timeline and on the
Review page (`order: burn_in → gradient → grating`).

!!! note "Legacy order files"
    The old `data/order_history/` CSVs from FlyProjection are **no longer read** (they were moved to
    `/mnt/sda1/FlyCLOPS-data/_attic/order_history/` on 2026-11-30).

??? tech "Under the hood: counterbalancing"
    `schema.balance_cell(pre, experiment)` = `{"experiment", "genotype": group_label(pre), "sex"}`.
    At `prepare_run`, `Dataset.order_history(cell)` returns the `balance.order.order` of
    every run in the dataset with `counts_for_balancing(meta)` (status `completed` and
    decision `include`) and the same cell. It is passed to the experiment as
    `ExperimentContext.order_history`. The experiment calls
    `ctx.balanced_order(conditions, scheme)` (permutations or Williams orders,
    `experiments/ordering.py`), which picks the least-used order with a random
    tie-break. The choice is logged as a `segment_order` event and written to
    `experiment_setup.json` and `metadata.json: balance.order`. See
    [Counterbalancing](../technical/datasets.md#counterbalancing).

---

## Test runs: `_unassigned/` { #test-runs-data_unassigned }

Runs that are only for testing never go into a dataset and have no forms or review:

- synthetic camera (`--camera synthetic`) or replayed video (`--replay FILE`) without `--console`;
- `--headless` or `--fit-duration N` (schedule squeezed into N seconds, for hardware checks);
- `--no-metadata`.

They are saved to `<data folder>/_unassigned/<YYYYMMDD_HHMMSS>_<experiment>[_<name>]/`
(`/mnt/sda1/FlyCLOPS-data/_unassigned/` on the rig; the 15 older test runs from the repository's
`data/_unassigned/` were moved there on 2026-11-30),
e.g. `_unassigned/20261130_114809_strip-gradient_motion/`. Only for these runs you can set
`--n-targets N` (number of flies) and `--name TEXT` (folder suffix). With a dataset, the
flies come from the form; using those flags there is an error:
`error: --n-targets / --name are for test runs; in a dataset the flies come from the metadata`.

!!! info "Old test runs are trimmed automatically"
    A test run's `data.h5`, videos and calibration copy are only useful for a while. At the start of
    every run, test runs **older than 14 days** (`unassigned_keep_days` in `config.yaml`; 0 = never)
    lose those files; `summary.json` (latency, drops), `session.json` (config, code version),
    `logs/`, the experiment snapshot and result files are kept, plus a `PRUNED.json` listing what
    was removed. **Runs given `--name` are kept whole** (use a name for a deliberate A/B or
    hardware test you may want to look at again). Runs still running or without a summary, and all
    dataset runs, are never touched. By hand:

    ```bash
    python scripts/datasets.py prune-unassigned --dry-run      # what would go
    python scripts/datasets.py prune-unassigned [--days N]
    ```

```bash
python scripts/run_experiment.py strip/gradient_motion --camera synthetic --headless --duration 30 --n-targets 3 --name practice
```

!!! warning
    With `--console`, even a synthetic-camera rehearsal **is recorded into the dataset you
    choose** (the orange banner says so). Rehearse in a practice dataset or a practice data
    folder.

Test runs do not count for anything and can be deleted when no longer needed (ask first).

---

## Backup: `scripts/backup_data.py`

Every night at 02:30 the rig copies finished runs and the calibration store to
`/mnt/hermes/FlyCLOPS-Zero/` (`data/<dataset>/…` and `calibrations/…`). The copy is one way:
nothing on the rig is changed, nothing in the backup is ever deleted, and the backed-up files are
read-only. It waits while a run is in progress, and a run still being recorded is picked up the
next night.

```bash
python scripts/backup_data.py status                      # is it on, when did it last succeed, what is left out
python scripts/backup_data.py now                         # back up now (e.g. before a long weekend)
python scripts/backup_data.py now --dataset OrcoCsChr_gradient   # just one dataset
python scripts/backup_data.py now --dry-run               # list what would be copied
python scripts/backup_data.py exclude NAME                # never back up this dataset (e.g. a practice dataset)
python scripts/backup_data.py include NAME                # back up again
python scripts/backup_data.py now --include-unassigned    # test runs too (normally not backed up)
```

Lab-wide options are in `config.yaml` under `backup:`: destination, time, whether calibrations,
archived datasets and test runs are included, and a bandwidth limit. After changing `time`, run
`python scripts/backup_data.py install` again.

---

## Runs without the console: `--metadata pre.json`

For scripted or remote runs, the pre-run details can come from a JSON file instead of the
form:

```bash
python scripts/run_experiment.py --metadata pre.json [--dataset NAME] [--add-group]
```

The file needs only the fields that are not prefilled. Everything else is filled in the
same way as the console's form (date, time, run number, rig, arena, last run's batch…).
Example, based on `tests/test_datasets.py`:

```json title="pre.json"
{"dataset": "OrcoCsChr_gradient", "experimenter": "RU12", "sex": "female", "num_females": 4,
 "genotype_female": "OrcoCsChr", "dob_female": "20261126", "starvation_h": 24,
 "temperature": 23.5, "humidity": 48}
```

Field names are those of `metadata.json: pre`: `sex` (`male`/`female`/`mixed`),
`num_males`, `num_females`, `genotype_<sex>`, `manipulation_<sex>`, `dob_<sex>` (YYYYMMDD,
**not** age), `starvation_h`, `experimenter`, `temperature`, `humidity`, `notes`, and
`females_differ` for mixed runs. `date`, `time`, `run_number`, `rig_id`, `loop`, `run_tag`
and `experiment` in the file are ignored. `--dataset` overrides the file's `dataset`.

If the group is new to the dataset, the run refuses to start:

```text
group 'OrcoCsChr' (genotype x manipulation) is not part of dataset OrcoCsChr_gradient (groups: none yet); add --add-group to add it, or use another dataset
```

Add `--add-group` (alias `--add-genotype`) to confirm it:

```text
added group OrcoCsChr to dataset OrcoCsChr_gradient
FlyCLOPS-Zero | dataset OrcoCsChr_gradient | strip/gradient_motion | session …/OrcoCsChr_gradient/OrcoCsChr/20261130_RU12_bh_ol_r01_fcz1_0m_4f
flies: 0 m / 4 f, group OrcoCsChr | balancing cell has 0 earlier runs
…
run completed (schedule_complete)
```

Missing or wrong fields stop it with `metadata file: …` and the same messages as the
console's problem list (e.g. `starvation (h) is required: 0 if fed`). Naming an
experiment that is not the dataset's stops it with
`dataset X is for Y; use another dataset for Z`. The run is
[reviewed automatically](review.md#automatic-review-metadata-runs). ++ctrl+c++ once stops
it and finalises the data; pressing it a second time forces an exit.

??? tech "Under the hood: `--metadata`"
    `scripts/run_experiment.py: pre_from_file` calls `autofill.suggest_pre`, overlays the
    file (minus the system keys), `schema.normalise_pre`, `validate_pre`, then checks the
    group. It then runs `prepare_run` → `run_cli` (terminal supervision loop) →
    `finish()` → `auto_review()` → `postprocess()`. The data folder is `--data-dir` or
    `config.yaml: data_dir`; the console's QSettings folder is ignored. See
    [`--metadata pre.json`](../technical/datasets.md).

---

## See also

- [Run console (GUI)](run-console.md)
- [Reviewing a run](review.md)
- [Your data files](data-outputs.md)
- [Experiment catalogue](../experiments/index.md)
- Technical: [Datasets & metadata internals](../technical/datasets.md)
- Reference: [Command line](../reference/cli.md), [Data files & tables](../reference/data-files.md)
- Source: `src/flyclopszero/datasets/store.py`, `src/flyclopszero/datasets/schema.py`, `scripts/datasets.py`
