#!/usr/bin/env python3
"""Build the command's tool clip -- the image Fusion shows in the tooltip
when the cursor rests on the toolbar button, before any click.

    python3 resources/make_toolclip.py        # needs Pillow

WHICH STAGES
    The three Stage_*_add-in.jpg renders are a linear story:
      1  the bare reference circle beside an existing pinion   (the input)
      2  the glass preview appearing on that circle            (a UI state)
      3  the committed wheel with its arbor, meshing           (the result)

    The clip uses 1 -> 3. A tooltip has to answer "what will this give me?",
    and input -> outcome answers it in one glance; stage 2 is a transient UI
    state that reads as odd out of context ("why is it see-through?"). It is
    also the pair with the largest visual difference, which matters at this
    size. Change STAGES below to (1, 2) if you would rather advertise the
    live preview.

SIZE
    304 px wide, matching Fusion's own tool clips (135 of the 300 sampled in
    the app bundle are exactly 304x188). Stacked rather than side by side:
    the renders are ~2.14:1, so two side-by-side panels would be squeezed to
    146 px wide each, whereas stacking gives both the full 304. Fusion ships
    tall clips too (CreateManufacturingModel-ToolClip.png is 298x333), so a
    two-row clip stays inside its own conventions.

    Black background, because that is what the renders already have and what
    most of Fusion's own clips use.
"""
import os
import sys

from PIL import Image, ImageDraw
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "toolclip.png")

STAGES = (1, 3)
WIDTH = 304
PANEL_H = 132
GAP = 10
PAD_X = 10          # breathing room inside each panel
BG = (0, 0, 0)


def content_box(im, threshold=24, pad=12):
    """Bounding box of the non-black subject, with a little padding."""
    a = np.asarray(im.convert("RGB")).astype(int).sum(axis=2)
    ys, xs = np.nonzero(a > threshold)
    if len(xs) == 0:
        return (0, 0, im.width, im.height)
    x0, x1 = max(int(xs.min()) - pad, 0), min(int(xs.max()) + 1 + pad, im.width)
    y0, y1 = max(int(ys.min()) - pad, 0), min(int(ys.max()) + 1 + pad, im.height)
    return (x0, y0, x1, y1)


def panel(path, size):
    """One stage, cropped to its subject and centred in a black panel."""
    w, h = size
    im = Image.open(path).convert("RGB")
    im = im.crop(content_box(im))
    avail_w, avail_h = w - 2 * PAD_X, h - 8
    scale = min(avail_w / im.width, avail_h / im.height)
    im = im.resize((max(int(im.width * scale), 1), max(int(im.height * scale), 1)),
                   Image.LANCZOS)
    cell = Image.new("RGB", size, BG)
    cell.paste(im, ((w - im.width) // 2, (h - im.height) // 2))
    return cell


def main():
    paths = [os.path.join(HERE, "Stage_%d_add-in.jpg" % n) for n in STAGES]
    missing = [p for p in paths if not os.path.isfile(p)]
    if missing:
        sys.exit("missing stage render(s):\n  " + "\n  ".join(missing))

    height = PANEL_H * len(paths) + GAP * (len(paths) - 1)
    sheet = Image.new("RGB", (WIDTH, height), BG)
    for i, p in enumerate(paths):
        sheet.paste(panel(p, (WIDTH, PANEL_H)), (0, i * (PANEL_H + GAP)))

    # A chevron in the gap, so the two rows read as a sequence rather than as
    # two unrelated pictures.
    d = ImageDraw.Draw(sheet)
    cx, cy = WIDTH // 2, PANEL_H + GAP // 2
    d.polygon([(cx - 7, cy - 3), (cx + 7, cy - 3), (cx, cy + 4)], fill=(150, 150, 150))

    sheet.save(OUT, "PNG", optimize=True)
    print("stages   %s" % (STAGES,))
    print("wrote    %s  %dx%d  %.1f KB"
          % (os.path.basename(OUT), sheet.width, sheet.height,
             os.path.getsize(OUT) / 1024.0))


if __name__ == "__main__":
    main()
