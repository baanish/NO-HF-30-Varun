import json
from pathlib import Path

import fast_simplification
import igl
import numpy as np
import trimesh as tm
from designs import FIN_SEAT
from igl.copyleft.cgal import intersect_other, remesh_self_intersections
from scipy.ndimage import gaussian_filter, minimum_filter
from skimage.measure import marching_cubes
from trimesh.ray.ray_pyembree import RayMeshIntersector

HERE = Path(__file__).parent
STEP = 0.016
BODY = ("Radome", "Cockpit_shell", "Cheek_", "Intake_", "Centre_shell", "Afterbody", "Aft_skin", "Well_", "Bay_Airbrake")
SECTIONS = [
    ("Nose", 0, 1.4, -1, 1, 440),
    ("Fuselage_F", 1.4, 6.48, -0.85, 0.85, 2700),
    ("Cheek_R", 1.4, 6.48, 0.85, 1.46, 731),
    ("Intake_R", 6.48, 11.86, 1.12, 1.46, 770),
    ("Fuselage", 6.48, 11.86, -1.12, 1.12, 3660),
    ("Engine_R", 11.86, 13.70, 0.20, 1.46, 830),
    ("Tail", 11.86, 13.70, -0.2, 0.2, 440),
]


def body_field(skin):
    xs, _, zs = [np.arange(a - 4 * STEP, b + 5 * STEP, STEP) for a, b in zip(*skin.bounds)]
    ys = np.arange(-94, 95) * STEP
    x, z = np.meshgrid(xs, zs, indexing="ij")
    rays = np.stack([x, np.full_like(x, -1.8), z], -1).reshape(-1, 3)
    hits, index, _ = RayMeshIntersector(skin).intersects_location(rays, np.tile([0, 1.0, 0], (len(rays), 1)))
    count = np.zeros((len(rays), len(ys)), np.int8)
    np.add.at(count, (index, np.searchsorted(ys, hits[:, 1])), 1)
    filled = np.cumsum(count, axis=1, dtype=np.int8) % 2 == 1
    filled[filled[:, -1]] = False
    inside = filled.reshape(len(xs), len(zs), len(ys)).transpose(0, 2, 1)
    x, y, z = np.ix_(xs, ys, zs)
    span = abs(y)
    inside &= ~((x > 13.30) & (np.hypot(span - 0.51, z) < 0.434))
    inside &= ~((x > 12.61) & (np.hypot(span - 0.51, z) < 0.317))
    nose_roof = -0.33 + 0.49 * np.clip((x - 4.773) / 0.38, 0, 1)
    inside &= ~((x >= 4.185) & (x <= 6.151) & (span <= 0.241) & (z < nose_roof))
    inside &= ~((x >= 6.835) & (x <= 9.34) & (span > 0.308) & (span < 1.119) & (z < 0.260))
    inside &= ~((x >= 10.615) & (x <= 11.802) & (span >= 0.389) & (span < 0.965) & (z > 0.665 - 0.45 * span))
    return (xs, ys, zs), gaussian_filter(minimum_filter(inside, size=3).astype("f"), 0.87)


def body_liners(skin):
    axes, field = body_field(skin)
    for owner, start, end, lo, hi, budget in SECTIONS:
        bounds = [(start, end), (lo, hi), (-1, 1.2)]
        indices = [np.flatnonzero((a > low - 0.045) & (a < high + 0.045)) for a, (low, high) in zip(axes, bounds)]
        values = field[np.ix_(*indices)] - 0.48
        grid = [axis[j] for axis, j in zip(axes, indices)]
        x, y, _ = np.ix_(*grid)
        for distance in (x - start, end - x, y - lo, hi - y):
            np.minimum(values, (distance - 0.004) * 30, out=values)
        if owner in ("Fuselage", "Engine_R"):
            x, y, z = np.ix_(*grid)
            radius = np.hypot(abs(y) - 0.62, z + 0.073)
            tunnel = np.maximum(radius - 0.296, abs(x - 11.86) - 0.385)
            np.minimum(values, tunnel * 30, out=values)
        if owner in ("Fuselage", "Fuselage_F", "Nose"):
            x, y, z = np.ix_(*grid)
            for plane, depth, width, height, centre in [(6.48, 0.18, 0.655, 0.594, 0.12), (1.4, 0.125, 0.338, 0.217, -0.20)]:
                if plane not in (start, end):
                    continue
                opening = np.hypot(y / width, (z - centre) / height) - 1
                recess = np.maximum(opening * height, abs(x - plane) - depth + 0.034 * np.cos(14 * y + 7 * z))
                np.minimum(values, recess * 30, out=values)
        v, f, _, _ = marching_cubes(values, 0, spacing=(STEP,) * 3)
        v += np.array([axis[0] for axis in grid])
        v, f = fast_simplification.simplify(v.copy(), f.copy(), target_count=budget)
        core = max(tm.Trimesh(v, f).split(only_watertight=False), key=lambda g: g.area)
        if core.volume < 0:
            core.invert()
        v = core.vertices.copy()
        d2, i, q = igl.point_mesh_squared_distance(v, skin.vertices, skin.faces)
        d = np.sqrt(d2)
        normal = np.sum((q - v) * skin.face_normals[i], axis=1) > 0.94 * d
        adjust = np.clip((0.045 - d) / 0.018, 0, 1) * np.maximum(0, 1 - 0.010 / d) * normal
        v += (q - v) * adjust[:, None]
        triangles = skin.triangles
        nearby = (triangles.min(1) <= core.bounds[1] + 0.06) & (triangles.max(1) >= core.bounds[0] - 0.06)
        faces = skin.faces[nearby.all(1)]
        for _ in range(12):
            crossings = intersect_other(v, core.faces, skin.vertices, faces, detect_only=True)[0]
            folds = remesh_self_intersections(v, core.faces, detect_only=True)[2]
            if not len(crossings) and not len(folds):
                break
            revert = core.faces[np.r_[crossings[:, 0], folds.ravel()]]
            v[revert] = core.vertices[revert]
        else:
            raise ValueError(f"{owner}: lining crosses the skin")
        core.vertices = v
        ends = [(0, start, -1), (0, end, 1), (1, lo, -1), (1, hi, 1)]
        yield owner, core, ends


def flanges(rows, delta, core):
    band = ribbon([rows - delta, rows + delta])
    crossings = intersect_other(band.vertices, band.faces, core.vertices, core.faces, detect_only=True)[0]
    if len(crossings):
        band.update_faces(~np.isin(np.arange(len(band.faces)) // 2, crossings[:, 0] // 2))
    band.remove_unreferenced_vertices()
    return band


def spars(name, core, grid, axis):
    if not name.startswith(("Wing", "Fin", "Elevon", "Canard_", "Rudder")):
        return []
    strips = []
    lo, hi = core.bounds[:, axis]
    across = np.eye(3)[axis]
    span = grid[:, 0, axis]
    for station in np.arange(lo + 0.17, hi - 0.095, 0.208):
        i = np.searchsorted(span, station)
        t = (station - span[i - 1]) / (span[i] - span[i - 1])
        row = (1 - t) * grid[i - 1] + t * grid[i]
        strips.append(flanges(row[1:-1:2], 0.023 * across, core))
    for chord in range(1, grid.shape[1] - 1, 4):
        line = grid[::2, chord]
        if len(line) >= 2:
            strips.append(flanges(line, [0.027, 0, 0], core))
    return strips


def foil(name, outer):
    axis = 2 if "Fin" in name or "Rudder" in name else 1
    depth = 3 - axis
    low, high = outer.bounds[:, axis]
    if name.startswith("WingInner"):
        if low > 0:
            low = 0.666
        else:
            high = -0.666
        n, m = 10, 9
    elif name.startswith(("Wing", "Fin")):
        n, m = (13 if name == "FinBase" else 7), 9
    elif name.startswith("Trailing_"):
        n, m = 4, 4
    else:
        n, m = 6, 6
    rows = np.linspace(low + 0.006, high - 0.006, n)
    if name.startswith("WingInner"):
        rows = np.unique(np.r_[rows, np.sign(low) * np.arange(1.21, 1.53, 0.032)])
    if name.startswith(("CanardStub", "Trailing_WingInner")):
        m = 3
        stations, count = np.unique(outer.vertices[:, axis].round(5), return_counts=True)
        rows = np.unique(np.r_[rows, stations[(count > 2) & (stations > rows[0]) & (stations < rows[-1])]])
        keep = np.diff(rows) > 0.002
        rows = rows[np.r_[True, keep] if low < 0 else np.r_[keep, True]]
    edges = outer.vertices[outer.edges_unique]
    rays = np.zeros((len(rows), m, 3))
    for row, station in zip(rays, rows):
        a, b = edges[(edges[:, 0, axis] > station) != (edges[:, 1, axis] > station)].transpose(1, 0, 2)
        x = a[:, 0] + (station - a[:, axis]) * (b[:, 0] - a[:, 0]) / (b[:, axis] - a[:, axis])
        row[:, 0] = np.linspace(x.min() + 0.035, x.max() - 0.022, m)
        row[:, axis] = station
        row[:, depth] = -3
    rays = rays.reshape(-1, 3)
    size = len(rays)
    hits, index, _ = RayMeshIntersector(outer).intersects_location(rays, np.tile(np.eye(3)[depth], (size, 1)))
    lower = np.full(size, 3.0)
    upper = -lower
    np.minimum.at(lower, index, hits[:, depth])
    np.maximum.at(upper, index, hits[:, depth])
    assert np.all(upper > lower), name
    margin = np.minimum(0.009, (upper - lower) * 0.26)
    v = np.tile(rays, (2, 1))
    v[:, depth] = np.r_[lower + margin, upper - margin]
    i = np.arange(size).reshape(-1, m)[:-1, :-1].flatten()
    f = np.column_stack([i, i + 1, i + m, i + 1, i + m + 1, i + m]).reshape(-1, 3)
    sheet = tm.Trimesh(v[:size], f, process=False)
    a, b = sheet.edges[tm.grouping.group_rows(sheet.edges_sorted, require_count=1)].T
    sides = np.column_stack([b, a, b + size, a, a + size, b + size]).reshape(-1, 3)
    core = tm.Trimesh(v, np.vstack([f, f[:, ::-1] + size, sides]))
    if core.volume < 0:
        core.invert()
    ends = [(axis, low, -1), (axis, high, 1)] if name.startswith(("Wing", "Fin")) else []
    grid = v.reshape(2, -1, m, 3).mean(axis=0)
    return core, ends, spars(name, core, grid, axis)


def engine_face(sign, centre):
    theta = np.linspace(0, 2 * np.pi, 25)

    def ring(radius, depth):
        return np.column_stack([
            np.full(len(theta), 11.86 - sign * depth),
            centre + radius * np.cos(theta),
            radius * np.sin(theta) - 0.073,
        ])

    shroud = ribbon([ring(0.334, 0.017), ring(0.31, -0.019), ring(0.281, -0.015), ring(0.277, 0.24)])
    hub = ribbon([ring(0.092, 0.325), ring(0.077, 0.194), ring(0.019, 0.159)])
    blades = []
    for angle in np.arange(15) * (2 * np.pi / 15):
        rows = []
        for radius, rake, width in [(0.086, 0, 0.18), (0.195, 0.17, 0.14), (0.283, 0.34, 0.11)]:
            a = angle + rake + np.array([-width, width])
            rows.append(np.column_stack([
                11.86 - sign * np.array([0.252, 0.303]),
                centre + radius * np.cos(a),
                radius * np.sin(a) - 0.073,
            ]))
        blades.append(ribbon(rows))
    metal = tm.util.concatenate([shroud, hub, *blades])
    flip = metal.face_normals[:, 0] * sign < 0
    metal.faces[flip] = metal.faces[flip, ::-1]
    return metal


def engine_cradle():
    beams = []
    for x, ends in [(12.08, (0.89, 0.69)), (12.93, (1.15, 1.67))]:
        a = np.linspace(ends[0], 2 * np.pi - ends[1], 13)
        rows = []
        for dx, radius in [(-0.032, 0.395), (-0.032, 0.474), (0.032, 0.474), (0.032, 0.395), (-0.032, 0.395)]:
            row = np.column_stack([0 * a + x + dx, 0.51 + radius * np.cos(a), radius * np.sin(a)])
            row[[0, -1], 0] += [dx + 0.043, -0.034]
            row[[0, -1], 1] += [dx, 1.4 * dx]
            rows.append(row)
        hoop = ribbon(rows)
        if hoop.face_normals[0, 0] > 0:
            hoop.invert()
        beams.append(hoop)
    for y, z, length, bend in [(0.29, 0.39, 1.35, -0.032), (0.43, -0.427, 1.24, 0.063),
                               (0.72, 0.38, 0.41, 0.034), (0.81, -0.303, 0.62, -0.071)]:
        section = np.array([[0, -1, -1], [0, 1, -1], [0, 1, 1], [0, -1, 1], [0, -1, -1]]) * 0.028
        end = section + [11.86 + length, y + bend, z + bend]
        end[:, 0] += [0, 0.047, -0.083, -0.031, 0]
        beam = ribbon([section + [11.82, y, z], section + [11.69 + length, y, z], end])
        beam.invert()
        beams.append(beam)
    for offset in (0, 0.048):
        a = np.linspace(0, 2 * np.pi, 7)
        tube = []
        for x, y, z in [(11.83, 0.29, -0.28), (12.44, 0.29, -0.28), (12.67, 0.4, -0.34), (12.81, 0.56, -0.43)]:
            tube.append(np.column_stack([0 * a + x, y + offset + 0.014 * np.cos(a), z + 0.014 * np.sin(a)]))
        pipe = ribbon(tube)
        pipe.invert()
        beams.append(pipe)
    for a, b in [((12.08, 0.206, 0.287), (12.74, 0.22, -0.318)),
                 ((12.93, 0.21, 0.34), (13.32, 0.178, -0.27))]:
        beams.append(tm.creation.cylinder(segment=[a, b], radius=0.021, sections=5))
    frame = tm.util.concatenate(beams)
    return [frame, frame.copy().apply_scale([1, -1, 1])]


def wreckage(plane, sign, low, high):
    rng = np.random.default_rng(int(100 * plane) + sign)
    braces = []
    if plane == 11.86:
        rails = [(-0.96, 0.11), (-0.37, 0.31), (-0.24, -0.44), (0.01, 0.54),
                 (0.17, -0.19), (0.34, 0.21), (0.56, -0.469), (0.934, -0.31)]
        pipes = [(-0.47, -0.447), (-0.44, -0.459), (0.275, 0.096), (0.67, 0.295)]
    elif plane == 6.48:
        rails = [(-0.59, 0.16), (-0.38, -0.37), (-0.136, 0.656), (0.103, -0.47),
                 (0.32, 0.42), (0.679, 0.068), (0.142, 0.248)]
        pipes = [(-0.53, -0.18), (-0.49, -0.18), (0.38, -0.22)]
    else:
        rails = [(-0.306, -0.317), (-0.217, -0.034), (0.039, -0.398), (0.282, -0.155)]
        pipes = [(-0.163, -0.274), (0.19, -0.094)]
    if low < 0 < high:
        half, tall, mid = {1.4: (0.285, 0.165, -0.193), 6.48: (0.597, 0.462, 0.126), 11.86: (0.253, 0.517, 0.024)}[plane]
        for t in [-0.62, 0.44]:
            head = rng.uniform(0.04, 0.081)
            path = np.array([[-half, 0.0], [-half*0.43, 0.036], [half*0.18, -0.019], [half, 0]]) * [1, tall]
            rim = np.column_stack([plane+sign*head*np.array([0.18, 0.97, 0.54, 0.37]), path])
            rim[:, 2] += mid + t*tall
            base = rim - [sign*0.12, 0, 0]
            brace = ribbon([base, rim, rim + [0, 0, 0.031], base + [0, 0, 0.031]])
            if sign == 1:
                brace.invert()
            braces.append(brace)
        for fraction in (-0.62, 0.26):
            h = np.array([-1, -0.63, 0.41, 1.0])
            rib = np.column_stack([plane+sign*np.array([0.014, 0.027, 0.053, 0.034]),
                                   fraction*half + np.array([0.015, 0, -0.022, -0.011]), mid + h*tall])
            edge = rib + [0, 0.032, 0]
            brace = ribbon([rib-[sign*0.128, 0, 0], rib, edge, edge-[sign*0.128, 0, 0]])
            if sign == -1:
                brace.invert()
            braces.append(brace)
    for y, z in rails:
        if not low + 0.042 < y < high - 0.042:
            continue
        shift = rng.uniform(-0.032, 0.032, 2)
        width = 0.033 if plane != 1.4 else 0.021
        yz = [y, z] + width * np.array([[-1, 0.7], [-1, -1], [1, -1], [1, 0.7]])
        stub = rng.uniform(0.069, 0.18)
        cut = plane + sign * (stub + rng.uniform(-0.045, 0.045, len(yz)))
        member = ribbon([np.column_stack([np.full(4, plane-sign*0.244), yz]),
                         np.column_stack([np.full(4, plane), yz]),
                         np.column_stack([cut, yz + shift])])
        braces.append(tm.Trimesh(member.vertices, np.vstack([member.faces, member.faces[:, ::-1]]), process=False))
    for y, z in pipes:
        if not low + 0.04 < y < high - 0.04:
            continue
        bend = rng.uniform(-0.053, 0.053)
        a = np.linspace(0, 2 * np.pi, 7)
        tube = []
        for x, dy, dz in [(-0.245, 0, 0), (0.008, 0, 0), (0.093, bend, 0.014), (0.139, bend*1.38, -0.055)]:
            tube.append(np.column_stack([np.full(len(a), plane+sign*x), y + dy + 0.012*np.cos(a), z + dz + 0.012*np.sin(a)]))
        hose = ribbon(tube)
        if hose.face_normals[0, 1] < 0:
            hose.invert()
        braces.append(hose)
    return braces


def broken_end(core, selected, axis, plane, sign):
    plate = tm.Trimesh(core.vertices, core.faces[selected])
    edges = plate.edges[tm.grouping.group_rows(plate.edges_sorted, require_count=1)]
    across = 1 if axis == 0 else 0
    up = 3 - axis - across
    outward = np.eye(3)[axis] * sign
    strips = []
    low, high = plate.bounds[:, across]
    stations = np.linspace(low, high, max(4, min(11, int((high - low) / 0.31) + 1)))[1:-1]
    cast = np.zeros((len(stations), 3))
    cast[:, across] = stations
    cast[:, axis] = plane - sign * 0.011
    cast[:, up] = -3
    hits, index, _ = RayMeshIntersector(core).intersects_location(cast, np.tile(np.eye(3)[up], (len(cast), 1)))
    for i, centre in enumerate(cast):
        levels = np.sort(hits[index == i, up])
        for a, b in zip(levels[::2], levels[1::2]):
            if b - a < 0.025 or plane == 11.86:
                continue
            inset = min(0.046, (b - a) * 0.2)
            bar = np.tile(centre, (2, 1))
            bar[:, up] = a + inset, b - inset
            bar[:, axis] = plane - sign * 0.0024
            lip = np.eye(3)[across] * 0.016
            strips.append(ribbon([bar - lip, bar + outward * 0.0016, bar + lip]))
    a, b = plate.vertices[edges].transpose(1, 0, 2)
    keep = np.linalg.norm(a - b, axis=1) > 0.072
    a, b = a[keep], b[keep]
    if len(a):
        rng = np.random.default_rng(615)
        unit = np.cross(outward, b - a)
        unit /= np.linalg.norm(unit, axis=1, keepdims=True)
        depth = np.minimum(np.linalg.norm(a - b, axis=1), rng.uniform(0.014, 0.069, len(a)))
        tip = a + (b - a) * rng.uniform(0.2, 0.8, (len(a), 1)) + unit * depth[:, None]
        tri = np.stack([a, b, tip], axis=1)
        tri[:, :, axis] = plane - sign * rng.uniform(0.001, 0.004, (len(a), 3))
        if axis == 0 and plane in (11.86, 6.48, 1.4):
            tri[:, 2, axis] += sign * rng.uniform(0.016, 0.109, len(a))
        strips.append(tm.Trimesh(tri.reshape(-1, 3), np.arange(len(a) * 3).reshape(-1, 3)))
    for strip in strips:
        if strip.face_normals[0] @ outward < 0:
            strip.invert()
    if axis == 0 and plane in (11.86, 6.48, 1.4):
        strips.extend(wreckage(plane, sign, low, high))
    if axis == 0 and plane == 11.86:
        for centre in (-0.63, 0.63):
            if low < centre < high:
                strips.append(engine_face(sign, centre))
    return strips


def framed(skin, core, ends, beams):
    assert core.is_volume
    wall = core.copy()
    v = wall.vertices.copy()
    for axis, plane, sign in ends:
        on_end = abs(core.triangles_center[:, axis] - plane) < 0.016
        on_end &= core.face_normals[:, axis] * sign > 0.75
        if not on_end.any():
            continue
        beams.extend(broken_end(core, on_end, axis, plane, sign))
        if axis == 0 and plane == 11.86:
            shift = np.maximum(0, 1 - abs(v[:, 0] - plane) / 0.32)
            v[:, 0] -= sign * shift * 0.008
            v[:, 2] *= 1 - shift * 0.003
    metal = tm.util.concatenate(beams)
    if len(metal.faces):
        hits = intersect_other(metal.vertices, metal.faces, skin.vertices, skin.faces, detect_only=True)[0]
        _, near, closest = igl.point_mesh_squared_distance(metal.triangles_center, skin.vertices, skin.faces)
        outside = np.sum((metal.triangles_center - closest) * skin.face_normals[near], axis=1) > 0
        metal.update_faces(~outside & ~np.isin(np.arange(len(metal.faces)), hits[:, 0]))
        metal.remove_unreferenced_vertices()
    if not np.array_equal(v, core.vertices):
        for _ in range(16):
            cross = intersect_other(v, core.faces, skin.vertices, skin.faces, detect_only=True)[0]
            folds = remesh_self_intersections(v, core.faces, detect_only=True)[2]
            if not len(cross) and not len(folds):
                break
            ids = np.unique(core.faces[np.r_[cross[:, 0], folds.ravel()]])
            v[ids] = core.vertices[ids]
        else:
            raise ValueError("Inlet rim crossed the skin")
        wall.vertices = v
    return wall, metal


def ribbon(rows):
    v = np.array(rows)
    n, m = v.shape[:2]
    i = np.arange(n * m).reshape(n, m)[:-1, :-1].flatten()
    faces = np.column_stack([i, i + m, i + 1, i + 1, i + m, i + m + 1]).reshape(-1, 3)
    return tm.Trimesh(v.reshape(-1, 3), faces)


def cockpit(shell):
    edges = shell.edges[tm.grouping.group_rows(shell.edges_sorted, require_count=1)]
    ring = next(g for g in tm.graph.connected_components(edges, min_len=200) if shell.vertices[g, 2].min() > 0.25)
    a, b = edges[np.isin(edges[:, 0], ring)].T
    x = np.linspace(1.82, 5.52, 45)
    floor = np.interp(x, [1.82, 2.45, 3.15, 4.65, 4.79, 5.16, 5.52], [0.24, -0.30, -0.405, -0.405, -0.31, 0.18, 0.70])
    width = np.interp(x, [1.82, 2.4, 3.2, 3.6, 4.4, 4.8, 5, 5.22, 5.52], [0, 0.41, 0.58, 0.645, 0.66, 0.64, 0.62, 0.54, 0])
    bottom = np.stack([x, width, floor], 1)
    v = np.vstack([shell.vertices, bottom, bottom * [1, -1, 1]])
    station = np.argmin(abs(shell.vertices[:, 0, None] - x), 1)
    below = len(shell.vertices) + station + len(x) * (shell.vertices[:, 1] < 0)
    sides = np.stack([b, a, below[a], b, below[a], below[b]], 1).reshape(-1, 3)
    i = np.arange(len(x) - 1) + len(shell.vertices)
    j = i + len(x)
    base = np.stack([i, i + 1, j, j, i + 1, j + 1], 1).reshape(-1, 3)
    tub = tm.Trimesh(v, np.vstack([sides, base]))
    tub.update_faces(tub.nondegenerate_faces())
    tub.remove_unreferenced_vertices()
    tub.fix_normals()
    if tub.area_faces @ tub.face_normals[:, 2] < 0:
        tub.invert()
    return tm.util.concatenate([tub, tm.Trimesh(tub.vertices - tub.vertex_normals * 0.0007, tub.faces[:, ::-1], process=False)])


def root_scar(shell, axis, x, centre, width, sign, curved=False):
    normal = np.eye(3)[axis] * sign
    rng = np.random.default_rng(603)
    cross = np.array([-1, 0, 1]) if curved else np.array([-1, 1])
    bank = np.zeros((len(x), len(cross), 3))
    bank[:, :, 0] = x[:, None]
    bank[:, :, 3 - axis] = np.broadcast_to(centre, (len(x),))[:, None] + cross * width[:, None] * rng.uniform(0.70, 1.0, (len(x), len(cross)))
    start = bank.reshape(-1, 3) + 2 * normal
    hits, index, _ = RayMeshIntersector(shell).intersects_location(start, np.tile(-normal, (len(start), 1)), multiple_hits=False)
    assert len(index) == len(start)
    rows = hits[np.argsort(index)].reshape(bank.shape) + normal * (0.018 if curved else 0.006)
    plate = ribbon(rows)
    if plate.face_normals[0] @ normal < 0:
        plate.invert()
    ribs = []
    for a, b in zip(rows[1::3], rows[2::3]):
        rib = ribbon([a + normal * 0.003, a + 0.14 * (b - a) + normal * 0.004])
        if rib.face_normals[0] @ normal < 0:
            rib.invert()
        ribs.append(rib)
        if axis == 1:
            width = 0.115 if curved else 0.072
            along = np.array([0.032, 0, 0])
            base = a[[0, -1]] + normal * 0.003
            base[:, 1] = sign * (max(a[:, 1] * sign) + 0.003)
            if not curved and 6.79 < a[0, 0] < 9.39:
                continue
            base[:, 2] = a[:, 2].mean() + np.array([-0.029, 0.029])
            rise = normal * rng.uniform(0.051, width)
            tip = base + rise + rng.uniform(-0.012, 0.012, (2, 3))
            web = ribbon([base, tip, tip + along, base + along, base])
            if web.face_normals[0, 0] > 0:
                web.invert()
            ribs.append(web)
            spur = ribbon([base + along, tip + along, tip + 2 * along + normal * 0.013])
            ribs.append(tm.Trimesh(spur.vertices, np.vstack([spur.faces, spur.faces[:, ::-1]]), process=False))
    return plate, tm.util.concatenate(ribs)


def duct_screen(skin, cheek):
    station = 6.405
    cut = tm.intersections.mesh_plane(skin, [1, 0, 0], [station, 0, 0])
    loop = next(p for p in tm.load_path(cut).discrete if p[:, 1].min() > 0.75 and p[:, 1].max() < 1.30)
    edge = loop[:-1].copy()
    centre = np.array([station, 1.055, -0.45])
    edge += (centre - edge) * 0.00002
    a = np.arange(len(edge))
    fan = tm.Trimesh(np.vstack([edge, centre]), np.column_stack([a, np.roll(a, -1), 0*a + len(a)]))
    if fan.face_normals[:, 0].mean() < 0:
        fan.invert()
    assert np.all(fan.face_normals[:, 0] > 0.999)
    x, y, z = cheek.triangles.transpose(2, 0, 1)
    inner = (x.max(1) > 6.16) & (y.min(1) < 0.993) & (y.max(1) > 0.868)
    inner &= (z.min(1) < -0.065) & (z.max(1) > -0.445) & (cheek.face_normals[:, 1] > 0.3)
    reverse = tm.Trimesh(cheek.vertices - 0.0024 * cheek.vertex_normals, cheek.faces[inner, ::-1])
    v, f = fast_simplification.simplify(reverse.vertices.copy(), reverse.faces.copy(), target_count=72)
    return fan, tm.Trimesh(v, f)


def scar(name, skin, wall, metal):
    if name == "Intake_R":
        x = np.linspace(6.72, 10.94, 20)
        plate, ribs = root_scar(skin, 1, x, 0.173, np.interp(x, [6.72, 7.65, 9.1, 10.94], [0.038, 0.065, 0.067, 0.029]), 1, curved=True)
    elif name == "Fuselage":
        x = np.linspace(10.23, 11.82, 10)
        plate, ribs = root_scar(skin, 2, x, 0, np.interp(x, [10.23, 10.8, 11.82], [0.025, 0.047, 0.035]), 1)
    elif name.startswith("WingInner_"):
        direction = -1 if name.endswith("_R") else 1
        x = np.array([5.58, 5.89, 6.21, 6.53, 6.78, 6.85, 7.22, 7.65, 8.03, 8.48, 8.87, 9.29, 9.36, 9.63, 9.95, 10.24, 10.66])
        over_well = (x >= 6.85) & (x <= 9.36)
        middle = np.where(over_well, 0.261, 0.201)
        width = np.where(over_well, 0.012, 0.047)
        plate, ribs = root_scar(skin, 1, x, middle, width, direction)
        tabs = []
        for station, reach, bend in [(12.023, 0.16, 0.084), (12.249, 0.12, -0.062), (12.475, 0.18, 0.033)]:
            root = np.array([station, -direction * 0.646, 0.199]) + np.array([[-0.027, 0, 0], [0.027, 0, 0]])
            tab = ribbon([root, root + [0, direction * 0.068, 0],
                          root + [[0.02, direction * reach, bend], [0.023, direction * (reach + 0.051), bend * 0.65]]])
            tabs.append(tm.Trimesh(tab.vertices, np.vstack([tab.faces, tab.faces[:, ::-1]]), process=False))
        ribs = tm.util.concatenate([ribs, *tabs])
    elif name == "FinBase":
        x = np.linspace(9.62, 12.1, 11)
        plate, ribs = root_scar(skin, 2, x, 0, np.interp(x, [9.62, 10.36, 12.1], [0.029, 0.054, 0.030]), -1)
    else:
        return wall, metal
    return tm.util.concatenate([wall, plate]), tm.util.concatenate([metal, ribs])


def fit_fin_seat(data):
    height, slope = FIN_SEAT
    vertices = data["Centre_shell|v"]
    x, _, z = vertices.T
    depth = height - slope * x - z
    seat = np.clip(1 - depth / 0.16, 0, 1)
    move = 0.024 * seat**2 * (3 - 2 * seat) * np.clip((10.25 - x) / 0.18, 0, 1)
    vertices += move[:, None] * [1, 0, -slope]
    vertices = data["Afterbody|v"]
    x, y, z = vertices.T
    depth = height - slope * x - z
    aft = np.clip((x - 13.08) / 0.1, 0, 1) * np.clip((13.26 - x) / 0.055, 0, 1)
    runout = aft * np.clip(depth / 0.105, 0, 1)**2 * np.clip((0.177 - depth) / 0.07, 0, 1)
    vertices[:, 0] += 0.015 * runout
    vertices[:, 1] += 0.010 * np.tanh(y / 0.013) * runout
    n = data["Afterbody|n"]
    t = np.clip(depth / 0.165, 0, 1)
    tangent = np.column_stack((0.10 + 0.27 * t**2, np.tanh(y / 0.009), 0.055 + 0.96 * t**1.4))
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    fade = np.clip((x - 13.035) / 0.13, 0, 1) * np.clip((13.26 - x) / 0.03, 0, 1)
    fade *= np.clip((0.19 - depth) / 0.04, 0, 1)
    n += fade[:, None] * (tangent - n)
    n /= np.linalg.norm(n, axis=1, keepdims=True)


def structure(data, parts):
    def mesh(name):
        return tm.Trimesh(data[name + "|v"], data[name + "|f"])

    def add(name, owner, m, hinge=None, material="Exhaust"):
        key = ("Structure_" if material == "Exhaust" else "Liner_") + name
        parts[key] = dict(owner=owner, material=material, hinge=hinge)
        data[key + "|v"] = m.vertices.astype("f")
        data[key + "|f"] = m.faces.astype("i")
        axis = abs(m.face_normals).argmax(1)
        projection = np.array([[1, 2], [0, 2], [0, 1]])[axis]
        coords = np.take_along_axis(m.triangles, projection[:, None, :], axis=2)
        data[key + "|uv"] = (coords / [1.5, 0.75]).astype("f")

    fit_fin_seat(data)
    skin = tm.util.concatenate([mesh(k) for k in parts if k.startswith(BODY) and not k.endswith("_inside")])
    for owner, core, ends in body_liners(skin):
        lining, metal = framed(skin, core, ends, engine_cradle() if owner == "Tail" else [])
        if owner == "Fuselage_F":
            x, y, z = lining.triangles.transpose(2, 0, 1)
            tub = (x.max(1) > 2.42) & (x.min(1) < 5.56) & (z.min(1) > -0.395)
            tub &= (y.min(1) < 0.742) & (y.max(1) > -0.742)
            tub |= (x.min(1) > 4.14) & (x.max(1) < 4.88) & (abs(y).max(1) < 0.32) & (z.max(1) > -0.40)
            lining.update_faces(~tub)
            lining.remove_unreferenced_vertices()
            divider = tm.creation.box([0.805, 0.024, 0.42]).apply_translation([2.0075, 0, -0.32])
            lining = tm.util.concatenate([lining, divider])
        if owner == "Cheek_R":
            screen, guard = duct_screen(skin, mesh("Cheek_R"))
            lining = tm.util.concatenate([lining, screen])
            metal = tm.util.concatenate([metal, guard])
        lining, metal = scar(owner, skin, lining, metal)
        add(owner, owner, metal)
        if owner == "Tail":
            parts["Structure_Tail"]["material"] = "Alloy"
        add(owner, owner, lining, material="Scorch")
        if owner.endswith("_R"):
            left = owner[:-1] + "L"
            add(left, left, metal.copy().apply_scale([1, -1, 1]))
            add(left, left, lining.copy().apply_scale([1, -1, 1]), material="Scorch")
    for name, part in list(parts.items()):
        if part["material"] != "Skin" or not name.startswith(("Wing", "Trailing_", "Fin", "Elevon", "Rudder", "Canard")):
            continue
        lining, metal = framed(mesh(name), *foil(name, mesh(name)))
        lining, metal = scar(name, mesh(name), lining, metal)
        add(name, part["owner"], lining, part["hinge"], "Scorch")
        if len(metal.faces):
            add(name, part["owner"], metal, part["hinge"])
    add("Cockpit", "Fuselage_F", cockpit(mesh("Cockpit_shell")), material="Rubber")
    for tag, sign in [("R", 1), ("L", -1)]:
        arc = np.linspace(0, 2 * np.pi, 89)
        rings = [np.column_stack((0 * arc + 13.70295, sign * 0.51 + r * np.cos(arc), r * np.sin(arc))) for r in (0.404, 0.44749)]
        add("Nozzle_" + tag, "Engine_" + tag, ribbon(rings), material="Rubber")
    count = sum(len(data[k + "|f"]) for k, p in parts.items() if k.startswith(("Structure_", "Liner_")))
    print(count, "internal triangles")
    assert count <= 25000


if __name__ == "__main__":
    data = dict(np.load(HERE / "mapped.npz"))
    spec = json.loads((HERE / "rig.json").read_text())
    structure(data, spec["parts"])
    np.savez_compressed(HERE / "mapped.npz", **data)
    np.savez(HERE / "airframe.npz", **{k: v for k, v in data.items() if not k.endswith("|uv")})
    (HERE / "rig.json").write_text(json.dumps(spec, indent=2))
