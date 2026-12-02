# Installation

!!! user "In plain words"
    On the rig PC everything is **already installed**. You only need this page if you set up a new
    computer, or if you want to check that the installation still works (step 4, "Check the
    installation"). Everything lives in one folder, `/mnt/sda1/Rishika/FlyCLOPS-Zero`, and uses one
    Python environment called **`flyclops-zero`**.

## What the rig PC has

!!! user "In plain words"
    The rig PC is a Linux computer with a strong NVIDIA graphics card. Besides the Python environment it needs
    the camera maker's software, a video encoder that uses the graphics card, and network access to the
    backlight plug and the LED-ring computer.

| Part | What it is for | On the rig PC (checked 2026-11-30) |
|---|---|---|
| Ubuntu 22.04 | operating system | Ubuntu 22.04.5 LTS |
| NVIDIA GPU + driver | draws the stimulus (OpenGL) and encodes the videos (NVENC) | RTX 6000 Ada, driver 595.99 |
| `ffmpeg` with NVENC | writes `camera.mp4` and `stimulus.mp4` with `h264_nvenc` | `/usr/local/bin/ffmpeg` |
| Basler pylon + `pypylon` ≥ 2 | talks to the camera | pypylon 4.2.0 |
| conda env `flyclops-zero` | Python 3.9 and all Python packages | `~/mambaforge/envs/flyclops-zero` |
| PySide2 | the windows (run console, calibration wizard, simulator) | 5.13.2 |
| moderngl | GPU renderer | 5.11.1 |
| python-kasa | switches the IR backlight plug | 0.7.7 |
| `h5clear` (HDF5 tools) | repairs a `data.h5` left open by a crash | `~/mambaforge/bin/h5clear` |
| SSH key for `flyprojection-server` | lets a run start the LED panel program on the Raspberry Pi | key login as user `flyprojection` |

??? tech "Under the hood: CPU layout and real-time limits"
    - The host is an i9-14900K: CPUs 0–15 are 8 P-cores (hyper-threaded pairs), 16–31 are 16 E-cores; the desktop is
      restricted to 0–15.
    - `config.yaml` `realtime.cpu_affinity` pins tracker (12–13) and renderer (14–15) to a whole P-core each, with
      `realtime.sched_fifo` priority 50; the other stages run on the E-cores. Edit or remove it on another machine.
    - SCHED_FIFO needs `ulimit -r` ≥ 50 for the user (99 on the rig). FIFO is refused for a stage pinned to one CPU.
    - Measured effect (replay, 14 CPU + memory hogs on 0–15): frame → flip p50/p95 24/36 ms with this layout vs
      139/301 ms without ([Performance](../technical/performance.md)).
    - Run data (`/mnt/sda1/FlyCLOPS-data/`) and the calibration store (`/mnt/sda1/FlyCLOPS-rig/calibrations/`) are on
      the same disk and backed up nightly.

## 1. The Python environment

The code is installed **editable**: Python runs the files in the repository directly, so a
change to the code takes effect the next time you start a program, with no reinstall.

```bash title="Activate the environment"
conda activate flyclops-zero
python --version          # Python 3.9.23
pip show flyclopszero     # check the install
```

`pip show flyclopszero` should print, among other lines:

```text
Name: flyclopszero
Version: 0.1.0
Location: /home/rutalab/mambaforge/envs/flyclops-zero/lib/python3.9/site-packages
Editable project location: /mnt/sda1/Rishika/FlyCLOPS-Zero
```

!!! tip "You don't have to activate anything"
    The launchers and the commands in these docs use the environment's Python directly
    (`~/mambaforge/envs/flyclops-zero/bin/python`). Every script changes to the repository folder
    by itself, so you can start it from anywhere.

??? tech "Under the hood: installing on a new machine"
    The package metadata is in `pyproject.toml` (Poetry; package `flyclopszero` from `src/`,
    Python `>=3.9,<3.11`). On a new machine:

    ```bash
    conda create -n flyclops-zero python=3.9
    conda activate flyclops-zero
    cd /mnt/sda1/Rishika/FlyCLOPS-Zero
    pip install -e .            # editable install of src/flyclopszero
    pip install pyside2 pytest  # GUI + tests (PySide2 is not listed in pyproject.toml)
    ```

    `pyproject.toml` lists the core dependencies: numpy, scipy, numba, opencv-python, h5py,
    pyyaml, msgpack, pyzmq, psutil, pypylon (≥2, for the zero-copy grab context manager),
    pygame, moderngl, python-kasa, apriltag, pandas, matplotlib; dev: pytest, jupyter.
    `processes/` and `scripts/` are not packages: scripts add `src/` to `sys.path` and `chdir` to
    the repository root themselves.

    The pylon runtime (Basler's SDK) and an ffmpeg build with `h264_nvenc` are system installs,
    not pip packages. Check NVENC with `ffmpeg -hide_banner -encoders | grep nvenc`.

## 2. Display set-up (projector)

The projector is a second screen of the PC, on the **DP-1** output. The renderer opens its
window at screen position `display.position` (`[0, 0]`) and syncs to the projector's refresh
(59.81 Hz).

!!! user "In plain words"
    The operator monitor and the projector are both screens of the same computer. The software
    must know which one is the projector, or the stimulus would appear on your monitor and the
    timing would be wrong. This is set once and you normally never change it.

??? tech "Under the hood"
    `configure_nvidia_env()` in `src/flyclopszero/projection/gl_renderer.py` sets, before the GL
    context exists:

    | variable | value | why |
    |---|---|---|
    | `__GL_SYNC_DISPLAY_DEVICE` | `display.sync_display` (`DP-1`) | vsync to the projector, not the monitor |
    | `__GL_SYNC_TO_VBLANK` | `1` | vsync on |
    | `__GL_MaxFramesAllowed` | `1` | no queued frames (latency) |
    | `__GL_YIELD` | `USLEEP` | don't spin a core while waiting |
    | `SDL_VIDEO_X11_NET_WM_BYPASS_COMPOSITOR` | `1` | bypass the compositor |

    Related keys: `display.position`, `display.fullscreen`, `display.refresh_hz`,
    `display.late_latch_ms` (5.0). See [Renderer stage](../technical/renderer.md) and
    [Configuration keys](../reference/configuration.md).

## 3. Network devices

| Device | Address (config key) | Needed for |
|---|---|---|
| Kasa smart plug (IR backlight) | `192.168.0.1` (`hardware.ir_backlight.host`) | every real run. If it cannot be switched on, the run **does not start** (`hardware.ir_backlight.required: true`). |
| Raspberry Pi `flyprojection-server` (LED panel) | `flyprojection-server:65432` (`hardware.led_panel.host`, `.port`) | optional: if it fails, the run continues with a warning. |

For the LED panel to start automatically, the rig PC must be able to log in to the Pi **with
an SSH key, without a password**, as user `flyprojection`, and that user must be allowed to run
`sudo` without a password (`sudo -n`). The program it starts is `LEDClient.py` in
`~/ws2812b_controller` on the Pi; its log is `~/LEDClient.log` on the Pi.

??? tech "Under the hood"
    `setup_hardware()` in `src/flyclopszero/run/session.py` switches the plug (`io/power.py`,
    `KasaPlug`) and connects the panel (`io/led.py`, `LEDPanel.connect_or_start`, with
    `start_remote_client` over ssh when `hardware.led_panel.autostart` is true). Both are
    **skipped for synthetic and replay cameras**, so test runs never touch the hardware.

## 4. Check the installation

Run the quick test suite. It needs **no hardware** (it uses a synthetic camera and a simulated
calibration rig) and takes about 1.5 minutes:

```bash
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
~/mambaforge/envs/flyclops-zero/bin/python -m pytest -q tests -m "not slow"
```

What "good" looks like: a line of dots, then a summary such as `126 passed, 6 deselected`
and no `failed`. (The 6 deselected are the slow tests.) The full suite, including the slow
calibration and simulator tests, takes about 4.5 minutes:

```bash
~/mambaforge/envs/flyclops-zero/bin/python -m pytest -q tests
```

!!! warning
    Don't run the tests while a real experiment is running: they use a lot of CPU, and CPU load
    causes missed projector frames.

!!! note "Calibration store"
    Runs use the calibration store `<rig.state_dir>/calibrations/` (`/mnt/sda1/FlyCLOPS-rig/calibrations/`
    on the rig; see [Managing calibrations](../user-guide/calibrations.md)). On a machine without it, runs
    refuse to start (`calibration: no calibration store at …`); for a test run there, pass a file with
    `--set rig.calibration=<file.h5>`.

??? tech "Under the hood"
    The `slow` marker is applied by name in `tests/conftest.py` (`SLOW`: the GUI autotest, the
    uniformity sweeps, the simulated calibration end-to-end, the dense registration and
    verification suite, the fly-model bake round trip).
    `conftest.py` also caps OpenBLAS/MKL threads at 4. See
    [Testing & fault matrix](../technical/testing.md).

## 5. Desktop shortcuts { #desktop-shortcuts }

!!! user "In plain words"
    Four icons on the desktop start everything a technician needs. Install them once with
    `./install_shortcuts.sh`, then double-click: **Experiments** for real runs, **Calibration**
    and **Verify** for the rig's calibration, **Simulator** to try any experiment with computer
    flies. Each opens a terminal (keep it open: it shows the log) and then the program's window.

<figure markdown="span">
  ![The four FlyCLOPS desktop shortcuts](../assets/screenshots/shortcuts_icons.png){ width="640" }
  <figcaption>The four shortcuts. The badge tells them apart: ▶ run, ⌖ calibrate, ✓ verify, SIM simulate.</figcaption>
</figure>

| Shortcut | Runs | Opens | Uses the rig? |
|---|---|---|---|
| **FlyCLOPS Experiments** | `run_experiments.sh` | the [run console](../user-guide/run-console.md) | yes (camera, projector, IR backlight, LED panel) |
| **FlyCLOPS Calibration** | `calibrate.sh` | the [calibration wizard](../user-guide/calibration-wizard.md) | yes |
| **FlyCLOPS Verify** | `calibrate.sh --verify` | the [calibration check](../user-guide/verify-calibration.md) | yes |
| **FlyCLOPS Simulator** | `simulate.sh` | the [experiment simulator](../user-guide/simulator.md#opening-the-simulator) | no: model flies only |

### Installing them

```bash
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
./install_shortcuts.sh                 # desktop icons + application-menu entries
./install_shortcuts.sh --menu-only     # only the application menu (Activities → search "FlyCLOPS")
./install_shortcuts.sh --desktop-only  # only the desktop icons
./install_shortcuts.sh --dry-run       # print what would be written, change nothing
./install_shortcuts.sh --uninstall     # remove the four shortcuts
```

1. Run the command once per user account. It prints one `installed …` line per shortcut.
2. On Ubuntu's desktop, a new icon may show a small warning sign. **Right-click it → Allow
   Launching** once. (The script already marks the icons as trusted; this is only needed if
   the desktop ignores that.)
3. **Moved the repository?** Run `./install_shortcuts.sh` again: the shortcuts contain the
   full path of the folder they were installed from. Installing again replaces them.

!!! tip "Which one do I click?"
    Daily experiments: **FlyCLOPS Experiments**. A warning from the arena check, or after a
    bump: **FlyCLOPS Verify**. After moving the camera, projector or arena: **FlyCLOPS
    Calibration**. Designing or checking an experiment before using real flies:
    **FlyCLOPS Simulator**.

### Starting them from a terminal

Each shortcut runs a launcher script; you can run the same scripts yourself, with extra
options passed straight through:

```bash
cd /mnt/sda1/Rishika/FlyCLOPS-Zero
./run_experiments.sh                          # run console
./run_experiments.sh --dataset NAME           # console with a dataset preselected
./run_experiments.sh --console --camera synthetic --headless   # rehearse without hardware
./calibrate.sh                                # full calibration
./calibrate.sh --verify                       # check the active calibration against the rig
./calibrate.sh --edges                        # re-measure only the arena edges
./simulate.sh                                 # simulator: pick an experiment
./simulate.sh strip/gradient_motion           # simulator window for one experiment
```

The rig launchers (`run_experiments.sh`, and `calibrate.sh`, which the Verify shortcut also uses):

1. look for Python at `~/mambaforge/envs/flyclops-zero/bin/python` (or `$FLYCLOPS_PYTHON`);
   if it is missing they print `Python not found at …` and wait for ++enter++;
2. **refuse to start if the camera is already in use**: if a calibration or experiment is
   already running they print `The camera is in use (a calibration or experiment is already
   running):` and the program that has it. Only one program can use the camera at a time.
   Simulated, replay, autotest and `--help` runs don't count;
3. run the program, and if it exits with an error, print the exit status and wait for ++enter++
   so you can read the message before the terminal closes.

`simulate.sh` does the same except step 2: the simulator never uses the camera, so it can be
open next to a calibration. Close it before a real run, because it uses CPU.

??? tech "Under the hood"
    - `install_shortcuts.sh` writes four freedesktop `.desktop` files (`FlyCLOPS-Experiments`,
      `-Calibration`, `-Verify`, `-Simulator`) to the desktop folder (`xdg-user-dir DESKTOP`) and to
      `${XDG_DATA_HOME:-~/.local/share}/applications`, makes them executable, marks the desktop copies
      `gio set … metadata::trusted true`, and runs `update-desktop-database` on the menu folder.
    - Each entry is `Exec=gnome-terminal --title="…" -- <repo>/<launcher> [args]`, with `Path=<repo>` and
      `Icon=<repo>/assets/icons/<name>.png`. Without gnome-terminal it falls back to
      `x-terminal-emulator`, then `xterm`, then `Terminal=true`. The repository path is taken from the
      script's own location, so the shortcuts follow the checkout they were installed from.
    - `--uninstall` removes only those four file names, and only if they mention FlyCLOPS.
    - Overrides (used by `tests/test_simulator.py::test_install_shortcuts`): `FLYCLOPS_DESKTOP_DIR`,
      `FLYCLOPS_APPS_DIR`, `FLYCLOPS_TERMINAL` (with `%TITLE%` for the window title).
    - The camera-busy check of the rig launchers is `pgrep -af "scripts/(calibrate|run_experiment)\.py"`,
      filtered to python processes and excluding `--camera synthetic|replay`, `--replay`, `--autotest`,
      `--simulate`, `--smoke`, `--help`. All launchers set `DISPLAY=:0` if unset.

## See also

- [Your first run (no hardware)](first-run.md)
- [The rig, part by part](../user-guide/rig.md)
- [Troubleshooting](../user-guide/troubleshooting.md)
- [Command line](../reference/cli.md)
- [Building these docs](../development/docs.md)
