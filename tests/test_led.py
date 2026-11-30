"""LED panel: connect, or start LEDClient.py (over SSH on the rig) and retry. Hardware-free:
a local fake client stands in for the Raspberry Pi."""

from __future__ import annotations

import socket
import struct
import threading

import numpy as np

from flyclopszero.io.led import LEDPanel, remote_start_command


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _fake_client(port: int, got: list, delay: float = 0.0) -> threading.Thread:
    """Like LEDClient.py: listen, read the setup message and one image."""

    def run():
        import time

        time.sleep(delay)  # the real client needs a few s to import on the Pi
        srv = socket.socket()
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", port))
        srv.listen(1)
        conn, _ = srv.accept()
        conn.settimeout(5)
        setup = conn.recv(12)
        got.append(struct.unpack("!III", setup))
        header = conn.recv(8)
        if len(header) < 8:  # closed without an image
            conn.close()
            srv.close()
            return
        kind, n = struct.unpack("!II", header)
        buf = b""
        while len(buf) < n:
            buf += conn.recv(n - len(buf))
        got.append((kind, np.frombuffer(buf, np.uint8)))
        conn.close()
        srv.close()

    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


def test_starts_client_when_not_running():
    port, got, calls = _free_port(), [], []

    def start():
        calls.append(1)
        _fake_client(port, got, delay=0.7)
        return ""

    panel = LEDPanel("127.0.0.1", port, rows=4, cols=2, timeout=1.0)
    assert panel.connect_or_start(start, wait_s=5) == "started"
    assert calls == [1]
    assert panel.fill([0, 0, 0])
    panel.close()
    for _ in range(50):
        if len(got) == 2:
            break
        threading.Event().wait(0.05)
    assert got[0] == (0, 4, 2) and got[1][0] == 1 and got[1][1].size == 4 * 2 * 3 and not got[1][1].any()


def test_running_client_is_not_restarted_and_failures_are_reported():
    port, got = _free_port(), []
    _fake_client(port, got)
    threading.Event().wait(0.2)
    panel = LEDPanel("127.0.0.1", port, rows=4, cols=2, timeout=1.0)
    assert panel.connect_or_start(lambda: "must not be called") == "connected"
    panel.close()

    dead = LEDPanel("127.0.0.1", _free_port(), timeout=0.5)
    assert dead.connect_or_start(None).startswith("unavailable: client not running")
    assert "ssh exit 255" in dead.connect_or_start(lambda: "ssh exit 255: no route", wait_s=1)
    assert "not listening after 1 s" in dead.connect_or_start(lambda: "", wait_s=1)


def test_remote_command_is_detached_and_non_interactive():
    cmd = remote_start_command("flyprojection-server", "flyprojection", "ws2812b_controller")
    assert cmd[:5] == ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5"] and cmd[5] == "flyprojection@flyprojection-server"
    assert "sudo -n python3 -u LEDClient.py" in cmd[6] and "setsid nohup" in cmd[6] and "< /dev/null &" in cmd[6]
