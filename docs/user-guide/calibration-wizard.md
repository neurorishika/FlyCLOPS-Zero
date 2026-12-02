# Calibration wizard (GUI)

<span class="lvl lvl-user">TECHNICIAN</span>

!!! user "In plain words"
    The rig has two "eyes" that must agree: the **camera** sees where the flies are, the **projector**
    draws the stimulus. Calibration makes them agree. The wizard walks you through 11 steps, and every
    step tells you in colour whether it is good (green), borderline (orange) or bad (red).

Calibration teaches the computer three things:

- exactly which projector pixel lands on which point of the arena;
- how many millimetres one camera pixel is;
- how to make the projected light equally bright everywhere.

If calibration is wrong, a stimulus meant to be under a fly lands next to it, and "50 % red" is
brighter on one side of the arena than the other.

Most steps are automatic. Your part: turn a few filters, move or focus the camera and projector by
hand, click a few dots, and press buttons.

Start it with:

```bash title="Start the calibration wizard (real rig)"
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
~/mambaforge/envs/flyclops-zero/bin/python scripts/calibrate.py
```

The wizard opens two windows: the **main window** on the operator monitor, and a black, frameless
**projector window** full-screen on the projector output (`display.sync_display`, `DP-1` on this rig).
If the projector output is not found, the script stops with
`projector screen DP-1 not found; screens: [...]` (check the projector is on and connected).

---


!!! info "Two kinds of pictures on this page"
    - **"Real rig, 2026-11-30" screenshots** (first picture of each step): the wizard running on this rig with the real
      camera and projector, captured on 2026-11-30 (nothing was saved). Step 3 has none (it needs a fly-sized object in the
      arena); step 9 was captured with the wizard's uniformity-only mode (`--uniformity`), which runs the same page.
    - **Screenshots with numbered callouts** come from the wizard's rehearsal mode (`--simulate`); they are the key for
      the numbered explanations. Window, buttons and messages are identical; only the picture differs.
    - **Real-camera window screenshots** for the camera steps (2 and 3): the same wizard, fed with a real IR camera
      frame with real flies, so the live view looks exactly like yours.
    - **"On the real rig" figures** are made from the rig's real calibration of 2026-11-30 and real IR camera frames,
      so you can see what the camera image, the two arena circles, the dot pattern and the uniformity correction
      actually look like. Compare your screen with these.

## When to calibrate, and when a check is enough

| Situation | What to run |
|---|---|
| Routine check (e.g. weekly, or before an important series), nothing was touched | **[`--verify`](verify-calibration.md)** only (about 5 minutes). Recalibrate only if it says **RECALIBRATION NEEDED**. |
| Camera, projector, mirror or arena **moved**, was bumped, or was refocused | Full calibration (this page). |
| The camera ROI (`camera.offset_x/offset_y`) changed | Full calibration. The runtime refuses to start when the ROI does not match the calibration. |
| A run logs an `arena_check` warning (arena edge more than 1 mm off), or `check_arena.py` says `WARNING` | Run `--verify`; if the arena or projection check fails, full calibration. See [Focus, live view & arena check](focus-live-view.md). |
| `--verify` passes everything **except uniformity** | Only re-measure the flat-field: `scripts/calibrate.py --uniformity` ([below](#re-measuring-only-part-of-a-calibration)). |
| The arena was re-marked, or the edges need re-measuring but the maps are fine | `scripts/calibrate.py --edges` ([below](#re-measuring-only-part-of-a-calibration)). |
| Projector lamp/LED, colour mode or picture settings changed | `--uniformity` at least; `--verify` afterwards. |
| Training a new person | `scripts/calibrate.py --simulate` (no hardware, [below](#rehearse-on-a-simulated-rig-training)). |

??? tech "Under the hood"
    The ROI guard is `Calibration.check_camera_roi()` (`calibration/model.py`), called by the run session
    for Basler runs: it raises when the camera size or ROI offset differs from the calibration's. The
    `arena_check` warning comes from the tracker stage (`processes/tracker_process.py`), which compares the
    IR-visible arena edge with the calibration's circle. The modes in the table are flags of
    `scripts/calibrate.py` that pick a page list in `calibration/gui.py`: `CALIBRATION_PAGES` (default),
    `VERIFY_PAGES`, `EDGE_PAGES`, `UNIFORMITY_PAGES`.

## What you need

- [x] The rig switched on: camera, projector, IR backlight plug, operator monitor.
- [x] No experiment running (the wizard and a run cannot share the camera).
- [x] Access to the **camera filter wheel** (none / polariser / IR) and the **projector filter**
      (none / polariser / red).
- [x] An **empty arena** with no live flies, plus **one fly-sized object with fine detail** (a dead fly is
      ideal) for camera focus (step 3).
- [x] The arena's **marker dots** on the machined rim (a few dark marks drawn at irregular angles on the
      rim; step 6 finds them). If the arena has none, see [No marker lines](#step-6-arena-edges).
- [x] About **30–45 minutes**. The automatic part of a real-rig run on 2026-11-30 took 22 minutes
      (10:51–11:13), of which ~4 min was the projector cooling wait, ~5 min the uniformity sweep and
      ~9 min uniformity verification + refinement.

!!! safety "Safety and data"
    - **No live flies in the arena.** Calibration shows bright full-white fields for minutes. Live flies
      also walk over the measured dots (the held-out check tolerates at most 1 % of its dots missing or
      off by more than 0.3 mm, about 7 of 708; more fail it).
    - **Remove the focus object after step 3** (recommended; the software tolerates a speck on a few
      dots, but not more).
    - **Do not look into the projector** while it shows white fields.
    - The wizard **never deletes or modifies** a calibration. Saving stores a new entry in the
      [calibration store](calibrations.md); *Activate* makes it the one runs use from the next run (it
      does not edit `config.yaml`). A run that has already started keeps its own copy of the calibration
      it started with.
    - **Heat:** bright white fields warm the projector, which grows and shifts the image by ~0.1 mm.
      The wizard handles this itself: before registration it shows black and **waits until the projector
      has cooled** (up to 4 minutes, countdown on screen). Do not skip it by restarting the step.

??? tech "Under the hood"
    The cooling wait is `CalibrationEngine.wait_for_cool_projector()` (`calibration/procedure.py`): if a
    bright full field was shown within `cooldown_s` (240 s on the real rig, 0 on `SimulatedRig`), it shows
    black until that time has passed; it runs at the start of registration. Saving goes through
    `CalibrationStore.add()` (`calibration/store.py`), which never overwrites an entry and makes the new
    file read-only.

## The filters: which position when

Rig filters are turned **by hand**. The wizard tells you on each page, but here is the whole picture:

| Phase | Camera filter | Projector filter | IR backlight |
|---|---|---|---|
| Steps 1–3 (camera position, ROI, focus) | **IR** | any (projector is black) | **on** (wizard switches it) |
| Steps 4–8 (glare, projector focus, edges, registration, verification) | **polariser** | **polariser** | off (wizard switches it; it briefly turns it on to measure the coating edge and the radial-grid overlay) |
| Step 9 (uniformity) | **polariser** | **none** (as in experiments) | off |
| Experiments (step 11) | **IR** | **red** (red-only stimulation) or **none** | on |

!!! info "Why polarisers?"
    The projector lens reflects off the arena like a mirror into the camera (a bright **specular
    glare** spot). With a polariser on the projector and one on the camera, rotating them makes the
    glare disappear while the normal (diffuse) light stays visible. The camera must still **see the
    projected light**; that is why the IR filter is off for calibration.

??? tech "Under the hood"
    The software cannot see or move the filters; each page only switches what it controls on entering:
    the IR backlight (`rig.set_backlight()`, the Kasa plug when `hardware.ir_backlight.enabled`), the
    projector image and the camera exposure. The camera pages (`SetupPage`, `CameraPositionPage`,
    `CameraFocusPage`) switch the backlight on; `FilterPage`, `ProjectorFocusPage` and the manual arena
    page switch it off (`calibration/gui.py`). A wrong filter shows up as failed checks (e.g. no projected
    light seen), not as an error about the filter.

## The window

<figure markdown="span">
  [![Calibration wizard, setup page with numbered callouts](../assets/screenshots/calib/01_setup_ann.png){ loading=lazy width="900" }](../assets/screenshots/calib/01_setup_ann.png)
  <figcaption>Step 1, Setup (simulated rig). ① step list ② rig information ③ previous calibration file + Browse ④ Load previous values ⑤ live camera view ⑥ log ⑦ Back / Next. <i>Click the image to enlarge.</i></figcaption>
</figure>

1. **Step list.** Click a step to jump to it. A **✓** means the step is complete. The ✓ is only
   information: *Next* is never blocked, so you can move freely (steps that need earlier results tell
   you in the log, e.g. `measure first`).
2. **Instructions and controls** of the current step.
3. (Setup page) previous-calibration file field.
4. (Setup page) **Load previous values** button.
5. **Live view**: the camera image (or, on some pages, a result image with a yellow caption).
6. **Log**: everything the wizard does, with times. The same text is written to
   `calibration_<YYYYMMDD_HHMMSS>.log` in the calibration store's `logs/`
   (`/mnt/sda1/FlyCLOPS-rig/calibrations/logs/`; the first log line names the file), and a saved
   calibration keeps a copy as `<id>/wizard.log`. (A simulated session, i.e. `--simulate` or `--autotest`,
   also for `--verify`, `--edges` and `--uniformity` rehearsals, logs to `/tmp/flyclops-calibration-logs/`
   instead; nothing is written into the repository.) Send this file along when you report a problem.
7. **Back / Next.**

While something runs, a **busy dialog** dims the whole window: the task name, its live status,
a progress bar, the elapsed time and "(the wizard is locked while this runs)". Long tasks that can end
early (the stability test) have a **Stop** button. You cannot click anything else until it finishes.

??? tech "Under the hood"
    `CalibrationWindow` (`src/flyclopszero/calibration/gui.py`) holds the step list, one `Page` subclass per
    step, the live view and the log; it also owns the frameless `ProjectorWindow` (not created on a
    simulated rig). Measurements run in a `Worker` thread (a `QThread` that emits `done` or `failed` with a
    short traceback) behind a `BusyOverlay`, which blocks mouse and keyboard input to the whole window.
    The measuring logic itself is `CalibrationEngine` in `calibration/procedure.py`, on a `RealRig` or
    `SimulatedRig` (`calibration/rig.py`). Closing the window runs `shutdown()`: it waits up to 30 s for a
    running worker, sets the projector black and releases the camera.

---

## Step 1. Setup

<figure markdown="span">
  [![Setup page on the real rig](../assets/screenshots/calib_rig/01_setup.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/01_setup.png)
  <figcaption><b>Real rig, 2026-11-30.</b> Opening view with the IR backlight on and the projector dark; camera and projector sizes and the ROI offset of the active calibration. The previous calibration file is pre-filled; <b>Load previous values</b> was pressed (log: <code>loaded previous values … projector, camera</code>). <i>Click the image to enlarge.</i></figcaption>
</figure>


What the wizard does on entering: projector **black**, IR backlight **on**, camera at the **experiment
exposure** (that recorded in the active calibration; `config.yaml` only as a fallback for a file that does not record one).

**What to do**

1. Check the rig information line: `Camera: 2048x2048  Projector: 1280x800`, the current camera ROI
   offset, and `IR backlight: on (positioning/focus); switched off for the projector steps`.
   If it says `IR backlight: not controlled`, the Kasa plug is disabled in `config.yaml`
   (`hardware.ir_backlight`); switch the backlight by hand when the wizard asks.
2. Optional: the field holds the **active calibration** (or the one given with `--previous`: a store id or a file).
   **Load previous values** copies its arena circles (and legacy markers, if any) as starting values.
   Usually not needed: every later step measures them again.
3. Press **Next**.

**What good looks like:** live view shows the IR-backlit arena (grey disc in a lighter ring).

**If it fails:** a black live view means no camera frames or the backlight is off; a log line
`no previous calibration file` just means the field was empty.

??? tech "Under the hood"
    `SetupPage.enter` → `CalibrationEngine.show_white(0)`, `rig.set_backlight(True)`,
    `use_experiment_exposure()` (`camera.exposure_us`). `load_previous` reads the attrs
    `projector_arena_center/radius`, `camera_arena_center/radius` and the dataset `camera_markers`.
    Command-line options of `scripts/calibrate.py`: `--simulate`, `--previous ID|F`, `--out F`,
    `--exposure-us US` (initial camera exposure), `--autotest DIR`, `--verify`, `--calibration ID|F`,
    `--manual-arena`, `--uniformity`, `--edges`, `--smoke DIR` (real rig: screenshot the filter page
    and the visibility check, then quit). See [Command line](../reference/cli.md).

## Step 2. Camera position & ROI

**Physical state:** camera filter **IR**. The wizard switches the IR backlight **on**, the projector
black, and the camera to the **full sensor** (2472 × 2064 px).

<figure markdown="span">
  [![Camera position page on the real rig](../assets/screenshots/calib_rig/02a_position.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/02a_position.png)
  <figcaption><b>Real rig, 2026-11-30.</b> Full-sensor live view of the real IR-backlit arena: green = detected arena edge, cyan = proposed 2048² ROI, orange line = arena offset from the sensor centre; experiment exposure set automatically (log: <code>experiment exposure 8832 us (median 143, target 143)</code>). <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![After Set ROI on arena, real rig](../assets/screenshots/calib_rig/02b_roi_set.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/02b_roi_set.png)
  <figcaption><b>Real rig, 2026-11-30.</b> After <b>Set ROI on arena</b>: log <code>camera ROI 2048x2048+260+8</code> — the same ROI as the active calibration, so the camera has not moved. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Camera position page, arena off-centre](../assets/screenshots/calib/02a_position_ann.png){ loading=lazy width="900" }](../assets/screenshots/calib/02a_position_ann.png)
  <figcaption>Arena 8.7 mm left of the sensor centre (orange). ① offset readout ② Experiment auto exposure (IR) ③ Set ROI on arena ④ detected arena edge (green) ⑤ the 2048² ROI it would get (cyan) ⑥ sensor centre (white cross) with the red arrow from the arena centre ⑦ log: experiment exposure. <i>Click the image to enlarge.</i></figcaption>
</figure>

1. **Offset readout**: `arena offset from sensor centre: x … mm, y … mm`, then the arena radius in px,
   µm per px, and the ROI margin (`(fits)` or `(DOES NOT FIT: move camera)`).
   Colour: **green** = ROI fits and offset < 3 mm; **orange** = fits but off-centre; **red** = does not fit.
2. **Experiment auto exposure (IR)**: re-measures the **experiment exposure** (it also runs automatically
   when you enter the page).
3. **Set ROI on arena**: picks the 2048 × 2048 region centred on the arena.
4. Green circle: arena edge found in the live image (updated about twice a second).
5. Cyan square: the ROI.
6. White cross = sensor centre; red arrow = from arena centre to sensor centre (hidden when the offset is under 0.5 mm).
7. Log.

**What to do**

1. Turn the camera filter to **IR**.
2. Wait for the log line `experiment exposure … us (median …, target 143)`.
3. Move the camera (swing / height) until the arrow disappears and the readout turns green.
   The sensor is only 16 px taller than the ROI, so the ROI can move just **±8 px vertically**:
   **vertical** centring must be done physically.
4. Press **Set ROI on arena**. The readout gets a green line `ROI set: 2048x2048+X+Y`, the view switches to
   the ROI and the step gets its ✓.

<figure markdown="span">
  [![Camera position page after Set ROI](../assets/screenshots/calib/02b_roi_set.png){ loading=lazy width="700" }](../assets/screenshots/calib/02b_roi_set.png)
  <figcaption>After <b>Set ROI on arena</b>: offset x +0.0 mm, y −0.1 mm (green), log <code>camera ROI 2048x2048+104+16</code>. <i>Click the image to enlarge.</i></figcaption>
</figure>



**What good looks like:** green readout, `(fits)`, ROI margin a few tens of px or more; real rig
2026-11-30: `camera ROI 2048x2048+260+8`, experiment exposure 8091 µs (median 144, target 143).

**If it fails**

| Message | Meaning / fix |
|---|---|
| `arena edge not found — check IR backlight / exposure` (red) | Backlight off or camera filter not on IR; press **Experiment auto exposure (IR)**. |
| `(DOES NOT FIT: move camera)` | The arena does not fit in a 2048² ROI at this camera position: move the camera. |
| Log `WARNING experiment exposure capped at 9200 us (frame-rate limit) with median … < target …: IR backlight dimmer than usual, or camera filter not on IR?` | The backlit arena is too dark even at the longest exposure that keeps ~108 fps. Check filter and backlight. |
| `ERROR: arena edge not found` after Set ROI | As above. |

!!! warning "ROI guard and the Back button"
    Once an ROI is set, **leaving this page (Next or Back) always restores it** (log
    `camera ROI restored to …`). Every geometry step and **Save** refuse to run if the camera is not on
    the chosen ROI, with an error ending in `(go back to step 2 and press 'Set ROI on arena')`.
    (On 2026-11-27 going Back to step 2 silently left the camera on the full sensor; this guard
    exists because of that.)

??? tech "Under the hood"
    `CameraPositionPage.enter` → `full_sensor()` + `estimate_experiment_exposure()`:
    `auto_exposure_scene(target_median=camera.ir_target_level` (143), `hi_us=camera.max_exposure_us` (9200)`)`
    iterates on the median of the brightest 80 % of a 4×-downsampled frame (≤ 10 iterations, stop within
    ±8 grey levels). Live edge detection: `legacy_method.detect_arena_edge` on a 4× downscaled frame every
    6th tick (720 radial rays, strongest radial step, RANSAC circle). `position_from_circle` gives offset,
    ROI offsets (snapped to the sensor's ROI increments), margin and `slack_px`. **Set ROI** →
    `camera_position()` (2-frame average) → `apply_roi(center, radius)`: sets the ROI, updates
    `cam_cfg` (later stored with the calibration), stores the circle as the provisional arena/coating circle,
    `report["roi"]`. Leave → `restore_roi()`; geometry steps call `require_roi()`.
    The two exposures are explained in [Calibration internals](../technical/calibration.md#two-exposures).

## Step 3. Camera focus

**Physical state:** camera filter **IR**, IR backlight on (wizard), projector black (wizard).

<figure markdown="span">
  [![Camera focus page](../assets/screenshots/calib/03_camera_focus_ann.png){ loading=lazy width="900" }](../assets/screenshots/calib/03_camera_focus_ann.png)
  <figcaption>① sharpness readout ② history bar (sparkline) ③ Reset best ④ the clicked object (cyan box) ⑤ zoomed inset. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Camera focus page, real fly](../assets/screenshots/calib_real/03_camera_focus.png){ loading=lazy width="900" }](../assets/screenshots/calib_real/03_camera_focus.png)
  <figcaption><b>With the real camera image:</b> a real fly has been clicked (small cyan box); the zoomed inset top-left shows it large. Turn the focus ring until the sharpness number stops rising and the bar reaches its best; the fly's outline and wings should look crisp, as here. (The wizard fed with a real IR camera frame — 2026-02-12, 3 flies — placed on the sensor at the ROI it was recorded with; the area outside that ROI is shown dark.) <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Real flies under IR](../assets/real/real_flies_ir.png){ loading=lazy width="900" }](../assets/real/real_flies_ir.png)
  <figcaption><b>On the real rig:</b> what sharply focused flies look like through the IR filter (real 2026-02-12 recording, 3 OrcoCsChr females). Each fly is a dark, crisp ~30×12 px ellipse; you can make out the wings. If the edges look soft or doubled, keep turning the focus ring. <i>Click the image to enlarge.</i></figcaption>
</figure>

**What to do**

1. Put a fly-sized object with fine detail (a dead fly) in the arena, preferably near the middle.
2. **Click it** in the live view. A cyan box appears and a zoomed copy is shown top-left.
3. Slowly turn the **camera focus ring** through the sharpest point and back to it. The readout shows
   `sharpness S (P% of best B)`; the best value is remembered.
4. Stop when you are back at **≥ 95 %** of the best (green). Press **Reset best** to start over (e.g.
   after clicking another object).
5. Remove the object, then **Next**.

**What good looks like:** green, ~100 % of best, the legs are crisp in the inset. The step gets ✓
above 95 %.

**If it fails:** red/orange means you are past the best point: turn back. A number that jumps around:
the object moved (a live fly!) or is too small; click again.

??? tech "Under the hood"
    `CalibrationEngine.focus_score`: variance of the 3×3 Laplacian divided by mean² (× 1000) in a 120 px
    box around the click, so it does not depend on exposure. `Smoother(8)`: rolling median of 8 ticks
    (70 ms timer); the best is only updated once the window is full. Colours: > 95 % green, > 70 %
    orange. Recorded in `quality["camera_focus"]` (saved in the file's `quality` attr).

## Step 4. Filters & glare

**Physical state:** switch **both** filters to **polariser**. The wizard switches the IR backlight
**off** and shows a **white field** (White level %).

<figure markdown="span">
  [![Filters & glare page on the real rig, before Auto exposure](../assets/screenshots/calib_rig/04a_glare.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/04a_glare.png)
  <figcaption><b>Real rig, 2026-11-30.</b> Entering the page with both polarisers in place: the projector shows a white field. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Filters & glare page on the real rig, after Auto exposure](../assets/screenshots/calib_rig/04b_exposed.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/04b_exposed.png)
  <figcaption><b>Real rig, 2026-11-30.</b> After <b>Auto exposure</b>: exposure 16.72 ms (exactly one projector frame), median lit level 177, <b>hotspot ratio 1.03</b> and <b>saturated 0.01 %</b> in green — no glare. This is what a good polariser setting looks like; the dark rectangles around the edge are the rim marker lines. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Filters page with glare](../assets/screenshots/calib/04a_glare.png){ loading=lazy width="700" }](../assets/screenshots/calib/04a_glare.png)
  <figcaption>Glare not yet removed: the specular reflection of the projector lens saturates the camera (pixels ≥ 250 painted <b>red</b>), hotspot ratio 1.48, 6.9 % saturated (orange). The busy dialog shows Auto exposure running. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Filters page, glare removed](../assets/screenshots/calib/04b_exposed_ann.png){ loading=lazy width="900" }](../assets/screenshots/calib/04b_exposed_ann.png)
  <figcaption>Glare removed and exposed. ① <code>hotspot ratio 1.07  saturated 0.00%</code> (green) ② p99 / median lit level and the hotspot history ③ Exposure (ms) ④ White level % ⑤ Auto exposure ⑥ Check projector visibility ⑦ log: <code>calibration exposure 16720 us (1.00 projector frames)</code>. <i>Click the image to enlarge.</i></figcaption>
</figure>

**What to do**

1. Set the camera filter and the projector filter to **polariser**.
2. **Auto exposure** runs by itself the first time you open the page. It sets the **calibration
   exposure**: deliberately bright, and a whole number of projector frames long (16.72 ms per frame at
   59.81 Hz), so the image does not flicker. It is used only for projector measurements, never for
   experiments.
3. **Rotate the polariser(s)** until no red pixels remain and the **hotspot ratio** is as low as
   possible (green below 1.5). The small bar under the numbers shows its recent history, so you can see
   whether a turn helped.
4. Press **Auto exposure** again.
5. Press **Check projector visibility**. Log: `projector visibility: white-black p90 = N grey levels (OK)`.

**What good looks like:** hotspot ratio < 1.5, saturated 0.00 %, exposure ≈ 16.72 ms
(`1.00 projector frames`), visibility well above 20 (real rig: 180 grey levels). The step gets ✓ when
fewer than 1 % of pixels are saturated.

**If it fails**

| What you see | Fix |
|---|---|
| Red text `over-exposed (N% saturated) — press Auto exposure` | Press **Auto exposure**. |
| Log `calibration exposure 501588 us (30.00 projector frames), median lit level ~2` (seen on the real rig, 2026-11-30) | The camera does not see the projector: camera filter still on **IR**, projector off/black, or lens cap. Fix and press Auto exposure again. |
| Log `WARNING one projector frame (16720 us) over-exposes (predicted median 450); using 6428 us, captures may flicker - reduce light (polariser angle)` (also real, same day) | Too much light even for one frame: rotate a polariser to dim, then Auto exposure again (the real operator got 16720 µs on the next try). |
| `projector visibility: … (TOO LOW - filters?)` (below 20) | Camera filter on IR, or the polarisers are crossed so tightly that nothing gets through. |
| Hotspot ratio stays orange/red | Keep rotating; both polarisers matter. If a spot remains, uniformity (step 9) can still exclude it as glare. |

You can also type an exposure into **Exposure (ms)**; it is remembered for all projector steps.
**White level %** (5–100) dims the white field.

??? tech "Under the hood"
    `glare_metrics` on a 4× subsampled frame: `saturated_pct` (≥ 250), `median_lit` (median of the brighter
    half), `hotspot_ratio` = max of a σ = 15 px Gaussian blur / median_lit, `p99`.
    `auto_exposure(target_median=180, max_level=225)`: up to 10 multiplicative iterations to bring the
    median lit level within ±8 of 180, then snapped to `n` whole projector frames (`frame_us = 1e6 /
    display.refresh_hz`), reducing `n` while the predicted median exceeds 225; if even one frame predicts
    > 240 it keeps the free exposure and warns. Stored as `calibration_exposure_us`.
    `visibility()`: 90th percentile of (white − black) capture. Why whole frames: see
    [Calibration internals](../technical/calibration.md#two-exposures).

## Step 5. Projector focus

**Physical state:** both filters still **polariser**, backlight off (wizard). The projector shows a fine
white grid.

<figure markdown="span">
  [![Projector focus page on the real rig](../assets/screenshots/calib_rig/05_projector_focus.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/05_projector_focus.png)
  <figcaption><b>Real rig, 2026-11-30.</b> The projected focus grid seen through the camera, with the steady 1 s median sharpness (here 638 = 100 % of best). Turn the projector focus until this number is at its maximum. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Projector focus page at best focus](../assets/screenshots/calib/05c_projector_focus_best_ann.png){ loading=lazy width="900" }](../assets/screenshots/calib/05c_projector_focus_best_ann.png)
  <figcaption>① <code>grid sharpness 12859 (100% of best 12859)</code> (green) ② smoothing note and steadiness, history bar ③ grid step (px) ④ Reset best ⑤ the grid as the camera sees it. <i>Click the image to enlarge.</i></figcaption>
</figure>

**What to do**

1. Turn the **projector focus** slowly through the sharpest point. The meter is a rolling median
   (the page says "1 s median"), so pause briefly after each turn.
2. Return to the best point: **≥ 95 %** (✓), green above 97 %.
3. `steady` means the reading is stable; `flicker ±N%` means it is fluctuating (wait, or check the
   exposure is a whole number of frames, step 4).
4. **grid step (px)** changes the grid spacing (default 20; 5–100). **Reset best** restarts the best value.

<figure markdown="span">
  [![Projector focus past best](../assets/screenshots/calib/05b_projector_focus_past_best.png){ loading=lazy width="600" }](../assets/screenshots/calib/05b_projector_focus_past_best.png)
  <figcaption>Turned too far: <code>grid sharpness 6529 (51% of best 12859)</code> in red. Turn back. <i>Click the image to enlarge.</i></figcaption>
</figure>

!!! note "Right after opening the page"
    Until the meter has collected its first window of frames the best value is still 0, so the
    percentage can show a meaningless huge number for a moment. Wait a second.

??? tech "Under the hood"
    `grid_image(step)` (legacy focus pattern, 1 px lines). Score: `projector_focus_score` = `focus_score`
    in a box of ± 0.6 × arena radius around the camera arena centre (with no camera arena circle yet, i.e.
    before **Set ROI on arena** in step 2 or **Load previous values**: ± 0.3 × the smaller image side around the image centre).
    `Smoother(30)`: median of 30 ticks; spread = (p90 − p10)/median, `steady` below 3 %. Green > 97 %,
    orange > 80 %, ✓ > 95 %. Stored in `quality["projector_focus"]`.

## Step 6. Arena edges

This step measures the **two arena circles**. Understanding them matters:

<figure markdown="span">
  [![Arena edges, unwrapped rim on the real rig](../assets/screenshots/calib_rig/06a_rim_unwrapped.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/06a_rim_unwrapped.png)
  <figcaption><b>Real rig, 2026-11-30.</b> The whole rim unwrapped into 4 strips of 90° (projector lit). The black blobs are the operator's marker dots on the machined rim; the orange line is the coating edge. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Arena edges after Find marks, real rig](../assets/screenshots/calib_rig/06b_rim_marks_found.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/06b_rim_marks_found.png)
  <figcaption><b>Real rig, 2026-11-30.</b> After <b>Find marks (automatic)</b>: a red cross on each of the 10 marker dots (log: <code>rim marks: 10 found (1 off-circle dropped)</code>). Check each cross sits on a dot centre before pressing Fit. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Arena edges after Fit, real rig](../assets/screenshots/calib_rig/06_arena_edges.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/06_arena_edges.png)
  <figcaption><b>Real rig, 2026-11-30.</b> After <b>Fit machined rim</b>: log <code>machined rim: … r 968.1 px (0.07747 mm/px), fit RMS 0.234 mm over 10 points; coating edge at 72.60 mm, centre offset 0.19 mm</code>. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  ![Machined rim versus coating edge](../assets/figures/arena_two_circles.png){ loading=lazy width="689" }
  <figcaption>The two circles. The arena is machined, with a sprayed, non-diffuse coating that is a little smaller than the machined edge.</figcaption>
</figure>

<figure markdown="span">
  [![Real rim and coating circles](../assets/real/real_arena_two_circles.png){ loading=lazy width="900" }](../assets/real/real_arena_two_circles.png)
  <figcaption><b>On the real rig</b> (calibration of 2026-11-30, overlaid on a real IR frame): the machined rim (green, fitted to the operator's 10 marker points, cyan) is r = 968.1 px = 75.0 mm; the coating edge (orange, dashed) is r = 937.1 px = 72.6 mm. Right: zoom on one marker line — the rim fit passes through the pen mark, the coating edge sits ~2.4 mm inside. <i>Click the image to enlarge.</i></figcaption>
</figure>

| | **Machined rim** (green) | **Coating edge** (orange) |
|---|---|---|
| What it is | The machined edge of the arena; the operator's **marker dots** are on it | The edge of the sprayed coating; the edge the IR backlight shows |
| Seen with | Projector lit, backlight off | IR backlight |
| Defines | `rig.arena_radius_mm` (75 mm): **mm scale, centre, tracking area** | **Stimulus mask** (stimuli are clipped to it) and the per-run **arena check** |
| Measured by | You: **Find marks**, check, **Fit** | Automatically |
| Real rig (2026-11-30) | r 968.1 px (0.07747 mm/px), 10 marks, fit RMS 0.232 mm | 72.60 mm, centre 0.19 mm from the rim's |

If the IR edge were used as the 75 mm circle, every distance would be ~3 % wrong; that is why the rim is
measured separately.

**Physical state:** both filters **polariser**. On entering, the wizard briefly turns the **backlight on**
(coating edge), then **off** with the projector **white** (rim image). No action needed.

<figure markdown="span">
  [![Arena edges page after Find marks](../assets/screenshots/calib/06b_rim_marks_found.png){ loading=lazy width="900" }](../assets/screenshots/calib/06b_rim_marks_found.png)
  <figcaption>After <b>Find marks (automatic)</b>: 6 red crosses, one per marker dot, on the <b>unwrapped rim</b>. Not fitted yet (no green line). <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Arena edges page after Fit](../assets/screenshots/calib/06_arena_edges_ann.png){ loading=lazy width="900" }](../assets/screenshots/calib/06_arena_edges_ann.png)
  <figcaption>After <b>Fit machined rim</b>. ① readout ② Find marks (automatic) ③ Fit machined rim ④ Clear clicks ⑤ Re-measure (IR coating edge + rim image) ⑥ No marker lines: use the coating edge as the arena ⑦ Arena (machined) radius (mm) ⑧ coating edge (orange, straight) ⑨ a found mark (red cross) ⑩ fitted machined rim (green) ⑪ angle labels (degrees, cyan). <i>Click the image to enlarge.</i></figcaption>
</figure>

**How to read the unwrapped rim:** the whole circumference is cut into **4 strips of 90°**, stacked top to
bottom (0–90°, 90–180°, 180–270°, 270–360°). Within a strip the angle runs **left → right** (cyan labels
every 15°), and the **radius runs downward** (down = outward), magnified 2.5×. The bright band at the top
of each strip is the coating; the orange line is the coating edge.

**What to do**

1. Wait for the rim view (log `coating edge (IR): center …, r … px, N edge points`).
2. Press **Find marks (automatic)**. Log: `rim marks: N found`.
3. Check every **red cross sits on the centre of a dark dot**. The dot's centre marks the machined edge.
    - Missing dot: **left-click its centre** to add it.
    - Wrong cross: **right-click** removes the **last** point (undo).
    - **Clear clicks** removes all points.
4. Check **Arena (machined) radius (mm)** = the real rim radius (75.00 on this rig).
5. Press **Fit machined rim**. The readout shows a green line
   `machined rim: r … px → … mm/px, fit RMS … mm` and `coating edge at … mm (rim 75 mm), centres … mm apart`.

**What good looks like:** at least 4 points spread round the rim (real rig: 10), fit RMS a few tenths of a
mm or less, coating edge 1–3 mm inside the rim, centres a fraction of a mm apart, green line through all
the crosses.

**If it fails**

| Message | Fix |
|---|---|
| `click at least 4 rim markers` | Add points (or the arena needs more marker dots). |
| `markers must be spread around the rim (largest gap between clicks N deg > 200 deg)` | Points are all on one side: add points on the other side. |
| `ERROR: coating (IR) edge not found: IR backlight on? camera filter?` | Backlight not switching (check the plug) or filter; press **Re-measure (IR coating edge + rim image)**. |
| Log `WARNING coating edge is elliptical (axis ratio …): camera tilted?` | The camera looks at the arena at an angle. Note it; level the camera when convenient. |
| Log `coating edge, projector-lit vs IR: centre shift … mm  WARNING centre shift > 0.1 mm: the filter changes the image geometry` | The image moves between filter positions; check the filter sits flat and tight. |
| A cross on a scratch or a speck, not a dot | Right-click to remove it (only if it was the last one), or **Clear clicks** and click the dots yourself. |
| Editing after a fit | Any click after **Fit** discards the fit: press **Fit** again. |

!!! warning "No marker lines on the arena?"
    **No marker lines: use the coating edge as the arena** makes the coating edge the 75 mm circle. The
    log says `WARNING arena radius now refers to the coating edge, not the machined rim`. Your mm scale
    is then ~3 % off. Use only as a stop-gap; mark the rim and re-measure with `--edges`.

??? tech "Under the hood"
    `EdgesPage.measure` → `ir_coating_edge(n_frames=12)` (backlight on, experiment exposure, per-pixel
    max over 12 frames so flies vanish, `detect_arena_edge(polarity=+1, r_expect=previous, window_px=40)`;
    ellipse axis ratio < 0.995 warns) then `capture_rim_image()` (backlight off, white, calibration
    exposure, mean of 6 frames; also re-detects the coating edge in this lighting with polarity −1 and logs
    the shift). `rim_mosaic()`: annulus −25…+75 px around the coating edge, 4 strips, radius × 2.5,
    contrast-stretched (p1–p99.5). `find_rim_marks()`: dark pixels relative to a per-radius median
    background × a per-angle gain (10° bins), threshold max(15, 12 % of background), close (35 px), weighted
    centroids, components below weight 600 dropped, points > 1.2 mm off the best-fit circle dropped
    iteratively. `set_machined_edge()`: ≥ 4 points, largest angular gap ≤ 200°, algebraic circle fit;
    the machined circle becomes `arena_center_px/arena_radius_px`, the coating circle
    `coating_center_px/coating_radius_px`. Details: [Calibration internals](../technical/calibration.md#the-two-arena-circles).

## Step 7. Pattern registration

Fully automatic. **Physical state:** both filters **polariser**, backlight off (wizard).

<figure markdown="span">
  [![Pattern registration done, real rig](../assets/screenshots/calib_rig/07_registration.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/07_registration.png)
  <figcaption><b>Real rig, 2026-11-30.</b> Finished registration: the projector cooled first (<code>cooling: … s left</code> every 30 s, ~4 min after the bright pages), then <code>AprilTag found</code>, chessboard 361 corners (H_refined RMS 0.33 projector px) and <b>661/661 dense dots measured</b> out to 70.3 mm. All three items green. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Registration page](../assets/screenshots/calib/07_registration_ann.png){ loading=lazy width="900" }](../assets/screenshots/calib/07_registration_ann.png)
  <figcaption>① result: <code>projector arena ✓ chessboard ✓ dense dots ✓</code>, projector arena, H_refined RMS, <code>dense dots: 661/661 measured, out to 72.3 mm</code> ② Run ③ Also legacy 18 markers (comparison only) ④ every third measured dot (cyan crosses) over the dot image. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Real dense dots](../assets/real/real_dense_dots.png){ loading=lazy width="900" }](../assets/real/real_dense_dots.png)
  <figcaption><b>On the real rig:</b> the 657 dense dots of the 2026-11-30 map (661 measured, 4 rejected as outliers by the map fit), in the camera (left, on a real IR frame) and where the projector drew them (right). Colour = distance from the centre. Dots must reach the coating edge (orange) all the way round; a gap means glare, exposure or focus trouble in that sector. <i>Click the image to enlarge.</i></figcaption>
</figure>

**What to do**

1. Press **Run**. Leave the rig alone (do not touch, bump or shade it).
2. If bright white fields were shown in the last 4 minutes (steps 4–6 do that), the projector first shows
   **black** and the busy dialog counts down:
   `Projector cooling before registration: N s left (projector shows black)`. The log shows
   `cooling: N s left` every 30 s.
   Real rig 2026-11-30: `projector cooling after bright fields: waiting 226 s before registration`.
3. Then three automatic stages (shown in the busy dialog):
    1. `Registration 1/3: projector arena (AprilTag + coating edge)`: a square AprilTag is projected
       and found; the coating edge from step 6 is mapped into projector pixels.
    2. `Registration 2/3: chessboard`: a 20 × 20 chessboard refines the mapping.
    3. `Registration 3/3: dense dots`: about 650 dots, every 5 mm, out to 2.5 mm inside the coating
       edge, are projected and each is measured.

Leave **Also legacy 18 markers** unticked (it adds the old method's markers for comparison only).

**What good looks like:** all three ✓, `dense dots: 661/661 measured`, out to ~70–72 mm, no orange
`edge gaps at … deg` line. Real rig: H_refined RMS 0.35 projector px, 661/661 dots, out to 70.3 mm.

**If it fails**

| Message | Fix |
|---|---|
| `ERROR: AprilTag not detected in the camera image (filters? exposure? focus?)` | Check filters (both polariser), exposure (step 4), focus (step 5). |
| `ERROR: chessboard not detected` | Same checks; glare over the board. |
| `ERROR: dense dots missing near the coating edge (beyond … mm): gaps [start, width] deg [[a, w], …] (> 10 deg); glare / exposure / focus there - fix and re-run registration` | Near the edge at those angles the dots were not seen. Look at that part of the arena: glare, a shadow, dirt, a fly, the focus at the edge. Fix and press **Run** again. |
| Log `WARNING many dense dots missing: glare / exposure / focus?` | Fewer than 80 % of the dots found. |
| `ERROR: camera ROI is … but the calibration ROI is …` | ROI guard: go back to step 2, **Set ROI on arena**. |

??? tech "Under the hood"
    `CalibrationEngine.register()`: `_invalidate_maps()` (no stale verification can reach Save),
    `wait_for_cool_projector()` (every image shown is watched; mean drive ≥ 0.6 counts as bright;
    `cooldown_s` = 240, 0 on the simulator), `bootstrap_projector_circle()` (skipped if the manual arena
    page set the circle), optional `markers_image()` + `detect_markers_auto()`, `run_chessboard()` →
    `H_refined`, `run_dense_dots()` (edge-coverage gate: no gap > 10° among dots within 4 mm of the coating
    edge). Algorithms: [Calibration internals](../technical/calibration.md#registration).

## Step 8. Maps & verification

**Physical state:** unchanged (both polariser). The wizard briefly turns the backlight on for the radial
grid overlay.

<figure markdown="span">
  [![Maps & verification on the real rig](../assets/screenshots/calib_rig/08a_verification_heldout.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/08a_verification_heldout.png)
  <figcaption><b>Real rig, 2026-11-30.</b> <b>VERIFIED</b>: dense map from 658 dots (cross-validated error 0.016 mm); held-out lattice RMS 0.022 mm, p95 0.033 mm, 708/708 dots; radial grid RMS 0.037 mm; multi-scale chessboards 18/19 boards, RMS 0.066 mm. The view shows each held-out dot's error ×50 (yellow &lt; 0.05 mm). <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Radial grid on the real rig](../assets/screenshots/calib_rig/08b_radial.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/08b_radial.png)
  <figcaption><b>Real rig, 2026-11-30.</b> <b>show radial</b>: rings every 5 mm and spokes every 30°, projected (magenta) vs intended (green) over the real IR arena, errors ×20 (yellow arrows). Magenta and green coincide everywhere: RMS 0.037 mm. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Multi-scale chessboards on the real rig](../assets/screenshots/calib_rig/08c_chessboards.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/08c_chessboards.png)
  <figcaption><b>Real rig, 2026-11-30.</b> <b>show chessboards</b>: the 19 boards from centre to edge, measured corner errors as arrows (green small, red large); 18/19 boards passed. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Maps and verification page, held-out lattice](../assets/screenshots/calib/08a_verification_heldout_ann.png){ loading=lazy width="900" }](../assets/screenshots/calib/08a_verification_heldout_ann.png)
  <figcaption>① <b>VERIFIED</b> ② one line per check (PASS / FAIL / CHECK) ③ Build map &amp; verify ④ show held-out / show radial / show chessboards ⑤ also build legacy maps ⑥ Stability test ⑦ held-out lattice result (error arrows × 50). <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  ![Real projector grid in camera space](../assets/real/real_projector_grid_in_camera.png){ loading=lazy width="640" }
  <figcaption><b>On the real rig:</b> what the map does. Every 40th projector row (blue) and column (pink), sent through the real <code>proj_to_cam</code> map and drawn on a real IR frame. The lines bow at the top and bottom: that is the projector's real keystone/lens distortion, which the map undoes so that a circle in arena millimetres lands as a circle on the floor.</figcaption>
</figure>

**What to do**

1. Press **Build map & verify** (about 10–30 s).
2. Read the heading: **VERIFIED** (green) or **NOT VERIFIED** (red).
3. Look at each result picture with the three **show** buttons.

The lines in the result:

| Line starts with | Meaning | Pass |
|---|---|---|
| `dense map` | How well the map predicts dots it was not fitted on | (info; real rig 0.016 mm) |
| `PASS/FAIL held-out lattice` | A **new set of dots**, half-way between the fitted ones, projected through the map: the stimulus position error everywhere | RMS ≤ 0.1 mm, p95 ≤ 0.2 mm, and at most 1 % of dots missing or worse than 0.3 mm |
| `PASS/FAIL radial grid` | Rings every 5 mm and spokes every 30°, projected and measured | RMS ≤ 0.15 mm, p95 ≤ 0.3 mm, edge ring offset within ±0.15 mm |
| `PASS/CHECK multi-scale chessboards` | 19 boards from centre to edge | Advisory: CHECK (orange) does not fail the calibration; usually a focus hint |
| `centred chessboard` | One large board in the middle | (info) |
| `projector arena re-derived` | The automatic projector circle was refined | (info) |

The full text of each line:

- `dense map: N dots, cross-validated error X mm`
- `PASS/FAIL held-out lattice: RMS …, p95 …, max … at (x, y) mm (n/N dots, k missing, out to R mm); of which shift …, scale …, rotation …, remainder …`
- `PASS/FAIL radial grid: RMS … (rings …, spokes …), p95 …, ring 1 mm inside the coating edge … mm (n=…)`
- `PASS/CHECK multi-scale chessboards: n/19 boards, … corners, RMS …`
- `centred chessboard: RMS …, max …`
- `projector arena re-derived from the coating edge through the map (moved N px)`

<figure markdown="span">
  [![Radial grid result](../assets/screenshots/calib/08b_radial.png){ loading=lazy width="700" }](../assets/screenshots/calib/08b_radial.png)
  <figcaption><b>show radial</b>: the projected grid over the IR-backlit arena, intended lines in green, measured ring errors as arrows × 20 (yellow under 0.3 mm, red above). <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Multi-scale chessboards result](../assets/screenshots/calib/08c_chessboards.png){ loading=lazy width="700" }](../assets/screenshots/calib/08c_chessboards.png)
  <figcaption><b>show chessboards</b>: corner errors × 50 (green under 0.05 mm, red above). The arrows are magnified 50×: a 0.1 mm error is drawn as a 5 mm (≈ 65 camera px) arrow, so red arrows here are still small errors. <i>Click the image to enlarge.</i></figcaption>
</figure>

**What good looks like:** VERIFIED; held-out RMS a few hundredths of a mm (real rig 2026-11-30:
0.022 mm, p95 0.035, 708/708 dots); radial RMS ~0.03–0.04 mm; mostly yellow arrows.

**If it fails**

- **NOT VERIFIED** with the held-out lattice failing near one place (`max … at (x, y) mm`): look there for
  dust, a fly, glare. Clean, then go back to **step 7** and **Run** again, then **Build map & verify**.
- `held-out lattice not visible (filters / exposure?)` or `radial grid not visible (filters / exposure?)`:
  filters or exposure changed since step 4.
- `ring 1 mm inside the coating edge NOT MEASURED (lines too faint: projector focus / exposure?)`: refocus (step 5).
- A large **scale** or **rotation** part in the held-out line: the projector image drifted (heat, focus
  ring touched) between registration and verification. Re-run step 7.
- `WARNING multi-scale chessboards outside tolerance (map passed): check projector focus`: not a failure; recheck focus if convenient.

!!! example "Stability test (optional, for diagnosing drift)"
    **Stability test**: minutes (1–240, default 20), load between checks (**white between checks** = heat
    load like the calibration's own white fields, or **dark between checks**), **Start** / **Stop**. It keeps
    this map fixed and re-measures the held-out lattice every 30 s, then plots RMS, |shift|, scale and
    rotation at the rim, and remainder against time. Rows go to `stability_<stamp>.csv` in the calibration
    store's `logs/`.
    You do not need it for a normal calibration.

The checkbox **also build legacy maps (comparison only; not saved as the calibration)** adds the old
FlyProjection maps to the comparison lines.

??? tech "Under the hood"
    `VerifyPage.run_` → `build_maps()` (`fit_dense`: thin-plate spline with smoothing chosen by 5-fold
    cross-validation, outlier dots rejected, map `dense`), `verify()` (centred AA chessboard),
    `verify_all()` (`heldout_check`, `radial_grid_check`, `multiboard_check`; `pass` = held-out **and**
    radial) and `adopt_derived_projector_circle()` (only if the chosen map's chessboard RMS ≤ 0.5 mm).
    The step's ✓ = suite passed. Full thresholds and simulator floors:
    [Calibration internals](../technical/calibration.md#verification-suite).

## Step 9. Illumination uniformity

!!! user "Why this step exists"
    The projector shines from the side, so one side of the arena gets more light. Experiments ask for
    "red at 50 %" and expect the **same** 50 % everywhere. This step measures the unevenness at many
    brightness levels and builds a correction that dims the bright parts. Details in plain words and in
    full: [Illumination uniformity](../technical/uniformity.md).

**Physical state:** switch the **projector filter to none** now (as in experiments). Camera stays on
**polariser**. Backlight off (wizard).

<figure markdown="span">
  [![Uniformity measurement in progress, real rig](../assets/screenshots/calib_rig/09b_uniformity_measuring.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/09b_uniformity_measuring.png)
  <figcaption><b>Real rig, 2026-11-30.</b> <b>Measure</b> running: the projector steps through every colour at 19 drive levels from 4 % to 100 %; the progress bar fills over about 3 minutes (dim levels need long exposures: up to 32 projector frames). <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Uniformity page after Verify correction, real rig](../assets/screenshots/calib_rig/09_uniformity.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/09_uniformity.png)
  <figcaption><b>Real rig, 2026-11-30.</b> After <b>Measure</b> and <b>Verify correction</b>. Top row: the brightness pattern <b>before</b> correction (CV red 2.4 %, green 1.9 %, blue 1.6 %; red = brighter than the median, blue = darker; the black outline is the specular glare spot, filled in). Bottom row: <b>after</b> correction, CV 0.3 % in every colour. The verdict here is red: <b>NOT uniform at every level: Refine</b>, because blue's pattern changes with drive level (1.1 %). What to do then is <b>Refine correction</b> (see below). These numbers illustrate the page; they are not the active calibration's correction (nothing was saved). <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Uniformity page, verified](../assets/screenshots/calib/09_uniformity_ann.png){ loading=lazy width="900" }](../assets/screenshots/calib/09_uniformity_ann.png)
  <figcaption>① frames per level / smoothing (mm) / target percentile ② Measure ③ Verify correction ④ Refine correction (closed loop, ~3 rounds) ⑤ Glare map A / Glare map B ⑥ Include correction in calibration ⑦ progress ⑧ verdict and per-colour numbers ⑨ before (relative brightness per colour, CV) ⑩ after correction ⑪ colour scale (blue darker than median, red brighter). <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  ![Real gain map](../assets/figures/uniformity_gain_map.png){ loading=lazy width="900" }
  <figcaption><b>On the real rig:</b> the brightness pattern measured by the uniformity step and the correction (gain) map stored in the active calibration. The off-axis projector lights one side more; the gain dims the bright side so every part of the arena gets the same light. Details: <a href="../../technical/uniformity/">Illumination uniformity</a>.</figcaption>
</figure>

**What to do**

1. Projector filter → **none**.
2. Optional, if glare remains (a bright compact spot): press **Glare map A (current polariser angle)**,
   rotate the **camera** polariser about 20–30°, press **Glare map B (after rotating the CAMERA polariser ~20-30 deg)**,
   rotate it **back** (check on step 4 that the hotspot is low again). Log:
   `glare map (two polariser angles): N% of the arena changes with the angle -> excluded from the flat-field`.
   Without this, compact spots more than 3 % above the smooth fall-off are treated as glare automatically.
3. Leave the settings at their defaults (**frames per level** 10, **smoothing (mm)** 3.00, **target
   percentile** 2.00) and press **Measure**. It sweeps red, green and blue from 4 % to 100 % drive
   (19 levels each); dim levels get long exposures. Real rig: about 5 minutes.
4. Press **Verify correction** (2–6 minutes on the real rig). It projects corrected fields at 100/75/50/25/10 % and
   gradients across the arena, and measures what is left.
5. If the heading says **NOT uniform at every level: Refine**, press **Refine correction (closed loop, ~3 rounds)**.
   It repeats verify + adjust up to 3 times and keeps the best round.
6. Keep **Include correction in calibration** ticked (untick only to save a calibration without flat-field).

**What good looks like:** heading **VERIFIED at all levels** (green); each colour line reads e.g.
`red: uncorrected CV 2.4%, min/max 0.91; response down to 4%` then
`corrected CV: 100% 0.34%, 75% …` all green, `gradient …%` green and
`stray light 2.6% of full (not correctable)`. The "after" maps are nearly white.

Pass criteria: CV (spread of brightness across the arena) **≤ 1 %** at 25–100 % drive, **≤ 2 %** at 10 %,
gradients **≤ 1.5 %** (judged from 50 % drive up; **blue ≤ 2 %** for now: its pattern changes with drive level on this projector, a known open item).

<figure markdown="span">
  [![Uniformity page with glare map and a failing level](../assets/screenshots/calib/09c_uniformity_glare_fail.png){ loading=lazy width="900" }](../assets/screenshots/calib/09c_uniformity_glare_fail.png)
  <figcaption>With a two-angle glare map: the black outline is the glare region, excluded and filled in on both rows. Here green 75 % is 1.07 % (red), so the heading says <b>NOT uniform at every level: Refine</b>. <i>Click the image to enlarge.</i></figcaption>
</figure>

**If it fails**

| What you see | Fix |
|---|---|
| `NOT uniform at every level: Refine` | Press **Refine**. If it still fails by a little, you may save anyway; the failure is recorded in the file and `--verify` will show it. Later re-measure with `--uniformity`. |
| Red `pattern changes with level (N%)` on a colour (log `WARNING: the brightness pattern changes with the drive level`, see below) | The projector changes its light pattern with brightness. Turn off "dynamic"/"eco"/BrilliantColor-type picture modes in the projector menu and **Measure** again. (Real rig 2026-11-30: blue, 1.08 % at 60 %.) |
| `ERROR: camera saturated on … even at 1/8 of the base exposure; fix glare / polariser angle` | Glare or too much light: rotate polarisers, use the glare map. |
| Log `uniformity: … needs a sub-frame exposure (… us); averaging … frames against flicker` | Normal with the projector filter removed (very bright). |
| `measure first` | Press **Measure** before Verify/Refine. |

The full "pattern changes" log line reads:
`WARNING: the brightness pattern changes with the drive level: one response table cannot flatten every level; … (projector picture modes such as dynamic contrast / BrilliantColor off?)`.

This step is optional (✓ by default): you can save without it, but the strip, surround, gradient and
grating experiments rely on it.

??? tech "Under the hood"
    `measure_uniformity` → `uniformity.measure` (`SWEEP_LEVELS`, `FieldCapture` with whole-frame exposure
    sweep up to 32 frames, `reject_glare`, response table, separability check `TOL_SEPARABLE` 1 %, gain
    `target / s`), `verify_uniformity` → `uniformity.verify` + `assess` (`TOL_CV` 0.01, `TOL_CV_DIM` 0.02,
    `TOL_GRADIENT_CV` 0.015, `GRADIENT_MIN_DRIVE` 0.5), `refine_uniformity(iterations=3)` → `refine_gain`.
    Glare A/B: `glare_capture` → `glare_from_polariser_pair` (A/B ratio departs > 3 % from its median).
    The analysed area ends 1.5 mm inside the coating edge. Everything: [Illumination uniformity](../technical/uniformity.md).

## Step 10. Save

<figure markdown="span">
  [![Save page on the real rig](../assets/screenshots/calib_rig/10_save.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/10_save.png)
  <figcaption><b>Real rig, 2026-11-30.</b> The Save page: the calibration is stored in the calibration store (its own folder, with this session's log). <b>Activate (experiments use it)</b> is <b>ticked by default</b> on the real rig: Save then makes it the active calibration (with its camera ROI and exposure); unticked, it is kept as a <i>candidate</i> that you can activate later with <code>scripts/calibrations.py activate ID</code>. <b>activate anyway</b> is only for a calibration whose verification did not pass. (Nothing was saved for this screenshot.) <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Save page](../assets/screenshots/calib/10_save_ann.png){ loading=lazy width="900" }](../assets/screenshots/calib/10_save_ann.png)
  <figcaption>① notes ② Activate (now labelled <i>Activate (experiments use it)</i>) ③ activate anyway (verification suite did not pass) ④ Save ⑤ result. (Simulated rig: Activate is unticked and disabled.) <i>Click the image to enlarge.</i></figcaption>
</figure>

**What to do**

1. Type **notes**: filter angles, anything unusual (e.g. "blue 75 % failed after refine"). They are
   stored with the calibration (`scripts/calibrations.py list` shows them).
2. Keep **Activate (experiments use it)** ticked (default on the real rig) so the next run uses the new
   calibration.
3. Press **Save**. Green `saved /mnt/sda1/FlyCLOPS-rig/calibrations/<id>/calibration.h5`.

What **Save** does:

- stores the calibration in the [calibration store](calibrations.md) as a new entry of kind `full`, id
  `<YYYYMMDD-HHMMSS>-full`: its folder holds `calibration.h5` (read-only from then on) and this session's
  log as `wizard.log`;
- with **Activate**, the entry becomes the **active** calibration (the previous one becomes
  `superseded`); without it, it is kept as a `candidate` (activate it later with
  `scripts/calibrations.py activate ID`);
- the camera ROI from step 2 and the **experiment exposure** are stored **with the calibration**; runs
  take them from it. `config.yaml` is **not** edited.

The log confirms, e.g.
`camera ROI 2048x2048+260+8, experiment exposure 8091 us: stored with the calibration (runs take them from it)`,
then `stored as <id> (ACTIVE: experiments use it now)` and `saved …/<id>/calibration.h5`.

**If it fails**

| Message (log) | Fix |
|---|---|
| `save failed: not activated: the verification suite did not pass (or was not run). Save without activating, or tick 'activate anyway'` | Run step 8 until VERIFIED. If you must, save without Activate, or tick **activate anyway** (you take responsibility; note why). |
| `save failed: camera ROI is … but the calibration ROI is …` | ROI guard: step 2, Set ROI. |
| `save failed: camera arena centre … is implausible …; redo the camera arena step` | The arena circle is far from the image centre: redo steps 2 and 6. |

??? tech "Under the hood"
    `CalibrationEngine.save()` builds a `Calibration` (map `self.maps[self.method]` = `dense`, machined
    circle as arena, coating circle, flat-field if *Include correction* is ticked) and writes it with
    `save_calibration` plus many attrs (exposures, ROI offsets, homographies, `quality`, `verification`,
    `report`, uniformity metrics) and datasets (`dense_*_dots`, `machined_edge_points`, `proj_to_cam_<method>`,
    `uniformity_profile`, `uniformity_glare_mask`). The file is written to the store's `.incoming/` and
    moved into its entry by `_store_result` → `CalibrationStore.add` (`calibration/store.py`).
    `--out F` saves to `F` instead (still stored). File format: [Calibration internals](../technical/calibration.md#file-format).

## Step 11. Back to experiment mode

<figure markdown="span">
  [![Back to experiment mode, real rig](../assets/screenshots/calib_rig/11_finish.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/11_finish.png)
  <figcaption><b>Real rig, 2026-11-30.</b> The closing checklist: camera filter to IR, projector filter to red or none, then <b>IR backlight on</b>. <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![After IR backlight on, real rig](../assets/screenshots/calib_rig/11b_finish_ir_on.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/11b_finish_ir_on.png)
  <figcaption><b>Real rig, 2026-11-30.</b> After <b>IR backlight on</b>: the live view shows the backlit arena again (log <code>IR backlight on: ok</code>). <i>Click the image to enlarge.</i></figcaption>
</figure>

<figure markdown="span">
  [![Finish page](../assets/screenshots/calib/11_finish_ann.png){ loading=lazy width="800" }](../assets/screenshots/calib/11_finish_ann.png)
  <figcaption>① IR backlight on ② Close. <i>Click the image to enlarge.</i></figcaption>
</figure>

**What to do**

1. Camera filter → **IR**.
2. Projector filter → **red** (red-only stimulation) or **none**, whichever the next experiments need.
3. Press **IR backlight on** (log `IR backlight on: ok`). The camera goes back to the experiment exposure;
   check the live view shows the backlit arena.
4. **Close**. The projector goes black and the camera is released.

Then, if the calibration was activated, a quick sanity check before the next real run is a good habit:
`scripts/calibrate.py --verify` ([Verifying a calibration](verify-calibration.md)) or at least a test run.

??? tech "Under the hood"
    `FinishPage` (`calibration/gui.py`) sets the projector black on entering. **IR backlight on** calls
    `rig.set_backlight(True)` (logs `ok`, or `not controlled` when there is no plug) and
    `CalibrationEngine.use_experiment_exposure()`. **Close** closes the window, which runs
    `CalibrationWindow.shutdown()` (projector black, projector window closed, `rig.close()` releases the
    camera, log file closed). The filters are not checked by software.

---

## Re-measuring only part of a calibration

Both modes start from the **active** calibration (or `--calibration ID|FILE`), never change it, and
store the result as a **new** entry in the [calibration store](calibrations.md) whose `parent` is the
calibration it started from: kind `edges` or `ff`. With **Activate (experiments use it)** it becomes the
active one; otherwise it is a `candidate`.

=== "Arena edges only: `--edges`"

    ```bash
    python scripts/calibrate.py --edges
    ```
    Pages: `1. Verify: setup` → `2. Filters & glare` → `3. Arena edges` → `4. Save arena edges`.
    Do steps 4 and 6 as above. **Save** stores a new `<YYYYMMDD-HHMMSS>-edges` entry with the new
    machined rim (arena circle, scale) and coating edge (mask, arena check); the maps are unchanged.

    <figure markdown="span">
      [![Save arena edges page](../assets/screenshots/calib/e4_edges_save.png){ loading=lazy width="800" }](../assets/screenshots/calib/e4_edges_save.png)
      <figcaption>Save arena edges: Activate (now labelled <i>Activate (experiments use it)</i>), activate anyway (ROI differs or the coating edge moved > 1 mm), Save, Close. <i>Click the image to enlarge.</i></figcaption>
    </figure>

    Activation is refused (`not activated: … coating edge moved N mm vs the calibration (> 1 mm: re-run the full calibration)`)
    if the camera ROI differs from the calibration's or the coating edge moved more than 1 mm: then the
    maps are probably stale too, so do a full calibration.

=== "Flat-field only: `--uniformity`"

    ```bash
    python scripts/calibrate.py --uniformity
    ```
    Pages: `1. Verify: setup` → `2. Filters & glare` → `3. Illumination uniformity` → `4. Save flat-field`.
    Filters as for step 9 (projector **none**, camera polariser). Measure, Verify (required before saving:
    `verify the correction first`), Refine if needed, then **Save**: a new `<YYYYMMDD-HHMMSS>-ff` entry
    (maps and edges unchanged). The real rig's active calibration `20261130-115414-ff` (parent
    `20261130-111311-full`) was made this way.

    <figure markdown="span">
      [![Save flat-field page](../assets/screenshots/calib_rig/u4_uniformity_save.png){ loading=lazy width="900" }](../assets/screenshots/calib_rig/u4_uniformity_save.png)
      <figcaption><b>Real rig, 2026-11-30.</b> Save flat-field: <b>Activate (experiments use it)</b> is ticked by default, then
      <b>Save</b> stores a new <code>-ff</code> calibration (nothing was saved for this screenshot), <b>Close</b>. <i>Click the image to enlarge.</i></figcaption>
    </figure>

??? tech "Under the hood"
    Page lists `EDGE_PAGES` and `UNIFORMITY_PAGES` in `calibration/gui.py`; saving is
    `CalibrationEngine.save_edges()` / `save_uniformity()` in `calibration/procedure.py`. Both copy the
    source file (a stored source is read-only, so `shutil.copyfile`) and change only their part:

    - **edges**: attrs `arena_center_px`/`arena_radius_px` (machined rim, also `camera_arena_*`),
      `coating_center_px`/`coating_radius_px`, `arena_definition`, dataset `machined_edge_points`, the
      projector circle derived from the maps, and an `edges_update` note. Activation is refused when the
      ROI differs or the coating centre or radius moved > 1 mm (in the old calibration's mm), unless
      *activate anyway* is ticked.
    - **ff**: replaces `flatfield_gain`, `flatfield_response`, `uniformity_profile`,
      `uniformity_glare_mask` and the `uniformity_*` attrs (an old `flatfield_gamma` attr is removed).
      Refused with `measure uniformity first` / `verify the correction first`.

    Both set `source_file` and are stored by `_store_result()` with kind `edges` / `ff`; the parent is
    found in the store by the source file's sha1.

## Manual projector arena (fallback): `--manual-arena`

The projector-space arena circle is normally found automatically (AprilTag, step 7). If that ever fails,
start the wizard with `--manual-arena`: an extra page **Projector arena** appears before Arena edges
(all later steps shift by one number).

<figure markdown="span">
  [![Manual projector arena page](../assets/screenshots/calib/06m_manual_arena_ann.png){ loading=lazy width="900" }](../assets/screenshots/calib/06m_manual_arena_ann.png)
  <figcaption>① centre x / centre y / radius (projector px) ② Auto: from the physical arena edge ③ result <code>auto: centre (…), r … px — check the ring on the dish rim by eye</code> ④ Filled ⑤ projector preview (click = move centre, scroll = radius) ⑥ the camera's view of the projected ring. <i>Click the image to enlarge.</i></figcaption>
</figure>

1. Press **Auto: from the physical arena edge** first; then **look at the arena itself**: the projected ring
   should sit on the dish rim all the way round.
2. If not (or Auto failed), align it by hand: click in the small **projector preview** to move the centre,
   scroll to change the radius; fine-tune with the spin boxes or the keyboard (**arrow keys** move 1 px,
   ++shift++ + arrow 10 px, ++plus++ / ++minus++ change the radius). **Filled** lights the whole disc, which
   makes the edge easier to judge.
3. A circle set by hand is kept by registration (it is not re-bootstrapped); it is still re-derived
   from the maps after verification.

??? tech "Under the hood"
    `ProjectorArenaPage` (`calibration/gui.py`) is inserted before `EdgesPage` when `--manual-arena` is
    given. **Auto** runs `CalibrationEngine.bootstrap_projector_circle()`: it projects an AprilTag in the
    projector centre, takes the coarse camera→projector homography and maps the coating edge (else the
    physical edge) into projector pixels. Editing the circle by hand sets
    `report["projector_arena_source"] = "manual"`, so registration only re-runs the AprilTag instead of
    bootstrapping the circle again. After the maps pass verification,
    `adopt_derived_projector_circle()` replaces it with the coating edge mapped through the chosen map.

## Rehearse on a simulated rig (training)

```bash
python scripts/calibrate.py --simulate                       # whole wizard, no hardware
python scripts/calibrate.py --simulate --out /tmp/try.h5    # choose where the result goes
```

What the simulated rig has:

- the real sensor size, an off-centre arena, and defocus you can "fix";
- projector distortion, off-axis fall-off, the real projector's response curve and
  polariser-dependent glare;
- no heat, so no cooling wait.

Physical actions are not simulated:

- **Set ROI** alone centres the arena;
- the camera image starts slightly out of focus and stays so (you cannot turn a simulated focus ring);
- filter changes are not needed.

Where the results go:

- A simulated calibration is saved with `_sim` in its name and is **never activated** (the
  *Activate* boxes on the Save, Save arena edges and Save flat-field pages are disabled).
- It **never enters the calibration store**: without `--out` it goes to a temp folder,
  `/tmp/flyclops-calibrations-sim/`.
- The same holds for `--edges` and `--uniformity` rehearsals (log
  `simulated rig: saved, never activated` if activation was requested).
- The session log goes to `/tmp/flyclops-calibration-logs/`.

`--autotest DIR` drives every page automatically on the simulated rig and saves screenshots to `DIR` (it
is part of the test suite); most screenshots on this page come from it.

??? tech "Under the hood"
    `--simulate` or `--autotest` builds a `SimulatedRig` (`calibration/rig.py`) instead of `RealRig`: a
    2472×2064 sensor with a 2048×2048 ROI, the arena off-centre, projector distortion, off-axis fall-off,
    the projector response shape measured on the real rig (2026-11-28), and glare; `scripts/calibrate.py`
    starts it with `glare_angle=35.0` and `cam_defocus=2.5`. No projector window is opened and no store is
    used (`CalibrationWindow.store = None`), so `CalibrationEngine._out_path()` writes to
    `<tmp>/flyclops-calibrations-sim/` (or `--out`) and `_store_result()` never activates.

## Troubleshooting quick list

- A step's button does nothing: look at the **log** (errors start with `ERROR:`), or the wizard is busy (`busy`).
- Everything projector-related fails after a pause: someone turned a filter; recheck step 4.
- The calibration verified but runs report `arena_check` warnings: see [Focus, live view & arena check](focus-live-view.md) and [Troubleshooting](troubleshooting.md).

??? tech "Under the hood: errors, busy and the log"
    - Every step's work runs in a `Worker` thread started by `CalibrationWindow.run()`
      (`src/flyclopszero/calibration/gui.py`) behind the busy overlay, with Back/Next disabled. A second
      request while it runs only logs `busy`; an exception ends the busy state and logs `ERROR: <message>`
      plus a 3-frame traceback, and the page stays open so the step can be repeated.
    - The same log goes to `<rig.state_dir>/calibrations/logs/calibration_<YYYYmmdd_HHMMSS>.log`
      (simulated: `<tmp>/flyclops-calibration-logs/`); the entry the session saves gets a copy as `wizard.log`.
    - Projector checks that cannot see their pattern say so: `held-out lattice not visible (filters / exposure?)`,
      `radial grid not visible (filters / exposure?)`, `AprilTag not detected in the camera image (filters? exposure? focus?)`
      (`calibration/procedure.py`).
    - Geometry steps refuse with `camera ROI is … but the calibration ROI is …` when the camera is not on the
      chosen ROI (`CalibrationEngine.require_roi`): go back to step 2 and press *Set ROI on arena*.
    - The in-run `arena_check` is `_check_arena()` in `processes/tracker_process.py`, run once after
      `tracker.arena_check_frames` (300) frames; it warns when the coating-edge centre or radius differs from the
      calibration by more than 1 mm.

## See also

- [Verifying a calibration](verify-calibration.md): `--verify`, the report, older tools
- [Managing calibrations](calibrations.md): the calibration store, statuses, `scripts/calibrations.py`
- [Calibration internals](../technical/calibration.md): maps, algorithms, thresholds, file format
- [Illumination uniformity](../technical/uniformity.md): the flat-field model
- [Focus, live view & arena check](focus-live-view.md)
- [Renderer stage](../technical/renderer.md): how the calibration is used at run time
- [Configuration keys](../reference/configuration.md): `rig.state_dir`, `rig.calibration`, `camera.*`, `display.flatfield`, `display.dither`
- [Command line](../reference/cli.md)
- [Troubleshooting](troubleshooting.md)
- [Legacy FlyProjection](../legacy-flyprojection.md): the original calibration procedure
