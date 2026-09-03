#!/usr/bin/env python3
"""Regenerate the Fusion command icons from the source render.

    python3 resources/make_icons.py        # needs Pillow + numpy

Source: the NEWEST .png sitting directly in resources/ (currently
"Horological Gears Automation v3.png") -- a render of the reference wheel
+ pinion, meshed, on a transparent background. Drop a new export in and
re-run; newest-by-mtime wins, so the filename may be versioned freely.

WHICH FILES FUSION ACTUALLY WANTS
    Shipping only 16x16/32x32/64x64 is NOT enough: the small icon in the
    Create dropdown picks up, but the large promoted toolbar button stays
    on its old/default bitmap. Fusion's own command resources (e.g.
    .../InternalAddins/ElectronicsPackageGenerator/Resources/) ship a full
    matrix, and on a HiDPI display -- this machine is 3840x2160 -- Fusion
    asks for the "@2x" file for every logical size:

        16x16.png   16px     16x16@2x.png    32px    <- menu / list rows
        32x32.png   32px     32x32@2x.png    64px    <- LARGE toolbar button
        64x64.png   64px     64x64@2x.png   128px    <- large @ HiDPI

    plus "-dark" copies for Fusion's dark theme and "-disabled" copies for
    the greyed-out state. All of them are written here.

    Cross-checked against Fusion's own Create-panel commands (Extrude,
    Sweep, Rib, Loft, Mirror under
    .../Applications/Fusion/Fusion/UI/FusionUI/Resources/): most ship only
    16x16 + 16x16@2x + 32x32 + 32x32@2x (plus -dark), i.e. the promoted
    LARGE button is served by 32x32@2x at 64 px. 64x64 is written here too
    (Mirror ships it) but is not what the large button uses.

    NOTE: Fusion loads these lazily and caches them for the life of the
    process. RESTART FUSION to pick up new artwork. Stop+Run from the
    Add-Ins dialog does NOT work, and neither does pointing the command at
    a brand-new resource folder path -- both were tried and measured, and
    Fusion never reopened the files.

FRAMING
    The subject is cropped tight to its alpha bounding box (~1.53:1) and
    then padded to a square, centred, with a 2% margin, so it spans ~96%
    of the icon width. That is the most zoom possible while keeping the
    whole assembly. Cropping to a square to fill the height too was tried
    and rejected: the pinion sits at the lower right, so any square
    tighter than the subject's width slices it off the corner and reads as
    a mistake. The vertical air is the cost of a wide subject in a square.

DOWNSAMPLING
    Done on PREMULTIPLIED alpha. The render's fully transparent pixels
    carry a dark grey RGB; a straight RGBA resize bleeds that into the
    brass rim and dirties every icon -- very obvious at 16 px.

SHARPENING
    Graduated by REAL pixel size (not by logical name), since the small
    icons lose the most detail. Kept mild: heavy unsharp leaves a cream
    halo on the brass rim.
"""
import os
import sys

from PIL import Image, ImageFilter
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ICON_DIR = os.path.join(HERE, "icons")
# (source is chosen by modification time; see find_source)


def find_source():
    """The render to build from: the most recently modified PNG sitting
    directly in resources/.

    Newest-wins rather than a fixed filename, because the renders are
    versioned by hand ("... v2.png", "... v3.png"); pinning one name meant a
    new export was silently ignored.
    """
    pngs = [os.path.join(HERE, f) for f in os.listdir(HERE)
            if f.lower().endswith(".png") and os.path.isfile(os.path.join(HERE, f))]
    if not pngs:
        sys.exit("no source render found in %s" % HERE)
    return max(pngs, key=os.path.getmtime)

MARGIN = 0.02

# logical name -> (1x pixels, 2x pixels)
VARIANTS = {
    "16x16": (16, 32),
    "32x32": (32, 64),
    "64x64": (64, 128),
}

# real pixel size -> unsharp percentage
SHARPEN = {16: 70, 32: 50, 64: 25, 128: 15}


def premultiplied_resize(img, size):
    a = np.asarray(img).astype(np.float64)
    rgb, alpha = a[..., :3], a[..., 3:4] / 255.0
    pm = np.concatenate([rgb * alpha, alpha * 255.0], axis=-1)
    small = Image.fromarray(np.clip(pm, 0, 255).astype(np.uint8), "RGBA") \
        .resize((size, size), Image.LANCZOS)
    b = np.asarray(small).astype(np.float64)
    prgb, palpha = b[..., :3], b[..., 3:4] / 255.0
    with np.errstate(divide="ignore", invalid="ignore"):
        straight = np.where(palpha > 0, prgb / np.maximum(palpha, 1e-6), 0.0)
    return Image.fromarray(np.concatenate(
        [np.clip(straight, 0, 255), palpha * 255.0], axis=-1).astype(np.uint8), "RGBA")


def sharpen(img, percent):
    if percent <= 0:
        return img
    rgb = img.convert("RGB").filter(
        ImageFilter.UnsharpMask(radius=0.6, percent=percent, threshold=0))
    out = rgb.convert("RGBA")
    out.putalpha(img.getchannel("A"))
    return out


def disabled(img):
    """Greyed-out state: desaturate and drop to 40% opacity."""
    a = np.asarray(img).astype(np.float64)
    rgb, alpha = a[..., :3], a[..., 3:4]
    lum = (0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2])
    grey = np.repeat(lum[..., None], 3, axis=-1)
    # pull toward mid grey so it reads as inactive on either theme
    grey = grey * 0.55 + 128 * 0.45
    out = np.concatenate([np.clip(grey, 0, 255), alpha * 0.40], axis=-1)
    return Image.fromarray(out.astype(np.uint8), "RGBA")


def main():
    src = find_source()
    im = Image.open(src).convert("RGBA")
    bbox = im.getchannel("A").getbbox()
    if bbox is None:
        sys.exit("source render is fully transparent")

    subject = im.crop(bbox)
    w, h = subject.size
    side = int(round(max(w, h) * (1.0 + 2 * MARGIN)))
    # Centre on the subject's bounding box, so the margins are equal on
    # opposing sides. (Centring on the opaque centroid instead pulls toward
    # the big wheel and pushes the pinion into the corner.)
    ox, oy = (side - w) // 2, (side - h) // 2
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(subject, (ox, oy))

    print("source   %s" % os.path.basename(src))
    print("         %dx%d" % im.size)
    print("subject  %s -> %dx%d (%.2f:1)" % (bbox, w, h, w / float(h)))
    print("square   %dx%d -- subject fills %.0f%% width, %.0f%% height"
          % (side, side, 100.0 * w / side, 100.0 * h / side))
    print("centred  margins L/R = %d/%d px, T/B = %d/%d px"
          % (ox, side - w - ox, oy, side - h - oy))
    print()

    # render each distinct real pixel size once, reuse across filenames
    cache = {}
    for px in sorted(set(p for pair in VARIANTS.values() for p in pair)):
        cache[px] = sharpen(premultiplied_resize(square, px), SHARPEN.get(px, 0))
        print("  rendered %3dpx (sharpen %d%%)" % (px, SHARPEN.get(px, 0)))
    print()

    written = 0
    for name, (px1, px2) in sorted(VARIANTS.items()):
        for suffix, px in (("", px1), ("@2x", px2)):
            base = cache[px]
            # normal + dark share the artwork: the render reads on both themes
            for theme in ("", "-dark"):
                path = os.path.join(ICON_DIR, "%s%s%s.png" % (name, theme, suffix))
                base.save(path, "PNG", optimize=True)
                written += 1
            path = os.path.join(ICON_DIR, "%s-disabled%s.png" % (name, suffix))
            disabled(base).save(path, "PNG", optimize=True)
            written += 1
        print("  %-8s %3dpx (1x) / %3dpx (@2x)  + dark + disabled" % (name, px1, px2))

    print()
    print("wrote %d files to %s" % (written, ICON_DIR))
    print("RESTART FUSION to pick these up -- Stop+Run does not reload bitmaps.")


if __name__ == "__main__":
    main()
