import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

base = Path(__file__).parent
inner_glass_offset = 0.003
stage = sys.argv[sys.argv.index("--") + 1]
out = base / stage
out.mkdir(exist_ok=True)
data = np.load(base / "mapped.npz")
spec = json.loads((base / "rig.json").read_text())
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.system = "METRIC"
sc.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
for dt in ("OPTIX", "ONEAPI"):
    try:
        prefs.compute_device_type = dt
    except TypeError:
        continue
    prefs.get_devices()
    if any(d.type == dt for d in prefs.devices):
        break
else:
    dt = None
if dt:
    for d in prefs.devices:
        d.use = d.type == dt
    sc.cycles.device = "GPU"
sc.cycles.samples = 32
sc.cycles.use_denoising = True
sc.cycles.max_bounces = 4
sc.view_settings.view_transform = "Standard"
sc.view_settings.look = "None"
W = Matrix(((0, -1, 0), (1, 0, 0), (0, 0, 1)))


def point(p):
    return W @ Vector(p) - Vector((0, 7.6, 0))


def obj(name, mesh=None, parent=None, mat=None):
    o = bpy.data.objects.new(name, mesh)
    sc.collection.objects.link(o)
    if parent:
        o.parent = parent
        o.matrix_parent_inverse = parent.matrix_world.inverted()
    if mat:
        mesh.materials.append(mat)
    if not mesh:
        o.empty_display_size = 0.085
    return o


colors = {
    "Skin": (0.39, 0.41, 0.44),
    "Frame": (0.22, 0.24, 0.27),
    "Well": (0.092, 0.11, 0.13),
    "Glass": (0.032, 0.058, 0.086),
    "Seal": (0.072, 0.082, 0.095),
    "Strut": (0.44, 0.45, 0.46),
    "Chrome": (0.65, 0.67, 0.70),
    "Alloy": (0.22, 0.23, 0.24),
    "Rubber": (0.021, 0.024, 0.029),
    "Exhaust": (0.09, 0.105, 0.12),
    "Ferrule": (0.041, 0.035, 0.03),
    "Structure": (0.11, 0.125, 0.13),
    "Scorch": (0.019, 0.017, 0.016),
    "Strip": (0.46, 0.61, 0.40),
}
materials = {}
for k, c in colors.items():
    m = bpy.data.materials.new("Varun_" + k)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*c, 1)
    b.inputs["Roughness"].default_value = 0.25 if k == "Glass" else 0.23 if k == "Chrome" else 0.53
    b.inputs["Metallic"].default_value = 0.77 if k in ["Chrome", "Alloy", "Exhaust"] else 0.055
    if k == "Ferrule":
        b.inputs["Roughness"].default_value = 0.84
        b.inputs["Metallic"].default_value = 0.49
    m.diffuse_color = (*c, 1)
    materials[k] = m
if stage == "paint":
    scorched = materials["Scorch"].node_tree
    tile = scorched.nodes.new("ShaderNodeTexImage")
    tile.image = bpy.data.images.load(str(base.parent / "unity" / "Airframe" / "varun_scorch.png"))
    tile.image.pack()
    tile.image.filepath = "//varun_scorch.png"
    tile.location = (-420, 50)
    scorched.links.new(tile.outputs["Color"], scorched.nodes["Principled BSDF"].inputs["Base Color"])
    path = base.parent / "unity" / "Airframe" / "liveries" / "varun_livery_sea_mist.png"
    nodes = materials["Skin"].node_tree
    colour = nodes.nodes.new("ShaderNodeTexImage")
    colour.image = bpy.data.images.load(str(path))
    colour.image.pack()
    colour.image.filepath = "//" + path.name
    colour.location = (-420, 50)
    nodes.links.new(colour.outputs["Color"], nodes.nodes["Principled BSDF"].inputs["Base Color"])
    relief = nodes.nodes.new("ShaderNodeTexImage")
    relief.image = bpy.data.images.load(str(path.parent.parent / "varun_skin_n.png"))
    relief.image.colorspace_settings.name = "Non-Color"
    relief.image.pack()
    relief.image.filepath = "//varun_skin_n.png"
    relief.location = (-700, -300)
    normal = nodes.nodes.new("ShaderNodeNormalMap")
    normal.location = (-370, -300)
    nodes.links.new(relief.outputs["Color"], normal.inputs["Color"])
    nodes.links.new(normal.outputs["Normal"], nodes.nodes["Principled BSDF"].inputs["Normal"])
elif stage.startswith("lines"):
    mat = materials["Skin"]
    ns = mat.node_tree.nodes
    links = mat.node_tree.links
    tex = ns.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(base / "Varun-panels.png"))
    tex.image.colorspace_settings.name = "Non-Color"
    tex.image.pack()
    tex.image.filepath = "//Varun-panels.png"
    tint = ns.new("ShaderNodeMixRGB")
    tint.blend_type = "MULTIPLY"
    tint.inputs[0].default_value = 1
    tint.inputs[1].default_value = (*colors["Skin"], 1)
    tex.location = (-720, 50)
    tint.location = (-420, 50)
    links.new(tex.outputs["Color"], tint.inputs[2])
    links.new(tint.outputs[0], ns.get("Principled BSDF").inputs["Base Color"])

joint = materials["OutletJoint"] = materials["Scorch"].copy()
joint.name = "Varun_OutletJoint"
joint.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = 0.58
joint.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.92


def update():
    bpy.context.view_layer.update()


root = obj("HF-30 Varun")
owners = {}
for title in sorted({p["owner"] for p in spec["parts"].values()}):
    owner = obj("Part_" + title, parent=root)
    if title == "Tail":
        owner.location = point((13.063106, 0, 0.17267145))
    elif title == "Fuselage":
        owner.location = point((9.17, 0, -0.4390952))
    elif title == "Nose":
        owner.location = point((0.70334303, 0, -0.20045103))
    elif title.startswith("Engine_"):
        owner.location = point((12.995, 0.70835763 if title == "Engine_R" else -0.70835763, 0.02288961))
    else:
        allp = np.concatenate(
            [
                data[k + "|v"]
                for k, p in spec["parts"].items()
                if p["owner"] == title and not k.endswith("_inside") and not k.startswith(("Pylon_", "Centreline_", "Petal_", "Structure_", "Liner_", "Strip_", "Gun_", "Pod_"))
            ]
        )
        owner.location = point(0.5 * (allp.max(0) + allp.min(0)))
    owners[title] = owner
update()
hinges = {}
for k, j in spec["rigs"].items():
    parent = owners.get(j["parent"]) or hinges[j["parent"]]
    mount = obj("Mount_" + k, parent=parent)
    mount.location = point(j["pivot"])
    mount.rotation_euler = (W @ Vector(j["axis"])).to_track_quat("X", "Z").to_euler()
    update()
    h = obj("Axis_" + k)
    h.parent = mount
    h["travel_deg"] = j["angle"]
    h["type"] = j["kind"]
    if "stroke_m" in j:
        h["stroke_m"] = j["stroke_m"]
    hinges[k] = h
    update()
for k, (parent, p) in spec["sockets"].items():
    a = obj("Socket_" + k, parent=owners[parent])
    a.location = point(p)
    if k in spec.get("emitters", {}):
        a.empty_display_type = "SINGLE_ARROW"
        a.rotation_euler = (W @ Vector(spec["emitters"][k]["direction"])).to_track_quat("Z", "Y").to_euler()
update()
options = {}
for option in sorted({p["option"] for p in spec["parts"].values() if "option" in p}):
    station = owners["Fuselage"] if option == "FuelTank" else sc.objects["Socket_Station_Intake_R"]
    options[option] = obj("Loadout_" + option, parent=station)
    options[option].location = station.location
    update()
    for name, emitter in spec["emitters"].items():
        if emitter.get("option") == option:
            socket = sc.objects["Socket_" + name]
            socket.parent = options[option]
            socket.matrix_parent_inverse = options[option].matrix_world.inverted()
for k, p in spec["parts"].items():
    v, f = data[k + "|v"], data[k + "|f"]
    m = bpy.data.meshes.new(k)
    verts = np.stack([-v[:, 1], v[:, 0] - 7.6, v[:, 2]], 1)
    parent = hinges.get(p["hinge"], owners[p["owner"]])
    if "option" in p:
        parent = options[p["option"]]
    if k.startswith(("Pylon_", "Centreline_")):
        parent = bpy.data.objects["Socket_" + k.removesuffix("_visible")]
    m.from_pydata(verts.tolist(), [], f.tolist())
    m.update()
    m.polygons.foreach_set("use_smooth", np.ones(len(f), bool))
    if k + "|n" in data:
        n = data[k + "|n"]
        m.normals_split_custom_set_from_vertices(np.stack([-n[:, 1], n[:, 0], n[:, 2]], 1))
    else:
        m.set_sharp_from_angle(angle=0.70 if k.startswith("WingInner_") else 0.57)
    o = obj(k, m, parent, materials[p["material"]])
    if k + "|n" in data and p["material"] == "Skin":
        o.cycles.shadow_terminator_geometry_offset = 0.75
        o.cycles.shadow_terminator_offset = 0.12
    o["damage_owner"] = p["owner"]
    if k + "|uv" in data:
        uv = m.uv_layers.new(name="SkinUV")
        uv.data.foreach_set("uv", data[k + "|uv"].astype("f").ravel())
    if p["material"] == "Glass" and inner_glass_offset:
        inner = m.copy()
        for vertex, normal in zip(inner.vertices, n):
            vertex.co -= inner_glass_offset * (W @ Vector(normal)).normalized()
        inner.flip_normals()
        inner.normals_split_custom_set_from_vertices(np.stack([n[:, 1], -n[:, 0], -n[:, 2]], 1))
        inside = obj(k + "_inside", inner, parent)
        inside["damage_owner"] = p["owner"]
helpers = np.load(base / "proxies.npz")
for prefix in ("Hull", "LOD1"):
    collection = bpy.data.collections.new(prefix)
    sc.collection.children.link(collection)
    meshes = {prefix + "_" + owner: owner for owner in owners}
    if prefix == "LOD1":
        meshes["LOD1_Release"] = "Fuselage_F"
    for k, owner in meshes.items():
        parent = owners[owner]
        v, f = helpers[k + "|v"], helpers[k + "|f"]
        m = bpy.data.meshes.new(k)
        m.from_pydata(np.stack([-v[:, 1], v[:, 0] - 7.6, v[:, 2]], 1).tolist(), [], f.tolist())
        m.update()
        o = obj(k, m, hinges[owner] if owner.startswith("Canard_") else parent)
        o["damage_owner"] = owner
        if prefix == "Hull":
            o.display_type = "WIRE"
            assert len(v) <= 255
        else:
            uv = data[k + "|uv"]
            layer = m.uv_layers.new(name="SkinUV")
            layer.data.foreach_set("uv", uv.ravel())
            m.materials.append(materials["Skin"])
            m.materials.append(materials["Seal" if owner in ("Canopy", "Fuselage_F") else "Frame"])
            m.polygons.foreach_set("material_index", (~uv.any(axis=(1, 2))).astype("i"))
            m.polygons.foreach_set("use_smooth", np.ones(len(f), bool))
            m.set_sharp_from_angle(angle=0.60)
        collection.objects.link(o)
        sc.collection.objects.unlink(o)
        o.hide_render = True
        o.hide_set(True)
update()
rest = {k: h.matrix_basis.copy() for k, h in hinges.items()}


def pose(gear=0, door=0, hook=0, canopy=0, control=0, cover=0, canard=0, petal=0, airbrake=0):
    for k, j in spec["rigs"].items():
        f = locals().get(j["kind"], 0)
        if k.startswith("Canard_"):
            f = canard if k == "Canard_R" else -canard
        hinges[k].matrix_basis = rest[k] @ Matrix.Rotation(math.radians(f * j["angle"]), 4, "X")
    update()


for o in list(sc.objects):
    if o.parent and not o.name.startswith("Axis_"):
        matrix = o.matrix_world.copy()
        o.matrix_parent_inverse = Matrix.Identity(4)
        o.matrix_world = matrix
        update()
for side in "LR":
    cylinder = "Airbrake_Cylinder_" + side
    rod = "Airbrake_Rod_" + side
    if cylinder not in spec["parts"]:
        continue
    eyes = {}
    for k in (cylinder, rod):
        o = sc.objects[k]
        eyes[k] = obj("Eye_" + k, parent=o.parent)
        eyes[k].location = point(spec["parts"][k]["eye"])
        eyes[k].empty_display_size = 0.012
    update()
    for k, target in ((cylinder, rod), (rod, cylinder)):
        o = sc.objects[k]
        start = eyes[k].matrix_world.translation
        axis = eyes[target].matrix_world.translation - start
        mount = Matrix.Translation(start) @ axis.to_track_quat("Y", "Z").to_matrix().to_4x4()
        o.data.transform(mount.inverted() @ o.matrix_world)
        o.matrix_world = mount
        aim = o.constraints.new(type="DAMPED_TRACK")
        aim.target = eyes[target]
        aim.track_axis = "TRACK_Y"
    update()
for frame, params in [
    (1, dict(door=1, hook=1)),
    (12, dict(door=1)),
    (20, dict(door=1, cover=1)),
    (48, dict(gear=1, door=1, cover=1)),
    (60, dict(gear=1)),
    (72, dict(gear=1, door=1, cover=1)),
    (100, dict(door=1, cover=1)),
    (108, dict(door=1)),
    (132, dict(door=1, canopy=1)),
    (156, dict(door=1)),
    (168, dict(door=1, canard=-1)),
    (192, dict(door=1, canard=1)),
    (204, dict(door=1, petal=0.44)),
    (222, dict(door=1)),
    (240, dict(door=1, petal=1)),
    (258, dict(door=1)),
    (276, dict(door=1, airbrake=1)),
]:
    pose(**params)
    for k, j in spec["rigs"].items():
        if j["kind"] in ["gear", "door", "cover", "hook", "canopy", "petal", "airbrake"] or k.startswith("Canard_"):
            hinges[k].keyframe_insert("rotation_euler", frame=frame)
sc.frame_end = 276
for frame, label in [
    (1, "Landing"),
    (12, "Gear down"),
    (34, "Folding"),
    (60, "Stowed"),
    (108, "Parked"),
    (132, "Boarding"),
    (168, "Foreplanes trailing edge up"),
    (192, "Foreplanes trailing edge down"),
    (204, "Idle"),
    (222, "Dry power"),
    (240, "Afterburner"),
    (276, "Speed brakes open"),
]:
    sc.timeline_markers.new(label, frame=frame)
sc.frame_set(12)
for o in sc.objects:
    assert max(abs(x - 1) for x in o.scale) < 0.0001 and o.matrix_world.determinant() > 0.999, (
        o.name
    )
    if o.type == "MESH" and not o.hide_render:
        assert len(o.data.uv_layers) == 1 and len(o.data.materials) > 0, o.name
for t in [1, 12, 34, 60, 108, 132, 168, 192, 204]:
    sc.frame_set(t)
    for key, j in spec["rigs"].items():
        axis = (hinges[key].matrix_world.to_3x3() @ Vector((1, 0, 0))).normalized()
        if j["kind"] not in ("spin", "suspension"):
            assert axis.dot(W @ Vector(j["axis"])) > 0.9999, key
        if key.startswith("Canard_"):
            target = {168: -35, 192: 35}.get(t, 0) * (1 if key == "Canard_R" else -1)
            assert abs(math.degrees(hinges[key].rotation_euler.x) - target) < 0.001, key
        if j["kind"] == "gear":
            target = 1 if t == 60 else 0.5 if t == 34 else 0
            assert abs(hinges[key].rotation_euler.x - target * math.radians(j["angle"])) < 0.001, (
                key
            )
        if j["kind"] == "cover":
            target = 1 if t == 34 else 0
            assert abs(hinges[key].rotation_euler.x - target * math.radians(j["angle"])) < 0.001, (
                key
            )
    for k in ["Tyre_R", "Tyre_L", "Tyre_NL", "Tyre_NR", "Hook_visible", "Canopy_glass"]:
        o = sc.objects[k]
        vs = [o.matrix_world @ v.co for v in o.data.vertices]
        low = min(v.z for v in vs)
        if k.startswith("Tyre"):
            if t == 60:
                assert low > -0.625, (k, t, low)
            if t == 12:
                assert abs(low + 2.02) < 0.001, (k, t, low)
        if k == "Hook_visible":
            assert abs(low - (-2.8744 if t == 1 else -0.7829)) < 0.001, (t, low)
        if k == "Canopy_glass" and t == 132:
            assert max(v.z for v in vs) > 2.1
sc.frame_set(12)
for option, root_option in options.items():
    collection = bpy.data.collections.new(option)
    sc.collection.children.link(collection)
    for o in [root_option, *root_option.children]:
        collection.objects.link(o)
        sc.collection.objects.unlink(o)
    collection.hide_viewport = collection.hide_render = option != "Gun_R"
sc["version"] = "HF-30 Varun / " + stage
sc["units"] = "metres; nose -Y; up +Z; extended gear neutral"
bpy.ops.wm.save_as_mainfile(filepath=str(out / "HF-30-Varun.blend"), compress=True)
if "--save-only" in sys.argv:
    sys.exit(0)
for h in hinges.values():
    h.animation_data_clear()
world = sc.world = bpy.data.worlds.new("Studio")
world.use_nodes = True
nt = world.node_tree
bg = nt.nodes.get("Background")
bg.inputs[0].default_value = (0.63, 0.675, 0.76, 1)
bg.inputs[1].default_value = 0.58
lp = nt.nodes.new("ShaderNodeLightPath")
flat = nt.nodes.new("ShaderNodeBackground")
flat.inputs[0].default_value = (0.84, 0.862, 0.89, 1)
mix = nt.nodes.new("ShaderNodeMixShader")
nt.links.new(lp.outputs[0], mix.inputs[0])
nt.links.new(bg.outputs[0], mix.inputs[1])
nt.links.new(flat.outputs[0], mix.inputs[2])
nt.links.new(mix.outputs[0], nt.nodes["World Output"].inputs[0])
camera = bpy.data.cameras.new("Review")
co = obj("Review", camera)
sc.camera = co
camera.type = "ORTHO"
camera.clip_end = 250
for name, vec, energy, angle in [
    ("key", (-0.6, -0.7, 1), 2.3, 11),
    ("fill", (0.65, 0.3, 0.5), 1.0, 21),
    ("edge", (-0.5, 0.9, 0.5), 1.3, 15),
]:
    lamp = bpy.data.lights.new(name, "SUN")
    lamp.energy = energy
    lamp.angle = math.radians(angle)
    ob = obj(name, lamp)
    ob.rotation_euler = Vector(vec).to_track_quat("Z", "Y").to_euler()


def render(k, dv, w, h, target=(7.45, 0, 0.18), scale=None):
    v = Vector(dv).normalized()
    co.location = point(target) + v * 40
    co.rotation_euler = v.to_track_quat("Z", "Y").to_euler()
    camera.ortho_scale = max(w, h)
    if scale is None:
        scale = 610 if w < 4 else 130
    sc.render.resolution_x = round(scale * w)
    sc.render.resolution_y = round(scale * h)
    sc.render.filepath = str(out / (k + ".png"))
    bpy.ops.render.render(write_still=True)
    print("VIEW", k, flush=True)


pose(gear=1)
render("hook-stowed", (-0.23, 0.87, -1.30), 4.15, 2.65, (12.61, 0, -0.37), scale=600)
render("hook-below", (-1, 0, -35), 4.35, 2.35, (12.69, 0, -0.50), scale=548)
render("entry", (-0.47, -1, -0.21), 3.18, 1.95, (5.24, 1.04, -0.05), scale=730)
render("profile", (-1, -0.38, 0.065), 3.48, 1.73, (5.64, 1.15, -0.03), scale=680)
render("upper", (-0.97, -0.65, 0.77), 14.7, 9.2, (7.63, 0, 0.10), scale=158)
pose(door=1, hook=1)
render("hook-side", (-1, 0, 0), 7.65, 5.95, (11.07, 0, 0.20), scale=340)
render("hook-shoe", (-1, -0.16, -0.16), 0.84, 0.51, (13.24, 0, -2.41), scale=2540)
render("hook-pin", (-0.6, -0.16, -1), 0.81, 0.49, (11.96, 0, -0.68), scale=2600)
for view, angle in [("canard-up", -1), ("canard-down", 1)]:
    pose(gear=1, canard=angle)
    render(view, (-0.94, -1, 0.57), 4.50, 2.65, (5.05, 1.22, 0.38), scale=366)
pose(door=1, hook=1)
render("hook", (-1, 0.37, -0.14), 8.4, 5.5, (11.42, 0, -0.56), scale=230)
render("exhaust", (0, 1, 0.06), 2.85, 1.65, (13.85, 0, 0))
render("aft", (-0.6, 1, 0.38), 3.45, 2.22, (13.42, 0, 0.07))
render("quarter", (-0.84, -1, 0.23), 13.8, 8.5)
render("side", (-1, 0, 0), 16, 6.4)
render("rear", (-0.83, 1, -0.32), 14.3, 8.3)
render("front", (0, -1, 0.025), 10, 6.6, (7.45, 0, 0.50))
render("intake", (-1, -0.38, -0.12), 3.65, 1.95, (6.05, 1.25, 0.0))
render("canopy", (-0.24, 0.38, 1), 2.95, 2.0, (4.95, 0, 0.76))
pose(door=1, cover=1, gear=0.5)
render("swing", (-0.6, -0.3, -0.7), 13.7, 9.4)
pose(gear=1)
render("stowed", (-0.001, 0, -1), 16, 10)
render("plan", (0, -0.000001, 1), 10, 15.6)
