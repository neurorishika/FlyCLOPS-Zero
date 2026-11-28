"""WS2812B LED panel client (legacy ``WS2812B_LEDController`` protocol).

The panel is driven by ``LEDClient.py`` on ``flyprojection-server`` (start it with
``ssh -t flyprojection@flyprojection-server "cd ws2812b_controller && sudo python3 LEDClient.py"``).
Protocol (network byte order):
    setup  : !III (0, rows, cols)
    image  : !II  (1, nbytes) + rows*cols*3 uint8 RGB
    pattern: !II  (2, code)    1 = rgb_sweep, 2 = rainbow_sweep
"""

from __future__ import annotations

import logging
import socket
import struct
from typing import Optional, Sequence

import numpy as np

log = logging.getLogger("io.led")


class LEDPanel:
    def __init__(self, host: str = "flyprojection-server", port: int = 65432, rows: int = 64, cols: int = 8, timeout: float = 3.0):
        self.host, self.port, self.rows, self.cols, self.timeout = host, port, rows, cols, timeout
        self.sock: Optional[socket.socket] = None

    def connect(self) -> bool:
        try:
            s = socket.create_connection((self.host, self.port), timeout=self.timeout)
            s.sendall(struct.pack("!III", 0, self.rows, self.cols))
            self.sock = s
            log.info("connected to LED client %s:%d (%dx%d)", self.host, self.port, self.rows, self.cols)
            return True
        except OSError as e:
            log.warning("LED client %s:%d unavailable: %s", self.host, self.port, e)
            self.sock = None
            return False

    def send_image(self, image: np.ndarray) -> bool:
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
        return self.send_image(np.broadcast_to(np.asarray(color, dtype=np.uint8), (self.rows, self.cols, 3)).copy())

    def test_pattern(self, name: str) -> bool:
        if self.sock is None:
            return False
        code = {"rgb_sweep": 1, "rainbow_sweep": 2}.get(name, 0)
        self.sock.sendall(struct.pack("!II", 2, code))
        return True

    def close(self) -> None:
        if self.sock is not None:
            self.sock.close()
            self.sock = None

    # ---- vectorised pattern generators (legacy equivalents) ----
    def radial(self, center, ring_width: int, color1, color2) -> np.ndarray:
        r, c = np.mgrid[0 : self.rows, 0 : self.cols]
        d = np.hypot(r - center[0], c - center[1]).astype(int)
        mask = (d // ring_width) % 2 == 0
        return np.where(mask[..., None], np.asarray(color1), np.asarray(color2)).astype(np.uint8)

    def stripes(self, width: int, color1, color2, orientation: str = "vertical") -> np.ndarray:
        r, c = np.mgrid[0 : self.rows, 0 : self.cols]
        idx = c if orientation == "vertical" else r
        mask = (idx // width) % 2 == 0
        return np.where(mask[..., None], np.asarray(color1), np.asarray(color2)).astype(np.uint8)
