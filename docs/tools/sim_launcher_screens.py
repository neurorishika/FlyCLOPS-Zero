"""Screenshots of the simulator launcher for docs/user-guide/simulator.md (no hardware).

    QT_QPA_PLATFORM=offscreen python docs/tools/sim_launcher_screens.py

Writes docs/assets/screenshots/sim/launcher.png (strip/gradient_motion selected, quick check
finished) and launcher_annotated.png (the same with numbered callouts), plus
docs/assets/screenshots/shortcuts_icons.png (the four desktop-shortcut icons).
"""

import os
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
os.chdir(ROOT)

from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from PySide2 import QtCore  # noqa: E402

from flyclopszero.sim.launcher import SimLauncher  # noqa: E402
from flyclopszero.utils import theme  # noqa: E402

OUT = os.path.join(ROOT, "docs", "assets", "screenshots")


def font(size):
    try:
        return ImageFont.truetype("DejaVuSans-Bold.ttf", size)
    except OSError:
        return ImageFont.load_default()


def callouts(src, dst, marks):
    """Numbered orange circles at widget positions ``marks`` [(n, x, y)]."""
    im = Image.open(src).convert("RGB")
    d = ImageDraw.Draw(im)
    f = font(20)
    for n, x, y in marks:
        r = 16
        d.ellipse((x - r - 2, y - r - 2, x + r + 2, y + r + 2), fill=(0, 0, 0))
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 152, 0))
        d.text((x, y), str(n), font=f, fill=(0, 0, 0), anchor="mm")
    im.save(dst)


def main():
    app = theme.app()
    w = SimLauncher(ROOT, data_dir=None, select="strip/gradient_motion")
    w.resize(1100, 820)
    w.show()
    app.processEvents()
    w.quick_check()
    t_end = time.monotonic() + 120
    while w._check is not None and time.monotonic() < t_end:
        app.processEvents(QtCore.QEventLoop.AllEvents, 50)
        time.sleep(0.02)
    app.processEvents()
    plain = os.path.join(OUT, "sim", "launcher.png")
    w.grab().save(plain)

    def at(widget, fx=0.5, fy=0.5, dx=0, dy=0):
        p = widget.mapTo(w, QtCore.QPoint(int(widget.width() * fx), int(widget.height() * fy)))
        return p.x() + dx, p.y() + dy

    marks = [(1, *at(w.filter, 0.93, 0.5)), (2, *at(w.tree, 0.85, 0.3)), (3, *at(w.dataset, 0.75, 0.5)),
             (4, *at(w.details, 0.9, 0.12)), (5, *at(w.n_flies, 0.8, 0.5)), (6, *at(w.overrides, 0.85, 0.5)),
             (7, *at(w.open_btn, 0.07, 0.5)), (8, *at(w.check_btn, 1.0, 0.5, 20)), (9, *at(w.result, 0.9, 0.2))]
    callouts(plain, os.path.join(OUT, "sim", "launcher_annotated.png"), marks)
    w.close()

    icons = ["experiments", "calibration", "verify", "simulator"]
    labels = ["FlyCLOPS\nExperiments", "FlyCLOPS\nCalibration", "FlyCLOPS\nVerify", "FlyCLOPS\nSimulator"]
    row = Image.new("RGB", (4 * 200, 250), (48, 52, 56))
    d = ImageDraw.Draw(row)
    for i, (n, lab) in enumerate(zip(icons, labels)):
        ic = Image.open(os.path.join(ROOT, "assets", "icons", f"{n}.png")).convert("RGBA").resize((128, 128), Image.LANCZOS)
        row.paste(ic, (i * 200 + 36, 18), ic)
        d.multiline_text((i * 200 + 100, 160), lab, font=font(18), fill=(235, 235, 235), anchor="ma", align="center")
    row.save(os.path.join(OUT, "shortcuts_icons.png"))
    print("wrote launcher.png, launcher_annotated.png, shortcuts_icons.png")


if __name__ == "__main__":
    main()
