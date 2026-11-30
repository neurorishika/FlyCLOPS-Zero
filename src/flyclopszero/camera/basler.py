"""Basler (pypylon) camera source.

* ``GrabStrategy_OneByOne`` with a small driver buffer pool: every frame is delivered
  and the stage copies it into the shared ring immediately (~0.5 ms for 2048²), so
  recording gets every frame while control readers skip to the newest.
* Device timestamps (``TimeStamp``, ns on GigE ace2 at 1 GHz tick) and ``BlockID`` are
  kept; BlockID gaps reveal frames dropped by the camera/network.
* Optional frame-rate cap via ``AcquisitionFrameRate`` (``fps`` in config; 0 = free run).
"""

from __future__ import annotations

import logging
from typing import Optional

from pypylon import pylon

from .base import AbstractCamera, Grab

log = logging.getLogger("camera.basler")


BLOCK_ID_PERIOD = 65535  # GigE Vision 16-bit block id: 1..65535 (0 is reserved), then 1 again
_WRAP_WINDOW = 4096  # a wrap may lose up to this many frames (~38 s at 108 fps) and still be seen as one


class BlockIdUnwrapper:
    """Monotonic frame id from the GigE BlockID, which wraps after 65,535 frames (10.1 min at
    108 fps; seen on the real rig 2026-11-28; every table joins on frame_id).

    Works in deltas from the previous raw id: a step back is a
    wrap if it goes from the top ``_WRAP_WINDOW`` ids to the bottom ones (65535 -> 1 is +1; a camera that does emit 0 gives 65535 -> 0 -> 1, +1 each); any
    other step back (acquisition restarted) continues at +1 and is counted in ``restarts``.
    Ids never repeat or go backwards. Extended-ID (64-bit) ids just pass through."""

    def __init__(self):
        self.last_raw: Optional[int] = None
        self.last: Optional[int] = None
        self.restarts = 0

    def __call__(self, raw: int) -> int:
        if self.last is None:
            self.last_raw = self.last = raw
            return raw
        prev = self.last_raw
        if raw > prev:
            delta = raw - prev
        elif BLOCK_ID_PERIOD - _WRAP_WINDOW < prev <= BLOCK_ID_PERIOD and raw < _WRAP_WINDOW:  # 16-bit wrap
            delta = (BLOCK_ID_PERIOD - prev) + (raw if raw > 0 else 1)
        else:  # restart / duplicate: never repeat an id
            self.restarts += 1
            delta = 1
        self.last_raw = raw
        self.last += delta
        return self.last


class BaslerCamera(AbstractCamera):
    """A Basler camera through pypylon, configured from the ``camera:`` config section.

    Exposure, gain, pixel format, ROI (``width``/``height``/``offset_x``/``offset_y``), optional
    frame-rate cap and driver buffers are set in :meth:`open`. ``frame_id`` is the unwrapped
    BlockID; ``dropped`` counts BlockID gaps (frames lost upstream).
    """

    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.shape = (int(cfg.get("height", 2048)), int(cfg.get("width", 2048)))
        self.fps = float(cfg.get("fps", 0) or 100.0)
        self.cam: Optional[pylon.InstantCamera] = None
        self._result = None
        self._zc = None
        self._tick_hz = 1e9
        self._last_block = None
        self._unwrap = BlockIdUnwrapper()
        self.dropped = 0

    def open(self) -> None:
        """Open the camera (by ``serial``, else ``index``), apply the config and start grabbing.

        ``fps`` becomes the device's resulting frame rate. Raises RuntimeError if no camera
        (or not the requested serial) is found.
        """
        tlf = pylon.TlFactory.GetInstance()
        devices = tlf.EnumerateDevices()
        if not devices:
            raise RuntimeError("No Basler cameras detected")
        serial = self.cfg.get("serial")
        if serial:
            matches = [d for d in devices if d.GetSerialNumber() == str(serial)]
            if not matches:
                raise RuntimeError(f"Camera serial {serial} not found")
            dev = matches[0]
        else:
            dev = devices[int(self.cfg.get("index", 0))]
        self.cam = pylon.InstantCamera(tlf.CreateDevice(dev))
        self.cam.Open()
        c = self.cam
        self.model = dev.GetModelName()
        self.serial = dev.GetSerialNumber()
        log.info("opened %s (%s)", self.model, self.serial)

        c.ExposureAuto.SetValue("Off")
        c.ExposureTime.SetValue(float(self.cfg.get("exposure_us", 9000)))
        c.GainAuto.SetValue("Off")
        c.Gain.SetValue(float(self.cfg.get("gain", 0.0)))
        c.PixelFormat.SetValue(self.cfg.get("pixel_format", "Mono8"))
        # Offsets must be reset before enlarging the ROI.
        c.OffsetX.SetValue(0)
        c.OffsetY.SetValue(0)
        c.Width.SetValue(self.shape[1])
        c.Height.SetValue(self.shape[0])
        c.OffsetX.SetValue(int(self.cfg.get("offset_x", 0)))
        c.OffsetY.SetValue(int(self.cfg.get("offset_y", 0)))

        fps = float(self.cfg.get("fps", 0) or 0)
        if fps > 0:
            c.AcquisitionFrameRateEnable.SetValue(True)
            c.AcquisitionFrameRate.SetValue(fps)
        else:
            c.AcquisitionFrameRateEnable.SetValue(False)
        try:
            self._tick_hz = float(c.GevTimestampTickFrequency.GetValue())
        except Exception:
            self._tick_hz = 1e9
        try:
            self.fps = float(c.ResultingFrameRate.GetValue())
        except Exception:
            pass
        c.MaxNumBuffer.SetValue(int(self.cfg.get("driver_buffers", 32)))
        log.info(
            "exposure=%.0fus gain=%.1f roi=%sx%s+%s+%s resulting_fps=%.2f tick=%.0fHz",
            c.ExposureTime.GetValue(), c.Gain.GetValue(), c.Width.GetValue(), c.Height.GetValue(),
            c.OffsetX.GetValue(), c.OffsetY.GetValue(), self.fps, self._tick_hz,
        )
        c.StartGrabbing(pylon.GrabStrategy_OneByOne)

    def grab(self, timeout_s: float = 1.0) -> Optional[Grab]:
        """Release the previous buffer and wait for the next frame (``None`` on timeout or failed grab).

        The frame is a zero-copy view of the driver buffer, valid until :meth:`release` or the
        next grab. ``t_cam_ns`` is the device timestamp in ns. Raises RuntimeError if the
        camera fails (e.g. unplugged).
        """
        assert self.cam is not None
        self.release()
        try:
            r = self.cam.RetrieveResult(int(timeout_s * 1000), pylon.TimeoutHandling_Return)
        except pylon.RuntimeException as e:  # camera unplugged etc.
            raise RuntimeError(f"camera grab failed: {e}") from e
        if r is None or not r.IsValid():
            return None
        if not r.GrabSucceeded():
            log.warning("grab failed: %s", r.GetErrorDescription())
            r.Release()
            return None
        self._result = r
        zc = r.GetArrayZeroCopy()
        if hasattr(zc, "__enter__"):  # pypylon >= 2: context manager guarding the buffer
            self._zc = zc
            arr = zc.__enter__()
        else:
            arr = zc
        block = self._unwrap(int(r.BlockID))
        if self._last_block is not None and block > self._last_block + 1:
            self.dropped += block - self._last_block - 1
        self._last_block = block
        t_cam_ns = int(r.TimeStamp * (1e9 / self._tick_hz))
        return Grab(frame=arr, frame_id=block, t_cam_ns=t_cam_ns)

    def clock_sync(self, n: int = 15) -> Optional[dict]:
        """Camera clock -> host CLOCK_MONOTONIC: latch the device timestamp ``n`` times between two
        host reads and keep the tightest bracket. offset_ns = host - camera (ns); the error is
        within +-rtt_ns/2. None if the camera has no latch command."""
        import time

        c = self.cam
        pairs = (("TimestampLatch", "TimestampLatchValue"), ("GevTimestampControlLatch", "GevTimestampValue"))
        for cmd, val in pairs:
            try:
                latch, value = getattr(c, cmd), getattr(c, val)
                best = None
                for _ in range(n):
                    ta = time.monotonic_ns()
                    latch.Execute()
                    tb = time.monotonic_ns()
                    cam_ns = int(value.GetValue() * (1e9 / self._tick_hz))
                    if best is None or tb - ta < best[1]:
                        best = ((ta + tb) // 2 - cam_ns, tb - ta, (ta + tb) // 2)
                return {"offset_ns": int(best[0]), "rtt_ns": int(best[1]), "t_host_ns": int(best[2]), "node": cmd}
            except Exception:
                continue
        return None

    def snapshot(self, skip: int = 2, timeout_s: float = 2.0):
        """A frame exposed *after* this call (for calibration): restart acquisition and
        discard ``skip`` frames so nothing buffered from before a display change is returned."""
        assert self.cam is not None
        self.release()
        self.cam.StopGrabbing()
        self.cam.StartGrabbing(pylon.GrabStrategy_OneByOne)
        g = None
        for _ in range(skip + 1):
            g = self.grab(timeout_s)
        out = None if g is None else g.frame.copy()
        self.release()
        return out

    def set_exposure(self, us: float) -> None:
        """Set the exposure time in microseconds (takes effect while grabbing)."""
        assert self.cam is not None
        self.cam.ExposureTime.SetValue(float(us))

    # ---------------------------------------------------------------- ROI (calibration)
    def sensor_size(self):
        """(width, height) of the full sensor."""
        assert self.cam is not None
        return int(self.cam.SensorWidth.GetValue()), int(self.cam.SensorHeight.GetValue())

    def roi_increments(self):
        """(offset_x_inc, offset_y_inc, width_inc, height_inc)."""
        c = self.cam
        return int(c.OffsetX.GetInc()), int(c.OffsetY.GetInc()), int(c.Width.GetInc()), int(c.Height.GetInc())

    def roi(self):
        """Current ROI as ``(width, height, offset_x, offset_y)`` in sensor px."""
        c = self.cam
        return int(c.Width.GetValue()), int(c.Height.GetValue()), int(c.OffsetX.GetValue()), int(c.OffsetY.GetValue())

    def set_roi(self, width: int, height: int, offset_x: int, offset_y: int) -> None:
        """Change the sensor ROI (px); stops and restarts acquisition if it was grabbing.

        Also updates ``shape`` and the ROI keys of ``cfg``.
        """
        assert self.cam is not None
        c = self.cam
        self.release()
        grabbing = c.IsGrabbing()
        if grabbing:
            c.StopGrabbing()
        c.OffsetX.SetValue(0)
        c.OffsetY.SetValue(0)
        c.Width.SetValue(int(width))
        c.Height.SetValue(int(height))
        c.OffsetX.SetValue(int(offset_x))
        c.OffsetY.SetValue(int(offset_y))
        self.shape = (int(height), int(width))
        self.cfg.update(width=int(width), height=int(height), offset_x=int(offset_x), offset_y=int(offset_y))
        log.info("ROI set to %dx%d+%d+%d", width, height, offset_x, offset_y)
        if grabbing:
            c.StartGrabbing(pylon.GrabStrategy_OneByOne)

    def release(self) -> None:
        """Return the last grabbed buffer to the driver; the frame view is invalid afterwards."""
        if self._zc is not None:
            self._zc.__exit__(None, None, None)
            self._zc = None
        if self._result is not None:
            self._result.Release()
            self._result = None

    def close(self) -> None:
        """Stop grabbing and close the device; logs the BlockID drop count."""
        self.release()
        if self.cam is not None:
            if self.cam.IsGrabbing():
                self.cam.StopGrabbing()
            if self.cam.IsOpen():
                self.cam.Close()
            log.info("camera closed (driver-reported drops=%d)", self.dropped)
        self.cam = None

    def info(self) -> dict:
        """Base info plus model, serial, configured exposure/gain, ROI offset and ``camera_dropped``."""
        d = super().info()
        d.update(
            model=getattr(self, "model", None),
            serial=getattr(self, "serial", None),
            exposure_us=self.cfg.get("exposure_us"),
            gain=self.cfg.get("gain"),
            offset=[self.cfg.get("offset_x", 0), self.cfg.get("offset_y", 0)],
            camera_dropped=self.dropped,
        )
        return d
