"""Build the experiment catalogue cards on docs/experiments/index.md (no hardware).

    python docs/tools/experiment_catalogue.py          # thumbnails + cards
    python docs/tools/experiment_catalogue.py --check  # exit 1 if index.md is out of date

Facts (loop, duration, counterbalancing, legacy names) come from the code
(``experiments.registry.describe``); what the flies see and the family-page section come from
``docs/assets/experiments/catalogue.yaml``. Thumbnails (``docs/assets/experiments/thumbs/``) are
cut from the real-rig strips (``docs/assets/experiments/real/``, second frame) or, for
experiments without one, from the simulator preview (``docs/assets/experiments/``, the first
non-burn-in panel). The cards replace the text between the ``<!-- FAMILIES -->`` and
``<!-- CATALOGUE -->`` markers.
"""

import argparse
import logging
import os
import re
import sys

import yaml
from PIL import Image

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
from flyclopszero.experiments import registry  # noqa: E402

DOCS = os.path.join(ROOT, "docs")
ASSETS = os.path.join(DOCS, "assets", "experiments")
THUMBS = os.path.join(ASSETS, "thumbs")
INDEX = os.path.join(DOCS, "experiments", "index.md")
THUMB_PX = 320

FAMILIES = [  # (family, title, page, blurb, representative experiment)
    ("trail", "Trail family", "trail.md",
     "Rings (\"trails\") of light the flies can follow. Lassos guide a fly onto the ring; some versions only light "
     "up a disk around a fly while it is on an invisible ring.", "trail/closed_loop_trail/blueback"),
    ("strip", "Strip family", "strip.md",
     "Straight bands, gradients and moving gratings through the arena centre, often in a counterbalanced order.",
     "strip/gradient_motion"),
    ("chord", "Chord family", "chord.md",
     "A line through the arena centre that appears, parallel to the fly's heading, when the fly walks inward.",
     "chord/closed_loop_chord_blueback"),
    ("static", "Static & example", "static.md",
     "Controls (darkness, fixed colour quadrants) and the short example experiment for programmers.",
     "static/thermal_quadrants"),
]
FAMILY_OF = {"examples": "static", "diagnostics": "static"}


def key(exp_id):
    return exp_id.replace("/", "__")


def fmt_duration(s):
    if s is None:
        return "duration ?"
    m, sec = divmod(int(round(s)), 60)
    if m == 0:
        return f"{sec} s"
    return f"{m} min" + (f" {sec} s" if sec else "")


def _square(im, box):
    x0, y0, x1, y1 = box
    side = min(x1 - x0, y1 - y0)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return im.crop((int(cx - side / 2), int(cy - side / 2), int(cx + side / 2), int(cy + side / 2)))


def make_thumb(exp_id, schedule):
    """Square thumbnail for ``exp_id``; returns (relative path from docs/experiments/, source kind)."""
    os.makedirs(THUMBS, exist_ok=True)
    out = os.path.join(THUMBS, key(exp_id) + ".jpg")
    real = os.path.join(ASSETS, "real", key(exp_id) + ".png")
    prev = os.path.join(ASSETS, key(exp_id) + ".png")
    if os.path.exists(real):
        im = Image.open(real).convert("RGB")
        w, h = im.size
        fw = w / 4  # four frames: 15 / 40 / 65 / 90 % of the run
        sq = _square(im, (int(fw) + 3, 28, int(2 * fw) - 3, h - 2))  # skip the "40% of run" label bar (26 px)
        kind = "real"
    elif os.path.exists(prev):
        im = Image.open(prev).convert("RGB")
        w, h = im.size
        n = max(1, round(w / (h - 22)))
        pw = w / n
        names = [s.get("name", "") for s in (schedule or [])]
        pick = next((i for i, nm in enumerate(names[:n]) if nm not in ("burn_in", "pre", "blank")), 1 if n > 1 else 0)
        pick = min(pick, n - 1)
        sq = _square(im, (int(pick * pw) + 2, 24, int((pick + 1) * pw) - 2, h - 2))
        kind = "simulator"
    else:
        return None, None
    sq.resize((THUMB_PX, THUMB_PX), Image.LANCZOS).save(out, quality=88, optimize=True)
    return os.path.relpath(out, os.path.join(DOCS, "experiments")), kind


def card(exp_id, d, text, thumb, kind):
    page = text["page"]
    name = exp_id.split("/", 1)[1] if "/" in exp_id else exp_id
    loop = d.get("loop") or "?"
    tags = [f'<span class="exp-tag exp-{loop}">{loop} loop</span>', f'<span class="exp-tag">{fmt_duration(d.get("duration_s"))}</span>']
    if d.get("balanced"):
        tags.append('<span class="exp-tag exp-bal">counterbalanced</span>')
    legacy = ", ".join("<code>" + x.replace("_", "_<wbr>") + "</code>" for x in d.get("legacy") or [])
    alt = f"{exp_id}: " + ("frame from a real rig session" if kind == "real" else "simulator preview")
    lines = [f"-   [![{alt}]({thumb}){{ .exp-thumb loading=lazy }}]({page})" if thumb else "-   ",
             "",
             f"    [**{name}**]({page}){{ .exp-name }}",
             "",
             "    " + " ".join(tags),
             "",
             f"    {text['sees'][:1].upper() + text['sees'][1:]}",
             ""]
    if legacy:
        lines += [f"    <span class=\"exp-legacy\">legacy: {legacy}</span>", ""]
    return "\n".join(lines)


def build():
    texts = yaml.safe_load(open(os.path.join(ASSETS, "catalogue.yaml")))["experiments"]
    ids = registry.discover(ROOT)
    missing = [e for e in ids if e not in texts]
    if missing:
        raise SystemExit(f"catalogue.yaml has no entry for: {', '.join(missing)}")
    logging.disable(logging.WARNING)
    info = {e: registry.describe(e, ROOT) for e in ids}
    thumbs = {e: make_thumb(e, info[e].get("schedule")) for e in ids}

    by_fam = {f[0]: [] for f in FAMILIES}
    for e in [x for x in texts if x in ids]:  # catalogue.yaml order (curated), not alphabetical
        fam = FAMILY_OF.get(e.split("/", 1)[0], e.split("/", 1)[0])
        by_fam.setdefault(fam, []).append(e)

    fam_cards = ['<div class="grid cards exp-cards exp-families" markdown>', ""]
    for fam, title, page, blurb, rep in FAMILIES:
        n = len(by_fam.get(fam, []))
        thumb = thumbs.get(rep, (None, None))[0]
        fam_cards += [f"-   [![{title}]({thumb}){{ .exp-thumb loading=lazy }}]({page})", "",
                      f"    [**{title}**]({page}){{ .exp-name }}", "",
                      f"    <span class=\"exp-tag\">{n} experiment{'s' if n != 1 else ''}</span>", "",
                      f"    {blurb}", ""]
    fam_cards += ["</div>"]

    cat = []
    for fam, title, page, blurb, _ in FAMILIES:
        cat += [f"### {title} {{ #cat-{fam} }}", "", f"{blurb} Details, parameters and pictures: [{title}]({page}).", "",
                '<div class="grid cards exp-cards" markdown>', ""]
        for e in by_fam.get(fam, []):
            cat.append(card(e, info[e], texts[e], *thumbs[e]))
        cat += ["</div>", ""]
    return "\n".join(fam_cards), "\n".join(cat).rstrip()


def replace(text, marker, body):
    pat = re.compile(rf"(<!-- {marker} -->\n).*?(<!-- /{marker} -->)", re.S)
    if not pat.search(text):
        raise SystemExit(f"marker <!-- {marker} --> not found in {INDEX}")
    return pat.sub(lambda m: m.group(1) + body + "\n" + m.group(2), text)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="exit 1 if index.md would change")
    args = ap.parse_args()
    fams, cat = build()
    old = open(INDEX).read()
    new = replace(replace(old, "FAMILIES", fams), "CATALOGUE", cat)
    if args.check:
        print("up to date" if new == old else "index.md is out of date: run docs/tools/experiment_catalogue.py")
        return 0 if new == old else 1
    if new != old:
        open(INDEX, "w").write(new)
    print(f"{len(registry.discover(ROOT))} experiments, thumbnails in {os.path.relpath(THUMBS, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
