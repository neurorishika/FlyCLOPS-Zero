"""Run console: one window for the whole working session (PySide2).

Left: **setup** (dataset, flies) → **run** (clock, progress, segment timeline, flies
detected, stage health, log, Stop) → **review** (outcome, checks, include / reject),
then back to setup for the next run, prefilled from the one just made. Right: the
**live view**: the tracker's debug image (camera + foreground + fly ids/headings, already
published every ``tracker.debug_every`` frames) with the stimulus thumbnail inset.

The console only *reads* what the stages already share (status strings, heartbeats, the
experiment clock, the debug channel, the stimulus ring); it adds no work to any stage.
Shutdown and post-processing run in worker threads so the window never freezes.
"""

from __future__ import annotations

import os
import signal
import threading
import time
import traceback
from typing import Any, Callable, Dict, List, Optional

import numpy as np
from PySide2 import QtCore, QtGui, QtWidgets

from ..datasets import form as F
from ..datasets import schema as S
from ..datasets.store import DataRoot, load_meta
from .session import RunSession, prepare_run

STAGE_LABELS = {"camera": "Camera", "tracker": "Tracker", "experiment": "Experiment", "renderer": "Projector",
                "recorder_camera": "Camera video", "recorder_stimulus": "Stimulus video", "logger": "Logger"}
HEALTH_COLOURS = {"ok": F.GOOD, "starting": F.ACCENT, "stalled": F.WARN, "exited": F.BAD, "done": F.DIM}
SEG_COLOURS = ["#5c6bc0", "#26a69a", "#ab47bc", "#ffa726", "#29b6f6", "#ec407a", "#9ccc65", "#8d6e63"]


class LiveView(QtWidgets.QWidget):
    """Tracker debug image, aspect-preserving, with the stimulus thumbnail inset."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(420, 420)
        self.img: Optional[QtGui.QImage] = None
        self.stim: Optional[QtGui.QImage] = None
        self.caption = "Live view starts with the run"
        self.sub = None
        self.stim_reader = None
        self._n, self._t0, self.fps = 0, time.monotonic(), 0.0

    def attach(self, run: RunSession) -> None:
        """Start showing ``run``: subscribe to its tracker ``debug`` channel (ZMQ, latest only)
        and open a reader on its ``stimulus`` ring if it has one. Detaches any previous run."""
        import zmq

        from ..core.bus import LatestSubscriber
        from ..core.shm import LatestReader

        self.detach()
        self._zctx = zmq.Context()
        self.sub = LatestSubscriber(self._zctx, run.ctx.addresses["debug"])
        if "stimulus" in run.owners:
            self.stim_reader = LatestReader(run.owners["stimulus"])
        self.caption = "waiting for the first frames…"
        self.update()

    def detach(self, caption: str = "") -> None:
        """Close the debug subscription and stimulus reader; the last image stays on screen,
        with ``caption`` if given."""
        if self.sub is not None:
            self.sub.close()
            self._zctx.term()
        self.sub, self.stim_reader = None, None
        if caption:
            self.caption = caption
            self.update()

    def poll(self) -> None:
        """Take the newest debug JPEG and stimulus thumbnail, if any (non-blocking), update
        the view rate (Hz, over ~2 s) and repaint. Called from the console's GUI timer."""
        import cv2

        if self.sub is not None:
            msg = self.sub.poll(0)
            if msg is not None:
                bgr = cv2.imdecode(np.frombuffer(msg["jpeg"], np.uint8), cv2.IMREAD_COLOR)
                if bgr is not None:
                    rgb = np.ascontiguousarray(bgr[:, :, ::-1])
                    h, w, _ = rgb.shape
                    self.img = QtGui.QImage(rgb.data, w, h, 3 * w, QtGui.QImage.Format_RGB888).copy()
                    self._n += 1
                    self.caption = f"frame {msg['frame_id']}"
        if self.stim_reader is not None:
            try:
                frame, _ = self.stim_reader.next(timeout=0.0)
            except Exception:
                frame = None
            if frame is not None:
                f = np.ascontiguousarray(frame)
                h, w, _ = f.shape
                self.stim = QtGui.QImage(f.data, w, h, 3 * w, QtGui.QImage.Format_RGB888).copy()
        now = time.monotonic()
        if now - self._t0 > 2:
            self.fps, self._n, self._t0 = self._n / (now - self._t0), 0, now
        self.update()

    def paintEvent(self, _):
        """Draw the debug image scaled to fit, the stimulus inset top-right, and the caption."""
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor("#111"))
        if self.img is not None:
            s = min(self.width() / self.img.width(), self.height() / self.img.height())
            w, h = int(self.img.width() * s), int(self.img.height() * s)
            x, y = (self.width() - w) // 2, (self.height() - h) // 2
            p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
            p.drawImage(QtCore.QRect(x, y, w, h), self.img)
            if self.stim is not None:
                iw = max(120, w // 4)
                box = QtCore.QRect(x + w - iw - 8, y + 8, iw, iw)
                p.drawImage(box, self.stim)
                p.setPen(QtGui.QColor("#ddd"))
                p.drawRect(box)
                lbl = QtCore.QRect(box.left(), box.top(), 70, 18)
                p.fillRect(lbl, QtGui.QColor(0, 0, 0, 170))
                p.drawText(lbl, QtCore.Qt.AlignCenter, "stimulus")
        p.setPen(QtGui.QColor("#bbb"))
        p.drawText(self.rect().adjusted(10, 8, -10, -8), QtCore.Qt.AlignLeft | QtCore.Qt.AlignBottom,
                   self.caption + (f"   ·   view {self.fps:.0f} Hz" if self.sub is not None and self.fps else ""))


class Timeline(QtWidgets.QWidget):
    """Segments as coloured blocks with a cursor at the experiment clock."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(46)
        self.segments: List[Dict[str, Any]] = []
        self.t: Optional[float] = None

    def set(self, segments, t):
        """Show ``segments`` (dicts with ``name``, ``start``, ``duration`` in s) with the cursor at
        experiment time ``t`` (``None``: no cursor)."""
        self.segments, self.t = segments or [], t
        self.update()

    def paintEvent(self, _):
        """One colour per segment name, past segments darkened, total duration below."""
        p = QtGui.QPainter(self)
        r = self.rect().adjusted(1, 1, -1, -18)
        p.fillRect(r, QtGui.QColor("#2b2f33"))
        total = sum(s["duration"] for s in self.segments)
        if total <= 0:
            return
        colours: Dict[str, str] = {}
        for s in self.segments:
            x0 = r.left() + r.width() * s["start"] / total
            w = r.width() * s["duration"] / total
            c = colours.setdefault(s["name"], SEG_COLOURS[len(colours) % len(SEG_COLOURS)])
            done = self.t is not None and self.t >= s["start"] + s["duration"]
            col = QtGui.QColor(c)
            if done:
                col = col.darker(170)
            p.fillRect(QtCore.QRectF(x0, r.top(), max(1.0, w - 1), r.height()), col)
            if w > 40:
                p.setPen(QtGui.QColor("#fff"))
                p.drawText(QtCore.QRectF(x0 + 3, r.top(), w - 6, r.height()), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft,
                           p.fontMetrics().elidedText(s["name"], QtCore.Qt.ElideRight, int(w - 6)))
        p.setPen(QtGui.QColor("#9e9e9e"))
        p.drawText(QtCore.QRect(r.left(), r.bottom() + 2, 60, 16), QtCore.Qt.AlignLeft, "0:00")
        p.drawText(QtCore.QRect(r.right() - 60, r.bottom() + 2, 60, 16), QtCore.Qt.AlignRight, F.fmt_s(total))
        if self.t is not None:
            x = r.left() + r.width() * min(self.t, total) / total
            p.setPen(QtGui.QPen(QtGui.QColor("#ffffff"), 2))
            p.drawLine(QtCore.QPointF(x, r.top() - 1), QtCore.QPointF(x, r.bottom() + 1))


class RunPanel(QtWidgets.QWidget):
    """Run page: header, clock / remaining, progress bar, segment timeline, flies detected
    n/N, per-stage pipeline health, log and the Stop button. ``stop_requested`` is emitted
    once the operator confirms the stop dialog."""

    stop_requested = QtCore.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.header = QtWidgets.QLabel()
        self.header.setWordWrap(True)
        self.header.setTextFormat(QtCore.Qt.RichText)
        lay.addWidget(self.header)

        prog = QtWidgets.QGroupBox("Progress")
        g = QtWidgets.QGridLayout(prog)
        self.clock = QtWidgets.QLabel("—")
        self.clock.setObjectName("big")
        self.remaining = QtWidgets.QLabel()
        self.remaining.setObjectName("chip")
        self.flies = QtWidgets.QLabel("—")
        self.flies.setObjectName("big")
        self.flies.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        self.flies_lbl = QtWidgets.QLabel("flies detected")
        self.flies_lbl.setObjectName("chip")
        self.flies_lbl.setAlignment(QtCore.Qt.AlignRight)
        self.state = QtWidgets.QLabel()
        self.state.setWordWrap(True)
        self.bar = QtWidgets.QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setMaximumHeight(8)
        self.timeline = Timeline()
        self.segment = QtWidgets.QLabel()
        g.addWidget(self.clock, 0, 0)
        g.addWidget(self.flies, 0, 1)
        g.addWidget(self.remaining, 1, 0)
        g.addWidget(self.flies_lbl, 1, 1)
        g.addWidget(self.bar, 2, 0, 1, 2)
        g.addWidget(self.timeline, 3, 0, 1, 2)
        g.addWidget(self.segment, 4, 0, 1, 2)
        g.addWidget(self.state, 5, 0, 1, 2)
        lay.addWidget(prog)

        health = QtWidgets.QGroupBox("Pipeline")
        self.hgrid = QtWidgets.QGridLayout(health)
        self.hgrid.setColumnStretch(2, 1)
        self.rows: Dict[str, tuple] = {}
        lay.addWidget(health)

        logbox = QtWidgets.QGroupBox("Log")
        ll = QtWidgets.QVBoxLayout(logbox)
        self.log = QtWidgets.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumBlockCount(500)
        self.log.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont))
        ll.addWidget(self.log)
        lay.addWidget(logbox, 1)

        self.stop = QtWidgets.QPushButton("Stop run")
        self.stop.setObjectName("danger")
        self.stop.setMinimumHeight(44)
        self.stop.clicked.connect(self._stop)
        lay.addWidget(self.stop)

    def reset(self, header: str, stages: List[str], clear_log: bool = True) -> None:
        """Prepare for a new run: set the header, one health row per stage in ``stages``,
        re-enable Stop and clear the clock and timeline (and the log unless ``clear_log`` is false)."""
        self.header.setText(header)
        if clear_log:
            self.log.clear()
        for w in self.rows.values():
            for x in w:
                x.deleteLater()
        self.rows = {}
        for i, n in enumerate(stages):
            dot, name, txt = QtWidgets.QLabel("●"), QtWidgets.QLabel(STAGE_LABELS.get(n, n)), QtWidgets.QLabel()
            txt.setObjectName("chip")
            txt.setMinimumWidth(10)
            txt.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
            for j, w in enumerate((dot, name, txt)):
                self.hgrid.addWidget(w, i, j)
            self.rows[n] = (dot, name, txt)
        self._cam_prev = None
        self._cam_fps = 0.0
        self.stop.setEnabled(True)
        self.stop.setText("Stop run")
        self.clock.setText("—")
        self.timeline.set([], None)

    def _stop(self) -> None:
        if QtWidgets.QMessageBox.question(self, "Stop run", "Stop this run now? The data recorded so far is kept and finalised; "
                                          "the run will be marked as stopped.") == QtWidgets.QMessageBox.Yes:
            self.stop_requested.emit()

    def finalising(self, text: str) -> None:
        """Run has ended: disable Stop (showing ``text``) and set the progress bar to busy."""
        self.stop.setEnabled(False)
        self.stop.setText(text)
        self.bar.setRange(0, 0)  # busy

    def update_from(self, run: RunSession) -> None:
        """Refresh from ``run.progress()``, ``stage_status()`` and ``stage_health()``: clock,
        remaining time, bar, timeline, current segment, flies detected (green when n = N) and
        each stage's dot and status. The camera fps comes from the ring's write counter."""
        pr = run.progress()
        sched = pr.get("schedule") or []
        total = sum(s["duration"] for s in sched) or None
        if pr.get("cap_s") and total:
            total = min(total, pr["cap_s"])
        t = pr.get("t")
        status = run.stage_status()
        if t is None:
            self.clock.setText("0:00" + (f" / {F.fmt_s(total)}" if total else ""))
            self.remaining.setText(f"waiting to start · {F.fmt_s(pr['elapsed_wall'])} since launch")
            self.state.setText(status.get("experiment", "") or "starting stages…")
        else:
            self.clock.setText(f"{F.fmt_s(t)}" + (f" / {F.fmt_s(total)}" if total else ""))
            self.remaining.setText(f"{F.fmt_s(max(0.0, total - t))} remaining" if total else "")
            self.state.setText("")
        if self.bar.maximum() != 0:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(1000 * min(1.0, (t or 0) / total)) if total else 0)
        self.timeline.set(sched, t)
        seg = next((s for s in sched if t is not None and s["start"] <= t < s["start"] + s["duration"]), None)
        self.segment.setText(f"segment <b>{seg['name']}</b> · {F.fmt_s(t - seg['start'])} / {F.fmt_s(seg['duration'])}" if seg else "")
        nd, nt = pr["n_detected"], pr["n_targets"]
        col = F.GOOD if nd == nt else F.WARN
        self.flies.setText(f"<span style='color:{col}'>{nd}</span> / {nt}")
        cam = run.owners.get("camera")
        if cam is not None:  # frame rate from the ring's write counter (no work for the camera stage)
            now, wc = time.monotonic(), cam.write_count
            if getattr(self, "_cam_prev", None) and now - self._cam_prev[0] >= 1.0:
                self._cam_fps = (wc - self._cam_prev[1]) / (now - self._cam_prev[0])
                self._cam_prev = (now, wc)
            elif not getattr(self, "_cam_prev", None):
                self._cam_prev = (now, wc)
            status["camera"] = f"{getattr(self, '_cam_fps', 0.0):.1f} fps · {wc} frames · " + (status.get("camera", "").split("frames, ")[-1] or "")
        if "tracker" in status:
            status["tracker"] = f"{nd}/{nt} detected · " + status["tracker"]
        for n, h in run.stage_health().items():
            if n in self.rows:
                dot, _, txt = self.rows[n]
                dot.setStyleSheet(f"color: {HEALTH_COLOURS.get(h, F.DIM)}")
                dot.setToolTip(h)
                txt.setText(status.get(n, "") or h)
                txt.setToolTip(status.get(n, ""))


class _Worker(QtCore.QObject):
    done = QtCore.Signal(object, object)  # result, error text


def run_in_thread(fn: Callable, on_done: Callable) -> threading.Thread:
    """Run ``fn()`` in a daemon thread and call ``on_done(result, error_text)`` in the GUI
    thread (queued Qt signal) when it returns; ``error_text`` is the traceback or ``None``."""
    w = _Worker()
    w.done.connect(on_done)

    def target():
        """Run ``fn`` and emit its result, or the traceback if it raised."""
        try:
            w.done.emit(fn(), None)
        except Exception:
            w.done.emit(None, traceback.format_exc())

    th = threading.Thread(target=target, daemon=True)
    th._worker = w  # keep the QObject alive
    th.start()
    return th


class Console(QtWidgets.QMainWindow):
    """The run console window: a stack of the setup, run and review pages on the left and the
    live view on the right. A 100 ms timer polls the ``RunSession``. While ``busy`` is set
    (finalising or post-processing) a new run cannot start and the window cannot close.
    ``log_line`` carries log text from any thread to the run page's log."""

    log_line = QtCore.Signal(str)

    def __init__(self, root: DataRoot, experiments: List[Dict[str, Any]], rig_id: str, arena_mm: float,
                 n_targets_for: Callable[[str], int], overrides: Dict[str, Any], lab: Optional[Dict[str, Any]] = None,
                 dataset: Optional[str] = None, banner: str = ""):
        super().__init__()
        self.setWindowTitle("FlyCLOPS-Zero")
        self.root, self.overrides = root, overrides
        self.run: Optional[RunSession] = None
        self.busy = ""  # finalising / postprocessing text; blocks a new run and closing
        cal_ref = next((kv.split("=", 1)[1] for kv in (overrides.get("set") or []) if kv.split("=", 1)[0].strip() == "rig.calibration"), None)
        self.setup = F.SetupPanel(root, experiments, rig_id, arena_mm, n_targets_for, lab, dataset, banner, calibration_ref=cal_ref)
        self.runp = RunPanel()
        self.review = F.ReviewPanel(root, arena_mm, lab)
        self.stack = QtWidgets.QStackedWidget()
        for w in (self.setup, self.runp, self.review):
            sc = QtWidgets.QScrollArea()
            sc.setWidgetResizable(True)
            sc.setFrameShape(QtWidgets.QFrame.NoFrame)
            sc.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
            sc.setWidget(w)
            self.stack.addWidget(sc)
        self.live = LiveView()
        split = QtWidgets.QSplitter()
        left = QtWidgets.QWidget()
        ll = QtWidgets.QVBoxLayout(left)
        ll.setContentsMargins(8, 8, 4, 8)
        ll.addWidget(self.stack)
        left.setMinimumWidth(600)
        split.addWidget(left)
        split.addWidget(self.live)
        split.setStretchFactor(1, 1)
        split.setSizes([660, 780])
        self.setCentralWidget(split)
        self.statusBar().showMessage("ready")
        self.setup.start_requested.connect(self.start_run)
        self.setup.simulate_requested.connect(self.open_simulator)
        self.setup.root_changed.connect(self.set_data_root)
        self.arena_mm = arena_mm
        self.sims: List[QtWidgets.QWidget] = []
        self.settings = QtCore.QSettings("FlyCLOPS-Zero", "run-console")
        self.setup.set_recent_dirs(self._recent())
        self.runp.stop_requested.connect(self.stop_run)
        self.review.saved.connect(self.save_review)
        self.review.later.connect(lambda: self.after_review(None))
        self.log_line.connect(self._append_log)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(100)
        self._last_ui = 0.0
        self.resize(1440, 900)

    # ------------------------------------------------------------------ helpers
    def say(self, text: str) -> None:  # any thread
        """Print ``text`` and append it to the run log and status bar (safe from any thread)."""
        print(text, flush=True)
        self.log_line.emit(str(text))

    def _append_log(self, text: str) -> None:
        self.runp.log.appendPlainText(text)
        self.statusBar().showMessage(text.splitlines()[-1] if text else "", 10000)

    def page(self, w: QtWidgets.QWidget) -> None:
        """Show the setup, run or review page ``w``."""
        self.stack.setCurrentIndex([self.setup, self.runp, self.review].index(w))

    # ------------------------------------------------------------------ data folder / simulator
    def _recent(self) -> List[str]:
        v = self.settings.value("recent_data_dirs", []) or []
        return [v] if isinstance(v, str) else list(v)

    def set_data_root(self, path: str) -> None:
        """Data folder chosen on the setup page: use ``DataRoot(path)`` for new runs and
        reviews, and remember it in QSettings (``data_dir``, up to 8 recent folders)."""
        self.root = DataRoot(path)
        self.review.root = self.root
        recent = [path] + [d for d in self._recent() if d != path]
        self.settings.setValue("data_dir", path)
        self.settings.setValue("recent_data_dirs", recent[:8])
        self.setup.set_recent_dirs(recent)
        self.say(f"data folder: {path}")

    def open_simulator(self, req: Dict[str, Any]) -> None:
        """Simulate… button: open a simulator window (``sim.viewer.open_window``) for the
        dataset's experiment with the form's fly count, metadata and balancing history.
        Errors are shown in a dialog."""
        from ..sim.viewer import open_window

        try:
            w = open_window(req["experiment"], n_flies=req["n_flies"], arena_radius_mm=self.arena_mm / 2.0,
                            metadata=req.get("metadata"), order_history=req.get("order_history"),
                            title_note=f"{req['n_flies']} flies as in the form")
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Simulator", str(e))
            return
        self.sims = [x for x in self.sims if x.isVisible()] + [w]

    # ------------------------------------------------------------------ run lifecycle
    def start_run(self, pre: Dict[str, Any]) -> None:
        """Start button: close any simulator windows, ``prepare_run`` the session from the
        form's ``pre`` metadata, switch to the run page, ``RunSession.start`` the stages and
        attach the live view. Ignored while ``busy``; failures are shown in a dialog."""
        if self.busy:
            return
        for w in self.sims:  # simulations use CPU: close them before a real run
            w.close()
        self.sims = []
        try:
            self.run = prepare_run(pre["experiment"], self.overrides, self.root, pre=pre, say=self.say)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Cannot start", str(e))
            return
        r = self.run
        hdr = f"<b>{r.ds.name}</b> · {r.exp_id}<br><span style='font-family:monospace'>{r.pre['run_tag']}</span> · {S.group_label(r.pre)} · {r.pre['num_males']}♂ {r.pre['num_females']}♀"
        self.runp.reset(hdr, [])
        self.page(self.runp)
        self.say(f"session {r.session_dir}")
        try:
            r.start()
        except Exception as e:
            self.say(f"!! start failed: {e}")
            QtWidgets.QMessageBox.critical(self, "Start failed", str(e))
            self.finish_run()
            return
        self.runp.reset(hdr, list(r.ctx.stage_names), clear_log=False)
        self.live.attach(r)

    def stop_run(self) -> None:
        """Operator stop: ``RunSession.request_stop`` if the run is still running; the stages
        drain and the run ends through the normal finish path."""
        if self.run is not None and self.run.status == "running":
            self.say("operator stop: finalising data…")
            self.run.request_stop()

    def tick(self) -> None:
        """Timer step: ``RunSession.poll`` (starts ``finish_run`` when the run ends), poll the
        live view, and refresh the run page every 0.25 s."""
        r = self.run
        if r is not None and r.status == "running":
            if not r.poll():
                self.finish_run()
        if r is not None and r.ctx is not None and r.status in ("running", "stopping"):
            self.live.poll()
            now = time.monotonic()
            if now - self._last_ui > 0.25:
                self._last_ui = now
                self.runp.update_from(r)

    def finish_run(self) -> None:
        """Run ended: mark the console busy, detach the live view and run
        ``RunSession.finish`` (ordered shutdown, summary) in a worker thread. When it is done,
        a dataset run opens the review page; a test run goes straight back to setup."""
        r = self.run
        self.busy = "finalising data (videos are being flushed)…"
        self.runp.finalising("Finalising data…")
        self.live.detach("run ended: finalising data…")
        run_in_thread(r.finish, self._finished)

    def _finished(self, _result, err) -> None:
        r = self.run
        self.busy = ""
        if err:
            self.say("!! finalising failed:\n" + err)
        self.live.detach("run finished")
        self.runp.bar.setRange(0, 1000)
        if r.ds is None:
            self.say("test run finished")
            self.after_review(None)
            return
        meta = load_meta(r.session_dir)
        meta["_session_dir"] = r.session_dir
        sm = (meta.get("run") or {}).get("summary") or {}
        facts = {}
        for k, lbl in (("tracker_skipped", "tracking frames skipped"), ("camera_video_missing_ids", "camera video frames lost"),
                       ("missed_vblanks", "missed vblanks")):
            if k in sm:
                facts[lbl] = sm[k]
        if (meta.get("balance") or {}).get("order"):
            facts["order"] = " → ".join(meta["balance"]["order"]["order"])
        self.review.load(meta, facts)
        self.page(self.review)

    def save_review(self, pre: Dict[str, Any], post: Dict[str, Any]) -> None:
        """Review saved: write the corrected ``pre`` and the decision ``post`` into the
        session's metadata.json (``apply_review``), then continue as :meth:`after_review`."""
        F.apply_review(self.run.session_dir, pre, post)
        self.say(f"review saved: {post['decision']}")
        self.after_review(post)

    def after_review(self, post) -> None:
        """After the review (or "Review later", ``post`` = ``None``): for a dataset run, rebuild
        its runs.csv; return to the setup page (reloaded, Start blocked) and run
        ``RunSession.postprocess`` (legacy export, overlay video) in a worker thread."""
        r = self.run
        if r is not None and r.ds is not None:
            r.ds.write_index()
        self.busy = "previous run: writing legacy export / overlay video…"
        self.setup.blocked = self.busy
        self.setup.reload(r.ds.name if r is not None and r.ds is not None else self.setup.dataset_name())
        self.page(self.setup)
        run_in_thread(r.postprocess if r is not None else (lambda: None), self._postprocessed)

    def _postprocessed(self, _result, err) -> None:
        if err:
            self.say("!! post-processing failed:\n" + err)
        self.busy = ""
        self.setup.blocked = ""
        self.setup.refresh()
        self.statusBar().showMessage(f"ready · last session {self.run.session_dir if self.run else ''}")

    def closeEvent(self, ev: QtGui.QCloseEvent) -> None:
        """Refuse to close during a run (offers to stop it) or while ``busy``; otherwise close
        the simulator windows too."""
        if self.run is not None and self.run.status == "running":
            if QtWidgets.QMessageBox.question(self, "Run in progress", "A run is in progress. Stop it and finalise the data?") == QtWidgets.QMessageBox.Yes:
                self.stop_run()
            ev.ignore()
            return
        if self.busy:
            QtWidgets.QMessageBox.information(self, "Please wait", self.busy)
            ev.ignore()
            return
        for w in self.sims:
            w.close()
        ev.accept()


def main(root: DataRoot, experiments, rig_id: str, arena_mm: float, n_targets_for, overrides, lab=None, dataset=None,
         banner: str = "", autotest: Optional[Dict[str, Any]] = None) -> int:
    """Open the run console (``scripts/run_experiment.py``) and run the Qt event loop; returns
    its exit code. Ctrl+C stops a running run, or quits. ``autotest`` drives one run
    offscreen (tests)."""
    app = F.app()
    win = Console(root, experiments, rig_id, arena_mm, n_targets_for, overrides, lab, dataset, banner)
    signal.signal(signal.SIGINT, lambda *_: (win.stop_run() if win.run is not None and win.run.status == "running" else app.quit()))
    win.show()
    if autotest:
        _autotest(win, app, autotest)
    return app.exec_()


def _autotest(win: Console, app, spec: Dict[str, Any]) -> None:
    """Drive one run through setup → run → review offscreen; screenshots into spec['out']."""
    out = spec["out"]
    os.makedirs(out, exist_ok=True)
    state = {"phase": "setup", "t": time.monotonic(), "shots": set()}

    def shot(name):
        """Save a screenshot of the window as ``<name>.png``, once per name."""
        if name not in state["shots"]:
            state["shots"].add(name)
            win.grab().save(os.path.join(out, f"{name}.png"))

    def step():
        """Advance the autotest one step (setup, running, review, post) and reschedule itself."""
        ph = state["phase"]
        s = win.setup
        if ph == "setup":
            f = s.fields
            f.sex.set_value("male")
            f.n_single.setValue(int(spec.get("n_flies", 4)))
            f.genotype.set_value(spec["genotype"])
            f.age.setValue(4)
            f.starvation.setText("0")
            f.experimenter.set_value(spec.get("experimenter", "RU0"))
            s.refresh()
            shot("1_setup")
            ds = s.dataset()
            ds.add_group(spec["genotype"])
            pre = f.collect()
            pre.update(dataset=ds.name, experiment=ds.experiment)
            win.start_run(pre)
            state["phase"] = "running"
            state["t"] = time.monotonic()
        elif ph == "running":
            if win.run is not None and win.run.progress().get("t") is not None and time.monotonic() - state["t"] > 4:
                shot("2_running")
            if win.stack.currentIndex() == 2:
                shot("3_review")
                rv = win.review
                rv.verified.setChecked(True)
                rv.reviewer.set_value(spec.get("experimenter", "RU0"))
                rv.refresh()
                if rv.problems_list():
                    print("autotest: review problems", rv.problems_list(), flush=True)
                    app.exit(3)
                    return
                if rv.fields.new_terms():  # would open a modal confirmation
                    print("autotest: unexpected new terms", rv.fields.new_terms(), flush=True)
                    app.exit(5)
                    return
                rv._save()
                state["phase"] = "post"
        elif ph == "post":
            if not win.busy:
                shot("4_next")
                print(f"autotest: done {win.run.session_dir}", flush=True)
                app.exit(0)
                return
        if time.monotonic() - state["t"] > spec.get("timeout_s", 300):
            print("autotest: timeout in phase", ph, flush=True)
            app.exit(4)
            return
        QtCore.QTimer.singleShot(250, step)

    QtCore.QTimer.singleShot(500, step)
