"""Shared dark theme for the operator GUIs (run console, calibration wizard, simulator).

``app()`` returns the QApplication, creating it with the Fusion style, the dark palette and
the common style sheet and the FlyCLOPS window icon if none exists yet. Widgets opt into the accented looks through
object names: ``primary`` (green action button), ``danger`` (red), ``seg`` (segmented
toggle), ``chip`` (dim secondary text), ``tag`` (monospace), ``problems`` (red), ``big``.
"""

from __future__ import annotations

import os
from typing import List, Optional

from PySide2 import QtGui, QtWidgets

# the FlyCLOPS lens mark (docs/assets/brand/), the window and taskbar icon of every GUI
ICON = os.path.join(os.path.dirname(__file__), "..", "..", "..", "docs", "assets", "brand", "flyclops_mark.png")

GOOD, BAD, WARN, DIM, ACCENT = "#4caf50", "#ef5350", "#ffa726", "#9e9e9e", "#42a5f5"

STYLE = f"""
QWidget {{ font-size: 10pt; }}
QGroupBox {{ border: 1px solid #3a3f44; border-radius: 6px; margin-top: 14px; padding: 6px 8px 8px 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 8px; padding: 0 4px; color: {DIM}; font-weight: bold; }}
QPushButton {{ padding: 4px 10px; border-radius: 4px; background: #2f3337; border: 1px solid #454a50; }}
QPushButton:hover {{ background: #383d42; border-color: #5a6067; }}
QPushButton:pressed, QPushButton:checked {{ background: #24272a; }}
QPushButton:disabled {{ color: #777; border-color: #33373b; }}
QPushButton#seg {{ border: 1px solid #555; padding: 4px 14px; border-radius: 0px; background: #2b2f33; }}
QPushButton#seg:checked {{ background: {ACCENT}; color: black; border-color: {ACCENT}; }}
QPushButton#primary {{ background: {GOOD}; color: black; font-size: 12pt; font-weight: bold; padding: 8px 24px; }}
QPushButton#primary:disabled {{ background: #3a3f44; color: #777; }}
QPushButton#danger {{ background: {BAD}; color: black; font-size: 12pt; font-weight: bold; padding: 8px 24px; }}
QPushButton#danger:disabled {{ background: #3a3f44; color: #777; }}
QLabel#chip {{ color: {DIM}; }}
QLabel#tag {{ font-family: monospace; font-size: 11pt; }}
QLabel#problems {{ color: {BAD}; }}
QLabel#big {{ font-size: 22pt; font-weight: bold; }}
QListWidget#steps {{ border: 1px solid #3a3f44; border-radius: 6px; padding: 4px; }}
QListWidget#steps::item {{ padding: 5px 4px; border-radius: 4px; }}
QListWidget#steps::item:selected {{ background: {ACCENT}; color: black; }}
"""


def app(argv: Optional[List[str]] = None) -> QtWidgets.QApplication:
    """The running QApplication; if none exists, create it from ``argv`` with the Fusion
    style, the dark palette and ``STYLE``. An existing application is returned unchanged."""
    a = QtWidgets.QApplication.instance()
    if a is None:
        a = QtWidgets.QApplication(list(argv) if argv is not None else [])
        a.setStyle("Fusion")
        pal = QtGui.QPalette()
        for role, col in ((QtGui.QPalette.Window, "#202326"), (QtGui.QPalette.WindowText, "#e8e8e8"), (QtGui.QPalette.Base, "#2b2f33"),
                          (QtGui.QPalette.AlternateBase, "#25282b"), (QtGui.QPalette.Text, "#e8e8e8"), (QtGui.QPalette.Button, "#2f3337"),
                          (QtGui.QPalette.ButtonText, "#e8e8e8"), (QtGui.QPalette.Highlight, ACCENT), (QtGui.QPalette.HighlightedText, "#000000"),
                          (QtGui.QPalette.ToolTipBase, "#2b2f33"), (QtGui.QPalette.ToolTipText, "#e8e8e8"), (QtGui.QPalette.PlaceholderText, "#7a7a7a")):
            pal.setColor(role, QtGui.QColor(col))
        pal.setColor(QtGui.QPalette.Disabled, QtGui.QPalette.Text, QtGui.QColor("#777"))
        pal.setColor(QtGui.QPalette.Disabled, QtGui.QPalette.ButtonText, QtGui.QColor("#777"))
        a.setPalette(pal)
        a.setStyleSheet(STYLE)
        if os.path.exists(ICON):
            a.setWindowIcon(QtGui.QIcon(ICON))
    return a
