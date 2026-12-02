# Technical guide

!!! user "In plain words"
    This part of the documentation explains **how FlyCLOPS-Zero works inside**. You do not need it to run
    experiments (that is the [Technician guide](../user-guide/index.md)). Read it when you want to understand a
    number, debug a problem, or change the code.

It covers:

- which programs run during an experiment;
- how a camera picture becomes a projected stimulus in about 35 milliseconds;
- where every number in your data comes from;
- how the rig is calibrated.

!!! tech "Under the hood — at a glance"
    Every page in this section is written at the technical level: module and function names, algorithms,
    config keys, file formats and measured numbers, each opened by a short *In plain words* summary.
    Code lives in `src/flyclopszero/` (library), `processes/` (one entry point per stage), `scripts/` (tools)
    and `experiments/` (paradigms); the generated [Python API](../reference/api/index.md) documents every public item.

The Technical guide is written for the people who maintain the rig: developers and scientists who change code,
tune parameters, or need to defend a measurement. Every page starts with a short plain-language summary, then gives
module paths, algorithms, configuration keys with their defaults, the rows and events each part writes, how it
fails, and the numbers measured on the real rig.

Exact lists (every command-line flag, every configuration key, every file and event) live in the
[Reference](../reference/index.md) section; the pages here explain *why* and *how*, and link there for the full tables.

## Pages

### Runtime pipeline

<div class="grid cards" markdown>

-   :material-sitemap-outline: **[Architecture](architecture.md)**

    ---

    The whole system on one page: the seven stage processes, the three kinds of data path (shared-memory
    ring, ZMQ "latest", PUSH/PULL streams), clocks and timestamps, coordinate conventions, and a map of the repository.

-   :material-account-hard-hat-outline: **[Supervisor & shutdown](supervisor.md)**

    ---

    `run/session.py`: how a run is prepared, started, watched and shut down in order; heartbeats, the ready
    barrier, IR backlight and LED panel, signal handling, fault injection and how the run status is decided.

-   :material-swap-horizontal: **[Frames & messages](frames-and-messages.md)**

    ---

    `core/shm.py` (the bounded frame ring and its seqlock) and `core/bus.py` (CONFLATE "latest" channels and
    non-blocking log streams).

-   :material-camera-outline: **[Camera stage](camera.md)**

    ---

    Basler grabbing, the BlockID unwrapper, upstream gaps, camera-clock synchronisation, exposure and ROI; replay
    and synthetic cameras.

-   :material-crosshairs-gps: **[Tracker stage](tracker.md)**

    ---

    The legacy detection algorithm, the Kalman filter with real dt, Hungarian assignment, head/tail, re-acquisition
    after a miss, the live-view debug image, and every output column.

-   :material-flask-outline: **[Experiment stage](experiment-stage.md)**

    ---

    How an experiment class is loaded and driven: `update(t, flies) -> Scene`, the experiment clock, the fallback
    timer, initialisation timeout and the experiment tables.

-   :material-projector: **[Renderer stage](renderer.md)**

    ---

    The OpenGL pipeline: camera-space canvas, warp through `proj_to_cam`, arena mask, flat-field and dither,
    late-latching, vsync, `glFinish` after flip, the stale-scene watchdog, thumbnails.

-   :material-filmstrip: **[Recorder stage](recorder.md)**

    ---

    Every frame to ffmpeg/NVENC; fragmented mp4, the torn-frame check, draining after stop; camera vs stimulus
    recorder.

-   :material-database-outline: **[Logger & HDF5 tables](logger.md)**

    ---

    Buffered HDF5 writing, dtype widening, the `_rejected` table, compression, the v108 file format and the repair
    path; every table in `data.h5` with its columns.

-   :material-speedometer: **[Performance & latency](performance.md)**

    ---

    Measured numbers, how latency is decomposed, how to read `summary.json`, the late-latch trade-off, real-time
    scheduling notes, and how to report a hot-path change.

</div>

### Calibration, data and tools

<div class="grid cards" markdown>

-   :material-grid: **[Calibration internals](calibration.md)**

    ---

    The calibration engine behind the wizard: arena circles, dense dot registration, the thin-plate-spline map,
    verification checks.

-   :material-brightness-6: **[Illumination uniformity](uniformity.md)**

    ---

    The flat-field model `L(q, d) = s(q) · R(d)`, how it is measured and verified, and how the renderer applies it.

-   :material-folder-table-outline: **[Datasets & metadata internals](datasets.md)**

    ---

    Datasets, groups, run tags, `metadata.json`, counterbalancing and the run console's data model.

-   :material-robot-outline: **[Simulator internals](simulator.md)**

    ---

    `SimRun`, the baked fly model and how the simulator runs an experiment's own code without hardware.

-   :material-test-tube: **[Testing & fault matrix](testing.md)**

    ---

    The hardware-free test suite, the GUI autotests, and the stage × fault matrix.

-   :material-history: **[Legacy parity](legacy-parity.md)**

    ---

    The evidence that the new code reproduces the legacy rig: replayed sessions, tracker parity, calibration math.

-   :material-archive-outline: **[Legacy FlyProjection](../legacy-flyprojection.md)**

    ---

    A description of the old rig code (`/mnt/sda1/Rishika/FlyProjection`), which this repository replaces.

</div>

## Recommended reading order

1. **[Architecture](architecture.md)**: the map. Read it first; everything else refers back to it.
2. **[Frames & messages](frames-and-messages.md)**: the two transport layers every stage uses.
3. **[Supervisor & shutdown](supervisor.md)**: how a run starts, is watched, and ends.
4. Follow one camera frame through the pipeline:
   [Camera](camera.md) → [Tracker](tracker.md) → [Experiment stage](experiment-stage.md) →
   [Renderer](renderer.md), with [Recorder](recorder.md) and [Logger](logger.md) on the side.
5. **[Performance & latency](performance.md)**: what the numbers are and how to measure them again.
6. Then, as needed: [Calibration](calibration.md) and [Uniformity](uniformity.md) (geometry and light),
   [Datasets](datasets.md) (where runs are filed), [Simulator](simulator.md), [Testing](testing.md),
   [Legacy parity](legacy-parity.md).

!!! tip "Before you change a stage"
    Read the stage page, then [Performance & latency › Reporting a hot-path change](performance.md#reporting-a-hot-path-change).
    Changes to the camera, tracker, experiment or renderer path must come with before/after numbers from
    `summary.json`, and `python -m pytest -q tests` must pass (see [Testing](testing.md)).

## See also

- [Reference](../reference/index.md): [command line](../reference/cli.md), [configuration keys](../reference/configuration.md),
  [data files & tables](../reference/data-files.md), [events](../reference/events.md), [Python API](../reference/api/index.md)
- [Key concepts & glossary](../getting-started/concepts.md)
- [Technician guide](../user-guide/index.md)
