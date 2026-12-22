"""Exports the Blender station of docs/render/station.py as an FBX for the
Unity twin: Assets/Station/Lichttest.fbx.

    blender -b --factory-startup -P unity/station_fbx.py

The geometry is the one of the stills and the demo video. Parts that move or
change in the twin get fixed names, so Station.cs can find them:
Door, Jaw, Pins, Flap, Module (the part under test), SpareModule, the HMI
anchors Hmi* and the operator routes RouteBox* and RouteTray*. Lamps, LEDs
and the slot LED keep their Blender material names (lamp_green, led_p1, ...),
which Station.cs reads too. Moving parts are exported in their rest pose:
door closed, clamp closed, pins down. Lights and cameras are not exported.
"""
import json
import os
import sys

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "docs", "render"))
import station as S  # noqa: E402

OUT = os.path.join(HERE, "Assets", "Station", "Lichttest.fbx")
# Colours station.apply() sets on the slot LED, on and off.
SLOT_ON, SLOT_OFF = "FF8A00", "5A3A1A"


def finish(m):
    """Surface values of one Blender material, linear RGB, for BuildTwin.cs."""
    nodes = m.node_tree.nodes
    p = next((n for n in nodes if n.type == "BSDF_PRINCIPLED"), None)
    if p is None:   # screen_*: emission only
        e = next(n for n in nodes if n.type == "EMISSION")
        return {"name": m.name, "unlit": list(e.inputs["Color"].default_value)[:3]}
    get = lambda k: p.inputs[k].default_value
    return {"name": m.name, "color": list(get("Base Color"))[:3], "metal": get("Metallic"),
            "rough": get("Roughness"), "coat": get("Coat Weight"),
            "glass": get("Transmission Weight"), "emit": list(get("Emission Color"))[:3]}


def empty(name, loc, rot=(0, 0, 0), parent=None):
    e = S.group(loc, rot, parent)
    e.name = name
    return e


def anchor(name, text_ob):
    """Replace a text the twin fills in at run time by an empty at its place."""
    e = empty(name, text_ob.location.copy(), text_ob.rotation_euler.copy(), text_ob.parent)
    bpy.data.objects.remove(text_ob, do_unlink=True)
    return e


def main():
    H = S.build()
    for key, name in (("door", "Door"), ("jaw", "Jaw"), ("pins", "Pins"), ("flap", "Flap")):
        H[key].name = name
    module, spare = H["p1"][0], H["p2"][0]
    module.name, spare.name = "Module", "SpareModule"
    module.location = S.PLACES["fixture"]
    spare.location = S.PLACES["tray_a"]

    anchor("HmiSerial", H["hmi_serial"])
    anchor("HmiStep", H["hmi_step"])
    for i, t in enumerate(H["hmi_values"]):
        anchor("HmiValue%d" % i, t)
    for i, m in enumerate(H["hmi_markers"]):
        m.name = "HmiMarker%d" % i
    H["hmi_verdict_box"].name = "HmiVerdictBox"
    anchor("HmiVerdict", H["hmi_verdict"])
    anchor("HmiLast", H["hmi_last"])
    anchor("HmiAlarm", next(o for o in bpy.data.objects
                            if o.type == "FONT" and o.data.body == "No alarm"))

    for i, p in enumerate(S.route("fixture", "box")):
        empty("RouteBox%d" % i, p)
    for i, p in enumerate(S.route("fixture", "tray_b")):
        empty("RouteTray%d" % i, p)

    for ob in list(bpy.data.objects):
        if ob.type in ("LIGHT", "CAMERA"):
            bpy.data.objects.remove(ob, do_unlink=True)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    used = {s.material for o in bpy.data.objects for s in o.material_slots if s.material}
    lamps = {"lamp_" + k: {"on": list(S.lin(on)), "off": list(S.lin(off)), "emit": e}
             for k, (_, on, off, e) in S.LAMPS.items()}
    lamps["slot_led"] = {"on": list(S.lin(SLOT_ON)), "off": list(S.lin(SLOT_OFF)), "emit": 8.0}
    with open(OUT.replace(".fbx", ".materials.json"), "w") as f:
        json.dump({"materials": sorted((finish(m) for m in used), key=lambda d: d["name"]),
                   "lamps": [dict(name=k, **v) for k, v in sorted(lamps.items())],
                   "rig": {"doorOpenDeg": S.DOOR_OPEN / S.DEG, "flapOpenDeg": 100.0,
                           "clampTravel": S.CLAMP_TRAVEL, "pinTravel": S.PIN_TRAVEL,
                           "barU0": S.BAR_U0, "barU1": S.BAR_U1},
                   "bars": [dict(zip(("name", "fmt", "lo", "hi", "ok0", "ok1"), b))
                            for b in S.BARS],
                   "steps": [{"step": k, "name": v} for k, v in S.STEP_NAMES.items()]},
                  f, indent=1)
    bpy.ops.export_scene.fbx(
        filepath=OUT, object_types={"EMPTY", "MESH", "OTHER"},
        apply_unit_scale=True, apply_scale_options="FBX_SCALE_ALL",
        axis_forward="-Z", axis_up="Y", bake_space_transform=True,
        use_custom_props=False, mesh_smooth_type="FACE", add_leaf_bones=False,
        path_mode="STRIP", embed_textures=False)
    print("Exported", OUT)


main()
