"""Experiment simulator window (PySide2): check an experiment's design before a run.

Left: the arena as the flies would see it (the experiment's own scenes, rasterised and
clipped to the arena) with the model flies. Right: experiment clock, speed (1x ... max),
play / pause / restart, a clickable segment timeline (click to jump), the current
segment and frame record, live per-fly records, the event log, and a per-segment
summary of what the flies experienced. Errors in the experiment code stop the
simulation and are shown with the traceback.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

import numpy as np
from PySide2 import QtCore, QtGui, QtWidgets

from ..datasets import form as F
from ..run.console import Timeline
from ..stimulus.raster import draw_flies, rasterize
from .engine import SimRun
from .flymodel import FlyModel

SPEEDS = {"1×": 1.0, "10×": 10.0, "60×": 60.0, "300×": 300.0, "max": float("inf")}
FLY_COLOURS = [(255, 235, 59), (0, 230, 118), (255, 64, 129), (24, 255, 255), (255, 145, 0), (179, 136, 255), (255, 255, 255), (118, 255, 3)]


class SeekTimeline(Timeline):
    """The run console's segment timeline, clickable: a click emits ``seek`` with the
    experiment time (s) under the cursor."""

    seek = QtCore.Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setToolTip("click to jump to that time")

    def mousePressEvent(self, ev):
        """Emit ``seek`` with the time at the clicked x position (if the schedule has length)."""
        total = sum(s["duration"] for s in self.segments)
        if total > 0:
            r = self.rect().adjusted(1, 1, -1, -18)
            self.seek.emit(max(0.0, min(1.0, (ev.x() - r.left()) / max(1, r.width()))) * total)


class SimWindow(QtWidgets.QWidget):
    """Simulator window for one experiment: the arena view plus clock, controls, timeline,
    fly table, per-segment summary and events (module doc). It owns one ``SimRun``, which a
    33 ms ``QTimer`` advances in the GUI thread. Changing the fly count or seed restarts it."""

    def __init__(self, exp_id: str, model: FlyModel, n_flies: Optional[int] = None, seed: int = 0, arena_radius_mm: float = 75.0,
                 metadata: Optional[Dict[str, Any]] = None, order_history: Optional[List[List[str]]] = None, title_note: str = "",
                 overrides: Optional[List[str]] = None):
        super().__init__()
        self.setWindowTitle(f"FlyCLOPS-Zero simulator: {exp_id}")
        self.kw = dict(exp_id=exp_id, model=model, arena_radius_mm=arena_radius_mm, metadata=metadata, order_history=order_history,
                       overrides=list(overrides or []))
        self.run: Optional[SimRun] = None
        self.playing = False
        self.seek_to: Optional[float] = None
        self._last_wall = time.monotonic()
        self._rate = (0.0, 0.0, time.monotonic())

        self.view = QtWidgets.QLabel()
        self.view.setMinimumSize(420, 420)
        self.view.setAlignment(QtCore.Qt.AlignCenter)
        self.view.setStyleSheet("background: #111")

        side = QtWidgets.QWidget()
        sl = QtWidgets.QVBoxLayout(side)
        head = QtWidgets.QLabel(f"<b>{exp_id}</b><br><span style='color:{F.DIM}'>simulated flies: {model.name}"
                                + (f" · {title_note}" if title_note else "") + "</span>")
        head.setWordWrap(True)
        sl.addWidget(head)
        clockbox = QtWidgets.QGroupBox("Experiment clock")
        cg = QtWidgets.QGridLayout(clockbox)
        self.clock = QtWidgets.QLabel("0:00")
        self.clock.setObjectName("big")
        self.rate = QtWidgets.QLabel()
        self.rate.setObjectName("chip")
        self.play = QtWidgets.QPushButton("▶  Play")
        self.play.setObjectName("primary")
        self.restart_btn = QtWidgets.QPushButton("⟲ Restart")
        self.speed = F.Segmented(list(SPEEDS))
        self.speed.set_value("60×")
        self.n = QtWidgets.QSpinBox()
        self.n.setRange(0, 50)
        self.n.setPrefix("flies ")
        self.seed = QtWidgets.QSpinBox()
        self.seed.setRange(0, 9999)
        self.seed.setPrefix("seed ")
        self.seed.setValue(seed)
        self.timeline = SeekTimeline()
        self.segment = QtWidgets.QLabel()
        self.segment.setWordWrap(True)
        cg.addWidget(self.clock, 0, 0, 1, 2)
        cg.addWidget(self.rate, 0, 2, 1, 2)
        cg.addWidget(self.play, 1, 0)
        cg.addWidget(self.restart_btn, 1, 1)
        cg.addWidget(self.n, 1, 2)
        cg.addWidget(self.seed, 1, 3)
        cg.addWidget(QtWidgets.QLabel("Speed"), 2, 0)
        cg.addWidget(self.speed, 2, 1, 1, 3)
        cg.addWidget(self.timeline, 3, 0, 1, 4)
        cg.addWidget(self.segment, 4, 0, 1, 4)
        sl.addWidget(clockbox)

        self.tabs = QtWidgets.QTabWidget()
        self.table = QtWidgets.QTableWidget()
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.events = QtWidgets.QPlainTextEdit()
        self.events.setReadOnly(True)
        self.events.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont))
        self.summary = QtWidgets.QTextBrowser()
        self.tabs.addTab(self.table, "Flies")
        self.tabs.addTab(self.summary, "Summary")
        self.tabs.addTab(self.events, "Events")
        sl.addWidget(self.tabs, 1)
        self.error = QtWidgets.QLabel()
        self.error.setObjectName("problems")
        self.error.setWordWrap(True)
        sl.addWidget(self.error)
        note = QtWidgets.QLabel("Model flies reproduce baseline locomotion and spacing, not stimulus responses: "
                                "use this to check the design (timing, drawing, order, task logic), not to predict results.")
        note.setObjectName("chip")
        note.setWordWrap(True)
        sl.addWidget(note)

        split = QtWidgets.QSplitter()
        split.addWidget(self.view)
        split.addWidget(side)
        split.setStretchFactor(0, 1)
        split.setSizes([620, 520])
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(split)

        self.play.clicked.connect(self.toggle)
        self.restart_btn.clicked.connect(lambda: self.restart(keep_playing=self.playing))
        self.timeline.seek.connect(self.jump)
        self.n.valueChanged.connect(lambda *_: self.restart(keep_playing=self.playing))
        self.seed.valueChanged.connect(lambda *_: self.restart(keep_playing=self.playing))
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(33)
        self._n_init = n_flies
        self.restart()
        self.resize(1200, 760)

    # ------------------------------------------------------------------ control
    def restart(self, keep_playing: bool = False) -> None:
        """Start a new ``SimRun`` at t = 0 with the current fly count and seed (Restart button,
        fly count / seed changed), clear the events and error, and redraw."""
        n = self.n.value() if self.run is not None else self._n_init
        self.run = SimRun(n_flies=n, seed=self.seed.value(), **self.kw)
        self.n.blockSignals(True)
        self.n.setValue(self.run.n)
        self.n.blockSignals(False)
        self.events.clear()
        self._ev_shown = 0
        self.seek_to = None
        self.playing = keep_playing and not self.run.finished
        self.error.setText("")
        self._render()
        self._update_panels(force=True)

    def toggle(self) -> None:
        """Play / Pause button. On a finished run it restarts and plays ("Run again")."""
        if self.run.finished:
            self.restart(keep_playing=True)
        else:
            self.playing = not self.playing
        self._last_wall = time.monotonic()
        self._update_panels(force=True)

    def jump(self, t: float) -> None:
        """Timeline click: fast-forward to experiment time ``t`` without drawing (a time in
        the past restarts the run first, paused)."""
        if t < self.run.t:
            self.restart(keep_playing=False)
        self.seek_to = t

    # ------------------------------------------------------------------ loop
    def tick(self) -> None:
        """Timer step: advance the simulation (to a pending jump, or by wall time × speed;
        "max" as far as the time budget allows), update the rate readout, redraw the arena
        and refresh the panels."""
        r = self.run
        now = time.monotonic()
        wall = now - self._last_wall
        self._last_wall = now
        t0 = r.t
        if self.seek_to is not None:  # fast-forward without drawing
            r.advance_to(self.seek_to, budget_s=0.08)
            if r.t >= self.seek_to or r.finished:
                self.seek_to = None
        elif self.playing and not r.finished:
            sp = SPEEDS[self.speed.value()]
            target = r.t + (sp * wall if np.isfinite(sp) else 1e9)
            r.advance_to(target, budget_s=0.025)
        else:
            return
        a, b, tw = self._rate
        a, b = a + (r.t - t0), b + wall
        if now - tw > 1.0:
            self.rate.setText(f"running at ×{a / max(b, 1e-6):.0f}" if self.playing and a else "")
            a, b, tw = 0.0, 0.0, now
        self._rate = (a, b, tw)
        if r.finished:
            self.playing = False
        self._render()
        self._update_panels()

    def _render(self) -> None:
        r = self.run
        size = max(300, min(self.view.width(), self.view.height()))
        verts = r.scene.vertices() if r.scene is not None else np.zeros((0, 6), np.float32)
        img = rasterize(verts, size=size, radius_mm=r.R)
        cols = {f.id: FLY_COLOURS[f.id % len(FLY_COLOURS)] for f in r.flysim.flies}
        draw_flies(img, r.flysim.flies, r.R, colours=cols)
        img = np.ascontiguousarray(img)
        q = QtGui.QImage(img.data, img.shape[1], img.shape[0], 3 * img.shape[1], QtGui.QImage.Format_RGB888).copy()
        self.view.setPixmap(QtGui.QPixmap.fromImage(q))

    def _update_panels(self, force: bool = False) -> None:
        r = self.run
        now = time.monotonic()
        if not force and now - getattr(self, "_last_panels", 0) < 0.2:
            return
        self._last_panels = now
        self.clock.setText(f"{F.fmt_s(r.t)} / {F.fmt_s(r.total)}")
        self.play.setText("⏸  Pause" if self.playing else ("▶  Run again" if r.finished else "▶  Play"))
        self.timeline.set(r.schedule, r.t)
        seg = next((s for s in r.schedule if s["start"] <= r.t < s["start"] + s["duration"]), None)
        fr = r.frame_info()
        info = " · ".join(f"{k} {v:.3g}" if isinstance(v, float) else f"{k} {v}" for k, v in fr.items() if k not in ("segment", "segment_index"))
        self.segment.setText((f"segment <b>{seg['name']}</b> · {F.fmt_s(r.t - seg['start'])} / {F.fmt_s(seg['duration'])}<br>" if seg else "")
                             + f"<span style='color:{F.DIM}'>{info}</span>")
        rows = r.fly_rows()
        if rows:
            cols = list(rows[0])[:9]
            if self.table.columnCount() != len(cols):
                self.table.setColumnCount(len(cols))
                self.table.setHorizontalHeaderLabels(cols)
            self.table.setRowCount(len(rows))
            for i, row in enumerate(rows):
                for j, c in enumerate(cols):
                    v = row.get(c, "")
                    txt = f"{v:.2f}" if isinstance(v, (float, np.floating)) else str(v)
                    it = self.table.item(i, j)
                    if it is None:
                        it = QtWidgets.QTableWidgetItem()
                        self.table.setItem(i, j, it)
                    it.setText(txt)
                    if isinstance(v, (bool, np.bool_)):
                        it.setForeground(QtGui.QColor(F.GOOD if v else F.DIM))
        for t, e, d in r.events[self._ev_shown:]:
            self.events.appendPlainText(f"{F.fmt_s(t):>7}  {e}  " + ", ".join(f"{k}={v}" for k, v in d.items() if k != "params"))
        self._ev_shown = len(r.events)
        self.summary.setHtml(self._summary_html())
        if r.error:
            self.error.setText("The experiment code raised an error (simulation stopped); see Events.")
            if not getattr(self, "_err_logged", None) == r.error:
                self.events.appendPlainText(r.error)
                self._err_logged = r.error

    def _summary_html(self) -> str:
        r = self.run
        s = r.summary()
        if not s:
            return f"<p style='color:{F.DIM}'>runs as the simulation progresses</p>"
        fields = sorted({k for d in s.values() for k in d if k != "time_s"})
        segs = list(s)
        head = "".join(f"<th>{seg}</th>" for seg in segs)
        rows = f"<tr><td><i>time</i></td>" + "".join(f"<td align=right>{F.fmt_s(s[g]['time_s'])}</td>" for g in segs) + "</tr>"
        rows += "".join("<tr><td>" + k + "</td>" + "".join(f"<td align=right>{s[g][k]:.2f}</td>" if k in s[g] else "<td></td>" for g in segs) + "</tr>"
                        for k in fields)
        return (f"<p>Per segment (in order of occurrence): booleans = fraction of fly-time true, numbers = mean. "
                f"Simulated {F.fmt_s(r.t)} of {F.fmt_s(r.total)}.</p>"
                f"<table cellpadding=3 border=1 style='border-collapse:collapse'><tr><th></th>{head}</tr>{rows}</table>")

    def resizeEvent(self, ev):
        """Redraw the arena at the new size."""
        super().resizeEvent(ev)
        if self.run is not None:
            self._render()


def open_window(exp_id: str, model_path: Optional[str] = None, **kw) -> SimWindow:
    """Create and show a :class:`SimWindow` for ``exp_id`` with the fly model at
    ``model_path`` (default ``DEFAULT_MODEL``); ``kw`` go to ``SimWindow``. Used by the run
    console's Simulate… button."""
    from .engine import DEFAULT_MODEL

    w = SimWindow(exp_id, FlyModel.load(model_path or DEFAULT_MODEL), **kw)
    w.show()
    return w
