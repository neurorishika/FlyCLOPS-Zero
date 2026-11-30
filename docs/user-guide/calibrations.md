# Managing calibrations

<span class="lvl lvl-user">TECHNICIAN</span>

!!! user "In plain words"
    Calibrations are part of the **rig**, not of the code, so they are kept outside the code folder, in
    the **calibration store**: `/mnt/sda1/FlyCLOPS-rig/calibrations/`. Every calibration ever saved is
    there, each in its own folder, with a status. **Exactly one is active**: that is the one every run
    uses. The [run console](run-console.md#the-calibration-line) shows it on the setup page. You look
    at the store with `scripts/calibrations.py`; you never need to edit `config.yaml` to change the
    calibration.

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

### Which calibration a run uses

`config.yaml` says `rig.calibration: active`, so runs use the store's active calibration. The
**camera ROI** (offset and size) and the **experiment exposure** are always taken from the calibration in
use (they were measured with it): from the registry for a stored one, from the file itself for a file
outside the store. The values in `config.yaml` are only a fallback for files that do not record them
(e.g. imported legacy files). For one run with another calibration: `--set rig.calibration=<id|file>`
(its ROI and exposure come with it); other `--set camera.…` overrides still win. Activating a calibration **never edits `config.yaml`**; it takes
effect from the next run.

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

## What the store records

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
