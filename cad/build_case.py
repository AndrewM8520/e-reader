"""DIY e-reader case: builds the whole assembly in Fusion from the numbers in LAYOUT.

Run it in Fusion (Utilities > Scripts and Add-Ins, or through the Fusion MCP). It deletes any
components it made before and rebuilds, so change a value in LAYOUT and run it again.

Coordinates (mm): X across the front, Y up, Z thickness. The back of the case is z = 0 and the
screen face is z = T. "Left" and "right" are as you look at the screen.

Components:
  FrontShell  face + walls, screen window, screw bosses, button holders and flex buttons, USB-C opening
  Chassis     plate behind the panel that holds the electronics (printed)
  BackPlate   back cover with the steel pocket, screw holes and press posts (printed)
  RefParts    the bought parts, for checking fit only (not printed)
"""

import math
import traceback

import adsk.core
import adsk.fusion

# ------------------------------------------------------------------ layout (mm)
LAYOUT = dict(
    # Good Display GDEH0576T81, used in portrait with its ribbon cable on the LEFT long edge
    pan_w=99.5, pan_h=125.4, pan_t=0.9,
    pan_border_fpc=9.9,      # glass border on the ribbon side (left)
    pan_border_far=2.63,     # right
    pan_border_bot=3.87, pan_border_top=3.86,
    aa_w=86.972, aa_h=117.668,
    fpc_len=24.0,            # ribbon length beyond the glass
    win_margin=0.5,          # the window shows this much border round the active area
    bezel_side=13.0, bezel_top=12.0, bezel_bot=12.0,
    wall=2.4, face_t=1.2, foam_t=0.5, chassis_t=1.2,
    elec_h=6.6,              # space behind the chassis for the electronics (battery is 6.2)
    back_t=3.2, steel_t=2.0,
    corner_r=6.0, front_chamfer=0.8, back_fillet=1.5,
    clear=0.3,               # print clearance round bought parts
    # buttons (centres, mm from the bottom / left of the case)
    btn_next_y_from_top=59.0, btn_prev_y_from_top=76.0, btn_menu_x=82.0,
    sw=6.0, sw_depth=5.0,    # Adafruit 367 tactile switch: 6 x 6 body, 5.0 high to the top of the plunger
    tab_len=13.0, slot=0.6, tab_t=1.4,
    # XIAO ESP32S3 Plus: 21 x 17.8 PCB, USB-C on the short edge. Mounted shield-side towards the
    # screen so its back (battery pads, extra pads, B2B connector) faces the back plate.
    xiao_w=17.8, xiao_l=21.0, xiao_pcb=1.0, usb_w=8.94, usb_h=3.2, usb_l=7.35, xiao_shield=2.2,
    xiao_foam=0.5,           # foam tape between the back plate's post and the XIAO
    # bought parts' footprints (x0, y0) in case coordinates
    batt=(52.0, 34.0, 6.2), batt_xy=(40.0, 79.5),       # Little Bird LB-00238 1200 mAh LiPo, leads at the bottom
    sd=(20.3, 17.8, 3.0), sd_xy=(70.0, 30.0),            # Pololu 2597 microSD breakout, card end down
    adapter=(41.0, 22.0, 1.6), adapter_xy=(19.0, 55.0),  # DESPI-C02 (header pins trimmed short)
    steel=(97.0, 20.0, 2.0), steel_n=4, steel_y0=14.0,   # Carinya 97x20x2 mending plates, side by side
    # 470 uF electrolytic (Jaycar RE6194) lying on its side in a pocket in the back plate, beside the XIAO
    cap_d=8.5, cap_l=13.0, cap_xy=(70.0, 8.4),           # x0 of the body, y of its axis
    cap_floor=1.0,           # back plate skin left under the capacitor
)

APPEAR_CASE = (0, 128, 128)      # teal PETG
APPEAR_CHASSIS = (40, 150, 150)

app = adsk.core.Application.get()
des = adsk.fusion.Design.cast(app.activeProduct)
root = des.rootComponent
VI = adsk.core.ValueInput
P3 = adsk.core.Point3D
NEW = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
JOIN = adsk.fusion.FeatureOperations.JoinFeatureOperation
CUT = adsk.fusion.FeatureOperations.CutFeatureOperation
MADE = ["FrontShell", "Chassis", "BackPlate", "RefParts"]


def cm(v):
    return v / 10.0


def derive(L):
    L = dict(L)
    L["win_w"] = L["aa_w"] + 2 * L["win_margin"]
    L["win_h"] = L["aa_h"] + 2 * L["win_margin"]
    L["W"] = L["win_w"] + 2 * L["bezel_side"]
    L["H"] = L["win_h"] + L["bezel_top"] + L["bezel_bot"]
    L["z_back_in"] = L["back_t"]
    L["z_ch0"] = L["z_back_in"] + L["elec_h"]
    L["z_pan0"] = L["z_ch0"] + L["chassis_t"]
    L["z_pan1"] = L["z_pan0"] + L["pan_t"]
    L["z_face_in"] = L["z_pan1"] + L["foam_t"]
    L["T"] = L["z_face_in"] + L["face_t"]
    L["win_x0"], L["win_y0"] = L["bezel_side"], L["bezel_bot"]
    L["aa_x0"], L["aa_y0"] = L["win_x0"] + L["win_margin"], L["win_y0"] + L["win_margin"]
    L["pan_x0"] = L["aa_x0"] - L["pan_border_fpc"]
    L["pan_y0"] = L["aa_y0"] - L["pan_border_bot"]
    L["pan_x1"], L["pan_y1"] = L["pan_x0"] + L["pan_w"], L["pan_y0"] + L["pan_h"]
    L["in_x0"], L["in_y0"] = L["wall"], L["wall"]
    L["in_x1"], L["in_y1"] = L["W"] - L["wall"], L["H"] - L["wall"]
    L["in_r"] = L["corner_r"] - L["wall"]
    L["z_mid"] = (L["z_back_in"] + L["z_face_in"]) / 2          # switch centre height
    L["btn_next_y"] = L["H"] - L["btn_next_y_from_top"]
    L["btn_prev_y"] = L["H"] - L["btn_prev_y_from_top"]
    L["fpc_y0"], L["fpc_y1"] = 51.0, 81.0                        # where the ribbon wraps the edge
    L["boss_r"], L["boss_in"] = 3.0, 5.0
    b = L["boss_in"]
    L["bosses"] = [(b, b), (L["W"] - b, b), (b, L["H"] - b), (L["W"] - b, L["H"] - b)]
    L["xiao_x0"] = L["W"] / 2 - L["xiao_w"] / 2                 # USB-C centred on the bottom edge
    L["xiao_y0"] = L["in_y0"] + 0.1
    # flipped XIAO: the USB-C shell touches the chassis, the PCB hangs below it
    L["xiao_top"] = L["z_ch0"] - L["usb_h"]                     # PCB component-side face
    L["xiao_back"] = L["xiao_top"] - L["xiao_pcb"]               # PCB back face (battery pads)
    L["usb_zc"] = L["z_ch0"] - L["usb_h"] / 2
    L["ch_x0"], L["ch_y0"] = L["in_x0"] + L["clear"], L["in_y0"] + L["clear"]
    L["ch_x1"] = L["pan_x1"] + 0.2                              # stops short of the right button holders
    L["ch_y1"] = L["pan_y1"] + 0.3                              # stops short of the menu holder
    return L


# ------------------------------------------------------------------ sketch helpers
def new_comp(name):
    occ = root.occurrences.addNewComponent(adsk.core.Matrix3D.create())
    occ.component.name = name
    return occ


def sketch(comp, name, plane=None):
    sk = comp.sketches.add(plane or comp.xYConstructionPlane)
    sk.name = name
    sk.isComputeDeferred = True
    return sk


def done(sk):
    sk.isComputeDeferred = False
    return sk


def _p(sk, x, y, z=0.0):
    """Model point (mm) -> sketch-space point."""
    return sk.modelToSketchSpace(P3.create(cm(x), cm(y), cm(z)))


def rrect(sk, x0, y0, x1, y1, r=0.0, plane="xy", at=0.0):
    """Rounded rectangle. plane 'xy' uses (x,y); 'xz' uses (x,z) at y=at."""
    def pt(a, b):
        return _p(sk, a, b, 0.0) if plane == "xy" else _p(sk, a, at, b)
    lines = sk.sketchCurves.sketchLines
    if r <= 0.001:
        lines.addTwoPointRectangle(pt(x0, y0), pt(x1, y1))
        return
    lines.addByTwoPoints(pt(x0 + r, y0), pt(x1 - r, y0))
    lines.addByTwoPoints(pt(x1, y0 + r), pt(x1, y1 - r))
    lines.addByTwoPoints(pt(x1 - r, y1), pt(x0 + r, y1))
    lines.addByTwoPoints(pt(x0, y1 - r), pt(x0, y0 + r))
    arcs = sk.sketchCurves.sketchArcs
    for cx, cy, a0 in [(x1 - r, y0 + r, -90), (x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)]:
        a1 = a0 + 90
        s = (cx + r * math.cos(math.radians(a0)), cy + r * math.sin(math.radians(a0)))
        m = (cx + r * math.cos(math.radians(a0 + 45)), cy + r * math.sin(math.radians(a0 + 45)))
        e = (cx + r * math.cos(math.radians(a1)), cy + r * math.sin(math.radians(a1)))
        arcs.addByThreePoints(pt(*s), pt(*m), pt(*e))


def circle(sk, cx, cy, r):
    sk.sketchCurves.sketchCircles.addByCenterRadius(_p(sk, cx, cy), cm(r))


def extrude(comp, sk, a0, a1, op, name=None, bodies=None, pick=None, axis="z"):
    """Extrude all (or picked) profiles so the solid spans a0..a1 (mm) along the plane normal axis."""
    profs = adsk.core.ObjectCollection.create()
    plist = [sk.profiles.item(i) for i in range(sk.profiles.count)]
    for p in (pick(plist) if pick else plist):
        profs.add(p)
    sign = 1.0
    if axis == "y":
        normal = comp.xZConstructionPlane.geometry.normal
        sign = 1.0 if normal.y > 0 else -1.0
    start, dist = (a0, a1 - a0) if sign > 0 else (-a1, a1 - a0)
    ext = comp.features.extrudeFeatures
    inp = ext.createInput(profs, op)
    inp.startExtent = adsk.fusion.OffsetStartDefinition.create(VI.createByReal(cm(start)))
    inp.setDistanceExtent(False, VI.createByReal(cm(dist)))
    if bodies is not None and op != NEW:
        inp.participantBodies = bodies
    f = ext.add(inp)
    if name and op == NEW:
        f.bodies.item(0).name = name
    return f


def box(comp, name, x0, y0, z0, x1, y1, z1, op, bodies=None, body_name=None):
    sk = sketch(comp, name)
    rrect(sk, x0, y0, x1, y1)
    done(sk)
    return extrude(comp, sk, z0, z1, op, name=body_name, bodies=bodies)


def smallest(pl):
    return [min(pl, key=lambda p: p.areaProperties().area)]


def appearance(body, rgb, name):
    lib = app.materialLibraries.itemByName("Fusion Appearance Library")
    base = None
    if lib:
        for i in range(lib.appearances.count):
            a = lib.appearances.item(i)
            if a.name.lower().startswith("plastic - matte"):
                base = a
                break
    if base is None:
        return
    existing = des.appearances.itemByName(name)
    ap = existing or des.appearances.addByCopy(base, name)
    for i in range(ap.appearanceProperties.count):
        prop = ap.appearanceProperties.item(i)
        if isinstance(prop, adsk.core.ColorProperty) and prop.value:
            prop.value = adsk.core.Color.create(rgb[0], rgb[1], rgb[2], 255)
            break
    body.appearance = ap


def edges_on_plane(body, axis, value, tol=0.001):
    """Edges whose both ends lie on axis=value (cm)."""
    out = adsk.core.ObjectCollection.create()
    for e in body.edges:
        s, t = e.startVertex.geometry if e.startVertex else None, e.endVertex.geometry if e.endVertex else None
        pts = [p for p in (s, t) if p is not None]
        if not pts:
            bb = e.boundingBox
            pts = [bb.minPoint, bb.maxPoint]
        if all(abs(getattr(p, axis) - value) < tol for p in pts):
            bb = e.boundingBox
            if abs(getattr(bb.minPoint, axis) - value) < tol and abs(getattr(bb.maxPoint, axis) - value) < tol:
                out.add(e)
    return out


# ------------------------------------------------------------------ parts
def build_front(L):
    W, H, T = L["W"], L["H"], L["T"]
    zs, zfi = L["z_back_in"], L["z_face_in"]
    occ = new_comp("FrontShell")
    c = occ.component
    sk = sketch(c, "Outline")
    rrect(sk, 0, 0, W, H, L["corner_r"])
    done(sk)
    body = extrude(c, sk, zs, T, NEW, "FrontShell").bodies.item(0)
    B = [body]
    sk = sketch(c, "Cavity")
    rrect(sk, L["in_x0"], L["in_y0"], L["in_x1"], L["in_y1"], L["in_r"])
    done(sk)
    extrude(c, sk, zs - 0.01, zfi, CUT, bodies=B)
    sk = sketch(c, "Window")
    rrect(sk, L["win_x0"], L["win_y0"], L["win_x0"] + L["win_w"], L["win_y0"] + L["win_h"], 1.0)
    done(sk)
    extrude(c, sk, zfi - 0.01, T + 0.01, CUT, bodies=B)

    # panel locating ring at panel level
    cl = L["clear"]
    sk = sketch(c, "PanelRing")
    rrect(sk, L["in_x0"], L["in_y0"], L["in_x1"], L["in_y1"], L["in_r"])
    rrect(sk, L["pan_x0"] - cl, L["pan_y0"] - cl, L["pan_x1"] + cl, L["pan_y1"] + cl)
    done(sk)
    extrude(c, sk, L["z_pan0"], zfi, JOIN, bodies=B, pick=smallest)
    # gap where the ribbon leaves the glass, and a thinner wall so it can fold round the edge
    box(c, "RibbonGap", L["in_x0"] - 0.01, L["fpc_y0"], L["z_pan0"], L["pan_x0"], L["fpc_y1"], zfi, CUT, B)
    box(c, "RibbonWallRelief", L["in_x0"] - 0.8, L["fpc_y0"], L["z_ch0"] - 1.0, L["in_x0"] + 0.01, L["fpc_y1"],
        zfi, CUT, B)

    # screw bosses + M2 insert holes
    sk = sketch(c, "Bosses")
    for x, y in L["bosses"]:
        circle(sk, x, y, L["boss_r"])
    done(sk)
    extrude(c, sk, zs, zfi, JOIN, bodies=B)
    sk = sketch(c, "InsertHoles")
    for x, y in L["bosses"]:
        circle(sk, x, y, 1.6)
    done(sk)
    extrude(c, sk, zs - 0.01, zs + 5.0, CUT, bodies=B)

    # ---- page buttons on the right edge: switch holders + flex tabs cut into the wall
    sw, sd, zm = L["sw"], L["sw_depth"], L["z_mid"]
    z_hold0 = zs + 1.2                                  # clear of the back plate's locating lip
    act_x = L["in_x1"] - 0.2                            # switch actuator face
    for name, yc, hinge_top in [("Next", L["btn_next_y"], True), ("Prev", L["btn_prev_y"], False)]:
        box(c, f"Holder{name}", act_x - sd - 2.9, yc - sw / 2 - 1.2, z_hold0, L["in_x1"] - 0.4,
            yc + sw / 2 + 1.2, zfi, JOIN, B)
        box(c, f"Pocket{name}", act_x - sd - 0.15, yc - sw / 2 - 0.15, z_hold0 - 0.01, L["in_x1"] - 0.39,
            yc + sw / 2 + 0.15, zm + sw / 2 + 0.15, CUT, B)
        box(c, f"PinWindow{name}", act_x - sd - 3.0, yc - 2.5, zm - 2.5, act_x - sd, yc + 2.5, zm + 2.5, CUT, B)
        flex_tab(c, B, L, "x", yc, hinge_top, name)
    # ---- menu button on the top edge
    xc = L["btn_menu_x"]
    act_y = L["in_y1"] - 0.2
    # full-depth back wall below the chassis; above it only the strip beyond the panel's top edge
    # (top part first: it hangs from the face, so the lower part joins onto it)
    box(c, "HolderMenuTop", xc - sw / 2 - 1.2, L["pan_y1"] + 0.35, L["z_ch0"] - 0.4, xc + sw / 2 + 1.2,
        L["in_y1"] - 0.4, zfi, JOIN, B)
    box(c, "HolderMenu", xc - sw / 2 - 1.2, act_y - sd - 2.4, z_hold0, xc + sw / 2 + 1.2, L["in_y1"] - 0.4,
        L["z_ch0"] - 0.2, JOIN, B)
    box(c, "PocketMenu", xc - sw / 2 - 0.15, act_y - sd - 0.15, z_hold0 - 0.01, xc + sw / 2 + 0.15,
        L["in_y1"] - 0.39, zm + sw / 2 + 0.15, CUT, B)
    box(c, "PinWindowMenu", xc - 2.5, act_y - sd - 2.5, zm - 2.5, xc + 2.5, act_y - sd, zm + 2.5, CUT, B)
    flex_tab(c, B, L, "y", xc, True, "Menu")

    # ---- USB-C opening in the bottom wall, centred on the XIAO's connector
    xc, zc = L["W"] / 2, L["usb_zc"]
    sk = sketch(c, "USBC", c.xZConstructionPlane)
    rrect(sk, xc - 4.8, zc - 1.9, xc + 4.8, zc + 1.9, 1.85, plane="xz")
    done(sk)
    extrude(c, sk, -0.1, L["wall"] + 0.1, CUT, bodies=B, axis="y")
    sk = sketch(c, "USBCPlugRecess", c.xZConstructionPlane)
    rrect(sk, xc - 6.4, zc - 3.5, xc + 6.4, zc + 3.5, 3.4, plane="xz")
    done(sk)
    extrude(c, sk, -0.1, L["wall"] - 0.8, CUT, bodies=B, axis="y")

    # ---- edges: chamfer the front outer edge and the window edge
    ch = c.features.chamferFeatures
    edges = edges_on_plane(body, "z", cm(T))
    if edges.count:
        ci = ch.createInput2()
        ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(edges, VI.createByReal(cm(L["front_chamfer"])), True)
        ch.add(ci)
    appearance(body, APPEAR_CASE, "Teal PETG")
    return occ, body


def flex_tab(c, B, L, wall_axis, centre, hinge_far_end, name):
    """Cantilever button cut into a side wall (wall_axis 'x' = right wall, 'y' = top wall)."""
    zm, half = L["z_mid"], L["sw"] / 2
    z0, z1 = zm - half, zm + half
    s, n, tt = L["slot"], L["tab_len"], L["tab_t"]
    a0, a1 = centre - n / 2, centre + n / 2
    # U-shaped slot: two long slots along the tab + one across the free end.
    # hinge_far_end=True keeps the high-coordinate end attached (free end at a0).
    lo, hi = (a0 - s, a1) if hinge_far_end else (a0, a1 + s)
    end0, end1 = (a0 - s, a0) if hinge_far_end else (a1, a1 + s)
    if wall_axis == "x":
        w0, w1 = L["in_x1"] - 0.05, L["W"] + 0.05
        box(c, f"Slot{name}A", w0, lo, z0 - s, w1, hi, z0, CUT, B)
        box(c, f"Slot{name}B", w0, lo, z1, w1, hi, z1 + s, CUT, B)
        box(c, f"Slot{name}End", w0, end0, z0 - s, w1, end1, z1 + s, CUT, B)
        box(c, f"Thin{name}", L["in_x1"] - 0.05, a0, z0, L["W"] - tt, a1, z1, CUT, B)
        box(c, f"Nub{name}", L["in_x1"] - 0.1, centre - 1.5, zm - 1.5, L["W"] - tt + 0.01, centre + 1.5,
            zm + 1.5, JOIN, B)
        box(c, f"Pad{name}", L["W"] - 0.01, a0 + 1.0, z0 + 1.0, L["W"] + 0.5, a1 - 1.0, z1 - 1.0, JOIN, B)
    else:
        w0, w1 = L["in_y1"] - 0.05, L["H"] + 0.05
        box(c, f"Slot{name}A", lo, w0, z0 - s, hi, w1, z0, CUT, B)
        box(c, f"Slot{name}B", lo, w0, z1, hi, w1, z1 + s, CUT, B)
        box(c, f"Slot{name}End", end0, w0, z0 - s, end1, w1, z1 + s, CUT, B)
        box(c, f"Thin{name}", a0, L["in_y1"] - 0.05, z0, a1, L["H"] - tt, z1, CUT, B)
        box(c, f"Nub{name}", centre - 1.5, L["in_y1"] - 0.1, zm - 1.5, centre + 1.5, L["H"] - tt + 0.01,
            zm + 1.5, JOIN, B)
        box(c, f"Pad{name}", a0 + 1.0, L["H"] - 0.01, z0 + 1.0, a1 - 1.0, L["H"] + 0.5, z1 - 1.0, JOIN, B)


def build_chassis(L):
    occ = new_comp("Chassis")
    c = occ.component
    z0, z1 = L["z_ch0"], L["z_pan0"]
    sk = sketch(c, "Plate")
    rrect(sk, L["ch_x0"], L["ch_y0"], L["ch_x1"], L["ch_y1"], 2.0)
    done(sk)
    body = extrude(c, sk, z0, z1, NEW, "Chassis").bodies.item(0)
    B = [body]
    # clear the bottom-left screw boss and the ribbon fold
    bx, by = L["bosses"][0]
    sk = sketch(c, "BossNotch")
    circle(sk, bx, by, L["boss_r"] + 0.4)
    done(sk)
    extrude(c, sk, z0 - 0.01, z1 + 0.01, CUT, bodies=B)
    box(c, "RibbonFold", L["ch_x0"] - 0.01, L["fpc_y0"], z0 - 0.01, L["pan_x0"] + 2.0, L["fpc_y1"], z1 + 0.01, CUT, B)
    # retaining rims on the back face (hang towards the back plate)
    def rim(name, x0, y0, w, h, depth, open_side=None):
        t, cl = 1.2, 0.4
        sk = sketch(c, name)
        rrect(sk, x0 - cl - t, y0 - cl - t, x0 + w + cl + t, y0 + h + cl + t, 1.0)
        rrect(sk, x0 - cl, y0 - cl, x0 + w + cl, y0 + h + cl)
        done(sk)
        extrude(c, sk, z0 - depth, z0, JOIN, bodies=B, pick=smallest)
        if open_side == "bottom":
            box(c, name + "Open", x0 - cl - t - 0.1, y0 - cl - t - 0.1, z0 - depth - 0.1,
                x0 + w + cl + t + 0.1, y0 + 2.0, z0, CUT, B)
        if open_side == "left":   # where the panel ribbon plugs into the adapter
            box(c, name + "Open", x0 - cl - t - 0.1, y0 + 3.0, z0 - depth - 0.1,
                x0 - cl + 0.01, y0 + h - 3.0, z0, CUT, B)
    bw, bh, _ = L["batt"]
    rim("BatteryRim", L["batt_xy"][0], L["batt_xy"][1], bh, bw, 2.5, open_side="bottom")   # leads exit here
    rim("SDRim", L["sd_xy"][0], L["sd_xy"][1], L["sd"][0], L["sd"][1], 1.5, open_side="bottom")  # card end
    rim("AdapterRim", L["adapter_xy"][0], L["adapter_xy"][1], L["adapter"][0], L["adapter"][1], 1.5, open_side="left")
    # XIAO: the USB-C sits in the bottom wall; a bar across the far end stops it sliding up. The long
    # edges stay open so the soldered wires on its pins have room.
    xx0, xx1 = L["xiao_x0"], L["xiao_x0"] + L["xiao_w"]
    yend = L["xiao_y0"] + L["xiao_l"] + 0.3
    box(c, "XiaoEndStop", xx0 + 1.5, yend, L["xiao_back"] - 0.3, xx1 - 1.5, yend + 1.2, z0 + 0.01, JOIN, B)
    appearance(body, APPEAR_CHASSIS, "Teal PETG light")
    return occ, body


def build_back(L):
    occ = new_comp("BackPlate")
    c = occ.component
    W, H, zb = L["W"], L["H"], L["z_back_in"]
    sk = sketch(c, "Outline")
    rrect(sk, 0, 0, W, H, L["corner_r"])
    done(sk)
    body = extrude(c, sk, 0, zb, NEW, "BackPlate").bodies.item(0)
    B = [body]
    # locating lip that fits inside the front shell's walls
    g, t = 0.25, 1.2
    sk = sketch(c, "Lip")
    rrect(sk, L["in_x0"] + g, L["in_y0"] + g, L["in_x1"] - g, L["in_y1"] - g, L["in_r"] - g)
    rrect(sk, L["in_x0"] + g + t, L["in_y0"] + g + t, L["in_x1"] - g - t, L["in_y1"] - g - t,
          max(0.5, L["in_r"] - g - t))
    done(sk)
    extrude(c, sk, zb, zb + 1.0, JOIN, bodies=B, pick=smallest)
    sk = sketch(c, "LipBossNotches")
    for x, y in L["bosses"]:
        circle(sk, x, y, L["boss_r"] + 0.4)
    done(sk)
    extrude(c, sk, zb - 0.01, zb + 1.01, CUT, bodies=B)
    # pocket for the steel plates (left 1.2 mm skin behind them)
    sx, sy, st = L["steel"]
    n = L["steel_n"]
    x0 = (W - sx) / 2 - 0.1
    box(c, "SteelPocket", x0, L["steel_y0"] - 0.1, zb - st, x0 + sx + 0.2, L["steel_y0"] + n * sy + 0.1, zb + 0.01,
        CUT, B)
    # posts that press the chassis against the panel. Fixed positions, not from LAYOUT: move them
    # by hand if the outline changes
    sk = sketch(c, "PressPosts")
    for x, y in [(14, 9), (98, 9), (12, 120), (98, 120)]:
        circle(sk, x, y, 2.0)
    done(sk)
    extrude(c, sk, zb, L["z_ch0"] - 0.1, JOIN, bodies=B)
    # post that holds the XIAO up against the chassis (through a square of foam tape). y = 10 is fixed;
    # XiaoFoam in build_refs assumes the same spot
    sk = sketch(c, "XiaoPost")
    circle(sk, W / 2, 10.0, 2.5)
    done(sk)
    extrude(c, sk, zb, L["xiao_back"] - L["xiao_foam"], JOIN, bodies=B)
    # cradle for the 470 uF capacitor, lying on its side beside the XIAO
    cx0, cy = L["cap_xy"]
    r = L["cap_d"] / 2
    box(c, "CapPocket", cx0 - 0.5, cy - r - 0.2, L["cap_floor"], cx0 + L["cap_l"] + 2.5, cy + r + 0.2, zb + 0.01,
        CUT, B)
    # USB-C plug recess continues into the back plate if it reaches below the front shell
    zc = L["usb_zc"]
    if zc - 3.5 < zb:
        sk = sketch(c, "USBCPlugRecess", c.xZConstructionPlane)
        rrect(sk, W / 2 - 6.4, zc - 3.5, W / 2 + 6.4, zc + 3.5, 3.4, plane="xz")
        done(sk)
        extrude(c, sk, -0.1, L["wall"] - 0.8, CUT, bodies=B, axis="y")
    # M2 screws: counterbore from the back
    sk = sketch(c, "ScrewHoles")
    for x, y in L["bosses"]:
        circle(sk, x, y, 1.2)
    done(sk)
    extrude(c, sk, -0.01, zb + 1.01, CUT, bodies=B)
    sk = sketch(c, "ScrewCounterbores")
    for x, y in L["bosses"]:
        circle(sk, x, y, 2.1)
    done(sk)
    extrude(c, sk, -0.01, 1.4, CUT, bodies=B)
    appearance(body, APPEAR_CASE, "Teal PETG")
    return occ, body, outer_loop_edges(body, "z", 0.0)


def outer_loop_edges(body, axis, value):
    """Edges of the outer loop of the biggest planar face lying on axis=value (cm)."""
    best = None
    for f in body.faces:
        bb = f.boundingBox
        if abs(getattr(bb.minPoint, axis) - value) < 1e-4 and abs(getattr(bb.maxPoint, axis) - value) < 1e-4:
            if best is None or f.area > best.area:
                best = f
    out = adsk.core.ObjectCollection.create()
    if best:
        for loop in best.loops:
            if loop.isOuter:
                for e in loop.edges:
                    out.add(e)
    return out


def build_refs(L):
    occ = new_comp("RefParts")
    c = occ.component
    made = {}

    def part(name, x0, y0, z0, x1, y1, z1):
        f = box(c, name, x0, y0, z0, x1, y1, z1, NEW, body_name=name)
        made[name] = f.bodies.item(0)
        return made[name]

    part("Panel", L["pan_x0"], L["pan_y0"], L["z_pan0"], L["pan_x1"], L["pan_y1"], L["z_pan1"])
    part("PanelActiveArea", L["aa_x0"], L["aa_y0"], L["z_pan1"], L["aa_x0"] + L["aa_w"], L["aa_y0"] + L["aa_h"],
         L["z_pan1"] + 0.02)
    fy0, fy1 = L["fpc_y0"] + 3, L["fpc_y1"] - 3
    part("RibbonFold", L["in_x0"] - 0.6, fy0, L["z_ch0"] - 0.2, L["pan_x0"] - 0.1, fy1, L["z_pan1"])
    ax, ay = L["adapter_xy"]
    part("RibbonOnChassis", L["pan_x0"] - 0.1, ay + 4, L["z_ch0"] - 0.2, ax + 4, ay + L["adapter"][1] - 4, L["z_ch0"])
    part("AdapterDESPI", ax, ay, L["z_ch0"] - L["adapter"][2] - 0.2, ax + L["adapter"][0], ay + L["adapter"][1],
         L["z_ch0"] - 0.2)
    xx, xy = L["xiao_x0"], L["xiao_y0"]
    part("XiaoPCB", xx, xy, L["xiao_back"], xx + L["xiao_w"], xy + L["xiao_l"], L["xiao_top"])
    part("XiaoShield", xx + 2, xy + 8, L["xiao_top"], xx + L["xiao_w"] - 2, xy + L["xiao_l"] - 1,
         L["xiao_top"] + L["xiao_shield"])
    part("XiaoUSBC", L["W"] / 2 - L["usb_w"] / 2, xy, L["usb_zc"] - L["usb_h"] / 2, L["W"] / 2 + L["usb_w"] / 2,
         xy + L["usb_l"], L["usb_zc"] + L["usb_h"] / 2)
    part("XiaoFoam", L["W"] / 2 - 2.5, 7.5, L["xiao_back"] - L["xiao_foam"], L["W"] / 2 + 2.5, 12.5, L["xiao_back"])
    cx0, cy = L["cap_xy"]
    r = L["cap_d"] / 2
    part("Cap470uF", cx0, cy - r, L["cap_floor"], cx0 + L["cap_l"], cy + r, L["cap_floor"] + L["cap_d"])
    bw, bh, bt = L["batt"]
    bx, by = L["batt_xy"]
    part("Battery", bx, by, L["z_ch0"] - bt, bx + bh, by + bw, L["z_ch0"])
    sx, sy = L["sd_xy"]
    part("SDBreakout", sx, sy, L["z_ch0"] - L["sd"][2], sx + L["sd"][0], sy + L["sd"][1], L["z_ch0"])
    # switches
    sw, sd, zm = L["sw"], L["sw_depth"], L["z_mid"]
    act_x = L["in_x1"] - 0.2
    for n, yc in [("SwitchNext", L["btn_next_y"]), ("SwitchPrev", L["btn_prev_y"])]:
        part(n, act_x - sd, yc - sw / 2, zm - sw / 2, act_x, yc + sw / 2, zm + sw / 2)
    act_y, xc = L["in_y1"] - 0.2, L["btn_menu_x"]
    part("SwitchMenu", xc - sw / 2, act_y - sd, zm - sw / 2, xc + sw / 2, act_y, zm + sw / 2)
    # steel plates
    sxw, syw, st = L["steel"]
    x0 = (L["W"] - sxw) / 2
    for i in range(L["steel_n"]):
        part(f"Steel{i + 1}", x0, L["steel_y0"] + i * syw, L["z_back_in"] - st, x0 + sxw,
             L["steel_y0"] + (i + 1) * syw - 0.05, L["z_back_in"])
    # Wi-Fi antenna sticker on the inside of the top wall, away from the steel (x fixed at 28-63)
    part("Antenna", 28.0, L["in_y1"] - 0.2, L["z_back_in"] + 1.2, 63.0, L["in_y1"], L["z_pan0"] - 0.3)
    return occ, made


# ------------------------------------------------------------------ run
def clear_previous():
    for i in range(root.occurrences.count - 1, -1, -1):
        occ = root.occurrences.item(i)
        if occ.component.name in MADE:
            occ.deleteMe()
    for j in range(root.joints.count - 1, -1, -1):
        root.joints.item(j).deleteMe()
    for j in range(root.asBuiltJoints.count - 1, -1, -1):
        root.asBuiltJoints.item(j).deleteMe()


def lock_together(occs):
    """Ground the front shell and lock the others to it where they were built (as-built rigid joints)."""
    occs[0].isGrounded = True
    for o in occs[1:]:
        ji = root.asBuiltJoints.createInput(occs[0], o, None)
        ji.setAsRigidJointMotion()
        j = root.asBuiltJoints.add(ji)
        j.name = f"{o.component.name}_to_FrontShell"


def run(_context=None):
    L = derive(LAYOUT)
    clear_previous()
    front_occ, front = build_front(L)
    chassis_occ, chassis = build_chassis(L)
    back_occ, back, back_edges = build_back(L)
    try:
        if back_edges.count:
            fi = back_occ.component.features.filletFeatures.createInput()
            fi.addConstantRadiusEdgeSet(back_edges, VI.createByReal(cm(LAYOUT["back_fillet"])), True)
            back_occ.component.features.filletFeatures.add(fi)
    except Exception:
        print("back fillet skipped:", traceback.format_exc().splitlines()[-1])
    refs_occ, refs = build_refs(L)
    lock_together([front_occ, chassis_occ, back_occ, refs_occ])
    return L, dict(front=front, chassis=chassis, back=back, refs=refs)
