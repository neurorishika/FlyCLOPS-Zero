"""Fabrication files and drawings for the V2 arena, generated from the Onshape CAD (version "V2-SimpleArenaPlate").

Usage (repo root):
    bash -ic 'source ~/.bashrc >/dev/null 2>&1; ~/mambaforge/envs/flyclops-zero/bin/python docs/tools/fabrication_files.py'

Writes to docs/assets/hardware/fabrication/:
    led_base_lasercut.ai / .pdf / .svg / .dxf   LED Base (5 mm acrylic) laser-cut outline. RGB document,
                                                cut lines 100 % red (255, 0, 0), hairline 0.025 mm (0.001"),
                                                1:1 in millimetres, no text or fill (everything in the file is cut).
    arena_plate_v2_drawing.svg / .pdf          Arena Plate (machined Delrin) drawing: top view, section A-A,
                                                rim detail; dimensions in mm.
    arena_v2_section.svg                        Side section through the whole V2 arena stack (LED Base, IR strip
                                                gap, Body, plate, glass), to scale.

The .ai file is a PDF-based Illustrator file (Illustrator's own format is PDF-compatible; this one carries no
Illustrator private data): it opens in Illustrator as an RGB document with the outline as editable paths.

How the geometry is obtained (read-only, GET requests only):
* The parts are downloaded as STL meshes from the named version (chord tolerance 0.02 mm) and sliced with a plane.
* The LED Base outline is written as exact lines, arcs and circles from the dimensions below, and every vertex of the
  CAD mesh section is checked to lie within 0.05 mm of that outline (the script stops if it does not).
* The plate section in the drawings is the mesh section itself (the dish is a spline surface, not arcs).
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import onshape_export as osx  # noqa: E402

VERSION = "V2-SimpleArenaPlate"
ARENA_PARTS = "b6551c951d725b57cc7e6cbc"  # part studio "Arena Parts"
PART_IDS = {"plate": "J1D", "glass": "J9D", "body": "JHD", "led_base": "JWD", "cutout": "JyD",
            "support": "JdD", "cap": "JrD"}
OUT = os.path.join("docs", "assets", "hardware", "fabrication")

# LED Base (CAD "LED Base", acrylic 5 mm), part-studio frame, mm. Verified against the mesh in check_led_base().
LB_LUG_C = (114.3, 88.9)  # corner lug centres (+-x, +-y): a 228.6 x 177.8 mm (9" x 7") pattern
LB_LUG_R = 7.5  # corner lug radius (Ø 15)
# Rectangle half-height 93.9 (187.8); the side edges sit where the lugs cut them 5 mm from the lug centre line,
# x = 114.3 - sqrt(7.5^2 - 5^2) = 108.710 (217.42 wide). Overall with the lugs: 243.6 x 192.8.
LB_RECT = (LB_LUG_C[0] - math.sqrt(LB_LUG_R ** 2 - 5.0 ** 2), 93.9)
LB_HOLE_R = 2.083  # screw hole radius (Ø 4.166 mm = 0.164", the #8 screw size)
LB_THICK = 5.0

RED = (255, 0, 0)
HAIRLINE_MM = 0.025


# ----------------------------------------------------------------------------------------------- mesh helpers
def load_stl(data):
    """Triangles (n, 3, 3) from binary STL bytes."""
    n = int(np.frombuffer(data, dtype="<u4", count=1, offset=80)[0])
    dt = np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    return np.frombuffer(data, dtype=dt, count=n, offset=84)["v"].astype(float)


def slice_mesh(tri, axis, c, eps=1e-6):
    """Closed loops (arrays of 3-D points) where the plane coord[axis] = c cuts the mesh."""
    s = tri[:, :, axis] - c
    s[np.abs(s) < eps] = eps
    segs = []
    for t, sd in zip(tri, s):
        pos = sd > 0
        if pos.all() or (~pos).all():
            continue
        pts = [t[i] + sd[i] / (sd[i] - sd[(i + 1) % 3]) * (t[(i + 1) % 3] - t[i])
               for i in range(3) if pos[i] != pos[(i + 1) % 3]]
        if len(pts) == 2:
            segs.append(pts)
    key = lambda p: tuple(np.round(p, 4))  # noqa: E731
    adj = {}
    for k, (a, b) in enumerate(segs):
        adj.setdefault(key(a), []).append((k, 0))
        adj.setdefault(key(b), []).append((k, 1))
    used = np.zeros(len(segs), bool)
    loops = []
    for k0 in range(len(segs)):
        if used[k0]:
            continue
        used[k0] = True
        loop, cur = [segs[k0][0], segs[k0][1]], segs[k0][1]
        while True:
            nxt = next(((k, e) for k, e in adj.get(key(cur), []) if not used[k]), None)
            if nxt is None:
                break
            k, e = nxt
            used[k] = True
            cur = segs[k][1 - e]
            loop.append(cur)
        if len(loop) > 3:
            loops.append(np.array(loop))
    return loops


def fetch_parts(cache):
    """Download the arena parts of the named version as STL (cached in ``cache``)."""
    os.makedirs(cache, exist_ok=True)
    vid = None
    meshes = {}
    for name, pid in PART_IDS.items():
        fn = os.path.join(cache, f"{name}.stl")
        if not os.path.exists(fn):
            vid = vid or osx.version_id(VERSION)
            data = osx.get_raw(f"/partstudios/d/{osx.DID}/v/{vid}/e/{ARENA_PARTS}/stl?partIds={pid}&mode=binary"
                               "&units=millimeter&angleTolerance=0.02&chordTolerance=0.02&includeHidden=true")
            with open(fn, "wb") as f:
                f.write(data)
        with open(fn, "rb") as f:
            meshes[name] = load_stl(f.read())
    return meshes


# ------------------------------------------------------------------------------------------------- LED Base
def led_base_outline():
    """The outer outline as a CCW list of ('line', p0, p1) / ('arc', centre, r, a0, a1 [deg, CCW]) segments,
    plus the four holes as (centre, r)."""
    a, b = LB_RECT
    cx, cy = LB_LUG_C
    r = LB_LUG_R
    dx_top = math.sqrt(r * r - (b - cy) ** 2)  # lug meets the top edge at x = cx - dx_top
    dy_side = math.sqrt(r * r - (a - cx) ** 2)  # lug meets the side edge at y = cy - dy_side
    segs = []
    # walk CCW: right edge up, (+,+) lug, top edge left, (-,+) lug, left edge down, (-,-) lug, bottom edge, (+,-) lug
    corners = [(1, 1), (-1, 1), (-1, -1), (1, -1)]
    for i, (sx, sy) in enumerate(corners):
        c = (sx * cx, sy * cy)
        if sx * sy > 0:  # entering from a side edge, leaving along a top/bottom edge
            p_in = (sx * a, sy * (cy - dy_side))
            p_out = (sx * (cx - dx_top), sy * b)
        else:  # entering from a top/bottom edge, leaving along a side edge
            p_in = (sx * (cx - dx_top), sy * b)
            p_out = (sx * a, sy * (cy - dy_side))
        a0 = math.degrees(math.atan2(p_in[1] - c[1], p_in[0] - c[0]))
        a1 = math.degrees(math.atan2(p_out[1] - c[1], p_out[0] - c[0]))
        while a1 <= a0:
            a1 += 360.0
        segs.append(("arc", c, r, a0, a1, p_in, p_out))
        nsx, nsy = corners[(i + 1) % 4]
        nc = (nsx * cx, nsy * cy)
        if nsx * nsy > 0:
            n_in = (nsx * a, nsy * (cy - dy_side))
        else:
            n_in = (nsx * (cx - dx_top), nsy * b)
        segs.append(("line", p_out, n_in))
        del nc
    holes = [((sx * cx, sy * cy), LB_HOLE_R) for sx, sy in corners]
    return segs, holes


def _dist_to_outline(p, segs, holes):
    d = []
    for s in segs:
        if s[0] == "line":
            p0, p1 = np.array(s[1]), np.array(s[2])
            t = np.clip(np.dot(p - p0, p1 - p0) / np.dot(p1 - p0, p1 - p0), 0, 1)
            d.append(np.linalg.norm(p - (p0 + t * (p1 - p0))))
        else:
            c, r, a0, a1 = np.array(s[1]), s[2], s[3], s[4]
            ang = math.degrees(math.atan2(p[1] - c[1], p[0] - c[0]))
            while ang < a0:
                ang += 360
            if ang <= a1:
                d.append(abs(np.linalg.norm(p - c) - r))
            else:
                d.append(min(np.linalg.norm(p - np.array(s[5])), np.linalg.norm(p - np.array(s[6]))))
    for c, r in holes:
        d.append(abs(np.linalg.norm(p - np.array(c)) - r))
    return min(d)


def check_led_base(mesh):
    """Every vertex of the mid-thickness CAD section lies within 0.05 mm of the analytic outline."""
    z = (mesh[:, :, 2].min() + mesh[:, :, 2].max()) / 2
    thick = mesh[:, :, 2].max() - mesh[:, :, 2].min()
    segs, holes = led_base_outline()
    worst = max(_dist_to_outline(p[:2], segs, holes) for loop in slice_mesh(mesh, 2, z) for p in loop)
    if worst > 0.05 or abs(thick - LB_THICK) > 0.01:
        raise SystemExit(f"LED Base outline does not match the CAD (worst {worst:.3f} mm, thickness {thick:.2f})")
    print(f"  LED Base outline matches the CAD section (worst deviation {worst:.4f} mm), thickness {thick:.2f} mm")


def write_led_base(out):
    segs, holes = led_base_outline()
    margin = 5.0
    a, b = LB_LUG_C[0] + LB_LUG_R, LB_LUG_C[1] + LB_LUG_R  # extent: lugs stick out past the rectangle
    W, H = 2 * a + 2 * margin, 2 * b + 2 * margin
    X = lambda x: x + a + margin  # noqa: E731  (part frame -> page, y down for SVG)
    Y = lambda y: b + margin - y  # noqa: E731

    # SVG (mm units; y flipped so the drawing is seen from above)
    d = [f"M {X(segs[0][5][0]):.4f} {Y(segs[0][5][1]):.4f}"]
    for s in segs:
        if s[0] == "arc":
            sweep = s[4] - s[3]
            # y flipped -> CCW in part frame is clockwise on the page: sweep-flag 0
            d.append(f"A {s[2]} {s[2]} 0 {1 if sweep > 180 else 0} 0 {X(s[6][0]):.4f} {Y(s[6][1]):.4f}")
        else:
            d.append(f"L {X(s[2][0]):.4f} {Y(s[2][1]):.4f}")
    d.append("Z")
    rgb = "rgb(%d,%d,%d)" % RED
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.3f}mm" height="{H:.3f}mm" '
           f'viewBox="0 0 {W:.3f} {H:.3f}">',
           f'<title>FlyCLOPS V2 LED Base, 5 mm acrylic, laser cut (all red lines cut)</title>',
           f'<g fill="none" stroke="{rgb}" stroke-width="{HAIRLINE_MM}">',
           f'<path id="outline" d="{" ".join(d)}"/>']
    for (cx, cy), r in holes:
        svg.append(f'<circle cx="{X(cx):.4f}" cy="{Y(cy):.4f}" r="{r}"/>')
    svg += ["</g>", "</svg>", ""]
    with open(os.path.join(out, "led_base_lasercut.svg"), "w") as f:
        f.write("\n".join(svg))

    # PDF (and the PDF-based .ai): matplotlib vector output, page = part + margin, 1:1, DeviceRGB colour
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Arc, Circle
    plt.rcParams["pdf.fonttype"] = 42
    fig = plt.figure(figsize=(W / 25.4, H / 25.4))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(-a - margin, a + margin)
    ax.set_ylim(-b - margin, b + margin)
    ax.set_axis_off()
    lw = HAIRLINE_MM / 25.4 * 72  # points
    col = tuple(c / 255 for c in RED)
    # one closed path for the outline (lines + Bezier arcs), so cutting software sees a single closed shape
    from matplotlib.path import Path
    from matplotlib.patches import PathPatch
    verts, codes = [tuple(segs[0][5])], [Path.MOVETO]
    for s in segs:
        if s[0] == "line":
            verts.append(tuple(s[2]))
            codes.append(Path.LINETO)
        else:
            arc = Path.arc(s[3], s[4])
            pts = arc.vertices * s[2] + np.asarray(s[1])
            verts += [tuple(p) for p in pts[1:]]
            codes += list(arc.codes[1:])
    verts.append(verts[0])
    codes.append(Path.CLOSEPOLY)
    ax.add_patch(PathPatch(Path(verts, codes), fill=False, edgecolor=col, lw=lw, joinstyle="miter"))
    del Arc
    for c, r in holes:
        ax.add_patch(Circle(c, r, fill=False, color=col, lw=lw))
    for ext in ("pdf", "ai"):
        fig.savefig(os.path.join(out, f"led_base_lasercut.{ext}"), format="pdf",
                    metadata={"Title": "FlyCLOPS V2 LED Base - 5 mm acrylic laser cut (red = cut)",
                              "Creator": "docs/tools/fabrication_files.py"})
    plt.close(fig)

    # DXF (R12, mm, colour 1 = red): LINE, ARC, CIRCLE entities
    ents = []
    for s in segs:
        if s[0] == "line":
            ents += ["0", "LINE", "8", "CUT", "62", "1", "10", f"{s[1][0]:.4f}", "20", f"{s[1][1]:.4f}", "30", "0",
                     "11", f"{s[2][0]:.4f}", "21", f"{s[2][1]:.4f}", "31", "0"]
        else:
            ents += ["0", "ARC", "8", "CUT", "62", "1", "10", f"{s[1][0]:.4f}", "20", f"{s[1][1]:.4f}", "30", "0",
                     "40", f"{s[2]:.4f}", "50", f"{s[3] % 360:.4f}", "51", f"{s[4] % 360:.4f}"]
    for c, r in holes:
        ents += ["0", "CIRCLE", "8", "CUT", "62", "1", "10", f"{c[0]:.4f}", "20", f"{c[1]:.4f}", "30", "0",
                 "40", f"{r:.4f}"]
    dxf = ["0", "SECTION", "2", "HEADER", "9", "$ACADVER", "1", "AC1009", "9", "$INSUNITS", "70", "4", "0", "ENDSEC",
           "0", "SECTION", "2", "TABLES", "0", "TABLE", "2", "LAYER", "70", "1",
           "0", "LAYER", "2", "CUT", "70", "0", "62", "1", "6", "CONTINUOUS", "0", "ENDTAB", "0", "ENDSEC",
           "0", "SECTION", "2", "ENTITIES"] + ents + ["0", "ENDSEC", "0", "EOF", ""]
    with open(os.path.join(out, "led_base_lasercut.dxf"), "w") as f:
        f.write("\n".join(dxf))
    print(f"  led_base_lasercut.ai/.pdf/.svg/.dxf  ({W:.1f} x {H:.1f} mm page, part {2*a:.1f} x {2*b:.1f} mm)")


# ---------------------------------------------------------------------------------------------- SVG drawing
class Svg:
    """Minimal technical-drawing helper: mm in, px out (scale s px/mm), y up in drawing coordinates."""

    def __init__(self, w, h):
        self.w, self.h, self.el = w, h, []

    def add(self, s):
        self.el.append(s)

    def poly(self, pts, cls="obj", close=True):
        p = " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)
        self.add(f'<{"polygon" if close else "polyline"} class="{cls}" points="{p}"/>')

    def line(self, x0, y0, x1, y1, cls="obj"):
        self.add(f'<line class="{cls}" x1="{x0:.2f}" y1="{y0:.2f}" x2="{x1:.2f}" y2="{y1:.2f}"/>')

    def text(self, x, y, s, cls="t", anchor="middle", rot=0):
        tr = f' transform="rotate({rot} {x:.2f} {y:.2f})"' if rot else ""
        self.add(f'<text class="{cls}" x="{x:.2f}" y="{y:.2f}" text-anchor="{anchor}"{tr}>{s}</text>')

    def dim_h(self, x0, x1, y, yref0, yref1, label, above=True):
        """Horizontal dimension at page y between x0 and x1; extension lines from yref0/yref1."""
        for x, yr in ((x0, yref0), (x1, yref1)):
            self.line(x, yr, x, y + (-4 if above else 4), "ext")
        self.add(f'<line class="dim" x1="{x0:.2f}" y1="{y:.2f}" x2="{x1:.2f}" y2="{y:.2f}" '
                 'marker-start="url(#a)" marker-end="url(#a)"/>')
        self.text((x0 + x1) / 2, y - 6 if above else y + 18, label)

    def dim_v(self, y0, y1, x, xref0, xref1, label, left=True):
        for yy, xr in ((y0, xref0), (y1, xref1)):
            self.line(xr, yy, x + (-4 if left else 4), yy, "ext")
        self.add(f'<line class="dim" x1="{x:.2f}" y1="{y0:.2f}" x2="{x:.2f}" y2="{y1:.2f}" '
                 'marker-start="url(#a)" marker-end="url(#a)"/>')
        if left:
            self.text(x - 8, (y0 + y1) / 2 + 5, label, anchor="end")
        else:
            self.text(x + 8, (y0 + y1) / 2 + 5, label, anchor="start")

    def render(self, title):
        css = """
        .obj{fill:none;stroke:#111;stroke-width:1.6}
        .sec{fill:#cfd8dc;stroke:#111;stroke-width:1.4}
        .hid{fill:none;stroke:#555;stroke-width:1;stroke-dasharray:6 4}
        .ctr{fill:none;stroke:#1565c0;stroke-width:.9;stroke-dasharray:14 4 3 4}
        .ext{stroke:#444;stroke-width:.8}
        .dim{stroke:#444;stroke-width:1}
        .cut{fill:none;stroke:#c62828;stroke-width:1.2;stroke-dasharray:10 5}
        text{paint-order:stroke;stroke:#fff;stroke-width:5px;stroke-linejoin:round}
        .t{font:22px Helvetica,Arial,sans-serif;fill:#111}
        .h{font:bold 24px Helvetica,Arial,sans-serif;fill:#111}
        .s{font:19px Helvetica,Arial,sans-serif;fill:#333}
        .n{font:bold 19px Helvetica,Arial,sans-serif;fill:#fff;stroke:none}
        .tb{fill:#fff;stroke:#111;stroke-width:1.2}
        """
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w}" height="{self.h}" '
                f'viewBox="0 0 {self.w} {self.h}" font-family="Helvetica,Arial,sans-serif">'
                f"<title>{title}</title><style>{css}</style>"
                '<defs><marker id="a" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="8" markerHeight="8" '
                'orient="auto-start-reverse"><path d="M0,2 L10,5 L0,8 z" fill="#444"/></marker></defs>'
                f'<rect width="{self.w}" height="{self.h}" fill="#fff"/>')
        return head + "".join(self.el) + "</svg>\n"


def plate_profile(meshes):
    """Section of the plate through the dish centre along x (part-studio frame): one closed loop (x, z)."""
    loops = slice_mesh(meshes["plate"], 1, 0.0137)
    loop = max(loops, key=lambda l: np.ptp(l[:, 0]))
    return loop[:, [0, 2]]


def write_plate_drawing(meshes, out):
    tri = meshes["plate"]
    lo, hi = tri.reshape(-1, 3).min(0), tri.reshape(-1, 3).max(0)
    L, Wd, T = hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    cut = meshes["cutout"].reshape(-1, 3)
    dcx = (cut[:, 0].min() + cut[:, 0].max()) / 2  # dish centre x (part frame)
    r = np.hypot(cut[:, 0] - dcx, cut[:, 1])
    rim_r = r.max()
    zc = cut[:, 2]
    floor_r = r[np.abs(zc - zc.min()) < 1e-3].max()
    depth = zc.max() - zc.min()
    sheet = 43.18 - 38.1  # flange thickness (top at z 43.18, underside of flange 38.1), checked below
    prof = plate_profile(meshes)
    flange = prof[(prof[:, 0] > hi[0] - 1)]
    sheet = flange[:, 1].max() - flange[:, 1].min()
    gx = meshes["glass"].reshape(-1, 3)[:, 0].max()
    # The mesh is tessellated to 0.02-0.05 mm; snap to the design values where they are evidently intended:
    # the glass covers a 177.8 (7") square of the plate and the dish is centred on that square.
    square = 177.8 if abs((gx - lo[0]) - 177.8) < 0.1 else gx - lo[0]
    gx = lo[0] + square
    if abs((dcx - lo[0]) - square / 2) < 0.1:
        dcx = lo[0] + square / 2
    rim_r, floor_r, depth = round(rim_r, 1), round(floor_r, 1), round(depth, 2)

    s = 3.2  # px per mm, top view and section
    S = Svg(1000, 1300)
    S.text(500, 40, "Arena Plate — FlyCLOPS V2 (simple plate), machined white Delrin", "h")
    S.text(500, 70, "Onshape version V2-SimpleArenaPlate · dimensions in mm",
           "s")
    # ---------------- top view
    ox, oy = 500 - (L * s) / 2 + 20, 190  # page origin of the plate's (lo.x, hi.y) corner
    P = lambda x, y: (ox + (x - lo[0]) * s, oy + (hi[1] - y) * s)  # noqa: E731
    S.text(ox, oy - 70, "TOP VIEW", "h", anchor="start")
    S.poly([P(lo[0], lo[1]), P(hi[0], lo[1]), P(hi[0], hi[1]), P(lo[0], hi[1])])
    cxp, cyp = P(dcx, 0)
    S.add(f'<circle class="obj" cx="{cxp:.2f}" cy="{cyp:.2f}" r="{rim_r * s:.2f}"/>')
    S.add(f'<circle class="hid" cx="{cxp:.2f}" cy="{cyp:.2f}" r="{floor_r * s:.2f}"/>')
    S.line(cxp - (rim_r + 8) * s, cyp, cxp + (rim_r + 8) * s, cyp, "ctr")
    S.line(cxp, cyp - (rim_r + 8) * s, cxp, cyp + (rim_r + 8) * s, "ctr")
    # glass edge (glass covers the 177.8 square; the 30 mm grip tab is uncovered)
    S.line(*P(gx, lo[1]), *P(gx, hi[1]), "hid")
    S.text(*(np.array(P((gx + hi[0]) / 2, 0)) + [0, 40]), "grip", "s")
    S.text(*(np.array(P((gx + hi[0]) / 2, 0)) + [0, 62]), "tab", "s")
    # section line A-A
    S.line(P(lo[0], 0)[0] - 30, cyp, P(lo[0], 0)[0] - 6, cyp, "cut")
    S.line(P(hi[0], 0)[0] + 6, cyp, P(hi[0], 0)[0] + 30, cyp, "cut")
    S.text(P(lo[0], 0)[0] - 36, cyp + 5, "A", "h", anchor="end")
    S.text(P(hi[0], 0)[0] + 36, cyp + 5, "A", "h", anchor="start")
    # dims
    yb = P(0, lo[1])[1]
    S.dim_h(P(lo[0], 0)[0], P(hi[0], 0)[0], yb + 40, yb, yb, f"{L:.1f}", above=False)
    S.dim_h(P(lo[0], 0)[0], cxp, yb + 82, yb, cyp, f"{dcx - lo[0]:.1f}", above=False)
    S.dim_h(P(lo[0], 0)[0], P(gx, 0)[0], oy - 30, oy, oy, f"{gx - lo[0]:.1f} (square under the glass)")
    xl = P(lo[0], 0)[0]
    S.dim_v(oy, yb, xl - 60, xl, xl, f"{Wd:.1f}")
    # diameter callouts
    ang = math.radians(35)
    ex, ey = cxp + rim_r * s * math.cos(ang), cyp - rim_r * s * math.sin(ang)
    S.add(f'<line class="dim" x1="{cxp:.2f}" y1="{cyp:.2f}" x2="{ex:.2f}" y2="{ey:.2f}" marker-end="url(#a)"/>')
    S.text(ex + 10, ey - 8, f"Ø {2 * rim_r:.1f} rim", anchor="start")
    ang = math.radians(-30)
    fx, fy = cxp + floor_r * s * math.cos(ang), cyp - floor_r * s * math.sin(ang)
    S.add(f'<line class="dim" x1="{cxp:.2f}" y1="{cyp:.2f}" x2="{fx:.2f}" y2="{fy:.2f}" marker-end="url(#a)"/>')
    S.text(fx + 8, fy + 22, f"Ø {2 * floor_r:.1f} flat floor", anchor="start")
    S.text(cxp, cyp - 10, "dish centre", "s", anchor="start")

    # ---------------- section A-A (true scale)
    sy0 = yb + 190
    S.text(ox, sy0 - 40, "SECTION A–A (scale as top view)", "h", anchor="start")
    Q = lambda x, z: (ox + (x - lo[0]) * s, sy0 + (hi[2] - z) * s)  # noqa: E731
    S.poly([Q(x, z) for x, z in prof], "sec")
    S.dim_h(Q(dcx - rim_r, 0)[0], Q(dcx + rim_r, 0)[0], sy0 - 12, sy0, sy0, f"Ø {2 * rim_r:.1f}")
    # ---------------- detail B (rim, 6:1)
    k = 6 * s / 3.4 * 3.4  # px/mm in the detail
    k = 15.0
    dx0, dz0 = dcx + floor_r - 6, hi[2]  # detail window: from just inside the floor edge to past the rim
    dx1 = dcx + rim_r + 14
    py0 = sy0 + 160
    S.text(ox, py0 - 22, "DETAIL B — dish edge (≈ 5× the views above)", "h", anchor="start")
    D = lambda x, z: (ox + 40 + (x - dx0) * k, py0 + (dz0 - z) * k + 30)  # noqa: E731
    seg = prof[(prof[:, 0] >= dx0 - 1) & (prof[:, 0] <= dx1 + 1)]
    # clip the closed loop to the window: draw upper and lower surfaces separately
    top = seg[seg[:, 1] > (seg[:, 1].min() + seg[:, 1].max()) / 2 - 0.0]
    upper = prof[(prof[:, 0] >= dx0) & (prof[:, 0] <= dx1)]
    zmid = np.interp(upper[:, 0], [dx0, dx1], [lo[2] + T / 2, lo[2] + T / 2])
    del top, zmid
    xs = np.linspace(dx0, dx1, 400)

    def surf(upper_surface):
        pts = []
        for x in xs:
            # z values of the loop at this x (where the polygon crosses the vertical line)
            zs = []
            for (x0, z0), (x1, z1) in zip(prof, np.roll(prof, -1, axis=0)):
                if (x0 - x) * (x1 - x) <= 0 and x0 != x1:
                    zs.append(z0 + (x - x0) / (x1 - x0) * (z1 - z0))
            if zs:
                pts.append((x, max(zs) if upper_surface else min(zs)))
        return pts

    up, dn = surf(True), surf(False)
    S.poly([D(x, z) for x, z in up] + [D(x, z) for x, z in dn[::-1]], "sec")
    # dims in the detail
    x_rim, x_floor = dcx + rim_r, dcx + floor_r
    top_z, floor_z = hi[2], hi[2] - depth
    xr = D(dx1, 0)[0]
    S.dim_v(D(0, top_z)[1], D(0, lo[2])[1], D(dx0, 0)[0] - 30, D(dx0, 0)[0], D(dx0, 0)[0], f"{T:.2f}")
    S.dim_v(D(0, top_z)[1], D(0, floor_z)[1], D(x_floor, 0)[0] + 40, D(x_floor - 1.5, 0)[0],
            D(x_floor + 0.5, 0)[0], f"{depth:.2f} deep", left=False)
    S.dim_v(D(0, top_z)[1], D(0, top_z - sheet)[1], xr + 30, xr, xr, f"{sheet:.2f} sheet", left=False)
    S.dim_h(D(x_floor, 0)[0], D(x_rim, 0)[0], D(0, top_z)[1] - 26, D(0, floor_z)[1], D(0, top_z)[1],
            f"{rim_r - floor_r:.1f} sloped wall (r {floor_r:.0f} → {rim_r:.0f})")
    S.text(D(dx0 + 2, 0)[0], D(0, floor_z)[1] + 50, "flat floor (flies walk here)", "s", anchor="start")
    S.text(D(x_rim + 2, 0)[0], D(0, top_z)[1] - 8, "rim, r 75.0 (glass rests on this face)", "s", anchor="start")

    # ---------------- notes + title block
    ny = py0 + 30 + (T + 2) * k + 70
    notes = [
        "NOTES",
        f"1. Material: Delrin 150 (acetal homopolymer), white. Overall {L:.1f} × {Wd:.1f} × {T:.2f} "
        f"({L / 25.4:.3f}\" × {Wd / 25.4:.3f}\" × {T / 25.4:.3f}\").",
        f"2. Dish: Ø {2 * rim_r:.1f} at the top face, {depth:.2f} deep, flat floor Ø {2 * floor_r:.1f}, smooth "
        "curved wall between;",
        f"    the underside follows the dish (constant {sheet:.2f} sheet).",
        f"3. Dish centred on the {square:.1f} mm square ({dcx - lo[0]:.1f} from the closed end); the "
        f"{hi[0] - gx:.1f} mm tab is the grip",
        "    for sliding the plate (with the glass) into the Body.",
        "4. As ordered (Xometry, CNC machining): tolerance ±0.25 mm (±0.010\"), surface Ra 3.2 µm (125 µin),",
        "    standard finish, no threads or inserts.",
        "5. The arena floor is sprayed with white Plasti Dip after machining (coating edge ≈ r 72.6 on this rig).",
        "6. Source of truth: the Onshape part; this drawing is generated by docs/tools/fabrication_files.py.",
    ]
    import textwrap
    merged = []
    for n in notes:
        if n.startswith("    ") and merged:
            merged[-1] += " " + n.strip()
        else:
            merged.append(n)
    notes = merged
    lines = [notes[0]]
    for n in notes[1:]:
        n = " ".join(n.split())
        lines += [w if j == 0 else "    " + w for j, w in enumerate(textwrap.wrap(n, 72))]
    lines = [ln for ln in lines]
    x0 = 40
    for i, n in enumerate(lines):
        S.text(x0 + (22 if n.startswith("    ") else 0), ny + i * 32, n.strip(), "h" if i == 0 else "t", anchor="start")
    S.h = int(ny + len(lines) * 32 + 30)
    with open(os.path.join(out, "arena_plate_v2_drawing.svg"), "w") as f:
        f.write(S.render("Arena Plate, FlyCLOPS V2 — drawing"))
    print(f"  arena_plate_v2_drawing.svg  (plate {L:.1f} x {Wd:.1f} x {T:.2f}; dish Ø{2*rim_r:.1f}, floor "
          f"Ø{2*floor_r:.1f}, depth {depth:.2f}, sheet {sheet:.2f})")
    return dict(L=L, W=Wd, T=T, rim_r=rim_r, floor_r=floor_r, depth=depth, sheet=sheet, dish_from_end=dcx - lo[0],
                square=gx - lo[0])


def write_stack_section(meshes, out):
    """Section through the dish centre (y = 0) of every arena part, to scale, with numbered callouts and a legend."""
    cut = meshes["cutout"].reshape(-1, 3)
    dcx = (cut[:, 0].min() + cut[:, 0].max()) / 2
    parts = [("cap", "#bdbdbd", "Led Array Cap"),
             ("support", "#e0e0e0", "Led Array Support: printed PLA cylinder carrying the LED ring"),
             ("glass", "#c8e6c9", "Glass: 1/8\" borosilicate, 7\" square (Ø 3 mm hole at the left)"),
             ("plate", "#ffffff", "Arena Plate: machined white Delrin, 2.5 mm deep dish"),
             ("body", "#cfd8dc", "Body: 3D-printed PLA; open at the right, where plate + glass slide in"),
             ("gap", "#ef9a9a", "5 mm gap: the 850 nm IR LED strip (Body stands on 4 × Ø 15 mm feet)"),
             ("led_base", "#b3e5fc", "LED Base: 5 mm laser-cut acrylic, on the breadboard")]
    real = [p for p in parts if p[0] in meshes]
    allp = np.vstack([meshes[n].reshape(-1, 3) for n, _, _ in real])
    x0, x1 = allp[:, 0].min(), allp[:, 0].max()
    z0, z1 = allp[:, 2].min(), allp[:, 2].max()
    s = 3.6
    left = 120
    W = int(left + (x1 - x0) * s + 90)
    top = 110
    draw_h = (z1 - z0) * s
    H = int(top + draw_h + 90 + 34 * len(parts) + 30)
    S = Svg(W, H)
    S.text(30, 40, "Arena stack, section through the arena centre", "h", anchor="start")
    S.text(30, 72, "to scale · mm · Onshape version V2-SimpleArenaPlate", "s", anchor="start")
    P = lambda x, z: (left + (x - x0) * s, top + (z1 - z) * s)  # noqa: E731
    anchor = {}
    for name, col, _ in real:
        for loop in slice_mesh(meshes[name], 1, 0.0137):
            pts = [P(x, z) for x, z in loop[:, [0, 2]]]
            S.add('<polygon points="' + " ".join(f"{a:.1f},{b:.1f}" for a, b in pts) +
                  f'" fill="{col}" stroke="#111" stroke-width="1.4"/>')
        v = meshes[name].reshape(-1, 3)
        sel = v[np.abs(v[:, 1]) < 2] if (np.abs(v[:, 1]) < 2).any() else v
        anchor[name] = (sel[:, 0].max(), (v[:, 2].min() + v[:, 2].max()) / 2)
    lb_top = meshes["led_base"][:, :, 2].max()
    lb_bot = meshes["led_base"][:, :, 2].min()
    gx0, gx1 = P(-98.9, 0)[0], P(98.9, 0)[0]
    S.add(f'<rect x="{gx0:.1f}" y="{P(0, 0)[1]:.1f}" width="{gx1 - gx0:.1f}" '
          f'height="{(0 - lb_top) * s:.1f}" fill="#e53935" opacity=".45"/>')
    anchor["gap"] = (60.0, lb_top / 2)
    # callout numbers (placed just right of each part, inside the drawing where there is room)
    place = {"cap": (anchor["cap"][0] + 8, anchor["cap"][1]), "support": (anchor["support"][0] + 8, 110),
             "glass": (-60, 52), "plate": (92, 49), "body": (anchor["body"][0] + 8, 12),
             "gap": (40, -2.5), "led_base": (anchor["led_base"][0] + 8, lb_bot - 6)}
    for i, (name, _, _) in enumerate(parts, 1):
        if name not in place:
            continue
        cx, cy = P(*place[name])
        S.add(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="15" fill="#5e35b1"/>')
        S.text(cx, cy + 7, str(i), "n")
    # centre line
    cxp = P(dcx, 0)[0]
    S.line(cxp, top - 16, cxp, top + draw_h + 16, "ctr")
    # key heights
    floor_z = cut[:, 2].min()
    top_z = cut[:, 2].max()
    xl = left - 40
    S.add(f'<line class="dim" x1="{xl}" y1="{P(0, floor_z)[1]:.1f}" x2="{xl}" y2="{P(0, lb_bot)[1]:.1f}" '
          'marker-start="url(#a)" marker-end="url(#a)"/>')
    S.line(xl - 6, P(0, floor_z)[1], cxp - 30, P(0, floor_z)[1], "ext")
    S.line(xl - 6, P(0, lb_bot)[1], P(x0, 0)[0], P(0, lb_bot)[1], "ext")
    ym = (P(0, floor_z)[1] + P(0, lb_bot)[1]) / 2
    S.text(xl - 12, ym, f"{floor_z - lb_bot:.1f}", "t", anchor="middle", rot=-90)
    S.line(cxp + 40, P(0, floor_z)[1], cxp + 70, P(0, floor_z)[1] + 60, "ext")
    S.text(cxp + 74, P(0, floor_z)[1] + 70, f"{top_z - floor_z:.1f} mm for the flies", "t", anchor="start")
    # legend
    ly = top + draw_h + 70
    for i, (name, col, lab) in enumerate(parts, 1):
        y = ly + (i - 1) * 34
        S.add(f'<circle cx="45" cy="{y - 7}" r="13" fill="#5e35b1"/>')
        S.text(45, y, str(i), "n")
        S.add(f'<rect x="68" y="{y - 20}" width="26" height="22" fill="{col}" stroke="#111"/>')
        S.text(106, y, lab, "t", anchor="start")
    S.text(30, ly + len(parts) * 34 + 4, f"Left: dish floor {floor_z - lb_bot:.1f} mm above the bottom of the LED Base.",
           "s", anchor="start")
    with open(os.path.join(out, "arena_v2_section.svg"), "w") as f:
        f.write(S.render("FlyCLOPS V2 arena stack, section"))
    print(f"  arena_v2_section.svg  (floor {floor_z - lb_bot:.1f} mm above the breadboard, "
          f"{top_z - floor_z:.1f} mm under the glass)")


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", default=os.path.join(os.path.expanduser("~"), ".cache", "flyclops-cad", VERSION),
                    help="where the downloaded STL meshes are kept (default %(default)s)")
    ap.add_argument("--out", default=OUT)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    meshes = fetch_parts(a.cache)
    check_led_base(meshes["led_base"])
    write_led_base(a.out)
    write_plate_drawing(meshes, a.out)
    write_stack_section(meshes, a.out)


if __name__ == "__main__":
    main()
