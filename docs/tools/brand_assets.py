"""Transparent FlyCLOPS logos from the black-background original (no hardware).

    python docs/tools/brand_assets.py

Source: ``assets/brand/flyclops_logo_source_black.png`` (white lettering on black). Writes to
``docs/assets/brand/``:

- ``flyclops_logo_on_dark.png``   transparent background, white lettering (dark pages, dark README)
- ``flyclops_logo_on_light.png``  transparent background, the white/grey lettering turned dark
                                  (light pages, light README); the red P stays red
- ``flyclops_wordmark.png``       the on-dark logo without the tagline, cropped tight (site header)

All three drop the soft glow behind the P: off pure black it shows as a grey square.

The black background is removed by "colour to alpha" (alpha = brightest channel, colour divided
by alpha), so anti-aliased edges and the red glow behind the P stay smooth on any background.
The lens (the O) is kept opaque: its black interior is part of the mark, not background. It is
found as the filled disk of the lens's bright outer ring.
"""

import os

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SRC = os.path.join(ROOT, "assets", "brand", "flyclops_logo_source_black.png")
OUT = os.path.join(ROOT, "docs", "assets", "brand")
RED = np.array([0.84, 0.22, 0.19])  # the P outline (mean of its solid pixels, #d7382f); also the docs accent


def lens_disk(rgb):
    """Boolean masks (disk, outer ring) of the lens (the O): the bright component that, with its holes filled, is
    closest to a disk (square bounding box, filled area pi/4 of it). The red P outline is the
    runner-up (its filled area is ~0.73 of its box)."""
    bright = rgb.max(axis=2) > 170
    lab, n = ndimage.label(bright)
    h = rgb.shape[0]
    best, score = None, 1e9
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        hh, ww = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if hh < 0.5 * h:
            continue
        filled = ndimage.binary_fill_holes(lab[sl] == i)
        s = abs(hh - ww) / hh + abs(filled.sum() / (np.pi / 4 * hh * ww) - 1.0)
        if s < score:
            best, score = (sl, filled, lab[sl] == i), s
    assert best is not None and score < 0.05, "lens ring not found"
    disk, ring = np.zeros(rgb.shape[:2], bool), np.zeros(rgb.shape[:2], bool)
    disk[best[0]], ring[best[0]] = best[1], best[2]
    return ndimage.binary_dilation(disk, iterations=1), ndimage.binary_dilation(ring, iterations=1) & (rgb.max(axis=2) > 90)


def colour_to_alpha(rgb):
    """Remove black: alpha = max channel, colour = rgb / alpha."""
    f = rgb.astype(np.float32) / 255.0
    a = f.max(axis=2)
    c = np.where(a[..., None] > 1e-6, f / np.maximum(a[..., None], 1e-6), 0.0)
    return np.clip(c, 0, 1), a


def to_png(c, a, path):
    im = np.dstack([c, a[..., None]]) * 255.0
    Image.fromarray(np.round(im).astype(np.uint8)).save(path, optimize=True)


def crop_alpha(c, a, pad=6):
    ys, xs = np.nonzero(a > 0.04)
    y0, y1 = max(ys.min() - pad, 0), min(ys.max() + pad + 1, a.shape[0])
    x0, x1 = max(xs.min() - pad, 0), min(xs.max() + pad + 1, a.shape[1])
    return c[y0:y1, x0:x1], a[y0:y1, x0:x1]


def main():
    rgb = np.asarray(Image.open(SRC).convert("RGB"))
    lens, ring = lens_disk(rgb)
    c, a = colour_to_alpha(rgb)
    c[lens] = rgb[lens] / 255.0
    a[lens] = 1.0

    # the glow behind the P (and the faint haze around it, which has a square edge in the
    # source) shows as a smudge on anything but pure black: keep only pixels that are solid or
    # within 3 px of solid (the anti-aliased edges)
    near_solid = ndimage.binary_dilation(a > 0.8, iterations=3)
    no_glow = (a < 0.5) & ~near_solid & ~lens
    a = np.where(no_glow, 0.0, a)

    # on dark: white lettering as drawn
    cd, ad = crop_alpha(c, a)
    to_png(cd, ad, os.path.join(OUT, "flyclops_logo_on_dark.png"))

    # on light: neutral (grey/white) lettering outside the lens becomes dark; the red stays
    cl = c.copy()
    sat = c.max(axis=2) - c.min(axis=2)
    neutral = (sat < 0.25) & ~lens
    cl[neutral] = 0.13 + (1.0 - c[neutral]) * 0.87  # white -> #212121, grey 0.6 -> ~0.48
    cl[(sat >= 0.25) & ~lens] = RED  # unpremultiplied edge pixels come out salmon on white
    cl[ring] = 0.13 + (1.0 - c[ring]) * 0.87  # the lens's white outer ring, dark like the letters
    cl2, al2 = crop_alpha(cl, a)
    to_png(cl2, al2, os.path.join(OUT, "flyclops_logo_on_light.png"))

    # header wordmark: drop the tagline (the row of text under C L O P S, right of the "y")
    h, w = a.shape
    rows = np.nonzero(lens.any(axis=1))[0]
    lens_bottom = rows.max()
    y_tail_right = int(0.29 * w)  # the descender of "y" ends left of the tagline
    aw = a.copy()
    aw[lens_bottom + 2:, y_tail_right:] = 0.0
    cw, aw = crop_alpha(c, aw)
    to_png(cw, aw, os.path.join(OUT, "flyclops_wordmark.png"))
    print("wrote flyclops_logo_on_dark.png, flyclops_logo_on_light.png, flyclops_wordmark.png")


if __name__ == "__main__":
    main()
