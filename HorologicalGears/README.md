# Horological Gears — Fusion 360 Add-In

**Command: SOLID → Create → "Horological Wheel / Pinion"**

> Renamed from "Cycloidal Gear (Horology)" in v2.0. The old name was a
> misnomer: this tooth form is not a cycloid. Both flanks are **circular
> arcs** — an ogive (gothic-arch) arc of given radius `2.4·m` on the wheel,
> and a tangency-derived arc on the pinion — which is the shop
> approximation NIHS/CNC practice and the reference file both use.

Parametric generator for NIHS/CNC-style horological wheels and pinions.
The diameter and thickness coefficients come from `Cartel Taller.html`;
**the actual tooth construction was reverse-engineered from the hand-built
reference in the Fusion document "Horological Gears Automation v2"**
(Sketch1 = wheel Z=40 m=0.1, Sketch2 = pinion Z=12 m=0.1). Where the
poster and the reference disagreed, the reference won — see
`lib/gear_math.py`'s docstring for the exact measurements.

The generated wheel and pinion now match that reference **exactly**: same
face count (403 / 108), same face areas to 6 decimal places, and the same
volume (3.563688 mm³ / 0.592819 mm³).

## What it builds

Both types share one tooth topology:

> root-circle arc → radial flank → addendum arc → pointed apex

- **Wheel** (Z > 20, brass/bronze): radial dedendum flanks from the root
  to the pitch circle, then a single circular "ogive" arc of radius
  `2.4·m` to a pointed apex on the tip circle. That arc is *not* tangent
  to the flank, so a **convex blend fillet of `1.0·m` is added at the
  pitch-circle kink** — the reference has 80 such faces, and omitting it
  was the single biggest error in the earlier guess-based version.
- **Pinion** (Z ≤ 20, steel): also **radial** flanks — *not* a
  parallel-sided leaf. The addendum arc radius is **derived** from a
  tangency condition (tangent to the flank at the pitch circle, passing
  through the apex), so there is no kink and no blend fillet. For
  Z=12 m=0.1 this gives `R = 0.08479 mm ≈ 0.848·m`, not the `0.625·m`
  semicircle the poster implies. The coefficient drifts with tooth count
  (`0.790·m` at Z=6 → `0.876·m` at Z=20), so it is always computed.
- **Both**: root fillet `0.5·m`, concave, tangent to the root cylinder
  *and* the flank; plus a **fixed `0.03 mm`** fillet rounding the apex.
  That tip fillet makes the real outside diameter smaller than nominal
  `Da` (wheel: 4.2434 rather than 4.27 mm) — the dialog reports both.
- Tooth thickness is a straight **chord** at the pitch circle, so the
  half-tooth angle is `asin((t/2)/r_pitch)`, not `t/(2·r_pitch)`.
- The poster's multipliers (`Da = D + 2.7m`, `Df = D − 3.0m`, thickness
  `1.5m` / `1.25m`, ogive radius `2.4m`) are confirmed verbatim by the
  reference's own sketch expressions, and stay editable under
  **Advanced NIHS/CNC coefficients**.

### Centre / arbor

Matching the reference, the arbor is modelled as **real geometry**, not as
a counterbored seat: a shaft carrying a pivot at each end with a fillet at
each shoulder (defaults Ø0.6 shaft, Ø0.3 pivots, 0.25 pivot length,
0.05 shoulder fillet — absolute mm, not module-scaled, exactly as the
reference dimensions them).

- **Wheel** → Ø0.6 through bore, and the arbor as a **separate body**
  (press fit).
- **Pinion** → **no bore**; the arbor is **joined into** the pinion, i.e.
  the leaves are cut straight onto the steel arbor. This is automatic
  because a pinion's root diameter falls under the 1.50 mm threshold
  where NIHS/CNC guidance calls for it.

## Install

**Already installed.** This folder is symlinked into Fusion's AddIns
directory, so edits here take effect on the next add-in reload — there is
no second copy to keep in sync:

```
~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns/HorologicalGears
    -> .../Cycloidal Gear Builder Horology/HorologicalGears
```

The manifest sets `runOnStartup: true`, so it loads with Fusion. The
command appears in **Design workspace → SOLID tab → Create panel** as
**"Horological Wheel / Pinion"** (promoted, so it's visible in the panel
rather than buried in the overflow).

To recreate the link from scratch:

```sh
ln -s "$PWD/HorologicalGears" \
  "$HOME/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns/HorologicalGears"
```

On Windows the AddIns directory is `%appdata%\Autodesk\Autodesk Fusion 360\API\AddIns\`
(copy the folder, or use `mklink /D`).

If it doesn't appear: **Utilities → Add-Ins → Scripts and Add-Ins →
Add-Ins tab**, select **Horological Gears**, click **Run**. If it isn't
listed at all, check the manifest `id` is a valid GUID — Fusion silently
ignores add-ins whose manifest won't parse, which is what happened to the
v1 folder (its `id` ended in `-cycloidalgearhorology`, which is not hex).

### Naming and labels

The command is **"Horological Wheel / Pinion"** — deliberately no `&`.
Fusion treats `&` in a command name as a **menu mnemonic marker**, so
"Wheel & Pinion" renders as "Wheel Pinion" (with the P underlined) in the
Create dropdown while the toolbar button shows it literally. A slash
avoids the mismatch.

The **Type** radio labels are "Wheel (Z > 20, ogive arc)" and
"Pinion (Z ≤ 20, tangent arc)" — plain English, and they name the actual
difference between the two forms.

### Troubleshooting

Any exception in a handler is appended to **`last_error.log`** in this
folder (as well as being shown, for the ones worth interrupting you over).
Preview failures and input-validation glitches are logged silently rather
than popping a dialog on every keystroke, so check that file if the
command misbehaves without saying why.

**⚠ Fusion caches add-in Python modules.** Editing a file and pressing
Stop + Run re-executes `run()` but re-uses the *old* module objects from
`sys.modules`, so the fix does not take effect — and because `linecache`
also caches source lines, the traceback keeps printing the old line, which
makes it look like the edit never happened. `HorologicalGears.py` now
purges its own submodules (and calls `linecache.checkcache()`) at the
start of `run()`, so Stop + Run is a real reload. Icons still need a full
restart; see the icon section.

A related symptom: if the add-in gets registered from *two* paths (say the
project folder added by hand via **+**, plus the AddIns symlink), Fusion
loads two independent copies that both register the same command id and
fight over it. Keep exactly one entry in the Add-Ins list.

**⚠ Part Design documents allow only ONE component.** `addNewComponent`
fails there with *"Part Design documents can only contain one component"*,
so the add-in now builds a new component only when the document permits
one, and otherwise builds the gear as **bodies in the root component** —
which is how the hand-built reference is organised anyway. Positioning is
therefore done by moving the finished bodies, not by an occurrence
transform, so it works identically in both document types.

Building into the root made one latent bug dangerous: the join used to
collect *every* body in the component, which in a Part Design document
would have swallowed the user's existing gears. It now tracks only the
bodies that call created (including the circular pattern's own output).

**⚠ Fusion rejects an IDENTITY transform** in `MoveFeatureInput.
defineAsFreeMove` with *"RuntimeError: 3 : invalid transform"*. Every other
transform (pure translation, rotation+translation, legacy `createInput`)
is accepted — only the zero move fails. That is not exotic: it happens
whenever the picked reference circle is already centred on the world
origin, which is exactly where the reference wheel's own bore sits.
`_move_bodies` now skips the move when `is_identity(matrix)`.

This one hid for a while because preview failures were logged but not
shown. They are now also surfaced in the dialog's info box
("⚠ Preview failed: ..."), written from `_recompute` — never from the
preview handler itself, which is not allowed to touch inputs.

Five bugs worth remembering, all fixed:

- **`inputChanged` hands you the wrong input list.** `args.inputs` is the
  *changed input's container*, not the command's full list, so looking up a
  different input returns `None` — which is why picking a reference circle
  died with `'NoneType' object has no attribute 'selectedItem'`. Use
  `args.firingEvent.sender.commandInputs` instead.
- **`CommandInput.name` is read-only.** Assigning it raises
  `AttributeError: property '_get_name' ... has no setter`. It was being
  assigned in `_update_visibility` to reword the ogive-coefficient label
  per gear type — and because `_update_visibility` runs from the very
  first `_recompute` during `commandCreated`, it aborted the whole dialog
  set-up: no diameters, no info text, and OK did nothing. Labels are
  static now; per-type state is shown by greying inputs out instead.
- **OK appeared to do nothing.** The preview and execute handlers were
  calling the same routine that refreshes the read-only fields, i.e. they
  wrote to command inputs. Fusion forbids that from inside
  `executePreview`/`execute`; it raised, which popped an error dialog and
  left the command unable to finish. Input reading and geometry solving now
  live in `_solve`, which never writes to inputs; only `_recompute`
  (driven by `commandCreated` / `inputChanged`) may.
- **`isValidResult = True` during preview.** That tells Fusion the preview
  *is* the result and to skip `execute` entirely — another way for OK to
  look inert. It is now set only on the real execute.

### Reloading after a code change

Fusion caches add-in modules. After editing, either **Stop** and **Run**
it again in the Add-Ins dialog, or restart Fusion. Note that Stop + Run
reloads *code* but **not icons** — see the icon section below.

## Icon

The command icon is generated from a render of the reference assembly,
`resources/Horological Gears Automation v2.png` (wheel and pinion meshed,
transparent background). Drop a new export in under that name and re-run:

```sh
python3 resources/make_icons.py     # needs Pillow + numpy
```

Output goes to `resources/icons/`, which is what `entry.py`'s
`ICON_FOLDER` points at.

### ⚠ `@2x` is required, or the large toolbar button stays blank/stale

Shipping only `16x16.png`, `32x32.png`, `64x64.png` is **not enough** on a
HiDPI display (this machine is 3840×2160): the small row in the Create
dropdown renders fine, but the **large promoted toolbar button** does
not, because Fusion asks for the `@2x` file. Checked against Fusion's own
Create-panel commands — Extrude, Sweep, Rib, Loft, Mirror under
`…/Applications/Fusion/Fusion/UI/FusionUI/Resources/` — most ship only
`16x16`, `16x16@2x`, `32x32`, `32x32@2x` (+ `-dark`). So:

| Logical name | 1× | `@2x` | Used for |
| --- | --- | --- | --- |
| `16x16` | 16 px | **32 px** | menu / list rows |
| `32x32` | 32 px | **64 px** | **the large toolbar button** |
| `64x64` | 64 px | 128 px | extra; only Mirror ships 64px at all |

Each is also written as `-dark` (same artwork — the render reads on both
themes) and `-disabled` (desaturated to mid-grey at 40% opacity), for 18
files total.

### ⚠⚠ Only a full Fusion restart picks up new icons

Fusion loads command bitmaps lazily and caches them for the lifetime of
the process. Two things that do **not** work, both tried and measured
(Fusion never reopened the files — checked via access times):

- **Stop + Run** from *Utilities → Add-Ins*. Deleting and recreating the
  command definition does not invalidate the cache.
- **Pointing the command at a brand-new resource folder path.** The cache
  is not keyed on the path.

So after changing artwork: **quit Fusion and reopen it.** The files on
disk are correct in the meantime; it is purely an in-memory cache.

## Preview material

The live preview is painted with a copy of the appearance library's
**`Glass (Green)`**, retinted, and stored in the design as
`Horological Gears Preview (glass)`:

| Setting | Value | Property name in the API |
| --- | --- | --- |
| Colour (transmission tint) | RGB 51, 251, 255 | the **last** `Color` |
| Roughness | 1.0 | `Roughness` |
| Absorption Distance | 20 mm | `Transparent Distance` |
| Refractive Index | 1.52 | `IOR` |

Three traps, all of which cost a round trip:

- **Use a glass, not a translucent plastic.**
  `Plastic - Translucent Matte (Blue)` renders *solid* in the normal shaded
  view — its translucency only shows under ray tracing — and its blue is
  muddy/purple. A `Glass` base is genuinely see-through in the viewport.
- **A glass appearance has TWO properties called `Color`.** An early one is
  the white surface colour; a later one tints the transmitted light, and
  that is what the UI's single swatch edits. Matching by name alone
  recolours the wrong one, so the code takes the *last* `ColorProperty`.
- **The UI labels are not the API names**: "Absorption Distance" is
  `Transparent Distance` (already in mm, not internal cm) and "Refractive
  Index" is `IOR`.

`Appearances.itemByName` **raises** on an unknown name rather than
returning `None`, so every lookup goes through a guarded helper, and the
whole appearance step is wrapped so a renamed library entry can only make
the preview look solid — never fail the build. Committed geometry is left
on the default material.

### Tool clip (the hover tooltip image)

`resources/toolclip.png` is what Fusion shows in the tooltip when the
cursor rests on the toolbar button, before any click. It is wired up in
`entry.py` via `CommandDefinition.toolClipFilename`, and rebuilt with:

```sh
python3 resources/make_toolclip.py
```

It stacks two of the three `Stage_*_add-in.jpg` renders: **stage 1** (the
bare reference circle beside an existing pinion) above **stage 3** (the
committed wheel with its arbor, meshing), with a chevron between them.

Stage 2 — the glass preview — was left out on purpose. A tooltip has to
answer *"what will this give me?"*, and input → outcome answers that in one
glance, whereas a transient UI state reads as odd out of context. 1 and 3
are also the pair with the largest visual difference, which matters at this
size. Swap `STAGES = (1, 3)` in the script if you would rather advertise the
live preview.

Sized 304 px wide to match Fusion's own clips (135 of 300 sampled in the app
bundle are exactly 304×188) and **stacked** rather than side by side: the
renders are ~2.14:1, so two side-by-side panels would be squeezed to 146 px
each. Fusion ships tall clips too — its
`CreateManufacturingModel-ToolClip.png` is 298×333 — so a 304×274 two-row
clip stays within convention.

The background is **transparent**, not painted. The renders arrive on solid
black, which shows in the tooltip as a hard black rectangle. Filling it with
Fusion's own tooltip grey (`rgba(68,68,68,0.95)`, from its
`platform/tooltip.css`) would only be right for the dark theme — on a light
one the patch would be too dark — so the black is keyed out and the
tooltip's own background shows through, whatever it is.

The key is **connectivity-based, not a plain threshold**: only near-black
pixels reachable from the border go transparent, so genuinely dark parts of
the subject — the steel arbor, the shaded tooth flanks — stay opaque. The
mask is then grown by 1 px to swallow the dark antialiased fringe that would
otherwise ring every shape, and the downscale is done on premultiplied alpha
so the transparent black cannot bleed back into the edges.

### Framing and resampling

- **Framing / centring.** The subject is cropped tight to its alpha
  bounding box (1002×653, i.e. 1.53:1) then padded to a square with a 2%
  margin and centred on that bbox, giving equal opposing margins
  (L/R 20/20 px, T/B 194/195 px) and spanning ~96% of the icon width. That is the most zoom possible without
  clipping. Cropping to a square to fill the height as well was tried and
  rejected — the pinion sits at the lower right, so any square tighter
  than the subject's width slices it off the corner. Centring on the
  opaque centroid was rejected for the same reason: it pulls toward the
  heavy brass wheel and pushes the pinion into the corner. The vertical
  air is the unavoidable cost of a 1.53:1 subject in a square icon.
- **Premultiplied downsampling.** The render's transparent pixels carry a
  dark grey RGB. Resizing straight RGBA bleeds that into the brass rim and
  dirties every icon — very obvious at 16 px.
- **Graduated sharpening** by *real* pixel size (70/50/25/15% for
  16/32/64/128 px). Small icons lose the most detail, but heavy unsharp
  leaves a cream halo on the rim that reads as a glow on a dark
  background.

The pinion in the current render sits at luminance ≈80, giving +37 against
Fusion's dark panel (≈43) and reading cleanly on the light panel (≈240)
too. An earlier near-black pinion measured ≈49 (+6) and effectively
vanished on the dark theme — worth re-checking if the render is redone.

## Using it

1. Pick **Wheel** or **Pinion** at the top of the dialog.
2. Either:
   - type **Z** (teeth) and **m** (module) directly, or
   - tick **"Auto from reference circle"** — this enables the
     **Reference circle** picker just below it (it stays visible but
     greyed out until the box is ticked). Select any sketch circle or
     circular edge (e.g. an existing arbor hole or another gear's pitch
     circle), choose whether to solve for **Z** (you give the module) or
     for **m** (you give the tooth count), and the dialog fills in the
     missing value — e.g. select a 4 mm circle, set `m = 0.1`, and it
     resolves to `Z = 40`. The circle also **positions** the gear: the
     component is centred on it, and tilted to its plane if it is not
     parallel to XY. The info line reports the centre it will use.
3. Review **Diameters** (pitch / outer / root / circular pitch — read
   only, always kept consistent with Z, m and the coefficients),
   **Thicknesses** (axial face width, defaulting to the reference value
   for the selected type), and **Fillets**:
   - **Root fillet** (`0.5·m`) — editable.
   - **Pitch blend fillet** (`1.0·m`) — wheels only; hidden for pinions,
     whose addendum arc is tangent to the flank so there is no kink.
   - **Tip fillet** (`0.03 mm`, fixed in the reference) — editable.
4. Open **Advanced NIHS/CNC coefficients** only if you need to deviate
   from the reference defaults (addendum, dedendum, tooth-thickness and,
   for wheels, the ogive multiplier). For pinions the addendum-arc field
   is disabled and labelled *derived by tangency*, because its radius is
   computed rather than chosen.
5. Choose the **Center / arbor** mode:
   - **Solid** — no bore at all.
   - **Through hole** — a single cylindrical bore of the given diameter.
   - **Arbor (shaft + pivots)** — the reference's arrangement: shaft Ø,
     pivot Ø, pivot length, shoulder fillet and per-side shaft
     protrusion. On a **wheel** this bores the gear and builds the arbor
     as a separate press-fit body; on a **pinion** it leaves the gear
     unbored and joins the arbor in.
6. The dialog live-previews the actual solid as you edit any field. The
   preview is painted as **transparent cyan glass** so it reads as
   provisional; clicking **OK** rebuilds it in the normal material. Click
   **OK** to commit — every run creates a **new component**
   (`Wheel_Z##_m#.###` / `Pinion_Z##_m#.###`) at the model origin, so
   nothing you already have is touched; move/joint it into place
   afterwards.

Switching between **Wheel** and **Pinion** resets the coefficients,
fillets, face width and arbor fields to that type's reference defaults.

The info box at the bottom reports the derived addendum-arc radius, the
real outside diameter after the tip fillet, the nominal backlash against
a same-module mating gear, and flags when a pinion's root diameter falls
under 1.50 mm — at that size NIHS/CNC guidance is to cut the pinion solid
onto its steel arbor rather than drilling a bore, which is exactly what
**Arbor** mode does for pinions.

## How it matches your reference

The tooth was calibrated against the hand-built example in
"Horological Gears Automation v2" by reading its sketch dimensions, sketch
curves and finished B-Rep faces over a live Fusion connection. Every
relationship below is a measured fact, not an interpretation:

| Feature | Reference (measured) | Generated |
| --- | --- | --- |
| Wheel faces / volume | 403 / 3.563688 mm³ | 403 / 3.563688 mm³ |
| Pinion faces / volume | 108 / 0.592819 mm³ | 108 / 0.592819 mm³ |
| Ogive arc | 80 faces R=0.24, axis r=1.9641 | identical |
| Pitch blend fillet | 80 faces R=0.10, axis r=1.9905 | identical |
| Root fillet | 80 faces R=0.05, axis r=1.90 | identical |
| Tip fillet | 40 faces R=0.03, axis r=2.0917 | identical |
| Pinion addendum arc | 24 faces R=0.08479, axis r=0.60596 | identical |
| Arbor | Ø0.6 shaft, Ø0.3 pivots, torus 0.2/0.05 | identical |

### The reference's feature tree, and what the add-in does per step

Read from the live document, including the extrude extents
(`distanceOne` / `distanceTwo` on the two-sided ones):

| Reference | What it is | Add-in equivalent |
| --- | --- | --- |
| `Sketch1` / `Sketch2` | layout: 5 circles + 5 lines + 2 arcs, 8 driven dims | `_draw_tooth_sector` |
| `Extrude1` 0.3 mm, 1-side | tooth **sector**, 4 profiles | one sector profile |
| `Extrude4` 0.4 / 0.1 two-sided | pinion sector, face width 0.5 | one sector profile |
| `Fillet1` 3 sets: 0.05 / 0.03 / 0.10 | root + tip + pitch blend | `_fillet_tooth`, 3 edge sets |
| `Fillet3` 2 sets: 0.05 / 0.03 | pinion root + tip (no blend) | `_fillet_tooth`, 2 edge sets |
| `C-Pattern1/2` qty 40 / 12, 360° | pattern the **filleted** sector | `circularPatternFeatures` |
| `Combine1/3` Join | weld the sectors into one rim | `_join` |
| `Extrude2` 0.4 / 0.1 · `Extrude5` 0.6 / 0.2 | Ø0.6 shaft over the gear | `_build_arbor` shaft |
| `Extrude3` 0.7 / 0.4 · `Extrude6` 0.9 / 0.5 | Ø0.3 pivot, **full length** | `_build_arbor` pivots |
| `Combine2` (own body) / `Combine4` (into pinion) | wheel press-fit vs pinion solid | `integrate` flag |
| `Fillet2` / `Fillet4` 0.05 | shoulder fillet | `_fillet_circular_edges` |

Three construction details are load-bearing if you edit the builder:

1. **The tooth is extruded as a full pitch-angle sector that reaches all
   the way in to the arbor/bore radius**, not as a bare tooth. The rim
   connecting the teeth to the arbor is part of the same profile, so the
   centre hole is inherent — no hub disc and no bore cut. Verified
   arithmetically against the reference: `Extrude1`'s four profiles total
   0.296192 mm², and an annular sector from r=0.3 to r=1.85 over 9° plus
   the tooth above the root circle is 0.296257 mm². `Extrude4` likewise
   (0.052958 vs 0.052957 mm²). A *solid* gear has no hole to start from,
   so that one case still gets a hub disc.
2. **The root fillet is only concave when that rim material is present.**
   Filleting a bare tooth rounds its toe off instead — *same radius, same
   axis offset, opposite curvature*. That difference is invisible to a
   face-count or face-area check; it shows up only in how much of the
   root cylinder stays exposed (0.653 mm² correct vs 2.990 mm² wrong).
3. **Fillets are 3D fillets applied to that one sector before the
   circular pattern**, in a single fillet feature with one edge set per
   role, so the solver runs once instead of Z times.

## Known simplifications

- Face widths default to the reference values (wheel 0.30 mm, pinion
  0.50 mm) and the arbor to the reference's absolute mm dimensions. The
  reference pinion's shaft stubs are asymmetric (0.10 mm below the
  leaves, 0.20 mm above); that asymmetry is reproduced via separate
  "protrusion below/above" fields rather than being derived from a rule.
- The generated component is placed at the model origin **only when no
  reference circle is picked**. With "auto from reference circle" on, the
  selection sets both the size *and the position*: the component is
  centred on the circle's centre, and if the circle's plane is not
  parallel to XY the component is rotated so the gear's axis follows the
  circle's normal. That is what makes it possible to drop a pinion
  straight onto an existing arbor hole at the right centre distance —
  e.g. the reference's own pair sits 2.6 mm apart (2.0 + 0.6, the sum of
  the pitch radii).
- No named/driven user parameters are created on the component; each
  **OK** click produces a fresh, independent component rather than an
  editable historical feature tied to Z/m. The reference *does* drive its
  sketches from expressions like `d1 + (2.7 * 0.1) * 1 mm`; the add-in
  bakes the resolved numbers instead. Re-run the command to get a
  different size.
