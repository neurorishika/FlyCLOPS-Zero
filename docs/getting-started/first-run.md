# Your first run (no hardware)

!!! user "In plain words"
    You can practise everything on this page **without flies and without touching the rig**. The
    software has a **synthetic camera** that invents four moving "flies", and it can draw the
    stimulus off-screen instead of on the projector.

Nothing you do here switches on the backlight, the projector or the LED panel. Nothing is
written into the real datasets either, as long as you use a practice data folder (shown below).

You will:

1. open the **run console** with the synthetic camera and do a full practice run;
2. do a **scripted test run** from the terminal;
3. **find the output** and plot fly trajectories in Python;
4. open the **experiment simulator**.

Allow about 30 minutes. All commands are typed in a terminal (++ctrl+alt+t++). They use the
environment's Python directly, so you don't need to activate anything.

!!! safety "Don't do this during a real experiment"
    These exercises use a lot of CPU and GPU. Running them while the rig is recording can make the
    real run miss projector frames. Also, the launchers (the desktop icons, `run_experiments.sh`,
    `calibrate.sh`) refuse to open the run console or the calibration wizard while one of them
    holds the real camera; synthetic runs are allowed.

!!! note "On a machine without the calibration store"
    Runs need a calibration, even synthetic ones. Where `rig.state_dir` is missing (any PC other than
    the rig), they refuse to start with `calibration: no calibration store at …`; for a test run there,
    pass a calibration file: `--set rig.calibration=<file.h5>`.

## Step 1: rehearse with the run console

**1a. Make a practice dataset.** A dataset belongs to one experiment. Make one in a practice
folder in your home directory, so it never mixes with real data:

```bash
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
~/mambaforge/envs/flyclops-zero/bin/python scripts/datasets.py --data-dir ~/fcz_practice \
    create practice --experiment strip/gradient_motion --description "rehearsal"
```

Expected output:

```text
created /home/rutalab/fcz_practice/practice
```

(You can also create it inside the console with the **New…** button next to the dataset list.)

**1b. Open the console on the synthetic camera:**

```bash
~/mambaforge/envs/flyclops-zero/bin/python scripts/run_experiment.py \
    --console --camera synthetic --headless \
    --data-dir ~/fcz_practice --dataset practice --fit-duration 60
```

| Option | What it does |
|---|---|
| `--console` | open the run console even though the camera is simulated |
| `--camera synthetic` | use the made-up camera with 4 moving flies (no hardware) |
| `--headless` | draw the stimulus off-screen (the projector stays untouched) |
| `--data-dir ~/fcz_practice` | write runs into your practice folder, not the lab data folder (`/mnt/sda1/FlyCLOPS-data`) |
| `--dataset practice` | preselect your practice dataset |
| `--fit-duration 60` | squeeze the experiment's whole 21-minute schedule into 60 seconds |

!!! warning "Always give a practice data folder"
    An orange banner reminds you: **`SYNTHETIC CAMERA: rehearsal; runs are still recorded into the
    chosen dataset`**. Without `--data-dir`, the console uses the data folder it remembers on this
    machine, which is the real one. `--data-dir` is used for this session only and does not change
    the remembered folder.

<figure markdown="span">
  [![Run console, setup page on the synthetic camera](../assets/screenshots/console/1_setup.png){ loading=lazy width="900" }](../assets/screenshots/console/1_setup.png)
  <figcaption>The setup page. ① orange rehearsal banner ② Dataset box: dataset, its experiment, runs so far, data folder and free space ③ Flies box: sex and count, fly batch, genotype, manipulation, age, starvation ④ Run box: experimenter, temperature, humidity ⑤ Next run: the run tag, <b>Start run</b> and <b>Simulate…</b> ⑥ the live view (empty until the run starts). <i>Click the image to enlarge.</i></figcaption>
</figure>

**1c. Fill in the flies.**

1. **Sex**: leave **Male** (or pick Female), and set the count to **4**. The synthetic camera
   always makes 4 flies; any other number and the run will wait for a fly that never comes.
2. **Fly batch**: leave **+ New fly batch…**.
3. **Genotype**: type something like `PRACTICE`. **Manipulation**: leave `none`.
4. **Age**: set a number of days (e.g. 4). The date of birth appears next to it.
5. **Starvation (h)**: type `0` (fed). This field is required.
6. **Experimenter**: your lab ID.
7. Look at **Next run**: the run tag (e.g. `20261130_RU0_bh_ol_r01_fcz1_4m_0f`) and any
   problems in colour. Because `PRACTICE` is new, it says **new group for this dataset**.
8. Press **Start run**. A dialog asks to add the new group: click **Add group to dataset**.

**1d. Watch the run.**

<figure markdown="span">
  [![Run console while running](../assets/screenshots/console/2_running.png){ loading=lazy width="900" }](../assets/screenshots/console/2_running.png)
  <figcaption>The run page. ① clock (elapsed / total) and time remaining ② <b>flies detected</b> (green when it matches) ③ segment timeline with a white cursor ④ Pipeline: one dot per stage ⑤ Log ⑥ live view: the camera image with each fly's id and outline ⑦ <b>Stop run</b>. <i>Click the image to enlarge.</i></figcaption>
</figure>

What "good" looks like:

- **flies detected** turns green at **4 / 4** within a few seconds, and the clock starts.
- All dots in **Pipeline** are green.
- The cursor moves along the timeline through the segments.

**1e. Review the run.** After 60 seconds the run finishes and the review page opens.

<figure markdown="span">
  [![Review page](../assets/screenshots/console/3_review.png){ loading=lazy width="900" }](../assets/screenshots/console/3_review.png)
  <figcaption>The review page. ① outcome (<b>completed</b>), reason, tracking frames skipped, missed vblanks and the condition order ② the same fields as the setup form, to correct (genotype and manipulation are locked) ③ Decision: the "Metadata above checked" tick, Include / Reject, category and reason ④ <b>Review later</b> and <b>Save review</b>. <i>Click the image to enlarge.</i></figcaption>
</figure>

1. Tick **Metadata above checked (corrected where needed)**. Until you do, a red hint says
   `tick 'metadata checked'` and **Save review** is greyed out.
2. Choose **Include** (or **Reject** and pick a category and a reason).
3. Press **Save review**.

**1f. Next run.** The console returns to the setup page, prefilled from the run you just did:

<figure markdown="span">
  [![Setup page for the next run](../assets/screenshots/console/4_next.png){ loading=lazy width="900" }](../assets/screenshots/console/4_next.png)
  <figcaption>Ready for the next run: ① the dataset now shows 1 run, 1 included ② the fly batch you used is offered ③ "from today's run 1 …" (temperature and humidity are carried over) ④ the next run number (<code>r02</code>), and "segment order counterbalanced". <i>Click the image to enlarge.</i></figcaption>
</figure>

Close the window when you are done. If post-processing of the last run is still running, the
console asks you to wait.

The full description of every field is in [Run console](../user-guide/run-console.md) and
[Reviewing a run](../user-guide/review.md).

??? tech "Under the hood"
    With `--console`, `scripts/run_experiment.py` opens `run/console.py` even for a non-Basler
    camera; the positional experiment argument is ignored there (a dataset run uses its
    dataset's experiment). The overrides (`--camera`, `--headless`, `--fit-duration`, `--set`)
    are applied to every run the console starts (`apply_overrides` in `run/session.py`). Hardware
    set-up (Kasa plug, LED panel) is skipped whenever `camera.type != basler`. The synthetic
    camera (`camera/synthetic.py`) has `camera.n_flies` flies (default 4); change it with
    `--set camera.n_flies=5`.

## Step 2: a scripted test run

Without `--console`, a synthetic run is a **test run**: no form, no dataset, no review. It goes
to `<data folder>/_unassigned/`. This one runs the example experiment for 30 seconds:

```bash
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
~/mambaforge/envs/flyclops-zero/bin/python scripts/run_experiment.py examples/sample \
    --camera synthetic --headless --duration 30 --data-dir ~/fcz_practice
```

While it runs, one status line updates in place, for example:

```text
experiment: t= 14.8s | stim [ 8.8/120s] | total 132s | flies 4/4 | tracker: det 4/4 init=True skipped=158 | renderer: flip 17.50ms ...
```

At the end, it shuts the stages down in order and prints a summary. Real output from
2026-11-30 (on a busy machine, so the numbers are worse than on the rig):

```text
shutting down...
  camera exited (0)
  experiment exited (0)
  tracker exited (0)
  renderer exited (0)
  recorder_stimulus exited (0)
  recorder_camera exited (0)
  logger exited (0)
========================================================================
camera fps (device clock): 84.69
tracker: 2355 frames, skipped 298 | frame->tracked ms: p50=17.7 p95=27.1 p99=31.9 max=42.1
render: 1710 flips, missed vblanks 1 | flip interval ms: p50=17.4 p95=19.2 p99=21.5 max=62.2
latency frame-available->flip ms: p50=27.1 p95=41.6 p99=48.7 max=110.5
video: camera 2654 frames (missing ids 0), stimulus 1710 frames
  event experiment:experiment_started {"frame_id": 14}
  event tracker:track_reacquired {"frame_id": 193, "id": 2, "missing_s": 1.1057, ...}
  event tracker:arena_check {"detected_center_px": [1027.2, 1021.5], ..., "center_offset_mm": 0.45, ...}
  event experiment:experiment_finished {"t": 30.005547205, "reason": "max_duration"}
  ...
========================================================================
run truncated (max_duration)
legacy-format data: /home/rutalab/fcz_practice/_unassigned/20261130_115536_examples-sample/data_legacy.h5
overlay video: /home/rutalab/fcz_practice/_unassigned/20261130_115536_examples-sample/overlay_x20.mp4
session saved to /home/rutalab/fcz_practice/_unassigned/20261130_115536_examples-sample
```

How to read it:

- **`run truncated (max_duration)`**: expected, because `--duration 30` cut the 132 s schedule
  short. A full run says `run completed (schedule_complete)`.
- **`missing ids 0`**: every camera frame is in `camera.mp4`.
- **`missed vblanks`**: projector refreshes with no new picture; a handful is fine.

To stop a test run early, press ++ctrl+c++ once; the data is still finalised. Press it twice to
force.

!!! tip "Pick the right fly count"
    Each experiment expects a fixed number of flies (`n_targets`), and the synthetic camera makes
    4. `examples/sample` expects 4. For an experiment that expects another number, add
    `--n-targets 4`; otherwise the run waits 5 minutes and then fails with
    `tracking did not initialise in 300 s: 4 of 5 flies detected` (see
    [Troubleshooting](../user-guide/troubleshooting.md#flies-not-detected-the-clock-never-starts)).

??? tech "Under the hood"
    A run is a test run when `--no-metadata` is given, or when there is no `--console`,
    `--metadata` or `--autotest` and the camera is not Basler, or `--fit-duration`/`--headless`
    is given. Test runs need the experiment argument (an id or a legacy name) and may use
    `--n-targets` and `--name` (folder suffix). Folder: `_unassigned/<YYYYMMDD_HHMMSS>_<experiment
    with / replaced by ->[_<name>]`. See [Command line](../reference/cli.md).

## Step 3: find and plot the data

List the session folder:

```bash
ls ~/fcz_practice/_unassigned/*examples-sample/
```

```text
camera.mp4  data.h5  data_legacy.h5  experiment_result.json  experiment_setup.json
experiment_source  logs  overlay_x20.mp4  session.json  source_diff.patch
source_untracked.tar.gz  stimulus.mp4  summary.json
```

The most important files: `data.h5` (all the numbers), `camera.mp4` (every camera frame),
`stimulus.mp4` (what was shown), `overlay_x20.mp4` (both together at 20× speed; open it in any
video player). Every file is explained in [Your data files](../user-guide/data-outputs.md).

Now plot where each fly walked. Save this as `plot_run.py` and run it with
`~/mambaforge/envs/flyclops-zero/bin/python plot_run.py`:

```python title="plot_run.py"
import glob
import os

import h5py
import matplotlib
matplotlib.use("Agg")                      # draw to a file, no window needed
import matplotlib.pyplot as plt
import numpy as np

DATA = os.path.expanduser("~/fcz_practice")

# the newest test run in the data folder
session = sorted(glob.glob(DATA + "/_unassigned/*"))[-1]
print("session:", session)

with h5py.File(session + "/data.h5", "r") as f:
    print("tables:", list(f.keys()))
    trk = f["tracking"][:]                 # one row per fly per frame (1)

print("columns:", trk.dtype.names)
print("rows:", len(trk), "| flies:", np.unique(trk["id"]))

fig, ax = plt.subplots(figsize=(6, 6))
ax.add_patch(plt.Circle((0, 0), 75, fill=False, color="grey"))   # arena wall, 75 mm
for fly in np.unique(trk["id"]):
    rows = trk[(trk["id"] == fly) & trk["detected"]]            # (2)
    ax.plot(rows["x_mm"], rows["y_mm"], lw=1, label=f"fly {fly}")
ax.set_aspect("equal")
ax.set_xlim(-80, 80)
ax.set_ylim(80, -80)                       # camera images have y pointing down (3)
ax.set_xlabel("x (mm)")
ax.set_ylabel("y (mm)")
ax.legend()
fig.savefig("trajectory.png", dpi=120)
print("saved trajectory.png")
```

1. `tracking` is a table (a structured array): each row is one fly in one camera frame, with
   `frame_id`, `id` (the fly), `x_mm`/`y_mm`, `x_px`/`y_px`, `heading`, `velocity_mm_s` and more.
2. `detected` is false for frames where the fly was not seen; those rows are flagged, never
   filled with an old position.
3. Millimetres are measured from the arena centre, with axes parallel to the camera image.

Output:

```text
session: /home/rutalab/fcz_practice/_unassigned/20261130_115536_examples-sample
tables: ['events', 'experiment', 'experiment_frames', 'render', 'tracker_frames', 'tracking', 'video_camera', 'video_stimulus']
columns: ('frame_id', 'id', 'detected', 'frames_missing', 'x_px', 'y_px', 'angle', 'angle_smooth', 'heading', 'velocity', 'direction', 'velocity_smooth', 'direction_smooth', 'angular_velocity_smooth', 'future_x_px', 'future_y_px', 'x_mm', 'y_mm', 'future_x_mm', 'future_y_mm', 'velocity_mm_s', 'velocity_smooth_mm_s')
rows: 9364 | flies: [0 1 2 3]
saved trajectory.png
```

<figure markdown="span">
  ![Trajectories of four synthetic flies](../assets/figures/first_run_trajectory.png){ loading=lazy width="560" }
  <figcaption>Trajectories from the 30 s synthetic test run above (styled version of the same plot). Synthetic flies wander randomly; real flies walk along the wall much more.</figcaption>
</figure>

??? tech "Under the hood"
    `data.h5` is written by the logger stage (`core/tables.py`): one compound dataset per topic,
    gzip-1 + shuffle, HDF5 1.8 format. Join tables on `frame_id`. The other tables:
    `tracker_frames` (per frame), `experiment` (per fly per update, the experiment's own
    columns, here `on_trail`, `dist_trail_mm`), `experiment_frames` (segment per update),
    `render` (every flip with the timestamp chain), `video_camera`/`video_stimulus` (video
    index → frame id), `events`. See [Data files & tables](../reference/data-files.md).

## Step 4: the experiment simulator

The simulator plays an experiment with **model flies** at up to hundreds of times real speed,
in a window. Use it to check what an experiment shows and when, before using real flies.

```bash
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
~/mambaforge/envs/flyclops-zero/bin/python scripts/simulate_experiment.py strip/gradient_motion
```

<figure markdown="span">
  [![Simulator on strip/gradient_motion](../assets/screenshots/sim/sim_strip.png){ loading=lazy width="900" }](../assets/screenshots/sim/sim_strip.png)
  <figcaption>The simulator. ① the arena with the stimulus (here the red grating) and the model flies with their ids ② experiment clock and speed ③ Pause / Restart, number of flies, random seed ④ speed buttons 1× … Max ⑤ the timeline (click to jump) and the current segment ⑥ tabs: Flies, Summary (per segment), Events. <i>Click the image to enlarge.</i></figcaption>
</figure>

Try:

1. Press **▶ Play** (the simulator opens paused), then **Max**, and watch the clock race through the 21-minute schedule.
2. Click on the timeline to jump to the **gradient** segment and see the stimulus change.
3. Open the **Summary** tab: for each segment it shows, for example, the fraction of fly-time
   `on_strip`.
4. Try a closed-loop experiment:
   `scripts/simulate_experiment.py trail/closed_loop_trail/blueback`. The magenta trail ring
   reacts to the flies.

<figure markdown="span">
  [![Simulator on the closed-loop trail](../assets/screenshots/sim/sim_trail.png){ loading=lazy width="900" }](../assets/screenshots/sim/sim_trail.png)
  <figcaption>The closed-loop trail in the simulator: a 5 mm magenta ring on blue. Fly 1 is engaged with the trail and pulls it along. <i>Click the image to enlarge.</i></figcaption>
</figure>

!!! warning "Model flies are not real flies"
    The model reproduces how flies walk and space themselves **in darkness**. It does **not**
    react to the stimulus. Use it to check timing, drawing, order and task logic, never to
    predict results.

??? tech "Under the hood"
    `sim/engine.py` (`SimRun`) runs the experiment's own class and config with
    `sim/flymodel.py` flies (`assets/fly_models/darkness_baseline.json`, baked from 16 legacy
    darkness sessions). `--no-ui` runs to the end and prints the per-segment summary; exit code 1
    if the experiment code raises. See [Experiment simulator](../user-guide/simulator.md) and
    [Simulator internals](../technical/simulator.md).

## Clean up

The practice folder is yours; delete it when you no longer need it (a 30 s synthetic run is about 70 MB,
mostly video). Finished sessions are locked (read-only files), so plain `rm -r` asks about every file;
`-f` skips the questions. Only ever do this for your practice folder:

```bash
rm -rf ~/fcz_practice
```

??? tech "Under the hood"
    The lock is `lock_session()` in `src/flyclopszero/datasets/store.py`: it clears the write bits of
    every file in the session (except a top-level `metadata.json` and symlinks); folders stay writable.
    `rm` asks because the files are write-protected, not because they belong to someone else.

## See also

- [Run console](../user-guide/run-console.md)
- [Reviewing a run](../user-guide/review.md)
- [Your data files](../user-guide/data-outputs.md)
- [Experiment simulator](../user-guide/simulator.md)
- [Command line](../reference/cli.md)
- [Data files & tables](../reference/data-files.md)
