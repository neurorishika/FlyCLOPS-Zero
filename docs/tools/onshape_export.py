"""Export the rig's Onshape CAD (document "FlyCLOPS") for the Hardware docs pages.

Usage (repo root):
    bash -ic 'source ~/.bashrc >/dev/null 2>&1; ~/mambaforge/envs/flyclops-zero/bin/python docs/tools/onshape_export.py'

Options:
    --views-only / --bom-only   export only images, or only BOMs + geometry
    --manifest-only             only refresh manifest.json
    --size WxH                  shaded-view size in px (default 1200x900)

Credentials: read from the environment variables ONSHAPE_ACCESS_KEY and ONSHAPE_SECRET_KEY (set in ~/.bashrc on
the rig PC). They are never printed, logged or written to disk.

READ-ONLY: this script only sends HTTP GET requests (enforced in `_get`). It never modifies the Onshape document.
It exports the current state of the default WORKSPACE (not a named version) and records the workspace microversion
and modification date in docs/assets/hardware/manifest.json, so the docs say exactly which CAD state they show.

Writes to docs/assets/hardware/:
    <slug>_<view>.png        shaded views (iso / front / top), transparent background
    bom_<slug>.json          multi-level indented BOM, simplified rows
    bom_<slug>.csv           the same, one row per BOM line (markdown/table ready)
    bom_purchased.csv        physical-item roll-up of the Rig BOM (STEP bodies merged), with vendor part numbers
    geometry.json            per-item bounding boxes in the Rig frame (mm) and Arena Parts masses/materials
    manifest.json            document/workspace/microversion ids, dates, list of files
"""
import argparse
import base64
import csv
import datetime as _dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from collections import OrderedDict, defaultdict

API = "https://cad.onshape.com/api/v6"
DID = "a6e12e30899b591128fba797"  # document "FlyCLOPS"
WID = "da58a65acfeee9fbd8c68898"  # default workspace "Main"
OUT = os.path.join("docs", "assets", "hardware")

# slug -> (element type, element id, CAD name, views)
ELEMENTS = OrderedDict([
    ("rig", ("assemblies", "aee9eb1a9e2853c944b3c872", "Rig", ("iso", "front", "right", "top"))),
    ("arena", ("assemblies", "c6ca69ac5eab7f5ce4b7aec6", "Arena", ("iso", "front", "top"))),
    ("arena_cage", ("assemblies", "d13438687a1c68fc2e826f42", "Arena Cage", ("iso",))),
    ("camera", ("assemblies", "7fbee013fcca841e6e754642", "Camera", ("iso", "front"))),
    ("camera_mount", ("assemblies", "d078bce784f33bf8edc4bd91", "FreeTranslate3D Camera Mount", ("iso", "front", "top"))),
    ("camera_dovetail_clamp", ("assemblies", "0c1ca47aa6ef07b5a1fc8f5a", "Camera Dovetail Clamp", ("iso",))),
    ("projector", ("assemblies", "6422645d80ee1c7ccfa8699d", "Projector", ("iso",))),
    ("projector_assembly", ("assemblies", "704828cfbdd05689c72fae67", "Projector Assembly", ("iso", "front", "right"))),
    ("adaptor_90deg", ("assemblies", "6b3678481431c376eb1d21e3", "90deg Adaptor", ("iso",))),
    ("dovetail_rotation", ("assemblies", "6f24830a04d5bb45a5cc4ae1", "Dovetail Rotation", ("iso",))),
    ("dovetail_clamp", ("assemblies", "c16b83e7493ad11d34633f9f", "Dovetail Clamp", ("iso",))),
    ("rotary_filter_25mm", ("assemblies", "c8ec38b3ab270b34183cdf1a", "RotaryFilter25mm", ("iso", "top"))),
    ("rotary_filter_50mm", ("assemblies", "4872213e3d39d7638ba58964", "RotaryFilter50mm", ("iso", "front"))),
    ("mount_34mm", ("assemblies", "993ea911feabf8a91eb0ccd1", "34mm Mount", ("iso",))),
    ("arena_parts", ("partstudios", "b6551c951d725b57cc7e6cbc", "Arena Parts", ("iso", "top"))),
    ("adapter", ("partstudios", "1695ee76d313d69ccaf59bad", "Adapter", ("iso",))),
])
BOM_ASSEMBLIES = ["rig", "arena", "arena_cage", "camera", "camera_mount", "projector_assembly",
                  "rotary_filter_25mm", "rotary_filter_50mm"]
VIEW_MATRIX = {"iso": "isometric", "front": "front", "top": "top", "right": "right"}

# Vendor part numbers. The STEP imports are named "<PN>-Step" by the vendor download; the body names inside them are
# the vendor's internal item numbers (e.g. 6723-E0W). Only part numbers we are confident about are listed.
THORLABS = {"MB18", "XE25L36", "RM1G", "XT34RL2", "BA2R", "XT34C2", "XT34RA2", "XT34RD", "XT34DP-500", "XT34HP",
            "TR12", "TR3", "RA90"}


def _auth_header():
    try:
        a, s = os.environ["ONSHAPE_ACCESS_KEY"], os.environ["ONSHAPE_SECRET_KEY"]
    except KeyError:
        sys.exit("ONSHAPE_ACCESS_KEY / ONSHAPE_SECRET_KEY not set (source ~/.bashrc first)")
    return "Basic " + base64.b64encode(f"{a}:{s}".encode()).decode()


_HDR = None


def _get(path):
    """GET only. Never logs headers."""
    global _HDR
    if _HDR is None:
        _HDR = {"Authorization": _auth_header(), "Accept": "application/json"}
    req = urllib.request.Request(API + path, headers=_HDR, method="GET")
    assert req.get_method() == "GET"
    for attempt in range(6):
        try:
            with urllib.request.urlopen(req, timeout=180) as f:
                return json.load(f)
        except urllib.error.HTTPError as e:  # message only, never the request headers
            if e.code == 429 and attempt < 5:  # rate limited: wait and retry
                wait = min(float(e.headers.get("Retry-After") or 0) or 10.0 * (attempt + 1), 120.0)
                print(f"  rate limited, waiting {wait:.0f} s")
                time.sleep(wait)
                continue
            raise RuntimeError(f"GET {path.split('?')[0]} -> HTTP {e.code}") from None


def _w(etype, eid):
    return f"/{etype}/d/{DID}/w/{WID}/e/{eid}"


def _save_png(data, path):
    """Flatten Onshape's transparent PNG onto white (black parts stay visible in the dark theme)."""
    import io
    from PIL import Image
    im = Image.open(io.BytesIO(data)).convert("RGBA")
    bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
    bg.alpha_composite(im)
    bg.convert("RGB").save(path, optimize=True)


def export_views(size):
    w, h = size
    files = []
    for slug, (etype, eid, _name, views) in ELEMENTS.items():
        for v in views:
            q = urllib.parse.urlencode({"viewMatrix": VIEW_MATRIX[v], "outputWidth": w, "outputHeight": h,
                                        "pixelSize": 0, "edges": "show"})
            r = _get(f"{_w(etype, eid)}/shadedviews?{q}")
            if not r.get("images"):
                print(f"  {slug}_{v}: no image returned")
                continue
            fn = f"{slug}_{v}.png"
            _save_png(base64.b64decode(r["images"][0]), os.path.join(OUT, fn))
            files.append(fn)
            print(f"  {fn}")
    return files


def _val(x):
    if isinstance(x, dict):
        return x.get("displayName") or x.get("value") or x.get("name")
    if isinstance(x, list):
        return ", ".join(str(_val(y)) for y in x)
    return x


def export_boms(elnames):
    files = []
    rig_rows = None
    for slug in BOM_ASSEMBLIES:
        etype, eid, name, _ = ELEMENTS[slug]
        b = _get(f"{_w(etype, eid)}/bom?indented=true&multiLevel=true")
        H = {hd["id"]: hd["name"] for hd in b["headers"]}
        rows = []
        for r in b["rows"]:
            v = {H[k]: val for k, val in r["headerIdToValue"].items()}
            src = r["itemSource"]
            rows.append(OrderedDict([
                ("item", v.get("Item")), ("level", r["indentLevel"]), ("name", v.get("Name")),
                ("quantity", v.get("Quantity")), ("part_number", v.get("Part number")),
                ("description", v.get("Description")), ("vendor", v.get("Vendor")),
                ("material", _val(v.get("Material"))), ("mass", _val(v.get("Mass"))),
                ("source_element", elnames.get(src.get("elementId"), src.get("elementId"))),
                ("element_id", src.get("elementId")), ("part_id", src.get("partId") or ""),
            ]))
        with open(os.path.join(OUT, f"bom_{slug}.json"), "w") as f:
            json.dump({"assembly": name, "element_id": eid, "rows": rows}, f, indent=1)
        with open(os.path.join(OUT, f"bom_{slug}.csv"), "w", newline="") as f:
            wr = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            wr.writeheader()
            wr.writerows(rows)
        files += [f"bom_{slug}.json", f"bom_{slug}.csv"]
        print(f"  bom_{slug}: {len(rows)} rows")
        if slug == "rig":
            rig_rows = rows
    if rig_rows:
        files.append(rollup(rig_rows))
    return files


def rollup(rows):
    """Physical items: a STEP import with N bodies shows as N BOM rows of the same name under one parent; count
    those once. Quantity = row quantity x the quantities of all parent rows."""
    out = OrderedDict()
    parents = []  # stack of (level, qty, name)
    for r in rows:
        lvl = r["level"]
        parents = parents[:lvl]
        mult = 1.0
        for _, q, _n in parents:
            mult *= q
        top = parents[0][2] if parents else r["name"]
        parent = parents[-1][2] if parents else ""
        is_asm = r["material"] == "N/A"
        if not is_asm:
            src = r["source_element"] or ""
            pn = src[:-5] if src.endswith("-Step") else ""
            key = (top, parent, r["name"])
            if key not in out:
                out[key] = OrderedDict([
                    ("subsystem", top), ("parent", parent), ("cad_name", r["name"].split(" <")[0]),
                    ("source_element", src), ("vendor", "Thorlabs" if pn in THORLABS else ""),
                    ("vendor_pn", pn if pn in THORLABS else ""), ("quantity", r["quantity"] * mult),
                    ("bodies", 0), ("material", r["material"] or ""), ("mass", r["mass"] or ""),
                ])
            out[key]["bodies"] += 1
        parents.append((lvl, r["quantity"], r["name"]))
    with open(os.path.join(OUT, "bom_purchased.csv"), "w", newline="") as f:
        vals = list(out.values())
        wr = csv.DictWriter(f, fieldnames=list(vals[0].keys()))
        wr.writeheader()
        wr.writerows(vals)
    print(f"  bom_purchased: {len(out)} physical items")
    return "bom_purchased.csv"


def export_geometry():
    """Bounding box of every leaf part of the Rig in the Rig frame (mm; z up, breadboard top at z = 5 mm)."""
    import numpy as np
    a = _get(f"{_w('assemblies', ELEMENTS['rig'][1])}")
    ra = a["rootAssembly"]
    inst = {i["id"]: i for i in ra["instances"]}
    for s in a["subAssemblies"]:
        inst.update({i["id"]: i for i in s["instances"]})
    cache, groups = {}, defaultdict(list)
    for o in ra["occurrences"]:
        leaf = inst[o["path"][-1]]
        if leaf["type"] != "Part":
            continue
        key = (leaf["elementId"], leaf["partId"])
        if key not in cache:
            pid = urllib.parse.quote(leaf["partId"], safe="")
            cache[key] = _get(f"/parts/d/{DID}/w/{WID}/e/{key[0]}/partid/{pid}/boundingboxes?includeHidden=true")
        b = cache[key]
        T = np.array(o["transform"]).reshape(4, 4)
        c = np.array([[x, y, z, 1] for x in (b["lowX"], b["highX"]) for y in (b["lowY"], b["highY"])
                      for z in (b["lowZ"], b["highZ"])]).T
        p = (T @ c)[:3] * 1000
        groups[(inst[o["path"][0]]["name"].split(" <")[0], leaf["name"].split(" <")[0])].append(
            (p.min(1), p.max(1)))
    items = []
    for (top, name), bb in groups.items():
        lo = np.min([x[0] for x in bb], 0)
        hi = np.max([x[1] for x in bb], 0)
        items.append({"subsystem": top, "name": name, "occurrences": len(bb),
                      "low_mm": [round(float(x), 1) for x in lo], "high_mm": [round(float(x), 1) for x in hi]})
    rb = _get(f"{_w('assemblies', ELEMENTS['rig'][1])}/boundingboxes")
    # Arena Parts: per-part bbox (part-studio frame), material, mass
    eid = ELEMENTS["arena_parts"][1]
    parts = []
    for p in _get(f"/parts/d/{DID}/w/{WID}/e/{eid}"):
        pid = urllib.parse.quote(p["partId"], safe="")
        b = _get(f"/parts/d/{DID}/w/{WID}/e/{eid}/partid/{pid}/boundingboxes?includeHidden=true")
        m = list(_get(f"/parts/d/{DID}/w/{WID}/e/{eid}/partid/{pid}/massproperties")["bodies"].values())[0]
        mass = m.get("mass", [0])[0]
        parts.append({"name": p["name"], "part_id": p["partId"],
                      "material": (p.get("material") or {}).get("displayName"),
                      "size_mm": [round((b["high" + k] - b["low" + k]) * 1000, 1) for k in "XYZ"],
                      "low_mm": [round(b["low" + k] * 1000, 1) for k in "XYZ"],
                      "high_mm": [round(b["high" + k] * 1000, 1) for k in "XYZ"],
                      "mass_kg": round(mass, 3) if mass else None,
                      "volume_cm3": round(m["volume"][0] * 1e6, 1)})
    geo = {"frame": "Rig assembly frame, mm, z up (breadboard top at z = 5 mm)",
           "rig_bbox_mm": {k: round(v * 1000, 1) for k, v in rb.items() if k[:3] in ("low", "hig")},
           "items": items, "arena_parts": parts}
    with open(os.path.join(OUT, "geometry.json"), "w") as f:
        json.dump(geo, f, indent=1)
    print(f"  geometry.json: {len(items)} items, {len(parts)} arena parts")
    return "geometry.json"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--views-only", action="store_true")
    ap.add_argument("--bom-only", action="store_true")
    ap.add_argument("--manifest-only", action="store_true", help="only refresh manifest.json (ids, microversion, file list)")
    ap.add_argument("--size", default="1200x900")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    doc = _get(f"/documents/{DID}")
    ws = next(w for w in _get(f"/documents/d/{DID}/workspaces") if w["id"] == WID)
    mv = _get(f"/documents/d/{DID}/w/{WID}/currentmicroversion")["microversion"]
    els = _get(f"/documents/d/{DID}/w/{WID}/elements")
    elnames = {e["id"]: e["name"] for e in els}
    drawings = [e["name"] for e in els if e.get("elementType") == "DRAWING"]
    print(f"document {doc['name']}  workspace {ws['name']}  microversion {mv}  modified {ws.get('modifiedAt')}")
    files = []
    if not (a.bom_only or a.manifest_only):
        files += export_views(tuple(int(x) for x in a.size.split("x")))
    if not (a.views_only or a.manifest_only):
        files += export_boms(elnames)
        try:  # many small requests: the step most likely to hit Onshape's rate limit
            files.append(export_geometry())
        except RuntimeError as e:
            print(f"  geometry.json NOT updated ({e}); re-run later with --bom-only")
    man = OrderedDict([
        ("document", doc["name"]), ("document_id", DID), ("workspace", ws["name"]), ("workspace_id", WID),
        ("microversion", mv), ("document_modified_at", doc.get("modifiedAt")),
        ("workspace_modified_at", ws.get("modifiedAt")),
        ("exported_at", _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")),
        ("drawing_elements", drawings),
        ("elements", {k: {"type": v[0], "id": v[1], "name": v[2]} for k, v in ELEMENTS.items()}),
        ("files", sorted(files)),
    ])
    path = os.path.join(OUT, "manifest.json")
    # list every exported file now in the folder (a partial run keeps the files of an earlier run)
    man["files"] = sorted(f for f in os.listdir(OUT) if f != "manifest.json" and os.path.isfile(os.path.join(OUT, f)))
    with open(path, "w") as f:
        json.dump(man, f, indent=1)
    print(f"wrote {len(files)} files + manifest.json to {OUT}")


if __name__ == "__main__":
    main()
