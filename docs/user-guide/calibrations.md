# Managing calibrations

<span class="lvl lvl-user">TECHNICIAN</span>

!!! user "In plain words"
    Calibrations are part of the **rig**, not of the code, so they are kept outside the code folder, in
    the **calibration store**: `/mnt/sda1/FlyCLOPS-rig/calibrations/`. Every calibration ever saved is
    there. **Exactly one is active**: that is the one every run uses.

- Each calibration has its own folder in the store, with a status.
- The [run console](run-console.md#the-calibration-line) shows the active one on the setup page.
- You look at the store with `scripts/calibrations.py`; you never need to edit `config.yaml` to
  change the calibration.

```bash title="Which calibration is active, and what else is there?"
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
~/mambaforge/envs/flyclops-zero/bin/python scripts/calibrations.py list
```

## The store

```text
/mnt/sda1/FlyCLOPS-rig/calibrations/        (<rig.state_dir>/calibrations/)
├── registry.json                 every calibration: kind, parent, status, notes, verifications
├── 20261130-111311-full/
│   ├── calibration.h5            read-only once stored; never modified
│   ├── wizard.log                the wizard session that made it
│   └── verify/verify_<time>.json the --verify reports run against it
├── 20261130-115414-ff/           a uniformity update of 20261130-111311-full (its parent)
├── …
├── logs/                         all real-rig wizard and stability-test logs
├── _attic/                       set aside by the migration: delete by hand (if still there)
└── .incoming/                    staging while a calibration is being stored (created when needed)
```

- **Ids** are `<YYYYMMDD-HHMMSS>-<kind>`, e.g. `20261130-115414-ff`. Any unique beginning of an id
  works on the command line (`20261130-1154`).
- **Kinds:**

    | Kind | Made by |
    |---|---|
    | `full` | the [calibration wizard](calibration-wizard.md) (or the older `run_calibration.py`) |
    | `edges` | `calibrate.py --edges`: the arena circles re-measured, maps unchanged |
    | `ff` | `calibrate.py --uniformity`: the flat-field (uniformity) re-measured |
    | `converted` | `convert_flatfield.py`: an old power-law flat-field converted |
    | `imported` | a legacy calibration, added with `calibrations.py add` |

- **Entries never change.** An edges or uniformity update, or a conversion, is a **new** entry whose
  `parent` is the calibration it started from; the parent's file stays as it was.
- **Simulated calibrations never enter the store** (they go to `/tmp/flyclops-calibrations-sim/`, or
  to `--out`).

### Statuses

| Status | Meaning |
|---|---|
| `active` | The one runs use. Always exactly one. |
| `candidate` | Stored but not active (saved with *Activate* unticked). Can be activated later. |
| `superseded` | Was active, then another one was activated. Kept: old sessions were recorded with it. |
| `rejected` | Do not use (e.g. wrong arena scale). Kept, but cannot be activated (set it back to `candidate` first). |

!!! warning "Never delete a stored calibration"
    Mark it `rejected` instead. Every run also copies its calibration into its session folder
    (`calibration.h5`), so sessions stay self-contained, but the store is the rig's history.

??? tech "Under the hood"
    `STATUSES` in `src/flyclopszero/calibration/store.py`. `registry.json` has a top-level `active` id and
    one entry per id; it is rewritten atomically (temp file + `os.replace`). `activate()` sets the previous
    active entry to `superseded` and appends `superseded` / `activated` events to both entries' `history`;
    it refuses a `rejected` entry. `set_status()` refuses `active` (use `activate`) and refuses to change
    the active entry; the reason goes into `history`. Stored files are `chmod` read-only (`0444`).

### Which calibration a run uses

`config.yaml` says `rig.calibration: active`, so runs use the store's active calibration.

- The **camera ROI** (offset and size) and the **experiment exposure** are always taken from the
  calibration in use (they were measured with it): from the registry for a stored one, from the file
  itself for a file outside the store.
- The values in `config.yaml` are only a fallback for files that do not record them (e.g. imported
  legacy files).
- For one run with another calibration: `--set rig.calibration=<id|file>` (its ROI and exposure come
  with it); other `--set camera.…` overrides still win.
- Activating a calibration **never edits `config.yaml`**; it takes effect from the next run.

??? tech "Under the hood"
    `apply_to_config()` (`calibration/store.py`) resolves `rig.calibration` (`active`, an id or unique
    prefix, or a path) to an absolute file, sets `rig.calibration_id`, and overwrites `camera.offset_x/y`,
    `camera.width/height` and `camera.exposure_us` from the registry entry (or from the file's own attrs via
    `summarize()` for a file outside the store). If it cannot resolve, it records `rig.calibration_error`
    and the run refuses to start with `calibration: <error>`. For Basler runs the session then checks the
    camera ROI against the file (`Calibration.check_camera_roi`).

## The command line: `scripts/calibrations.py`

```bash
python scripts/calibrations.py list [--all]       # newest first; superseded/rejected only with --all
python scripts/calibrations.py show [ID]          # the registry entry + folder (default: the active one)
python scripts/calibrations.py activate ID        # runs use it from the next run
python scripts/calibrations.py status ID rejected|candidate|superseded [--reason TEXT]
python scripts/calibrations.py note ID "text"     # add a note
python scripts/calibrations.py path [ID]          # print the .h5 path (for scripts)
python scripts/calibrations.py add FILE --kind K [--parent ID] [--notes TEXT] [--activate]
python scripts/calibrations.py migrate [--from calibrations] [--dry-run]   # one-off (done 2026-11-30)
```

```text title="python scripts/calibrations.py list --all (real rig, 2026-11-30, shortened)"
* 20261130-115414-ff           active     2026-11-30T11:54  ff=lut      parent=20261130-111311-full     verified 2026-11-30: PASS
    flat-field, all levels <= 0.54 % CV; blue gradient 1.62 % (> 1.5 %) accepted for now
  20261130-113202-ff           superseded 2026-11-30T11:32  ff=lut      parent=20261130-111311-full     verified 2026-11-30: FAIL
    flat-field after 3 refine rounds: blue 75 % CV 1.21 % (refine kept the last round)
  20261130-111311-full         superseded 2026-11-30T11:13  ff=-        parent=-                        never verified
    real-rig wizard 2026-11-30 (geometry); saved without a flat-field
  …
```

`*` marks the active one. Each row shows status, creation time, flat-field mode (`lut` = response
table, `powerlaw` = old model, `-` = none), parent and the last verification; the notes follow.

Common tasks:

=== "Go back to an earlier calibration"

    ```bash
    python scripts/calibrations.py list --all
    python scripts/calibrations.py activate 20261130-111311
    python scripts/calibrate.py --verify          # then check it against the rig as it is now
    ```

=== "Mark one as bad"

    ```bash
    python scripts/calibrations.py status 20261127-184613-full rejected --reason "arena = coating edge"
    ```

    The active calibration cannot be rejected (or given any other status): activate another one
    first. A rejected one cannot be activated; set it back to `candidate` first if it really is fine.

=== "Store an imported legacy calibration"

    ```bash
    python scripts/compatibility/import_legacy_calibration.py \
        /mnt/sda1/Rishika/FlyProjection/configs/rig_config.json legacy_<date>.h5
    python scripts/calibrations.py add legacy_<date>.h5 --kind imported --notes "legacy rig_config.json" [--activate]
    ```

??? tech "Under the hood: `scripts/calibrations.py`"
    - The script opens the store at `<rig.state_dir>/calibrations` (`store_from_config`). Without
      `rig.state_dir` it exits; without `registry.json` every command except `add` and `migrate` exits with
      `no calibration store at …`.
    - `ID` is an exact id, `active`, or a unique prefix (`CalibrationStore.get`); an ambiguous prefix fails and
      lists the matches.
    - `list` keeps `active` and `candidate` entries (newest first) and prints how many it hid; `--all` shows
      them. The last column is the last item of the entry's `verifications`.
    - `add` **copies** the file and makes the copy read-only. It refuses a simulated file (`simulated` attr), a
      file whose SHA-1 is already stored (`this file is already stored as <id>`) and an unknown `--parent`; if the
      timestamp id is taken it appends a number.
    - `activate`, `status` and `note` only rewrite `registry.json` (atomically); `path` prints
      `<store>/<id>/calibration.h5`. No sub-command deletes a file.

## What the store records

For each calibration the store remembers where it came from (kind, parent, the code version), the camera
settings it was made with, its notes, and every check (`--verify`) run against it. You read it with
`show` when you want to know why a calibration exists or whether it was checked recently.

`show` prints one registry entry, for example:

```json title="python scripts/calibrations.py show 20261130-115414 (shortened)"
{
 "id": "20261130-115414-ff",
 "kind": "ff",
 "parent": "20261130-111311-full",
 "created": "2026-11-30T11:54:14",
 "status": "active",
 "notes": "flat-field, all levels <= 0.54 % CV; blue gradient 1.62 % (> 1.5 %) accepted for now",
 "sha1": "1e624a006ae6e1dcee8d71a13270004e7ce14f90",
 "source_name": "calibration_20261130_111311_ff_20261130_115414.h5",
 "commit": "ddb956a",
 "roi_offset": [260, 8],
 "camera_size": [2048, 2048],
 "experiment_exposure_us": 8090.6,
 "calibration_exposure_us": 16719.6,
 "method": "dense",
 "flatfield": "lut",
 "arena_radius_px": 968.1,
 "coating_radius_px": 937.08,
 "simulated": false,
 "verifications": [{"time": "2026-11-30T14:00:40", "overall_pass": false, "…": "…"},
                   {"time": "2026-11-30T14:42:40", "overall_pass": true, "…": "…"}],
 "history": [{"time": "2026-11-30T13:11:34", "event": "stored", "status": "active"}, {"…": "…"}]
}
```

Each `verifications` item holds the time, the report file, `overall_pass`, the pass/fail of each check
and the uniformity message. All fields: [Data files → Calibration store](../reference/data-files.md#calibration-store).

??? tech "Under the hood: where each field comes from"
    - `CalibrationStore.add()` (`calibration/store.py`) writes `sha1` (of the stored file), `source_name` (the
      original file name), `commit` (`git rev-parse --short HEAD` when it was stored), `created`, `kind`,
      `parent`, `notes` and a `stored` event in `history`.
    - The other fields come from the file's own attributes via `summarize()`: `roi_offset` (`camera_offset_x/y`),
      `camera_size`, both exposures, `method`, `arena_radius_px`, `coating_radius_px`, `simulated`, and
      `flatfield` = `lut` if the file has a `flatfield_gain` dataset, `powerlaw` if it has only `flatfield`.
    - Runs take the camera ROI, size and experiment exposure from these registry fields (`apply_to_config()`).
    - `add_verification()` copies a report into `<id>/verify/` and appends `time` (from the report name
      `verify_<YYYYmmdd>_<HHMMSS>`), `file`, `overall_pass`, `summary` (each check's `pass`) and `uniformity`
      (the first 300 characters of its message). The Calibration line reads only the last one.

## Old paths and the migration

- Until 2026-11-30 calibrations were files in the repository's `calibrations/` folder, and
  `config.yaml` named the active one. On 2026-11-30 `calibrations.py migrate` stored the 12 real files.
  That folder now only holds a README (and is a fallback for a machine without a store).
- **Old file names still resolve:** `--calibration calibrations/legacy_20260204.h5` finds the stored
  `20260204-000000-imported` by its original file name (`source_name`). `--calibration` and `--previous`
  accept a store id or a file.
- **`_attic/`** holds what the migration set aside: simulated calibrations, test leftovers from the old
  `history/`, identical history copies, and simulated logs and reports. Nothing in it is used; look
  through it and delete it by hand (on the rig it is already gone).

| Id | What it is |
|---|---|
| `20261130-115414-ff` | **active** (2026-11-30): uniformity update of `20261130-111311-full` |
| `20261130-111311-full` | the 2026-11-30 wizard run (geometry), parent of the above |
| `20260204-000000-imported` | `legacy_20260204.h5`, imported from the legacy rig; used by the legacy-parity tests |
| `20250909-135711-imported` | the old `calib.h5` (Sep 2025): **rejected**, stale |

??? tech "Under the hood: `calibrations.py migrate` and old names"
    - `cmd_migrate()` (`scripts/calibrations.py`) moved every `.h5` not ending in `_sim.h5` into the store with
      `CalibrationStore.add(…, move=True)`, parents first. `created` came from the file name
      (`calibration_<date>_<time>[_ff|_edge…]`, `legacy_<date>.h5`), else the file's modification time.
    - Kind, status and notes per file are the script's `NOTES` table (unlisted files: `full`, `superseded`);
      an `_ff` / `_edge(s)` file got the base `calibration_<date>_<time>.h5` as parent.
    - A wizard log containing `saved <file>.h5` became that entry's `wizard.log`; real logs went to the store's
      `logs/`, and verification reports into the `verify/` of the entry named in their `calibration` field.
    - `_attic/` got the `*_sim.h5` files, every `history/*.h5`, `logs-sim/`, `verification-sim/` and
      `verification-unmatched/`. `--dry-run` only prints the plan.
    - Old names: `CalibrationStore.resolve()` tries the path as given, then relative to the repository, then
      (for a `*.h5`) the entry whose `source_name` has the same base name (`find_source`).

## If there is no store

A run refuses to start with `calibration: no calibration store at '/mnt/sda1/FlyCLOPS-rig'
(rig.state_dir)`: the disk is not mounted, or `rig.state_dir` is wrong. See
[Troubleshooting](troubleshooting.md).

??? tech "Under the hood"
    - **Module:** `src/flyclopszero/calibration/store.py`. `CalibrationStore(root)` wraps `registry.json`:
      `add()` copies a file in as a new read-only entry (id `<YYYYMMDD-HHMMSS>-<kind>`, sha1, git commit, ROI,
      exposures, flat-field mode), `activate()`, `set_status()`, `note()`, `add_verification()` (a `--verify`
      report into `<id>/verify/`), `resolve()` (`active`, an id or unique prefix, a path, or an old
      `calibrations/<name>.h5` via `source_name`).
    - **Runs:** `apply_to_config()` (called by `load_rig_config` and the run session) resolves `rig.calibration`
      through `store_from_config()` (`<rig.state_dir>/calibrations`) and sets the camera ROI offset and experiment
      exposure from the calibration. The session copies the file to `calibration.h5` in the session folder and
      every stage loads that copy (sha1-checked).
    - **Console line:** `calibration_status()` → the run console's *Calibration* line (green / orange / red;
      verification counts as current for 14 days).
    - **CLI:** `scripts/calibrations.py` (`list`, `show`, `activate`, `status`, `note`, `path`, `add`, `migrate`).
      Details: [Calibration internals → Calibration store](../technical/calibration.md#calibration-store),
      [API](../reference/api/calibration.md), [CLI](../reference/cli.md).

## See also

- [Calibration wizard (GUI)](calibration-wizard.md) · [Verifying a calibration](verify-calibration.md)
- [Run console → the Calibration line](run-console.md#the-calibration-line)
- [Command line: `calibrations.py`](../reference/cli.md#calibrationspy)
- [Calibration internals → Storage](../technical/calibration.md#saving-activation-and-storage)
