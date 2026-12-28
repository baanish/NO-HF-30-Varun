# /// script
# requires-python = ">=3.10"
# dependencies = ["numpy", "pillow", "scipy"]
# ///
"""Turn the airframe generator's output into what the Unity build reads: unity/Airframe/varun.json, varun.bin, grey skin and hardware maps.

  uv run tools/export_airframe.py [folder holding mapped.npz, rig.json, proxies.npz and Varun-panels.png; default airframe/]

Rerun it after airframe/generate.py and commit the outputs. The generator measures s aft of the nose, y to starboard and
z up in metres, right-handed. Unity is x right, y up, z forward, left-handed, so (s, y, z) becomes (y, z, 7.6 - s), every
triangle is reversed, and a turn of +a about an axis becomes a turn of -a about the same axis moved across.
Every mesh is stored in the space of one node, and a node is a position and three axes in the aircraft's space.
"""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.spatial import cKDTree

import hardware_maps
import targeting_pod

REPO = Path(__file__).resolve().parent.parent
# Radians between two faces that keep a hard edge, as in airframe/studio.py. The inner wing's nose curves tighter than
# SHARP between its first two rows of faces, and its leading edge is well past the wider angle.
SHARP, SHARP_WING_INNER = 0.57, 0.70
GLASS_OFFSET = 0.003
SKIN = (0.39, 0.41, 0.44)  # linear, airframe/studio.py
PROBE_RAISE = {"N": 0.32, "L": 1.01, "R": 1.01}

# Where each damage section's own object sits: its centre of mass from the balance sheet, except the root (the aircraft's
# origin) and the cockpit section, placed so the Revoker's cockpit under it puts the pilot's eye at (0, 0.788, 3.347).
MASS_AT = {
    "Nose": (0, -0.2, 6.4), "Fuselage_F": (0, -0.2, 3.6), "Canopy": (0, 0.67, 3.65), "Cheek_R": (1.08, -0.1, 2.26),
    "Canard_R": (1.65, 0.42, 2.12), "Intake_R": (1.24, -0.15, -0.84), "WingInner_R": (2.05, 0.15, -1.39),
    "WingOuter_R": (3.35, 0.1, -2.0), "ElevonInner_R": (2.16, 0.14, -3.9), "ElevonOuter_R": (3.28, 0.11, -3.55),
    "FinBase": (0, 1.38, -3.9), "FinTop": (0, 2.26, -4.56), "Rudder": (0, 1.7, -5.35), "Engine_R": (0.55, 0, -4.6),
    "Tail": (0, 0, -5.2),
}
MASS_AT |= {k[:-1] + "L": (-x, y, z) for k, (x, y, z) in MASS_AT.items() if k.endswith("_R")}
ORIGIN = MASS_AT | {"Fuselage": (0, 0, 0), "Fuselage_F": (0, 0.02, 3.63)}

folder = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "airframe"
data = dict(np.load(folder / "mapped.npz"))
hulls = np.load(folder / "proxies.npz")
spec = json.loads((folder / "rig.json").read_text())
parts, rigs = spec["parts"], spec["rigs"]
out = REPO / "unity" / "Airframe"
hardware = hardware_maps.bake(data, rigs, out)
targeting_pod.fit(data, parts, out)


def across(p):
    p = np.asarray(p, float)
    return np.stack([p[..., 1], p[..., 2], 7.6 - p[..., 0]], -1)


def turned(v):
    v = np.asarray(v, float)
    return np.stack([v[..., 1], v[..., 2], -v[..., 0]], -1)


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


nodes, meshes, blob = {}, [], bytearray()


def node(name, at, x=None, y=None, z=None):
    """Two axes fix the third: in Unity's space x = y cross z, y = z cross x and z = x cross y, by the usual formula."""
    if x is None and y is None:
        x, y = np.eye(3)[:2]
        z = np.eye(3)[2]
    elif y is None:
        z = unit(np.asarray(z, float) - np.dot(z, x) * x)
        y = np.cross(z, x)
    elif x is None:
        z = unit(np.asarray(z, float) - np.dot(z, y) * y)
        x = np.cross(y, z)
    else:
        z = np.cross(x, y)
    axes = np.stack([x, y, z])
    assert np.allclose(axes @ axes.T, np.eye(3), atol=1e-9) and np.linalg.det(axes) > 0, name
    nodes[name] = (np.asarray(at, float), axes)


FORWARD, UP = np.array([0.0, 0, 1]), np.array([0.0, 1, 0])
for owner, at in ORIGIN.items():
    node(owner, at)
for side, sign in [("L", -1), ("R", 1)]:
    pivot = targeting_pod.ORIGIN + [targeting_pod.PIVOT/1000, 0, 0]
    node("PodHead_"+side, across(pivot*[1, sign, 1]))
for name in ("Canard_L", "Canard_R", "ElevonInner_L", "ElevonInner_R", "ElevonOuter_L", "ElevonOuter_R"):
    axis = turned(rigs[name]["axis"])
    node(name + "_hinge", across(rigs[name]["pivot"]), x=axis * np.sign(axis[0]), z=FORWARD)
axis = turned(rigs["Rudder"]["axis"])
node("Rudder_hinge", across(rigs["Rudder"]["pivot"]), x=axis, y=np.array([-1.0, 0, 0]))
node("Canopy_hinge", across(rigs["Canopy"]["pivot"]))
for name in ("Door_N", "Cover_N", "Door_L", "Cover_L", "Door_R", "Cover_R"):
    axis = turned(rigs[name]["axis"])
    side = unit(np.cross(UP, axis))
    node(name, across(rigs[name]["pivot"]), x=side, y=np.cross(axis, side))
hook = rigs["Hook"]
tilt = np.radians(hook["stowed_up"])
node("Hook", across(hook["pivot"]), x=turned(hook["axis"]), z=FORWARD * np.cos(tilt) - UP * np.sin(tilt))
for name, (_, at) in spec["sockets"].items():
    if name.startswith(("Pylon", "Nozzle", "Centreline", "Station", "Muzzle", "Laser")):
        node(name, across(at))
# The game opens an airbrake by turning it about its own x by a positive angle.
for name in (n for n, r in rigs.items() if r["kind"] == "airbrake"):
    node(name, across(rigs[name]["pivot"]), x=-np.sign(rigs[name]["angle"]) * turned(rigs[name]["axis"]), z=FORWARD)
# Each half of an airbrake's actuator turns about its own eye and points along its y at the other half's.
actuators = [f"Airbrake_{half}_{side}" for side in "LR" for half in ("Cylinder", "Rod")]
if all(name in parts for name in actuators):
    for name in actuators:
        other = name.replace("Cylinder", "Rod") if "Cylinder" in name else name.replace("Rod", "Cylinder")
        eye, target = across(parts[name]["eye"]), across(parts[other]["eye"])
        node(name, eye, y=unit(target - eye), z=turned(rigs["Airbrake_" + name[-1]]["axis"]))

legs = {}
for k in "NLR":
    axis = turned(rigs["Gear_" + k]["axis"])
    fold = -rigs["Gear_" + k]["angle"] * np.sign(axis[0])
    node("Gear_" + k, across(rigs["Gear_" + k]["pivot"]), x=axis * np.sign(axis[0]), z=FORWARD)
    slide = turned(rigs["Slider_" + k]["axis"])
    node("Strut_" + k, across(rigs["Gear_" + k]["pivot"]), y=slide, z=FORWARD)
    wheel = across(rigs["Slider_N" if k == "N" else "Wheel_" + k]["pivot"])
    travel = rigs["Slider_" + k]["stroke_m"]
    cast = across(spec["sockets"]["Cast_" + k][1])
    radius = wheel[1] - (cast[1] - travel)
    lift = PROBE_RAISE[k]
    node("Slider_" + k, wheel, y=slide, z=FORWARD)
    node("Wheel_" + k, wheel)
    node("Cast_" + k, cast + lift * UP)
    node("Bump_" + k, wheel + slide * (travel - radius + lift), y=slide, z=FORWARD)
    legs[k] = {"name": k, "fold": float(fold), "travel": travel + lift, "radius": float(radius)}


def corner_normals(name):
    v, f = data[name + "|v"].astype(float), data[name + "|f"]
    if name + "|n" in data:
        return data[name + "|n"].astype(float)[f]
    raw = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    flat = raw / np.maximum(np.linalg.norm(raw, axis=1, keepdims=True), 1e-20)
    _, weld = np.unique(np.round(v, 5), axis=0, return_inverse=True)
    weld = weld.reshape(-1)[f]
    out = np.zeros((len(f), 3, 3))
    sharp = SHARP_WING_INNER if name.startswith("WingInner_") else SHARP
    order = np.argsort(weld.reshape(-1), kind="stable")
    bounds = np.flatnonzero(np.diff(weld.reshape(-1)[order], prepend=-1, append=1 << 30))
    for a, b in zip(bounds[:-1], bounds[1:]):
        corners = order[a:b]
        faces = corners // 3
        near = flat[faces] @ flat[faces].T > np.cos(sharp)
        out[faces, corners % 3] = near @ raw[faces]
    length = np.linalg.norm(out, axis=2, keepdims=True)
    return np.where(length > 1e-20, out / np.maximum(length, 1e-20), flat[:, None])


def inward(name):
    """The inside pane of a glass part: 3 mm in along the normals, facing the pilot."""
    v, f = data[name + "|v"], data[name + "|f"]
    return v[f] - GLASS_OFFSET * corner_normals(name)


def add_mesh(name, where, pieces):
    """pieces: (material, corner points, corner normals, corner uvs), in the generator's space, and for a part that opens
    without a transform of its own also the corner points and normals when it is open."""
    at, axes = nodes[where]
    rows, tags = [], []
    for material in dict.fromkeys(p[0] for p in pieces):
        for _, p, n, uv, *opened in (q for q in pieces if q[0] == material):
            local, facing = (across(p) - at) @ axes.T, turned(n) @ axes.T
            moves = [(across(opened[0]) - at) @ axes.T - local, turned(opened[1]) @ axes.T - facing] if opened else []
            row = np.concatenate([local, facing, uv, *moves], -1)[:, ::-1].reshape(-1, 14 if opened else 8)
            rows.append(np.round(row, 6))
            tags += [material] * len(p)
    rows = np.concatenate(rows)
    unique, index = np.unique(rows, axis=0, return_inverse=True)
    index = index.reshape(-1, 3)
    sound = (index[:, 0] != index[:, 1]) & (index[:, 1] != index[:, 2]) & (index[:, 0] != index[:, 2])
    if name.startswith("varun_LOD1_"):
        positions = unique[index, :3]
        sound &= np.any(positions != np.roll(positions, 1, axis=1), axis=2).all(1)
    index, tags = index[sound], np.array(tags)[sound]
    entry = {"name": name, "node": where, "vertexCount": len(unique), "vertexOffset": len(blob), "submeshes": []}
    blob.extend(unique[:, :8].astype("<f4").tobytes())
    if unique.shape[1] > 8:
        entry["openOffset"] = len(blob)
        blob.extend(unique[:, 8:].astype("<f4").tobytes())
    for material in dict.fromkeys(tags.tolist()):
        chosen = index[tags == material]
        entry["submeshes"].append({"material": material, "indexCount": int(chosen.size), "indexOffset": len(blob)})
        blob.extend(chosen.astype("<i4").tobytes())
    meshes.append(entry)
    return entry


def piece(name, inside=False):
    f, normals = data[name + "|f"], corner_normals(name)
    if name in hardware:
        return "Hardware", data[name + "|v"][f], normals, hardware[name]
    uv = data[name + "|uv"] if name + "|uv" in data else np.zeros((len(f), 3, 2))
    if inside:
        return parts[name]["material"], inward(name)[:, ::-1], -normals[:, ::-1], uv[:, ::-1]
    return parts[name]["material"], data[name + "|v"][f], normals, uv


def opening(name):
    """A nozzle petal shut and turned about its root to fully open. Each engine's petals are one mesh with an open shape."""
    material, p, n, uv = piece(name)
    rig = rigs[parts[name]["hinge"]]
    pivot = np.asarray(rig["pivot"], float)
    hinge = unit(np.asarray(rig["axis"], float))
    aft = np.array([1, 0, 0])
    radial = np.cross(hinge, aft)
    basis = np.array([hinge, aft, radial])
    angle = np.radians(rig["angle"])
    c, s = np.cos(angle), np.sin(angle)
    turn = basis.T @ [[1, 0, 0], [0, c, s], [0, -s, c]] @ basis
    return material, p, n, uv, pivot + (p - pivot) @ turn, n @ turn


groups = {}
for name, part in parts.items():
    hinge, owner = part["hinge"], part["owner"]
    if part["material"] == "Glass":
        continue
    if "option" in part:
        # What a station can carry: its own mesh, hung from the station and left off the jet.
        key = (part["option"], part.get("node", "Station_Intake_R"))
    elif name in actuators:
        key = (name, name)
    elif name.startswith(("Pylon_", "Centreline_")):
        key = (name[:-len("_visible")],) * 2
    elif part["material"] == "Strip":
        key = ("Strip_" + owner, owner)
    elif hinge is None:
        key = (owner, owner)
    elif rigs[hinge]["kind"] == "petal":
        key = ("Petals_" + owner[-1], "Nozzle_" + owner[-1])
    elif hinge == "Canopy":
        key = ("Canopy", "Canopy")
    elif rigs[hinge]["kind"] == "control":
        key = (owner, owner + "_hinge")
    elif hinge.startswith("Wheel_N"):
        key = ("Wheel_N", "Wheel_N")
    else:
        key = (hinge, hinge.replace("Gear_", "Strut_"))
    groups.setdefault(key, []).append(name)
for (name, where), members in groups.items():
    # The skin goes first: the game puts the livery and the damage on a renderer's first material.
    members.sort(key=lambda m: parts[m]["material"] != "Skin")
    add_mesh("varun_" + name, where, [opening(m) if name.startswith("Petals_") else piece(m) for m in members])
for glass, where in (("Screen_glass", "Fuselage_F"), ("Release_glass", "Fuselage_F"), ("Canopy_glass", "Canopy")):
    add_mesh(f"varun_{glass}", where, [piece(glass)])
    add_mesh(f"varun_{glass}_inside", where, [piece(glass, inside=True)])

def surface(owner):
    """Points spread over the parts a section shows, each with its normal, its part's material and its place in the paint."""
    points, normals, materials, places = [], [], [], []
    pick = np.random.default_rng(0)
    for name in (n for n, p in parts.items() if p["owner"] == owner and n + "|uv" in data):
        # The liners and ribs lie behind the skin, never seen from afar, and a pylon, gun or pod isn't part of the paint.
        if name in ("Cheek_R_inside", "Cheek_L_inside") or name.startswith(("Pylon_", "Centreline_", "FuelTank", "Liner_", "Structure_", "Gun_", "Pod_")) or parts[name]["material"] == "Strip" or name in actuators:
            continue
        corners, uv = data[name + "|v"].astype(float)[data[name + "|f"]], data[name + "|uv"]
        raw = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        area = np.linalg.norm(raw, axis=1)
        chosen = pick.choice(len(area), 40000, p=area / area.sum())
        weight = pick.dirichlet((1, 1, 1), len(chosen))
        points.append(np.einsum("ij,ijk->ik", weight, corners[chosen]))
        places.append(np.einsum("ij,ijk->ik", weight, uv[chosen]))
        normals.append(raw[chosen] / area[chosen, None])
        materials += [parts[name]["material"]] * len(chosen)
    return cKDTree(np.concatenate(points)), np.concatenate(normals), np.array(materials), np.concatenate(places)


def distant(owner, v, f, flat):
    key = "LOD1_" + owner + "|uv"
    if key in data:
        uv = data[key]
        painted = uv.any(axis=(1, 2))
    else:
        tree, normals, materials, places = surface(owner)
        _, near = tree.query(v[f].mean(1), k=64)
        facing = np.einsum("ijk,ik->ij", normals[near], flat[:, 0]) > 0.3
        best = near[np.arange(len(f)), facing.argmax(1)]
        painted = materials[best] == "Skin"
        uv = np.repeat(places[best][:, None], 3, 1)
    trim = "Seal" if owner in ("Canopy", "Release", "Fuselage_F") else "Distant"
    return [(material, v[f][faces], flat[faces], uv[faces]) for material, faces in (("Skin", painted), (trim, ~painted)) if faces.any()]


blank = np.zeros
for key in sorted({k[:-2] for k in hulls.files}):
    kind, owner = key.split("_", 1)
    v, f = hulls[key + "|v"].astype(float), hulls[key + "|f"]
    raw = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    flat = np.repeat((raw / np.maximum(np.linalg.norm(raw, axis=1, keepdims=True), 1e-20))[:, None], 3, 1)
    if kind == "Hull":
        flat = blank(flat.shape)
    where = owner + "_hinge" if kind == "LOD1" and owner + "_hinge" in nodes and owner != "Canopy" else owner
    if key == "LOD1_Release":
        where = "Fuselage_F"
    if kind == "Hull" and owner.startswith("FuelTank_"):
        where = parts["FuelTank"]["node"]
    if kind == "LOD1" and (owner != "Canopy" or key + "|uv" in data):
        pieces = distant(owner, v, f, flat)
    else:
        pieces = [("Distant" if kind == "LOD1" else "Hull", v[f], flat, blank((len(f), 3, 2)))]
    entry = add_mesh(f"varun_{key}", where, pieces)
    if kind == "Hull":
        assert entry["vertexCount"] <= 255, key

for k, leg in legs.items():
    at, axes = nodes["Strut_" + k]
    names = [n for n, p in parts.items() if p["hinge"] in ("Gear_" + k, "Slider_" + k) or (p["hinge"] or "").startswith("Wheel_" + k)]
    envelope = [data[n + "|v"] for n in names]
    if k in ("L", "R"):
        axle_clearance = np.array([[0, 0.183 if k == "R" else -0.183, z] for z in (-0.053, 0.053)])
        envelope.append((rigs["Wheel_" + k]["pivot"] + axle_clearance).astype("f"))
    points = (across(np.concatenate(envelope)) - at) @ axes.T
    low, high = points.min(0), points.max(0)
    leg["boxCentre"], leg["boxSize"] = ((low + high) / 2).tolist(), ((high - low) * 0.9).tolist()

(out / "varun.bin").write_bytes(blob)
listing = {
    "nodes": [{"name": n, "position": p.tolist(), "up": a[1].tolist(), "forward": a[2].tolist()} for n, (p, a) in nodes.items()],
    "meshes": meshes,
    "legs": list(legs.values()),
    "massAt": [{"name": n, "position": list(map(float, p))} for n, p in MASS_AT.items()],
    "travel": [{"name": n, "angle": rigs[n]["angle"]} for n in rigs if rigs[n]["angle"]],
}
(out / "varun.json").write_text(json.dumps(listing, indent=1) + "\n", newline="\n")
lines = np.asarray(Image.open(folder / "Varun-panels.png").convert("L"), float) / 255
linear = lines[..., None] * np.array(SKIN)
grey = np.where(linear <= 0.0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - 0.055)
Image.fromarray((grey * 255 + 0.5).astype(np.uint8)).save(out / "varun_skin.png", optimize=True)
visible = [m for m in meshes if not m["name"].startswith(("varun_Hull", "varun_LOD1"))]
print(f"{len(meshes)} meshes, {sum(s['indexCount'] for m in visible for s in m['submeshes']) // 3} visible triangles, "
      f"{sum(m['vertexCount'] for m in visible)} vertices, {len(blob)} bytes")
