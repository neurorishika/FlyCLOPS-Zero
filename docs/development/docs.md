# Building these docs

!!! user "In plain words"
    These pages are plain text files (Markdown) in the `docs/` folder. A tool called MkDocs turns them into the
    website you are reading. To change a page, edit its `.md` file, then preview it with `mkdocs serve` and open the
    address it prints in a browser. Screenshots of the program windows can be re-made automatically, without the rig.

## Build and preview

The docs packages are installed in the `flyclops-zero` env. From the repo root:

```bash title="Live preview (rebuilds when a file changes)"
~/mambaforge/envs/flyclops-zero/bin/mkdocs serve              # http://localhost:8000
~/mambaforge/envs/flyclops-zero/bin/mkdocs serve --dirty      # faster: rebuild only changed pages
~/mambaforge/envs/flyclops-zero/bin/mkdocs serve -a 0.0.0.0:8000   # reachable from another machine on the lab network
```

```bash title="Static site into site/ (git-ignored)"
~/mambaforge/envs/flyclops-zero/bin/mkdocs build
```

A full build takes about 7 s on the rig PC (2026-11-30), most of it rendering the [Python API](../reference/api/index.md)
pages. `mkdocs.yml` sets `strict: false`, so warnings do not stop the build; check them before committing:

```bash title="Warnings worth fixing"
~/mambaforge/envs/flyclops-zero/bin/mkdocs build 2>&1 | grep -E "WARNING|ERROR"
```

Typical warnings: a link to a page or anchor that does not exist (`contains a link to ...`), a page missing from
`nav`, or a griffe message about a docstring. The INFO line *"Formatting signatures requires either Black or Ruff"*
is harmless (signatures are just not re-formatted).

!!! tech "Installing on another machine"
    `docs/requirements.txt` pins the versions used here (mkdocs 1.6.1, mkdocs-material 9.7.1, mkdocstrings 0.30.1,
    mkdocstrings-python 1.18.2, griffe 1.14.0, pymdown-extensions 10.20):

    ```bash
    pip install -r docs/requirements.txt
    ```

    The API pages are produced by static analysis, so the build does not need the camera, GPU or Qt libraries
    to be importable; it needs the source tree (`paths: [src, ., processes]`).

## Layout of `docs/`

| Path | Contents |
|---|---|
| `mkdocs.yml` (repo root) | site settings, theme, Markdown extensions, mkdocstrings options, the **nav** (every page must be listed there) |
| `docs/index.md` | home page |
| `docs/getting-started/`, `docs/user-guide/` | technician pages |
| `docs/experiments/` | experiment catalogue and how to write one |
| `docs/technical/` | technical guide, one page per subsystem |
| `docs/reference/` | command line, configuration keys, data files, events, Python API |
| `docs/development/` | this section |
| `docs/assets/` | favicon, `screenshots/<tool>/`, `real/`, `experiments/`, `figures/`, `diagrams/` and `hardware/` (CAD exports, `schematics/*.svg`) images |
| `docs/tools/` | scripts that remake the real-footage screenshots and figures (below) |
| `docs/agent/` | engineering notes for coding agents (`AGENTS.md`); excluded from the site (`exclude_docs`) |
| `docs/includes/abbreviations.md` | abbreviations appended to every page (hover tooltips); add terms here, not on pages |
| `docs/stylesheets/extra.css` | the `user` / `tech` / `safety` admonitions and the level badges |
| `docs/javascripts/mathjax.js` | MathJax setup for `\( \)` / `\[ \]` |

## Writing conventions

Every page serves two readers: a **technician** (knows flies and lab work, not a programmer) and a **technical**
reader (maintains the code). Every page and every significant item gets both levels, with three custom admonitions:

=== "Markdown"

    ```markdown
    !!! user "In plain words"
        One short paragraph a technician understands.

    ??? tech "Under the hood"
        Module paths, function names, algorithms, config keys, measured numbers.

    !!! safety "Safety"
        Hardware, animal welfare or data-loss warnings.
    ```

=== "Rendered"

    !!! user "In plain words"
        One short paragraph a technician understands.

    ??? tech "Under the hood"
        Module paths, function names, algorithms, config keys, measured numbers.

    !!! safety "Safety"
        Hardware, animal welfare or data-loss warnings.

- **Technician pages** (`getting-started/`, `user-guide/`, `experiments/`): plain numbered steps first; depth goes in
  collapsed `??? tech "Under the hood"` blocks that link to the matching technical page.
- **Technical pages** (`technical/`, `reference/`): start the page and each major section with an open
  `!!! user "In plain words"` summary, then the full detail (`!!! tech` open).
- Optional heading badges: `<span class="lvl lvl-user">TECHNICIAN</span>`, `<span class="lvl lvl-tech">TECHNICAL</span>`.
- Never invent flags, keys, file names or numbers: check them in the code or with `--help`, and run examples where
  that is safe (synthetic camera, simulated rig). Dates of measurements are kept as in `docs/agent/` (2026-11-xx).
- Links between pages are relative (`../technical/tracker.md#kalman-filter`); source files are named as code paths
  (`src/flyclopszero/behavior/tracker.py`). Each page ends with a *See also* list.
- Other available features: content tabs, mermaid diagrams, task lists, keys (`++ctrl+c++`), code block titles and
  annotations, grid cards, footnotes, math.

Screenshot figures use this pattern (look at the image before describing it, and number the regions you describe):

```markdown
<figure markdown="span">
  ![Run console, setup page](../assets/screenshots/console/1_setup.png){ loading=lazy width="900" }
  <figcaption>The setup page. ① dataset list … ② …</figcaption>
</figure>
```

## Regenerating screenshots

All of these run offscreen (`QT_QPA_PLATFORM=offscreen`) with simulated hardware: no camera, projector, plug or
LED panel is touched. Run them from the repo root; `<tmp>` is any scratch folder.

```bash title="Run console: 1_setup, 2_running, 3_review, 4_next"
QT_QPA_PLATFORM=offscreen python scripts/run_experiment.py strip/gradient_motion \
    --autotest docs/assets/screenshots/console --data-dir <tmp> \
    --camera synthetic --headless --fit-duration 12 --no-record
```

The console autotest creates a dataset `autotest` with group `AUTOTEST` in `<tmp>`, makes one run, reviews it
(*include*) and returns to setup. Never point `--data-dir` at the real data folder.

```bash title="Experiment simulator window (one PNG)"
QT_QPA_PLATFORM=offscreen python scripts/simulate_experiment.py strip/gradient_motion \
    --autotest docs/assets/screenshots/sim/sim_strip.png --autotest-s 5
```

`--autotest-s` is how long (wall-clock seconds) it plays at maximum speed before the screenshot.

```bash title="Calibration wizard on the simulated rig: 01_setup ... 11_finish"
QT_QPA_PLATFORM=offscreen python scripts/calibrate.py \
    --autotest docs/assets/screenshots/calib --out <tmp>/cal.h5
```

```bash title="Verification mode against that simulated calibration: v1_setup, v2_arena, v4_projection, v5_uniformity, v6_report"
QT_QPA_PLATFORM=offscreen python scripts/calibrate.py --verify --calibration <tmp>/cal.h5 \
    --autotest docs/assets/screenshots/verify
```

!!! warning "Keep `--out` in a scratch folder"
    `--autotest` implies the simulated rig: nothing is activated and nothing enters the calibration store. Without
    `--out` the simulated calibration goes to `/tmp/flyclops-calibrations-sim/calibration_<stamp>_sim.h5`; pass
    `--out <tmp>/cal.h5` so the verify command below can find it.

The existing calibration images live in `docs/assets/screenshots/calib/` (the folder the guide pages link to); the
autotest writes `01_setup.png`, `02a_position.png`, `02b_roi_set.png`, `03_camera_focus.png`, `04a_glare.png`,
`04b_exposed.png`, `05_projector_focus.png`, ... `10_save.png`, `11_finish.png`.

Not every image comes from these commands: annotated copies (`*_ann.png`, `*_annotated.png`), dialogs, extra states
(for example `setup_problems.png`, `05b_projector_focus_past_best.png`) and the real-rig images in
`screenshots/console_real/` were made separately. After a GUI change, check that they still match and re-make them
if not.

## Real-footage screenshots and figures

!!! user "In plain words"
    Pictures labelled **"On the real rig"** and the run-console screenshots with real flies are made from real recordings
    and the real calibration, not from the simulator. The scripts in `docs/tools/` remake them; most only **read**
    recordings and calibration files, but `calib_rig_screens.py` and `calib_rig_uniformity_screens.py` drive the real rig.

| Script | Makes | Inputs |
|---|---|---|
| `docs/tools/console_real_screens.py` | `assets/screenshots/console_real/*.png` (setup → run → review → next) | a real `camera.mp4` with flies, replayed with `--replay`, plus the calibration and ROI it was recorded with |
| `docs/tools/real_figures.py` | `assets/real/*.png` (two arena circles, dense dots, projector grid, flies under IR, camera vs stimulus, overlay) | a real calibration `.h5`, a real IR `camera.mp4` with the **same ROI**, a real `camera.mp4` with flies, and a session folder with videos |
| `docs/tools/calib_rig_screens.py` | `assets/screenshots/calib_rig/*.png` (wizard steps 1, 2, 4–8, 10, 11 on the **real rig**) | the rig itself (camera, projector on DP-1, IR plug), filters on calibration positions, empty arena; ~5–10 min; never presses Save |
| `docs/tools/calib_rig_uniformity_screens.py` | `assets/screenshots/calib_rig/*.png` (the `calibrate.py --uniformity` pages on the **real rig**) | the rig itself, as above |
| `docs/tools/calib_real_screens.py` | `assets/screenshots/calib_real/*.png` (wizard steps 1–3 on a real IR frame) | a real `camera.mp4` with flies, a frame number and the ROI offset it was recorded with |
| `docs/tools/real_experiment_frames.py` | `assets/experiments/real/<family>__<name>[__<variant>].png` | the legacy session root (`<day>/<session>/` folders holding `<legacy_name>.py` + `overlay_output.mp4`) |
| `docs/tools/onshape_export.py` | `assets/hardware/*.png` (CAD shaded views), `bom_*.json/csv`, `bom_purchased.csv`, `geometry.json`, `manifest.json` for the [Hardware](../hardware/index.md) pages | the lab's Onshape document "FlyCLOPS" (read-only API keys from `~/.bashrc`); see [Onshape CAD export](#onshape-cad-export) |

```bash title="Commands used for the current images (repo root)"
# 1. run console on a real recording (3 OrcoCsChr females, 2026-02-12), into a scratch data folder
QT_QPA_PLATFORM=offscreen python docs/tools/console_real_screens.py /tmp/shots 3 8,25,45,58 -- \
    trail/closed_loop_trail/blueback --autotest /tmp/shots --dataset OrcoCsChr_trail --data-dir /tmp/fcz_docs \
    --replay /home/rutalab/chidera/20260212/Orco_Gal4_CsChr_s28_trail_2026-02-12_15-45/camera.mp4 \
    --headless --fit-duration 60 --set camera.fps=20 \
    --set rig.calibration=20260204-000000-imported
cp /tmp/shots/*.png docs/assets/screenshots/console_real/

# 2. calibration / data figures
python docs/tools/real_figures.py "$(python scripts/calibrations.py path)" \
    /mnt/sda1/FlyCLOPS-data/_unassigned/<a real run with the same ROI>/camera.mp4 \
    /home/rutalab/chidera/20260212/Orco_Gal4_CsChr_s28_trail_2026-02-12_15-45/camera.mp4 \
    /tmp/fcz_docs/OrcoCsChr_trail/OrcoCsChr/<run tag>

# 3. one real strip per experiment from the legacy sessions
python docs/tools/real_experiment_frames.py /home/rutalab/chidera
```

!!! tech "Under the hood"
    - `console_real_screens.py` replaces `run.console._autotest` with a version that sets the recording's fly count,
      takes timed shots and then calls `scripts/run_experiment.py:main()`. Its body is under `if __name__ == "__main__":`
      because the stage processes are started with *spawn* and re-import the main module.
    - The callout numbers on `console_real/running_annotated.png` and `review_annotated.png` use the same positions as the
      synthetic versions (same window size, 1440 × 900), so the numbered explanations in the run-console page apply to both.
    - Legacy overlay videos store the square camera image anamorphically (640 × 480); `real_experiment_frames.py` resizes the
      whole frame back to square.
    - Replayed runs show the recording's frame rate (20 fps) and offscreen-display timing in the Pipeline panel; captions say
      so. Do not quote those numbers as rig performance.
    - `calib_real_screens.py` wraps `SimulatedRig` so its IR view is the real frame; only steps 1–3 are kept (later steps need
      projector light, which has no offline equivalent). It deletes nothing itself: remove the `_sim` session log it leaves in
      `/tmp/flyclops-calibration-logs/` (simulated wizard sessions never log into the repository or the calibration store).
    - **The projector steps of the wizard cannot be captured with real images offscreen.** To replace the rehearsal-mode
      screenshots in `assets/screenshots/calib/`, take screenshots of each page during a real calibration and save them under
      the same file names.

## Onshape CAD export

!!! user "In plain words"
    The pictures and part lists on the [Hardware](../hardware/index.md) pages come from the lab's 3D model of the rig in
    Onshape (an online CAD program). One script downloads them again whenever the model changes. It only **reads** the
    model; it cannot change it.

```bash title="Re-export the CAD figures and BOMs (repo root)"
bash -ic 'source ~/.bashrc >/dev/null 2>&1; ~/mambaforge/envs/flyclops-zero/bin/python docs/tools/onshape_export.py'
# options: --views-only, --bom-only, --manifest-only, --size 1200x900
```

!!! tech "Under the hood"
    - **Credentials**: the environment variables `ONSHAPE_ACCESS_KEY` and `ONSHAPE_SECRET_KEY` (exported in `~/.bashrc`
      on the rig PC; `bash -ic` loads them). The script never prints, logs or writes them. Never paste them into docs,
      commits or issues.
    - **Read-only**: every request is an HTTP GET to `https://cad.onshape.com/api/v6` (enforced in `_get`). It exports the
      default **workspace** (`did a6e12e30899b591128fba797`, `wid da58a65acfeee9fbd8c68898`), not a named version, and
      records the workspace microversion and modification date in `docs/assets/hardware/manifest.json`. Update the
      microversion quoted on the Hardware pages when you re-export after a CAD change.
    - **What it calls**: `documents/.../currentmicroversion` and `elements`; `assemblies/.../shadedviews` and
      `partstudios/.../shadedviews` (PNG, flattened onto white so black parts stay visible in the dark theme);
      `assemblies/.../bom?indented=true&multiLevel=true`; the Rig assembly definition plus
      `parts/.../boundingboxes?includeHidden=true` (per-part bounding boxes, transformed into the Rig frame);
      `parts/.../massproperties` for Arena Parts. Onshape rate-limits bursts (HTTP 429); the script waits and retries.
    - **Outputs**: `<slug>_<view>.png` (iso/front/top/right as listed in `ELEMENTS`), `bom_<slug>.json/.csv`,
      `bom_purchased.csv` (STEP bodies merged into physical items, Thorlabs part numbers from the `<PN>-Step` element
      names), `geometry.json`, `manifest.json`.
    - The **schematics** in `docs/assets/hardware/schematics/*.svg` are hand-made SVGs (the editable originals), not
      exported; check them with `inkscape X.svg --export-type=png --export-filename=/tmp/X.png` after editing.
    - Purchase-record fields on the Hardware pages (vendor links, historical prices) are typed into the Markdown; there
      is no script for them.

## API reference (mkdocstrings)

The [Python API](../reference/api/index.md) pages are hand-written overviews followed by `::: module` blocks:

```markdown
::: flyclopszero.core.shm

::: camera_process            # processes/ is on the search path

::: flyclopszero.calibration.gui
    options:
      show_source: false      # per-block options override mkdocs.yml
```

Settings in `mkdocs.yml` (`plugins → mkdocstrings → handlers → python → options`):

| Option | Value | Effect |
|---|---|---|
| `paths` | `[src, ., processes]` | where griffe looks for modules (`flyclopszero`, `experiments`, the stage modules) |
| `docstring_style` | `sphinx` | write `:param name:`, `:returns:`, `:raises X:` in docstrings |
| `filters` | `["!^_[^_]"]` | private names hidden |
| `show_if_no_docstring` | `true` | members without a docstring are still listed (signature + source); add a docstring to explain them |
| `members_order` | `source` | same order as in the file |
| `merge_init_into_class` | `true` | `__init__` parameters shown on the class |
| `heading_level` | `2` | each module is an `h2` on its page |

Docstring tips:

- Keep the first line a one-sentence summary; it is what the member list shows.
- Double back-ticks (``` ``name`` ```) render as code; `:class:`/`:func:` roles render as text, which is fine.
- Indented blocks after `::` render as code (used for file layouts and protocol tables in module docstrings).
- A new module needs a `:::` line on its package page; a new package needs a page and a `nav` entry in `mkdocs.yml`.

## See also

- [Development](index.md): repository layout, conventions, tests.
- [Python API](../reference/api/index.md).
- [MkDocs](https://www.mkdocs.org/), [Material for MkDocs](https://squidfunk.github.io/mkdocs-material/),
  [mkdocstrings-python](https://mkdocstrings.github.io/python/).
