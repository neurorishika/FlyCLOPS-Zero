# Building these docs

!!! user "In plain words"
    These pages are plain text files (Markdown) in the `docs/` folder. A tool called MkDocs turns them into the
    website you are reading. To change a page, edit its `.md` file, then preview it with `mkdocs serve` and open the
    address it prints in a browser. Screenshots of the program windows can be re-made automatically, without the rig.

## Build and preview

How to see your edits as the finished website, on the rig PC or from another computer in the lab.

The docs packages are installed in the `flyclops-zero` env. From the repo root:

```bash title="Live preview (rebuilds when a file changes)"
# http://localhost:8000
~/mambaforge/envs/flyclops-zero/bin/mkdocs serve
# faster: rebuild only changed pages
~/mambaforge/envs/flyclops-zero/bin/mkdocs serve --dirty
# reachable from another machine on the lab network
~/mambaforge/envs/flyclops-zero/bin/mkdocs serve -a 0.0.0.0:8000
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

## Publishing (GitHub Pages)

The site is online at <https://neurorishika.github.io/FlyCLOPS-Zero/>. The workflow
`.github/workflows/docs.yml` builds it with `mkdocs build` and publishes it on every push to `main` that touches
the docs or the code (the API pages are generated from the source), and by hand from the **Actions** tab
(**Docs → Run workflow**). Pages deploys only from `main`: work on `flyclops-v1` goes online when it is merged. Nothing has to be built locally: commit the Markdown and the images and
push.

Repository settings (done 2026-12-02): **Settings → Pages → Source: GitHub Actions**; About: description, website
(the Pages URL) and topics; wiki and projects off (the docs are the site); head branches deleted after merge;
Dependabot vulnerability alerts on. `docs/agent/` (agent notes) and
`docs/tools/` (the scripts that make the figures) are excluded from the site (`exclude_docs` in `mkdocs.yml`).

## Layout of `docs/`

Which folder holds which kind of page or image.

| Path | Contents |
|---|---|
| `mkdocs.yml` (repo root) | site settings, theme, Markdown extensions, mkdocstrings options, the **nav** (every page must be listed there) |
| `docs/index.md` | home page |
| `docs/getting-started/`, `docs/user-guide/` | technician pages |
| `docs/experiments/` | experiment catalogue and how to write one |
| `docs/technical/` | technical guide, one page per subsystem |
| `docs/reference/` | command line, configuration keys, data files, events, Python API |
| `docs/development/` | this section |
| `docs/assets/` | `brand/` (logos, header wordmark, favicon: `docs/tools/brand_assets.py`), `screenshots/<tool>/`, `real/`, `experiments/`, `figures/`, `diagrams/` and `hardware/` (CAD exports, `schematics/*.svg`) images |
| `docs/tools/` | scripts that remake the real-footage screenshots, CAD figures, cut files and BOM tables (documented in the repo, `docs/agent/docs-tooling.md`, not on this site) |
| `docs/agent/` | engineering notes for coding agents (`AGENTS.md`); excluded from the site (`exclude_docs`) |
| `docs/includes/abbreviations.md` | abbreviations appended to every page (hover tooltips); add terms here, not on pages |
| `docs/stylesheets/extra.css` | the `user` / `tech` / `safety` admonitions and the level badges |
| `docs/javascripts/mathjax.js` | MathJax setup for `\( \)` / `\[ \]` |

## Writing conventions

How pages are written so that a technician and a programmer can both use them.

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

## API reference (mkdocstrings)

The Python API pages are built from the descriptions written inside the code itself, so they stay in step with
the code.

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
