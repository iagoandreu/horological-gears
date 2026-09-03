"""
Pure geometry/parameter math for NIHS/CNC-style horological wheels and pinions.

Note on naming: this form is NOT a true cycloid. Both flanks are circular
arcs -- an ogive (gothic-arch) arc of given radius on the wheel and a
tangency-derived arc on the pinion -- which is the shop approximation the
NIHS/CNC practice and the reference below both use.

No Fusion API calls here -- this module is plain Python so the relationships
can be read, unit-tested or reused outside Fusion. All lengths are in
millimetres and all angles are in radians unless a name says otherwise.

--------------------------------------------------------------------------
SOURCE OF TRUTH
--------------------------------------------------------------------------
These relationships were reverse-engineered from the hand-built reference in
the Fusion document "Horological Gears Automation v2" (Sketch1 = wheel
Z=40 m=0.1, Sketch2 = pinion Z=12 m=0.1) by reading its sketch dimensions,
sketch curves and final B-Rep faces. Where the reference disagreed with the
"Guia Maestra de Micromecanica Relojera - NIHS / CNC" poster
(Cartel Taller.html), the reference wins -- the poster gives the diameter
coefficients but says nothing about how the flanks are actually joined.

The poster's diameter/thickness coefficients are confirmed verbatim by the
reference's own sketch expressions:

  Wheels   (Z > 20, brass/bronze, ogive addendum flank)
    D  = Z * m                 pitch diameter            (d1 = '(40*0.1)*1mm')
    Da = D + 2.7 * m           outer (tip) diameter      (d2 = 'd1+(2.7*0.1)mm')
    Df = D - 3.0 * m           root diameter             (d3 = 'd1-(3*0.1)mm')
    tooth thickness at pitch      = 1.5 * m              (d5 = '(1.5*0.1)mm')
    ogive flank radius            = 2.4 * m              (d6 = '(2.4*0.1)mm')

  Pinions  (Z <= 20, steel)
    d  = Z * m                                           (d29)
    da = d + 1.75 * m          -> addendum = 0.875 m     (d30)
    df = d - 3.2 * m           -> dedendum = 1.6 m       (d31)
    tooth thickness at pitch      = 1.25 * m             (d33)

--------------------------------------------------------------------------
HOW THE TOOTH IS ACTUALLY BUILT (both types)
--------------------------------------------------------------------------
Confirmed from the reference's B-Rep faces (403 faces on the wheel, 108 on
the pinion -- every count below matches exactly):

  * Tooth thickness is a straight CHORD in x at the pitch circle, not an arc
    length. So the half-tooth angle is
        beta = asin((thickness/2) / pitch_radius)
    NOT thickness/(2*pitch_radius). (Wheel: 0.075 mm chord -> 2.149096 deg.)

  * The dedendum flank is a true RADIAL line (a plane through the gear axis)
    running from the root circle out to the pitch circle, at constant angle
    beta. This holds for the PINION TOO -- the reference pinion tooth is NOT
    a parallel-sided leaf, its flanks converge on the axis.

  * The tooth base is the ROOT CIRCLE ARC (40 / 12 cylindrical faces at the
    root radius), not a chord.

  * Root fillet = 0.5 * m, concave, tangent to the root cylinder AND to the
    radial flank, so its centre sits at root_radius + fillet_radius.
    (Wheel: 80 faces of R=0.05 with axes at r=1.90 = 1.85 + 0.05.)

  * Tip fillet = 0.03 mm FIXED (not module-scaled), rounding the pointed
    apex between the two addendum arcs. It reduces the real outside diameter
    below the nominal Da: the wheel's true max radius is 2.1217, not 2.135.

  * The addendum flank is a SINGLE circular arc from the pitch point to a
    pointed apex on the tip circle, on the tooth centreline. The two types
    differ ONLY in how that arc's radius is fixed:

      WHEEL  - radius is GIVEN as 2.4 * m and is NOT tangent to the flank.
               This leaves a ~12 deg kink at the pitch circle, which the
               reference blends with a separate convex fillet of 1.0 * m
               (80 faces of R=0.10, axes at r=1.9905 -- reproduced to
               within 5e-5 mm). This blend fillet has no counterpart in the
               poster and was the single biggest thing missing here.

      PINION - radius is DERIVED from a TANGENCY condition: the arc is
               tangent to the radial flank at the pitch circle and passes
               through the apex on the tip circle (Sketch2 carries two
               TangentConstraints; Sketch1 carries none). Hence no kink and
               no blend fillet. For Z=12 m=0.1 this gives R = 0.08479 mm
               (0.848 * m), NOT the 0.625 * m semicircle the poster implies.
               The coefficient drifts with Z: 0.790*m at Z=6 .. 0.876*m at
               Z=20, so it must be computed, never tabulated.

--------------------------------------------------------------------------
FACE WIDTH / ARBOR
--------------------------------------------------------------------------
  * Reference face widths: wheel 0.30 mm, pinion 0.50 mm.

  * The arbor is modelled as REAL GEOMETRY, never as a counterbored seat:
    a shaft of 0.6 mm diameter carrying a 0.3 mm pivot at each end, with a
    0.05 mm fillet at each shoulder (tori of major 0.2 = 0.3 - 0.05).
    Both diameters are absolute mm in the reference ('0.6 mm' / '0.3 mm'),
    NOT module-derived, so they stay absolute here.

    - The WHEEL has a 0.6 mm through bore and the arbor is a SEPARATE body
      (press fit): shaft spans -0.1 .. +0.4 for a wheel at z = 0 .. 0.3.
    - The PINION has NO bore; the arbor is JOINED into the pinion body,
      because its root diameter 0.88 mm is below the 1.50 mm threshold at
      which NIHS/CNC guidance says to cut the leaves straight onto the
      steel arbor. The reference pinion's shaft stubs are asymmetric
      (0.1 mm below the leaves, 0.2 mm above), which is why the protrusion
      is exposed per-side.

  Backlash (informational): p - (1.5m + 1.25m) = pi*m - 2.75*m = 0.39 m
"""

import math

WHEEL = "wheel"
PINION = "pinion"

WHEEL_DEFAULTS = {
    "addendum_coeff": 1.35,
    "dedendum_coeff": 1.50,
    "tooth_thickness_coeff": 1.50,
    "ogive_radius_coeff": 2.40,
    # Convex blend at the pitch-circle kink between the radial flank and the
    # ogive arc. Reference: 0.10 mm at m=0.1. Set to 0 to leave the kink sharp.
    "pitch_fillet_coeff": 1.00,
    "root_fillet_coeff": 0.50,
    "tip_fillet_mm": 0.03,
    "thickness_min_mm": 0.25,
    "thickness_max_mm": 0.35,
    "thickness_default_mm": 0.30,
}

PINION_DEFAULTS = {
    "addendum_coeff": 0.875,
    "dedendum_coeff": 1.60,
    "tooth_thickness_coeff": 1.25,
    # No tip-radius coefficient: the addendum arc radius is derived from the
    # tangency condition (see tangent_addendum_arc).
    "root_fillet_coeff": 0.50,
    "tip_fillet_mm": 0.03,
    "thickness_min_mm": 0.50,
    "thickness_max_mm": 0.60,
    "thickness_default_mm": 0.50,
}

# Arbor geometry, absolute mm (the reference dimensions these literally).
ARBOR_DEFAULTS = {
    "shaft_diameter_mm": 0.60,
    "pivot_diameter_mm": 0.30,
    "pivot_length_mm": 0.25,
    "shoulder_fillet_mm": 0.05,
    "protrusion_lower_mm": 0.10,
    "protrusion_upper_mm": 0.10,
}

# The reference pinion's shaft stubs are asymmetric; override for pinions.
PINION_ARBOR_OVERRIDES = {
    "protrusion_upper_mm": 0.20,
}

SOLID_ARBOR_THRESHOLD_MM = 1.50  # below this root diameter, cut onto the arbor.


def defaults_for(gear_type):
    return dict(WHEEL_DEFAULTS if gear_type == WHEEL else PINION_DEFAULTS)


def arbor_defaults_for(gear_type):
    c = dict(ARBOR_DEFAULTS)
    if gear_type == PINION:
        c.update(PINION_ARBOR_OVERRIDES)
    return c


def solve_teeth_from_reference(d_ref_mm, m):
    """Given a reference (pitch) diameter and a chosen module, return the
    nearest whole tooth count and the resulting actual pitch diameter."""
    if m <= 0:
        raise ValueError("Module must be > 0")
    z = max(4, round(d_ref_mm / m))
    return int(z), z * m


def solve_module_from_reference(d_ref_mm, z):
    """Given a reference (pitch) diameter and a chosen tooth count, return
    the exact module that makes the pitch circle match the reference."""
    if z <= 0:
        raise ValueError("Number of teeth must be > 0")
    return d_ref_mm / z


def half_tooth_angle(tooth_thickness, pitch_radius):
    """Half-tooth angle from the tooth thickness measured as a straight CHORD
    at the pitch circle -- this is how the reference dimensions it (a
    SketchLinearDimension of 1.5*m / 1.25*m across the tooth in x)."""
    half_chord = tooth_thickness / 2.0
    if half_chord >= pitch_radius:
        raise ValueError("Tooth thickness is wider than the pitch circle")
    return math.asin(half_chord / pitch_radius)


def tangent_addendum_arc(pitch_radius, tip_radius, half_thickness):
    """PINION addendum flank.

    Return (radius, centre) of the single arc that
      * starts at the pitch point (+half_thickness, sqrt(rp^2-hw^2)),
      * is TANGENT there to the radial dedendum flank, and
      * ends at the apex (0, tip_radius) on the tooth centreline.

    The returned centre belongs to the RIGHT-hand flank's arc (it lies on the
    -x side); mirror x for the left flank.

    Derivation: with beta = asin(hw/rp), py = sqrt(rp^2-hw^2), dy = py - ra,
    tangency forces the centre onto the flank normal at the pitch point, so
    C = P + R*n, and |C - apex| = R collapses to
        R = (hw^2 + dy^2) / (2*hw*cos(beta) - 2*dy*sin(beta)).
    Verified against the reference: Z=12 m=0.1 -> R = 0.084790 mm, centre
    (-0.021829, 0.605568); measured 0.08479 and (-0.02183, 0.60557).
    """
    hw = half_thickness
    if hw <= 0:
        raise ValueError("Tooth thickness must be > 0")
    beta = half_tooth_angle(hw * 2.0, pitch_radius)
    py = math.sqrt(pitch_radius * pitch_radius - hw * hw)
    dy = py - tip_radius
    den = 2.0 * hw * math.cos(beta) - 2.0 * dy * math.sin(beta)
    if den <= 1e-12:
        raise ValueError("Cannot fit a tangent addendum arc with these coefficients")
    radius = (hw * hw + dy * dy) / den
    centre = (hw - radius * math.cos(beta), py + radius * math.sin(beta))
    return radius, centre


def fixed_addendum_arc(pitch_radius, tip_radius, half_thickness, radius):
    """WHEEL addendum flank.

    Return (radius, centre) of the arc of the GIVEN radius through the right
    pitch point and the apex (0, tip_radius), choosing the one that bulges
    away from the gear axis (the ogive/gothic-arch form). Not tangent to the
    flank -- the leftover kink is handled by the pitch blend fillet.

    Verified against the reference: Z=40 m=0.1 R=0.24 -> centre
    (-0.161441, 1.957414); measured (-0.16144, 1.95741).
    """
    hw = half_thickness
    py = math.sqrt(pitch_radius * pitch_radius - hw * hw)
    p, a = (hw, py), (0.0, tip_radius)
    chord = math.hypot(a[0] - p[0], a[1] - p[1])
    if radius < chord / 2.0 - 1e-12:
        raise ValueError(
            "Ogive radius %.4f is too small to span pitch point to apex (needs >= %.4f)"
            % (radius, chord / 2.0))
    mx, my = (p[0] + a[0]) / 2.0, (p[1] + a[1]) / 2.0
    h = math.sqrt(max(radius * radius - (chord / 2.0) ** 2, 0.0))
    ux, uy = -(a[1] - p[1]) / chord, (a[0] - p[0]) / chord
    c1 = (mx + ux * h, my + uy * h)
    c2 = (mx - ux * h, my - uy * h)
    # An arc bulges away from the origin when its centre is the nearer one.
    centre = c1 if math.hypot(*c1) < math.hypot(*c2) else c2
    return radius, centre


def arc_midpoint(centre, start, end):
    """Midpoint of the minor arc from start to end about centre -- the third
    point for a Sketch addByThreePoints call."""
    cx, cy = centre
    a0 = math.atan2(start[1] - cy, start[0] - cx)
    a1 = math.atan2(end[1] - cy, end[0] - cx)
    d = (a1 - a0 + math.pi) % (2.0 * math.pi) - math.pi  # shortest signed sweep
    r = math.hypot(start[0] - cx, start[1] - cy)
    am = a0 + d / 2.0
    return (cx + r * math.cos(am), cy + r * math.sin(am))


def tooth_outline(params):
    """Key points of one tooth in local coordinates: gear centre at the
    origin, tooth centreline along +Y. Radii in mm.

    Returns a dict with the root feet, the pitch points, the apex, and the
    addendum arc radius/centres (right and left).
    """
    rf = params["root_diameter"] / 2.0
    rp = params["pitch_diameter"] / 2.0
    ra = params["outer_diameter"] / 2.0
    beta = params["half_tooth_angle"]
    hw = params["tooth_thickness"] / 2.0

    sb, cb = math.sin(beta), math.cos(beta)
    outline = {
        "root_right": (rf * sb, rf * cb),
        "root_left": (-rf * sb, rf * cb),
        "root_mid": (0.0, rf),
        "pitch_right": (hw, rp * cb),
        "pitch_left": (-hw, rp * cb),
        "apex": (0.0, ra),
    }

    if params["gear_type"] == WHEEL:
        radius, centre = fixed_addendum_arc(rp, ra, hw, params["ogive_radius"])
    else:
        radius, centre = tangent_addendum_arc(rp, ra, hw)
    outline["arc_radius"] = radius
    outline["arc_centre_right"] = centre
    outline["arc_centre_left"] = (-centre[0], centre[1])
    outline["arc_mid_right"] = arc_midpoint(centre, outline["pitch_right"], outline["apex"])
    outline["arc_mid_left"] = (-outline["arc_mid_right"][0], outline["arc_mid_right"][1])
    return outline


def polar(r, theta_from_y):
    """Point at radius r and angle theta measured from the +Y axis (the tooth
    centreline), positive towards +X."""
    return (r * math.sin(theta_from_y), r * math.cos(theta_from_y))


def tooth_sector_outline(params, hub_radius):
    """One full pitch-angle SECTOR: the tooth plus its share of the rim, from
    hub_radius out to the tip, spanning +/- pi/z.

    The tooth must be built as a sector rather than as a bare tooth, because
    the root fillet is only a concave fillet when the rim material either side
    of the flank is present. Filleting a bare tooth rounds its toe off instead
    -- same radius, same axis offset, opposite sign of curvature. (This is how
    the reference does it too: it extrudes one sector, fillets it, then
    patterns.)

    Returns the tooth outline dict plus the sector boundary points.
    """
    o = dict(tooth_outline(params))
    rf = params["root_diameter"] / 2.0
    beta = params["half_tooth_angle"]
    hp = math.pi / params["z"]          # half the pitch angle
    if hub_radius >= rf:
        raise ValueError("Hub radius must be inside the root circle")
    if hp <= beta:
        raise ValueError("Tooth is wider than its pitch sector")

    o["half_pitch_angle"] = hp
    o["hub_radius"] = hub_radius
    o["sector_root_right"] = polar(rf, hp)
    o["sector_root_left"] = polar(rf, -hp)
    o["sector_hub_right"] = polar(hub_radius, hp)
    o["sector_hub_left"] = polar(hub_radius, -hp)
    o["hub_mid"] = (0.0, hub_radius)
    # midpoints for the three-point arcs along the root and hub circles
    o["root_land_mid_right"] = polar(rf, (hp + beta) / 2.0)
    o["root_land_mid_left"] = polar(rf, -(hp + beta) / 2.0)
    return o


def compute_params(gear_type, z, m, overrides=None):
    """Compute every derived dimension for one gear.

    overrides: optional dict that replaces any of the *_coeff / *_mm keys in
    the type defaults (used by the "Advanced coefficients" group so the user
    can tune the form away from the reference defaults while still seeing
    every dependent value recomputed live).
    """
    if z < 4:
        raise ValueError("Number of teeth must be >= 4")
    if m <= 0:
        raise ValueError("Module must be > 0")

    c = defaults_for(gear_type)
    if overrides:
        c.update({k: v for k, v in overrides.items() if v is not None})

    pitch_d = z * m
    circular_pitch = math.pi * m
    addendum = c["addendum_coeff"] * m
    dedendum = c["dedendum_coeff"] * m
    outer_d = pitch_d + 2 * addendum
    root_d = pitch_d - 2 * dedendum
    tooth_thickness = c["tooth_thickness_coeff"] * m

    if root_d <= 0:
        raise ValueError("Root diameter <= 0: increase teeth/module or reduce dedendum coefficient")

    beta = half_tooth_angle(tooth_thickness, pitch_d / 2.0)

    result = {
        "gear_type": gear_type,
        "z": z,
        "m": m,
        "pitch_diameter": pitch_d,
        "outer_diameter": outer_d,
        "root_diameter": root_d,
        "addendum": addendum,
        "dedendum": dedendum,
        "circular_pitch": circular_pitch,
        "tooth_thickness": tooth_thickness,
        "half_tooth_angle": beta,
        "pitch_angle": 2 * math.pi / z,
        "root_land_half_angle": (math.pi / z) - beta,
        # Fillets accept either a coefficient (the reference's rule) or an
        # absolute mm override, so the dialog can expose them in mm directly.
        "root_fillet": c.get("root_fillet_mm", c["root_fillet_coeff"] * m),
        "tip_fillet": c["tip_fillet_mm"],
        "thickness_range": (c["thickness_min_mm"], c["thickness_max_mm"]),
        "thickness_default": c["thickness_default_mm"],
        "solid_arbor_recommended": root_d < SOLID_ARBOR_THRESHOLD_MM,
    }

    if gear_type == WHEEL:
        result["ogive_radius"] = c["ogive_radius_coeff"] * m
        result["pitch_fillet"] = c.get("pitch_fillet_mm", c["pitch_fillet_coeff"] * m)
    else:
        result["pitch_fillet"] = 0.0  # tangent by construction, no kink to blend

    # Addendum arc + the real (post-tip-fillet) outside diameter.
    try:
        outline = tooth_outline(result)
        result["addendum_arc_radius"] = outline["arc_radius"]
        result["effective_outer_diameter"] = _effective_outer_diameter(result, outline)
    except ValueError:
        result["addendum_arc_radius"] = None
        result["effective_outer_diameter"] = outer_d

    result["coeffs"] = c
    return result


def _effective_outer_diameter(params, outline):
    """The tip fillet rounds the pointed apex, so the real outside diameter is
    smaller than the nominal Da. Reference wheel: 4.2434 vs nominal 4.27."""
    rt = params["tip_fillet"]
    if rt <= 1e-9:
        return params["outer_diameter"]
    cx, cy = outline["arc_centre_right"]
    ar = outline["arc_radius"]
    inner = (ar - rt) ** 2 - cx * cx
    if inner <= 0:
        return params["outer_diameter"]
    return 2.0 * (cy + math.sqrt(inner) + rt)


def backlash_vs_module(m):
    """Nominal backlash (mm) between a stock wheel and pinion of module m:
    circular pitch minus the two nominal tooth thicknesses."""
    return math.pi * m - (WHEEL_DEFAULTS["tooth_thickness_coeff"] + PINION_DEFAULTS["tooth_thickness_coeff"]) * m


def validate_feasible(params):
    """Return a human readable problem string, or None if the tooth geometry
    is internally consistent (no self-overlap, positive material, etc.)."""
    rf = params["root_diameter"] / 2.0
    rp = params["pitch_diameter"] / 2.0
    ra = params["outer_diameter"] / 2.0

    if rf <= 0:
        return "Root diameter is <= 0 - reduce dedendum or increase Z / m."
    if rf >= rp:
        return "Root circle is at or outside the pitch circle - reduce the dedendum coefficient."
    if ra <= rp:
        return "Tip circle is at or inside the pitch circle - increase the addendum coefficient."
    if 2 * params["half_tooth_angle"] >= params["pitch_angle"]:
        return ("Tooth thickness is larger than the available pitch spacing - "
                "reduce the tooth-thickness coefficient or increase Z.")

    # The addendum arc must be constructible.
    try:
        outline = tooth_outline(params)
    except ValueError as e:
        return str(e)

    # Root fillets must fit in the land between neighbouring teeth. The
    # criterion is angular, not linear: a fillet of radius rr tangent to both
    # the root cylinder and the radial flank touches the root circle at
    # beta + asin(rr / (rf + rr)), and that must stay inside the half pitch.
    rr = params["root_fillet"]
    if rr > 0:
        reach = params["half_tooth_angle"] + math.asin(rr / (rf + rr))
        if reach >= math.pi / params["z"]:
            return ("Root fillet %.4f mm is too large for this tooth count: its tangent "
                    "point would run past the middle of the tooth space - reduce the "
                    "root-fillet coefficient or increase Z." % rr)

    # Tip fillet must be smaller than the addendum arc it is blending.
    if params["tip_fillet"] >= outline["arc_radius"]:
        return ("Tip fillet %.4f mm is not smaller than the addendum arc radius %.4f mm - "
                "reduce the tip fillet." % (params["tip_fillet"], outline["arc_radius"]))

    if params["gear_type"] == WHEEL:
        # The pitch blend fillet must fit between the flank and the ogive arc,
        # i.e. strictly inside the ogive radius and inside the flank length.
        pf = params.get("pitch_fillet", 0.0)
        if pf > 0:
            if pf >= outline["arc_radius"]:
                return ("Pitch blend fillet %.4f mm must be smaller than the ogive radius "
                        "%.4f mm." % (pf, outline["arc_radius"]))
            if pf > (rp - rf) * 0.9:
                return ("Pitch blend fillet %.4f mm is too large for the %.4f mm dedendum "
                        "flank - reduce the pitch-fillet coefficient." % (pf, rp - rf))
    return None
