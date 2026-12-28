"""Fit the opening hood after packing. The original clear joint is the emergency release."""

import json
from pathlib import Path

import numpy as np
import trimesh as tm
from panel_plan import layout
from scipy.interpolate import interp1d
from scipy.ndimage import gaussian_filter1d
from shape import clip

BOW_WIDTH = 0.090
BOW_NORMAL = np.array([1.0, 0, 0.51])
BOW_STATION = np.array([4.16, 0, 0.30])
FRONT = -0.035


def unit(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True)


def sample(points, fractions):
    distance = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    return interp1d(distance / distance[-1], points, axis=0)(fractions)


def split(v, f, n, uv):
    """Preserve the original per-corner UVs on both sides of the opening."""
    corners = v[f].reshape(-1, 3).astype(float)
    distance = (corners - BOW_STATION) @ unit(BOW_NORMAL) - FRONT
    return clip(corners, n[f].reshape(-1, 3), uv.reshape(-1, 2), np.arange(f.size).reshape(-1, 3), distance)


def finish_canopy(data, parts, proxies):
    def mesh(key):
        return tm.Trimesh(data[key + "|v"], data[key + "|f"], process=False)

    def save(key, material, moving, geometry):
        v, n, uv, f = geometry
        parts[key] = dict(owner="Canopy" if moving else "Fuselage_F", material=material, hinge="Canopy" if moving else None)
        data[key + "|v"] = v.astype("f")
        data[key + "|f"] = f.astype("i")
        data[key + "|n"] = unit(n).astype("f")
        data[key + "|uv"] = uv[f].astype("f")

    rim = tm.util.concatenate([mesh("Screen_frame"), mesh("Canopy_frame")])
    rim.merge_vertices(digits_vertex=5)
    shell = tm.util.concatenate([rim, mesh("Screen_glass"), mesh("Canopy_glass")])
    body = mesh("Cockpit_shell")
    for name in ("glass", "frame", "frame_inside"):
        key = "Canopy_" + name
        g = mesh(key)
        forward, rear = split(g.vertices, g.faces, data[key + "|n"], data[key + "|uv"])
        material = "Glass" if name == "glass" else "Rubber"
        save("Release_" + name, material, False, forward)
        save(key, material, True, rear)
    for key in ("Screen_frame", "Screen_frame_inside"):
        parts[key]["material"] = "Rubber"

    v, f = proxies["LOD1_Canopy|v"], proxies["LOD1_Canopy|f"]
    low = split(v, f, np.zeros_like(v), data["LOD1_Canopy|uv"])
    for key, (v, _, uv, f) in zip(("LOD1_Release", "LOD1_Canopy"), low):
        proxies[key + "|v"], proxies[key + "|f"] = v.astype("f"), f.astype("i")
        data[key + "|uv"] = uv[f].astype("f")

    def surface_normals(points):
        _, _, index = shell.nearest.on_surface(points)
        return shell.face_normals[index]

    def smooth_loop(v):
        smoothed = gaussian_filter1d(v[:-1], 0.9, axis=0, mode="wrap")
        return np.vstack((smoothed, smoothed[0]))

    def edge(loop):
        start = loop[:-1, 0].argmin()
        loop = np.roll(loop[:-1], -start, axis=0)
        if loop[1, 1] > loop[-1, 1]:
            loop = np.roll(loop[::-1], 1, axis=0)
        u = np.linspace(0, 1, 145)
        return sample(np.vstack((loop, loop[0])), u - 0.036 * np.sin(4 * np.pi * u))

    outer, inner = map(edge, sorted(rim.outline().discrete, key=lambda p: p[:, 0].min()))
    mid = (outer + inner) / 2
    normal = unit(smooth_loop(surface_normals(mid)))
    tangent = unit(smooth_loop(np.gradient(mid, axis=0)))
    up = unit(np.cross(normal, tangent))
    width = np.sum((inner - outer) * up, axis=1, keepdims=True)
    foot, _, index = body.nearest.on_surface(outer - up * np.clip(0.101 - width, 0.022, 0.058))
    foot_normal = unit(smooth_loop(body.face_normals[index]))

    def sill(t, height):
        p = outer + (inner - outer) * t + height * normal
        p[:, 2] -= 0.004 * np.clip((2.45 - outer[:, 0]) / 0.36, 0, 1)
        return p

    centres = body.triangles_center
    _, joint, access = layout("Cockpit_shell", centres)
    s, _, z = centres.T
    clean = (joint > 0.065) & (access > 0.065) & (z > 0.20) & (s < 5.66)
    swatch = np.linalg.norm(centres[clean] - [3.88, -0.73, 0.29], axis=1).argmin()
    patch = data["Cockpit_shell|uv"][clean][swatch]
    frame_uv = patch.mean(0) * 0.88 + patch * 0.12

    def strips(name, start, profile, bow=False):
        groups = {}
        for material, end in profile:
            i = np.arange(len(start) - 1)
            j = i + len(start)
            faces = np.vstack((np.c_[i, i + 1, j], np.c_[j, i + 1, j + 1]))
            if bow:
                faces = faces[:, ::-1]
            g = tm.Trimesh(np.vstack((start, end)), faces, process=False)
            groups.setdefault(material, []).append(g)
            start = end
        for material, pieces in groups.items():
            g = tm.util.concatenate(pieces)
            g.merge_vertices(digits_vertex=6)
            uv = np.zeros((len(g.faces), 3, 2))
            if material == "Skin":
                uv[:] = frame_uv
            key = name + "_" + material
            if bow:
                save(key, material, True, (g.triangles.reshape(-1, 3), g.vertex_normals[g.faces].reshape(-1, 3),
                                            uv.reshape(-1, 2), np.arange(g.faces.size).reshape(-1, 3)))
            else:
                fixed, moving = split(g.vertices, g.faces, g.vertex_normals, uv)
                save("Screen_" + key, material, False, fixed)
                save("Canopy_" + key, material, True, moving)

    strips("sill", foot - 0.004 * foot_normal, [
        ("Seal", foot + 0.0025 * foot_normal),
        ("Skin", foot + 0.004 * foot_normal + 0.12 * (outer - foot)),
        ("Skin", sill(0.015, 0.008)),
        ("Skin", sill(0.82, 0.006)),
        ("Skin", sill(0.945, 0.003)),
        ("Seal", sill(1, 0.002)),
        ("Seal", sill(1, -0.003)),
    ])

    section = shell.section(BOW_NORMAL, BOW_STATION)
    path = max((e.discrete(section.vertices) for e in section.entities), key=len)
    if path[0, 1] > 0:
        path = path[::-1]
    arc = sample(path, np.linspace(0, 1, 53))
    outward = surface_normals(arc)
    along = unit(np.gradient(arc, axis=0))
    aft = unit(np.cross(along, outward))

    def bow(offset, height):
        return arc + offset * aft + height * outward

    rear = FRONT + BOW_WIDTH
    strips("Canopy_bow", bow(FRONT + 0.003, -0.006), [
        ("Rubber", bow(FRONT, 0.004)),
        ("Skin", bow(FRONT + 0.003, 0.008)),
        ("Skin", bow(0.001, 0.008)),
        ("Rubber", bow(0.002, 0.0035)),
        ("Rubber", bow(0.007, 0.0035)),
        ("Rubber", bow(0.008, 0.008)),
        ("Skin", bow(rear - 0.003, 0.008)),
        ("Skin", bow(rear, 0.004)),
        ("Rubber", bow(rear, -0.006)),
        ("Rubber", bow(FRONT + 0.003, -0.006)),
    ], bow=True)

    fittings = {}

    def fit(part, centre, axes, material="Alloy", moving=True):
        part.vertices = part.vertices @ np.stack(axes) + centre
        if np.linalg.det(axes) < 0:
            part.invert()
        fittings.setdefault((material, moving), []).append(part)

    def head(point, axis, face, moving):
        across = unit(np.cross(face, axis))
        fit(tm.creation.cylinder(0.0056, 0.0018, sections=6), point, (axis, across, face), "Seal", moving)

    for i in range(2, len(arc), 4):
        head(bow(-0.015, 0.008)[i], along[i], outward[i], True)
    for i in range(2, len(mid), 4):
        if abs(mid[i, 0] - (BOW_STATION[0] + 0.08)) > 0.14 and abs(mid[i, 0] - 4.65) > 0.08:
            head(sill(0.29, 0.008)[i], tangent[i], normal[i], mid[i, 0] > BOW_STATION[0])

    for side in (-1, 1):
        for station in (BOW_STATION[0] + 0.13, 4.65):
            i = np.argmin(abs(outer[:, 0] - station) + 10 * (side * outer[:, 1] < 0))
            axes = tangent[i], up[i], normal[i]
            centre = sill(0.5, 0.011)[i]
            fit(tm.creation.box([0.126, 0.032, 0.009]), centre, axes)
            fit(tm.creation.box([0.096, 0.023, 0.004]), centre + 0.005 * normal[i], axes, "Seal")
            fit(tm.creation.box([0.067, 0.017, 0.005]), centre + 0.008 * (normal[i] + tangent[i]), axes)
        i = np.argmin(abs(outer[:, 1] - 0.17 * side) + 10 * (outer[:, 0] < 5.1))
        centre = sill(0.48, 0.01)[i]
        fit(tm.creation.box([0.122, 0.047, 0.014]), centre, (tangent[i], up[i], normal[i]))
        for offset, length in ((-0.044, 0.034), (0, 0.047), (0.044, 0.034)):
            fit(tm.creation.cylinder(0.016, length, sections=8), centre + offset * tangent[i] + 0.013 * normal[i],
                (up[i], normal[i], tangent[i]))

    for (material, moving), pieces in fittings.items():
        key = ("Canopy_" if moving else "Screen_") + "fittings_" + material
        g = tm.util.concatenate(pieces)
        parts[key] = dict(owner="Canopy" if moving else "Fuselage_F", material=material, hinge="Canopy" if moving else None)
        data[key + "|v"] = g.vertices.astype("f")
        data[key + "|f"] = g.faces.astype("i")
        data[key + "|uv"] = np.zeros((len(g.faces), 3, 2), "f")


if __name__ == "__main__":
    base = Path(__file__).parent
    geometry = dict(np.load(base / "mapped.npz"))
    rig = json.loads((base / "rig.json").read_text())
    proxies = dict(np.load(base / "proxies.npz"))
    finish_canopy(geometry, rig["parts"], proxies)
    np.savez_compressed(base / "mapped.npz", **geometry)
    np.savez_compressed(base / "proxies.npz", **proxies)
    (base / "rig.json").write_text(json.dumps(rig, indent=2))
