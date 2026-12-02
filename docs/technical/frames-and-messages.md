# Frames & messages

!!! user "In plain words"
    The stages pass two kinds of things to each other: **pictures** go through a fixed ring of slots in shared
    memory, and **small messages** go over ZeroMQ, a fast messaging library.

| what | how | why |
|---|---|---|
| **Pictures** (4 MB each, ~108 per second) | a *ring*: a fixed number of picture slots in shared memory, reused in a circle | memory use never grows, however long the run |
| **Small messages** for the live control loop (fly positions, what to draw) | ZeroMQ, keeping only the **newest** message | only the newest matters, so old ones are thrown away |
| **Data rows** for the data file | ZeroMQ, keeping **every** message | every row is kept |

!!! tech "Under the hood — at a glance"
    - **Source:** `src/flyclopszero/core/shm.py`, `src/flyclopszero/core/bus.py`, `scripts/view_live.py`
    - **API reference:** [core](../reference/api/core.md)
    - **Config sections:** `camera:`, `display:`, `recording:` — see [Configuration keys](../reference/configuration.md)
    - The sections below give the algorithms, parameters, failure modes and measured numbers.

Source: `src/flyclopszero/core/shm.py`, `src/flyclopszero/core/bus.py`. API: [core](../reference/api/core.md).

## Frame ring: `core/shm.py`

How camera pictures and stimulus thumbnails are passed between stages without copying them through the network or filling up memory.

### Layout

The ring is one block of memory with a fixed number of picture slots, reused in a circle. Its size is set once at the start, so a long run cannot run out of memory.

A `FrameRing` is one `multiprocessing.shared_memory` segment (in `/dev/shm`) described by a picklable `RingSpec`
(`name`, `shape`, `dtype`, `n_slots`):

```text
┌────────── 64 B header ──────────┬──── n_slots × slot meta (40 B) ────┬──── n_slots × frame ────┐
│ [0] write_count  [1] closed     │ seq, frame_id, t_cam_ns,            │ slot 0 │ slot 1 │ …      │
│                                 │ t_host_ns, aux                      │        │        │        │
└─────────────────────────────────┴─────────────────────────────────────┴─────────────────────────┘
```

| | `camera` ring | `stimulus` ring |
|---|---|---|
| shape | `camera.height × camera.width` uint8 (2048²) | `display.thumb_size` RGB (512²×3) |
| slots | `camera.ring_slots` (128) | 120 |
| size | ~512 MB, ~1.2 s at 108 fps | ~94 MB, ~2 s at 59.81 Hz |
| created by | supervisor | supervisor (if `recording.stimulus.enabled`) |
| writer | camera stage | renderer |
| readers | tracker (`LatestReader`), recorder_camera (`SequentialReader`) | recorder_stimulus (`SequentialReader`) |

Memory is bounded **by construction**: there is no queue that can grow. This is what fixed the "memory overflow"
of the first FlyCLOPS-Zero port (10-min soak: 64,914 frames, flat memory, 0 lost).

### Seqlock

A guard that stops a reader from using a picture while the camera stage is halfway through overwriting it. A half-written (torn) picture is thrown away and counted, never used.

Each slot's `seq` field works as a sequence lock. The single writer (`FrameRing.write`):

1. sets `seq = -1` (slot being written);
2. copies the pixels (`np.copyto`);
3. writes `frame_id`, `t_cam_ns`, `t_host_ns`, `aux`;
4. sets `seq = i` (the global frame index) and increments `write_count`.

A reader (`FrameRing.read`) checks `seq == index`, copies the frame out, then **checks `seq` again**: if the writer
lapped it during the copy, the result is discarded (`(None, None)`) rather than returned torn. x86 has total store
order, so plain numpy stores are enough. `view()` + `still_valid()` give the same guarantee for zero-copy use.

`close_stream()` sets the header's `closed` flag: the producer will write no more (camera stage `finally`,
renderer `finally`). Readers use it to finish.

On creation, a stale segment with the same name (from a crashed run) is unlinked first. Only the creator (the
supervisor) unlinks the segment at `close()`.

### `LatestReader`: control path

The tracker always takes the newest picture and skips older ones it had no time for. That keeps the stimulus based on where the flies are now, not where they were.

Used by the tracker. `next(timeout)` waits until a frame newer than the last one exists, then reads the **newest**
frame, skipping any backlog; the skipped count accumulates in `skipped` (logged as `tracker_frames.skipped_total`).

It polls `write_count` every `POLL_S = 100 µs`. Pick-up delay (frame written → reader awake, 108 fps):

| poll interval | p50 | p95 |
|---|---|---|
| 500 µs (before) | 0.39 ms | 0.65 ms |
| **100 µs** | **0.18 ms** | **0.27 ms** |
| 50 µs | barely better | |

On a legacy replay at 108 fps (quiet machine, 2 runs each), frame → flip went from p50 12.0–12.2 to 11.8–11.9 ms and
p95 16.2–16.3 to 15.9–16.2 ms; skipped frames (25–26) and missed vblanks were unchanged.

### `SequentialReader`: recording path

The video recorders take every picture in order. If one falls too far behind, the lost pictures are counted, so the video never has unexplained holes.

Used by the recorders. `next_view()` returns a zero-copy view of the **next** frame in order; `commit(meta)`
re-checks the seqlock and advances. If the reader has fallen so far behind that the writer may already be reusing
the slot (more than `n_slots − 2` behind; one slot of margin), it jumps forward to the oldest safe frame and adds the
gap to `lost`. A slot overwritten while in use is also counted in `lost`. Frames are never read torn and never lost
silently. Its `wait_for` polls every 0.5 ms (the default `poll_s`); latency does not matter there.

```python
from flyclopszero.core.shm import FrameRing, RingSpec, LatestReader, SequentialReader
import numpy as np

spec = RingSpec("demo_ring", (4, 4), "uint8", 8)
w = FrameRing(spec, create=True)
r = FrameRing(spec)                       # attach (another process would do this)
seq = SequentialReader(r, start_index=0)
for i in range(3):
    w.write(np.full((4, 4), i, np.uint8), frame_id=100 + i, t_host_ns=i)
view, meta = seq.next_view()
print(meta.frame_id, seq.commit(meta), seq.backlog())   # 100 True 2
r.close(); w.close()
```

## Messages: `core/bus.py`

Small messages (fly positions, what to draw, data rows) travel between stages over ZeroMQ, a fast messaging library.

All messages are packed with **msgpack** (`pack` / `unpack`; numpy scalars and arrays are converted to Python
types). Large arrays never travel over ZMQ.

### Latest channels (PUB/SUB + `CONFLATE`)

For the live loop only the newest message matters: the experiment wants the current fly positions, the renderer the current scene. These channels keep only the newest message and drop older ones on purpose.

`LatestPublisher` binds a PUB socket (`SNDHWM=2`, `LINGER=0`, non-blocking send that silently drops when full);
`LatestSubscriber` connects a SUB socket with `CONFLATE=1`, `RCVHWM=1`, `LINGER=0` and subscribes to everything.
`poll(timeout_ms)` returns the newest message or `None`.

| channel | publisher | subscriber | content |
|---|---|---|---|
| `estimates` | tracker | experiment | `frame_id`, `ring_index`, `t_cam_ns`, `t_host_ns`, `t_track_ns`, `initialized`, `n_detected`, `flies` (list of per-fly dicts) |
| `scene` | experiment | renderer | `seq`, `frame_id`, `t_cam_ns`, `t_host_ns`, `t_track_ns`, `t_logic_ns`, `started`, `verts` (packed float32 `(3 × n_triangles, 6)` vertex list: x_mm, y_mm, r, g, b, a) |
| `debug` | tracker | run console, `scripts/view_live.py` | `frame_id`, `jpeg` (live-view image) |

A slow consumer can therefore never build a backlog, and the newest state always wins. Scenes are small: at most
163 kB (closed-loop trail, thick variant), packed in ≤ 0.12 ms.

!!! warning "CONFLATE rules (tested)"
    - **Every socket option is set before `bind`/`connect`.** Options set afterwards are not applied to the
      existing connection.
    - **Messages must be single-part.** `CONFLATE` keeps only the last *part* of a multipart message, so a
      multipart message arrives broken. That is why the scene's vertex buffer travels inside the one msgpack
      message (`verts` bytes) instead of as a second frame.

### Stream channels (PUSH/PULL)

Data rows for `data.h5` travel on a channel that keeps every row in order. If the logger ever falls far behind, dropped rows are counted and reported in `summary.json`, never lost silently.

Every stage has one `StreamSender` (PUSH, `SNDHWM=200 000`, `LINGER=5000` ms so queued rows flush on close) that
connects to the logger's single `StreamReceiver` (PULL, bound at `addresses["log"]`). A message is
`(topic, row)`: the topic is the HDF5 table name (`tracking`, `render`, `events`, …), the row a flat dict.

`StreamSender.send` uses `NOBLOCK`: **the sender never blocks**. If the queue is full (the logger fell 200 000
rows behind), the row is dropped and counted per topic. At close the stage logs one line

```text
WARNING [bus] log rows dropped: 12 {'tracking': 12}
```

which `analysis/summary.py` collects from every `logs/*.log` into `summary.json` → `log_rows_dropped`
(`{}` when nothing was dropped). Rows are therefore never dropped silently.

`StreamReceiver.recv_all(timeout_ms, max_msgs)` waits up to `timeout_ms` for the first message, then yields
everything queued (up to 100 000).

## Which path for what

A quick guide for developers adding a new stage or a new kind of data: which transport to use.

| need | use |
|---|---|
| big array, every one must be kept | `FrameRing` + `SequentialReader` |
| big array, only the newest matters | `FrameRing` + `LatestReader` |
| small state, only the newest matters | latest channel |
| row for `data.h5` | `StreamSender.send(table, row)`, never blocks |
| start/stop/ready/health | `ProcessContext` Events and shared arrays ([Supervisor](supervisor.md#the-processcontext)) |

## See also

- [Architecture](architecture.md#data-paths)
- [Camera](camera.md), [Tracker](tracker.md), [Recorder](recorder.md), [Logger](logger.md)
- [Performance & latency](performance.md)
- API: [core](../reference/api/core.md)
