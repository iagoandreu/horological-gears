#!/usr/bin/env python3
"""Build the command's tool clip -- the image Fusion shows in the tooltip
when the cursor rests on the toolbar button, before any click.

    python3 resources/make_toolclip.py        # needs Pillow + numpy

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

TRANSPARENT BACKGROUND
    The renders arrive on solid black, which shows up in the tooltip as a
    hard black rectangle. Painting Fusion's own tooltip grey behind it
    (rgba(68,68,68) per its platform/tooltip.css) would only be correct for
    the dark theme -- on a light one the patch would be too dark. So the
    black is keyed out to real transparency and the tooltip's own background
    shows through, whatever it happens to be.

    The key is connectivity-based, not a plain threshold: only near-black
    pixels REACHABLE FROM THE BORDER become transparent, so genuinely dark
    parts of the subject (the steel arbor, the shaded tooth flanks) stay
    opaque. The mask is then grown by a pixel to swallow the dark
    antialiased fringe that would otherwise ring each shape.

SIZE
    304 px wide, matching Fusion's own tool clips (135 of the 300 sampled in
    the app bundle are exactly 304x188). Stacked rather than side by side:
    the renders are ~2.14:1, so two side-by-side panels would be squeezed to
    146 px wide each, whereas stacking gives both the full 304. Fusion ships
    tall clips too (CreateManufacturingModel-ToolClip.png is 298x333), so a
    two-row clip stays inside its own conventions.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageOps
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "toolclip.png")

# Just the finished result. A two-panel before/after was tried and looked
# tall and busy in the tooltip: the two scenes share most of their content
# (the same pinion, the same framing), so side by side they read as a
# near-duplicate rather than as a sequence. One clear picture of the outcome
# does the job. Set this to (1, 3) to get the stacked before/after back.
STAGES = (3,)
WIDTH = 304
GAP = 10
PAD_X = 8           # breathing room inside each panel
PAD_Y = 6

# Below this luma a pixel is a candidate for "background" -- but only counts
# if it is also connected to the border. Generous: the renders are on black.
KEY_THRESHOLD = 42
# Grown by this much to eat the dark antialiased fringe around each shape.
KEY_GROW_PX = 1
# Mid grey reads against both a light and a dark tooltip.
CHEVRON = (150, 150, 150, 255)


def content_box(im, threshold=24, pad=10):
    """Bounding box of the non-black subject, with a little padding."""
    a = np.asarray(im.convert("RGB")).astype(int).sum(axis=2)
    ys, xs = np.nonzero(a > threshold)
    if len(xs) == 0:
        return (0, 0, im.width, im.height)
    x0, x1 = max(int(xs.min()) - pad, 0), min(int(xs.max()) + 1 + pad, im.width)
    y0, y1 = max(int(ys.min()) - pad, 0), min(int(ys.max()) + 1 + pad, im.height)
    return (x0, y0, x1, y1)


def key_out_black(im):
    """RGB on black -> RGBA with the background transparent."""
    lum = im.convert("L")
    candidate = lum.point(lambda p: 255 if p < KEY_THRESHOLD else 0)

    # Keep only the candidate region reachable from the border, so dark parts
    # enclosed by the subject (arbor, shaded flanks) are not punched out.
    w, h = candidate.size
    seeds = [(0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1),
             (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2)]
    for xy in seeds:
        if candidate.getpixel(xy) == 255:
            ImageDraw.floodfill(candidate, xy, 128, thresh=0)
    background = candidate.point(lambda p: 255 if p == 128 else 0)

    if KEY_GROW_PX:
        background = background.filter(
            ImageFilter.MaxFilter(2 * KEY_GROW_PX + 1))

    alpha = ImageOps.invert(background).filter(ImageFilter.GaussianBlur(0.5))
    out = im.convert("RGBA")
    out.putalpha(alpha)
    return out


def premultiplied_resize(img, size):
    """Resize RGBA without the transparent black bleeding into the edges."""
    a = np.asarray(img).astype(np.float64)
    rgb, alpha = a[..., :3], a[..., 3:4] / 255.0
    pm = np.concatenate([rgb * alpha, alpha * 255.0], axis=-1)
    small = Image.fromarray(np.clip(pm, 0, 255).astype(np.uint8), "RGBA") \
        .resize(size, Image.LANCZOS)
    b = np.asarray(small).astype(np.float64)
    prgb, palpha = b[..., :3], b[..., 3:4] / 255.0
    with np.errstate(divide="ignore", invalid="ignore"):
        straight = np.where(palpha > 0, prgb / np.maximum(palpha, 1e-6), 0.0)
    return Image.fromarray(np.concatenate(
        [np.clip(straight, 0, 255), palpha * 255.0], axis=-1).astype(np.uint8),
        "RGBA")


def panel(path, max_width):
    """One stage: keyed, cropped to its subject, scaled to max_width.

    The canvas is sized from the artwork rather than the artwork padded into
    a fixed canvas -- with a transparent background any surplus is just dead
    space in the tooltip.
    """
    im = Image.open(path).convert("RGB")
    im = im.crop(content_box(im))
    im = key_out_black(im)
    scale = max_width / im.width
    return premultiplied_resize(
        im, (max_width, max(int(round(im.height * scale)), 1)))


def main():
    paths = [os.path.join(HERE, "Stage_%d_add-in.jpg" % n) for n in STAGES]
    missing = [p for p in paths if not os.path.isfile(p)]
    if missing:
        sys.exit("missing stage render(s):\n  " + "\n  ".join(missing))

    panels = [panel(p, WIDTH - 2 * PAD_X) for p in paths]
    height = (sum(p.height for p in panels)
              + GAP * (len(panels) - 1) + 2 * PAD_Y)
    sheet = Image.new("RGBA", (WIDTH, height), (0, 0, 0, 0))

    y = PAD_Y
    for i, p in enumerate(panels):
        sheet.alpha_composite(p, (PAD_X, y))
        y += p.height
        if i < len(panels) - 1:
            # A chevron in the gap, so the rows read as a sequence.
            d = ImageDraw.Draw(sheet)
            cx, cy = WIDTH // 2, y + GAP // 2
            d.polygon([(cx - 7, cy - 3), (cx + 7, cy - 3), (cx, cy + 4)],
                      fill=CHEVRON)
            y += GAP

    sheet.save(OUT, "PNG", optimize=True)
    opaque = (np.asarray(sheet)[..., 3] > 8).mean() * 100.0
    print("stages      %s" % (STAGES,))
    print("background  transparent (keyed from black, grown %d px)" % KEY_GROW_PX)
    print("wrote       %s  %dx%d  %.1f KB  %.1f%% opaque"
          % (os.path.basename(OUT), sheet.width, sheet.height,
             os.path.getsize(OUT) / 1024.0, opaque))


if __name__ == "__main__":
    main()
