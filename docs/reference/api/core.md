# core

!!! user "In plain words"
    The plumbing that lets the seven stage programs share work: a fixed-size memory area where camera images are
    passed along, a message system for small things like fly positions, the code that writes `data.h5`, and the
    shared start/stop/heartbeat signals. If a run is slow or loses frames, the cause is usually found here or in the
    stage that uses it.

## Overview

- **`core.shm`**: The shared memory through which every camera frame is handed from the camera program to the tracker and the video recorder. Fixed-size shared-memory frame ring (default 128 slots). One writer, many readers; a per-slot seqlock carries `frame_id`, `t_cam_ns`, `t_host_ns`. Memory is bounded by construction.

    *Key names:* `RingSpec`, `FrameMeta`, `FrameRing`, `LatestReader` (control path: newest frame, counts skips, polls every 100 µs), `SequentialReader` (recorders: every frame, counts overwrites as lost)

- **`core.bus`**: The messaging between the programs of a run: newest fly positions, newest stimulus picture, and the rows for the data file. ZeroMQ helpers; every sockopt set before bind/connect. *Latest* channels (PUB/SUB + `CONFLATE`, single-part only) for fly estimates and scenes; *stream* channels (PUSH/PULL, never-blocking sender) for log rows.

    *Key names:* `LatestPublisher`, `LatestSubscriber`, `StreamSender`, `StreamReceiver`, `pack`, `unpack`

- **`core.tables`**: Writes the tables of `data.h5`. Append-only HDF5 tables with buffered writes (flush every 1 s), dtype inferred from the first block (widest type per field), misfit values to `_rejected`, gzip 1 + shuffle, HDF5 1.8 (v108) format.

    *Key names:* `Table`, `TableFile`, `infer_dtype`, `infer_dtype_rows`

- **`core.runtime`**: The start-up and safety plumbing every stage shares: log files, "still alive" signals, and stopping cleanly. Process plumbing shared by every stage: the `ProcessContext` (stop, ready barrier, heartbeats, logger stop, addresses), per-stage logging, the parent watch that stops an orphaned stage, and `FCZ_FAULT` fault injection.

    *Key names:* `ProcessContext`, `init_stage`, `RateLimiter`, `StageStats`

Design notes and measured numbers: [Frames & messages](../../technical/frames-and-messages.md),
[Logger & HDF5 tables](../../technical/logger.md), [Supervisor & shutdown](../../technical/supervisor.md).

## Example: the two ring readers

A self-contained ring (it creates and removes its own `/dev/shm` segment), showing the difference between the
control-path reader and the recorder reader:

```python title="ring_demo.py"
import numpy as np
from flyclopszero.core.shm import RingSpec, FrameRing, LatestReader, SequentialReader

spec = RingSpec(name="demo_ring", shape=(64, 64), dtype="uint8", n_slots=8)
ring = FrameRing(spec, create=True)              # the supervisor does this in a real run
try:
    latest, seq = LatestReader(ring), SequentialReader(ring)
    for i in range(1, 6):
        ring.write(np.full((64, 64), i, np.uint8), frame_id=i, t_host_ns=i * 1000)
    frame, meta = latest.next(timeout=0.1)
    print("latest:", meta.frame_id, frame[0, 0])  # newest frame only
    frame, meta = seq.next_view(timeout=0.1)
    print("sequential first:", meta.frame_id, "ok:", seq.commit(meta), "backlog:", seq.backlog())
finally:
    ring.close()
```

Output:

```text
latest: 5 5
sequential first: 1 ok: True backlog: 4
```

`LatestReader` jumps to frame 5 (and counts the 4 it skipped); `SequentialReader` starts at frame 1 and keeps the rest
as backlog. `commit()` re-checks the slot's seqlock after use: `False` means the frame was overwritten while being
read, and it is counted as lost.

::: flyclopszero.core.shm

::: flyclopszero.core.bus

::: flyclopszero.core.tables

::: flyclopszero.core.runtime

## See also

- [processes](processes.md): the stages that use these helpers.
- [Data files & tables](../data-files.md): what ends up in `data.h5`.
- [Testing & fault matrix](../../technical/testing.md): `FCZ_FAULT` in practice.
