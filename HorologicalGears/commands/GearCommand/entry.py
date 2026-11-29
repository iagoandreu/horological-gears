import os

import adsk.core
import adsk.fusion

from ...lib import gear_math as gm
from ...lib import gear_builder as gb
from ...lib.fusion_utils import app, ui, handle_error

CMD_ID = "horologicalWheelPinionCmd"
# No "&": Fusion treats it as a menu mnemonic marker, so "Wheel & Pinion"
# renders as "Wheel Pinion" (with P underlined) in the Create dropdown while
# the toolbar button shows it literally.
CMD_NAME = "Horological Wheel / Pinion"
CMD_DESCRIPTION = (
    "Generate NIHS/CNC-style horological wheels and pinions.\n\n"
    "Radial dedendum flanks with a single addendum arc: a given ogive radius "
    "(2.4·m) plus a 1.0·m pitch blend on wheels, and a "
    "tangency-derived radius on pinions. Root fillet 0.5·m, tip fillet "
    "0.03 mm, and an optional shaft-and-pivots arbor.")
PANEL_ID = "SolidCreatePanel"
WORKSPACE_ID = "FusionSolidEnvironment"

_this_dir = os.path.dirname(os.path.abspath(__file__))
# NOTE: Fusion loads command bitmaps lazily and caches them for the life of
# the process. If you change the artwork, the toolbar button can keep the
# stale image: neither Stop+Run from the Add-Ins dialog nor pointing at a
# brand-new resource folder path forces a reload (both were tried and
# measured -- Fusion never reopened the files). A full Fusion restart is
# what actually picks up new icons.
#
# Sizes: a promoted large button uses 32x32@2x.png (64 px) on a HiDPI
# display, which is why shipping only 16/32/64 leaves the large button
# blank or stale while the small dropdown row updates fine.
ICON_FOLDER = os.path.join(os.path.dirname(os.path.dirname(_this_dir)), "resources", "icons")

# Shown in the tooltip when the cursor rests on the toolbar button, before any
# click. Built by resources/make_toolclip.py from the Stage_*_add-in renders.
TOOLCLIP = os.path.join(os.path.dirname(os.path.dirname(_this_dir)),
                        "resources", "toolclip.png")

_handlers = []

# Last executePreview failure, surfaced in the info box by _recompute.
_last_preview_error = None


def start():
    # A stale definition from a previous load would keep its old handlers, so
    # always rebuild both the definition and the panel control.
    stop()

    # Fall back to no icon rather than failing to register: addButtonDefinition
    # raises if the resource folder is missing, which would silently leave the
    # command absent from the panel.
    if os.path.isdir(ICON_FOLDER):
        cmd_def = ui.commandDefinitions.addButtonDefinition(
            CMD_ID, CMD_NAME, CMD_DESCRIPTION, ICON_FOLDER)
    else:
        cmd_def = ui.commandDefinitions.addButtonDefinition(
            CMD_ID, CMD_NAME, CMD_DESCRIPTION)

    # Purely cosmetic, so never let it stop the command registering.
    if os.path.isfile(TOOLCLIP):
        try:
            cmd_def.toolClipFilename = TOOLCLIP
        except Exception:
            handle_error("ToolClip", show=False)

    on_created = CommandCreatedHandler()
    cmd_def.commandCreated.add(on_created)
    _handlers.append(on_created)

    workspace = ui.workspaces.itemById(WORKSPACE_ID)
    if workspace is None:
        raise RuntimeError("Workspace %r not found" % WORKSPACE_ID)
    panel = workspace.toolbarPanels.itemById(PANEL_ID)
    if panel is None:
        raise RuntimeError("Panel %r not found in %r" % (PANEL_ID, WORKSPACE_ID))

    control = panel.controls.addCommand(cmd_def)
    # Show it directly in SOLID -> Create instead of hiding it in the overflow.
    control.isPromoted = True
    control.isPromotedByDefault = True

    # Suite toolbar: move the button into the PSD tab (lib/psd_tab.py).
    from ...lib import psd_tab
    psd_tab.adopt(ui, [(CMD_ID, 'mechanism')])


def stop():
    try:
        from ...lib import psd_tab
        psd_tab.unplace(ui, CMD_ID)
    except Exception:
        pass
    workspace = ui.workspaces.itemById(WORKSPACE_ID)
    if workspace:
        panel = workspace.toolbarPanels.itemById(PANEL_ID)
        if panel:
            control = panel.controls.itemById(CMD_ID)
            if control:
                control.deleteMe()
    cmd_def = ui.commandDefinitions.itemById(CMD_ID)
    if cmd_def:
        cmd_def.deleteMe()
    del _handlers[:]


# ---------------------------------------------------------------------------
# Input IDs
# ---------------------------------------------------------------------------
ID_TYPE = "gearType"
ID_NEW_COMPONENT = "createAsNewComponent"
ID_USE_REF = "useReference"
ID_REF_SEL = "refSelection"
ID_SOLVE_MODE = "solveMode"
ID_TEETH = "teeth"
ID_MODULE = "module"
ID_REF_INFO = "refInfo"

ID_PITCH_D = "pitchDiameter"
ID_OUTER_D = "outerDiameter"
ID_ROOT_D = "rootDiameter"
ID_CIRC_PITCH = "circularPitch"

ID_THICKNESS = "faceThickness"
ID_THICKNESS_HINT = "thicknessHint"

ID_TIP_FILLET = "tipFillet"
ID_PITCH_FILLET = "pitchFillet"
ID_ROOT_FILLET = "rootFillet"

ID_ADV_GROUP = "advancedGroup"
ID_ADDENDUM_COEFF = "addendumCoeff"
ID_DEDENDUM_COEFF = "dedendumCoeff"
ID_THICKNESS_COEFF = "toothThicknessCoeff"
ID_SHAPE_COEFF = "shapeCoeff"  # ogive radius coeff (wheel only; pinion derives it)

ID_BORE_MODE = "boreMode"
ID_HOLE_D = "holeDiameter"
ID_ARBOR_SHAFT_D = "arborShaftDiameter"
ID_ARBOR_PIVOT_D = "arborPivotDiameter"
ID_ARBOR_PIVOT_L = "arborPivotLength"
ID_ARBOR_SHOULDER = "arborShoulderFillet"
ID_ARBOR_PROT_LO = "arborProtrusionLower"
ID_ARBOR_PROT_HI = "arborProtrusionUpper"

_ARBOR_IDS = (ID_ARBOR_SHAFT_D, ID_ARBOR_PIVOT_D, ID_ARBOR_PIVOT_L,
              ID_ARBOR_SHOULDER, ID_ARBOR_PROT_LO, ID_ARBOR_PROT_HI)

ID_INFO = "infoText"

MM = "mm"


def _v(value_mm):
    return adsk.core.ValueInput.createByReal(gb.mm_to_cm(value_mm))


def _unitless(value):
    return adsk.core.ValueInput.createByReal(value)


class CommandCreatedHandler(adsk.core.CommandCreatedEventHandler):
    def notify(self, args):
        try:
            cmd = args.command
            inputs = cmd.commandInputs

            type_group = inputs.addRadioButtonGroupCommandInput(ID_TYPE, "Type")
            type_group.listItems.add("Wheel (Z > 20, ogive arc)", True)
            type_group.listItems.add("Pinion (Z ≤ 20, tangent arc)", False)

            inputs.addBoolValueInput(
                ID_NEW_COMPONENT,
                "Create as new component (off = add as a body in this component)",
                True, "", False)

            basic = inputs.addGroupCommandInput("basicGroup", "Basic")
            basic.isExpanded = True
            bc = basic.children
            use_ref = bc.addBoolValueInput(ID_USE_REF, "Auto from reference circle", True, "", False)
            ref_sel = bc.addSelectionInput(ID_REF_SEL, "Reference circle", "Select a sketch circle or circular edge")
            ref_sel.addSelectionFilter("SketchCircles")
            ref_sel.addSelectionFilter("CircularEdges")
            ref_sel.setSelectionLimits(0, 1)
            solve_mode = bc.addDropDownCommandInput(ID_SOLVE_MODE, "Solve for", adsk.core.DropDownStyles.TextListDropDownStyle)
            solve_mode.listItems.add("Teeth (Z), given module", True)
            solve_mode.listItems.add("Module (m), given teeth", False)
            # Both stay visible but greyed out until the box above is ticked --
            # hiding them entirely made the feature undiscoverable.
            ref_sel.isEnabled = False
            solve_mode.isEnabled = False
            bc.addIntegerSpinnerCommandInput(ID_TEETH, "Number of teeth (Z)", 4, 400, 1, 40)
            bc.addValueInput(ID_MODULE, "Module (m)", MM, _v(0.10))
            ref_info = bc.addTextBoxCommandInput(ID_REF_INFO, "", "", 2, True)
            ref_info.isVisible = False

            diam = inputs.addGroupCommandInput("diametersGroup", "Diameters")
            diam.isExpanded = True
            dc = diam.children
            for did, label in ((ID_PITCH_D, "Pitch Ø (D)"), (ID_OUTER_D, "Outer/tip Ø"),
                                (ID_ROOT_D, "Root Ø"), (ID_CIRC_PITCH, "Circular pitch (π·m)")):
                vi = dc.addValueInput(did, label, MM, _v(0))
                vi.isEnabled = False

            thick = inputs.addGroupCommandInput("thicknessGroup", "Thicknesses")
            thick.isExpanded = True
            tc = thick.children
            tc.addValueInput(ID_THICKNESS, "Face width (axial thickness)", MM, _v(0.30))
            hint = tc.addTextBoxCommandInput(ID_THICKNESS_HINT, "", "", 2, True)

            fillets = inputs.addGroupCommandInput("filletsGroup", "Fillets")
            fillets.isExpanded = True
            fc = fillets.children
            fc.addValueInput(ID_ROOT_FILLET, "Root fillet (0.5·m)", MM, _v(0.05))
            fc.addValueInput(ID_PITCH_FILLET, "Pitch blend fillet (1.0·m)", MM, _v(0.10))
            fc.addValueInput(ID_TIP_FILLET, "Tip fillet (apex, fixed)", MM, _v(0.03))

            adv = inputs.addGroupCommandInput(ID_ADV_GROUP, "Advanced NIHS/CNC coefficients (×m unless noted)")
            adv.isExpanded = False
            ac = adv.children
            ac.addValueInput(ID_ADDENDUM_COEFF, "Addendum coeff.", "", _unitless(1.35))
            ac.addValueInput(ID_DEDENDUM_COEFF, "Dedendum coeff.", "", _unitless(1.50))
            ac.addValueInput(ID_THICKNESS_COEFF, "Tooth-thickness coeff.", "", _unitless(1.50))
            # Static label: CommandInput.name is read-only, so this cannot be
            # reworded per gear type. Pinions derive it, and it greys out.
            ac.addValueInput(ID_SHAPE_COEFF, "Ogive radius coeff. (wheel only)",
                             "", _unitless(2.40))

            bore = inputs.addGroupCommandInput("boreGroup", "Center / arbor")
            bore.isExpanded = True
            bo = bore.children
            bore_mode = bo.addDropDownCommandInput(ID_BORE_MODE, "Mode", adsk.core.DropDownStyles.TextListDropDownStyle)
            bore_mode.listItems.add("Solid (no bore)", True)
            bore_mode.listItems.add("Through hole", False)
            bore_mode.listItems.add("Arbor (shaft + pivots)", False)
            bo.addValueInput(ID_HOLE_D, "Hole Ø", MM, _v(0.20)).isVisible = False
            bo.addValueInput(ID_ARBOR_SHAFT_D, "Arbor shaft Ø", MM, _v(0.60)).isVisible = False
            bo.addValueInput(ID_ARBOR_PIVOT_D, "Pivot Ø", MM, _v(0.30)).isVisible = False
            bo.addValueInput(ID_ARBOR_PIVOT_L, "Pivot length (each end)", MM, _v(0.25)).isVisible = False
            bo.addValueInput(ID_ARBOR_SHOULDER, "Shoulder fillet", MM, _v(0.05)).isVisible = False
            bo.addValueInput(ID_ARBOR_PROT_LO, "Shaft protrusion below", MM, _v(0.10)).isVisible = False
            bo.addValueInput(ID_ARBOR_PROT_HI, "Shaft protrusion above", MM, _v(0.10)).isVisible = False

            info = inputs.addTextBoxCommandInput(ID_INFO, "", "", 4, True)

            _recompute(inputs)

            on_execute = ExecuteHandler()
            cmd.execute.add(on_execute)
            _handlers.append(on_execute)

            on_preview = PreviewHandler()
            cmd.executePreview.add(on_preview)
            _handlers.append(on_preview)

            on_change = InputChangedHandler()
            cmd.inputChanged.add(on_change)
            _handlers.append(on_change)

            on_validate = ValidateInputsHandler()
            cmd.validateInputs.add(on_validate)
            _handlers.append(on_validate)

            on_destroy = DestroyHandler()
            cmd.destroy.add(on_destroy)
            _handlers.append(on_destroy)
        except Exception:
            handle_error("CommandCreated")


def _gear_type(inputs):
    tg = adsk.core.RadioButtonGroupCommandInput.cast(inputs.itemById(ID_TYPE))
    return gm.WHEEL if tg.selectedItem.index == 0 else gm.PINION


def _selected_circle(inputs):
    """The reference circle as (diameter_mm, centre Point3D, normal Vector3D),
    or None. Centre and normal are in world/assembly coordinates and are what
    position the generated gear."""
    sel = adsk.core.SelectionCommandInput.cast(inputs.itemById(ID_REF_SEL))
    if sel.selectionCount == 0:
        return None
    entity = sel.selection(0).entity
    class_type = entity.classType()
    if class_type == adsk.fusion.SketchCircle.classType():
        circ = adsk.fusion.SketchCircle.cast(entity)
        geom = circ.worldGeometry          # already in world coordinates
        return gb.cm_to_mm(geom.radius) * 2.0, geom.center, geom.normal
    if class_type == adsk.fusion.BRepEdge.classType():
        edge = adsk.fusion.BRepEdge.cast(entity)
        geom = edge.geometry
        if geom.curveType == adsk.core.Curve3DTypes.Circle3DCurveType:
            circle3d = adsk.core.Circle3D.cast(geom)
            # A selected edge comes back as a proxy, so its geometry is
            # already in assembly context.
            return (gb.cm_to_mm(circle3d.radius) * 2.0,
                    circle3d.center, circle3d.normal)
    return None


def _update_visibility(inputs):
    gear_type = _gear_type(inputs)
    use_ref = adsk.core.BoolValueCommandInput.cast(inputs.itemById(ID_USE_REF)).value
    # Keep these on screen so the feature is visible; just grey them out.
    inputs.itemById(ID_REF_SEL).isEnabled = use_ref
    inputs.itemById(ID_SOLVE_MODE).isEnabled = use_ref
    inputs.itemById(ID_REF_INFO).isVisible = use_ref

    solve_teeth = adsk.core.DropDownCommandInput.cast(inputs.itemById(ID_SOLVE_MODE)).selectedItem.index == 0
    teeth_input = inputs.itemById(ID_TEETH)
    module_input = inputs.itemById(ID_MODULE)
    if use_ref:
        teeth_input.isEnabled = not solve_teeth
        module_input.isEnabled = solve_teeth
    else:
        teeth_input.isEnabled = True
        module_input.isEnabled = True

    is_wheel = gear_type == gm.WHEEL
    # The pitch blend fillet only exists on wheels: the pinion's addendum arc
    # is tangent to its flank by construction, so there is no kink to blend.
    inputs.itemById(ID_PITCH_FILLET).isVisible = is_wheel
    # The pinion's addendum arc radius is derived from that tangency, so the
    # shape coefficient is meaningless there -- grey it out.
    # NOTE: do NOT assign to CommandInput.name. It is read-only ("property
    # '_get_name' ... has no setter"), and writing it threw here during
    # CommandCreated, which aborted the whole dialog set-up: no diameters
    # updated and OK did nothing. The label is static instead.
    inputs.itemById(ID_SHAPE_COEFF).isEnabled = is_wheel

    bore_mode = adsk.core.DropDownCommandInput.cast(inputs.itemById(ID_BORE_MODE)).selectedItem.index
    inputs.itemById(ID_HOLE_D).isVisible = (bore_mode == 1)
    for hid in _ARBOR_IDS:
        inputs.itemById(hid).isVisible = (bore_mode == 2)


def _read_state(inputs):
    gear_type = _gear_type(inputs)
    use_ref = adsk.core.BoolValueCommandInput.cast(inputs.itemById(ID_USE_REF)).value
    solve_teeth = adsk.core.DropDownCommandInput.cast(inputs.itemById(ID_SOLVE_MODE)).selectedItem.index == 0

    z = adsk.core.IntegerSpinnerCommandInput.cast(inputs.itemById(ID_TEETH)).value
    m = gb.cm_to_mm(adsk.core.ValueCommandInput.cast(inputs.itemById(ID_MODULE)).value)
    ref_note = None

    origin = None
    normal = None
    if use_ref:
        picked = _selected_circle(inputs)
        if picked is not None:
            d_ref, origin, normal = picked
            where = " @ (%.3f, %.3f, %.3f) mm" % (
                gb.cm_to_mm(origin.x), gb.cm_to_mm(origin.y), gb.cm_to_mm(origin.z))
            if solve_teeth:
                z, actual_d = gm.solve_teeth_from_reference(d_ref, m)
                ref_note = "Reference Ø %.4f mm -> Z=%d (actual pitch Ø %.4f mm, Δ %.4f mm)%s" % (
                    d_ref, z, actual_d, actual_d - d_ref, where)
            else:
                m = gm.solve_module_from_reference(d_ref, int(round(z)))
                ref_note = "Reference Ø %.4f mm, Z=%d -> m=%.5f mm%s" % (
                    d_ref, int(round(z)), m, where)
        else:
            ref_note = "Select a circular sketch curve or edge to auto-solve."

    overrides = {
        "addendum_coeff": adsk.core.ValueCommandInput.cast(inputs.itemById(ID_ADDENDUM_COEFF)).value,
        "dedendum_coeff": adsk.core.ValueCommandInput.cast(inputs.itemById(ID_DEDENDUM_COEFF)).value,
        "tooth_thickness_coeff": adsk.core.ValueCommandInput.cast(inputs.itemById(ID_THICKNESS_COEFF)).value,
    }
    overrides["root_fillet_mm"] = gb.cm_to_mm(
        adsk.core.ValueCommandInput.cast(inputs.itemById(ID_ROOT_FILLET)).value)
    overrides["tip_fillet_mm"] = gb.cm_to_mm(
        adsk.core.ValueCommandInput.cast(inputs.itemById(ID_TIP_FILLET)).value)
    if gear_type == gm.WHEEL:
        overrides["ogive_radius_coeff"] = adsk.core.ValueCommandInput.cast(
            inputs.itemById(ID_SHAPE_COEFF)).value
        overrides["pitch_fillet_mm"] = gb.cm_to_mm(
            adsk.core.ValueCommandInput.cast(inputs.itemById(ID_PITCH_FILLET)).value)

    thickness_mm = gb.cm_to_mm(adsk.core.ValueCommandInput.cast(inputs.itemById(ID_THICKNESS)).value)

    bore_mode_idx = adsk.core.DropDownCommandInput.cast(inputs.itemById(ID_BORE_MODE)).selectedItem.index
    bore_mode = ("solid", "hole", "arbor")[bore_mode_idx]
    bore_params = {}
    if bore_mode == "hole":
        bore_params["diameter_mm"] = gb.cm_to_mm(adsk.core.ValueCommandInput.cast(inputs.itemById(ID_HOLE_D)).value)
    elif bore_mode == "arbor":
        for key, iid in (("shaft_diameter_mm", ID_ARBOR_SHAFT_D),
                          ("pivot_diameter_mm", ID_ARBOR_PIVOT_D),
                          ("pivot_length_mm", ID_ARBOR_PIVOT_L),
                          ("shoulder_fillet_mm", ID_ARBOR_SHOULDER),
                          ("protrusion_lower_mm", ID_ARBOR_PROT_LO),
                          ("protrusion_upper_mm", ID_ARBOR_PROT_HI)):
            bore_params[key] = gb.cm_to_mm(
                adsk.core.ValueCommandInput.cast(inputs.itemById(iid)).value)

    as_new_component = adsk.core.BoolValueCommandInput.cast(inputs.itemById(ID_NEW_COMPONENT)).value

    return {
        "gear_type": gear_type,
        "z": int(round(z)),
        "m": m,
        "ref_note": ref_note,
        "overrides": overrides,
        "thickness_mm": thickness_mm,
        "bore_mode": bore_mode,
        "bore_params": bore_params,
        "origin": origin,
        "normal": normal,
        "as_new_component": as_new_component,
    }


def _centre_problem(params, state):
    """Whether the chosen bore/arbor actually fits inside the root circle.

    Reachable with the stock arbor on a small pinion: at Z=6 m=0.1 the root
    Ø is 0.28 mm, so the default Ø0.6 shaft is wider than the root circle.
    """
    try:
        gb.sector_inner_radius(params, state["bore_mode"], state["bore_params"])
    except ValueError as e:
        return str(e)
    return None


def _solve(inputs):
    """Read the dialog and compute the geometry. PURE with respect to the
    command inputs -- it never writes to them.

    That matters: Fusion forbids mutating command inputs from inside
    executePreview/execute, and doing so there raised, which both popped an
    error dialog and left OK unable to complete the command. Only
    _recompute (driven by inputChanged / commandCreated) may write to inputs.

    Returns (params or None, state, problem or None).
    """
    state = _read_state(inputs)
    try:
        params = gm.compute_params(
            state["gear_type"], state["z"], state["m"], state["overrides"])
    except ValueError as e:
        return None, state, "Cannot compute geometry: %s" % e
    problem = gm.validate_feasible(params) or _centre_problem(params, state)
    return params, state, problem


def _recompute(inputs):
    """Refresh the read-only fields and the info box. UI-mutating; only call
    from commandCreated / inputChanged."""
    _update_visibility(inputs)
    params, state, problem = _solve(inputs)

    if state["ref_note"]:
        inputs.itemById(ID_REF_INFO).text = state["ref_note"]

    # Reflect any reference-driven solve back into the visible Z / m fields.
    teeth_input = adsk.core.IntegerSpinnerCommandInput.cast(inputs.itemById(ID_TEETH))
    module_input = adsk.core.ValueCommandInput.cast(inputs.itemById(ID_MODULE))
    if teeth_input.value != state["z"]:
        teeth_input.value = state["z"]
    if abs(gb.cm_to_mm(module_input.value) - state["m"]) > 1e-9:
        module_input.value = gb.mm_to_cm(state["m"])

    if params is None:
        inputs.itemById(ID_INFO).text = problem or "Cannot compute geometry."
        return None, state

    for did, key in ((ID_PITCH_D, "pitch_diameter"), (ID_OUTER_D, "outer_diameter"),
                      (ID_ROOT_D, "root_diameter"), (ID_CIRC_PITCH, "circular_pitch")):
        adsk.core.ValueCommandInput.cast(inputs.itemById(did)).value = gb.mm_to_cm(params[key])

    lo, hi = params["thickness_range"]
    inputs.itemById(ID_THICKNESS_HINT).text = "Recommended: %.2f - %.2f mm (%s)" % (
        lo, hi, "wheels thin" if state["gear_type"] == gm.WHEEL else "pinions thick, compensates endshake")

    lines = []
    if problem:
        lines.append("⚠ " + problem)
    else:
        arc_r = params.get("addendum_arc_radius")
        if arc_r:
            if state["gear_type"] == gm.WHEEL:
                lines.append("Ogive arc R %.4f mm (given) + %.4f mm pitch blend fillet."
                              % (arc_r, params["pitch_fillet"]))
            else:
                lines.append("Addendum arc R %.4f mm (= %.3f·m, derived by tangency to the flank)."
                              % (arc_r, arc_r / state["m"]))
        lines.append("Real outside Ø after the %.3f mm tip fillet: %.4f mm (nominal %.4f mm)."
                      % (params["tip_fillet"], params["effective_outer_diameter"],
                         params["outer_diameter"]))
        lines.append("Nominal backlash vs a mating gear of the same module: %.4f mm" % gm.backlash_vs_module(state["m"]))
        if params["solid_arbor_recommended"]:
            lines.append("⚠ Root Ø %.3f mm < 1.50 mm: NIHS/CNC guidance says cut this pinion solid onto its steel arbor "
                          "(no bore). \"Arbor\" mode does exactly that for pinions." % params["root_diameter"])
    if _last_preview_error:
        lines.append("\u26a0 Preview failed: %s" % _last_preview_error)
    inputs.itemById(ID_INFO).text = "\n".join(lines)

    return params, state


def _apply_type_defaults(inputs, gear_type):
    """Reset the coefficient / fillet / thickness fields to the reference
    defaults for the newly selected gear type."""
    c = gm.defaults_for(gear_type)
    m = gb.cm_to_mm(adsk.core.ValueCommandInput.cast(inputs.itemById(ID_MODULE)).value)

    def set_unitless(iid, value):
        adsk.core.ValueCommandInput.cast(inputs.itemById(iid)).value = value

    def set_mm(iid, value_mm):
        adsk.core.ValueCommandInput.cast(inputs.itemById(iid)).value = gb.mm_to_cm(value_mm)

    set_unitless(ID_ADDENDUM_COEFF, c["addendum_coeff"])
    set_unitless(ID_DEDENDUM_COEFF, c["dedendum_coeff"])
    set_unitless(ID_THICKNESS_COEFF, c["tooth_thickness_coeff"])
    if gear_type == gm.WHEEL:
        set_unitless(ID_SHAPE_COEFF, c["ogive_radius_coeff"])
        set_mm(ID_PITCH_FILLET, c["pitch_fillet_coeff"] * m)
    set_mm(ID_ROOT_FILLET, c["root_fillet_coeff"] * m)
    set_mm(ID_TIP_FILLET, c["tip_fillet_mm"])
    set_mm(ID_THICKNESS, c["thickness_default_mm"])

    a = gm.arbor_defaults_for(gear_type)
    for key, iid in (("shaft_diameter_mm", ID_ARBOR_SHAFT_D),
                      ("pivot_diameter_mm", ID_ARBOR_PIVOT_D),
                      ("pivot_length_mm", ID_ARBOR_PIVOT_L),
                      ("shoulder_fillet_mm", ID_ARBOR_SHOULDER),
                      ("protrusion_lower_mm", ID_ARBOR_PROT_LO),
                      ("protrusion_upper_mm", ID_ARBOR_PROT_HI)):
        set_mm(iid, a[key])


class InputChangedHandler(adsk.core.InputChangedEventHandler):
    def notify(self, args):
        try:
            # NOT args.inputs: for an input inside a group -- notably the
            # selection input -- Fusion passes that input's CONTAINER, so
            # looking up any other input returns None and the handler dies
            # with "'NoneType' object has no attribute 'selectedItem'".
            # The command itself always has the full list.
            inputs = args.firingEvent.sender.commandInputs
            if args.input.id == ID_TYPE:
                _apply_type_defaults(inputs, _gear_type(inputs))
            _recompute(inputs)
        except Exception:
            handle_error("InputChanged")


class ValidateInputsHandler(adsk.core.ValidateInputsEventHandler):
    def notify(self, args):
        try:
            params, state, problem = _solve(args.inputs)
            if state["ref_note"] and "Select a circular" in state["ref_note"]:
                args.areInputsValid = False
                return
            args.areInputsValid = (params is not None and problem is None)
        except Exception:
            # Never leave OK permanently dead because of a read glitch; log it
            # quietly rather than popping a dialog on every keystroke.
            handle_error("ValidateInputs", show=False)
            args.areInputsValid = False


def _build(args, is_preview):
    """Build the gear. Must not touch command inputs -- see _solve."""
    global _last_preview_error
    try:
        params, state, problem = _solve(args.command.commandInputs)
        if params is None or problem:
            return

        design = adsk.fusion.Design.cast(app.activeProduct)
        prefix = "Wheel" if state["gear_type"] == gm.WHEEL else "Pinion"
        name = "%s_Z%d_m%.3f" % (prefix, params["z"], params["m"])

        gb.create_gear(design, params, state["thickness_mm"],
                       state["bore_mode"], state["bore_params"], name,
                       origin=state["origin"], normal=state["normal"],
                       preview=is_preview, as_new_component=state["as_new_component"])
        if is_preview:
            _last_preview_error = None
        else:
            # Only claim a valid result on the real execute. Saying so during
            # preview tells Fusion to keep the preview and skip execute, which
            # makes OK look like it does nothing when the preview was rolled
            # back for any reason.
            args.isValidResult = True
    except Exception as e:
        # A failing preview must not spam a modal dialog on every keystroke,
        # but it must not be invisible either -- that hid a real bug for a
        # while. Stash it so _recompute can show it in the info box.
        if is_preview:
            _last_preview_error = "%s: %s" % (type(e).__name__, str(e).strip())
        handle_error("Preview" if is_preview else "Execute", show=not is_preview)


class ExecuteHandler(adsk.core.CommandEventHandler):
    def notify(self, args):
        _build(args, is_preview=False)


class PreviewHandler(adsk.core.CommandEventHandler):
    def notify(self, args):
        _build(args, is_preview=True)


class DestroyHandler(adsk.core.CommandEventHandler):
    def notify(self, args):
        pass
