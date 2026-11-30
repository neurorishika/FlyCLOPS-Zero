"""Fixed-size shared-memory ring buffer for frames.

One writer, many readers, zero unbounded queues: memory use is fixed at creation
(n_slots * frame bytes + a small header). Readers either follow the latest frame
(control path: tracker, renderer) or consume every frame in order (recorders);
a reader that falls more than ``n_slots`` behind detects the overwrite and counts
the frames it lost instead of reading torn data.

Per-slot metadata acts as a seqlock: the writer sets ``seq = -1`` before copying
pixels and ``seq = index`` after, so a reader can verify a slot was not rewritten
while it was copying. x86 has total store order, so plain numpy stores suffice.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from multiprocessing import shared_memory
from typing import Optional, Tuple

import numpy as np

SLOT_META_DTYPE = np.dtype(
    [
        ("seq", np.int64),  # frame index stored in this slot; -1 while being written
        ("frame_id", np.int64),  # producer frame id (camera frame counter)
        ("t_cam_ns", np.int64),  # device timestamp (ns) or -1
        ("t_host_ns", np.int64),  # host CLOCK_MONOTONIC (ns) when the frame was available
        ("aux", np.float64),  # producer-defined scalar (e.g. render index)
    ]
)

_HEADER_BYTES = 64  # [0]: write_count (int64), [1]: closed flag (int64)


@dataclass(frozen=True)
class RingSpec:
    """Picklable description used to attach to a ring from another process."""

    name: str
    shape: Tuple[int, ...]
    dtype: str
    n_slots: int

    @property
    def frame_nbytes(self) -> int:
        """Bytes of one frame (``prod(shape) * itemsize``)."""
        return int(np.prod(self.shape)) * np.dtype(self.dtype).itemsize

    @property
    def total_nbytes(self) -> int:
        """Size of the whole shared-memory segment: header + slot metadata + frame slots."""
        return _HEADER_BYTES + self.n_slots * SLOT_META_DTYPE.itemsize + self.n_slots * self.frame_nbytes


@dataclass
class FrameMeta:
    """Metadata of one ring frame as read: ring ``index`` (write count), producer ``frame_id``,
    device and host timestamps (ns, -1 if unknown) and the producer's ``aux`` scalar."""

    index: int
    frame_id: int
    t_cam_ns: int
    t_host_ns: int
    aux: float


class FrameRing:
    """Shared-memory ring of ``spec.n_slots`` frames: one writer, any number of readers.

    ``create=True`` (the supervisor) allocates the segment, removing a stale one of the same
    name, and unlinks it on :meth:`close`; other processes attach with ``create=False``.
    """

    def __init__(self, spec: RingSpec, create: bool = False):
        self.spec = spec
        if create:
            try:  # stale segment from a crashed run
                old = shared_memory.SharedMemory(name=spec.name)
                old.close()
                old.unlink()
            except FileNotFoundError:
                pass
            self._shm = shared_memory.SharedMemory(name=spec.name, create=True, size=spec.total_nbytes)
        else:
            # Attaching re-registers the name with the (shared, under spawn) resource
            # tracker; that is a no-op set insert. Only the creator unlinks.
            self._shm = shared_memory.SharedMemory(name=spec.name)
        self._owner = create
        buf = self._shm.buf
        self._header = np.ndarray((2,), dtype=np.int64, buffer=buf, offset=0)
        meta_off = _HEADER_BYTES
        self._meta = np.ndarray((spec.n_slots,), dtype=SLOT_META_DTYPE, buffer=buf, offset=meta_off)
        data_off = meta_off + spec.n_slots * SLOT_META_DTYPE.itemsize
        self._data = np.ndarray(
            (spec.n_slots,) + tuple(spec.shape), dtype=np.dtype(spec.dtype), buffer=buf, offset=data_off
        )
        if create:
            self._header[:] = 0
            self._meta["seq"] = -1

    # ------------------------------------------------------------------ writer
    def write(self, frame: np.ndarray, frame_id: int, t_cam_ns: int = -1, t_host_ns: int = 0, aux: float = 0.0) -> int:
        """Copy ``frame`` into the next slot under the seqlock and return its ring index.

        Never blocks: the oldest slot is overwritten. Timestamps are in ns (``t_cam_ns`` -1
        if unknown). Single writer only.
        """
        i = int(self._header[0])
        slot = i % self.spec.n_slots
        m = self._meta[slot : slot + 1]
        m["seq"] = -1
        np.copyto(self._data[slot], frame, casting="unsafe")
        m["frame_id"] = frame_id
        m["t_cam_ns"] = t_cam_ns
        m["t_host_ns"] = t_host_ns
        m["aux"] = aux
        m["seq"] = i
        self._header[0] = i + 1
        return i

    def close_stream(self) -> None:
        """Mark that the producer will write no more frames."""
        self._header[1] = 1

    # ------------------------------------------------------------------ readers
    @property
    def write_count(self) -> int:
        """Number of frames written so far (the next frame's ring index)."""
        return int(self._header[0])

    @property
    def stream_closed(self) -> bool:
        """True once the producer has called :meth:`close_stream`."""
        return bool(self._header[1])

    def read(self, index: int, out: Optional[np.ndarray] = None) -> Tuple[Optional[np.ndarray], Optional[FrameMeta]]:
        """Copy frame ``index`` out (into ``out`` if given) and return ``(frame, meta)``.

        Returns ``(None, None)`` if the frame was overwritten (before or during the copy) or
        not yet written.
        """
        slot = index % self.spec.n_slots
        m = self._meta[slot]
        if int(m["seq"]) != index:
            return None, None
        meta = FrameMeta(index, int(m["frame_id"]), int(m["t_cam_ns"]), int(m["t_host_ns"]), float(m["aux"]))
        if out is None:
            out = np.empty(self.spec.shape, dtype=self.spec.dtype)
        np.copyto(out, self._data[slot])
        if int(self._meta[slot]["seq"]) != index:  # torn: writer lapped us mid-copy
            return None, None
        return out, meta

    def view(self, index: int) -> Tuple[Optional[np.ndarray], Optional[FrameMeta]]:
        """Zero-copy view of frame ``index``. Call :meth:`still_valid` after using it."""
        slot = index % self.spec.n_slots
        m = self._meta[slot]
        if int(m["seq"]) != index:
            return None, None
        meta = FrameMeta(index, int(m["frame_id"]), int(m["t_cam_ns"]), int(m["t_host_ns"]), float(m["aux"]))
        return self._data[slot], meta

    def still_valid(self, index: int) -> bool:
        """True if frame ``index`` is still in its slot (not overwritten by the writer)."""
        return int(self._meta[index % self.spec.n_slots]["seq"]) == index

    def wait_for(self, index: int, timeout: float, poll_s: float = 0.0005) -> bool:
        """Block until frame ``index`` has been written, polling every ``poll_s`` seconds.

        :returns: True when it has been written; False on ``timeout`` (s) or if the stream was
            closed first.
        """
        deadline = time.monotonic() + timeout
        while self.write_count <= index:
            if self.stream_closed or time.monotonic() > deadline:
                return False
            time.sleep(poll_s)
        return True

    # ------------------------------------------------------------------ lifecycle
    def close(self) -> None:
        """Detach from the segment; the creator also unlinks it (removes it from ``/dev/shm``)."""
        # Drop numpy views before closing the mapping.
        self._header = self._meta = self._data = None  # type: ignore[assignment]
        try:
            self._shm.close()
        except BufferError:
            pass
        if self._owner:
            try:
                self._shm.unlink()
            except FileNotFoundError:
                pass


class LatestReader:
    """Follows the newest frame, skipping any backlog (control-path semantics)."""

    # Control path: poll every 100 us. Measured pickup (frame written -> reader awake, 108 fps):
    # 500 us poll p50 0.39 / p95 0.65 ms; 100 us p50 0.18 / p95 0.27 ms; 50 us barely better.
    POLL_S = 0.0001

    def __init__(self, ring: FrameRing):
        self.ring = ring
        self.last_index = -1
        self.skipped = 0
        self._buf = np.empty(ring.spec.shape, dtype=ring.spec.dtype)

    def next(self, timeout: float = 1.0) -> Tuple[Optional[np.ndarray], Optional[FrameMeta]]:
        """Wait for a frame newer than the last one and return a copy of the newest.

        Frames passed over are added to ``skipped``. The returned array is an internal buffer
        reused by the next call. Returns ``(None, None)`` on timeout, closed stream or a torn read.
        """
        if not self.ring.wait_for(self.last_index + 1, timeout, poll_s=self.POLL_S):
            return None, None
        newest = self.ring.write_count - 1
        if newest > self.last_index + 1:
            self.skipped += newest - self.last_index - 1
        frame, meta = self.ring.read(newest, out=self._buf)
        if frame is None:
            return None, None
        self.last_index = newest
        return frame, meta


class SequentialReader:
    """Consumes every frame in order; counts frames lost to overwrite (recording semantics)."""

    def __init__(self, ring: FrameRing, start_index: Optional[int] = None):
        self.ring = ring
        self.next_index = ring.write_count if start_index is None else start_index
        self.lost = 0

    def backlog(self) -> int:
        """Frames written but not yet consumed by this reader."""
        return self.ring.write_count - self.next_index

    def next_view(self, timeout: float = 1.0) -> Tuple[Optional[np.ndarray], Optional[FrameMeta]]:
        """Return a zero-copy view of the next unread frame, or ``(None, None)`` on timeout.

        Frames already overwritten are skipped and added to ``lost``. The view is only valid
        until the writer laps it: copy it, then call :meth:`commit` to check and advance.
        """
        if not self.ring.wait_for(self.next_index, timeout):
            return None, None
        newest = self.ring.write_count - 1
        oldest_available = newest - self.ring.spec.n_slots + 2  # keep one slot margin for the writer
        if self.next_index < oldest_available:
            self.lost += oldest_available - self.next_index
            self.next_index = oldest_available
        view, meta = self.ring.view(self.next_index)
        if view is None:
            self.lost += 1
            self.next_index += 1
            return None, None
        return view, meta

    def commit(self, meta: FrameMeta) -> bool:
        """Advance past ``meta``; returns False if the slot was overwritten while in use."""
        ok = self.ring.still_valid(meta.index)
        if not ok:
            self.lost += 1
        self.next_index = meta.index + 1
        return ok
