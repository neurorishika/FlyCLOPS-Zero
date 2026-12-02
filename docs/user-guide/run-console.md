# Run console (GUI) <span class="lvl lvl-user">TECHNICIAN</span>

The **run console** is the one window you use to run experiments. It takes you through
every run in the same order:

1. **Setup**: choose the dataset and describe the flies.
2. **Run**: watch the live view, the clock and the health of the rig.
3. **Review**: check what happened, then include or reject the run.

Then it goes back to Setup for the next run, already filled in from the run you just did.

!!! user "In plain words"
    You do not type commands to run an experiment. Open the console, pick your dataset,
    check the fly details, press **Start run**, watch it, then say whether the run was good.
    The console fills in almost everything for you. It also refuses to start while
    something is missing, and it lists exactly what that is.

!!! safety "Safety"
    - Only one program can use the camera at a time. Close the calibration wizard
      (`scripts/calibrate.py`) and any other experiment before you open the console.
      The launcher checks this for you.
    - Never close the black terminal window that opens with the console while a run is
      going. It is part of the program, and it shows the run log.
    - Treat the live view as a check on the rig, not as your observation of the flies.
      Fly welfare checks (dead, stuck or injured flies) still need your own eyes on the arena.

---

## Starting the console

There are three ways to open it. They all open the same window.

=== "Desktop icon (normal)"

    Double-click **FlyCLOPS Experiments** on the rig PC's desktop (installed by
    `./install_shortcuts.sh`, see [Desktop shortcuts](../getting-started/installation.md#desktop-shortcuts)).
    It opens a terminal titled *FlyCLOPS experiments* and starts the console in it.

=== "Launcher script"

    ```bash
    cd /mnt/sda1/Rishika/FlyCLOPS-Zero
    ./run_experiments.sh                        # the console
    ./run_experiments.sh --dataset OrcoCsChr_gradient   # with a dataset already selected
    ```

    Any extra words are passed on to `scripts/run_experiment.py`.

=== "Python directly"

    ```bash
    cd /mnt/sda1/Rishika/FlyCLOPS-Zero
    ~/mambaforge/envs/flyclops-zero/bin/python scripts/run_experiment.py
    ~/mambaforge/envs/flyclops-zero/bin/python scripts/run_experiment.py --dataset OrcoCsChr_gradient
    ```

When it starts, the terminal prints a line like this:

```text
FlyCLOPS-Zero experiments (2026-11-30 09:05); data: /mnt/sda1/FlyCLOPS-data/<dataset>/<group>/<run>/ (or the console's Data folder)
Keep this terminal open: it shows the run log. Close the console window to finish.
```

**If it refuses to start:**

| Message in the terminal | What it means | What to do |
|---|---|---|
| `The camera is in use (a calibration or experiment is already running):` followed by a process line | Another FlyCLOPS-Zero program has the camera. | Find that window and close it properly (do not kill it). Then start the console again. |
| `Python not found at …` | The `flyclops-zero` conda environment is missing. | Ask the maintainer (see [Installation](../getting-started/installation.md)). |
| `The run console exited with an error (status N).` | The console crashed. | Read the lines above it, then see [Troubleshooting](troubleshooting.md). Press ++enter++ to close the terminal. |
| `config error: …` | Someone put a wrong key in `config.yaml`. | Ask the maintainer. The message names the nearest valid key. |

!!! tip "Rehearsing without the rig"
    ```bash
    python scripts/run_experiment.py strip/gradient_motion --console --camera synthetic --headless
    ```
    This opens the same console with a **simulated camera** and no projector. An orange
    banner across the top reads
    **SYNTHETIC CAMERA: rehearsal; runs are still recorded into the chosen dataset**.
    So use a practice dataset or a practice data folder (`--data-dir /tmp/practice`),
    never a real dataset. See [Your first run (no hardware)](../getting-started/first-run.md).

??? tech "Under the hood: what starts"
    `run_experiments.sh` checks that no `scripts/calibrate.py` or `scripts/run_experiment.py`
    is running with the real camera (`pgrep`). Runs with `--camera synthetic|replay`,
    `--replay`, `--autotest`, `--simulate`, `--smoke` or `--help` are not counted. The script
    sets `DISPLAY=:0` if it is unset and runs `scripts/run_experiment.py "$@"` with
    `$FLYCLOPS_PYTHON` (default `~/mambaforge/envs/flyclops-zero/bin/python`).

    `scripts/run_experiment.py` opens the console (`flyclopszero.run.console.main`)
    unless the command line describes a **test run** (synthetic/replay camera, `--headless`,
    `--fit-duration` or `--no-metadata`, without `--console`) or a `--metadata` run. Before
    the window opens it:

    - loads the rig config;
    - loads the calibration runs will use (`rig.calibration: active`, the calibration store's
      active one; see [Managing calibrations](calibrations.md)). The arena diameter on the form is
      `2 × arena_radius_mm`;
    - builds the experiment catalogue (`experiments/registry.py: discover/describe`);
    - picks the data folder: `--data-dir`, else the folder remembered in QSettings, else
      `data_dir` from `config.yaml` (`/mnt/sda1/FlyCLOPS-data` on this rig; code default `data`).

    All flags are listed in the [command-line reference](../reference/cli.md).

---

## The window

<figure markdown="span">
  [![Run console, setup page, with numbered callouts](../assets/screenshots/console/setup_annotated.png){ loading=lazy width="900" }](../assets/screenshots/console/setup_annotated.png)
  <figcaption>The run console on its Setup page (second run of the day; callouts ①–㉓ are explained in the Setup section below). <i>Click the image to enlarge.</i></figcaption>
</figure>

The window has two halves.

- **Left: the current page.** This is Setup, Run or Review, one at a time. If the page is
  taller than the window, it scrolls.
- **Right: the live view.** It is dark with *Live view starts with the run* until a run
  starts. During a run it shows the camera image as the tracker sees it, plus a small
  copy of the stimulus.

The divider between the halves can be dragged. A **status bar** at the very bottom
repeats the latest message (for example `ready`, or `ready · last session /…/<run_tag>`).

??? tech "Under the hood"
    `Console` (`src/flyclopszero/run/console.py`, a `QMainWindow`): a `QSplitter` with a
    `QStackedWidget` of the three pages (each in a `QScrollArea`) on the left and `LiveView` on the right.
    `LiveView.attach(run)` subscribes to the tracker's `debug` channel (ZMQ, latest message only,
    `core/bus.py: LatestSubscriber`) and reads the stimulus thumbnails from the renderer's shared-memory
    ring (`core/shm.py: LatestReader`); it never slows the pipeline. The page widgets are `SetupPanel`
    and `ReviewPanel` (`datasets/form.py`) and `RunPanel` (`run/console.py`).

---

## Page 1: Setup

The Setup page is where you describe the next run. The numbers below match the callouts
in the picture above.

### Dataset box

**① Dataset list.** Each entry reads `name — experiment`, for example
`OrcoCsChr_gradient — strip/gradient_motion`. The dataset you used most recently is at
the top. A dataset belongs to **one experiment only**: when you pick a dataset you also
pick the experiment. See [Datasets & groups](datasets.md).

- On a new data folder the list reads *No datasets yet: create one with New…*.
- Switching datasets refills the whole form from that dataset's last run.

**② New…** creates a dataset. The dialog asks for:

<figure markdown="span">
  ![New dataset dialog](../assets/screenshots/console/dialog_new_dataset.png){ loading=lazy width="620" }
  <figcaption>The New dataset dialog.</figcaption>
</figure>

| Field | What to enter |
|---|---|
| **Name** | Letters, digits, `_`, `-`, `.`. It must start with a letter or a digit. Example: `OrcoCsChr_gradient_2027`. Other characters cannot be typed. |
| **Experiment** | The experiment for this dataset, with its old legacy name in brackets. Below it is a one-line summary and `open loop · 21:00` (loop type and total duration). **It can never be changed later.** |
| **Description** | The question and the design: what belongs in this dataset. |
| **Experimenter** | Your RU ID. It becomes the dataset's default. |
| **Room** | The room. It becomes the dataset's default. |

Press **OK**. If the name is already taken, a **New dataset** warning tells you
`… already exists`. Pick another name.

**③ archived** shows archived datasets in the list too (marked `[archived]`). Archived
datasets are finished ones, hidden to keep the list short. You can still run into an
archived dataset, but normally you shouldn't.

**④ Dataset summary.** This shows, line by line:

- the experiment, the loop type and the duration, e.g. `strip/gradient_motion · open loop · 21:00`;
- `N runs: a included, b rejected`, and in orange `c awaiting review` if some runs were
  never reviewed. Review them ([Reviewing a run](review.md#reviewing-later-scriptsdatasetspy-review));
- `groups: …`, the genotype × manipulation groups already in the dataset;
- the dataset's description.

If the experiment shows `(missing)` in red, the experiment no longer exists in the code.
Start stays disabled with `this dataset's experiment '…' no longer exists in experiments/`.
Tell the maintainer.

**⑤ Data folder** is the folder that holds all datasets (normally
`/mnt/sda1/FlyCLOPS-data`, `data_dir` in `config.yaml`; outside the code folder since 2026-11-30). The list remembers the last 8 folders used on
this PC. **Change…** opens a folder chooser titled *Data folder (datasets live inside it)*.
If you choose a folder you cannot write to, a warning says `<path> is not a writable folder.`
and nothing changes.

**⑥ Free space** on that disk. It shows `N GB free` in grey (≥ 100 GB), orange (under 100 GB)
or red (under 20 GB), or `not reachable` in red if the disk is missing. A 21-minute run
needs about 2 GB (see [Your data files](data-outputs.md#disk-space)). **Below 20 GB, stop
and free space before you run.**

??? tech "Under the hood"
    `SetupPanel` in `src/flyclopszero/datasets/form.py`. `reload()` re-reads the datasets
    (`DataRoot.datasets()`, most recently active first) and all runs; `_dataset_changed()` refills the
    form with `datasets/autofill.py: suggest_pre()`. **New…** is `NewDatasetDialog` → `DataRoot.create`.
    The summary comes from `Dataset.summary()` and the experiment list (`experiments/registry.py`);
    a dataset whose experiment is not in that list is `(missing)`. **Change…** refuses a folder that is
    not a writable directory (`os.access(path, os.W_OK)`); the console stores the folder and the 8 most
    recent ones in `QSettings` (`data_dir`, `recent_data_dirs`). Free space: `_show_free()`
    (`shutil.disk_usage`).

### The Calibration line

Under the Data folder, the **Calibration** line (added 2026-11-30; it sits between ⑥ and ⑦ and is
not yet in the annotated screenshot above) shows the calibration the next run will use, how old it
is and its last verification (`calibrate.py --verify`):
`<id> · <age> · <last verification>`, e.g. `20261130-115414-ff · today · not verified yet (./calibrate.sh --verify)`.

!!! user "In plain words"
    The calibration is what lets the projector draw in the right place on the arena. This line tells you
    *which* calibration your run will use and whether someone has checked it recently. It never stops
    you from pressing **Start run**.

- **Green**: checked and fine.
- **Orange**: please check it soon.
- **Red**: something is wrong. Ask the maintainer before you trust the stimulus position or brightness.

<figure markdown="span">
  ![Setup page, Dataset box with the Calibration line](../assets/screenshots/console/setup_calibration_line.png){ loading=lazy width="664" }
  <figcaption>The Dataset box of the Setup page on the rig PC. ① <b>Calibration</b> line, orange: the active calibration <code>20261130-115414-ff</code>, stored today,
  has not been verified yet.</figcaption>
</figure>

<figure markdown="span">
  ![Calibration line in its three colours](../assets/screenshots/console/setup_calibration_states.png){ loading=lazy width="642" }
  <figcaption>The three colours: ① orange (stored, not verified yet), ② green (verified, checks passed),
  ③ red (a check failed: the failed checks are named in brackets).</figcaption>
</figure>

<figure markdown="span">
  [![Whole Setup page with the Calibration line](../assets/screenshots/console_real/1_setup.png){ loading=lazy width="900" }](../assets/screenshots/console_real/1_setup.png)
  <figcaption>The whole Setup page (2026-11-30, replay rehearsal: hence the orange banner at the top). The
  <b>Calibration</b> line sits at the bottom of the Dataset box, under <b>Data folder</b>. <i>Click the image to enlarge.</i></figcaption>
</figure>

!!! note "The line shows the store's active calibration"
    The line always names the calibration marked **active** in the store. A command-line run that picks another
    one with `--set rig.calibration=<id or file>` uses that one (it is recorded in the session's `session.json` and
    copied to `calibration.h5`), but the console line still names the active one.

| Colour | Meaning | What to do |
|---|---|---|
| green | the last `--verify` passed, within the last 14 days | nothing |
| orange | never verified, or the last passing verification is older than 14 days, or `rig.calibration` names a file outside the calibration store | run [`--verify`](verify-calibration.md) when convenient (not during someone else's run: it needs the camera and projector); a file outside the store: tell the maintainer |
| red | the last verification failed (the failed checks are named), the calibration is `rejected`, or there is no calibration / no store | see [Verifying a calibration → What to do when it fails](verify-calibration.md#what-to-do-when-it-fails); tell the maintainer |

Example texts:

- green: `… · 3 d old · verified 2026-12-01: passed`
- orange:
    - `… · today · not verified yet (./calibrate.sh --verify)`
    - `… · verified 2026-11-02 (28 d ago): due`
    - `file outside the store: legacy_20260204.h5 (no history)`
- red:
    - `… · last verification 2026-11-30: FAILED (uniformity)`
    - `no calibration store at '/mnt/sda1/FlyCLOPS-rig' (rig.state_dir)`

If the console was started with `--set rig.calibration=<id|file>`, the line shows **that** calibration (the
one the runs will use) and, when it is not the active one, appends
` · --set override (<status>, not the active one)`, e.g. `· --set override (superseded, not the active one)`.

The line is **information only**: it never disables **Start**. (Without a calibration store a run
cannot start anyway; Start then fails with the same message.) It is refreshed when the console starts,
when you switch datasets and after every run, so a calibration activated or verified in the meantime
shows up for the next run. Hover over it for a reminder of the commands. On 2026-11-30 it reads orange
`20261130-115414-ff · today · not verified yet`: the 11:36 verification checked the earlier
`20261130-113202-ff`. See [Managing calibrations](calibrations.md).

??? tech "Under the hood"
    `SetupPanel.update_calibration()` (`src/flyclopszero/datasets/form.py`) calls
    `flyclopszero.calibration.store.calibration_status()` from `reload()`. That re-reads `config.yaml`
    through `load_rig_config` (so `rig.calibration` is resolved exactly as a run resolves it), looks the
    entry up in `registry.json` and takes its **last** recorded verification:
    `level = "bad"` if `overall_pass` is false or the entry is `rejected`; `"warn"` if there is no
    verification or it is older than `VERIFY_MAX_AGE_DAYS` (14); else `"good"`. A file outside the store
    (`rig.calibration_id` is `None`) is `"warn"`; `rig.calibration_error` (no store, unknown id) is `"bad"`.
    Colours: `GOOD` / `WARN` / `BAD` of the shared dark theme. Any exception becomes a red
    `unavailable: …` line; it never blocks the form. The result is kept in `SetupPanel.calibration`.
    Details: [Calibration internals → Calibration store](../technical/calibration.md#calibration-store).

### Flies box

**⑦ Sex: Male / Female / Mixed.** Choose the sex of the flies in the arena.

**⑧ Fly count.** For one sex there is one box (`♂ 4` or `♀ 4`). For **Mixed** there are two
boxes, `♂` and `♀`, and a **females differ** tick box:

- **females differ** off: males and females are the same fly batch (same genotype, manipulation and age).
- **females differ** on: extra rows appear (`♀ Genotype`, `♀ Manipulation`, `♀ Age`), and the
  first rows are relabelled `♂ Genotype`, `♂ Manipulation`, `♂ Age`. Use this when, for
  example, OrcoCsChr males are paired with CantonS females.

<figure markdown="span">
  [![Setup with Mixed, females differ and Details open](../assets/screenshots/console/setup_mixed_details.png){ loading=lazy width="900" }](../assets/screenshots/console/setup_mixed_details.png)
  <figcaption>Mixed sexes with <b>females differ</b> ticked, and <b>Details</b> opened (♂ and ♀ columns). <i>Click the image to enlarge.</i></figcaption>
</figure>

A count of 0 flies is allowed (an empty-arena control). On Start you will be asked
*Run with no flies (empty-arena control)?*

**⑨ Fly batch.** This is a list of the fly batches already used in this dataset, newest first.
Picking one fills in genotype, manipulation, age (from the stored date of birth), strain,
housing and food in one go.

<figure markdown="span">
  ![Fly batch list](../assets/screenshots/console/setup_fly_batch_list.png){ loading=lazy width="560" }
  <figcaption>The fly batch list: genotype, DOB, age today, and when the batch was last used.</figcaption>
</figure>

Each entry reads `Genotype [strain, manipulation], DOB YYYYMMDD (N d)   · last <date> <time>`.
The age is worked out **for today**, so yesterday's 3-day-old batch shows as 4 days old
without you changing anything.

- **+ New fly batch…** (last entry) is for flies not used in this dataset before. It
  empties **Genotype**, sets **Manipulation** back to `none` and sets **Age** to `— set —`.
  You must then type the genotype and set the age.
- The fly batch row is hidden on the Review page.

**⑩ Genotype.** Type it or pick it from the list. The list holds values used before, most
recent first. Typing filters the list (any part of the word, upper/lower case ignored).
Use exactly the same spelling every time, e.g. `OrcoCsChr`, not `Orco-CsChr`.

**⑪ Manipulation.** What was done to the flies, e.g. `ATR` (all-trans-retinal food for
optogenetics). Leave it at **`none`** when nothing was done.

!!! note "Genotype × manipulation = the group"
    The **group** of a run is its genotype plus its manipulation, e.g. `OrcoCsChr` or
    `OrcoCsChr [ATR]`. Runs are filed and counterbalanced by group. So a typo makes a new
    group. See [Datasets & groups](datasets.md#groups).

**⑫ Age.** The age in **days**. Use the arrows or type a number (0–400). `— set —` means
not set yet, which blocks Start. Next to it the console shows the date of birth it
works out, e.g. `DOB 2026-11-27`. The date of birth is what is stored.

**⑬ Starvation (h).** Hours without food before the run. **Required.** Type `0` for fed
flies. Any value from 0 to 240 is accepted, with one decimal (e.g. `24` or `2.5`).

??? tech "Under the hood"
    The fields are `MetadataFields` (`datasets/form.py`); they fill the `pre` dict, with one set of
    cohort fields per sex (`genotype_male`, `dob_female`, …). The **Fly batch** list is
    `datasets/autofill.py: cohorts()`: distinct cohorts (`schema.cohort_of`) of this dataset's runs,
    most recently used first. Genotype and manipulation lists are `DataRoot.vocabulary()` (values used in
    the data folder, seeded with `config.yaml: metadata.vocab`). The age is converted to `dob_<sex>`
    (`YYYYMMDD`) when the form is collected. Checks are `schema.validate_pre()`: required genotype and DOB
    per sex present, mixed runs ≥ 1 of each, starvation required and 0–240.

### Run box

**⑭ Experimenter.** Your RU ID (e.g. `RU12`). It is filled in from the dataset's last run.

**⑮ T °C / RH %.** The room temperature and relative humidity from the room sensor.
They are optional but strongly recommended. Accepted ranges: −10 to 60 °C, 0–100 %.

**⑯ Prefill hint.** When T and RH were copied from an earlier run today, a grey line says
where they came from, e.g. *from today's run 2 at 10:05:41: update if changed*. Read the
sensor again and correct the values if they changed. Values are only copied from today's
runs on this rig, never from another day.

**⑰ Notes.** Optional, one line, e.g. `fly 2 slightly smaller`. Its placeholder says
*notes (optional; details go in the lab notebook)*: keep long notes in the notebook.

??? tech "Under the hood"
    Prefill (`datasets/autofill.py: suggest_pre()`): the experimenter from the dataset's last run, else
    the dataset's / lab defaults; temperature and humidity only from **today's** last run on this rig (any
    dataset), recorded as `_env_from` for the hint. Range checks in `schema.validate_pre()`: temperature
    −10 to 60, humidity 0 to 100. Stored as `pre.experimenter`, `pre.temperature`, `pre.humidity`,
    `pre.notes`.

### Details (collapsed)

**⑱ Details** is closed by default. A grey summary line next to it shows what is set, e.g.
`Drosophila melanogaster · no strain · room B214 · 150 mm × 1`. Click **Details** to open it:

| Field | Meaning | Default |
|---|---|---|
| **Species** | Species of the flies | `Drosophila melanogaster` |
| **Strain (blank = none)** | A strain marker, if your lab uses one | blank |
| **Housing** | How flies were kept (e.g. group / single) | blank |
| **Food** | Food type | blank |
| **Room** | Room of the rig | from the dataset / last run |
| **Assay** | Assay type, taken from the experiment (e.g. `strip`, `trail`) | automatic |
| **Arena** | Arena diameter in mm `⌀` × number of arenas | from the calibration (`150.0 mm ⌀ × 1`) |

With **females differ** ticked, Species, Strain, Housing and Food have a ♂ and a ♀ column.
Normally you never change Assay or Arena.

??? tech "Under the hood"
    `suggest_pre()` sets `assay_type` from the experiment's registry entry, `arena` from the calibration
    (2 × `arena_radius_mm`, rounded to 0.1 mm), `num_arenas` and `room` from the dataset / lab defaults
    (`room` from the dataset's last run if set). Species, strain, housing and food are cohort fields
    (`<field>_male`, `<field>_female`); the defaults are `schema.DEFAULTS`, then `config.yaml:
    metadata.defaults`, then `dataset.yaml: defaults`. All end up in `metadata.json: pre` and `runs.csv`.

### Next run box

**⑲ Run tag.** This is the name of the run, also used as its folder name. For example:

```text
20261130_RU12_bh_ol_r03_fcz1_0m_4f
│        │    │  │  │   │    │  └─ 4 females
│        │    │  │  │   │    └──── 0 males
│        │    │  │  │   └───────── rig id (rig.id in config.yaml)
│        │    │  │  └───────────── run number of the day on this rig (r01, r02, …)
│        │    │  └──────────────── loop: co = closed, ol = open, mixed
│        │    └─────────────────── fixed letters "bh"
│        └──────────────────────── experimenter
└───────────────────────────────── date YYYYMMDD
```

The run number counts **all runs on this rig today, in any dataset**. The tag is only
shown when there are no problems.

**⑳ Group line.** It shows one of:

- `OrcoCsChr × female: 1 included runs · segment order counterbalanced`: the group, the
  sex, and how many **included** runs this combination already has in this dataset.
  *Segment order counterbalanced* appears only for experiments that balance their order.
- In orange, `new group for this dataset: OrcoCsChr [ATR] · 0 included runs · …`: this
  group is not in the dataset yet. You will be asked to confirm it on Start.

  ![New group line](../assets/screenshots/console/setup_next_run_new_group.png){ width="560" }

- **Problems**, in red, separated by `·`. While any problem is listed, **Start run is greyed out**.

<figure markdown="span">
  [![Setup with problems listed](../assets/screenshots/console/setup_problems.png){ loading=lazy width="900" }](../assets/screenshots/console/setup_problems.png)
  <figcaption>After choosing “+ New fly batch…”, with the starvation box empty: three problems, Start run disabled. <i>Click the image to enlarge.</i></figcaption>
</figure>

The problems you can see, and how to fix them:

| Problem text | Fix |
|---|---|
| `choose or create a dataset` | Pick a dataset (①) or create one (②). |
| `experimenter is required` | Type your RU ID (⑭). |
| `genotype (male)` / `genotype (female) is required` | Type the genotype (⑩). |
| `date of birth (female) is required (YYYYMMDD)` | Set **Age** (⑫); it is still `— set —`. |
| `date of birth (…) is after the experiment date` | The age is wrong. Set it again. |
| `a mixed run needs at least one male and one female` | With **Mixed**, both counts must be ≥ 1. Otherwise choose Male or Female. |
| `starvation (h) is required: 0 if fed` | Type the hours (⑬); `0` if fed. |
| `starvation 300.0 h outside 0-240` | The value is impossible. Correct it. |
| `temperature 80.0 outside -10-60` / `humidity … outside 0-100` | Correct T / RH (⑮). |
| `previous run: writing legacy export / overlay video…` | Wait. The previous run is still being processed (see [After the review](#after-the-review-post-processing)). It clears by itself. |
| `this dataset's experiment '…' no longer exists in experiments/` | Choose another dataset; tell the maintainer. |

**㉑ Start run** (green) starts the run. It is enabled only when there are no problems.

**㉒ Simulate…** opens the [experiment simulator](simulator.md) for this dataset's
experiment, with as many model flies as the form says. Use it to see what the flies will
be shown and in which order before you use real flies. Simulator windows close
automatically when you press **Start run** (they use CPU the real run needs).

**㉓ Live view** (right half). It stays empty until a run starts.

??? tech "Under the hood"
    `SetupPanel.refresh()` (`datasets/form.py`) runs on every edit: `problems_list()` = no dataset, a
    missing experiment, `schema.validate_pre()` errors, or the post-processing `blocked` text; Start is
    enabled only when it is empty. The tag is `pre.run_tag` (`schema.run_tag`), the group line
    `Dataset.cell_counts(schema.balance_cell(pre, experiment))`, with *segment order counterbalanced*
    when the registry flag `balanced` is set (the experiment's module calls `balanced_order(`;
    `experiments/registry.py`). **Simulate…** emits the form's fly count and the
    cell's order history to the console, which opens the simulator.

### What happens when you press Start run

The console checks a few things, one dialog at a time:

1. **New group?** If the group (genotype × manipulation) is not yet in this dataset, it asks:

    ![New group dialog](../assets/screenshots/console/dialog_new_group.png){ loading=lazy width="470" }

    *The “New group for this dataset” dialog.*

    The dialog lists the dataset's groups and any **similar** names (to catch typos). If the
    genotype has never been used in any dataset, it also says
    *Genotype never used in any dataset: …*.

    - **Add group to dataset**: this group really belongs in this dataset (e.g. the
      `[ATR]` animals of an ATR / no-ATR comparison). The group is saved and the run goes on.
    - **Choose another dataset**: the run does not start. The dataset list opens so you
      can pick the right dataset.
    - **Cancel**: nothing happens. Use this to fix a typo.

    !!! warning "Read the similar names"
        `Similar groups: OrcoCsChr` when you typed `OrcoCschr` means you made a typo.
        Press **Cancel** and fix the genotype.

2. **No flies?** With a fly count of 0, it asks *Run with no flies (empty-arena control)?*
3. **New values?** If you typed an experimenter, room, species, strain, housing or food
   never used before, it asks you to confirm:

    ![New values dialog](../assets/screenshots/console/dialog_new_values.png){ loading=lazy width="340" }

    *New values, with similar existing values shown.*

    Press **Yes** only if the new value is really new. Press **No** to go back and pick the
    existing spelling.

4. The console creates the session folder and switches to the **Run** page. If something
   is wrong with the rig set-up (e.g. the camera ROI does not match the calibration), a
   **Cannot start** or **Start failed** box explains it, and you stay on (or go back to)
   Setup. See [Troubleshooting](troubleshooting.md).

??? tech "Under the hood: Setup page"
    - Widgets: `datasets/form.py: SetupPanel`, holding a `MetadataFields` (shared with the
      Review page). Validation is `datasets/schema.py: validate_pre`; the panel drops the
      `dataset`/`experiment` errors and adds its own (`problems_list`). Every edit calls
      `refresh()`, so the problem list is always current. There are no pop-ups for routine checks.
    - **Prefills** come from `datasets/autofill.py: suggest_pre`, most specific first:
        - *system*: date, time, run number (`DataRoot.next_run_number`: max of today's
          runs on this `rig_id` across all datasets + 1), rig id, arena diameter
          (calibration), loop and assay (experiment class);
        - *this dataset's last run* (same experiment): sex, counts, fly batch, starvation.
          With no earlier run, sex is male and the count is the experiment's `n_targets`;
        - *the dataset's last run* (any): experimenter, room;
        - *today's last run on this rig* (any dataset): temperature and humidity (`_env_from`);
        - `dataset.yaml: defaults`, then `config.yaml: metadata.defaults`.

        Details: [Autofill rules](../technical/datasets.md#autofill-rules).
    - **Fly batches** = `autofill.cohorts(runs)`: distinct `schema.cohort_of(pre)`
      (sex, females_differ, species/strain/genotype/manipulation/dob/housing/food per
      sex), most recent first. Age is shown; DOB is stored (`schema.dob_from_age`).
    - **Vocabularies** (`VocabCombo`): `DataRoot.vocabulary(field, seeds)` = values used
      in any run (both sexes), most recent first, seeded by `config.yaml: metadata.vocab`
      and `schema.DEFAULTS`. `assay_type` is seeded from the experiments, so it is never a
      new term. `confirm_terms` asks about every new value except genotype/manipulation;
      those go through `GroupDialog`.
    - **Start**: `_start` → `GroupDialog.ask` (`difflib` close matches, cutoff 0.6) →
      `Dataset.add_group` writes `dataset.yaml` → the empty-arena question →
      `confirm_terms` → `start_requested(pre)`. `Console.start_run` closes simulator
      windows, then calls `run/session.py: prepare_run`. That re-stamps date/time/run
      number, bumps the run number if the folder exists, reads the counterbalancing
      history (`Dataset.order_history(balance_cell)`), copies the experiment source to
      `experiment_source/` and the calibration to `calibration.h5` (SHA-1 checked), writes `metadata.json` (`run.status = "running"`) and updates
      `runs.csv`. Then `RunSession.start()` launches the stages.
    - **Data folder**: QSettings organisation `FlyCLOPS-Zero`, application `run-console`,
      keys `data_dir` and `recent_data_dirs` (≤ 8). On Linux this is normally
      `~/.config/FlyCLOPS-Zero/run-console.conf`. `--data-dir` overrides it. A `--metadata`
      run ignores it and uses `config.yaml: data_dir`.
    - **Calibration line**: `SetupPanel.update_calibration` → `calibration/store.py:
      calibration_status(ref=SetupPanel.calibration_ref)` (`level` good / warn / bad;
      `VERIFY_MAX_AGE_DAYS` = 14). `calibration_ref` is the console's `--set rig.calibration=…` value
      (None: `config.yaml`). Called from
      `reload()`, i.e. on start and after every run; exceptions only colour the line red.

---

## Page 2: Run

As soon as the stages start, the left side shows the Run page and the right side the live view.

<figure markdown="span">
  [![Run page with numbered callouts, real flies](../assets/screenshots/console_real/running_annotated.png){ loading=lazy width="900" }](../assets/screenshots/console_real/running_annotated.png)
  <figcaption>A real run in progress: a real recording of 3 starved female OrcoCsChr flies on the rig (2026-02-12) replayed through <code>trail/closed_loop_trail/blueback</code>, schedule compressed to 60 s. The magenta ring in the stimulus inset ⑫ is the closed-loop trail the experiment drew from a real fly's path. Callouts ①–⑭ are explained below. <i>Click the image to enlarge.</i></figcaption>
</figure>

!!! note "About the numbers in this screenshot"
    This recording was replayed at its original 20 fps on an offscreen display, so the **Camera** row reads 20 fps and the
    **Projector** row shows a slow frame→flip time. On the live rig expect about **108 fps**, **0 upstream gaps** and
    **frame→flip ≈ 16 ms**. Everything else (layout, colours, what each row means) is exactly what you will see.

**① Header.** Dataset · experiment, then the run tag · group · fly counts (`4♂ 0♀`).

**② Clock.** Experiment time / total time, e.g. `0:03 / 0:14` (`21:00` for a full
`strip/gradient_motion` run). **The clock starts only when tracking has found all the flies.**
Before that it reads `0:00 / 21:00`, and:

- **③** says `waiting to start · 0:42 since launch`;
- a line under the timeline shows what the experiment stage is doing:
  `starting stages…`, then `waiting for tracking (3/4 detected, 12s)`.

Once the clock runs, **③** shows the time left, e.g. `0:11 remaining`.

**④ Flies detected.** `4 / 4` means flies found / flies expected. The first number is
**green** when they match and **orange** when they don't.

- Orange while waiting to start: a fly is hidden (at the wall, under the lid edge), or the
  count on the form is wrong.
- Orange for a moment during the run: normal (two flies touching look like one).
- Orange for a long time: a fly may be dead in a corner, stuck, or out of view. Check the arena.

!!! warning "Waiting for flies: the 5-minute limit"
    If tracking has not found all N flies within **5 minutes** of Start, the run ends as
    **failed** with reason `init_timeout`, e.g. *tracking did not initialise in 300 s:
    3 of 4 flies detected*. Check the fly count on the form, and that every fly is
    in the arena and visible.

**⑤ Progress bar.** It fills from left to right over the whole run. During shutdown it turns
into a moving "busy" bar.

**⑥ Segment timeline.** The run's segments (parts) in their actual order, as coloured blocks
sized by duration. Segments with the same name have the same colour. Finished segments are
darker. A **white line** is the cursor at the current time. `0:00` is at the left and the
total at the right. For `strip/gradient_motion` you see three blocks: a short `burn_in`
(blank), `gradient` and `grating`, **in a counterbalanced order** that can differ from
run to run.

**⑦ Segment line.** The current segment and how far into it you are, e.g.
`segment grating · 0:03 / 0:07`.

**⑧ Pipeline.** One row per stage (a separate program inside the rig software). Each row
has a coloured dot, the stage name and a short live status:

| Dot | Meaning |
|---|---|
| 🟢 green (`ok`) | Running and reporting normally. |
| 🔵 blue (`starting`) | Still starting up (first seconds). |
| 🟠 orange (`stalled`) | No sign of life for more than 3 s. If it lasts 10 s the run is stopped as failed. |
| 🔴 red (`exited`) | The stage stopped. During a run this ends the run as failed. |
| ⚪ grey (`done`) | Finished normally (after the run). |

Hover over a dot or a status to see the full text. What each row means and what *good*
looks like:

| Row | Example status | Good | Worry when |
|---|---|---|---|
| **Logger**: writes all data to `data.h5` | `events=12 experiment=4864 render=686 tracker_frames=1226 tracking=4848` (`ok` at first) | numbers keep rising | numbers stop rising; dot not green |
| **Camera**: grabs images | `108.2 fps · 64914 frames · upstream gaps 0` | ≈ 108 fps on the real rig (100 with the synthetic camera); gaps 0 | fps well below 100; gaps rising (lost camera frames) |
| **Tracker**: finds the flies | `4/4 detected · det 4/4 init=True skipped=0` | detected = expected; `skipped` stays small | `WARNING arena centre off by 1.4 mm vs calibration - recalibrate` (see below); `skipped` climbing fast |
| **Experiment**: decides the stimulus | `t=  2.8s \| grating [  2.1/7s] \| total 14s \| flies 4/4` | time advancing | text frozen |
| **Projector**: draws the stimulus | `flip 16.72ms (max 17.3) frame->flip 12.4ms` | `flip` ≈ 16.7 ms (one projector frame at 59.81 Hz); `frame->flip` ≈ 12–20 ms | `max` many times 16.7 ms again and again (missed frames); `frame->flip` far above 30 ms |
| **Camera video**: writes `camera.mp4` | `written 64000 lost 0 backlog 1` | `lost 0`; backlog small | `lost` above 0; backlog growing steadily |
| **Stimulus video**: writes `stimulus.mp4` | `written 35000 lost 0 backlog 0` | same as above | same as above |

The Experiment row updates every second, the other rows about every 5 seconds, so they
lag a little behind the big numbers above them. `frame->flip nanms` in the first seconds of a run (or with a synthetic camera) is normal.

!!! warning "Arena check warning"
    A few seconds into every run the tracker compares the arena edge it sees with the
    calibration. If the arena centre is more than 1 mm off, the Tracker row says
    `WARNING arena centre off by … mm vs calibration - recalibrate`. It stays there only
    until the next Tracker status update (about 5 s), so watch for it at the start; it is
    also written to `logs/tracker.log` and as the `arena_check` event. The run continues,
    but the stimulus may be misplaced. Finish (or stop) the run, then see
    [Focus, live view & arena check](focus-live-view.md) before the next one.

**⑨ Log.** Messages from the console and the supervisor: the session folder path, any `!!`
error lines, and at the end the shutdown messages and summary. It keeps the last 500 lines.

**⑩ Stop run** (red). See [Stopping a run](#stopping-a-run).

**⑪ Live view: camera image.** The camera image as the tracker sees it, refreshed about
10 times per second:

- dark pixels the tracker counts as **fly** are tinted **red**;
- each tracked fly has a **green circle**, a **yellow line** pointing where it is heading,
  and a **cyan number** (its track id: 0, 1, 2…).

A fly with no circle is not being tracked. A circle with no fly under it is a wrong detection.

**⑫ Stimulus inset.** The small picture at the top right, labelled *stimulus*. It shows what
the projector is drawing, in camera coordinates (so it lines up with the camera view). It
appears only when stimulus recording is on (the default).

**⑬ Caption.** `frame 347 · view 8 Hz`: the camera frame number of the image shown and how
often the view refreshes. Other texts: *waiting for the first frames…* (starting),
*run ended: finalising data…*, *run finished*.

**⑭ Status bar.** The last log line.

??? tech "Under the hood: Run page"
    - `run/console.py: RunPanel.update_from(run)` runs every 250 ms from a 100 ms
      `QTimer` (`Console.tick`). It only **reads** what the stages already share:
        - `RunSession.progress()`: shared array `[t, n_detected, started]` plus
          `experiment_setup.json` for the schedule and order;
        - `stage_status()`: one 160-byte status string per stage, set by `ctx.set_status`;
        - `stage_health()`: heartbeats. `stalled` = heartbeat older than 3 s; the
          supervisor's `poll()` fails the run at 10 s (`stage X stopped responding`) or
          when a process dies (`stage X exited unexpectedly (code N); see logs/X.log`).
    - The camera fps on the Camera row is computed by the console from the camera ring's
      write counter (no work for the camera stage). It is not the device-clock fps in `summary.json`.
    - Live view: `LiveView` subscribes to the tracker's `debug` ZMQ channel (JPEG
      every `tracker.debug_every` = 10 frames at `tracker.debug_size` = 1024 px; built
      in ~2 ms). It reads the newest stimulus thumbnail with a `LatestReader` on the
      `stimulus` ring (512² by default, `display.thumb_size`). Neither adds tracker or
      renderer work. See [Tracker stage](../technical/tracker.md) and [Renderer stage](../technical/renderer.md).
    - `experiment.init_timeout_s` (default 300; 0 = wait forever) sets the
      tracking-initialisation limit. The arena check is the `arena_check` event
      ([Events](../reference/events.md)).
    - Healthy real-rig numbers (2026-11-27/28): camera 108.2 fps, 0 upstream gaps; tracking
      5.0 ms p50, 0 skipped; frame → vblank 16.4 ms p50 / 20.8 p95; 0–1 missed vblanks
      per minute. See [Performance & latency](../technical/performance.md).

### Stopping a run

Press **Stop run** only when the run cannot continue: a fly died or escaped, the wrong
flies are in the arena, something is wrong with the rig.

1. Press **Stop run**. A dialog asks: *Stop this run now? The data recorded so far is kept
   and finalised; the run will be marked as stopped.*
2. Press **Yes**. The button changes to **Finalising data…** and greys out. The progress bar
   becomes a busy bar and the log shows `operator stop: finalising data…`.
3. Wait. The stages stop in order, and the videos are flushed to disk. This takes seconds
   to a couple of minutes. **Do not close the terminal or the window.**
4. The Review page opens with status **stopped** and reason `… (operator stop)`.

Nothing recorded is lost: `data.h5`, `camera.mp4` and `stimulus.mp4` are closed properly
and stay readable up to the moment you stopped. The run is not counted for
counterbalancing (only completed and included runs count).

Other ways to stop, with the same safe shutdown:

- **Closing the window** during a run asks *A run is in progress. Stop it and finalise the
  data?* **Yes** stops the run, but the window stays open. Close it again once the review
  is done.
- **++ctrl+c++ in the terminal** stops the run in the same way.
- While data is being finalised or post-processed, closing the window shows **Please wait**
  with what it is doing. The window will not close until that is finished.

??? tech "Under the hood"
    **Stop run** → `Console.stop_run()` → `RunSession.request_stop()` (`run/session.py`): it sets
    `interrupted` and the shared `stop` event; every stage drains and the run ends through the normal
    `finish()` path, so the status becomes `stopped` with `(operator stop)` appended to the reason.
    `Console.closeEvent` offers the same stop during a run and refuses to close while `busy`. In the
    console, ++ctrl+c++ (SIGINT handler in `run/console.py`) also calls `stop_run()`; in a terminal run
    without the console (`scripts/run_experiment.py`) a second ++ctrl+c++ calls `RunSession.kill()`,
    which kills the stages without finalising.

### How a run ends

| Status | Colour on Review | When |
|---|---|---|
| **completed** | green | The whole schedule ran (reason `schedule_complete`). |
| **truncated** | orange | It hit a time cap (`experiment.max_duration_s` or `--duration`; reason `max_duration`). |
| **stopped** | orange | You stopped it (reason `… (operator stop)`), or it ended for another reason without an error. |
| **failed** | red | A stage crashed or stopped responding, tracking never found all flies (`init_timeout`), or the experiment code raised an `error`. The reason names the stage and its log file. |

??? tech "Under the hood: finishing"
    `Console.finish_run` runs `RunSession.finish()` in a worker thread (`run_in_thread`), so
    the window stays responsive. `finish()`:

    1. sets `stop`;
    2. joins the stages in `STAGE_ORDER`: camera, experiment, tracker, renderer,
       recorder_stimulus, recorder_camera. Recorders get up to 120/300 s while their
       heartbeat is alive; a stage silent for 15 s (`SHUTDOWN_STALL_S`) is terminated,
       then killed;
    3. stops the logger last;
    4. switches the hardware off (IR backlight, LED panel);
    5. writes `summary.json` (`analysis/summary.py`);
    6. `record_outcome()` maps `experiment_result.json: reason` + exit codes to
       `run.status` and writes `metadata.json: run` and `balance.order`, then rebuilds `runs.csv`.

    See [Supervisor & shutdown](../technical/supervisor.md).

---

## Page 3: Review

When the data are finalised, the Review page opens. Here you check what happened and decide
whether the run is good data. The full guide, with decision rules, is
[Reviewing a run](review.md). In short:

<figure markdown="span">
  [![Review of a real completed run](../assets/screenshots/console_real/review_annotated.png){ loading=lazy width="900" }](../assets/screenshots/console_real/review_annotated.png)
  <figcaption>Review of the completed real-footage run above: the live view keeps the last frame and stimulus, “Metadata above checked” ⑥ is ticked, <b>Include</b> ⑦ is selected and <b>Save review</b> ⑬ has turned green. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Review page with callouts](../assets/screenshots/console/review_annotated.png){ loading=lazy width="900" }](../assets/screenshots/console/review_annotated.png)
  <figcaption>Review of a stopped run, being rejected with a category and reason. <i>Click the image to enlarge.</i></figcaption>
</figure>

1. **① Outcome**: the status in big letters (green *completed*, orange *stopped* or *truncated*,
   red *failed*) and the run tag.
2. **② Facts**: `reason: … · ran 6:42 of 21:00 · tracking frames skipped: 3 · camera video
   frames lost: 0 · missed vblanks: 1 · order: burn_in → gradient → grating`.
3. **③–⑤ The same fields as on Setup**, filled with what was recorded. Correct anything
   that was wrong (e.g. a fly count, the temperature). **Every correction is recorded**
   with the old and new value. **Genotype and manipulation cannot be changed**: if they were
   wrong, reject the run.
4. **⑥ Metadata above checked (corrected where needed)**: tick it once you have read the fields.
5. **⑦ Include / Reject**: *Include* is preselected for completed runs, *Reject* for all others.
6. **⑧ Category** and **⑨ reason** (needed to reject).
7. **⑩ post-run notes** (optional) and **⑪ reviewed by** (your RU ID).
8. **⑬ Save review**, or **⑫ Review later** to leave the run *awaiting review*.

??? tech "Under the hood"
    After `finish()`, `Console` loads `metadata.json`, builds the facts from `run.summary` and
    `balance.order`, and shows `ReviewPanel` (`datasets/form.py`). **Save review** →
    `Console.save_review()` → `form.apply_review()` (writes `pre` and `post` to `metadata.json`), then
    `after_review()`. A test run (no dataset) skips the page. Details:
    [Reviewing a run](review.md#what-is-saved).

---

## After the review: post-processing

After **Save review** or **Review later**, the console goes straight back to the Setup page,
already filled in for the next run. Two slow jobs then run in the background for the run
you just finished:

1. **Legacy export**: writes `data_legacy.h5`, the old FlyProjection layout read by
   `observer.ipynb`.
2. **Overlay video**: writes `overlay_x20.mp4`, the camera image with the stimulus blended in,
   at 20× speed (a 21-minute run becomes about a 1-minute video).

While they run:

- the problems line shows `previous run: writing legacy export / overlay video…`;
- **Start run** stays greyed out.

You can prepare the next flies and fill in the form in the meantime. When the jobs finish,
the log shows `legacy-format data: …/data_legacy.h5`, `overlay video: …/overlay_x20.mp4`,
`session locked (N files read-only; metadata.json stays writable)` and `session saved to …`. From then on
the session's files are read-only except `metadata.json` (see
[Locked sessions](data-outputs.md#locked-sessions)). The status bar shows `ready · last session …` and Start becomes
available again.

!!! info "Why the next run has to wait"
    Both jobs read the big `camera.mp4` and use the GPU video encoder and the CPU. Running
    them during an experiment would steal time from tracking and projection, and could
    cause skipped frames and late stimuli. So the console finishes them first. If a job
    fails, the log shows `(legacy export skipped: …)` or `(overlay skipped: …)` with the error. The run's own data
    (`data.h5`, the videos) are not affected, and the job can be redone later (see
    [Your data files](data-outputs.md#the-overlay-video); unlock the session first with
    `python scripts/datasets.py unlock SESSION_DIR`).

??? tech "Under the hood: post-processing"
    `Console.after_review` rebuilds `runs.csv` (`Dataset.write_index`), sets
    `SetupPanel.blocked` (which adds the problem line), reloads the Setup page (new
    prefills, new run number) and runs `RunSession.postprocess()` in a worker thread. It runs
    `analysis/export_legacy.py: export_legacy` if `postprocess.legacy_export` (default
    true), and `analysis/overlay.py: make_overlay` if `postprocess.overlay_speedup` (default
    20; 0 = off) and `camera.mp4` exists, at `postprocess.overlay_size` (1024 px), then
    `datasets.store.lock_session` (every file read-only except `metadata.json`).
    `_postprocessed` clears `blocked`. `Console.busy` also blocks closing the window.

---

## Worked example: 4 starved female OrcoCsChr flies on `strip/gradient_motion`

`strip/gradient_motion` shows three conditions in counterbalanced order: a 60 s blank
(`burn_in`), a 10-minute static red **gradient** strip and a 10-minute outward-moving red
**grating**. That is 21:00 in total. See the [Strip family](../experiments/strip.md).

**Before you start**

- [ ] Rig switched on and checked ([Daily checklist](daily-checklist.md)). The camera filter
      is on **IR** and the projector filter on **red** or none.
- [ ] Four female OrcoCsChr flies, 4 days old, starved 24 h, ready in an aspirator.
- [ ] Room thermometer/hygrometer read (e.g. 23.5 °C, 48 %).

**Steps**

1. **Open the console.** Double-click **FlyCLOPS Experiments** on the desktop and wait for
   the window.
2. **Check the data folder** (⑤). It should be the lab data folder, and the free space (⑥)
   should not be red. Glance at the [Calibration line](#the-calibration-line) below it: orange or
   red means `--verify` is due (it does not block the run).
3. **Choose the dataset.** Pick `OrcoCsChr_gradient — strip/gradient_motion` in the
   dataset list (①). If it does not exist yet (first run of the project):
    1. Click **New…**.
    2. Name: `OrcoCsChr_gradient`. Experiment: `strip/gradient_motion   (gradient_motion)`.
       Description: `Orco>CsChrimson, gradient vs grating, 24 h starved females`.
       Experimenter: your RU ID. Room: your room.
    3. Click **OK**. The dataset summary shows `0 runs` and `groups: none yet`.
4. **Sex and count.** Click **Female**. Set the count box to `♀ 4`.
5. **Fly batch.** If this batch was used before in this dataset, pick it from **Fly batch**
   and check that the age shown is right. Otherwise choose **+ New fly batch…**, then:
    - **Genotype**: `OrcoCsChr` (pick it from the list if it is there);
    - **Manipulation**: leave `none`;
    - **Age**: `4` → the console shows `DOB` four days ago.
6. **Starvation (h)**: `24`.
7. **Experimenter**: your RU ID. **T °C**: `23.5`. **RH %**: `48`. If a grey line says
   *from today's run …*, check the values against the sensor.
8. **Look at the Next run box.** You should see a tag like
   `20261130_RU12_bh_ol_r01_fcz1_0m_4f` (`ol` = open loop, `0m_4f` = 0 males, 4 females), and:
    - `OrcoCsChr × female: N included runs · segment order counterbalanced`, or
    - in orange, `new group for this dataset: OrcoCsChr` on the dataset's first run.

    No red problems. **Start run** is green.

9. *(Optional, first time only)* Click **Simulate…**, press **▶ Play**, choose **Max**, and
   check that you see a blank, a gradient and a grating. Close the simulator window.

10. **Load the flies** into the arena and close it. Make sure all four are inside the
    arena and none is stuck under the lid edge.

    !!! note "Lab procedure: flies go in before Start"
        Always load the flies **before** pressing **Start run**. The experiment clock starts only when tracking sees
        all N flies, and the run fails with `init_timeout` if that hasn't happened within 5 minutes
        (`experiment.init_timeout_s`, default 300 s).

11. Click **Start run**.
    - On the dataset's first OrcoCsChr run: **New group for this dataset** → check the
      name → **Add group to dataset**.
    - If you typed a new experimenter or room: **New values** → **Yes** if it is really new.
12. **Watch the start.** The Run page opens. Within a few seconds the pipeline dots turn
    green. **Flies detected** climbs to **4 / 4** (green) and the clock starts: `0:00 / 21:00`,
    then `0:01 / 21:00`…
13. **During the run** (21 minutes), check about every few minutes:
    - flies detected stays at 4 / 4 most of the time;
    - all pipeline dots green; Camera ≈ 108 fps, gaps 0; video `lost 0`;
    - the stimulus inset shows the current segment (black = blank; a red band = gradient;
      red stripes = grating);
    - no `WARNING arena centre off` on the Tracker row;
    - the flies look healthy in the arena itself.
14. **End.** When the cursor reaches the end of the timeline, the log shows `shutting down...`,
    the stage exit lines and a summary. The button says **Finalising data…**. Wait.
15. **Review.** The Review page shows **completed** in green, and facts like
    `ran 21:00 of 21:00 · tracking frames skipped: 0 · camera video frames lost: 0 ·
    missed vblanks: 1 · order: gradient → burn_in → grating`.
    1. Check the fields. Correct anything wrong (e.g. one fly turned out to be a male:
       reject instead, category `wrong number of flies`).
    2. Tick **Metadata above checked (corrected where needed)**.
    3. Leave **Include** selected. Check **reviewed by** shows your RU ID.
    4. Click **Save review**. The log shows `review saved: include`.
16. **Next run.** The Setup page is back with everything filled in for the same fly batch
    (run number `r02`). While `previous run: writing legacy export / overlay video…` is shown,
    remove the flies, clean the arena, and prepare the next flies. Then start again from step 8.
17. **End of the day.** Close the console window (after the last post-processing has
    finished), then the terminal closes by itself.

??? tech "Under the hood: the example in code"
    - Step 3: **New…** → `DataRoot.create()` writes `OrcoCsChr_gradient/dataset.yaml` with
      `experiment: strip/gradient_motion`, fixed from then on.
    - Step 4: the form's count wins over the experiment's `n_targets` (3 in
      `experiments/strip/gradient_motion/config.yaml`): `prepare_run()` sets `experiment.n_targets` to 4.
    - Step 8: `schema.run_tag()`; `ol` = `LOOP_CODES["open"]`, `r01` from `DataRoot.next_run_number()` (per rig
      and day), `fcz1` = `rig.id`.
    - At start the experiment calls `ctx.balanced_order(["burn_in", "gradient", "grating"], "permutations")`:
      the least-used of the 6 orders in the cell, logged as event `segment_order` and saved in
      `experiment_setup.json` and `metadata.json: balance.order`.
    - Steps 14–16: reason `schedule_complete` → `run.status = "completed"`; **Save review** writes
      `metadata.json: post` and `runs.csv`; then `postprocess()` (legacy export, overlay, lock).

---

## See also

- [Reviewing a run](review.md): decision rules and reviewing later
- [Datasets & groups](datasets.md): what a dataset and a group are; `scripts/datasets.py`
- [Experiment simulator (GUI)](simulator.md)
- [Your data files](data-outputs.md): what a run writes and how to check it
- [Daily checklist](daily-checklist.md) · [Troubleshooting](troubleshooting.md) · [FAQ](faq.md)
- [Focus, live view & arena check](focus-live-view.md) · [Managing calibrations](calibrations.md) · [Verifying a calibration](verify-calibration.md)
- Technical: [Datasets & metadata internals](../technical/datasets.md),
  [Supervisor & shutdown](../technical/supervisor.md), [Architecture](../technical/architecture.md)
- Reference: [Command line](../reference/cli.md), [Configuration keys](../reference/configuration.md)
- Source: `src/flyclopszero/run/console.py`, `src/flyclopszero/datasets/form.py`,
  `src/flyclopszero/datasets/autofill.py`, `src/flyclopszero/run/session.py`
