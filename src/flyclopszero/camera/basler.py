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


class BaslerCamera(AbstractCamera):
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.shape = (int(cfg.get("height", 2048)), int(cfg.get("width", 2048)))
        self.fps = float(cfg.get("fps", 0) or 100.0)
        self.cam: Optional[pylon.InstantCamera] = None
        self._result = None
        self._zc = None
        self._tick_hz = 1e9
        self._last_block = None
        self.dropped = 0

    def open(self) -> None:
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
        block = int(r.BlockID)
        if self._last_block is not None and block > self._last_block + 1:
            self.dropped += block - self._last_block - 1
        self._last_block = block
        t_cam_ns = int(r.TimeStamp * (1e9 / self._tick_hz))
        return Grab(frame=arr, frame_id=block, t_cam_ns=t_cam_ns)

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
        c = self.cam
        return int(c.Width.GetValue()), int(c.Height.GetValue()), int(c.OffsetX.GetValue()), int(c.OffsetY.GetValue())

    def set_roi(self, width: int, height: int, offset_x: int, offset_y: int) -> None:
        """Change the sensor ROI (stops and restarts acquisition)."""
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
        if self._zc is not None:
            self._zc.__exit__(None, None, None)
            self._zc = None
        if self._result is not None:
            self._result.Release()
            self._result = None

    def close(self) -> None:
        self.release()
        if self.cam is not None:
            if self.cam.IsGrabbing():
                self.cam.StopGrabbing()
            if self.cam.IsOpen():
                self.cam.Close()
            log.info("camera closed (driver-reported drops=%d)", self.dropped)
        self.cam = None

    def info(self) -> dict:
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
