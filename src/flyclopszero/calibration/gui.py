"""Calibration wizard (PySide2).

Main window (operator monitor): step list | instructions + controls | live camera view.
Projector window: frameless, full screen on the projector output.

All heavy work runs in a worker thread; the projector is updated in the GUI thread via a
blocking signal so the engine (calibration.procedure) stays UI-agnostic.
"""

from __future__ import annotations

import os
import sys
import tempfile
import threading
import time
import traceback
from typing import Callable, List, Optional

import cv2
import numpy as np
from PySide2 import QtCore, QtGui, QtWidgets

from ..utils.theme import BAD, GOOD, WARN  # noqa: F401  (shared with the run console)
from . import uniformity as U
from .procedure import CalibrationEngine


def to_qimage(img: np.ndarray) -> QtGui.QImage:
    """Copy a uint8 grey (h × w) or RGB (h × w × 3) array into a ``QImage``."""
    img = np.ascontiguousarray(img)
    if img.ndim == 2:
        h, w = img.shape
        return QtGui.QImage(img.data, w, h, w, QtGui.QImage.Format_Grayscale8).copy()
    h, w, _ = img.shape
    return QtGui.QImage(img.data, w, h, 3 * w, QtGui.QImage.Format_RGB888).copy()


# =========================================================================== widgets
class ImageView(QtWidgets.QWidget):
    """Aspect-preserving image display with overlays and clicks in image coordinates."""

    clicked = QtCore.Signal(float, float, int)  # x, y (image px), button
    wheeled = QtCore.Signal(float, float, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(400, 300)
        self._img: Optional[QtGui.QImage] = None
        self._size = (1, 1)
        self.circles: List[tuple] = []  # (cx, cy, r, QColor)
        self.points: List[tuple] = []  # (x, y, QColor, label)
        self.caption = ""
        self.setMouseTracking(True)

    def set_image(self, img: np.ndarray, full_size=None, max_side: int = 1200):
        """Show ``img``, downscaled so its longer side is at most ``max_side`` px.

        ``full_size`` (w, h) is the coordinate system of the overlays and clicks (default: the
        image's own size)."""
        h, w = img.shape[:2]
        self._size = full_size or (w, h)
        s = max_side / max(h, w)
        if s < 1:
            img = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
        self._img = to_qimage(img)
        self.update()

    def _geom(self):
        W, H = self.width(), self.height()
        iw, ih = self._size
        s = min(W / iw, H / ih)
        return s, (W - iw * s) / 2, (H - ih * s) / 2

    def paintEvent(self, ev):
        """Draw the image letterboxed on dark grey, then the ``circles``, ``points`` (labelled crosses) and ``caption``."""
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor(20, 20, 20))
        if self._img is None:
            return
        s, ox, oy = self._geom()
        iw, ih = self._size
        p.drawImage(QtCore.QRectF(ox, oy, iw * s, ih * s), self._img)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        for cx, cy, r, col in self.circles:
            p.setPen(QtGui.QPen(col, 2))
            p.drawEllipse(QtCore.QPointF(ox + cx * s, oy + cy * s), r * s, r * s)
        for x, y, col, label in self.points:
            p.setPen(QtGui.QPen(col, 2))
            X, Y = ox + x * s, oy + y * s
            p.drawLine(QtCore.QPointF(X - 8, Y), QtCore.QPointF(X + 8, Y))
            p.drawLine(QtCore.QPointF(X, Y - 8), QtCore.QPointF(X, Y + 8))
            if label:
                p.drawText(QtCore.QPointF(X + 6, Y - 6), label)
        if self.caption:
            p.setPen(QtGui.QColor(255, 235, 59))
            f = p.font()
            f.setPointSize(11)
            p.setFont(f)
            p.drawText(QtCore.QPointF(10, 22), self.caption)

    def _to_img(self, pos):
        s, ox, oy = self._geom()
        return (pos.x() - ox) / s, (pos.y() - oy) / s

    def mousePressEvent(self, ev):
        """Emit ``clicked(x, y, button)`` in image coordinates (button 1 = left, 2 = any other)."""
        x, y = self._to_img(ev.pos())
        self.clicked.emit(x, y, 1 if ev.button() == QtCore.Qt.LeftButton else 2)

    def wheelEvent(self, ev):
        """Emit ``wheeled(x, y, step)`` in image coordinates (step +1 = scroll up, -1 = down)."""
        x, y = self._to_img(ev.pos())
        self.wheeled.emit(x, y, 1 if ev.angleDelta().y() > 0 else -1)


class ProjectorWindow(QtWidgets.QLabel):
    """Frameless, always-on-top black window covering the projector screen (a ``size`` window
    if there is no screen), with the cursor hidden."""
    def __init__(self, screen: Optional[QtGui.QScreen], size):
        super().__init__()
        self.setWindowFlags(QtCore.Qt.FramelessWindowHint | QtCore.Qt.WindowStaysOnTopHint | QtCore.Qt.Tool)
        self.setStyleSheet("background: black")
        self.setCursor(QtCore.Qt.BlankCursor)
        if screen is not None:
            self.setGeometry(screen.geometry())
        else:
            self.resize(*size)
        self.setAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignTop)

    def show_image(self, img):
        """Show ``img`` (grey or RGB array) 1:1 from the top-left and repaint at once."""
        self.setPixmap(QtGui.QPixmap.fromImage(to_qimage(img)))
        self.repaint()


class Worker(QtCore.QThread):
    """Thread that calls ``fn`` once: emits ``done(result)``, or ``failed(message)`` with a short traceback if it raises."""
    done = QtCore.Signal(object)
    failed = QtCore.Signal(str)

    def __init__(self, fn: Callable):
        super().__init__()
        self.fn = fn

    def run(self):
        """Call ``fn`` and emit ``done`` or ``failed``."""
        try:
            self.done.emit(self.fn())
        except Exception as e:  # pragma: no cover - surfaced in the UI
            self.failed.emit(f"{e}\n{traceback.format_exc(limit=3)}")


class BusyOverlay(QtWidgets.QWidget):
    """Full-window overlay while a background task runs: dims and blocks the whole wizard
    (mouse and keyboard) and shows a dialog with the task, its live status, a progress bar
    (busy indicator when the task reports no fraction), elapsed time and, for tasks that can
    stop early, a Stop button."""

    def __init__(self, parent: QtWidgets.QWidget):
        super().__init__(parent)
        self.setAttribute(QtCore.Qt.WA_StyledBackground, False)
        self.setFocusPolicy(QtCore.Qt.StrongFocus)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setAlignment(QtCore.Qt.AlignCenter)
        self.box = QtWidgets.QFrame(self)
        self.box.setObjectName("busybox")
        self.box.setStyleSheet("#busybox { background: palette(window); border: 1px solid palette(mid); border-radius: 8px; }")
        self.box.setMinimumWidth(560)
        self.box.setMaximumWidth(760)
        b = QtWidgets.QVBoxLayout(self.box)
        b.setContentsMargins(24, 20, 24, 20)
        self.title = QtWidgets.QLabel()
        self.title.setWordWrap(True)
        self.detail = QtWidgets.QLabel()
        self.detail.setWordWrap(True)
        self.detail.setMinimumHeight(40)
        self.bar = QtWidgets.QProgressBar()
        self.bar.setTextVisible(True)
        self.elapsed = QtWidgets.QLabel()
        self.stop_btn = QtWidgets.QPushButton("Stop")
        self.stop_btn.clicked.connect(self._stop)
        for w in (self.title, self.detail, self.bar):
            b.addWidget(w)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(self.elapsed, 1)
        row.addWidget(self.stop_btn)
        b.addLayout(row)
        lay.addWidget(self.box)
        self._stop_fn: Optional[Callable] = None
        self._t0 = 0.0
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.hide()

    def start(self, label: str, stop: Optional[Callable] = None) -> None:
        """Show the overlay over the whole parent, titled ``label``, with a busy bar and the elapsed time.
        ``stop`` (optional) is called by the Stop button."""
        self._t0 = time.monotonic()
        self._stop_fn = stop
        self.title.setText(f"<h3>{label}</h3>")
        self.detail.setText("<i>working...</i>")
        self.bar.setRange(0, 0)  # busy indicator until a fraction arrives
        self.stop_btn.setVisible(stop is not None)
        self.stop_btn.setEnabled(True)
        self.stop_btn.setText("Stop")
        self._tick()
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.timer.start(500)

    def finish(self) -> None:
        """Stop the elapsed-time timer and hide the overlay."""
        self.timer.stop()
        self.hide()

    def set_status(self, label: str, frac) -> None:
        """Show ``label`` (if not empty) as the status line and, if ``frac`` is given and >= 0, switch the bar to that fraction."""
        if label:
            self.detail.setText(label)
        if frac is not None and frac >= 0:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(round(1000 * frac)))
            self.bar.setFormat(f"{100 * frac:.0f} %")

    def set_line(self, line: str) -> None:
        """Latest log line, as a fallback status for tasks that report nothing else."""
        self.detail.setText(line)

    def _stop(self) -> None:
        if self._stop_fn is not None:
            self._stop_fn()
            self.stop_btn.setEnabled(False)
            self.stop_btn.setText("Stopping...")

    def _tick(self) -> None:
        t = time.monotonic() - self._t0
        self.elapsed.setText(f"elapsed {int(t // 60)}:{int(t % 60):02d}   (the wizard is locked while this runs)")

    def paintEvent(self, ev):
        """Dim the window underneath (translucent black)."""
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor(0, 0, 0, 150))

    # swallow all input so nothing underneath can be clicked or typed into
    def mousePressEvent(self, ev):
        """Swallow the event."""
        ev.accept()

    def mouseReleaseEvent(self, ev):
        """Swallow the event."""
        ev.accept()

    def mouseDoubleClickEvent(self, ev):
        """Swallow the event."""
        ev.accept()

    def wheelEvent(self, ev):
        """Swallow the event."""
        ev.accept()

    def keyPressEvent(self, ev):
        """Swallow the event."""
        ev.accept()


class Smoother:
    """Rolling median of a live score plus its spread, so meters do not jump with
    projector/camera beat flicker or sensor noise."""

    def __init__(self, n: int):
        self.n = n
        self.v: List[float] = []

    def add(self, x: float):
        """Add ``x``; return the median of the last ``n`` values and their spread,
        (p90 - p10) / median (1.0 with fewer than 3 values)."""
        self.v = (self.v + [float(x)])[-self.n :]
        a = np.asarray(self.v)
        med = float(np.median(a))
        spread = float((np.percentile(a, 90) - np.percentile(a, 10)) / max(abs(med), 1e-9)) if len(a) >= 3 else 1.0
        return med, spread

    @property
    def full(self) -> bool:
        """True once ``n`` values have been collected."""
        return len(self.v) >= self.n

    def clear(self):
        """Forget all values."""
        self.v = []


# =========================================================================== pages
class Page(QtWidgets.QWidget):
    """Base class of a wizard step: heading, instructions and a ``body`` layout for its controls.

    ``complete`` puts a tick on the step in the step list; ``live`` makes the window show the
    camera through :meth:`tick` (otherwise the page fills the view itself)."""
    title = ""
    instructions = ""
    live = True  # show the live camera in the main view

    def __init__(self, win: "CalibrationWindow"):
        super().__init__()
        self.win = win
        self.E: CalibrationEngine = win.E
        lay = QtWidgets.QVBoxLayout(self)
        h = QtWidgets.QLabel(f"<h2>{self.title}</h2>")
        self.heading = h  # the window prefixes the step number
        lay.addWidget(h)
        t = QtWidgets.QLabel(self.instructions)
        t.setWordWrap(True)
        t.setTextFormat(QtCore.Qt.RichText)
        lay.addWidget(t)
        self.body = QtWidgets.QVBoxLayout()
        lay.addLayout(self.body)
        lay.addStretch(1)
        self.complete = False

    def enter(self):
        """Called when the page is shown; pages set their rig state here. Default: nothing."""
        pass

    def leave(self):
        """Called when another page is shown. Default: nothing."""
        pass

    def tick(self, frame):  # live frame hook (GUI thread)
        """Live-frame hook (GUI thread, ``live`` pages only): return the image to show. Default: the frame unchanged."""
        return frame

    def button(self, text, fn):
        """Add a push button that calls ``fn`` to the body and return it."""
        b = QtWidgets.QPushButton(text)
        b.clicked.connect(fn)
        self.body.addWidget(b)
        return b

    def label(self, text=""):
        """Add a word-wrapped rich-text label to the body and return it."""
        lb = QtWidgets.QLabel(text)
        lb.setWordWrap(True)
        lb.setTextFormat(QtCore.Qt.RichText)
        self.body.addWidget(lb)
        return lb


class SetupPage(Page):
    """Step 1, Setup: shows the camera and projector sizes, the camera ROI offset and the backlight
    state; optionally loads the arena circles and legacy markers of a previous calibration."""
    title = "Setup"
    instructions = (
        "This wizard calibrates the camera &harr; projector mapping (legacy FlyProjection method, "
        "with measured verification) and the projector's illumination uniformity.<br><br>"
        "Steps 2-3 (camera position/ROI, focus) use the IR backlight and the camera IR filter; steps 4-10 use the "
        "polarisers with the backlight off. Optionally load the arena circles and markers of a previous calibration."
    )

    def __init__(self, win):
        super().__init__(win)
        self.info = self.label("")
        row = QtWidgets.QHBoxLayout()
        self.prev = QtWidgets.QLineEdit(win.previous or "")
        b = QtWidgets.QPushButton("Browse")
        b.clicked.connect(self.browse)
        row.addWidget(self.prev)
        row.addWidget(b)
        self.body.addLayout(row)
        self.button("Load previous values", self.load_prev)

    def enter(self):
        """Experiment conditions (projector black, IR backlight on, experiment exposure); fills in the rig info. Always complete."""
        r = self.E.rig
        self.E.show_white(0)  # experiment conditions for the opening view: projector dark,
        ok = r.set_backlight(True)
        self.E.use_experiment_exposure()  # IR backlight, experiment exposure (not a 40 ms calibration exposure)
        self.info.setText(
            f"Camera: {r.camera_size[0]}x{r.camera_size[1]} &nbsp; Projector: {r.projector_size[0]}x{r.projector_size[1]}<br>"
            f"Camera ROI offset: ({self.E.cam_cfg.get('offset_x', 0)}, {self.E.cam_cfg.get('offset_y', 0)})<br>"
            f"IR backlight: {'on (positioning/focus); switched off for the projector steps' if ok else 'not controlled'}"
        )
        self.E.show_white(0)
        self.complete = True

    def browse(self):
        """Pick a previous calibration file (.h5), starting in the calibration store (else ``calibrations``)."""
        f, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Previous calibration", self.win.store.root if self.win.store is not None else "calibrations", "HDF5 (*.h5)")
        if f:
            self.prev.setText(f)

    def load_prev(self):
        """Load the previous file's projector and camera arena circles into the engine and its legacy
        markers into ``win.prev_markers`` (:meth:`~CalibrationEngine.load_previous`, GUI thread); logs what was found."""
        p = self.prev.text().strip()
        if not p or not os.path.exists(p):
            self.win.log("no previous calibration file")
            return
        got = self.E.load_previous(p)
        if "projector" in got:
            self.E.set_projector_circle(*got["projector"])
        if "camera" in got:
            self.E.set_camera_circle(*got["camera"])
        if "markers" in got:
            self.win.prev_markers = got["markers"]
        self.win.log(f"loaded previous values from {p}: {', '.join(got)}")


class FilterPage(Page):
    """Step 4, Filters & glare (also used in the verify, edges and uniformity modes):
    white field on the projector, polarisers rotated until there is no glare, and the
    calibration exposure."""
    title = "Filters & glare"
    instructions = (
        "<ol><li>Set the <b>camera</b> filter to <b>polariser</b> and the <b>projector</b> filter to <b>polariser</b>.</li>"
        "<li>Press <b>Auto exposure</b> (the projector shows a white field). This sets the <b>calibration</b> exposure: "
        "deliberately bright so projected patterns are easy to detect, and a whole number of projector frames long "
        "so the image does not flicker. It is only used for projector measurements, never for experiments.</li>"
        "<li>Rotate the polariser(s) until the glare disappears: <b>no red (saturated) pixels</b> in the live view "
        "and the <b>hotspot ratio</b> as low as possible (green when &lt;1.5).</li>"
        "<li>Press <b>Auto exposure</b> again, then <b>Check projector visibility</b>.</li></ol>"
    )

    def __init__(self, win):
        super().__init__(win)
        self.metrics = self.label("")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Exposure (ms)"))
        self.exp = QtWidgets.QDoubleSpinBox()
        self.exp.setRange(0.05, 1000)
        self.exp.setDecimals(2)
        self.exp.setSingleStep(1)
        self.exp.valueChanged.connect(self._manual_exp)
        row.addWidget(self.exp)
        self.body.addLayout(row)
        row2 = QtWidgets.QHBoxLayout()
        row2.addWidget(QtWidgets.QLabel("White level %"))
        self.level = QtWidgets.QSpinBox()
        self.level.setRange(5, 100)
        self.level.setValue(100)
        self.level.valueChanged.connect(lambda v: self.E.show_white(v / 100))
        row2.addWidget(self.level)
        self.body.addLayout(row2)
        self.button("Auto exposure", self.auto)
        self.button("Check projector visibility", self.vis)
        self.history: List[float] = []

    def enter(self):
        """IR backlight off, white field at the chosen level, calibration exposure (measured first with
        :meth:`auto` if it is not known yet)."""
        self.E.rig.set_backlight(False)
        self.E.show_white(self.level.value() / 100)
        if self.E.calibration_exposure_us is None:
            self.auto()
        else:
            self.E.use_calibration_exposure()
            self._sync_exp()

    def _sync_exp(self):
        self.exp.blockSignals(True)
        self.exp.setValue(self.E.rig.exposure_us / 1000)
        self.exp.blockSignals(False)

    def tick(self, frame):
        """Glare metrics on a 4× subsampled frame; saturated pixels (>= 250) shown red. Complete while
        under 1 % of pixels are saturated."""
        m = self.E.glare_metrics(frame[::4, ::4])
        self.history = (self.history + [m["hotspot_ratio"]])[-40:]
        col = GOOD if m["saturated_pct"] < 0.05 and m["hotspot_ratio"] < 1.5 else (WARN if m["hotspot_ratio"] < 3 else BAD)
        if m["saturated_pct"] > 20:
            self.metrics.setText(f"<span style='color:{BAD}; font-size:15px'><b>over-exposed ({m['saturated_pct']:.0f}% saturated)</b> &mdash; press Auto exposure</span>")
            self.complete = False
            vis = cv2.cvtColor(frame.astype(np.uint8), cv2.COLOR_GRAY2RGB)
            vis[frame >= 250] = (255, 0, 0)
            return vis
        spark = "".join("▁▂▃▄▅▆▇█"[min(7, int(h / max(max(self.history), 1e-6) * 7.99))] for h in self.history)
        self.metrics.setText(
            f"<span style='color:{col}; font-size:15px'><b>hotspot ratio {m['hotspot_ratio']:.2f}</b> &nbsp; saturated {m['saturated_pct']:.2f}%</span><br>"
            f"p99 {m['p99']:.0f} &nbsp; median lit {m['median_lit']:.0f}<br><tt>{spark}</tt>"
        )
        self.complete = m["saturated_pct"] < 1.0
        vis = cv2.cvtColor(frame.astype(np.uint8), cv2.COLOR_GRAY2RGB)
        vis[frame >= 250] = (255, 0, 0)
        return vis

    def _manual_exp(self, v):
        self.E.rig.set_exposure(v * 1000)
        self.E.calibration_exposure_us = v * 1000  # manual override is remembered for the projector steps

    def auto(self):
        """Run :meth:`~CalibrationEngine.auto_exposure` (calibration exposure) in the worker, then update
        the exposure box and show the white field again."""
        def done(e):
            """Refresh the exposure box and show the white field again."""
            self._sync_exp()
            self.E.show_white(self.level.value() / 100)

        self.win.run(lambda: self.E.auto_exposure(), done)

    def vis(self):
        """Run :meth:`~CalibrationEngine.visibility` in the worker and log the white-black p90 (OK from
        20 grey levels), then show the white field again."""
        def done(c):
            """Log the visibility contrast with its verdict and show the white field again."""
            self.win.log(f"projector visibility: white-black p90 = {c:.0f} grey levels ({'OK' if c >= 20 else 'TOO LOW - filters?'})")
            self.E.show_white(self.level.value() / 100)

        self.win.run(lambda: self.E.visibility(), done)


class CameraPositionPage(Page):
    """Step 2, Camera position & ROI: centre the camera on the arena using the full sensor (IR
    backlight) and pick the 2048² ROI. The experiment exposure is measured here."""
    title = "Camera position & ROI"
    instructions = (
        "<ol><li>Camera filter: <b>IR</b>. The IR backlight is switched <b>on</b>; the camera shows the <b>full sensor</b>.</li>"
        "<li>Move the camera (swing / height) until the arena is centred: the <b>green</b> circle is the detected "
        "arena edge, the <b>cyan</b> square the 2048&sup2; ROI it would get. Aim for the arrow to vanish; the "
        "sensor only allows &plusmn;8 px of vertical ROI shift, so vertical centring must be physical.</li>"
        "<li>Press <b>Set ROI on arena</b>.</li></ol>"
        "The <b>experiment exposure</b> (what the tracker will see) is measured automatically on entering this page "
        "and saved with the calibration."
    )

    def __init__(self, win):
        super().__init__(win)
        self.res = self.label("")
        self.button("Experiment auto exposure (IR)", lambda: self.win.run(self.E.estimate_experiment_exposure))
        self.button("Set ROI on arena", self.set_roi)
        self.pos = None
        self._n = 0

    def enter(self):
        """IR backlight on, projector black; in the worker: full sensor, then
        :meth:`~CalibrationEngine.estimate_experiment_exposure`."""
        # IR mode = experiment conditions: the experiment exposure is (re-)estimated here, on the
        # backlit arena, and used for positioning, ROI and camera focus.
        self.E.rig.set_backlight(True)
        self.E.show_white(0)
        self.win.run(lambda: (self.E.full_sensor(), self.E.estimate_experiment_exposure()))

    def leave(self):
        """If an ROI was chosen (``report['roi']``), restore it in the worker (:meth:`~CalibrationEngine.restore_roi`)."""
        # Leaving (forward or back) must never leave the camera on the full sensor once an
        # ROI has been chosen: every later step measures geometry in ROI coordinates.
        if self.E.report.get("roi"):
            self.win.run(self.E.restore_roi)

    def tick(self, frame):
        """Every 6th frame, find the arena edge on a 4× downscaled frame; draw it (green), the ROI it
        would get (cyan) and an arrow to the sensor centre, and show the offset in mm."""
        self._n += 1
        if self._n % 6 == 0:  # ~2 Hz edge detection on a 4x downscaled frame
            from . import legacy_method as L

            small = cv2.resize(frame, (frame.shape[1] // 4, frame.shape[0] // 4), interpolation=cv2.INTER_AREA)
            res = L.detect_arena_edge(small.astype(np.float32), polarity=0)
            self.pos = None if res is None else self.E.position_from_circle(res[0] * 4, res[1] * 4, (frame.shape[1], frame.shape[0]))
        vis = cv2.cvtColor(frame.astype(np.uint8), cv2.COLOR_GRAY2RGB)
        h, w = frame.shape[:2]
        cv2.drawMarker(vis, (w // 2, h // 2), (255, 255, 255), cv2.MARKER_CROSS, 120, 3)
        p = self.pos
        if p is None:
            self.res.setText(f"<span style='color:{BAD}'>arena edge not found &mdash; check IR backlight / exposure</span>")
            return vis
        c = tuple(int(v) for v in p["center"])
        cv2.circle(vis, c, int(p["radius"]), (0, 255, 0), 6)
        ox, oy = p["roi_offset"]
        cv2.rectangle(vis, (ox, oy), (ox + 2048, oy + 2048), (0, 255, 255), 5)
        off = np.asarray(p["offset_mm"])
        if np.hypot(*off) > 0.5:
            cv2.arrowedLine(vis, c, (w // 2, h // 2), (255, 80, 80), 8, tipLength=0.15)
        ok = p["roi_fits"] and abs(p["offset_px"][1]) <= p["slack_px"][1] + 2
        col = GOOD if ok and np.hypot(*off) < 3 else (WARN if p["roi_fits"] else BAD)
        self.res.setText(
            f"<span style='color:{col}; font-size:15px'><b>arena offset from sensor centre: x {off[0]:+.1f} mm, y {off[1]:+.1f} mm</b></span><br>"
            f"arena radius {p['radius']:.0f} px &rarr; {self.E.arena_mm / p['radius'] * 1000:.1f} &micro;m/px; "
            f"ROI margin {p['roi_margin_px']:.0f} px {'(fits)' if p['roi_fits'] else '(DOES NOT FIT: move camera)'}"
        )
        return vis

    def set_roi(self):
        """In the worker: full sensor, :meth:`~CalibrationEngine.camera_position` (error if no edge),
        record ``quality['camera_position']``, then :meth:`~CalibrationEngine.apply_roi` on the arena.
        Complete once the ROI is set."""
        def work():
            """Find the arena on the full sensor, record its position and set the ROI on it."""
            self.E.full_sensor()
            pos = self.E.camera_position()
            if pos is None:
                raise RuntimeError("arena edge not found")
            self.E.quality["camera_position"] = {"offset_mm": pos["offset_mm"].round(2).tolist(), "roi_margin_px": round(pos["roi_margin_px"], 1)}
            return self.E.apply_roi(center=pos["center"], radius=pos["radius"])

        def done(roi):
            """Show the ROI that was set and mark the step complete."""
            self.res.setText(self.res.text() + f"<br><span style='color:{GOOD}'>ROI set: {roi['width']}x{roi['height']}+{roi['offset_x']}+{roi['offset_y']}</span>")
            self.complete = True

        self.win.run(work, done)


class CameraFocusPage(Page):
    """Step 3, Camera focus: sharpness meter on a clicked fly-sized object (IR backlight, experiment exposure)."""
    title = "Camera focus"
    instructions = (
        "Place a <b>fly-sized object</b> with fine detail (e.g. a dead fly) in the arena. <b>Click it</b> in the live view "
        "to select it, then turn the camera focus ring to <b>maximise the sharpness</b> (the bar shows the best value "
        "seen so far). The zoomed inset is shown top-left."
    )

    def __init__(self, win):
        super().__init__(win)
        self.res = self.label("click the object in the live view")
        self.button("Reset best", self.reset)
        self.box = None
        self.best = 0.0
        self.hist: List[float] = []
        self.smooth = Smoother(8)

    def enter(self):
        """Projector black, IR backlight on, experiment exposure; listen to clicks on the live view."""
        # experiment conditions: projector dark (a white field left by step 4 would add to the IR
        # image whenever the camera is not on its IR filter), IR backlight on, experiment exposure
        self.E.show_white(0)
        self.E.rig.set_backlight(True)
        self.E.use_experiment_exposure()
        self.win.view.clicked.connect(self.click)

    def leave(self):
        """Stop listening to clicks on the live view."""
        try:
            self.win.view.clicked.disconnect(self.click)
        except Exception:
            pass

    def reset(self):
        """Forget the best sharpness and the history."""
        self.best = 0.0
        self.hist = []
        self.smooth.clear()

    def click(self, x, y, b):
        """Select a 120 px box around the click and reset the meter."""
        r = 60
        self.box = (x - r, y - r, x + r, y + r)
        self.reset()

    def tick(self, frame):
        """8-frame rolling median of :meth:`~CalibrationEngine.focus_score` in the box, with a zoomed inset
        top-left. Complete above 95 % of the best value seen."""
        vis = cv2.cvtColor(frame.astype(np.uint8), cv2.COLOR_GRAY2RGB)
        if self.box is None:
            return vis
        s, spread = self.smooth.add(self.E.focus_score(frame, self.box))
        if self.smooth.full:
            self.best = max(self.best, s)
        self.hist = (self.hist + [s])[-60:]
        frac = s / max(self.best, 1e-9)
        col = GOOD if frac > 0.95 else (WARN if frac > 0.7 else BAD)
        spark = "".join("▁▂▃▄▅▆▇█"[min(7, int(h / max(self.best, 1e-9) * 7.99))] for h in self.hist)
        self.res.setText(f"<span style='color:{col}; font-size:15px'><b>sharpness {s:.1f}</b> ({100 * frac:.0f}% of best {self.best:.1f})</span><br><tt>{spark}</tt>")
        self.complete = frac > 0.95
        self.E.quality["camera_focus"] = {"score": round(s, 2), "best": round(self.best, 2)}
        x0, y0, x1, y1 = [int(v) for v in self.box]
        cv2.rectangle(vis, (x0, y0), (x1, y1), (0, 255, 255), 3)
        crop = vis[max(0, y0) : y1, max(0, x0) : x1]
        if crop.size:
            z = cv2.resize(crop, (min(600, vis.shape[1] // 3), min(600, vis.shape[1] // 3)), interpolation=cv2.INTER_NEAREST)
            vis[: z.shape[0], : z.shape[1]] = z
        return vis


class ProjectorFocusPage(Page):
    """Step 5, Projector focus: the legacy grid pattern on the projector, its sharpness measured
    through the camera (30-frame rolling median, ~1 s)."""
    title = "Projector focus"
    instructions = (
        "The projector shows a fine grid (legacy focus pattern). Turn the <b>projector focus</b> to maximise the "
        "sharpness of the grid in the camera image (centre of the arena). Exposure is kept from the previous step."
    )

    def __init__(self, win):
        super().__init__(win)
        self.res = self.label("")
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("grid step (px)"))
        self.step = QtWidgets.QSpinBox()
        self.step.setRange(5, 100)
        self.step.setValue(20)
        self.step.valueChanged.connect(lambda v: self.E.rig.show(self.E.grid_image(v)))
        row.addWidget(self.step)
        self.body.addLayout(row)
        self.button("Reset best", self.reset)
        self.best = 0.0
        self.smooth = Smoother(30)  # ~1 s of frames: rides out projector/camera beat flicker
        self.hist: List[float] = []

    def reset(self):
        """Forget the best sharpness and the history."""
        self.best = 0.0
        self.smooth.clear()
        self.hist = []

    def enter(self):
        """IR backlight off, calibration exposure, the grid on the projector (``grid step`` px)."""
        self.E.rig.set_backlight(False)
        self.E.use_calibration_exposure()
        self.E.rig.show(self.E.grid_image(self.step.value()))
        self.reset()

    def tick(self, frame):
        """:meth:`~CalibrationEngine.projector_focus_score` (a centre box of the frame if the camera arena
        is not known yet), smoothed, with a flicker readout. Complete above 95 % of the best value seen."""
        if self.E.cc is None:
            h, w = frame.shape[:2]
            r = 0.3 * min(h, w)
            box = (w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r)
            raw = self.E.focus_score(frame, box)
        else:
            raw = self.E.projector_focus_score(frame)
        s, spread = self.smooth.add(raw)
        if self.smooth.full:
            self.best = max(self.best, s)
        self.hist = (self.hist + [s])[-60:]
        frac = s / max(self.best, 1e-9)
        col = GOOD if frac > 0.97 else (WARN if frac > 0.8 else BAD)
        spark = "".join("▁▂▃▄▅▆▇█"[min(7, int(h / max(self.best, 1e-9) * 7.99))] for h in self.hist)
        steady = "steady" if spread < 0.03 else f"flicker &plusmn;{50 * spread:.0f}%"
        self.res.setText(
            f"<span style='color:{col}; font-size:15px'><b>grid sharpness {s:.0f}</b> ({100 * frac:.0f}% of best {self.best:.0f})</span>"
            f"<br>1 s median; {steady}<br><tt>{spark}</tt>"
        )
        self.complete = frac > 0.95
        self.E.quality["projector_focus"] = {"score": round(s, 1), "best": round(self.best, 1)}
        return frame


class ProjectorArenaPage(Page):
    """Manual projector arena: only with ``--manual-arena``, before Arena edges. Auto (AprilTag) or
    spin boxes, preview clicks, scroll and keys set the projector arena circle."""
    title = "Projector arena"
    instructions = (
        "<b>Recommended: press Auto.</b> It projects an AprilTag, maps the <b>physical arena edge</b> measured in "
        "step 2 into projector pixels and shows it as a ring. <b>Look at the rig</b>: the ring should sit on the "
        "dish rim all the way round (this is the check that does not depend on the camera). It is refined "
        "automatically from the dense maps in step 9.<br>"
        "Manual fallback: align the projected circle with the arena edge.<br>"
        "&bull; Click in the <b>projector preview</b> (small) to move the centre; scroll to change the radius.<br>"
        "&bull; Fine-tune with the spin boxes or keys: arrows move (Shift = 10 px), +/- radius.<br>"
        "&bull; <i>Filled</i> lights the whole arena, which makes the edge easier to judge."
    )

    def __init__(self, win):
        super().__init__(win)
        g = QtWidgets.QGridLayout()
        self.spins = []
        for i, (name, mx) in enumerate((("centre x", 2000), ("centre y", 2000), ("radius", 2000))):
            sp = QtWidgets.QDoubleSpinBox()
            sp.setRange(0, mx)
            sp.setDecimals(1)
            sp.valueChanged.connect(self.changed)
            g.addWidget(QtWidgets.QLabel(name), i, 0)
            g.addWidget(sp, i, 1)
            self.spins.append(sp)
        self.body.addLayout(g)
        self.button("Auto: from the physical arena edge", self.auto)
        self.res = self.label("")
        self.filled = QtWidgets.QCheckBox("Filled")
        self.filled.toggled.connect(self.changed)
        self.body.addWidget(self.filled)
        self.preview = ImageView()
        self.preview.setMinimumSize(320, 200)
        self.preview.clicked.connect(self.click)
        self.preview.wheeled.connect(self.wheel)
        self.body.addWidget(self.preview)

    def enter(self):
        """IR backlight off, calibration exposure; load the current circle into the spin boxes and project it. Always complete."""
        self.E.rig.set_backlight(False)
        self.E.use_calibration_exposure()
        for sp, v in zip(self.spins, (*self.E.pc, self.E.pr)):
            sp.blockSignals(True)
            sp.setValue(float(v))
            sp.blockSignals(False)
        self.changed()
        self.complete = True

    def auto(self):
        """Run :meth:`~CalibrationEngine.bootstrap_projector_circle` in the worker, then load the circle and
        record its source as auto."""
        def done(r):
            """Load the auto projector circle, record its source and show it for checking by eye."""
            self._load()
            self.E.report["projector_arena_source"] = "auto: physical edge through AprilTag homography"  # registration re-derives it
            self.res.setText(f"<span style='color:{GOOD}'>auto: centre ({r[0][0]:.1f}, {r[0][1]:.1f}), r {r[1]:.1f} px</span> "
                             "&mdash; check the ring on the dish rim by eye")

        self.win.run(self.E.bootstrap_projector_circle, done)

    def _load(self):
        for sp, v in zip(self.spins, (*self.E.pc, self.E.pr)):
            sp.blockSignals(True)
            sp.setValue(float(v))
            sp.blockSignals(False)
        self.changed()

    def changed(self, *_):
        """Set the projector circle from the spin boxes, project it (ring, or filled) and redraw the
        preview. While the page is visible this records the source as ``manual``."""
        if self.E.report.get("projector_arena_source") is None or self.isVisible():
            self.E.report["projector_arena_source"] = "manual"  # registration will not overwrite it
        self.E.set_projector_circle((self.spins[0].value(), self.spins[1].value()), self.spins[2].value())
        self.E.show_circle(filled=self.filled.isChecked(), width=3)
        img = np.zeros((self.E.P[1], self.E.P[0], 3), np.uint8)
        cv2.circle(img, tuple(int(v) for v in self.E.pc), int(self.E.pr), (255, 255, 255), 3)
        self.preview.set_image(img, max_side=640)

    def click(self, x, y, b):
        """Move the centre to the clicked preview point (projector px)."""
        self.spins[0].setValue(x)
        self.spins[1].setValue(y)

    def wheel(self, x, y, d):
        """Change the radius by 2 px per scroll step."""
        self.spins[2].setValue(self.spins[2].value() + 2 * d)

    def keyPressEvent(self, ev):
        """Arrow keys move the centre, +/= and - change the radius: 1 px, or 10 px with Shift."""
        k = ev.key()
        step = 10 if ev.modifiers() & QtCore.Qt.ShiftModifier else 1
        m = {QtCore.Qt.Key_Left: (0, -step), QtCore.Qt.Key_Right: (0, step), QtCore.Qt.Key_Up: (1, -step), QtCore.Qt.Key_Down: (1, step), QtCore.Qt.Key_Plus: (2, step), QtCore.Qt.Key_Equal: (2, step), QtCore.Qt.Key_Minus: (2, -step)}
        if k in m:
            i, d = m[k]
            self.spins[i].setValue(self.spins[i].value() + d)


class EdgesPage(Page):
    """Step 6, Arena edges: the coating edge (IR, automatic) and the machined rim fitted to the
    operator's marker dots on the unwrapped rim image. Not ``live``: the view shows the rim."""
    title = "Arena edges"
    instructions = (
        "Two circles are measured every calibration:<br>"
        "&bull; <b>Coating edge</b> (orange): edge of the sprayed coating, as the IR backlight shows it. Stimuli are "
        "clipped to it and every run's arena check compares against it. Measured automatically.<br>"
        "&bull; <b>Machined rim</b> (green): your <b>marker lines</b>, visible with the projector lit. It <i>is</i> the "
        "arena radius below (scale and centre). The view shows the <b>whole rim unwrapped</b> (4 strips of 90&deg;, angle "
        "left&rarr;right, radius downward = outward, orange = coating edge). Press <b>Find marks</b> (each dot's "
        "<b>centre</b> marks the machined edge), check the red crosses, add any missed dot by clicking its centre "
        "(right click = undo; at least 4, spread around the rim), then <b>Fit machined rim</b>."
    )
    live = False

    def __init__(self, win):
        super().__init__(win)
        self.res = self.label("")
        self.button("Find marks (automatic)", self.find)
        self.button("Fit machined rim", self.fit)
        self.button("Clear clicks", self.clear)
        self.button("Re-measure (IR coating edge + rim image)", self.measure)
        self.button("No marker lines: use the coating edge as the arena", self.use_coating)
        row = QtWidgets.QHBoxLayout()
        row.addWidget(QtWidgets.QLabel("Arena (machined) radius (mm)"))
        self.mm = QtWidgets.QDoubleSpinBox()
        self.mm.setRange(1, 500)
        self.mm.setDecimals(2)
        self.mm.setValue(self.E.arena_mm)
        self.mm.valueChanged.connect(lambda v: (setattr(self.E, "arena_mm", v), self.update_label()))
        row.addWidget(self.mm)
        self.body.addLayout(row)
        self.pts: List[tuple] = []
        self.meta = None

    def enter(self):
        """Listen to clicks on the view; measure if there is no rim image yet, else redraw it."""
        self.win.view.clicked.connect(self.on_click)
        if self.E.rim_image is None:
            self.measure()
        else:
            self.redraw()
        self.update_label()

    def leave(self):
        """Stop listening to clicks on the view."""
        try:
            self.win.view.clicked.disconnect(self.on_click)
        except Exception:
            pass

    def measure(self):
        """In the worker: :meth:`~CalibrationEngine.ir_coating_edge`, then
        :meth:`~CalibrationEngine.capture_rim_image`; then redraw."""
        def work():
            """Measure the IR coating edge, then capture the projector-lit rim image."""
            self.E.ir_coating_edge()
            return self.E.capture_rim_image()

        def done(_):
            """Redraw the rim view and update the label."""
            self.redraw()
            self.update_label()

        self.win.run(work, done)

    def redraw(self):
        """Show the unwrapped rim (:meth:`~CalibrationEngine.rim_mosaic`) with the clicked points, or the
        fitted rim and its points once fitted."""
        if self.E.rim_image is None:
            return
        keep = self.E.machined_points
        if self.E.machined is None:
            self.E.machined_points = np.asarray(self.pts, float) if self.pts else None
        mosaic, self.meta = self.E.rim_mosaic()
        self.E.machined_points = keep if self.E.machined is not None else None
        self.win.view.set_image(mosaic, full_size=(mosaic.shape[1], mosaic.shape[0]), max_side=1800)
        self.win.view.caption = "unwrapped rim (projector lit): click each marker; orange = coating edge, green = fitted rim"

    def on_click(self, x, y, b):
        """Left click adds a point (mosaic -> camera px), right click removes the last one. An edit after
        a fit discards the fit (the step is no longer complete)."""
        if self.meta is None:
            return
        if b == 1:
            p = self.E.mosaic_to_camera(x, y, self.meta)
            if p is None:
                return
            self.pts.append((p[0], p[1]))
        elif self.pts:
            self.pts.pop()
        if self.E.machined is not None:  # editing after a fit: start a new fit
            self.E.machined = None
            self.complete = False
        self.redraw()
        self.update_label()

    def find(self):
        """Run :meth:`~CalibrationEngine.find_rim_marks` in the worker; the dots found replace the clicked
        points and any fit is discarded."""
        def done(pts):
            """Replace the clicked points with the marks found, discard any fit and redraw."""
            self.pts = list(pts)
            self.E.machined = None
            self.redraw()
            self.update_label()
            self.win.log("check every red cross sits on a dot centre (right click removes the last one; click to add), then Fit")

        self.win.run(self.E.find_rim_marks, done)

    def fit(self):
        """:meth:`~CalibrationEngine.set_machined_edge` on the points (GUI thread; errors are logged). A
        fit completes the step (in :meth:`update_label`)."""
        try:
            self.E.set_machined_edge(self.pts)
        except Exception as e:
            self.win.log(str(e))
            return
        self.redraw()
        self.update_label()

    def clear(self):
        """Remove the points and the fit; the camera arena circle goes back to the coating edge, if measured."""
        self.pts = []
        self.E.machined = None
        self.E.machined_points = None
        if self.E.coating is not None:
            self.E.cc, self.E.cr = self.E.coating[0].copy(), self.E.coating[1]
        self.redraw()
        self.update_label()

    def use_coating(self):
        """No marker lines: clear the rim and keep the coating edge as the arena (warning logged, noted in
        the report). Completes the step."""
        if self.E.coating is None:
            self.win.log("measure the coating edge first")
            return
        self.clear()
        self.E.report["camera_arena_source"] = "coating edge used as arena (no machined rim clicks)"
        self.win.log("WARNING arena radius now refers to the coating edge, not the machined rim")
        self.complete = True
        self.update_label()

    def update_label(self):
        """Show the coating edge, the number of points and the rim fit; complete once a rim is fitted."""
        E = self.E
        rows = []
        if E.coating is not None:
            rows.append(f"<span style='color:#ffa000'>coating edge</span>: centre ({E.coating[0][0]:.1f}, {E.coating[0][1]:.1f}), r {E.coating[1]:.1f} px")
        rows.append(f"clicked points: {len(self.pts)}")
        if E.machined is not None:
            m = E.report.get("machined_edge", {})
            rows.append(f"<span style='color:{GOOD}'><b>machined rim</b>: r {E.machined[1]:.1f} px &rarr; {E.arena_mm / E.machined[1]:.5f} mm/px, "
                        f"fit RMS {m.get('fit_rms_mm', 0):.3f} mm</span>")
            if "coating_radius_mm" in m:
                rows.append(f"coating edge at <b>{m['coating_radius_mm']:.2f} mm</b> (rim {E.arena_mm:g} mm), centres {m['coating_offset_mm']:.2f} mm apart")
            self.complete = True
        self.res.setText("<br>".join(rows))


class RegistrationPage(Page):
    """Step 7, Pattern registration: projector arena, chessboard and ~650 dense dots, all automatic."""
    title = "Pattern registration"
    instructions = (
        "Fully automatic. Press <b>Run</b>:<br>"
        "1. <b>Projector arena</b>: an AprilTag gives a coarse projector&harr;camera mapping and the coating edge "
        "from step 'Arena edges' is mapped into projector pixels (no manual alignment; refined after the maps).<br>"
        "2. A 20&times;20 <b>chessboard</b> inside it refines the mapping (used only to predict the dots).<br>"
        "3. <b>~650 dense dots</b> every 5 mm out to 2.5 mm inside the coating edge, each measured in the camera. "
        "Every 30&deg; sector must have dots near the edge (otherwise: glare/exposure/focus there).<br>"
        "If bright white fields were shown in the last 4 min (filters / focus pages), the projector shows black and "
        "<b>waits until it has cooled</b> (countdown in the log): bright white grows and shifts the image by ~0.1 mm, "
        "experiments (black / blue backgrounds) run in the cool state."
    )
    live = True

    def __init__(self, win):
        super().__init__(win)
        self.res = self.label("")
        self.button("Run", self.run_all)
        self.legacy = QtWidgets.QCheckBox("Also legacy 18 markers (comparison only)")
        self.body.addWidget(self.legacy)

    def run_all(self):
        """Run :meth:`~CalibrationEngine.register` in the worker (legacy 18 markers if ticked), then :meth:`done`."""
        self.win.run(lambda: self.E.register(legacy_markers=self.legacy.isChecked()), self.done)

    def done(self, r):
        """Show the projector arena, the H_refined RMS, the dots measured and any edge gaps, and overlay
        every 3rd dense dot on the view. Completes the step."""
        gaps = r.get("edge_gaps_deg") or []
        self.res.setText(
            f"<span style='color:{GOOD}'>projector arena &#10003; chessboard &#10003; dense dots &#10003;</span><br>"
            f"projector arena: centre ({self.E.pc[0]:.1f}, {self.E.pc[1]:.1f}), r {self.E.pr:.1f} px<br>"
            f"H_refined RMS {r['H_refined_rms_proj_px']:.2f} projector px<br>"
            f"dense dots: {r['n_detected']}/{r['n_dots']} measured, out to {r['max_radius_mm']:.1f} mm"
            + (f"<br><span style='color:{WARN}'>edge gaps at {gaps} deg</span>" if gaps else "")
        )
        self.complete = True
        if self.E.dense is not None:
            self.win.view.points = [(x, y, QtGui.QColor(0, 255, 255), "") for x, y in self.E.dense[1][::3]]

    def leave(self):
        """Remove the dot overlay."""
        self.win.view.points = []


def stability_plot(rows, w: int = 1400, h: int = 700) -> Optional[np.ndarray]:
    """Lines vs time (min): held-out RMS, |shift|, scale at rim, rotation at rim, remainder (mm)."""
    if not rows:
        return None
    t = np.array([r["t_s"] for r in rows]) / 60.0
    series = [("held-out RMS", [r["rms_mm"] for r in rows], (255, 255, 255)),
              ("|shift|", [np.hypot(r["shift_x_mm"] or 0, r["shift_y_mm"] or 0) for r in rows], (80, 200, 255)),
              ("scale @rim", [r["scale_at_rim_mm"] or 0 for r in rows], (255, 160, 0)),
              ("rotation @rim", [r["rotation_at_rim_mm"] or 0 for r in rows], (255, 80, 200)),
              ("remainder", [r["remainder_mm"] or 0 for r in rows], (120, 255, 120))]
    allv = np.concatenate([np.asarray(v, float) for _, v, _ in series])
    lo, hi = min(0.0, float(np.nanmin(allv))), max(0.05, float(np.nanmax(allv)))
    img = np.full((h, w, 3), 20, np.uint8)
    L, R, T, B = 90, 30, 30, 60

    def X(x):
        """Map time (min) to the plot's x pixel."""
        return int(L + (x - t.min()) / max(t.max() - t.min(), 1e-6) * (w - L - R))

    def Y(y):
        """Map a value (mm) to the plot's y pixel."""
        return int(h - B - (y - lo) / (hi - lo) * (h - T - B))

    for yv in np.linspace(lo, hi, 6):
        cv2.line(img, (L, Y(yv)), (w - R, Y(yv)), (60, 60, 60), 1)
        cv2.putText(img, f"{yv:+.3f}", (5, Y(yv) + 5), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
    cv2.line(img, (L, Y(0)), (w - R, Y(0)), (130, 130, 130), 1)
    for k, (name, v, col) in enumerate(series):
        pts = np.c_[[X(x) for x in t], [Y(y) for y in v]].astype(np.int32)
        cv2.polylines(img, [pts], False, col, 2, cv2.LINE_AA)
        cv2.putText(img, name, (L + 10 + 230 * k, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, col, 2)
    cv2.putText(img, f"time (min) {t.min():.1f} .. {t.max():.1f}; values in mm", (L, h - 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 1)
    loads = [r.get("load") for r in rows]
    for i in range(len(rows)):  # mark load changes
        if loads[i] is not None and (i == 0 or loads[i] != loads[i - 1]):
            x = X(t[i])
            cv2.line(img, (x, T), (x, h - B), (110, 110, 110), 1)
            cv2.putText(img, str(loads[i]), (x + 4, h - B - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (220, 220, 120), 1)
    return img


class VerifyPage(Page):
    """Step 8, Maps & verification: build the dense map and run the verification suite; optional
    stability test. Not ``live``: the view shows the results."""
    title = "Maps & verification"
    instructions = (
        "Builds the <b>dense</b> projector&rarr;camera map (thin-plate spline through the measured dots, smoothing chosen "
        "by cross-validation) and runs the <b>verification suite</b>, every pattern drawn in camera space and projected "
        "through the map exactly as experiments are:<br>"
        "&bull; <b>Held-out dot lattice</b> (pass/fail): dots half-way between the fitted ones, never used in the fit, "
        "to 1 mm inside the coating edge &mdash; the stimulus position error everywhere (tolerance RMS 0.1 mm, p95 0.2).<br>"
        "&bull; <b>Radial grid</b>: rings every 5 mm + spokes over the IR arena (line features; visual check).<br>"
        "&bull; <b>Multi-scale chessboards</b>: 19 boards from the centre to the edge (corner features).<br>"
        "Use the buttons to view each result."
    )
    live = False

    def __init__(self, win):
        super().__init__(win)
        self.res = self.label("")
        self.button("Build map && verify", self.run_)
        row = QtWidgets.QHBoxLayout()
        for name, fn in (("held-out", "heldout_image"), ("radial", "radial_grid_image"), ("chessboards", "multiboard_image")):
            b = QtWidgets.QPushButton(f"show {name}")
            b.clicked.connect(lambda _=False, fn=fn, name=name: self.show(fn, name))
            row.addWidget(b)
        self.body.addLayout(row)
        self.legacy = QtWidgets.QCheckBox("also build legacy maps (comparison only; not saved as the calibration)")
        self.body.addWidget(self.legacy)
        st = QtWidgets.QHBoxLayout()
        st.addWidget(QtWidgets.QLabel("Stability test"))
        self.st_min = QtWidgets.QSpinBox()
        self.st_min.setRange(1, 240)
        self.st_min.setValue(20)
        self.st_min.setSuffix(" min")
        st.addWidget(self.st_min)
        self.st_load = QtWidgets.QComboBox()
        self.st_load.addItems(["white between checks", "dark between checks"])
        st.addWidget(self.st_load)
        b1 = QtWidgets.QPushButton("Start")
        b1.clicked.connect(self.stability)
        b2 = QtWidgets.QPushButton("Stop")
        b2.clicked.connect(lambda: setattr(self, "_stop", True))
        st.addWidget(b1)
        st.addWidget(b2)
        self.body.addLayout(st)
        self.label("<i>Stability test: keeps this map fixed and re-measures the held-out lattice every 30 s; the plot "
                   "splits the error into shift / scale / rotation (projector drift: heat, focus) and remainder. "
                   "Log: stability_*.csv in the calibration store's logs/</i>")
        self._stop = False

    def stability(self):
        """Run :meth:`~CalibrationEngine.stability_test` in the worker for the chosen minutes (a check
        every 30 s, white or dark in between, with a Stop button), then plot it. Needs a built map."""
        if "dense" not in self.E.maps and not self.E.maps:
            self.win.log("build the map first")
            return
        self._stop = False
        load = "white" if self.st_load.currentIndex() == 0 else "dark"
        dur = 60.0 * self.st_min.value()

        def prog(label, frac):
            """Forward stability-test progress to the window's progress and status signals."""
            self.win.progress_signal.emit(int(frac * 100))
            self.win.status_signal.emit(str(label), float(frac))

        def done(rows):
            """Show the stability plot of the test's rows in the view."""
            img = stability_plot(rows)
            if img is not None:
                self.win.view.set_image(img, full_size=(img.shape[1], img.shape[0]))
                self.win.view.caption = "stability: held-out error vs time with a fixed map"

        self.win.run(lambda: self.E.stability_test(dur, 30.0, load, stop=lambda: self._stop, progress=prog), done,
                     label=f"Stability test ({self.st_min.value():g} min)", stop=lambda: setattr(self, "_stop", True))

    def run_(self):
        """In the worker: :meth:`~CalibrationEngine.build_maps`, :meth:`~CalibrationEngine.verify`,
        :meth:`~CalibrationEngine.verify_all`, then :meth:`~CalibrationEngine.adopt_derived_projector_circle`;
        then :meth:`done`."""
        def work():
            """Build and verify the maps, then adopt the derived projector circle; return all three results."""
            self.E.build_maps(legacy=self.legacy.isChecked())
            self.E.verify()
            suite = self.E.verify_all()
            before = (self.E.pc.copy(), self.E.pr)
            derived = self.E.adopt_derived_projector_circle()
            return suite, before, derived

        self.win.run(work, self.done)

    def done(self, r):
        """Show the dense fit, the suite verdicts and the re-derived projector arena, then the held-out
        image. Complete only if the suite passed."""
        suite, before, derived = r
        rows = []
        f = self.E.report.get("dense_fit")
        if f:
            rows.append(f"dense map: {f['n_dots']} dots, cross-validated error <b>{f['cv_rms_mm']:.3f} mm</b>")
        for key in ("heldout", "radial", "multiboard"):
            v = suite.get(key) or {}
            ok = v.get("pass")
            col = GOOD if ok else (WARN if key == "multiboard" else BAD)
            tag = "PASS" if ok else ("CHECK" if key == "multiboard" else "FAIL")
            rows.append(f"<span style='color:{col}'><b>{tag}</b></span> {v.get('message', '')}")
        cb = suite.get("chessboard")
        if cb:
            rows.append(f"centred chessboard: RMS {cb['rms_mm']:.3f} mm, max {cb['max_mm']:.3f} mm")
        for m, v in self.E.verification.items():
            if m in self.E.maps and m != self.E.method and v:
                rows.append(f"<i>legacy {m}: chessboard RMS {v['rms_mm']:.3f} mm</i>")
        if derived is not None:
            rows.append(f"projector arena re-derived from the coating edge through the map (moved {np.hypot(*(derived[0] - before[0])):.1f} px)")
        head = f"<h3 style='color:{GOOD if suite.get('pass') else BAD}'>{'VERIFIED' if suite.get('pass') else 'NOT VERIFIED'}</h3>"
        self.res.setText(head + "<br>".join(rows))
        self.complete = bool(suite.get("pass"))
        self.show("heldout_image", "held-out")

    def show(self, fn, name):
        """Show the engine image ``fn`` (held-out, radial or chessboards) with its caption; logs if there
        is no result yet. Note: this shadows ``QWidget.show``."""
        img = getattr(self.E, fn)()
        if img is None:
            self.win.log(f"no {name} result yet")
            return
        self.win.view.set_image(img, full_size=(img.shape[1], img.shape[0]))
        self.win.view.caption = {"held-out": "held-out lattice: error vectors x50 (yellow < 0.05 mm)",
                                 "radial": "radial grid: projected (magenta) vs intended (green) over the IR arena, errors x20",
                                 "chessboards": "multi-scale chessboards: corner errors x50 (green < 0.05 mm)"}[name]


class UniformityPage(Page):
    """Step 9, Illumination uniformity (also the uniformity-only mode): measure, verify and refine
    the flat-field correction; optional two-angle glare map. Optional, so always complete."""
    title = "Illumination uniformity"
    instructions = (
        "Filters: <b>switch the projector filter to none now</b> (as in experiments: the polariser would change the light "
        "pattern being corrected); camera stays on the polariser; backlight off.<br>"
        "<b>Measure</b> sweeps every colour from 4 % to 100 % drive (dim levels get long exposures), measures the "
        "projector's response curve and the brightness pattern across the arena (the projector is off-axis), and "
        "builds a correction that attenuates the brighter regions at <b>every</b> drive level. <b>Verify correction</b> "
        "projects corrected fields at 100/75/50/25/10 % and gradients across the arena, exactly as the renderer will, "
        "and measures what is left (pass: CV &le; 1 % from 25 %, &le; 2 % at 10 %, gradients &le; 1.5 % from 50 % drive; below that stray light dominates and is reported). "
        "<b>Refine</b> repeats verify + correct until it passes."
    )
    live = False

    def __init__(self, win):
        super().__init__(win)
        g = QtWidgets.QGridLayout()
        self.frames = QtWidgets.QSpinBox()
        self.frames.setRange(1, 500)
        self.frames.setValue(10)  # each field is smoothed over 3 mm: thousands of pixels; 10 frames is plenty
        self.smooth = QtWidgets.QDoubleSpinBox()
        self.smooth.setRange(2.0, 20)  # finer would "correct" surface specks
        self.smooth.setValue(3.0)
        self.pct = QtWidgets.QDoubleSpinBox()
        self.pct.setRange(0, 50)
        self.pct.setValue(2.0)
        for i, (n, w) in enumerate((("frames per level", self.frames), ("smoothing (mm)", self.smooth), ("target percentile", self.pct))):
            g.addWidget(QtWidgets.QLabel(n), i, 0)
            g.addWidget(w, i, 1)
        self.body.addLayout(g)
        self.button("Measure", self.measure)
        self.button("Verify correction", self.verify)
        self.button("Refine correction (closed loop, ~3 rounds)", self.refine)
        gl = QtWidgets.QHBoxLayout()
        for lab, tip in (("A", "Glare map A (current polariser angle)"), ("B", "Glare map B (after rotating the CAMERA polariser ~20-30 deg)")):
            b = QtWidgets.QPushButton(tip)
            b.clicked.connect(lambda _=False, lab=lab: self.win.run(lambda: self.E.glare_capture(lab)))
            gl.addWidget(b)
        self.body.addLayout(gl)
        self.label("<i>Optional, before Measure: specular glare changes with the polariser angle, real illumination does not. "
                   "Capture A, rotate the camera polariser ~20-30&deg;, capture B, rotate back (check the glare page), then Measure. "
                   "Without it, compact spots &gt;3% above the smooth fall-off are treated as glare.</i>")
        self.use = QtWidgets.QCheckBox("Include correction in calibration")
        self.use.setChecked(True)
        self.use.toggled.connect(lambda on: setattr(self.E, "use_flatfield", on))
        self.body.addWidget(self.use)
        self.progress = QtWidgets.QProgressBar()
        self.body.addWidget(self.progress)
        win.progress_signal.connect(self.progress.setValue)
        self.res = self.label("")
        self.levels = U.SWEEP_LEVELS  # drive levels of the sweep (the autotest uses fewer)
        self.complete = True  # optional step

    def _prog(self, label, frac):
        self.win.progress_signal.emit(int(frac * 100))
        self.win.status_signal.emit(str(label), float(frac))

    def measure(self):
        """Run :meth:`~CalibrationEngine.measure_uniformity` in the worker with the page's frames,
        smoothing and target percentile, then show the result."""
        self.win.run(lambda: self.E.measure_uniformity(levels=self.levels, n_frames=self.frames.value(), smooth_mm=self.smooth.value(), target_percentile=self.pct.value(), progress=self._prog), self.show_res)

    def verify(self):
        """Run :meth:`~CalibrationEngine.verify_uniformity` in the worker (needs a measurement), then show the result."""
        if self.E.uniformity is None:
            self.win.log("measure first")
            return
        self.win.run(lambda: self.E.verify_uniformity(n_frames=self.frames.value(), progress=self._prog), self.show_res)

    def refine(self):
        """Run :meth:`~CalibrationEngine.refine_uniformity` (up to 3 rounds) in the worker (needs a
        measurement), then show the result."""
        if self.E.uniformity is None:
            self.win.log("measure first")
            return
        self.win.run(lambda: (self.E.refine_uniformity(iterations=3, n_frames=self.frames.value(), progress=self._prog), self.E.uniformity)[1],
                     self.show_res)

    def show_res(self, res):
        """Show per-channel CV before and after correction (per level, gradient, stray light) and the
        verdict, and the before/after brightness figure in the view."""
        self.progress.setValue(100)
        lines = []
        per_level = getattr(res, "metrics_levels", None) or {}
        for c in U.CHANNELS:
            b = res.metrics_before[c]
            sep = (getattr(res, "separability", None) or {}).get(c)
            ok = (getattr(res, "levels_ok", None) or {}).get(c)
            s = f"<b>{c}</b>: uncorrected CV {100 * b['cv']:.1f}%, min/max {b['min_over_max']:.2f}"
            if ok:
                s += f"; response down to {100 * min(ok):g}%"
            if sep is not None and not sep["pass"]:
                s += f" <span style='color:{BAD}'>pattern changes with level ({100 * sep['std']:.1f}%)</span>"
            if c in per_level:
                cells = []
                for lv, st in sorted(per_level[c].items(), reverse=True):
                    tol = U.TOL_CV if lv >= 0.25 else U.TOL_CV_DIM
                    cells.append(f"{100 * lv:g}% <span style='color:{GOOD if st['cv'] <= tol else BAD}'>{100 * st['cv']:.2f}%</span>")
                g = res.metrics_gradient.get(c)
                if g:
                    cells.append(f"gradient <span style='color:{GOOD if g['cv'] <= U.tol_gradient(c) else BAD}'>{100 * g['cv']:.2f}%</span>")
                    if g.get("stray") is not None:
                        cells.append(f"stray light {100 * g['stray']:.1f}% of full (not correctable)")
                s += "<br>&nbsp;&nbsp;corrected CV: " + ", ".join(cells)
            lines.append(s)
        v = getattr(res, "verdict", None)
        if v and v.get("pass") is not None:
            lines.insert(0, f"<b style='color:{GOOD if v['pass'] else BAD}'>{'VERIFIED at all levels' if v['pass'] else 'NOT uniform at every level: Refine'}</b>")
        self.res.setText("<br>".join(lines))
        cvb = [res.metrics_before[c]["cv"] for c in U.CHANNELS]
        after = getattr(res, "profile_after", None) if res.metrics_after else None
        glare = getattr(res, "glare", None)
        if after is not None and glare is not None and glare.any():
            # same treatment as "before": the glare is a camera-only reflection (it stays in every
            # measurement); show the corrected field with it filled in, outlined, excluded from CV
            ys, xs = np.nonzero(res.mask)
            pxmm = max(1.0, (xs.max() - xs.min()) / (2 * 0.95 * 72.0))
            after = np.dstack([U._soft_fill(after[..., c], res.mask, glare, pxmm) for c in range(3)])
        cva = [res.metrics_after[c]["cv"] for c in U.CHANNELS] if after is not None else None
        # "before" = the profile the correction is computed from: measured brightness with the
        # specular glare (camera-only reflection, outlined) filled in from the surrounding surface
        before = getattr(res, "profile_clean", None)
        img = U.comparison_figure(before if before is not None else res.profile, after, res.mask, getattr(res, "glare", None), cvb, cva)
        self.win.view.set_image(img, full_size=(img.shape[1], img.shape[0]), max_side=1800)
        self.win.view.caption = ("relative brightness, before" + (" and after" if after is not None else "") +
                                 " correction (same scale; white = median; black outline = glare: a reflection only the camera sees, filled in on both rows)")


class SavePage(Page):
    """Step 10, Save: store the calibration with notes, and optionally activate it."""
    title = "Save"
    instructions = ("Stores the calibration in the calibration store (one folder per calibration, with this session's log). "
                    "<b>Activate</b> makes it the one experiments use (with its camera ROI and exposure); otherwise it is kept as a "
                    "candidate (scripts/calibrations.py activate ID).")
    live = False

    def __init__(self, win):
        super().__init__(win)
        self.notes = QtWidgets.QPlainTextEdit()
        self.notes.setPlaceholderText("notes (filters, focus, anything unusual)")
        self.notes.setMaximumHeight(90)
        self.body.addWidget(self.notes)
        self.activate = QtWidgets.QCheckBox("Activate (experiments use it)")
        self.activate.setChecked(not win.simulated)
        self.activate.setEnabled(not win.simulated)  # a simulated rig's calibration is never activated
        self.body.addWidget(self.activate)
        self.force = QtWidgets.QCheckBox("activate anyway (verification suite did not pass)")
        self.body.addWidget(self.force)
        self.button("Save", self.save)
        self.res = self.label("")

    def save(self):
        """:meth:`~CalibrationEngine.save` in the GUI thread with the notes and the activate options
        (failures are logged). Completes the step."""
        try:
            out = self.E.save(out=self.win.out, activate=self.activate.isChecked(), notes=self.notes.toPlainText(), root=self.win.root,
                              simulated=self.win.simulated, force_activate=self.force.isChecked())
        except Exception as e:
            self.win.log(f"save failed: {e}")
            return
        self.win.saved = out
        self.res.setText(f"<span style='color:{GOOD}'>saved {out}</span>")
        self.complete = True


class FinishPage(Page):
    """Step 11, Back to experiment mode: filters to experiment positions and the IR backlight on. Always complete."""
    title = "Back to experiment mode"
    instructions = (
        "<ol><li>Set the <b>camera</b> filter to <b>IR</b>.</li>"
        "<li>Set the <b>projector</b> filter to <b>red</b> (red-only stimulation) or <b>none</b>.</li>"
        "<li>Press <b>IR backlight on</b> and check the live view shows the backlit arena.</li></ol>"
    )

    def __init__(self, win):
        super().__init__(win)
        self.button("IR backlight on", self.ir)
        self.button("Close", win.close)
        self.complete = True

    def enter(self):
        """Projector black."""
        self.E.show_white(0)

    def ir(self):
        """Switch the IR backlight on (logs whether it is controlled) and set the experiment exposure."""
        self.win.log(f"IR backlight on: {'ok' if self.E.rig.set_backlight(True) else 'not controlled'}")
        self.E.use_experiment_exposure()


# =========================================================================== verification mode
class VSetupPage(Page):
    """Verify: setup, the first page of the verify, edges and uniformity modes: loads the calibration
    being checked (or updated) into the engine and checks the camera ROI."""
    title = "Verify: setup"
    instructions = (
        "Checks that the <b>active calibration</b> is still valid for the rig as it is now, without changing it: "
        "camera ROI, physical arena position, projection accuracy and illumination uniformity. The report is stored "
        "with the calibration it checked (calibration store: &lt;id&gt;/verify/)."
    )

    def __init__(self, win):
        super().__init__(win)
        self.res = self.label("")

    def enter(self):
        """:meth:`~CalibrationEngine.load_for_verification` and :meth:`~CalibrationEngine.check_roi`;
        records the calibration, its store id and the ROI verdict in ``win.vreport``. Always complete."""
        cal = self.win.active_cal
        self.E.load_for_verification(cal)
        r = self.E.check_roi(cal, self.E.cam_cfg)
        self.win.vreport["calibration"] = cal.source
        self.win.vreport["roi"] = r
        e = self.win.store.find_sha1(cal.sha1) if self.win.store is not None else None
        self.win.vreport["calibration_id"] = e["id"] if e else None
        name = f"{e['id']} ({e['status']})" if e else os.path.basename(cal.source)
        self.res.setText(f"calibration: <b>{name}</b> ({cal.method})<br>ROI: " + _verdict(r))
        self.complete = True


def _verdict(r):
    if r.get("pass") is None:
        return f"<span style='color:{WARN}'>n/a</span> &mdash; {r['message']}"
    return f"<span style='color:{GOOD if r['pass'] else BAD}'><b>{'PASS' if r['pass'] else 'FAIL'}</b></span> &mdash; {r['message']}"


class VArenaPage(Page):
    """Verify: arena position. Under the IR backlight, compares the detected arena edge with the
    calibration's coating circle (1 mm); also an IR auto-exposure button."""
    title = "Verify: arena position"
    instructions = "Camera filter <b>IR</b>; the IR backlight is switched on. The arena edge is detected and compared with the calibration (tolerance 1 mm)."

    def __init__(self, win):
        super().__init__(win)
        self.button("Auto exposure (IR)", lambda: self.win.run(self.E.auto_exposure_scene))
        self.button("Check arena", self.run_)
        self.res = self.label("")

    def enter(self):
        """IR backlight on, projector black, experiment exposure."""
        self.E.rig.set_backlight(True)
        self.E.show_white(0)
        self.E.use_experiment_exposure()

    def run_(self):
        """Run :meth:`~CalibrationEngine.check_arena` in the worker; stores ``vreport['arena']``. Completes
        the step, pass or fail."""
        def done(r):
            """Store and show the arena check result and complete the step."""
            self.win.vreport["arena"] = r
            self.res.setText(_verdict(r))
            self.complete = True

        self.win.run(lambda: self.E.check_arena(self.win.active_cal), done)

    def tick(self, frame):
        """Overlay the calibration's arena circle (red) and, once checked, the detected edge (green)."""
        cal = self.win.active_cal
        self.win.view.circles = [(cal.arena_center_px[0], cal.arena_center_px[1], cal.arena_radius_px, QtGui.QColor(255, 60, 60))]
        r = self.win.vreport.get("arena", {})
        if "detected_center" in r:
            self.win.view.circles.append((r["detected_center"][0], r["detected_center"][1], r["detected_radius"], QtGui.QColor(0, 255, 0)))
        return frame


class VProjectionPage(Page):
    """Verify: projection accuracy through the calibration's map (centred chessboard, held-out
    lattice, radial grid, multi-scale chessboards). Not ``live``."""
    title = "Verify: projection accuracy"
    instructions = (
        "Projects through the active calibration: centred chessboard, <b>held-out dot lattice</b> (pass/fail: RMS 0.1 mm, "
        "p95 0.2 mm, to 1 mm inside the coating edge), <b>radial grid</b> over the IR arena and <b>multi-scale chessboards</b>."
    )
    live = False

    def __init__(self, win):
        super().__init__(win)
        self.button("Check projection", self.run_)
        row = QtWidgets.QHBoxLayout()
        for name, fn in (("held-out", "heldout_image"), ("radial", "radial_grid_image"), ("chessboards", "multiboard_image")):
            b = QtWidgets.QPushButton(f"show {name}")
            b.clicked.connect(lambda _=False, fn=fn: self._show(fn))
            row.addWidget(b)
        self.body.addLayout(row)
        self.res = self.label("")

    def _show(self, fn):
        img = getattr(self.E, fn)()
        if img is not None:
            self.win.view.set_image(img, full_size=(img.shape[1], img.shape[0]))

    def run_(self):
        """Calibration exposure (GUI thread), then :meth:`~CalibrationEngine.check_projection` and
        :meth:`~CalibrationEngine.verify_all` in the worker. Stores each in ``vreport`` (multi-scale only
        as advisory: ``pass`` None) and completes the step."""
        def work():
            """Run the centred-chessboard projection check and the verification suite."""
            return self.E.check_projection(), self.E.verify_all()

        def done(rr):
            """Store the projection and suite results (multi-scale as advisory), show them and complete the step."""
            r, suite = rr
            self.win.vreport["projection"] = r
            for k in ("heldout", "radial", "multiboard"):
                v = suite[k]
                self.win.vreport[k] = {kk: vv for kk, vv in v.items() if kk not in ("boards",)}
            mb = self.win.vreport["multiboard"]  # advisory: shown, never fails the report on its own
            mb["advisory_pass"], mb["pass"] = mb.get("pass"), None
            self.res.setText("<br>".join(_verdict(x) for x in (r, suite["heldout"], suite["radial"], suite["multiboard"])))
            self._show("heldout_image")
            self.complete = True

        self.E.use_calibration_exposure()
        self.win.run(work, done)


class VUniformityPage(Page):
    """Verify: corrected uniformity of the calibration. Optional, so always complete."""
    title = "Verify: uniformity"
    instructions = ("Projector filter as in experiments (none), camera on the polariser. Projects flat-field-corrected fields per channel "
                    "at 100/75/50/25/10 % and gradients across the arena, as the renderer shows them, and measures what is left "
                    "(pass: CV &le; 1 % from 25 %, &le; 2 % at 10 %, gradients &le; 1.5 % from 50 % drive; below that stray light dominates and is reported).")
    live = False

    def __init__(self, win):
        super().__init__(win)
        self.button("Check uniformity", self.run_)
        self.res = self.label("")
        self.complete = True

    def run_(self):
        """Run :meth:`~CalibrationEngine.check_uniformity` in the worker; stores ``vreport['uniformity']``."""
        def done(r):
            """Store and show the uniformity check result."""
            self.win.vreport["uniformity"] = {k: v for k, v in r.items()}
            self.res.setText(_verdict(r))

        self.win.run(lambda: self.E.check_uniformity(self.win.active_cal), done)


class VReportPage(Page):
    """Verify: report. The calibration is valid if roi, arena, projection and held-out were run and
    no check failed."""
    title = "Verify: report"
    instructions = "Summary of all checks. <b>Save report</b> stores verify_&lt;time&gt;.json with the calibration it checked (calibration store)."
    live = False

    def __init__(self, win):
        super().__init__(win)
        self.res = self.label("")
        self.button("Save report", self.save)
        self.button("Close", win.close)
        self.complete = True

    def enter(self):
        """Summarise ``vreport`` and set ``vreport['overall_pass']``; logs any required check not run."""
        rows = [f"<b>{k}</b>: {_verdict(v)}" for k, v in self.win.vreport.items() if isinstance(v, dict) and "message" in v]
        verdicts = {k: v.get("pass") for k, v in self.win.vreport.items() if isinstance(v, dict) and "pass" in v}
        required = ("roi", "arena", "projection", "heldout")
        missing = [k for k in required if verdicts.get(k) is None]
        overall = not missing and all(p is not False for p in verdicts.values())
        if missing:
            self.win.log(f"verification incomplete: {missing} not run")
        self.win.vreport["overall_pass"] = overall
        head = f"<h3 style='color:{GOOD if overall else BAD}'>{'CALIBRATION VALID' if overall else 'RECALIBRATION NEEDED'}</h3>"
        self.res.setText(head + "<br>".join(rows))

    def save(self):
        """Write ``vreport`` to ``verify_<time>.json`` in the calibration's store folder (``<id>/verify/``,
        recorded in the store), else a temp folder (simulated) or ``calibrations/verification``."""
        import json

        st = self.win.store
        entry = st.find_sha1(self.win.active_cal.sha1) if st is not None else None
        d = os.path.join(st.root, entry["id"], "verify") if entry else os.path.join(
            tempfile.gettempdir() if self.win.simulated else self.win.root, "flyclops-verification" if self.win.simulated else os.path.join("calibrations", "verification"))
        os.makedirs(d, exist_ok=True)
        path = os.path.join(d, time.strftime("verify_%Y%m%d_%H%M%S") + ("_sim" if self.win.simulated else "") + ".json")
        with open(path, "w") as f:
            json.dump(self.win.vreport, f, indent=2, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o))
        if entry:
            st.add_verification(entry["id"], path)
            self.win.log(f"verification recorded for {entry['id']}")
        self.win.saved = path
        self.win.log(f"verification report saved: {path}")


# Projector arena is no longer a step: registration estimates it automatically (AprilTag +
# physical coating edge) and re-derives it from the final map. ProjectorArenaPage stays
# available as a manual fallback (calibrate.py --manual-arena).
CALIBRATION_PAGES = (SetupPage, CameraPositionPage, CameraFocusPage, FilterPage, ProjectorFocusPage, EdgesPage,
                     RegistrationPage, VerifyPage, UniformityPage, SavePage, FinishPage)
VERIFY_PAGES = (VSetupPage, VArenaPage, FilterPage, VProjectionPage, VUniformityPage, VReportPage)


class EdgeSavePage(Page):
    """Edges mode (``--edges``), last page: save a new calibration with the re-measured edges, maps unchanged."""
    title = "Save arena edges"
    instructions = (
        "Stores a <b>new</b> calibration: the checked one with the measured machined rim (arena circle, scale) and coating "
        "edge (stimulus mask, arena check); maps unchanged; the original stays as it is (parent). <b>Activate</b> makes experiments use it."
    )
    live = False

    def __init__(self, win):
        super().__init__(win)
        self.activate = QtWidgets.QCheckBox("Activate (experiments use it)")
        self.activate.setChecked(not win.simulated)
        self.activate.setEnabled(not win.simulated)  # a simulated rig's calibration is never activated
        self.body.addWidget(self.activate)
        self.force = QtWidgets.QCheckBox("activate anyway (ROI differs or the coating edge moved > 1 mm)")
        self.body.addWidget(self.force)
        self.button("Save", self.save)
        self.button("Close", win.close)
        self.res = self.label("")

    def enter(self):
        """Projector black."""
        self.E.show_white(0)

    def save(self):
        """:meth:`~CalibrationEngine.save_edges` from the checked calibration (never activated on a
        simulated rig; failures are logged). Completes the step."""
        try:
            out = self.E.save_edges(self.win.active_cal.source, out=self.win.out, activate=self.activate.isChecked() and not self.win.simulated,
                                     root=self.win.root, force_activate=self.force.isChecked(), simulated=self.win.simulated)
        except Exception as e:
            self.win.log(f"save failed: {e}")
            return
        self.win.saved = out
        self.res.setText(f"<span style='color:{GOOD}'>saved {out}</span>")
        self.complete = True


EDGE_PAGES = (VSetupPage, FilterPage, EdgesPage, EdgeSavePage)


class UniformitySavePage(Page):
    """Uniformity mode (``--uniformity``), last page: save a new calibration with the new flat-field."""
    title = "Save flat-field"
    instructions = (
        "Stores a <b>new</b> calibration: the measured one with the new flat-field (maps and edges unchanged; the original "
        "stays as it is, as its parent). <b>Activate</b> makes experiments use it."
    )
    live = False

    def __init__(self, win):
        super().__init__(win)
        self.activate = QtWidgets.QCheckBox("Activate (experiments use it)")
        self.activate.setChecked(not win.simulated)
        self.activate.setEnabled(not win.simulated)  # a simulated rig's calibration is never activated
        self.body.addWidget(self.activate)
        self.button("Save", self.save)
        self.button("Close", win.close)
        self.res = self.label("")

    def enter(self):
        """Projector black."""
        self.E.show_white(0)

    def save(self):
        """:meth:`~CalibrationEngine.save_uniformity` from the checked calibration (never activated on a
        simulated rig; failures are logged). Completes the step."""
        try:
            out = self.E.save_uniformity(self.win.active_cal.source, out=self.win.out, activate=self.activate.isChecked() and not self.win.simulated,
                                          root=self.win.root, simulated=self.win.simulated)
        except Exception as e:
            self.win.log(f"save failed: {e}")
            return
        self.win.saved = out
        self.res.setText(f"<span style='color:{GOOD}'>saved {out}</span>")
        self.complete = True


UNIFORMITY_PAGES = (VSetupPage, FilterPage, UniformityPage, UniformitySavePage)


# =========================================================================== window
class CalibrationWindow(QtWidgets.QMainWindow):
    """Wizard main window: step list, the current page with Back/Next, the live view and the log.

    It owns the projector window and runs engine work in a :class:`Worker` behind a
    :class:`BusyOverlay`. ``pages`` picks the mode (default: the full calibration)."""
    projector_signal = QtCore.Signal(object)
    log_signal = QtCore.Signal(str)
    progress_signal = QtCore.Signal(int)
    status_signal = QtCore.Signal(str, float)  # busy dialog: label, fraction (-1 = unknown)

    def __init__(self, engine_factory, projector_screen, simulated=False, previous=None, out=None, root=".", experiment_exposure_us=9000, pages=None, title=None, active_cal=None,
                 store=None):
        super().__init__()
        self.setWindowTitle((title or "FlyCLOPS-Zero calibration") + (" (SIMULATED RIG)" if simulated else ""))
        self.simulated = simulated
        self.previous = previous
        self.out = out
        self.root = root
        self.saved = None
        self.prev_markers = None
        self.vreport: dict = {}
        self.active_cal = active_cal
        self.experiment_exposure_us = experiment_exposure_us
        self.worker: Optional[Worker] = None
        # projector output
        self.projector = None if simulated else ProjectorWindow(projector_screen, (1280, 800))
        self.projector_signal.connect(self._show_projector, QtCore.Qt.BlockingQueuedConnection)
        self.log_signal.connect(self._append_log)
        self.store = None if simulated else store  # calibration.store.CalibrationStore (None: files only)
        if simulated:  # rehearsals / autotests: never into the repo or the store
            log_dir = os.path.join(tempfile.gettempdir(), "flyclops-calibration-logs")
        else:
            log_dir = self.store.logs_dir() if self.store is not None else os.path.join(root, "calibrations", "logs")
        os.makedirs(log_dir, exist_ok=True)
        self.logfile_path = os.path.join(log_dir, time.strftime("calibration_%Y%m%d_%H%M%S") + ("_sim" if simulated else "") + ".log")
        self._logfile = open(self.logfile_path, "w")
        self._gui_thread = threading.current_thread()
        self.last_projector = None
        self.E: CalibrationEngine = engine_factory(self.show_projector, self.log)
        self.E.store, self.E.log_path = self.store, self.logfile_path
        self.E.status_cb = lambda label, frac: self.status_signal.emit(label, -1.0 if frac is None else frac)
        # layout
        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        h = QtWidgets.QHBoxLayout(central)
        self.steps = QtWidgets.QListWidget()
        self.steps.setObjectName("steps")
        self.steps.setFixedWidth(250)
        self.steps.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        h.addWidget(self.steps)
        self.stack = QtWidgets.QStackedWidget()
        self.stack.setMinimumWidth(420)
        self.stack.setMaximumWidth(520)
        left = QtWidgets.QVBoxLayout()
        left.addWidget(self.stack)
        nav = QtWidgets.QHBoxLayout()
        self.back = QtWidgets.QPushButton("< Back")
        self.next = QtWidgets.QPushButton("Next >")
        self.next.setObjectName("primary")
        self.back.clicked.connect(lambda: self.goto(self.stack.currentIndex() - 1))
        self.next.clicked.connect(lambda: self.goto(self.stack.currentIndex() + 1))
        nav.addWidget(self.back)
        nav.addWidget(self.next)
        left.addLayout(nav)
        self.busy = QtWidgets.QLabel("")
        left.addWidget(self.busy)
        lw = QtWidgets.QWidget()
        lw.setLayout(left)
        h.addWidget(lw)
        right = QtWidgets.QVBoxLayout()
        self.view = ImageView()
        right.addWidget(self.view, 1)
        self.logbox = QtWidgets.QPlainTextEdit()
        self.logbox.setReadOnly(True)
        self.logbox.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont))
        self.logbox.setMaximumHeight(140)
        right.addWidget(self.logbox)
        rw = QtWidgets.QWidget()
        rw.setLayout(right)
        h.addWidget(rw, 1)
        page_classes = pages or CALIBRATION_PAGES
        self.pages: List[Page] = [cls(self) for cls in page_classes]
        for i, p in enumerate(self.pages):
            p.title = f"{i + 1}. {p.title}"
            p.heading.setText(f"<h2>{p.title}</h2>")
            self.stack.addWidget(p)
            self.steps.addItem(p.title)
        self.steps.currentRowChanged.connect(self.goto)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(70)
        self.resize(1700, 1000)
        self.overlay = BusyOverlay(self)
        self.status_signal.connect(self.overlay.set_status)
        self.progress_signal.connect(lambda v: self.overlay.set_status("", v / 100.0))
        self.goto(0)

    def resizeEvent(self, ev):
        """Keep the busy overlay covering the window."""
        super().resizeEvent(ev)
        if hasattr(self, "overlay"):
            self.overlay.setGeometry(self.rect())

    # ------------------------------------------------------------ projector
    def show_projector(self, img):
        """Engine callback: show ``img`` on the projector and keep it as ``last_projector``. From the
        worker it blocks until the GUI thread has shown it."""
        self.last_projector = img
        if threading.current_thread() is self._gui_thread:
            self._show_projector(img)
        else:
            self.projector_signal.emit(img)

    def _show_projector(self, img):
        if self.projector is not None:
            self.projector.show_image(img)

    # ------------------------------------------------------------ navigation & work
    def goto(self, i):
        """Show page ``i``: ``leave()`` the current page, clear the view overlays, ``enter()`` the new one.
        Ignored out of range or while a worker runs."""
        if i < 0 or i >= len(self.pages) or (self.worker is not None and self.worker.isRunning()):
            return
        cur = self.stack.currentWidget()
        if cur is not None and cur is not self.pages[i]:
            cur.leave()
        self.view.points, self.view.circles, self.view.caption = [], [], ""
        self.stack.setCurrentIndex(i)
        self.steps.blockSignals(True)
        self.steps.setCurrentRow(i)
        self.steps.blockSignals(False)
        # no Next on the last page, no Back on the first: buttons that do nothing confuse operators
        self.next.setVisible(i < len(self.pages) - 1)
        self.back.setVisible(i > 0)
        self.pages[i].enter()
        self.pages[i].setFocus()

    def run(self, fn, on_done=None, label: Optional[str] = None, stop: Optional[Callable] = None):
        """Run ``fn`` in a worker thread behind the busy overlay (the wizard is locked until it
        finishes). ``label`` titles the dialog (default: the current step); ``stop`` adds a Stop
        button for tasks that can end early."""
        if self.worker is not None and self.worker.isRunning():
            self.log("busy")
            return
        page = self.stack.currentWidget()
        self.busy.setText("<b>working...</b>")
        self.back.setEnabled(False)
        self.next.setEnabled(False)
        self.overlay.start(label or (page.title if page is not None else "Working"), stop)
        self.worker = Worker(fn)

        def end():
            """Close the busy overlay and re-enable navigation."""
            self.overlay.finish()
            self.busy.setText("")
            self.back.setEnabled(True)
            self.next.setEnabled(True)

        def finished(res):
            """End the busy state, then pass the result to ``on_done``."""
            end()
            if on_done:
                on_done(res)

        def failed(msg):
            """End the busy state and log the worker's error."""
            end()
            self.log("ERROR: " + msg)

        self.worker.done.connect(finished)
        self.worker.failed.connect(failed)
        self.worker.start()

    def log(self, msg):
        """Log a timestamped line (thread-safe): log file, log box, and the busy dialog or stdout."""
        self.log_signal.emit(time.strftime("%H:%M:%S ") + str(msg))  # thread-safe (queued to GUI thread)

    def _append_log(self, line):
        if self._logfile is not None:
            self._logfile.write(line + "\n")
            self._logfile.flush()
        if hasattr(self, "logbox"):
            self.logbox.appendPlainText(line)
        if hasattr(self, "overlay") and self.overlay.isVisible() and not line.endswith(" busy"):
            self.overlay.set_line(line[9:] if len(line) > 9 else line)
        else:
            print(line)

    def tick(self):
        """Timer (70 ms): update the step ticks from ``complete`` and, on ``live`` pages, show the newest
        camera frame through the page's :meth:`Page.tick`."""
        for i, p in enumerate(self.pages):
            it = self.steps.item(i)
            it.setText(("✓ " if p.complete else "   ") + p.title)
        page = self.stack.currentWidget()
        if not page.live:
            return
        frame = self.E.rig.latest()
        if frame is None:
            return
        vis = page.tick(np.asarray(frame))
        self.view.set_image(vis.astype(np.uint8) if vis.dtype != np.uint8 else vis, full_size=(vis.shape[1], vis.shape[0]))

    def shutdown(self):
        """Idempotent cleanup (also connected to QApplication.aboutToQuit)."""
        if getattr(self, "_shut", False):
            return
        self._shut = True
        self.timer.stop()
        if self.worker is not None and self.worker.isRunning():
            self.worker.wait(30000)
        try:
            self.E.show_white(0)
        except Exception:
            pass
        if self.projector is not None:
            self.projector.close()
        try:
            self.E.rig.close()
        except Exception:
            pass
        if self._logfile is not None:
            self._logfile.close()

    def closeEvent(self, ev):
        """Run :meth:`shutdown`, then close."""
        self.shutdown()
        super().closeEvent(ev)
