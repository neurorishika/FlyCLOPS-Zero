# Reviewing a run <span class="lvl lvl-user">TECHNICIAN</span>

Every run in a dataset is **reviewed** once: someone checks what was recorded, corrects
mistakes in the fly details, and decides whether the run is **included** in the data or
**rejected**. The decision is saved in the run's `metadata.json` and in the dataset's
`runs.csv`.

!!! user "In plain words"
    After each run, the console shows how the run went and the fly details you typed. Read
    them, fix anything wrong, tick the box that says you checked, and choose **Include**
    (good data) or **Reject** (bad data, with a reason).

Only included, completed runs count when the software chooses the condition order for later
runs. So an honest review keeps the design balanced.

There are three ways a run gets reviewed:

| How | When |
|---|---|
| **In the run console**, right after the run | The normal way. See [below](#reviewing-in-the-run-console). |
| **Later**, with `python scripts/datasets.py review NAME` | You pressed **Review later**, or need to change a decision. See [Reviewing later](#reviewing-later-scriptsdatasetspy-review). |
| **Automatically** | Runs started with `--metadata pre.json` (no window). See [Automatic review](#automatic-review-metadata-runs). |

---

## Reviewing in the run console

The Review page opens by itself once a run's data have been finalised.

<figure markdown="span">
  [![Review page right after a completed run](../assets/screenshots/console_real/3_review.png){ loading=lazy width="900" }](../assets/screenshots/console_real/3_review.png)
  <figcaption>Review right after a completed run (real recording of 3 OrcoCsChr females, replayed). “Save review” stays grey and the red hint “tick 'metadata checked'” is shown until “Metadata above checked” is ticked. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Review page after a failed run](../assets/screenshots/console_real/3_review_failed.png){ loading=lazy width="900" }](../assets/screenshots/console_real/3_review_failed.png)
  <figcaption>What a <b>failed</b> run looks like: red <i>failed</i>, the reason names the stage and its log (<code>stage logger exited unexpectedly (code 1); see logs/logger.log</code>), no live view, and the console has already chosen <b>Reject → run did not complete</b> with the reason filled in. Tick “Metadata above checked” and save; then see <a href="../troubleshooting/">Troubleshooting</a>. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Review page with callouts](../assets/screenshots/console/review_annotated.png){ loading=lazy width="900" }](../assets/screenshots/console/review_annotated.png)
  <figcaption>Review of a stopped run, rejected as “fly died or injured”. Callouts ①–⑬ are explained below. <i>Click the image to enlarge.</i></figcaption>
</figure>

### ① Outcome

The run's status in big letters, then the run tag:

| Status (colour) | Meaning |
|---|---|
| `completed` (green) | The whole schedule ran. |
| `truncated` (orange) | Cut short by a time cap. |
| `stopped` (orange) | Stopped by the operator (or ended early without an error). |
| `failed` (red) | A stage failed, the flies were never all detected (`init_timeout`), or the experiment code raised an error. |

??? tech "Under the hood"
    `RunSession.record_outcome()` (`run/session.py`) maps the experiment's `experiment_result.json:
    reason` to the status: `failed` for a non-zero exit code, `error` or `init_timeout`; `completed` for
    `schedule_complete`; `truncated` for `max_duration`; `stopped` otherwise, and also for a completed run
    the operator interrupted. It is stored in `metadata.json: run.status`.

### ② Facts

One line of facts from the run's summary, separated by `·`:

| Fact | Example | Good value |
|---|---|---|
| `reason:` | `schedule_complete`, `stopped (operator stop)`, `init_timeout; …`, `stopped; stage tracker exited unexpectedly (code 1); see logs/tracker.log` | `schedule_complete` |
| `ran … of …` | `ran 21:00 of 21:00` | the two times equal |
| `tracking frames skipped:` | `0` | 0 or a small number (well under 1 % of frames) |
| `camera video frames lost:` | `0` | **0** |
| `missed vblanks:` | `1` | 0–1 per minute of run is normal |
| `order:` | `burn_in → gradient → grating` | the counterbalanced order that was shown |

`tracking frames skipped` counts camera frames the tracker skipped to keep up (it always
works on the newest frame). `camera video frames lost` counts frames missing from
`camera.mp4`. `missed vblanks` counts projector frames that came late. Large numbers mean
the PC was overloaded. Note them and tell the maintainer, even if you include the run.

??? tech "Under the hood"
    `reason` and `ran … of …` come from `metadata.json: run` (`reason`, `duration_s`, `schedule_s`). The
    three counters are `run.summary` keys copied from `summary.json`: `tracker_skipped`,
    `camera_video_missing_ids` and `missed_vblanks`; `order` is `balance.order.order`
    (`Console` in `run/console.py`, shown by `ReviewPanel.load` in `datasets/form.py`). How each number
    is computed: [Your data files → `summary.json`](data-outputs.md#checking-a-run-with-summaryjson).

### ③–⑤ The run's details, for checking

These are the same Flies, Run and Details fields as on the Setup page, filled with what was
recorded. Read them. **Correct anything that was wrong**, for example:

- a fly count (one fly escaped before the start, you loaded 3 not 4);
- the age or starvation hours;
- temperature or humidity read wrongly;
- a note (`fly 3 stuck to the lid at 6 min`).

Every change is stored in `metadata.json` under `post.corrections`, as
`field: [old value, new value]`. The original is never silently overwritten.

!!! warning "Genotype and manipulation are locked"
    The run is filed under its group (genotype × manipulation), in a folder named after it.
    If you change **Genotype** or **Manipulation** here, the page refuses to save:

    *genotype / manipulation cannot change in review (the run is filed under its group): reject the run instead*

    ![Locked genotype in review](../assets/screenshots/console/review_genotype_locked.png){ loading=lazy width="700" }

    If you ran the wrong flies, put the genotype back, **Reject** the run with category
    `wrong genotype or fly batch`, and run the right flies again.

### ⑥–⑬ Decision

**⑥ Metadata above checked (corrected where needed).** Tick it after you have read every
field. Saving is impossible without it (`tick 'metadata checked'`).

**⑦ Include / Reject.** The console preselects **Include** for a `completed` run and
**Reject** for every other status. For non-completed runs it also prefills category
`run did not complete` and a reason like `run stopped (stopped (operator stop))`.

**⑧ Category** (only with Reject). Pick the main reason:

| Category | Use it when |
|---|---|
| `run did not complete` | The run was stopped, truncated or failed. |
| `fly died or injured` | A fly died, was injured, or was stuck (lid, wall, condensation). |
| `wrong number of flies` | The arena had more or fewer flies than recorded, or a male in a female run. |
| `tracking problem` | Flies were lost or swapped for long periods; flies detected was often below N. |
| `stimulus / projector problem` | The stimulus was wrong, misplaced, flickering or missing; arena check warning. |
| `wrong genotype or fly batch` | The flies were not the ones recorded. |
| `protocol deviation` | Something in the procedure was not as planned (wrong starvation, wrong filter, light left on). |
| `other` | Anything else. Explain in the reason. |

**⑨ Reason** (needed to reject). One sentence a colleague will understand in a year:
`fly 3 stuck in the lid condensation after 6 min; stopped`. Saving a rejection without a
reason is refused (`give a reason for rejecting`).

**⑩ post-run notes** (optional). Anything worth knowing that is not a reason, e.g.
`lid wiped before next run`.

**⑪ reviewed by.** The reviewer's RU ID, prefilled with the experimenter. Required
(`reviewed by?`).

**⑫ Review later.** Leaves the run **awaiting review**, with no decision saved. The console
goes on to the next run. The dataset summary then shows `1 awaiting review` in orange until
someone reviews it.

**⑬ Save review** (green). Enabled only when the problem line under the decision row is
empty. If you typed a new value (e.g. a new room), a **New values** dialog asks you to
confirm it first. The log then shows `review saved: include` (or `reject`).

??? tech "Under the hood"
    `ReviewPanel` in `src/flyclopszero/datasets/form.py`. `load()` restores an earlier review if there
    is one; otherwise it preselects include for `completed`, else reject with `run did not complete` and
    reason `run <status> (<reason>)`. The reviewer is prefilled with the earlier reviewer unless that
    was empty or `auto`, then with the experimenter. `problems_list()` blocks Save on: `validate_pre`
    errors, a changed `group_label` (genotype / manipulation), the tick missing, a rejection without a
    reason, no reviewer. The categories are `REJECTION_CATEGORIES` in `datasets/schema.py`.
    **Review later** emits `later`: no `post` is written, and the console goes on with
    `Console.after_review(None)` (index rebuild, post-processing).

---

## Decision rules: include or reject?

!!! info "Recommended rules"
    These rules are the **recommended** guidance for this rig, not something the software enforces. The software
    only pre-selects *Reject → run did not complete* for runs that did not complete. Until the lab writes its own
    policy, follow these so every technician decides the same way.

Use these rules so every technician decides the same way. When in doubt, **reject with a
clear reason**: a rejected run's data are kept on disk, and the decision can be changed later.

**Include** a run when **all** of these hold:

- [x] status `completed`, `ran 21:00 of 21:00` (the full schedule);
- [x] the right flies (genotype, manipulation, sex, count, age, starvation) are recorded,
      after your corrections;
- [x] all flies were alive and moving normally at the end;
- [x] flies detected was N / N for nearly the whole run;
- [x] `camera video frames lost: 0`;
- [x] no stimulus or arena problem was seen (no `WARNING arena centre off`);
- [x] the procedure was followed (filters, lights, starvation, handling).

**Reject** when any of them fails. Choose the category from the table above.

| Situation | Decision | Category |
|---|---|---|
| You pressed **Stop run** for any reason | Reject | `run did not complete` (or the real cause, e.g. `fly died or injured`) |
| Run `failed` with `init_timeout` | Reject | `run did not complete` |
| A fly died during the run | Reject | `fly died or injured` |
| 4 flies recorded, 3 in the arena | Correct the count if the dataset's plan accepts 3 flies; otherwise reject. The run tag (`…_0m_4f`) keeps the original count either way. | `wrong number of flies` |
| Wrong genotype loaded | Reject | `wrong genotype or fly batch` |
| Temperature typed as 32 instead of 23 | **Correct the field**, then include | — |
| Age off by one day | **Correct the field**, then include | — |
| Starved 6 h instead of the planned 24 h | Correct the field; reject if the dataset requires 24 h | `protocol deviation` |
| A few `missed vblanks`, everything else fine | Include | — |
| Hundreds of tracking frames skipped, or flies lost for minutes | Reject | `tracking problem` |

!!! note "Including a run that did not complete"
    The console lets you choose **Include** for a stopped or truncated run. Such a run is
    stored as state **incomplete**. It is kept in `runs.csv` but **does not count** for
    counterbalancing. Do this only if the dataset's plan says partial runs are usable.

??? tech "Under the hood: where to check each rule"
    - Completion: `metadata.json: run.status`, `run.duration_s` and `run.schedule_s` (the `ran … of …` line).
    - Frames: `run.summary.camera_video_missing_ids` and `tracker_skipped`, copied from `summary.json`.
    - Flies detected: `data.h5` tables `tracker_frames` (`n_detected`, `initialized` per tracked frame) and
      `tracking` (`detected`, `frames_missing` per fly).
    - Arena: the `tracker:arena_check` event (`center_offset_mm`, `radius_diff_mm`); the tracker warns above 1 mm.
    - Corrections: `ReviewPanel.collect()` stores each changed field as `post.corrections[field] = [old, new]`,
      merged over reviews; `run_tag` is kept and genotype / manipulation cannot change (reject instead).
    - Changing a decision later: `scripts/datasets.py review NAME <run tag>` (or `--all`) loads the earlier
      `post`, overwrites it on Save and rebuilds `runs.csv`.

---

## How review affects counterbalancing

Many experiments (e.g. `strip/gradient_motion`) choose their **segment order** at the start
of each run. They pick the order used least often so far, within the same dataset, group and
sex (the **balancing cell**).

Only runs that **completed and were included** count. So:

- a **rejected** run does not count, and its order will be offered again;
- a run **awaiting review** does not count yet;
- an **incomplete** run (included but not completed) does not count.

The Setup page shows how many included runs the current cell has (e.g.
`OrcoCsChr × female: 5 included runs · segment order counterbalanced`). A run left on
**Review later** is not counted when the next run picks its order. **Review runs before
the next run of the same group** whenever you can.

??? tech "Under the hood: run states and balancing"
    - `datasets/store.py: run_state(meta)`: `rejected` if `post.decision == "reject"`;
      `included` if `decision == "include"` and `run.status == "completed"`; `incomplete` if
      included but not completed; otherwise `awaiting_review`.
    - `counts_for_balancing(meta)`: `run.status == "completed" and post.decision == "include"`.
      `Dataset.order_history(cell)` collects `balance.order.order` from those runs only.
      The cell is `schema.balance_cell(pre, experiment)` = `{experiment, genotype: group_label(pre), sex}`.
    - `prepare_run` reads the history **when the run is prepared**, so the decision on the
      previous run must be saved before pressing Start for it to count.
    - The order choice is `experiments/ordering.py: select_balanced_order` (least-used
      order, random tie-break). It is recorded in `metadata.json: balance.order`, e.g.
      `{"order": ["burn_in", "gradient", "grating"], "scheme": "permutations", "n_candidates": 6, "n_history": 0, "n_history_matching": 0, "min_count": 0, "pool_size": 6}`.
    - See [Counterbalancing](../technical/datasets.md#counterbalancing).

---

## What is saved

A saved review writes the run's `metadata.json`:

```json title="metadata.json (excerpt): a saved review"
"post": {
  "verified": true,
  "decision": "include",
  "rejection_category": "",
  "rejection_reason": "",
  "notes": "",
  "reviewed_by": "RU0",
  "reviewed_at": "2026-11-30T11:45:07",
  "corrections": {}
}
```

A corrected field appears as, e.g., `"corrections": {"temperature": [32.0, 23.0]}`. The
corrected value also replaces the old one in `pre`. After saving, the console rebuilds the
dataset's `runs.csv`, whose columns `decision`, `rejection_category`, `rejection_reason`
and `reviewed_by` show the result.

??? tech "Under the hood: saving"
    `ReviewPanel.collect()` returns `(pre, post)`. `corrections` merges the earlier
    corrections with every key of `pre` whose value changed (except `time` and
    `run_tag`). `form.apply_review(session_dir, pre, post)` writes both into
    `metadata.json` (atomic replace). `Console.save_review` → `after_review` →
    `Dataset.write_index()` rebuilds `runs.csv`. See [Datasets & metadata internals](../technical/datasets.md).

---

## Reviewing later: `scripts/datasets.py review`

Use this for runs left on **Review later**, or to change a decision.

```bash
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
python scripts/datasets.py list                                   # which datasets have runs awaiting review
python scripts/datasets.py review OrcoCsChr_gradient              # every run awaiting review, one window each
python scripts/datasets.py review OrcoCsChr_gradient 20261130_RU12_bh_ol_r02_fcz1_0m_4f   # one run
python scripts/datasets.py review OrcoCsChr_gradient --all        # every run (to change decisions)
```

`list` shows `N awaiting review` next to datasets that have such runs:

```text
OrcoCsChr_gradient               strip/gradient_motion                           2 runs     1 included    0 rejected  1 awaiting review  | Orco>CsChrimson: gradient vs grating, starved females
```

`review` opens one window per run, titled `Review <run_tag>`, with the same panel as in
the console. **Save review** saves and opens the next run. **Review later** (or closing the
window) skips it. At the end the terminal prints `reviewed N/M` and `runs.csv` is rebuilt.

| Output | Meaning |
|---|---|
| `nothing to review` | No run is awaiting review (use `--all` to re-review). |
| `no run <tag> in <dataset>` | The run tag does not match a session folder name in that dataset. |
| `KeyError: "no dataset '…' in …"` | Wrong dataset name or wrong data folder (add `--data-dir PATH` before `review`: `python scripts/datasets.py --data-dir PATH review NAME`). |

!!! note
    Run it on the rig PC (or any PC with a screen and the conda environment). It uses the
    `data_dir` from `config.yaml` unless you give `--data-dir`. It does **not** use the
    folder remembered by the run console.

??? tech "Under the hood"
    `scripts/datasets.py review` picks the runs (`Dataset.awaiting_review()`, all with `--all`, or the one
    whose folder name matches), then `datasets/form.py: review_runs()` opens one `QDialog` with a
    `ReviewPanel` per run. Save calls `apply_review()` (writes `pre` and `post` into `metadata.json`);
    afterwards the script runs `Dataset.write_index()`. It loads the active calibration only for the
    arena size shown in the form.

---

## Automatic review (`--metadata` runs)

A run started without the console:

```bash
python scripts/run_experiment.py --metadata pre.json
```

is reviewed automatically when it ends:

- `completed` → **include**;
- anything else → **reject**, category `run did not complete`, reason `automatic: run <status>`.

The review is marked `"reviewed_by": "auto"` and `"verified": false`: nobody has checked
the details. Re-review such runs with `python scripts/datasets.py review NAME --all` if
they need checking. The console's Review page treats `auto` like no reviewer and prefills
the experimenter instead.

??? tech "Under the hood"
    `run/session.py: RunSession.auto_review()` is called by `run_cli` after `finish()` for
    dataset runs. See [`--metadata` runs](datasets.md#runs-without-the-console-metadata-prejson).

---

## See also

- [Run console (GUI)](run-console.md)
- [Datasets & groups](datasets.md)
- [Your data files](data-outputs.md)
- [Troubleshooting](troubleshooting.md)
- Technical: [Datasets & metadata internals](../technical/datasets.md)
- Reference: [Command line](../reference/cli.md), [Data files & tables](../reference/data-files.md)
- Source: `src/flyclopszero/datasets/form.py` (`ReviewPanel`, `review_runs`),
  `src/flyclopszero/datasets/store.py`, `scripts/datasets.py`
