"""Experiment simulator launcher: pick any experiment, check its plan, simulate it.

The window ``simulate.sh`` and the "FlyCLOPS Simulator" desktop shortcut open (also
``python scripts/simulate_experiment.py`` with no experiment). No hardware is used.

Left: every experiment found by ``experiments.registry.discover``, grouped by family, with a
filter box, plus a dataset picker that selects that dataset's experiment. Right: what the
selected experiment is (``registry.describe``: summary, loop, duration, segments), the
simulation settings (flies, seed, ``--set`` overrides) and two actions:

- **Open simulator**: a :class:`~flyclopszero.sim.viewer.SimWindow` (arena, clock, speed,
  timeline, per-segment summary). Several windows can be open at once.
- **Quick check**: runs the experiment to its end in a background thread with the same
  settings and shows the per-segment summary, or the experiment's error.
"""

from __future__ import annotations

import os
import time
from typing import Any, Dict, List, Optional

from PySide2 import QtCore, QtGui, QtWidgets

from ..experiments import registry
from ..utils import theme as T
from .engine import DEFAULT_MODEL, SimRun
from .flymodel import FlyModel


def parse_overrides(text: str) -> List[str]:
    """``key.path=value`` overrides from the settings box: one per line (``;`` also separates);
    blank lines and lines starting with ``#`` are ignored. Raises ``ValueError`` for an entry
    without ``=``."""
    out = []
    for part in text.replace(";", "\n").splitlines():
        part = part.strip()
        if not part or part.startswith("#"):
            continue
        if "=" not in part:
            raise ValueError(f"override {part!r} is not key.path=value")
        out.append(part)
    return out


class _QuickCheck(QtCore.QThread):
    """Runs one ``SimRun`` to its end off the GUI thread; emits ``(summary text, error or '', wall s)``."""

    done = QtCore.Signal(str, str, float)

    def __init__(self, kw: Dict[str, Any]):
        super().__init__()
        self.kw = kw

    def run(self) -> None:
        t0 = time.perf_counter()
        try:
            r = SimRun(**self.kw)
            while not r.finished:
                r.advance_to(r.t + 30.0)
            self.done.emit(r.summary_text(), r.error or "", time.perf_counter() - t0)
        except Exception as e:  # setup failures (bad override, import error) end up here
            self.done.emit("", f"{type(e).__name__}: {e}", time.perf_counter() - t0)


class SimLauncher(QtWidgets.QWidget):
    """The simulator launcher window (module doc).

    :param repo_root: repository root (experiments are discovered under ``experiments/``).
    :param arena_radius_mm: arena radius for the simulation (from the active calibration).
    :param data_dir: data folder whose datasets are offered in the dataset picker (optional).
    :param model_path: baked fly model; default ``DEFAULT_MODEL``.
    :param select: experiment id or legacy name to select at start.
    """

    def __init__(self, repo_root: str, arena_radius_mm: float = 75.0, data_dir: Optional[str] = None,
                 model_path: Optional[str] = None, select: Optional[str] = None):
        super().__init__()
        self.root = repo_root
        self.arena_radius_mm = arena_radius_mm
        self.data_dir = data_dir
        self.model = FlyModel.load(model_path or DEFAULT_MODEL)
        self.windows: List[QtWidgets.QWidget] = []
        self._info: Dict[str, dict] = {}
        self._check: Optional[_QuickCheck] = None
        self.setWindowTitle("FlyCLOPS-Zero experiment simulator")

        # ---- left: experiment list
        left = QtWidgets.QWidget()
        ll = QtWidgets.QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        self.filter = QtWidgets.QLineEdit()
        self.filter.setPlaceholderText("Filter experiments (name, family or legacy name)")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)
        ll.addWidget(self.filter)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.currentItemChanged.connect(lambda *_: self._show_selected())
        self.tree.itemDoubleClicked.connect(lambda it, _c: it.data(0, QtCore.Qt.UserRole) and self.open_simulator())
        ll.addWidget(self.tree, 1)
        dsrow = QtWidgets.QHBoxLayout()
        dsrow.addWidget(QtWidgets.QLabel("Dataset:"))
        self.dataset = QtWidgets.QComboBox()
        self.dataset.setToolTip("Pick a dataset to select its experiment")
        self.dataset.activated.connect(self._dataset_chosen)
        dsrow.addWidget(self.dataset, 1)
        ll.addLayout(dsrow)

        # ---- right: details, settings, actions, result
        right = QtWidgets.QWidget()
        rl = QtWidgets.QVBoxLayout(right)
        rl.setContentsMargins(0, 0, 0, 0)
        self.title = QtWidgets.QLabel("Pick an experiment on the left")
        self.title.setObjectName("big")
        self.title.setWordWrap(True)
        rl.addWidget(self.title)
        self.details = QtWidgets.QTextBrowser()
        self.details.setMinimumHeight(170)
        rl.addWidget(self.details, 3)

        box = QtWidgets.QGroupBox("Simulation settings")
        fl = QtWidgets.QFormLayout(box)
        self.n_flies = QtWidgets.QSpinBox()
        self.n_flies.setRange(0, 20)
        self.n_flies.setSpecialValueText("experiment default")
        self.n_flies.setToolTip("Number of model flies; 'experiment default' uses the experiment's n_targets")
        fl.addRow("Flies", self.n_flies)
        self.seed = QtWidgets.QSpinBox()
        self.seed.setRange(0, 999999)
        self.seed.setToolTip("Random seed of the model flies: same seed, same walk")
        fl.addRow("Seed", self.seed)
        self.overrides = QtWidgets.QPlainTextEdit()
        self.overrides.setPlaceholderText("Optional config overrides, one per line, as --set:\nexperiment.n_targets=2")
        self.overrides.setFixedHeight(64)
        fl.addRow("Overrides", self.overrides)
        rl.addWidget(box)

        buttons = QtWidgets.QHBoxLayout()
        self.open_btn = QtWidgets.QPushButton("Open simulator")
        self.open_btn.setObjectName("primary")
        self.open_btn.setToolTip("Open the simulator window: arena, clock, speed, timeline, summary")
        self.open_btn.clicked.connect(self.open_simulator)
        self.check_btn = QtWidgets.QPushButton("Quick check (run to the end)")
        self.check_btn.setToolTip("Run the whole experiment as fast as possible and show the per-segment summary")
        self.check_btn.clicked.connect(self.quick_check)
        buttons.addWidget(self.open_btn)
        buttons.addWidget(self.check_btn)
        buttons.addStretch(1)
        rl.addLayout(buttons)
        self.result = QtWidgets.QPlainTextEdit()
        self.result.setReadOnly(True)
        self.result.setPlaceholderText("Quick-check results appear here")
        self.result.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont))
        rl.addWidget(self.result, 1)
        note = QtWidgets.QLabel("Model flies walk like real flies in darkness but do not react to the stimulus: "
                                "use the simulator to check timing, drawing, ordering and task logic, not results.")
        note.setObjectName("chip")
        note.setWordWrap(True)
        rl.addWidget(note)

        split = QtWidgets.QSplitter()
        split.addWidget(left)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setSizes([330, 650])
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(split)
        self.resize(1040, 780)

        self._fill_tree()
        self._fill_datasets()
        self._set_enabled(False)
        if select:
            self.select(select)

    # ------------------------------------------------------------------ list
    def _fill_tree(self) -> None:
        """One top-level item per family, one child per experiment id (legacy names in the tooltip)."""
        self.tree.clear()
        fams: Dict[str, QtWidgets.QTreeWidgetItem] = {}
        for exp_id in registry.discover(self.root):
            fam = registry.family(exp_id) or "other"
            if fam not in fams:
                fams[fam] = QtWidgets.QTreeWidgetItem(self.tree, [fam])
                fams[fam].setFlags(QtCore.Qt.ItemIsEnabled)
                f = fams[fam].font(0)
                f.setBold(True)
                fams[fam].setFont(0, f)
            name = exp_id.split("/", 1)[-1]
            it = QtWidgets.QTreeWidgetItem(fams[fam], [name])
            it.setData(0, QtCore.Qt.UserRole, exp_id)
            legacy = registry.legacy_names(exp_id, self.root)
            it.setToolTip(0, exp_id + (f"\nlegacy: {', '.join(legacy)}" if legacy else ""))
            it.setData(0, QtCore.Qt.UserRole + 1, " ".join([exp_id] + legacy).lower())
        self.tree.expandAll()

    def _apply_filter(self, text: str) -> None:
        """Hide experiments whose id or legacy names do not contain every word of ``text``."""
        words = text.lower().split()
        for i in range(self.tree.topLevelItemCount()):
            fam = self.tree.topLevelItem(i)
            shown = 0
            for j in range(fam.childCount()):
                it = fam.child(j)
                hay = it.data(0, QtCore.Qt.UserRole + 1) or ""
                hide = not all(w in hay for w in words)
                it.setHidden(hide)
                shown += not hide
            fam.setHidden(shown == 0)

    def _fill_datasets(self) -> None:
        """Datasets of ``data_dir`` (name → experiment) in the dataset picker; hidden if none."""
        self.dataset.clear()
        self.dataset.addItem("(none)", None)
        items = []
        if self.data_dir and os.path.isdir(self.data_dir):
            try:
                from ..datasets.store import DataRoot

                for ds in DataRoot(self.data_dir).datasets():
                    try:
                        items.append((ds.name, ds.experiment))
                    except Exception:  # a broken dataset.yaml must not stop the simulator
                        continue
            except Exception:
                items = []
        for name, exp in items:
            self.dataset.addItem(f"{name}  →  {exp}", exp)
        self.dataset.setEnabled(bool(items))

    def _dataset_chosen(self, index: int) -> None:
        exp = self.dataset.itemData(index)
        if exp:
            self.select(exp)

    def select(self, name: str) -> bool:
        """Select experiment ``name`` (id or legacy name) in the list; False if unknown."""
        try:
            exp_id = registry.resolve(name, self.root)
        except Exception:
            return False
        for i in range(self.tree.topLevelItemCount()):
            fam = self.tree.topLevelItem(i)
            for j in range(fam.childCount()):
                if fam.child(j).data(0, QtCore.Qt.UserRole) == exp_id:
                    self.tree.setCurrentItem(fam.child(j))
                    return True
        return False

    def current(self) -> Optional[str]:
        """The selected experiment id, or None."""
        it = self.tree.currentItem()
        return it.data(0, QtCore.Qt.UserRole) if it is not None else None

    # ------------------------------------------------------------------ details
    def _set_enabled(self, on: bool) -> None:
        self.open_btn.setEnabled(on)
        self.check_btn.setEnabled(on and self._check is None)

    def _show_selected(self) -> None:
        """Show ``registry.describe`` of the selected experiment (cached) in the details pane."""
        exp_id = self.current()
        self._set_enabled(bool(exp_id))
        if not exp_id:
            return
        if exp_id not in self._info:
            QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
            try:
                self._info[exp_id] = registry.describe(exp_id, self.root)
            except Exception as e:
                self._info[exp_id] = {"id": exp_id, "setup_error": f"{type(e).__name__}: {e}"}
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
        self.title.setText(exp_id)
        self.details.setHtml(self._details_html(self._info[exp_id]))

    @staticmethod
    def _details_html(d: dict) -> str:
        """HTML for one ``describe`` result: summary, loop, duration, legacy names, segments."""
        def fmt_s(s):
            if s is None:
                return "unknown"
            m, sec = divmod(int(round(s)), 60)
            return f"{m} min {sec:02d} s" if m else f"{sec} s"

        rows = [("Loop", d.get("loop", "?")), ("Duration", fmt_s(d.get("duration_s"))),
                ("Order", "counterbalanced across runs" if d.get("balanced") else "fixed")]
        if d.get("legacy"):
            rows.append(("Legacy name", ", ".join(d["legacy"])))
        html = f"<p>{d.get('summary') or ''}</p><table cellpadding=2>"
        html += "".join(f"<tr><td style='color:{T.DIM}'>{k}</td><td>{v}</td></tr>" for k, v in rows) + "</table>"
        if d.get("setup_error"):
            html += f"<p style='color:{T.BAD}'>Setup failed: {d['setup_error']}</p>"
        sched = d.get("schedule") or []
        if sched:
            html += "<p><b>Segments</b></p><table cellpadding=2 border=1 style='border-collapse:collapse'>"
            html += "<tr><th>#</th><th>name</th><th>start</th><th>duration</th></tr>"
            for s in sched[:60]:
                html += (f"<tr><td>{s.get('index', '')}</td><td>{s.get('name', '')}</td>"
                         f"<td>{fmt_s(s.get('start'))}</td><td>{fmt_s(s.get('duration'))}</td></tr>")
            html += "</table>"
            if len(sched) > 60:
                html += f"<p style='color:{T.DIM}'>… {len(sched) - 60} more segments</p>"
        return html

    # ------------------------------------------------------------------ actions
    def _settings(self) -> Optional[Dict[str, Any]]:
        """``SimRun`` keyword arguments from the selection and the settings box; None (with a
        message box) if the overrides cannot be parsed."""
        exp_id = self.current()
        if not exp_id:
            return None
        try:
            overrides = parse_overrides(self.overrides.toPlainText())
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "Overrides", str(e))
            return None
        return dict(exp_id=exp_id, model=self.model, n_flies=self.n_flies.value() or None, seed=self.seed.value(),
                    arena_radius_mm=self.arena_radius_mm, overrides=overrides)

    def open_simulator(self) -> Optional[QtWidgets.QWidget]:
        """Open a ``SimWindow`` with the current settings (errors in a message box)."""
        from .viewer import SimWindow

        kw = self._settings()
        if kw is None:
            return None
        note = f"seed {kw['seed']}" + (f" · {len(kw['overrides'])} override(s)" if kw["overrides"] else "")
        try:
            w = SimWindow(kw["exp_id"], kw["model"], kw["n_flies"], kw["seed"], arena_radius_mm=kw["arena_radius_mm"],
                          overrides=kw["overrides"], title_note=note)
        except Exception as e:
            QtWidgets.QMessageBox.critical(self, "Simulator", f"{type(e).__name__}: {e}")
            return None
        w.show()
        self.windows = [x for x in self.windows if x.isVisible()] + [w]
        return w

    def quick_check(self) -> None:
        """Run the selected experiment to its end in a background thread; show the summary."""
        kw = self._settings()
        if kw is None or self._check is not None:
            return
        self.result.setPlainText(f"Running {kw['exp_id']} to the end …")
        self._check = _QuickCheck(kw)
        self._check.done.connect(self._check_done)
        self._set_enabled(True)
        self._check.start()

    def _check_done(self, summary: str, error: str, wall: float) -> None:
        text = summary
        if error:
            text = (text + "\n\n" if text else "") + "EXPERIMENT ERROR\n" + error
        self.result.setPlainText(text + f"\n\n({wall:.1f} s)")
        self._check.wait()
        self._check = None
        self._set_enabled(self.current() is not None)

    def closeEvent(self, ev) -> None:
        """Closing the launcher closes its simulator windows and waits for a running check."""
        for w in self.windows:
            w.close()
        if self._check is not None:
            self._check.wait()
        super().closeEvent(ev)


def open_launcher(repo_root: str, **kw) -> SimLauncher:
    """Create the themed QApplication if needed, then create and show a :class:`SimLauncher`."""
    T.app()
    w = SimLauncher(repo_root, **kw)
    w.show()
    return w
