"""Logger stage: every stream row -> data.h5 (buffered, flushed every second).

Runs until the supervisor sets ``ctx.logger_stop`` (after all producers have exited),
then drains whatever is still queued and closes the file, so the HDF5 file is always
complete and valid.
"""

from __future__ import annotations

import json
import os
import time

from flyclopszero.core.bus import StreamReceiver
from flyclopszero.core.runtime import ProcessContext, StageStats, init_stage
from flyclopszero.core.tables import TableFile

NAME = "logger"


def main(ctx: ProcessContext) -> None:
    """Run the logger stage: write every streamed row to ``data.h5`` until ``ctx.logger_stop``.

    Stops only after ``logger_stop`` is set and nothing has arrived for 0.5 s; the file
    is closed in all cases. An exception sets ``ctx.stop`` and is re-raised.
    """
    log = init_stage(ctx, NAME)
    import zmq

    zctx = zmq.Context()
    rx = StreamReceiver(zctx, ctx.addresses["log"])
    tf = TableFile(os.path.join(ctx.session_dir, "data.h5"))
    session_json = os.path.join(ctx.session_dir, "session.json")
    if os.path.exists(session_json):
        tf.set_attrs({"session": json.load(open(session_json))})
    counts = {}
    stats = StageStats(log, NAME)
    ctx.set_ready(NAME)
    quiet_since = None
    try:
        while True:
            n = 0
            for topic, row in rx.recv_all(timeout_ms=50):
                tf.append(topic, row)
                counts[topic] = counts.get(topic, 0) + 1
                n += 1
            tf.maybe_flush()
            ctx.beat(NAME)
            if ctx.logger_stop.is_set():
                if n == 0:
                    quiet_since = quiet_since or time.monotonic()
                    if time.monotonic() - quiet_since > 0.5:
                        break
                else:
                    quiet_since = None
            if stats.limiter.ok():
                ctx.set_status(NAME, " ".join(f"{k}={v}" for k, v in sorted(counts.items())))
                log.info("rows: %s", counts)
    except Exception:
        log.exception("logger failed")
        ctx.stop.set()
        raise
    finally:
        tf.close()
        log.info("data.h5 closed; rows: %s", counts)
        rx.close()
        zctx.term()
