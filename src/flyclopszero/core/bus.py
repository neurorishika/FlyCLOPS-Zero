"""ZeroMQ helpers with the socket options applied *before* bind/connect.

Two channel kinds:

* **latest** (PUB/SUB + CONFLATE): control-path state such as tracking estimates and
  scenes. The subscriber only ever holds the newest message, so a slow consumer
  can never build a backlog. Messages MUST be single-part (CONFLATE drops all but
  the last part of multipart messages).
* **stream** (PUSH/PULL): data that must not be lost (log rows). Bounded HWM; the
  sender never blocks and counts drops if the logger falls behind.

Large arrays never travel over ZMQ; they go through :mod:`flyclopszero.core.shm`.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

import msgpack
import numpy as np
import zmq


def _default(obj: Any) -> Any:
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"Cannot serialize {type(obj)}")


def pack(obj: Any) -> bytes:
    return msgpack.packb(obj, default=_default, use_bin_type=True)


def unpack(data: bytes) -> Any:
    return msgpack.unpackb(data, raw=False)


class LatestPublisher:
    def __init__(self, ctx: zmq.Context, address: str):
        self.sock = ctx.socket(zmq.PUB)
        self.sock.setsockopt(zmq.SNDHWM, 2)
        self.sock.setsockopt(zmq.LINGER, 0)
        self.sock.bind(address)

    def send(self, obj: Any) -> None:
        try:
            self.sock.send(pack(obj), zmq.NOBLOCK)
        except zmq.Again:
            pass

    def close(self) -> None:
        self.sock.close(0)


class LatestSubscriber:
    def __init__(self, ctx: zmq.Context, address: str):
        self.sock = ctx.socket(zmq.SUB)
        self.sock.setsockopt(zmq.CONFLATE, 1)
        self.sock.setsockopt(zmq.RCVHWM, 1)
        self.sock.setsockopt(zmq.LINGER, 0)
        self.sock.setsockopt(zmq.SUBSCRIBE, b"")
        self.sock.connect(address)

    def poll(self, timeout_ms: int = 0) -> Optional[Any]:
        """Return the newest message, or None if nothing arrived within ``timeout_ms``."""
        if self.sock.poll(timeout_ms, zmq.POLLIN):
            return unpack(self.sock.recv())
        return None

    def close(self) -> None:
        self.sock.close(0)


class StreamSender:
    def __init__(self, ctx: zmq.Context, address: str, hwm: int = 200_000):
        self.sock = ctx.socket(zmq.PUSH)
        self.sock.setsockopt(zmq.SNDHWM, hwm)
        self.sock.setsockopt(zmq.LINGER, 5000)  # let queued rows flush on close
        self.sock.connect(address)
        self.dropped = 0
        self.dropped_by_topic: dict = {}

    def send(self, topic: str, obj: Any) -> None:
        try:
            self.sock.send(pack((topic, obj)), zmq.NOBLOCK)
        except zmq.Again:  # never block the hot path; count it (reported at close, in summary.json)
            self.dropped += 1
            self.dropped_by_topic[topic] = self.dropped_by_topic.get(topic, 0) + 1

    def close(self) -> None:
        if self.dropped:
            # One fixed-format line per stage log; analysis.summary collects these.
            logging.getLogger("bus").warning("log rows dropped: %d %s", self.dropped, self.dropped_by_topic)
        self.sock.close()


class StreamReceiver:
    def __init__(self, ctx: zmq.Context, address: str, hwm: int = 200_000):
        self.sock = ctx.socket(zmq.PULL)
        self.sock.setsockopt(zmq.RCVHWM, hwm)
        self.sock.setsockopt(zmq.LINGER, 0)
        self.sock.bind(address)

    def recv_all(self, timeout_ms: int = 100, max_msgs: int = 100_000):
        """Yield (topic, obj) for everything currently queued (waits up to timeout for the first)."""
        if not self.sock.poll(timeout_ms, zmq.POLLIN):
            return
        for _ in range(max_msgs):
            try:
                data = self.sock.recv(zmq.NOBLOCK)
            except zmq.Again:
                return
            topic, obj = unpack(data)
            yield topic, obj

    def close(self) -> None:
        self.sock.close(0)
