# io

!!! user "In plain words"
    The two small pieces of lab hardware the computer switches by itself: the **IR backlight** (on a Kasa smart plug)
    that lets the camera see the flies, and the **LED panel** (driven by a Raspberry Pi called `flyprojection-server`).
    A run turns the backlight on at the start (and, by default, off at the end) and sets the LED panel to the colour
    in the configuration. If the backlight does not switch on, the run refuses to start; if the LED panel cannot be
    reached, the run continues with a warning.

!!! tech "Overview"
    | Module | Purpose | Key names |
    |---|---|---|
    | `io.power` | Kasa smart plug via python-kasa, with timeouts and read-back verification (legacy shelled out to `kasa --host IP on` and never checked). `set(on)` returns `True` only if the read-back state matches. | `KasaPlug` (`state`, `set`) |
    | `io.led` | WS2812B LED panel client, legacy `WS2812B_LEDController` protocol over TCP (network byte order: setup `!III (0, rows, cols)`, image `!II (1, nbytes)` + RGB bytes, pattern `!II (2, code)`). `LEDClient.py` on the Pi is a persistent server that blanks the panel when a connection closes. `connect_or_start` starts it over SSH (key login, `sudo -n`, detached; log `~/LEDClient.log` on the Pi) if it is not running. | `LEDPanel` (`connect`, `connect_or_start`, `fill`, `send_image`, `test_pattern`, `radial`, `stripes`, `close`), `remote_start_command`, `start_remote_client` |

    Both are used from `run.session.setup_hardware` / `teardown_hardware` (only for `camera.type: basler`). A
    backlight failure raises unless `hardware.ir_backlight.required: false`; `off_at_end` controls the switch-off. The
    plug also from `calibration.rig.RealRig.set_backlight`. Keys: `hardware:` in
    [Configuration keys](../configuration.md#hardware). Measured on the real rig (2026-11-30): LED server start +
    connect + blank in 1.5 s.

!!! safety "Safety"
    Every function in this package acts on real hardware on the lab network. Do not call them from tests or
    examples. Switching the backlight during a run ruins the tracking background; switching it during projector
    calibration steps spoils the measurement (those steps force it off).

::: flyclopszero.io.power

::: flyclopszero.io.led

## See also

- [The rig, part by part](../../user-guide/rig.md).
- [run](run.md) (`setup_hardware`), [Supervisor & shutdown](../../technical/supervisor.md).
- [Troubleshooting](../../user-guide/troubleshooting.md).
