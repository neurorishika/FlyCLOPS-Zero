"""Kasa smart plug (IR backlight) control via python-kasa, with timeouts and verification.

Legacy shelled out to ``kasa --host IP on`` and never checked the result; here the
state is read back and failures are reported to the caller.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

log = logging.getLogger("io.power")


async def _set(host: str, on: Optional[bool], timeout: float) -> bool:
    import kasa

    dev = await asyncio.wait_for(kasa.Device.connect(host=host), timeout)
    try:
        if on is True:
            await asyncio.wait_for(dev.turn_on(), timeout)
        elif on is False:
            await asyncio.wait_for(dev.turn_off(), timeout)
        await asyncio.wait_for(dev.update(), timeout)
        return bool(dev.is_on)
    finally:
        await dev.disconnect()


class KasaPlug:
    """A Kasa smart plug at ``host``; each call connects, acts, reads the state back and
    disconnects, each step with ``timeout`` seconds."""

    def __init__(self, host: str, timeout: float = 5.0):
        self.host = host
        self.timeout = timeout

    def state(self) -> bool:
        """Read whether the plug is on; connection errors and timeouts propagate."""
        return asyncio.run(_set(self.host, None, self.timeout))

    def set(self, on: bool) -> bool:
        """Switch the plug; returns True if the read-back state matches."""
        state = asyncio.run(_set(self.host, on, self.timeout))
        if state != on:
            log.error("plug %s: requested %s, read back %s", self.host, on, state)
        return state == on
