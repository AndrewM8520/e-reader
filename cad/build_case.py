"""DIY e-reader case: builds the whole assembly in Fusion from the numbers in LAYOUT.

Run it in Fusion (Utilities > Scripts and Add-Ins, or through the Fusion MCP). It deletes any
components it made before and rebuilds, so change a value in LAYOUT and run it again.

Coordinates (mm): X across the front, Y up, Z thickness. The back of the case is z = 0 and the
screen face is z = T. "Left" and "right" are as you look at the screen.

Components:
  FrontShell  face + walls, screen window, screw bosses, switch holders, USB-C opening
  Chassis     plate behind the panel that holds the electronics and its support legs (printed)
  BackPlate   back cover with the steel pocket, battery recess, RESET/BOOT pinholes (printed)
  ButtonCaps  three identical loose caps, held in by the back plate (printed)
  FitStrip    test strip with four insert-hole sizes, printed first (not part of the reader)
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
    fpc_len=24.0, fpc_w=13.0,   # ribbon length beyond the glass, width at the plug (centred on the edge)
    win_margin=0.5,          # the window shows this much border round the active area
    bezel_side=13.0, bezel_top=12.0, bezel_bot=12.0,
    wall=2.4, face_t=1.2, foam_t=0.5, chassis_t=1.2,
    elec_h=6.6,              # space behind the chassis for the electronics (battery is 6.2)
    back_t=3.2, steel_t=2.0,
    corner_r=6.0, front_chamfer=0.8, back_chamfer=1.2,
    clear=0.3,               # print clearance round bought parts
    # Page buttons: centres down from the top of the case; the menu button's x on the top edge.
    # Adafruit 367 switch: 6 x 6 body 3.5 thick, 5.0 to the top of the plunger, legs 7.7 across
    btn_next_y_from_top=58.0, btn_prev_y_from_top=76.0, btn_menu_x=82.0,
    sw=6.0, sw_body=3.5, sw_depth=5.0, sw_legs=7.7, sw_leg_pitch=4.5,
    cap_len=13.0, cap_flange=1.2, cap_flange_t=1.0, cap_proud=0.6, cap_skin=1.2,
    cap_h=6.8, cap_play=0.25,   # cap_play: sliding clearance round a cap, each side
    # XIAO ESP32S3 Plus: component side towards the back plate, so RESET, BOOT and the antenna
    # socket can be reached; its back rests on two rails with room for the battery wires
    xiao_w=17.8, xiao_l=21.0, xiao_pcb=1.0, usb_w=8.94, usb_h=3.2, usb_l=7.35, usb_out=1.5,
    xiao_shield=2.2, xiao_rail=1.0, xiao_foam=0.5,
    xiao_btn_y=1.63, xiao_reset_x=-5.7, xiao_boot_x=6.1,   # from the board's USB edge / centre line
    xiao_bat_y=15.7,                                       # battery pads, from the USB edge
    # bought parts' footprints, (x0, y0) in case coordinates
    batt=(52.0, 34.0, 6.2), batt_xy=(62.0, 76.0),        # Little Bird LB-00238, leads at the bottom
    batt_recess=1.2,         # extra depth in the back plate behind the battery, for swelling
    sd=(20.3, 17.8, 3.0), sd_xy=(70.0, 30.0),            # Pololu 2597 microSD breakout, card end down
    # DESPI-C02, logo side towards the back plate, ribbon socket on its left edge. y comes from the
    # ribbon. The parts on its underside need adapter_gap; the coil is taller and gets a window
    adapter=(41.0, 22.0, 1.6), adapter_x=13.0, adapter_gap=1.8, adapter_coil=(25.0, 0.5, 33.0, 7.0),
    steel=(97.0, 20.0, 2.0), steel_n=3, steel_y0=14.0,   # Carinya 97x20x2 mending plates
    # 470 uF electrolytic (Jaycar RE6194) lying on the chassis, clearing into the back plate
    cap_d=8.0, cap_l=12.0, cap_xy=(70.0, 8.4),           # x0 of the body, y of its axis
    cap_floor=1.0,           # back plate skin left under the capacitor
    antenna=(40.0, 8.0), antenna_xy=(31.0, 89.0),        # Adafruit 2308, upright in a shallow recess
    # legs from the chassis down to the back plate, so the glass is held up all over
    legs=[(14, 9), (36, 9), (98, 9), (12, 36), (36, 34), (100, 36), (36, 49), (60, 49), (98, 58),
          (80, 62), (12, 93), (12, 128), (51, 96), (51, 128), (100.4, 100), (100.4, 128)],
    insert_d=3.2, insert_depth=5.0,
)

APPEAR_CASE = (0, 128, 128)      # teal PETG
APPEAR_CHASSIS = (40, 150, 150)
APPEAR_CAPS = (235, 235, 230)

app = adsk.core.Application.get()
des = adsk.fusion.Design.cast(app.activeProduct)
root = des.rootComponent
VI = adsk.core.ValueInput
P3 = adsk.core.Point3D
NEW = adsk.fusion.FeatureOperations.NewBodyFeatureOperation
JOIN = adsk.fusion.FeatureOperations.JoinFeatureOperation
CUT = adsk.fusion.FeatureOperations.CutFeatureOperation
MADE = ["FrontShell", "Chassis", "BackPlate", "ButtonCaps", "FitStrip", "RefParts"]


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
    L["btn_next_y"] = L["H"] - L["btn_next_y_from_top"]
    L["btn_prev_y"] = L["H"] - L["btn_prev_y_from_top"]
    # the caps' slots are open at the back plate's seam, which puts the caps mid-thickness
    L["cap_z0"] = L["z_back_in"] + 0.2
    L["cap_z1"] = L["cap_z0"] + L["cap_h"]
    L["z_btn"] = (L["cap_z0"] + L["cap_z1"]) / 2
    L["fpc_y"] = (L["pan_y0"] + L["pan_y0"] + L["pan_h"]) / 2    # ribbon centre
    L["fpc_y0"], L["fpc_y1"] = L["fpc_y"] - 16.0, L["fpc_y"] + 16.0
    L["adapter_xy"] = (L["adapter_x"], L["fpc_y"] - L["adapter"][1] / 2)
    L["boss_r"], L["boss_in"] = 3.0, 5.0
    b = L["boss_in"]
    L["bosses"] = [(b, b), (L["W"] - b, b), (b, L["H"] - b), (L["W"] - b, L["H"] - b)]
    L["xiao_x0"] = L["W"] / 2 - L["xiao_w"] / 2                 # USB-C centred on the bottom edge
    L["xiao_y0"] = L["in_y0"] + 0.1
    L["xiao_back"] = L["z_ch0"] - L["xiao_rail"]                 # board face towards the screen
    L["xiao_top"] = L["xiao_back"] - L["xiao_pcb"]               # component face, towards the back
    L["usb_zc"] = L["xiao_top"] - L["usb_h"] / 2
    L["ch_x0"], L["ch_y0"] = L["in_x0"] + L["clear"], L["in_y0"] + L["clear"]
    L["ch_x1"] = L["pan_x1"] + 0.2                              # stops short of the right button holders
    L["ch_y1"] = L["pan_y1"] + 0.1                              # stops short of the menu holder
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
    box(c, "RibbonWallRelief", L["in_x0"] - 0.8, L["fpc_y0"], zs - 0.01, L["in_x0"] + 0.01, L["fpc_y1"],
        zfi, CUT, B)

    # screw bosses + M2 insert holes
    sk = sketch(c, "Bosses")
    for x, y in L["bosses"]:
        circle(sk, x, y, L["boss_r"])
    done(sk)
    extrude(c, sk, zs, zfi, JOIN, bodies=B)
    sk = sketch(c, "InsertHoles")
    for x, y in L["bosses"]:
        circle(sk, x, y, L["insert_d"] / 2)
    done(sk)
    extrude(c, sk, zs - 0.01, zs + L["insert_depth"], CUT, bodies=B)

    # ---- switch holders and cap slots, all open towards the back plate so nothing prints in mid-air
    for name, edge, centre in buttons(L):
        switch_holder(c, B, L, name, edge, centre)

    # ---- USB-C opening in the bottom wall, centred on the XIAO's connector. It is open at the back
    # plate's seam so the chassis drops in with the XIAO already on it; a tongue on the plate closes it
    xc, zc = L["W"] / 2, L["usb_zc"]
    sk = sketch(c, "USBC", c.xZConstructionPlane)
    rrect(sk, xc - 4.8, zc - 1.9, xc + 4.8, zc + 1.9, 1.85, plane="xz")
    done(sk)
    extrude(c, sk, -0.1, L["wall"] + 0.1, CUT, bodies=B, axis="y")
    box(c, "USBCSlot", xc - 4.8, -0.1, zs - 0.02, xc + 4.8, L["wall"] + 0.1, zc, CUT, B)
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


def buttons(L):
    return [("Next", "right", L["btn_next_y"]), ("Prev", "right", L["btn_prev_y"]),
            ("Menu", "top", L["btn_menu_x"])]


def edge_box(c, L, name, edge, centre, d0, d1, a0, a1, z0, z1, op, bodies=None, body_name=None):
    """box() in button terms: d = distance in from the case's outer face, a = along the edge."""
    if edge == "right":
        return box(c, name, L["W"] - d1, centre + a0, z0, L["W"] - d0, centre + a1, z1, op, bodies, body_name)
    return box(c, name, centre + a0, L["H"] - d1, z0, centre + a1, L["H"] - d0, z1, op, bodies, body_name)


def button_depths(L):
    """Distances in from the outer face: cap flange front/back, plunger tip, switch back."""
    front = L["cap_skin"] + 0.05
    back = front + L["cap_flange_t"]
    tip = back + 0.15
    return front, back, tip, tip + L["sw_depth"]


def switch_holder(c, B, L, name, edge, centre):
    """Block hanging from the face that takes a switch from the back, and the slots for its cap."""
    zs, zfi, zm = L["z_back_in"], L["z_face_in"], L["z_btn"]
    _, _, tip, sw_back = button_depths(L)
    half, play, below = L["sw"] / 2, L["cap_play"], zs - 0.02
    leg = L["sw_legs"] / 2 + 0.3
    wide = leg + 1.75
    # as deep as it can be without reaching over the panel, so the glass still drops straight in
    deep = (L["W"] - L["pan_x1"] - 0.45) if edge == "right" else (L["H"] - L["pan_y1"] - 0.37)
    front = tip + (L["sw_depth"] - L["sw_body"]) - 0.3
    edge_box(c, L, f"Holder{name}", edge, centre, front, deep, -wide, wide, zs + 0.5, zfi, JOIN, B)
    edge_box(c, L, f"Pocket{name}", edge, centre, front - 0.1, sw_back + 0.1, -half - 0.12, half + 0.12,
             below, zm + half + 0.15, CUT, B)
    for i, sign in enumerate((-1, 1)):                      # the legs slide down these with the switch
        a = sorted((sign * (half - 0.35), sign * leg))
        edge_box(c, L, f"Legs{name}{i}", edge, centre, sw_back - 2.0, deep + 0.1, a[0], a[1], below,
                 zm + L["sw_leg_pitch"] / 2 + 0.6, CUT, B)
    n = L["cap_len"] / 2
    ztop = L["cap_z1"] + play
    edge_box(c, L, f"CapSlot{name}", edge, centre, -0.1, L["wall"] + 0.1, -n - play, n + play, below, ztop, CUT, B)
    f = n + L["cap_flange"] + play
    edge_box(c, L, f"FlangeSlot{name}", edge, centre, L["cap_skin"], front - 0.1, -f, f, below, ztop, CUT, B)


def build_caps(L):
    occ = new_comp("ButtonCaps")
    c = occ.component
    front, back, _, _ = button_depths(L)
    n = L["cap_len"] / 2
    out = []
    for name, edge, centre in buttons(L):
        f = edge_box(c, L, f"Flange{name}", edge, centre, front, back, -n - L["cap_flange"], n + L["cap_flange"],
                     L["cap_z0"], L["cap_z1"], NEW, body_name=f"Cap{name}")
        body = f.bodies.item(0)
        edge_box(c, L, f"Nose{name}", edge, centre, -L["cap_proud"], front + 0.01, -n, n, L["cap_z0"], L["cap_z1"],
                 JOIN, [body])
        axis, at = ("x", L["W"]) if edge == "right" else ("y", L["H"])
        edges = edges_on_plane(body, axis, cm(at + L["cap_proud"]))
        ci = c.features.chamferFeatures.createInput2()
        ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(edges, VI.createByReal(cm(0.4)), True)
        c.features.chamferFeatures.add(ci)
        appearance(body, APPEAR_CAPS, "Button caps")
        out.append(body)
    return occ, out


def build_fit_strip(L):
    """Four insert holes, 2.8 / 3.0 / 3.2 / 3.4 mm (one to four notches), to try the real inserts in."""
    occ = new_comp("FitStrip")
    c = occ.component
    y0 = -25.0
    body = box(c, "Strip", 0, y0, 0, 44, y0 + 10, 7, NEW, body_name="FitStrip").bodies.item(0)
    for i, d in enumerate((2.8, 3.0, 3.2, 3.4)):
        x = 6.5 + i * 10.5
        sk = sketch(c, f"Hole{i + 1}")
        circle(sk, x, y0 + 5, d / 2)
        done(sk)
        extrude(c, sk, 7 - L["insert_depth"], 7.01, CUT, bodies=[body])
        for k in range(i + 1):
            nx = x - i * 1.0 + k * 2.0
            box(c, f"Notch{i + 1}{k}", nx - 0.5, y0 - 0.1, -0.1, nx + 0.5, y0 + 0.8, 7.1, CUT, [body])
    return occ, body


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
            box(c, name + "Open", x0 - cl - t - 0.1, y0 + 2.0, z0 - depth - 0.1,
                x0 - cl + 0.01, y0 + h - 2.0, z0, CUT, B)
    bw, bh, _ = L["batt"]
    rim("BatteryRim", L["batt_xy"][0], L["batt_xy"][1], bh, bw, 2.5, open_side="bottom")   # leads exit here
    rim("SDRim", L["sd_xy"][0], L["sd_xy"][1], L["sd"][0], L["sd"][1], 1.5, open_side="bottom")  # card end
    # adapter: stands on a strip at each end so the parts on its underside clear the chassis
    ax, ay = L["adapter_xy"]
    aw, ah, _ = L["adapter"]
    gap = L["adapter_gap"]
    rim("AdapterRim", ax, ay, aw, ah, gap + 1.0, open_side="left")
    box(c, "AdapterStripL", ax - 0.4, ay - 0.4, z0 - gap, ax + 6.0, ay + ah + 0.4, z0 + 0.01, JOIN, B)
    box(c, "AdapterStripR", ax + aw - 1.6, ay - 0.4, z0 - gap, ax + aw + 0.4, ay + ah + 0.4, z0 + 0.01, JOIN, B)
    kx0, ky0, kx1, ky1 = L["adapter_coil"]
    box(c, "CoilWindow", ax + kx0, ay + ky0, z0 - 0.01, ax + kx1, ay + ky1, z1 + 0.01, CUT, B)
    # XIAO: two rails under the board, guides at its corners, a stop that takes the push of a USB plug
    xx0, xx1, yy0 = L["xiao_x0"], L["xiao_x0"] + L["xiao_w"], L["xiao_y0"]
    xc, yend = L["W"] / 2, yy0 + L["xiao_l"] + 0.4
    for i, x in enumerate((xc - 5.0, xc + 5.0)):
        box(c, f"XiaoRail{i}", x - 0.8, yy0 + 0.6, L["xiao_back"], x + 0.8, yend - 0.6, z0 + 0.01, JOIN, B)
    box(c, "BatteryWireWindow", xc - 3.6, yy0 + L["xiao_bat_y"] - 3.0, z0 - 0.01, xc + 3.6,
        yy0 + L["xiao_bat_y"] + 3.0, z1 + 0.01, CUT, B)
    zg = L["xiao_top"] - 0.2
    for i, (x, y, y2) in enumerate([(xx0 - 1.85, yy0 + 0.4, yy0 + 2.1), (xx1 + 0.25, yy0 + 0.4, yy0 + 2.1),
                                    (xx0 - 1.85, yend - 1.6, yend + 3.0), (xx1 + 0.25, yend - 1.6, yend + 3.0)]):
        box(c, f"XiaoGuide{i}", x, y, zg, x + 1.6, y2, z0 + 0.01, JOIN, B)
    box(c, "XiaoStop", xc - 7.0, yend, zg, xc + 7.0, yend + 3.0, z0 + 0.01, JOIN, B)
    # capacitor: two low walls to lie between
    cx0, cy = L["cap_xy"]
    r = L["cap_d"] / 2 + 0.2
    for i, y in enumerate((cy - r - 1.2, cy + r)):
        box(c, f"CapWall{i}", cx0, y, z0 - 3.0, cx0 + L["cap_l"], y + 1.2, z0 + 0.01, JOIN, B)
    # legs to the back plate: shorter over the steel, where the insulation tape adds height
    zb = L["z_back_in"]
    sy0, sy1 = L["steel_y0"], L["steel_y0"] + L["steel_n"] * L["steel"][1]
    for where, short in (("Steel", 0.35), ("Plate", 0.1)):
        sk = sketch(c, f"Legs{where}")
        for x, y in L["legs"]:
            if (sy0 - 2 < y < sy1 + 2) == (where == "Steel"):
                circle(sk, x, y, 1.9)
        done(sk)
        extrude(c, sk, zb + short, z0 + 0.01, JOIN, bodies=B)
    # notches so the chassis slides in past the menu switch's legs
    for i, sign in enumerate((-1, 1)):
        a = sorted((L["btn_menu_x"] + sign * 2.65, L["btn_menu_x"] + sign * 4.4))
        box(c, f"MenuLegNotch{i}", a[0], L["ch_y1"] - 2.5, z0 - 0.01, a[1], L["ch_y1"] + 0.1, z1 + 0.01, CUT, B)
    # brace behind the menu switch, whose own back wall is thin
    _, _, _, sw_back = button_depths(L)
    mx = L["btn_menu_x"]
    box(c, "MenuBrace", mx - 2.4, L["ch_y1"] - 2.6, L["cap_z0"] + 0.4, mx + 2.4, L["ch_y1"], z0 + 0.01, JOIN, B)
    # stiffening rib, with a gap for the wires to the XIAO
    box(c, "RibL", 8.0, 53.2, z0 - 2.0, 44.0, 54.8, z0 + 0.01, JOIN, B)
    box(c, "RibR", 66.0, 53.2, z0 - 2.0, 101.0, 54.8, z0 + 0.01, JOIN, B)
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
    # no lip where the switches and caps come through, nor where the ribbon turns the corner
    for name, edge, centre in buttons(L):
        edge_box(c, L, f"LipGap{name}", edge, centre, L["wall"], L["wall"] + 1.6, -8.4, 8.4, zb, zb + 1.01, CUT, B)
    box(c, "LipGapRibbon", L["in_x0"], L["fpc_y0"], zb, L["in_x0"] + 1.6, L["fpc_y1"], zb + 1.01, CUT, B)
    box(c, "LipGapUSB", W / 2 - 10.5, L["in_y0"], zb, W / 2 + 10.5, L["in_y0"] + 1.6, zb + 1.01, CUT, B)
    # pocket for the steel plates (leaves a 1.2 mm skin behind them)
    sx, sy, st = L["steel"]
    n = L["steel_n"]
    x0 = (W - sx) / 2 - 0.1
    box(c, "SteelPocket", x0, L["steel_y0"] - 0.1, zb - st, x0 + sx + 0.2, L["steel_y0"] + n * sy + 0.1, zb + 0.01,
        CUT, B)
    # recess behind the battery so it can swell with age
    bw, bh, _ = L["batt"]
    bx, by = L["batt_xy"]
    box(c, "BatteryRecess", bx - 1.0, by - 1.0, zb - L["batt_recess"], bx + bh + 1.0, by + bw + 1.0, zb + 0.01, CUT, B)
    # shallow recess that shows where the antenna sticks
    al, aw = L["antenna"]
    ax, ay = L["antenna_xy"]
    box(c, "AntennaRecess", ax - 0.5, ay - 0.5, zb - 0.3, ax + aw + 0.5, ay + al + 0.5, zb + 0.01, CUT, B)
    # post that presses the XIAO onto its rails, through a square of foam tape on its metal can
    sk = sketch(c, "XiaoPost")
    circle(sk, W / 2, 11.4, 2.3)
    done(sk)
    extrude(c, sk, zb, L["xiao_top"] - L["xiao_shield"] - L["xiao_foam"], JOIN, bodies=B)
    # paperclip holes over the XIAO's RESET (left, seen from the front) and BOOT buttons
    sk = sketch(c, "ResetBoot")
    for dx in (L["xiao_reset_x"], L["xiao_boot_x"]):
        circle(sk, W / 2 + dx, L["xiao_y0"] + L["xiao_btn_y"], 0.9)
    done(sk)
    extrude(c, sk, -0.01, zb + 1.01, CUT, bodies=B)
    # stubs that keep the switches from sliding out of their pockets
    _, _, _, sw_back = button_depths(L)
    for name, edge, centre in buttons(L):
        edge_box(c, L, f"SwitchStub{name}", edge, centre, sw_back - 3.0, sw_back - 0.6, -2.2, 2.2, zb - 0.01,
                 L["z_btn"] - L["sw"] / 2 - 0.1, JOIN, B)
    # clearance for the 470 uF capacitor
    cx0, cy = L["cap_xy"]
    r = L["cap_d"] / 2
    box(c, "CapPocket", cx0 - 1.0, cy - r - 0.45, L["cap_floor"], cx0 + L["cap_l"] + 3.5, cy + r + 0.45, zb + 0.01,
        CUT, B)
    # tongue that closes the USB-C slot behind the connector
    box(c, "USBCTongue", W / 2 - 4.6, L["wall"] - 0.75, zb - 0.01, W / 2 + 4.6, L["wall"] + 1.0,
        L["usb_zc"] - 1.9, JOIN, B)
    # USB-C plug recess continues into the back plate if it reaches below the front shell
    zc = L["usb_zc"]
    if zc - 3.5 < zb:
        sk = sketch(c, "USBCPlugRecess", c.xZConstructionPlane)
        rrect(sk, W / 2 - 6.4, zc - 3.5, W / 2 + 6.4, zc + 3.5, 3.4, plane="xz")
        done(sk)
        extrude(c, sk, -0.1, L["wall"] - 0.8, CUT, bodies=B, axis="y")
    # M2 screws: counterbore from the back. A 0.2 mm skin is left across each hole so the counterbore's
    # ceiling prints as a bridge; the screw pushes through it
    sk = sketch(c, "ScrewCounterbores")
    for x, y in L["bosses"]:
        circle(sk, x, y, 2.1)
    done(sk)
    extrude(c, sk, -0.01, 1.4, CUT, bodies=B)
    sk = sketch(c, "ScrewHoles")
    for x, y in L["bosses"]:
        circle(sk, x, y, 1.2)
    done(sk)
    extrude(c, sk, 1.6, zb + 1.01, CUT, bodies=B)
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
    # ribbon: leaves the glass, turns down past the chassis, turns back into the adapter's socket
    fy, fw = L["fpc_y"], L["fpc_w"] / 2
    ax, ay = L["adapter_xy"]
    aw, ah, at = L["adapter"]
    zt = L["z_ch0"] - L["adapter_gap"]               # adapter's underside
    zl = zt - at                                      # its logo side
    part("RibbonAtGlass", 2.0, fy - 12.5, L["z_pan0"], L["pan_x0"] - 0.05, fy + 12.5, L["z_pan1"])
    part("RibbonDown", 2.0, fy - fw, zl - 1.2, 2.5, fy + fw, L["z_pan0"])
    part("RibbonBack", 2.5, fy - fw, zl - 1.2, ax, fy + fw, zl - 0.9)
    part("AdapterPCB", ax, ay, zl, ax + aw, ay + ah, zt)
    part("AdapterSocket", ax, ay + 2.5, zl - 2.2, ax + 5.5, ay + ah - 2.5, zl)
    part("AdapterHeader", ax + aw - 5.0, ay + 1.0, zl - 2.54, ax + aw - 1.5, ay + ah - 1.0, zl)
    part("AdapterPins", ax + aw - 1.5, ay + 1.8, zl - 1.6, ax + aw + 3.0, ay + ah - 1.8, zl - 0.95)
    part("AdapterCoil", ax + 26.5, ay + 1.4, zt, ax + 31.5, ay + 5.6, zt + 2.6)
    part("AdapterUnderside", ax + 9.5, ay + 1.5, zt, ax + 25.0, ay + ah - 1.5, zt + 1.4)
    xx, xy, xt = L["xiao_x0"], L["xiao_y0"], L["xiao_top"]
    xc = L["W"] / 2
    part("XiaoPCB", xx, xy, xt, xx + L["xiao_w"], xy + L["xiao_l"], L["xiao_back"])
    part("XiaoCan", xc - 6.2, xy + 6.8, xt - L["xiao_shield"], xc + 6.2, xy + 17.3, xt)
    sk = sketch(c, "XiaoUSBC", c.xZConstructionPlane)          # rounded like the real shell
    rrect(sk, xc - L["usb_w"] / 2, xt - L["usb_h"], xc + L["usb_w"] / 2, xt, 1.2, plane="xz")
    done(sk)
    y0 = xy - L["usb_out"]
    made["XiaoUSBC"] = extrude(c, sk, y0, y0 + L["usb_l"], NEW, "XiaoUSBC", axis="y").bodies.item(0)
    part("XiaoAntennaPlug", xc - 6.1, xy + 17.8, xt - 2.5, xc - 3.1, xy + 20.6, xt)
    part("XiaoBoardSocket", xc - 1.7, xy + 17.9, xt - 1.2, xc + 6.2, xy + 20.6, xt)
    for n, dx in (("XiaoReset", L["xiao_reset_x"]), ("XiaoBoot", L["xiao_boot_x"])):
        by = xy + L["xiao_btn_y"]
        part(n, xc + dx - 0.7, by - 1.0, xt - 1.5, xc + dx + 0.7, by + 1.0, xt)
    part("XiaoBatteryWires", xc - 2.2, xy + L["xiao_bat_y"] - 1.5, L["xiao_back"], xc + 2.2,
         xy + L["xiao_bat_y"] + 1.5, L["xiao_back"] + 1.8)
    ztop = xt - L["xiao_shield"]
    part("XiaoFoam", xc - 1.6, 9.8, ztop - L["xiao_foam"], xc + 1.6, 13.0, ztop)
    cx0, cy = L["cap_xy"]
    r = L["cap_d"] / 2
    part("Cap470uF", cx0, cy - r, L["z_ch0"] - L["cap_d"], cx0 + L["cap_l"], cy + r, L["z_ch0"])
    bw, bh, bt = L["batt"]
    bx, by = L["batt_xy"]
    part("Battery", bx, by, L["z_ch0"] - bt, bx + bh, by + bw, L["z_ch0"])
    sx, sy = L["sd_xy"]
    part("SDBreakout", sx, sy, L["z_ch0"] - L["sd"][2], sx + L["sd"][0], sy + L["sd"][1], L["z_ch0"])
    # switches: body, plunger, four legs
    _, _, tip, sw_back = button_depths(L)
    zm, half = L["z_btn"], L["sw"] / 2
    body0 = sw_back - L["sw_body"]
    for name, edge, centre in buttons(L):
        def sw_part(n, d0, d1, a0, a1, z0, z1, name=name, edge=edge, centre=centre):
            nm = f"Switch{name}{n}"
            f = edge_box(c, L, nm, edge, centre, d0, d1, a0, a1, z0, z1, NEW, body_name=nm)
            made[nm] = f.bodies.item(0)
        sw_part("", body0, sw_back, -half, half, zm - half, zm + half)
        sw_part("Plunger", tip, body0, -1.75, 1.75, zm - 1.75, zm + 1.75)
        for i, (sa, sz) in enumerate(((-1, -1), (-1, 1), (1, -1), (1, 1))):
            a = sorted((sa * (L["sw_legs"] / 2), sa * (half + 0.02)))
            z = zm + sz * L["sw_leg_pitch"] / 2
            sw_part(f"Leg{i}", sw_back - 1.5, sw_back + 3.0, a[0], a[1], z - 0.35, z + 0.35)
    # steel plates
    sxw, syw, st = L["steel"]
    x0 = (L["W"] - sxw) / 2
    for i in range(L["steel_n"]):
        part(f"Steel{i + 1}", x0, L["steel_y0"] + i * syw, L["z_back_in"] - st, x0 + sxw,
             L["steel_y0"] + (i + 1) * syw - 0.05, L["z_back_in"])
    part("Tape", x0, L["steel_y0"], L["z_back_in"], x0 + sxw, L["steel_y0"] + L["steel_n"] * syw, L["z_back_in"] + 0.3)
    al, aw2 = L["antenna"]
    nx, ny = L["antenna_xy"]
    part("Antenna", nx, ny, L["z_back_in"] - 0.3, nx + aw2, ny + al, L["z_back_in"] + 0.3)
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
    # a chamfer, not a fillet: this edge prints on the bed, and a fillet's first layers hang in the air
    try:
        if back_edges.count:
            ch = back_occ.component.features.chamferFeatures
            ci = ch.createInput2()
            ci.chamferEdgeSets.addEqualDistanceChamferEdgeSet(back_edges, VI.createByReal(cm(L["back_chamfer"])), True)
            ch.add(ci)
    except Exception:
        print("back chamfer skipped:", traceback.format_exc().splitlines()[-1])
    caps_occ, caps = build_caps(L)
    strip_occ, strip = build_fit_strip(L)
    refs_occ, refs = build_refs(L)
    lock_together([front_occ, chassis_occ, back_occ, caps_occ, refs_occ])
    return L, dict(front=front, chassis=chassis, back=back, caps=caps, strip=strip, refs=refs)
