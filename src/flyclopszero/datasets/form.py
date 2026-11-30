"""Run metadata panels (PySide2), used by the run console and ``scripts/datasets.py review``.

* :class:`SetupPanel`: choose the dataset (one dataset = one experiment), confirm the flies.
  Everything is prefilled (:mod:`.autofill`); a repeat run of the same fly batch needs no
  typing. Default: single sex, no strain marker, no manipulation; mixed sexes, females
  that differ, and strain / manipulation / housing / food / room are behind toggles.
  Problems are listed inline and keep Start disabled; no pop-ups for routine checks.
* :class:`ReviewPanel`: outcome of the run, the same fields to check and correct
  (corrections are recorded), and the decision: include, or reject with a reason.

Groups: a run's group is genotype x manipulation (both in the main inputs). A dataset's
groups are explicit: starting a run with a group new to the dataset asks the operator to
add it to the dataset or to choose another dataset. Age is entered in days (the DOB is
derived); starvation (hours, 0 = fed) is a main input.
"""

from __future__ import annotations

import datetime as _dt
import os
import difflib
from typing import Any, Callable, Dict, List, Optional

from PySide2 import QtCore, QtGui, QtWidgets

from . import schema as S
from .autofill import cohorts, suggest_pre
from .store import DataRoot, Dataset, load_meta, save_meta
from ..utils.theme import ACCENT, BAD, DIM, GOOD, STYLE, WARN, app  # noqa: F401  (re-exported)


def fmt_s(s: Optional[float]) -> str:
    """Seconds as ``m:ss`` (``h:mm:ss`` from one hour); ``"?"`` for ``None``."""
    if s is None:
        return "?"
    s = int(round(s))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


class VocabCombo(QtWidgets.QComboBox):
    """Editable combo over a controlled vocabulary (most recent first)."""

    def __init__(self, values: List[str], placeholder: str = "", parent=None):
        super().__init__(parent)
        self.setEditable(True)
        self.setInsertPolicy(QtWidgets.QComboBox.NoInsert)
        self.vocab = [v for v in values if v]
        self.addItems(self.vocab)
        comp = QtWidgets.QCompleter(self.vocab, self)
        comp.setCaseSensitivity(QtCore.Qt.CaseInsensitive)
        comp.setFilterMode(QtCore.Qt.MatchContains)
        self.setCompleter(comp)
        if placeholder:
            self.lineEdit().setPlaceholderText(placeholder)
        self.setMinimumWidth(140)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

    def value(self) -> str:
        """The current text, stripped."""
        return self.currentText().strip()

    def set_value(self, v: Any) -> None:
        """Set the text to ``str(v)`` (empty for ``None``); it need not be in the vocabulary."""
        self.setEditText("" if v is None else str(v))

    def set_vocab(self, values: List[str]) -> None:
        """Refresh the known values (after each run), keeping the current text."""
        cur = self.currentText()
        self.blockSignals(True)
        self.vocab = [v for v in values if v]
        self.clear()
        self.addItems(self.vocab)
        self.completer().setModel(QtCore.QStringListModel(self.vocab, self.completer()))
        self.setEditText(cur)
        self.blockSignals(False)

    def is_new(self) -> bool:
        """True if the text is non-empty and not a known vocabulary value (needs confirming)."""
        v = self.value()
        return bool(v) and v not in self.vocab


class Segmented(QtWidgets.QWidget):
    """Exclusive segmented buttons."""

    changed = QtCore.Signal(str)

    def __init__(self, options: List[str], parent=None):
        super().__init__(parent)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.group = QtWidgets.QButtonGroup(self)
        self.buttons: Dict[str, QtWidgets.QPushButton] = {}
        for o in options:
            b = QtWidgets.QPushButton(o.capitalize())
            b.setObjectName("seg")
            b.setCheckable(True)
            self.group.addButton(b)
            lay.addWidget(b)
            self.buttons[o] = b
            b.toggled.connect(lambda on, o=o: on and self.changed.emit(o))
        lay.addStretch(1)

    def value(self) -> str:
        """The checked option (the first option if none is checked)."""
        return next((o for o, b in self.buttons.items() if b.isChecked()), next(iter(self.buttons)))

    def set_value(self, v: str) -> None:
        """Check option ``v`` (the first option if ``v`` is unknown)."""
        self.buttons.get(v, next(iter(self.buttons.values()))).setChecked(True)


def _age_spin() -> QtWidgets.QSpinBox:
    """Age in days; -1 = not set (shown as "— set —", blocks the start)."""
    a = QtWidgets.QSpinBox()
    a.setRange(-1, 400)
    a.setSpecialValueText("— set —")
    a.setSuffix(" d")
    a.setValue(-1)
    a.setMinimumWidth(90)
    return a


class MetadataFields(QtWidgets.QWidget):
    """Flies (group = genotype x manipulation, age, starvation), run conditions and optional
    details: shared by setup and review. Age is entered; the DOB is derived and shown."""

    changed = QtCore.Signal()
    DETAIL_FIELDS = ("species", "strain", "housing", "food")

    def __init__(self, vocab: Callable[[str], List[str]], arena_mm: float, parent=None):
        super().__init__(parent)
        self.vocab, self.arena_mm = vocab, arena_mm
        self._loading = False
        self._sys: Dict[str, Any] = {}
        self._cohorts: List[Dict[str, Any]] = []
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        # ---- flies
        flies = QtWidgets.QGroupBox("Flies")
        g = QtWidgets.QGridLayout(flies)
        g.setHorizontalSpacing(8)
        self.sex = Segmented(list(S.SEXES))
        self.n_single, self.n_m, self.n_f = (QtWidgets.QSpinBox() for _ in range(3))
        for sp in (self.n_single, self.n_m, self.n_f):
            sp.setRange(0, 50)
        self.n_m.setPrefix("♂ ")
        self.n_f.setPrefix("♀ ")
        self.differ = QtWidgets.QCheckBox("females differ")
        self.differ.setToolTip("Females have their own genotype / manipulation / age / details")
        countrow = QtWidgets.QHBoxLayout()
        for w in (self.n_single, self.n_m, self.n_f, self.differ):
            countrow.addWidget(w)
        countrow.addStretch(1)
        self.cohort = QtWidgets.QComboBox()
        self.cohort.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cohort.setMinimumContentsLength(20)
        self.lbl_cohort = QtWidgets.QLabel("Fly batch")
        self.genotype = VocabCombo(vocab("genotype"), "genotype")
        self.manip = VocabCombo(vocab("manipulation"), "none")
        self.age = _age_spin()
        self.dob_lbl = QtWidgets.QLabel()
        self.dob_lbl.setObjectName("chip")
        self.genotype_f = VocabCombo(vocab("genotype"), "female genotype")
        self.manip_f = VocabCombo(vocab("manipulation"), "none")
        self.age_f = _age_spin()
        self.dob_lbl_f = QtWidgets.QLabel()
        self.dob_lbl_f.setObjectName("chip")
        self.starvation = QtWidgets.QLineEdit()
        self.starvation.setValidator(QtGui.QDoubleValidator(0, 240, 1))
        self.starvation.setPlaceholderText("h (0 = fed)")
        self.starvation.setMaximumWidth(100)
        self.lbl_g, self.lbl_m, self.lbl_a = QtWidgets.QLabel("Genotype"), QtWidgets.QLabel("Manipulation"), QtWidgets.QLabel("Age")
        self.f_labels = [QtWidgets.QLabel("♀ Genotype"), QtWidgets.QLabel("♀ Manipulation"), QtWidgets.QLabel("♀ Age")]
        g.addWidget(QtWidgets.QLabel("Sex"), 0, 0)
        g.addWidget(self.sex, 0, 1, 1, 2)
        g.addLayout(countrow, 0, 3, 1, 3)
        g.addWidget(self.lbl_cohort, 1, 0)
        g.addWidget(self.cohort, 1, 1, 1, 5)
        g.addWidget(self.lbl_g, 2, 0)
        g.addWidget(self.genotype, 2, 1, 1, 2)
        g.addWidget(self.lbl_m, 2, 3)
        g.addWidget(self.manip, 2, 4, 1, 2)
        g.addWidget(self.lbl_a, 3, 0)
        agerow = QtWidgets.QHBoxLayout()
        agerow.addWidget(self.age)
        agerow.addWidget(self.dob_lbl)
        agerow.addStretch(1)
        g.addLayout(agerow, 3, 1, 1, 2)
        g.addWidget(QtWidgets.QLabel("Starvation (h)"), 3, 3)
        g.addWidget(self.starvation, 3, 4)
        g.addWidget(self.f_labels[0], 4, 0)
        g.addWidget(self.genotype_f, 4, 1, 1, 2)
        g.addWidget(self.f_labels[1], 4, 3)
        g.addWidget(self.manip_f, 4, 4, 1, 2)
        g.addWidget(self.f_labels[2], 5, 0)
        agerow_f = QtWidgets.QHBoxLayout()
        agerow_f.addWidget(self.age_f)
        agerow_f.addWidget(self.dob_lbl_f)
        agerow_f.addStretch(1)
        self.agerow_f = QtWidgets.QWidget()
        self.agerow_f.setLayout(agerow_f)
        agerow_f.setContentsMargins(0, 0, 0, 0)
        g.addWidget(self.agerow_f, 5, 1, 1, 2)
        g.setColumnStretch(2, 1)
        g.setColumnStretch(5, 1)
        lay.addWidget(flies)

        # ---- run
        run = QtWidgets.QGroupBox("Run")
        r = QtWidgets.QGridLayout(run)
        self.experimenter = VocabCombo(vocab("experimenter"), "RU ID")
        self.temperature = QtWidgets.QLineEdit()
        self.temperature.setValidator(QtGui.QDoubleValidator(-10, 60, 1))
        self.temperature.setPlaceholderText("°C")
        self.temperature.setMaximumWidth(70)
        self.humidity = QtWidgets.QLineEdit()
        self.humidity.setValidator(QtGui.QDoubleValidator(0, 100, 1))
        self.humidity.setPlaceholderText("%")
        self.humidity.setMaximumWidth(70)
        self.env_hint = QtWidgets.QLabel()
        self.env_hint.setObjectName("chip")
        self.notes = QtWidgets.QLineEdit()
        self.notes.setPlaceholderText("notes (optional; details go in the lab notebook)")
        r.addWidget(QtWidgets.QLabel("Experimenter"), 0, 0)
        r.addWidget(self.experimenter, 0, 1)
        r.addWidget(QtWidgets.QLabel("T °C"), 0, 2)
        r.addWidget(self.temperature, 0, 3)
        r.addWidget(QtWidgets.QLabel("RH %"), 0, 4)
        r.addWidget(self.humidity, 0, 5)
        self.env_hint.setWordWrap(True)
        r.addWidget(self.env_hint, 1, 0, 1, 6)
        r.addWidget(self.notes, 2, 0, 1, 6)
        r.setColumnStretch(1, 1)
        lay.addWidget(run)

        # ---- details (collapsed)
        self.details_btn = QtWidgets.QToolButton()
        self.details_btn.setCheckable(True)
        self.details_btn.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        self.details_btn.setArrowType(QtCore.Qt.RightArrow)
        self.details_btn.setText("Details")
        self.details_btn.setAutoRaise(True)
        self.details_summary = QtWidgets.QLabel()
        self.details_summary.setObjectName("chip")
        self.details_summary.setWordWrap(True)
        drow = QtWidgets.QHBoxLayout()
        drow.addWidget(self.details_btn)
        drow.addWidget(self.details_summary, 1)
        lay.addLayout(drow)
        self.details = QtWidgets.QGroupBox()
        d = QtWidgets.QGridLayout(self.details)
        self.det = {f: VocabCombo(vocab(f)) for f in self.DETAIL_FIELDS}
        self.det_f = {f: VocabCombo(vocab(f)) for f in self.DETAIL_FIELDS}
        self.det_f_title = QtWidgets.QLabel("♀")
        self.det_m_title = QtWidgets.QLabel("♂")
        d.addWidget(self.det_m_title, 0, 1)
        d.addWidget(self.det_f_title, 0, 2)
        for i, f in enumerate(self.DETAIL_FIELDS, start=1):
            d.addWidget(QtWidgets.QLabel(f.capitalize() + (" (blank = none)" if f == "strain" else "")), i, 0)
            d.addWidget(self.det[f], i, 1)
            d.addWidget(self.det_f[f], i, 2)
        self.room = VocabCombo(vocab("room"))
        self.assay = VocabCombo(vocab("assay_type"))
        self.arena = QtWidgets.QDoubleSpinBox()
        self.arena.setRange(1, 1000)
        self.arena.setDecimals(1)
        self.arena.setSuffix(" mm ⌀")
        self.num_arenas = QtWidgets.QSpinBox()
        self.num_arenas.setRange(1, 16)
        n = len(self.DETAIL_FIELDS) + 1
        d.addWidget(QtWidgets.QLabel("Room"), n, 0)
        d.addWidget(self.room, n, 1)
        d.addWidget(QtWidgets.QLabel("Assay"), n + 1, 0)
        d.addWidget(self.assay, n + 1, 1)
        d.addWidget(QtWidgets.QLabel("Arena"), n + 2, 0)
        ar = QtWidgets.QHBoxLayout()
        ar.addWidget(self.arena)
        ar.addWidget(QtWidgets.QLabel("×"))
        ar.addWidget(self.num_arenas)
        ar.addStretch(1)
        d.addLayout(ar, n + 2, 1, 1, 2)
        lay.addWidget(self.details)

        # ---- wiring
        self.sex.changed.connect(lambda *_: self._changed())
        self.differ.toggled.connect(lambda *_: self._changed())
        self.details_btn.toggled.connect(lambda *_: self._changed())
        self.cohort.activated.connect(self._cohort_chosen)
        for w in (self.n_single, self.n_m, self.n_f, self.num_arenas, self.age, self.age_f):
            w.valueChanged.connect(lambda *_: self._changed())
        self.arena.valueChanged.connect(lambda *_: self._changed())
        for w in self.combos_all():
            w.editTextChanged.connect(lambda *_: self._changed())
        for w in (self.temperature, self.humidity, self.notes, self.starvation):
            w.textChanged.connect(lambda *_: self._changed())
        self.sex.set_value("male")
        self.update_visibility()

    def combos_all(self) -> List[VocabCombo]:
        """Every vocabulary combo of the form (both sexes, details included)."""
        return [self.genotype, self.genotype_f, self.manip, self.manip_f, self.experimenter, self.room, self.assay,
                *self.det.values(), *self.det_f.values()]

    def refresh_vocab(self) -> None:
        """Reload each combo's known values from ``vocab(field)``, keeping the current text."""
        for f, w in [("genotype", self.genotype), ("genotype", self.genotype_f), ("manipulation", self.manip), ("manipulation", self.manip_f),
                     ("experimenter", self.experimenter), ("room", self.room), ("assay_type", self.assay)] + list(self.det.items()) + list(self.det_f.items()):
            w.set_vocab(self.vocab(f))

    def today(self) -> str:
        """The run's date (``YYYYMMDD``) from the applied metadata, else today; ages and DOBs
        are computed against it."""
        return self._sys.get("date") or S.today()

    # ------------------------------------------------------------------ cohorts
    def set_cohorts(self, cs: List[Dict[str, Any]], show: bool = True) -> None:
        """Fill the "Fly batch" combo with the cohorts ``cs`` (most recent first) plus
        "+ New fly batch…", selecting the first (or "new" if there are none). Choosing a batch
        fills genotype, manipulation, age and details; "new" clears genotype and age.
        ``show=False`` hides the combo (review)."""
        self._cohorts = cs
        self.cohort.clear()
        for c in cs:
            self.cohort.addItem(f"{S.cohort_label(c, self.today())}   · last {c['_last']}")
        self.cohort.addItem("+ New fly batch…")
        self.cohort.setCurrentIndex(0 if cs else self.cohort.count() - 1)
        self.cohort.setVisible(show)
        self.lbl_cohort.setVisible(show)

    def _cohort_chosen(self, i: int) -> None:
        if i < len(self._cohorts):
            self.apply_cohort(self._cohorts[i])
        else:  # new cohort: genotype and age must be entered; manipulation back to none
            self._loading = True
            for w in (self.genotype, self.genotype_f):
                w.set_value("")
            for w in (self.manip, self.manip_f):
                w.set_value("none")
            for w in (self.age, self.age_f):
                w.setValue(-1)
            self._loading = False
            self.genotype.setFocus()
        self._changed()

    def _set_age(self, w: QtWidgets.QSpinBox, dob: str) -> None:
        a = S.age_days(dob, self.today()) if dob else None
        w.setValue(a if a is not None and a >= 0 else -1)

    def apply_cohort(self, c: Dict[str, Any]) -> None:
        """Fill genotype, manipulation (blank = ``none``), age (from the DOB) and details of both
        sexes, and "females differ", from cohort ``c`` (``schema.cohort_of``)."""
        was = self._loading
        self._loading = True
        sx = "female" if c.get("sex") == "female" else "male"
        differ = c.get("sex") == "mixed" and bool(c.get("females_differ"))
        fs = "female" if differ else sx
        self.genotype.set_value(c.get(f"genotype_{sx}", ""))
        self.manip.set_value(c.get(f"manipulation_{sx}", "") or "none")
        self._set_age(self.age, c.get(f"dob_{sx}", ""))
        self.genotype_f.set_value(c.get(f"genotype_{fs}", ""))
        self.manip_f.set_value(c.get(f"manipulation_{fs}", "") or "none")
        self._set_age(self.age_f, c.get(f"dob_{fs}", ""))
        for f in self.DETAIL_FIELDS:
            self.det[f].set_value(c.get(f"{f}_{sx}", ""))
            self.det_f[f].set_value(c.get(f"{f}_{fs}", ""))
        self.differ.setChecked(differ)
        self._loading = was

    # ------------------------------------------------------------------ values
    def apply(self, pre: Dict[str, Any]) -> None:
        """Load a run's ``pre`` metadata into the form (suggested for setup, recorded for
        review). Fields the form does not show (dataset, experiment, loop, date, time, run
        number, rig) are kept and returned by :meth:`collect`."""
        self._loading = True
        self._sys = {k: pre.get(k) for k in ("dataset", "experiment", "loop", "date", "time", "run_number", "rig_id", "_env_from")}
        self.sex.set_value(pre.get("sex", "male"))
        n = int(pre.get("num_males") or 0) + int(pre.get("num_females") or 0)
        self.n_single.setValue(n)
        self.n_m.setValue(int(pre.get("num_males") or 0))
        self.n_f.setValue(int(pre.get("num_females") or 0))
        self.apply_cohort(S.cohort_of(pre))
        sv = pre.get("starvation_h", "")
        self.starvation.setText("" if sv in ("", None) else f"{float(sv):g}")
        self.experimenter.set_value(pre.get("experimenter", ""))
        self.temperature.setText(str(pre.get("temperature", "") or ""))
        self.humidity.setText(str(pre.get("humidity", "") or ""))
        self.env_hint.setText(f"from today's {pre['_env_from']}: update if changed" if pre.get("_env_from") else "")
        self.env_hint.setVisible(bool(pre.get("_env_from")))
        self.notes.setText(pre.get("notes", ""))
        self.room.set_value(pre.get("room", ""))
        self.assay.set_value(pre.get("assay_type", ""))
        self.arena.setValue(float(pre.get("arena") or self.arena_mm))
        self.num_arenas.setValue(int(pre.get("num_arenas") or 1))
        self._loading = False
        self._changed()

    def collect(self) -> Dict[str, Any]:
        """The form as ``pre`` metadata: DOBs derived from the ages, numbers parsed. Once date,
        rig, loop and run number are set it is passed through ``schema.normalise_pre``
        (``n_targets``, ``run_tag``, ages; fields of an absent sex blanked)."""
        sex = self.sex.value()
        differ = sex == "mixed" and self.differ.isChecked()
        today = self.today()

        def dob(w):
            """Date of birth from an age spin box, or empty if no age is set."""
            return S.dob_from_age(w.value(), today) if w.value() >= 0 else ""

        pre: Dict[str, Any] = {k: v for k, v in self._sys.items() if not k.startswith("_")}
        pre.update(
            experimenter=self.experimenter.value(), assay_type=self.assay.value(), room=self.room.value(),
            arena=round(self.arena.value(), 1), num_arenas=self.num_arenas.value(),
            temperature=self.temperature.text().strip(), humidity=self.humidity.text().strip(), notes=self.notes.text().strip(),
            starvation_h=self.starvation.text().strip(),
            sex=sex, females_differ=differ,
            num_males=self.n_single.value() if sex == "male" else (self.n_m.value() if sex == "mixed" else 0),
            num_females=self.n_single.value() if sex == "female" else (self.n_f.value() if sex == "mixed" else 0),
        )
        for k in ("temperature", "humidity", "starvation_h"):
            if pre[k]:
                try:
                    pre[k] = float(pre[k])
                except ValueError:
                    pass
        main = "female" if sex == "female" else "male"
        pre[f"genotype_{main}"], pre[f"manipulation_{main}"], pre[f"dob_{main}"] = self.genotype.value(), self.manip.value() or "none", dob(self.age)
        pre.update({f"{f}_{main}": self.det[f].value() for f in self.DETAIL_FIELDS})
        if differ:
            pre["genotype_female"], pre["manipulation_female"], pre["dob_female"] = self.genotype_f.value(), self.manip_f.value() or "none", dob(self.age_f)
            pre.update({f"{f}_female": self.det_f[f].value() for f in self.DETAIL_FIELDS})
        if not all(pre.get(k) not in (None, "") for k in ("date", "rig_id", "loop", "run_number")):
            return pre
        return S.normalise_pre(pre)

    def new_terms(self) -> List[tuple]:
        """``(field, value)`` pairs of values not seen before (each once), for the confirmation
        dialogs; the female fields only when females differ."""
        differ = self.sex.value() == "mixed" and self.differ.isChecked()
        combos = [("experimenter", self.experimenter), ("room", self.room), ("assay_type", self.assay),
                  ("genotype", self.genotype), ("manipulation", self.manip)] + list(self.det.items())
        if differ:
            combos += [("genotype", self.genotype_f), ("manipulation", self.manip_f)] + list(self.det_f.items())
        out, seen = [], set()
        for f, w in combos:
            if w.is_new() and (f, w.value()) not in seen:
                seen.add((f, w.value()))
                out.append((f, w.value()))
        return out

    # ------------------------------------------------------------------ display
    def _changed(self) -> None:
        if self._loading:
            return
        self.update_visibility()
        self.changed.emit()

    def update_visibility(self) -> None:
        """Show the inputs that apply: one count or ♂/♀ counts by sex, the ♀ fields when
        females differ, the Details box or its one-line summary, and the DOB next to each age."""
        sex = self.sex.value()
        mixed = sex == "mixed"
        differ = mixed and self.differ.isChecked()
        self.n_single.setVisible(not mixed)
        self.n_single.setPrefix("♀ " if sex == "female" else "♂ ")
        for w in (self.n_m, self.n_f, self.differ):
            w.setVisible(mixed)
        for w in (*self.f_labels, self.genotype_f, self.manip_f, self.agerow_f, self.det_f_title, *self.det_f.values()):
            w.setVisible(differ)
        self.det_m_title.setVisible(differ)
        for lbl, text in ((self.lbl_g, "Genotype"), (self.lbl_m, "Manipulation"), (self.lbl_a, "Age")):
            lbl.setText(("♂ " if differ else "") + text)
        show = self.details_btn.isChecked()
        self.details_btn.setArrowType(QtCore.Qt.DownArrow if show else QtCore.Qt.RightArrow)
        self.details.setVisible(show)
        today = self.today()
        for w, lbl in ((self.age, self.dob_lbl), (self.age_f, self.dob_lbl_f)):
            d = S.dob_from_age(w.value(), today) if w.value() >= 0 else ""
            lbl.setText(f"DOB {d[:4]}-{d[4:6]}-{d[6:]}" if d else "")
        bits = [self.det["species"].value() or "species ?"]
        v = self.det["strain"].value()
        bits.append(f"strain {v}" if v else "no strain")
        for f in ("housing", "food"):
            if self.det[f].value():
                bits.append(f"{f} {self.det[f].value()}")
        bits.append(f"room {self.room.value() or '—'}")
        bits.append(f"{self.arena.value():g} mm × {self.num_arenas.value()}")
        self.details_summary.setText(" · ".join(bits))
        self.details_summary.setVisible(not show)


class GroupDialog:
    """A genotype x manipulation group new to the dataset: add it, or choose another dataset."""

    ADD, SWITCH = 1, 2

    @classmethod
    def ask(cls, parent, ds: Dataset, label: str, lab_vocab: List[str]) -> int:
        """Ask (modal) about group ``label``, listing the dataset's groups, similar ones and
        genotypes not in ``lab_vocab``. Returns ``ADD``, ``SWITCH`` or 0 (cancelled); the
        caller adds the group."""
        close = difflib.get_close_matches(label, ds.groups, n=3, cutoff=0.6)
        box = QtWidgets.QMessageBox(parent)
        box.setIcon(QtWidgets.QMessageBox.Question)
        box.setWindowTitle("New group for this dataset")
        box.setText(f"<b>{label}</b> (genotype × manipulation) is not yet part of dataset <b>{ds.name}</b> ({ds.experiment}).")
        info = f"Groups in this dataset: {', '.join(ds.groups) or 'none yet'}."
        genos = [g for g in label.replace("M:", "").replace("F:", "").split(" | ")]
        never = [g.split(" [")[0] for g in genos if g.split(" [")[0] not in lab_vocab]
        if never:
            info += f"<br>Genotype never used in any dataset: {', '.join(never)}."
        if close:
            info += f"<br>Similar groups: {', '.join(close)}"
        box.setInformativeText(info + "<br><br>Add this group to the dataset, or choose another dataset?")
        add = box.addButton("Add group to dataset", QtWidgets.QMessageBox.AcceptRole)
        switch = box.addButton("Choose another dataset", QtWidgets.QMessageBox.RejectRole)
        box.addButton(QtWidgets.QMessageBox.Cancel)
        box.exec_()
        return cls.ADD if box.clickedButton() is add else cls.SWITCH if box.clickedButton() is switch else 0


def confirm_terms(parent, terms: List[tuple], vocab: Callable[[str], List[str]]) -> bool:
    """New vocabulary values other than genotype / manipulation (GroupDialog handles those)."""
    terms = [t for t in terms if t[0] not in ("genotype", "manipulation")]
    if not terms:
        return True
    lines = []
    for f, v in terms:
        close = difflib.get_close_matches(v, vocab(f), n=3, cutoff=0.6)
        lines.append(f"• {f}: <b>{v}</b>" + (f" (similar: {', '.join(close)})" if close else ""))
    return QtWidgets.QMessageBox.question(parent, "New values", "Not used before:<br>" + "<br>".join(lines) + "<br><br>Use them?") == QtWidgets.QMessageBox.Yes


class NewDatasetDialog(QtWidgets.QDialog):
    """Name + its single experiment + defaults."""

    def __init__(self, root: DataRoot, experiments: List[Dict[str, Any]], vocab: Callable[[str], List[str]], experiment: Optional[str] = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("New dataset")
        self.root = root
        self.experiments = {e["id"]: e for e in experiments}
        self.created: Optional[Dataset] = None
        lay = QtWidgets.QFormLayout(self)
        self.name = QtWidgets.QLineEdit()
        self.name.setPlaceholderText("e.g. OrcoCsChr_trail_2026")
        self.name.setValidator(QtGui.QRegExpValidator(QtCore.QRegExp(r"[A-Za-z0-9][A-Za-z0-9_.-]*")))
        self.exp = QtWidgets.QComboBox()
        for e in sorted(self.experiments):
            leg = self.experiments[e].get("legacy")
            self.exp.addItem(e + (f"   ({', '.join(leg)})" if leg else ""), e)
        if experiment in self.experiments:
            self.exp.setCurrentIndex(self.exp.findData(experiment))
        self.exp_info = QtWidgets.QLabel()
        self.exp_info.setObjectName("chip")
        self.exp_info.setWordWrap(True)
        self.desc = QtWidgets.QPlainTextEdit()
        self.desc.setPlaceholderText("question / design: what belongs in this dataset")
        self.desc.setFixedHeight(60)
        self.experimenter = VocabCombo(vocab("experimenter"), "RU ID")
        self.room = VocabCombo(vocab("room"))
        lay.addRow("Name", self.name)
        lay.addRow("Experiment", self.exp)
        lay.addRow("", self.exp_info)
        lay.addRow("Description", self.desc)
        lay.addRow("Experimenter", self.experimenter)
        lay.addRow("Room", self.room)
        note = QtWidgets.QLabel("The experiment is fixed for the dataset; genotype × manipulation groups are added as runs are made.")
        note.setObjectName("chip")
        lay.addRow(note)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        lay.addRow(bb)
        self.exp.currentIndexChanged.connect(self._exp_changed)
        self._exp_changed()
        self.resize(600, 0)

    def _exp_changed(self, *_):
        e = self.experiments.get(self.exp.currentData())
        if e:
            self.exp_info.setText(f"{e['summary']}<br>{e['loop']} loop · {fmt_s(e.get('duration_s'))}")

    def _ok(self) -> None:
        try:
            self.created = self.root.create(self.name.text().strip(), self.exp.currentData(), self.desc.toPlainText().strip(),
                                            {"experimenter": self.experimenter.value(), "room": self.room.value()}, created_by=self.experimenter.value())
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "New dataset", str(e))
            return
        self.accept()


class SetupPanel(QtWidgets.QWidget):
    """Dataset + flies for the next run. Emits ``start_requested(pre)``."""

    start_requested = QtCore.Signal(dict)
    simulate_requested = QtCore.Signal(dict)  # {"experiment", "n_flies", "metadata", "order_history"}
    root_changed = QtCore.Signal(str)  # data folder chosen by the operator

    def __init__(self, root: DataRoot, experiments: List[Dict[str, Any]], rig_id: str, arena_mm: float,
                 n_targets_for: Callable[[str], int], lab: Optional[Dict[str, Any]] = None, dataset: Optional[str] = None,
                 banner: str = "", parent=None, calibration_ref: Optional[str] = None):
        super().__init__(parent)
        self.calibration_ref = calibration_ref  # --set rig.calibration=... of this console session (None: config.yaml)
        self.root, self.rig_id, self.arena_mm, self.lab = root, rig_id, arena_mm, lab or {}
        self.experiments = {e["id"]: e for e in experiments}
        self.n_targets_for = n_targets_for
        self._ds_runs: List[Dict] = []
        self._datasets: Dict[str, Dataset] = {}
        self._all_runs = root.all_runs()
        self._loading = False
        self.blocked = ""  # e.g. "previous run still finalising"
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        if banner:
            b = QtWidgets.QLabel(banner)
            b.setWordWrap(True)
            b.setStyleSheet(f"background: {WARN}; color: black; padding: 4px; font-weight: bold;")
            lay.addWidget(b)

        top = QtWidgets.QGroupBox("Dataset")
        t = QtWidgets.QGridLayout(top)
        # data location: where datasets live (remembered on this machine)
        self.data_dir = QtWidgets.QComboBox()
        self.data_dir.setToolTip("Data folder: datasets are folders inside it")
        self.data_dir.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.data_dir.setMinimumContentsLength(18)
        self.data_dir.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self.data_change = QtWidgets.QPushButton("Change…")
        self.data_free = QtWidgets.QLabel()
        self.data_free.setObjectName("chip")
        drow = QtWidgets.QHBoxLayout()
        drow.addWidget(QtWidgets.QLabel("Data folder"))
        drow.addWidget(self.data_dir, 1)
        drow.addWidget(self.data_change)
        drow.addWidget(self.data_free)
        t.addLayout(drow, 2, 0, 1, 3)
        # the calibration runs will use: id, age, last verification (calibration store)
        self.cal_info = QtWidgets.QLabel()
        self.cal_info.setWordWrap(True)
        self.cal_info.setTextFormat(QtCore.Qt.RichText)
        self.cal_info.setToolTip("The active calibration (scripts/calibrations.py list) and its last check (./calibrate.sh --verify)")
        crow = QtWidgets.QHBoxLayout()
        crow.addWidget(QtWidgets.QLabel("Calibration"))
        crow.addWidget(self.cal_info, 1)
        t.addLayout(crow, 3, 0, 1, 3)
        self.ds_combo = QtWidgets.QComboBox()
        self.ds_combo.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        self.ds_new = QtWidgets.QPushButton("New…")
        self.ds_archived = QtWidgets.QCheckBox("archived")
        self.ds_info = QtWidgets.QLabel()
        self.ds_info.setObjectName("chip")
        self.ds_info.setWordWrap(True)
        self.ds_info.setTextFormat(QtCore.Qt.RichText)
        t.addWidget(self.ds_combo, 0, 0)
        t.addWidget(self.ds_new, 0, 1)
        t.addWidget(self.ds_archived, 0, 2)
        t.addWidget(self.ds_info, 1, 0, 1, 3)
        lay.addWidget(top)

        self.fields = MetadataFields(self.vocab, arena_mm)
        lay.addWidget(self.fields)
        lay.addStretch(1)

        foot = QtWidgets.QGroupBox("Next run")
        f = QtWidgets.QGridLayout(foot)
        self.tag = QtWidgets.QLabel()
        self.tag.setObjectName("tag")
        self.tag.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        self.cell = QtWidgets.QLabel()
        self.cell.setObjectName("chip")
        self.cell.setWordWrap(True)
        self.problems = QtWidgets.QLabel()
        self.problems.setObjectName("problems")
        self.problems.setWordWrap(True)
        self.start = QtWidgets.QPushButton("Start run")
        self.start.setObjectName("primary")
        self.start.setMinimumHeight(44)
        f.addWidget(self.tag, 0, 0)
        self.simulate = QtWidgets.QPushButton("Simulate…")
        self.simulate.setToolTip("Preview this dataset's experiment with model flies, sped up (no hardware)")
        btns = QtWidgets.QVBoxLayout()
        btns.addWidget(self.start)
        btns.addWidget(self.simulate)
        f.addLayout(btns, 0, 1, 3, 1)
        f.addWidget(self.cell, 1, 0)
        f.addWidget(self.problems, 2, 0)
        f.setColumnStretch(0, 1)
        lay.addWidget(foot)

        self.ds_combo.currentIndexChanged.connect(lambda *_: self._dataset_changed())
        self.ds_archived.toggled.connect(lambda *_: self.reload(self.dataset_name()))
        self.ds_new.clicked.connect(self.new_dataset)
        self.fields.changed.connect(self.refresh)
        self.start.clicked.connect(self._start)
        self.simulate.clicked.connect(self._simulate)
        self.data_change.clicked.connect(self._choose_data_dir)
        self.data_dir.activated.connect(lambda i: self._set_data_dir(self.data_dir.itemData(i)))
        self.set_recent_dirs([])
        self.reload(dataset)

    # ------------------------------------------------------------------ calibration
    def update_calibration(self) -> Dict[str, Any]:
        """Show the calibration the next run will use and its last verification."""
        try:
            from ..calibration.store import calibration_status

            st = calibration_status(ref=self.calibration_ref)
        except Exception as e:  # noqa: BLE001 - informative only, never blocks the form
            st = {"level": "bad", "text": f"unavailable: {e}"}
        col = {"good": GOOD, "warn": WARN, "bad": BAD}.get(st.get("level"), DIM)
        self.cal_info.setText(f"<span style='color:{col}'>{st.get('text', '?')}</span>")
        self.calibration = st
        return st

    # ------------------------------------------------------------------ data folder
    def set_recent_dirs(self, recent: List[str]) -> None:
        """Fill the data-folder combo: the current folder first, then ``recent`` (8 at most),
        and show its free space (red below 20 GB, orange below 100 GB)."""
        cur = self.root.path
        items = [cur] + [d for d in recent if d != cur]
        self.data_dir.blockSignals(True)
        self.data_dir.clear()
        for d in items[:8]:
            self.data_dir.addItem(d, d)
        self.data_dir.setCurrentIndex(0)
        self.data_dir.blockSignals(False)
        self._show_free()

    def _show_free(self) -> None:
        import shutil

        try:
            free = shutil.disk_usage(self.root.path if os.path.isdir(self.root.path) else os.path.dirname(self.root.path)).free / 1e9
            col = BAD if free < 20 else WARN if free < 100 else DIM
            self.data_free.setText(f"<span style='color:{col}'>{free:.0f} GB free</span>")
        except OSError:
            self.data_free.setText(f"<span style='color:{BAD}'>not reachable</span>")

    def _choose_data_dir(self) -> None:
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Data folder (datasets live inside it)", self.root.path)
        if d:
            self._set_data_dir(d)

    def _set_data_dir(self, path: str) -> None:
        path = os.path.abspath(path)
        if path == self.root.path:
            return
        if not os.path.isdir(path) or not os.access(path, os.W_OK):
            QtWidgets.QMessageBox.warning(self, "Data folder", f"{path} is not a writable folder.")
            self.set_recent_dirs([self.data_dir.itemData(i) for i in range(self.data_dir.count())])
            return
        previous = [self.data_dir.itemData(i) for i in range(self.data_dir.count())]
        self.root = DataRoot(path)
        self.set_recent_dirs(previous)
        self.reload(None)
        self.root_changed.emit(path)

    def vocab(self, f: str) -> List[str]:
        """Known values of field ``f`` (most recent first): the data folder's runs, seeded with
        the lab vocabulary and schema default. ``assay_type`` also gets the experiments' assays."""
        seeds = (self.lab.get("vocab") or {}).get(f, []) + ([S.DEFAULTS[f]] if S.DEFAULTS.get(f) else [])
        if f == "assay_type":  # system-derived from the experiments: never a "new term"
            seeds = seeds + sorted({e["assay"] for e in self.experiments.values()})
        return self.root.vocabulary(f, seeds, self._all_runs)

    # ------------------------------------------------------------------ datasets
    def reload(self, select: Optional[str] = None) -> None:
        """Re-read datasets and runs from disk (after every run) and re-suggest."""
        self.update_calibration()  # may have been recalibrated / verified meanwhile
        self._all_runs = self.root.all_runs()
        self.fields.refresh_vocab()
        self._loading = True
        self.ds_combo.clear()
        self._datasets = {d.name: d for d in self.root.datasets(include_archived=self.ds_archived.isChecked())}
        if not self._datasets:
            self.ds_combo.addItem("No datasets yet: create one with New…", None)
        for name, d in self._datasets.items():
            self.ds_combo.addItem(f"{name}   —   {d.experiment}" + ("   [archived]" if d.archived else ""), name)
        if select in self._datasets:
            self.ds_combo.setCurrentIndex(self.ds_combo.findData(select))
        self._loading = False
        self._dataset_changed()

    def dataset_name(self) -> Optional[str]:
        """Name of the selected dataset (``None`` if there are none)."""
        return self.ds_combo.currentData()

    def dataset(self) -> Optional[Dataset]:
        """The selected ``Dataset``, or ``None``."""
        n = self.dataset_name()
        return self._datasets.get(n) if n else None

    def new_dataset(self) -> None:
        """"New…" button: :class:`NewDatasetDialog` (preselecting the current dataset's
        experiment); a created dataset is selected."""
        cur = self.dataset()
        d = NewDatasetDialog(self.root, list(self.experiments.values()), self.vocab, cur.experiment if cur else None, self)
        if d.exec_() and d.created is not None:
            self.reload(d.created.name)

    def _dataset_changed(self) -> None:
        if self._loading:
            return
        ds = self.dataset()
        self._ds_runs = ds.runs() if ds else []
        self.fields.set_cohorts(cohorts(self._ds_runs))
        exp = self.experiments.get(ds.experiment) if ds else None
        if ds is not None and exp is not None:
            pre = suggest_pre(self.root, ds, exp, self.rig_id, self.arena_mm, self.n_targets_for(exp["id"]), self.lab.get("defaults"))
            self.fields.apply(pre)
        self.fields.setEnabled(exp is not None)
        self.refresh()

    # ------------------------------------------------------------------ state
    def problems_list(self, pre: Dict[str, Any]) -> List[str]:
        """What blocks Start: no dataset, its experiment missing, ``schema.validate_pre``
        errors, or ``blocked`` (previous run still post-processing)."""
        ds = self.dataset()
        if ds is None:
            return ["choose or create a dataset"]
        if ds.experiment not in self.experiments:
            return [f"this dataset's experiment {ds.experiment!r} no longer exists in experiments/"]
        errs = [e for e in S.validate_pre(pre) if not e.startswith(("dataset", "experiment "))]
        if self.blocked:
            errs.append(self.blocked)
        return errs

    def refresh(self) -> None:
        """Update the dataset summary, the inline problems, the run tag and the group's
        included-run count; enable Start only with no problems."""
        ds = self.dataset()
        exp = self.experiments.get(ds.experiment) if ds else None
        if ds is None:
            self.ds_info.setText("")
        else:
            s = ds.summary(self._ds_runs)
            parts = [f"<b>{ds.experiment}</b>" + (f" · {exp['loop']} loop · {fmt_s(exp.get('duration_s'))}" if exp else f" <span style='color:{BAD}'>(missing)</span>")]
            parts.append(f"{s['runs']} runs: {s['included']} included, {s['rejected']} rejected"
                         + (f", <span style='color:{WARN}'>{s['awaiting_review']} awaiting review</span>" if s["awaiting_review"] else ""))
            parts.append(f"groups: {', '.join(ds.groups) or 'none yet'}")
            if ds.description:
                parts.append(ds.description)
            self.ds_info.setText("<br>".join(parts))
        pre = self.fields.collect() if exp else {}
        probs = self.problems_list(pre)
        self.problems.setText("  ·  ".join(probs))
        self.start.setEnabled(not probs)
        self.simulate.setEnabled(exp is not None)
        self.tag.setText(pre.get("run_tag", "") if not probs else "")
        if exp and ds and not probs:
            g = S.group_label(pre)
            c = ds.cell_counts(S.balance_cell(pre, exp["id"]), self._ds_runs)
            self.cell.setText(
                (f"<span style='color:{WARN}'>new group for this dataset: {g}</span> · " if g not in ds.groups else f"{g} × {pre['sex']}: ")
                + f"{c['included']} included runs" + (" · segment order counterbalanced" if exp.get("balanced") else "")
            )
        else:
            self.cell.setText("")

    def _simulate(self) -> None:
        ds = self.dataset()
        if ds is None or ds.experiment not in self.experiments:
            return
        pre = self.fields.collect()
        n = int(pre.get("n_targets") or (int(pre.get("num_males") or 0) + int(pre.get("num_females") or 0)) or self.n_targets_for(ds.experiment))
        hist = ds.order_history(S.balance_cell(pre, ds.experiment), self._ds_runs) if pre.get("sex") else []
        self.simulate_requested.emit({"experiment": ds.experiment, "n_flies": n, "metadata": pre, "order_history": hist})

    def _start(self) -> None:
        ds = self.dataset()
        pre = self.fields.collect()
        if self.problems_list(pre):
            return
        g = S.group_label(pre)
        if g not in ds.groups:
            r = GroupDialog.ask(self, ds, g, self.vocab("genotype"))
            if r == GroupDialog.SWITCH:
                self.ds_combo.setFocus()
                self.ds_combo.showPopup()
                return
            if r != GroupDialog.ADD:
                return
            ds.add_group(g)
        if pre["n_targets"] == 0 and QtWidgets.QMessageBox.question(self, "No flies", "Run with no flies (empty-arena control)?") != QtWidgets.QMessageBox.Yes:
            return
        if not confirm_terms(self, self.fields.new_terms(), self.vocab):
            return
        pre["dataset"] = ds.name
        pre["experiment"] = ds.experiment
        self.start_requested.emit(pre)


class ReviewPanel(QtWidgets.QWidget):
    """Post-run review. Emits ``saved(pre, post)`` or ``later()``."""

    saved = QtCore.Signal(dict, dict)
    later = QtCore.Signal()

    def __init__(self, root: DataRoot, arena_mm: float, lab: Optional[Dict[str, Any]] = None, parent=None):
        super().__init__(parent)
        self.root, self.lab = root, lab or {}
        self.meta: Dict[str, Any] = {}
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        out = QtWidgets.QGroupBox("Outcome")
        o = QtWidgets.QVBoxLayout(out)
        self.status = QtWidgets.QLabel()
        self.status.setObjectName("big")
        self.facts = QtWidgets.QLabel()
        self.facts.setWordWrap(True)
        self.facts.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        o.addWidget(self.status)
        o.addWidget(self.facts)
        lay.addWidget(out)
        self.fields = MetadataFields(self.vocab, arena_mm)
        lay.addWidget(self.fields)
        dec = QtWidgets.QGroupBox("Decision")
        d = QtWidgets.QGridLayout(dec)
        self.verified = QtWidgets.QCheckBox("Metadata above checked (corrected where needed)")
        self.decision = Segmented(["include", "reject"])
        self.category = QtWidgets.QComboBox()
        self.category.addItems(S.REJECTION_CATEGORIES)
        self.reason = QtWidgets.QLineEdit()
        self.reason.setPlaceholderText("reason (required to reject)")
        self.post_notes = QtWidgets.QLineEdit()
        self.post_notes.setPlaceholderText("post-run notes (optional)")
        self.reviewer = VocabCombo(self.vocab("experimenter"), "reviewed by")
        self.problems = QtWidgets.QLabel()
        self.problems.setObjectName("problems")
        self.problems.setWordWrap(True)
        self.save = QtWidgets.QPushButton("Save review")
        self.save.setObjectName("primary")
        self.later_btn = QtWidgets.QPushButton("Review later")
        d.addWidget(self.verified, 0, 0, 1, 3)
        d.addWidget(self.decision, 1, 0)
        d.addWidget(self.category, 1, 1)
        d.addWidget(self.reason, 1, 2)
        d.addWidget(self.post_notes, 2, 0, 1, 2)
        d.addWidget(self.reviewer, 2, 2)
        d.addWidget(self.problems, 3, 0, 1, 3)
        btns = QtWidgets.QHBoxLayout()
        btns.addStretch(1)
        btns.addWidget(self.later_btn)
        btns.addWidget(self.save)
        d.addLayout(btns, 4, 0, 1, 3)
        d.setColumnStretch(2, 1)
        lay.addWidget(dec)
        lay.addStretch(1)
        self.verified.toggled.connect(lambda *_: self.refresh())
        self.decision.changed.connect(lambda *_: self.refresh())
        self.reason.textChanged.connect(lambda *_: self.refresh())
        self.reviewer.editTextChanged.connect(lambda *_: self.refresh())
        self.fields.changed.connect(self.refresh)
        self.save.clicked.connect(self._save)
        self.later_btn.clicked.connect(self.later.emit)

    def vocab(self, f: str) -> List[str]:
        """Known values of field ``f`` in the data folder, seeded with the lab vocabulary."""
        return self.root.vocabulary(f, (self.lab.get("vocab") or {}).get(f, []))

    def load(self, meta: Dict[str, Any], facts: Optional[Dict[str, Any]] = None) -> None:
        """Show a run for review: status, reason, duration and ``facts`` (label: value), its
        ``pre`` in the fields, and a previous review if any. Otherwise the decision defaults to
        include for a completed run, else reject ("run did not complete")."""
        self.meta = meta
        run = meta.get("run") or {}
        st = run.get("status", "?")
        col = GOOD if st == "completed" else BAD if st == "failed" else WARN
        self.status.setText(f"<span style='color:{col}'>{st}</span>  <span style='font-size:11pt'>{meta['pre'].get('run_tag', '')}</span>")
        lines = []
        if run.get("reason"):
            lines.append(f"reason: {run['reason']}")
        if run.get("duration_s") is not None:
            lines.append(f"ran {fmt_s(run['duration_s'])}" + (f" of {fmt_s(run['schedule_s'])}" if run.get("schedule_s") else ""))
        for k, v in (facts or {}).items():
            lines.append(f"{k}: {v}")
        self.facts.setText(" · ".join(lines))
        self.fields.refresh_vocab()
        self.reviewer.set_vocab(self.vocab("experimenter"))
        self.fields.set_cohorts([], show=False)
        self.fields.apply(meta["pre"])
        prev = meta.get("post") or {}
        self.verified.setChecked(bool(prev.get("verified")))
        if prev.get("decision"):
            self.decision.set_value(prev["decision"])
            self.category.setCurrentText(prev.get("rejection_category") or S.REJECTION_CATEGORIES[0])
            self.reason.setText(prev.get("rejection_reason", ""))
            self.post_notes.setText(prev.get("notes", ""))
        elif st == "completed":
            self.decision.set_value("include")
            self.reason.setText("")
        else:
            self.decision.set_value("reject")
            self.category.setCurrentText("run did not complete")
            self.reason.setText(f"run {st}" + (f" ({run['reason']})" if run.get("reason") else ""))
        self.reviewer.set_value(prev.get("reviewed_by") if prev.get("reviewed_by") not in (None, "", "auto") else meta["pre"].get("experimenter", ""))
        self.refresh()

    def collect(self) -> tuple:
        """``(pre, post)``: the corrected metadata (run tag kept) and the review. ``post``
        records each changed field as ``corrections[field] = [old, new]``, merged with those of
        an earlier review."""
        pre = self.fields.collect()
        pre["run_tag"] = self.meta["pre"].get("run_tag", pre.get("run_tag"))
        old = self.meta["pre"]
        corrections = {k: [old.get(k), v] for k, v in pre.items() if k in old and old.get(k) != v and k not in ("time", "run_tag")}
        rej = self.decision.value() == "reject"
        post = {
            "verified": self.verified.isChecked(),
            "decision": "reject" if rej else "include",
            "rejection_category": self.category.currentText() if rej else "",
            "rejection_reason": self.reason.text().strip() if rej else "",
            "notes": self.post_notes.text().strip(),
            "reviewed_by": self.reviewer.value(),
            "reviewed_at": _dt.datetime.now().isoformat(timespec="seconds"),
            "corrections": {**((self.meta.get("post") or {}).get("corrections") or {}), **corrections},
        }
        return pre, post

    def problems_list(self) -> List[str]:
        """What blocks Save: ``validate_pre`` errors, a changed group (genotype / manipulation
        are locked), "metadata checked" not ticked, a rejection without a reason, no reviewer."""
        if not self.meta:
            return ["no run"]
        pre, post = self.collect()
        errs = [e for e in S.validate_pre(pre) if not e.startswith(("dataset", "experiment "))]
        if S.group_label(pre) != S.group_label(self.meta["pre"]):
            errs.append("genotype / manipulation cannot change in review (the run is filed under its group): reject the run instead")
        if not post["verified"]:
            errs.append("tick 'metadata checked'")
        if post["decision"] == "reject" and not post["rejection_reason"]:
            errs.append("give a reason for rejecting")
        if not post["reviewed_by"]:
            errs.append("reviewed by?")
        return errs

    def refresh(self) -> None:
        """Enable category and reason only for reject; list the problems and enable Save only
        with none."""
        rej = self.decision.value() == "reject"
        self.category.setEnabled(rej)
        self.reason.setEnabled(rej)
        p = self.problems_list()
        self.problems.setText("  ·  ".join(p))
        self.save.setEnabled(not p)

    def _save(self) -> None:
        if self.problems_list():
            return
        if not confirm_terms(self, self.fields.new_terms(), self.vocab):
            return
        self.saved.emit(*self.collect())


def apply_review(session_dir: str, pre: Dict[str, Any], post: Dict[str, Any]) -> Dict[str, Any]:
    """Write a review into the session's metadata.json (and return the new metadata)."""
    meta = load_meta(session_dir)
    meta["pre"] = pre
    meta["post"] = post
    save_meta(session_dir, meta)
    return meta


def review_runs(root: DataRoot, metas: List[Dict[str, Any]], arena_mm: float, lab=None) -> int:
    """Standalone review (``scripts/datasets.py review``): one dialog per run."""
    n = 0
    for m in metas:
        dlg = QtWidgets.QDialog()
        dlg.setWindowTitle(f"Review {m['pre'].get('run_tag', '')}")
        lay = QtWidgets.QVBoxLayout(dlg)
        panel = ReviewPanel(root, arena_mm, lab)
        panel.load(m)
        lay.addWidget(panel)
        panel.saved.connect(lambda pre, post, m=m, dlg=dlg: (apply_review(m["_session_dir"], pre, post), dlg.accept()))
        panel.later.connect(dlg.reject)
        dlg.resize(760, 820)
        if dlg.exec_():
            n += 1
    return n
