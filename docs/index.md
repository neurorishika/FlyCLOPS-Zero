---
hide:
  - navigation
---

# FlyCLOPS-Zero { .brand-title }

![FlyCLOPS: Closed Loop Optogenetic Projection System](assets/brand/flyclops_logo_on_light.png#only-light){ width="640" }
![FlyCLOPS: Closed Loop Optogenetic Projection System](assets/brand/flyclops_logo_on_dark.png#only-dark){ width="640" }

**FlyCLOPS-Zero** is the software for the FlyCLOPS **closed-loop projection rig for *Drosophila* behaviour**. A camera watches flies walking in a 75 mm-radius arena,
an experiment decides what light to draw where, and a projector draws it on the arena floor about 35 ms after the
camera saw the flies — fast enough to react to each fly as it walks.

<figure markdown="span">
  [![The run console during a live run](assets/screenshots/console_real/2_running_3.png){ width="900" }](assets/screenshots/console_real/2_running_3.png)
  <figcaption>The run console tracking 3 real flies (a recorded OrcoCsChr session replayed through the closed-loop trail experiment): progress, timeline and pipeline health on the left; live tracking with the projected trail (inset) on the right. <i>Click the image to enlarge.</i></figcaption>
</figure>

!!! user "In plain words"
    You put flies in the arena, fill in a short form about them in the **run console**, press **Start**, and watch.
    The computer tracks every fly, shows the light stimulus the experiment asks for, records everything, and at the
    end asks you to **review** the run (keep it or reject it).

These docs tell you how to do each step and what to do when something looks wrong.

!!! tech "Under the hood"
    One supervisor process (`run/session.py`) spawns a process per stage — camera, tracker, experiment, renderer,
    two video recorders and an HDF5 logger. Frames move through a shared-memory ring, small messages over ZeroMQ.
    The renderer warps camera-space stimuli into projector pixels through a dense thin-plate-spline calibration and a
    per-pixel flat-field. Frame-available → projector vblank is 16.4 ms p50 on the real rig.
    Start at [Architecture](technical/architecture.md).

## Where do you want to go?

<div class="grid cards" markdown>

-   :material-rocket-launch:{ .lg .middle } **New here?**

    ---

    Learn the words we use, install, and do a first run with no hardware at all.

    [:octicons-arrow-right-24: Getting started](getting-started/index.md)

-   :material-play-circle:{ .lg .middle } **Run an experiment**

    ---

    Step-by-step guide to the run console, with screenshots of every page.

    [:octicons-arrow-right-24: Run console](user-guide/run-console.md)

-   :material-crosshairs-gps:{ .lg .middle } **Calibrate the rig**

    ---

    The 11-step calibration wizard: filters, focus, registration, uniformity.

    [:octicons-arrow-right-24: Calibration wizard](user-guide/calibration-wizard.md)

-   :material-lifebuoy:{ .lg .middle } **Something went wrong**

    ---

    Symptoms, causes and fixes, based on the real error messages.

    [:octicons-arrow-right-24: Troubleshooting](user-guide/troubleshooting.md)

-   :material-tools:{ .lg .middle } **The physical rig**

    ---

    CAD drawings, schematics, part numbers and the bill of materials: arena, camera, projector, filters, mounting.

    [:octicons-arrow-right-24: Hardware](hardware/index.md)

-   :material-flask-outline:{ .lg .middle } **Experiments**

    ---

    All 28 experiments: what the fly sees, schedules, parameters — and how to write a new one.

    [:octicons-arrow-right-24: Experiment catalogue](experiments/index.md)

-   :material-cog-outline:{ .lg .middle } **How it works**

    ---

    Processes, timing, tracker, renderer, calibration maths, data format, tests.

    [:octicons-arrow-right-24: Technical guide](technical/index.md)

-   :material-console:{ .lg .middle } **Command line & config**

    ---

    Every script, every option, every config key, every data file and event.

    [:octicons-arrow-right-24: Reference](reference/index.md)

-   :material-api:{ .lg .middle } **Python API**

    ---

    Generated from the source code docstrings.

    [:octicons-arrow-right-24: API reference](reference/api/index.md)

</div>

## Two reading levels on every page

Every page explains things twice. Read the green boxes if you run experiments; open the indigo boxes if you maintain
the rig or the code.

!!! user "In plain words — for technicians"
    What it is, why it matters, which button to press, and what "good" looks like.

??? tech "Under the hood — for developers and scientists (click to open)"
    Module and function names, algorithms, config keys, file formats and measured numbers.

!!! safety "Safety"
    Warnings that protect the flies, the hardware or your data.

## The loop in one picture

```mermaid
flowchart TB
    C["📷 Camera<br/>108 fps, IR light"] -- every frame --> T["🔎 Tracker<br/>finds each fly"]
    T -- fly positions in mm --> E["🧪 Experiment<br/>decides what to draw"]
    E -- scene --> R["🖥️ Renderer<br/>warps through calibration"]
    R --> P["💡 Projector<br/>59.81 Hz"]
    P -. light on the arena .-> F(("🪰 Flies"))
    F -. seen by .-> C
    C -. every frame .-> V[("camera.mp4")]
    T & E & R -. rows .-> H[("data.h5")]
```

## Quick commands

```bash
./run_experiments.sh                         # open the run console (same as the Desktop icon)
python scripts/calibrate.py                  # calibration wizard
python scripts/calibrate.py --verify         # is the current calibration still good?
python scripts/simulate_experiment.py strip/gradient_motion   # try an experiment with model flies
python -m pytest -q tests -m "not slow"      # quick hardware-free test run
```

See [Command line](reference/cli.md) for everything else.
