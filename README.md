# Horological Gears

An Autodesk Fusion add-in that builds watch and clock **wheels and pinions**
to NIHS/CNC proportions. Pick a circle in your design and get a correctly
shaped gear, placed on it, with its arbor.

📄 **[Project page and full control reference](https://iagoandreu.github.io/horological-gears/)**

![The Horological Wheel / Pinion dialog, with a glass-previewed 25-tooth wheel beside an existing pinion](assets/ui-preview.jpg)

## How it works

1. **Pick a circle** — any sketch circle or circular edge, such as an arbor
   hole or another gear's pitch circle.
2. **Watch the preview** — tooth count and diameters are solved from that
   circle and update live. The gear is shown as transparent blue glass, so
   it never looks like finished geometry.
3. **Click OK** — you get a solid gear centred on the circle, with its
   shaft-and-pivots arbor.

## Install

Requires Autodesk Fusion. Nothing else.

Copy the inner `HorologicalGears` folder into Fusion's add-ins directory:

```
# macOS
~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns/

# Windows
%appdata%\Autodesk\Autodesk Fusion 360\API\AddIns\
```

On macOS you can symlink instead of copying, so edits take effect without
keeping two copies:

```sh
ln -s "$PWD/HorologicalGears" \
  "$HOME/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns/HorologicalGears"
```

Restart Fusion. The command appears in **Design → SOLID → Create** as
**Horological Wheel / Pinion**. If it does not show up, open
**Utilities → Add-Ins → Scripts and Add-Ins → Add-Ins**, select
**Horological Gears** and click **Run**.

## What it makes

The tooth form is the circular-arc approximation used in NIHS/CNC
horological practice — not an involute, and despite the common name, not a
true cycloid either.

- **Wheels** (Z > 20) — radial flanks to the pitch circle, then a single
  ogive arc of radius `2.4·m` to a pointed tip, with a `1.0·m` blend where
  the two meet.
- **Pinions** (Z ≤ 20) — radial flanks too, *not* a parallel-sided leaf.
  The addendum arc is tangent to the flank at the pitch circle, so its
  radius follows from the tooth count.
- **Both** — root fillet `0.5·m` and a 0.03 mm tip fillet. Standard
  proportions (`D + 2.7m` / `D − 3.0m` / `1.5m` on wheels) are the
  defaults and all remain editable.
- **Arbor** — optional shaft with a pivot at each end. Separate press-fit
  body on a wheel; joined into a pinion, so the leaves sit straight on the
  arbor.

Works in both assembly and Part Design documents: where only one component
is allowed, the gear is created as a body in the root component instead.

## Development

`HorologicalGears/lib/gear_math.py` has no Fusion imports, so the geometry
can be checked with plain Python:

```sh
cd HorologicalGears/lib
python3 -c "
import gear_math as gm
p = gm.compute_params(gm.WHEEL, 40, 0.1)
print(p['pitch_diameter'], p['outer_diameter'], p['root_diameter'])
"
```

See [`HorologicalGears/README.md`](HorologicalGears/README.md) for the
geometry in detail, how the tooth is constructed, the icon and tool-clip
pipelines, and the Fusion API quirks worth knowing before editing.

## Licence

MIT. Not affiliated with Autodesk.
