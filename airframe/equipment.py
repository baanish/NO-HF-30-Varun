import json
from pathlib import Path

import numpy as np
import trimesh as tm
import xatlas
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d

HERE = Path(__file__).parent
MOUNT = [5.894, 0.638, -0.593]
BARRELS = [MOUNT[1] - 0.024, MOUNT[1] + 0.024]
MUZZLE = [5.502, BARRELS[1], -0.686]


def loft(rows, caps=True, channel=False):
    xyz = np.array(rows)
    steps, count = xyz.shape[:2]
    i = np.arange(count * (steps - 1))
    j = i + 1 - count * ((i + 1) % count == 0)
    f = np.stack([i, j, j + count, i, j + count, i + count], 1).reshape(-1, 3)
    v = xyz.reshape(-1, 3)
    if channel:
        a = np.arange(count // 2 - 1)
        b = count - 1 - a
        rim = np.stack([a, a + 1, b, b, a + 1, b - 1], 1).reshape(-1, 3)
        f = np.vstack([f, rim[:, ::-1], rim + len(v) - count])
    elif caps:
        a = np.arange(count)
        rim = np.stack([a, (a + 1) % count, np.full(count, len(v))], 1)
        f = np.vstack([f, rim[:, ::-1], rim + [len(v) - count, len(v) - count, 1]])
        v = np.vstack([v, xyz[0].mean(0), xyz[-1].mean(0)])
    m = tm.Trimesh(v, f)
    m.fix_normals()
    assert m.is_volume
    return m


def rings(stations, y, z, count=32, hollow=False):
    angle = np.arange(count) * (2 * np.pi / count)
    rows = [np.stack([x + angle * 0, y + r * np.cos(angle), z + r * np.sin(angle)], 1) for x, r in stations]
    return loft(rows + [rows[0]] if hollow else rows, not hollow)


def saddle(geometry, stations):
    pieces = [
        tm.Trimesh(geometry[k + "|v"], geometry[k + "|f"])
        for k in ("Cheek_R", "Intake_R", "Centre_shell", "Cockpit_shell")
    ]
    underside = tm.util.concatenate(pieces).ray
    xs = np.linspace(stations[0, 0], stations[-1, 0], 26)
    widths = np.interp(xs, stations[:, 0], stations[:, 1])
    x = np.broadcast_to(xs[:, None], (len(xs), 13))
    y = MOUNT[1] + widths[:, None] * np.linspace(-1, 1, x.shape[1])
    base = np.stack([x, y, np.interp(x, stations[:, 0], stations[:, 2]) - 0.002], -1)
    src = base.reshape(-1, 3)
    hits, i, _ = underside.intersects_location(src, np.tile([0, 0, 1], (len(src), 1)), multiple_hits=False)
    assert len(i) == len(src)
    contact = hits[np.argsort(i)].reshape(base.shape) - [0, 0, 0.0035]
    return loft(np.concatenate([base, contact[:, ::-1]], axis=1), channel=True)


def gun(geometry):
    y = MOUNT[1]
    stations = np.array(
        [
            [5.558, 0.061, -0.623, -0.747],
            [5.613, 0.068, -0.632, -0.748],
            [5.73, 0.077, -0.648, -0.75],
            [5.91, 0.081, -0.658, -0.755],
            [6.012, 0.088, -0.665, -0.761],
            [6.091, 0.113, -0.689, -0.768],
            [6.192, 0.143, -0.704, -0.776],
            [6.315, 0.152, -0.709, -0.777],
            [6.445, 0.148, -0.709, -0.772],
            [6.56, 0.133, -0.706, -0.762],
            [6.67, 0.104, -0.698, -0.742],
            [6.765, 0.064, -0.687, -0.714],
            [6.81, 0.034, -0.669, -0.683],
            [6.825, 0.015, -0.662, -0.669],
        ]
    )

    def row(x, width, top, bottom, raise_by=0):
        a = np.linspace(0, np.pi, 25)
        side = (width + raise_by) * np.cos(a)
        z = top + (bottom - raise_by - top) * np.sin(a) ** 0.77
        return np.stack([a * 0 + x, y + side, z], 1)

    shell = loft([row(*s) for s in stations])
    trim = []
    for s in [5.644, 6.124, 6.463]:
        sections = []
        for x in [s - 0.003, s + 0.003]:
            w, top, z = [np.interp(x, stations[:, 0], t) for t in stations[:, 1:].T]
            sections.append(row(x, w, top, z, 0.0013))
        trim.append(loft(sections))
    for x in 6.219 + 0.031 * np.arange(4):
        rows = []
        for s in [x - 0.006, x + 0.006]:
            w, top, z = [np.interp(s, stations[:, 0], t) for t in stations[:, 1:].T]
            a = np.linspace(0.36, 0.93, 7)
            curve = np.stack(
                [s + 0.009 * (a - 0.6), y + (w + 0.0016) * np.cos(a), top + (z - top - 0.002) * np.sin(a) ** 0.77], 1
            )
            rows.append(np.vstack([curve, curve[::-1] + [0, -0.004, 0.004]]))
        trim.append(loft(rows, channel=True))
    face = rings([(5.541, 0.053), (5.55, 0.056), (5.57, 0.056)], y, MUZZLE[2])
    pipes, holes = [], []
    for axis in BARRELS:
        pipes.append(
            rings(
                [(5.502, 0.018), (5.506, 0.02), (5.549, 0.02), (5.549, 0.0115), (5.505, 0.0115), (5.502, 0.013)],
                axis,
                MUZZLE[2],
                20,
                True,
            )
        )
        holes.append(rings([(5.533, 0.0116), (5.544, 0.0116)], axis, MUZZLE[2], 20))
    hood = []
    for x, low in [(5.468, 0.89), (5.5, 0.40), (5.536, -0.14), (5.578, -0.48)]:
        angle = np.linspace(low, np.pi - low, 21)
        rims = [
            np.stack([x + a * 0, y + r * np.cos(a), MUZZLE[2] + r * np.sin(a)], 1)
            for r, a in [(0.06, angle), (0.053, angle[::-1])]
        ]
        hood.append(np.vstack(rims))
    return {
        "Skin": shell,
        "Frame": saddle(geometry, stations),
        "Seal": tm.util.concatenate(trim),
        "Exhaust": tm.util.concatenate([loft(hood, channel=True), *pipes]),
        "Rubber": tm.util.concatenate([face, *holes]),
    }


WINDOW = [4.552, MOUNT[1], -0.849]


def pod(geometry):
    _, y, z = WINDOW

    def turn(stations, count=56, hollow=False):
        return rings(stations, y, z, count, hollow)

    def wrap(x0, x1, a, half, r, outer, n=7, round_end=0):
        angle = np.linspace(a - half, a + half, n)
        ends = round_end * np.sqrt(np.maximum(0, 1 - ((angle - a) / half) ** 2))
        rim = [np.stack([h * np.cos(t), h * np.sin(t)], 1) for h, t in [(outer, angle), (r, angle[::-1])]]
        yz = np.vstack(rim) + [y, z]
        return loft(
            [np.column_stack([x, yz]) for x in [x0 - np.r_[ends, ends[::-1]], np.full(len(yz), x1)]], channel=True
        )

    sphere = np.array(
        [
            (4.581, 0.099),
            (4.606, 0.133),
            (4.648, 0.167),
            (4.697, 0.184),
            (4.751, 0.19),
            (4.804, 0.181),
            (4.851, 0.159),
            (4.884, 0.127),
            (4.91, 0.081),
        ],
    )
    x = np.linspace(sphere[0, 0], sphere[-1, 0], 25)
    radius = PchipInterpolator(*sphere.T)(x)
    skin = [
        turn(list(zip(x, radius)), 72),
        turn(
            [
                (4.899, 0.163),
                (4.915, 0.183),
                (4.925, 0.186),
                (4.952, 0.187),
                (5.065, 0.192),
                (6.31, 0.192),
                (6.391, 0.189),
                (6.419, 0.181),
            ]
        ),
    ]
    dark = [turn([(4.673, 0.145), (4.877, 0.15), (4.921, 0.177), (5.07, 0.178), (6.39, 0.178)])]
    seals, bright, metal, frame = [], [], [], []
    for a in (0, np.pi):
        seals.append(wrap(4.797, 4.932, a, 0.54, 0.164, 0.191, 23, 0.098))
        metal.append(wrap(4.798, 4.927, a, 0.515, 0.184, 0.192, 23, 0.092))
        for x in [4.779, 4.851, 4.906]:
            for h in [-0.416, 0.416]:
                dark.append(wrap(x - 0.004, x + 0.004, a + h, 0.021, 0.187, 0.193, 2))

    def optic(angle, up, radius, depth, count):
        c, t = np.cos(angle), np.sin(angle)
        basis = np.array([[c, -t, 0], [t, c, 0], [0, 0, 1]])
        origin = np.array([4.748, y, z + up]) - depth * basis[0]

        def seat(rows, hollow=False):
            m = rings(rows, 0, 0, count, hollow)
            m.vertices = m.vertices @ basis + origin
            return m

        r = radius
        seals.append(
            seat([(0, 1.09 * r), (0.005, 1.19 * r), (0.031, 1.19 * r), (0.031, 0.92 * r), (0, 0.97 * r)], True)
        )
        bright.append(seat([(0.001, 1.02 * r), (0.003, 1.025 * r), (0.006, 0.966 * r), (0.003, 0.95 * r)], True))
        skin.append(seat([(0.004, 0.34 * r), (0.005, 0.75 * r), (0.008, r), (0.012, r)]))
        if angle == 0:
            for a in np.arange(12) * np.pi / 6:
                p = origin + [0, 1.073 * r * np.cos(a), 1.073 * r * np.sin(a)]
                dark.append(rings([(-0.001, 0.0036), (0.003, 0.0036)], 0, 0, 8).apply_translation(p))

    plate = rings([(0, 0.042), (0.004, 0.047), (0.026, 0.047)], 0, 0, 16)
    plate.vertices[:, 2] *= 1.62
    plate.apply_transform(tm.transformations.rotation_matrix(-0.863, [0, 0, 1]))
    dark.append(plate.apply_translation([4.748 - 0.192 * np.cos(0.863), y + 0.192 * np.sin(0.863), z - 0.006]))
    optic(0, 0, 0.083, 0.193, 64)
    optic(0.863, 0.026, 0.023, 0.201, 20)
    optic(0.863, -0.035, 0.028, 0.201, 20)
    for x, r, width in [(4.946, 0.19, 0.012), (5.096, 0.193, 0.004), (5.286, 0.193, 0.004), (6.294, 0.193, 0.004)]:
        dark.append(turn([(x - width, r), (x + width, r), (x + width, 0.182), (x - width, 0.182)], hollow=True))
    metal.append(turn([(4.94, 0.191), (4.949, 0.191), (4.949, 0.187), (4.94, 0.187)], hollow=True))
    for a in [-0.60, 0.60, np.pi - 0.60, np.pi + 0.60]:
        for x in (5.384, 5.635, 5.891, 6.143):
            dark.append(wrap(x - 0.019, x + 0.019, a, 0.127, 0.187, 0.193, 4))
            frame.append(wrap(x - 0.013, x + 0.013, a + 0.089, 0.085, 0.19, 0.194, 4))

    dark.append(turn([(6.4, 0.177), (6.49, 0.163), (6.616, 0.135), (6.715, 0.129)]))
    skin.append(turn([(6.478, 0.168), (6.507, 0.167), (6.615, 0.153), (6.709, 0.145)]))
    for a in np.arange(8) * np.pi / 4:
        metal.append(wrap(6.402, 6.49, a, 0.061, 0.15, 0.178, 3))
    metal.append(turn([(6.707, 0.145), (6.725, 0.142), (6.73, 0.134), (6.73, 0.126), (6.707, 0.124)], hollow=True))
    for i in range(-5, 6):
        off = i * 0.02
        high = 2 * np.sqrt(0.122**2 - off**2)
        blade = tm.creation.box(extents=[0.014, 0.005, high])
        blade.apply_transform(tm.transformations.rotation_matrix(0.36, [0, 0, 1]))
        metal.append(blade.apply_translation([6.721, y + off, z]))
    rail = np.array([[5.46, 0.029, -0.682], [5.71, 0.051, -0.684], [6.29, 0.053, -0.69], [6.42, 0.041, -0.70]])
    frame.append(saddle(geometry, rail))
    for side in [-1, 1]:
        for x in [5.628, 5.833]:
            w = np.interp(x, rail[:, 0], rail[:, 1])
            for r, inset, group in [(0.010, 0.001, seals), (0.005, 0.004, bright)]:
                bolt = tm.creation.cylinder(radius=r, height=0.01, sections=8)
                bolt.apply_transform(tm.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
                group.append(bolt.apply_translation([x, y + side * (w + inset), z + 0.212]))
        seals.append(tm.creation.box([0.475, 0.004, 0.005]).apply_translation([5.83, y + side * 0.051, z + 0.197]))
    for x, r, group in [(5.501, 0.015, metal), (5.528, 0.011, dark), (5.55, 0.015, frame)]:
        group.append(rings([(x, r), (x + 0.027, r)], y + 0.042, z + 0.221, 10))
    return {
        key: tm.util.concatenate(pieces)
        for key, pieces in [
            ("Skin", skin),
            ("Rubber", dark),
            ("Frame", frame),
            ("Seal", seals),
            ("Chrome", bright),
            ("Exhaust", metal),
        ]
    }


def painted_uv(m, box):
    x, y, w, h = box
    atlas = xatlas.Atlas()
    atlas.add_mesh(m.vertices.astype("f"), m.faces.astype("uint32"))
    pack = xatlas.PackOptions()
    pack.resolution = min(w, h)
    pack.padding = 7
    atlas.generate(pack_options=pack)
    remap, tri, uv = atlas[0]
    assert np.array_equal(remap[tri], m.faces)
    return (([x, 4096 - y] + uv[tri] * [w, -h]) / 4096).astype("f")


def nozzle_interior(geometry, spec, tag, centre):
    wall = [(12.68, 0.294), (13.075, 0.294), (13.30, 0.305), (13.38, 0.348),
            (13.55, 0.401), (13.762, 0.414), (13.762, 0.405), (13.70, 0.405),
            (13.55, 0.388), (13.38, 0.331), (13.30, 0.295), (13.075, 0.274), (12.73, 0.27)]
    duct = [rings(wall, centre, 0, 64), rings([(12.728, 0.09), (12.89, 0.005)], centre, 0, 24)]
    vee = [(12.808, -0.014), (12.788, 0), (12.808, 0.014),
           (12.804, 0.016), (12.782, 0), (12.804, -0.016)]
    for radius, count in [(0.12, 24), (0.24, 32)]:
        duct.append(rings([(x, radius + d) for x, d in vee], centre, 0, count, hollow=True))
    for i in range(8):
        angle = (i + 0.5) * np.pi / 4
        radial = np.array([0, np.cos(angle), np.sin(angle)])
        tangent = np.array([0, -np.sin(angle), np.cos(angle)])
        duct.append(loft([[[x, centre, 0] + r * radial + d * tangent for x, d in vee]
                          for r in (0.133, 0.228)], channel=True))
        angle = (i + 0.25) * np.pi / 4
        bar = tm.creation.box([0.006, 0.174, 0.006])
        bar.apply_translation([12.765, 0.184, 0])
        bar.apply_transform(tm.transformations.rotation_matrix(angle, [1, 0, 0]))
        duct.append(bar.apply_translation([0, centre, 0]))

    name = "Throat_" + tag
    mesh = tm.util.concatenate(duct)
    spec["parts"][name]["material"] = "Scorch"
    geometry[name + "|v"] = mesh.vertices.astype("f")
    geometry[name + "|f"] = mesh.faces.astype("i")
    projection = np.array([[1, 2], [0, 2], [0, 1]])[abs(mesh.face_normals).argmax(1)]
    coords = np.take_along_axis(mesh.triangles, projection[:, None, :], axis=2)
    geometry[name + "|uv"] = (coords / [1.5, 0.75]).astype("f")


def trim_petals(geometry, tag, centre):
    for i in range(16):
        angle = i * np.pi / 8
        radial = np.array([0, np.cos(angle), np.sin(angle)])
        tangent = np.array([0, -np.sin(angle), np.cos(angle)])
        blade = geometry[f"Petal_{tag}{2 * i:02}_visible|v"]
        along = (blade - [0, centre, 0]) @ tangent
        edge = abs(along) > 0.05
        blade[edge] -= 0.10 * along[edge, None] * tangent
        blade[edge] -= 0.004 * radial


def tail_outlet(geometry, spec):
    """Roll the mapped heat shield into the dump outlet, keeping its skin and damage charts."""
    body = geometry["Beavertail|v"].reshape(-1, 64, 3)
    stations = [13.74, 13.765, 13.804, 13.846, 13.886, 13.91, 13.912,
                13.955, 14.002, 14.043, 14.07, 14.08]
    heights = [0.383, 0.364, 0.331, 0.292, 0.252, 0.227, 0.225,
               0.18, 0.132, 0.091, 0.066, 0.055]
    angle = np.arange(64) * np.pi / 32 - np.pi / 4
    circle = np.column_stack((np.cos(angle), np.sin(angle)))
    u = np.linspace(-1, 1, 17)
    for row, x, height in zip(body[1:], stations, heights):
        z = 0.455 * np.sin(u * np.arcsin(height / 0.455))
        y = 0.51 - np.sqrt(0.455**2 - z**2)
        side = np.column_stack((y, z))
        crown = np.column_stack((-u * y[-1], height - 0.026 * u**2 * (height / 0.406)))
        half = np.vstack((side[:-1], crown[:-1]))
        section = gaussian_filter1d(np.vstack((half, -half)), 1.35, axis=0, mode="wrap")
        neck = np.clip((x - 13.965) / 0.115, 0, 1)
        row[:, 0] = x
        row[:, 1:] = section + neck**2 * (3 - 2 * neck) * (circle * [0.055, height] - section)
    geometry["Outlet_seam|v"][:] = body[6:8].reshape(-1, 3)
    spec["parts"]["Outlet_seam"]["material"] = "OutletJoint"
    around = np.roll(body, -1, axis=1) - np.roll(body, 1, axis=1)
    normals = np.cross(around, np.gradient(body, axis=0))
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    geometry["Beavertail|n"] = normals.reshape(-1, 3)
    geometry["Outlet_seam|n"] = normals[6:8].reshape(-1, 3)
    panel = geometry["Outlet_panel|v"].reshape(2, 64, 3)
    panel[0] = body[-1]
    panel[1, :, 0] = 14.085
    panel[1, :, 1:] = 0.041 * circle

    ferrule = rings([(14.084, 0.043), (14.087, 0.039), (14.086, 0.036), (14.078, 0.033),
                     (14.078, 0.029), (14.09, 0.026), (14.091, 0.023), (14.048, 0.022),
                     (14.048, 0.027), (14.073, 0.04)], 0, 0, 32, hollow=True)
    bore = rings([(14.043, 0.023), (14.049, 0.023)], 0, 0, 24)
    spec["parts"]["Fuel_dump"]["material"] = "Ferrule"
    spec["parts"]["Fuel_dump_bore"] = dict(owner="Tail", material="Scorch", hinge=None)
    for key, mesh in (("Fuel_dump", ferrule), ("Fuel_dump_bore", bore)):
        geometry[key + "|v"] = mesh.vertices.astype("f")
        geometry[key + "|f"] = mesh.faces.astype("i")
        geometry[key + "|uv"] = mesh.triangles[:, :, 1:].astype("f")


def equip(geometry, spec):
    tail_outlet(geometry, spec)
    for tag, centre in [("L", -0.51), ("R", 0.51)]:
        nozzle_interior(geometry, spec, tag, centre)
        trim_petals(geometry, tag, centre)
    def add(group, owner, parts, box):
        for material, m in parts.items():
            key = group + "_" + material
            assert key not in spec["parts"]
            p = dict(owner=owner, material=material, hinge=None)
            if group.endswith("_R"):
                p["option"] = group
            spec["parts"][key] = p
            geometry[key + "|v"] = m.vertices.astype("f")
            geometry[key + "|f"] = m.faces.astype("i")
            uv = painted_uv(m, box) if material == "Skin" else np.zeros((len(m.faces), 3, 2), "f")
            geometry[key + "|uv"] = uv

    add("Gun_R", "Cheek_R", gun(geometry), (1346, 2022, 452, 160))
    add("Pod_R", "Cheek_R", pod(geometry), (2386, 1054, 428, 348))
    for key, part in list(spec["parts"].items()):
        if part.get("option") != "Pod_R":
            continue
        left = key.replace("Pod_R", "Pod_L")
        spec["parts"][left] = dict(owner="Cheek_L", material=part["material"], hinge=None)
        geometry[left + "|v"] = geometry[key + "|v"] * np.array([1, -1, 1], "f")
        for suffix in ("|f", "|uv"):
            geometry[left + suffix] = geometry[key + suffix][:, ::-1].copy()
    spec["emitters"] = {
        "Muzzle_R": {"direction": [-1, 0, 0], "option": "Gun_R"},
        "Laser_L": {"direction": [-1, 0, 0]},
        "Laser_R": {"direction": [-1, 0, 0], "option": "Pod_R"},
    }
    spec["sockets"]["Laser_L"] = ["Cheek_L", [WINDOW[0], -WINDOW[1], WINDOW[2]]]
    spec["sockets"]["Laser_R"] = ["Cheek_R", WINDOW]
    spec["sockets"]["Muzzle_R"] = ["Cheek_R", MUZZLE]
    spec["sockets"]["Station_Intake_R"] = ["Cheek_R", MOUNT]


if __name__ == "__main__":
    geometry = dict(np.load(HERE / "mapped.npz"))
    spec = json.loads((HERE / "rig.json").read_text())
    equip(geometry, spec)
    np.savez_compressed(HERE / "mapped.npz", **geometry)
    np.savez(HERE / "airframe.npz", **{k: v for k, v in geometry.items() if not k.endswith("|uv")})
    (HERE / "rig.json").write_text(json.dumps(spec, indent=2))
