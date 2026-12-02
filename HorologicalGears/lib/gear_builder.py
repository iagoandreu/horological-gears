"""
Fusion 360 API geometry construction for one horological gear (wheel or
pinion), driven by the parameters computed in gear_math.py.

Modelling strategy (chosen to keep the feature tree small and fillet
computation cheap regardless of tooth count):

  1. Draw ONE tooth as a flat sketch profile in local coordinates (tooth
     centreline = local +Y, gear centre = origin), then round its corners
     with Sketch.sketchArcs.addFillet. This happens ONCE.
  2. Extrude that single tooth profile into a solid body.
  3. Extrude a plain cylinder at the root diameter ("root disc").
  4. Circular-pattern the tooth body Z times about the Z axis.
  5. Combine (join) the root disc with every tooth body into one solid.
  6. Optionally bore the centre and/or model the arbor.

TOOTH FORM -- both types share the same topology, matching the hand-built
reference in "Horological Gears Automation v2" (see gear_math.py's docstring
for the measurements this was derived from):

    root-circle arc  ->  radial flank  ->  addendum arc  ->  apex
                          (mirrored on the other side)

  * The base of the tooth is the ROOT CIRCLE ARC, not a chord. This matters:
    it is what makes the root fillet a genuine concave fillet tangent to the
    root cylinder. (The previous version used a straight chord, so its root
    "fillet" was a convex rounding that the root-disc join then filled back
    in -- it had no effect on the finished solid at all.)

  * The dedendum flank is radial (a plane through the gear axis) for BOTH
    wheels and pinions. The pinion is NOT a parallel-sided leaf.

  * WHEEL addendum arc: given radius 2.4*m, not tangent to the flank, so a
    convex blend fillet of 1.0*m is added at the pitch-circle kink.
  * PINION addendum arc: radius derived from tangency to the flank at the
    pitch circle, so no blend fillet is needed.

  * Both get a fixed 0.03 mm fillet rounding the apex.

ARBOR -- modelled as real geometry rather than a counterbored seat: a shaft
carrying a pivot at each end with a fillet at each shoulder. Wheels get a
through bore and a SEPARATE arbor body (press fit); pinions are left solid
with the arbor JOINED in, because their root diameter falls below the
1.50 mm threshold at which the leaves are cut straight onto the steel arbor.
"""

import math

import adsk.core
import adsk.fusion

from . import gear_math as gm


def mm_to_cm(v_mm):
    return v_mm / 10.0


def cm_to_mm(v_cm):
    return v_cm * 10.0


def _pt(x_mm, y_mm):
    return adsk.core.Point3D.create(mm_to_cm(x_mm), mm_to_cm(y_mm), 0)


# ---------------------------------------------------------------------------
# Sketch helpers
# ---------------------------------------------------------------------------

def _end_near(curve, target_mm):
    """The SketchPoint at whichever end of `curve` is nearer to target_mm.

    Sketch fillets trim their input curves, so endpoints move as we go. Always
    locating the corner by proximity keeps later calls correct however the
    earlier ones reshaped things.
    """
    target = _pt(*target_mm)
    best, best_d = None, None
    for sp in (curve.startSketchPoint, curve.endSketchPoint):
        d = sp.geometry.distanceTo(target)
        if best_d is None or d < best_d:
            best, best_d = sp, d
    return best


def _weld(sketch, curve1, curve2, corner_mm):
    """Make curve1 and curve2 share their endpoint at corner_mm.

    addByThreePoints / addByTwoPoints each create their own endpoints, so
    curves drawn at coincident coordinates are still topologically separate --
    and Sketch.addFillet fails outright on an unwelded corner. Constraining
    the two endpoints coincident closes the chain into one loop.
    """
    p1 = _end_near(curve1, corner_mm)
    p2 = _end_near(curve2, corner_mm)
    if p1 != p2:
        sketch.geometricConstraints.addCoincident(p1, p2)


def _draw_tooth_sector(sketch, params, hub_radius):
    """Draw one sharp-cornered pitch-angle sector (tooth + its share of the
    rim) and return (profile, outline).

    Corners are rounded afterwards with a 3D fillet on the extruded body, the
    way the reference does it. The sector -- rather than a bare tooth -- is
    what makes the root fillet come out concave; see
    gear_math.tooth_sector_outline.
    """
    o = gm.tooth_sector_outline(params, hub_radius)
    lines = sketch.sketchCurves.sketchLines
    arcs = sketch.sketchCurves.sketchArcs

    # Root-circle land, sector edge -> tooth foot, on each side.
    right_land = arcs.addByThreePoints(
        _pt(*o["sector_root_right"]), _pt(*o["root_land_mid_right"]), _pt(*o["root_right"]))
    left_land = arcs.addByThreePoints(
        _pt(*o["root_left"]), _pt(*o["root_land_mid_left"]), _pt(*o["sector_root_left"]))

    # Radial dedendum flanks, root circle -> pitch circle.
    right_flank = lines.addByTwoPoints(_pt(*o["root_right"]), _pt(*o["pitch_right"]))
    left_flank = lines.addByTwoPoints(_pt(*o["pitch_left"]), _pt(*o["root_left"]))

    # Addendum arcs, pitch circle -> pointed apex on the tip circle.
    right_arc = arcs.addByThreePoints(
        _pt(*o["pitch_right"]), _pt(*o["arc_mid_right"]), _pt(*o["apex"]))
    left_arc = arcs.addByThreePoints(
        _pt(*o["apex"]), _pt(*o["arc_mid_left"]), _pt(*o["pitch_left"]))

    # Sector sides (radial) and the hub arc closing the profile. Adjacent
    # patterned sectors share these radial faces, so the join erases them.
    right_side = lines.addByTwoPoints(
        _pt(*o["sector_hub_right"]), _pt(*o["sector_root_right"]))
    left_side = lines.addByTwoPoints(
        _pt(*o["sector_root_left"]), _pt(*o["sector_hub_left"]))
    hub_arc = arcs.addByThreePoints(
        _pt(*o["sector_hub_left"]), _pt(*o["hub_mid"]), _pt(*o["sector_hub_right"]))

    # Weld the chain into a single closed loop.
    _weld(sketch, right_land, right_flank, o["root_right"])
    _weld(sketch, right_flank, right_arc, o["pitch_right"])
    _weld(sketch, right_arc, left_arc, o["apex"])
    _weld(sketch, left_arc, left_flank, o["pitch_left"])
    _weld(sketch, left_flank, left_land, o["root_left"])
    _weld(sketch, left_land, left_side, o["sector_root_left"])
    _weld(sketch, left_side, hub_arc, o["sector_hub_left"])
    _weld(sketch, hub_arc, right_side, o["sector_hub_right"])
    _weld(sketch, right_side, right_land, o["sector_root_right"])

    return _closed_profile(sketch), o


def _vertical_edge_at(body, xy_mm, tol=2e-4):
    """The straight vertical edge of `body` standing at xy_mm."""
    tx, ty = mm_to_cm(xy_mm[0]), mm_to_cm(xy_mm[1])
    for i in range(body.edges.count):
        e = body.edges.item(i)
        g = e.geometry
        if g.objectType != adsk.core.Line3D.classType():
            continue
        a, b = g.startPoint, g.endPoint
        if abs(a.x - b.x) > 1e-9 or abs(a.y - b.y) > 1e-9:
            continue  # not vertical
        if math.hypot(a.x - tx, a.y - ty) <= mm_to_cm(tol):
            return e
    return None


def _fillet_tooth(comp, body, params, outline):
    """Round the sector's vertical corners in ONE fillet feature with a
    separate constant-radius edge set per role -- root (0.5*m), apex tip
    (0.03 mm fixed) and, on wheels only, the pitch-circle blend (1.0*m).

    This mirrors the reference exactly: its Fillet1 carries three edge sets
    of 0.05 / 0.03 / 0.10 mm, applied to the single sector before the circular
    pattern so the solver runs once instead of Z times.
    """
    sets = []

    root_r = params["root_fillet"]
    if root_r > 1e-9:
        sets.append((root_r, (outline["root_right"], outline["root_left"])))

    tip_r = params["tip_fillet"]
    if tip_r > 1e-9:
        sets.append((tip_r, (outline["apex"],)))

    pitch_r = params.get("pitch_fillet", 0.0)
    if pitch_r > 1e-9:
        sets.append((pitch_r, (outline["pitch_right"], outline["pitch_left"])))

    if not sets:
        return

    fillets = comp.features.filletFeatures
    fillet_input = fillets.createInput()
    added = 0
    for radius_mm, corners in sets:
        edges = adsk.core.ObjectCollection.create()
        for xy in corners:
            e = _vertical_edge_at(body, xy)
            if e is None:
                raise RuntimeError(
                    "Could not locate the tooth edge at (%.4f, %.4f) mm to fillet it - "
                    "the tooth profile is not shaped as expected." % xy)
            edges.add(e)
        fillet_input.addConstantRadiusEdgeSet(
            edges, adsk.core.ValueInput.createByReal(mm_to_cm(radius_mm)), True)
        added += 1
    if added:
        fillets.add(fillet_input)


def _closed_profile(sketch):
    if sketch.profiles.count != 1:
        raise RuntimeError(
            "Tooth sketch produced %d closed profiles (expected 1) - "
            "the current coefficients likely make the tooth self-intersect. "
            "Try reducing the fillet radii or the ogive-radius coefficient."
            % sketch.profiles.count)
    return sketch.profiles.item(0)


# ---------------------------------------------------------------------------
# Solid helpers
# ---------------------------------------------------------------------------

def _extrude_profile(comp, profile, distance_cm, name):
    extrudes = comp.features.extrudeFeatures
    ext_input = extrudes.createInput(
        profile, adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    ext_input.setDistanceExtent(False, adsk.core.ValueInput.createByReal(distance_cm))
    ext = extrudes.add(ext_input)
    body = ext.bodies.item(0)
    body.name = name
    return body


def _extrude_cylinder(comp, diameter_mm, z0_mm, z1_mm, name,
                      operation=None, target_body=None):
    """Extrude a cylinder spanning z0_mm..z1_mm on the gear axis."""
    if z1_mm <= z0_mm + 1e-9:
        return None
    operation = operation or adsk.fusion.FeatureOperations.NewBodyFeatureOperation

    sketch = comp.sketches.add(comp.xYConstructionPlane)
    sketch.name = name + "_Sketch"
    sketch.sketchCurves.sketchCircles.addByCenterRadius(
        adsk.core.Point3D.create(0, 0, 0), mm_to_cm(diameter_mm / 2.0))

    extrudes = comp.features.extrudeFeatures
    ext_input = extrudes.createInput(sketch.profiles.item(0), operation)
    if abs(z0_mm) > 1e-9:
        ext_input.startExtent = adsk.fusion.OffsetStartDefinition.create(
            adsk.core.ValueInput.createByReal(mm_to_cm(z0_mm)))
    ext_input.setDistanceExtent(
        False, adsk.core.ValueInput.createByReal(mm_to_cm(z1_mm - z0_mm)))
    if target_body is not None:
        ext_input.participantBodies = [target_body]
    ext = extrudes.add(ext_input)

    if operation == adsk.fusion.FeatureOperations.NewBodyFeatureOperation:
        body = ext.bodies.item(0)
        body.name = name
        return body
    return None


def _join(comp, target_body, tool_bodies):
    tools = adsk.core.ObjectCollection.create()
    for b in tool_bodies:
        if b is not None and b != target_body:
            tools.add(b)
    if tools.count == 0:
        return target_body
    combines = comp.features.combineFeatures
    combine_input = combines.createInput(target_body, tools)
    combine_input.operation = adsk.fusion.FeatureOperations.JoinFeatureOperation
    combine_input.isKeepToolBodies = False
    combines.add(combine_input)
    return target_body


def _fillet_circular_edges(comp, body, radius_mm, z_positions_mm, fillet_mm, tol=1e-4):
    """Constant-radius fillet on every circular edge of the given radius that
    sits at one of the given z heights -- i.e. the arbor shoulders."""
    if fillet_mm <= 1e-9:
        return
    edges = adsk.core.ObjectCollection.create()
    for i in range(body.edges.count):
        e = body.edges.item(i)
        g = e.geometry
        if g.objectType != adsk.core.Circle3D.classType():
            continue
        if abs(cm_to_mm(g.radius) - radius_mm) > tol:
            continue
        if not any(abs(cm_to_mm(g.center.z) - z) < tol for z in z_positions_mm):
            continue
        edges.add(e)
    if edges.count == 0:
        return
    fillets = comp.features.filletFeatures
    fillet_input = fillets.createInput()
    fillet_input.addConstantRadiusEdgeSet(
        edges, adsk.core.ValueInput.createByReal(mm_to_cm(fillet_mm)), True)
    fillets.add(fillet_input)


# ---------------------------------------------------------------------------
# Centre bore / arbor
# ---------------------------------------------------------------------------

def arbor_settings(params, bore_params):
    arbor = dict(gm.arbor_defaults_for(params["gear_type"]))
    arbor.update({k: v for k, v in (bore_params or {}).items() if v is not None})
    return arbor


def sector_inner_radius(params, bore_mode, bore_params):
    """Radius at which the tooth sector starts.

    The reference runs the sector all the way in to the arbor/bore radius, so
    the rim that carries the teeth is part of the same extrusion and the
    centre hole is inherent -- no separate hub disc, no bore cut. Returns None
    for a solid gear, where a hub disc is needed instead because there is no
    hole to start from.
    """
    rf = params["root_diameter"] / 2.0
    if bore_mode == "hole":
        r = bore_params["diameter_mm"] / 2.0
        what = "Bore"
    elif bore_mode == "arbor":
        r = arbor_settings(params, bore_params)["shaft_diameter_mm"] / 2.0
        what = "Arbor shaft"
    else:
        return None
    if r <= 0:
        raise ValueError("%s diameter must be > 0" % what)
    if r >= rf * 0.95:
        raise ValueError(
            "%s Ø %.4f mm leaves no rim inside the root Ø %.4f mm - "
            "reduce it or increase Z / m." % (what, r * 2.0, rf * 2.0))
    return r


def _build_arbor(comp, gear_body, thickness_mm, arbor, integrate, name):
    """Shaft + pivots + a fillet at each shoulder.

    Built the reference's way: one full-length cylinder at the pivot diameter
    (Extrude3 / Extrude6 each span the whole arbor), plus one cylinder at the
    shaft diameter over the gear region (Extrude2 / Extrude5), joined. The
    union is a shaft with a pivot standing off each end.

    integrate=True  -> joined into gear_body, and the shaft also fills the
                       sector's central hole (pinion: leaves cut onto the arbor)
    integrate=False -> a separate body; the gear keeps its bore (wheel press fit)
    """
    shaft_d = arbor["shaft_diameter_mm"]
    pivot_d = arbor["pivot_diameter_mm"]
    shoulder = arbor["shoulder_fillet_mm"]
    # Shoulder planes: where the pivots stand off the shaft ends.
    z_lo = -arbor["protrusion_lower_mm"]
    z_hi = thickness_mm + arbor["protrusion_upper_mm"]
    pivot_span = arbor["pivot_length_mm"] + shoulder

    shaft = _extrude_cylinder(comp, shaft_d, z_lo, z_hi, name + "_Shaft")
    pivots = _extrude_cylinder(comp, pivot_d, z_lo - pivot_span, z_hi + pivot_span,
                               name + "_Pivots")

    target = gear_body if integrate else shaft
    _join(comp, target, [shaft, pivots])
    _fillet_circular_edges(comp, target, pivot_d / 2.0, (z_lo, z_hi), shoulder)
    if not integrate:
        target.name = name + "_Arbor"
    return target


def _apply_centre(comp, gear_body, params, thickness_mm, bore_mode, bore_params, name):
    """The centre hole is already inherent in the sector, so all that is left
    is the arbor itself. Returns the separate arbor body, or None."""
    if bore_mode != "arbor":
        return None
    arbor = arbor_settings(params, bore_params)
    # Follow the reference: press the bored wheel onto a separate arbor, and
    # cut the pinion's leaves straight onto its own arbor.
    integrate = params["gear_type"] == gm.PINION
    built = _build_arbor(comp, gear_body, thickness_mm, arbor, integrate, name)
    return None if integrate else built


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def placement_matrix(origin=None, normal=None):
    """Transform for the new component.

    origin -- Point3D (cm, world) to centre the gear on, e.g. the centre of
              the reference circle the user picked.
    normal -- Vector3D the gear's axis should point along; when it is not
              parallel to Z the component is rotated so the gear lies in the
              circle's plane rather than the global XY plane.
    """
    matrix = adsk.core.Matrix3D.create()
    if origin is None:
        return matrix
    if normal is not None:
        axis = normal.copy()
        if axis.length > 1e-9:
            axis.normalize()
            if abs(axis.z) < 0.999999:
                # Any reference not parallel to the axis gives us an X.
                ref = adsk.core.Vector3D.create(0.0, 0.0, 1.0)
                if abs(axis.dotProduct(ref)) > 0.9:
                    ref = adsk.core.Vector3D.create(1.0, 0.0, 0.0)
                x_axis = ref.crossProduct(axis)
                x_axis.normalize()
                y_axis = axis.crossProduct(x_axis)
                y_axis.normalize()
                matrix.setWithCoordinateSystem(origin, x_axis, y_axis, axis)
                return matrix
    matrix.translation = origin.asVector()
    return matrix


# ---------------------------------------------------------------------------
# Preview appearance
# ---------------------------------------------------------------------------

PREVIEW_APPEARANCE_NAME = "Horological Gears Preview (glass)"

# A real GLASS base, not a translucent plastic: only glass actually renders
# see-through in the normal shaded view -- "Plastic - Translucent ..." looks
# solid unless you ray-trace, and its blue is muddy/purple.
_PREVIEW_CANDIDATES = (
    "Glass (Green)",          # tinted below; the tint is what we override
    "Glass (Blue)",
    "Glass (Clear)",
    "Glass - Light Color (Blue)",
    "Glass - Medium Color (Blue)",
)

_PREVIEW_COLOR = (51, 251, 255)     # bright cyan
_PREVIEW_ROUGHNESS = 1.0
_PREVIEW_ABSORPTION_MM = 20.0       # "Absorption Distance" in the UI
_PREVIEW_IOR = 1.52                 # "Refractive Index" in the UI


def _by_name(container, name):
    """itemByName raises on an unknown name instead of returning None."""
    try:
        return container.itemByName(name)
    except Exception:
        return None


def _set_prop(prop, value):
    try:
        prop.value = value
    except Exception:
        pass


def _tune_preview_appearance(appearance):
    """Force the glass to bright cyan with the requested optical settings.

    Property names differ from the UI labels: "Absorption Distance" is
    `Transparent Distance` (already in mm) and "Refractive Index" is `IOR`.

    A glass appearance exposes TWO properties called `Color`: an early one
    holding the white surface colour, and a later one that tints the
    transmitted light -- the latter is what the UI's single swatch edits, so
    matching by name alone would recolour the wrong one. Take the last.
    """
    props = appearance.appearanceProperties
    colors = []
    for k in range(props.count):
        p = props.item(k)
        kind = p.objectType.split("::")[-1]
        if kind == "ColorProperty":
            colors.append(p)
        elif p.name == "Roughness":
            _set_prop(p, _PREVIEW_ROUGHNESS)
        elif p.name == "Transparent Distance":
            _set_prop(p, _PREVIEW_ABSORPTION_MM)
        elif p.name == "IOR":
            _set_prop(p, _PREVIEW_IOR)
    if colors:
        r, g, b = _PREVIEW_COLOR
        _set_prop(colors[-1], adsk.core.Color.create(r, g, b, 255))


def preview_appearance(design):
    """A transparent cyan glass appearance so a previewed gear reads as
    'not committed yet'. Returns None if none can be found -- the preview then
    simply looks solid, which is cosmetic only and must never block a build."""
    existing = _by_name(design.appearances, PREVIEW_APPEARANCE_NAME)
    if existing is not None:
        return existing
    app = adsk.core.Application.get()
    for i in range(app.materialLibraries.count):
        lib = app.materialLibraries.item(i)
        if lib.appearances.count == 0:
            continue
        for candidate in _PREVIEW_CANDIDATES:
            base = _by_name(lib.appearances, candidate)
            if base is None:
                continue
            appearance = design.appearances.addByCopy(
                base, PREVIEW_APPEARANCE_NAME)
            _tune_preview_appearance(appearance)
            return appearance
    return None


def _apply_preview_appearance(design, bodies):
    try:
        appearance = preview_appearance(design)
    except Exception:
        return
    if appearance is None:
        return
    for body in bodies:
        if body is None:
            continue
        try:
            body.appearance = appearance
        except Exception:
            pass


def is_identity(matrix, tol=1e-10):
    identity = adsk.core.Matrix3D.create()
    return all(abs(a - b) <= tol
               for a, b in zip(matrix.asArray(), identity.asArray()))


def _move_bodies(comp, bodies, matrix):
    """Move the given bodies by `matrix`.

    Positioning is done by moving bodies rather than by an occurrence
    transform, because a Part Design document allows only one component --
    there is no occurrence of our own to transform.

    An IDENTITY matrix must be skipped: Fusion rejects a zero move with
    "RuntimeError: 3 : invalid transform". That is not an edge case here --
    it happens whenever the picked reference circle is already centred on the
    world origin (e.g. the reference wheel's own bore), and it used to kill
    the build silently during preview.
    """
    if is_identity(matrix):
        return
    coll = adsk.core.ObjectCollection.create()
    for b in bodies:
        if b is not None:
            coll.add(b)
    if coll.count == 0:
        return
    moves = comp.features.moveFeatures
    try:
        move_input = moves.createInput2(coll)
        move_input.defineAsFreeMove(matrix)
    except (AttributeError, RuntimeError):
        move_input = moves.createInput(coll, matrix)
    moves.add(move_input)


def _target_component(design, name, as_new_component):
    """The component to build into.

    Defaults to the root component, adding the gear as a body -- one part,
    not a new component per gear (that was the add-in's original behaviour,
    and it cluttered the browser tree with a component for every wheel and
    pinion). Pass as_new_component=True to opt back into a dedicated,
    independently-movable component instead.

    Part Design documents permit only ONE component, so a new-component
    request there still falls back to the root component and builds the
    gear as a body -- which is also exactly how the hand-built reference is
    organised.
    """
    root = design.rootComponent
    if not as_new_component:
        return root, False
    try:
        occ = root.occurrences.addNewComponent(adsk.core.Matrix3D.create())
    except RuntimeError:
        return root, False
    comp = occ.component
    comp.name = name
    return comp, True


def create_gear(design, params, thickness_mm, bore_mode, bore_params, name,
                origin=None, normal=None, preview=False, as_new_component=False,
                phase_deg=0.0, arbor_steps=None):
    """Build the gear. Returns the Component it was built into. Raises on any
    geometry failure (see _closed_profile).

    By default the gear is added as a body in the root component (a single
    "part"); pass as_new_component=True to build it as its own component
    instead. Either way, a Part Design document (only one component allowed)
    always gets the gear as a body in the root component.

    origin/normal place the gear on the picked reference circle; with both
    omitted it is built at the model origin.

    phase_deg turns the gear about its own axis (counter-clockwise seen from
    the axis tip) before it is placed, to set the mesh phase in a train.

    arbor_steps -- optional [(diameter_mm, z0_mm, z1_mm), ...] in the gear's
    own frame (z 0 = gear bottom face): coaxial cylinders (pivots, collars,
    seats) joined to the gear body, so a pinion and a custom stepped arbor
    come out as one body. Use with bore_mode "solid".

    preview=True paints the result blue and translucent, so the live preview
    is visibly provisional rather than looking like finished geometry.
    """
    comp, _own_component = _target_component(design, name, as_new_component)

    xy = comp.xYConstructionPlane
    thickness_cm = mm_to_cm(thickness_mm)

    # The sector spans one full pitch angle, from the arbor/bore radius out to
    # the tooth tip, so the rim carrying the teeth is part of the same
    # extrusion and the centre hole is inherent -- exactly as the reference's
    # Extrude1 / Extrude4 do. A solid gear has no hole to start from, so it
    # gets a hub disc to fill the middle instead.
    inner_radius = sector_inner_radius(params, bore_mode, bore_params)
    hub_radius = inner_radius if inner_radius is not None else params["root_diameter"] / 4.0

    tooth_sketch = comp.sketches.add(xy)
    tooth_sketch.name = "ToothSector"
    tooth_profile, outline = _draw_tooth_sector(tooth_sketch, params, hub_radius)
    tooth_body = _extrude_profile(comp, tooth_profile, thickness_cm, "ToothSector")
    # Round the sector once, before the pattern (as the reference does).
    _fillet_tooth(comp, tooth_body, params, outline)

    disc_body = None
    if inner_radius is None:
        disc_sketch = comp.sketches.add(xy)
        disc_sketch.name = "HubDisc"
        disc_sketch.sketchCurves.sketchCircles.addByCenterRadius(
            adsk.core.Point3D.create(0, 0, 0), mm_to_cm(hub_radius))
        disc_body = _extrude_profile(
            comp, disc_sketch.profiles.item(0), thickness_cm, "HubDisc")

    # Track ONLY the bodies this call created. Never enumerate the whole
    # component: when building into the root of a Part Design document that
    # would sweep the user's existing bodies into the join and destroy them.
    made = [tooth_body, disc_body]

    z = params["z"]
    if z > 1:
        pattern_bodies = adsk.core.ObjectCollection.create()
        pattern_bodies.add(tooth_body)
        circular_patterns = comp.features.circularPatternFeatures
        pattern_input = circular_patterns.createInput(pattern_bodies, comp.zConstructionAxis)
        pattern_input.quantity = adsk.core.ValueInput.createByReal(z)
        pattern_input.totalAngle = adsk.core.ValueInput.createByString("360 deg")
        pattern_input.isSymmetric = False
        pattern = circular_patterns.add(pattern_input)
        made.extend(pattern.bodies.item(i) for i in range(pattern.bodies.count))

    gear_body = disc_body if disc_body is not None else tooth_body
    _join(comp, gear_body, [b for b in made if b is not None])
    gear_body.name = name

    arbor_body = _apply_centre(comp, gear_body, params, thickness_mm,
                               bore_mode, bore_params, name)

    if arbor_steps:
        steps = [_extrude_cylinder(comp, d, z0, z1, "%s_Step%d" % (name, i + 1))
                 for i, (d, z0, z1) in enumerate(arbor_steps)]
        _join(comp, gear_body, steps)
        gear_body.name = name

    if origin is not None or phase_deg:
        matrix = placement_matrix(origin, normal)
        if phase_deg:
            spin = adsk.core.Matrix3D.create()
            spin.setToRotation(math.radians(phase_deg),
                               adsk.core.Vector3D.create(0.0, 0.0, 1.0),
                               adsk.core.Point3D.create(0.0, 0.0, 0.0))
            spin.transformBy(matrix)
            matrix = spin
        _move_bodies(comp, [gear_body, arbor_body], matrix)

    if preview:
        _apply_preview_appearance(design, [gear_body, arbor_body])

    return comp
