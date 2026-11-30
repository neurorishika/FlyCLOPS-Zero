"""WS2812B LED panel client (legacy ``WS2812B_LEDController`` protocol).

The panel is driven by ``LEDClient.py`` on ``flyprojection-server`` (a Raspberry Pi). It is
a persistent server: it serves one connection after another and blanks the panel when a
connection closes. If it is not running, :meth:`LEDPanel.connect_or_start` starts it over
SSH (key login, ``sudo -n``) detached from the SSH session, as legacy's
``start_LED_client.sh`` did in a terminal, and leaves it running for the next runs.
Protocol (network byte order):
    setup  : !III (0, rows, cols)
    image  : !II  (1, nbytes) + rows*cols*3 uint8 RGB
    pattern: !II  (2, code)    1 = rgb_sweep, 2 = rainbow_sweep
"""

from __future__ import annotations

import logging
import socket
import struct
import subprocess
import time
from typing import Callable, Optional, Sequence

import numpy as np

log = logging.getLogger("io.led")


def remote_start_command(host: str, user: str, client_dir: str) -> list:
    """SSH command that starts LEDClient.py detached (survives the SSH session; output in
    ``~/LEDClient.log`` on the server). A second copy would just fail to bind the port."""
    # `cd || exit` first: `cd && cmd &` would background a subshell that keeps SSH's
    # stdout open, so ssh would not return until the client exits
    remote = (f"cd {client_dir} || exit 1; setsid nohup sudo -n python3 -u LEDClient.py "
              "> ~/LEDClient.log 2>&1 < /dev/null & echo started")
    return ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", f"{user}@{host}" if user else host, remote]


def start_remote_client(host: str, user: str, client_dir: str, timeout: float = 15.0) -> str:
    """Start LEDClient.py on the server over SSH (see :func:`remote_start_command`).

    :returns: ``''`` on success, else a short error message; never raises.
    """
    try:
        r = subprocess.run(remote_start_command(host, user, client_dir), capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"ssh failed: {e}"
    if r.returncode != 0 or "started" not in r.stdout:
        return f"ssh exit {r.returncode}: {(r.stderr or r.stdout).strip()[-300:]}"
    return ""


class LEDPanel:
    """TCP client for the LED panel server (``rows`` x ``cols`` RGB pixels) at ``host:port``.

    Send methods return False (rather than raise) when not connected.
    """

    def __init__(self, host: str = "flyprojection-server", port: int = 65432, rows: int = 64, cols: int = 8, timeout: float = 3.0):
        self.host, self.port, self.rows, self.cols, self.timeout = host, port, rows, cols, timeout
        self.sock: Optional[socket.socket] = None

    def connect(self, quiet: bool = False) -> bool:
        """Connect and send the setup message; False (warning logged unless ``quiet``) on failure."""
        try:
            s = socket.create_connection((self.host, self.port), timeout=self.timeout)
            s.sendall(struct.pack("!III", 0, self.rows, self.cols))
            self.sock = s
            log.info("connected to LED client %s:%d (%dx%d)", self.host, self.port, self.rows, self.cols)
            return True
        except OSError as e:
            if not quiet:
                log.warning("LED client %s:%d unavailable: %s", self.host, self.port, e)
            self.sock = None
            return False

    def connect_or_start(self, start: Optional[Callable[[], str]] = None, wait_s: float = 15.0) -> str:
        """Connect; if the client is not running, call ``start()`` (returns '' or an error,
        e.g. :func:`start_remote_client`) and retry until ``wait_s``.
        Returns 'connected' | 'started' | 'unavailable: <reason>'."""
        if self.connect():
            return "connected"
        if start is None:
            return "unavailable: client not running (autostart off)"
        log.info("LED client not running on %s; starting it", self.host)
        err = start()
        if err:
            return f"unavailable: could not start the client ({err})"
        deadline = time.monotonic() + wait_s
        while time.monotonic() < deadline:  # importing numpy/rpi_ws281x on the Pi takes a few s
            time.sleep(0.5)
            if self.connect(quiet=True):
                return "started"
        return f"unavailable: client started but not listening after {wait_s:.0f} s (see ~/LEDClient.log on {self.host})"

    def send_image(self, image: np.ndarray) -> bool:
        """Show a ``(rows, cols, 3)`` RGB image (clipped to 0-255).

        :returns: True if sent; False if not connected or the send failed (logged).
        :raises ValueError: if the shape is wrong.
        """
        if self.sock is None:
            return False
        img = np.asarray(image)
        if img.shape != (self.rows, self.cols, 3):
            raise ValueError(f"image must be {(self.rows, self.cols, 3)}, got {img.shape}")
        data = np.clip(img, 0, 255).astype(np.uint8).tobytes()
        try:
            self.sock.sendall(struct.pack("!II", 1, len(data)) + data)
            return True
        except OSError as e:
            log.error("LED send failed: %s", e)
            return False

    def fill(self, color: Sequence[int]) -> bool:
        """Set every LED to one RGB ``color``; same result as :meth:`send_image`."""
        return self.send_image(np.broadcast_to(np.asarray(color, dtype=np.uint8), (self.rows, self.cols, 3)).copy())

    def test_pattern(self, name: str) -> bool:
        """Ask the server to run a built-in pattern (``rgb_sweep`` or ``rainbow_sweep``; other names send code 0).

        False if not connected; a socket error is not caught.
        """
        if self.sock is None:
            return False
        code = {"rgb_sweep": 1, "rainbow_sweep": 2}.get(name, 0)
        self.sock.sendall(struct.pack("!II", 2, code))
        return True

    def close(self) -> None:
        """Close the connection (the server then blanks the panel)."""
        if self.sock is not None:
            self.sock.close()
            self.sock = None

    # ---- vectorised pattern generators (legacy equivalents) ----
    def radial(self, center, ring_width: int, color1, color2) -> np.ndarray:
        """Concentric rings around ``center`` (row, col), ``ring_width`` LEDs wide, alternating
        ``color1`` / ``color2``; returns the image for :meth:`send_image`."""
        r, c = np.mgrid[0 : self.rows, 0 : self.cols]
        d = np.hypot(r - center[0], c - center[1]).astype(int)
        mask = (d // ring_width) % 2 == 0
        return np.where(mask[..., None], np.asarray(color1), np.asarray(color2)).astype(np.uint8)

    def stripes(self, width: int, color1, color2, orientation: str = "vertical") -> np.ndarray:
        """Stripes ``width`` LEDs wide alternating ``color1`` / ``color2`` (vertical: across
        columns, otherwise across rows); returns the image for :meth:`send_image`."""
        r, c = np.mgrid[0 : self.rows, 0 : self.cols]
        idx = c if orientation == "vertical" else r
        mask = (idx // width) % 2 == 0
        return np.where(mask[..., None], np.asarray(color1), np.asarray(color2)).astype(np.uint8)
