"""Trail geometry figure for docs/experiments/trail.md, computed from the experiment code.

    python docs/tools/trail_geometry_figure.py

Writes docs/assets/diagrams/trail-geometry.svg. The stimulus (blue arena, magenta ring, the
lasso) is the scene ``TrailTask`` draws, rasterised by ``stimulus.raster.rasterize`` (as in the
simulator); the lasso is ``make_lasso`` for a fly that passes every gate (default
``LassoParams``: speed >= 150 legacy px/s = 12.0 mm/s, |angular velocity| <= pi/4 rad/s,
farther than width/2 + 5 mm from the ring, moving towards it). Dashed circles, labels and the
fly are annotations. Arena mm frame: x right, y down, as on the camera image.
"""

import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Circle, Ellipse, FancyArrowPatch  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, ROOT)
from experiments.trail.task import LassoParams, make_lasso  # noqa: E402
from flyclopszero.experiments.base import Fly  # noqa: E402
from flyclopszero.stimulus.raster import rasterize  # noqa: E402
from flyclopszero.stimulus.scene import Scene  # noqa: E402

OUT = os.path.join(ROOT, "docs", "assets", "diagrams", "trail-geometry.svg")
R_ARENA, RING_R, RING_W = 75.0, 50.0, 5.0  # closed_loop_trail/blueback defaults
BLUE, MAGENTA = (0.0, 0.0, 1.0), (1.0, 0.0, 1.0)
MARGIN = 2.0


def main():
    p = LassoParams()
    bound = RING_W / 2 + p.task_boundary_mm
    # a fly outside the ring, inside the arena, walking inward and a little sideways
    th, r = np.deg2rad(45.0), 70.0
    fly = Fly(id=1, x=r * np.cos(th), y=r * np.sin(th), speed=15.0, direction=th + np.pi - 0.4,
              angular_velocity_smooth=0.0)
    path = make_lasso(fly, RING_R, RING_W, p)
    assert path is not None, "the example fly must pass the lasso gates"
    assert np.hypot(fly.x, fly.y) < R_ARENA - 3
    end_r = float(np.hypot(*path[-1]))
    assert abs(end_r - RING_R) < 0.1, end_r  # the lasso ends on the ring centre-line

    scene = Scene()
    scene.disk((0.0, 0.0), R_ARENA, BLUE)
    scene.ring((0.0, 0.0), RING_R, RING_W, MAGENTA)
    scene.polyline(path, RING_W, MAGENTA)
    img = rasterize(scene.vertices(), size=1400, radius_mm=R_ARENA, margin_mm=MARGIN, outside=(255, 255, 255))
    E = R_ARENA + MARGIN

    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 15, "svg.fonttype": "none"})
    fig, ax = plt.subplots(figsize=(12.5, 7.2))
    ax.imshow(img, extent=[-E, E, E, -E], interpolation="lanczos")  # y down, as the camera sees it
    ax.set_xlim(-E - 1, 175)
    ax.set_ylim(E + 1, -E - 1)
    ax.set_aspect("equal")
    ax.axis("off")

    for rr in (RING_R - bound, RING_R + bound):
        ax.add_patch(Circle((0, 0), rr, fill=False, ls=(0, (4, 3)), lw=1.6, ec="#ffd54f"))
    # the lasso's centre-line: drawn in the ring colour it merges into the ring, so show where it runs
    ax.plot(path[:, 0], path[:, 1], color="white", lw=1.3, ls=(0, (1.5, 2.5)), zorder=4)
    # radius to the ring centre-line
    a = np.deg2rad(200)
    ax.plot([0, RING_R * np.cos(a)], [0, RING_R * np.sin(a)], color="white", lw=1.6)
    ax.plot([0], [0], "o", color="white", ms=5)
    ax.text(RING_R * np.cos(a) * 0.5, RING_R * np.sin(a) * 0.5 + 3.0, "r = 50 mm", color="white", ha="center",
            va="top", rotation=-(np.rad2deg(a) - 180), rotation_mode="anchor")
    # the fly: body along its direction of motion, arrow = where it is walking
    # (drawn about 2x life size so it is visible; a fly is ~2.5 mm long)
    d = np.array([np.cos(fly.direction), np.sin(fly.direction)])
    n = np.array([-d[1], d[0]])
    tail = np.array([fly.x, fly.y]) + 3.5 * d - 4.5 * n
    ax.add_patch(FancyArrowPatch(tuple(tail), tuple(tail + 11 * d), arrowstyle="-|>", mutation_scale=22,
                                 color="white", lw=2.6, zorder=6))
    ax.add_patch(Ellipse((fly.x, fly.y), 4.6, 2.0, angle=np.rad2deg(fly.direction), fc="#111", ec="white", lw=1.4, zorder=5))

    def label(xy, txt, ty):
        ax.annotate(txt, xy=xy, xytext=(88, ty), va="center", ha="left", fontsize=15,
                    arrowprops=dict(arrowstyle="-", color="#555", lw=1.2, shrinkA=4, shrinkB=2))

    ring_pt = (RING_R * np.cos(np.deg2rad(-50)), RING_R * np.sin(np.deg2rad(-50)))
    bnd_pt = ((RING_R + bound) * np.cos(np.deg2rad(-28)), (RING_R + bound) * np.sin(np.deg2rad(-28)))
    mid = path[2]  # near the fly, before the lasso merges into the ring
    edge_pt = (R_ARENA * np.cos(np.deg2rad(75)), R_ARENA * np.sin(np.deg2rad(75)))
    label(ring_pt, "ring (the trail): radius r, width w = 5 mm", -64)
    label(bnd_pt, f"task boundary (dashed): w/2 + {p.task_boundary_mm:g} mm\n"
                  f"either side of the ring ({RING_R - bound:g} and {RING_R + bound:g} mm)", -38)
    label(tuple(mid), "lasso: guide path from the fly onto the ring,\nsame colour and width as the ring (dotted:\n"
                      "its centre-line, which merges into the ring)", 4)
    label((fly.x + 1.5, fly.y), f"fly (arrow: direction of motion), outside the\nboundary, walking towards the ring "
                                f"at ≥ {p.min_speed_mm_s:.0f} mm/s,\nturning ≤ π/4 rad/s", 40)
    label(edge_pt, f"arena edge, R = {R_ARENA:g} mm", 66)

    fig.savefig(OUT.replace(".svg", ".png") if os.environ.get("PREVIEW") else OUT, bbox_inches="tight", pad_inches=0.15, facecolor="white")
    print("wrote", os.path.relpath(OUT, ROOT), f"(lasso: {len(path)} points, ends at r = {end_r:.2f} mm)")


if __name__ == "__main__":
    main()
