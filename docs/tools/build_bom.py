"""Build the rig's bill of materials downloads and docs tables from the master list.

Usage (repo root):
    ~/mambaforge/envs/flyclops-zero/bin/python docs/tools/build_bom.py

Source of truth: docs/assets/hardware/bom/rig_bom.csv (edit it in a spreadsheet; keep the columns). One row per item:
    subsystem, item, role, qty, unit, vendor, part_number, url, unit_price_usd, price_basis, status, notes
``url`` may be a web link or a path relative to docs/assets/hardware/ (e.g. fabrication/led_base_lasercut.ai).
``status`` is one of: confirmed, lab stock, inferred - confirm, to confirm.

Writes:
    docs/assets/hardware/bom/bom_<subsystem>.csv   one file per subsystem, with extended prices and a subtotal row
    docs/assets/hardware/bom/bom_full.csv          every row, with extended prices and subtotals per subsystem
    docs/hardware/bom.md                           the tables between the <!-- BOM:<key> --> / <!-- /BOM:<key> -->
                                                   markers are replaced (the rest of the page is left alone)
"""
import csv
import os
import re

BOM_DIR = os.path.join("docs", "assets", "hardware", "bom")
PAGE = os.path.join("docs", "hardware", "bom.md")
SUBSYSTEMS = [  # key, title
    ("arena", "Arena"),
    ("ir_backlight", "IR backlight"),
    ("led_ring", "LED ring and LED server"),
    ("camera", "Camera"),
    ("camera_mount", "Camera mount"),
    ("projector", "Projector and projector mount"),
    ("filters", "Filters"),
    ("cage", "Cage and breadboard"),
    ("consumables", "Consumables and spares"),
]
STATUS = {"confirmed": ("confirmed", "✅"), "lab stock": ("lab stock", "🏷️"),
          "inferred - confirm": ("inferred, confirm", "❓"), "to confirm": ("not recorded", "❓")}


def load():
    with open(os.path.join(BOM_DIR, "rig_bom.csv"), newline="") as f:
        rows = list(csv.DictReader(f))
    keys = {k for k, _ in SUBSYSTEMS}
    for r in rows:
        if r["subsystem"] not in keys:
            raise SystemExit(f"unknown subsystem {r['subsystem']!r} in rig_bom.csv")
        if r["status"] not in STATUS:
            raise SystemExit(f"unknown status {r['status']!r} for {r['item']!r}")
        r["qty_n"] = float(r["qty"])
        r["price_n"] = float(r["unit_price_usd"]) if r["unit_price_usd"] else None
        r["ext_n"] = r["qty_n"] * r["price_n"] if r["price_n"] is not None else None
    return rows


def totals(rows):
    known = sum(r["ext_n"] for r in rows if r["ext_n"] is not None)
    missing = sum(1 for r in rows if r["ext_n"] is None)
    return known, missing


def write_csvs(rows):
    cols = ["subsystem", "item", "role", "qty", "unit", "vendor", "part_number", "url", "unit_price_usd",
            "extended_usd", "price_basis", "status", "notes"]

    def out(r):
        d = {k: r[k] for k in cols if k in r}
        d["extended_usd"] = f"{r['ext_n']:.2f}" if r["ext_n"] is not None else ""
        return d

    full = []
    for key, title in SUBSYSTEMS:
        sub = [r for r in rows if r["subsystem"] == key]
        known, missing = totals(sub)
        tot = {c: "" for c in cols}
        tot.update(subsystem=key, item=f"SUBTOTAL {title}", extended_usd=f"{known:.2f}",
                   notes=f"{missing} item(s) without a price" if missing else "")
        with open(os.path.join(BOM_DIR, f"bom_{key}.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            w.writerows([out(r) for r in sub] + [tot])
        full += [out(r) for r in sub] + [tot]
    known, missing = totals(rows)
    tot = {c: "" for c in cols}
    tot.update(item="TOTAL rig", extended_usd=f"{known:.2f}", notes=f"{missing} item(s) without a price")
    with open(os.path.join(BOM_DIR, "bom_full.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(full + [tot])


def _money(v):
    return f"${v:,.2f}"


def _link(r):
    pn, url, vendor = r["part_number"], r["url"], r["vendor"]
    if url and not url.startswith("http"):
        url = "../assets/hardware/" + url
    label = pn or ""
    if url and label:
        label = f"[{label}]({url})"
    elif url:
        label = f"[link]({url})"
    return f"{vendor}<br>{label}" if label else vendor


def _price(r):
    if r["price_n"] is None:
        return "—"
    basis = r["price_basis"]
    tag = "paid" if basis.startswith("paid") else "list" if basis.startswith("list") else "est."
    return f"{_money(r['price_n'])}<br><small>{tag}</small>"


def table(sub):
    lines = ["| Item: what it does | Qty | Vendor / part no. | Unit price | Status |", "|---|---|---|---|---|"]
    for r in sub:
        note = f"<br><small>{r['notes']}</small>" if r["notes"] else ""
        qty = r["qty"].rstrip("0").rstrip(".") if "." in r["qty"] else r["qty"]
        unit = "" if r["unit"] == "pc" else f" {r['unit']}"
        label, icon = STATUS[r["status"]]
        cell = lambda s: s.replace("|", "\\|")  # noqa: E731
        lines.append(f"| **{cell(r['item'])}**: {cell(r['role'])}{cell(note)} | {qty}{unit} | {cell(_link(r))} | "
                     f"{_price(r)} | {icon} {label} |")
    known, missing = totals(sub)
    extra = f" (+ {missing} item{'s' if missing > 1 else ''} without a price)" if missing else ""
    lines.append("")
    lines.append(f"Subtotal (known prices): **{_money(known)}**{extra}.")
    return "\n".join(lines)


def summary(rows):
    lines = ["| Subsystem | Items | Known cost | Items without a price | To confirm | Download |",
             "|---|---|---|---|---|---|"]
    for key, title in SUBSYSTEMS:
        sub = [r for r in rows if r["subsystem"] == key]
        known, missing = totals(sub)
        conf = sum(1 for r in sub if r["status"] in ("inferred - confirm", "to confirm"))
        lines.append(f"| [{title}](#{key.replace('_', '-')}) | {len(sub)} | {_money(known)} | {missing} | {conf} | "
                     f"[CSV](../assets/hardware/bom/bom_{key}.csv) |")
    known, missing = totals(rows)
    conf = sum(1 for r in rows if r["status"] in ("inferred - confirm", "to confirm"))
    lines.append(f"| **Whole rig** | **{len(rows)}** | **{_money(known)}** | {missing} | {conf} | "
                 "[CSV](../assets/hardware/bom/bom_full.csv) |")
    return "\n".join(lines)


def update_page(rows):
    with open(PAGE) as f:
        page = f.read()
    blocks = {"summary": summary(rows)}
    for key, _ in SUBSYSTEMS:
        blocks[key] = table([r for r in rows if r["subsystem"] == key])
    for key, body in blocks.items():
        pat = re.compile(rf"(<!-- BOM:{key} -->).*?(<!-- /BOM:{key} -->)", re.S)
        if not pat.search(page):
            raise SystemExit(f"marker <!-- BOM:{key} --> missing in {PAGE}")
        page = pat.sub(lambda m: m.group(1) + "\n" + body + "\n" + m.group(2), page)
    with open(PAGE, "w") as f:
        f.write(page)


def main():
    rows = load()
    write_csvs(rows)
    update_page(rows)
    known, missing = totals(rows)
    print(f"{len(rows)} items, known cost {_money(known)}, {missing} without a price -> {BOM_DIR}, {PAGE}")


if __name__ == "__main__":
    main()
