"""Builds the Lichttest S7 station in Blender and renders docs/station.png
and docs/station-detail.png.

    blender -b --factory-startup -P docs/render/station.py
    blender -b --factory-startup -P docs/render/station.py -- --samples 32 --only detail

Units are metres, Z is up, the operator stands at -Y. Parts and names follow
docs/01-spec.md and docs/02-io-list.md. The moving parts, lamps and HMI
screen are set from one row of docs/render/cycle.json, the trace of the
Python model (docs/render/cycle.py). The stills use the first scan in step 50
(Measure); docs/render/demo.py uses every row for the demo video.
"""
import argparse
import json
import math
import os
import sys
import time

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS = os.path.dirname(HERE)
HDRI = os.path.join(HERE, "empty_warehouse_01_1k.hdr")
TRACE = os.path.join(HERE, "cycle.json")

TOP = 0.9          # worktop height
DEG = math.pi / 180


# ---------------------------------------------------------------- materials

def lin(hexcol):
    """sRGB hex to linear RGB, the space Blender's colour inputs use."""
    out = []
    for i in (0, 2, 4):
        c = int(hexcol[i:i + 2], 16) / 255
        out.append(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)
    return tuple(out)


MATS = {}


def mat(name, col, metal=0.0, rough=0.5, emit=0.0, coat=0.0, transm=0.0):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    p = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    p.inputs["Base Color"].default_value = (*lin(col), 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    p.inputs["Coat Weight"].default_value = coat
    p.inputs["Transmission Weight"].default_value = transm
    p.inputs["Emission Color"].default_value = (*lin(col), 1)
    p.inputs["Emission Strength"].default_value = emit
    MATS[name] = m
    return m


def set_emit(m, strength, base=None):
    """For lamps and LEDs. They start dark, and Cycles' AUTO emission sampling
    would then leave them out as light sources, so it is set to FRONT."""
    m.cycles.emission_sampling = "FRONT"
    p = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    p.inputs["Emission Strength"].default_value = strength
    if base:
        p.inputs["Base Color"].default_value = (*lin(base), 1)


def glass_mat(name, col, rough=0.02):
    """Clear plastic. Shadow rays pass straight through, so the parts behind
    the guard are not darkened by fake glass shadows."""
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    p = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    p.inputs["Base Color"].default_value = (*lin(col), 1)
    p.inputs["Roughness"].default_value = rough
    p.inputs["Transmission Weight"].default_value = 1.0
    p.inputs["IOR"].default_value = 1.58
    lp = nt.nodes.new("ShaderNodeLightPath")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Shadow Ray"], mix.inputs[0])
    nt.links.new(p.outputs[0], mix.inputs[1])
    nt.links.new(tr.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs["Surface"])
    MATS[name] = m
    return m


def screen_mat(col, strength=1.0):
    """Emission only, for the HMI screen, so its colours are not lit."""
    name = "screen_" + col
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    for n in list(nt.nodes):
        if n.type != "OUTPUT_MATERIAL":
            nt.nodes.remove(n)
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*lin(col), 1)
    e.inputs["Strength"].default_value = strength
    out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
    nt.links.new(e.outputs[0], out.inputs["Surface"])
    MATS[name] = m
    return m


ALU = mat("aluminium", "C9CCCF", metal=1.0, rough=0.35)
CHROME = mat("chrome", "EDEDED", metal=1.0, rough=0.08)
STEEL = mat("stainless", "B8BBBE", metal=1.0, rough=0.25)
BLACK = mat("black_anodised", "1D1E20", metal=0.6, rough=0.4)
POM = mat("black_plastic", "161616", rough=0.5)
TOPC = mat("worktop", "7D838A", rough=0.6)
GREY = mat("grey_sheet", "9EA3A8", rough=0.55)
RAL7035 = mat("light_grey", "C9CDC9", rough=0.5)
RED = mat("red_coat", "B0231B", rough=0.45)
YELLOW = mat("yellow", "F0BE00", rough=0.4)
BLUE_T = mat("blue_tube", "2F6FD0", rough=0.3)
BLUE = mat("blue_button", "1F55B8", rough=0.3)
CABLE = mat("cable", "3A3D40", rough=0.6)
PCB = mat("pcb", "1C6A37", rough=0.3, coat=0.6)
GOLD = mat("gold", "E2B451", metal=1.0, rough=0.25)
WHITE = mat("white", "F2F2F2", rough=0.5)
LABEL = mat("label_dark", "202224", rough=0.4)
FLOOR = mat("floor", "8E9195", rough=0.85)
TRAY = mat("tray", "3C4045", rough=0.6)
GLASS = glass_mat("polycarbonate", "EEF3F6")
START_CAP = mat("start_cap", "F2F2F2", rough=0.3)
SLOT_LED = mat("slot_led", "FF8A00", rough=0.3)
# signal tower lamps: (material, colour on, colour off, emission when on)
LAMPS = {k: (mat("lamp_" + k, off, rough=0.3), on, off, s) for k, on, off, s in (
    ("green", "1E9A40", "0B2A13", 0.35),
    ("yellow", "D89400", "3A2A06", 0.25),
    ("red", "D82020", "380B0A", 0.35))}

# ------------------------------------------------------------------- meshes

def link(ob, parent):
    bpy.context.scene.collection.objects.link(ob)
    if parent is not None:
        ob.parent = parent
    return ob


def mesh_obj(name, bm, m, parent=None):
    """Smooth shading, with edges sharper than 35 degrees kept sharp."""
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:
        if len(e.link_faces) != 2 or e.calc_face_angle(0) > 35 * DEG:
            e.smooth = False
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(m)
    return link(bpy.data.objects.new(name, me), parent)


def box(lo, hi, m, name="box", bevel=0.0, parent=None):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    lo, hi = Vector(lo), Vector(hi)
    for v in bm.verts:
        t = v.co + Vector((0.5, 0.5, 0.5))
        v.co = Vector((lo.x + t.x * (hi.x - lo.x), lo.y + t.y * (hi.y - lo.y),
                       lo.z + t.z * (hi.z - lo.z)))
    if bevel:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=3,
                        affect="EDGES", profile=0.5, clamp_overlap=True)
    return mesh_obj(name, bm, m, parent)


AXIS_ROT = {"Z": Matrix.Identity(4), "X": Matrix.Rotation(90 * DEG, 4, "Y"),
            "Y": Matrix.Rotation(-90 * DEG, 4, "X")}


def cyl(c, r, h, m, axis="Z", r2=None, seg=40, name="cyl", parent=None):
    """Cylinder (or cone with r2) centred on c, length h along axis."""
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=seg,
                          radius1=r, radius2=r if r2 is None else r2, depth=h)
    bmesh.ops.transform(bm, verts=bm.verts,
                        matrix=Matrix.Translation(c) @ AXIS_ROT[axis])
    return mesh_obj(name, bm, m, parent)


def dome(c, r, zscale, m, parent=None):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=20, radius=r)
    bmesh.ops.transform(bm, verts=bm.verts, matrix=Matrix.Translation(c)
                        @ Matrix.Diagonal((1, 1, zscale, 1)))
    return mesh_obj("dome", bm, m, parent)


def prism(pts, length, m, matrix, name="prism", parent=None):
    """Polygon pts (counter-clockwise, local XY) extruded along local Z."""
    bm = bmesh.new()
    b = [bm.verts.new((x, y, 0)) for x, y in pts]
    t = [bm.verts.new((x, y, length)) for x, y in pts]
    bm.faces.new(b[::-1])
    bm.faces.new(t)
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        bm.faces.new((b[i], b[j], t[j], t[i]))
    bmesh.ops.transform(bm, verts=bm.verts, matrix=matrix)
    return mesh_obj(name, bm, m, parent)


def slot_section(s):
    """Simplified T-slot aluminium profile, one slot per side."""
    h, w, d = s / 2, 0.13 * s, 0.15 * s
    return [(-h, -h), (-w, -h), (-w, -h + d), (w, -h + d), (w, -h),
            (h, -h), (h, -w), (h - d, -w), (h - d, w), (h, w),
            (h, h), (w, h), (w, h - d), (-w, h - d), (-w, h),
            (-h, h), (-h, w), (-h + d, w), (-h + d, -w), (-h, -w)]


def profile(lo, hi, s=0.04, parent=None):
    """Aluminium profile filling the axis-aligned box lo..hi; the long side
    is the profile axis."""
    lo, hi = Vector(lo), Vector(hi)
    size = hi - lo
    axis = "XYZ"[max(range(3), key=lambda i: size[i])]
    length = size["XYZ".index(axis)]
    centre = (lo + hi) / 2
    start = centre.copy()
    start["XYZ".index(axis)] = lo["XYZ".index(axis)]
    return prism(slot_section(s), length, ALU,
                 Matrix.Translation(start) @ AXIS_ROT[axis], "profile", parent)


def tube(points, r, m, name="tube"):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = r
    cu.bevel_resolution = 4
    cu.use_fill_caps = True
    sp = cu.splines.new("NURBS")
    sp.points.add(len(points) - 1)
    for p, c in zip(sp.points, points):
        p.co = (*c, 1.0)
    sp.order_u = 3
    sp.use_endpoint_u = True
    sp.resolution_u = 16
    cu.materials.append(m)
    return link(bpy.data.objects.new(name, cu), None)


def group(loc, rot=(0, 0, 0), parent=None):
    e = bpy.data.objects.new("group", None)
    e.location = loc
    e.rotation_euler = rot
    return link(e, parent)


def text(body, loc, size, m, align="CENTER", rot=(0, 0, 0), parent=None):
    cu = bpy.data.curves.new("text", "FONT")
    cu.body = body
    cu.size = size
    cu.align_x = align
    cu.align_y = "CENTER"
    cu.materials.append(m)
    ob = bpy.data.objects.new("text", cu)
    ob.location = loc
    ob.rotation_euler = rot
    return link(ob, parent)


def label(body, centre, w, h, size, rot, parent=None):
    """Label plate, white on black. Local +Z of rot is the plate normal."""
    g = group(centre, rot, parent)
    box((-w / 2, -h / 2, 0), (w / 2, h / 2, 0.0012), LABEL, "label", parent=g)
    text(body, (0, 0, 0.0014), size, WHITE, parent=g)
    return g


FRONT = (90 * DEG, 0, 0)   # plate on a face looking towards -Y


# -------------------------------------------------------------------- scene

def clear_scene():
    for ob in list(bpy.data.objects):
        bpy.data.objects.remove(ob, do_unlink=True)


def floor():
    """Floor that bends up into a back wall, so there is no horizon line."""
    prof = [(-4.0, 0.0), (1.2, 0.0)]
    R = 1.2
    for i in range(1, 13):
        a = -90 * DEG + i * 90 * DEG / 12
        prof.append((1.2 + R * math.cos(a), R + R * math.sin(a)))
    prof.append((2.4, 4.0))
    bm = bmesh.new()
    left = [bm.verts.new((-5.0, y, z)) for y, z in prof]
    right = [bm.verts.new((5.0, y, z)) for y, z in prof]
    for i in range(len(prof) - 1):
        bm.faces.new((left[i], right[i], right[i + 1], left[i + 1]))
    for f in bm.faces:
        f.smooth = True
    me = bpy.data.meshes.new("floor")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(FLOOR)
    link(bpy.data.objects.new("floor", me), None)


def bench():
    W, D = 1.2, 0.75
    box((-W / 2, -D / 2, TOP - 0.025), (W / 2, D / 2, TOP), TOPC, "worktop", 0.002)
    for x in (-0.56, 0.56):
        for y in (-0.335, 0.335):
            profile((x - 0.02, y - 0.02, 0.06), (x + 0.02, y + 0.02, TOP - 0.025))
            cyl((x, y, 0.006), 0.025, 0.012, POM)          # levelling foot
            cyl((x, y, 0.036), 0.006, 0.048, CHROME)        # threaded stud
    for z in (TOP - 0.065, 0.15):
        for y in (-0.335, 0.335):
            profile((-0.54, y - 0.02, z), (0.54, y + 0.02, z + 0.04))
        for x in (-0.56, 0.56):
            profile((x - 0.02, -0.315, z), (x + 0.02, 0.315, z + 0.04))
    box((-0.54, -0.355, 0.19), (0.54, 0.355, 0.205), GREY, "shelf")
    # control cabinet with the CPU 1214C G2 and the analog module, on the shelf
    box((0.10, -0.195, 0.205), (0.52, 0.30, 0.62), RAL7035, "cabinet", 0.003)
    box((0.105, -0.200, 0.21), (0.515, -0.195, 0.615), RAL7035, "cabinet_door", 0.001)
    box((0.47, -0.212, 0.38), (0.49, -0.200, 0.45), POM, "cabinet_handle", 0.002)



H = {}   # handles of everything apply() changes


# guard: aluminium frame on the worktop, clear sides and top, solid back
X0, X1, Y0, Y1, Z1, S = -0.36, 0.22, -0.20, 0.30, 1.40, 0.03
HINGE = Vector((0.0, Y0 - 0.014, Z1 + 0.003))   # door hinge line, along X
DOOR_OPEN = 105 * DEG


def guard():
    Z0 = TOP
    for x in (X0, X1 - S):
        for y in (Y0, Y1 - S):
            profile((x, y, Z0), (x + S, y + S, Z1), S)
    for z in (Z0, Z1 - S):
        for y in (Y0, Y1 - S):
            profile((X0 + S, y, z), (X1 - S, y + S, z + S), S)
        for x in (X0, X1 - S):
            profile((x, Y0 + S, z), (x + S, Y1 - S, z + S), S)
    for x in (X0 + S / 2, X1 - S / 2):
        box((x - 0.002, Y0 + S, Z0 + S), (x + 0.002, Y1 - S, Z1 - S), GLASS, "side")
    box((X0 + S, Y0 + S, Z1 - S / 2 - 0.002), (X1 - S, Y1 - S, Z1 - S / 2 + 0.002),
        GLASS, "roof")
    box((X0 + S, Y1 - S / 2 - 0.0015, Z0 + S), (X1 - S, Y1 - S / 2 + 0.0015, Z1 - S),
        GREY, "back")

    # guard door, hinged at the top so it lifts up and out of the way.
    # DI_GuardClosed comes from the safety switch at the bottom right.
    door = H["door"] = group(HINGE)

    def dbox(lo, hi, m, name, bevel=0.0):
        return box(Vector(lo) - HINGE, Vector(hi) - HINGE, m, name, bevel, door)

    d0, d1 = Y0 - 0.024, Y0 - 0.004
    dx0, dx1, dz0, dz1 = X0 + 0.004, X1 - 0.004, Z0 + 0.006, Z1 - 0.004
    sd = 0.02
    for x in (dx0, dx1 - sd):
        profile(Vector((x, d0, dz0)) - HINGE, Vector((x + sd, d1, dz1)) - HINGE, sd, door)
    for z in (dz0, dz1 - sd):
        profile(Vector((dx0 + sd, d0, z)) - HINGE, Vector((dx1 - sd, d1, z + sd)) - HINGE,
                sd, door)
    dbox((dx0 + sd, Y0 - 0.016, dz0 + sd), (dx1 - sd, Y0 - 0.012, dz1 - sd), GLASS, "door")
    for x in (-0.25, 0.11):
        cyl((x, 0, 0), 0.006, 0.05, BLACK, "X", parent=door)                  # knuckle
        dbox((x - 0.025, d0 - 0.004, Z1 - 0.05), (x + 0.025, d0, Z1 - 0.004), BLACK, "hinge")
        box((x - 0.025, Y0, Z1), (x + 0.025, Y0 + 0.03, Z1 + 0.003), BLACK, "hinge")
    hx, hz = (dx0 + dx1) / 2, dz0 + 0.04
    for x in (hx - 0.08, hx + 0.08):
        cyl(Vector((x, d0 - 0.013, hz)) - HINGE, 0.006, 0.026, BLACK, "Y", parent=door)
    cyl(Vector((hx, d0 - 0.032, hz)) - HINGE, 0.008, 0.2, BLACK, "X", parent=door)  # handle
    box((X1, Y0, Z0 + 0.03), (X1 + 0.026, Y0 + 0.036, Z0 + 0.10), YELLOW, "door_switch", 0.002)
    box((X1, Y0, Z0 + 0.10), (X1 + 0.026, Y0 + 0.036, Z0 + 0.13), POM, "switch_head", 0.002)
    dbox((X1 - 0.012, Y0 - 0.010, Z0 + 0.108), (X1 + 0.018, Y0 - 0.0005, Z0 + 0.120),
         STEEL, "actuator", 0.001)


# fixture centre on the worktop, inside the guard
FX, FY = -0.07, 0.05
NEST = 0.925                    # nest top = PCB bottom in the fixture
PCB_TOP = NEST + 0.0016
PINS = (0.039, 0.047, 0.055)    # contact pads, x from the fixture centre
CLAMP_TRAVEL = 0.008
PIN_TRAVEL = 0.02


def led_module(name):
    """LED module LM-12 (example board): 5 LEDs, 3 contact pads. Origin at the
    middle of the board's underside. Each module has its own LED material
    (yellow phosphor when off, white when lit) and a light that stands in for
    the glow the small LED faces cannot cast on their own."""
    g = group((0, 0, 0))
    led = mat("led_" + name, "E3C35A", rough=0.4)
    p = next(n for n in led.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    p.inputs["Emission Color"].default_value = (*lin("FFF4E0"), 1)
    ld = bpy.data.lights.new("glow_" + name, "AREA")
    ld.shape, ld.size, ld.size_y, ld.energy = "RECTANGLE", 0.11, 0.012, 0.0
    ld.color = lin("FFF1DC")
    glow = link(bpy.data.objects.new("glow_" + name, ld), g)
    glow.location.z = 0.006
    glow.visible_camera = False
    box((-0.06, -0.0225, 0), (0.06, 0.0225, 0.0016), PCB, "pcb", parent=g)
    for i in range(5):
        x = -0.05 + i * 0.0175
        box((x - 0.0025, -0.0025, 0.0016), (x + 0.0025, 0.0025, 0.003), WHITE, "led", 0.0003, g)
        cyl((x, 0, 0.00305), 0.0021, 0.0002, led, parent=g)
        box((x + 0.005, 0.009, 0.0016), (x + 0.007, 0.0102, 0.0021), POM, "resistor", parent=g)
    for dx in PINS:
        box((dx - 0.0015, -0.0015, 0.0016), (dx + 0.0015, 0.0015, 0.0018), GOLD, "pad", parent=g)
    text("LM-12", (-0.03, -0.0155, 0.00165), 0.0055, WHITE, parent=g)
    return g, led, ld


def fixture():
    box((FX - 0.15, FY - 0.09, TOP), (FX + 0.15, FY + 0.09, TOP + 0.015), BLACK, "base", 0.001)
    box((FX - 0.08, FY - 0.04, TOP + 0.015), (FX + 0.08, FY + 0.04, NEST), ALU, "nest", 0.0008)
    box((FX + 0.06, FY - 0.015, NEST), (FX + 0.07, FY + 0.015, 0.935), BLACK, "stop", 0.0005)

    # pneumatic clamp (DQ_ClampClose), pushes the board against the stop.
    # The jaw group is built closed and moved back by CLAMP_TRAVEL to open.
    cx0, cx1, cz = FX - 0.135, FX - 0.085, 0.935
    box((cx0, FY - 0.016, TOP + 0.015), (cx1, FY + 0.016, 0.919), BLACK, "clamp_bracket")
    box((cx0, FY - 0.016, 0.919), (cx1, FY + 0.016, 0.951), ALU, "clamp_cylinder", 0.002)
    jaw = H["jaw"] = group((0, 0, 0))
    cyl((FX - 0.0785, FY, cz), 0.004, 0.014, CHROME, "X", parent=jaw)          # rod
    box((FX - 0.072, FY - 0.015, 0.926), (FX - 0.06, FY + 0.015, 0.944), BLACK, "jaw", 0.0008,
        jaw)
    for x in (cx0 + 0.012, cx1 - 0.012):   # DI_ClampOpen / DI_ClampClosed
        box((x - 0.006, FY + 0.006, 0.951), (x + 0.006, FY + 0.011, 0.955), BLUE, "reed")
    cyl((cx0 + 0.008, FY - 0.006, 0.955), 0.004, 0.008, BLACK)              # air port

    # contact unit (DQ_PinsDown) on a post at the back, so the front stays
    # free for loading. The pin group is built down and lifted by PIN_TRAVEL.
    px = FX + 0.047
    box((px - 0.008, FY + 0.062, 0.915), (px + 0.008, FY + 0.078, 0.995), BLACK, "contact_post")
    box((px - 0.015, FY - 0.025, 0.995), (px + 0.015, FY + 0.078, 1.007), BLACK, "contact_arm",
        0.001)
    cyl((px, FY, 1.027), 0.016, 0.04, ALU)
    cyl((px, FY, 1.051), 0.004, 0.008, BLACK)                                # air port
    pins = H["pins"] = group((0, 0, 0))
    blk = PCB_TOP + 0.0114              # pin block bottom, pins down
    cyl((px, FY, (blk + 0.012 + 1.007) / 2), 0.004, 1.007 - blk - 0.012, CHROME, parent=pins)
    box((px - 0.012, FY - 0.008, blk), (px + 0.012, FY + 0.008, blk + 0.012), POM, "pin_block",
        0.0008, pins)
    for dx in PINS:
        cyl((FX + dx, FY, blk - 0.0025), 0.0011, 0.005, GOLD, parent=pins)
        tip = blk - 0.005 - PCB_TOP - 0.0002
        cyl((FX + dx, FY, PCB_TOP + 0.0002 + tip / 2), 0.0004, tip, GOLD, r2=0.0008, parent=pins)

    # light sensor (AI_Light, 4-20 mA) on its post, above the LEDs
    lx, ly = FX - 0.015, FY + 0.075
    box((lx - 0.0075, ly - 0.0075, 0.915), (lx + 0.0075, ly + 0.0075, 1.06), BLACK, "lux_post")
    box((lx - 0.0075, FY - 0.012, 1.045), (lx + 0.0075, ly + 0.0075, 1.06), BLACK, "lux_arm")
    cyl((lx, FY, 1.025), 0.012, 0.04, STEEL)
    cyl((lx, FY, 1.0025), 0.009, 0.005, WHITE)
    cyl((lx, ly + 0.0135, 1.035), 0.006, 0.012, STEEL, "Y")                 # M12 plug
    tube([(lx, ly + 0.019, 1.035), (lx, ly + 0.06, 1.035), (lx, 0.24, 0.99),
          (lx, 0.27, 0.95), (lx, 0.282, 0.93)], 0.0028, CABLE, "lux_cable")

    # valve terminal on the back wall: clamp valve and pins valve,
    # single-acting with spring return, one air line each
    vy = Y1 - S / 2 - 0.0015
    box((0.04, vy - 0.03, 0.955), (0.17, vy, 0.99), ALU, "manifold", 0.001)
    for vx in (0.075, 0.125):
        box((vx - 0.012, vy - 0.06, 0.99), (vx + 0.012, vy - 0.005, 1.012), POM, "valve", 0.001)
        box((vx - 0.011, vy - 0.03, 1.012), (vx + 0.011, vy - 0.006, 1.03), BLACK, "coil", 0.001)
        cyl((vx, vy - 0.064, 1.001), 0.004, 0.008, BLACK, "Y")
    tube([(0.075, vy - 0.068, 1.001), (0.075, 0.18, 1.0), (-0.10, 0.16, 0.99),
          (cx0 + 0.008, FY + 0.05, 0.99), (cx0 + 0.008, FY - 0.006, 0.975),
          (cx0 + 0.008, FY - 0.006, 0.959)], 0.002, BLUE_T, "air_clamp")
    tube([(0.125, vy - 0.068, 1.001), (0.125, 0.17, 1.05), (0.05, 0.12, 1.09),
          (px, FY + 0.02, 1.09), (px, FY, 1.07), (px, FY, 1.055)], 0.002, BLUE_T, "air_pins")


# operator tray in front of the guard, one place per module
TRAY_Z = TOP + 0.006
PLACES = {"tray_a": Vector((-0.18, -0.305, TRAY_Z)), "tray_b": Vector((-0.04, -0.305, TRAY_Z)),
          "fixture": Vector((FX, FY, NEST)), "box": Vector((-0.49, -0.22, 1.0))}


def tray():
    x0, x1, y0, y1 = -0.26, 0.04, -0.355, -0.255
    box((x0, y0, TOP), (x1, y1, TRAY_Z), TRAY, "tray", 0.001)
    for lo, hi in (((x0, y0), (x1, y0 + 0.006)), ((x0, y1 - 0.006), (x1, y1)),
                   ((x0, y0), (x0 + 0.006, y1)), ((x1 - 0.006, y0), (x1, y1)),
                   ((-0.113, y0), (-0.107, y1))):
        box((*lo, TRAY_Z), (*hi, TOP + 0.016), TRAY, "tray_rim", 0.001)


def route(a, b):
    """Waypoints of an operator move. Into the fixture the board comes from the
    front, under the raised pins and the light sensor, then drops 7 mm."""
    fix, near, front = PLACES["fixture"], Vector((FX, FY, 0.932)), Vector((FX, FY - 0.12, 0.932))
    if b == "box":
        slot = PLACES["box"]
        return [fix, near, front, Vector((FX, -0.30, 1.05)),
                Vector((slot.x, slot.y, 1.22)), Vector((slot.x, slot.y, 1.13)), slot]
    pts = [PLACES[a], PLACES[a] + Vector((0, 0, 0.144)), front, near, fix]
    return pts if b == "fixture" else pts[::-1]


def along(pts, s):
    lengths = [(q - p).length for p, q in zip(pts, pts[1:])]
    d = s * sum(lengths)
    for p, q, n in zip(pts, pts[1:], lengths):
        if d <= n:
            return p.lerp(q, d / n if n else 0)
        d -= n
    return pts[-1]


def signal_tower():
    """Green, yellow, red and a horn."""
    x, y = X1 - 0.04, Y1 - 0.04
    box((X1 - 0.08, Y1 - 0.08, Z1), (X1, Y1, Z1 + 0.004), BLACK, "tower_plate")
    cyl((x, y, Z1 + 0.014), 0.025, 0.02, POM)
    cyl((x, y, Z1 + 0.062), 0.01, 0.076, ALU)
    z = Z1 + 0.1
    for col in ("green", "yellow", "red"):
        cyl((x, y, z + 0.002), 0.031, 0.004, GREY)
        cyl((x, y, z + 0.0245), 0.03, 0.041, LAMPS[col][0])
        z += 0.045
    cyl((x, y, z + 0.002), 0.031, 0.004, GREY)
    cyl((x, y, z + 0.019), 0.03, 0.03, POM)                                  # horn
    cyl((x, y, z + 0.036), 0.024, 0.004, POM)


def reject_box():
    """NOK parts go in through the slot under the flap. The flap opens only
    while DQ_RejectUnlock is on. The light barrier (DI_RejectSlot) has a head
    at each end of the slot; its orange LED shows a part in the beam."""
    x0, x1, y0, y1, h = -0.575, -0.405, -0.32, -0.09, 1.13
    box((x0, y0, TOP), (x1, y1, h), RED, "reject_box", 0.003)
    flap = H["flap"] = group((0, -0.165, h + 0.003))
    box((x0 + 0.015, -0.11, -0.005), (x1 - 0.015, 0, 0), STEEL, "flap", 0.001, flap)
    cyl(((x0 + x1) / 2, 0, 0), 0.003, x1 - x0 - 0.03, STEEL, "X", parent=flap)
    for x in (x0 + 0.001, x1 - 0.014):
        box((x, -0.235, h), (x + 0.013, -0.205, h + 0.022), POM, "light_barrier", 0.001)
        box((x + 0.004, -0.224, h + 0.022), (x + 0.009, -0.216, h + 0.024), SLOT_LED, "slot_led")
    box((-0.505, -0.31, h), (-0.475, -0.276, h + 0.016), POM, "flap_lock", 0.001)
    label("REJECT", ((x0 + x1) / 2, y0 - 0.0001, 1.06), 0.13, 0.034, 0.022, FRONT)


def console():
    """Operator buttons on a sloped box, front right of the worktop."""
    xa, xb, yf, yb, hf, hb = 0.26, 0.58, -0.36, -0.18, 0.05, 0.11
    prism([(yf, TOP), (yb, TOP), (yb, TOP + hb), (yf, TOP + hf)], xb - xa, RAL7035,
          Matrix.Translation((xa, 0, 0)) @ Matrix(((0, 0, 1, 0), (1, 0, 0, 0),
                                                    (0, 1, 0, 0), (0, 0, 0, 1))), "console")
    a = math.atan2(hb - hf, yb - yf)
    g = group((0, yf, TOP + hf), (a, 0, 0))   # local XY = sloped face
    by, ly = 0.12, 0.045
    items = [(0.295, "START", START_CAP), (0.355, "STOP", POM), (0.415, "RESET", BLUE)]
    for x, name, cap in items:
        cyl((x, by, 0.002), 0.014, 0.004, POM, parent=g)
        cyl((x, by, 0.008), 0.0115, 0.008, cap, parent=g)
    # key switch Auto / Manual, on Auto (DI_ModeAuto = 1)
    kx = 0.475
    cyl((kx, by, 0.002), 0.014, 0.004, CHROME, parent=g)
    cyl((kx, by, 0.007), 0.011, 0.006, POM, parent=g)
    k = group((kx, by, 0.010), (0, 0, -40 * DEG), g)
    box((-0.001, -0.003, 0), (0.001, 0.003, 0.004), CHROME, "key", parent=k)
    box((-0.0015, -0.008, 0.004), (0.0015, 0.008, 0.018), POM, "key_head", 0.001, parent=k)
    # E-stop: red mushroom on a yellow plate
    ex = 0.535
    cyl((ex, by, 0.001), 0.028, 0.002, YELLOW, parent=g)
    cyl((ex, by, 0.007), 0.012, 0.01, POM, parent=g)
    dome((ex, by, 0.014), 0.019, 0.55, RED, parent=g)
    for x, body in ((0.295, "START"), (0.355, "STOP"), (0.415, "RESET"),
                    (0.475, "AUTO/MAN"), (0.535, "E-STOP")):
        label(body, (x, ly, 0), 0.056, 0.02, 0.0092 if len(body) > 6 else 0.0118, (0, 0, 0), g)
    label("LICHTTEST S7", ((xa + xb) / 2, yf - 0.0001, TOP + 0.026), 0.21, 0.032, 0.019, FRONT)


STEP_NAMES = {0: "Home", 10: "Ready", 20: "Clamp", 30: "Pins down", 40: "Power on",
              50: "Measure", 60: "Power off", 70: "Pins up", 80: "Unclamp", 90: "Store",
              100: "OK remove part", 110: "NOK reject part", 200: "Manual", 900: "Fault"}
REASONS = ("OK", "SHORT", "U_LOW", "U_HIGH", "I_LOW", "I_HIGH", "LUX_LOW")
# live value rows on the HMI: scale ends and the OK band of recipe LM-12 (spec 2)
BARS = (("U", "{:.2f} V", 10.8, 13.2, 11.40, 12.60),
        ("I", "{:.3f} A", 0.25, 0.45, 0.30, 0.40),
        ("E", "{:.0f} lx", 600, 1400, 800, 1400))
BAR_U0, BAR_U1 = 0.005, 0.122


def hmi():
    """12-inch panel (1280 x 800) on a post with the overview screen of
    docs/05-hmi.md. Colours from HMI-Style.md: grey, no green, words for states."""
    box((0.40, 0.31, TOP), (0.44, 0.35, 1.30), ALU, "hmi_post")
    g = group((0.42, 0.262, 1.32), (-12 * DEG, 0, 0))
    box((-0.155, -0.025, -0.105), (0.155, 0.02, 0.105), mat("hmi_housing", "2B2D30", rough=0.45),
        "hmi_housing", 0.004, parent=g)
    box((-0.05, 0.02, -0.05), (0.05, 0.06, 0.05), BLACK, "vesa_mount", parent=g)

    sy = -0.0252
    def rect(u0, v0, u1, v1, col, lift=0.0):
        return box((u0, sy - 0.0002 - lift, v0), (u1, sy - lift, v1), screen_mat(col), "px",
                   parent=g)

    def say(body, u, v, size, col="1E1E1E", align="LEFT"):
        return text(body, (u, sy - 0.0006, v), size, screen_mat(col), align, (90 * DEG, 0, 0), g)

    W2, H2 = 0.131, 0.082
    rect(-W2, -H2, W2, H2, "DCDCDC")
    rect(-W2, 0.064, W2, H2, "505050", 0.0002)
    say("Lichttest S7", -0.125, 0.0725, 0.0095, "F2F2F2")
    say("AUTO", 0.0, 0.0725, 0.0095, "F2F2F2", "CENTER")
    H["hmi_serial"] = say("LM-12", 0.125, 0.0725, 0.0085, "F2F2F2", "RIGHT")
    rect(-W2, 0.050, W2, 0.064, "C4C4C4", 0.0002)
    say("No alarm", -0.125, 0.0567, 0.0085)
    H["hmi_step"] = say("", -0.125, 0.034, 0.015)

    H["hmi_values"], H["hmi_markers"] = [], []
    for n, (name, fmt, lo, hi, ok0, ok1) in enumerate(BARS):
        v = 0.010 - n * 0.023
        say(name, -0.125, v, 0.013)
        H["hmi_values"].append(say("", -0.012, v, 0.013, align="RIGHT"))
        def u(q):
            return BAR_U0 + (q - lo) / (hi - lo) * (BAR_U1 - BAR_U0)
        rect(BAR_U0, v - 0.0035, BAR_U1, v + 0.0035, "B4B4B4", 0.0002)
        rect(u(ok0), v - 0.0035, u(ok1), v + 0.0035, "E9E9E9", 0.0003)
        for q in (ok0, ok1):
            if q < hi:
                rect(u(q) - 0.0006, v - 0.006, u(q) + 0.0006, v + 0.006, "1E1E1E", 0.0004)
        H["hmi_markers"].append(rect(-0.0012, v - 0.0065, 0.0012, v + 0.0065, "1E1E1E", 0.0005))

    rect(-W2 + 0.004, -0.0505, W2 - 0.004, -0.0495, "8C8C8C", 0.0002)
    H["hmi_last"] = say("", -0.125, -0.064, 0.0095)
    H["hmi_verdict_box"] = rect(0.07, -0.074, 0.122, -0.054, "B4B4B4", 0.0002)
    H["hmi_verdict"] = say("", 0.096, -0.064, 0.011, align="CENTER")


def build():
    clear_scene()
    floor()
    bench()
    guard()
    fixture()
    tray()
    for p in ("p1", "p2"):
        H[p] = led_module(p)
    signal_tower()
    reject_box()
    console()
    hmi()
    lights_and_world()
    return H


def load_trace():
    with open(TRACE) as f:
        d = json.load(f)
    d["rows"] = [dict(zip(d["fields"], r)) for r in d["rows"]]
    return d


def verdict_text(last):
    if not last:
        return "-", "B4B4B4", "1E1E1E", "Last  -"
    serial, ok, reason = last
    if ok:
        return "OK", "B4B4B4", "1E1E1E", f"Last  {serial}  LM-12"
    return "NOK", "B0231B", "F2F2F2", f"Last  {serial}  LM-12  {REASONS[reason]}"


def apply(r):
    """Sets the scene to one row of the trace."""
    H["door"].rotation_euler.x = -DOOR_OPEN * r["door"]
    H["flap"].rotation_euler.x = -100 * DEG * r["flap"]
    H["jaw"].location.x = -CLAMP_TRAVEL * (1 - r["clamp"])
    H["pins"].location.z = PIN_TRAVEL * (1 - r["pins"])
    for col in ("green", "yellow", "red"):
        m, on, off, s = LAMPS[col]
        set_emit(m, s if r[col] else 0.0, on if r[col] else off)
    set_emit(START_CAP, 1.5 if r["startLamp"] else 0.0)
    set_emit(SLOT_LED, 8.0 if r["slot"] else 0.0, "FF8A00" if r["slot"] else "5A3A1A")
    for p in ("p1", "p2"):
        a, b, s = r[p]
        g, led, glow = H[p]
        g.location = PLACES[a] if a == b else along(route(a, b), s)
        k = r["lux"] / 1000.0 if r["power"] and a == b == "fixture" else 0.0
        set_emit(led, 40.0 * k)
        glow.energy = 1.0 * k

    H["hmi_serial"].data.body = ("LM-12  " + r["serial"]).strip()
    H["hmi_step"].data.body = f"Step {r['step']}  {STEP_NAMES[r['step']]}"
    for (name, fmt, lo, hi, ok0, ok1), t, mk, x in zip(BARS, H["hmi_values"], H["hmi_markers"],
                                                         (r["u"], r["i"], r["lux"])):
        t.data.body = fmt.format(x)
        mk.hide_render = not r["power"]          # no marker without a live value
        mk.location.x = BAR_U0 + (min(max(x, lo), hi) - lo) / (hi - lo) * (BAR_U1 - BAR_U0)
        mk.data.materials[0] = screen_mat("1E1E1E" if ok0 <= x <= ok1 else "D02020")
    word, box_col, ink, last = verdict_text(r["last"])
    H["hmi_verdict"].data.body = word
    H["hmi_verdict"].data.materials[0] = screen_mat(ink)
    H["hmi_verdict_box"].data.materials[0] = screen_mat(box_col)
    H["hmi_last"].data.body = last


def lights_and_world():
    sc = bpy.context.scene
    w = bpy.data.worlds.new("world")
    sc.world = w
    nt = w.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(HDRI)
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Rotation"].default_value = (0, 0, 120 * DEG)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"])
    nt.links.new(mp.outputs[0], env.inputs["Vector"])
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.3
    nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    plain = nt.nodes.new("ShaderNodeBackground")
    plain.inputs["Color"].default_value = (*lin("A4A8AD"), 1)
    lp = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(lp.outputs["Is Camera Ray"], mix.inputs[0])
    nt.links.new(bg.outputs[0], mix.inputs[1])
    nt.links.new(plain.outputs[0], mix.inputs[2])
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(mix.outputs[0], out.inputs["Surface"])

    target = Vector((0.0, 0.0, 1.0))
    for name, loc, size, power in (("key", (-1.6, -2.2, 3.0), 2.0, 380),
                                   ("fill", (2.6, -1.4, 1.8), 1.6, 90),
                                   ("rim", (0.6, 1.8, 3.0), 1.6, 220)):
        li = bpy.data.lights.new(name, "AREA")
        li.size = size
        li.energy = power
        ob = bpy.data.objects.new(name, li)
        ob.location = loc
        ob.rotation_euler = (target - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        link(ob, None)


def camera(name, loc, target, lens, fstop=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_width = 36
    ob = bpy.data.objects.new(name, cd)
    ob.location = loc
    ob.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    if fstop:
        cd.dof.use_dof = True
        cd.dof.focus_distance = (Vector(target) - Vector(loc)).length
        cd.dof.aperture_fstop = fstop
    return link(ob, None)


def setup_render(samples):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = samples
    sc.cycles.use_denoising = True
    sc.cycles.denoising_use_gpu = True
    sc.cycles.seed = 1
    sc.render.resolution_x, sc.render.resolution_y = 1600, 900
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.view_settings.view_transform = "Khronos PBR Neutral"
    sc.cycles.device = "CPU"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            prefs.compute_device_type = kind
        except TypeError:
            continue
        prefs.get_devices()
        gpus = [d for d in prefs.devices if d.type == kind]
        if gpus:
            for d in prefs.devices:
                d.use = d in gpus
            sc.cycles.device = "GPU"
            break
    print("Cycles device:", sc.cycles.device, prefs.compute_device_type)


def render(cam, filename):
    sc = bpy.context.scene
    sc.camera = cam
    sc.render.filepath = os.path.join(DOCS, filename)
    t = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"{filename}: {time.time() - t:.1f} s")



def main():
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--samples", type=int, default=128)
    ap.add_argument("--only", choices=["station", "detail"])
    args = ap.parse_args(argv)

    build()
    apply(next(r for r in load_trace()["rows"] if r["step"] == 50))
    setup_render(args.samples)
    if args.only in (None, "station"):
        render(camera("cam_station", (1.45, -2.5, 2.2), (0.02, 0.02, 1.15), 50), "station.png")
    if args.only in (None, "detail"):
        render(camera("cam_detail", (FX - 0.02, -0.185, 1.075), (FX + 0.0, FY, 0.972), 22, 11),
               "station-detail.png")


if __name__ == "__main__":
    main()
